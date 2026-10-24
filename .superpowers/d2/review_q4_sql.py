"""D2 复审 Q4/Q3：比较-交换之后，ORM 内存态与库是否一致？被拒的那一趟到底发了什么 SQL？

不修产品代码，只观察。做法：
  1. 把主库复制成 scratch（永不写 data/audit.db）；
  2. 用产品自己的 Database/容器 + 产品自己的 `_approve_cas` 与路由同款调用顺序；
  3. 在 `before_cursor_execute` 上挂监听，把**每一条真正发出去的语句**打出来；
  4. 三个场景：
     A 赢家分支（CAS 命中 1 行 → flush → refresh）
     B 输家分支（库已被别人批过 → CAS 命中 0 行 → refresh → 抛异常 → 回滚）
     C 反证：如果 refresh 的 autoflush 把过期的内存态写回去了，B 结束时库里
       的 `reviewed_by` 应当变成迟到的那个人 —— 那就说明整个修复被打穿。

跑法：.venv/Scripts/python.exe -X utf8 .superpowers/d2/review_q4_sql.py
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
SCRATCH_DIR = Path(r"C:/Users/admin/_d2rev")
SCRATCH = SCRATCH_DIR / "q4_lab.db"
DEV_DB = REPO / "data" / "audit.db"

sys.path.insert(0, str(REPO))

SQL_SEEN: list[str] = []


def _read(path: str, q: str, params: tuple = ()) -> object:
    """只读查询 scratch 副本。

    注意：**不能**用 `immutable=1` —— 这份副本从主库继承 WAL 模式，产品的写落在
    `-wal` 里，immutable 会绕过 WAL 读到旧页（第一版就是这么读到一堆假的 None 的）。
    `mode=ro` 会留下 -shm/-wal 残留，但那是 data/ 之外的工作副本，允许。
    """
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
    try:
        r = con.execute(q, params).fetchone()
        return r[0] if r else None
    finally:
        con.close()


def _prep_db() -> None:
    """从主库复制一份 scratch，再把结论/事件/计数器清空，插一条未复核的高危结论。"""
    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    for p in SCRATCH_DIR.glob("q4_lab.db*"):
        p.unlink(missing_ok=True)
    shutil.copyfile(DEV_DB, SCRATCH)
    con = sqlite3.connect(str(SCRATCH), timeout=30)
    con.execute("PRAGMA busy_timeout=30000")
    try:
        con.execute("delete from audit_events")
        con.execute("delete from audit_findings")
        con.execute("delete from audit_seq_counter")
        con.execute(
            "insert into audit_findings (id, project_id, module, kind, title, severity,"
            " detail_json, source, llm_provider, reviewed, reviewed_by, reviewed_at,"
            " created_by, created_at) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("q4-fid-1", "q4-project", "d2rev", "detection", "复审用结论", "high",
             "{}", "d2rev", "none", 0, None, None, "creator-1",
             "2026-10-24 00:00:00"),
        )
        con.commit()
    finally:
        con.close()


def _reset_row() -> None:
    con = sqlite3.connect(str(SCRATCH), timeout=30)
    con.execute("PRAGMA busy_timeout=30000")
    try:
        con.execute("update audit_findings set reviewed=0, reviewed_by=NULL, reviewed_at=NULL"
                    " where id='q4-fid-1'")
        con.execute("delete from audit_events")
        con.execute("delete from audit_seq_counter")
        con.commit()
    finally:
        con.close()


async def _chain_log(session, actor: str) -> int:
    from app.core.audit_log import get_chain_logger

    return await get_chain_logger().log(
        session, action="finding_reviewed", user_id=actor,
        username="d2rev", resource="finding:q4-fid-1",
        path="/api/v1/findings/q4-fid-1/review", method="POST", status_code=200,
        payload={"finding_id": "q4-fid-1", "reviewed": True, "actor": actor},
    )


async def main() -> int:
    _prep_db()
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{SCRATCH.as_posix()}"
    os.environ["LOG_LEVEL"] = "WARNING"
    os.environ["ENV"] = "test"

    import sqlalchemy as sa  # noqa: E402
    from app.api.findings import _approve_cas  # noqa: E402
    from app.core.config import get_settings  # noqa: E402
    from app.infrastructure.audit_models import AuditFinding  # noqa: E402
    from app.infrastructure.database import Database  # noqa: E402

    db = Database(get_settings())
    await db.init()

    @sa.event.listens_for(db._engine.sync_engine, "before_cursor_execute")  # noqa: SLF001
    def _spy(conn, cursor, statement, params, context, executemany):  # noqa: ARG001
        head = statement.strip().splitlines()[0]
        SQL_SEEN.append(f"{head[:88]}   |  {params!r}"[:220])

    print(f"[准备] scratch={SCRATCH} journal={_read(str(SCRATCH), 'pragma journal_mode')}"
          f" 结论数={_read(str(SCRATCH), 'select count(*) from audit_findings')}", flush=True)

    # ---------- 场景 A：赢家分支（路由 lines 282-301 的同款顺序）----------
    print("\n===== A 赢家：CAS 命中 → flush → refresh =====", flush=True)
    _reset_row()
    SQL_SEEN.clear()
    async with db.transaction() as s:
        row = await s.get(AuditFinding, "q4-fid-1")
        rc = await _approve_cas(s, "q4-fid-1", "actor-WINNER")
        print(f"[A] rowcount={rc}", flush=True)
        SQL_SEEN.clear()          # 只关心 CAS 之后的事
        await s.flush()
        print(f"[A] flush 之后发出的语句={SQL_SEEN}", flush=True)
        await s.refresh(row)
        print(f"[A] refresh 之后发出的语句={SQL_SEEN}", flush=True)
        from app.core.audit_log import get_chain_logger  # noqa: E402
        await get_chain_logger().log(s, action="finding_reviewed", user_id="actor-WINNER",
                                     resource="finding:q4-fid-1")
    print(f"[A] 落库 reviewed_by={_read(str(SCRATCH), 'select reviewed_by from audit_findings where id=?', ('q4-fid-1',))}"
          f" 链事件数={_read(str(SCRATCH), 'select count(*) from audit_events')}", flush=True)

    # ---------- 场景 B：输家分支（过期会话 → CAS 命中 0 → refresh → 抛 → 回滚）----------
    print("\n===== B 输家：库已被别人批过，本会话的 row 是过期读 =====", flush=True)
    _reset_row()
    async with db.transaction() as s0:
        rc = await _approve_cas(s0, "q4-fid-1", "actor-WINNER")
        print(f"[B/前置] 赢家先批：rowcount={rc}", flush=True)
    print(f"[B/前置] 库里 reviewed_by={_read(str(SCRATCH), 'select reviewed_by from audit_findings where id=?', ('q4-fid-1',))}", flush=True)

    class _Rejected(Exception):
        pass

    async with db.session() as stale:
        row = await stale.get(AuditFinding, "q4-fid-1")
        print(f"[B] 迟到者读到的过期态：reviewed={row.reviewed} reviewed_by={row.reviewed_by!r}", flush=True)
        # 让赢家在另一个连接上提交，模拟竞态里"先到的人"
        async with db.transaction() as s1:
            rc1 = await _approve_cas(s1, "q4-fid-1", "actor-WINNER")
            print(f"[B] 赢家在另一连接提交：rowcount={rc1}", flush=True)
        SQL_SEEN.clear()
        rc = await _approve_cas(stale, "q4-fid-1", "actor-LOSER")
        print(f"[B] 迟到者 CAS rowcount={rc}  ← 期望 0", flush=True)
        print(f"[B] CAS 之后已发语句={SQL_SEEN}", flush=True)
        # 路由 line 284 的那一步
        try:
            await stale.refresh(row)
        except Exception as e:  # noqa: BLE001
            print(f"[B] refresh 抛了：{type(e).__name__}: {e}", flush=True)
        print(f"[B] refresh 之后累计已发语句={SQL_SEEN}", flush=True)
        print(f"[B] 此刻**库里** reviewed_by={_read(str(SCRATCH), 'select reviewed_by from audit_findings where id=?', ('q4-fid-1',))}"
              f"；内存 row.reviewed_by={row.reviewed_by!r}", flush=True)
        try:
            raise _Rejected("路由在此 raise conflict")
        except _Rejected:
            await stale.rollback()
    print(f"[B] 回滚之后库里 reviewed_by={_read(str(SCRATCH), 'select reviewed_by from audit_findings where id=?', ('q4-fid-1',))}"
          f" 链事件数={_read(str(SCRATCH), 'select count(*) from audit_events')}", flush=True)

    # ---------- 场景 B2：输家分支**不**回滚（若上游 commit 会怎样）----------
    print("\n===== B2 输家分支的脏态是否已经进了身份映射（不提交，只看 flush 会发什么）=====", flush=True)
    _reset_row()
    async with db.transaction() as s2:
        await _approve_cas(s2, "q4-fid-1", "actor-WINNER")
    async with db.session() as stale2:
        row2 = await stale2.get(AuditFinding, "q4-fid-1")
        SQL_SEEN.clear()
        rc = await _approve_cas(stale2, "q4-fid-1", "actor-LOSER")
        print(f"[B2] rowcount={rc}", flush=True)
        try:
            await stale2.flush()      # 显式 flush，看会不会把过期内存态写回去
            print(f"[B2] 显式 flush 发出={SQL_SEEN}", flush=True)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
        print(f"[B2] flush 后库里 reviewed_by={_read(str(SCRATCH), 'select reviewed_by from audit_findings where id=?', ('q4-fid-1',))}", flush=True)
        await stale2.rollback()

    # ---------- 场景 C：老形状（reviewed=1 / reviewed_by=NULL）两个不同主体先后各批 ----------
    print("\n===== C 老形状：两个不同主体都能「补齐归因」吗 =====", flush=True)
    _reset_row()
    con = sqlite3.connect(str(SCRATCH), timeout=30)
    con.execute("PRAGMA busy_timeout=30000")
    con.execute("update audit_findings set reviewed=1, reviewed_by=NULL, reviewed_at=NULL"
                " where id='q4-fid-1'")
    con.commit()
    con.close()
    print(f"[C] 起始形状 reviewed_by={_read(str(SCRATCH), 'select reviewed_by from audit_findings where id=?', ('q4-fid-1',))!r}"
          f" reviewed={_read(str(SCRATCH), 'select reviewed from audit_findings where id=?', ('q4-fid-1',))}", flush=True)
    for who in ("actor-ONE", "actor-TWO"):
        async with db.transaction() as s3:
            rc = await _approve_cas(s3, "q4-fid-1", who)
            print(f"[C] {who} 的 rowcount={rc}", flush=True)
    print(f"[C] 结束归属={_read(str(SCRATCH), 'select reviewed_by from audit_findings where id=?', ('q4-fid-1',))}", flush=True)

    # ---------- 场景 D：完全照路由的形状（loser 在 db.transaction() 里 raise）----------
    print("\n===== D 路由同形：赢家批并提交，迟到者在**同一个事务上下文**里 raise =====", flush=True)
    _reset_row()
    async with db.transaction() as sw:
        roww = await sw.get(AuditFinding, "q4-fid-1")
        rc = await _approve_cas(sw, "q4-fid-1", "actor-WINNER")
        await sw.flush()
        await sw.refresh(roww)
        await _chain_log(sw, "actor-WINNER")
    print(f"[D] 赢家提交后：归属={_read(str(SCRATCH), 'select reviewed_by from audit_findings where id=?', ('q4-fid-1',))}"
          f" 链事件={_read(str(SCRATCH), 'select count(*) from audit_events')}", flush=True)

    class _RouteConflict(Exception):
        pass

    try:
        async with db.transaction() as sl:
            rowl = await sl.get(AuditFinding, "q4-fid-1")   # 过期读（此时赢家已提交）
            rc = await _approve_cas(sl, "q4-fid-1", "actor-LOSER")
            if rc == 0:
                await sl.refresh(rowl)
                raise _RouteConflict(f"409 文案会说：已由 {rowl.reviewed_by} 复核")
    except _RouteConflict as e:
        print(f"[D] 迟到者 rowcount={rc} → {e}", flush=True)
    print(f"[D] raise+回滚后：归属={_read(str(SCRATCH), 'select reviewed_by from audit_findings where id=?', ('q4-fid-1',))}"
          f" 链事件={_read(str(SCRATCH), 'select count(*) from audit_events')}"
          f" 计数器={_read(str(SCRATCH), 'select value from audit_seq_counter')}", flush=True)

    # ---------- 场景 E：批准已被写入、链写之前事务就失败 ⇒ 行与留痕必须一起消失 ----------
    print("\n===== E 行与留痕同生同死：CAS 成功之后、链写之前主动抛 =====", flush=True)
    _reset_row()
    try:
        async with db.transaction() as se:
            rowe = await se.get(AuditFinding, "q4-fid-1")
            rc = await _approve_cas(se, "q4-fid-1", "actor-E")
            await se.flush()
            await se.refresh(rowe)
            raise _RouteConflict("模拟链写失败")
    except _RouteConflict as e:
        print(f"[E] {e}（rowcount={rc}）", flush=True)
    print(f"[E] 回滚后：reviewed={_read(str(SCRATCH), 'select reviewed from audit_findings where id=?', ('q4-fid-1',))}"
          f" 归属={_read(str(SCRATCH), 'select reviewed_by from audit_findings where id=?', ('q4-fid-1',))}"
          f" 链事件={_read(str(SCRATCH), 'select count(*) from audit_events')}"
          f" 计数器={_read(str(SCRATCH), 'select value from audit_seq_counter')}", flush=True)

    # ---------- 场景 B3：**真·过期读**（迟到者的 SELECT 发生在赢家提交之前）----------
    print("\n===== B3 真过期读：迟到者先读（reviewed=False）→ 赢家提交 → 迟到者 CAS =====", flush=True)
    _reset_row()
    SQL_SEEN.clear()
    async with db.session() as st:
        r3 = await st.get(AuditFinding, "q4-fid-1")
        print(f"[B3] 迟到者读到 reviewed={r3.reviewed} reviewed_by={r3.reviewed_by!r}（此刻没人批过）", flush=True)
        async with db.transaction() as ww:
            rcw = await _approve_cas(ww, "q4-fid-1", "actor-WINNER")
            await ww.flush()
            await ww.refresh(await ww.get(AuditFinding, "q4-fid-1"))
            await _chain_log(ww, "actor-WINNER")
        print(f"[B3] 赢家已提交 rowcount={rcw}，库里归属={_read(str(SCRATCH), 'select reviewed_by from audit_findings where id=?', ('q4-fid-1',))}", flush=True)
        SQL_SEEN.clear()
        rc = await _approve_cas(st, "q4-fid-1", "actor-LOSER")
        print(f"[B3] 迟到者 CAS rowcount={rc} ← 期望 0；内存对象此刻={r3.reviewed_by!r}"
              "（evaluate 把过期内存态同步成了迟到者自己）", flush=True)
        print(f"[B3] CAS 之后发出={SQL_SEEN}", flush=True)
        await st.refresh(r3)
        print(f"[B3] refresh 之后累计发出={SQL_SEEN}", flush=True)
        print(f"[B3] 409 文案会说：已由 {r3.reviewed_by} 复核 ← 必须是赢家", flush=True)
        await st.rollback()
    print(f"[B3] 收尾库里归属={_read(str(SCRATCH), 'select reviewed_by from audit_findings where id=?', ('q4-fid-1',))}"
          f" 链事件={_read(str(SCRATCH), 'select count(*) from audit_events')}", flush=True)

    # ---------- 场景 F：整趟事务的语句流水（BEGIN 到底有没有？写锁从哪条语句开始握？）----------
    print("\n===== F 全量语句流水（一次完整的赢家请求 + 一次完整的迟到者请求）=====", flush=True)
    _reset_row()
    SQL_SEEN.clear()
    async with db.transaction() as sf:
        rowf = await sf.get(AuditFinding, "q4-fid-1")
        await _approve_cas(sf, "q4-fid-1", "actor-F")
        await sf.flush()
        await sf.refresh(rowf)
        await _chain_log(sf, "actor-F")
    print("[F/赢家] 语句序列：", flush=True)
    for i, q in enumerate(SQL_SEEN):
        print(f"    {i:2d}. {q}", flush=True)

    SQL_SEEN.clear()

    class _ConflictF(Exception):
        pass

    try:
        async with db.transaction() as sg:
            rowg = await sg.get(AuditFinding, "q4-fid-1")
            rcg = await _approve_cas(sg, "q4-fid-1", "actor-G")
            if rcg == 0:
                await sg.refresh(rowg)
                raise _ConflictF()
    except _ConflictF:
        pass
    print("[F/迟到者] 语句序列：", flush=True)
    for i, q in enumerate(SQL_SEEN):
        print(f"    {i:2d}. {q}", flush=True)

    await db.close()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except Exception:
        traceback.print_exc()
        sys.exit(1)
