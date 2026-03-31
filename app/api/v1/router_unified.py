# API v1 统一路由管理
# v5.0.0: 重构后的统一路由结构

from fastapi import APIRouter
from app.api.v1.endpoints import (
    ai_assistant,
    audit,
    bank_flow,
    data_collection,
    document,
    evidence,
    forensics,
    knowledge,
    report,
    working_paper,
    system,
    settings,
    dashboard,
)

# 创建v1路由
api_v1_router = APIRouter()

# ==================== 核心业务模块 ====================

# 知识库管理
api_v1_router.include_router(knowledge.router, prefix="/knowledge", tags=["Knowledge"])

# 审计分析
api_v1_router.include_router(audit.router, prefix="/audit", tags=["Audit"])

# 文档与文书
api_v1_router.include_router(document.router, prefix="/document", tags=["Document"])
api_v1_router.include_router(working_paper.router, prefix="/working-paper", tags=["Working Paper"])

# 证据表单
api_v1_router.include_router(evidence.router, prefix="/evidence", tags=["Evidence"])

# 审计报告
api_v1_router.include_router(report.router, prefix="/audit/reports", tags=["Report"])

# AI助手
api_v1_router.include_router(ai_assistant.router, prefix="/ai", tags=["AI Assistant"])

# 银行流水分析
api_v1_router.include_router(bank_flow.router, prefix="/bank-flow", tags=["Bank Flow"])

# 数据采集
api_v1_router.include_router(data_collection.router, prefix="/data-collection", tags=["Data Collection"])

# 审计取证
api_v1_router.include_router(forensics.router, prefix="/forensics", tags=["Forensics"])

# ==================== 可视化与统计 ====================

# 仪表盘(新增)
api_v1_router.include_router(dashboard.router, tags=["Dashboard"])

# ==================== 系统管理 ====================

# 系统管理(健康检查、监控、配置)
api_v1_router.include_router(system.router, prefix="/system", tags=["System"])

# 用户设置(个人资料、通知、系统配置)
api_v1_router.include_router(settings.router, prefix="/settings", tags=["Settings"])
