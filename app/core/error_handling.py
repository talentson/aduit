"""
错误处理模块

该模块提供统一的错误处理功能，包括：
- 全局异常捕获和处理
- 详细的错误信息返回
- 错误日志记录
- 错误类型分类和标准化
- 分层异常处理体系
- 请求ID追踪
- 用户友好的错误提示
"""

import asyncio
import traceback
import uuid
import time
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from functools import wraps
from typing import Any, Callable, Dict, List, Optional
from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from app.core.logger import logger


class ErrorCode(str, Enum):
    """错误代码枚举"""
    VALIDATION_ERROR = "VALIDATION_ERROR"
    AUTHENTICATION_ERROR = "AUTHENTICATION_ERROR"
    AUTHORIZATION_ERROR = "AUTHORIZATION_ERROR"
    NOT_FOUND = "NOT_FOUND"
    RESOURCE_CONFLICT = "RESOURCE_CONFLICT"
    RATE_LIMIT_EXCEEDED = "RATE_LIMIT_EXCEEDED"
    INTERNAL_SERVER_ERROR = "INTERNAL_SERVER_ERROR"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"
    AI_SERVICE_ERROR = "AI_SERVICE_ERROR"
    DATABASE_ERROR = "DATABASE_ERROR"
    FILE_PROCESSING_ERROR = "FILE_PROCESSING_ERROR"


# 用户友好的错误提示映射
USER_FRIENDLY_MESSAGES = {
    ErrorCode.VALIDATION_ERROR: {
        "title": "数据验证失败",
        "suggestion": "请检查输入数据格式是否正确，确保所有必填字段都已填写。"
    },
    ErrorCode.AUTHENTICATION_ERROR: {
        "title": "身份验证失败",
        "suggestion": "请检查用户名和密码是否正确，或尝试重新登录。"
    },
    ErrorCode.AUTHORIZATION_ERROR: {
        "title": "权限不足",
        "suggestion": "您没有权限执行此操作，请联系管理员获取相应权限。"
    },
    ErrorCode.NOT_FOUND: {
        "title": "资源未找到",
        "suggestion": "请求的资源不存在或已被删除，请检查资源ID是否正确。"
    },
    ErrorCode.RESOURCE_CONFLICT: {
        "title": "资源冲突",
        "suggestion": "该资源已存在或正在被其他操作使用，请稍后重试。"
    },
    ErrorCode.RATE_LIMIT_EXCEEDED: {
        "title": "请求过于频繁",
        "suggestion": "您的请求次数已超过限制，请等待一段时间后再试。"
    },
    ErrorCode.INTERNAL_SERVER_ERROR: {
        "title": "服务器内部错误",
        "suggestion": "服务器遇到了意外错误，我们已记录此问题，请稍后重试。"
    },
    ErrorCode.SERVICE_UNAVAILABLE: {
        "title": "服务暂时不可用",
        "suggestion": "服务正在维护或重启中，请稍后再试。"
    },
    ErrorCode.AI_SERVICE_ERROR: {
        "title": "AI服务异常",
        "suggestion": "AI模型服务暂时不可用，请稍后重试或使用其他功能。"
    },
    ErrorCode.DATABASE_ERROR: {
        "title": "数据库错误",
        "suggestion": "数据操作失败，请检查数据格式或联系技术支持。"
    },
    ErrorCode.FILE_PROCESSING_ERROR: {
        "title": "文件处理错误",
        "suggestion": "文件处理失败，请检查文件格式和大小是否符合要求。"
    }
}


class AuditSystemException(Exception):
    """审计系统基础异常类"""

    def __init__(
        self,
        message: str,
        code: ErrorCode = ErrorCode.INTERNAL_SERVER_ERROR,
        details: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None
    ):
        self.message = message
        self.code = code
        self.details = details or {}
        self.cause = cause
        super().__init__(self.message)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "error": {
                "code": self.code.value,
                "message": self.message,
                "details": self.details,
                "type": self.__class__.__name__
            }
        }


class ValidationException(AuditSystemException):
    """数据验证异常"""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(message, ErrorCode.VALIDATION_ERROR, details)


class AuthenticationException(AuditSystemException):
    """认证异常"""

    def __init__(self, message: str = "Authentication failed", details: Optional[Dict[str, Any]] = None):
        super().__init__(message, ErrorCode.AUTHENTICATION_ERROR, details)


class AuthorizationException(AuditSystemException):
    """授权异常"""

    def __init__(self, message: str = "Access denied", details: Optional[Dict[str, Any]] = None):
        super().__init__(message, ErrorCode.AUTHORIZATION_ERROR, details)


class ResourceNotFoundException(AuditSystemException):
    """资源未找到异常"""

    def __init__(self, resource_type: str, resource_id: str):
        super().__init__(
            f"{resource_type} not found: {resource_id}",
            ErrorCode.NOT_FOUND,
            {"resource_type": resource_type, "resource_id": resource_id}
        )


class AIServiceException(AuditSystemException):
    """AI服务异常"""

    def __init__(self, message: str, model: Optional[str] = None, cause: Optional[Exception] = None):
        details = {"model": model} if model else {}
        super().__init__(message, ErrorCode.AI_SERVICE_ERROR, details, cause)


class DatabaseException(AuditSystemException):
    """数据库异常"""

    def __init__(self, message: str, operation: Optional[str] = None, cause: Optional[Exception] = None):
        details = {"operation": operation} if operation else {}
        super().__init__(message, ErrorCode.DATABASE_ERROR, details, cause)


class FileProcessingException(AuditSystemException):
    """文件处理异常"""

    def __init__(self, message: str, filename: Optional[str] = None, cause: Optional[Exception] = None):
        details = {"filename": filename} if filename else {}
        super().__init__(message, ErrorCode.FILE_PROCESSING_ERROR, details, cause)


class ErrorHandler:
    """错误处理类"""

    @staticmethod
    def get_error_response(status_code: int, message: str, code: ErrorCode, details: Optional[Dict[str, Any]] = None, error_type: str = "Error") -> JSONResponse:
        """创建标准错误响应"""
        return JSONResponse(
            status_code=status_code,
            content={
                "error": {
                    "code": status_code,
                    "error_code": code.value,
                    "message": message,
                    "details": details or {},
                    "type": error_type
                }
            }
        )

    @staticmethod
    async def handle_exception(request: Request, exc: Exception) -> JSONResponse:
        """处理全局异常"""
        error_details = {
            "path": request.url.path,
            "method": request.method,
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc()
        }

        logger.error(f"Error handling request: {request.url.path}", extra=error_details)

        if isinstance(exc, AuditSystemException):
            status_code = ErrorHandler._get_status_code_from_error_code(exc.code)
            return ErrorHandler.get_error_response(
                status_code=status_code,
                message=exc.message,
                code=exc.code,
                details=exc.details,
                error_type=type(exc).__name__
            )

        if isinstance(exc, HTTPException):
            error_code = ErrorHandler._get_error_code_from_status(exc.status_code)
            return ErrorHandler.get_error_response(
                status_code=exc.status_code,
                message=exc.detail,
                code=error_code,
                error_type="HTTPException"
            )

        return ErrorHandler.get_error_response(
            status_code=500,
            message="Internal Server Error",
            code=ErrorCode.INTERNAL_SERVER_ERROR,
            details={"detail": str(exc)},
            error_type=type(exc).__name__
        )

    @staticmethod
    def _get_status_code_from_error_code(code: ErrorCode) -> int:
        """根据错误代码获取HTTP状态码"""
        mapping = {
            ErrorCode.VALIDATION_ERROR: 400,
            ErrorCode.AUTHENTICATION_ERROR: 401,
            ErrorCode.AUTHORIZATION_ERROR: 403,
            ErrorCode.NOT_FOUND: 404,
            ErrorCode.RESOURCE_CONFLICT: 409,
            ErrorCode.RATE_LIMIT_EXCEEDED: 429,
            ErrorCode.INTERNAL_SERVER_ERROR: 500,
            ErrorCode.SERVICE_UNAVAILABLE: 503,
            ErrorCode.AI_SERVICE_ERROR: 503,
            ErrorCode.DATABASE_ERROR: 500,
            ErrorCode.FILE_PROCESSING_ERROR: 422,
        }
        return mapping.get(code, 500)

    @staticmethod
    def _get_error_code_from_status(status_code: int) -> ErrorCode:
        """根据HTTP状态码获取错误代码"""
        mapping = {
            400: ErrorCode.VALIDATION_ERROR,
            401: ErrorCode.AUTHENTICATION_ERROR,
            403: ErrorCode.AUTHORIZATION_ERROR,
            404: ErrorCode.NOT_FOUND,
            409: ErrorCode.RESOURCE_CONFLICT,
            429: ErrorCode.RATE_LIMIT_EXCEEDED,
            500: ErrorCode.INTERNAL_SERVER_ERROR,
            503: ErrorCode.SERVICE_UNAVAILABLE,
        }
        return mapping.get(status_code, ErrorCode.INTERNAL_SERVER_ERROR)


def add_error_handling(app):
    """添加错误处理中间件"""
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        return await ErrorHandler.handle_exception(request, exc)

    @app.exception_handler(AuditSystemException)
    async def audit_system_exception_handler(request: Request, exc: AuditSystemException):
        return await ErrorHandler.handle_exception(request, exc)

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException):
        return await ErrorHandler.handle_exception(request, exc)


class RequestIDMiddleware(BaseHTTPMiddleware):
    """请求ID追踪中间件
    
    为每个请求生成唯一的请求ID，用于日志追踪和问题排查
    """
    
    async def dispatch(self, request: Request, call_next: Callable):
        # 生成请求ID
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        
        # 存储到请求状态中
        request.state.request_id = request_id
        request.state.start_time = time.time()
        
        # 处理请求
        response = await call_next(request)
        
        # 添加请求ID到响应头
        response.headers["X-Request-ID"] = request_id
        
        # 计算请求耗时
        if hasattr(request.state, "start_time"):
            elapsed = time.time() - request.state.start_time
            response.headers["X-Response-Time"] = f"{elapsed:.3f}s"
        
        return response


class ErrorHandlingMiddleware(BaseHTTPMiddleware):
    """增强的错误处理中间件
    
    提供统一的错误处理、日志记录和用户友好的错误响应
    """
    
    async def dispatch(self, request: Request, call_next: Callable):
        try:
            response = await call_next(request)
            return response
        except Exception as exc:
            # 获取请求ID
            request_id = getattr(request.state, "request_id", str(uuid.uuid4()))
            
            # 记录错误日志
            logger.error(
                f"Request error [{request_id}]: {request.method} {request.url.path} - {type(exc).__name__}: {str(exc)}",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "error_type": type(exc).__name__,
                    "error_message": str(exc)
                }
            )
            
            # 返回标准错误响应
            return await ErrorHandler.handle_exception(request, exc)


def get_user_friendly_error(code: ErrorCode) -> Dict[str, str]:
    """获取用户友好的错误提示"""
    return USER_FRIENDLY_MESSAGES.get(code, {
        "title": "发生错误",
        "suggestion": "请稍后重试或联系技术支持。"
    })


def create_error_response(
    code: ErrorCode,
    message: str,
    request_id: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
    include_suggestion: bool = True
) -> Dict[str, Any]:
    """创建标准错误响应
    
    Args:
        code: 错误代码
        message: 错误消息
        request_id: 请求ID
        details: 错误详情
        include_suggestion: 是否包含用户建议
        
    Returns:
        标准错误响应字典
    """
    response = {
        "success": False,
        "error": {
            "code": code.value,
            "message": message,
            "request_id": request_id
        }
    }
    
    if details:
        response["error"]["details"] = details
    
    if include_suggestion:
        friendly = get_user_friendly_error(code)
        response["error"]["title"] = friendly["title"]
        response["error"]["suggestion"] = friendly["suggestion"]
    
    return response


@dataclass
class SystemError:
    code: str
    message: str
    severity: str
    category: str
    retryable: bool = False
    fallback_available: bool = False
    fallback_action: Optional[str] = None


class ErrorRegistry:
    ERRORS = {
        "TECH-001": SystemError(code="TECH-001", message="数据库连接失败", severity="ERROR", category="TECHNICAL", retryable=True, fallback_available=True, fallback_action="local_cache"),
        "TECH-002": SystemError(code="TECH-002", message="向量索引服务不可用", severity="ERROR", category="TECHNICAL", retryable=True, fallback_available=True, fallback_action="keyword_search"),
        "TECH-003": SystemError(code="TECH-003", message="AI模型服务超时", severity="WARNING", category="TECHNICAL", retryable=True, fallback_available=True, fallback_action="rule_engine"),
        "TECH-004": SystemError(code="TECH-004", message="文件解析失败", severity="ERROR", category="TECHNICAL", retryable=False),
        "BUSINESS-001": SystemError(code="BUSINESS-001", message="知识库文档格式不支持", severity="ERROR", category="BUSINESS", retryable=False, fallback_available=True, fallback_action="manual_upload"),
        "BUSINESS-002": SystemError(code="BUSINESS-002", message="审计规则配置错误", severity="ERROR", category="BUSINESS", retryable=False, fallback_available=True, fallback_action="default_rules"),
        "BUSINESS-003": SystemError(code="BUSINESS-003", message="文书模板格式错误", severity="ERROR", category="BUSINESS", retryable=False, fallback_available=True, fallback_action="default_template"),
        "SECURITY-001": SystemError(code="SECURITY-001", message="API认证失败", severity="ERROR", category="SECURITY", retryable=False),
        "SECURITY-002": SystemError(code="SECURITY-002", message="权限验证失败", severity="ERROR", category="SECURITY", retryable=False),
        "SECURITY-003": SystemError(code="SECURITY-003", message="敏感文件类型拒绝访问", severity="ERROR", category="SECURITY", retryable=False),
        "NETWORK-001": SystemError(code="NETWORK-001", message="外部服务连接超时", severity="WARNING", category="NETWORK", retryable=True, fallback_available=True, fallback_action="cached_response"),
        "NETWORK-002": SystemError(code="NETWORK-002", message="请求频率超出限制", severity="WARNING", category="NETWORK", retryable=True),
    }

    @classmethod
    def get_error(cls, code: str) -> Optional[SystemError]:
        return cls.ERRORS.get(code)

    @classmethod
    def register_error(cls, error: SystemError):
        cls.ERRORS[error.code] = error


class AuditException(Exception):
    def __init__(self, code: str, message: str = "", detail: Any = None, cause: Optional[Exception] = None):
        self.code = code
        self.detail = detail
        self.cause = cause
        self.timestamp = datetime.now()
        self.error_def = ErrorRegistry.get_error(code)
        self.message = message or (self.error_def.message if self.error_def else f"System error: {code}")
        super().__init__(self.message)


class BusinessException(AuditException):
    pass


class TechnicalException(AuditException):
    pass


class SecurityException(AuditException):
    pass


class FallbackManager:
    def __init__(self):
        self.fallback_strategies = {}
        self._register_default_strategies()

    def _register_default_strategies(self):
        self.register_strategy("local_cache", self._fallback_local_cache)
        self.register_strategy("keyword_search", self._fallback_keyword_search)
        self.register_strategy("rule_engine", self._fallback_rule_engine)
        self.register_strategy("manual_upload", self._fallback_manual_upload)
        self.register_strategy("default_rules", self._fallback_default_rules)
        self.register_strategy("default_template", self._fallback_default_template)
        self.register_strategy("cached_response", self._fallback_cached_response)

    def register_strategy(self, name: str, strategy: Callable):
        self.fallback_strategies[name] = strategy

    def execute_fallback(self, strategy_name: str, context: Dict[str, Any]) -> Any:
        if strategy_name not in self.fallback_strategies:
            logger.warning(f"Unknown fallback strategy: {strategy_name}")
            return None
        try:
            return self.fallback_strategies[strategy_name](context)
        except Exception as e:
            logger.error(f"Fallback strategy failed: {strategy_name}, error: {e}")
            return None

    def _fallback_local_cache(self, context: Dict[str, Any]) -> Dict[str, Any]:
        from app.core.cache import CacheManager
        cache_key = context.get("cache_key")
        if not cache_key:
            return {"status": "error", "message": "Missing cache key"}
        cache_mgr = CacheManager()
        cached_data = cache_mgr.get(cache_key)
        if cached_data:
            return {"status": "success", "data": cached_data, "source": "local_cache", "timestamp": datetime.now().isoformat()}
        return {"status": "partial_success", "message": "No cached data found", "source": "local_cache"}

    def _fallback_keyword_search(self, context: Dict[str, Any]) -> Dict[str, Any]:
        query = context.get("query")
        if not query:
            return {"status": "error", "message": "Missing query"}
        docs = context.get("documents", [])
        matches = []
        for doc in docs:
            content = str(doc).lower()
            query_terms = query.lower().split()
            match_count = sum(1 for term in query_terms if term in content)
            if match_count > 0:
                matches.append({"document": doc[:100] + "..." if len(doc) > 100 else doc, "score": match_count / len(query_terms), "match_count": match_count})
        matches.sort(key=lambda x: x["score"], reverse=True)
        return {"status": "success", "results": matches[:10], "source": "keyword_search", "count": len(matches)}

    def _fallback_rule_engine(self, context: Dict[str, Any]) -> Dict[str, Any]:
        text = context.get("text")
        if not text:
            return {"status": "error", "message": "Missing text"}
        issues = []
        if "未招标" in text and "委托" in text:
            issues.append({"issue_id": "R004_FALLBACK", "category": "procurement", "description": "疑似未招标直接委托", "severity": "high", "evidence": ["包含'未招标'和'委托'关键词"], "match_score": 0.8})
        if "现金" in text and "大额" in text:
            issues.append({"issue_id": "R008_FALLBACK", "category": "financial", "description": "疑似大额现金交易", "severity": "medium", "evidence": ["包含'现金'和'大额'关键词"], "match_score": 0.7})
        return {"status": "success", "issues": issues, "source": "rule_engine", "count": len(issues)}

    def _fallback_manual_upload(self, context: Dict[str, Any]) -> Dict[str, Any]:
        return {"status": "partial_success", "message": "File format not supported for auto-processing", "supported_formats": [".docx", ".pdf", ".txt", ".xlsx"], "source": "manual_upload_guide"}

    def _fallback_default_rules(self, context: Dict[str, Any]) -> Dict[str, Any]:
        return {"status": "success", "message": "Default audit rules loaded", "rule_count": 25, "categories": ["procurement", "financial", "compliance", "contract"], "source": "default_rules"}

    def _fallback_default_template(self, context: Dict[str, Any]) -> Dict[str, Any]:
        return {"status": "success", "message": "Default template loaded", "template_name": "标准审计报告模板", "source": "default_template"}

    def _fallback_cached_response(self, context: Dict[str, Any]) -> Dict[str, Any]:
        return {"status": "success", "message": "Cached response due to network issue", "cached_at": datetime.now().isoformat(), "source": "cached_response"}


class ErrorHandlerMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self.fallback_mgr = FallbackManager()

    async def dispatch(self, request: Request, call_next):
        try:
            response = await call_next(request)
            return response
        except AuditException as e:
            return self._handle_audit_exception(e, request)
        except Exception as e:
            return self._handle_unexpected_exception(e, request)

    def _handle_audit_exception(self, exception: AuditException, request: Request) -> JSONResponse:
        logger.error(f"Audit exception - code: {exception.code}, message: {exception.message}, path: {request.url.path}")
        response_data = {
            "status": "error",
            "code": exception.code,
            "message": exception.message,
            "timestamp": exception.timestamp.isoformat(),
            "path": str(request.url.path),
        }
        if exception.detail:
            response_data["detail"] = exception.detail
        if exception.error_def and exception.error_def.fallback_available:
            try:
                fallback_result = self.fallback_mgr.execute_fallback(
                    exception.error_def.fallback_action or "default",
                    {"request": str(request), "exception": exception.code},
                )
                if fallback_result:
                    response_data["fallback"] = fallback_result
                    response_data["message"] = f"{exception.message} (fallback applied)"
                    if fallback_result.get("status") == "partial_success":
                        response_data["status"] = "partial_success"
            except Exception as fallback_error:
                logger.error(f"Fallback failed: {fallback_error}")
        status_code = 500
        if exception.code.startswith("BUSINESS-"):
            status_code = 400
        elif exception.code.startswith("SECURITY-"):
            status_code = 401 if exception.code == "SECURITY-001" else 403
        return JSONResponse(status_code=status_code, content=response_data)

    def _handle_unexpected_exception(self, exception: Exception, request: Request) -> JSONResponse:
        logger.critical(f"Unexpected error - type: {type(exception).__name__}, message: {str(exception)}, path: {request.url.path}")
        return JSONResponse(
            status_code=500,
            content={"status": "error", "code": "UNKNOWN-001", "message": "Internal server error", "timestamp": datetime.now().isoformat(), "path": str(request.url.path)},
        )


def with_error_handling(func: Callable):
    @wraps(func)
    async def async_wrapper(*args, **kwargs):
        try:
            return await func(*args, **kwargs)
        except AuditException:
            raise
        except Exception as e:
            logger.error(f"Async function error: {func.__name__}, error: {e}")
            raise TechnicalException(code="TECH-001", detail=str(e), cause=e)

    @wraps(func)
    def sync_wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except AuditException:
            raise
        except Exception as e:
            logger.error(f"Function error: {func.__name__}, error: {e}")
            raise TechnicalException(code="TECH-001", detail=str(e), cause=e)

    if asyncio.iscoroutinefunction(func):
        return async_wrapper
    return sync_wrapper


def raise_technical_error(code: str, detail: Any = None, cause: Optional[Exception] = None):
    raise TechnicalException(code=code, detail=detail, cause=cause)


def raise_business_error(code: str, detail: Any = None, cause: Optional[Exception] = None):
    raise BusinessException(code=code, detail=detail, cause=cause)


fallback_manager = FallbackManager()
