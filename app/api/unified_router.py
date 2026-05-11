"""统一API路由注册器 - v5.1.0重构

将所有业务端点统一到单一注册入口,消除路由重复和路径冲突.
所有路由通过 api_gateway 挂载到 /api/v1 前缀下.
"""

from fastapi import APIRouter

# ==================== 核心业务模块 (v1/endpoints/) ====================

from app.api.v1.endpoints import (
    audit,
    bank_flow,
    data_collection,
    document,
    evidence,
    evidence_chain,
    forensics,
    knowledge,
    knowledge_graph,
    regulation_version,
    rectification,
    report,
    working_paper,
    system,
    settings,
    dashboard,
    case_category,
)
from app.api.v1.endpoints import ai_assistant as v1_ai_assistant

# ==================== AI模块路由 ====================

from app.api.ai.router import router as ai_router

# ==================== 可选模块 (安全导入) ====================

_optional_routers = []

try:
    from app.api import bid_review_api
    _optional_routers.append(("bid-review", bid_review_api.router))
except ImportError as exc:
    logger.warning(f"[api.unified_router] Unhandled ImportError: {exc}", exc_info=True)
    pass

try:
    from app.api import backup_restore
    _optional_routers.append(("backup-restore", backup_restore.router))
except ImportError as exc:
    logger.warning(f"[api.unified_router] Unhandled ImportError: {exc}", exc_info=True)
    pass

try:
    from app.api import web_search
    _optional_routers.append(("web-search", web_search.router))
except ImportError as exc:
    logger.warning(f"[api.unified_router] Unhandled ImportError: {exc}", exc_info=True)
    pass

try:
    from app.api import self_learning
    _optional_routers.append(("self-learning", self_learning.router))
except ImportError as exc:
    logger.warning(f"[api.unified_router] Unhandled ImportError: {exc}", exc_info=True)
    pass

try:
    from app.api import enhanced_ai
from app.core.logger import logger
# logger migrated to app.core.logger
    _optional_routers.append(("enhanced-ai", enhanced_ai.router))
except ImportError as exc:
    logger.warning(f"[api.unified_router] Unhandled ImportError: {exc}", exc_info=True)
    pass

# ==================== 创建统一路由 ====================

unified_api_router = APIRouter()

# 知识库管理
unified_api_router.include_router(
    knowledge.router, prefix="/knowledge", tags=["Knowledge"]
)

# 案例分类
unified_api_router.include_router(
    case_category.router, prefix="/case-categories", tags=["Case Categories"]
)

# 法规版本
unified_api_router.include_router(
    regulation_version.router, prefix="/regulations", tags=["Regulations"]
)

# 知识图谱
unified_api_router.include_router(
    knowledge_graph.router, prefix="/knowledge-graph", tags=["Knowledge Graph"]
)

# 审计分析
unified_api_router.include_router(
    audit.router, prefix="/audit", tags=["Audit"]
)

# 文档处理
unified_api_router.include_router(
    document.router, prefix="/documents", tags=["Documents"]
)

# 工作底稿
unified_api_router.include_router(
    working_paper.router, prefix="/working-papers", tags=["Working Papers"]
)

# 证据管理
unified_api_router.include_router(
    evidence.router, prefix="/evidence", tags=["Evidence"]
)

# 证据链追溯
unified_api_router.include_router(
    evidence_chain.router, prefix="/evidence-chains", tags=["Evidence Chains"]
)

# 审计报告
unified_api_router.include_router(
    report.router, prefix="/reports", tags=["Reports"]
)

# AI助手 (v1版本)
unified_api_router.include_router(
    v1_ai_assistant.router, prefix="/ai-assistant", tags=["AI Assistant"]
)

# Audit AI 模块 (NER, Legal, Issue, Report, Benchmark)
unified_api_router.include_router(
    ai_router, prefix="/ai", tags=["Audit AI"]
)

# 银行流水分析
unified_api_router.include_router(
    bank_flow.router, prefix="/bank-flows", tags=["Bank Flows"]
)

# 审计取证
unified_api_router.include_router(
    forensics.router, prefix="/forensics", tags=["Forensics"]
)

# 整改跟踪
unified_api_router.include_router(
    rectification.router, prefix="/rectifications", tags=["Rectifications"]
)

# 数据采集
unified_api_router.include_router(
    data_collection.router, prefix="/data-collection", tags=["Data Collection"]
)

# 系统管理(健康检查、监控、配置)
unified_api_router.include_router(
    system.router, prefix="/system", tags=["System"]
)

# 用户设置
unified_api_router.include_router(
    settings.router, prefix="/settings", tags=["Settings"]
)

# 仪表盘
unified_api_router.include_router(
    dashboard.router, prefix="/dashboard", tags=["Dashboard"]
)

# ==================== 可选模块注册 ====================

for prefix, router in _optional_routers:
    unified_api_router.include_router(router, prefix=f"/{prefix}", tags=[prefix.replace("-", " ").title()])
