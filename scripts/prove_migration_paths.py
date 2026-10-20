#!/usr/bin/env python
r"""一条命令给出"存量库能不能跑迁移"的三条路径证据（Phase 3 Task 1 / KNOWN_GAPS N74）.

为什么要有这个脚本：`docker-entrypoint.sh:14` 跑的是裸 `alembic upgrade head`，
"迁移失败即启动失败"本身是对的；但**任何被 dev 模式 `create_all` 碰过一次的库**
都永远跑不动它（`sqlite3.OperationalError: table audit_findings already exists`，exit 1），
于是那种库所在的容器起不来。尾部 4 个修订此前用裸 `op.create_table` 且零存在性守卫，
这个脚本钉住"修好之后"的三种形状：

    S 组 全新 SQLite     upgrade head → downgrade base → upgrade head → alembic check
    X 组 存量形状副本     upgrade head →（再 upgrade head 一次，验幂等）
                         → downgrade base → upgrade head → alembic check
                         源是 data/audit.db 的**副本**，原件一个字节都不动
    P 组 PostgreSQL      自己 createdb 的一次性库上重复 S 组四步，跑完 dropdb

判据口径全部写成实测数字，不写"应该没问题"：
  * 每条路径的表数量沿用 `.github/workflows/main-ci.yml:319` 的下限 `>= 13`
    （那里数的是 `information_schema.tables` 里 `table_schema='public'` 且
    `table_name<>'alembic_version'` 的行数；SQLite 侧对应 `sqlite_master` 里
    排除 `alembic_version` 与 `sqlite_sequence` 的表数）。
  * `alembic check` 双引擎 exit 0 是 N72 的既有判据，本任务不许改变它。

退出码（与 `scripts/verify_audit_chain.py` / `scripts/prove_pg_readiness.py` 一样，
**三态必须可区分**，BLOCKED 绝不能被读成绿灯）：

    0 = 全部 PASS
    1 = 至少一项 FAIL（真出问题）
    3 = 没有 FAIL，但有 BLOCKED（缺东西，没验成 —— 不是绿灯）
    4 = 环境不满足：连 scratch 目录 / 解释器 / alembic.ini 都不对（进不到清单）

本机今天（2026-10-20）的真实结论：PG 实例是**故意停着的**（`C:\Users\admin\backups\pg17`，
5433 未监听），所以 P 组如实 BLOCKED、总退出码 3。PG 起来后加 `--allow-destructive`
才会真跑那四步。

Windows 陷阱（这条脚本存在的一半理由）：SQLite 库路径**必须写带盘符的绝对路径**。
`/tmp/x.sqlite` 会按当前盘解析，静默建出一个空库 → 四步全"绿"而什么都没验
（`sqlite+aiosqlite:///C:/Users/...` 才是这里要的写法）。本脚本因此在开头就把
scratch 目录校验掉，不合格直接 exit 4。

    .venv/Scripts/python.exe -X utf8 scripts/prove_migration_paths.py
    .venv/Scripts/python.exe -X utf8 scripts/prove_migration_paths.py --allow-destructive

库地址与口令只从环境变量取，脚本从不打印口令（`_mask_url`）。
"""

from __future__ import annotations

import argparse
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ALEMBIC_INI = REPO_ROOT / "alembic.ini"
DEV_DB = REPO_ROOT / "data" / "audit.db"
VENV_PY = REPO_ROOT / ".venv" / "Scripts" / "python.exe"
HEAD = "2026_10_20_audit_seq_allocation"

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

# scratch 目录：只用来放一次性 SQLite 库，**绝不写 data/audit.db**。
_DEFAULT_SCRATCH = Path("C:/Users/admin/backups")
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
    # X 存量形状（N74 本尊）：副本上四步 + 幂等重放 + stamp + 表数
    "sqlite_shaped:upgrade_head#1(N74)",
    "sqlite_shaped:upgrade_head#2(幂等重放)",
    "sqlite_shaped:downgrade_base",
    "sqlite_shaped:upgrade_head#3",
    "sqlite_shaped:check(N72)",
    f"sqlite_shaped:table_count>={MIN_DOMAIN_TABLES}(main-ci.yml:319)",
    "sqlite_shaped:stamp_is_single_head",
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
    """库地址可以打印，里面的口令不行；SQLite 串没有口令，原样打印才方便复制去复现。"""
    if url.startswith("sqlite"):
        return url
    try:
        from sqlalchemy.engine.url import make_url

        return make_url(url).render_as_string(hide_password=True)
    except Exception:  # noqa: BLE001 - 拼不出合法 URL 时宁可整体不打，也不能漏口令
        return "<redacted>"


def _tail(proc: subprocess.CompletedProcess[str], n: int = 900) -> str:
    text = (proc.stdout or "") + (proc.stderr or "")
    return text[-n:].replace("\n", " ⏎ ")


def _alembic_cmd(url: str, args: Sequence[str]) -> str:
    return f'DATABASE_URL="{_mask_url(url)}" {VENV_PY.name} -X utf8 -m alembic {" ".join(args)}'


def _run_alembic(url: str, args: Sequence[str], timeout: int = 900) -> subprocess.CompletedProcess[str]:
    """跑一条 alembic 命令。env 一律**显式传**（继承 + 覆盖 DATABASE_URL），不靠进程里已导出的值。"""
    env = dict(os.environ)
    env["DATABASE_URL"] = url
    env["PYTHONUTF8"] = "1"
    cmd = [str(VENV_PY), "-X", "utf8", "-m", "alembic", *args]
    return subprocess.run(
        cmd, cwd=str(REPO_ROOT), env=env, capture_output=True, text=True, encoding="utf-8", timeout=timeout
    )


def _exit_check(name: str, url: str, args: Sequence[str], proc: subprocess.CompletedProcess[str]) -> Check:
    """exit 0 = PASS；非 0 = FAIL 并把输出尾部带上（FAIL 必须能自己解释自己）。"""
    if proc.returncode == 0:
        extra = ""
        if args[:1] == ("check",):
            extra = " / " + ("No new upgrade operations detected." if "No new upgrade" in (proc.stdout or "") else "?")
        return Check(name, "PASS", f"exit 0{extra}", _alembic_cmd(url, args))
    return Check(
        name,
        "FAIL",
        f"exit {proc.returncode}：{_tail(proc)}",
        _alembic_cmd(url, args),
        ["守卫被改坏了，或者这个形状本就该红 —— 先读输出尾部的异常名。"],
    )


def _sqlite_url(db: Path) -> str:
    """必须是带盘符的绝对路径（模块 docstring 的 Windows 陷阱）。"""
    posix = db.as_posix()
    if not posix[:1].isalpha() or ":" not in posix[:3]:
        raise SystemExit(f"SQLite 路径没有盘符，会按当前盘解析出空库→假绿：{posix}")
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


def _table_count_check(name: str, count: int | None, how: str) -> Check:
    if count is None:
        return Check(name, "FAIL", "读不到表数量（库不存在或表清单查询失败）—— 这不是 0 张的借口", how)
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


# ── X 组：存量形状（N74 本尊）──────────────────────────────────────────────
def _group_sqlite_shaped(scratch: Path, obs: dict[str, str]) -> list[Check]:
    names = (
        "sqlite_shaped:upgrade_head#1(N74)",
        "sqlite_shaped:upgrade_head#2(幂等重放)",
        "sqlite_shaped:downgrade_base",
        "sqlite_shaped:upgrade_head#3",
        "sqlite_shaped:check(N72)",
        f"sqlite_shaped:table_count>={MIN_DOMAIN_TABLES}(main-ci.yml:319)",
        "sqlite_shaped:stamp_is_single_head",
    )
    if not DEV_DB.exists():
        reason = "本机没有 data/audit.db，拿不到 N74 说的真实形状（未验证，不等于通过）"
        return [Check(n, "BLOCKED", reason, "（未执行）") for n in names]

    db = scratch / "_p3_t1_shaped.db"
    db.unlink(missing_ok=True)
    shutil.copy2(DEV_DB, db)
    url = _sqlite_url(db)
    obs["存量副本源"] = (
        f"data/audit.db 的副本 → {db.as_posix()}；原件 md5 见 obs['data/audit.db md5']，本脚本全程只读原件"
    )
    out: list[Check] = []
    steps = (
        (names[0], ("upgrade", "head")),
        (names[1], ("upgrade", "head")),
        (names[2], ("downgrade", "base")),
        (names[3], ("upgrade", "head")),
        (names[4], ("check",)),
    )
    for index, (name, argv) in enumerate(steps):
        out.append(_exit_check(name, url, argv, _run_alembic(url, argv)))
        if index == 0:
            # 观测（不是判据）：**只补跑、不重建**的存量库里 `alembic check` 仍然非 0。
            # 那些漂移是 create_all 塑形留下的历史账（audit_findings 缺 reviewed_by/reviewed_at，
            # 外加 projects/users/knowledge_items 等一堆模型里 index=True 但库里没有的索引），
            # 与本次加的守卫无关，也不属于 N74 的判据 —— N72 的双引擎 check exit 0 判据
            # 是对"由迁移建出来的库"讲的，所以本组的 check 项跑在 downgrade/upgrade 之后。
            probe = _run_alembic(url, ("check",))
            drift = sum((probe.stdout or "").count(k) for k in ("add_column", "add_index", "modify_"))
            obs["存量副本只补跑不重建时的 alembic check"] = (
                f"rc={probe.returncode}（非零即「检出漂移」，alembic 这里给的是自己的非零码）、"
                f"提议的漂移操作 {drift} 处 —— 这是 N74(ii) 记的 create_all 时代既有账目"
                "（audit_findings 缺 reviewed_by/reviewed_at 等），守卫既没掩盖它也没义务补；"
                "清零要一条独立的 add_column/add_index 修订（本任务范围外）"
            )
    out.append(
        _table_count_check(
            names[5],
            _sqlite_table_count(db),
            f"sqlite3 只读 {db.as_posix()} 的 sqlite_master（副本）",
        )
    )
    stamp = _sqlite_versions(db)
    ok = stamp == [HEAD]
    out.append(
        Check(
            names[6],
            "PASS" if ok else "FAIL",
            f"alembic_version = {stamp}，期望 [{HEAD!r}]（唯一 head）",
            f"sqlite3 只读 {db.as_posix()}：select version_num from alembic_version",
            []
            if ok
            else ["库里 stamp 不是唯一 head —— 要么有分支/多 head，要么 upgrade 没跑到尾（N74）。"],
        )
    )
    return out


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


def _pg_asyncpg_pg_count(url: str) -> int | None:
    """public 下由迁移建出的表数（判据同 main-ci.yml:319 的那条 SQL）。"""
    import asyncio

    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    async def _go() -> int | None:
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
                return len(rows)
        except Exception:  # noqa: BLE001
            return None
        finally:
            await engine.dispose()

    return asyncio.run(_go())


def _pg_asyncpg_stamp(url: str) -> list[str]:
    import asyncio

    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    async def _go() -> list[str]:
        engine = create_async_engine(url)
        try:
            async with engine.connect() as conn:
                rows = (await conn.execute(text("select version_num from alembic_version"))).fetchall()
                return sorted(str(r[0]) for r in rows)
        except Exception:  # noqa: BLE001
            return []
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
    exe = shutil.which("psql.exe") or shutil.which("psql") or "psql"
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
    made = _run_psql(pg_url, "postgres", f'CREATE DATABASE "{scratch_db}"')
    if made.returncode != 0 and "already exists" not in (made.stderr or ""):
        return [reach] + [
            Check(n, "BLOCKED", f"建不出一次性库 {scratch_db}：{_tail(made)}", "psql -c 'CREATE DATABASE …'")
            for n in names
        ]

    db_url = pg_url.rsplit("/", 1)[0] + f"/{scratch_db}"
    out: list[Check] = [reach]
    try:
        for name, argv in (
            (names[0], ("upgrade", "head")),
            (names[1], ("downgrade", "base")),
            (names[2], ("upgrade", "head")),
            (names[3], ("check",)),
        ):
            out.append(_exit_check(name, db_url, argv, _run_alembic(db_url, argv)))
        out.append(
            _table_count_check(
                names[4],
                _pg_asyncpg_pg_count(db_url),
                "select table_name from information_schema.tables where table_schema='public' "
                "and table_name<>'alembic_version'",
            )
        )
        stamp = _pg_asyncpg_stamp(db_url)
        ok = stamp == [HEAD]
        out.append(
            Check(
                names[5],
                "PASS" if ok else "FAIL",
                f"alembic_version = {stamp}，期望 [{HEAD!r}]",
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
    extra = [n for n in first if n not in DECLARED_CHECKS and not n.startswith("（观测）")]
    for name in missing:
        first[name] = Check(
            name,
            "BLOCKED",
            "本轮没跑到：所在检查组在它之前就被打断。"
            "「项从清单上消失」必须是脚本自己的 FAIL，所以这里显式铺成 BLOCKED。",
            "（未执行）",
        )
    ordered = [first[n] for n in DECLARED_CHECKS if n != LEDGER_CHECK_NAME and n in first]
    observed = [c for c in checks if c.name.startswith("（观测）")]
    return (
        ordered + observed + [first[n] for n in extra] + repeated,
        missing,
        sorted({c.name for c in repeated}),
        extra,
    )


def _head_check() -> Check:
    """`alembic heads`：它**不跑 env.py**，所以同时也是"版本文件里不许有跨模块 import"的探针。"""
    proc = _run_alembic("sqlite+aiosqlite:///" + (_default_scratch() / "_p3_t1_heads.db").as_posix(), ("heads",))
    # `alembic heads` 每行是 "<rev> (head)"，后缀必须剥掉再比 —— 别把解析格式错当成"仓库分叉"判红。
    heads = [ln.split()[0] for ln in (proc.stdout or "").splitlines() if ln.strip() and not ln.startswith("INFO")]
    if proc.returncode != 0:
        return Check(
            "head_is_single(alembic heads)",
            "FAIL",
            f"exit {proc.returncode}：{_tail(proc)}",
            _alembic_cmd("", ("heads",)),
            ["最常见成因：版本文件 import 了 alembic/ 目录里的兄弟模块 —— env.py 不跑时那条 import 必红。"],
        )
    if heads != [HEAD]:
        return Check(
            "head_is_single(alembic heads)",
            "FAIL",
            f"`alembic heads` = {heads}，期望 ['{HEAD}']（分叉仓库里"
            f"「head」这个词没有定义，本脚本所有 stamp 判据都不成立）",
            _alembic_cmd("", ("heads",)),
        )
    return Check("head_is_single(alembic heads)", "PASS", f"唯一 head = {HEAD}", _alembic_cmd("", ("heads",)))


def _default_scratch() -> Path:
    return Path(os.environ.get("PROVE_MIG_SCRATCH_DIR") or _DEFAULT_SCRATCH)


def _resolve_scratch() -> tuple[Path | None, str]:
    scratch = _default_scratch()
    if not scratch.is_absolute():
        return None, f"scratch 目录不是绝对路径（会按当前盘解析出空库→假绿）：{scratch}"
    if not scratch.exists():
        return None, f"scratch 目录不存在：{scratch}"
    if not (REPO_ROOT / "alembic.ini").exists():
        return None, f"找不到 {ALEMBIC_INI}（不在仓库根跑？）"
    if not VENV_PY.exists():
        return None, f"找不到 venv 解释器 {VENV_PY}（PATH 上的 python 是系统 3.13，没装本项目的工具）"
    return scratch, f"scratch={scratch.as_posix()} python={VENV_PY}"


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
    scratch, why = _resolve_scratch()
    if scratch is None:
        print(f"环境不满足（exit {EXIT_NO_TARGET}）：{why}", file=sys.stderr)
        return EXIT_NO_TARGET
    obs: dict[str, str] = {}
    obs["data/audit.db md5（开跑前）"] = _dev_db_md5()
    print(f"环境: {why}")
    print(f"head 期望: {HEAD}  表数下限: {MIN_DOMAIN_TABLES}（出处 .github/workflows/main-ci.yml:319）")

    checks: list[Check] = [_head_check()]
    checks.extend(_group_sqlite_fresh(scratch))
    checks.extend(_group_sqlite_shaped(scratch, obs))
    checks.extend(_group_pg(args, obs))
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
    if n_fail:
        print("结论: 有 FAIL —— 迁移路径不成立（见上面逐条）。")
        return EXIT_FAIL
    if n_blocked:
        print("结论: 没有 FAIL，但有 BLOCKED —— 缺的东西已逐条写明，这不是绿灯。")
        return EXIT_BLOCKED
    print("结论: 全部 PASS（全新 SQLite / 存量形状副本 / PG 三条路径 + 清单完整性自检）。")
    return EXIT_ALL_PASS


def main() -> int:
    parser = argparse.ArgumentParser(
        description="一条命令验证三条迁移路径都能跑（Phase 3 Task 1 / KNOWN_GAPS N74）",
    )
    parser.add_argument(
        "--pg-url",
        default=os.environ.get("PROVE_MIG_PG_URL") or os.environ.get("PROVE_PG_DATABASE_URL") or "",
        help="一次性 PG 库的连接串（postgresql+asyncpg://…）；默认取 PROVE_MIG_PG_URL / PROVE_PG_DATABASE_URL",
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
