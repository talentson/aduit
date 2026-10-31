"""R46-R55: 报告生成 API - 持久化报告 + 模板 + 多格式。

路径: /api/v1/report-v2
  - POST /                       创建报告(从 issues 直接生成)
  - POST /from-project/{id}      从项目自动汇总生成
  - GET  /                       列出报告(可按项目过滤)
  - GET  /{id}                   获取报告详情
  - GET  /{id}/download          下载报告(markdown/html/json)
  - POST /{id}/finalize          定稿
  - POST /{id}/archive           归档
  - DELETE /{id}                 删除
  - GET  /templates              列出模板
  - POST /templates              创建自定义模板
  - POST /templates/{id}/preview 预览模板

门禁（Phase 1 Task 5 / 完成定义 #6，修复轮 1 补齐钥匙、修复轮 2 接上授权与句柄校验）：
`POST /`、`POST /from-project/{project_id}`、`POST /{report_id}/finalize` 三条正式报告
路径都要求本项目的高危结论已被人工复核，未复核即 409。判据在
`app/services/report_gate.py`，凭据是 `audit_findings.reviewed`（+ `reviewed_by`/
`reviewed_at`），而**唯一**能置真它的产品内动作是
`POST /api/v1/findings/{finding_id}/review`，授权矩阵行
`(Resource.DATA, Action.APPROVE)` = {reviewer, admin, superadmin}（不含 auditor）。
底稿类文书（`/api/v1/workpapers`）与报告的读取/下载/列表/归档/删除不拦。
三条必须一起读的局限：
(a) 门禁判的是 `audit_findings`，而**文书正文**汇总的是 `evidences`/`work_papers`，
    今天一行结论都不会被印出来（docs/KNOWN_GAPS.md N52）；
    批 2 G1 之后这句话在**纸上**也不再是暗账：每份生成的文书末尾都带一节
    "文书依据与局限"，把正文来源、结论表计数、复核人、门禁状态与截断与否印出来；
(a-bis) `POST /` 的 `issues` 从批 2 G2 起走 `ReportIssueItem` 契约（必须有 issue
    文本；severity 必须落在 `finding_service.SEVERITY_ALIASES` 里，词表外 422，
    缺省落 medium），所以调用方不能再往正式文书里塞任意严重度。
    仍然成立的那一半是：这些条目**不进 `audit_findings`**，门禁依旧看不见它们，
    纸上的"正文条目来自哪里"因此写的是"调用方自报的文本"；
(b) `POST /` 的 `project_id` 在 FIX2-1 之前**从不校验存在性**（凭空的句柄等于没有
    门禁），现在先查项目、不存在即 404；外键本身在 SQLite 上仍不被强制（N54）；
(c) `定稿` 从 FIX2-2 起要求 `(Resource.REPORT, Action.APPROVE)`
    = {reviewer, admin, superadmin}（矩阵里本来就有这一行，本轮之前 0 处引用），
    不再"登录即可"；相邻的归档/删除仍只要求登录，属未做的授权决策（N51）。
"""
from __future__ import annotations

import json
import re
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, get_db_transaction, get_report_service
from app.api.response import api_success
from app.core.audit_log import get_chain_logger
from app.core.errors import bad_request, not_found
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.core.permissions import Action, Resource, require_action
from app.core.resilience import (
    IdempotencyStore,
    get_idempotency_store,
    make_idempotency_key,
)
from app.core.task_progress import (
    TaskProgressTracker,
)
from app.core.utils import to_uuid_str
from app.infrastructure.models import Project, Report
from app.services.chain_audit import record_standalone_event
from app.services.finding_service import (
    DEFAULT_SEVERITY,
    SEVERITY_ALIASES,
    normalize_severity,
)
from app.services.report_gate import assert_reportable_traced
from app.services.report_generation_service import ReportGenerationService

logger = get_logger("audit.report_v2_api")

router = APIRouter()

# 批 2 G1：门禁跑过这件事要能被读到纸上。这里只陈述**这一次请求里真正发生的事**：
# `assert_reportable` 抛错时请求根本走不到生成，所以走到这里就是"通过"，
# 而它通过的判据只有 `audit_findings` 那张表 —— 文书正文来自别处（N52），
# 这句话必须自己说清楚，否则印在纸上的"已过门禁"会被读成"正文已被复核"。
_GATE_STATE_PASSED = (
    "本次生成前已运行 assert_reportable 并通过："
    "本项目 audit_findings 里没有未复核的高危结论行。"
    "注意这条判定**只覆盖结论表**，不覆盖本文件正文引用的 evidences/work_papers"
)


# ──────────────────────────────────────────────────────────
# Pydantic schemas
# ──────────────────────────────────────────────────────────

class ReportIssueItem(BaseModel):
    """`POST /` 里调用方自报的一条问题（批 2 G2 / 终审 §(C) N17）。

    为什么要契约：这个端点过去把 `body.issues` 原样印进正式文书 —— 一条
    `severity` 随你写的对象既进得了纸，也进不了 `audit_findings`，所以门禁
    对它一无所知（评审 N17："unvalidated model field as a finding"）。

    口径（裁定写在这里，不在实现里含糊）：

    * **必须有 issue 文本**（`title` 可以作为来源，两个都为空即 422）。
      一条没有正文的"问题"印在纸上什么都不是，却会被 `issues_count` 数进去。
    * **严重度只认唯一词表** `finding_service.SEVERITY_ALIASES`，收成 canonical
      token 后才进文书。这里**不**做"未知值静默降级成 medium"：
      `normalize_severity` 那个降级是写入侧的保守策略，而调用方打出来的字要被
      印成对外文书，把人家写的 `critical`/`特别重大` 悄悄改成 `MEDIUM` 就是
      在纸上说谎（比 422 更贵）。所以词表外一律 422，让客户端看见。
    * **没给严重度**才落 `medium` —— 缺省不是异常，与写入侧同一条规则
      （`normalize_severity("")` → `DEFAULT_SEVERITY`，不 warning）。
    * 没有发明第四种严重度方言：可接受取值就是那张表的键集（high/高/重大/严重/
      medium/中/重要/较大/low/低/一般/轻微，大小写与首尾空白不参与判断）。
    * `extra="allow"`：调用方多写的键照原样跟着进文书，本轮**不**偷偷丢数据；
      收紧哪些键属于 Phase 2 的模板工作。
    * 响应体形状一字未改（`ReportResponse`），`frontend/src/api/report.ts` 的
      `ReportIssue` 仍然是 `severity?: string` —— 服务端只是不再照单全收。
    """

    model_config = ConfigDict(extra="allow")

    issue: str = Field(default="", max_length=5000)
    title: str | None = Field(default=None, max_length=5000)
    severity: str = Field(default=DEFAULT_SEVERITY)
    # 与 AIIssue 同一条理由：Infinity/NaN 进不了 JSONResponse，布尔不是金额。
    amount: float | None = Field(default=None, allow_inf_nan=False)
    regulation_basis: str | None = None
    category: str | None = None
    description: str | None = None
    evidence_id: str | None = None

    @field_validator("amount", mode="before")
    @classmethod
    def _reject_bool_amount(cls, v: object) -> object:
        # 与 `schemas_ai.AIIssue` 同一条规则：pydantic 宽松模式会把 True 静默转成
        # 1.0，凭空在正式文书里造出一笔"涉及金额 1 元"。布尔不是金额。
        if isinstance(v, bool):
            raise ValueError("amount 不接受布尔值")
        return v

    @field_validator("severity", mode="before")
    @classmethod
    def _canonicalise_severity(cls, v: object) -> str:
        if v is None or (isinstance(v, str) and not v.strip()):
            return DEFAULT_SEVERITY
        raw = str(v).strip()
        if raw.lower() not in SEVERITY_ALIASES:
            raise ValueError(
                f"severity={raw!r} 不在唯一词表里；可接受的取值："
                + "/".join(sorted(SEVERITY_ALIASES))
                + "。正式文书不会把一个没人认识的严重度悄悄改成 medium。"
            )
        return normalize_severity(raw)

    @model_validator(mode="after")
    def _require_issue_text(self) -> ReportIssueItem:
        text = (self.issue or "").strip() or (self.title or "").strip()
        if not text:
            raise ValueError("issues 每一项都必须有 issue（或 title）文本，空白项不会进正式文书")
        self.issue = text
        return self


class GenerateReportRequest(BaseModel):
    """生成报告请求"""

    project_id: str = Field(..., min_length=1, description="项目 ID")
    project_name: str = Field(..., min_length=1, description="项目名称")
    issues: list[ReportIssueItem] = Field(default_factory=list)
    total_amount: float = Field(default=0.0, ge=0)
    risk_level: str = Field(default="low", pattern="^(low|medium|high)$")
    summary: str = Field(default="", max_length=10000)
    workpaper_conclusion: str = Field(default="", max_length=10000)
    audit_period: str | None = Field(default=None, max_length=200)
    template_id: str | None = None
    format: str = Field(default="markdown", pattern="^(markdown|html|json)$")
    title: str | None = Field(default=None, max_length=200)

    @property
    def issue_dicts(self) -> list[dict[str, Any]]:
        """给服务层的仍然是 dict 列表（响应与落库形状一字未改），只是每一行都过了契约。"""
        return [item.model_dump() for item in self.issues]


class CreateTemplateRequest(BaseModel):
    """创建自定义模板"""

    name: str = Field(..., min_length=2, max_length=100)
    description: str = Field(default="", max_length=500)
    format: str = Field(default="markdown", pattern="^(markdown|html)$")
    content: str = Field(..., min_length=1, max_length=100000)
    variables: list[str] = Field(default_factory=list)


class ReportResponse(BaseModel):
    """报告响应"""

    id: str
    project_id: str
    title: str
    summary: str
    risk_level: str
    format: str
    byte_size: int
    issues_count: int
    high_severity_count: int
    medium_severity_count: int
    total_amount: float
    status: str
    version: int
    generated_by: str | None = None
    created_at: str | None = None
    updated_at: str | None = None

    model_config = {"from_attributes": True}


class TemplateResponse(BaseModel):
    """模板响应"""

    id: str
    name: str
    description: str
    format: str
    is_builtin: bool
    variables: list[str] = []
    content: str = ""
    created_at: str | None = None

    model_config = {"from_attributes": True}


def _to_report_response(r: Report) -> ReportResponse:
    return ReportResponse(
        id=str(r.id),
        project_id=str(r.project_id),
        title=r.title,
        summary=r.summary or "",
        risk_level=r.risk_level or "low",
        format=r.format or "markdown",
        byte_size=int(r.byte_size or 0),
        issues_count=int(r.issues_count or 0),
        high_severity_count=int(r.high_severity_count or 0),
        medium_severity_count=int(r.medium_severity_count or 0),
        total_amount=float(r.total_amount or 0),
        status=r.status or "draft",
        version=int(r.version or 1),
        generated_by=r.generated_by,
        created_at=r.created_at.isoformat() if r.created_at else None,
        updated_at=r.updated_at.isoformat() if r.updated_at else None,
    )


def _to_template_response(t) -> TemplateResponse:
    variables: list[str] = []
    if t.variables:
        try:
            variables = json.loads(t.variables)
        except AppError:
            raise
        except Exception:
            variables = []
    return TemplateResponse(
        id=str(t.id),
        name=t.name,
        description=t.description or "",
        format=t.format or "markdown",
        is_builtin=bool(t.is_builtin),
        variables=variables,
        content=t.content or "",
        created_at=t.created_at.isoformat() if t.created_at else None,
    )


# ──────────────────────────────────────────────────────────
# 报告生成
# ──────────────────────────────────────────────────────────

async def _log_document_event(
    session: AsyncSession,
    request: Request,
    user: dict,
    *,
    action: str,
    report_id: object,
    project_id: object = None,
    status: str | None = None,
    via: str | None = None,
    extra: dict | None = None,
) -> None:
    """把**正式文书的一生**写进防篡改链（D5 V2 / 2026-10-25）。

    为什么必须在这里，而不是"日志里有就行"：D5 用一次真审计会话逐动作数链
    （`.superpowers/d5/verify/scratch/v2b-20261025-010157/out_v2b.txt`），
    22 个特权动作只有 3 行留痕（login / finding_reviewed / create），
    而报告的生成、定稿、归档、下载、删除**一个都没有**。这条链存在的唯一理由是
    "审计轨迹落库之后不能被悄悄改"，可产品对外承担责任的那份物件的一生，
    今天链上一个字都没有 —— 谁能生成一份文书又把它删掉，库里与链上都不留痕迹。

    写入与留痕**同一事务**（沿用 `finding_reviewed` 的口径）：拒绝把"业务成功了但痕迹没写上"
    这种形状留给运维去猜。删除也留痕：`Report` 是硬删，链上这一行是它存在过的唯一剩余证据。
    """
    await get_chain_logger().log(
        session,
        action=action,
        user_id=str(user.get("id") or ""),
        username=user.get("username"),
        resource=f"report:{report_id}",
        path=request.url.path,
        method=request.method,
        status_code=200,
        payload={
            "report_id": str(report_id),
            "project_id": str(project_id or ""),
            "status_after": status or "",
            "via": via or "",
            "actor": {"id": str(user.get("id") or ""), "username": user.get("username"),
                      "role": user.get("role")},
            **(extra or {}),
        },
    )


def _cache_idempotent_after_commit(
    session: AsyncSession,
    store: IdempotencyStore,
    cache_key: str,
    *,
    response: dict[str, Any],
    status_code: int = 200,
) -> None:
    """把"这个幂等键已完成"挂到**事务真的提交成功之后**，而不是写在正文里。

    存在理由（读码查出的假接受，不是推测）：本端点的提交发生在处理函数返回之后
    （`app/api/deps.py:54` 的 `async with db.transaction()`），所以原先那句
    `idem_store.finish(...)` 一执行，报告行**还没落地**就已经进了缓存。此后任何一步失败
    （收尾留痕、提交本身冲突）都会让外层回滚，而 `abort()` 只清 `_in_progress`、
    不撤下 `completed=True` 的条目（`app/core/resilience.py:214-217`）⇒ 同一个键再发一次
    会命中缓存，拿到一份**库里查无此行**的 200 响应（`generate_from_project` 的
    `if cached is not None and cached.completed: return ...` 那一条支路）。

    回滚那一支必须一起挂 `after_rollback` → `abort()`：`_in_progress` 没有 TTL，
    不然这个键会永久卡在"处理中"，之后的重试只拿得到 400。

    残留窗口照实说：提交与回调之间（毫秒级）同键并发仍会被 `_in_progress` 判成 409，
    这是"还在执行"的正确语义，不是缺陷；跨进程/重启的持久化不在本票范围（见幂等键调研）。
    """
    sync_session = session.sync_session

    def _on_commit(_session: Any) -> None:
        store.finish(cache_key, response=response, status_code=status_code)

    def _on_rollback(_session: Any) -> None:
        store.abort(cache_key)

    # `once=True` 而不是在回调里 `event.remove(...)`：后者会在 SQLAlchemy 正遍历
    # 监听器队列时改它，实测抛 `RuntimeError: deque mutated during iteration`（500）。
    event.listen(sync_session, "after_commit", _on_commit, once=True)
    event.listen(sync_session, "after_rollback", _on_rollback, once=True)


@router.post("/", summary="R46 生成报告")
async def generate_report(
    request: Request,
    body: GenerateReportRequest,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
    svc: ReportGenerationService = Depends(get_report_service),
):
    pid = to_uuid_str(body.project_id)
    # FIX2-1（评审 Important #5）：门禁的判据是"**本项目**的高危结论复核了没有"，
    # 所以这个句柄必须先真的指向一个项目。过去这里拿调用方自报的 project_id 直接判门禁，
    # 而 `svc.generate_report()` 不查项目是否存在（`from-project` 那条查），于是
    # `project_id="PROJ-71e7b4"` 这种库里没有的句柄能拿到 200 草稿、再 200 定稿，
    # 同一个库里被拦着的真项目等于没有门禁（评审 [proved]）。
    # 这件事只在 SQLite 上成立：`reports.project_id` 的 ForeignKey 在 PG 上会直接拒掉，
    # 而 `app/infrastructure/database.py:52-82` 的连接 PRAGMA 清单里没有
    # `foreign_keys=ON`，所以那份 FK 今天在整个 schema 里都是装饰（docs/KNOWN_GAPS.md N54）。
    # 顺序也必须是"先认项目、再过门禁、最后写行"：拒绝不许留下任何报告行。
    project_row = (await session.execute(
        select(Project).where(Project.id == pid)
    )).scalar_one_or_none()
    if project_row is None:
        raise not_found("项目", body.project_id)
    # 门禁（完成定义 #6 / R2）：这个请求体带 project_id，所以它也在正式报告路径里，
    # 结论未经人工复核就不能出文书。底稿类文书不在本模块，不受影响。
    await assert_reportable_traced(session, project_id=pid, user=user, request=request)
    report = await svc.generate_report(
        session,
        project_id=pid,
        project_name=body.project_name,
        issues=body.issue_dicts,
        total_amount=body.total_amount,
        risk_level=body.risk_level,
        summary=body.summary,
        workpaper_conclusion=body.workpaper_conclusion,
        audit_period=body.audit_period,
        template_id=to_uuid_str(body.template_id) if body.template_id else None,
        format=body.format,
        title=body.title,
        generated_by=to_uuid_str(user["id"]) if user.get("id") else None,
        # G1：这条路径的正文 100% 是调用方打字进来的，纸面上必须这么说；
        # 分析来源与截断这里无从得知，所以是 未知（不是"否"）。
        gate_state=_GATE_STATE_PASSED,
        item_origin=(
            "调用方在请求体 issues 里自报的文本（已过 ReportIssueItem 契约："
            "必须有 issue 文本、severity 必须落在唯一词表里并被收成 canonical token；"
            "但注意这些条目**不来自 evidences/work_papers，也没有对应的 audit_findings 行**，"
            "所以门禁看不见它们）"
        ),
    )
    await _log_document_event(
        session, request, user, action="report_generated", report_id=report.id,
        project_id=pid, status=report.status, via="manual",
    )
    return api_success(data=_to_report_response(report).model_dump())


@router.post("/from-project/{project_id}", summary="R47 从项目自动生成")
async def generate_from_project(
    request: Request,
    project_id: str,
    format: str = Query("markdown", pattern="^(markdown|html|json)$"),
    template_id: str | None = Query(None),
    idempotency_key: str | None = Query(
        None, max_length=128,
        description="R103 幂等键 - 相同键的请求只产生一份报告",
    ),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
    svc: ReportGenerationService = Depends(get_report_service),
):
    """从项目自动汇总 evidence + workpaper,生成报告。

    R103 幂等性: 若传入 idempotency_key,相同键的重复请求将返回同一份报告。
    R188 实时进度: 通过 SSE 推送任务进度(订阅 task:{id} 频道)。
    Phase 1 Task 5: 本项目有未复核的 high 结论时返回 409,不生成报告。
    """
    pid = to_uuid_str(project_id)
    user_id = user.get("id", "")
    task_id = f"report-{project_id[:8]}-{uuid.uuid4().hex[:8]}"

    # R103: 幂等键检查
    idem_store = get_idempotency_store()
    cache_key: str | None = None
    if idempotency_key:
        cache_key = make_idempotency_key(
            "report_v2.from_project",
            user.get("id", ""),
            project_id,
            format,
            template_id or "",
            idempotency_key,
        )
        try:
            cached = idem_store.start(cache_key)
        except ValueError:
            raise bad_request("该幂等键正在处理中,请稍后重试")
        if cached is not None and cached.completed:
            logger.info(
                "R103 幂等命中: key=%s report_id=%s",
                idempotency_key, cached.response.get("id"),
            )
            return api_success(
                data=cached.response,
                meta={"idempotent": True, "idempotency_key": idempotency_key},
            )

    # R188: 报告进度跟踪
    tracker = TaskProgressTracker(task_id=task_id, user_id=user_id, total_steps=4)

    try:
        # 步骤 1: 加载项目
        await tracker.update(1, "加载项目数据")
        project_row = (await session.execute(
            select(Project).where(Project.id == pid)
        )).scalar_one_or_none()
        if not project_row:
            if cache_key:
                idem_store.abort(cache_key)
            raise not_found("项目", project_id)

        # 门禁（Phase 1 Task 5 / 完成定义 #6）：本项目存在未复核的 high 结论时，
        # 自动生成的正式报告直接 409，一条报告都不落。
        # 放在项目存在性检查之后：项目不存在应当说"项目不存在"（404），
        # 而不是把审计员引到"结论没复核"上去。
        # 放在汇总与生成之前：门禁失败要先把幂等预留释放掉，否则同一个
        # idempotency_key 会一直卡在"处理中"，复核完之后带同一个键重试只能拿到 400。
        try:
            await assert_reportable_traced(session, project_id=pid, user=user, request=request)
        except AppError:
            if cache_key:
                idem_store.abort(cache_key)
            raise

        # 步骤 2: 汇总证据
        await tracker.update(2, "汇总证据材料")
        from app.infrastructure.models import Evidence
        ev_rows = (await session.execute(
            select(Evidence).where(Evidence.project_id == pid).order_by(Evidence.created_at.desc())
        )).scalars().all()
        evidences = [
            {
                "id": str(e.id),
                "issue": e.issue,
                # severity 必须带上：FIX2-7 在服务侧立的是"有 severity 就必须用 severity"，
                # 而这一支投影以前没有这个键 ⇒ 服务侧永远拿空值，退回
                # `_severity_from_status`（它自己的 docstring 说"永远不可能推出 high"），
                # 于是 from-project 这条主路径上 high_severity_count 结构恒为 0，
                # 同一页正文却印着证据的真实级别。回归见 tests/test_report_severity_projection.py。
                "severity": e.severity,
                "amount": e.amount or 0,
                "regulation_basis": e.regulation_basis or "",
                "status": e.status,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in ev_rows
        ]

        # 步骤 3: 汇总工作底稿
        await tracker.update(3, "汇总工作底稿")
        from app.infrastructure.models import WorkPaper
        wp_rows = (await session.execute(
            select(WorkPaper).where(WorkPaper.project_id == pid).order_by(WorkPaper.updated_at.desc())
        )).scalars().all()
        workpapers = [
            {
                "id": str(w.id),
                "conclusion": w.conclusion or "",
                "findings": w.findings or "[]",
                # G1：底稿状态要被印出来（被驳回的底稿结论与已批准的印成同一个样子，
                # 是终审 §(C) 点名的形状）。汇总仍然不按状态过滤，这里只是不再隐瞒。
                "status": w.status,
            }
            for w in wp_rows
        ]

        # 步骤 4: 生成报告
        await tracker.update(4, "生成报告内容")
        report = await svc.generate_from_project(
            session,
            project_id=pid,
            project_name=project_row.name,
            evidences=evidences,
            workpapers=workpapers,
            format=format,
            template_id=to_uuid_str(template_id) if template_id else None,
            generated_by=to_uuid_str(user["id"]) if user.get("id") else None,
            # G1：这条路手里没有"一次分析"的结果（截断与否在库里没有列可查，§(A) 断点 1），
            # 所以 analysis_provenance 不传 → 纸上印 未知；门禁状态与正文来源必须印得出来。
            gate_state=_GATE_STATE_PASSED,
        )
        resp = _to_report_response(report).model_dump()
        resp["task_id"] = task_id
        # R103: 缓存结果 —— 但要等这一笔事务提交成功之后（理由见 `_cache_idempotent_after_commit`）
        if cache_key:
            _cache_idempotent_after_commit(session, idem_store, cache_key, response=resp)
        # R188: 任务完成推送
        await tracker.complete({"report_id": resp.get("id"), "task_id": task_id})
        await _log_document_event(
            session, request, user, action="report_generated", report_id=resp.get("id"),
            project_id=pid, status=str(resp.get("status") or ""), via="from-project",
        )
        return api_success(
            data=resp,
            meta={"idempotent": False, "idempotency_key": idempotency_key, "task_id": task_id} if idempotency_key else {"task_id": task_id},
        )
    except AppError:
        raise
    except Exception as e:
        if cache_key:
            idem_store.abort(cache_key)
        await tracker.fail(str(e))
        raise


# ──────────────────────────────────────────────────────────
# 模板管理
# ──────────────────────────────────────────────────────────

@router.get("/templates", summary="R51 列出模板")
async def list_templates(
    request: Request,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    svc: ReportGenerationService = Depends(get_report_service),
):
    """列出所有报告模板(内置 + 自定义)。"""
    await svc.ensure_builtin_templates(session)
    templates = await svc.list_templates(session)
    return api_success(data={
        "items": [_to_template_response(t).model_dump() for t in templates],
        "total": len(templates),
    })


@router.post("/templates", summary="R52 创建模板")
async def create_template(
    request: Request,
    body: CreateTemplateRequest,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """创建自定义报告模板。"""
    from app.infrastructure.models import ReportTemplate
    existing = (await session.execute(
        select(ReportTemplate).where(ReportTemplate.name == body.name)
    )).scalar_one_or_none()
    if existing:
        raise bad_request("模板名称已存在")
    tpl = ReportTemplate(
        id=str(uuid.uuid4()),
        name=body.name,
        description=body.description,
        format=body.format,
        content=body.content,
        variables=json.dumps(body.variables, ensure_ascii=False),
        is_builtin=False,
    )
    session.add(tpl)
    await session.flush()
    return api_success(data=_to_template_response(tpl).model_dump())


@router.post("/templates/{template_id}/preview", summary="R53 模板预览")
async def preview_template(
    request: Request,
    template_id: str,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    svc: ReportGenerationService = Depends(get_report_service),
):
    """用示例数据预览模板渲染结果。"""
    tpl = await svc.get_template(session, template_id)
    if not tpl:
        raise not_found("模板", template_id)

    # 构造示例变量
    sample = {
        "title": "示例项目审计报告",
        "project_name": "示例项目",
        "summary": "本次审计识别 5 个问题,涉及金额 300 万元。",
        "issues": [
            {"issue": "超概算", "severity": "high", "amount": "1,000,000.00", "regulation_basis": "《政府投资条例》", "description": "实际支出超概算"},
            {"issue": "往来款长期挂账", "severity": "medium", "amount": "500,000.00", "regulation_basis": "《企业会计准则》", "description": "往来款挂账超 2 年"},
        ],
        "issues_count": 2,
        "total_amount": "1,500,000.00",
        "risk_level": "high",
        "conclusion": "建议被审计单位重视并限期整改。",
        "audit_period": "2024 年度",
    }

    # 替换 {{var}}
    def _replace(m):
        path = m.group(1)
        cur: Any = sample
        for part in path.split("."):
            if isinstance(cur, dict):
                cur = cur.get(part, m.group(0))
            else:
                return m.group(0)
        return str(cur) if cur is not None else ""
    rendered = re.sub(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_.\[\] \|]*)\s*\}\}", _replace, tpl.content)

    return api_success(data={
        "template_id": template_id,
        "template_name": tpl.name,
        "format": tpl.format,
        "content": rendered,
        "byte_size": len(rendered.encode("utf-8")),
    })


# ──────────────────────────────────────────────────────────
# 报告 CRUD
# ──────────────────────────────────────────────────────────

@router.get("/", summary="列出报告")
async def list_reports(
    request: Request,
    project_id: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    svc: ReportGenerationService = Depends(get_report_service),
):
    """列出报告(可按项目过滤)。"""
    items, total = await svc.list_reports(
        session,
        project_id=to_uuid_str(project_id) if project_id else None,
        limit=page_size,
        offset=(page - 1) * page_size,
    )
    return api_success(data={
        "items": [_to_report_response(r).model_dump() for r in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    })


@router.get("/{report_id}", summary="获取报告")
async def get_report(
    request: Request,
    report_id: uuid.UUID,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    svc: ReportGenerationService = Depends(get_report_service),
):
    """获取报告详情(包含 content)。"""
    r = await svc.get_report(session, report_id)
    if not r:
        raise not_found("报告", report_id)
    data = _to_report_response(r).model_dump()
    data["content"] = r.content or ""
    return api_success(data=data)


@router.get("/{report_id}/download", summary="R50 下载报告")
async def download_report(
    request: Request,
    report_id: uuid.UUID,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    svc: ReportGenerationService = Depends(get_report_service),
):
    """下载报告(原始内容,Content-Disposition 触发浏览器下载)。"""
    r = await svc.get_report(session, report_id)
    if not r:
        raise not_found("报告", report_id)
    fmt = (r.format or "markdown").lower()
    media_types = {
        "markdown": "text/markdown; charset=utf-8",
        "html": "text/html; charset=utf-8",
        "json": "application/json; charset=utf-8",
    }
    extensions = {"markdown": "md", "html": "html", "json": "json"}
    safe_title = re.sub(r"[^\w\-\u4e00-\u9fff]+", "_", r.title)[:80]
    filename = f"{safe_title}.{extensions.get(fmt, 'md')}"
    # R56 修复: 中文文件名用 RFC 5987 编码(latin-1 header 不支持中文)
    from urllib.parse import quote
    quoted = quote(filename, safe="")
    # 下载是**读**，这个端点注的是只读 `get_db`，蹭不上请求事务 —— 所以走 D1-B 那扇
    # 独立短事务的门；它绝不抛，写不上就响亮 error + False，不许把一次成功下载变成 500。
    await record_standalone_event(
        action="report_downloaded",
        status_code=200,
        reason="delivered",
        user_id=str(user.get("id") or ""),
        username=user.get("username"),
        resource=f"report:{report_id}",
        path=request.url.path,
        method=request.method,
        payload={
            "report_id": str(report_id),
            "format": fmt,
            "byte_size": len((r.content or "").encode("utf-8")),
            "actor": {"id": str(user.get("id") or ""), "username": user.get("username"),
                      "role": user.get("role")},
        },
    )
    return Response(
        content=r.content or "",
        media_type=media_types.get(fmt, "text/plain; charset=utf-8"),
        headers={
            "Content-Disposition": (
                f"attachment; filename=report.{extensions.get(fmt, 'md')}; "
                f"filename*=UTF-8''{quoted}"
            ),
            "Content-Length": str(len((r.content or "").encode("utf-8"))),
        },
    )


@router.post("/{report_id}/finalize", summary="R48 定稿")
async def finalize_report(
    request: Request,
    report_id: uuid.UUID,
    user: dict = Depends(require_action(Resource.REPORT, Action.APPROVE)),
    session: AsyncSession = Depends(get_db_transaction),
    svc: ReportGenerationService = Depends(get_report_service),
):
    """报告定稿(draft → final)。

    定稿就是草稿变成对外文书的那一刻，所以这里必须再判一次门禁（R2）：
    报告可能在结论被复核之前就已生成，而库里也可能在那之后追加新的高危结论，
    只拦生成路径会留下这条时间窗。
    报告没有项目归属（project_id 为空）时不设门禁：结论按项目句柄归档，
    没有句柄就无从判断，不能因为"查不到"而拦住一份本来合法的定稿。

    授权（FIX2-2 / 评审 Important #6）：`require_action(Resource.REPORT, Action.APPROVE)`
    = {reviewer, admin, superadmin}（`app/core/permissions.py:78`，这一档在矩阵里本来就有，
    本轮之前 0 处引用）。**不是** `get_current_user`：被门禁拦住的那个动作，本身
    不该是"登录了就能做"的。次序是 FastAPI 依赖先行，所以无权角色拿到 403 而不是
    409 —— 它连"这个项目有没有未复核高危结论"都探不出来。三条如实的局限：
    (a) `reviewer` 今天没有授予入口（`register` 硬编码 `role=user`，也没有成员管理端点），
        所以这一档实际生效的是 {admin, superadmin}（N51）；
    (b) `admin/superadmin` 在 `has_permission()` 里短路放行，产出者批准自己的产出
        没有被禁止（同一处 N51）；
    (c) `auditor` 能建报告（`(REPORT, CREATE)`）却不能定稿 —— 这不是本轮新加的分离，
        矩阵里 (WORKPAPER, APPROVE)/(PROJECT, APPROVE) 与修复轮 1 的 (DATA, APPROVE)
        本来就是同一个口径，本轮只是让 `(REPORT, APPROVE)` 这行开始真的生效。
    相邻的 `POST /{report_id}/archive`（归档）本轮**没有**收紧，仍只要求登录 ——
    裁定点名的是"定稿即发出文书"这一步，归档是文书发出之后的事，改动它属于另一次
    授权决策（记在 N51）。
    """
    existing = await svc.get_report(session, str(report_id))
    if not existing:
        raise not_found("报告", report_id)
    report_project_id = str(existing.project_id or "").strip()
    if report_project_id:
        await assert_reportable_traced(
            session, project_id=report_project_id, user=user, request=request
        )
    r = await svc.finalize_report(session, report_id)
    if not r:
        raise not_found("报告", report_id)
    await _log_document_event(
        session, request, user, action="report_finalized", report_id=r.id,
        project_id=r.project_id, status=r.status,
    )
    return api_success(data=_to_report_response(r).model_dump())


@router.post("/{report_id}/archive", summary="R49 归档")
async def archive_report(
    request: Request,
    report_id: uuid.UUID,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
    svc: ReportGenerationService = Depends(get_report_service),
):
    """报告归档(final → archived)。"""
    r = await svc.archive_report(session, report_id)
    if not r:
        raise not_found("报告", report_id)
    await _log_document_event(
        session, request, user, action="report_archived", report_id=r.id,
        project_id=r.project_id, status=r.status,
    )
    return api_success(data=_to_report_response(r).model_dump())


@router.delete("/{report_id}", summary="删除报告")
async def delete_report(
    request: Request,
    report_id: uuid.UUID,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
    svc: ReportGenerationService = Depends(get_report_service),
):
    """删除报告。

    留痕必须**比被删的那一行活得久**：`Report` 是硬删，链上这一行是它存在过的唯一证据，
    所以可指认的字段必须在删除**之前**读出来放进 payload（只有 id 的留痕等于没留 ——
    一年后没人知道那个 uuid 是哪份文书、属于哪个项目）。
    """
    victim = await svc.get_report(session, str(report_id))
    if victim is None:
        raise not_found("报告", report_id)
    snapshot = {
        "title": str(victim.title or ""),
        "project_id": str(victim.project_id or ""),
        "format": str(victim.format or ""),
        "status_before_delete": str(victim.status or ""),
        "byte_size": int(victim.byte_size or 0),
        "version": int(victim.version or 0),
    }
    ok = await svc.delete_report(session, report_id)
    if not ok:
        raise not_found("报告", report_id)
    await _log_document_event(
        session, request, user, action="report_deleted", report_id=report_id,
        project_id=snapshot["project_id"], status="deleted", extra=snapshot,
    )
    return api_success(data={"deleted": True, "id": report_id})
