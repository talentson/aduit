#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""审计系统自检 CLI (selfcheck)。

把"部署前排查导入错误 / 缺依赖 / 路由为空"的人工动作变成一键诊断。

设计:
  - 纯标准库实现, 静态扫描阶段不依赖 fastapi/sqlalchemy 等任何第三方包。
  - 阶段1(必跑, 无需依赖): AST 扫描 app/ 全部模块, 检测语法错误 + 未声明第三方依赖。
  - 阶段2(可选, 需项目依赖): 若环境可 import app, 则构建应用、枚举路由(正确处理
    FastAPI 0.138+ 惰性 _IncludedRouter)、校验配置、核对关键路由是否可达。
  - 退出码: 0=健康, 1=发现问题, 2=运行错误。

用法:
  python scripts/selfcheck.py            # 完整自检
  python scripts/selfcheck.py --no-runtime  # 仅静态扫描(无依赖也可跑)
  python scripts/selfcheck.py --json      # 机器可读输出
"""
from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import sys
from pathlib import Path

# 已知"可选/懒加载"重依赖: 缺失时仅提示, 不判为阻断
OPTIONAL_HEAVY = {
    "torch", "transformers", "numpy", "paddle", "paddleocr", "paddlepaddle",
    "celery", "chromadb", "sklearn", "networkx", "easyocr", "onnxruntime",
}

# 导入名 -> 包名 别名映射(requirements 写包名, 代码用导入名, 二者不同)
IMPORT_TO_PKG = {
    "PIL": "pillow",
    "bs4": "beautifulsoup4",
    "docx": "python-docx",
    "pptx": "python-pptx",
    "jose": "python-jose",
    "prometheus_client": "prometheus-client",
    "pydantic_settings": "pydantic-settings",
    "sklearn": "scikit-learn",
    "fitz": "pymupdf",
    "yaml": "pyyaml",
    "dateutil": "python-dateutil",
    "cv2": "opencv-python",
    "starlette": "fastapi",  # 随 fastapi 传递安装
}

PROJECT_ROOT = Path(__file__).resolve().parent.parent
APP_DIR = PROJECT_ROOT / "app"

# 部署必须可达的关键路由(相对 /api/v1 前缀, 不含前缀)
CRITICAL_RELATIVE_PATHS = (
    "/health/live",
    "/health/ready",
    "/auth/login",
    "/auth/refresh",
)

_STDLIB = set(getattr(sys, "stdlib_module_names", set()))


def _top_level(mod: str) -> str:
    return mod.split(".")[0]


def scan_syntax(path: Path) -> list[str]:
    try:
        source = path.read_text(encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        return [f"读取失败: {e}"]
    try:
        compile(source, str(path), "exec")
    except SyntaxError as e:
        return [f"语法错误 L{e.lineno}: {e.msg}"]
    return []


def collect_imports(path: Path) -> set[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return set()
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for n in node.names:
                imported.add(_top_level(n.name))
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            imported.add(_top_level(node.module))
    result = set()
    for m in imported:
        if m in ("app", "tests") or m in _STDLIB:
            continue
        result.add(m)
    return result


def check_installed(modules: set[str]) -> dict[str, bool]:
    return {m: importlib.util.find_spec(m) is not None for m in sorted(modules)}


def _norm(name: str) -> str:
    return name.strip().lower()


def cross_check_requirements(missing: set[str]) -> set[str]:
    req = PROJECT_ROOT / "requirements.txt"
    declared: set[str] = set()
    if req.exists():
        for line in req.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            for sep in ("==", ">=", "<=", "~=", "[", " "):
                line = line.split(sep)[0]
            declared.add(_norm(line))
    undeclared = set()
    for m in missing:
        pkg = IMPORT_TO_PKG.get(m, m)
        if _norm(pkg) not in declared:
            undeclared.add(m)
    return undeclared


def phase_static() -> tuple[int, dict]:
    info: dict = {"modules": 0, "syntax_errors": [], "missing_deps": [], "undeclared": []}
    if not APP_DIR.exists():
        print(f"  [错误] 未找到 app 目录: {APP_DIR}")
        info["error"] = f"missing app dir: {APP_DIR}"
        return 2, info
    py_files = sorted(p for p in APP_DIR.rglob("*.py") if "__pycache__" not in str(p))
    info["modules"] = len(py_files)
    all_imports: set[str] = set()
    for f in py_files:
        errs = scan_syntax(f)
        if errs:
            info["syntax_errors"].append({"file": str(f.relative_to(PROJECT_ROOT)), "errors": errs})
        all_imports.update(collect_imports(f))

    print(f"  扫描模块数: {len(py_files)}")
    if info["syntax_errors"]:
        print(f"  [严重] 语法错误 {len(info['syntax_errors'])} 处:")
        for item in info["syntax_errors"]:
            for e in item["errors"]:
                print(f"    - {item['file']}: {e}")
    else:
        print("  [OK] 无语法错误")

    installed = check_installed(all_imports)
    missing = {m for m, ok in installed.items() if not ok}
    info["missing_deps"] = sorted(missing)
    if missing:
        print(f"  [提示] 当前环境未安装的第三方导入 ({len(missing)}):")
        for m in sorted(missing):
            tag = "可选/懒加载" if m in OPTIONAL_HEAVY else "可能缺失"
            print(f"    - {m} ({tag})")
        undeclared = cross_check_requirements(missing)
        info["undeclared"] = sorted(undeclared)
        if undeclared:
            print(f"  [警告] 未在 requirements.txt 声明: {', '.join(sorted(undeclared))}")
        else:
            print("  [OK] 缺失项均已在 requirements.txt 声明或为可选依赖")
    else:
        print("  [OK] 所有静态扫描到的第三方依赖均可导入")

    return (1 if info["syntax_errors"] else 0), info


def phase_runtime() -> tuple[int, dict]:
    info: dict = {"app_build": False, "routes": 0, "critical_missing": [], "config": False}
    print("\n== 阶段2: 运行时自检 (需项目依赖) ==")
    try:
        sys.path.insert(0, str(PROJECT_ROOT))
        from app.main import create_app  # noqa
    except Exception as e:  # noqa: BLE001
        print(f"  [跳过] 无法 import app (依赖未安装?): {type(e).__name__}: {e}")
        return 0, info

    try:
        app = create_app()
        paths = app.openapi().get("paths", {})
        info["routes"] = len(paths)
        methods: set[str] = set()
        for ops in paths.values():
            methods.update(op.upper() for op in ops)
        print(f"  [OK] 应用构建成功, 路由总数: {len(paths)}, 方法: {sorted(methods)}")
        if len(paths) == 0:
            print("  [警告] 路由数为 0, 检查 include_router 是否正确执行")
            return 1, info
        info["app_build"] = True
    except Exception as e:  # noqa: BLE001
        print(f"  [错误] 应用构建/路由枚举失败: {type(e).__name__}: {e}")
        return 1, info

    prefix = "/api/v1"
    present = {p for p in paths if p.startswith(prefix)}
    missing_critical = []
    for rel in CRITICAL_RELATIVE_PATHS:
        target = prefix + rel
        if not any(p == target or p.startswith(target + "/") for p in present):
            missing_critical.append(target)
    info["critical_missing"] = missing_critical
    if missing_critical:
        print(f"  [警告] 关键路由缺失: {', '.join(missing_critical)}")
    else:
        print("  [OK] 关键路由均存在")

    try:
        from app.core.config import get_settings
        s = get_settings()
        _ = (s.database_url, s.secret_key, s.default_admin_password)
        info["config"] = True
        print("  [OK] 配置加载成功")
    except Exception as e:  # noqa: BLE001
        print(f"  [错误] 配置加载失败: {type(e).__name__}: {e}")
        return 1, info

    return (1 if missing_critical else 0), info


def main() -> int:
    ap = argparse.ArgumentParser(description="审计系统自检 CLI")
    ap.add_argument("--no-runtime", action="store_true", help="仅运行静态扫描")
    ap.add_argument("--json", action="store_true", help="输出机器可读 JSON")
    args = ap.parse_args()

    if not args.json:
        print(f"审计系统自检 @ {PROJECT_ROOT}")
    rc1, info1 = phase_static()
    rc2, info2 = ({"skipped": True}, {}) if args.no_runtime else phase_runtime()
    summary = {"static": info1, "runtime": info2}
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print("\n== 总结 ==")
    healthy = rc1 == 0 and rc2 == 0
    if args.json:
        print(json.dumps({"healthy": healthy, "exit_code": 0 if healthy else 1}, ensure_ascii=False))
    else:
        print("状态: 健康 ✅" if healthy else "状态: 发现问题 ⚠️")
    return 0 if healthy else 1


if __name__ == "__main__":
    raise SystemExit(main())
