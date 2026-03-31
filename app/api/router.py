# API路由整合管理

from fastapi import APIRouter
from app.api import (
    ai_assistant,
    auditwen_api,
    backup_restore,
    bank_flow_api,
    bid_review_api,
    data_collection,
    dl_api,
    document_generator,
    enhanced_ai,
    financial_query,
    forensics,
    health_check,
    importer,
    knowledge,
    monetization,
    secure_upload,
    self_learning,
    training_data,
    web_search,
    weknora_api,
    working_paper,
)
from app.api.endpoints import audit, enhanced_audit, optimization, assistant, dashboard
from app.api.v1.router import api_v1_router

# 创建主路由
api_router = APIRouter()

# 注册AI相关路由
api_router.include_router(ai_assistant.router)
api_router.include_router(auditwen_api.router)
api_router.include_router(backup_restore.router)
api_router.include_router(bank_flow_api.router)
api_router.include_router(bid_review_api.router)
api_router.include_router(data_collection.router)
api_router.include_router(dl_api.router, prefix="/dl", tags=["深度学习"])
api_router.include_router(document_generator.router)
api_router.include_router(enhanced_ai.router)
api_router.include_router(enhanced_audit.router)
api_router.include_router(financial_query.router)
api_router.include_router(forensics.router)
api_router.include_router(importer.router)
api_router.include_router(knowledge.router)
api_router.include_router(monetization.router)
api_router.include_router(optimization.router)
api_router.include_router(secure_upload.router, tags=["安全上传"])
api_router.include_router(self_learning.router)
api_router.include_router(training_data.router)
api_router.include_router(web_search.router)
api_router.include_router(weknora_api.router)
api_router.include_router(working_paper.router)

# 注册审计分析端点
api_router.include_router(audit.router)

# 注册统一助手端点
api_router.include_router(assistant.router)

# 注册可视化仪表盘端点
api_router.include_router(dashboard.router)

# 注册v1路由
api_router.include_router(api_v1_router, prefix="/api/v1")
