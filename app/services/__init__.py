"""
Services Module
Central export point for all service modules
"""

from app.services.audit_evaluation import (
    AuditEvaluator,
    EvaluationMetrics,
)
from app.services.audit_evidence_extractor import AuditEvidenceExtractor
from app.services.docx_report_generator import DocxReportGenerator

# 向后兼容别名
AuditReportGenerator = DocxReportGenerator

# Audit Services
from app.services.audit_rules_database import AuditRulesDatabase

# Document Services
from app.services.document_generator import (
    AuditDocumentGenerator,
    DocumentGenerator,
    DocumentManager,
)
from app.services.document_parser_optimized import (
    OCRProcessor,
    OptimizedDocumentParser,
)

# AI Services
from app.services.enhanced_ai_service import (
    EnhancedAIModels,
    TextAnalysisService,
)

# Bank Flow Analysis
from app.services.enhanced_bank_flow_analyzer import (
    EnhancedBankFlowAnalyzer,
    EnhancedBankStatementAnalyzer,
)

# Knowledge Services - Unified Knowledge Base
from app.services.unified_knowledge_base import (
    UnifiedKnowledgeBase,
    ComponentStatus,
    KnowledgeItem,
)

# 向后兼容：提供 knowledge_base 作为 unified_knowledge_base 的别名
try:
    from app.services.unified_knowledge_base import UnifiedKnowledgeBase as knowledge_base
except ImportError:
    knowledge_base = None

# Core Services
from app.services.llm_service import (
    DeepSeekService,
    LLMManager,
    LLMService,
    ModelRegistry,
    OllamaService,
    OpenAIService,
)
from app.services.rerank_model import (
    RerankManager,
    RerankModel,
    RerankService,
)
from app.services.vector_model import (
    FAISSVectorStore,
    VectorModel,
    VectorStore,
    VectorStoreManager,
)

# Web Services
from app.services.web_search import WebSearchService

__all__ = [
    # Core
    "LLMService",
    "LLMManager",
    "ModelRegistry",
    "OpenAIService",
    "DeepSeekService",
    "OllamaService",
    # Knowledge Services
    "UnifiedKnowledgeBase",
    "unified_knowledge_base",
    "KnowledgeBase",  # 向后兼容
    "KnowledgeManager",  # 向后兼容
    # Documents
    "DocumentGenerator",
    "AuditDocumentGenerator",
    "DocumentManager",
    "OptimizedDocumentParser",
    "OCRProcessor",
    # Audit
    "AuditRulesDatabase",
    "DocxReportGenerator",
    "AuditReportGenerator",  # 向后兼容别名
    "AuditEvidenceExtractor",
    "AuditEvaluator",
    "EvaluationMetrics",
    # Bank
    "EnhancedBankFlowAnalyzer",
    "EnhancedBankStatementAnalyzer",
    # AI
    "EnhancedAIModels",
    "TextAnalysisService",
    # Web
    "WebSearchService",
]
