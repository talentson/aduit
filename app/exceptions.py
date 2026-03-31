"""统一异常定义"""
from typing import Optional


class AppException(Exception):
    """应用异常基类"""
    def __init__(self, code: str, message: str, status: int = 500, details: Optional[dict] = None):
        self.code = code
        self.message = message
        self.status = status
        self.details = details
        super().__init__(message)


class NotFoundException(AppException):
    """资源未找到异常"""
    def __init__(self, resource: str, resource_id: Optional[str] = None):
        msg = f"{resource} not found"
        if resource_id:
            msg += f": {resource_id}"
        super().__init__("NOT_FOUND", msg, 404)


class ValidationException(AppException):
    """参数验证异常"""
    def __init__(self, message: str, field: Optional[str] = None):
        details = {"field": field} if field else None
        super().__init__("VALIDATION_ERROR", message, 400, details)


class AuthenticationException(AppException):
    """认证失败异常"""
    def __init__(self, message: str = "Authentication failed"):
        super().__init__("AUTH_FAILED", message, 401)


class AuthorizationException(AppException):
    """权限不足异常"""
    def __init__(self, message: str = "Insufficient permissions"):
        super().__init__("FORBIDDEN", message, 403)


class DatabaseException(AppException):
    """数据库操作异常"""
    def __init__(self, message: str = "Database operation failed"):
        super().__init__("DB_ERROR", message, 500)


class AIServiceException(AppException):
    """AI服务异常"""
    def __init__(self, message: str = "AI service error"):
        super().__init__("AI_ERROR", message, 503)
