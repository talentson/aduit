"""正式报告门禁（Phase 1 Task 5，修复轮 1 补齐钥匙）。

性质：AI 或规则引擎给出的**高危结论**，未经人工复核，不能被印成对外正式文书。
凭据是 Task 3 落库的 `audit_findings.reviewed`（连同修复轮 FIX-1 加的
`reviewed_by` / `reviewed_at`）。这一列**只由人工复核端点置真**：
`POST /api/v1/findings/{finding_id}/review`（`app/api/findings.py`），授权走权限矩阵的
`(Resource.DATA, Action.APPROVE)` = {reviewer, admin, superadmin} —— 刻意不含 `auditor`，
给出结论的人不能批准它被印成对外文书。模型与规则引擎都写不出"已复核"。
（评审 Critical #1 交付时这里还没有钥匙，只有 DBA 手写 UPDATE 这一条不在产品里的路；
FIX-1 之后本段才成为事实，不是许诺。）

设计口径（不要在这里悄悄加规则，加规则要改规格）：

* 判断维度只有 `project_id` + "这一行的严重度属于高危那一组" + `reviewed`，
  并且**只数结论行**（`kind NOT IN ENVELOPE_KINDS`，见 FIX-4 那一段）。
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
    total, reviewed = (await session.execute(
        select(
            func.count(),
            func.count().filter(AuditFinding.reviewed.is_(True)),
        ).where(
            AuditFinding.project_id == project_id,
            AuditFinding.severity.in_(tuple(sorted(HIGH_SEVERITY_VALUES))),
            AuditFinding.kind.not_in(tuple(sorted(ENVELOPE_KINDS))),
        )
    )).one()
    if total and reviewed < total:
        raise conflict(
            f"存在 {total - reviewed} 条高危结论未经复核，不能生成正式报告",
            details={
                "high_total": total,
                "high_reviewed": reviewed,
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
