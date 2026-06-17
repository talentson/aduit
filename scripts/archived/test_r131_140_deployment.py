"""R131-R140: 文档 + 部署 + Docker + CI 集成测试。

验证:
  R131: Dockerfile 存在且结构正确
  R132: docker-compose.yml 存在
  R133: .env.example 完整
  R134: GitHub Actions CI 配置
  R135: OpenAPI 文档完整
  R136: README + Quickstart
  R137: ARCHITECTURE.md
  R138: OPERATIONS.md
  R139: DEPLOYMENT.md
  R140: PRODUCTION_CHECKLIST.md
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

RESULTS: list[tuple[str, bool, str, float]] = []


def step(name: str, ok: bool, detail: str = "") -> None:
    sym = "[OK]" if ok else "[FAIL]"
    print(f"  {sym} {name}: {detail}")
    RESULTS.append((name, ok, detail, 0.0))


def check_file(path: Path, required_substrings: list[str] | None = None) -> tuple[bool, str]:
    """检查文件存在 + 包含必要子串。"""
    if not path.exists():
        return False, f"文件不存在: {path}"
    if not path.is_file():
        return False, f"不是文件: {path}"
    if required_substrings:
        try:
            content = path.read_text(encoding="utf-8")
        except Exception as e:
            return False, f"读取失败: {e}"
        missing = [s for s in required_substrings if s not in content]
        if missing:
            return False, f"缺少关键字: {', '.join(missing[:3])}"
    return True, f"OK ({path.stat().st_size} bytes)"


async def main(args: argparse.Namespace) -> int:
    print("=" * 70)
    print("R131-R140 文档 + 部署 + Docker + CI 集成测试")
    print("=" * 70)

    # ─── R131 Dockerfile ───
    print("\n[R131] Dockerfile 多阶段构建")
    ok, detail = check_file(
        ROOT / "Dockerfile",
        required_substrings=[
            "FROM python:3.12-slim",
            "AS builder",
            "AS runtime",
            "HEALTHCHECK",
            "audit",
        ],
    )
    step("R131 Dockerfile", ok, detail)

    # ─── R132 docker-compose.yml ───
    print("\n[R132] docker-compose 编排")
    ok, detail = check_file(
        ROOT / "docker-compose.yml",
        required_substrings=[
            "services:",
            "api:",
            "redis:",
            "postgres:",
            "volumes:",
        ],
    )
    step("R132 docker-compose", ok, detail)

    # ─── R133 .env.example ───
    print("\n[R133] .env.example 完整")
    ok, detail = check_file(
        ROOT / ".env.example",
        required_substrings=[
            "SECRET_KEY",
            "DATABASE_URL",
            "LLM_PROVIDER",
            "CORS_ORIGINS",
            "RATE_LIMIT_REQUESTS",
        ],
    )
    step("R133 .env.example", ok, detail)

    # ─── R134 CI ───
    print("\n[R134] GitHub Actions CI")
    ci_path = ROOT / ".github" / "workflows" / "ci.yml"
    ok, detail = check_file(
        ci_path,
        required_substrings=[
            "on:",
            "jobs:",
            "pytest",
            "ruff",
            "docker build",
        ],
    )
    step("R134 GitHub Actions CI", ok, detail)

    # ─── R135 OpenAPI 文档 ───
    print("\n[R135] OpenAPI 文档(集成)")
    import httpx
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(f"{args.base}/api/openapi.json")
            if r.status_code == 200:
                data = r.json()
                paths = data.get("paths", {})
                ok = len(paths) > 10
                step("R135 OpenAPI 文档", ok,
                     f"path 数={len(paths)} (>= 10)")
            else:
                step("R135 OpenAPI 文档", False, f"status={r.status_code}")
    except Exception as e:
        step("R135 OpenAPI 文档", False, f"异常: {e}")

    # ─── R136 README ───
    print("\n[R136] README + Quickstart")
    readme = ROOT / "README.md"
    if readme.exists():
        content = readme.read_text(encoding="utf-8")
        sections = ["#", "##", "快速开始", "Quick Start", "安装", "Install"]
        has_quickstart = any(s in content for s in sections)
        has_install = "pip install" in content or "docker-compose" in content
        ok = has_quickstart and has_install
        step("R136 README + Quickstart", ok,
             f"长度={len(content)}, quickstart={has_quickstart}, install={has_install}")
    else:
        step("R136 README + Quickstart", False, "README.md 不存在")

    # ─── R137 ARCHITECTURE ───
    print("\n[R137] ARCHITECTURE.md")
    ok, detail = check_file(
        ROOT / "docs" / "ARCHITECTURE.md",
        required_substrings=[
            "架构",
            "中间件",
            "服务",
            "数据流",
        ],
    )
    step("R137 ARCHITECTURE.md", ok, detail)

    # ─── R138 OPERATIONS ───
    print("\n[R138] OPERATIONS.md")
    ok, detail = check_file(
        ROOT / "docs" / "OPERATIONS.md",
        required_substrings=[
            "启动",
            "健康检查",
            "日志",
            "故障",
        ],
    )
    step("R138 OPERATIONS.md", ok, detail)

    # ─── R139 DEPLOYMENT ───
    print("\n[R139] DEPLOYMENT.md")
    ok, detail = check_file(
        ROOT / "docs" / "DEPLOYMENT.md",
        required_substrings=[
            "Docker",
            "生产",
            "Postgres",
            "Redis",
        ],
    )
    step("R139 DEPLOYMENT.md", ok, detail)

    # ─── R140 PRODUCTION_CHECKLIST ───
    print("\n[R140] PRODUCTION_CHECKLIST.md")
    ok, detail = check_file(
        ROOT / "docs" / "PRODUCTION_CHECKLIST.md",
        required_substrings=[
            "SECRET_KEY",
            "DATABASE",
            "HTTPS",
            "Prometheus",
        ],
    )
    step("R140 PRODUCTION_CHECKLIST.md", ok, detail)

    # ─── 总结 ───
    print("\n" + "=" * 70)
    print("R131-R140 文档+部署 总结")
    print("=" * 70)
    passed = sum(1 for _, ok, _, _ in RESULTS if ok)
    total = len(RESULTS)
    print(f"  通过率: {passed}/{total} ({100*passed//max(total,1)}%)")
    if passed != total:
        print("  失败项:")
        for name, ok, detail, _ in RESULTS:
            if not ok:
                print(f"    - {name}: {detail}")
    print("=" * 70)
    return 0 if passed == total else 1


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="R131-R140 文档+部署+CI 集成测试")
    p.add_argument("--base", default="http://127.0.0.1:8000")
    args = p.parse_args()
    sys.exit(__import__("asyncio").run(main(args)))
