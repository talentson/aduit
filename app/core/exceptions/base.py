"""
异常基类模块
定义系统中所有自定义异常的基类
"""

from typing import Optional, Dict, Any


class AuditSystemException(Exception):
    """审计系统基础异常类"""
    
    def __init__(
        self,
        message: str,
        code: str = "SYSTEM_ERROR",
        status_code: int = 500,
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}


class DomainException(AuditSystemException):
    """领域层异常"""
    
    def __init__(self, message: str, code: str = "DOMAIN_ERROR", details: Optional[Dict[str, Any]] = None):
        super().__init__(message, code, 400, details)


class ValidationException(DomainException):
    """数据验证异常"""
    
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(message, "VALIDATION_ERROR", details)


class NotFoundException(DomainException):
    """资源不存在异常"""
    
    def __init__(self, message: str, resource_type: str = "Resource"):
        super().__init__(message, "NOT_FOUND", {"resource_type": resource_type})
        self.status_code = 404


class ConflictException(DomainException):
    """资源冲突异常"""
    
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(message, "CONFLICT", details)
        self.status_code = 409


class ServiceException(AuditSystemException):
    """服务层异常"""
    
    def __init__(self, message: str, code: str = "SERVICE_ERROR", details: Optional[Dict[str, Any]] = None):
        super().__init__(message, code, 500, details)


class ExternalServiceException(ServiceException):
    """外部服务调用异常"""
    
    def __init__(self, message: str, service_name: str = "External Service"):
        super().__init__(message, "EXTERNAL_SERVICE_ERROR", {"service_name": service_name})


class RepositoryException(AuditSystemException):
    """数据访问层异常"""
    
    def __init__(self, message: str, code: str = "REPOSITORY_ERROR"):
        super().__init__(message, code, 500)


class AuthenticationException(AuditSystemException):
    """认证异常"""
    
    def __init__(self, message: str = "Authentication failed"):
        super().__init__(message, "AUTHENTICATION_ERROR", 401)


class AuthorizationException(AuditSystemException):
    """授权异常"""
    
    def __init__(self, message: str = "Permission denied"):
        super().__init__(message, "AUTHORIZATION_ERROR", 403)
