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
from app.services.finding_service import record_findings, record_raw_finding
from app.services.report_gate import assert_reportable

USER = "00000000-0000-0000-0000-000000000001"
RULE_META = {"source": "rule_engine", "llm_provider": "none"}
PROJECT = "22222222-2222-2222-2222-222222222222"
REPORTS = "/api/v1/reports"


# ─── 造数助手（全部走临时库，见模块 docstring）───


async def _seed_project(project_id: str, name: str = "城中村改造项目审计") -> None:
    async with get_container().database().transaction() as session:
        session.add(Project(id=project_id, name=name, created_by=USER))


async def _seed_findings(
    project_id: str, count: int = 1, severity: str = "high", user_id: str = USER
) -> list[str]:
    """`user_id` 就是落库的 `created_by`（G6 要用它把"产出者自己来批"这个形状造出来）。"""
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
            user_id=user_id,
        )


async def _admin_principal_id(client: TestClient) -> str:
    """默认管理员在库里的真实 id。

    `auth_headers` 是**登录进来**的，token 里的 `sub` 就是这个 id（`get_current_user`
    查库，P1-2）；G6 要钉的正是"同一个人既产出又批准"，所以必须先拿到他的真身 id
    去当 `created_by`，不能拿一个没人能登录的合成常量。
    """
    from sqlalchemy import select

    from app.api.deps import get_settings
    from app.infrastructure.models import User

    async with get_container().database().session() as session:
        return (await session.execute(
            select(User.id).where(User.username == get_settings().default_admin_username)
        )).scalar_one()


async def _mark_reviewed(
    finding_ids: list[str], *, reviewed_by: str | None = "seed-attributor"
) -> None:
    """裸 UPDATE —— **只**给"门禁怎么数行"那一组用例用（FIX-1 的裁定）。

    复核流程本身必须走 `POST /api/v1/findings/{id}/review`（见下面的 FIX-1 用例组）；
    这里保留一条 raw-UPDATE 通道，是因为 `test_gate_counts_mixed_reviewed_and_unreviewed_rows`
    要钉的是 `COUNT(*) FILTER` 的计数形状，而不是"谁能批准"。

    `reviewed_by` 默认带一个归属：D2 复审量到门禁原先只看 `reviewed`，于是
    "已复核但没有主语"的行足以放行正式文书（NF-2）。计数形状要用的是**带归属的**已复核行；
    想造出那种没有主语的旧形状，显式传 `reviewed_by=None`（只有
    `test_gate_requires_an_attributed_reviewer` 该这么做）。
    """
    from sqlalchemy import update

    async with get_container().database().transaction() as session:
        await session.execute(
            update(AuditFinding)
            .where(AuditFinding.id.in_(finding_ids))
            .values(reviewed=True, reviewed_by=reviewed_by)
        )


async def _headers_for_role(client: TestClient, role: str) -> dict[str, str]:
    """按角色铸一个可用的 token。

    姿势沿用 `tests/test_finding_persistence.py:1084`：直接建 `User` 行而不是走
    `/auth/register`（那条有 5/minute 限流，套件里多跑几次就随机 429），而
    `get_current_user` 是查库的（P1-2），库里没有这个用户就只会拿到 401。
    """
    from app.api.deps import get_settings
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


def _review(client: TestClient, headers: dict[str, str], finding_id: str):
    """产品里唯一的"标记复核"动作（FIX-1）。"""
    return client.post(
        f"/api/v1/findings/{finding_id}/review",
        json={"reviewed": True},
        headers=headers,
    )


async def _approve_all(client: TestClient, headers: dict[str, str], finding_ids: list[str]) -> None:
    for fid in finding_ids:
        r = _review(client, headers, fid)
        assert r.status_code == 200, r.text[:300]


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


def _gate_details(high_total: int, high_reviewed: int, *, unattributed: int = 0) -> dict:
    """门禁 409 的 `data` 应有的形状（FIX-4：被拦的人要能看懂"数的是哪些行"）。

    写成 helper 而不是每条用例各抄一份：payload 的键是门禁的**对外契约**，
    加键时必须一次性让所有断言表态，不许有用例悄悄放宽成 `>=`。

    `high_unattributed`（D2 复审 NF-2）：已经被标成"已复核"、但 `reviewed_by` 是空的行数。
    没有这个数，被拦的人会在界面上看到一条"已复核"的结论却被告知"未经复核"，
    唯一能想到的出路是把它删掉重来 —— 那正是 N43 的无痕删除路径。
    """
    return {
        "high_total": high_total,
        "high_reviewed": high_reviewed,
        "high_unattributed": unattributed,
        "reviewed_credential": "reviewed 为真且 reviewed_by 非空：无人归属的批准不算已复核",
        "counted_kinds": "除信封行以外的全部结论行",
        "excluded_kinds": ["detection_run"],
        "excluded_kinds_note": (
            "这些 kind 是一次运行/记录的元数据信封（detection_run 等），"
            "按 Task 3 的口径不是审计结论，/api/v1/findings 默认也不返回它们；"
            "要让门禁为它们停下必须显式改成结论行"
        ),
        "counted_severity_values": ["high", "严重", "重大", "高"],
    }


async def _seed_envelope_only(project_id: str, *, severity: str = "high", reviewed: bool = False) -> str:
    """造一条"detection_run 信封 + 零条真实结论"的运行形状（与 bid_review 一致）。"""
    async with get_container().database().transaction() as session:
        return await record_raw_finding(
            session,
            project_id=project_id,
            module="bid_review",
            kind="detection_run",
            title=f"检测 {project_id}",
            detail={"detection_id": f"cd-{project_id[:8]}", "status": "completed",
                    "summary": {"risk_level": "高风险"}},
            severity=severity,
            source_meta=RULE_META,
            user_id=USER,
        )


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
    # 这一行是**从没被标记复核**的（不是"标了但没人批"），所以 unattributed 必须是 0
    assert exc.value.details == _gate_details(1, 0)


async def test_report_allowed_after_review(client: TestClient, auth_headers) -> None:
    """brief Step 5：标记复核后必须放行（不抛异常即为放行）。

    FIX-1：这里的"标记复核"走的是产品里那条端点，而不是裸 `UPDATE` —— 完成定义 #6
    说的是一条工作流，用 UPDATE 证明它等于绕过被验收的东西。
    """
    project = "33333333-3333-3333-3333-333333333333"
    ids = await _seed_findings(project)
    await _approve_all(client, auth_headers, ids)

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
    assert exc.value.details == _gate_details(3, 1)
    assert "2 条" in exc.value.message

    # 剩下两条也复核 → 同一批数据、同一张表，门禁必须翻成放行
    await _mark_reviewed(ids[1:])
    async with get_container().database().session() as session:
        await assert_reportable(session, project_id=project)


async def test_gate_requires_an_attributed_reviewer(isolated_settings) -> None:
    """D2 复审 NF-2：「已复核」必须带着**是谁批的**，否则那不是一个可审计的事实。

    改前的形状（复审在副本库上量到的）：`COUNT(*) FILTER (WHERE reviewed)` 只看
    `reviewed` 这一位，而 `reviewed=True / reviewed_by IS NULL` 的行**足以放行正式文书**。
    于是"高危结论已经人工复核"这句话可以没有任何主语地印在对外报告上 —— 而产品里
    唯一那条复核端点从来写不出这种行（`app/api/findings.py`：拿不到 actor ID 就 409），
    `_approve_cas` 的谓词还专门放行这种行**让它们被补齐**（第三个分支）。
    两边口径不一样时，弱的那一边说了算 —— 门禁放行的是没有主语的事实。

    这条用例先把形状钉住：前提（行确实没有归属）必须成立，否则它是自证空转。
    """
    from sqlalchemy import select

    project = "47777777-7777-7777-7777-777777777777"
    ids = await _seed_findings(project)
    await _mark_reviewed(ids, reviewed_by=None)

    async with get_container().database().session() as session:
        reviewed, attributed = (await session.execute(
            select(AuditFinding.reviewed, AuditFinding.reviewed_by).where(
                AuditFinding.id == ids[0]
            )
        )).one()
        assert reviewed is True, "前提没成立：这一行不是已复核，用例什么都没测到"
        assert attributed is None, "前提没成立：这一行已经带归属，用例什么都没测到"

        with pytest.raises(AppError) as exc:
            await assert_reportable(session, project_id=project)
    assert exc.value.status_code == 409
    # 没有归属的那一行**不计入** high_reviewed：它拦着文书，并告诉人去补齐归因
    assert exc.value.details == _gate_details(1, 0, unattributed=1)
    assert "未经复核" in exc.value.message


async def test_gate_treats_blank_attribution_as_no_subject(isolated_settings) -> None:
    """空串归属和 NULL 是同一件事：`reviewed_by` 是无约束的自由文本列，谁都能写 `''`。

    只挡 `IS NULL` 会留下一个更省事的后门 —— 一个字符都不用多写。这条用例钉住
    谓词的两个半边（`is_not(None)` 与 `!= ""`）都在起作用。
    """
    project = "48888888-8888-8888-8888-888888888888"
    ids = await _seed_findings(project)
    await _mark_reviewed(ids, reviewed_by="")

    async with get_container().database().session() as session:
        with pytest.raises(AppError) as exc:
            await assert_reportable(session, project_id=project)
    assert exc.value.details == _gate_details(1, 0, unattributed=1)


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
    assert body["data"] == _gate_details(2, 0)
    # 被拦住的时候一行报告都不该落库
    listing = client.get(f"{REPORTS}/", params={"project_id": project}, headers=auth_headers)
    assert listing.json()["data"]["total"] == 0

    await _approve_all(client, auth_headers, ids)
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
    assert body["data"] == _gate_details(1, 0)
    # 拒绝必须是"无副作用"的：报告还停在 draft，不能被写成 final
    assert await _report_status(report_id) == "draft"

    await _approve_all(client, auth_headers, ids)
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

    await _approve_all(client, auth_headers, ids)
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
    await _approve_all(client, auth_headers, ids)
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
    await _approve_all(client, auth_headers, ids)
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
# FIX-1（评审 Critical #1）：锁必须有钥匙 —— 真实的复核端点
#
# 门禁本身在 Task 5 就交付了，但 `audit_findings.reviewed` 在 `app/` 里没有任何
# 置真的写入路径，于是它是一把**再也打不开的锁**：一条高危结论永久拦住该项目的
# 文书与定稿，唯一出路是让 DBA 手写 UPDATE（评审 [proved]）。这一组用例钉住：
#   1. 复核端点能把锁打开（409 → 200），且只此一条路；
#   2. 授权来自权限矩阵新增的 `(DATA, APPROVE)`，**不含 auditor** —— 给出结论的
#      人不能批准它被印成对外文书；
#   3. 批准是**可归因**的：reviewed_by / reviewed_at 落库并暴露给客户端；
#   4. 别人批过的行不能被覆盖（409），必须是一次显式的改判（本轮还没有改判）；
#   5. 这次批准本身进 Task 4 的哈希链，否则"写了 reviewed_at 却无痕"是自相矛盾。
# ══════════════════════════════════════════════════════════════════

FINDINGS = "/api/v1/findings"


async def test_review_endpoint_opens_the_gate(client: TestClient, auth_headers) -> None:
    """完成定义 #6 的工作流版本：未经复核 409 → 调复核端点 → 200。"""
    project = "21111111-1111-1111-1111-111111111111"
    await _seed_project(project)
    ids = await _seed_findings(project, count=2)

    blocked = client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers)
    assert blocked.status_code == 409, blocked.text[:300]

    r = _review(client, auth_headers, ids[0])
    assert r.status_code == 200, r.text[:300]
    data = r.json()["data"]
    assert data["id"] == ids[0]
    assert data["reviewed"] is True
    assert data["reviewed_by"], "批准必须说清是谁批的（裸布尔在审计产品里不是证据）"
    assert data["reviewed_at"], "批准必须说清是什么时候批的"

    # 只批了一条，另一条仍然拦着：门禁不会因一次批准就整体放行
    still = client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers)
    assert still.status_code == 409, still.text[:300]
    assert still.json()["data"]["high_reviewed"] == 1

    await _approve_all(client, auth_headers, ids[1:])
    allowed = client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers)
    assert allowed.status_code == 200, allowed.text[:300]


async def test_review_endpoint_exposes_the_trail_to_the_findings_api(
    client: TestClient, auth_headers
) -> None:
    """复核凭据要能被别人复核：`GET /api/v1/findings` 必须带上 reviewed_by/reviewed_at。"""
    project = "22222222-3333-3333-3333-333333333333"
    ids = await _seed_findings(project)
    r = _review(client, auth_headers, ids[0])
    assert r.status_code == 200, r.text[:300]
    approved = r.json()["data"]

    listed = client.get(FINDINGS, params={"project_id": project}, headers=auth_headers)
    assert listed.status_code == 200, listed.text[:200]
    row = next(i for i in listed.json()["data"]["items"] if i["id"] == ids[0])
    assert row["reviewed"] is True
    assert row["reviewed_by"] == approved["reviewed_by"]
    assert row["reviewed_at"], row
    assert row["created_by"], "同时给出产出者与批准者，才谈得上事后核对"


@pytest.mark.parametrize("role", ["user", "auditor", "guest"])
async def test_review_endpoint_denies_roles_without_approve(
    client: TestClient, auth_headers, role: str
) -> None:
    """`(DATA, APPROVE)` = {reviewer, admin, superadmin}：auditor 不能批准自己给出的结论。

    这条是 FIX-1 的红灯核心（评审 [proved]：Task 5 交付时任何登录用户都能靠
    bid_review 铸出 high 结论，却没有人能在产品内解开）。
    """
    project = "23333333-3333-3333-3333-333333333333"
    ids = await _seed_findings(project)
    headers = await _headers_for_role(client, role)

    r = _review(client, headers, ids[0])
    assert r.status_code == 403, f"{role} 不该有复核权：{r.text[:300]}"
    # 拒绝不能留下半个状态
    row = client.get(FINDINGS, params={"project_id": project}, headers=auth_headers).json()["data"]["items"][0]
    assert row["reviewed"] is False and row["reviewed_by"] is None


async def test_review_endpoint_allows_reviewer_role(client: TestClient, auth_headers) -> None:
    """reviewer 在矩阵里（今天还没有授予它的端点，但角色语义必须先钉住）。"""
    project = "24444444-4444-4444-4444-444444444444"
    ids = await _seed_findings(project)
    headers = await _headers_for_role(client, "reviewer")

    r = _review(client, headers, ids[0])
    assert r.status_code == 200, r.text[:300]
    assert r.json()["data"]["reviewed"] is True


async def test_review_endpoint_refuses_to_overwrite_another_reviewer(
    client: TestClient, auth_headers
) -> None:
    """别人批过的行不能被覆盖：第二次批准必须是一次显式改判（本轮还没有改判端点）。"""
    project = "25555555-5555-5555-5555-555555555555"
    ids = await _seed_findings(project)
    first = _review(client, auth_headers, ids[0])
    assert first.status_code == 200, first.text[:300]
    reviewer_a = first.json()["data"]["reviewed_by"]

    other = await _headers_for_role(client, "reviewer")
    conflict_r = _review(client, other, ids[0])
    assert conflict_r.status_code == 409, conflict_r.text[:300]
    assert conflict_r.json()["code"] == "conflict"

    # 覆盖被拒之后，原来的批准凭据一个字都没变
    after = client.get(FINDINGS, params={"project_id": project}, headers=auth_headers).json()["data"]["items"][0]
    assert after["reviewed_by"] == reviewer_a
    assert after["reviewed_at"] == first.json()["data"]["reviewed_at"]

    # 同一个人重复批准不是"覆盖别人"，幂等放行（否则复核人被自己的手抖锁死）
    again = _review(client, auth_headers, ids[0])
    assert again.status_code == 200, again.text[:300]
    assert again.json()["data"]["reviewed_by"] == reviewer_a


async def test_review_endpoint_rejects_an_unreview_request(client: TestClient, auth_headers) -> None:
    """本端点只登记"已复核"。撤销/改判（复核不通过）是另一件事，没有实现就不许假装能撤销。"""
    project = "26666666-6666-6666-6666-666666666666"
    ids = await _seed_findings(project)

    r = client.post(
        f"{FINDINGS}/{ids[0]}/review", json={"reviewed": False}, headers=auth_headers
    )
    # 422 = 本项目的 `bad_request()` 工厂（`ValidationError`）的状态码，信封仍然是 code=validation_error
    assert r.status_code == 422, r.text[:300]
    assert r.json()["code"] == "validation_error"
    row = client.get(FINDINGS, params={"project_id": project}, headers=auth_headers).json()["data"]["items"][0]
    assert row["reviewed"] is False


async def test_review_endpoint_unknown_finding_is_404(client: TestClient, auth_headers) -> None:
    r = _review(client, auth_headers, str(uuid.uuid4()))
    assert r.status_code == 404, r.text[:200]


async def test_review_endpoint_writes_the_approval_into_the_chain(
    client: TestClient, auth_headers
) -> None:
    """写了 reviewed_at 却不留痕是自相矛盾（FIX-1 第 3 项）：批准必须进 audit_events 链。"""
    from sqlalchemy import select

    from app.infrastructure.audit_models import AuditEvent
    from app.services.chain_audit import verify_chain

    project = "27777777-7777-7777-7777-777777777777"
    ids = await _seed_findings(project)
    r = _review(client, auth_headers, ids[0])
    assert r.status_code == 200, r.text[:300]

    async with get_container().database().session() as session:
        rows = list(
            (
                await session.scalars(
                    select(AuditEvent).where(AuditEvent.action == "finding_reviewed")
                )
            ).all()
        )
        report = await verify_chain(session)
    assert report.ok, f"链必须仍然完整：{report.to_dict()}"
    assert len(rows) == 1, [row.action for row in rows]
    import json as _json

    payload = _json.loads(rows[0].payload_json)
    assert payload["finding_id"] == ids[0]
    assert payload["reviewed"] is True
    assert payload["actor"]["id"], payload
    assert rows[0].resource.startswith("finding")


# ══════════════════════════════════════════════════════════════════
# FIX-2（评审 Critical #2）：这把锁今天能被**任何登录用户**铸出来
#
# `POST /bid-review/collusion/records` 与 `/compliance/records` 此前只靠 router 级
# `Depends(get_current_user)`，而 severity 是**请求体里的原话**（`_record_severity`），
# 落库时还统一盖章 `source="rule_engine"`。评审 [proved]：一个新注册的 role=user
# 账号 POST `{"project_id": <别人家项目>, "severity": "high"}` → 200，之后管理员对
# 该项目的所有正式文书都 409。配合 FIX-1 之前的"没有钥匙"，交付物的实际含义是
# "任何人都能 jam 别人的文书流水线，没人能解开"。
#
# 这一组用例钉两件事：
#   1. 创建可被复核的审计结论需要 `(DATA, CREATE)`（auditor/admin/superadmin），
#      不是"登录了就行"；
#   2. severity 不是调用方的心愿：词表外的值一律收成 medium 并 warning，
#      于是也铸不出拦得住门禁的 high。
# ══════════════════════════════════════════════════════════════════

BR = "/api/v1/bid-review"
_RECORD_ENDPOINTS = ("/collusion/records", "/compliance/records")


@pytest.mark.parametrize("path", _RECORD_ENDPOINTS)
@pytest.mark.parametrize("role", ["user", "guest"])
async def test_logged_in_roles_cannot_create_reviewable_conclusions(
    client: TestClient, auth_headers, path: str, role: str
) -> None:
    """登录 ≠ 能往结论表里写东西：两个 record POST 都要过 `(DATA, CREATE)`。"""
    project = "3a111111-1111-1111-1111-111111111111"
    await _seed_project(project)
    headers = await _headers_for_role(client, role)

    r = client.post(f"{BR}{path}", json={"project_id": project, "severity": "high"}, headers=headers)
    assert r.status_code == 403, f"{role} 不该能建结论（{path}）：{r.text[:300]}"
    assert r.json()["code"] == "forbidden"

    # 拒绝之后项目里一行结论都没有，文书流水线也没被 jam
    rows = client.get(FINDINGS, params={"project_id": project}, headers=auth_headers).json()["data"]["items"]
    assert rows == [], rows
    allowed = client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers)
    assert allowed.status_code == 200, allowed.text[:300]


@pytest.mark.parametrize("path", _RECORD_ENDPOINTS)
async def test_auditor_can_create_conclusions(client: TestClient, auth_headers, path: str) -> None:
    """`(DATA, CREATE)` = {auditor, admin, superadmin}：审计员正常业务不能被这次收紧挡掉。"""
    project = "3a222222-2222-2222-2222-222222222222"
    await _seed_project(project)
    headers = await _headers_for_role(client, "auditor")

    r = client.post(f"{BR}{path}", json={"project_id": project, "severity": "medium"}, headers=headers)
    assert r.status_code == 200, r.text[:300]
    rows = client.get(FINDINGS, params={"project_id": project}, headers=auth_headers).json()["data"]["items"]
    assert len(rows) == 1 and rows[0]["severity"] == "medium"


async def test_body_supplied_high_is_still_a_blocker_for_an_auditor(
    client: TestClient, auth_headers
) -> None:
    """如实钉住"收紧了什么、没收紧什么"：auditor 有 CREATE 权，它写的 high **仍然**拦得住。

    本轮修的是"任何登录用户都能 jam"，不是"审计员不能给出高危结论"——
    后者要的是行级归属与产出/批准分离（N51），不在这一轮。
    """
    project = "3a333333-3333-3333-3333-333333333333"
    await _seed_project(project)
    headers = await _headers_for_role(client, "auditor")
    r = client.post(f"{BR}/collusion/records", json={"project_id": project, "severity": "high"}, headers=headers)
    assert r.status_code == 200, r.text[:300]
    blocked = client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers)
    assert blocked.status_code == 409, blocked.text[:300]


async def test_unrecognised_severity_falls_back_to_medium_and_cannot_jam(
    client: TestClient, auth_headers, caplog
) -> None:
    """词表外的 severity 不能变成 high：写进去的是 medium，并且留一条 warning。"""
    import logging

    project = "3a444444-4444-4444-4444-444444444444"
    await _seed_project(project)
    headers = await _headers_for_role(client, "auditor")

    with caplog.at_level(logging.WARNING, logger="audit.finding_service"):
        r = client.post(
            f"{BR}/collusion/records",
            json={"project_id": project, "severity": "灭顶之灾级"},
            headers=headers,
        )
    assert r.status_code == 200, r.text[:300]
    rows = client.get(FINDINGS, params={"project_id": project}, headers=auth_headers).json()["data"]["items"]
    assert rows[0]["severity"] == "medium", rows[0]
    assert any("灭顶之灾级" in rec.message or "severity" in rec.getMessage() for rec in caplog.records), [
        rec.getMessage() for rec in caplog.records
    ]
    # 词表外的值既然落不到 high，就拦不住门禁
    allowed = client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers)
    assert allowed.status_code == 200, allowed.text[:300]


# ══════════════════════════════════════════════════════════════════
# FIX-3（评审 Important #3）：门禁漏掉了**唯一真实写入方实际产出的那套词表**
#
# `bid_collusion.py` 给结论的级别是中文（重大/重要/一般，如 :328/:341/:354/:367/
# :403/:431），而 `report_gate.py` 原先只比字面量 `"high"`。评审 [proved]：
# 一个带两条串标结论（"IP 相同"= 重大、"保证金同源"= 重要）的项目**能出正式报告**；
# 反过来 `analysis.py:382` 与 `report_generation_service.py:711-718` 早就把
# 重大 当 high —— 也就是说门禁拦错了东西、放出了危险的东西。
# 现在写入口与门禁读同一张表（`finding_service.SEVERITY_ALIASES`）。
# ══════════════════════════════════════════════════════════════════


async def _force_severity_literal(finding_id: str, value: str) -> None:
    """把某一行的 severity 列**改写回中文原文**，模拟归一化之前就已存在的行。

    只服务于"门禁按词表反查"这一条断言（绕过写入侧），不是复核流程。
    """
    from sqlalchemy import update

    async with get_container().database().transaction() as session:
        await session.execute(
            update(AuditFinding).where(AuditFinding.id == finding_id).values(severity=value)
        )


async def test_gate_blocks_the_chinese_vocabulary_the_real_writer_produces(
    client: TestClient, auth_headers
) -> None:
    """`重大` 必须拦住（写入侧归一 + 门禁按同一张表反查，两头都是同一个口径）。"""
    project = "4b111111-1111-1111-1111-111111111111"
    await _seed_project(project)
    await _seed_findings(project, count=1, severity="重大")

    blocked = client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers)
    assert blocked.status_code == 409, blocked.text[:300]
    assert blocked.json()["data"]["high_total"] == 1, blocked.json()
    assert blocked.json()["data"]["high_reviewed"] == 0
    assert "1 条高危结论未经复核" in blocked.json()["message"]


async def test_gate_passes_after_a_chinese_severity_conclusion_is_approved(
    client: TestClient, auth_headers
) -> None:
    """同一条 `重大` 结论，复核之后必须放行 —— 锁有钥匙，词表也认得它。"""
    project = "4b222222-2222-2222-2222-222222222222"
    await _seed_project(project)
    ids = await _seed_findings(project, count=2, severity="严重")
    blocked = client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers)
    assert blocked.status_code == 409, blocked.text[:300]

    await _approve_all(client, auth_headers, ids)
    allowed = client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers)
    assert allowed.status_code == 200, allowed.text[:300]


async def test_medium_chinese_vocabulary_does_not_block(client: TestClient, auth_headers) -> None:
    """`重要`/`较大` 是 medium，不按 high 拦（规格只说 high，R4：不擅自扩大阻断面）。"""
    project = "4b333333-3333-3333-3333-333333333333"
    await _seed_project(project)
    for severity in ("重要", "较大", "中"):
        await _seed_findings(project, count=1, severity=severity)

    r = client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers)
    assert r.status_code == 200, r.text[:300]
    rows = client.get(FINDINGS, params={"project_id": project}, headers=auth_headers).json()["data"]["items"]
    assert {row["severity"] for row in rows} == {"medium"}, rows


async def test_low_chinese_vocabulary_does_not_block(client: TestClient, auth_headers) -> None:
    """`一般`/`轻微`/`低` 是 low：串标检测里最常见的取值，绝不能把文书全拦死。"""
    project = "4b444444-4444-4444-4444-444444444444"
    await _seed_project(project)
    for severity in ("一般", "轻微", "低"):
        await _seed_findings(project, count=1, severity=severity)

    r = client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers)
    assert r.status_code == 200, r.text[:300]


async def test_gate_blocks_a_legacy_row_that_stores_the_chinese_literal(
    client: TestClient, auth_headers
) -> None:
    """库里**已经存在**的行也可能是中文原文（归一化之前落库的、或绕过服务层写进去的）。

    门禁因此不是 `severity == "high"`，而是 `severity IN (high 的那一组字面量)` ——
    两边读同一张 `SEVERITY_ALIASES`，写入侧的归一化不能替代读取侧的反查。
    """
    project = "4b555555-5555-5555-5555-555555555555"
    await _seed_project(project)
    ids = await _seed_findings(project, count=1, severity="high")
    await _force_severity_literal(ids[0], "重大")

    blocked = client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers)
    assert blocked.status_code == 409, blocked.text[:300]
    assert blocked.json()["data"]["high_total"] == 1

    # 复核之后放行，且中文原文没被改动（本轮不回填历史行：库里 0 行，见报告）
    await _approve_all(client, auth_headers, ids)
    assert client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers).status_code == 200
    rows = client.get(FINDINGS, params={"project_id": project}, headers=auth_headers).json()["data"]["items"]
    assert rows[0]["severity"] == "重大", "门禁读词表，不等于偷偷改写历史行"


async def test_gate_counts_the_real_collusion_shape(client: TestClient, auth_headers) -> None:
    """复现评审的那两条结论（"IP 相同"= 重大、"保证金同源"= 重要）—— 项目必须被拦住。"""
    project = "4b666666-6666-6666-6666-666666666666"
    await _seed_project(project)
    async with get_container().database().transaction() as session:
        await record_findings(
            session,
            project_id=project,
            module="bid_review",
            kind="detection",
            items=[
                {"issue": "IP 地址相同", "severity": "重大"},
                {"issue": "保证金同源", "severity": "重要"},
            ],
            source_meta=RULE_META,
            user_id=USER,
        )

    blocked = client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers)
    assert blocked.status_code == 409, blocked.text[:300]
    assert blocked.json()["data"]["high_total"] == 1, "只有 重大 那一条算高危"
    assert "1 条高危结论未经复核" in blocked.json()["message"]


# ══════════════════════════════════════════════════════════════════
# FIX-4（评审 Important #4）：门禁不再数 `/api/v1/findings` 刻意隐藏的那些行
#
# `detection_run` 信封行是一次运行的**元数据载体**（summary/risk_score 靠它原样还原），
# Task 3 就判定它"不是审计结论"并默认从结论列表里排除（`findings.py` 的 ENVELOPE_KINDS）。
# 门禁原先照单全收，于是评审 [proved]：只有 1 条高风险信封的项目被拦住，
# 而被告知"去复核"的人在 `/api/v1/findings` 里一行都找不到 —— 只能把门禁当 bug，
# 走向 N43 的无痕删结论。现在两边同一口径（`finding_service.ENVELOPE_KINDS`，
# 一份真相），409 的 payload 也把自己数了什么写清楚。
# ══════════════════════════════════════════════════════════════════


async def test_envelope_only_project_is_not_blocked(client: TestClient, auth_headers) -> None:
    """只有信封行的项目 = **零条结论**，门禁必须放行（两个方向的第一边）。"""
    project = "5c111111-1111-1111-1111-111111111111"
    await _seed_project(project)
    await _seed_envelope_only(project)

    # 结论列表里一行都没有：这就是"看不见却拦住你"的那个洞
    rows = client.get(FINDINGS, params={"project_id": project}, headers=auth_headers).json()["data"]["items"]
    assert rows == [], rows
    # 显式把信封请出来，它确实在（说明"没数到"不是因为行不存在）
    with_runs = client.get(
        FINDINGS, params={"project_id": project, "include_runs": "true"}, headers=auth_headers
    ).json()["data"]["items"]
    assert [r["kind"] for r in with_runs] == ["detection_run"]
    assert with_runs[0]["severity"] == "high"

    r = client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers)
    assert r.status_code == 200, r.text[:300]


async def test_real_conclusion_alongside_an_envelope_is_blocked(
    client: TestClient, auth_headers
) -> None:
    """另一边的方向：同一项目里既有信封又有真结论，拦人的是**那条结论**，计数也只算它。"""
    project = "5c222222-2222-2222-2222-222222222222"
    await _seed_project(project)
    await _seed_envelope_only(project)
    ids = await _seed_findings(project, count=1, severity="high")

    blocked = client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers)
    assert blocked.status_code == 409, blocked.text[:300]
    data = blocked.json()["data"]
    assert data["high_total"] == 1, "信封那一条 high 不许混进计数"
    assert data["excluded_kinds"] == ["detection_run"]
    # 拦住人的东西现在看得见了对得上：默认列表就是那一条
    rows = client.get(FINDINGS, params={"project_id": project}, headers=auth_headers).json()["data"]["items"]
    assert [r["id"] for r in rows] == ids

    await _approve_all(client, auth_headers, ids)
    assert client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers).status_code == 200


async def test_service_gate_excludes_envelopes_too(isolated_settings) -> None:
    """服务级同一条口径：`assert_reportable` 不看信封，不看 kind 以外的行一律照旧。"""
    project = "5c333333-3333-3333-3333-333333333333"
    await _seed_envelope_only(project, severity="high")
    async with get_container().database().session() as session:
        await assert_reportable(session, project_id=project)  # 不抛即为放行


async def test_gate_payload_states_what_it_counted(client: TestClient, auth_headers) -> None:
    """409 的 `data` 必须自证口径，否则"被拦却找不到拦我的东西"会重演。"""
    project = "5c444444-4444-4444-4444-444444444444"
    await _seed_project(project)
    await _seed_findings(project, count=1, severity="重大")

    r = client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers)
    assert r.status_code == 409, r.text[:300]
    data = r.json()["data"]
    assert data["excluded_kinds"] == ["detection_run"], data
    assert "信封" in data["counted_kinds"], data
    # 词表也一起给：被拦的人要能判断"我这条到底算不算高危"
    assert set(data["counted_severity_values"]) == {"high", "高", "重大", "严重"}, data


# ══════════════════════════════════════════════════════════════════
# 修复轮 2 / FIX2-1（评审 Important #5）：`POST /` 的门禁判的是一个**没人校验过的句柄**
#
# 评审 [proved]：`project_id="PROJ-71e7b4"`（库里没有这个项目）→ 200 草稿，随后
# `POST /reports/{id}/finalize` → 200 `status="final"`，而同一个库里另一个真项目因一条
# 未复核的高危结论被拦着。根因是 SQLite 侧根本不强制外键
# （`app/infrastructure/database.py:52-82` 的 PRAGMA 清单里没有 `foreign_keys=ON`，
# 记 docs/KNOWN_GAPS.md N54），所以 `reports.project_id` 那个 ForeignKey 今天只是装饰。
# 门禁的判据是"本项目的高危结论复核了没有"，句柄不存在就等于没有门禁。
# ══════════════════════════════════════════════════════════════════


async def test_manual_create_refuses_a_fabricated_project_handle(
    client: TestClient, auth_headers
) -> None:
    """凭空的 project_id 不能出文书：先认项目，再谈门禁，且拒绝不得留下任何行。"""
    blocked_real = "8f111111-1111-1111-1111-111111111111"
    await _seed_project(blocked_real, name="真的被拦着的项目")
    await _seed_findings(blocked_real, count=1, severity="重大")

    bogus = f"PROJ-{uuid.uuid4().hex[:6]}"
    payload = {
        "project_id": bogus,
        "project_name": "别名项目",
        "risk_level": "high",
        "issues": [{"issue": "未经复核的高危结论", "severity": "high", "amount": 100}],
    }
    r = client.post(f"{REPORTS}/", json=payload, headers=auth_headers)
    assert r.status_code == 404, f"不存在的项目句柄不该能出文书：{r.status_code} {r.text[:300]}"
    assert r.json()["code"] == "not_found", r.text[:300]
    # 拒绝必须发生在写行之前：库里一行报告都不能多
    listing = client.get(f"{REPORTS}/", params={"project_id": bogus}, headers=auth_headers)
    assert listing.json()["data"]["total"] == 0, listing.text[:300]
    # 对照：真项目仍然走门禁（409），说明这次收紧没有把句柄检查变成放行
    blocked = client.post(f"{REPORTS}/from-project/{blocked_real}", headers=auth_headers)
    assert blocked.status_code == 409, blocked.text[:300]


@pytest.mark.parametrize("bad_handle", ["PROJ-71e7b4", "not-a-uuid-at-all", "0000000000000000"])
async def test_manual_create_refuses_handles_that_are_not_projects(
    client: TestClient, auth_headers, bad_handle: str
) -> None:
    """三种形状的凭空句柄都要被拒（`to_uuid_str` 对非 UUID 是原样放行，不是校验）。"""
    r = client.post(
        f"{REPORTS}/",
        json={
            "project_id": bad_handle,
            "project_name": "别名项目",
            "issues": [{"issue": "未批先建", "severity": "high"}],
        },
        headers=auth_headers,
    )
    assert r.status_code == 404, f"{bad_handle!r} 不该被当成项目：{r.status_code} {r.text[:200]}"
    listing = client.get(f"{REPORTS}/", params={"project_id": bad_handle}, headers=auth_headers)
    assert listing.json()["data"]["total"] == 0


async def test_manual_create_still_works_for_a_real_project_without_findings(
    client: TestClient, auth_headers
) -> None:
    """真项目 + 零结论 → 照常 200：这次收紧不许伤到正常业务（同 N51 的局限 (i)）。"""
    project = "8f222222-2222-2222-2222-222222222222"
    await _seed_project(project, name="干净项目")
    r = client.post(
        f"{REPORTS}/",
        json={
            "project_id": project,
            "project_name": "干净项目",
            "issues": [{"issue": "台账不及时", "severity": "low"}],
        },
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text[:300]
    assert r.json()["data"]["project_id"] == project


# ══════════════════════════════════════════════════════════════════
# 修复轮 2 / FIX2-2（评审 Important #6）：被门禁拦住的那个动作，本身只要登录就能做
#
# `finalize` 就是"草稿变成对外文书"的那一刻，此前只挂 `Depends(get_current_user)`，
# 而权限矩阵里 `(Resource.REPORT, Action.APPROVE)`（`app/core/permissions.py:78`，
# = {reviewer, admin, superadmin}）在 `app/` 里 0 处引用。本轮把它接上。
# 如实的局限（写在 docs/KNOWN_GAPS.md N51）：`reviewer` 今天仍然没有授予入口，
# 所以这一档实际生效的是 {admin, superadmin}；`auditor`（能建报告的那一档）
# 从此**不能**定稿 —— 这是矩阵本来的口径，与 (WORKPAPER, APPROVE)、
# 修复轮 1 新增的 (DATA, APPROVE) 一致，不是本轮新发明的分离。
# ══════════════════════════════════════════════════════════════════


@pytest.mark.parametrize("role", ["user", "auditor", "guest"])
async def test_finalize_requires_report_approve_fix22(
    client: TestClient, auth_headers, role: str
) -> None:
    """定稿要的是 `(REPORT, APPROVE)`：登录 ≠ 能把草稿变成对外文书。"""
    project = "9a111111-1111-1111-1111-111111111111"
    await _seed_project(project)
    report_id = await _seed_draft_report(project)
    headers = await _headers_for_role(client, role)

    r = client.post(f"{REPORTS}/{report_id}/finalize", headers=headers)
    assert r.status_code == 403, f"{role} 不该能定稿：{r.status_code} {r.text[:300]}"
    assert r.json()["code"] == "forbidden", r.text[:300]
    # 拒绝必须没有副作用：草稿还是草稿
    assert await _report_status(report_id) == "draft"


async def test_finalize_allows_roles_with_report_approve_fix22(
    client: TestClient, auth_headers
) -> None:
    """矩阵里那一档给的角色放行：admin（`auth_headers`）与 reviewer；项目干净、门禁不拦。"""
    project = "9a222222-2222-2222-2222-222222222222"
    await _seed_project(project)

    admin_report = await _seed_draft_report(project)
    r = client.post(f"{REPORTS}/{admin_report}/finalize", headers=auth_headers)
    assert r.status_code == 200, r.text[:300]
    assert r.json()["data"]["status"] == "final"

    reviewer_headers = await _headers_for_role(client, "reviewer")
    reviewer_report = await _seed_draft_report(project)
    r2 = client.post(f"{REPORTS}/{reviewer_report}/finalize", headers=reviewer_headers)
    assert r2.status_code == 200, r2.text[:300]
    assert r2.json()["data"]["status"] == "final"


async def test_finalize_authorization_precedes_the_gate_fix22(
    client: TestClient, auth_headers
) -> None:
    """授权在门禁之前：无权角色拿到的是 403（"你不能定稿"），不是 409（"结论没复核"）。

    反过来也会说清一件事 —— 403 这条路径不读结论表，所以无权者连"这个项目有没有
    未复核高危结论"都探不出来。
    """
    project = "9a333333-3333-3333-3333-333333333333"
    await _seed_project(project)
    await _seed_findings(project, count=1, severity="重大")  # 门禁此刻会拦
    report_id = await _seed_draft_report(project)
    headers = await _headers_for_role(client, "auditor")

    r = client.post(f"{REPORTS}/{report_id}/finalize", headers=headers)
    assert r.status_code == 403, r.text[:300]
    assert await _report_status(report_id) == "draft"
    # 有权角色在同一份报告上拿到的是 409，说明两条判断都在、只是顺序不同
    blocked = client.post(f"{REPORTS}/{report_id}/finalize", headers=auth_headers)
    assert blocked.status_code == 409, blocked.text[:300]


async def test_unknown_report_is_still_404_for_an_authorized_user_fix22(
    client: TestClient, auth_headers
) -> None:
    """接上授权之后，"报告不存在"仍然说"报告不存在"（404），不被 403/409 顶掉。"""
    r = client.post(f"{REPORTS}/{uuid.uuid4()}/finalize", headers=auth_headers)
    assert r.status_code == 404, r.text[:200]


# ══════════════════════════════════════════════════════════════════
# 修复轮 2 / FIX2-3（评审 Important #7）：两个文书产出方根本不在门禁的视野里
#
# 评审 [proved]：一条 `重大` 证据 + **零条结论**的项目，能从门禁看不见的路上出正式
# 文书。两个产出方：
#   * `POST /api/v1/bid-review/reports`（`app/api/bid_review.py:957-966`，配套
#     `GET /bid-review/reports/{id}/download` :978-1001 给出可下载的"审查报告"）；
#   * `ReportDraftSkill`（`app/skills/audit_skills.py:660-722`，注册在
#     `app/skills/manager.py:111`，可达路径 `POST /api/v1/skills/agent/execute`，
#     actions 里给 download_docx / export_pdf）。
# 裁定：请求里**带**项目句柄的，就在同一个 session 上过 `assert_reportable`；
# **不带**项目上下文的**不许臆造门禁** —— 让它照常工作，把绕过写进 KNOWN_GAPS N55
# （按证据/底稿门禁才是真正的解，属 Phase 2）。
# ══════════════════════════════════════════════════════════════════

BR_BASE = "/api/v1/bid-review"


async def test_bid_review_report_production_is_gated_for_a_known_project(
    client: TestClient, auth_headers
) -> None:
    """带真实 project_id 的审查报告产出必须过门禁，且被拒不许存进 `_reports`。"""
    project = "9b111111-1111-1111-1111-111111111111"
    await _seed_project(project)
    ids = await _seed_findings(project, count=1, severity="重大")

    body = {"title": "某工程招投标审查报告", "project_id": project, "type": "summary",
            "content": "三家投标人 IP 相同"}
    # `_reports` 是**进程内存**（本模块未迁库的那一类），所以断言用"前后差"而不是绝对值
    before = client.get(f"{BR_BASE}/reports", headers=auth_headers).json()["data"]["total"]
    r = client.post(f"{BR_BASE}/reports", json=body, headers=auth_headers)
    assert r.status_code == 409, f"未复核高危结论的项目不能出审查报告：{r.status_code} {r.text[:300]}"
    assert r.json()["code"] == "conflict", r.text[:300]
    assert "未经复核" in r.json()["message"]
    after = client.get(f"{BR_BASE}/reports", headers=auth_headers).json()["data"]["total"]
    assert after == before, f"被拒不该多出一份报告：before={before} after={after}"

    # 复核之后同一条请求放行
    await _approve_all(client, auth_headers, ids)
    ok = client.post(f"{BR_BASE}/reports", json=body, headers=auth_headers)
    assert ok.status_code == 200, ok.text[:300]
    rid = ok.json()["data"]["id"]
    downloaded = client.get(f"{BR_BASE}/reports/{rid}/download", headers=auth_headers)
    assert downloaded.status_code == 200
    assert "IP 相同" in downloaded.text


async def test_bid_review_report_refuses_a_handle_that_is_not_a_project(
    client: TestClient, auth_headers
) -> None:
    """凭空的 project_id 不能当"免门禁通行证"用（FIX2-1 同一口径，不能刚补完就自己绕开）。"""
    bogus = f"PROJ-{uuid.uuid4().hex[:6]}"
    before = client.get(f"{BR_BASE}/reports", headers=auth_headers).json()["data"]["total"]
    r = client.post(
        f"{BR_BASE}/reports",
        json={"title": "换个句柄就出报告", "project_id": bogus, "content": "x"},
        headers=auth_headers,
    )
    assert r.status_code == 404, r.text[:300]
    assert r.json()["code"] == "not_found", r.text[:300]
    after = client.get(f"{BR_BASE}/reports", headers=auth_headers).json()["data"]["total"]
    assert after == before, "句柄不存在同样不许留下一份报告"


async def test_bid_review_report_without_project_context_still_works(
    client: TestClient, auth_headers
) -> None:
    """如实钉住**本轮没有拦**的那一半：请求里根本没有项目上下文，不臆造门禁。

    这一条不是"通过"，是 N55 记录的绕过本身：body 不带 project_id 时文书照出。
    """
    r = client.post(
        f"{BR_BASE}/reports",
        json={"title": "没有项目归属的说明材料", "content": "自由文本"},
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text[:300]
    assert r.json()["data"]["status"] == "completed"


async def test_report_draft_skill_is_gated_when_it_names_a_project(isolated_settings) -> None:
    """`ReportDraftSkill` 拿到 project_id 时必须过门禁：正式报告草稿不再走侧门。"""
    from app.skills.audit_skills import ReportDraftSkill
    from app.skills.base import SkillContext

    project = "9b222222-2222-2222-2222-222222222222"
    await _seed_project(project)
    await _seed_findings(project, count=1, severity="重大")

    skill = ReportDraftSkill()
    context = SkillContext(
        query="生成审计报告",
        project_id=project,
        container=get_container(),
        metadata={
            "doc_type": "audit_report",
            "project_name": "城中村改造审计",
            "issues": [{"issue": "未批先建", "severity": "high", "amount": 5000}],
        },
    )
    result = await skill.execute(context)
    assert not result.success, f"门禁必须拦住这条出文书的路：{result.data} {result.response[:200]}"
    assert "未经复核" in (result.error or "") + result.response, (result.error, result.response[:200])
    assert "content" not in result.data, "被拒不返回文书正文"


async def test_report_draft_skill_keeps_draft_and_workpaper_documents_open(isolated_settings) -> None:
    """底稿/取证单不拦（绑定约束 + 完成定义 #6 的口径）：同一批未复核结论下照常出。"""
    from app.skills.audit_skills import ReportDraftSkill
    from app.skills.base import SkillContext

    project = "9b333333-3333-3333-3333-333333333333"
    await _seed_project(project)
    await _seed_findings(project, count=1, severity="重大")
    skill = ReportDraftSkill()

    for doc_type in ("workpaper", "evidence"):
        result = await skill.execute(SkillContext(
            query="生成底稿",
            project_id=project,
            container=get_container(),
            metadata={
                "doc_type": doc_type,
                "project_name": "城中村改造审计",
                "issues": [{"issue": "未批先建", "severity": "high"}],
            },
        ))
        assert result.success, f"{doc_type} 属于审计过程文书，不该被门禁拦住：{result.error}"
        assert result.data.get("content")


async def test_report_draft_skill_without_project_context_still_works(isolated_settings) -> None:
    """另一半如实的账：调用方没给项目句柄（也没有可判断的归档键）时不臆造门禁 → N55。"""
    from app.skills.audit_skills import ReportDraftSkill
    from app.skills.base import SkillContext

    result = await ReportDraftSkill().execute(SkillContext(
        query="生成审计报告",
        container=get_container(),
        metadata={
            "doc_type": "audit_report",
            "project_name": "没有项目归属的一次草拟",
            "issues": [{"issue": "未批先建", "severity": "high"}],
        },
    ))
    assert result.success, result.error
    assert result.data.get("content")


# ══════════════════════════════════════════════════════════════════
# R7（完成定义 #5：生产环境缺 LLM key 必须拒绝启动）的用例不在本文件：
# 它守的是 `Settings` 的构造规则，与报告门禁无关，同类的生产校验用例
# （弱密钥 / 管理员密码 / CORS）都在 tests/test_core.py::TestSettings，
# 所以那三条也加在那里（见该文件的 test_production_*_llm_key_* 用例）。
# ══════════════════════════════════════════════════════════════════



# ══════════════════════════════════════════════════════════════════
# 修复轮 2b / FIX2-7：正式文书里的严重度必须读 severity，不是 status
# 评审实测：一条 severity="重大" 的证据在生成的报告里被印成 [LOW]、
# high_severity_count=0 —— 一份低估风险的审计文书。
# ══════════════════════════════════════════════════════════════════


async def test_report_severity_uses_the_severity_field(isolated_settings) -> None:
    """severity="重大" 的证据必须算作 high：归一化走 finding_service 的唯一词表。"""
    from app.services.report_generation_service import ReportGenerationService

    pid = str(uuid.uuid4())
    await _seed_project(pid)
    async with get_container().database().transaction() as session:
        report = await ReportGenerationService().generate_from_project(
            session,
            project_id=pid,
            project_name="市政道路工程审计",
            evidences=[{
                "id": "ev-1",
                "issue": "未批先建，边设计边施工",
                "severity": "重大",
                "amount": 5_000.0,
                "status": "confirmed",
            }],
        )
    assert report.high_severity_count == 1
    assert report.risk_level == "high"
    assert "高风险 1 项" in report.summary


async def test_report_severity_falls_back_to_status_only_when_absent(isolated_settings) -> None:
    """证据没给 severity 时，仍按旧的 status 推断（修复不许改掉这一条路径的形状）。"""
    from app.services.report_generation_service import ReportGenerationService

    pid = str(uuid.uuid4())
    await _seed_project(pid)
    async with get_container().database().transaction() as session:
        report = await ReportGenerationService().generate_from_project(
            session,
            project_id=pid,
            project_name="市政道路工程审计",
            evidences=[{
                "id": "ev-2",
                "issue": "签证手续不完备",
                "severity": "",
                "amount": 1_000.0,
                "status": "重大",
            }],
        )
    assert report.high_severity_count == 1


async def test_report_low_status_does_not_downgrade_a_high_severity(isolated_settings) -> None:
    """最坏的那种错：status 看着轻、severity 明确是 high —— 必须以 severity 为准。"""
    from app.services.report_generation_service import ReportGenerationService

    pid = str(uuid.uuid4())
    await _seed_project(pid)
    async with get_container().database().transaction() as session:
        report = await ReportGenerationService().generate_from_project(
            session,
            project_id=pid,
            project_name="专项资金审计",
            evidences=[{
                "id": "ev-3",
                "issue": "截留挪用专项资金",
                "severity": "high",
                "amount": 800_000.0,
                "status": "draft",
            }],
        )
    assert report.high_severity_count == 1
    assert report.risk_level == "high"


# ══════════════════════════════════════════════════════════════════
# 批 2 G1（终审 §(C) N16）：生成的文书必须自陈出处
# 一份由截断阅读 + 未复核结论拼出来的正式报告，今天在纸面上与一份
# 全人工确认的报告**完全一样**。这一组用例守的就是这个差别。
# 刻意**不加列**：依据是渲染时从查得到的数据拼出来的（评审明确警告
# `reports.assurance_json` 会打断逐字节断言与模板变量却不增加真相）。
# ══════════════════════════════════════════════════════════════════

_ASSURANCE_LABELS = (
    "正文条目来自哪里",
    "本次分析结论来源(source)",
    "服务方(llm_provider)",
    "输入是否被截断",
    "本项目结论行(audit_findings)",
    "其中高危",
    "其中已人工复核",
    "复核人/复核时间",
    "证据状态分布",
    "底稿结论状态分布",
    "报告门禁",
    "严重度判定口径",
)


async def test_generated_document_prints_the_truncation_line(isolated_settings) -> None:
    """简报点名的第一条：由**被截断的分析**生成的文书，纸上必须有截断那一行。"""
    from app.services.report_generation_service import ReportGenerationService

    pid = str(uuid.uuid4())
    await _seed_project(pid)
    async with get_container().database().transaction() as session:
        report = await ReportGenerationService().generate_report(
            session,
            project_id=pid,
            project_name="市政道路工程审计",
            issues=[{"issue": "未批先建", "severity": "high", "amount": 5000}],
            analysis_provenance={
                "source": "hybrid",
                "llm_provider": "deepseek",
                "truncated": True,
            },
        )
    assert "输入是否被截断" in report.content
    assert "只取了前 8000 字" in report.content, "截断必须说得出口，不能只有一个布尔"
    assert "本次分析结论来源(source)" in report.content
    assert "hybrid" in report.content and "deepseek" in report.content


async def test_generated_document_says_the_text_was_read_in_full(isolated_settings) -> None:
    """另一半形状：truncated=False 也要**说出来**，省略这一行会被读成"没截断"。"""
    from app.services.report_generation_service import ReportGenerationService

    pid = str(uuid.uuid4())
    await _seed_project(pid)
    async with get_container().database().transaction() as session:
        report = await ReportGenerationService().generate_report(
            session,
            project_id=pid,
            project_name="专项资金审计",
            issues=[{"issue": "截留专项资金", "severity": "medium"}],
            analysis_provenance={"source": "rule_engine", "llm_provider": "none", "truncated": False},
        )
    assert "否 —— 源文本完整读入" in report.content


async def test_generated_document_names_the_human_reviewer(isolated_settings) -> None:
    """简报点名的第二条：由**已复核结论**生成的文书必须写出复核人是谁。"""
    from datetime import UTC, datetime

    from sqlalchemy import update

    from app.services.report_generation_service import ReportGenerationService

    pid = str(uuid.uuid4())
    await _seed_project(pid)
    finding_ids = await _seed_findings(pid, count=2, severity="重大")
    reviewer = "reviewer-9f8e7d6c"
    reviewed_at = datetime(2026, 10, 18, 3, 4, 5, tzinfo=UTC)
    async with get_container().database().transaction() as session:
        await session.execute(
            update(AuditFinding)
            .where(AuditFinding.id == finding_ids[0])
            .values(reviewed=True, reviewed_by=reviewer, reviewed_at=reviewed_at)
        )
    async with get_container().database().transaction() as session:
        report = await ReportGenerationService().generate_report(
            session, project_id=pid, project_name="城中村改造审计", issues=[]
        )
    assert reviewer in report.content, "复核人必须被点名"
    assert "已复核" in report.content and "未复核" in report.content
    # 高危计数走的是唯一词表：库里那两条"重大"必须被数成高危（G4 的前置）
    assert "**其中高危**：2 条" in report.content


async def test_assurance_lines_unknown_when_nothing_is_known(isolated_settings) -> None:
    """不知道的一律印 `未知`，**不许整行省略**（这就是本轮要关的失效模式）。"""
    from app.services.report_generation_service import ReportGenerationService

    pid = str(uuid.uuid4())
    await _seed_project(pid)
    async with get_container().database().transaction() as session:
        report = await ReportGenerationService().generate_report(
            session, project_id=pid, project_name="没有分析来源的一份文书", issues=[]
        )
    for label in _ASSURANCE_LABELS:
        assert label in report.content, f"依据与局限少了这一行：{label}"
    assert "未知" in report.content
    # 没有 provenance 传进来时，"完整读入"这种暗示干净的说法一个都不许出现
    assert "源文本完整读入" not in report.content


async def test_assurance_section_without_db_handle_says_it_was_not_read(isolated_settings) -> None:
    """查不了 ≠ 查出来是空的：没有 session 时这一行必须写明"这张表根本没被读过"。"""
    from app.services.report_generation_service import compose_assurance

    assurance = await compose_assurance(None, project_id=None, item_origin="x")
    assert "根本没被读过" in assurance["本项目结论行(audit_findings)"]
    assert assurance["其中已人工复核"] == "未知"

    empty = await compose_assurance(None, project_id="")
    assert "根本没被读过" in empty["本项目结论行(audit_findings)"]


async def test_assurance_block_survives_html_json_and_template(isolated_settings) -> None:
    """这一节必须活过下载/打印：三种格式与自定义模板路径都得带上（G1 的第三条要求）。"""
    from app.services.report_generation_service import _ASSURANCE_TITLE, ReportGenerationService

    pid = str(uuid.uuid4())
    await _seed_project(pid)
    svc = ReportGenerationService()
    async with get_container().database().transaction() as session:
        await svc.ensure_builtin_templates(session)
        tpl = (await svc.list_templates(session))[0]

    for fmt in ("markdown", "html", "json"):
        async with get_container().database().transaction() as session:
            report = await svc.generate_report(
                session,
                project_id=pid,
                project_name="多格式一致性检查",
                issues=[{"issue": "虚报工程量", "severity": "high"}],
                format=fmt,
                analysis_provenance={"source": "llm", "llm_provider": "ollama", "truncated": True},
            )
        assert _ASSURANCE_TITLE in report.content, f"{fmt} 格式丢了依据这一节"
        assert "严重度判定口径" in report.content, f"{fmt} 格式丢了口径这一行"
        assert report.byte_size == len(report.content.encode("utf-8"))

    async with get_container().database().transaction() as session:
        report = await svc.generate_report(
            session,
            project_id=pid,
            project_name="模板路径也要带依据",
            issues=[{"issue": "超概算", "severity": "high"}],
            template_id=tpl.id,
        )
    assert _ASSURANCE_TITLE in report.content, "自定义模板里没有 assurance 变量，所以这一节必须补在模板之外"


# ══════════════════════════════════════════════════════════════════
# 批 2 G2（终审 §(C) N17）：POST /api/v1/reports/ 不再把调用方自报的
# issues 原样印进正式文书。旧形状：`issues: list[dict]` 照单全收，
# 任意文本 + 任意 severity 都能进文书，而门禁看不见它们（那些条目
# 从不落 audit_findings）。
# 裁定：**词表外的严重度是 422，不是"归一化成 medium 再 warn"** ——
# 把人家写在正式文书里的 critical 悄悄改成 MEDIUM 是在纸上说谎。
# ══════════════════════════════════════════════════════════════════


async def _report_row_count(project_id: str) -> int:
    from sqlalchemy import func, select

    async with get_container().database().session() as session:
        return int((await session.execute(
            select(func.count()).select_from(Report).where(Report.project_id == project_id)
        )).scalar_one())


async def test_post_reports_refuses_a_severity_outside_the_vocabulary(
    client: TestClient, auth_headers
) -> None:
    """词表外的 severity → 422，且一条报告都不许落库。"""
    project = "a2a2a2a2-0000-0000-0000-000000000001"
    await _seed_project(project, name="严重度契约验证")
    before = await _report_row_count(project)

    r = client.post(f"{REPORTS}/", headers=auth_headers, json={
        "project_id": project,
        "project_name": "严重度契约验证",
        "issues": [{"issue": "围标串标", "severity": "灭顶之灾级"}],
    })
    assert r.status_code == 422, r.text[:300]
    assert "唯一词表" in r.text, "422 必须说清楚是哪个契约拦的、可接受取值在哪"
    assert await _report_row_count(project) == before, "被拒的请求不许留下报告行"


async def test_post_reports_refuses_an_item_without_text(client: TestClient, auth_headers) -> None:
    """没有 issue 文本的条目：印在纸上什么都不是，却会被 issues_count 数进去。"""
    project = "a2a2a2a2-0000-0000-0000-000000000002"
    await _seed_project(project, name="空条目契约验证")

    for bad in ([{"severity": "high"}], [{"issue": "   ", "severity": "high"}], [{}]):
        r = client.post(f"{REPORTS}/", headers=auth_headers, json={
            "project_id": project, "project_name": "空条目契约验证", "issues": bad,
        })
        assert r.status_code == 422, f"{bad} 本该被拒：{r.text[:200]}"


async def test_post_reports_counts_a_chinese_severity_as_high_in_the_document(
    client: TestClient, auth_headers
) -> None:
    """简报要求的那条交付物用例：`重大` 必须在文书里被数成高危。

    旧形状是文书正文印着 `[重大]`、同一页的 `high_severity_count` 却是 0
    （终审 §(B) 矛盾 1）。现在 severity 在入口就被收成 canonical token，
    计数与正文因此不可能再各说各话。
    """
    project = "a2a2a2a2-0000-0000-0000-000000000003"
    await _seed_project(project, name="中文严重度文书验证")

    r = client.post(f"{REPORTS}/", headers=auth_headers, json={
        "project_id": project,
        "project_name": "中文严重度文书验证",
        "issues": [
            {"issue": "保证金来自同一账户", "severity": "重大"},
            {"issue": "签证手续不完备", "severity": "重要"},
            {"issue": "台账登记不及时", "severity": "一般"},
        ],
    })
    assert r.status_code == 200, r.text[:300]
    data = r.json()["data"]
    assert data["high_severity_count"] == 1, "重大 必须算进 high_severity_count"
    assert data["medium_severity_count"] == 1, "重要 必须算进 medium_severity_count"

    got = client.get(f"{REPORTS}/{data['id']}", headers=auth_headers)
    content = got.json()["data"]["content"]
    assert "[HIGH]" in content and "[重大]" not in content
    assert "高风险 1" in content, "文书抬头的高风险个数必须与正文条目一致"
    assert "调用方在请求体 issues 里自报的文本" in content, "G1 那一节要说清正文不是从表里汇总的"


async def test_post_reports_keeps_backward_compatible_shape_and_extra_keys(
    client: TestClient, auth_headers
) -> None:
    """响应形状一字未改；调用方多写的键也不许被契约悄悄吃掉（`extra="allow"`）。

    这条断的是"**没有静默丢数据**"：markdown 渲染器只认得那几个已知字段，
    所以拿 json 格式来验 —— 多写的键必须原样还在文书里。
    """
    project = "a2a2a2a2-0000-0000-0000-000000000004"
    await _seed_project(project, name="形状兼容验证")

    r = client.post(f"{REPORTS}/", headers=auth_headers, json={
        "project_id": project,
        "project_name": "形状兼容验证",
        "format": "json",
        "issues": [{"issue": "超概算", "severity": "high", "penalty": "责令整改", "custom": 7}],
    })
    assert r.status_code == 200, r.text[:300]
    data = r.json()["data"]
    assert {
        "id", "project_id", "title", "summary", "risk_level", "format", "byte_size",
        "issues_count", "high_severity_count", "medium_severity_count", "total_amount",
        "status", "version", "generated_by", "created_at", "updated_at",
    } <= set(data), "响应字段集是前端 report.ts 依赖的契约，本轮只收紧入口，不改出口"
    assert data["issues_count"] == 1

    content = client.get(f"{REPORTS}/{data['id']}", headers=auth_headers).json()["data"]["content"]
    assert "责令整改" in content and '"custom": 7' in content, "extra=allow：多写的键不得被契约静默丢掉"
    assert "文书依据与局限" in content, "json 格式同样必须带着依据走（G1）"


async def test_post_reports_rejects_a_non_numeric_amount_instead_of_a_500(
    client: TestClient, auth_headers
) -> None:
    """旧形状：amount 是 "1,000,000.00" 这种字符串时，渲染器里
    `f"{amount:,.2f}"` 直接 ValueError → 500；布尔则被静默当成 1.0 凭空造出一笔钱。
    契约之后两者都在入口被拒（422），不再污染文书，也不再打成服务端错误。
    """
    project = "a2a2a2a2-0000-0000-0000-000000000005"
    await _seed_project(project, name="金额形状验证")

    for bad in (
        {"issue": "虚列支出", "amount": "1,000,000.00"},
        {"issue": "虚列支出", "amount": True},
    ):
        r = client.post(f"{REPORTS}/", headers=auth_headers, json={
            "project_id": project, "project_name": "金额形状验证", "issues": [bad],
        })
        assert r.status_code == 422, f"{bad} 本该 422 而不是 500：{r.text[:200]}"

    ok = client.post(f"{REPORTS}/", headers=auth_headers, json={
        "project_id": project,
        "project_name": "金额形状验证",
        "issues": [{"issue": "虚列支出", "amount": "1000000.00"}],
    })
    assert ok.status_code == 200, ok.text[:300]

    # Infinity 走不了 HTTP 传输（httpx 自己就拒绝序列化非有限浮点），
    # 所以这一半只能在模型层验：allow_inf_nan=False 与 AIIssue 同一条规则，
    # 否则 JSONResponse(allow_nan=False) 会在序列化时把请求打成 500。
    from pydantic import ValidationError

    from app.api.report_v2 import ReportIssueItem

    for poison in (float("inf"), float("nan")):
        with pytest.raises(ValidationError):
            ReportIssueItem.model_validate({"issue": "虚列支出", "amount": poison})


# ══════════════════════════════════════════════════════════════════
# 批 2 G4（终审 §(B) 项 19）：一份词表，处处都用它
# 门禁早就按 `HIGH_SEVERITY_VALUES` 把 重大 当高危，而文书与技能那几处
# 还在各自 `== "high"` —— 于是"刚被门禁拦住的东西，一秒钟后在纸上被数成 0"。
# 下面每个计数点各一条用例，断的都是**交付物里的数字**。
# ══════════════════════════════════════════════════════════════════


async def test_deliverable_counts_a_zhongda_item_as_high(isolated_settings) -> None:
    """`generate_report` 的落库计数 + 抬头 + 排序打印，三处必须同一个数。"""
    from app.services.report_generation_service import ReportGenerationService

    pid = str(uuid.uuid4())
    await _seed_project(pid)
    async with get_container().database().transaction() as session:
        report = await ReportGenerationService().generate_report(
            session,
            project_id=pid,
            project_name="围标串标项目",
            issues=[
                {"issue": "不同投标人的保证金来自同一账户", "severity": "重大"},
                {"issue": "签证手续不完备", "severity": "重要"},
                {"issue": "台账登记不及时", "severity": "一般"},
            ],
        )
    assert report.high_severity_count == 1, "重大 必须落进 high_severity_count"
    assert report.medium_severity_count == 1
    assert "高风险 1" in report.content and "中风险 1" in report.content
    assert "[HIGH]" in report.content, "印出来的档位必须就是判定用的那个 token"
    assert "[重大]" not in report.content


async def test_status_fallback_returns_canonical_tokens_only(isolated_settings) -> None:
    """`_severity_from_status` 保留（证据没给 severity 时总得印个级别），
    但判断依据收进唯一词表，返回值永远是 canonical token。"""
    from app.services.report_generation_service import _severity_from_status

    assert _severity_from_status("重大") == "high"
    assert _severity_from_status("重要") == "medium"
    assert _severity_from_status("较大") == "medium"
    # 判断顺序是 high → medium（`_severity_from_status` 里那个 for 的顺序）：
    # 一个既含"高"又含"较大"的词必须按高危算，宁可标重了让人去复核，
    # 不可标轻了让文书低估风险 —— 这正是 N56/FIX2-7 那一批洞的方向。
    assert _severity_from_status("较高") == "high"
    for not_a_severity in ("", "draft", "pending", "confirmed", "priority", "critical"):
        assert _severity_from_status(not_a_severity) == "low", (
            f"{not_a_severity!r} 不是严重度，不许被造出级别来"
        )


async def test_status_fallback_in_the_documented_place(isolated_settings) -> None:
    """同一批证据：有 severity 以 severity 为准，没有才按 status 兜一次。"""
    from app.services.report_generation_service import ReportGenerationService

    pid = str(uuid.uuid4())
    await _seed_project(pid)
    async with get_container().database().transaction() as session:
        report = await ReportGenerationService().generate_from_project(
            session,
            project_id=pid,
            project_name="市政道路工程审计",
            evidences=[
                {"id": "g4-1", "issue": "截留专项资金", "severity": "严重", "status": "confirmed"},
                {"id": "g4-2", "issue": "档案移交不及时", "severity": "", "status": "较大"},
            ],
        )
    assert report.high_severity_count == 1
    assert report.medium_severity_count == 1
    assert report.risk_level == "high"


async def test_report_draft_skill_counts_a_zhongda_item_as_high(isolated_settings) -> None:
    """草拟的"审计报告"正文里那句"其中高风险 N 个"不能再靠英文字面量。"""
    from app.skills.audit_skills import ReportDraftSkill
    from app.skills.base import SkillContext

    result = await ReportDraftSkill().execute(SkillContext(
        query="生成审计报告",
        metadata={
            "doc_type": "audit_report",
            "project_name": "没有项目归属的一次草拟",
            "issues": [
                {"issue": "串通投标", "severity": "重大"},
                {"issue": "超概算", "severity": "high"},
            ],
        },
    ))
    assert result.success, result.error
    content = result.data["content"]
    assert "其中高风险 2 个" in content, f"中文档位没被数进去：{content[:200]}"
    assert "[high]" in content, "印出来的档位与判定用的是同一个 canonical token"


async def test_document_analysis_skill_risk_level_sees_chinese_severity(isolated_settings) -> None:
    """规则引擎之外，技能通道的 `_calculate_risk_level` 也是同一个词表。"""
    from app.skills.audit_skills import DocumentAnalysisSkill

    issues = [
        {"issue": "保证金同源", "severity": "重大"},
        {"issue": "签证不规范", "severity": "重要"},
    ]
    skill = DocumentAnalysisSkill()
    risk_level, high_count, medium_count = skill._calculate_risk_level(issues)
    assert (risk_level, high_count, medium_count) == ("high", 1, 1)
    rendered = skill._format_issues_response("摘要", issues)
    assert "🔴" in rendered, "中文高危条目必须显示成高危标记"


# ══════════════════════════════════════════════════════════════════
# 批 2 G5（终审 §(F) "T5" / KNOWN_GAPS N55 c-d）：三个正式文书产出技能
#
# `GovernmentInvestmentReportSkill` / `EconomyResponsibilityReportSkill` /
# `AuditNoticeAndReferralSkill` 过去整个文件里一次 `project_id` 都没有，却给出
# `download_docx` 的"审计报告/经济责任审计报告/审计决定书/移送处理书"。
# 裁定是 **fail-visible，不是 fail-closed**（这些技能挂在没人审计过的 UI 流程上，
# 一律 403 是拿一种缺陷换一次停机）：
#   * 有项目上下文 → 与其余五条产出方同一口径过 `assert_reportable`；
#   * 没有项目上下文（或没有数据库句柄）→ 不拦，但**正文里必须印出**
#     `未经项目归属与人工复核门禁校验`，并留一条 warning；
#   * 审计通知书属审计过程文书 → 按绑定约束永不拦，只带横幅。
# 断言都落在 `data["content"]` 上，因为那才是 download_docx 打出来的那份纸。
# ══════════════════════════════════════════════════════════════════

WRITING_BANNER = "未经项目归属与人工复核门禁校验"

# (技能类, metadata, 文书名) —— 四类对外文书走同一条门禁
_WRITING_GATE_CASES = [
    ("GovernmentInvestmentReportSkill", {}, "政府投资项目审计报告"),
    ("EconomyResponsibilityReportSkill", {}, "经济责任审计报告"),
    ("AuditNoticeAndReferralSkill", {"doc_type": "audit_decision"}, "审计决定书"),
    ("AuditNoticeAndReferralSkill", {"doc_type": "audit_transfer"}, "审计移送处理书"),
]


def _writing_skill(class_name: str):
    import app.skills.audit_writing_skills as writing

    return getattr(writing, class_name)()


def _writing_metadata(extra: dict | None = None) -> dict:
    """一份足以让这三个技能真的产出文书的调用方自报文本。"""
    base = {
        "project_name": "城中村改造项目审计",
        "audited_unit": "某建设单位",
        "issues": [{"issue": "未批先建", "severity": "重大", "amount": 5000}],
        "decision_content": "    一、关于未批先建问题，决定予以纠正。",
        "transfer_facts": "    审计发现，XXX 涉嫌存在以下违纪违法事实。",
    }
    base.update(extra or {})
    return base


@pytest.mark.parametrize("class_name,extra,doc_label", _WRITING_GATE_CASES)
async def test_writing_skill_is_gated_when_it_names_a_project(
    isolated_settings, class_name: str, extra: dict, doc_label: str
) -> None:
    """G5 分支一：带 project_id 的正式文书与 `report_v2` 同口径被拒，理由就是门禁那句。"""
    from app.skills.base import SkillContext

    project = str(uuid.uuid4())
    await _seed_project(project)
    await _seed_findings(project, count=1, severity="重大")

    result = await _writing_skill(class_name).execute(SkillContext(
        query=f"生成{doc_label}",
        project_id=project,
        container=get_container(),
        metadata=_writing_metadata(extra),
    ))
    assert not result.success, f"项目里有未复核高危结论时这份文书必须被拒：{result.data}"
    assert "未经复核" in (result.error or ""), (result.error, doc_label)
    assert "content" not in result.data, "被拒不得把文书正文交出去（否则拒绝只是提示音）"


@pytest.mark.parametrize("class_name,extra,doc_label", _WRITING_GATE_CASES)
async def test_writing_skill_prints_the_unchecked_banner_without_a_project(
    isolated_settings, class_name: str, extra: dict, doc_label: str
) -> None:
    """G5 分支二：没有项目归属时**不拦**，但纸上必须看得见"没校验过"。"""
    from app.skills.base import SkillContext

    result = await _writing_skill(class_name).execute(SkillContext(
        query=f"生成{doc_label}",
        container=get_container(),
        metadata=_writing_metadata(extra | {"project_name": "没有项目归属的一份文书"}),
    ))
    assert result.success, f"fail-visible 不是 fail-closed：{result.error}"
    content = result.data["content"]
    assert WRITING_BANNER in content, f"{doc_label} 的正文里没有横幅：{content[-300:]}"
    assert "调用方没有提供 project_id" in content, "横幅要说清为什么没校验，不许留一句没来由的免责声明"
    # 横幅不是第二种标记机制：它后面接的就是批 2 G1 那份依据块（同一个 compose_assurance）
    assert "文书依据与局限（系统自动生成）" in content, f"G5 必须复用 G1 的依据块，不能自己另拼一段：{content[-400:]}"
    assert "报告门禁**：没有运行" in content, content[-600:]


async def test_writing_skill_banner_is_recorded_as_a_warning(
    isolated_settings, caplog
) -> None:
    """拒绝门禁这件事要记账，不能只在纸上印一句就当作尽了责（N55 c/d）。"""
    import logging

    from app.skills.base import SkillContext

    with caplog.at_level(logging.WARNING, logger="audit.skills"):
        result = await _writing_skill("GovernmentInvestmentReportSkill").execute(SkillContext(
            query="生成政府投资项目审计报告",
            container=get_container(),
            metadata=_writing_metadata({"project_name": "没有项目归属的一份文书"}),
        ))
    assert result.success, result.error
    assert any(
        "没有项目句柄" in rec.getMessage() for rec in caplog.records
    ), [rec.getMessage() for rec in caplog.records][:5]


async def test_writing_skill_refuses_a_project_handle_that_does_not_exist(
    isolated_settings,
) -> None:
    """凭空写一个项目句柄不能是免门禁通行证（与 `report_v2` 的 FIX2-1 同一条）。"""
    from app.skills.base import SkillContext

    fake = str(uuid.uuid4())
    result = await _writing_skill("EconomyResponsibilityReportSkill").execute(SkillContext(
        query="生成经济责任审计报告",
        project_id=fake,
        container=get_container(),
        metadata=_writing_metadata(),
    ))
    assert not result.success, result.data
    assert "不存在" in (result.error or ""), result.error
    assert "content" not in result.data


async def test_writing_skill_passes_the_gate_and_says_so(isolated_settings) -> None:
    """过了门禁的那份纸印的是"已校验并通过"，不是横幅 —— 两种状态在纸上必须分得开。"""
    from app.skills.base import SkillContext

    project = str(uuid.uuid4())
    await _seed_project(project)
    ids = await _seed_findings(project, count=1, severity="重大")
    await _mark_reviewed(ids)

    result = await _writing_skill("GovernmentInvestmentReportSkill").execute(SkillContext(
        query="生成政府投资项目审计报告",
        project_id=project,
        container=get_container(),
        metadata=_writing_metadata(),
    ))
    assert result.success, result.error
    content = result.data["content"]
    assert WRITING_BANNER not in content, "过了门禁还挂横幅 = 把校验过的文书说成没校验过"
    assert "并通过" in content, content[-300:]
    # 与 report_v2 三条正式路径同一份依据块，且如实说这条判定只覆盖结论表
    assert "文书依据与局限（系统自动生成）" in content
    assert "只覆盖结论表" in content, content[-600:]


async def test_audit_notice_stays_unblocked_but_carries_the_banner(isolated_settings) -> None:
    """审计通知书在审计实施前就要送达，那时结论还不存在：拦它等于拦住审计本身。
    绑定约束"过程文书不得新增阻断"覆盖这一支 —— 它**永不**被门禁拒绝，只带横幅。"""
    from app.skills.base import SkillContext

    project = str(uuid.uuid4())
    await _seed_project(project)
    await _seed_findings(project, count=1, severity="重大")

    for ctx_kwargs in (
        {"project_id": project, "container": get_container()},   # 有项目 + 未复核高危
        {"container": get_container()},                          # 没项目
        {},                                                      # 连数据库句柄都没有
    ):
        result = await _writing_skill("AuditNoticeAndReferralSkill").execute(SkillContext(
            query="生成审计通知书",
            metadata=_writing_metadata({"doc_type": "audit_notice"}),
            **ctx_kwargs,
        ))
        assert result.success, f"审计通知书不得被门禁拦住：{result.error}"
        assert WRITING_BANNER in result.data["content"], result.data["content"][-300:]


async def test_writing_skill_without_a_db_handle_says_it_could_not_check(
    isolated_settings,
) -> None:
    """带项目句柄但拿不到数据库：没有连接就没有可判的事实，不许假装判过（N55 b 同一条）。"""
    from app.skills.base import SkillContext

    result = await _writing_skill("GovernmentInvestmentReportSkill").execute(SkillContext(
        query="生成政府投资项目审计报告",
        project_id=str(uuid.uuid4()),
        metadata=_writing_metadata(),
    ))
    assert result.success, result.error
    content = result.data["content"]
    assert WRITING_BANNER in content
    assert "没有数据库句柄" in content, content[-300:]
    # 查不了 ≠ 干净：依据块必须把"这张表没被读过"与"读到 0 条"分开印
    assert "根本没被读过" in content, content[-600:]


# ══════════════════════════════════════════════════════════════════
# 批 2b G6（终审 §(F) "T5" / KNOWN_GAPS N51 残余 (b)）：产出者 ≠ 批准者，写进代码
#
# 权限矩阵给不了这件事：`has_permission()` 对 admin/superadmin 无条件短路放行，
# 而 `(DATA, APPROVE)` 今天实际生效的就是这两个角色 —— 于是"自己产出的结论自己批"
# 一路绿灯。现在端点自己比对 `AuditFinding.created_by`，命中即 403。
# 保持原样的一支：别人批过的行不能被覆盖（409）。
# ══════════════════════════════════════════════════════════════════


async def test_review_endpoint_refuses_self_approval_even_for_admin(
    client: TestClient, auth_headers
) -> None:
    """管理员批准**自己**产出的结论：矩阵放行，本端点不放行（G6 的红灯核心）。"""
    project = str(uuid.uuid4())
    await _seed_project(project)
    admin_id = await _admin_principal_id(client)
    ids = await _seed_findings(project, count=1, severity="重大", user_id=admin_id)

    r = _review(client, auth_headers, ids[0])
    assert r.status_code == 403, f"自批必须被拒：{r.text[:300]}"
    assert r.json()["code"] == "forbidden", r.json()
    body = r.json()["message"]
    assert "自己产出的结论" in body, body
    assert admin_id in body, "拒绝要说清是哪一列拦下的，别让人去猜"
    assert "另一个" in body and "第二个账户" in body, f"消息要给出路：{body}"

    # 拒绝之后一个状态都没动，门禁照旧拦着这个项目
    row = client.get(
        FINDINGS, params={"project_id": project}, headers=auth_headers
    ).json()["data"]["items"][0]
    assert row["reviewed"] is False and row["reviewed_by"] is None, row
    blocked = client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers)
    assert blocked.status_code == 409, blocked.text[:300]


async def test_review_endpoint_accepts_a_different_principal(
    client: TestClient, auth_headers
) -> None:
    """同一行结论：产出者被拒，**另一个主体**照批 —— 分离要绕得过去才有意义。"""
    project = str(uuid.uuid4())
    await _seed_project(project)
    admin_id = await _admin_principal_id(client)
    ids = await _seed_findings(project, count=1, severity="重大", user_id=admin_id)

    self_approval = _review(client, auth_headers, ids[0])
    assert self_approval.status_code == 403, self_approval.text[:300]

    other = await _headers_for_role(client, "reviewer")
    ok = _review(client, other, ids[0])
    assert ok.status_code == 200, ok.text[:300]
    approved = ok.json()["data"]
    assert approved["reviewed"] is True
    assert approved["reviewed_by"] != admin_id, "批准人必须是另一个人，不是产出者的另一个别名"

    allowed = client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers)
    assert allowed.status_code == 200, allowed.text[:300]


async def test_review_endpoint_still_denies_an_auditor_who_created_the_row(
    client: TestClient, auth_headers
) -> None:
    """真实写入路径（`POST /bid-review/collusion/records`）给出的行也在同一条规则下。

    auditor 本来就没有 `(DATA, APPROVE)`，403 由矩阵给出；这条钉的是"加了 `created_by`
    比对之后矩阵那一支没有被绕过或改写"，两支 403 都是拒绝、都不留状态。
    """
    project = str(uuid.uuid4())
    await _seed_project(project)
    auditor = await _headers_for_role(client, "auditor")
    created = client.post(
        f"{BR}/collusion/records", json={"project_id": project, "severity": "high"}, headers=auditor
    )
    assert created.status_code == 200, created.text[:300]
    rows = client.get(
        FINDINGS, params={"project_id": project}, headers=auth_headers
    ).json()["data"]["items"]
    assert rows, rows

    r = client.post(
        f"{FINDINGS}/{rows[0]['id']}/review", json={"reviewed": True}, headers=auditor
    )
    assert r.status_code == 403, r.text[:300]
    after = client.get(
        FINDINGS, params={"project_id": project}, headers=auth_headers
    ).json()["data"]["items"][0]
    assert after["reviewed"] is False and after["reviewed_by"] is None, after


async def test_review_endpoint_allows_a_finding_with_no_creator(
    client: TestClient, auth_headers
) -> None:
    """`created_by` 为空的老行（迁移前/DBA 手写）仍可被有权角色补齐归因。

    没有产出者可比对 —— 把这种行永久锁死不是分离，而是一条没人能解释的 403。
    """
    from sqlalchemy import update

    project = str(uuid.uuid4())
    await _seed_project(project)
    ids = await _seed_findings(project, count=1, severity="重大")
    async with get_container().database().transaction() as session:
        await session.execute(
            update(AuditFinding).where(AuditFinding.id.in_(ids)).values(created_by=None)
        )

    r = _review(client, auth_headers, ids[0])
    assert r.status_code == 200, r.text[:300]
    assert r.json()["data"]["reviewed_by"], "补齐的归因要写下是谁批的"
