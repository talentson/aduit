"""
AI模块异常类 (已合并)

所有异常已统一至 app.core.error_handling。
此文件仅为向后兼容的别名层。
"""

from app.core.error_handling import (
    AuditSystemException,
    AIServiceException,
    TechnicalException,
    AuditException,
    ErrorCode,
    with_error_handling,
)

class LLMServiceError(AIServiceException):
    """LLM服务错误"""
    pass

class ModelLoadError(AIServiceException):
    """模型加载错误"""
    pass

class InferenceError(AIServiceException):
    """推理错误"""
    pass

class ModelVersionError(AIServiceException):
    """模型版本错误"""
    pass

class DataLoadError(AIServiceException):
    """数据加载错误"""
    pass

class AISystemException(AuditSystemException):
    """AI系统异常 (别名)"""
    pass
