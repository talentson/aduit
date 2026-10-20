#!/usr/bin/env python
"""在役脚本的 import 级常驻判据（Phase 3 Task 5 修复轮 1 / 评审 R34 b）。

为什么这条判据必须存在：Task 5 主轮把 `scripts/seed.py` 的 28 条 F821 判成"真 NameError bug、
把模型 import 上提到模块级即修好"，评审据此批准。控制者的运行证据推翻了它 ——
`seed.py:29-38` 从 `app.infrastructure.models` 导入 `AuditProject`/`CaseCategory`/
`RectificationTask`/`AuditRule`，而这四个名字一个都不在该模块里（models.py 只 11 个类）。
上提 import 只把"首个 helper 调用时 NameError"升级成"第 31 行 import 就 ImportError"，
`ruff check` 与 `compileall` 都绿，脚本却连模块都加载不了。数字绿 ≠ 东西是活的。

ruff 的 F821 只查静态未定义名、compileall 只查语法，二者都抓不到"import 了一个不存在的名字"
这种能过 lint、过编译却在运行期当场炸的形状。这里补上：对一份**点名清单**（真在役的脚本）用
`importlib` 从文件路径加载，断言**导入本身成功**。

判据刻意停在 import 级：它证明"这个模块自己的 import 能解析"，且不触碰任何数据库。
清单里每个文件的模块层只有 import / 常量 / `os.environ.setdefault` / `sys.path.insert`
加一句纯内存的 `_validate_registry()` 自证（ci_local.py），没有任何一处真跑子进程或连库 ——
（第 6 项 verify_backup.py 是 Phase 3 Task 6 加的：模块层只有 import/常量/dataclass/函数定义，
逐条同样受下面那条 AST 判据约束。）逐条用 AST 复核过（见 `test_scripts_have_no_module_level_side_effect`）。所以 import 级判据
足以抓到今天这个 ImportError，同时对 CI 便宜、对 `data/audit.db` 零风险（N71 哨兵不受扰）。

失败一律判 **red**，不用 `pytest.skip` 兜底：清单里一个文件不存在就是回归，必须响亮。
"""

from __future__ import annotations

import ast
import importlib.util
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"

# R34(b) 定案的**真在役**点名清单（seed.py 删除后不在列）。
# 每一项都能说出"谁跑它"：
#   ci_local.py              —— main-ci.yml 每个 job 都调 `python -X utf8 scripts/ci_local.py --job …`
#   prove_migration_paths.py —— CI integration-tests job 的 `Prove migration paths` 步骤
#   prove_pg_readiness.py    —— PG 就绪判据脚本（DEPLOYMENT / OPERATIONS 记录的入口）
#   check_hooks.py           —— 提交门禁"静默不在"的唯一探测器（N18/N88，运维 attests GATE ACTIVE）
#   verify_audit_chain.py    —— 审计链校验脚本（docs 记录的取证入口）
#   verify_backup.py         —— 备份可验证性的唯一判据（Phase 3 Task 6 / N22，OPERATIONS §11 记录的
#                                运维入口；模块层只有 import/常量/函数定义，不破坏本文件的副作用判据）
IN_SERVICE_SCRIPTS = [
    "ci_local.py",
    "prove_migration_paths.py",
    "prove_pg_readiness.py",
    "check_hooks.py",
    "verify_audit_chain.py",
    "verify_backup.py",
]


def _load_script(script_name: str):
    """从文件路径用 importlib 加载脚本模块，返回模块对象。

    模块层若抛 ImportError / NameError 等，会直接从这里冒出去 —— 这正是判据要抓的。
    与 seed.py 那个坑同源：模块不在 `sys.modules` 里注册时，`@dataclass(slots=True)` 之类的
    注解解析会拿到 None 而报无关的 AttributeError，所以照 importlib 文档的正规姿势先登记再 exec。
    """
    path = SCRIPTS_DIR / script_name
    assert path.exists(), f"在役脚本清单里的文件不见了：{path}（R34(b) 的清单不许静默缩水）"
    module_name = f"t5_importable_{path.stem}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    assert spec is not None and spec.loader is not None, f"无法为 {path} 构造 import spec"
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        sys.modules.pop(module_name, None)
    return module


@pytest.mark.parametrize("script_name", IN_SERVICE_SCRIPTS)
def test_in_service_script_is_importable(script_name: str) -> None:
    """点名清单里的每个在役脚本必须能加载 —— 抓 seed.py 那类'lint 干净但 import 就炸'。"""
    try:
        module = _load_script(script_name)
    except Exception as exc:  # 有意：清单里任一异常都判 red，故在此兜住后转 pytest.fail 点名成因
        pytest.fail(
            f"在役脚本 {script_name!r} 连模块导入都过不去（{type(exc).__name__}: {exc}）。"
            f"这正是 R34 推翻的那类：ruff/compileall 都绿，运行期当场炸。要么修 import、"
            f"要么把它从 R34(b) 清单删掉并说明谁不再跑它。"
        )
    assert hasattr(module, "__file__"), f"{script_name} 加载后没有 __file__，spec 加载不成立"


def test_scripts_have_no_module_level_side_effect() -> None:
    """守住'import 级判据不碰数据库'这条前提：清单脚本的模块层不许有连库/跑子进程的真动作。

    允许：docstring、import、常量赋值、函数/类定义、`sys.path.insert(...)`、
    `os.environ.setdefault(...)`、`os.chdir(...)`、`logging` 配置、纯内存的自证调用
    （如 ci_local 的 `_validate_registry()`）。
    禁止（出现即红）：`create_async_engine(...)` / `create_engine(...)` / `Session(...)` /
    `subprocess.run(...)` / `Popen(...)` / `requests.*(...)` —— 若哪天真要在模块层做这些，
    就该把它从清单里摘掉并写明理由，而不是让这条测试去连库。
    """
    forbidden_attr_names = {"run", "Popen", "get", "post"}
    for script_name in IN_SERVICE_SCRIPTS:
        path = SCRIPTS_DIR / script_name
        assert path.exists(), f"清单里的脚本不见了：{path}"
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in tree.body:
            if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Call):
                continue
            func = node.value.func
            callee = ""
            if isinstance(func, ast.Name):
                callee = func.id
            elif isinstance(func, ast.Attribute):
                callee = func.attr
            offender = None
            if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
                base = func.value.id
                if base == "subprocess" and func.attr in forbidden_attr_names:
                    offender = f"subprocess.{func.attr}"
                elif base == "requests" and func.attr in {"get", "post", "put", "delete"}:
                    offender = f"requests.{func.attr}"
                elif base in {"sqlalchemy"} and func.attr == "create_engine":
                    offender = f"sqlalchemy.{func.attr}"
            if callee in {"create_async_engine", "create_engine", "Session", "async_sessionmaker"}:
                offender = offender or callee
            assert offender is None, (
                f"{script_name}:{node.lineno} 模块层出现会连库/跑子进程的动作 {offender}；"
                f"import 级判据的前提被破坏 —— 把这个脚本从 R34(b) 清单里摘掉并说明谁跑它，"
                f"或把这段动作挪进函数体内。"
            )
