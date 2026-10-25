"""留痕的三条硬性质：拒绝几次就有几条痕、业务没写成时痕也不许在、有写锁时请求不许变 500。

出处是 D5 复审的两条判据（`.superpowers/d5/verify/D5_review_R1.md` N-R1-1 残留 / N-R1-5）：

* **N-R1-1 残留**：第二轮我只做到"写不上时响应会说 `degraded`"。复审判这不够 ——
  要数**条数**：拒绝 N 次，链上就必须多 N 条 `finding_review_denied`。
  "有没有一条"可以被空真糊过去，"N 次 = N 条"不能。
* **N-R1-5**：同事务那一侧也要钉 —— 业务写失败时**不许留下孤儿痕**；
  另一侧（独立短事务）在有人压着写锁时请求必须仍是 200。
  这两条今天都成立，本文件因此是**保护性桩**：将来有人"顺手改成先写痕再写业务"或
  "顺手把留痕失败升级成 500"，这里要红，而不是等一次真实事故里发现痕迹与事实对不上。

判据上的一句诚实话（复审原文是"每条拒绝 <5s"）：那句话在本仓**不是无条件成立**，
两个常数可以从源码量出来 —— `app/infrastructure/database.py:59,71` 给每个连接下
`busy_timeout=30000`，`app/services/chain_audit.py:654` 的独立留痕重试 3 次
（间隔 0.15s + 0.30s）⇒ 有一个**外部**写者压着锁时，最坏 ≈ 90.45s 才回来说"没写上"。
所以下面钉的是"没人抢的时候单条 <5s"，以及"有锁时仍是 200 且如实交代"，
但**不**把 "<5s" 写成无条件承诺 —— 那会是另一种假绿。

测试姿势：`isolated_settings` / `client`，临时 sqlite，绝不碰 `data/audit.db`。
"""
from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

import app.infrastructure.audit_models  # noqa: F401 - 建表需要它
from app.core.audit_log import get_chain_logger
from app.core.container import get_container
from app.infrastructure.audit_models import AuditEvent
from app.infrastructure.models import Project, Report
from app.services.finding_service import record_raw_finding

RULE_META = {"source": "rule_engine", "llm_provider": "none"}
DENIED = "finding_review_denied"


async def _count_action(action: str) -> int:
    async with get_container().database().session() as session:
        return int((await session.scalar(
            select(func.count()).select_from(AuditEvent).where(AuditEvent.action == action)
        )) or 0)


async def _count_all_events() -> int:
    async with get_container().database().session() as session:
        return int((await session.scalar(select(func.count()).select_from(AuditEvent))) or 0)


async def _chain_actions() -> list[str]:
    async with get_container().database().session() as session:
        return [str(a) for a in (await session.scalars(select(AuditEvent.action))).all()]


async def _selfauthored_finding(project_id: str, user_id: str) -> str:
    async with get_container().database().transaction() as session:
        session.add(Project(id=project_id, name="留痕条数项目", created_by=user_id))
        return await record_raw_finding(
            session, project_id=project_id, module="d5", kind="issue",
            title="同一账户出保证金", severity="high", detail={},
            source_meta=RULE_META, user_id=user_id,
        )


async def test_n_denials_leave_exactly_n_trail_rows(client: TestClient, auth_headers) -> None:
    """拒绝 5 次 ⇒ 链上恰好多 5 条，且一条"批准"都不许多出来（N-R1-1 的残留判据）。"""
    n = 5
    me = client.get("/api/v1/auth/me", headers=auth_headers).json()["data"]
    fid = await _selfauthored_finding("d5e50000-0000-4000-8000-000000000001", str(me["id"]))

    before = await _count_action(DENIED)
    elapsed: list[float] = []
    for _ in range(n):
        started = time.monotonic()
        r = client.post(f"/api/v1/findings/{fid}/review", headers=auth_headers, json={"reviewed": True})
        elapsed.append(time.monotonic() - started)
        assert r.status_code == 403, f"这不是拒绝路径，条数判据失去对象：{r.status_code}"

    after = await _count_action(DENIED)
    assert after - before == n, f"拒绝了 {n} 次，链上只多出 {after - before} 条 —— 被吞掉的正是取证要的"
    assert "finding_reviewed" not in await _chain_actions(), "被拒绝的那几趟不该同时写出「已批准」"
    # 没有竞争者时单条拒绝必须快（有外部写者时不承诺这个数，理由见文件头）
    assert max(elapsed) < 5.0, [round(e, 2) for e in elapsed]


async def test_business_failure_rolls_back_its_own_trail(isolated_settings) -> None:
    """同事务那一侧：业务写没做成，链上那一行也不许在（孤儿痕 = 痕迹与事实分家）。"""
    before = await _count_all_events()
    with pytest.raises(IntegrityError):
        async with get_container().database().transaction() as session:
            # 先写痕 —— 这正是产品里 `report_finalized` 那一族的顺序
            await get_chain_logger().log(
                session, action="orphan_probe_finalized", status_code=200, resource="report:orphan-probe"
            )
            # 再让业务写失败：`reports.project_id` 是 NOT NULL
            session.add(Report(
                id="d5e50000-0000-4000-8000-000000000009", project_id=None,
                title="写不成的文书", format="markdown", content="x", status="draft",
            ))
            await session.flush()

    after = await _count_all_events()
    assert after == before, f"业务回滚了，链上却多了 {after - before} 行 —— 那些痕迹指认的文书从没存在过"
    assert "orphan_probe_finalized" not in await _chain_actions()


async def test_logout_still_returns_200_while_a_writer_holds_the_lock(
    client: TestClient, auth_headers, isolated_settings
) -> None:
    """有人压着写锁时，登出必须仍是 200 并如实交代痕写没写上 —— 不许升级成 500（N-R1-5）。

    锁是真的：**先证再测**。拿第三条连接去写，拿到 `database is locked` 才继续。
    这一步不是仪式 —— 复审那台仪器就红在这里：`review_q2_busylock.py` 的案例 A 里
    所谓"持锁"其实是个 no-op 对照（ProgrammingError，锁从来没被持有），量到的现象是假的。
    两个连接都开 `check_same_thread=False`：释放动作由一条计时线程做，
    sqlite 默认的同线程检查会先把测试本身炸掉 —— 那也是一种"锁没真的持有"。
    """
    url = str(isolated_settings.database_url)
    assert url.startswith("sqlite"), f"这条测的是 sqlite 的写锁语义：{url.split('://', 1)[0]}"
    db_path = Path(url.split("///", 1)[1].split("?")[0])
    assert db_path.exists(), f"临时库还没建出来，测不了锁：{db_path}"

    holder = sqlite3.connect(str(db_path), timeout=0, isolation_level=None, check_same_thread=False)
    probe = sqlite3.connect(str(db_path), timeout=0, isolation_level=None)

    def _release() -> None:
        if holder.in_transaction:
            holder.execute("COMMIT")

    try:
        holder.execute("BEGIN IMMEDIATE")
        with pytest.raises(sqlite3.OperationalError):
            probe.execute("CREATE TABLE _lock_probe_control (x INTEGER)")

        gate = threading.Event()

        def _hold_then_release() -> None:
            if not gate.wait(1.0):
                _release()

        ticker = threading.Thread(target=_hold_then_release, daemon=True)
        ticker.start()
        try:
            started = time.monotonic()
            r = client.post("/api/v1/auth/logout", headers=auth_headers)
            waited = time.monotonic() - started
        finally:
            gate.set()
            ticker.join(timeout=5)
    finally:
        _release()
        for conn in (probe, holder):
            try:
                conn.close()
            except sqlite3.Error:
                pass

    assert r.status_code == 200, f"锁把一次登出顶成了 {r.status_code}：{r.text[:200]}"
    body = r.json()["data"]
    # 锁只 hold 了 1 秒：重试预算内应当赶上；真赶不上也必须说 degraded —— 两种都算通过，
    # 这条测的是"不许变成 500/不许静默"，不是"一定能赶上"。
    assert body.get("trail") in ("ok", "degraded"), body
    assert waited < 20.0, round(waited, 2)
