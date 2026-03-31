"""
异常处理模块
"""

from .base import (
    AuditSystemException,
    DomainException,
    ValidationException,
    NotFoundException,
    ConflictException,
    ServiceException,
    ExternalServiceException,
    RepositoryException,
    AuthenticationException,
    AuthorizationException,
)

__all__ = [
    "AuditSystemException",
    "DomainException",
    "ValidationException",
    "NotFoundException",
    "ConflictException",
    "ServiceException",
    "ExternalServiceException",
    "RepositoryException",
    "AuthenticationException",
    "AuthorizationException",
]
