"""报告域查表（重构批 3 第八刀）：把 `app/api/report_v2.py` 里三条 `session.execute` 挪出路由层。

这一刀的形状比第七刀（`user_lookup`）简单：三条查询分属三种语义，**没有一份是重复的**，
所以它不是"消灭复制粘贴"，而是把"怎么问库"与"怎么处置结果"分开摆——
改之前这两件事挤在同两个端点的 60 行里，任何一次"顺手加个过滤条件"都会同时改到
404 的触发时机。

项目行那一条（`select(Project).where(Project.id == pid)`）不在这里：它被
`report_v2` 与 `bid_review` 共用，落在 `app/services/project_lookup.py`。

**留在这里的只有"怎么问库"**：

- 过滤谓词（`project_id == pid` / `name == name`）；
- 排序（证据按 `created_at` 倒序、底稿按 `updated_at` 倒序）——它决定正文里的行序，
  两个端点共用同一份顺序，不该各写一遍；
- 取不到时返回 `None`，**不抛**。

**一律留在 API 层，不许往下搬**：

- 状态码与文案：`from-project` 那条要在 404 之前 `idem_store.abort(cache_key)`
  释放幂等预留——那半步和本模块无关；
- 投影：`{"severity": e.severity, ...}` 这类把 ORM 行摊成正文入参的字典（含 G1 的
  `status` 必须进正文那一条），改这里会让"正文印什么"跟着查询层走；
- 门禁：`assert_reportable_traced` 的调用时机（项目存在性之后、汇总之前）。

一件事说清楚，别把这一层读成"三条查询都被测到了"：`evidences_of_project` /
`workpapers_of_project` 的排序被 `tests/test_report_v2_faces.py` 的"底稿状态逐个印进正文"
与 `tests/test_report_severity_projection.py` 真库断言间接覆盖；`template_by_name`
的 `None` 一支被同文件的"重名 422 + 不落第二行"钉住。
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.models import Evidence, ReportTemplate, WorkPaper


async def evidences_of_project(session: AsyncSession, pid: object) -> list[Evidence]:
    """本项目全部证据，`created_at` 倒序。

    不按 `status` 过滤是有意的：正文汇总的是"这个项目有哪些证据"，
    过滤会把被驳回的证据从纸上抹掉；是否采用由服务层的正文口径决定。
    """
    rows = (
        await session.execute(
            select(Evidence)
            .where(Evidence.project_id == pid)
            .order_by(Evidence.created_at.desc())
        )
    ).scalars()
    return list(rows.all())


async def workpapers_of_project(session: AsyncSession, pid: object) -> list[WorkPaper]:
    """本项目全部底稿，`updated_at` 倒序。

    同样不按 `status` 过滤：被驳回的底稿结论要照样印进正文（G1），
    只是投影里多一个 `status` 键让读者看得见差别。
    """
    rows = (
        await session.execute(
            select(WorkPaper)
            .where(WorkPaper.project_id == pid)
            .order_by(WorkPaper.updated_at.desc())
        )
    ).scalars()
    return list(rows.all())


async def template_by_name(session: AsyncSession, name: str) -> ReportTemplate | None:
    """按名称精确取模板，取不到返回 `None`（不抛）。

    重名的处置留在端点：它今天落成 **422**（`bad_request` 在 `app/core/errors.py` 的映射），
    与 docstring 里"400"的说法不符——以判据实测的为准，改状态码是另一票。
    """
    return (
        await session.execute(select(ReportTemplate).where(ReportTemplate.name == name))
    ).scalar_one_or_none()


__all__ = [
    "evidences_of_project",
    "template_by_name",
    "workpapers_of_project",
]
