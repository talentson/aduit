"""审计结论查询 API（Phase 1 Task 3 / R3）。

GET /api/v1/findings?project_id=&module=&kind=&include_runs=&limit=

过滤维度只有 project_id / module / kind 三个：`audit_findings` 今天没有行级归属
模型（`created_by` 只做留痕，不参与鉴权），任何具备 `DATA.READ` 的角色都能看到
**全部**结论。这与应用其它部分当前的粗粒度授权一致，属于已知债务 —— 这里刻意
不发明行级安全，等 Phase 2 把 project_id/run_id 拆开、并把 owner 校验接上
（`is_owner_or_admin` 目前 0 处引用）再收紧。

`project_id` 这一列还承载"运行/记录 ID"的第二含义（docs/KNOWN_GAPS.md N42），
所以按项目过滤时可能同时列出以运行编号归档的结论。

**默认口径（评审 FIX-2）**：一次检测运行在库里是"1 条 `detection_run` 信封 +
N 条 `detection` 结论"。信封是历史响应的还原载体，不是审计结论，所以**默认
不返回**（`kind` 未点名时排除 `ENVELOPE_KINDS`），否则客户端把本接口当成
"全部结论"时每次检测都会被多算一条，合计也与一直按 kind 过滤的 bid_review 对不上。
要看信封请显式 `include_runs=true` 或 `kind=detection_run`；实际生效的口径同时
写在响应的 `meta` 里，不靠调用方猜。

复核（Phase 1 Task 5 修复轮 FIX-1）：`POST /api/v1/findings/{finding_id}/review`
把一条结论登记为"已人工复核"，并写下 `reviewed_by` / `reviewed_at`。这是
`app/services/report_gate.py` 那道门禁**唯一的产品内钥匙** —— 在它出现之前，
`reviewed` 在 `app/` 里没有任何置真的写入路径，一条高危结论会永久拦住该项目的
正式文书，只能靠 DBA 手写 UPDATE（评审 Critical #1 / 原 N51）。

授权只走权限矩阵：`(Resource.DATA, Action.APPROVE)` = {reviewer, admin, superadmin}，
**不含 auditor**（给出结论的人不能批准它被印成对外文书）。矩阵之外还有一条它给不了的
分离（批 2b G6 / 终审 §(F) "T5" / N51 残余 (b)）：**产出者不得批准自己产出的结论**，
`admin/superadmin` 在 `has_permission()` 里无条件短路放行，所以这条只能由端点自己比对
`AuditFinding.created_by` 来实现，今天也就是端点里那一个 `forbidden()`。
剩下的如实局限：`reviewer` 角色还没有授予入口（`register` 硬编码 `role=user`），
所以可当批准人的实际是 {admin, superadmin}；单人部署因此必须有第二个账户。
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, cast

from fastapi import APIRouter, Body, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import or_, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_db_transaction
from app.api.response import api_success
from app.core.audit_log import get_chain_logger
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.core.logging import get_logger
from app.core.permissions import Action, Resource, require_action
from app.infrastructure.audit_models import AuditFinding
from app.services.chain_audit import record_standalone_event
from app.services.finding_service import (
    ENVELOPE_KINDS,
    finding_detail,
    list_findings,
    normalize_filter,
)

logger = get_logger("audit.api.findings")

router = APIRouter()


class ReviewFindingRequest(BaseModel):
    """复核请求体（FIX-1）。

    只有 `reviewed=true` 这一条路：本轮没有"复核不通过/改判"的端点，所以
    `reviewed=false` 一律由 `bad_request()` 拒绝（422 `validation_error`），
    而不是把一条已经存在的批准悄悄擦掉 —— 擦掉批准在审计产品里等于改写历史，
    必须由一次显式的改判动作来做（Phase 2，见 N51）。
    """

    reviewed: bool = Field(
        ...,
        description="true 表示登记『已人工复核』；本项目的高危结论因此可进入正式文书",
    )


def _serialize(row: AuditFinding) -> dict[str, Any]:
    """显式投影 —— 绝不把 ORM 对象直接返回给客户端。"""
    return {
        "id": row.id,
        "project_id": row.project_id,
        "module": row.module,
        "kind": row.kind,
        "title": row.title,
        "severity": row.severity,
        "source": row.source,
        "llm_provider": row.llm_provider,
        "reviewed": bool(row.reviewed),
        # FIX-1：复核凭据要说得出"谁/何时"，否则一个布尔不是可采信的证据。
        # `created_by` 一并在这里，客户端才能自己比对产出者与批准者。
        "reviewed_by": row.reviewed_by,
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
        "created_by": row.created_by,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "detail": finding_detail(row),
    }


@router.get("", summary="查询已落库的审计结论")
async def list_audit_findings(
    project_id: str | None = Query(None, description="项目 ID；无项目上下文时为运行/记录 ID（N42）"),
    module: str | None = Query(None, description="产生结论的模块，如 bid_review"),
    kind: str | None = Query(
        None,
        description="结论类别，如 collusion / compliance / detection / detection_run；点名即只给这一类",
    ),
    include_runs: bool = Query(
        False,
        description="默认 false：不返回 detection_run 信封行（它是一次检测运行的响应载体，不是结论）。"
        "置 true 才把信封一起列出。显式指定 kind 时本参数不参与判断。",
    ),
    limit: int = Query(100, ge=1, le=500, description="最多返回多少条（新→旧）"),
    user: dict = Depends(require_action(Resource.DATA, Action.READ)),
    session: AsyncSession = Depends(get_db),
):
    """列出已落库的审计结论。

    默认**只给结论**：`kind` 未点名时排除 `ENVELOPE_KINDS`（目前是
    `detection_run`），所以一次检测的 N 条结论就是 N 条，不会被数成 N+1。
    想看那条形如"检测 {项目名}"的信封行（含 summary / risk_score 的原始响应），
    传 `include_runs=true`，或直接 `kind=detection_run`。生效口径在响应 `meta`
    里也写了一份（`envelopes_excluded` / `excluded_kinds` / `kind_filter`）。

    过滤值先 strip（评审 FIX-R2d）：写入侧 `_normalize_project_id()` 是 strip 后入库的，
    过去只有读取侧不 strip，带空格的 project_id 就永远查不到自己的行。纯空白的过滤
    条件按"没有这个过滤"处理 —— 它不该报错，也不该被当成"过滤出一个空结果"。
    `meta.kind_filter` 回显的是**生效**的那个值，不是客户端原样送回来的串。
    """
    clean_project_id = normalize_filter(project_id)
    clean_module = normalize_filter(module)
    clean_kind = normalize_filter(kind)
    rows = await list_findings(
        session,
        project_id=clean_project_id,
        module=clean_module,
        kind=clean_kind,
        limit=limit,
        include_envelopes=include_runs,
    )
    items = [_serialize(row) for row in rows]
    envelopes_excluded = clean_kind is None and not include_runs
    meta = {
        "envelopes_excluded": envelopes_excluded,
        "excluded_kinds": sorted(ENVELOPE_KINDS) if envelopes_excluded else [],
        "kind_filter": clean_kind,
        "include_runs": include_runs,
    }
    return api_success(data={"items": items, "total": len(items)}, meta=meta)


async def _approve_cas(session: AsyncSession, finding_id: str, actor: str) -> int:
    """把"这条结论还没被别人批过"实现成一次**原子**的比较-交换，返回被改动的行数。

    存在理由（D2）：这个判断以前是一段"先读后写"的 Python —— 两个复核人并发提交时两边都
    读到"没人批过"，于是各自拿到 200、`reviewed_by` 由竞态顺序决定，链上留下两条批准留痕
    而状态只有一位归属。把它做成 UPDATE 的谓词之后，两边不可能同时被接受。

    两个引擎上**各自怎么**做到这一点，是量过的，不是推的（复审 Q2，副本库两次独立运行，
    原始输出 `.superpowers/evidence/d2rev_q2_busylock.txt` 与
    `d2rev_q2_rerun_b_c.txt`；外部连接 `begin immediate` 握着写锁不放）：

    * SQLite（本项目 dev/单机形态，`app/infrastructure/database.py:67,71` = WAL +
      `busy_timeout=30000`）：输的一方**不是**立刻拿到 `rowcount=0`，它先在库的写锁上
      **阻塞**，等握锁方提交后才执行 UPDATE、才在新值上重判谓词。握 8 秒 → 请求 8.03s 后
      拿到正确的 409（归属仍是赢家；那一趟 app 侧**没有**新增链留痕 —— 实验里赢家是外部
      裸 SQL 写的，本来就不产生事件）；握 35 秒（超过 busy_timeout）→
      请求 32.56s 后是 **HTTP 500 `OperationalError`**，那一行仍是 `reviewed=0`、
      链上**没有**新增留痕。所以这里的保证是"不会两位都批上"，代价是撞车时**慢**，
      且超过 30 秒会把一次本该 409 的拒绝降级成"服务暂时不可用"—— 答案没写错，
      但可读性变差，这条记在 D2 报告里（要它变成 409 需要缩短 busy_timeout 或换引擎）。
    * PostgreSQL：**未实测**（本机那台 5433 便携集群按约定没有拉起）。只有源码阅读：
      `sqlalchemy/dialects/postgresql/asyncpg.py:609-613` 把 `UPDATE <n>` 这条
      status message 解析成 `_rowcount`，所以 `rowcount` 是服务端计的行数；PG 的
      `READ COMMITTED` 下 UPDATE 撞到并发写者时同样要**等那一行的锁**，等完之后在
      新值上重判谓词、不匹配就不计进行数 ⇒ `rowcount=0`。也就是说 PG 也不是"立刻"，
      差别在它的等待由对方事务长度决定、且默认不会因为 `busy_timeout` 这种库级参数
      变成 500（除非显式设 `lock_timeout`）。这一段推导留给下一轮真机验证。

    放行三种行：从没批过；批过但没有归因（`reviewed_by` 为 NULL **或空串**，补齐 provenance）；
    本人重复提交（幂等）。
    路由与本函数的调用方共用这一份谓词 —— 测试如果另抄一遍，就变成"测试自证"而不是"产品被证"。
    """
    res = cast(CursorResult[Any], await session.execute(
        update(AuditFinding)
        .where(
            AuditFinding.id == finding_id,
            or_(
                AuditFinding.reviewed.is_(False),
                AuditFinding.reviewed_by.is_(None),
                # 空串和 NULL 是同一件事：`reviewed_by` 是无约束的自由文本列。门禁第二轮
                # 把"已复核"的凭据改成两位之后，只认 NULL 会让 `reviewed=1 / reviewed_by=''`
                # 的行**永久**拦住文书且没人能补（D2 复审 d2rev_q5_paths.txt 4a 实测 rowcount=0），
                # 那是用修复制造的死锁。
                AuditFinding.reviewed_by == "",
                AuditFinding.reviewed_by == actor,
            ),
        )
        .values(reviewed=True, reviewed_by=actor, reviewed_at=datetime.now(UTC)),
    ))
    return int(res.rowcount or 0)


@router.post("/{finding_id}/review", summary="人工复核一条审计结论（Phase 1 Task 5 / FIX-1）")
async def review_finding(
    request: Request,
    finding_id: str,
    body: ReviewFindingRequest = Body(...),
    user: dict = Depends(require_action(Resource.DATA, Action.APPROVE)),
    session: AsyncSession = Depends(get_db_transaction),
):
    """把一条审计结论登记为"已人工复核"，并留下可归因的凭据。

    为什么必须有这条端点：`app/services/report_gate.py` 那道门禁只认
    `audit_findings.reviewed`，而在它出现之前这一列在 `app/` 里**没有任何置真的
    写入路径** —— 一条高危结论就永久拦住那个项目的正式文书与定稿，只能靠 DBA
    手写 UPDATE（评审 Critical #1）。锁必须有钥匙，而且钥匙要能被审计。

    口径（都在代码里，不靠注释）：

    * 授权：`require_action(Resource.DATA, Action.APPROVE)`，即 {reviewer, admin,
      superadmin}；`auditor` 被排除在外。没有新的 ad-hoc 角色判断。
    * **产出者 ≠ 批准者**（批 2b G6）：`row.created_by` 等于当前用户时 `forbidden()`
      （403，信封 `code=forbidden`），并 `logger.warning` 记账。这条不能交给权限矩阵——
      `has_permission()` 对 admin/superadmin 无条件短路放行，而 `(DATA, APPROVE)` 今天
      实际生效的就是这两个角色，所以矩阵在这里没有答案。`created_by` 为空的老行
      （迁移前/DBA 手写）不拦：没有产出者可比对，把它当作"已经分离过"同样是假的。
      代价如实说：单人部署从此必须有第二个账户才能出正式文书 —— 这是本条要的形状。
    * `reviewed_by` = 当前用户 ID，`reviewed_at` = 现在的 UTC 时刻。
    * **不覆盖别人的批准**：这一行如果已由**另一个人**批过，返回 409。第二次批准
      必须是一次显式的改判动作，而"改判/复核不通过"今天还没有端点（N51）。
      同一位复核人重复提交是幂等的（更新 `reviewed_at`，批注人不变），否则一个
      手抖就会把自己锁在项目外面。
      **这条判断是原子的**（D2 修）：它落在 `UPDATE … WHERE (未批过 OR 无归因 OR 本人)` 的
      谓词里、用 `rowcount` 定输赢，不是"先读一遍再写"。改前的形状下两个复核人并发提交
      会各自拿到 200，状态记一位归属而链上留两条批准事件（8/8 轮复现，
      `.superpowers/evidence/d2_race_red_before.txt`）；回归见
      `tests/test_review_concurrency.py`。
    * `reviewed=True` 而 `reviewed_by IS NULL` 的行（迁移前/DBA 手工置位的老形状）
      允许被有权角色**补齐归因**：那不是覆盖别人的批准，而是把缺失的 provenance
      补上。
    * 留痕：批准这件事写进 Task 4 的哈希链（`audit_events`，action
      `finding_reviewed`），用的就是本请求的 session，所以"这一行被批了"与
      "这次批准的留痕"在同一次提交里，要么都在、要么都不在。为什么用
      `ChainAuditLogger` 而不是 `AuditLogger.log_in_transaction`：后者的
      `action` 是 `ActionType` 闭集（`app/core/audit_log.py:50`），今天没有
      `finding_reviewed` 这个词，而扩那个 Literal 不在本轮允许改的文件里；
      `log_action()` 那条缓冲路径更要避免 —— 它自取第二个连接提交，
      会把本事务打成 `database is locked`（Task 4 报告发现 A）。
      代价如实说明：链写失败会让本次批准一起回滚（请求 500），
      这是"批准必须留痕"的直接后果，不是缺陷。
    * 不拦的两侧：这条端点不改 `reviewed` 之外的任何字段，也不动信封行的语义；
      门禁那边仍然只看结论行（FIX-4）。
    """
    if not body.reviewed:
        raise bad_request(
            "复核端点只登记『已复核』：撤销或改判（复核不通过）今天还没有实现，"
            "把一条已经存在的批准擦成『从未发生』等于改写审计历史"
        )
    row = await session.get(AuditFinding, finding_id)
    if row is None:
        raise not_found("审计结论", finding_id)

    actor = str(user.get("id") or "").strip()
    if not actor:
        # 拿不到身份就不能写 reviewed_by：一条"已复核但没人批"的行正是本轮要消灭的形状
        raise conflict("当前会话缺少用户 ID，无法登记复核归属")
    creator = str(row.created_by or "").strip()
    if creator and creator == actor:
        # 批 2b G6（终审 §(F) "T5" / N51 残余 (b)）：产出者不得批准自己产出的结论。
        # 这件事**不能**交给权限矩阵：`has_permission()` 对 admin/superadmin 无条件短路放行，
        # 而 `(DATA, APPROVE)` 今天实际生效的正好就是这两个角色，所以矩阵在这里没有答案。
        # 403 而不是 409：这不是"和别人的批准撞了"，是"你没有这个权利，换人来批"。
        # `created_by` 为空的老行（迁移前/DBA 手写）不拦 —— 没有产出者可比对，
        # 拦它只会让那些行永久出不了文书，而把它当作免检同样是假的分离。
        logger.warning(
            "复核被拒：产出者批准自己产出的结论 finding_id=%s project_id=%s actor=%s role=%s",
            row.id, row.project_id, actor, user.get("role"),
        )
        # 被拒绝的尝试也必须能被记住（D5 V2）：审计里"有人试过用它自己的权限批准自己的结论"
        # 比"这次没批成"更值得留痕。这一趟马上要以 403 收尾、请求事务会回滚，
        # 所以走 `record_standalone_event()` 那扇独立短事务的门（与 login_failed 同口径）。
        trail_written = await record_standalone_event(
            action="finding_review_denied",
            status_code=403,
            reason="self_approval_denied",
            user_id=actor,
            username=user.get("username"),
            resource=f"finding:{row.id}",
            path=request.url.path,
            method="POST",
            payload={
                "finding_id": row.id,
                "project_id": row.project_id,
                "severity": row.severity,
                "created_by": creator,
                "actor": {"id": actor, "username": user.get("username"), "role": user.get("role")},
            },
        )
        # 403 的 data 里带上留痕状态：被拦的人（和以后的取证）要能看见"这次拒绝有没有被记住"。
        # 写不上时不升级成 500（认证/授权结论优先），但**绝不静默**。
        denial_trail = "ok" if trail_written else "degraded"
        raise forbidden(
            f"不能批准自己产出的结论：这条结论的产出者 created_by={creator} 就是当前登录用户，"
            "而「产出者≠批准者」是正式报告门禁的前提（docs/KNOWN_GAPS.md N51、终审 §(F) T5）。"
            "请让**另一个**具备 (DATA, APPROVE) 权限的主体（reviewer/admin/superadmin）来复核；"
            "单人部署请为复核人另开一个账户 —— 需要第二个账户正是这套门禁要的形状，不是配置缺陷。",
            details={
                "finding_id": row.id,
                "project_id": row.project_id,
                "created_by": creator,
                "trail": denial_trail,
            },
        )
    # 这里**不再**先读一遍再判 409。D2 复审量到：保留那段"先读后判"时，非竞态的
    # 第二复核人总是被它先拦下，于是下面那条按 CAS 的 `rowcount` 判决的分支在真实
    # 并发里才是主角（B 情形：握锁 8s → 409，用时 8.03s），CI 里却一次都没跑到 ——
    # 用例 `test_second_reviewer_gets_a_loud_conflict` 测的是被遮蔽的那一支（`details`
    # 里没有 `reason`，`tests/` 里这个字符串 0 命中）。让 CAS 当唯一判决点，
    # 被测的那一支就是真正在跑的那一支；响应形状不变，只是多带 `reason`。
    previously_reviewed = bool(row.reviewed)
    # 乐观并发控制：把"这一行还没被别人批过"做成 **UPDATE 的谓词**，而不是先读再写。
    # 以前这里是 `if row.reviewed and row.reviewed_by != actor: 409` 然后赋值 —— 两个不同的
    # 复核人同时进来时两边都读到"没人批过"，于是都拿到 200、落库归属由竞态顺序决定，
    # 而哈希链上留下**两条**批准留痕（状态只有一位归属）。D2 实验室 8/8 轮稳定复现，
    # 原始输出 `.superpowers/evidence/d2_race_red_before.txt`。
    # 谓词放行三种情况：从没批过；老形状"批了但没有归因"（补齐 provenance）；同一人重复提交（幂等）。
    # rowcount==0 就是"有人比你先到"，此时重新读一次拿赢家的归属，报 409 —— 这次请求
    # 没有任何写入，抛异常等于干净回滚。
    rowcount = await _approve_cas(session, finding_id, actor)
    if rowcount == 0:
        await session.refresh(row)
        raise conflict(
            f"该结论已由 {row.reviewed_by} 于 "
            f"{row.reviewed_at.isoformat() if row.reviewed_at else '未知时间'} 复核，"
            "不能由他人覆盖；如需变更判定请走显式的改判/撤销流程（尚未实现，见 docs/KNOWN_GAPS.md N51）",
            details={
                "finding_id": row.id,
                "reviewed_by": row.reviewed_by,
                "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
                "reason": "lost_update_prevented",
            },
        )
    await session.flush()
    # 回读一次再序列化：`reviewed_at` 是 `DateTime`（不带时区）列，写进去的是 tz-aware
    # 的 UTC、读回来是 naive。不 refresh 的话，本端点的响应会带着 `+00:00`
    # 而 `GET /api/v1/findings` 同一行不带 —— 客户端会以为复核时间被改过。
    # （`created_at` 有同样的形状，只是它从来没有"写完立刻回显"的端点。）
    await session.refresh(row)

    await get_chain_logger().log(
        session,
        action="finding_reviewed",
        user_id=actor,
        username=user.get("username"),
        resource=f"finding:{row.id}",
        path=request.url.path,
        method="POST",
        status_code=200,
        payload={
            "finding_id": row.id,
            "reviewed": True,
            "project_id": row.project_id,
            "module": row.module,
            "kind": row.kind,
            "severity": row.severity,
            "already_reviewed": previously_reviewed,
            "actor": {"id": actor, "username": user.get("username"), "role": user.get("role")},
        },
    )
    logger.info(
        "审计结论已复核: finding_id=%s project_id=%s severity=%s actor=%s role=%s",
        row.id,
        row.project_id,
        row.severity,
        actor,
        user.get("role"),
    )
    return api_success(data=_serialize(row))
