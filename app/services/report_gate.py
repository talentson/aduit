"""正式报告门禁（Phase 1 Task 5，修复轮 1 补齐钥匙）。

性质：AI 或规则引擎给出的**高危结论**，未经人工复核，不能被印成对外正式文书。
凭据是 Task 3 落库的 `audit_findings.reviewed`（连同修复轮 FIX-1 加的
`reviewed_by` / `reviewed_at`）。产品里唯一**能同时置真这两位的**路径是
`POST /api/v1/findings/{finding_id}/review`（`app/api/findings.py`），授权走权限矩阵的
`(Resource.DATA, Action.APPROVE)` = {reviewer, admin, superadmin} —— 刻意不含 `auditor`，
给出结论的人不能批准它被印成对外文书。模型与规则引擎都写不出"已复核"。

⚠️ 「只有端点写得出」这句在**仓库层面**不成立，D2 复微量到的反例是本仓自己的
`scripts/run_human_journey.py:997`：一条裸 SQL 把 `reviewed=1, reviewed_by='hush-seed'`
直接写进副本库，绕过了 403（那个"归属"根本不是一个账户）。所以门禁的口径不能只是
"读 `reviewed` 这一位" —— 那等于承认任何写得出这一位的路径都算批准。下面那句
"已复核 = `reviewed` 为真**且** `reviewed_by` 非空"就是为这个补的（NF-2）。
（评审 Critical #1 交付时这里还没有钥匙，只有 DBA 手写 UPDATE 这一条不在产品里的路；
FIX-1 之后钥匙才成为事实。`reviewed_by` 至今仍是无约束的自由文本列，没有指向 `users`
的外键 —— 那是 D5/Phase 2 的账，见 docs/KNOWN_GAPS.md N51 与本目录 D2 报告。）

设计口径（不要在这里悄悄加规则，加规则要改规格）：

* 判断维度是 `project_id` + "这一行的严重度属于高危那一组" + **两位**凭据
  （`reviewed` 为真**且** `reviewed_by` 非空），并且**只数结论行**
  （`kind NOT IN ENVELOPE_KINDS`，见 FIX-4 那一段）。
  ⚠️ 第二位是 D2 复审 NF-2 补的，它改的是 N51 里那句"判断维度只有 `project_id` +
  高危 + `reviewed`"—— 那条**规格文本**的修订要写进 docs/KNOWN_GAPS.md，而该文件
  此刻有并发会话的未提交改动（R-H9），所以本轮只把口径落进代码与用例，入册待解冻。
  补这一位不算"臆造阻断条件"（R4 禁止的那种）：产品自己写不出"批了但没人"的行，
  门禁承认它只是把一个内部不可生成的状态当成放行凭据 —— 弱的那一边说了算。
  高危的取值集合是 `finding_service.HIGH_SEVERITY_VALUES`（`{high, 高, 重大, 严重}`，
  由那张唯一词表反查而来），**不是**字面量 `"high"`：写入方 `bid_collusion.py` 用的
  是中文，只比一个英文字面量会把最危险的一批整批放走（评审 Important #3）。
  `medium/low` 不拦，别的项目的未复核
  结论也不拦本项目的报告（按项目归档，与 `finding_service` 的 N42 语义一致）。
* `project_id` 为空白时**放行**：结论是按项目句柄归档的（`record_findings()` 拒绝空
  project_id，库里不可能存在挂在空键上的结论），报告若没有项目归属就无从判断，
  此时拦住一份本来合法的文书属于猜测，不是审计（R2）。
* 已知的两处**不做**（R4，实测口径见 docs/KNOWN_GAPS.md N51）：
  (i) 项目一条结论都没有时直接放行 —— "证据齐全"不是本门禁的判据；
  (ii) 底稿状态机 `draft → in_review → approved`（`app/api/workpapers.py:412-479`）
      不参与判断。计划文档的 Interfaces 行提了一句"消费底稿状态"，但 Step 3 的规格
      与 `完成定义` #6 都只写高危结论；在没有底稿覆盖率数据之前给真实用户在文书
      流水线上再加一道闸，属于本任务明确禁止的"臆造阻断条件"。
* 这条门禁判的是**结论表**，不是文书内容：报告正文汇总的是 `evidences` + `work_papers`，
  今天一行 `audit_findings` 都不会被印出来（N52）。所以它的语义是"有未复核高危结论的
  项目不能出正式文书"，不是"未复核的结论会被印出来"—— 两者要等结论真正接入报告体才合流。
* 来源标注（R6）：`source`/`llm_provider` 为 `mock` 的行今天**没有任何生产写入路径**
  （`app/api/bid_review.py` 的四处写入统一带 `_RULE_META`，其余调用点为 0；报告正文
  读的也是 `evidences`/`work_papers`，不读 `audit_findings`），因此这里不写不可达分支，
  该后续项记在 docs/KNOWN_GAPS.md N52。
"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import conflict
from app.infrastructure.audit_models import AuditFinding
from app.services.finding_service import ENVELOPE_KINDS, HIGH_SEVERITY_VALUES


async def assert_reportable(session: AsyncSession, *, project_id: str) -> None:
    """正式报告前置条件：本项目所有 high 结论必须已被人工复核。

    AI/规则给出的结论不能未经人工确认就进入对外文书。

    高危的取值集合来自 `finding_service.SEVERITY_ALIASES`（`HIGH_SEVERITY_VALUES`），
    不是字面量 `"high"` —— 本仓库唯一的真实写入方 `bid_collusion.py` 给的是中文
    （重大/重要/一般），只比 `"high"` 会把危险的那批整批放走（评审 Important #3，
    已 [proved]）。写入侧同时也按那张表归一，所以库里新行永远是英文 token；
    这里仍按整组字面量反查，是为了照顾归一化之前就已存在的行。

    数的行**只有结论行**（评审 Important #4 / FIX-4）：`kind in ENVELOPE_KINDS`
    的那些行是一次检测/筛查的**元数据信封**（写入方 `app/api/bid_review.py:144-186`
    的 `_store_detection_run()`，severity 由 `summary.risk_level` 经
    `_RISK_LEVEL_TO_SEVERITY`（:95、:110）折算），Task 3 就判定它们"不是审计结论"，
    `GET /api/v1/findings` 默认把它们排除在外（`app/api/findings.py` 的
    `ENVELOPE_KINDS` 口径）。
    原先门禁把它们一起算，于是出现最糟的组合：一个项目可以被**零条真实结论**拦住，
    而被告知"去复核"的那个人在他能看到的结论列表里根本找不到拦住他的东西。
    信封仍然是信封（读取路径不变），只是不再具有拦文书的权力。
    """
    total, reviewed, unattributed = (await session.execute(
        select(
            func.count(),
            # 「已复核」的凭据是**两位**：这一位被标了真，而且有人署了名（D2 复审 NF-2）。
            # 只数 `reviewed` 会放行一个没有主语的事实 —— 而产品里唯一那条复核端点
            # 从来写不出"批了但没人"的行（`app/api/findings.py`：拿不到 actor ID 就 409），
            # 所以这里的弱口径不是兼容老数据，是比写入方更松。老行由端点补齐归因，
            # 补齐之前它拦住文书并说清楚拦的是哪一条（`high_unattributed`）。
            func.count().filter(
                AuditFinding.reviewed.is_(True),
                AuditFinding.reviewed_by.is_not(None),
                AuditFinding.reviewed_by != "",
            ),
            # 同一批行里"标了已复核但没有主语"的那部分：单独数出来，否则被拦的人
            # 在界面上看到一条『已复核』却被告知『未经复核』，能想到的出路只有删掉重来
            # —— 那正是 N43 的无痕删除路径。
            func.count().filter(
                AuditFinding.reviewed.is_(True),
                (AuditFinding.reviewed_by.is_(None)) | (AuditFinding.reviewed_by == ""),
            ),
        ).where(
            AuditFinding.project_id == project_id,
            AuditFinding.severity.in_(tuple(sorted(HIGH_SEVERITY_VALUES))),
            AuditFinding.kind.not_in(tuple(sorted(ENVELOPE_KINDS))),
        )
    )).one()
    if total and reviewed < total:
        message = f"存在 {total - reviewed} 条高危结论未经复核，不能生成正式报告"
        if unattributed:
            # 拦下来的原因分两种，出路不同：没批的是"去复核"，批了但没主语的是"换个有权的人补归属"。
            # 不分开说，被拦的人会去删那条界面上显示"已复核"的结论（N43 的无痕删除路径）。
            message += f"（其中 {unattributed} 条已标记复核但无人归属，需由另一名有权主体重新复核以补齐归因）"
        raise conflict(
            message,
            details={
                "high_total": total,
                "high_reviewed": reviewed,
                "high_unattributed": unattributed,
                "reviewed_credential": "reviewed 为真且 reviewed_by 非空：无人归属的批准不算已复核",
                # 409 必须能自证"我数的是哪些行"：否则被拦的人只会去 `/api/v1/findings`
                # 找一个默认列表里根本不存在的东西（信封行），把门禁当成 bug 而去删结论
                # —— 那正是 N43 的无痕删除路径。口径的唯一来源是 finding_service.ENVELOPE_KINDS。
                "counted_kinds": "除信封行以外的全部结论行",
                "excluded_kinds": sorted(ENVELOPE_KINDS),
                "excluded_kinds_note": (
                    "这些 kind 是一次运行/记录的元数据信封（detection_run 等），"
                    "按 Task 3 的口径不是审计结论，/api/v1/findings 默认也不返回它们；"
                    "要让门禁为它们停下必须显式改成结论行"
                ),
                "counted_severity_values": sorted(HIGH_SEVERITY_VALUES),
            },
        )


async def assert_reportable_traced(
    session: AsyncSession,
    *,
    project_id: str,
    user: dict | None = None,
    request: object = None,
) -> None:
    """门禁 + **拒绝留痕**：拦下来时先往链上写一条 `report_generation_blocked`，再把同一个异常抛回去。

    为什么需要这一层（D5 复审 N-R1-2）：`login_failed` 和自批 403 都已经在链上，唯独
    "有人试图把未复核的高危结论印成对外正式文书"这一条最该留痕的拒绝是**全无痕**的
    （复审 C2–C6 实测 0 行）。而 D1-B 立"拒绝也要有痕"这条门的理由恰恰是
    "有人试过推门"这件事本身要可取证 —— 声称了却只兑现一半，等于把最重的那次推门漏掉。

    为什么抛**原异常**而不是重建一个带 `trail` 的：409 的 `message`/`details` 是这套门禁
    对外的契约（`tests/test_report_approval_gate.py` 逐键钉着），一件附带事项（留痕）失败
    不该改写主结论的表达。所以只有在留痕**写不上**时才往 `exc.details` 里加一位
    `trail="degraded"` —— 那是 D5 第二轮定下的口径：写不上可以，静默不行。

    `request`/`user` 允许为空：留痕失败不该再叠一层故障，取不到就留空，
    而不是把一次正常拒绝升级成 500。
    """
    from app.core.exceptions import AppError
    from app.services.chain_audit import record_standalone_event  # 局部导入，避开 core↔services 成环

    try:
        await assert_reportable(session, project_id=project_id)
    except AppError as exc:
        written = await record_standalone_event(
            action="report_generation_blocked",
            status_code=int(exc.status_code or 409),
            reason="report_gate",
            user_id=str((user or {}).get("id") or "") or None,
            username=(user or {}).get("username"),
            resource="report",
            path=str(getattr(getattr(request, "url", None), "path", "") or ""),
            method=str(getattr(request, "method", "") or ""),
            payload={
                "project_id": project_id,
                "gate_message": exc.message,
                "gate_details": dict(exc.details or {}),
                "trail_required": True,
            },
        )
        if not written:
            exc.details = {**(exc.details or {}), "trail": "degraded"}
        raise
