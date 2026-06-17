"""R174: 多租户支持 — Tenant 隔离 + 资源限额。

设计:
  - 每个请求从 JWT/sub 中提取 tenant_id
  - 所有查询带 tenant_id 过滤
  - 资源限额:projects / users / storage
  - 租户级配置
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


@dataclass
class TenantLimits:
    """R175: 资源限额。"""
    max_projects: int = 50
    max_users: int = 100
    max_kb_items: int = 10000
    max_storage_mb: int = 10240  # 10GB
    max_reports_per_month: int = 500
    max_api_calls_per_hour: int = 10000
    # 高级功能
    enable_ai_summary: bool = True
    enable_webhooks: bool = True
    enable_bulk_ops: bool = True


@dataclass
class Tenant:
    """R176: 租户实体。"""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    name: str = ""
    slug: str = ""  # URL 友好标识
    plan: str = "free"  # free / pro / enterprise
    limits: TenantLimits = field(default_factory=TenantLimits)
    active: bool = True
    created_at: float = field(default_factory=time.time)
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "slug": self.slug,
            "plan": self.plan,
            "limits": self.limits.__dict__,
            "active": self.active,
            "created_at": datetime.fromtimestamp(self.created_at, tz=UTC).isoformat(),
        }


class TenantRegistry:
    """R177: 进程内租户注册表。"""

    def __init__(self):
        self._tenants: dict[str, Tenant] = {}
        self._by_slug: dict[str, Tenant] = {}
        # 资源使用计数: tenant_id -> {resource: count}
        self._usage: dict[str, dict[str, int]] = {}

    def add(self, tenant: Tenant) -> None:
        self._tenants[tenant.id] = tenant
        if tenant.slug:
            self._by_slug[tenant.slug] = tenant

    def remove(self, tenant_id: str) -> bool:
        t = self._tenants.pop(tenant_id, None)
        if t and t.slug in self._by_slug:
            del self._by_slug[t.slug]
        return t is not None

    def get(self, tenant_id: str) -> Tenant | None:
        return self._tenants.get(tenant_id)

    def get_by_slug(self, slug: str) -> Tenant | None:
        return self._by_slug.get(slug)

    def list_all(self) -> list[Tenant]:
        return list(self._tenants.values())

    # ─── 资源使用 ───
    def increment_usage(self, tenant_id: str, resource: str, count: int = 1) -> int:
        if tenant_id not in self._usage:
            self._usage[tenant_id] = {}
        self._usage[tenant_id][resource] = self._usage[tenant_id].get(resource, 0) + count
        return self._usage[tenant_id][resource]

    def get_usage(self, tenant_id: str) -> dict[str, int]:
        return dict(self._usage.get(tenant_id, {}))

    def check_limit(self, tenant_id: str, resource: str, increment: int = 1) -> tuple[bool, str]:
        """R178: 检查资源是否超额。返回 (allowed, reason)。"""
        tenant = self.get(tenant_id)
        if not tenant:
            return False, "租户不存在"
        if not tenant.active:
            return False, "租户已停用"
        limits = tenant.limits
        current = self.get_usage(tenant_id)

        # 资源限额映射
        limit_map = {
            "projects": (limits.max_projects, "项目数已达上限"),
            "users": (limits.max_users, "用户数已达上限"),
            "kb_items": (limits.max_kb_items, "知识库条目已达上限"),
            "reports": (limits.max_reports_per_month, "本月报告数已达上限"),
        }
        if resource in limit_map:
            max_val, msg = limit_map[resource]
            if current.get(resource, 0) + increment > max_val:
                return False, f"{msg} ({max_val})"
        return True, ""

    def stats(self) -> dict:
        return {
            "total_tenants": len(self._tenants),
            "active_tenants": sum(1 for t in self._tenants.values() if t.active),
            "plans": {
                plan: sum(1 for t in self._tenants.values() if t.plan == plan)
                for plan in ("free", "pro", "enterprise")
            },
        }


# ─── 上下文变量(从请求中提取 tenant) ───
import contextvars

_tenant_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "tenant_id", default=None
)


def get_current_tenant_id() -> str | None:
    """R179: 从 context 读取当前租户 ID。"""
    return _tenant_id_var.get()


def set_current_tenant_id(tenant_id: str | None) -> contextvars.Token:
    return _tenant_id_var.set(tenant_id)


# ─── 全局单例 ───
_registry: TenantRegistry | None = None


def get_tenant_registry() -> TenantRegistry:
    global _registry
    if _registry is None:
        _registry = TenantRegistry()
    return _registry


__all__ = [
    "Tenant",
    "TenantLimits",
    "TenantRegistry",
    "get_current_tenant_id",
    "set_current_tenant_id",
    "get_tenant_registry",
]
