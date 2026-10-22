#!/usr/bin/env python
"""在役脚本的 import 级常驻判据（Phase 3 Task 5 修复轮 1 / 评审 R34 b，R35-4 加固）。

为什么这条判据必须存在：Task 5 主轮把 `scripts/seed.py` 的 28 条 F821 判成"真 NameError bug、
把模型 import 上提到模块级即修好"，评审据此批准。控制者的运行证据推翻了它 ——
`seed.py:29-38` 从 `app.infrastructure.models` 导入 `AuditProject`/`CaseCategory`/
`RectificationTask`/`AuditRule`，而这四个名字一个都不在该模块里（models.py 只 11 个类）。
上提 import 只把"首个 helper 调用时 NameError"升级成"第 31 行 import 就 ImportError"，
`ruff check` 与 `compileall` 都绿，脚本却连模块都加载不了。数字绿 ≠ 东西是活的。

ruff 的 F821 只查静态未定义名、compileall 只查语法，二者都抓不到"import 了一个不存在的名字"
这种能过 lint、过编译却在运行期当场炸的形状。这里补上：对一份**点名清单**（真在役的脚本）用
`importlib` 从文件路径加载，断言**导入本身成功**。

如实的边界（评审 R35 第 6 条，别高估这道栏）：它抓的是**模块层**解析不了的 import；
seed.py 原来那批 F821 是函数体内的名字，import 期不会失败 —— 那类是 ruff F821 抓的，
而 F821 之所以今天生效，是因为 `scripts/` 刚进门禁口径。两件事各守各的形状。

判据刻意停在 import 级：它证明"这个模块自己的 import 能解析"，且不触碰任何数据库。
清单里每个文件的模块层只有 import / 常量 / `os.environ.setdefault` / `sys.path.insert`
加一句纯内存的自证调用（如 ci_local 的 `_validate_registry()`）—— 这一条由
`test_scripts_have_no_module_level_side_effect` 用 AST 守着（R35-4 之后覆盖**所有**模块层语句种类，
不再只看裸表达式，否则 `_ENGINE = create_async_engine(...)` 这种模块层赋值会从判据眼下溜过去）。
失败一律判 **red**，不用 `pytest.skip` 兜底：清单里一个文件不存在就是回归，必须响亮。
"""

from __future__ import annotations

import ast
import importlib.util
import sys
from collections.abc import Iterator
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
#   verify_backup.py         —— 备份可验证性的唯一判据（Phase 3 Task 6 / N22，OPERATIONS §11 记录的运维入口）
#   hush_server.py           —— HUSH 服务生命周期（计划 Task 1）：被 scripts/run_human_journey.py 与
#                              frontend/e2e/global-setup.ts 同一份复用，模块层只有常量与函数定义
#   hush_client.py           —— HUSH 的 HTTP 客户端（计划 Task 3）：被 run_human_journey.py 唯一消费；
#                              `httpx.Client(...)` 在 `__init__` 里，模块层只有 import 与类定义
#   run_human_journey.py     —— HUSH 旅程执行器（计划 Task 2）：被 `python -X utf8 scripts/…` 与
#                              Playwright globalSetup（--serve-only）跑；模块层同样只有
#                              sys.path.insert + 常量 + Check 定义，起服务/发 HTTP 全在函数体内
IN_SERVICE_SCRIPTS = [
    "ci_local.py",
    "prove_migration_paths.py",
    "prove_pg_readiness.py",
    "check_hooks.py",
    "verify_audit_chain.py",
    "verify_backup.py",
    "hush_server.py",
    "hush_client.py",
    "run_human_journey.py",
]

#: F-23（HUSH Task 3 发现的空心判据，本轮修）：这一份必须是**手抄的字面量**。
#: 它原来写作 `frozenset(IN_SERVICE_SCRIPTS)` —— 从被测对象自己推出来，于是那条
#: "清单不许静默缩水"的断言是恒等式：把 `hush_server.py` 从上面那份清单里删掉，
#: 全文件 0 条红（本轮变异 M19 实测 `11 passed`）。一个写着却不抓的判据比没有判据更危险，
#: 这条正是 `test_the_detector_itself_catches_every_registered_shape` 那份"死配置"病的同族。
#: 摘项/加项现在都会在这里显形，逼人来把上面的注释一起改掉。
EXPECTED_IN_SERVICE_SCRIPTS = frozenset({
    "ci_local.py",
    "prove_migration_paths.py",
    "prove_pg_readiness.py",
    "check_hooks.py",
    "verify_audit_chain.py",
    "verify_backup.py",
    "hush_server.py",
    "hush_client.py",
    "run_human_journey.py",
})



def _load_script(script_name: str) -> object:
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


def test_in_service_list_is_what_we_think_it_is() -> None:
    """钉住清单内容（R35-4）：静默摘项与静默加项都必须在这里显形。"""
    assert frozenset(IN_SERVICE_SCRIPTS) == EXPECTED_IN_SERVICE_SCRIPTS, (
        "在役脚本清单被改了："
        f"少了 {sorted(EXPECTED_IN_SERVICE_SCRIPTS - set(IN_SERVICE_SCRIPTS))}，"
        f"多了 {sorted(set(IN_SERVICE_SCRIPTS) - EXPECTED_IN_SERVICE_SCRIPTS)}。"
        "摘项要说明谁不再跑它；加项要确认它模块层没有真动作（见下一条判据）。"
    )
    for script_name in IN_SERVICE_SCRIPTS:
        assert (SCRIPTS_DIR / script_name).exists(), f"清单里的 {script_name} 在磁盘上不存在"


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


# 模块层一旦出现这些名字，就说明"import 一下就会连库/起子进程"，
# 那会把本判据的前提（不碰数据库、不碰网络）破坏掉。
_FORBIDDEN_BARE = {
    "create_async_engine",
    "create_engine",
    "async_sessionmaker",
    "sessionmaker",
    "Session",
    "connect",
}
_FORBIDDEN_ATTR: dict[str, set[str]] = {
    "subprocess": {"run", "Popen", "call", "check_call", "check_output", "getoutput"},
    "requests": {"get", "post", "put", "delete", "patch", "Session"},
    "asyncpg": {"connect", "create_pool"},
    "sqlalchemy": {"create_engine"},
    "urllib": {"urlopen"},
    "urllib3": {"urlopen"},
    "socket": {"socket", "create_connection"},
    "os": {"system", "spawnl", "spawnv", "execv", "execve"},
    "sqlite3": {"connect"},
    "psycopg2": {"connect"},
    "psycopg": {"connect"},
    "httpx": {"get", "post", "Client"},
    "aiohttp": {"get", "post"},
}


def _callee_shape(call: ast.Call) -> str:
    """把 `a.b(...)` 收成 `a.b`，把 `b(...)` 收成 `b`；复杂表达式（下标、调用链）返回属性名。"""
    func = call.func
    parts: list[str] = []
    while isinstance(func, ast.Attribute):
        parts.append(func.attr)
        func = func.value
    if isinstance(func, ast.Name):
        parts.append(func.id)
    parts.reverse()
    return ".".join(parts)


def _module_level_calls(tree: ast.Module) -> Iterator[tuple[int, str]]:
    """yield 模块层（import 期真会执行的那部分）能到达的每一个调用。

    R35-4 修的就是这里：旧实现只看 `ast.Expr` 里的裸调用，于是
    `_ENGINE = create_async_engine(...)`、`if x: subprocess.run(...)`、`try: …` / `with …`
    里的动作全部从判据眼下溜过，而它 docstring 承诺的是"模块层不许有真动作"。
    函数体/类体仍然跳过 —— 那些在 import 期不执行（也正是 seed.py 那类 F821 的藏身处，
    由 ruff 负责，不属本判据）。
    """

    def walk(node: ast.AST) -> Iterator[tuple[int, str]]:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue  # 定义体在 import 期不执行
            if isinstance(child, ast.Call):
                shape = _callee_shape(child)
                if shape:
                    yield child.lineno, shape
            # 继续下钻：`Expr(Call)`、`Assign(value=Call)`、`if/try/with` 体里的调用都在这一条路上
            # （`ast.Expr` 的 child 就是它那个 Call，所以不必为裸表达式单开分支 —— 单开会重复报一次）
            yield from walk(child)

    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        yield from walk(stmt)


def _offender(shape: str) -> str | None:
    if "." not in shape:
        return shape if shape in _FORBIDDEN_BARE else None
    root, _, rest = shape.partition(".")
    attr = rest.rsplit(".", 1)[-1]
    return shape if attr in _FORBIDDEN_ATTR.get(root, set()) else None


def test_scripts_have_no_module_level_side_effect() -> None:
    """守住"import 级判据不碰数据库/网络"这条前提：清单脚本的模块层不许有真动作。

    允许：docstring、import、常量赋值、函数/类定义、`sys.path.insert(...)`、
    `os.environ.setdefault(...)`、纯内存的自证调用（如 ci_local 的 `_validate_registry()`）。
    禁止（出现即红）：连库、建会话、起子进程、发 HTTP 请求 —— 见 `_FORBIDDEN_*`。
    哪天真要在模块层做这些事，就把这个脚本从清单里摘掉并写明理由，而不是让这条测试去连库。
    """
    for script_name in IN_SERVICE_SCRIPTS:
        path = SCRIPTS_DIR / script_name
        assert path.exists(), f"清单里的脚本不见了：{path}"
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for lineno, shape in _module_level_calls(tree):
            offender = _offender(shape)
            assert offender is None, (
                f"{script_name}:{lineno} 模块层出现会连库/起子进程/发 HTTP 的动作 {offender}；"
                f"import 级判据的前提被破坏 —— 把它从 R34(b) 清单里摘掉并说明谁跑它，"
                f"或把这段动作挪进函数体内。"
            )


def test_the_detector_itself_catches_every_registered_shape() -> None:
    """判据的判据：登记在 `_FORBIDDEN_ATTR` 里的形状**必须真被抓到**（终审 M3）。

    旧探测器只走一层 Attribute，于是 `urllib.request.urlopen(...)` 被收成裸名 `urlopen`，
    再拿 `urlopen` 去配根 `urllib` —— 永远配不中，那行登记是死配置（评审探针实测 hits=[]）。
    一条写着却不抓的判据比没有判据更危险：它让下一个人以为网络动作已经被焊住了。
    """
    src = """
import urllib.request
ENGINE = create_engine("sqlite:///x.db")
if True:
    subprocess.run(["ls"])
resp = urllib.request.urlopen("http://169.254.169.254/latest/meta-data/")
try:
    CONN = sqlite3.connect("data/audit.db")
except Exception:
    pass
"""
    caught = {shape for _line, shape in _module_level_calls(ast.parse(src)) if _offender(shape)}
    assert caught == {
        "create_engine",
        "subprocess.run",
        "urllib.request.urlopen",
        "sqlite3.connect",
    }, caught

    benign = """
import sys
sys.path.insert(0, "x")
CONST = 1


def _f():
    import urllib.request
    urllib.request.urlopen("http://example.invalid")
"""
    assert [s for _l, s in _module_level_calls(ast.parse(benign)) if _offender(s)] == []
