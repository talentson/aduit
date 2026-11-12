"""招投标审查**端点**的落库接线（Phase 2 Task 5B —— 端点这一半）。

5A 那份 `tests/test_bid_artifact_persistence.py` 钉的是服务层（表、upsert、分页谓词、
`payload_of` 的 setdefault）。本文件钉的是端点：五类过程产物各自必须**真的写进库、
真的从库里读**，模块级 dict 不再允许是任何一条路径的权威。

范围按 5B 的工作项推进：
  - 工作项 2：`compliance_result`（`/compliance/check`、`/compliance/analyze`、
    `/compliance/results`）+ `document`（`/documents/upload` 与**新增**的
    `GET /documents/{doc_id}`）
  - 工作项 3：`full_review` + 幽灵 `POST /records` + `/records` 聚合读
  - 工作项 4：`report` + 真分页 + 下载字节一致对照
  - 工作项 5：`batch_result` + 五个 dict 清零 + 真实重启证明

修复轮 1（Phase 2 Task 5 评审后的收口）在本文件里追加的判据：
  - F-2：`/reports`、`/records`、`/full-review/records` 三条登记端点**响应给的句柄必须就是库里那行**
    （`test_*_response_handle_is_the_server_one`，共用 `_post_with_self_reported_id`）
  - F-3：`/documents/upload` 的**两个短事务** —— 分析开跑时文档元数据已提交、其它写者写得进，
    分析失败时文档还能按 `GET /documents/{doc_id}` 取回
  - F-5：恒真断言、`cap=500` 触顶、裸 SQL 判据（见文件末尾一节）

收口轮工作项 4 把 F-2 那条裁定补到 **findings 侧**两条登记端点
（`POST /collusion/records`、`POST /compliance/records`，写的是 `audit_findings`），
本文件末尾那一节钉三条判据 + 一条旧形状的变异复现：
  - (a) `test_findings_side_registration_handle_is_the_server_one`
  - (b) `test_findings_side_handle_replacement_leaves_a_warning`
  - (c) `test_shared_self_reported_id_does_not_cross_two_projects`（跨项目撞号不互删）
  - 证据 `test_the_old_handle_shape_reopens_the_cross_project_read_and_delete`
    （把 `_apply_server_handle` 退回旧形状，上面三条必须逐条红）

R1（Phase 1 Task 3 的教训，逐字沿用）：`import app.infrastructure.bid_models` 必须早于
数据库首次初始化，否则非生产环境的 `create_all(checkfirst=True)` 建不出这张表。
所有用例走 `isolated_settings` / `client`（临时目录里的 sqlite 文件），绝不读写 data/。
"""
from __future__ import annotations

import json
import logging
from typing import Any
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

# 导入即注册进 Base.metadata（R1）。服务层也会 import 它，这里显式写一次是为了让
# "端点测试依赖这张表"这件事在文件顶上就看得见。
import app.infrastructure.bid_models  # noqa: F401
from app.core.container import get_container
from app.services.bid_artifact_service import (
    get_artifact,
    payload_of,
    save_artifact,
)

BR = "/api/v1/bid-review"
PROJ = "11111111-1111-1111-1111-111111111111"
OTHER_PROJ = "22222222-2222-2222-2222-222222222222"


# ─── 工具：绕开 HTTP 直接问库 ───


async def _fetch_row(kind: str, ref_id: str) -> Any:
    """端点写完之后直接查表：证明权威存储是行而不是 RAM。"""
    async with get_container().database().session() as session:
        return await get_artifact(session, kind=kind, ref_id=ref_id)


async def _raw_ref_ids(kind: str) -> list[str]:
    """裸 SQL 取某一类产物的全部句柄（不借服务层的谓词）。"""
    from sqlalchemy import text

    async with get_container().database().session() as session:
        return sorted(
            str(row[0])
            for row in (
                await session.execute(
                    text("select ref_id from bid_review_artifacts where kind = :kind"),
                    {"kind": kind},
                )
            ).all()
        )


async def _count_rows(kind: str) -> int:
    """裸 SQL 数某一类产物的行数。"""
    from sqlalchemy import text

    async with get_container().database().session() as session:
        return int(
            await session.scalar(
                text("select count(*) from bid_review_artifacts where kind = :kind"),
                {"kind": kind},
            )
        )


async def _seed(kind: str, refs: list[str], *, project_id: str | None = None, **payload: Any) -> None:
    """按服务层写入（写必须走 `transaction()`，`session()` 退出时会回滚）。"""
    async with get_container().database().transaction() as session:
        for ref in refs:
            body: dict[str, Any] = {
                "check_id": ref,
                "status": "completed",
                "compliant": True,
                "issues": [],
                "issues_count": 0,
                "risk_level": "合规",
                "project_id": project_id or "",
                "project_name": "播种项目",
                "created_at": "2026-10-20T00:00:00Z",
            }
            body.update(payload)
            body["id"] = ref
            await save_artifact(
                session,
                kind=kind,
                ref_id=ref,
                title=f"播种 {kind} {ref}",
                payload=body,
                project_id=project_id,
            )


# ─── 修复轮 F-2 的共用姿势：body 自报句柄，判据一律认服务端给的那个 ───


async def _post_with_self_reported_id(
    client: TestClient,
    headers: dict[str, str],
    path: str,
    client_id: str,
) -> str:
    """POST 一个 body 自带 `id` 的请求，返回**响应里给的句柄**并当场断它就是服务端那个。

    三条端点共用这一份姿势，是为了让"响应给的句柄必须 GET 得到"这条裁定在
    `/reports`、`/records`、`/full-review/records` 上都同样成立，而不是一条治好了另两条留着。
    """
    r = client.post(
        f"{BR}{path}",
        json={"id": client_id, "title": "句柄对照", "content": "正文", "project_name": "句柄对照工程"},
        headers=headers,
    )
    assert r.status_code == 200, f"{path}: {r.status_code} {r.text[:300]}"
    created = r.json()["data"]
    handle = str(created["id"])
    assert handle != client_id, (
        f"{path} 的响应把客户端自报的 {client_id!r} 原样还回来了 —— 那个值在库里没有对应行"
    )
    assert handle.startswith(("rpt-", "rec-", "fr-")), f"{path} 的句柄形状变了: {handle}"
    return handle


# ═══════════════════════ 工作项 2：compliance_result ═══════════════════════


async def test_compliance_check_result_is_written_to_the_database(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """`POST /compliance/check` 交出去的句柄必须在库里有一行，否则就是"响应给了个假句柄"。

    这正是幽灵记录那一族的形状：`_compliance_results[check_id] = …` 时代句柄只在
    本进程有效，重启后 `/compliance/results` 直接返回空列表。
    """
    r = client.post(
        f"{BR}/compliance/check",
        json={
            "project_id": PROJ,
            "project_name": "市政道路工程",
            "notice_period_days": 10,
            "committee_count": 3,
        },
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text[:300]
    data = r.json()["data"]
    check_id = data["check_id"]
    assert data["issues_count"] == 2, "样本应当命中公告期不足与评委人数不足两条规则"

    row = await _fetch_row("compliance_result", check_id)
    assert row is not None, "合规检查结果只回了响应、没有落库"
    assert row.project_id == PROJ
    assert row.created_by is not None, "写入没有归属，事后无法追溯到发起人"
    stored = payload_of(row)
    assert stored["check_id"] == check_id
    assert stored["issues"] == data["issues"], "落库的 issues 与响应给的不一致"
    assert stored["risk_level"] == data["risk_level"]


async def test_compliance_analyze_alias_also_persists(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """`/compliance/analyze` 是 `/compliance/check` 的别名，也必须落库。

    这条用例专门为"别名路径漏传 session"而存在：别名端点的响应形状与主路径逐字相同，
    少了透传的 session 时**没人能从响应看出来**这一类产物少了一行。
    """
    r = client.post(
        f"{BR}/compliance/analyze",
        json={"project_name": "别名路径工程", "notice_period_days": 5},
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text[:300]
    check_id = r.json()["data"]["check_id"]
    row = await _fetch_row("compliance_result", check_id)
    assert row is not None, "/compliance/analyze 没有落库（别名路径的 session 漏了？）"


async def test_compliance_results_reads_from_the_database_with_real_total(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """真分页：播 25 条 → `page_size=20` 两页 20/5、第三页空、`total` 恒 25。

    `total` 必须是全量条数而不是本页长度（Phase 1 终审 T4-8），越界页回空列表而不是回绕。
    """
    refs = [f"cc-202610200000{i:02d}" for i in range(1, 26)]
    await _seed("compliance_result", refs, project_id=PROJ)

    seen: list[set[str]] = []
    for page in (1, 2, 3):
        r = client.get(
            f"{BR}/compliance/results",
            params={"page": page, "page_size": 20},
            headers=auth_headers,
        )
        assert r.status_code == 200, r.text[:300]
        data = r.json()["data"]
        assert set(data) >= {"items", "total", "page", "page_size"}
        assert data["total"] == 25, f"total 被写成了页长或过滤后的条数: {data['total']}"
        assert data["page"] == page and data["page_size"] == 20
        seen.append({i["check_id"] for i in data["items"]})

    assert [len(s) for s in seen] == [20, 5, 0], f"分页切片不对: {[len(s) for s in seen]}"
    assert len(seen[0] | seen[1]) == 25, "两页句柄不相交，说明 offset/排序有问题"
    assert seen[2] == set(), "越界页必须回空列表"


async def test_compliance_results_project_filter_hits_the_column(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """`project_id` 过滤走的是表上的列，与 `total` 共用同一份谓词。"""
    await _seed("compliance_result", ["cc-202610200000a1"], project_id=PROJ)
    await _seed("compliance_result", ["cc-202610200000b1"], project_id=OTHER_PROJ)

    r = client.get(
        f"{BR}/compliance/results", params={"project_id": PROJ}, headers=auth_headers
    )
    data = r.json()["data"]
    assert data["total"] == 1, f"过滤条件下的 total 不能是全表的数: {data}"
    assert data["items"][0]["check_id"] == "cc-202610200000a1"
    assert data["items"][0]["project_id"] == PROJ


def test_compliance_result_items_keep_their_historical_keys(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """响应契约：`items` 里每个条目仍带着历史的全部键位，没有改名、没有少键。

    这是**新增键**的唯一一处（`payload_of()` 在该类 payload 自己没有 `id` 之外的
    历史键位不动；本类的历史响应里本来就没有 `id`，落库后列表条目会多出一个
    `id` = 句柄本身）。把它钉在用例里，是为了让"多一个键"这件事必须被显式改动，
    而不是哪天悄悄漂移到"少一个键"。
    """
    r = client.post(
        f"{BR}/compliance/check",
        json={"project_name": "键位对照工程"},
        headers=auth_headers,
    )
    check_id = r.json()["data"]["check_id"]
    listed = client.get(f"{BR}/compliance/results", headers=auth_headers).json()["data"]["items"]
    item = next((i for i in listed if i["check_id"] == check_id), None)
    assert item is not None, "写入后列表里找不到这条结果"
    historical = {
        "check_id",
        "status",
        "compliant",
        "issues",
        "issues_count",
        "risk_level",
        "project_id",
        "project_name",
        "created_at",
    }
    assert historical <= set(item), f"历史键位少了: {historical - set(item)}"
    assert item["id"] == check_id, "补出来的 id 必须就是客户端手里那个句柄"


# ═══════════════════════════ 工作项 2：document ═══════════════════════════


@pytest.fixture
def reset_bid_parser(monkeypatch: pytest.MonkeyPatch) -> None:
    """进程级解析器/分析器绑的是"第一次构造时的 upload_dir"，跨用例必须重建。

    与 `tests/test_parse_offload.py` 同一手法（那里也这么做），否则本用例会往别的
    临时目录（可能已删）写文件。
    """
    from app.services import bid_doc_parser

    monkeypatch.setattr(bid_doc_parser, "_parser_instance", None, raising=False)
    monkeypatch.setattr(bid_doc_parser, "_analyzer_instance", None, raising=False)


async def test_document_upload_persists_metadata_and_the_new_endpoint_reads_it(
    client: TestClient, auth_headers: dict[str, str], reset_bid_parser: None
) -> None:
    """`_bid_documents` 历史上**只写不读**；落库之后必须能按 doc_id 取回元数据。

    新增的 `GET /api/v1/bid-review/documents/{doc_id}` 是这五类产物里唯一一条
    "过去根本不存在"的读取路径。
    """
    r = client.post(
        f"{BR}/documents/upload",
        data={"project_name": "文档落库工程"},
        files=[
            (
                "files",
                ("甲公司A_商务标.txt", "投标人：甲公司A，报价 120 万元".encode(), "text/plain"),
            )
        ],
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text[:400]
    docs = r.json()["data"]["documents"]
    assert len(docs) == 1, f"上传应当解析成功一份: {r.json()['data'].get('errors')}"
    doc_id = docs[0]["doc_id"]

    row = await _fetch_row("document", doc_id)
    assert row is not None, "文档元数据没有落库（写点在 dict 时代就没有读路径，别再丢一次）"
    assert row.project_name == "文档落库工程"

    g = client.get(f"{BR}/documents/{doc_id}", headers=auth_headers)
    assert g.status_code == 200, g.text[:300]
    got = g.json()["data"]
    assert got["doc_id"] == doc_id
    assert got["filename"] == "甲公司A_商务标.txt"
    assert got["bidder_name"] == "甲公司A", "文件名里的投标人名称应当被识别并存进元数据"
    assert "text_length" in got and "parse_success" in got


async def test_document_endpoint_returns_404_instead_of_a_fallback_dict(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """新端点不复制"查不到就回 status=unknown 兜底 dict"的坏形状。

    那条形状是 N43/N55 里"分不清数据没了与从来没有过"的源头；既然是新长的读取路径，
    就直接按批量结果那条端点的口径回 404。
    """
    r = client.get(f"{BR}/documents/no-such-doc", headers=auth_headers)
    assert r.status_code == 404, f"{r.status_code} {r.text[:200]}"
    assert "unknown" not in r.text[:400]


async def test_document_endpoint_requires_the_document_read_permission(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """鉴权只走矩阵：新端点挂 `(Resource.DOCUMENT, Action.READ)`，未登录 401/403。"""
    r = client.get(f"{BR}/documents/whatever")
    assert r.status_code in (401, 403), f"匿名请求没有被拦: {r.status_code} {r.text[:200]}"


async def test_five_kinds_are_all_closed_set_writes(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """闭集守卫还在：端点写进去的 kind 必须仍在 `ARTIFACT_KINDS` 里。

    拼错的 kind 会造出一行**所有读取点都永远过滤不到**的产物，比当场失败糟得多
    （服务层的裁定，这里复核端点侧没有绕开它）。
    """
    from app.infrastructure.bid_models import ARTIFACT_KINDS

    r = client.post(
        f"{BR}/compliance/check", json={"project_name": "闭集复核"}, headers=auth_headers
    )
    check_id = r.json()["data"]["check_id"]
    row = await _fetch_row("compliance_result", check_id)
    assert row is not None
    assert row.kind in ARTIFACT_KINDS
    assert {"report", "full_review", "compliance_result", "batch_result", "document"} == set(
        ARTIFACT_KINDS
    )


# ═══════════════════ 工作项 3：full_review + 幽灵 POST /records ═══════════════════


async def _seed_full_review(refs: list[str], *, project_id: str | None = None) -> None:
    """按历史形状播 full_review 记录（写必须走 `transaction()`）。"""
    async with get_container().database().transaction() as session:
        for ref in refs:
            await save_artifact(
                session,
                kind="full_review",
                ref_id=ref,
                title=f"全流程审查 {ref}",
                payload={
                    "id": ref,
                    "status": "pending",
                    "created_at": "2026-10-20T00:00:00Z",
                    "project_name": "播种项目",
                },
                project_id=project_id,
            )


async def _headers_for_role(client: TestClient, role: str) -> dict[str, str]:
    """按角色铸一个可用的 token（沿用 `tests/test_report_approval_gate.py:99` 的姿势）。

    直接建 `User` 行而不是走 `/auth/register`：那条有 5/minute 限流，套件里多跑几次就
    随机 429；而 `get_current_user` 是查库的（P1-2），库里没有这个用户只会拿到 401。
    """
    import uuid as _uuid

    from app.api.deps import get_settings
    from app.core.security import create_access_token, hash_password
    from app.infrastructure.models import User

    settings = get_settings()
    uid = str(_uuid.uuid4())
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


async def test_full_review_record_lands_in_the_database(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """`POST /full-review/records` → 表里有一行，`GET` 与列表都从表里读。"""
    r = client.post(
        f"{BR}/full-review/records",
        json={"project_id": PROJ, "project_name": "全流程落库工程", "title": "市政道路全流程审查"},
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text[:300]
    record_id = r.json()["data"]["id"]
    assert record_id.startswith("fr-"), f"句柄形状变了: {record_id}"

    row = await _fetch_row("full_review", record_id)
    assert row is not None, "全流程记录没有落库"
    assert row.title == "市政道路全流程审查", "title 用了历史的取标题规则（title→name→issue→兜底）"
    assert row.status == "pending", "行上的 status 要跟着 payload 走，不能恒写 completed"

    g = client.get(f"{BR}/full-review/records/{record_id}", headers=auth_headers)
    assert g.status_code == 200
    got = g.json()["data"]
    assert got["id"] == record_id and got["project_name"] == "全流程落库工程"

    listed = client.get(f"{BR}/full-review/records", headers=auth_headers).json()["data"]
    assert record_id in {i["id"] for i in listed["items"]}
    assert listed["total"] == len(listed["items"])  # 只有一条时二者相等，不构成假判据
    assert listed["total"] >= 1


async def test_post_records_handle_is_getable_not_a_ghost(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """**幽灵记录回归钉子**（Task 5B 裁定：写入 `full_review` 并保留句柄，不改 410）。

    改前：`POST /records` 铸一个 `rec-<时间戳>` 返回给用户，`app/` 里没有任何一处写它 ——
    调用方拿着句柄去 GET 只会得到 `{"status": "unknown"}`，等于每次调用都造一个查不回来的键。
    """
    r = client.post(
        f"{BR}/records",
        json={"project_id": PROJ, "project_name": "幽灵记录工程", "title": "这条必须能查到"},
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text[:300]
    record_id = r.json()["data"]["id"]
    assert record_id.startswith("rec-"), "句柄前缀是对外形状的一部分，裁定保留"

    row = await _fetch_row("full_review", record_id)
    assert row is not None, f"POST /records 返回的句柄 {record_id} 在库里没有对应行（仍是幽灵）"

    for path in (f"{BR}/records/{record_id}", f"{BR}/full-review/records/{record_id}"):
        g = client.get(path, headers=auth_headers)
        assert g.status_code == 200, f"{path} → {g.status_code} {g.text[:200]}"
        got = g.json()["data"]
        assert got["id"] == record_id, f"{path} 回来的不是那个句柄"
        assert got["status"] != "unknown", f"{path} 仍把刚登记的记录说成不存在（幽灵没治好）"
        assert got["project_name"] == "幽灵记录工程"


async def test_records_aggregate_reads_full_review_from_the_database(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """聚合视图 `GET /records`：结论来自 `audit_findings`，全流程记录来自产物表，两处都不读 RAM。"""
    await _seed_full_review(["fr-20261020000001", "fr-20261020000002"])
    c = client.post(
        f"{BR}/compliance/records",
        json={"issue": "应招未招", "severity": "high", "project_id": PROJ},
        headers=auth_headers,
    )
    assert c.status_code == 200, c.text[:300]
    cpr_id = c.json()["data"]["id"]

    r = client.get(f"{BR}/records", params={"page_size": 100}, headers=auth_headers)
    data = r.json()["data"]
    ids = {i.get("id") for i in data["items"]}
    assert {"fr-20261020000001", "fr-20261020000002"} <= ids, "库里播的全流程记录没进聚合视图"
    assert cpr_id in ids, "串标/合规结论那侧的读路径回归了"
    # 修掉恒真式（评审 F-5#2）：`total == len(items) or total >= len(items)` 后半句把前半句
    # 包住了，任何值都过。这里给得出实际的数：2 条 full_review + 1 条 compliance = 3。
    assert data["total"] == 3, f"聚合视图的 total 不是三类来源的条数之和: {data['total']}"
    assert len(data["items"]) == 3, f"page_size=100 时不该有条目被切掉: {len(data['items'])}"


async def test_records_aggregate_shows_every_seeded_full_review(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """25 条播种 → 聚合视图 25 条都在（这是"没漏条目"的判据，不是上限判据）。

    原名 `test_records_aggregate_is_bounded_and_honest` 的名字与 docstring 讲的是"501 条时
    视图只含 500 条"，但这条用例播 25 条断 25 条 —— 名字与判据不符（评审 F-5#3）。
    触顶那一半另有一条用例（`test_records_aggregate_caps_at_500_and_says_so`）。
    """
    refs = [f"fr-2026102000{i:04d}" for i in range(1, 26)]
    await _seed_full_review(refs)
    r = client.get(f"{BR}/records", params={"page": 1, "page_size": 100}, headers=auth_headers)
    items = r.json()["data"]["items"]
    got = [i for i in items if str(i.get("id", "")).startswith("fr-2026102000")]
    assert len(got) == 25, f"25 条播种应当全部出现在视图里: {len(got)}"


async def test_records_aggregate_caps_at_500_and_says_so(
    client: TestClient, auth_headers: dict[str, str], caplog: pytest.LogCaptureFixture
) -> None:
    """**`_AGGREGATE_CAP=500` 那条分支今天第一次被测**（评审 F-5#3）：播 501 条 →
    视图只含 500 条，且 `app/api/bid_review.py` 的 `_load_full_review_payloads` 那条
    `logger.warning` 必须出现 —— "只看到最近 500 条"不许被读成"一共就这些"。

    取数走端点已有的路径（`_load_full_review_payloads` 内部按页调 `list_artifacts`，
    页长被服务层的 `MAX_PAGE_SIZE=200` 夹住，所以 501 条要三页才取满 500）。
    为了让用例好写而去改生产上限是不做的（评审点名的另一条）。
    """
    import logging

    refs = [f"fr-20261020{i:06d}" for i in range(1, 502)]
    await _seed_full_review(refs)

    with caplog.at_level(logging.WARNING, logger="audit.api.bid_review"):
        r = client.get(f"{BR}/records", params={"page": 1, "page_size": 100}, headers=auth_headers)
    assert r.status_code == 200, r.text[:200]
    data = r.json()["data"]
    fr_items = [i for i in data["items"] if str(i.get("id", "")).startswith("fr-20261020")]
    assert len(fr_items) == 100, f"本页就是 page_size 条: {len(fr_items)}"
    assert data["total"] == 501, (
        f"`total` 必须是库里真实的条数 501，而不是被上限夹过之后交出去的 500 —— "
        f"把截断读成完整正是这条用例要防的（实测 total={data['total']}）"
    )
    assert data["truncated"] is True, f"触顶没有在响应里说出口: {data.get('truncated')}"
    assert "只取了最近 500 条" in caplog.text, (
        f"触顶没有留痕: {caplog.text[-400:]}"
    )


async def test_delete_full_review_record_hard_removes_the_row(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """删除 = `delete_artifact` 的**硬删行**（0/1），响应形状与旧 dict 时代逐字一致。"""
    r = client.post(f"{BR}/full-review/records", json={"title": "要被删掉的那条"}, headers=auth_headers)
    record_id = r.json()["data"]["id"]

    d = client.delete(f"{BR}/full-review/records/{record_id}", headers=auth_headers)
    assert d.status_code == 200, d.text[:200]
    assert d.json()["data"] == {"id": record_id, "deleted": True}, "删除响应形状变了"
    assert await _fetch_row("full_review", record_id) is None, "行还在库里：删除只是标记或根本没删"

    again = client.delete(f"{BR}/full-review/records/{record_id}", headers=auth_headers)
    assert again.status_code == 200 and again.json()["data"]["deleted"] is True, (
        "旧 dict 的 pop(…, None) 是幂等的，第二次删不该变成 404"
    )


async def test_delete_record_clears_the_artifact_row_too(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """`DELETE /records/{id}` 同时清结论行与同句柄的产物行（过去只 pop 一个 dict）。"""
    await _seed_full_review(["rec-20261020000777"])
    d = client.delete(f"{BR}/records/rec-20261020000777", headers=auth_headers)
    assert d.status_code == 200, d.text[:200]
    assert await _fetch_row("full_review", "rec-20261020000777") is None


async def test_delete_permission_was_not_loosened(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """鉴权照旧：`/records/{id}` 仍要 `(DATA, DELETE)`（矩阵只给 admin/superadmin）。

    落库这条改动**不许**放宽删除权限（附注"最容易被写坏的四件事"之二），所以用 auditor
    的 token 实测一次 403；同时 `/full-review/records/{id}` 今天就是"只要登录"，
    本步也没有顺手改动它（收紧属另一件事，要单独登记行为变化）。
    """
    await _seed_full_review(["rec-20261020000888"])
    auditor = await _headers_for_role(client, "auditor")
    blocked = client.delete(f"{BR}/records/rec-20261020000888", headers=auditor)
    assert blocked.status_code == 403, f"删除权限被放宽了: {blocked.status_code} {blocked.text[:200]}"
    assert await _fetch_row("full_review", "rec-20261020000888") is not None, "403 之后行不该被删"

    ok = client.delete(f"{BR}/records/rec-20261020000888", headers=auth_headers)
    assert ok.status_code == 200, ok.text[:200]
    assert await _fetch_row("full_review", "rec-20261020000888") is None


# ═══════════ 工作项 4：report 接线 + 真分页 + 下载字节一致（交付物） ═══════════


def _legacy_download_reference(report_id: str, report: dict) -> tuple[bytes, str]:
    """改造**前**的 `download_report` 正文逻辑，逐字抄自 `git show ae3e02f:app/api/bid_review.py`。

    那份实现今天长这样（原文见 task-5b-report.md 的工作项 4 一节）::

        report = _reports.get(report_id, {…})
        title = report.get("title", f"审查报告-{report_id}")
        content = report.get("content") or report.get("summary") or ""
        if isinstance(content, (dict, list)):
            content = json.dumps(content, ensure_ascii=False, indent=2)
        elif not isinstance(content, str):
            content = str(content)
        filename = f"{title}.txt"
        encoded_filename = quote(filename)
        return Response(content=content, media_type="text/plain; charset=utf-8",
                        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"})

    这里只把返回值换成 `(正文字节, Content-Disposition)`，其余一字不动 ——
    它就是"改造前"那一边，用来跟现在的 HTTP 响应做逐字节对照。
    """
    title = report.get("title", f"审查报告-{report_id}")
    content = report.get("content") or report.get("summary") or ""
    if isinstance(content, (dict, list)):
        content = json.dumps(content, ensure_ascii=False, indent=2)
    elif not isinstance(content, str):
        content = str(content)
    encoded_filename = quote(f"{title}.txt")
    return content.encode("utf-8"), f"attachment; filename*=UTF-8''{encoded_filename}"


# 至少两条报告形状（这里给六条，成本几乎为零）：中文正文、dict 正文、只有 summary、
# list 正文、非字符串正文、标题里有需要百分号编码的字符与空格。
DOWNLOAD_SHAPES: list[dict[str, Any]] = [
    {"title": "市政道路工程审查报告", "content": "一、围标串标\nIP 相同的投标人：A、B\n金额：1,234,567.89 元\n"},
    {"title": "结构化正文", "content": {"findings": [{"type": "same_ip", "bidders": ["A公司", "B公司"]}], "note": "中文"}},
    {"title": "只有摘要的报告", "summary": "本项目共发现 3 条疑点，未见定性证据。"},
    {"title": "列表正文", "content": [{"a": 1}, {"b": "貳"}]},
    {"title": "非字符串正文", "content": 12345},
    {"title": "异常 名称/空格 &符号.txt", "content": "标题里的字符要按 RFC 5987 编码"},
]


async def test_download_bytes_match_the_pre_migration_renderer(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """**下载字节一致**（附注四件事之一）：同一个 payload → 同一串字节 + 同一个文件名头。

    判据不是"能下载"，而是与改造前的实现逐字节相等：改造前存进 dict 的就是 POST 的响应体，
    所以这里拿 POST 响应当"改造前的 payload"，与本用例里那份 `_legacy_download_reference`
    对照（那份是按 `ae3e02f` 的实现抄写的）。
    """
    for shape in DOWNLOAD_SHAPES:
        body = {**shape, "status": "completed"}
        r = client.post(f"{BR}/reports", json=body, headers=auth_headers)
        assert r.status_code == 200, f"{shape['title']}: {r.status_code} {r.text[:200]}"
        created = r.json()["data"]
        report_id = created["id"]

        expected_bytes, expected_cd = _legacy_download_reference(report_id, created)
        d = client.get(f"{BR}/reports/{report_id}/download", headers=auth_headers)
        assert d.status_code == 200, d.text[:200]
        assert d.content == expected_bytes, (
            f"下载正文与改造前不一致（形状={shape['title']}）：\n"
            f"  实际 {d.content[:120]!r}\n  参照 {expected_bytes[:120]!r}"
        )
        assert d.headers["content-disposition"] == expected_cd, (
            f"Content-Disposition 变了（形状={shape['title']}）：{d.headers['content-disposition']!r}"
            f" != {expected_cd!r}"
        )
        assert d.headers["content-type"].startswith("text/plain")


async def test_report_list_slices_for_real(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """真分页（改前收了 `page/page_size` 却返回未切片的全量）：25 条 → 20/5/空，total 恒 25。"""
    refs = [f"rpt-202610200000{i:02d}" for i in range(1, 26)]
    async with get_container().database().transaction() as session:
        for ref in refs:
            await save_artifact(
                session,
                kind="report",
                ref_id=ref,
                title=f"播种报告 {ref}",
                payload={"id": ref, "status": "completed", "content": f"正文 {ref}", "summary": ""},
            )

    pages: list[set[str]] = []
    for page in (1, 2, 3):
        r = client.get(
            f"{BR}/reports", params={"page": page, "page_size": 20}, headers=auth_headers
        )
        assert r.status_code == 200, r.text[:200]
        data = r.json()["data"]
        assert set(data) == {"items", "total", "page", "page_size"}, (
            f"列表响应的外层契约多了/少了键: {sorted(set(data))}"
        )
        assert data["total"] == 25, f"total 不是全量条数: {data['total']}"
        assert data["page"] == page and data["page_size"] == 20
        pages.append({i["id"] for i in data["items"]})

    assert [len(p) for p in pages] == [20, 5, 0], f"未切片 / 回绕 / 页长不对: {[len(p) for p in pages]}"
    assert len(pages[0] | pages[1]) == 25, "两页句柄不相交"


async def test_report_creation_refused_by_the_gate_writes_no_row(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """门禁拒了就必须**一行都没写**：列不出来、也下载不到（与改前的 dict 语义同源）。

    `create_report` 的依赖这次从 `get_db` 换成 `get_db_transaction`（写要能提交），
    所以"409 之后事务回滚"这件事必须实测，不能只靠读代码认定。
    """
    import uuid as _uuid

    from app.infrastructure.models import Project

    pid = str(_uuid.uuid4())
    async with get_container().database().transaction() as session:
        session.add(
            Project(
                id=pid,
                name="门禁拦截的工程",
                created_by=str(_uuid.uuid4()),
            )
        )
    blocked = client.post(
        f"{BR}/collusion/records",
        json={
            "project_id": pid,
            "issue": "未复核的高危串标结论",
            "severity": "high",
            "title": "这条应当拦住报告",
        },
        headers=auth_headers,
    )
    assert blocked.status_code == 200, blocked.text[:300]

    before = client.get(f"{BR}/reports", headers=auth_headers).json()["data"]["total"]
    r = client.post(
        f"{BR}/reports",
        json={"project_id": pid, "title": "被门禁拒掉的报告", "content": "不该出现的正文"},
        headers=auth_headers,
    )
    assert r.status_code == 409, f"门禁没拦住: {r.status_code} {r.text[:200]}"
    after = client.get(f"{BR}/reports", headers=auth_headers).json()["data"]["total"]
    assert after == before, "被拒的报告仍然进了列表（写发生在门禁之前，或回滚没生效）"

    listed = client.get(
        f"{BR}/reports", params={"page_size": 100}, headers=auth_headers
    ).json()["data"]["items"]
    assert all("不该出现的正文" not in (i.get("content") or "") for i in listed)


async def test_report_with_unknown_project_is_not_found_and_writes_no_row(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """句柄指向不存在的项目 → 404「项目不存在」，且**一行都不写**。

    为什么补这一条：`create_report` 的项目存在性检查是"只有声明了 project_id 才查"的一支，
    拒绝发生在写之前；改前 `tests/` 里被钉住的只有门禁那一支（409），这一支零命中
    （`项目不存在` 在 `tests/` 的命中全是 MockTransport 自造的响应，见重构批 2 接续卡
    §5 第二条判据）。它还钉住"报的是调用方给的原串"：报归一化后的值会让调用方
    认不出是自己的输入错了。
    """
    handle = "3f3f3f3f-0000-0000-0000-000000000000"
    before = client.get(f"{BR}/reports", headers=auth_headers).json()["data"]["total"]

    r = client.post(
        f"{BR}/reports",
        json={"project_id": handle, "title": "指向不存在项目的报告", "content": "不该落库"},
        headers=auth_headers,
    )

    assert r.status_code == 404, f"没查到项目却放行了: {r.status_code} {r.text[:300]}"
    body = r.json()
    assert body["code"] == "not_found", body
    assert body["message"] == "项目不存在", f"文案变了: {body['message']!r}"
    assert body["data"]["id"] == handle, f"报的不是调用方给的原串: {body['data']}"
    after = client.get(f"{BR}/reports", headers=auth_headers).json()["data"]["total"]
    assert after == before, "被拒的报告仍然进了列表（写发生在存在性检查之前，或回滚没生效）"


async def test_report_downloaded_after_the_container_is_rebuilt(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """同一份报告在**容器重建**之后下载回来的字节与第一次一致（产物在盘上，不在 RAM）。

    `reset_container()` 是 `client` fixture 层面能做到的"重启等价物"（丢容器与引擎，
    再用同一个 `DATABASE_URL` 新建一套，临时 sqlite 文件不动）。真正"进程死了"的证明
    是另一条 `@pytest.mark.slow` 用例（起子进程写、另起子进程读），见工作项 5。
    """
    from app.core.container import reset_container
    from app.main import create_app

    r = client.post(
        f"{BR}/reports",
        json={"title": "重建前后必须一致", "content": "正文：IP 相同的投标人 3 组\n"},
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text[:200]
    report_id = r.json()["data"]["id"]
    before = client.get(f"{BR}/reports/{report_id}/download", headers=auth_headers)
    assert before.status_code == 200
    assert before.content == "正文：IP 相同的投标人 3 组\n".encode()

    reset_container()

    with TestClient(create_app()) as second:
        again = second.get(f"{BR}/reports/{report_id}/download", headers=auth_headers)
        assert again.status_code == 200, again.text[:200]
        assert again.content == before.content, "重建容器后下载到的不是同一份正文"
        listed = second.get(f"{BR}/reports", headers=auth_headers).json()["data"]
        assert report_id in {i["id"] for i in listed["items"]}, "重建容器后列表里找不到这份报告"
        assert listed["total"] >= 1


async def test_report_delete_hard_removes_the_row_and_keeps_the_fallback_shape(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """删除报告 = 硬删行；删完 GET/下载回到迁移前那份兜底体（形状不变，但正文真的没了）。"""
    r = client.post(
        f"{BR}/reports", json={"title": "会被删掉", "content": "这段不该留下"}, headers=auth_headers
    )
    report_id = r.json()["data"]["id"]

    d = client.delete(f"{BR}/reports/{report_id}", headers=auth_headers)
    assert d.status_code == 200, d.text[:200]
    assert d.json()["data"] == {"id": report_id, "deleted": True}
    assert await _fetch_row("report", report_id) is None, "报告行还在库里"

    after = client.get(f"{BR}/reports/{report_id}", headers=auth_headers)
    assert after.status_code == 200
    assert after.json()["data"] == {
        "id": report_id,
        "status": "unknown",
        "content": "",
        "summary": "",
    }, "GET 兜底体与迁移前不一致"
    dl = client.get(f"{BR}/reports/{report_id}/download", headers=auth_headers)
    assert dl.status_code == 200
    assert dl.content == b"", "删掉的报告还能下载出正文"
    assert dl.headers["content-disposition"].endswith(
        f"{quote(f'审查报告-{report_id}.txt')}"
    ), "下载文件名头与迁移前的兜底形状不一致"


async def test_report_response_handle_is_the_server_one(client: TestClient, auth_headers: dict[str, str]) -> None:
    """**句柄以服务端为准**（修复轮 F-2 裁定）：body 自带 `id` 时响应/库里都得是服务端那一个。

    改前这条端点返回 `{..., **body}`，body 里的 `id` 会**覆盖**掉服务端铸出的句柄，
    而行存在服务端 `ref_id` 下 —— 调用方拿着响应里的 id 去 GET 落到 `status="unknown"`
    兜底体、DELETE 删 0 行、列表里也搜不到（幽灵句柄，只是这次是客户端自己送进来的）。
    旧用例 `assert data["id"] == "rpt-业务方给的编号"` 是**假断言**：那句在查不到的兜底体上
    同样成立（兜底体直接回 `id=请求里的 id`），而且一次库都没查。现在三条判据都要能证伪。
    """
    handle = await _post_with_self_reported_id(client, auth_headers, "/reports", "rpt-业务方给的编号")

    row = await _fetch_row("report", handle)
    assert row is not None, f"响应给的句柄 {handle} 在库里没有对应行"
    assert row.ref_id == handle, "库里的 ref_id 不是响应里给的那个句柄"
    assert payload_of(row)["id"] == handle, "payload 里的 id 还被客户端自报的值占着"

    got = client.get(f"{BR}/reports/{handle}", headers=auth_headers)
    assert got.status_code == 200
    data = got.json()["data"]
    assert data["id"] == handle, "GET 回来的 id 不是响应里给的那个句柄"
    assert data["status"] != "unknown", "拿响应给的句柄去 GET 仍落到 unknown 兜底体"

    listed = client.get(f"{BR}/reports", params={"page_size": 100}, headers=auth_headers).json()["data"]["items"]
    assert handle in {i.get("id") for i in listed}, "列表里搜不到自己刚登记的报告"


async def test_record_response_handle_is_the_server_one(client: TestClient, auth_headers: dict[str, str]) -> None:
    """`POST /records` 同一条裁定：body 自报 `id` 不许顶掉服务端句柄（两条 GET 路径都要认）。"""
    handle = await _post_with_self_reported_id(client, auth_headers, "/records", "rec-业务方给的编号")

    row = await _fetch_row("full_review", handle)
    assert row is not None, f"响应给的句柄 {handle} 在库里没有对应行"
    assert row.ref_id == handle

    for path in (f"{BR}/records/{handle}", f"{BR}/full-review/records/{handle}"):
        g = client.get(path, headers=auth_headers)
        assert g.status_code == 200, f"{path} → {g.status_code}"
        assert g.json()["data"]["id"] == handle, f"{path} 回来的 id 不是响应给的那个"
        assert g.json()["data"]["status"] != "unknown", f"{path} 仍把刚登记的记录说成不存在"


async def test_full_review_record_response_handle_is_the_server_one(
    client: TestClient, auth_headers: dict[str, str], caplog: pytest.LogCaptureFixture
) -> None:
    """`POST /full-review/records` 同一条裁定，外加**留痕**：替换过客户端自报句柄必须打 warning。

    这是对外可见的行为变化（调用方原来拿到自己写进去的 id，现在拿到能查回来的那一个），
    所以不许静默替换 —— 见 `docs/KNOWN_GAPS.md` 9-B 的"第三处契约变化"。
    """
    with caplog.at_level(logging.WARNING, logger="audit.api.bid_review"):
        handle = await _post_with_self_reported_id(
            client, auth_headers, "/full-review/records", "fr-业务方给的编号"
        )

    row = await _fetch_row("full_review", handle)
    assert row is not None and row.ref_id == handle
    g = client.get(f"{BR}/full-review/records/{handle}", headers=auth_headers)
    assert g.json()["data"]["id"] == handle
    assert g.json()["data"]["status"] != "unknown"
    assert "客户端自报句柄已被服务端句柄替换" in caplog.text, (
        f"替换没有留痕: {caplog.text[-400:]}"
    )


# ═════════ 收口轮工作项 4：`audit_findings` 侧那两条登记端点也只有一个权威 ═════════
#
# Task 5 的 F-2 裁定当时只覆盖了**产物侧**三条（`/reports`、`/records`、`/full-review/records`）。
# `POST /collusion/records` 与 `POST /compliance/records` 写的是 `audit_findings`，形状却是
# `{"id": 服务端句柄, …, **body}` —— 自报 `id` 顶掉服务端句柄，而那个值会进 `detail_json`，
# 被 `finding_service.find_findings_by_ref()` 的第二步查找（LIKE 预筛 + `_row_carries_ref`）
# 当成合法键，`delete_findings_by_ref()` 用的就是同一个判据。后果比产物侧那一族更硬：
# **两个项目用同一个自报编号时，一次 GET 能读到别的项目的行、一次 DELETE 能把两边的行一起删掉。**
# 下面四条用例钉的就是这个：三条正向判据 + 一条"把句柄那一步退回收口前的形状"的变异证据。


async def _raw_bid_review_findings() -> list[tuple[str, str, dict[str, Any]]]:
    """**裸 SQL** 读 `audit_findings`，返回 `(project_id, kind, 解析后的 detail)`。

    刻意不借 `find_findings_by_ref()`：那条两步查找正是被审的对象，拿它当判据就是循环论证
    （与评审 F-5#5 在产物侧同一个道理，姿势沿用 `test_raw_sql_count_sees_what_the_endpoints_wrote`）。
    """
    from sqlalchemy import text

    async with get_container().database().session() as session:
        rows = (
            await session.execute(
                text("select project_id, kind, detail_json from audit_findings where module = :module"),
                {"module": "bid_review"},
            )
        ).all()
    return [(str(r[0]), str(r[1]), json.loads(str(r[2]))) for r in rows]


def _rows_of_kind(
    findings: list[tuple[str, str, dict[str, Any]]], kind: str
) -> list[tuple[str, str, dict[str, Any]]]:
    return [row for row in findings if row[1] == kind]


@pytest.mark.parametrize(
    ("path", "kind", "prefix"),
    [
        ("/collusion/records", "collusion", "cr-"),
        ("/compliance/records", "compliance", "cpr-"),
    ],
)
async def test_findings_side_registration_handle_is_the_server_one(
    client: TestClient, auth_headers: dict[str, str], path: str, kind: str, prefix: str
) -> None:
    """(a) 响应给的 `data.id` **就是**库里 `detail_json` 里那个服务端句柄，而且 GET 得回来。

    三条判据都要能证伪旧形状：响应里的值、裸 SQL 读回的行内值、GET 路径。
    串标侧历史上没有单条 GET（`app/api/bid_review.py:515/530/579` 只有 list 与 delete），
    所以那条只走聚合路径 `/records/{id}`；合规侧两条都走。
    自报编号在收口后必须**哪儿都查不到** —— 它在库里没有对应行，那正是"第二权威"消失的形状。
    """
    self_id = f"{prefix}业务方自报的编号"
    r = client.post(
        f"{BR}{path}",
        json={"id": self_id, "project_id": PROJ, "title": "句柄对照", "severity": "medium"},
        headers=auth_headers,
    )
    assert r.status_code == 200, f"{path}: {r.status_code} {r.text[:300]}"
    handle = str(r.json()["data"]["id"])
    assert handle != self_id, f"{path} 把客户端自报的 {self_id!r} 原样还回来了"
    assert handle.startswith(prefix), f"{path} 的句柄形状变了: {handle}"

    rows = _rows_of_kind(await _raw_bid_review_findings(), kind)
    assert len(rows) == 1, f"{path} 之后库里应当只有一行 {kind}，实际 {len(rows)}"
    stored_project, stored_kind, stored_detail = rows[0]
    assert stored_project == PROJ, "归档键被自报编号占了（N42 那一列的含义又混了一层）"
    assert stored_kind == kind
    assert stored_detail["id"] == handle, (
        f"detail_json 里的 id 还是 {stored_detail['id']!r} —— 第二步查找会把它当合法键"
    )

    g = client.get(f"{BR}/records/{handle}", headers=auth_headers)
    assert g.status_code == 200, g.text[:200]
    assert g.json()["data"]["id"] == handle, "聚合 GET 回来的 id 不是响应给的那个"
    assert g.json()["data"]["status"] != "unknown", "拿响应给的句柄去 GET 仍落到 unknown 兜底体"
    if kind == "compliance":
        single = client.get(f"{BR}{path}/{handle}", headers=auth_headers)
        assert single.json()["data"]["status"] != "unknown", "单条 GET 认不出自己刚登记的行"

    ghost = client.get(f"{BR}/records/{quote(self_id)}", headers=auth_headers)
    assert ghost.json()["data"]["status"] == "unknown", "自报编号竟然查得回东西 —— 两份权威还在"


@pytest.mark.parametrize(
    ("path", "prefix"),
    [
        ("/collusion/records", "cr-"),
        ("/compliance/records", "cpr-"),
    ],
)
async def test_findings_side_handle_replacement_leaves_a_warning(
    client: TestClient,
    auth_headers: dict[str, str],
    path: str,
    prefix: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """(b) 替换是**对外可见的行为变化**，必须留痕；没发生替换时不许打这条 warning。

    与产物侧 `test_full_review_record_response_handle_is_the_server_one` 同一个判据，
    口径见 `docs/KNOWN_GAPS.md` 9-B。后半句（不自报 id 就不该有 warning）是给这条 warning
    设的下界：否则"每次都警告"也能把 (b) 跑绿，而运维再也分不清哪一次真被顶掉了。
    """
    with caplog.at_level(logging.WARNING, logger="audit.api.bid_review"):
        r = client.post(
            f"{BR}{path}",
            json={"id": f"{prefix}自报编号", "project_id": PROJ, "title": "留痕对照"},
            headers=auth_headers,
        )
    assert r.status_code == 200, r.text[:300]
    assert "客户端自报句柄已被服务端句柄替换" in caplog.text, f"替换没有留痕: {caplog.text[-400:]}"
    assert path in caplog.text, "warning 没点名是哪条端点，两条路混在一起没法查"

    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="audit.api.bid_review"):
        quiet = client.post(
            f"{BR}{path}", json={"project_id": PROJ, "title": "没有自报编号"}, headers=auth_headers
        )
    assert quiet.status_code == 200, quiet.text[:300]
    assert "客户端自报句柄已被服务端句柄替换" not in caplog.text, (
        "没有替换发生也打了 warning —— 那条 warning 就不再是证据了"
    )


async def test_shared_self_reported_id_does_not_cross_two_projects(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """(c) **跨项目隔离**：两个项目用同一个自报编号，读与删都不许命中对方的行。

    这是本工作项真正的伤害面，也是判据最强的一条：收口前 `GET /records/{自报编号}` 会经
    `find_findings_by_ref()` 的第二步把**两个项目的行**都认成这个编号的（`detail_json` 里那个
    `id` 就是键），响应给其中最新的一条；`DELETE` 走 `_row_carries_ref()` 同一个判据，
    于是一次调用把两边一起硬删（N43 说的无痕删除，这里还跨了项目）。
    "旧形状确实会这样"**不是这条用例的推理**，由
    `test_the_old_handle_shape_reopens_the_cross_project_read_and_delete` 在同一套 fixture 上实测。

    两个项目各用**一条不同的端点**（而不是同一条端点用两次），是为了让两个服务端句柄必然不同：
    `cr-`/`cpr-` 都是**秒级**时间戳（`app/api/bid_review.py:552/824`），同一秒内两次 POST 会铸出
    同一个值 —— 那是 N70(a) 尾记的另一族，混进这条用例会让判据说不清自己在测什么。
    """
    ref = "shared-self-reported-0001"
    a = client.post(
        f"{BR}/collusion/records",
        json={"id": ref, "project_id": PROJ, "title": "甲项目的串标结论"},
        headers=auth_headers,
    )
    b = client.post(
        f"{BR}/compliance/records",
        json={"id": ref, "project_id": OTHER_PROJ, "title": "乙项目的合规结论"},
        headers=auth_headers,
    )
    assert a.status_code == 200 and b.status_code == 200, f"{a.status_code} / {b.status_code}"
    handle_a = str(a.json()["data"]["id"])
    handle_b = str(b.json()["data"]["id"])

    # —— 伤害面本体：那个自报编号既不该读得到，也不该删得动 ——
    for label, path in (
        ("聚合读", f"{BR}/records/{quote(ref)}"),
        ("合规读", f"{BR}/compliance/records/{quote(ref)}"),
    ):
        g = client.get(path, headers=auth_headers)
        assert g.status_code == 200, f"{label}: {g.status_code}"
        assert g.json()["data"]["status"] == "unknown", (
            f"{label} 用自报编号读到了别人的行: {g.json()['data']}"
        )

    for label, path in (
        ("聚合删", f"{BR}/records/{quote(ref)}"),
        ("串标删", f"{BR}/collusion/records/{quote(ref)}"),
        ("合规删", f"{BR}/compliance/records/{quote(ref)}"),
    ):
        d = client.delete(path, headers=auth_headers)
        assert d.status_code == 200, f"{label}: {d.status_code} {d.text[:200]}"
        after = await _raw_bid_review_findings()
        assert sorted(r[0] for r in after) == sorted([PROJ, OTHER_PROJ]), (
            f"{label} 按自报编号删掉了跨项目的行，剩下: {[(r[0], r[1]) for r in after]}"
        )

    # —— 句柄形状：响应给的是服务端那两个，库里那两行也各自写着它 ——
    assert handle_a.startswith("cr-") and handle_b.startswith("cpr-")
    assert ref not in (handle_a, handle_b), "自报编号又成了响应给的句柄"
    findings = await _raw_bid_review_findings()
    assert sorted(r[0] for r in findings) == sorted([PROJ, OTHER_PROJ]), (
        f"两行没有各自归到本项目名下: {[r[0] for r in findings]}"
    )
    assert all(r[2]["id"] != ref for r in findings), "detail_json 里还留着自报编号（第二步查找的键）"
    assert {r[2]["id"] for r in findings} == {handle_a, handle_b}, "库里写的 id 不是响应给的那两个"

    # 三次跨项目删除一行都没伤到；按**各自的服务端句柄**删才只带走自己那一行。
    assert client.delete(f"{BR}/collusion/records/{handle_a}", headers=auth_headers).status_code == 200
    survivors = await _raw_bid_review_findings()
    assert [r[0] for r in survivors] == [OTHER_PROJ], (
        f"按自己的句柄删除应当只带走自己那一行，剩下: {[(r[0], r[1]) for r in survivors]}"
    )
    assert client.get(f"{BR}/records/{handle_b}", headers=auth_headers).json()["data"]["status"] != "unknown"


def _old_server_handle_shape(
    record: dict, *, handle: str, body: dict, endpoint: str, user: dict | None
) -> dict:
    """收口前那两个端点的**逐字等价形状**：`{"id": record_id, "status": …, **body}`。

    收口后的写法是先构造 `{…, **body}`（body 自带的 `id` 此时已经在 dict 里），再交给
    `_apply_server_handle()` 把 `record["id"]` 钉回服务端句柄。所以"把那一步绕开"的等价物
    就是"把 `id` 放在展开之前"：body 有 `id` 时它顶掉句柄、没有时保留句柄 ——
    两种情形都与收口前的表达式逐键一致（对照 git diff 的删除行）。
    """
    return {"id": handle, **record}


async def test_the_old_handle_shape_reopens_the_cross_project_read_and_delete(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """变异证据（brief 要的"改前必须红"，且**不动工作树**）：把句柄那一步退回旧形状，
    上一条用例的判据必须逐条翻面。

    为什么这算证据而不是绕路：同一套 `isolated_settings` / `client` fixture、同一对端点、
    同一个自报编号，**唯一变量就是那一步 `_apply_server_handle`**。它绿 = "旧形状下跨项目能读到、
    能一次删掉两边"是当前代码里真实存在的能力（不是对着 docstring 想象出来的后果），
    所以上一条用例那三条断言不是恒真断言。`monkeypatch` 由 fixture 自动撤销，
    不留下任何跨用例状态。
    """
    import app.api.bid_review as br

    monkeypatch.setattr(br, "_apply_server_handle", _old_server_handle_shape)

    ref = "shared-self-reported-0001"
    a = client.post(
        f"{BR}/collusion/records",
        json={"id": ref, "project_id": PROJ, "title": "甲项目的串标结论"},
        headers=auth_headers,
    )
    b = client.post(
        f"{BR}/compliance/records",
        json={"id": ref, "project_id": OTHER_PROJ, "title": "乙项目的合规结论"},
        headers=auth_headers,
    )
    assert a.json()["data"]["id"] == ref, "旧形状下响应不再还自报编号？这条复现就失效了"
    assert b.json()["data"]["id"] == ref

    findings = await _raw_bid_review_findings()
    assert len(findings) == 2 and all(r[2]["id"] == ref for r in findings), (
        f"旧形状下 detail_json 里的 id 应当就是自报编号: {[r[2].get('id') for r in findings]}"
    )

    # 1) 跨项目**读**：甲拿自己那个编号去查，读到的是最新那一行 —— 挂在乙的项目名下。
    g = client.get(f"{BR}/records/{quote(ref)}", headers=auth_headers)
    assert g.json()["data"]["status"] != "unknown", "旧形状下这条 GET 竟然也是 unknown（复现失败）"
    assert g.json()["data"]["project_id"] == OTHER_PROJ, (
        f"跨项目读没有复现: 读到的是 {g.json()['data'].get('project_id')}"
    )

    # 2) 跨项目**删**：一次 DELETE 把两个项目的行一起硬删掉。
    d = client.delete(f"{BR}/records/{quote(ref)}", headers=auth_headers)
    assert d.status_code == 200
    assert await _raw_bid_review_findings() == [], (
        "旧形状下这次删除竟然留下了行 —— 说明判据盯错了东西"
    )




# ═══════════════════ 工作项 5：batch_result 接线 + dict 清零守卫 ═══════════════════


async def test_batch_result_is_persisted_and_both_readers_read_the_table(
    client: TestClient, auth_headers: dict[str, str], reset_bid_parser: None
) -> None:
    """批量分析结果（那份深度嵌套的 `_batch_to_dict` 输出）必须落库，两条读路径都从表里读。"""
    r = client.post(
        f"{BR}/documents/upload",
        data={"project_name": "批量落库工程"},
        files=[
            ("files", ("甲公司A_报价.txt", "投标人：甲公司A".encode(), "text/plain")),
            ("files", ("乙公司B_报价.txt", "投标人：乙公司B".encode(), "text/plain")),
        ],
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text[:400]
    data = r.json()["data"]
    batch_id = data["batch_id"]
    assert data["parsed_count"] == 2, data.get("errors")

    row = await _fetch_row("batch_result", batch_id)
    assert row is not None, "批量分析结果没有落库（重启后这个 batch_id 就再也取不回来了）"
    stored = payload_of(row)
    assert stored["risk_summary"] == data["risk_summary"], "嵌套的 risk_summary 被改写了形状"
    assert [d["doc_id"] for d in stored["documents"]] == [
        d["doc_id"] for d in data["documents"]
    ], "payload 里的 documents 与响应给的不是同一批"

    g = client.get(f"{BR}/documents/batch/{batch_id}", headers=auth_headers)
    assert g.status_code == 200, g.text[:200]
    got = g.json()["data"]
    assert got["batch_id"] == batch_id
    assert got["project_name"] == "批量落库工程"
    assert len(got["documents"]) == 2
    # 契约加法（与 compliance_result 同一类）：payload_of 补出 id = 句柄，历史键位一个没少
    assert got["id"] == batch_id
    assert {
        "analyzed_at",
        "image_matches",
        "metadata_matches",
        "text_similarity_groups",
        "price_findings",
        "risk_summary",
    } <= set(got)

    m = client.get(f"{BR}/documents/batch/{batch_id}/image-matches", headers=auth_headers)
    assert m.status_code == 200, m.text[:200]
    md = m.json()["data"]
    assert set(md) == {"batch_id", "matches", "total"}
    assert md["total"] == len(md["matches"])


# ─── 修复轮 F-3：上传路径的两个短事务（写锁不跨过批量分析）───


def _temp_db_path(isolated_settings: Any) -> str:
    url = isolated_settings.database_url
    assert url.startswith("sqlite+aiosqlite:///"), f"这条用例的前提是临时 sqlite 文件: {url}"
    return url.replace("sqlite+aiosqlite:///", "")


async def test_upload_commits_document_metadata_before_the_batch_analysis(
    client: TestClient,
    auth_headers: dict[str, str],
    reset_bid_parser: None,
    monkeypatch: pytest.MonkeyPatch,
    isolated_settings: Any,
) -> None:
    """**两个短事务的形状**（评审 Important #3）：分析开跑时，文档元数据已经提交、
    且另一条连接此刻**写得进**。

    判据不是"最后能查到"（那连 upsert 都测不出事务边界），而是在 `analyze_batch` 那一刻
    从**另一条 sqlite 连接**当场读/写：
      * `count(*) … kind='document'` 必须已经是 1 —— 改前它是 0，因为逐文件 `save_artifact`
        只 `flush()`，提交发生在整个请求结束（`app/api/deps.py` 的 `get_db_transaction`），
        所以整个解析/比对时长内这条请求**占着 WAL 写锁**；
      * 同一时刻 `BEGIN IMMEDIATE` + INSERT 必须成功 —— 改前它会 `database is locked`
        （配置是 `busy_timeout=30000`/`timeout=30`，超过就是 500）。
    探针那一行用完即删，不给库里留垃圾产物。
    """
    import sqlite3

    from app.api import bid_review as bid_api

    db_path = _temp_db_path(isolated_settings)
    seen: dict[str, Any] = {}
    real = bid_api._analyze_bid_batch_sync

    def probe(analyzer: Any, project_name: str, documents: list) -> dict:
        # isolation_level=None：完全手工控制事务，不让驱动偷偷插 BEGIN 影响判据
        conn = sqlite3.connect(db_path, timeout=2, isolation_level=None)
        try:
            seen["document_rows"] = conn.execute(
                "select count(*) from bid_review_artifacts where kind='document'"
            ).fetchone()[0]
            try:
                conn.execute("begin immediate")
                conn.execute(
                    "insert into bid_review_artifacts"
                    " (id, kind, ref_id, title, project_name, status, payload_json, created_at)"
                    " values ('f3-lock-probe','report','f3-lock-probe','探针','探针','completed','{}',"
                    " '2026-10-20 00:00:00')"
                )
                conn.execute("commit")
                seen["concurrent_write"] = "ok"
            except sqlite3.Error as e:
                seen["concurrent_write"] = f"{type(e).__name__}: {e}"
                try:
                    conn.execute("rollback")
                except sqlite3.Error as e2:
                    seen["probe_rollback"] = f"{type(e2).__name__}: {e2}"
            return real(analyzer, project_name, documents)
        finally:
            # 探针那一行用完即删；删不掉本身就是"写锁还在这条请求手里"的证据
            try:
                conn.execute("begin immediate")
                conn.execute("delete from bid_review_artifacts where id='f3-lock-probe'")
                conn.execute("commit")
            except sqlite3.Error as e3:
                seen["probe_cleanup"] = f"{type(e3).__name__}: {e3}"
            finally:
                conn.close()

    monkeypatch.setattr(bid_api, "_analyze_bid_batch_sync", probe)

    r = client.post(
        f"{BR}/documents/upload",
        data={"project_name": "两个短事务工程"},
        files=[("files", ("甲公司A_报价.txt", "投标人：甲公司A".encode(), "text/plain"))],
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text[:400]
    assert seen, "探针没有被调用，这条用例就没有任何判据"
    assert seen["document_rows"] == 1, (
        f"批量分析开跑时文档元数据还没提交（读到 {seen['document_rows']} 行）："
        "写事务仍然跨在最慢的一段上"
    )
    assert seen["concurrent_write"] == "ok", (
        f"分析期间本进程的其它写者被挡在外面: {seen['concurrent_write']}"
    )
    assert "probe_cleanup" not in seen, (
        f"探针的收尾写也被挡住了（写锁仍在请求手里）: {seen.get('probe_cleanup')}"
    )
    data = r.json()["data"]
    assert data["parsed_count"] == 1, data.get("errors")
    row = await _fetch_row("batch_result", data["batch_id"])
    assert row is not None, "第二个短事务没把批量结果写进去"


async def test_document_metadata_survives_a_failed_batch_analysis(
    client: TestClient,
    auth_headers: dict[str, str],
    reset_bid_parser: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """分析失败时**状态码照旧是 5xx**，而文档元数据已经在库里（F-3 的保证）。

    两笔判据都要在，缺一条就是半件事：
    1. **失败必须按状态码说出口**。本仓**运行时唯一**的消费者
       `frontend/src/modules/bid-review/pages/Collusion.tsx` 的失败链整条是按状态码建的
       （`if (!resp.ok) throw`），并且全模块**没有一处读 `errors`**（`errors` 只在
       `DocAnalysisResult` 里声明过）；它还无条件解引用
       `analysisResult.risk_summary.risk_level`。上一轮把这里改成 200 + 一堆 `null`，
       它就弹"分析完成"然后空指针崩渲染 —— 所以修复轮的裁定是**保留两个短事务、异常照常抛出**。
       （`frontend/src/api/bid-review.ts:112-132` 是同一条 URL 的第二个封装，今天零调用点，
       它的失败链也按状态码建。）
    2. **元数据不跟着回滚**。两个年代要说清：dict 时代（Task 5B 之前）这条端点根本不写库，
       元数据只住在本进程的 RAM 里，重启即无；5B 接线之后到修复轮 1 之前是"逐文件
       `save_artifact` 只 `flush()`、提交发生在请求结束"，于是 `analyze_batch` 一抛就整批回滚不留。
       现在第一个短事务在分析之前就提交了，抛出也带不走它 —— 按精确句柄
       `GET /documents/{doc_id}` 仍然读得到。注意失败的 5xx 响应里**没有**句柄，而 `document`
       一侧没有列表端点，所以这笔保证今天只对运维/裸 SQL 可见（收窄后的口径记在 9-B）。
    """
    from app.api import bid_review as bid_api

    def boom(analyzer: Any, project_name: str, documents: list) -> dict:
        raise RuntimeError("探针：批量分析故意失败")

    monkeypatch.setattr(bid_api, "_analyze_bid_batch_sync", boom)

    r = client.post(
        f"{BR}/documents/upload",
        data={"project_name": "分析失败的工程"},
        files=[
            ("files", ("甲公司A_报价.txt", "投标人：甲公司A".encode(), "text/plain")),
            ("files", ("乙公司B_报价.txt", "投标人：乙公司B".encode(), "text/plain")),
        ],
        headers=auth_headers,
    )
    assert r.status_code >= 500, (
        f"分析失败必须按状态码说出口（前端只认 !resp.ok），实际 {r.status_code}: {r.text[:300]}"
    )

    # 文档是解析成功、登记的，抛出之前那一个短事务已经提交 —— 直接从库里读回来。
    doc_ids = await _raw_ref_ids("document")
    assert len(doc_ids) == 2, f"分析失败把已提交的文档元数据一起带走了: {doc_ids}"
    for doc_id in doc_ids:
        g = client.get(f"{BR}/documents/{doc_id}", headers=auth_headers)
        assert g.status_code == 200, f"分析失败后文档元数据取不回来: {g.status_code} {g.text[:200]}"
        assert g.json()["data"]["doc_id"] == doc_id

    listed = client.get(f"{BR}/documents/batch/no-such-batch", headers=auth_headers)
    assert listed.status_code == 404, "失败的批次不该有行"
    assert await _count_rows("batch_result") == 0, "分析失败却写出了一行 batch_result"


async def test_batch_readers_return_404_for_an_unknown_handle(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """两条批量读路径的 404 形状不变（改前就是 `HTTPException(404, "批次不存在: …")`）。"""
    for path in (
        f"{BR}/documents/batch/no-such-batch",
        f"{BR}/documents/batch/no-such-batch/image-matches",
    ):
        r = client.get(path, headers=auth_headers)
        assert r.status_code == 404, f"{path} → {r.status_code} {r.text[:200]}"
        assert "no-such-batch" in r.text


# ─── 修复轮 F-5#5：把服务层的循环断开 —— 裸 SQL 直接数表 ───


async def test_raw_sql_count_sees_what_the_endpoints_wrote(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """端点测试的 DB 判据以前**全部**经过服务层 `get_artifact`（`_fetch_row`），
    对服务层自己的谓词是循环的（评审 F-5#5）。这里用**裸 SQL** 数行，谁都不借。

    判据形状：三条端点各写一行（compliance_result / full_review / report）之后，
    `SELECT count(*) FROM bid_review_artifacts` 必须正好看到 3 行，
    且 `kind`/`ref_id`/`status` 这些**谓词层**的值直接从表里读出来。
    """
    from sqlalchemy import text

    cc = client.post(f"{BR}/compliance/check", json={"project_name": "裸SQL对照"}, headers=auth_headers)
    assert cc.status_code == 200, cc.text[:200]
    cc_id = cc.json()["data"]["check_id"]
    fr = client.post(f"{BR}/records", json={"project_name": "裸SQL对照"}, headers=auth_headers)
    assert fr.status_code == 200, fr.text[:200]
    fr_id = fr.json()["data"]["id"]
    rp = client.post(
        f"{BR}/reports", json={"title": "裸SQL对照报告", "content": "正文"}, headers=auth_headers
    )
    assert rp.status_code == 200, rp.text[:200]
    rp_id = rp.json()["data"]["id"]

    async with get_container().database().session() as session:
        total = int(await session.scalar(text("select count(*) from bid_review_artifacts")))
        per_kind = {
            str(row[0]): int(row[1])
            for row in (
                await session.execute(
                    text("select kind, count(*) from bid_review_artifacts group by kind")
                )
            ).all()
        }
        handles = {
            str(row[0])
            for row in (
                await session.execute(
                    text(
                        "select ref_id, kind from bid_review_artifacts"
                        " where kind in ('compliance_result','full_review','report')"
                    )
                )
            ).all()
        }
        stored_status = {
            str(row[0]): str(row[1])
            for row in (
                await session.execute(
                    text("select ref_id, status from bid_review_artifacts")
                )
            ).all()
        }

    assert total == 3, f"裸 SQL 数出来的行数不是 3: {total} / {per_kind}"
    assert per_kind == {"compliance_result": 1, "full_review": 1, "report": 1}, per_kind
    assert {cc_id, fr_id, rp_id} == handles, "表里的 ref_id 与三条响应给的句柄不是同一批"
    # status 走词表（F-4b）之后，这三条端点写进去的值也必须是词表内的，而且确实是表里那一列
    assert stored_status[fr_id] == "pending", f"登记的记录在表里的 status 不是 pending: {stored_status[fr_id]}"
    assert stored_status[rp_id] == "completed"
    assert stored_status[cc_id] == "completed"


def test_no_module_level_dict_is_left_as_storage() -> None:
    """**dict 清零守卫**：五个模块级 dict 必须从属性、声明、注释三个层面都消失。

    这是 Phase 1 那条 `test_bid_review_in_memory_stores_are_gone` 的续篇（那三个结论类
    dict 早一轮已经消失）。三种判据都要有，少一种就会留下"看着没了其实还在"的余地：
      1. 模块上不再有那些属性；
      2. 源码里不再有 `xxx: dict[str, dict] = {}` 这种声明形状；
      3. 源码文本里连**字面出现**都没有（注释与 docstring 也算 —— 指向不存在对象的
         注释是下一条缺陷的种子）。这里用 `\\b` 词边界，因为 `list_reports`、
         `upload_bid_documents` 这类**路由函数名**含同名子串，改它们会动 OpenAPI 的
         operationId，不属本任务范围（附注给的字面版 grep 的同一问题，详见报告）。
    """
    import inspect
    import re

    import app.api.bid_review as br

    dead_names = (
        "_compliance_results",
        "_full_review_records",
        "_reports",
        "_batch_results",
        "_bid_documents",
    )

    still_there = [n for n in dead_names if hasattr(br, n)]
    assert not still_there, f"模块上还有这些 dict 属性: {still_there}"

    src = inspect.getsource(br)
    decls = re.findall(r"^[a-z_]+: dict\[str, dict\] = \{\}", src, re.M)
    assert not decls, f"还有模块级 dict 声明: {decls}"

    for name in dead_names:
        hits = [
            i + 1
            for i, line in enumerate(src.splitlines())
            if re.search(rf"\b{re.escape(name)}\b", line)
        ]
        assert not hits, f"{name} 仍在源码里出现（含注释/docstring），行号: {hits}"


# ═══════════════ 工作项 5：真实重启证明（brief Step 6 要的那条 slow 用例） ═══════════════

_WRITE_SCRIPT = """
import asyncio, json, os, sys

from app.core.container import get_container
from app.services.bid_artifact_service import save_artifact


async def main():
    ref = "rpt-real-restart-probe"
    payload = {
        "id": ref,
        "status": "completed",
        # 真实端点写进去的报告 payload 一定带 created_at（`create_report` 就是
        # `{"id":…, "status":…, "created_at":…, **body}`）。这里带上它，
        # `payload_of()` 才不会因为 setdefault 补出一个新键而让"逐字段相等"这条断言失去意义。
        "created_at": "2026-10-20T01:00:00Z",
        "title": "真重启存活",
        "content": "正文：IP 相同的投标人 3 组\\n金额 1,234,567.89 元",
        "summary": "摘要",
    }
    async with get_container().database().transaction() as session:
        await save_artifact(
            session, kind="report", ref_id=ref, title=payload["title"], payload=payload
        )
    await get_container().database().close()
    json.dump({"pid": os.getpid(), "ref": ref, "payload": payload}, sys.stdout, ensure_ascii=False)


asyncio.run(main())
"""

_READ_SCRIPT = """
import asyncio, json, os, sys

from app.core.container import get_container
from app.services.bid_artifact_service import get_artifact, payload_of


async def main():
    async with get_container().database().session() as session:
        row = await get_artifact(session, kind="report", ref_id="rpt-real-restart-probe")
        body = payload_of(row) if row is not None else None
    await get_container().database().close()
    json.dump({"pid": os.getpid(), "payload": body}, sys.stdout, ensure_ascii=False)


asyncio.run(main())
"""


@pytest.mark.slow
async def test_report_survives_a_real_process_restart(isolated_settings) -> None:
    """**进程真的死了**还能读回来：一个子进程写、另一个子进程读同一个 sqlite 文件。

    与 5A 那条 `reset_container()` 的同进程重建用例互补 —— 后者钉的是"容器与引擎丢了"，
    这条钉的是"解释器连同它的全部模块状态都没了"，也就是那份报告 dict 当年消失的整类原因。
    两个子进程各自 `import app`、各自建引擎，唯一共享的东西是那个 sqlite 文件。
    """
    import json
    import os
    import subprocess
    import sys
    from pathlib import Path

    url = isolated_settings.database_url
    assert url.startswith("sqlite+aiosqlite:///"), f"这条用例的前提是临时 sqlite 文件: {url}"
    db_path = Path(url.replace("sqlite+aiosqlite:///", ""))
    assert db_path.parent.exists()

    env = {**os.environ, "DATABASE_URL": url, "ENV": "test", "PYTHONIOENCODING": "utf-8"}
    root = Path(__file__).resolve().parent.parent

    def _run(script: str) -> dict:
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", "-c", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            cwd=str(root),
            timeout=300,
        )
        assert proc.returncode == 0, (
            f"子进程退出码 {proc.returncode}\n"
            f"stdout={proc.stdout[:400]}\nstderr={proc.stderr[-1500:]}"
        )
        return json.loads(proc.stdout)

    written = _run(_WRITE_SCRIPT)
    assert written["payload"]["content"].startswith("正文：IP 相同")
    assert db_path.exists(), "写进程没有把库文件落在临时目录里"

    read_back = _run(_READ_SCRIPT)
    assert read_back["pid"] != written["pid"], "两次读写不是两个不同进程，这条就不算真重启证明"
    assert read_back["payload"] == written["payload"], (
        f"重启后取回的 payload 与写入时不一致:\n  写入 {written['payload']}\n  取回 {read_back['payload']}"
    )
    # 交付物的判据：正文逐字节一致（下载端点发给用户的正是这一串）
    assert read_back["payload"]["content"] == written["payload"]["content"]
