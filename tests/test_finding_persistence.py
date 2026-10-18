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
import logging
import uuid

import pytest
from fastapi.testclient import TestClient

# 新模型在这里被导入即注册进 Base.metadata；非生产环境的 create_all(checkfirst=True)
# 只会建出"已被导入的"表，所以这一行不能少（R1）。
import app.infrastructure.audit_models  # noqa: F401
from app.core.container import get_container
from app.services import finding_service
from app.services.finding_service import (
    ENVELOPE_KINDS,
    MAX_LIST_LIMIT,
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
SERVICE_LOGGER = "audit.finding_service"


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
    # 三条里只有带标题的那条入库，返回的就是它那一条的行 ID
    assert len(ids) == 1
    assert isinstance(ids[0], str) and len(ids[0]) == 36
    async with db.session() as session:
        rows = await list_findings(session, project_id=PROJECT, module="bid_review")
    assert [r.title for r in rows] == ["陪标特征"]
    assert len(rows) == 1
    assert rows[0].id == ids[0]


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
        conclusions = await list_findings(session, module="bid_review")
        all_rows = await list_findings(session, module="bid_review", include_envelopes=True)
    assert [r.kind for r in runs] == ["detection_run"]
    # R5 的两套 kind 能分开取；FIX-2 之后默认列表只给结论，信封要显式点名
    assert [r.kind for r in conclusions] == ["collusion"]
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
    """FIX-3：数据条数必须多于 limit，否则"封顶"断言恒真、删掉实现也照样绿。"""
    db = get_container().database()
    async with db.transaction() as session:
        await record_findings(
            session,
            project_id=PROJECT,
            module="bid_review",
            kind="collusion",
            items=[{"issue": f"结论 {i}"} for i in range(12)],
            source_meta=RULE_META,
            user_id=USER,
        )
    async with db.session() as session:
        # 12 行数据里要 5 行 —— 旧实现（3 行数据 + limit=9999）证不了这件事
        page = await list_findings(session, module="bid_review", limit=5)
        assert len(page) == 5
        assert len({r.id for r in page}) == 5
        all_rows = await list_findings(session, module="bid_review", limit=12)
    assert len(all_rows) == 12


def test_clamp_limit_bounds_the_upper_end_only_by_the_helper() -> None:
    """FIX-3：500 的封顶用纯函数直接证，不用造 501 行假装端到端。"""
    assert MAX_LIST_LIMIT == 500
    assert finding_service._clamp_limit(10_000) == MAX_LIST_LIMIT
    assert finding_service._clamp_limit(501) == 500
    assert finding_service._clamp_limit(500) == 500
    assert finding_service._clamp_limit(5) == 5
    assert finding_service._clamp_limit(1) == 1
    # 下界也要夹住：SQLite 里 LIMIT 0 是空集、LIMIT -1 是"无限制"（全表扫描）
    assert finding_service._clamp_limit(0) == 1
    assert finding_service._clamp_limit(-5) == 1


async def test_list_findings_excludes_envelope_rows_by_default(isolated_settings) -> None:
    """FIX-2：detection_run 是信封不是结论，默认列表不能把它算进结论数。"""
    ref = "cd-20261018envelope"
    db = get_container().database()
    async with db.transaction() as session:
        await record_raw_finding(
            session,
            project_id=PROJECT,
            module="bid_review",
            kind="detection_run",
            title="检测 信封计数",
            detail={"detection_id": ref, "summary": {"risk_level": "高风险"}},
            source_meta=RULE_META,
            user_id=USER,
        )
        await record_findings(
            session,
            project_id=PROJECT,
            module="bid_review",
            kind="detection",
            items=[{"title": f"结论 {i}", "detection_id": ref} for i in range(3)],
            source_meta=RULE_META,
            user_id=USER,
        )
    async with db.session() as session:
        default_rows = await list_findings(session, project_id=PROJECT, module="bid_review")
        with_envelopes = await list_findings(
            session, project_id=PROJECT, module="bid_review", include_envelopes=True
        )
        # bid_review 的调用点全部显式给 kind，这条路必须原样可用
        explicit_run = await list_findings(session, module="bid_review", kind="detection_run")
    assert len(default_rows) == 3
    assert {r.kind for r in default_rows} == {"detection"}
    assert len(with_envelopes) == 4
    assert {r.kind for r in with_envelopes} == {"detection", "detection_run"}
    assert [r.kind for r in explicit_run] == ["detection_run"]
    assert "detection_run" in ENVELOPE_KINDS


async def test_find_by_ref_still_returns_envelope_rows(isolated_settings) -> None:
    """FIX-2 的反向保险：按编号查找（含 kinds=detection_run）不能被默认排除打断。"""
    ref = "cd-20261018findenv"
    db = get_container().database()
    async with db.transaction() as session:
        await record_raw_finding(
            session,
            project_id=ref,
            module="bid_review",
            kind="detection_run",
            title="检测 查找信封",
            detail={"detection_id": ref},
            source_meta=RULE_META,
            user_id=USER,
        )
    async with db.session() as session:
        by_run_kind = await find_findings_by_ref(
            session, module="bid_review", ref=ref, kinds=("detection_run",)
        )
        by_ref_any_kind = await find_findings_by_ref(session, module="bid_review", ref=ref)
        listed = await list_findings(session, module="bid_review", project_id=ref)
    assert [r.kind for r in by_run_kind] == ["detection_run"]
    assert [r.kind for r in by_ref_any_kind] == ["detection_run"]
    # 结论列表里则看不到它
    assert listed == []


async def test_delete_findings_by_ref_is_not_bounded_by_a_page(isolated_settings) -> None:
    """FIX-1：一次删除必须清干净整批。旧实现继承了查找分页 limit=200，
    205 条结论只删掉 200 条，剩下的因为信封行已消失而再也查不回来（孤儿行）。"""
    ref = "cd-20261018bigbatch"
    total = 205
    db = get_container().database()
    async with db.transaction() as session:
        await record_raw_finding(
            session,
            project_id=ref,
            module="bid_review",
            kind="detection_run",
            title="检测 大批量删除",
            detail={"detection_id": ref},
            source_meta=RULE_META,
            user_id=USER,
        )
        ids = await record_findings(
            session,
            project_id=ref,
            module="bid_review",
            kind="detection",
            items=[{"title": f"结论 {i}", "detection_id": ref} for i in range(total)],
            source_meta=RULE_META,
            user_id=USER,
        )
    assert len(ids) == total

    async with db.transaction() as session:
        removed = await delete_findings_by_ref(
            session, module="bid_review", ref=ref, kinds=("detection_run", "detection")
        )
    assert removed == total + 1, "删除条数必须等于插入条数（信封 + 全部结论）"

    async with db.session() as session:
        leftovers = await list_findings(
            session, module="bid_review", project_id=ref, include_envelopes=True, limit=500
        )
        assert leftovers == []
        assert await find_findings_by_ref(session, module="bid_review", ref=ref) == []


async def test_delete_findings_by_ref_also_clears_rows_filed_under_a_project(isolated_settings) -> None:
    """FIX-1 的第二种形状：结论按真实 project_id 归档、detail 里带运行编号。
    旧实现的查找先命中信封就直接返回，这些结论行会被留在库里成为孤儿。"""
    ref = "cd-20261018crossfile"
    db = get_container().database()
    async with db.transaction() as session:
        await record_raw_finding(
            session,
            project_id=ref,
            module="bid_review",
            kind="detection_run",
            title="检测 跨归档删除",
            detail={"detection_id": ref},
            source_meta=RULE_META,
            user_id=USER,
        )
        await record_findings(
            session,
            project_id=PROJECT,
            module="bid_review",
            kind="detection",
            items=[{"title": f"结论 {i}", "detection_id": ref} for i in range(2)],
            source_meta=RULE_META,
            user_id=USER,
        )
    async with db.transaction() as session:
        removed = await delete_findings_by_ref(
            session, module="bid_review", ref=ref, kinds=("detection_run", "detection")
        )
    assert removed == 3
    async with db.session() as session:
        assert await list_findings(session, module="bid_review", include_envelopes=True) == []


@pytest.mark.parametrize("bad_ref", ["", None, "   "])
async def test_delete_findings_by_ref_refuses_empty_ref(isolated_settings, bad_ref) -> None:
    """空 ref 绝不能退化成"删掉整个 module"（与查找侧同一条不变式）。"""
    ref = "cd-20261018keepme"
    db = get_container().database()
    async with db.transaction() as session:
        await record_raw_finding(
            session,
            project_id=ref,
            module="bid_review",
            kind="detection_run",
            title="检测 不该被删",
            detail={"detection_id": ref},
            source_meta=RULE_META,
            user_id=USER,
        )
    async with db.transaction() as session:
        removed = await delete_findings_by_ref(session, module="bid_review", ref=bad_ref)
    assert removed == 0
    async with db.session() as session:
        assert len(await list_findings(session, module="bid_review", include_envelopes=True)) == 1


async def test_like_pattern_escapes_sql_wildcards(isolated_settings) -> None:
    """ref 里的 % / _ 是 LIKE 通配符；删除谓词必须转义，否则一个带 % 的编号
    会把别人家的结论一起删掉。"""
    ref = "cd-2026%"
    db = get_container().database()
    async with db.transaction() as session:
        await record_raw_finding(
            session,
            project_id=PROJECT,
            module="bid_review",
            kind="detection",
            title="检测 通配符陷阱",
            detail={"detection_id": "cd-20260101"},
            source_meta=RULE_META,
            user_id=USER,
        )
    async with db.transaction() as session:
        removed = await delete_findings_by_ref(session, module="bid_review", ref=ref)
    assert removed == 0
    async with db.session() as session:
        assert len(await list_findings(session, module="bid_review", include_envelopes=True)) == 1


async def test_fabricated_source_is_stored_as_unknown_and_logged(isolated_settings, caplog) -> None:
    """FIX-5 / R6：调用方编不出来源。白名单之外的值按 unknown 存并留警告，
    绝不洗白成 rule_engine。"""
    db = get_container().database()
    with caplog.at_level(logging.WARNING, logger=SERVICE_LOGGER):
        async with db.transaction() as session:
            await record_findings(
                session,
                project_id=PROJECT,
                module="bid_review",
                kind="collusion",
                items=[{"issue": "假来源结论", "source": "gpt-4-decides"}],
                source_meta=RULE_META,
                user_id=USER,
            )
    async with db.session() as session:
        rows = await list_findings(session, project_id=PROJECT, kind="collusion")
    assert len(rows) == 1
    assert rows[0].source == "unknown"
    assert rows[0].llm_provider == "none"
    assert "未知结论来源" in caplog.text
    assert "gpt-4-decides" in caplog.text


async def test_declared_source_outside_the_dictionary_is_unknown(isolated_settings, caplog) -> None:
    """source_meta 里的假来源同样不放行（今天没有调用方这么写，primitive 也不能放行）。

    修复轮 FIX-R2f 之后两半边不再同规：`source` 是闭集词表（越界即 unknown），
    `llm_provider` 改按**形状**校验，所以这里给的是形状不合格的值（含空格与 `!`），
    而不是仅仅"词表里没有"的名字 —— 后者现在必须原样入库（见
    `test_llm_provider_is_validated_by_shape_r2`）。
    """
    db = get_container().database()
    with caplog.at_level(logging.WARNING, logger=SERVICE_LOGGER):
        async with db.transaction() as session:
            await record_raw_finding(
                session,
                project_id=PROJECT,
                module="bid_review",
                kind="detection_run",
                title="检测 伪造 meta",
                detail={"detection_id": "cd-20261018fake"},
                source_meta={"source": "claude-5", "llm_provider": "gpt-4 turbo preview!!"},
                user_id=USER,
            )
    async with db.session() as session:
        rows = await list_findings(session, project_id=PROJECT, kind="detection_run")
    assert [r.source for r in rows] == ["unknown"]
    assert [r.llm_provider for r in rows] == ["unknown"]
    assert "未知结论来源" in caplog.text
    assert "未知 LLM provider" in caplog.text


@pytest.mark.parametrize("value", ["rule_engine", "llm", "hybrid", "mock", "unknown"])
async def test_whitelisted_sources_survive(isolated_settings, value) -> None:
    """白名单内的既有词表原样入库（R6 的 rule_engine 路径不能被白名单改坏）。"""
    db = get_container().database()
    project = f"55555555-5555-5555-5555-{value:0<12}"
    assert len(project) == finding_service.PROJECT_ID_MAX_LEN
    async with db.transaction() as session:
        await record_findings(
            session,
            project_id=project,
            module="bid_review",
            kind="collusion",
            items=[{"issue": f"来源 {value}"}],
            source_meta={"source": value, "llm_provider": "none"},
            user_id=USER,
        )
    async with db.session() as session:
        rows = await list_findings(session, project_id=project, kind="collusion")
    assert [r.source for r in rows] == [value]


async def test_over_long_project_id_is_truncated_and_logged(isolated_settings, caplog) -> None:
    """FIX-6：String(36) 在 SQLite 上静默截断、在 PostgreSQL 上报 500。
    服务层统一截断 + 警告，两个后端行为一致且看得见。"""
    long_id = "p" * 60
    db = get_container().database()
    with caplog.at_level(logging.WARNING, logger=SERVICE_LOGGER):
        async with db.transaction() as session:
            await record_findings(
                session,
                project_id=long_id,
                module="bid_review",
                kind="collusion",
                items=[{"issue": "超长项目号"}],
                source_meta=RULE_META,
                user_id=USER,
            )
            await record_raw_finding(
                session,
                project_id=long_id,
                module="bid_review",
                kind="detection_run",
                title="检测 超长项目号",
                detail={"detection_id": "cd-20261018long"},
                source_meta=RULE_META,
                user_id=USER,
            )
    async with db.session() as session:
        rows = await list_findings(
            session, project_id="p" * 36, module="bid_review", include_envelopes=True, limit=500
        )
    assert len(rows) == 2
    assert all(len(r.project_id) == finding_service.PROJECT_ID_MAX_LEN for r in rows)
    assert all(r.project_id == "p" * 36 for r in rows)
    assert caplog.text.count("超长") == 2, "两条写入各留一次警告，并写明原长度"


@pytest.mark.parametrize("blank", ["", "   ", None])
async def test_blank_project_id_is_rejected(isolated_settings, blank) -> None:
    """FIX-6：project_id 既是 NOT NULL 列又是运行/记录句柄（N42），空白值必须报错，
    不能悄悄存出一个谁也查不回来的归档键。"""
    db = get_container().database()
    with pytest.raises(ValueError):
        async with db.transaction() as session:
            await record_findings(
                session,
                project_id=blank,
                module="bid_review",
                kind="collusion",
                items=[{"issue": "围标串标"}],
                source_meta=RULE_META,
                user_id=USER,
            )
    with pytest.raises(ValueError):
        async with db.transaction() as session:
            await record_raw_finding(
                session,
                project_id=blank,
                module="bid_review",
                kind="collusion",
                title="审查记录",
                detail={"id": "cr-1"},
                source_meta=RULE_META,
                user_id=USER,
            )
    async with db.session() as session:
        assert await list_findings(session, module="bid_review", include_envelopes=True) == []


def test_new_finding_is_the_only_construction_path() -> None:
    """FIX-4：AuditFinding(...) 只允许在 _new_finding 里出现一次。"""
    import inspect

    src = inspect.getsource(finding_service)
    assert src.count("AuditFinding(") == 1, "构造路径又被复制成两份了（评审 FIX-4）"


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
        # Task 5 修复轮 FIX-1：复核凭据必须说得出"谁批的/何时批的"，
        # 所以显式投影里多了这两列（本用例守的是"只给投影、不漏 ORM 对象"，
        # 键集合随投影一起更新，不是回归）。
        "reviewed_by",
        "reviewed_at",
        "created_by",
        "created_at",
        "detail",
    }
    assert item["title"] == "三家投标人 MAC 地址相同"
    assert item["source"] == "rule_engine"
    assert item["llm_provider"] == "none"
    assert item["reviewed"] is False and item["reviewed_by"] is None and item["reviewed_at"] is None
    # SQLite 的 DATETIME 不落 tzinfo，回读是朴素时间；这里只校验序列化成了 ISO 串
    assert isinstance(item["created_at"], str) and len(item["created_at"]) >= 19
    assert item["detail"]["severity"] == "high"


async def test_findings_endpoint_hides_envelope_rows_by_default(client: TestClient, auth_headers) -> None:
    """FIX-2：默认列表里一次检测 = N 条结论，不是 N+1 条；要看信封得显式 include_runs=true，
    并且响应 meta 必须把这一层口径写清楚，免得客户端把 data 当成"全部结论"。

    （async + TestClient 混用的姿势沿用 test_findings_endpoint_serializes_detail。）
    """
    project = "66666666-6666-6666-6666-666666666666"
    ref = "cd-20261018endpoint"
    db = get_container().database()
    async with db.transaction() as session:
        await record_raw_finding(
            session,
            project_id=project,
            module="bid_review",
            kind="detection_run",
            title="检测 端点计数",
            detail={"detection_id": ref},
            source_meta=RULE_META,
            user_id=USER,
        )
        await record_findings(
            session,
            project_id=project,
            module="bid_review",
            kind="detection",
            items=[{"title": f"结论 {i}", "detection_id": ref} for i in range(3)],
            source_meta=RULE_META,
            user_id=USER,
        )

    default = client.get("/api/v1/findings", params={"project_id": project}, headers=auth_headers)
    assert default.status_code == 200, default.text[:200]
    dbody = default.json()
    assert dbody["code"] == 0
    assert len(dbody["data"]["items"]) == 3, "信封行不能混进结论列表"
    assert dbody["data"]["total"] == 3
    assert {i["kind"] for i in dbody["data"]["items"]} == {"detection"}
    assert dbody["meta"]["envelopes_excluded"] is True
    assert dbody["meta"]["excluded_kinds"] == ["detection_run"]
    assert dbody["meta"]["include_runs"] is False

    with_runs = client.get(
        "/api/v1/findings",
        params={"project_id": project, "include_runs": "true"},
        headers=auth_headers,
    )
    assert with_runs.status_code == 200, with_runs.text[:200]
    wbody = with_runs.json()
    assert len(wbody["data"]["items"]) == 4
    assert wbody["data"]["total"] == 4
    assert {i["kind"] for i in wbody["data"]["items"]} == {"detection", "detection_run"}
    assert wbody["meta"]["envelopes_excluded"] is False

    # 显式 kind 优先：点名要信封就只给信封，不受默认排除影响
    only_runs = client.get(
        "/api/v1/findings",
        params={"project_id": project, "kind": "detection_run"},
        headers=auth_headers,
    )
    assert [i["kind"] for i in only_runs.json()["data"]["items"]] == ["detection_run"]
    assert only_runs.json()["meta"]["kind_filter"] == "detection_run"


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
    # 本用例的临时库里只有这一次检测：total/items 都要钉成具体值（评审 FIX-3）
    assert body["total"] == 1
    assert len(body["items"]) == 1
    assert body["page"] == 1 and body["page_size"] == 20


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
    # 信封行默认不进结论列表（FIX-2），这里要看整套就得显式 include_runs
    rows = _findings_for(client, auth_headers, project_id=project, include_runs="true")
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


# ══════════════════════════════════════════════════════════════════
# 修复轮 2（task-3-fix-2.md）：FIX-R2a … FIX-R2f
#
# 守的是一条被修复轮 1 弄丢的性质：**删除只能删"写着这个编号"的行**。
# FIX-1 把删除谓词改成 project_id / detail_json LIKE 的并集（为了不再受 200 页宽
# 截断），但读取侧的 `_REF_DETAIL_KEYS` 精确复核没有跟着搬过去 —— 于是
# DELETE /records/completed 会匹配到每一条信封（它们都写着 "status": "completed"），
# 一次请求就把无关运行的结论删干净。re-review 已用真接口复现。
# ══════════════════════════════════════════════════════════════════

_ALL_DELETE_KINDS = ("detection_run", "detection", "collusion", "compliance")


async def _headers_for_role(client: TestClient, role: str) -> dict[str, str]:
    """按角色铸一个 token（库里必须真有这个用户，否则查库式 get_current_user 给 401）。

    姿势沿用 tests/test_security_authorization.py:19-43：直接建 User 行，不走
    /auth/register（那里有 5/minute 限流，套件内会随机 429）。
    """
    from app.api.deps import get_settings
    from app.core.container import get_container
    from app.core.security import create_access_token, hash_password
    from app.infrastructure.models import User

    settings = get_settings()
    uid = str(uuid.uuid4())
    async with get_container().database().transaction() as session:
        session.add(
            User(
                id=uid,
                username=f"{role}_{uid[:8]}",
                email=f"{uid[:8]}@example.test",
                hashed_password=hash_password("Regresst!Passw0rd"),
                role=role,
                is_active=True,
            )
        )
    token = create_access_token({"sub": uid, "role": role}, settings.secret_key)
    return {"Authorization": f"Bearer {token}"}


async def _seed_run(
    session,
    *,
    handle: str,
    filed_under: str | None = None,
    detail_extra: dict | None = None,
) -> None:
    """造一次"1 信封 + 2 结论"的运行，形状与 bid_review 真实落库一致：
    信封写 `"status": "completed"`，结论写 `"severity": "medium" / "high"`，
    两边都带本次运行的编号。"""
    archive = filed_under or handle
    await record_raw_finding(
        session,
        project_id=archive,
        module="bid_review",
        kind="detection_run",
        title=f"检测 {handle}",
        detail={"detection_id": handle, "status": "completed", **(detail_extra or {})},
        source_meta=RULE_META,
        user_id=USER,
    )
    await record_findings(
        session,
        project_id=archive,
        module="bid_review",
        kind="detection",
        items=[
            {
                "title": f"{handle} 结论 1",
                "severity": "medium",
                "detection_id": handle,
                "status": "completed",
                **(detail_extra or {}),
            },
            {"title": f"{handle} 结论 2", "severity": "high", "detection_id": handle, **(detail_extra or {})},
        ],
        source_meta=RULE_META,
        user_id=USER,
    )


async def _all_rows(db) -> list:
    async with db.session() as session:
        return list(
            await list_findings(session, module="bid_review", include_envelopes=True, limit=500)
        )


async def test_delete_findings_by_ref_ignores_the_status_word_completed_r2(isolated_settings) -> None:
    """FIX-R2a：`"status": "completed"` 在每一条信封里都出现，它不是运行编号。
    ref=completed 必须删 0 行（re-review 实测这一条请求真的删掉了两次无关运行的行）。"""
    db = get_container().database()
    async with db.transaction() as session:
        await _seed_run(session, handle="cd-r2-keep-1")
        await _seed_run(session, handle="cd-r2-keep-2")

    async with db.transaction() as session:
        removed = await delete_findings_by_ref(
            session, module="bid_review", ref="completed", kinds=_ALL_DELETE_KINDS
        )
    assert removed == 0, "按通用状态词删除不得命中任何行"
    rows = await _all_rows(db)
    assert len(rows) == 6, "无关运行的信封与结论必须一根汗毛都不掉"
    assert {r.project_id for r in rows} == {"cd-r2-keep-1", "cd-r2-keep-2"}


@pytest.mark.parametrize("ref", ["medium", "high"])
async def test_delete_findings_by_ref_ignores_severity_words_r2(isolated_settings, ref) -> None:
    """FIX-R2a：每条结论的 detail 都写着 severity，ref=medium/high 不能当成编号。"""
    db = get_container().database()
    async with db.transaction() as session:
        await _seed_run(session, handle="cd-r2-sev-a")
        await _seed_run(session, handle="cd-r2-sev-b")

    async with db.transaction() as session:
        removed = await delete_findings_by_ref(session, module="bid_review", ref=ref, kinds=_ALL_DELETE_KINDS)
    assert removed == 0
    rows = await _all_rows(db)
    assert len(rows) == 6


async def test_delete_findings_by_ref_only_removes_rows_that_carry_the_ref_r2(isolated_settings) -> None:
    """FIX-R2a 的判据：真实项目 UUID 当 ref 时，只删"按这个项目归档"的行；
    detail 里**提到**这个 UUID、但句柄是另一次运行的行必须活着。"""
    other_run = "cd-r2-mentioner"
    db = get_container().database()
    async with db.transaction() as session:
        # run A：带项目上下文 → 列 project_id 就是这个 UUID（这才是该被删的）
        await _seed_run(session, handle="cd-r2-in-project", filed_under=PROJECT)
        # run B：没有项目上下文 → 句柄是它自己，只是 detail 里提到了同一个 UUID
        await _seed_run(session, handle=other_run, detail_extra={"project_id": PROJECT})

    async with db.transaction() as session:
        removed = await delete_findings_by_ref(
            session, module="bid_review", ref=PROJECT, kinds=_ALL_DELETE_KINDS
        )
    assert removed == 3, "只清掉按该 UUID 归档的那次运行（1 信封 + 2 结论）"

    rows = await _all_rows(db)
    assert [r.project_id for r in rows] == [other_run, other_run, other_run]
    assert all(r.kind in {"detection_run", "detection"} for r in rows)

    # 反向确认：按它自己的编号删，才轮到它
    async with db.transaction() as session:
        removed2 = await delete_findings_by_ref(
            session, module="bid_review", ref=other_run, kinds=_ALL_DELETE_KINDS
        )
    assert removed2 == 3
    assert await _all_rows(db) == []


async def test_delete_findings_by_ref_ignores_a_ref_only_mentioned_or_prefixed_r2(isolated_settings) -> None:
    """FIX-R2a：编号要么整串相等、要么写在 _REF_DETAIL_KEYS 上。
    （a）别的运行 detail 里把该串当成"相关编号"提了一句；（b）某行的编号以它开头。"""
    prefix_ref = "cd-2026010100000"
    db = get_container().database()
    async with db.transaction() as session:
        await _seed_run(session, handle="cd-202601010000099999")  # (b) 前缀关系
        await _seed_run(session, handle="cd-r2-mentions", detail_extra={"related_run": prefix_ref})  # (a)

    async with db.transaction() as session:
        removed = await delete_findings_by_ref(
            session, module="bid_review", ref=prefix_ref, kinds=_ALL_DELETE_KINDS
        )
    assert removed == 0
    assert len(await _all_rows(db)) == 6


def test_delete_records_completed_keeps_real_runs_r2(client: TestClient, auth_headers) -> None:
    """FIX-R2a 端到端复现：re-review 用这条请求打穿过真 API
    （`DELETE /api/v1/bid-review/records/completed` 返回 200 并毁掉两次无关检测）。"""
    r = client.post(
        f"{BR}/collusion/detect",
        json={"project_name": "误删验证", "control_price": 200.0, "bidders": RIGGED_BIDDERS},
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text[:300]
    detection_id = r.json()["data"]["detection_id"]
    conclusion_count = len(r.json()["data"]["findings"])

    hit = client.delete(f"{BR}/records/completed", headers=auth_headers)
    assert hit.status_code == 200, hit.text[:200]

    runs = _findings_for(client, auth_headers, kind="detection_run")
    assert any(i["detail"].get("detection_id") == detection_id for i in runs), "信封被误删"
    conclusions = _findings_for(client, auth_headers, kind="detection")
    mine = [i for i in conclusions if i["detail"].get("detection_id") == detection_id]
    assert len(mine) == conclusion_count, "结论行被误删"
    # 证据链读的是信封行，它还在就说明这次运行完好
    chain = client.get(
        f"{BR}/collusion/evidence-chain", params={"detection_id": detection_id}, headers=auth_headers
    )
    assert chain.status_code == 200, chain.text[:200]


# ─── FIX-R2b：纯空白的 project_id 不该把四个写端点打成 500 ───

def _screen_projects() -> list[dict]:
    return [
        {
            "project_name": f"P{i}",
            "purchase_engineer": "张工",
            "bidders": [
                {"company_name": "A1", "is_winner": True, "bid_price": 100.0, "parent_company": "X集团"},
                {"company_name": "A2", "is_winner": False, "bid_price": 105.0, "parent_company": "X集团"},
            ],
        }
        for i in range(1, 4)
    ]


@pytest.mark.parametrize("family", ["detect", "screen", "collusion_record", "compliance_record"])
def test_whitespace_project_id_falls_back_to_the_run_handle_r2(
    client: TestClient, auth_headers, family: str
) -> None:
    """`_project_ref` 要在端点侧 strip：`"   "` 是 truthy，会一路走到服务层的
    ValueError（FIX-6 的守卫，不弱化它），把一次已经算完的检测整个打成 500。
    正确做法是退回运行句柄，行照样归档、照样查得回。"""
    if family == "detect":
        r = client.post(
            f"{BR}/collusion/detect",
            json={"project_id": "   ", "project_name": "空白归档", "control_price": 200.0,
                  "bidders": RIGGED_BIDDERS},
            headers=auth_headers,
        )
        handle = r.json()["data"]["detection_id"] if r.status_code == 200 else None
    elif family == "screen":
        r = client.post(
            f"{BR}/collusion/screen-cross-project",
            json={"project_id": "   ", "projects": _screen_projects()},
            headers=auth_headers,
        )
        handle = r.json()["data"]["screening_id"] if r.status_code == 200 else None
    elif family == "collusion_record":
        r = client.post(
            f"{BR}/collusion/records",
            json={"project_id": "   ", "title": "空白归档的串标记录"},
            headers=auth_headers,
        )
        handle = r.json()["data"]["id"] if r.status_code == 200 else None
    else:
        r = client.post(
            f"{BR}/compliance/records",
            json={"project_id": "   ", "name": "空白归档的合规记录"},
            headers=auth_headers,
        )
        handle = r.json()["data"]["id"] if r.status_code == 200 else None

    assert r.status_code == 200, f"{family} 因空白 project_id 失败: {r.status_code} {r.text[:300]}"
    assert handle

    rows = _findings_for(client, auth_headers, project_id=handle, include_runs="true")
    assert rows, f"{family} 没有按运行句柄归档"
    assert all(i["project_id"] == handle for i in rows)

    found = client.get(f"{BR}/records/{handle}", headers=auth_headers)
    assert found.status_code == 200
    assert found.json()["data"]["status"] != "unknown", f"{family} 的句柄查不回来"


# ─── FIX-R2c：三个 DELETE 路由不能只靠登录 ───

async def test_bid_review_delete_routes_require_data_delete_r2(
    client: TestClient, auth_headers
) -> None:
    """任何登录用户都能删已落库的审计结论 = FIX-R2a 刚演示过的爆炸半径。
    权限矩阵里 (DATA, DELETE) 只给 admin，三个 DELETE 端点必须按矩阵放行。"""
    cr = client.post(f"{BR}/collusion/records", json={"title": "越权删除-串标"}, headers=auth_headers)
    cpr = client.post(f"{BR}/compliance/records", json={"name": "越权删除-合规"}, headers=auth_headers)
    det = client.post(
        f"{BR}/collusion/detect",
        json={"project_name": "越权删除-检测", "control_price": 200.0, "bidders": RIGGED_BIDDERS},
        headers=auth_headers,
    )
    assert cr.status_code == cpr.status_code == det.status_code == 200
    ids = {
        "collusion": cr.json()["data"]["id"],
        "compliance": cpr.json()["data"]["id"],
        "run": det.json()["data"]["detection_id"],
    }
    paths = [
        f"{BR}/collusion/records/{ids['collusion']}",
        f"{BR}/compliance/records/{ids['compliance']}",
        f"{BR}/records/{ids['run']}",
    ]
    total_before = len(_findings_for(client, auth_headers, include_runs="true"))
    assert total_before > 0

    auditor_headers = await _headers_for_role(client, "auditor")
    for path in paths:
        denied = client.delete(path, headers=auditor_headers)
        assert denied.status_code == 403, f"auditor 竟然能删 {path}: {denied.status_code} {denied.text[:200]}"

    # 403 之后一行都不能少
    assert len(_findings_for(client, auth_headers, include_runs="true")) == total_before

    for path in paths:
        assert client.delete(path, headers=auth_headers).status_code == 200, path

    for key in ("collusion", "compliance", "run"):
        body = client.get(f"{BR}/records/{ids[key]}", headers=auth_headers).json()["data"]
        assert body["status"] == "unknown", f"{key} 没被 admin 删掉: {body}"
    assert _findings_for(client, auth_headers, kind="detection_run") == []
    assert _findings_for(client, auth_headers, kind="detection") == []
    assert _findings_for(client, auth_headers, kind="collusion") == []
    assert _findings_for(client, auth_headers, kind="compliance") == []


# ─── FIX-R2d：写入侧 strip、读取侧也必须 strip ───

async def test_padded_project_id_filter_is_stripped_r2(isolated_settings) -> None:
    """`_normalize_project_id` 写入时 strip，过滤值过去不 strip：
    带空格的 project_id 存得进去、却查不到自己。"""
    db = get_container().database()
    async with db.transaction() as session:
        await record_findings(
            session,
            project_id=f"  {PROJECT}  ",
            module="bid_review",
            kind="collusion",
            items=[{"issue": "带空格的归档键"}],
            source_meta=RULE_META,
            user_id=USER,
        )
    async with db.session() as session:
        exact = await list_findings(session, project_id=PROJECT)
        padded = await list_findings(session, project_id=f"  {PROJECT} ", module=" bid_review ")
    assert [r.project_id for r in exact] == [PROJECT]
    assert [r.title for r in padded] == ["带空格的归档键"], "过滤值必须与写入侧同口径 strip"


async def test_findings_endpoint_strips_filters_and_blank_means_no_filter_r2(
    client: TestClient, auth_headers
) -> None:
    project = "77777777-7777-7777-7777-777777777777"
    db = get_container().database()
    async with db.transaction() as session:
        await record_findings(
            session,
            project_id=project,
            module="bid_review",
            kind="collusion",
            items=[{"issue": "端点侧的空格过滤"}],
            source_meta=RULE_META,
            user_id=USER,
        )

    padded = client.get(
        "/api/v1/findings",
        params={"project_id": f"  {project} ", "module": " bid_review "},
        headers=auth_headers,
    )
    assert padded.status_code == 200, padded.text[:200]
    assert padded.json()["data"]["total"] == 1, "带空格的 project_id 要能查到自己的行"

    blank = client.get("/api/v1/findings", params={"project_id": "   "}, headers=auth_headers)
    assert blank.status_code == 200, blank.text[:200]
    assert blank.json()["data"]["total"] == 1, "空白过滤条件等于不加过滤，绝不能报错或查空"


# ─── FIX-R2f：provider 按形状校验，不再用词表白名单洗白 ───

@pytest.mark.parametrize(
    "value,expected",
    [
        ("fallback", "fallback"),
        ("auto", "auto"),
        ("none", "none"),
        ("ollama", "ollama"),
        ("DeepSeek-V3", "DeepSeek-V3"),
        ("custom.provider:1", "custom.provider:1"),
        ("", "unknown"),
        ("x" * 21, "unknown"),
        ("中文 provider", "unknown"),
        ("openai beta", "unknown"),
        (None, "none"),
    ],
)
def test_llm_provider_is_validated_by_shape_r2(value, expected) -> None:
    """providers 是运维可配的（manager 会给出 "fallback"，settings 可以是 "auto"），
    词表白名单会在 LLM 结论落库那天把真实 provider 洗成 unknown。"""
    assert finding_service._clean_llm_provider(value) == expected


async def test_real_llm_provider_survives_persistence_r2(isolated_settings) -> None:
    """端到端：source 仍是闭集白名单，llm_provider 按形状放行。"""
    db = get_container().database()
    async with db.transaction() as session:
        await record_findings(
            session,
            project_id=PROJECT,
            module="bid_review",
            kind="detection",
            items=[{"issue": "模型给的结论"}],
            source_meta={"source": "llm", "llm_provider": "fallback"},
            user_id=USER,
        )
    async with db.session() as session:
        rows = await list_findings(session, project_id=PROJECT, kind="detection")
    assert len(rows) == 1
    assert rows[0].source == "llm"
    assert rows[0].llm_provider == "fallback"


# ══════════════════════════════════════════════════════════════════
# Task 5 修复轮 FIX-2：结论表不是"登录了就能写"的信箱
#
# `POST /bid-review/collusion/records`、`/compliance/records` 直接把请求体里的
# `severity` 原文写进 `audit_findings`，而这两条路由此前只有 router 级的
# `Depends(get_current_user)`。评审 [proved] 一个自注册的 role=user 账号
# POST `{"project_id": 别人的项目, "severity": "high"}` 拿到 200，随后该项目对管理员
# 的 `POST /reports/from-project/...` 永久 409 —— 结论表成了任何人都能投书的信箱，
# 而投进去的东西会拦住整条文书流水线。
#
# 两件事一起收：授权按矩阵 `(DATA, CREATE)`（与 FIX-R2c 收紧 DELETE 的姿势一致），
# severity 按词表归一（词表本身与门禁侧的用法见 FIX-3 一节）。
# ══════════════════════════════════════════════════════════════════

_RECORD_POST_PATHS = ("/collusion/records", "/compliance/records")


@pytest.mark.parametrize("path", _RECORD_POST_PATHS)
@pytest.mark.parametrize("role", ["user", "guest"])
async def test_record_post_requires_data_create_fix2(client: TestClient, auth_headers, path, role) -> None:
    """创建"可被复核的审计结论"需要 `(DATA, CREATE)` = {auditor, admin, superadmin}。"""
    headers = await _headers_for_role(client, role)
    before = len(_findings_for(client, auth_headers, include_runs="true"))

    r = client.post(f"{BR}{path}", json={"project_id": PROJECT, "severity": "high"}, headers=headers)
    assert r.status_code == 403, f"{role} 竟然能往结论表写 high（{path}）：{r.text[:300]}"
    assert r.json()["code"] == "forbidden"
    # 拒绝不能留下半个状态
    assert len(_findings_for(client, auth_headers, include_runs="true")) == before


@pytest.mark.parametrize("path", _RECORD_POST_PATHS)
async def test_record_post_allowed_for_auditor_fix2(client: TestClient, auth_headers, path) -> None:
    """审计员是结论的正常产出者，收紧不能把正常业务一起挡掉。"""
    headers = await _headers_for_role(client, "auditor")
    r = client.post(f"{BR}{path}", json={"project_id": PROJECT, "severity": "medium"}, headers=headers)
    assert r.status_code == 200, r.text[:300]
    rows = _findings_for(client, auth_headers, project_id=PROJECT)
    assert len(rows) == 1 and rows[0]["severity"] == "medium"


async def test_detect_endpoints_keep_their_current_gate_fix2(client: TestClient, auth_headers) -> None:
    """如实钉住**本轮没有**收紧的地方：detect/screen 是从上传的数据算结论的，
    本轮按裁定保持原授权（只有登录）。写出来是为了不让后来人以为已全覆盖。"""
    headers = await _headers_for_role(client, "user")
    r = client.post(
        f"{BR}/collusion/detect",
        json={"project_name": "普通用户跑检测", "control_price": 200.0, "bidders": RIGGED_BIDDERS},
        headers=headers,
    )
    assert r.status_code == 200, r.text[:300]
    assert r.json()["data"]["detection_id"]


@pytest.mark.parametrize(
    ("sent", "stored"),
    [
        ("high", "high"),
        ("High", "high"),
        ("  HIGH  ", "high"),
        ("medium", "medium"),
        ("low", "low"),
        ("灭顶之灾级", "medium"),
        ("critical", "medium"),
        ("高风险!!", "medium"),
    ],
)
def test_severity_is_normalised_at_the_write_boundary_fix2(caplog, sent, stored) -> None:
    """severity 不是调用方的心愿：词表外的值一律 medium 并 warning（FIX-2）。

    归一放在 `_new_finding()` —— `record_findings()` 与 `record_raw_finding()` 唯一的
    共同构造路径，所以两条写路径不会各说一套（评审 FIX-4 立这条 helper 就是为了这个）。
    """
    import logging

    with caplog.at_level(logging.WARNING, logger=SERVICE_LOGGER):
        row = finding_service._new_finding(
            project_id=PROJECT,
            module="bid_review",
            kind="collusion",
            title="越权 severity 检查",
            severity=sent,
            detail={"severity": sent},
            source="rule_engine",
            llm_provider="none",
            created_by=USER,
        )
    assert row.severity == stored, (sent, row.severity)
    warnings = [rec.getMessage() for rec in caplog.records if rec.levelname == "WARNING"]
    if stored == "medium" and sent.strip().lower() not in ("medium", "low"):
        assert any("severity" in m or sent in m for m in warnings), warnings


# ══════════════════════════════════════════════════════════════════
# Task 5 修复轮 FIX-3：一份词表，三种用法（写入口 / 门禁 / 本文件的断言）
#
# `SEVERITY_ALIASES` 之前，仓库里同时存在三方各有各的"高危"口径：
# `report_gate.py` 只认字面量 "high"，`bid_collusion.py` 产出 重大/重要/一般，
# `analysis.py:382` 与 `report_generation_service.py:711-718` 又把 重大 当 high。
# 评审 [proved] 的后果：真危险的一路放行，英文的 high 把人拦死。
# 这一组用例钉的就是"只剩一份表"。
# ══════════════════════════════════════════════════════════════════


@pytest.mark.parametrize(
    ("sent", "expected"),
    [
        # high
        ("high", "high"),
        ("HIGH", "high"),
        ("  High  ", "high"),
        ("高", "high"),
        ("重大", "high"),
        ("严重", "high"),
        # medium
        ("medium", "medium"),
        ("中", "medium"),
        ("重要", "medium"),
        ("较大", "medium"),
        ("", "medium"),
        (None, "medium"),
        # low
        ("low", "low"),
        ("低", "low"),
        ("一般", "low"),
        ("轻微", "low"),
    ],
)
def test_severity_vocabulary_has_exactly_one_source_fix3(sent, expected) -> None:
    """词表里每一条都必须是那个级别的 canonical token（FIX-3 的"只定义一次"）。"""
    assert finding_service.normalize_severity(sent) == expected


def test_high_severity_values_is_derived_from_the_same_table_fix3() -> None:
    """`HIGH_SEVERITY_VALUES` 只能是那张表里 canonical=high 的键集合，不能有第二份清单。"""
    assert finding_service.HIGH_SEVERITY_VALUES == {"high", "高", "重大", "严重"}
    assert finding_service.SEVERITY_VALUES_BY_LEVEL["medium"] == {"medium", "中", "重要", "较大"}
    assert finding_service.SEVERITY_VALUES_BY_LEVEL["low"] == {"low", "低", "一般", "轻微"}
    # 词表外的值不属于任何一级（门禁不会凭空把它们算成高危）
    for stray in ("critical", "高风险", "紧急", "灭顶之灾级"):
        assert stray not in finding_service.SEVERITY_ALIASES


@pytest.mark.parametrize("literal", ["重大", "严重", "高"])
async def test_chinese_high_literal_is_stored_canonical_fix3(isolated_settings, literal) -> None:
    """中文高危原文进库后是 `high`：列里存的仍是英文 token，历史行不被重新解释。"""
    db = get_container().database()
    async with db.transaction() as session:
        await record_findings(
            session,
            project_id=PROJECT,
            module="bid_review",
            kind="detection",
            items=[{"issue": f"IP 地址相同（{literal}）", "severity": literal}],
            source_meta=RULE_META,
            user_id=USER,
        )
    async with db.session() as session:
        rows = await list_findings(session, project_id=PROJECT, kind="detection")
    assert len(rows) == 1
    assert rows[0].severity == "high"
    # 原文没有丢：detail 里还是调用方/规则引擎说的那个词
    assert finding_service.finding_detail(rows[0])["severity"] == literal


async def test_run_envelope_severity_stays_in_the_vocabulary_fix3(isolated_settings) -> None:
    """`_RISK_LEVEL_TO_SEVERITY` 折出来的 high/medium/low 必须仍然落在词表里（不能被归一掉）。"""
    db = get_container().database()
    async with db.transaction() as session:
        row_id = await record_raw_finding(
            session,
            project_id=PROJECT,
            module="bid_review",
            kind="detection_run",
            title="检测 高风险项目",
            detail={"detection_id": "cd-fix3", "summary": {"risk_level": "高风险"}},
            severity="high",
            source_meta=RULE_META,
            user_id=USER,
        )
    async with db.session() as session:
        row = await session.get(finding_service.AuditFinding, row_id)
    assert row is not None and row.severity == "high"
