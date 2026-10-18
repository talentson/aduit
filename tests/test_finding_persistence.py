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


# ══════════════════════════════════════════════════════════════════
# 第二步（R4/R5/R6）：bid_review 三类内存结论改写入 audit_findings
#
# 这些路由此前 0 条测试覆盖（R5），所以下面每一条既验"落库"也验"响应形状不变"。
# ══════════════════════════════════════════════════════════════════

BR = "/api/v1/bid-review"

# 两个投标人同 MAC / 同法人 / 同设备 / 同正文 —— 规则引擎必然出结论
RIGGED_BIDDERS = [
    {
        "bidder_id": "B1",
        "company_name": "甲建设公司",
        "legal_person": "张三",
        "mac_address": "AA:BB:CC:DD:EE:F1",
        "phone": "13800000000",
        "device_fingerprint": "DEV-ABC",
        "bid_price": 100.0,
        "text_content": "本工程采用钢筋混凝土结构，基础采用独立基础。投标有效期90天。",
    },
    {
        "bidder_id": "B2",
        "company_name": "乙建设公司",
        "legal_person": "张三",
        "mac_address": "AA:BB:CC:DD:EE:F1",
        "phone": "13800000000",
        "device_fingerprint": "DEV-ABC",
        "bid_price": 101.0,
        "text_content": "本工程采用钢筋混凝土结构，基础采用独立基础。投标有效期90天。",
    },
]


def _findings_for(client: TestClient, headers: dict, **params) -> list[dict]:
    r = client.get("/api/v1/findings", headers=headers, params={"module": "bid_review", **params})
    assert r.status_code == 200, r.text[:200]
    return r.json()["data"]["items"]


def test_bid_review_in_memory_stores_are_gone() -> None:
    """R5：三个 dict 必须整体消失，而不是留一个"写了不读"的缓存。"""
    import app.api.bid_review as br

    for name in ("_detection_results", "_collusion_records", "_compliance_records"):
        assert not hasattr(br, name), f"{name} 仍在模块里，说明读路径还没搬进数据库"


def test_collusion_detect_persists_envelope_and_conclusions(client: TestClient, auth_headers) -> None:
    """检测运行 = 1 条 detection_run 信封 + N 条 detection 结论（R5）。"""
    r = client.post(
        f"{BR}/collusion/detect",
        json={"project_name": "落库验证工程", "control_price": 200.0, "bidders": RIGGED_BIDDERS},
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text[:300]
    data = r.json()["data"]
    detection_id = data["detection_id"]
    assert data["status"] == "completed"
    assert len(data["findings"]) > 0, "样本应当命中规则引擎"

    runs = _findings_for(client, auth_headers, kind="detection_run")
    run = next((i for i in runs if i["detail"].get("detection_id") == detection_id), None)
    assert run is not None, "检测运行没有落库"
    assert run["title"] == "检测 落库验证工程"
    assert run["source"] == "rule_engine" and run["llm_provider"] == "none"
    # 信封必须能还原历史响应：summary/risk_score 是审计员看到的风险口径，重启后不能变
    assert run["detail"]["summary"]["risk_level"] == data["summary"]["risk_level"]
    assert run["detail"]["risk_summary"] == data["risk_summary"]
    assert run["detail"]["status"] == "completed"

    conclusions = _findings_for(client, auth_headers, kind="detection")
    mine = [i for i in conclusions if i["detail"].get("detection_id") == detection_id]
    assert len(mine) == len(data["findings"])
    assert {i["title"] for i in mine} == {f["title"] for f in data["findings"]}
    assert all(i["source"] == "rule_engine" and i["llm_provider"] == "none" for i in mine)


def test_collusion_evidence_chain_and_matrix_read_from_db(client: TestClient, auth_headers) -> None:
    r = client.post(
        f"{BR}/collusion/detect",
        json={"project_name": "读库验证", "control_price": 200.0, "bidders": RIGGED_BIDDERS},
        headers=auth_headers,
    )
    detection_id = r.json()["data"]["detection_id"]

    chain = client.get(f"{BR}/collusion/evidence-chain", params={"detection_id": detection_id}, headers=auth_headers)
    assert chain.status_code == 200, chain.text[:300]
    body = chain.json()["data"]
    for key in ("detection_id", "categories", "overall_completeness", "is_complete_chain", "gap_actions"):
        assert key in body, f"历史响应缺键: {key}"

    matrix = client.get(f"{BR}/collusion/similarity-matrix", params={"detection_id": detection_id}, headers=auth_headers)
    assert matrix.status_code == 200, matrix.text[:300]
    mbody = matrix.json()["data"]
    assert set(mbody) == {"matrix", "bidders", "summary"}
    assert set(mbody["bidders"]) == {"甲建设公司", "乙建设公司"}

    # 未知 ID 仍是 404 / 空结构（历史行为）
    missing = client.get(f"{BR}/collusion/evidence-chain", params={"detection_id": "cd-not-exist"}, headers=auth_headers)
    assert missing.status_code == 404
    empty = client.get(f"{BR}/collusion/similarity-matrix", params={"detection_id": "cd-not-exist"}, headers=auth_headers)
    assert empty.status_code == 200 and empty.json()["data"]["matrix"] == []


def test_collusion_results_lists_persisted_runs(client: TestClient, auth_headers) -> None:
    r = client.post(
        f"{BR}/collusion/detect",
        json={"project_name": "列表验证", "control_price": 200.0, "bidders": RIGGED_BIDDERS},
        headers=auth_headers,
    )
    detection_id = r.json()["data"]["detection_id"]

    listing = client.get(f"{BR}/collusion/results", params={"page": 1, "page_size": 20}, headers=auth_headers)
    assert listing.status_code == 200, listing.text[:300]
    body = listing.json()["data"]
    assert set(body) == {"items", "total", "page", "page_size"}
    hit = next((i for i in body["items"] if i.get("detection_id") == detection_id), None)
    assert hit is not None, "重启后 /collusion/results 列不出历史检测"
    assert hit["status"] == "completed"
    assert hit["findings"], "信封 detail 必须原样带回 findings"
    assert hit["created_at"] and hit["id"] and hit["finding_id"]
    assert body["total"] >= len(body["items"])


def test_screen_cross_project_persists_envelope_and_conclusions(client: TestClient, auth_headers) -> None:
    projects = [
        {
            "project_name": f"P{i}",
            "purchase_engineer": "张工",
            "bidders": [
                {"company_name": "A1", "is_winner": True, "bid_price": 100.0,
                 "parent_company": "X集团", "invitation_type": "public"},
                {"company_name": "A2", "is_winner": False, "bid_price": 105.0,
                 "parent_company": "X集团", "invitation_type": "public"},
                {"company_name": "B", "is_winner": False, "bid_price": 210.0,
                 "invitation_type": "directed"},
            ],
        }
        for i in range(1, 6)
    ]
    r = client.post(f"{BR}/collusion/screen-cross-project", json={"projects": projects}, headers=auth_headers)
    assert r.status_code == 200, r.text[:300]
    data = r.json()["data"]
    screening_id = data["screening_id"]
    assert len(data["findings"]) > 0

    runs = _findings_for(client, auth_headers, kind="detection_run")
    run = next((i for i in runs if i["detail"].get("screening_id") == screening_id), None)
    assert run is not None
    assert run["title"] == "跨项目筛查 5 个项目"
    # 筛查的 summary 带风险口径，重启后必须原样恢复
    assert run["detail"]["summary"] == data["summary"]

    conclusions = _findings_for(client, auth_headers, kind="detection")
    mine = [i for i in conclusions if i["detail"].get("screening_id") == screening_id]
    assert len(mine) == len(data["findings"])


def test_collusion_records_crud_roundtrip(client: TestClient, auth_headers) -> None:
    created = client.post(
        f"{BR}/collusion/records",
        json={"title": "围标线索待核实", "severity": "high", "note": "同 MAC"},
        headers=auth_headers,
    )
    assert created.status_code == 200, created.text[:300]
    rec = created.json()["data"]
    assert set(rec) >= {"id", "status", "created_by", "created_at", "title", "severity", "note"}
    record_id = rec["id"]

    listing = client.get(f"{BR}/collusion/records", headers=auth_headers)
    assert listing.status_code == 200
    body = listing.json()["data"]
    assert set(body) == {"items", "total", "page", "page_size"}
    hit = next((i for i in body["items"] if i["id"] == record_id), None)
    assert hit is not None, "记录 ID 必须仍然是客户端手里的那个句柄"
    assert hit["title"] == "围标线索待核实"
    assert hit["note"] == "同 MAC"
    assert hit["finding_id"], "同时暴露 audit_findings 行 ID"

    found = client.get(f"{BR}/records/{record_id}", headers=auth_headers)
    assert found.status_code == 200
    assert found.json()["data"]["title"] == "围标线索待核实"

    deleted = client.delete(f"{BR}/collusion/records/{record_id}", headers=auth_headers)
    assert deleted.status_code == 200 and deleted.json()["data"]["deleted"] is True
    after = client.get(f"{BR}/collusion/records", headers=auth_headers).json()["data"]["items"]
    assert all(i["id"] != record_id for i in after)
    unknown = client.get(f"{BR}/records/{record_id}", headers=auth_headers)
    assert unknown.json()["data"]["status"] == "unknown"


def test_compliance_records_crud_roundtrip(client: TestClient, auth_headers) -> None:
    created = client.post(
        f"{BR}/compliance/records",
        json={"name": "招标程序合规复核", "severity": "重大"},
        headers=auth_headers,
    )
    assert created.status_code == 200, created.text[:300]
    record_id = created.json()["data"]["id"]

    listed = client.get(f"{BR}/compliance/records", headers=auth_headers).json()["data"]
    assert set(listed) == {"items", "total", "page", "page_size"}
    hit = next((i for i in listed["items"] if i["id"] == record_id), None)
    assert hit is not None
    assert hit["name"] == "招标程序合规复核"

    single = client.get(f"{BR}/compliance/records/{record_id}", headers=auth_headers)
    assert single.status_code == 200
    assert single.json()["data"]["name"] == "招标程序合规复核"

    assert client.delete(f"{BR}/compliance/records/{record_id}", headers=auth_headers).status_code == 200
    gone = client.get(f"{BR}/compliance/records/{record_id}", headers=auth_headers)
    assert gone.json()["data"] == {"id": record_id, "status": "unknown"}

    rows = _findings_for(client, auth_headers, kind="compliance")
    assert all(r["id"] != record_id for r in rows)


def test_records_aggregate_merges_db_rows_and_remaining_memory(client: TestClient, auth_headers) -> None:
    """/records 仍是聚合视图：已迁移的走库，未迁移的（full review）留在内存。"""
    cr = client.post(f"{BR}/collusion/records", json={"title": "聚合-串标"}, headers=auth_headers).json()["data"]["id"]
    cpr = client.post(f"{BR}/compliance/records", json={"title": "聚合-合规"}, headers=auth_headers).json()["data"]["id"]
    fr = client.post(f"{BR}/full-review/records", json={"title": "聚合-全流程"}, headers=auth_headers).json()["data"]["id"]

    body = client.get(f"{BR}/records", params={"page": 1, "page_size": 100}, headers=auth_headers).json()["data"]
    ids = {i["id"] for i in body["items"]}
    assert {cr, cpr, fr} <= ids, "三类来源都要出现在聚合列表里"

    deleted = client.delete(f"{BR}/records/{cr}", headers=auth_headers)
    assert deleted.json()["data"]["deleted"] is True
    after = client.get(f"{BR}/records", params={"page_size": 100}, headers=auth_headers).json()["data"]["items"]
    assert cr not in {i["id"] for i in after}
    assert fr in {i["id"] for i in after}

    # full review 记录仍然只活在内存里（本步不迁它），按 ID 直读依旧可用
    one = client.get(f"{BR}/records/{fr}", headers=auth_headers)
    assert one.json()["data"]["title"] == "聚合-全流程"


def test_delete_run_removes_envelope_and_its_conclusions(client: TestClient, auth_headers) -> None:
    r = client.post(
        f"{BR}/collusion/detect",
        json={"project_name": "删除验证", "control_price": 200.0, "bidders": RIGGED_BIDDERS},
        headers=auth_headers,
    )
    detection_id = r.json()["data"]["detection_id"]
    assert client.delete(f"{BR}/records/{detection_id}", headers=auth_headers).status_code == 200

    assert client.get(f"{BR}/collusion/evidence-chain", params={"detection_id": detection_id},
                      headers=auth_headers).status_code == 404
    runs = _findings_for(client, auth_headers, kind="detection_run")
    assert all(i["detail"].get("detection_id") != detection_id for i in runs)
    conclusions = _findings_for(client, auth_headers, kind="detection")
    assert all(i["detail"].get("detection_id") != detection_id for i in conclusions)


def test_collusion_detect_with_project_context_files_rows_under_that_project(client: TestClient, auth_headers) -> None:
    """带 project_id 时按项目归档（N42），但仍能用检测 ID 找回（find_findings_by_ref 的第二步）。"""
    project = "33333333-3333-3333-3333-333333333333"
    r = client.post(
        f"{BR}/collusion/detect",
        json={"project_id": project, "project_name": "带项目上下文", "control_price": 200.0,
              "bidders": RIGGED_BIDDERS},
        headers=auth_headers,
    )
    detection_id = r.json()["data"]["detection_id"]
    rows = _findings_for(client, auth_headers, project_id=project)
    assert any(i["kind"] == "detection_run" for i in rows)
    assert any(i["kind"] == "detection" for i in rows)
    assert client.get(f"{BR}/collusion/evidence-chain", params={"detection_id": detection_id},
                      headers=auth_headers).status_code == 200


# ─── R7 / N39：三个重新投影的端点必须带上 Task 2 的 truncated 与 provenance ───

def test_forensics_exposes_truncated_and_provenance(client: TestClient, auth_headers) -> None:
    long_text = "白条入账" + ("填充" * 6000)
    r = client.post(
        "/api/v1/analysis/forensics",
        json={"document_text": long_text},
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text[:200]
    data = r.json()["data"]
    assert data["truncated"] is True
    assert data["provenance"]["truncated"] is True
    assert "llm_provider" in data["provenance"] and "used_mock" in data["provenance"]
    # 既有键一个都不能少
    for key in ("issues", "summary", "chunks_analyzed", "duration_ms"):
        assert key in data


def test_workbench_exposes_truncated_and_provenance(client: TestClient, auth_headers) -> None:
    """工作台会据分析结果自动落证据，风险结论是否只读了半截必须跟着走。"""
    r = client.post(
        "/api/v1/analysis/workbench",
        json={"document_text": "该项目存在化整为零规避招标,白条入账,涉及金额 200万元"},
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text[:300]
    analyze = r.json()["data"]["analyze"]
    assert analyze["truncated"] is False
    assert analyze["provenance"]["llm_provider"] in {"none", "mock", "openai", "ollama", "deepseek"}
    assert analyze["provenance"]["truncated"] is False
    for key in ("source", "risk_level", "summary", "total_issues", "high_severity_count", "medium_severity_count"):
        assert key in analyze


def test_batch_exposes_truncated_and_provenance(client: TestClient, auth_headers) -> None:
    r = client.post(
        "/api/v1/analysis/batch",
        json={"documents": [{"name": "结算单", "text": "白条入账，涉及金额 200万元"}]},
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text[:300]
    results = r.json()["data"]["results"]
    assert len(results) == 1 and results[0]["ok"] is True
    assert results[0]["truncated"] is False
    assert results[0]["provenance"]["truncated"] is False
    for key in ("name", "issues_count", "high", "medium", "risk_level", "source", "summary", "issues"):
        assert key in results[0]
