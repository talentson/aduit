#!/usr/bin/env python
r"""一条命令给出"存量库能不能跑迁移"的四条路径证据（Phase 3 Task 1 / KNOWN_GAPS N74）.

为什么要有这个脚本：`docker-entrypoint.sh:14` 跑的是裸 `alembic upgrade head`，
"迁移失败即启动失败"本身是对的；但**任何被 dev 模式 `create_all` 碰过一次的库**
都永远跑不动它（`sqlite3.OperationalError: table audit_findings already exists`，exit 1），
于是那种库所在的容器起不来。尾部 4 个修订此前用裸 `op.create_table` 且零存在性守卫，
这个脚本钉住"修好之后"的四种形状：

    S 组 全新 SQLite     upgrade head → downgrade base → upgrade head → alembic check
    X 组 本仓开发库形状   data/audit.db 的**副本**：upgrade head → 全列 SELECT（R8）
                         → stamp --purge 强制重放（数 Running upgrade 行数，R9(i)）
                         → downgrade base → upgrade head → alembic check → 表数 → stamp
                         原件一个字节都不动（md5 首尾各算一次）
    T 组 运维目标库       --target-url 给了才判：upgrade head + 全列 SELECT（不 downgrade）
    P 组 PostgreSQL      自己 createdb 的一次性库上重复 S 组四步，跑完 dropdb

判据口径全部写成实测数字，不写"应该没问题"：
  * 每条路径的表数量沿用 `.github/workflows/main-ci.yml:319` 的下限 `>= 13`
    （那里数的是 `information_schema.tables` 里 `table_schema='public'` 且
    `table_name<>'alembic_version'` 的行数；SQLite 侧对应 `sqlite_master` 里
    排除 `alembic_version` 与 `sqlite_sequence` 的表数）。
  * `alembic check` 双引擎 exit 0 是 N72 的既有判据，本任务不许改变它。
  * **"重放到 head 之后模型全列查得动"是判据而不是观测**（修复轮 R8/R11）：
    `X` 组的 `sqlite_devshape:full_columns_select(R8)` 与 `T` 组的
    `target:full_columns_select(R8)` 都按修订文件自己声明的列清单去 `SELECT`，
    缺列即 FAIL。上一轮这条只写在"观测"里，于是 Issue 1 的证据不生效。

X 组判的是**本仓开发库的形状**（`data/audit.db` 的一次性副本），不是你运维的那个库；
要判你自己的库就给它 `--target-url`（T 组），那一组只对目标库做
`alembic upgrade head` + 全列 SELECT，**不跑 downgrade**（那是破坏性动作，不在"你的库
修好了吗"这个问题里）。修复轮 R10 之前这里写的是"判据作用于 <目标库>"，属于不实。

解释器与 scratch 目录（修复轮 R10：上一轮写死了 `.venv/Scripts/python.exe` 与
`C:/Users/admin/backups`，于是 `Dockerfile:91-100` 装出来的镜像（依赖在 `/usr/local`、
镜像里没有 `.venv`）照 DEPLOYMENT.md 那条命令跑必然 exit 4）：
  * 解释器 = `sys.executable`，可用 `--python` 或 `PROVE_MIG_PYTHON` 覆盖；
  * scratch = `PROVE_MIG_SCRATCH_DIR`，没给就用 `tempfile.gettempdir()`
    （Windows 上是 `%LOCALAPPDATA%\Temp`，POSIX 上是 `/tmp`，两边都绝对）；
  * 盘符那条陷阱只在 Windows 上判（POSIX 上 `/tmp/x.db` 是正当写法）。

退出码（与 `scripts/verify_audit_chain.py` / `scripts/prove_pg_readiness.py` 一样，
**三态必须可区分**，BLOCKED 绝不能被读成绿灯）：

    0 = 全部 PASS
    1 = 至少一项 FAIL（真出问题）
    3 = 没有 FAIL，但有 BLOCKED（缺东西，没验成 —— 不是绿灯）
    4 = 环境不满足：连 scratch 目录 / 解释器 / alembic.ini / SQLite 路径都不对
        （走退出码，不走 `SystemExit(1)`；清单照样铺出来打完整，不因为环境就跳过报告）

本机今天（2026-10-20）的真实结论：PG 实例是**故意停着的**（`C:\Users\admin\backups\pg17`，
5433 未监听），所以 P 组如实 BLOCKED、总退出码 3。PG 起来后加 `--allow-destructive`
才会真跑那四步。

Windows 陷阱（这条脚本存在的一半理由）：Windows 上 SQLite 库路径**必须写带盘符的绝对路径**。
`/tmp/x.sqlite` 会按当前盘解析，静默建出一个空库 → 四步全"绿"而什么都没验
（`sqlite+aiosqlite:///C:/Users/...` 才是这里要的写法）。本脚本因此在开头就把
scratch 目录与每个 SQLite 路径校验掉，不合格 exit 4 并点名是哪一个。

    .venv/Scripts/python.exe -X utf8 scripts/prove_migration_paths.py                    # 本机
    python scripts/prove_migration_paths.py                                               # 容器里（镜像无 .venv）
    .venv/Scripts/python.exe -X utf8 scripts/prove_migration_paths.py --allow-destructive # 加上 PG 四步
    .venv/Scripts/python.exe -X utf8 scripts/prove_migration_paths.py --target-url "<DATABASE_URL>"

库地址与口令只从环境变量或命令行取，脚本从不打印口令（`_mask_url`）。
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ALEMBIC_INI = REPO_ROOT / "alembic.ini"
DEV_DB = REPO_ROOT / "data" / "audit.db"
VERSIONS_DIR = REPO_ROOT / "alembic" / "versions"
HEAD = "2026_12_04_workbench_binding"
N74_HEAD = "2026_10_20_audit_seq_allocation"
# 尾部 4 个修订与各自的表。全列判据（R8）的清单**从修订文件自己读**（`_table_columns()`），
# 脚本里不重抄列名，否则"清单等于 create_table 全部列"这条裁定会变成另一个会过期的常量。
TRAILING: tuple[tuple[str, str], ...] = (
    ("2026_10_18_audit_trust_tables", "audit_findings"),
    ("2026_10_18_audit_events_chain", "audit_events"),
    ("2026_10_20_bid_review_artifacts", "bid_review_artifacts"),
    ("2026_10_20_audit_seq_allocation", "audit_seq_counter"),
)
PRE_TRAILING = "2026_07_26_project_audit_type"  # 第一个尾部修订的 down_revision

EXIT_ALL_PASS = 0
EXIT_FAIL = 1
EXIT_BLOCKED = 3
EXIT_NO_TARGET = 4

# 表数量下限的出处：.github/workflows/main-ci.yml:319（`test "$n" -ge 13`）。
MIN_DOMAIN_TABLES = 13

# Settings() 在 DEFAULT_ADMIN_PASSWORD 缺失时会生成随机口令并写
# data/.generated_admin_password（N57(b)）——本脚本拉起的 alembic 子进程会构造 Settings，
# 所以这句占位必须在任何子进程之前生效。本脚本从不登录，这个值不可能是凭据；
# 运维若已设了真值则原样保留、绝不覆盖（口径同 prove_pg_readiness.py:103-108）。
_ADMIN_PASSWORD_ENV = "DEFAULT_ADMIN_PASSWORD"
_ADMIN_PASSWORD_PLACEHOLDER = "prove-migration-paths-placeholder-not-a-credential"
os.environ.setdefault(_ADMIN_PASSWORD_ENV, _ADMIN_PASSWORD_PLACEHOLDER)


class EnvError(RuntimeError):
    """环境不满足 → 退出码 4。

    上一轮这里是 `raise SystemExit(文案)`，而带字符串参数的 `SystemExit` 退出码是 **1**
    —— 与本脚本自己的契约（1 = 有 FAIL）撞车，还会把清单拦腰截断。改成受控异常之后
    `_run()` 照样把整张清单铺完再返回 4（R11）。
    """


# scratch 目录：只用来放一次性 SQLite 库，**绝不写 data/audit.db**。
# 默认值两边都要能用（修复轮 R10）：上一轮写死 `C:/Users/admin/backups`，在容器/POSIX 上
# 不是绝对路径，`_resolve_scratch()` 第一句就 exit 4，于是 DEPLOYMENT.md 教的命令跑不起来。
_DEFAULT_SCRATCH = Path(tempfile.gettempdir())
_PG_START_HINT = (
    "起本机 PG 实例（docs/OPERATIONS.md 8.2，端口 5433、只绑 127.0.0.1）：\n"
    "    cd /c/Users/admin/backups/pg17 && "
    "./pgsql/bin/pg_ctl.exe -D data -o \"-p 5433 -c listen_addresses=127.0.0.1\" "
    "-l pg.log -w -t 30 start < /dev/null\n"
    "然后给一次性库：\n"
    "    export PROVE_MIG_PG_URL=\"postgresql+asyncpg://audit_test:"
    "$(tr -d '\\r\\n' < /c/Users/admin/backups/pg17/pgpass)@127.0.0.1:5433/_p3_t1_pg_scratch\""
)

# ── 清单完整性（口径照抄 prove_pg_readiness.py:171-209 的那套）──
# 本脚本的结论只有在"每一项都出现在输出里"时才可读：跑不到的显式铺成 BLOCKED，
# 多余/未登记的名字点名。名字必须与代码里 Check(...) 的字面值一一对应。
LEDGER_CHECK_NAME = "check_ledger_complete(项数不许变少)"
DECLARED_CHECKS: tuple[str, ...] = (
    # 前置：唯一 head（`alembic heads` 不跑 env.py，所以它同时是"版本文件里不许有
    # 跨模块 import"的回归探针 —— Phase 3 Task 1 的共享模块退路就是这么定的）。
    "head_is_single(alembic heads)",
    # S 全新 SQLite 四步 + 表数
    "sqlite_fresh:upgrade_head#1",
    "sqlite_fresh:downgrade_base",
    "sqlite_fresh:upgrade_head#2",
    "sqlite_fresh:check(N72)",
    f"sqlite_fresh:table_count>={MIN_DOMAIN_TABLES}(main-ci.yml:319)",
    # X 本仓开发库形状（data/audit.db 的副本，N74 本尊）。**名字里就写清它判的是谁**：
    # 上一轮叫 sqlite_shaped:* 却在 DEPLOYMENT 里被读成"判运维的库"，R10 收回这个宣称。
    "sqlite_devshape:upgrade_head#1(N74)",
    "sqlite_devshape:full_columns_select(R8)",
    "sqlite_devshape:forced_replay_runs_revisions(R9)",
    "sqlite_devshape:downgrade_base",
    "sqlite_devshape:upgrade_head#3",
    "sqlite_devshape:check(N72)",
    f"sqlite_devshape:table_count>={MIN_DOMAIN_TABLES}(main-ci.yml:319)",
    "sqlite_devshape:stamp_is_single_head",
    # T 运维目标库（--target-url / PROVE_MIG_TARGET_URL 给了才判，否则整组 BLOCKED）
    "target:upgrade_head(N74)",
    "target:full_columns_select(R8)",
    # P PG 四步（连不上时整组 BLOCKED，绝不读成通过）
    "pg_reachable",
    "pg_fresh:upgrade_head#1",
    "pg_fresh:downgrade_base",
    "pg_fresh:upgrade_head#2",
    "pg_fresh:check(N72)",
    f"pg_fresh:table_count>={MIN_DOMAIN_TABLES}(main-ci.yml:319)",
    "pg_fresh:stamp_is_single_head",
    # 元判据自身
    LEDGER_CHECK_NAME,
)


@dataclass
class Check:
    """一项证据。`status` 三态：PASS / FAIL / BLOCKED，绝不允许 skip 被读成通过。"""

    name: str
    status: str = "BLOCKED"
    detail: str = ""
    command: str = ""
    hints: list[str] = field(default_factory=list)


def _mask_url(url: str) -> str:
    """库地址可以打印，里面的口令不行；SQLite 串没有口令，原样打印才方便复制去复现。

    `# noqa: BLE001` 的三处（本函数与两个 async 读数口）都必须把异常名带出去 ——
    `_exit_check` 承诺"FAIL 必须能自己解释自己"（R11），上一轮这里丢掉了 exc。
    """
    if url.startswith("sqlite"):
        return url
    try:
        from sqlalchemy.engine.url import make_url

        return make_url(url).render_as_string(hide_password=True)
    except Exception as exc:  # noqa: BLE001 - 拼不出合法 URL 时宁可整体不打，也不能漏口令
        return f"<redacted:{type(exc).__name__}>"


def _tail(proc: subprocess.CompletedProcess[str], n: int = 900) -> str:
    text = (proc.stdout or "") + (proc.stderr or "")
    return text[-n:].replace("\n", " ⏎ ")


def _running_count(proc: subprocess.CompletedProcess[str], direction: str) -> int:
    """alembic 真正跑了几条修订。

    `INFO [alembic.runtime.migration] Running upgrade …` 写在 **stderr**
    （Phase 3 Task 1 复测教训：只数 stdout 得到 0，判据于是自己空过 —— R9 数法修正）。
    """
    text = (proc.stdout or "") + (proc.stderr or "")
    return len(re.findall(rf"Running {direction} ", text))


def _interpreter() -> str:
    """解释器 = 跑本脚本的这个 python（`sys.executable`），可用 `--python`/`PROVE_MIG_PYTHON` 覆盖。

    上一轮写死 `.venv/Scripts/python.exe`：`Dockerfile:35/:88` 把依赖装进 `/usr/local`，
    `:91-100` 只 copy app/scripts/alembic，镜像里**没有 .venv**，于是 DEPLOYMENT.md 教的
    那条命令必然 exit 4（R10）。
    """
    return _INTERPRETER["path"] or sys.executable


# main() 里按 --python / PROVE_MIG_PYTHON 覆盖；空则用 sys.executable。
_INTERPRETER: dict[str, str] = {"path": ""}


def _alembic_cmd(url: str, args: Sequence[str]) -> str:
    py = _interpreter()
    shown = Path(py).name or py
    return f'DATABASE_URL="{_mask_url(url)}" {shown} -X utf8 -m alembic {" ".join(args)}'


def _run_alembic(url: str, args: Sequence[str], timeout: int = 900) -> subprocess.CompletedProcess[str]:
    """跑一条 alembic 命令。env 一律**显式传**（继承 + 覆盖 DATABASE_URL），不靠进程里已导出的值。"""
    env = dict(os.environ)
    env["DATABASE_URL"] = url
    env["PYTHONUTF8"] = "1"
    cmd = [_interpreter(), "-X", "utf8", "-m", "alembic", *args]
    return subprocess.run(
        cmd, cwd=str(REPO_ROOT), env=env, capture_output=True, text=True, encoding="utf-8", timeout=timeout
    )


def _exit_check(name: str, url: str, args: Sequence[str], proc: subprocess.CompletedProcess[str]) -> Check:
    """exit 0 = PASS；非 0 = FAIL 并把输出尾部带上（FAIL 必须能自己解释自己）。"""
    if proc.returncode == 0:
        extra = ""
        if args[:1] == ("check",):
            extra = " / " + (
                "No new upgrade operations detected."
                if "No new upgrade" in ((proc.stdout or "") + (proc.stderr or ""))
                else "?"
            )
        return Check(name, "PASS", f"exit 0{extra}", _alembic_cmd(url, args))
    return Check(
        name,
        "FAIL",
        f"exit {proc.returncode}：{_tail(proc)}",
        _alembic_cmd(url, args),
        ["守卫被改坏了，或者这个形状本就该红 —— 先读输出尾部的异常名。"],
    )


def _revision_columns(revision: str) -> list[str]:
    """该修订自己声明的全部列：直接调版本文件的 `_table_columns()`（列定义的唯一一份）。

    读不出来就抛 —— 宁可脚本 FAIL 也不许"清单空了所以全列判据自动通过"（空过的判据
    比没有判据更危险，这是 Phase 2/3 反复抓到同一族的原因）。
    """
    path = VERSIONS_DIR / f"{revision}.py"
    spec = importlib.util.spec_from_file_location(f"_prove_rev_{revision}", path)
    if spec is None or spec.loader is None:
        raise EnvError(f"读不出修订文件 {path}（全列判据没有基准）")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    factory = getattr(mod, "_table_columns", None)
    if factory is None:
        raise EnvError(f"{path.name} 没有 _table_columns()：列定义不再是唯一一份，R8 的口径失守")
    names = [str(c.name) for c in factory()]
    if len(names) < 2:
        raise EnvError(f"{path.name} 的 _table_columns() 只给出 {names}：基准不成立")
    return names


def _select_full_columns(db: Path) -> list[str]:
    """SQLite 副本：按修订声明的全列逐表 SELECT，返回逐条问题文案（空列表 = 全查得动）。"""
    problems: list[str] = []
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        for revision, table in TRAILING:
            cols = _revision_columns(revision)
            try:
                # 列名不加引号：SQLite 会把库里不存在的 `"列名"` 当字符串字面量收下，
                # 于是 SELECT 假成功、判据空过（修复轮实测踩过）。裸名才复现真实报错。
                con.execute(f"select {', '.join(cols)} from {table}").fetchall()
            except sqlite3.Error as exc:
                problems.append(f"{revision}→{table} 查 {cols} 失败：{type(exc).__name__}: {exc}")
    finally:
        con.close()
    return problems


def _sqlite_url(db: Path) -> str:
    """绝对路径；Windows 上还必须有盘符（模块 docstring 的那条假绿陷阱）。

    盘符那条只在 Windows 判：POSIX 上 `/tmp/x.db` 是正当写法，上一轮无条件要求盘符，
    等于在容器里自己把自己判死（R10）。
    """
    posix = db.as_posix()
    if not db.is_absolute():
        raise EnvError(f"SQLite 路径不是绝对路径，会按当前工作目录解析出空库→假绿：{posix}")
    if os.name == "nt" and not re.match(r"^[A-Za-z]:/", posix):
        raise EnvError(f"Windows 上 SQLite 路径没有盘符，会按当前盘解析出空库→假绿：{posix}")
    return f"sqlite+aiosqlite:///{posix}"


def _sqlite_table_count(db: Path) -> int | None:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "select name from sqlite_master where type='table' "
            "and name<>'alembic_version' and name<>'sqlite_sequence'"
        ).fetchall()
        return len(rows)
    except sqlite3.Error:
        return None
    finally:
        con.close()


def _sqlite_versions(db: Path) -> list[str]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        return sorted(r[0] for r in con.execute("select version_num from alembic_version"))
    except sqlite3.Error:
        return []
    finally:
        con.close()


def _table_count_check(name: str, count: int | None, how: str, why_unreadable: str = "") -> Check:
    if count is None:
        return Check(
            name,
            "FAIL",
            f"读不到表数量（库不存在或表清单查询失败）—— 这不是 0 张的借口{why_unreadable}",
            how,
        )
    ok = count >= MIN_DOMAIN_TABLES
    return Check(
        name,
        "PASS" if ok else "FAIL",
        f"实测 {count} 张（判据 >= {MIN_DOMAIN_TABLES}，出处 .github/workflows/main-ci.yml:319；"
        f"不含 alembic_version/sqlite_sequence）",
        how,
    )


# ── S 组：全新 SQLite ────────────────────────────────────────────────────
def _group_sqlite_fresh(scratch: Path) -> list[Check]:
    db = scratch / "_p3_t1_fresh.db"
    db.unlink(missing_ok=True)
    url = _sqlite_url(db)
    out: list[Check] = []
    for name, argv in (
        ("sqlite_fresh:upgrade_head#1", ("upgrade", "head")),
        ("sqlite_fresh:downgrade_base", ("downgrade", "base")),
        ("sqlite_fresh:upgrade_head#2", ("upgrade", "head")),
        ("sqlite_fresh:check(N72)", ("check",)),
    ):
        out.append(_exit_check(name, url, argv, _run_alembic(url, argv)))
    out.append(
        _table_count_check(
            f"sqlite_fresh:table_count>={MIN_DOMAIN_TABLES}(main-ci.yml:319)",
            _sqlite_table_count(db),
            f"sqlite3 只读 {db.as_posix()} 的 sqlite_master",
        )
    )
    return out


# ── X 组：本仓开发库的形状（N74 本尊；判的是 data/audit.db 的副本，不是运维的库）──
N74_REPAIR_COLUMNS = ("reviewed_by", "reviewed_at")


def _descend_to_n74_shape(db: Path, url: str) -> tuple[list[str], int]:
    """把 X 组的副本降回 R21 真修**之前**的形状：表在、缺那两列、版本号落在尾部之前。

    为什么必须降（终审 C-1 同族的另一半）：2026-10-21 把开发库真修之后，"拷一份再 upgrade head"
    跑的是 **0 条修订**，R8 的补列路一次也走不到 —— 那种副本上删掉 `ensure_columns` 调用，
    X 组照样全 PASS。降不动就报问题文案，由调用方判 FAIL，**绝不许悄悄退回"跑 0 条"继续念绿**。
    """
    problems: list[str] = []
    con = sqlite3.connect(db)
    try:
        tables = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
        if "audit_findings" not in tables:
            return (["副本里没有 audit_findings，不是 N74 的形状（补列路无从被验）"], 0)
        present = {r[1] for r in con.execute('PRAGMA table_info("audit_findings")')}
        for col in N74_REPAIR_COLUMNS:
            if col in present:
                con.execute(f"ALTER TABLE audit_findings DROP COLUMN {col}")
        con.commit()
        after = {r[1] for r in con.execute('PRAGMA table_info("audit_findings")')}
    finally:
        con.close()
    still = [c for c in N74_REPAIR_COLUMNS if c in after]
    if still:
        problems.append(f"drop 之后 audit_findings 仍有 {still}：补列路不会被走到")
    stamp = _run_alembic(url, ("stamp", "--purge", PRE_TRAILING))
    if stamp.returncode != 0:
        problems.append(f"stamp 回 {PRE_TRAILING} 失败：exit {stamp.returncode}，{_tail(stamp)}")
    return (problems, 0 if problems else len(N74_REPAIR_COLUMNS))


def _group_sqlite_devshape(scratch: Path, obs: dict[str, str]) -> list[Check]:
    names = (
        "sqlite_devshape:upgrade_head#1(N74)",
        "sqlite_devshape:full_columns_select(R8)",
        "sqlite_devshape:forced_replay_runs_revisions(R9)",
        "sqlite_devshape:downgrade_base",
        "sqlite_devshape:upgrade_head#3",
        "sqlite_devshape:check(N72)",
        f"sqlite_devshape:table_count>={MIN_DOMAIN_TABLES}(main-ci.yml:319)",
        "sqlite_devshape:stamp_is_single_head",
    )
    if not DEV_DB.exists():
        reason = "本机没有 data/audit.db，拿不到 N74 说的真实形状（未验证，不等于通过）"
        return [Check(n, "BLOCKED", reason, "（未执行）") for n in names]

    db = scratch / "_p3_t1_devshape.db"
    db.unlink(missing_ok=True)
    shutil.copy2(DEV_DB, db)
    url = _sqlite_url(db)
    obs["副本源"] = (
        f"data/audit.db 的副本 → {db.as_posix()}；原件 md5 见 obs['data/audit.db md5']，本脚本全程只读原件"
    )
    out: list[Check] = []
    descend_problems, dropped_cols = _descend_to_n74_shape(db, url)
    obs["X 组副本降级(N74 形状)"] = (
        f"drop 掉 {dropped_cols} 列并 stamp 回 {PRE_TRAILING}"
        if not descend_problems
        else "降级不成：" + "；".join(descend_problems)
    )
    first = _run_alembic(url, ("upgrade", N74_HEAD))
    ran_first = _running_count(first, "upgrade")
    check_first = _exit_check(names[0], url, ("upgrade", N74_HEAD), first)
    if check_first.status == "PASS" and (descend_problems or ran_first == 0):
        cause = "；".join(descend_problems) if descend_problems else (
            "upgrade head 跑 0 条修订 —— 副本没停在尾部之前，R8 的补列路一次也没被走到（判据空过）"
        )
        check_first = Check(
            names[0],
            "FAIL",
            f"exit 0 但**没验到东西**：{cause}",
            _alembic_cmd(url, ("upgrade", N74_HEAD)),
            ["这条判据的存在理由就是补列路（R8）：测不到它就必须红，不能念绿。"],
        )
    out.append(check_first)
    obs["副本 upgrade head#1 跑过的修订"] = (
        f"Running upgrade {_running_count(first, 'upgrade')} 条（stdout+stderr 合数，只数 stdout 会得 0）"
    )

    # R8 的判据（上一轮这里只是"观测"，所以 Issue 1 的证据不生效 —— R11 把它升成判据）。
    problems = _select_full_columns(db)
    out.append(
        Check(
            names[1],
            "PASS" if not problems else "FAIL",
            "重放到 head 后，4 个尾部修订自己声明的全列逐表 SELECT 全部查得动"
            if not problems
            else "；".join(problems),
            f"sqlite3 只读 {db.as_posix()}：select <修订声明的全部列> from <每张表>",
            []
            if not problems
            else [
                "守卫只跳过建表、没补列（R8）：这种库能启动迁移却在运行时 500 —— "
                "`app/api/findings.py:203` 与报告生成读的就是这几列。",
            ],
        )
    )

    # 观测（不参与退出码）：**只补跑、不重建**的库里 `alembic check` 仍然非 0。
    # 那些漂移是 create_all 塑形留下的历史账（projects/users/knowledge_items/outbox_messages
    # 等一堆模型里 index=True 而库里没有的索引），与守卫无关，也不属于 N74 的判据 ——
    # N72 的双引擎 check exit 0 是对"由迁移建出来的库"讲的，所以上面第 6 项跑在
    # downgrade/upgrade 之后。计数口径用 `Detected ` 行数：**不要**数 add_column/add_index
    # 子串，alembic 把每条提议同时打在 Detected 行与末行汇总里，子串命中永远是它的 2 倍
    # （修复轮实测 42 = 2×21；旧台账那个 23 是补列之前的真实提议数 = 21 + audit_findings 的
    # reviewed_by/reviewed_at 两条，现在由 add_column 真的补上了，见 N74 行）。
    probe = _run_alembic(url, ("check",))
    probe_out = (probe.stdout or "") + (probe.stderr or "")
    proposals = len(re.findall(r"Detected ", probe_out))
    tokens = sum(probe_out.count(k) for k in ("add_column", "add_index", "modify_"))
    obs["副本只补跑不重建时的 alembic check"] = (
        f"rc={probe.returncode}（非零即「检出漂移」；alembic 这里给的是 sys.exit(-1)，"
        f"Windows 子进程读成 4294967295）、Detected 行数 {proposals} 处提议"
        f"（同一批的 add_column/add_index/modify_ 子串命中 {tokens} = 2×{proposals}，"
        "alembic 把每条提议回显两遍，别再拿子串计数当「处」）"
        " —— 这些是 create_all 时代别的表的账，守卫没掩盖它也没义务补"
    )

    # R9(i)：`stamp --purge <尾部前一个修订>` 后强制重跑尾部 4 条 —— 必须**真有修订跑过**。
    # 这条同时杀掉播种的行级守卫（此时 audit_seq_counter 那一行已在，删探测就撞主键）。
    stamp = _run_alembic(url, ("stamp", "--purge", PRE_TRAILING))
    again = _run_alembic(url, ("upgrade", N74_HEAD))
    ran = _running_count(again, "upgrade")
    seeded: object = None
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            seeded = [str(r[0]) for r in con.execute("select name from audit_seq_counter")]
        finally:
            con.close()
    except sqlite3.Error as exc:
        seeded = f"读失败 {type(exc).__name__}: {exc}"
    ok = stamp.returncode == 0 and again.returncode == 0 and ran == len(TRAILING)
    out.append(
        Check(
            names[2],
            "PASS" if ok else "FAIL",
            f"stamp --purge {PRE_TRAILING} → upgrade {N74_HEAD}：rc {again.returncode}、"
            f"Running upgrade {ran} 条（期望 {len(TRAILING)}）、audit_seq_counter 行 {seeded}"
            if ok
            else f"stamp rc={stamp.returncode} / upgrade rc={again.returncode} / "
            f"Running upgrade {ran} 条（期望 {len(TRAILING)}）/ 行 {seeded}：{_tail(again)}",
            _alembic_cmd(url, ("stamp", "--purge", PRE_TRAILING)) + " && " + _alembic_cmd(url, ("upgrade", N74_HEAD)),
            []
            if ok
            else [
                "Running 行数为 0 = 守卫从没被走到（判据空过，R9）；"
                "rc 非 0 且报 UNIQUE constraint failed: audit_seq_counter.name = "
                "`2026_10_20_audit_seq_allocation` 的播种行级探测被人删了（R11）。",
            ],
        )
    )

    for name, argv in (
        (names[3], ("downgrade", "base")),
        (names[4], ("upgrade", "head")),
        (names[5], ("check",)),
    ):
        out.append(_exit_check(name, url, argv, _run_alembic(url, argv)))
    out.append(
        _table_count_check(
            names[6],
            _sqlite_table_count(db),
            f"sqlite3 只读 {db.as_posix()} 的 sqlite_master（副本）",
        )
    )
    stamp_now = _sqlite_versions(db)
    ok = stamp_now == [HEAD]
    out.append(
        Check(
            names[7],
            "PASS" if ok else "FAIL",
            f"alembic_version = {stamp_now}，期望 [{HEAD!r}]（唯一 head）",
            f"sqlite3 只读 {db.as_posix()}：select version_num from alembic_version",
            []
            if ok
            else ["库里 stamp 不是唯一 head —— 要么有分支/多 head，要么 upgrade 没跑到尾（N74）。"],
        )
    )
    return out


# ── T 组：运维给的目标库（--target-url 才是"你的库修好了吗"的那条判据）───────────
def _group_target(args: argparse.Namespace, obs: dict[str, str]) -> list[Check]:
    names = ("target:upgrade_head(N74)", "target:full_columns_select(R8)")
    url = args.target_url
    if not url:
        reason = (
            "没给 --target-url / PROVE_MIG_TARGET_URL —— 本组判的才是**你那个库**；"
            "没给就没有结论，不许拿 X 组（本仓开发库形状的副本）当成"
            "\"运维的库已修好\"（修复轮 R10 收回的正是这个宣称）"
        )
        return [Check(n, "BLOCKED", reason, f'DATABASE_URL="<目标库>" {Path(_interpreter()).name} scripts/prove_migration_paths.py --target-url "<目标库>"') for n in names]
    up = _run_alembic(url, ("upgrade", "head"))
    out = [_exit_check(names[0], url, ("upgrade", "head"), up)]
    if up.returncode != 0:
        out.append(Check(names[1], "BLOCKED", f"前置 {names[0]} 是 FAIL，全列没得判", "（未执行）"))
        return out
    problems = _target_select_full_columns(url)
    out.append(
        Check(
            names[1],
            "PASS" if not problems else "FAIL",
            "目标库升到 head 后，4 个尾部修订声明的全列逐表 SELECT 全部查得动"
            if not problems
            else "；".join(problems),
            f'alembic -x url … upgrade head 后按修订清单 select 全列（{"+".join(t for _, t in TRAILING)}）',
            []
            if not problems
            else ["补列路径（ensure_columns/add_column）没起作用，或库里已有行又缺 NOT NULL 列 —— 读上面的异常名。"],
        )
    )
    obs["T 组目标库"] = _mask_url(url) + "（只 upgrade head + 只读 SELECT，从不 downgrade 目标库）"
    return out


def _target_select_full_columns(url: str) -> list[str]:
    """任意引擎（`sqlite+aiosqlite` / `postgresql+asyncpg`）按修订清单逐表 SELECT 全列。

    返回问题文案列表（空 = 全查得动）。异常名一律带出来：`_exit_check` 承诺过
    "FAIL 必须能自己解释自己"（R11），上一轮两处 `except Exception: return None/[]`
    把异常对象丢了，读的人只能看到"读不到表数量"这一句无主的文案。
    """
    import asyncio

    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    async def _go() -> list[str]:
        problems: list[str] = []
        engine = create_async_engine(url)
        try:
            async with engine.connect() as conn:
                for revision, table in TRAILING:
                    cols = _revision_columns(revision)
                    try:
                        await conn.execute(text(f"select {', '.join(cols)} from {table}"))
                    except Exception as exc:  # noqa: BLE001 - 异常名要进 FAIL 文案，不能吞
                        await conn.rollback()  # PG：语句失败后事务中止，不回滚就判不了下一张表
                        problems.append(f"{revision}→{table} 查 {cols} 失败：{type(exc).__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001 - 连不上也是结论，异常名就是结论的一部分
            problems.append(f"连不上目标库/建引擎失败：{type(exc).__name__}: {exc}")
        finally:
            await engine.dispose()
        return problems

    return asyncio.run(_go())


# ── P 组：PostgreSQL ─────────────────────────────────────────────────────
def _parse_pg(url: str) -> tuple[str, int]:
    from sqlalchemy.engine.url import make_url

    u = make_url(url)
    host = str(u.host or "127.0.0.1")
    port = int(u.port or 5432)
    return host, port


def _pg_names() -> tuple[str, ...]:
    return (
        "pg_fresh:upgrade_head#1",
        "pg_fresh:downgrade_base",
        "pg_fresh:upgrade_head#2",
        "pg_fresh:check(N72)",
        f"pg_fresh:table_count>={MIN_DOMAIN_TABLES}(main-ci.yml:319)",
        "pg_fresh:stamp_is_single_head",
    )


def _pg_blocked(reason: str, command: str) -> list[Check]:
    """整组 PG 一律 BLOCKED 并写明缺什么 —— 不许读成通过（这是本任务接受的结局）。"""
    out = [Check("pg_reachable", "BLOCKED", reason, command, [_PG_START_HINT])]
    out.extend(Check(n, "BLOCKED", f"前置 pg_reachable 是 BLOCKED：{reason}", "（未执行）") for n in _pg_names())
    return out


def _pg_asyncpg_pg_count(url: str) -> tuple[int | None, str]:
    """public 下由迁移建出的表数（判据同 main-ci.yml:319 的那条 SQL）。

    读不到时把异常名一起返回（R11）：`(None, "OperationalError: …")` 才解释得了自己，
    上一轮的裸 `return None` 只留下"读不到表数量"一句无主文案。
    """
    import asyncio

    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    async def _go() -> tuple[int | None, str]:
        engine = create_async_engine(url, poolclass=None)  # type: ignore[call-arg]
        try:
            async with engine.connect() as conn:
                rows = (
                    await conn.execute(
                        text(
                            "select table_name from information_schema.tables "
                            "where table_schema='public' and table_name<>'alembic_version'"
                        )
                    )
                ).fetchall()
                return len(rows), ""
        except Exception as exc:  # noqa: BLE001 - 异常名就是结论的一部分，但绝不吞成"通过"
            return None, f"{type(exc).__name__}: {exc}"
        finally:
            await engine.dispose()

    return asyncio.run(_go())


def _pg_asyncpg_stamp(url: str) -> tuple[list[str], str]:
    """alembic_version 的内容；读不到时同样带上异常名（R11）。"""
    import asyncio

    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    async def _go() -> tuple[list[str], str]:
        engine = create_async_engine(url)
        try:
            async with engine.connect() as conn:
                rows = (await conn.execute(text("select version_num from alembic_version"))).fetchall()
                return sorted(str(r[0]) for r in rows), ""
        except Exception as exc:  # noqa: BLE001 - 异常名就是结论的一部分，但绝不吞成"通过"
            return [], f"{type(exc).__name__}: {exc}"
        finally:
            await engine.dispose()

    return asyncio.run(_go())


def _run_psql(pg_url: str, dbname: str, sql: str) -> subprocess.CompletedProcess[str]:
    """用 psql 建/删一次性库。口令只走 PGPASSWORD 环境变量，从不出现在命令行上。"""
    from sqlalchemy.engine.url import make_url

    u = make_url(pg_url)
    env = dict(os.environ)
    env.update(
        {
            "PGHOST": str(u.host or "127.0.0.1"),
            "PGPORT": str(int(u.port or 5432)),
            "PGUSER": str(u.username or ""),
            "PGPASSWORD": str(u.password or ""),
        }
    )
    exe = shutil.which("psql.exe") or shutil.which("psql")
    if exe is None:
        # R22 / N89：上一版这里写 `... or "psql"`，等于"找不到也照样调用"，
        # 于是 subprocess 抛 FileNotFoundError —— 它不是 EnvError，会一路穿出 P 组，
        # 在 `_assemble_ledger` 之前把进程打死：输出退化成 traceback + 退出码 1（= FAIL），
        # 而"清单上声明过的项必须逐条出现、跑不到要铺成 BLOCKED"那套保证整个被绕过。
        # 判据脚本不许用崩溃来表达"缺东西"。
        raise EnvError(
            "PATH 里找不到 psql/psql.exe：P 组的建库/删库无法表达。"
            "这一组该是 BLOCKED（缺什么已点名），不是 traceback（N89）。"
        )
    return subprocess.run(
        [exe, "-w", "-h", env["PGHOST"], "-p", env["PGPORT"], "-U", env["PGUSER"], "-d", dbname, "-v",
         "ON_ERROR_STOP=1", "-c", sql],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=180,
    )


def _group_pg(args: argparse.Namespace, obs: dict[str, str]) -> list[Check]:
    pg_url = args.pg_url or ""
    if not pg_url:
        # 没给连接串也要把**真因**量出来，而不是把"没给串"当成终点：本机 PG 的形状是
        # `C:\Users\admin\backups\pg17` 的便携实例只听 127.0.0.1:5433，今天它是停着的。
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        probe.settimeout(3.0)
        try:
            probe.connect(("127.0.0.1", 5433))
            listening = True
        except OSError:
            listening = False
        finally:
            probe.close()
        obs["PG 默认端口探测"] = f"127.0.0.1:5433 {'开着' if listening else '没在监听'}"
        return _pg_blocked(
            "没给 PG 连接串（PROVE_MIG_PG_URL / PROVE_PG_DATABASE_URL 都没设），"
            "且默认 127.0.0.1:5433 "
            + ("开着 —— 补上连接串就能验这一组" if listening else "也没在监听 —— 缺的是 "
               "`C:\\Users\\admin\\backups\\pg17` 那个服务/监听（本机今天是故意停着的）"),
            "export PROVE_MIG_PG_URL=\"postgresql+asyncpg://…@127.0.0.1:5433/<一次性库>\"",
        )
    if not pg_url.startswith("postgresql+asyncpg://"):
        return _pg_blocked(
            f"给的不是 postgresql+asyncpg:// 前缀（app/core/config.py 的白名单）：{_mask_url(pg_url)}",
            "把连接串改成 postgresql+asyncpg://…",
        )
    try:
        host, port = _parse_pg(pg_url)
    except Exception as exc:  # noqa: BLE001
        return _pg_blocked(f"连接串解析不了：{type(exc).__name__}: {exc}", _mask_url(pg_url))

    try:
        with socket.create_connection((host, port), timeout=3.0):
            pass
    except OSError as exc:
        return _pg_blocked(
            f"连不上 {host}:{port}（{type(exc).__name__}: {exc}）—— 本机 PG 实例今天是**故意停着的**，"
            "这一组因此没有实测结论",
            f"socket.connect(({host!r}, {port}))",
        )

    reach = Check(
        "pg_reachable",
        "PASS",
        f"TCP {host}:{port} 连得上",
        f"socket.connect(({host!r}, {port}))",
    )
    if not args.allow_destructive:
        blocked = [reach]
        blocked.extend(
            Check(
                n,
                "BLOCKED",
                "四步会 drop 目标库的 schema，需要 --allow-destructive（口径同 prove_pg_readiness.py）",
                "（未执行）",
            )
            for n in _pg_names()
        )
        return blocked

    names = _pg_names()
    scratch_db = args.pg_scratch_db
    # **先 DROP 再 CREATE**（R11）：上一轮只 `CREATE DATABASE`，撞上"上一次留下的库已经
    # stamp 在 head"时 `upgrade head` 是 alembic 短路（0 条修订），#1/#2 双双空过 = 假 PASS。
    # 与 Phase 2 抓到的"判据空过"同族，这里从源头堵掉。
    pre = _run_psql(pg_url, "postgres", f'DROP DATABASE IF EXISTS "{scratch_db}" WITH (FORCE)')
    obs["一次性库先 DROP"] = f'{scratch_db}: exit {pre.returncode} {_tail(pre, 160)}'
    made = _run_psql(pg_url, "postgres", f'CREATE DATABASE "{scratch_db}"')
    if made.returncode != 0:
        return [reach] + [
            Check(
                n,
                "BLOCKED",
                f"建不出一次性库 {scratch_db}（先跑过 DROP … IF EXISTS WITH (FORCE)，"
                f"rc={pre.returncode}）：{_tail(made)}",
                "psql -d postgres -c 'DROP DATABASE IF EXISTS … WITH (FORCE); CREATE DATABASE …'",
            )
            for n in names
        ]

    # `pg_url.rsplit("/", 1)[0] + "/" + db` 会把带 query 的串（`?sslmode=…`）截坏（R11）；
    # 换成 make_url().set(database=…)，口令按原串渲染（本函数只用于子进程 env，不打印）。
    from sqlalchemy.engine.url import make_url

    db_url = make_url(pg_url).set(database=scratch_db).render_as_string(hide_password=False)
    out: list[Check] = [reach]
    try:
        first = _run_alembic(db_url, ("upgrade", "head"))
        ran_first = _running_count(first, "upgrade")
        up1 = _exit_check(names[0], db_url, ("upgrade", "head"), first)
        if up1.status == "PASS" and ran_first == 0:
            # rc 0 却一条修订都没跑 = 空过，不许读成 PASS（DROP 已经做了，真出现说明另有原因）。
            up1 = Check(
                names[0],
                "FAIL",
                f"exit 0 但 Running upgrade 0 条 —— 判据空过（这库里已经有 alembic_version？"
                f"先 DROP 没起作用？）：{_tail(first)}",
                _alembic_cmd(db_url, ("upgrade", "head")),
            )
        out.append(up1)
        obs["PG upgrade_head#1 跑过的修订"] = f"{ran_first} 条（stdout+stderr 合数）"
        for name, argv in (
            (names[1], ("downgrade", "base")),
            (names[2], ("upgrade", "head")),
            (names[3], ("check",)),
        ):
            out.append(_exit_check(name, db_url, argv, _run_alembic(db_url, argv)))
        count, count_err = _pg_asyncpg_pg_count(db_url)
        out.append(
            _table_count_check(
                names[4],
                count,
                "select table_name from information_schema.tables where table_schema='public' "
                "and table_name<>'alembic_version'",
                f"（{count_err}）" if count_err else "",
            )
        )
        stamp, stamp_err = _pg_asyncpg_stamp(db_url)
        ok = stamp == [HEAD]
        out.append(
            Check(
                names[5],
                "PASS" if ok else "FAIL",
                f"alembic_version = {stamp}，期望 [{HEAD!r}]" + (f"（读数异常 {stamp_err}）" if stamp_err else ""),
                "select version_num from alembic_version",
                [] if ok else ["多 head / 没跑到 head：先 `alembic heads` 看仓库的 head 集合。"],
            )
        )
    finally:
        dropped = _run_psql(pg_url, "postgres", f'DROP DATABASE IF EXISTS "{scratch_db}" WITH (FORCE)')
        obs["一次性库已清理"] = (
            f'{scratch_db}: exit {dropped.returncode} {_tail(dropped, 200)} '
            f'(psql -d postgres -c \'DROP DATABASE IF EXISTS "{scratch_db}" WITH (FORCE)\')'
        )
    return out


# ── 清单组装 + 退出码（照 prove_pg_readiness.py:232-259 的形状）───────────────
def _assemble_ledger(checks: list[Check]) -> tuple[list[Check], list[str], list[str], list[str]]:
    first: dict[str, Check] = {}
    repeated: list[Check] = []
    for item in checks:
        if item.name in first:
            repeated.append(item)
        else:
            first[item.name] = item
    missing = [n for n in DECLARED_CHECKS if n != LEDGER_CHECK_NAME and n not in first]
    # 修复轮 R11：上一轮这里放过以"（观测）"开头的名字不算"未登记"，是**死代码**
    # （没有任何 Check 用那个前缀，观测都走 obs 字典），而同一个口子正是 Issue 1 的
    # 证据只写在观测里、因此不参与退出码的机制。现在没有任何逃逸口：
    # 观测要生效就必须是 Check；没登记的名字一律算清单问题。
    extra = [n for n in first if n not in DECLARED_CHECKS]
    for name in missing:
        first[name] = Check(
            name,
            "BLOCKED",
            "本轮没跑到：所在检查组在它之前就被打断，或环境/前置项没结论。"
            "「项从清单上消失」必须是脚本自己的 FAIL，所以这里显式铺成 BLOCKED。",
            "（未执行）",
        )
    ordered = [first[n] for n in DECLARED_CHECKS if n != LEDGER_CHECK_NAME and n in first]
    return (
        ordered + [first[n] for n in extra] + repeated,
        missing,
        sorted({c.name for c in repeated}),
        extra,
    )


def _head_check() -> Check:
    """`alembic heads`：它**不跑 env.py**，所以同时也是"版本文件里不许有跨模块 import"的探针。"""
    url = "sqlite+aiosqlite:///" + (_default_scratch() / "_p3_t1_heads.db").as_posix()
    proc = _run_alembic(url, ("heads",))
    # `alembic heads` 每行是 "<rev> (head)"，后缀必须剥掉再比 —— 别把解析格式错当成"仓库分叉"判红。
    heads = [ln.split()[0] for ln in (proc.stdout or "").splitlines() if ln.strip() and not ln.startswith("INFO")]
    if proc.returncode != 0:
        return Check(
            "head_is_single(alembic heads)",
            "FAIL",
            f"exit {proc.returncode}：{_tail(proc)}",
            _alembic_cmd(url, ("heads",)),
            ["最常见成因：版本文件 import 了 alembic/ 目录里的兄弟模块 —— env.py 不跑时那条 import 必红。"],
        )
    if heads != [HEAD]:
        return Check(
            "head_is_single(alembic heads)",
            "FAIL",
            f"`alembic heads` = {heads}，期望 ['{HEAD}']（分叉仓库里"
            f"「head」这个词没有定义，本脚本所有 stamp 判据都不成立）",
            _alembic_cmd(url, ("heads",)),
        )
    return Check("head_is_single(alembic heads)", "PASS", f"唯一 head = {HEAD}", _alembic_cmd(url, ("heads",)))


def _default_scratch() -> Path:
    return Path(os.environ.get("PROVE_MIG_SCRATCH_DIR") or _DEFAULT_SCRATCH)


def _resolve_scratch() -> tuple[Path | None, str]:
    """环境前提（任一不满足 = exit 4，不是 FAIL：FAIL 表示"验出来是坏的"）。"""
    scratch = _default_scratch()
    if not scratch.is_absolute():
        return None, f"scratch 目录不是绝对路径（会按当前目录解析出空库→假绿）：{scratch}"
    if not scratch.exists():
        return None, f"scratch 目录不存在：{scratch}"
    if not (REPO_ROOT / "alembic.ini").exists():
        return None, f"找不到 {ALEMBIC_INI}（不在仓库根跑？）"
    py = _interpreter()
    if not Path(py).exists():
        return None, f"解释器不存在：{py}（sys.executable / --python / PROVE_MIG_PYTHON 三条路都给不出可用的 python）"
    if _alembic_import_check() != 0:
        return None, f"{py} 里没有 alembic 模块（子进程 `-m alembic` 起不来；镜像/venv 选错解释了？）"
    return scratch, f"scratch={scratch.as_posix()} python={py}"


def _alembic_import_check() -> int:
    """轻量探一下当前解释器能不能 `-m alembic`（容器里没有 venv 但依赖在 site-packages）。"""
    try:
        return subprocess.run(
            [_interpreter(), "-c", "import alembic"], capture_output=True, timeout=60
        ).returncode
    except OSError:
        return 1


def _dev_db_md5() -> str:
    """存量库原件的指纹：脚本全程只读它，跑完必须还是同一个值。"""
    import hashlib

    if not DEV_DB.exists():
        return "<没有 data/audit.db>"
    h = hashlib.md5()
    with DEV_DB.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _run(args: argparse.Namespace) -> int:
    _INTERPRETER["path"] = args.python or os.environ.get("PROVE_MIG_PYTHON") or ""
    scratch, why = _resolve_scratch()
    obs: dict[str, str] = {}
    checks: list[Check] = []
    env_error = ""
    if scratch is None:
        env_error = why
        obs["环境"] = f"不满足（exit {EXIT_NO_TARGET}）：{why}"
    else:
        obs["data/audit.db md5（开跑前）"] = _dev_db_md5()
        print(f"环境: {why}")
        print(f"head 期望: {HEAD}  表数下限: {MIN_DOMAIN_TABLES}（出处 .github/workflows/main-ci.yml:319）")
        try:
            checks.append(_head_check())
            checks.extend(_group_sqlite_fresh(scratch))
            checks.extend(_group_sqlite_devshape(scratch, obs))
            checks.extend(_group_target(args, obs))
            checks.extend(_group_pg(args, obs))
        except EnvError as exc:
            # 环境类失败（SQLite 路径没盘符 / 读不出修订清单）：清单照样铺完再 exit 4。
            # 上一轮这里是裸 `raise SystemExit(文案)` —— 退出码变成 1（= FAIL），
            # 且后面的检查直接从输出里消失（R11）。
            env_error = str(exc)
            obs["环境"] = f"中途不满足（exit {EXIT_NO_TARGET}）：{env_error}"
        obs["data/audit.db md5（收工后）"] = _dev_db_md5()

    full_list, missing, repeated, extra = _assemble_ledger(checks)
    ledger_ok = not missing and not repeated and not extra
    full_list.append(
        Check(
            LEDGER_CHECK_NAME,
            "PASS" if ledger_ok else "FAIL",
            f"声明 {len(DECLARED_CHECKS)} 项 / 输出 {len(full_list) + 1} 行；"
            f"没跑到={missing or '无'} 重复={repeated or '无'} 未登记={extra or '无'}",
            "DECLARED_CHECKS vs 实际输出（口径同 prove_pg_readiness.py:232-259）",
            []
            if ledger_ok
            else ["加了新检查就把它补进 DECLARED_CHECKS；名字漏一项=结论不可读，多项=有检查没登记。"],
        )
    )

    width = max(len(c.name) for c in full_list)
    n_pass = n_fail = n_blocked = 0
    for c in full_list:
        if c.status == "PASS":
            n_pass += 1
        elif c.status == "FAIL":
            n_fail += 1
        else:
            n_blocked += 1
        print(f"[{c.status:7s}] {c.name:<{width}}  {c.detail}")
        if c.command:
            print(f"           命令/来源: {c.command}")
        for hint in c.hints:
            for line in hint.splitlines():
                print(f"           缺什么   : {line}")

    print(f"\n小计: PASS={n_pass} FAIL={n_fail} BLOCKED={n_blocked}")
    for key, value in obs.items():
        print(f"观测: {key} = {value}")
    if obs.get("data/audit.db md5（开跑前）") != obs.get("data/audit.db md5（收工后）"):
        print(
            "脚本自检 FAIL: data/audit.db 在本脚本运行期间被改写过 —— 它永远不该是迁移目标。",
            file=sys.stderr,
        )
        return EXIT_FAIL
    if len(full_list) != len(DECLARED_CHECKS):
        print(
            f"脚本自检 FAIL: 输出 {len(full_list)} 行 ≠ 声明的 {len(DECLARED_CHECKS)} 项 —— 清单不完整，结论不可读。",
            file=sys.stderr,
        )
        return EXIT_FAIL
    if env_error:
        print(f"环境不满足（exit {EXIT_NO_TARGET}）：{env_error}", file=sys.stderr)
        return EXIT_NO_TARGET
    if n_fail:
        print("结论: 有 FAIL —— 迁移路径不成立（见上面逐条）。")
        return EXIT_FAIL
    if n_blocked:
        print("结论: 没有 FAIL，但有 BLOCKED —— 缺的东西已逐条写明，这不是绿灯。")
        return EXIT_BLOCKED
    print("结论: 全部 PASS（全新 SQLite / 本仓开发库形状副本 / 运维目标库 / PG 四条路径 + 清单完整性自检）。")
    return EXIT_ALL_PASS


def main() -> int:
    parser = argparse.ArgumentParser(
        description="一条命令验证四条迁移路径都能跑（Phase 3 Task 1 / KNOWN_GAPS N74）",
    )
    parser.add_argument(
        "--pg-url",
        default=os.environ.get("PROVE_MIG_PG_URL") or os.environ.get("PROVE_PG_DATABASE_URL") or "",
        help="一次性 PG 库的连接串（postgresql+asyncpg://…）；默认取 PROVE_MIG_PG_URL / PROVE_PG_DATABASE_URL",
    )
    parser.add_argument(
        "--target-url",
        default=os.environ.get("PROVE_MIG_TARGET_URL") or "",
        help="运维真正要修的那个库：给了才跑 T 组（只做 upgrade head + 全列只读 SELECT，不 downgrade）。"
        "不给就是 BLOCKED —— X 组测的是本仓开发库的形状，不能替你回答\"我的库好了吗\"",
    )
    parser.add_argument(
        "--python",
        default="",
        help="跑 alembic 子进程的解释器；默认就是当前 `sys.executable`"
        "（容器镜像里没有 .venv，上一轮写死 venv 路径导致 exit 4）。也可 PROVE_MIG_PYTHON",
    )
    parser.add_argument(
        "--allow-destructive",
        action="store_true",
        help="允许在 PG 上跑 upgrade head → downgrade base → upgrade head → check（会 drop 该库 schema）",
    )
    parser.add_argument(
        "--pg-scratch-db",
        default="_p3_t1_pg_scratch",
        help="脚本自己 createdb/dropdb 的一次性库名（绝不碰别的库）",
    )
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        return _run(args)
    except KeyboardInterrupt:
        print("已中断", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
