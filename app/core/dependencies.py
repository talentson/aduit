from app.api.deps import (
    get_current_user,
    get_current_active_user,
    get_current_admin_user,
    get_db,
    get_user_repository,
    get_user_service,
)

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession


def get_report_service():
    from app.services.report_service import ReportService
    from app.services.docx_report_generator import DocxReportGenerator
    from app.services.ai_optimization_service import AIOptimizationService
    from app.services.proofread_service import ProofreadService
    from app.services.review_service import ReviewService, NotificationService

    return ReportService(
        report_generator=DocxReportGenerator(),
        ai_optimization_service=AIOptimizationService(),
        proofread_service=ProofreadService(),
        review_service=ReviewService(),
        notification_service=NotificationService(),
    )


def get_project_service(db: AsyncSession = Depends(get_db)):
    from app.services.project_service import ProjectService
    from app.repositories.project_repository import ProjectRepository
    from app.services.notification_generator import NotificationGenerator

    return ProjectService(
        project_repo=ProjectRepository(db),
        notification_generator=NotificationGenerator(),
    )
