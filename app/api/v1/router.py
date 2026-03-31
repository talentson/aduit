# API v1 路由管理
# v5.1.0: 统一路由结构

from fastapi import APIRouter
from app.api.v1.endpoints import (
    ai_assistant,
    audit,
    bank_flow,
    data_collection,
    document,
    evidence,
    evidence_chain,
    forensics,
    knowledge,
    knowledge_graph,
    rectification,
    report,
    working_paper,
    system,
    settings,
    dashboard
)
from app.api.ai import router as ai_router

# 创建v1路由
api_v1_router = APIRouter()

# ==================== 业务模块路由 ====================

# 知识库管理
api_v1_router.include_router(knowledge.router, prefix="/knowledge", tags=["Knowledge"])

# 知识图谱管理
api_v1_router.include_router(knowledge_graph.router, prefix="/graph", tags=["Knowledge Graph"])

# 审计分析
api_v1_router.include_router(audit.router, prefix="/audit", tags=["Audit"])

# 文档与文书
api_v1_router.include_router(document.router, prefix="/document", tags=["Document"])
api_v1_router.include_router(working_paper.router, prefix="/working-paper", tags=["Working Paper"])

# 证据表单
api_v1_router.include_router(evidence.router, prefix="/evidence", tags=["Evidence"])

# 证据链追溯
api_v1_router.include_router(evidence_chain.router, prefix="/evidence-chain", tags=["Evidence Chain"])

# 审计报告 (P1-5: REST路径规范 - 移除 /audit/ 前缀)
api_v1_router.include_router(report.router, prefix="/reports", tags=["Report"])

# AI助手
api_v1_router.include_router(ai_assistant.router, prefix="/ai-assistant", tags=["AI Assistant"])

# AuditWen AI模块 (基于2410.10873v1论文)
api_v1_router.include_router(ai_router, prefix="/ai", tags=["Audit AI"])

# 银行流水分析
api_v1_router.include_router(bank_flow.router, prefix="/bank-flow", tags=["Bank Flow"])

# 数据采集
api_v1_router.include_router(data_collection.router, prefix="/data-collection", tags=["Data Collection"])

# 审计取证
api_v1_router.include_router(forensics.router, prefix="/forensics", tags=["Forensics"])

# 整改跟踪
api_v1_router.include_router(rectification.router)

# ==================== 系统管理路由 ====================

# 系统管理(健康检查、监控、配置)
api_v1_router.include_router(system.router, prefix="/system", tags=["System"])

# 用户设置(个人资料、通知、系统配置)
api_v1_router.include_router(settings.router, prefix="/settings", tags=["Settings"])

# 仪表盘(可视化统计)
api_v1_router.include_router(dashboard.router, tags=["Dashboard"])
