"""审计结论落库（Phase 1 Task 3）。

守的是一条硬性质：围标串标 / 合规 / 检测结论必须活过进程重启。
此前它们只住在 app/api/bid_review.py 的模块级 dict 里，重启即静默清零——而审计
结论是要被追责的证据，"重启即失效"不可接受。

R1：全部用例走 isolated_settings（临时 sqlite 文件 + reset_container），绝不碰
开发库 data/audit.db。新模型必须在数据库初始化之前被导入，否则非生产环境的
create_all(checkfirst=True) 建不出这张表（app/infrastructure/database.py:111-120）。
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

# 新模型在这里被导入即注册进 Base.metadata；非生产环境的 create_all(checkfirst=True)
# 只会建出"已被导入的"表，所以这一行不能少（R1）。
import app.infrastructure.audit_models  # noqa: F401
from app.core.container import get_container
from app.services.finding_service import (
    delete_findings_by_ref,
    find_findings_by_ref,
    legacy_payload,
    list_findings,
    record_findings,
    record_raw_finding,
)

PROJECT = "11111111-1111-1111-1111-111111111111"
USER = "00000000-0000-0000-0000-000000000001"
RULE_META = {"source": "rule_engine", "llm_provider": "none"}


async def test_findings_survive_session_and_are_queryable(isolated_settings) -> None:
    """事务提交 → 引擎重启 → 另一个 session 仍能读回同一条结论。"""
    db = get_container().database()

    async with db.transaction() as session:
        ids = await record_findings(
            session,
            project_id=PROJECT,
            module="bid_review",
            kind="collusion",
            items=[{"issue": "围标串标", "severity": "high", "source": "rule_engine"}],
            source_meta=RULE_META,
            user_id=USER,
        )
    assert len(ids) == 1

    # close() dispose 连接池并把 _initialized 置 False，下一次 session() 会重新
    # init()：这就是"重启"的最小等价物。
    await db.close()

    async with db.session() as session:
        rows = await list_findings(session, project_id=PROJECT, module="bid_review")
    assert [r.title for r in rows] == ["围标串标"]
    assert rows[0].severity == "high"
    assert rows[0].source == "rule_engine"
    assert rows[0].kind == "collusion"
    assert rows[0].created_by == USER
    assert json.loads(rows[0].detail_json)["issue"] == "围标串标"


async def test_record_findings_drops_untitled_items(isolated_settings) -> None:
    """没有标题的条目不入库，但必须留警告，不能静默吞掉结论。"""
    db = get_container().database()
    async with db.transaction() as session:
        ids = await record_findings(
            session,
            project_id=PROJECT,
            module="bid_review",
            kind="collusion",
            items=[{"issue": "   "}, {"severity": "high"}, {"title": "陪标特征"}],
            source_meta=RULE_META,
            user_id=USER,
        )
    assert ids  # 只有带标题的那条进来
    assert len(ids) == 1
    async with db.session() as session:
        rows = await list_findings(session, project_id=PROJECT, module="bid_review")
    assert [r.title for r in rows] == ["陪标特征"]


async def test_list_findings_filters_by_kind(isolated_settings) -> None:
    """R5：detection_run（信封）与 detection（结论）必须能分开取。"""
    db = get_container().database()
    async with db.transaction() as session:
        await record_findings(
            session,
            project_id=PROJECT,
            module="bid_review",
            kind="collusion",
            items=[{"issue": "围标串标"}],
            source_meta=RULE_META,
            user_id=USER,
        )
        await record_raw_finding(
            session,
            project_id=PROJECT,
            module="bid_review",
            kind="detection_run",
            title="检测 XX工程招标项目",
            detail={"detection_id": "cd-20261018100000", "summary": {"risk_level": "高风险"}},
            source_meta=RULE_META,
            user_id=USER,
        )
    async with db.session() as session:
        runs = await list_findings(session, module="bid_review", kind="detection_run")
        all_rows = await list_findings(session, module="bid_review")
    assert [r.kind for r in runs] == ["detection_run"]
    assert {r.kind for r in all_rows} == {"collusion", "detection_run"}


async def test_provenance_is_never_invented(isolated_settings) -> None:
    """R6：规则引擎的产出只能是 rule_engine + llm_provider=none。"""
    db = get_container().database()
    async with db.transaction() as session:
        await record_findings(
            session,
            project_id=PROJECT,
            module="bid_review",
            kind="compliance",
            items=[{"issue": "应招未招", "severity": "重大"}],
            source_meta=RULE_META,
            user_id=USER,
        )
    async with db.session() as session:
        rows = await list_findings(session, project_id=PROJECT, kind="compliance")
    assert rows[0].source == "rule_engine"
    assert rows[0].llm_provider == "none"


async def test_raw_finding_keeps_payload_verbatim_and_rebuilds_legacy_shape(isolated_settings) -> None:
    """信封行必须能原样还原历史响应（R5 的 rebuild 规则）。"""
    payload = {
        "detection_id": "cd-20261018100001",
        "status": "completed",
        "findings": [{"title": "报价高度趋同", "severity": "重要"}],
    }
    db = get_container().database()
    async with db.transaction() as session:
        row_id = await record_raw_finding(
            session,
            project_id="cd-20261018100001",
            module="bid_review",
            kind="detection_run",
            title="检测 未知项目",
            detail=payload,
            severity="高",
            source_meta=RULE_META,
            user_id=USER,
        )
    assert row_id
    async with db.session() as session:
        rows = await find_findings_by_ref(session, module="bid_review", ref="cd-20261018100001")
    assert len(rows) == 1
    rebuilt = legacy_payload(rows[0])
    assert rebuilt["detection_id"] == "cd-20261018100001"
    assert rebuilt["findings"] == payload["findings"]
    assert rebuilt["status"] == "completed"
    assert rebuilt["id"] == rows[0].id
    assert rebuilt["created_at"] == rows[0].created_at.isoformat()


async def test_find_by_ref_falls_back_to_detail_when_project_is_real(isolated_settings) -> None:
    """写入时带了真实 project_id，则只能靠 detail 里的运行编号找回（N42 的债）。"""
    db = get_container().database()
    async with db.transaction() as session:
        await record_raw_finding(
            session,
            project_id=PROJECT,
            module="bid_review",
            kind="detection_run",
            title="检测 有项目上下文的一次检测",
            detail={"detection_id": "cd-20261018100002", "summary": {}},
            source_meta=RULE_META,
            user_id=USER,
        )
    async with db.session() as session:
        by_ref = await find_findings_by_ref(session, module="bid_review", ref="cd-20261018100002")
        missing = await find_findings_by_ref(session, module="bid_review", ref="cd-00000000000000")
    assert [r.title for r in by_ref] == ["检测 有项目上下文的一次检测"]
    assert missing == []


async def test_delete_findings_by_ref_removes_whole_run(isolated_settings) -> None:
    db = get_container().database()
    async with db.transaction() as session:
        await record_raw_finding(
            session,
            project_id="cd-20261018100003",
            module="bid_review",
            kind="detection_run",
            title="检测 待删除",
            detail={"detection_id": "cd-20261018100003"},
            source_meta=RULE_META,
            user_id=USER,
        )
        await record_findings(
            session,
            project_id="cd-20261018100003",
            module="bid_review",
            kind="detection",
            items=[{"title": "同一批投标人", "detection_id": "cd-20261018100003"}],
            source_meta=RULE_META,
            user_id=USER,
        )
    async with db.transaction() as session:
        removed = await delete_findings_by_ref(
            session,
            module="bid_review",
            ref="cd-20261018100003",
            kinds=("detection_run", "detection"),
        )
    assert removed == 2
    async with db.session() as session:
        assert await list_findings(session, module="bid_review") == []


@pytest.mark.parametrize("ref", ["", None])
async def test_find_by_ref_requires_a_ref(isolated_settings, ref) -> None:
    """空 ref 不得退化成"返回全部"——那会把别人的结论喂给调用方。"""
    db = get_container().database()
    async with db.session() as session:
        assert await find_findings_by_ref(session, module="bid_review", ref=ref) == []


async def test_list_findings_limit_is_capped(isolated_settings) -> None:
    db = get_container().database()
    async with db.transaction() as session:
        await record_findings(
            session,
            project_id=PROJECT,
            module="bid_review",
            kind="collusion",
            items=[{"issue": f"结论 {i}"} for i in range(3)],
            source_meta=RULE_META,
            user_id=USER,
        )
    async with db.session() as session:
        assert len(await list_findings(session, module="bid_review", limit=9999)) == 3


def test_findings_endpoint_lists_persisted_rows(client: TestClient, auth_headers) -> None:
    """R3：路由必须真的挂上（v1/router.py 的循环会把 ImportError 咽成警告）。"""
    r = client.get("/api/v1/findings?module=bid_review", headers=auth_headers)
    assert r.status_code == 200, r.text[:200]
    body = r.json()
    assert body["code"] == 0
    assert isinstance(body["data"]["items"], list)
    assert body["data"]["total"] == len(body["data"]["items"])


def test_findings_endpoint_needs_no_trailing_slash(client: TestClient, auth_headers) -> None:
    """`@router.get("")` 才是对的："/" 会引入 307 重定向。"""
    r = client.get("/api/v1/findings", headers=auth_headers, follow_redirects=False)
    assert r.status_code == 200, r.text[:200]


def test_findings_endpoint_rejects_anonymous(client: TestClient) -> None:
    assert client.get("/api/v1/findings").status_code == 401


async def test_findings_endpoint_serializes_detail(client: TestClient, auth_headers) -> None:
    """返回的是显式投影 + 解析后的 detail，绝不把 ORM 对象直接吐出去。

    （async + TestClient 混用的姿势沿用 tests/test_security_authorization.py:115。）
    """
    project = "22222222-2222-2222-2222-222222222222"
    db = get_container().database()
    async with db.transaction() as session:
        await record_findings(
            session,
            project_id=project,
            module="bid_review",
            kind="detection",
            items=[{"issue": "三家投标人 MAC 地址相同", "severity": "high"}],
            source_meta=RULE_META,
            user_id=USER,
        )

    r = client.get(f"/api/v1/findings?project_id={project}&kind=detection", headers=auth_headers)
    assert r.status_code == 200, r.text[:200]
    items = r.json()["data"]["items"]
    assert len(items) == 1
    item = items[0]
    assert set(item) == {
        "id",
        "project_id",
        "module",
        "kind",
        "title",
        "severity",
        "source",
        "llm_provider",
        "reviewed",
        "created_by",
        "created_at",
        "detail",
    }
    assert item["title"] == "三家投标人 MAC 地址相同"
    assert item["source"] == "rule_engine"
    assert item["llm_provider"] == "none"
    assert item["reviewed"] is False
    # SQLite 的 DATETIME 不落 tzinfo，回读是朴素时间；这里只校验序列化成了 ISO 串
    assert isinstance(item["created_at"], str) and len(item["created_at"]) >= 19
    assert item["detail"]["severity"] == "high"
