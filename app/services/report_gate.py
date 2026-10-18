"""正式报告门禁（Phase 1 Task 5）。

性质：AI 或规则引擎给出的**高危结论**，未经人工复核，不能被印成对外正式文书。
凭据是 Task 3 落库的 `audit_findings.reviewed` —— 这一列只有人工复核流程会置真，
模型自己写不出"已复核"。

设计口径（不要在这里悄悄加规则，加规则要改规格）：

* 判断维度只有 `project_id + severity='high'`。`medium/low` 不拦，别的项目的未复核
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


async def assert_reportable(session: AsyncSession, *, project_id: str) -> None:
    """正式报告前置条件：本项目所有 high 结论必须已被人工复核。

    AI/规则给出的结论不能未经人工确认就进入对外文书。
    """
    total, reviewed = (await session.execute(
        select(
            func.count(),
            func.count().filter(AuditFinding.reviewed.is_(True)),
        ).where(AuditFinding.project_id == project_id, AuditFinding.severity == "high")
    )).one()
    if total and reviewed < total:
        raise conflict(
            f"存在 {total - reviewed} 条高危结论未经复核，不能生成正式报告",
            details={"high_total": total, "high_reviewed": reviewed},
        )
