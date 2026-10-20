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

R1（Phase 1 Task 3 的教训，逐字沿用）：`import app.infrastructure.bid_models` 必须早于
数据库首次初始化，否则非生产环境的 `create_all(checkfirst=True)` 建不出这张表。
所有用例走 `isolated_settings` / `client`（临时目录里的 sqlite 文件），绝不读写 data/。
"""
from __future__ import annotations

from typing import Any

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
