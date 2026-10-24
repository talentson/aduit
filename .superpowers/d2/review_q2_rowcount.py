"""D2 复审 Q2（驱动口径那半）：`CursorResult.rowcount` 到底是 matched-rows 还是 changed-rows？

`_approve_cas` 用 `rowcount` 定输赢，所以这个数的口径就是判据本身。本档在 scratch 副本上量：

  1. SQLite / aiosqlite：一条**值完全没变**的 UPDATE 是否仍算 1 行（matched）；
  2. 谓词不匹配时是否确实 0；
  3. 同一人重复提交时 `reviewed_at` 一定变（所以不依赖 matched/changed 的差别）——
     但「值没变也算命中」这条要单独钉，因为它是 rowcount 语义的前提；
  4. 顺带打印本项目**支持的 DATABASE_URL 前缀**（决定"两个引擎"到底指哪两个）
     与 SQLAlchemy 版本、`synchronize_session` 的实际默认值。

PG 侧（asyncpg）不能起服务，所以第 5 条只读**已安装的方言源码**，不宣称实测。
跑法：.venv/Scripts/python.exe -X utf8 .superpowers/d2/review_q2_rowcount.py
"""
from __future__ import annotations

import asyncio
import os
import shutil
import sqlite3
import sys
from pathlib import Path

REPO = Path(r"D:/工作/audit")
SCRATCH = Path(r"C:/Users/admin/_d2rev/q2_rowcount.db")
sys.path.insert(0, str(REPO))


def say(m: str = "") -> None:
    print(m, flush=True)


async def main() -> int:
    SCRATCH.parent.mkdir(parents=True, exist_ok=True)
    for p in SCRATCH.parent.glob("q2_rowcount.db*"):
        p.unlink(missing_ok=True)
    shutil.copyfile(REPO / "data" / "audit.db", SCRATCH)
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{SCRATCH.as_posix()}"
    os.environ["ENV"] = "test"
    os.environ["LOG_LEVEL"] = "WARNING"

    import sqlalchemy as sa
    from sqlalchemy import update
    from app.core.config import get_settings
    from app.infrastructure.audit_models import AuditFinding
    from app.infrastructure.database import Database
    from app.api.findings import _approve_cas

    con = sqlite3.connect(str(SCRATCH), timeout=30)
    con.execute("PRAGMA busy_timeout=30000")
    con.execute("delete from audit_findings")
    con.execute(
        "insert into audit_findings (id, project_id, module, kind, title, severity, detail_json,"
        " source, llm_provider, reviewed, reviewed_by, reviewed_at, created_by, created_at)"
        " values ('rc1','p-rc','d2rev','detection','t','high','{}','rule_engine','none',"
        "1,'actor-X','2026-01-01 00:00:00','creator','2026-01-01 00:00:00')")
    con.commit()
    con.close()

    say("=== 1) 裸 sqlite3：值完全没变的 UPDATE 算几行？ ===")
    con = sqlite3.connect(str(SCRATCH), timeout=30)
    cur = con.execute("update audit_findings set reviewed=1 where id='rc1' and reviewed=1")
    say(f"    cursor.rowcount={cur.rowcount}  ← 1 就是 matched-rows（不是 changed-rows）")
    con.commit()
    cur = con.execute("update audit_findings set reviewed=1 where id='no-such-row'")
    say(f"    不存在的行 cursor.rowcount={cur.rowcount}")
    con.close()

    db = Database(get_settings())
    await db.init()
    say("\n=== 2) SQLAlchemy ORM-enabled UPDATE 的 rowcount（同一形状，值没变）===")
    async with db.transaction() as s:
        res = await s.execute(
            update(AuditFinding).where(AuditFinding.id == "rc1", AuditFinding.reviewed.is_(True))
            .values(reviewed=True))
        say(f"    rowcount={res.rowcount}  type(res)={type(res).__name__}")

    say("\n=== 3) 谓词不匹配：另一个人想覆盖 actor-X 的批准 ===")
    async with db.transaction() as s:
        rc = await _approve_cas(s, "rc1", "actor-Y")
        say(f"    _approve_cas('actor-Y') rowcount={rc}")
    say("\n=== 4) 同一人（actor-X）重复提交 ===")
    async with db.transaction() as s:
        rc = await _approve_cas(s, "rc1", "actor-X")
        say(f"    _approve_cas('actor-X') rowcount={rc}")

    import inspect
    import sqlalchemy.ext.asyncio as aex
    from app.core.config import Settings
    vtxt = inspect.getsource(Settings._validate_db_url)
    say("    DATABASE_URL validator (what 'two engines' actually means):")
    for l in vtxt.splitlines():
        if "valid_prefixes" in l:
            say("      " + l.strip())
    import sqlalchemy.dialects.postgresql.asyncpg as cap
    say(f"    sqlalchemy={sa.__version__} aiosqlite 已装 asyncpg={__import__('asyncpg').__version__} "
        f"psycopg2 未装={('psycopg2' not in sys.modules)}")
    say("    asyncpg 方言取 rowcount 的方式（读源码，不是实测）：")
    lines = inspect.getsource(cap).splitlines()
    for i, l in enumerate(lines):
        if "SELECT|UPDATE|DELETE" in l or "_rowcount = int" in l or "supports_sane_multi_rowcount" in l:
            say(f"      :{i + 1}: {l.strip()}")
    say("    ORM 默认 synchronize_session：")
    sig = inspect.signature(aex.AsyncSession.execute)
    say(f"      AsyncSession.execute 参数默认值 → {dict((k, v.default) for k, v in sig.parameters.items())}")
    await db.close()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
