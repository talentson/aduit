"""R103 幂等键与事务边界的先后（读码查出的假接受，N-R1-4 同族的另一枚）。

病灶（修复前逐处可核）：`POST /api/v1/reports/from-project/{pid}` 里
`idem_store.finish(cache_key, …)` 写在处理函数正文里，而这一笔事务的提交发生在
**处理函数返回之后**（`app/api/deps.py:54` 的 `async with db.transaction()`）。
于是报告行还没落地，缓存里已经有一条 `completed=True` 的响应；此后任何一步失败
（收尾留痕、提交本身）都会被外层回滚，而 `IdempotencyStore.abort()` 只清
`_in_progress`、**不撤下已完成的条目**（`app/core/resilience.py:214-217`）⇒
同一个键再请求一次会直接命中缓存，拿到一份"库里查无此行"的 200。

第 2 条是这票的牙：它断言的不是状态码，而是**重放给出的那份报告在库里真的存在**。
修复前红（重放返回被回滚掉的 report_id），修复后绿。
第 1 条钉"没把幂等本身改坏"：同键二次请求仍走缓存（`meta.idempotent is True`）、
仍是同一个 `id`、那一行仍在库里 —— 回调挂到提交之后很容易被写成"永远不缓存"，
两条缺一不可。

测试姿势沿用 `tests/test_report_approval_gate.py` 的口径：只走 `client`/`auth_headers`
（二者都依赖 `isolated_settings`：临时 sqlite + reset_container）；
`app.infrastructure.audit_models` 必须在模块顶层导入，否则 `create_all(checkfirst=True)`
建不出 `audit_findings`。幂等键每个用例现造 —— store 是进程单例（`get_idempotency_store()`），
键复用会跨用例串味。
"""

from __future__ import annotations

import asyncio
import uuid

import pytest
from fastapi.testclient import TestClient

import app.infrastructure.audit_models  # noqa: F401  (删掉它那条支路会因缺表而全红)
from app.api import report_v2
from app.core.container import get_container
from app.infrastructure.models import Project

REPORTS = "/api/v1/reports"
USER = "00000000-0000-0000-0000-000000000001"


async def _seed_project(project_id: str) -> None:
    """零结论项目：门禁 `assert_reportable_traced` 只拦未复核的 high，没有结论就放行。"""
    async with get_container().database().transaction() as session:
        session.add(Project(id=project_id, name=f"幂等测试项目 {project_id[:8]}", created_by=USER))


def _url(project_id: str, key: str) -> str:
    return f"{REPORTS}/from-project/{project_id}?idempotency_key={key}"


def _report_exists(client: TestClient, headers: dict, report_id: str) -> bool:
    return client.get(f"{REPORTS}/{report_id}", headers=headers).status_code == 200


def _post_that_must_fail(client: TestClient, headers: dict, url: str) -> None:
    """注入的失败要么以异常冒出 `TestClient`（默认 `raise_server_exceptions=True`），
    要么被全局异常处理器翻成 5xx。两种都算"这一笔没有成功"，这里不替实现选一种；
    真正要钉死的是它之后那次重放的行为。"""
    try:
        resp = client.post(url, headers=headers)
    except RuntimeError:
        return
    assert resp.status_code >= 500, f"注入的失败没有让请求失败：{resp.status_code} {resp.text[:200]}"


def test_replay_serves_the_cached_report_and_the_row_exists(
    client: TestClient, auth_headers: dict
) -> None:
    """R103 的承诺：同键只产生一份报告，第二次是缓存命中（不是重新生成一份）。"""
    pid = str(uuid.uuid4())
    key = uuid.uuid4().hex
    asyncio.run(_seed_project(pid))

    first = client.post(_url(pid, key), headers=auth_headers)
    assert first.status_code == 200, first.text[:300]
    first_body = first.json()
    assert first_body["meta"].get("idempotent") is not True, "首次请求不该自称缓存命中"
    report_id = first_body["data"]["id"]

    second = client.post(_url(pid, key), headers=auth_headers)
    assert second.status_code == 200, second.text[:300]
    second_body = second.json()
    assert second_body["meta"].get("idempotent") is True, (
        f"同键第二次必须走缓存（否则'只产生一份'变成了'每次都重做一份'）：{second_body['meta']}"
    )
    assert second_body["data"]["id"] == report_id, (second_body["data"]["id"], report_id)
    assert _report_exists(client, auth_headers, report_id), "缓存指向的报告必须真的落在库里"


def test_rollback_after_caching_does_not_leave_a_phantom_response(
    client: TestClient, auth_headers: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """生成成功但收尾留痕抛错 ⇒ 事务回滚 ⇒ 同一个键不得拿到那份不存在的报告。

    注入点选 `_log_document_event`：它在 `idem_store.finish(...)` 之后、提交之前，
    正好是"缓存已写、行未落地"的那道缝。抛错后处理函数的 `except` 会调 `abort()`，
    而 `abort()` 撤不下已完成条目 —— 这就是修复前红、修复后绿的那一枚。
    """
    pid = str(uuid.uuid4())
    key = uuid.uuid4().hex
    asyncio.run(_seed_project(pid))

    async def _boom(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("注入：收尾留痕失败")

    monkeypatch.setattr(report_v2, "_log_document_event", _boom)
    _post_that_must_fail(client, auth_headers, _url(pid, key))
    monkeypatch.undo()

    retry = client.post(_url(pid, key), headers=auth_headers)
    assert retry.status_code == 200, (
        f"回滚之后同一个键应当可以重做，而不是卡在'处理中'：{retry.status_code} {retry.text[:200]}"
    )
    body = retry.json()
    assert body["meta"].get("idempotent") is not True, (
        "上一笔已经回滚，这一笔必须是真正重新执行；从缓存返回就等于承认那份不存在的报告"
    )
    assert _report_exists(client, auth_headers, body["data"]["id"]), (
        f"重放给出的 report_id 在库里查不到 —— 这正是本票修的假接受：{body['data']['id']}"
    )
