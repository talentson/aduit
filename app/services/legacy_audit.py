"""
旧审计模块桥接层

从 app/audit/ 模块重新导出关键类，供外部消费者使用。
待后续重构时逐步将消费者迁移到新模块（services/document/, services/extraction/ 等）。
"""

from app.services._legacy_audit.analyzer import OptimizedAuditAnalyzer
from app.services._legacy_audit.document import OCRProcessor, OptimizedDocumentParser

__all__ = [
    "OptimizedAuditAnalyzer",
    "OCRProcessor",
    "OptimizedDocumentParser",
]