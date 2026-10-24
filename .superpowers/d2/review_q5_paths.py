"""D2 复审 Q5：今天有没有一条**受支持的写入路径**能造出 `reviewed=True 且 reviewed_by IS NULL`？

以及这个形状被造出来之后，门禁会不会照样开。

测四件事（全在 scratch 副本上，主库只读）：
  1. 产品自己的两条结论写路径（`record_findings` / `record_raw_finding`）落库时
     `reviewed` / `reviewed_by` 实际是什么；
  2. 库里 `reviewed` 列有没有 DEFAULT（没有默认值 = 裸 INSERT 想漏掉它会直接报错，
     而不是悄悄得到一个 True）；
  3. 直接造一行 `reviewed=1 / reviewed_by=NULL`，问 `report_gate.assert_reportable()`
     开不开 —— 这决定「CAS 为什么必须放行这个形状」是不是一个**永久**的洞；
  4. 顺手量两个边角：`reviewed_by=''`（空串不是 NULL）的行还能不能被补齐归因；
     产出者自己面对老形状时 403 还拦不拦（顺序：403 在 CAS 之前）。

跑法：.venv/Scripts/python.exe -X utf8 .superpowers/d2/review_q5_paths.py
"""
from __future__ import annotations

import asyncio
import os
import shutil
import sqlite3
import sys
import traceback
from datetime import UTC, datetime
from pathlib import Path

REPO = Path(r"D:/工作/audit")
SCRATCH = Path(r"C:/Users/admin/_d2rev/q5_lab.db")
DEV_DB = REPO / "data" / "audit.db"
sys.path.insert(0, str(REPO))


def say(m: str = "") -> None:
    print(m, flush=True)


def rw(db: Path, sql: str, params: tuple = (), fetch: bool = False) -> object:
    c = sqlite3.connect(str(db), timeout=30)
    c.execute("PRAGMA busy_timeout=30000")
    try:
        cur = c.execute(sql, params)
        c.commit()
        return cur.fetchall() if fetch else cur.rowcount
    finally:
        c.close()


def read(db: Path, sql: str, params: tuple = ()) -> object:
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=30)
    try:
        r = c.execute(sql, params).fetchone()
        return r
    finally:
        c.close()


async def main() -> int:
    SCRATCH.parent.mkdir(parents=True, exist_ok=True)
    for p in SCRATCH.parent.glob("q5_lab.db*"):
        p.unlink(missing_ok=True)
    shutil.copyfile(DEV_DB, SCRATCH)
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{SCRATCH.as_posix()}"
    os.environ["LOG_LEVEL"] = "WARNING"
    os.environ["ENV"] = "test"

    from app.services.finding_service import record_findings, record_raw_finding  # noqa: E402
    from app.services.report_gate import assert_reportable  # noqa: E402
    from app.infrastructure.database import Database  # noqa: E402
    from app.core.config import get_settings  # noqa: E402

    db = Database(get_settings())
    await db.init()

    say("=== 2) reviewed 列的 DDL（有没有库端默认值）===")
    row = read(SCRATCH, "select sql from sqlite_master where name='audit_findings'")
    for line in str(row[0]).splitlines():
        if "reviewed" in line:
            say("    " + line.strip())

    say("\n=== 3a) 裸 INSERT 故意不给 reviewed（库端有默认吗？）===")
    try:
        rw(SCRATCH, "insert into audit_findings (id, project_id, module, kind, title, severity,"
                    " detail_json, source, llm_provider, created_at) values"
                    " ('n1','p-n1','d2rev','detection','t','high','{}','rule_engine','none',"
                    "'2026-01-01 00:00:00')")
        say("    竟然插进去了 ⇒ 库端有默认，读回=" +
            str(read(SCRATCH, "select reviewed, reviewed_by from audit_findings where id='n1'")))
    except sqlite3.IntegrityError as e:
        say(f"    IntegrityError: {e} ⇒ 没有库端默认，漏写这一列只会报错，不会静默变真")

    say("\n=== 1) 产品自己的写路径落库后 reviewed / reviewed_by 是什么 ===")
    rw(SCRATCH, "delete from audit_findings")
    async with db.transaction() as s:
        ids = await record_findings(
            s, project_id="p-prod", module="bid_review", kind="compliance",
            items=[{"issue": "未走招标程序", "severity": "high"}],
            user_id="real-creator",
        )
        rid = await record_raw_finding(
            s, project_id="p-prod", module="bid_review", kind="detection_run",
            title="信封行", detail={"a": 1}, severity="high", user_id="real-creator",
        )
    say(f"    record_findings → {ids}  record_raw_finding → {rid}")
    rows = rw(SCRATCH, "select id, reviewed, reviewed_by, created_by from audit_findings"
                       " where project_id='p-prod'", fetch=True)
    for r in rows:
        say(f"    行 id={r[0][:8]}… reviewed={r[1]} reviewed_by={r[2]!r} created_by={r[3]!r}")

    say("\n=== 3b) 门禁对 reviewed=1 / reviewed_by IS NULL 的老形状开不开 ===")
    for label, reviewed, rb in [("未复核（对照）", 0, None),
                                 ("已复核且有归因", 1, "some-reviewer"),
                                 ("已复核但归因为空（老形状）", 1, None)]:
        rw(SCRATCH, "delete from audit_findings")
        rw(SCRATCH, "insert into audit_findings (id, project_id, module, kind, title, severity,"
                    " detail_json, source, llm_provider, reviewed, reviewed_by, created_at)"
                    " values ('g1','p-gate','d2rev','detection','高危结论','high','{}',"
                    "'rule_engine','none',?,?, '2026-01-01 00:00:00')", (reviewed, rb))
        async with db.session() as s:
            try:
                await assert_reportable(s, project_id="p-gate")
                say(f"    {label}: 门禁**放行**（能出正式文书）")
            except Exception as e:  # noqa: BLE001
                nm = type(e).__name__
                msg = str(getattr(e, "message", e))[:70]
                say(f"    {label}: 门禁拦住（{nm}: {msg}）")

    say("\n=== 4a) reviewed_by='' 的行还能补齐归因吗（CAS 谓词只认 IS NULL）===")
    rw(SCRATCH, "delete from audit_findings")
    rw(SCRATCH, "insert into audit_findings (id, project_id, module, kind, title, severity,"
                " detail_json, source, llm_provider, reviewed, reviewed_by, created_at)"
                " values ('e1','p-e','d2rev','detection','t','high','{}','rule_engine','none',"
                "1,'', '2026-01-01 00:00:00')")
    from app.api.findings import _approve_cas  # noqa: E402
    async with db.transaction() as s:
        rc = await _approve_cas(s, "e1", "actor-try")
    say(f"    rowcount={rc} ⇒ {'能补' if rc else '**谁都补不了**（行永久停在 reviewed=1/归因=空串，门禁已开）'}"
        f"  结束归属={read(SCRATCH, 'select reviewed_by from audit_findings where id=?', ('e1',))}")

    say("\n=== 4b) 产出者面对老形状（reviewed=1/NULL）时 403 还拦不拦 ===")
    say("    代码顺序：line 244-261 的 403 检查在 line 282 的 CAS 之前 ⇒ 拦。")
    say("    实测（真端点）见 review_lab_race2.py 的 S7；这里只复核一次函数级：")
    rw(SCRATCH, "delete from audit_findings")
    rw(SCRATCH, "insert into audit_findings (id, project_id, module, kind, title, severity,"
                " detail_json, source, llm_provider, reviewed, reviewed_by, created_by, created_at)"
                " values ('s1','p-s','d2rev','detection','t','high','{}','rule_engine','none',"
                "1,NULL,'the-creator','2026-01-01 00:00:00')")
    async with db.transaction() as s:
        rc = await _approve_cas(s, "s1", "the-creator")
    say(f"    单看 CAS：产出者自己 rowcount={rc}（谓词这一层**不拦自批**，全靠端点那句 403）")

    await db.close()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except Exception:
        traceback.print_exc()
        sys.exit(1)
