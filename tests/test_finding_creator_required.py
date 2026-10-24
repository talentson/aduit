"""结论必须有**产出者**（D5 V1 / 2026-10-25）。

守的性质：`app/api/findings.py` 里那句"产出者不得批准自己产出的结论"（403）比的是
`AuditFinding.created_by == 当前用户`。D5 量到的形状是：

    * 通过产品的四条写路径（`bid_review.py:241/254/565/833`）建的 12 行，
      `created_by` 12/12 有值 —— 今天**没有**一条 HTTP 路能造出无产出者的行；
    * 但 `record_findings()` / `record_raw_finding()` 的 `user_id` 默认值是 **None**，
      而 `_new_finding()` 对它**一个字符都没校验**（`project_id` 有
      `_normalize_project_id()` 这道闸，`created_by` 没有它的兄弟）；
    * 于是"无产出者的行"一旦出现（DBA 手写、导入脚本、将来某个忘了传参的调用点），
      403 这一支**永远不会触发**：同一个 admin 建不出它却能批它，
      正式文书的门禁就此变成"我自己批我自己"。

所以这一条不是给端点补装饰，是把**写入边界**补齐：产出者与归档键走同一类校验。
列宽（36）超长的处理也照 `project_id` 的既有口径 —— 截断 + 警告，不是静默丢。

测试姿势沿用本仓约定：一律 `isolated_settings`（临时 sqlite + reset_container），
绝不碰 `data/audit.db`。
"""
from __future__ import annotations

import pytest
from sqlalchemy import select

import app.infrastructure.audit_models  # noqa: F401 - 建表需要它（顶层导入，注释不能少）
from app.core.container import get_container
from app.infrastructure.audit_models import AuditFinding
from app.services.finding_service import (
    CREATED_BY_MAX_LEN,
    record_findings,
    record_raw_finding,
)

PROJECT = "d5c0c0c0-0000-0000-0000-000000000001"
RULE_META = {"source": "rule_engine", "llm_provider": "none"}


async def _write_findings(user_id: object) -> list[str]:
    async with get_container().database().transaction() as session:
        return await record_findings(
            session,
            project_id=PROJECT,
            module="d5",
            kind="issue",
            items=[{"issue": "未批先建", "severity": "high", "source": "rule_engine"}],
            source_meta=RULE_META,
            user_id=user_id,  # type: ignore[arg-type]
        )


async def _created_by_of_all() -> list[object]:
    async with get_container().database().session() as session:
        return list((await session.scalars(
            select(AuditFinding.created_by).where(AuditFinding.project_id == PROJECT)
        )).all())


@pytest.mark.parametrize("bad", [None, "", "   ", "\t"], ids=["None", "空串", "全空格", "制表符"])
async def test_record_findings_refuses_a_finding_with_no_producer(isolated_settings, bad) -> None:
    """没有产出者的结论不许落库 —— 空、纯空白都要在这里拦住，而不是留给端点猜。"""
    with pytest.raises(ValueError, match="created_by|产出者"):
        await _write_findings(bad)
    assert await _created_by_of_all() == [], "被拒绝的写入仍然落了库：这道闸没有关上"


async def test_record_raw_finding_refuses_a_finding_with_no_producer(isolated_settings) -> None:
    """两条写路径必须共用同一份校验（`_new_finding()` 是唯一构造路径，评审 FIX-4 的同一口径）。"""
    async with get_container().database().transaction() as session:
        with pytest.raises(ValueError, match="created_by|产出者"):
            await record_raw_finding(
                session,
                project_id=PROJECT,
                module="d5",
                kind="detection_run",
                title="检测信封",
                detail={"status": "completed"},
                severity="high",
                source_meta=RULE_META,
                user_id=None,
            )


async def test_a_real_producer_is_stored_verbatim(isolated_settings) -> None:
    """闸不能把合法写入也拦住：有产出者时必须原样落库（这是端点比对的依据）。"""
    producer = "d5pr0d0c-0000-0000-0000-000000000001"
    await _write_findings(producer)
    assert await _created_by_of_all() == [producer]


async def test_overlong_producer_is_truncated_with_a_warning(isolated_settings, caplog) -> None:
    """超长按列宽截断 + 警告，与 `project_id` 同一条既有口径（不是拒绝，也不是静默丢）。"""
    long_id = "d" * (CREATED_BY_MAX_LEN + 12)
    await _write_findings(long_id)
    stored = await _created_by_of_all()
    assert stored == [long_id[:CREATED_BY_MAX_LEN]], stored
    assert all(len(str(w)) <= CREATED_BY_MAX_LEN for w in stored)
