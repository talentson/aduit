"""
依赖注入模块
"""

from .container import (
    DIContainer,
    ServiceLifetime,
    get_container,
    reset_container,
    inject,
)

__all__ = [
    "DIContainer",
    "ServiceLifetime",
    "get_container",
    "reset_container",
    "inject",
]
