"""正式报告必须基于已复核的高危结论（Phase 1 Task 5）。

守的性质：AI 或规则引擎给出的高危结论，未经人工复核，不能被印成对外正式文书。
凭据只有一个 —— Task 3 的 `audit_findings.reviewed`；门禁只认它（R4：不额外发明
"底稿必须已批准"这类没有数据与规格支撑的阻断规则，两条已知局限记在
docs/KNOWN_GAPS.md）。

测试姿势（R1）：每条用例都要么请求 `isolated_settings`，要么请求 `client`/`auth_headers`
（二者都依赖 isolated_settings：临时 sqlite 文件 + reset_container），绝不裸调
`get_container()` —— 那会直写开发库 `data/audit.db`。`app.infrastructure.audit_models`
必须在模块顶层导入，否则 DB init 的 `create_all(checkfirst=True)` 建不出 `audit_findings`。

R2：`完成定义` #6 是 HTTP 级要求（"正式报告端点返回 409；标记复核后返回 200"），
所以除了服务级用例外，三个正式报告端点各有一组端到端用例，断言项目信封
（`code=conflict` + 可读中文 message + `data` 里的高危计数）。
"""
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

# 新模型在这里被导入即注册进 Base.metadata（R1，注释不能少：删掉它门禁测试会全红）
import app.infrastructure.audit_models  # noqa: F401
from app.core.container import get_container
from app.core.exceptions import AppError
from app.infrastructure.audit_models import AuditFinding
from app.infrastructure.models import Project, Report
from app.services.finding_service import record_findings
from app.services.report_gate import assert_reportable

USER = "00000000-0000-0000-0000-000000000001"
RULE_META = {"source": "rule_engine", "llm_provider": "none"}
PROJECT = "22222222-2222-2222-2222-222222222222"
REPORTS = "/api/v1/reports"


# ─── 造数助手（全部走临时库，见模块 docstring）───


async def _seed_project(project_id: str, name: str = "城中村改造项目审计") -> None:
    async with get_container().database().transaction() as session:
        session.add(Project(id=project_id, name=name, created_by=USER))


async def _seed_findings(project_id: str, count: int = 1, severity: str = "high") -> list[str]:
    async with get_container().database().transaction() as session:
        return await record_findings(
            session,
            project_id=project_id,
            module="audit",
            kind="issue",
            items=[
                {"issue": f"未批先建 {i}", "severity": severity, "source": "rule_engine"}
                for i in range(count)
            ],
            source_meta=RULE_META,
            user_id=USER,
        )


async def _mark_reviewed(finding_ids: list[str]) -> None:
    from sqlalchemy import update

    async with get_container().database().transaction() as session:
        await session.execute(
            update(AuditFinding).where(AuditFinding.id.in_(finding_ids)).values(reviewed=True)
        )


async def _seed_draft_report(project_id: str) -> str:
    """直接造一份 draft 报告（正式报告的前一状态），返回报告 ID。"""
    report_id = str(uuid.uuid4())
    async with get_container().database().transaction() as session:
        session.add(
            Report(
                id=report_id,
                project_id=project_id,
                title="审计报告草稿",
                status="draft",
            )
        )
    return report_id


async def _report_status(report_id: str) -> str | None:
    async with get_container().database().session() as session:
        row = await session.get(Report, report_id)
        return None if row is None else row.status


# ══════════════════════════════════════════════════════════════════
# 服务级：门禁本身
# ══════════════════════════════════════════════════════════════════


async def test_report_blocked_until_findings_reviewed(isolated_settings) -> None:
    """brief Step 1：未复核的 high 结论必须让门禁抛 409。"""
    project = "22222222-2222-2222-2222-222222222222"
    await _seed_findings(project)

    async with get_container().database().session() as session:
        with pytest.raises(AppError) as exc:
            await assert_reportable(session, project_id=project)
    assert exc.value.status_code == 409
    # R5：消息必须告诉审计员**几条**待复核，而不是只说"不行"
    assert "1 条" in exc.value.message
    assert "未经复核" in exc.value.message
    assert exc.value.details == {"high_total": 1, "high_reviewed": 0}


async def test_report_allowed_after_review(isolated_settings) -> None:
    """brief Step 5：标记复核后必须放行（不抛异常即为放行）。"""
    project = "33333333-3333-3333-3333-333333333333"
    ids = await _seed_findings(project)
    await _mark_reviewed(ids)

    async with get_container().database().session() as session:
        await assert_reportable(session, project_id=project)


async def test_gate_counts_mixed_reviewed_and_unreviewed_rows(isolated_settings) -> None:
    """R4：`func.count().filter(...)` 渲染成 `COUNT(*) FILTER (WHERE …)`。

    SQLite ≥ 3.30 与 PostgreSQL 都支持，但必须在本项目的测试库上证明它**数得对**：
    3 条 high 里复核 1 条，被拦住时的计数必须是 total=3 / reviewed=1 / 待复核 2。
    如果 FILTER 被静默写成恒 0，"全部复核后放行"这一步会照样红；如果恒等于 total，
    这一步（混合行）会红 —— 两个方向都钉住。
    """
    project = "44444444-4444-4444-4444-444444444444"
    ids = await _seed_findings(project, count=3)
    await _mark_reviewed(ids[:1])

    async with get_container().database().session() as session:
        with pytest.raises(AppError) as exc:
            await assert_reportable(session, project_id=project)
    assert exc.value.status_code == 409
    assert exc.value.details == {"high_total": 3, "high_reviewed": 1}
    assert "2 条" in exc.value.message

    # 剩下两条也复核 → 同一批数据、同一张表，门禁必须翻成放行
    await _mark_reviewed(ids[1:])
    async with get_container().database().session() as session:
        await assert_reportable(session, project_id=project)


async def test_gate_does_not_block_other_projects(isolated_settings) -> None:
    """门禁按项目归档判断：A 项目的未复核结论不能拦住 B 项目的正式报告。"""
    blocked = "55555555-5555-5555-5555-555555555555"
    clean = "56666666-6666-6666-6666-666666666666"
    await _seed_findings(blocked, count=2)

    async with get_container().database().session() as session:
        await assert_reportable(session, project_id=clean)
        with pytest.raises(AppError):
            await assert_reportable(session, project_id=blocked)


async def test_gate_passes_when_project_has_no_findings(isolated_settings) -> None:
    """已知局限 (i)（R4 / docs/KNOWN_GAPS.md N51）：**零结论的项目直接放行**。

    这条用例是把"门禁今天不做什么"钉住，免得后来人以为它还会检查证据是否齐全。
    """
    async with get_container().database().session() as session:
        await assert_reportable(session, project_id="77777777-7777-7777-7777-777777777777")


async def test_gate_only_blocks_high_severity(isolated_settings) -> None:
    """规格只说 high：medium/low 未复核不拦（R4，不擅自扩大阻断面）。"""
    project = "88888888-8888-8888-8888-888888888888"
    await _seed_findings(project, count=2, severity="medium")
    await _seed_findings(project, count=1, severity="low")

    async with get_container().database().session() as session:
        await assert_reportable(session, project_id=project)


async def test_gate_passes_blank_project_handle(isolated_settings) -> None:
    """R2：没有项目归属就没有可判断的归档键，门禁不得凭空拦人。

    `record_findings()` 拒绝空白 project_id（N42），所以库里不可能存在挂在空键上的
    结论；查询恒空 → total=0 → 放行。这里把这个行为钉成用例，供报告路径复用。
    """
    async with get_container().database().session() as session:
        await assert_reportable(session, project_id="")


# ══════════════════════════════════════════════════════════════════
# HTTP 级：完成定义 #6（R2）
# ══════════════════════════════════════════════════════════════════


async def test_from_project_endpoint_blocks_until_reviewed(
    client: TestClient, auth_headers
) -> None:
    """`POST /api/v1/reports/from-project/{project_id}`：未复核 → 409，复核后 → 200。"""
    project = "a1111111-1111-1111-1111-111111111111"
    await _seed_project(project)
    ids = await _seed_findings(project, count=2)

    blocked = client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers)
    assert blocked.status_code == 409, blocked.text[:300]
    body = blocked.json()
    # 项目信封（R5）：code=conflict，data 里带高危计数，message 是可读中文
    assert body["code"] == "conflict"
    assert "2 条高危结论未经复核" in body["message"], body["message"]
    assert "不能生成正式报告" in body["message"]
    assert body["data"] == {"high_total": 2, "high_reviewed": 0}
    # 被拦住的时候一行报告都不该落库
    listing = client.get(f"{REPORTS}/", params={"project_id": project}, headers=auth_headers)
    assert listing.json()["data"]["total"] == 0

    await _mark_reviewed(ids)
    allowed = client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers)
    assert allowed.status_code == 200, allowed.text[:300]
    assert allowed.json()["code"] == 0
    report = allowed.json()["data"]
    assert report["project_id"] == project
    assert report["status"] == "draft"


async def test_finalize_endpoint_blocks_until_reviewed(client: TestClient, auth_headers) -> None:
    """`POST /api/v1/reports/{report_id}/finalize`：定稿就是草稿变成对外文书的那一刻。"""
    project = "b2222222-2222-2222-2222-222222222222"
    await _seed_project(project)
    report_id = await _seed_draft_report(project)
    ids = await _seed_findings(project)

    blocked = client.post(f"{REPORTS}/{report_id}/finalize", headers=auth_headers)
    assert blocked.status_code == 409, blocked.text[:300]
    body = blocked.json()
    assert body["code"] == "conflict"
    assert "1 条高危结论未经复核" in body["message"]
    assert body["data"] == {"high_total": 1, "high_reviewed": 0}
    # 拒绝必须是"无副作用"的：报告还停在 draft，不能被写成 final
    assert await _report_status(report_id) == "draft"

    await _mark_reviewed(ids)
    allowed = client.post(f"{REPORTS}/{report_id}/finalize", headers=auth_headers)
    assert allowed.status_code == 200, allowed.text[:300]
    assert allowed.json()["data"]["status"] == "final"
    assert await _report_status(report_id) == "final"


async def test_manual_report_create_endpoint_is_gated(client: TestClient, auth_headers) -> None:
    """`POST /api/v1/reports/`（手工创建）请求体带 project_id，R2 判定同样要过门禁。"""
    project = "c3333333-3333-3333-3333-333333333333"
    await _seed_project(project)
    ids = await _seed_findings(project)
    payload = {
        "project_id": project,
        "project_name": "手工创建验证",
        "issues": [{"issue": "未批先建", "severity": "high"}],
    }

    blocked = client.post(f"{REPORTS}/", json=payload, headers=auth_headers)
    assert blocked.status_code == 409, blocked.text[:300]
    assert "未经复核" in blocked.json()["message"]

    await _mark_reviewed(ids)
    allowed = client.post(f"{REPORTS}/", json=payload, headers=auth_headers)
    assert allowed.status_code == 200, allowed.text[:300]
    assert allowed.json()["data"]["project_id"] == project


async def test_finalize_allows_report_without_a_project(client: TestClient, auth_headers) -> None:
    """R2：报告可以没有项目归属（SQLite 不强制 FK，见 task-5-report.md）——门禁不得拦它。

    没有归档键就无从判断"这个项目的结论复核了没有"，此时放行才是诚实的做法；
    同时在别的项目上留着未复核结论也不该影响这份报告。
    """
    other = "d4444444-4444-4444-4444-444444444444"
    await _seed_findings(other)
    report_id = await _seed_draft_report("")

    r = client.post(f"{REPORTS}/{report_id}/finalize", headers=auth_headers)
    assert r.status_code == 200, r.text[:300]
    assert r.json()["data"]["status"] == "final"


async def test_finalize_unknown_report_is_404_not_409(client: TestClient, auth_headers) -> None:
    """不存在的报告仍然是 404：门禁不能把"查不到报告"说成"结论没复核"。"""
    project = "e5555555-5555-5555-5555-555555555555"
    await _seed_findings(project)

    r = client.post(f"{REPORTS}/{uuid.uuid4()}/finalize", headers=auth_headers)
    assert r.status_code == 404, r.text[:200]


async def test_read_and_download_stay_open_for_blocked_projects(
    client: TestClient, auth_headers
) -> None:
    """已存在的草稿报告仍可读取/下载：门禁只管"变成正式文书"，不管看。"""
    project = "f6666666-6666-6666-6666-666666666666"
    await _seed_project(project)
    ids = await _seed_findings(project)
    report_id = await _seed_draft_report(project)

    got = client.get(f"{REPORTS}/{report_id}", headers=auth_headers)
    assert got.status_code == 200, got.text[:200]
    downloaded = client.get(f"{REPORTS}/{report_id}/download", headers=auth_headers)
    assert downloaded.status_code == 200

    # 复核之后才谈得上定稿
    await _mark_reviewed(ids)
    assert client.post(f"{REPORTS}/{report_id}/finalize", headers=auth_headers).status_code == 200


async def test_workpaper_drafts_are_not_blocked(client: TestClient, auth_headers) -> None:
    """底稿类文书不拦（brief Step 4 + 绑定约束）：审计过程中必须能出草稿。

    同一项目、同一批未复核 high 结论下，正式报告被 409 拦住，创建工作底稿必须照常 200。
    """
    project = "07777777-7777-7777-7777-777777777777"
    await _seed_project(project)
    await _seed_findings(project)

    blocked = client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers)
    assert blocked.status_code == 409, blocked.text[:200]

    wp = client.post(
        "/api/v1/workpapers/",
        json={"project_id": project, "title": "现场勘察底稿"},
        headers=auth_headers,
    )
    assert wp.status_code == 200, wp.text[:300]
    assert wp.json()["data"]["status"] == "draft"


async def test_gate_does_not_consult_workpaper_state(client: TestClient, auth_headers) -> None:
    """已知局限 (ii)（R4 / N51）：底稿状态机（draft → in_review → approved）不参与门禁。

    这里如实钉住今天的行为：结论都复核了、底稿还是 draft，定稿照样放行。
    """
    project = "18888888-8888-8888-8888-888888888888"
    await _seed_project(project)
    ids = await _seed_findings(project)
    await _mark_reviewed(ids)
    report_id = await _seed_draft_report(project)

    wp = client.post(
        "/api/v1/workpapers/",
        json={"project_id": project, "title": "尚未审核的底稿"},
        headers=auth_headers,
    )
    assert wp.status_code == 200 and wp.json()["data"]["status"] == "draft"

    r = client.post(f"{REPORTS}/{report_id}/finalize", headers=auth_headers)
    assert r.status_code == 200, r.text[:300]


# ══════════════════════════════════════════════════════════════════
# R7（完成定义 #5：生产环境缺 LLM key 必须拒绝启动）的用例不在本文件：
# 它守的是 `Settings` 的构造规则，与报告门禁无关，同类的生产校验用例
# （弱密钥 / 管理员密码 / CORS）都在 tests/test_core.py::TestSettings，
# 所以那三条也加在那里（见该文件的 test_production_*_llm_key_* 用例）。
# ══════════════════════════════════════════════════════════════════

