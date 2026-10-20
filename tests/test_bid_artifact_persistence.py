"""招投标审查过程产物的持久化测试（Phase 2 Task 5A —— 服务层这一半）。

守的性质：`_compliance_results` / `_full_review_records` / `_reports` / `_batch_results` /
`_bid_documents` 这五个模块级 dict 里的东西必须活过进程重启。其中 `_reports` 是**交付物**
（历史上当"审查报告.txt"发给用户），重启即丢是这任务存在的原因。

范围声明：本文件只覆盖服务层 —— 模型、`save_artifact` / `get_artifact` / `list_artifacts` /
`delete_artifact` / `payload_of`。端点接线、`app/api/bid_review.py` 里五个 dict 的删除、
真分页的端到端证明与新增的 `GET /documents/{doc_id}` 全部属 5B，这里刻意不写。

R1（Phase 1 Task 3 的教训，逐字沿用）：新模型必须在数据库初始化之前被导入，否则非生产
环境的 `create_all(checkfirst=True)` 建不出这张表（app/infrastructure/database.py 的 init()
只对"已经注册进 Base.metadata 的"表建表）。所以下面那行 `import app.infrastructure.bid_models`
不是装饰，删掉它这套用例就会以"表不存在"失败。

所有用例走 `isolated_settings`（临时目录里的 sqlite 文件 + reset_container），
绝不读写开发库 data/audit.db。
"""
from __future__ import annotations

import uuid

import pytest

# 导入即注册进 Base.metadata；必须早于 get_container().database() 的首次初始化（R1）。
import app.infrastructure.bid_models  # noqa: F401
from app.core.container import get_container, reset_container
from app.services.bid_artifact_service import (
    delete_artifact,
    get_artifact,
    list_artifacts,
    payload_of,
    save_artifact,
)

PROJECT = "11111111-1111-1111-1111-111111111111"
OTHER_PROJECT = "22222222-2222-2222-2222-222222222222"
USER = "00000000-0000-0000-0000-000000000001"

# 五种 kind 各自历史上那句柄的前缀，用真实形状造数据，免得测试替代码圆场。
KIND_PREFIXES: dict[str, str] = {
    "report": "rpt",
    "full_review": "fr",
    "compliance_result": "cc",
    "batch_result": "batch",
    "document": "doc",
}


def _new_ref(kind: str) -> str:
    return f"{KIND_PREFIXES[kind]}-{uuid.uuid4().hex[:8]}"


# ─── Step 1（brief 规定的红测试）───


async def test_report_survives_process_restart(isolated_settings) -> None:
    """`_reports` 过去是模块 dict：重启即丢，而它是发给用户的审查报告。"""
    ref = f"rpt-{uuid.uuid4().hex[:8]}"
    async with get_container().database().transaction() as session:
        await save_artifact(
            session,
            kind="report",
            ref_id=ref,
            title="市政道路工程审查报告",
            payload={"content": "正文", "summary": "摘要", "status": "completed"},
        )
    # "重启"= 丢容器与引擎，再用同一 DATABASE_URL 新建一套
    reset_container()
    async with get_container().database().session() as session:
        row = await get_artifact(session, kind="report", ref_id=ref)
    assert row is not None, "报告在重启后查不到了"
    assert payload_of(row)["content"] == "正文"


# ─── payload_of 的 setdefault 裁定（Phase 1 已定，必须有独立用例）───


async def test_payload_of_keeps_the_handle_that_the_client_holds(isolated_settings) -> None:
    """payload 自带 `id` 时**不许**被行主键换掉。

    客户端拿 `rpt-…` / `fr-…` 这类句柄去 GET 与 DELETE；`payload_of` 要是把 `id`
    覆盖成 36 位 uuid，响应里就再没有一个值能查回这一行（历史响应形状直接 404）。
    这条与 Phase 1 `legacy_payload` 的裁定同源，所以要用例真把它钉住：断言 `id`
    仍是 payload 里那个句柄，而**不是**行主键。
    """
    ref = _new_ref("full_review")
    async with get_container().database().transaction() as session:
        row_id = await save_artifact(
            session,
            kind="full_review",
            ref_id=ref,
            title="全量审查记录",
            payload={"id": ref, "record_id": ref, "issues": []},
        )
    async with get_container().database().session() as session:
        row = await get_artifact(session, kind="full_review", ref_id=ref)
    assert row is not None
    payload = payload_of(row)
    assert payload["id"] == ref, "payload 自带的句柄被行主键覆盖了"
    assert payload["id"] != row_id, "还原出的句柄必须是客户端那一个，不是 uuid 行主键"
    assert payload["record_id"] == ref
    assert isinstance(payload["created_at"], str) and payload["created_at"]


async def test_payload_of_falls_back_to_ref_id_when_payload_has_no_id(isolated_settings) -> None:
    """payload 没有 `id` 时才用 `ref_id` 兜底（batch-uuid 这类历史响应就没有 id 键）。"""
    ref = _new_ref("batch_result")
    async with get_container().database().transaction() as session:
        await save_artifact(
            session,
            kind="batch_result",
            ref_id=ref,
            title="批量分析",
            payload={"pairs": [{"a": 1, "b": 2}]},
        )
    async with get_container().database().session() as session:
        row = await get_artifact(session, kind="batch_result", ref_id=ref)
    assert row is not None
    payload = payload_of(row)
    assert payload["id"] == ref
    assert payload["pairs"] == [{"a": 1, "b": 2}], "payload 必须原样还，不能少键"


# ─── list_artifacts 的 total 必须独立 count（Phase 1 终审 T4-8）───


async def test_list_artifacts_total_is_the_row_count_not_the_page_length(isolated_settings) -> None:
    """播 25 条、page_size=20：total 恒为 25，两页分别 20 / 5 条，第三页空。

    这条用例存在的唯一目的是证伪"`total = len(items)`"：那种实现会把"我只拿到最近
    一页"说成"一共就 20 条"，而它正好长在审阅者翻页的那条端点上。
    """
    refs = [f"rpt-{i:03d}" for i in range(25)]
    async with get_container().database().transaction() as session:
        for ref in refs:
            await save_artifact(
                session,
                kind="report",
                ref_id=ref,
                title=f"报告 {ref}",
                payload={"content": ref},
                project_id=PROJECT,
            )

    async with get_container().database().session() as session:
        page1, total1 = await list_artifacts(session, kind="report", page=1, page_size=20)
        page2, total2 = await list_artifacts(session, kind="report", page=2, page_size=20)
        page3, total3 = await list_artifacts(session, kind="report", page=3, page_size=20)

    assert total1 == 25, f"total 不能是页长（拿到 {total1}）"
    assert total2 == 25
    assert total3 == 25, "翻页越界也不许把 total 报成 0"
    assert len(page1) == 20
    assert len(page2) == 5
    assert page3 == [], "越界的页必须是空列表，不能回绕到第一页"

    ids1 = {row.ref_id for row in page1}
    ids2 = {row.ref_id for row in page2}
    assert not (ids1 & ids2), "两页重叠说明分页根本没切片"
    assert ids1 | ids2 == set(refs), "两页合起来必须覆盖全部 25 个句柄"


async def test_list_artifacts_total_shares_the_project_filter(isolated_settings) -> None:
    """`total` 与列表用同一份谓词：按 project_id 过滤时不能报全表的数。"""
    async with get_container().database().transaction() as session:
        for ref in (f"rpt-{i}" for i in range(4)):
            await save_artifact(
                session,
                kind="report",
                ref_id=ref,
                title=f"本项目报告 {ref}",
                payload={"n": ref},
                project_id=PROJECT,
            )
        for ref in (f"rpt-other-{i}" for i in range(7)):
            await save_artifact(
                session,
                kind="report",
                ref_id=ref,
                title=f"别家项目报告 {ref}",
                payload={"n": ref},
                project_id=OTHER_PROJECT,
            )

    async with get_container().database().session() as session:
        rows, total = await list_artifacts(session, kind="report", project_id=PROJECT)
        other_rows, other_total = await list_artifacts(session, kind="report", project_id=OTHER_PROJECT)
        all_rows, all_total = await list_artifacts(session, kind="report")

    assert total == 4 and len(rows) == 4
    assert other_total == 7 and len(other_rows) == 7
    assert all_total == 11 and len(all_rows) == 11


# ─── upsert：同 kind+ref_id 重写＝更新，不许长出第二行 ───


async def test_save_artifact_upserts_the_same_kind_and_ref(isolated_settings) -> None:
    """同一 `kind+ref_id` 重写第二次必须更新原行。

    报告会被"重新生成一次"，句柄不变是前端契约的一部分；要是插入新行，
    `ix_artifacts_kind_ref` 会撞唯一约束，或者（更糟）列表里出现两个同句柄的行，
    客户端按句柄取回时拿到其中一个随机的。这里两样都要断：行数仍是 1，且 payload 被换掉。
    """
    ref = _new_ref("report")
    async with get_container().database().transaction() as session:
        first_id = await save_artifact(
            session,
            kind="report",
            ref_id=ref,
            title="第一版",
            payload={"content": "旧正文", "risk": "高"},
            project_id=PROJECT,
            status="completed",
        )
    async with get_container().database().transaction() as session:
        second_id = await save_artifact(
            session,
            kind="report",
            ref_id=ref,
            title="修订版",
            payload={"content": "新正文"},
            project_id=PROJECT,
            status="completed",
        )

    async with get_container().database().session() as session:
        rows, total = await list_artifacts(session, kind="report", project_id=PROJECT)
        row = await get_artifact(session, kind="report", ref_id=ref)

    assert total == 1, f"同一个句柄长出了 {total} 行"
    assert len(rows) == 1
    assert second_id == first_id, "upsert 应返回既有行的主键，而不是新行 ID"
    payload = payload_of(row)
    assert payload["content"] == "新正文"
    assert "risk" not in payload, "payload 要整体换掉，不能和旧值浅合并"
    assert row is not None and row.title == "修订版"


async def test_same_ref_under_a_different_kind_is_a_different_row(isolated_settings) -> None:
    """唯一约束是 `kind + ref_id`：同一个句柄形状分属两类产物时不该互相覆盖。"""
    ref = "shared-handle"
    async with get_container().database().transaction() as session:
        await save_artifact(session, kind="report", ref_id=ref, title="报告", payload={"which": "report"})
        await save_artifact(
            session, kind="compliance_result", ref_id=ref, title="合规检查", payload={"which": "compliance"}
        )
    async with get_container().database().session() as session:
        report_row = await get_artifact(session, kind="report", ref_id=ref)
        compliance_row = await get_artifact(session, kind="compliance_result", ref_id=ref)
        _, report_total = await list_artifacts(session, kind="report")
        _, compliance_total = await list_artifacts(session, kind="compliance_result")

    assert payload_of(report_row)["which"] == "report"
    assert payload_of(compliance_row)["which"] == "compliance"
    assert report_total == 1 and compliance_total == 1


# ─── 五种 kind 的 create→list→get→delete 全回路 ───


@pytest.mark.parametrize("kind", sorted(KIND_PREFIXES))
async def test_each_kind_round_trips_through_the_database(isolated_settings, kind: str) -> None:
    """五种 kind 各走一遍：写、按 kind 列出、按句柄取回、删除、再取回为 None。

    kind 名单与历史上那五个 dict 一一对应，读代码时能一眼对上；这条用例就是"搬完
    之后每一类都还在"的最小证明。
    """
    ref = _new_ref(kind)
    async with get_container().database().transaction() as session:
        row_id = await save_artifact(
            session,
            kind=kind,
            ref_id=ref,
            title=f"{kind} 产物",
            payload={"check_id": ref, "items": [{"issue": "示例"}]},
            project_id=PROJECT,
            project_name="市政道路工程",
            status="completed",
            user_id=USER,
        )
    assert isinstance(row_id, str) and len(row_id) == 36

    async with get_container().database().session() as session:
        row = await get_artifact(session, kind=kind, ref_id=ref)
        assert row is not None, f"{kind} 写完取不回来"
        assert row.kind == kind and row.ref_id == ref
        assert row.project_id == PROJECT
        assert row.project_name == "市政道路工程"
        assert row.title == f"{kind} 产物"
        assert row.status == "completed"
        assert row.created_by == USER
        payload = payload_of(row)
        assert payload["check_id"] == ref
        assert payload["items"] == [{"issue": "示例"}]

        rows, total = await list_artifacts(session, kind=kind, project_id=PROJECT)
        assert total == 1 and len(rows) == 1

    # 删除是**写**，必须走 transaction()：服务层只 flush 不 commit（提交权属于调用方的事务
    # 边界，与 finding_service 同规），放进 session() 里会在上下文退出时被回滚，
    # 那么"删掉了"这条断言测的就是回滚而不是删除。
    async with get_container().database().transaction() as session:
        deleted = await delete_artifact(session, kind=kind, ref_id=ref)
    assert deleted == 1

    async with get_container().database().session() as session:
        assert await get_artifact(session, kind=kind, ref_id=ref) is None
        _, total = await list_artifacts(session, kind=kind, project_id=PROJECT)
    assert total == 0


async def test_delete_artifact_removes_only_the_named_row(isolated_settings) -> None:
    """删除按 kind + ref_id 精确命中，别家的行一行都不许被牵连。"""
    keep = _new_ref("report")
    drop = _new_ref("report")
    async with get_container().database().transaction() as session:
        await save_artifact(session, kind="report", ref_id=keep, title="留下", payload={"k": 1})
        await save_artifact(session, kind="report", ref_id=drop, title="删掉", payload={"k": 2})

    async with get_container().database().transaction() as session:
        assert await delete_artifact(session, kind="report", ref_id=drop) == 1
        # 再删一次是 0，不是异常：端点要靠这个数区分"删掉了"和"本来就没有"
        assert await delete_artifact(session, kind="report", ref_id=drop) == 0

    async with get_container().database().session() as session:
        assert await get_artifact(session, kind="report", ref_id=keep) is not None
        _, total = await list_artifacts(session, kind="report")
    assert total == 1


async def test_delete_artifact_refuses_a_blank_ref(isolated_settings) -> None:
    """空/纯空白句柄一律拒绝删除，返回 0。

    少了这条，`ref_id=""` 就可能退化成"把这个 kind 全清"，与
    `delete_findings_by_ref()` 当初补的洞同源。
    """
    ref = _new_ref("full_review")
    async with get_container().database().transaction() as session:
        await save_artifact(
            session, kind="full_review", ref_id=ref, title="一条记录", payload={"record_id": ref}
        )

    async with get_container().database().session() as session:
        assert await delete_artifact(session, kind="full_review", ref_id="") == 0
        assert await delete_artifact(session, kind="full_review", ref_id="   ") == 0

    async with get_container().database().session() as session:
        assert await get_artifact(session, kind="full_review", ref_id=ref) is not None
        _, total = await list_artifacts(session, kind="full_review")
    assert total == 1


# ─── kind / ref_id 的入参边界 ───


async def test_save_artifact_rejects_an_unknown_kind(isolated_settings) -> None:
    """`ARTIFACT_KINDS` 是闭集：不在名单里的 kind 直接 ValueError，不落库。

    服务不替调用方圆场 —— 一个拼错的 kind 会造出一行谁也查不回来的产物（读取点
    只按这五个值过滤），所以宁可当场失败。
    """
    async with get_container().database().session() as session:
        with pytest.raises(ValueError, match="kind"):
            await save_artifact(
                session, kind="reports", ref_id="rpt-1", title="拼错的 kind", payload={}
            )
        _, total = await list_artifacts(session, kind="report")
    assert total == 0, "非法 kind 的写入不该留下任何行"


async def test_save_artifact_strips_the_ref_id(isolated_settings) -> None:
    """句柄入库前去空白：带空格的 `" rpt-1 "` 存得进去，也必须用 `"rpt-1"` 查得回来。"""
    async with get_container().database().transaction() as session:
        await save_artifact(
            session, kind="report", ref_id="  rpt-trimmed  ", title="去空白", payload={"n": 1}
        )
    async with get_container().database().session() as session:
        row = await get_artifact(session, kind="report", ref_id="rpt-trimmed")
    assert row is not None, "写入侧 strip 了、读取侧没 strip 就会查不到自己的行"
    assert row.ref_id == "rpt-trimmed"


@pytest.mark.parametrize("bad_ref", ["", "   ", "x" * 65])
async def test_save_artifact_rejects_unusable_ref_ids(isolated_settings, bad_ref: str) -> None:
    """空、纯空白、超过列宽 64 的句柄都拒绝。

    超长为什么要报错而不是照 `project_id` 的旧例截断：`ref_id` 就是客户端手里那个
    句柄，截断后存进库，客户端按原句柄 GET 必然 404 —— 静默截断等于把产物归档到
    谁也查不回来的键上。`project_id` 只是过滤键，才可以截断。
    """
    async with get_container().database().session() as session:
        with pytest.raises(ValueError, match="ref_id"):
            await save_artifact(
                session, kind="report", ref_id=bad_ref, title="不该落库", payload={}
            )
        _, total = await list_artifacts(session, kind="report")
    assert total == 0, "被拒绝的写入不该留下任何行"


async def test_save_artifact_accepts_the_widest_legal_ref_id(isolated_settings) -> None:
    """列宽边界：正好 64 个字符必须收（拒收 64 会把合法的长句柄挡在门外）。"""
    ref = "rpt-" + "a" * 60
    assert len(ref) == 64
    async with get_container().database().transaction() as session:
        await save_artifact(session, kind="report", ref_id=ref, title="最长合法句柄", payload={"n": 1})
    async with get_container().database().session() as session:
        row = await get_artifact(session, kind="report", ref_id=ref)
    assert row is not None and row.ref_id == ref


# ─── 修复轮 F-4a：同 kind+ref_id 的并发形状 ───


class _ReadMissSession:
    """把**第一次** `scalar()` 变成"读漏"，其余照旧委派。

    确定性打法（评审要求的形状）：先插一行，再让被测调用的 SELECT 看不到它 —— 那就是
    并发时的实际可见性（本事务的读快照建立于另一个事务提交之前）。不许用 `sleep` 赌时序。
    """

    def __init__(self, inner) -> None:
        self._inner = inner
        self._scalar_calls = 0

    async def scalar(self, stmt):  # type: ignore[no-untyped-def]
        self._scalar_calls += 1
        if self._scalar_calls == 1:
            return None
        return await self._inner.scalar(stmt)

    def __getattr__(self, name):  # type: ignore[no-untyped-def]
        return getattr(self._inner, name)


async def test_save_artifact_survives_a_lost_race_on_the_same_handle(
    isolated_settings, caplog
) -> None:
    """SELECT 读漏之后撞唯一索引：今天会抛 `IntegrityError`（端点上就是 500），改后按更新处理。

    句柄是**秒级时间戳**（`cd-/fr-/rec-/rpt-` 都是 `%Y%m%d%H%M%S`），同一秒两次调用算出同一个
    `ref_id`：顺序执行是 upsert，并发执行两个事务都 SELECT 到 None，后者 flush 撞
    `ix_artifacts_kind_ref`。改前的 dict 时代这是**静默覆盖**，不是 500。
    """
    import logging

    ref = _new_ref("report")
    async with get_container().database().transaction() as session:
        first_id = await save_artifact(
            session,
            kind="report",
            ref_id=ref,
            title="先提交的那一版",
            payload={"content": "旧正文"},
            project_id=PROJECT,
            user_id=USER,
        )

    with caplog.at_level(logging.WARNING, logger="app.services.bid_artifact_service"):
        async with get_container().database().transaction() as session:
            raced = await save_artifact(
                _ReadMissSession(session),  # type: ignore[arg-type]
                kind="report",
                ref_id=ref,
                title="撞车的那一版",
                payload={"content": "新正文"},
                project_id=OTHER_PROJECT,
                user_id="00000000-0000-0000-0000-000000000009",
            )

    assert raced == first_id, "并发分支不该新建行，而是回到既有那一行"
    async with get_container().database().session() as session:
        rows, total = await list_artifacts(session, kind="report", project_id=OTHER_PROJECT)
        _, all_total = await list_artifacts(session, kind="report")
        row = await get_artifact(session, kind="report", ref_id=ref)
    assert all_total == 1, f"并发同句柄长出了 {all_total} 行"
    assert total == 1 and len(rows) == 1, "过滤键没跟着更新分支一起换"
    assert row is not None and payload_of(row)["content"] == "新正文"
    assert row.created_by == USER, "重写不许改归属（谁生成的与谁撞车的是两件事）"
    assert "并发同句柄" in caplog.text, f"按更新处理没有留痕: {caplog.text[-400:]}"


async def test_two_sessions_writing_the_same_handle_do_not_raise(isolated_settings) -> None:
    """真并发：两个 session `asyncio.gather` 同 `kind+ref_id`，断**不抛**且最终 1 行。"""
    import asyncio

    ref = _new_ref("report")

    # 先把库初始化做掉：两条并发事务同时第一次触碰 `database()` 会撞
    # `create_all` 的建表竞态（实测红过：`table users already exists`），
    # 那不是本条用例要测的并发形状。
    async with get_container().database().session() as warm:
        await list_artifacts(warm, kind="report")

    async def _write(n: int) -> None:
        async with get_container().database().transaction() as session:
            await save_artifact(
                session,
                kind="report",
                ref_id=ref,
                title=f"并发第 {n} 版",
                payload={"content": f"并发正文 {n}"},
                project_id=PROJECT,
            )

    await asyncio.gather(_write(1), _write(2))

    async with get_container().database().session() as session:
        _, total = await list_artifacts(session, kind="report", project_id=PROJECT)
        row = await get_artifact(session, kind="report", ref_id=ref)
    assert total == 1, f"并发写出了 {total} 行"
    assert row is not None
    assert payload_of(row)["content"] in {"并发正文 1", "并发正文 2"}, "两份写把彼此弄丢了"


# ─── 修复轮 F-4b：status 过词表（N70(b)）───


@pytest.mark.parametrize("bad_status", ["进行中-但-词表外", "s" * 200, "", "   "])
async def test_save_artifact_falls_back_when_status_is_outside_the_vocabulary(
    isolated_settings, caplog, bad_status: str
) -> None:
    """`status` 是调用方可控的 `String(20)`：词表外或超长一律回落默认值 + warning。

    为什么不是截断（`_clamp_text` 那一味药）：`completed/pending/failed` 全都在 20 字符以内，
    词表本身就封住了列宽；截断会让列与 payload 各说一套而不发一言。本仓对同一族问题
    （caller 可控的 `severity`）先例是 `finding_service.normalize_severity()`：
    **词表外的值回落 + 必须留痕**，列与 payload 允许不一致，但要说清楚。
    真机上这一列喂进 PostgreSQL 的 `String(20)` 时，200 字符是 `value too long` → 500。
    """
    import logging

    from app.infrastructure.bid_models import DEFAULT_STATUS

    ref = _new_ref("report")
    with caplog.at_level(logging.WARNING, logger="app.services.bid_artifact_service"):
        async with get_container().database().transaction() as session:
            await save_artifact(
                session,
                kind="report",
                ref_id=ref,
                title="状态词表外",
                payload={"status": bad_status},
                status=bad_status,
            )

    async with get_container().database().session() as session:
        row = await get_artifact(session, kind="report", ref_id=ref)
    assert row is not None
    assert row.status == DEFAULT_STATUS, (
        f"词表外的 status 原样进了列（{row.status!r}）：PG 上这就是 value too long"
    )
    assert len(row.status) <= 20
    assert "status" in caplog.text and bad_status.strip()[:20] in caplog.text, (
        f"回落没有留痕或没点名原值: {caplog.text[-300:]}"
    )


@pytest.mark.parametrize("good_status", ["completed", "pending", "failed"])
async def test_save_artifact_keeps_every_vocabulary_status(isolated_settings, good_status: str) -> None:
    """词表内的值必须**原样收**（端点今天实际写入的就是这三个，回落不许把好值也打掉）。"""
    ref = _new_ref("full_review")
    async with get_container().database().transaction() as session:
        await save_artifact(
            session, kind="full_review", ref_id=ref, title="词表内状态", payload={}, status=good_status
        )
    async with get_container().database().session() as session:
        row = await get_artifact(session, kind="full_review", ref_id=ref)
    assert row is not None and row.status == good_status


def test_status_vocabulary_is_bounded_by_the_column() -> None:
    """词表与列宽同源：任何一个合法 status 都必须装得进 `STATUS_MAX_LEN`，否则词表自己会破列。"""
    from app.infrastructure.bid_models import ARTIFACT_STATUSES, STATUS_MAX_LEN

    assert STATUS_MAX_LEN == 20
    too_long = [s for s in ARTIFACT_STATUSES if len(s) > STATUS_MAX_LEN]
    assert not too_long, f"词表里有装不进列的值: {too_long}"
    assert "completed" in ARTIFACT_STATUSES and "pending" in ARTIFACT_STATUSES
