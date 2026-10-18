"""权限模型 (R94) — 资源/操作粒度的访问控制。

设计:
  - 操作 (Action) × 资源类型 (Resource) → 允许的角色集合
  - 支持 owner-only 资源(只有创建者可访问)
  - 支持 require_role / require_action 装饰器
  - 与 FastAPI Depends 兼容
"""
from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum
from typing import Any


class Resource(StrEnum):
    """受保护的资源类型。"""

    PROJECT = "project"
    WORKPAPER = "workpaper"
    REPORT = "report"
    EVIDENCE = "evidence"
    DOCUMENT = "document"
    DATA = "data"
    KNOWLEDGE = "knowledge"
    USER = "user"
    SYSTEM = "system"


class Action(StrEnum):
    """资源操作。"""

    READ = "read"
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    EXECUTE = "execute"
    APPROVE = "approve"
    EXPORT = "export"


# 角色定义
ROLE_ADMIN = "admin"
ROLE_SUPERADMIN = "superadmin"
ROLE_USER = "user"
ROLE_AUDITOR = "auditor"
ROLE_REVIEWER = "reviewer"
ROLE_GUEST = "guest"

ALL_ROLES = {ROLE_ADMIN, ROLE_SUPERADMIN, ROLE_USER, ROLE_AUDITOR, ROLE_REVIEWER, ROLE_GUEST}


# 权限矩阵: Resource x Action -> 允许的角色
# None 表示所有人可访问(包括未登录,但仍需看具体实现)
# "*" 表示需要 superadmin
# 默认:user 角色拥有所有非管理操作的读权限
_PERMISSION_MATRIX: dict[tuple[Resource, Action], set[str]] = {
    # ─── 项目 ───
    (Resource.PROJECT, Action.READ): {ROLE_USER, ROLE_AUDITOR, ROLE_REVIEWER, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.PROJECT, Action.CREATE): {ROLE_USER, ROLE_AUDITOR, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.PROJECT, Action.UPDATE): {ROLE_USER, ROLE_AUDITOR, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.PROJECT, Action.DELETE): {ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.PROJECT, Action.APPROVE): {ROLE_REVIEWER, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.PROJECT, Action.EXPORT): {ROLE_USER, ROLE_AUDITOR, ROLE_ADMIN, ROLE_SUPERADMIN},

    # ─── 工作底稿 ───
    (Resource.WORKPAPER, Action.READ): {ROLE_USER, ROLE_AUDITOR, ROLE_REVIEWER, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.WORKPAPER, Action.CREATE): {ROLE_USER, ROLE_AUDITOR, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.WORKPAPER, Action.UPDATE): {ROLE_USER, ROLE_AUDITOR, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.WORKPAPER, Action.DELETE): {ROLE_AUDITOR, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.WORKPAPER, Action.APPROVE): {ROLE_REVIEWER, ROLE_ADMIN, ROLE_SUPERADMIN},

    # ─── 报告 ───
    (Resource.REPORT, Action.READ): {ROLE_USER, ROLE_AUDITOR, ROLE_REVIEWER, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.REPORT, Action.CREATE): {ROLE_USER, ROLE_AUDITOR, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.REPORT, Action.UPDATE): {ROLE_AUDITOR, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.REPORT, Action.DELETE): {ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.REPORT, Action.APPROVE): {ROLE_REVIEWER, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.REPORT, Action.EXPORT): {ROLE_USER, ROLE_AUDITOR, ROLE_REVIEWER, ROLE_ADMIN, ROLE_SUPERADMIN},

    # ─── 证据 ───
    (Resource.EVIDENCE, Action.READ): {ROLE_USER, ROLE_AUDITOR, ROLE_REVIEWER, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.EVIDENCE, Action.CREATE): {ROLE_USER, ROLE_AUDITOR, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.EVIDENCE, Action.UPDATE): {ROLE_USER, ROLE_AUDITOR, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.EVIDENCE, Action.DELETE): {ROLE_AUDITOR, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.EVIDENCE, Action.EXPORT): {ROLE_USER, ROLE_AUDITOR, ROLE_REVIEWER, ROLE_ADMIN, ROLE_SUPERADMIN},

    # ─── 文档 ───
    (Resource.DOCUMENT, Action.READ): {ROLE_USER, ROLE_AUDITOR, ROLE_REVIEWER, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.DOCUMENT, Action.CREATE): {ROLE_USER, ROLE_AUDITOR, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.DOCUMENT, Action.UPDATE): {ROLE_USER, ROLE_AUDITOR, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.DOCUMENT, Action.DELETE): {ROLE_AUDITOR, ROLE_ADMIN, ROLE_SUPERADMIN},

    # ─── 数据采集 / SQL 分析工作台 ───
    # 分级依据（docs/KNOWN_GAPS.md N3）：审计员日常要用工作台跑查询和导数，
    # 把这些一律压到 admin 会挡掉正常业务；而"注册任意外部数据库连接""删数据集"
    # 属于服务器侧出站连接与数据生命周期，保留给 admin。
    (Resource.DATA, Action.READ): {ROLE_USER, ROLE_AUDITOR, ROLE_REVIEWER, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.DATA, Action.CREATE): {ROLE_AUDITOR, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.DATA, Action.EXECUTE): {ROLE_AUDITOR, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.DATA, Action.EXPORT): {ROLE_AUDITOR, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.DATA, Action.DELETE): {ROLE_ADMIN, ROLE_SUPERADMIN},
    # Phase 1 Task 5 修复轮 FIX-1：`POST /api/v1/findings/{id}/review`（把一条审计结论
    # 标为"已人工复核"，从而解开正式报告门禁 `app/services/report_gate.py`）。
    # 刻意**不含 auditor**：给出结论的人不能批准自己的结论被印成对外文书，这与
    # (WORKPAPER, APPROVE) / (REPORT, APPROVE) / (PROJECT, APPROVE) 三行的口径一致。
    # 两个如实的局限（详见 docs/KNOWN_GAPS.md N51）：`admin/superadmin` 在
    # `has_permission()` 里短路放行，所以"谁不能批自己产出的结论"今天靠角色而不是
    # 归属比对（`AuditFinding.created_by` 未参与鉴权）；而 `reviewer` 这个角色今天
    # 没有授予入口（`register` 硬编码 `role=user`，也没有成员管理端点），
    # 所以这一档实际生效的是 {admin, superadmin}。
    (Resource.DATA, Action.APPROVE): {ROLE_REVIEWER, ROLE_ADMIN, ROLE_SUPERADMIN},

    # ─── 知识库 ───
    (Resource.KNOWLEDGE, Action.READ): {ROLE_USER, ROLE_AUDITOR, ROLE_REVIEWER, ROLE_ADMIN, ROLE_SUPERADMIN, ROLE_GUEST},
    (Resource.KNOWLEDGE, Action.CREATE): {ROLE_AUDITOR, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.KNOWLEDGE, Action.UPDATE): {ROLE_AUDITOR, ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.KNOWLEDGE, Action.DELETE): {ROLE_ADMIN, ROLE_SUPERADMIN},

    # ─── 用户管理 ───
    (Resource.USER, Action.READ): {ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.USER, Action.CREATE): {ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.USER, Action.UPDATE): {ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.USER, Action.DELETE): {ROLE_SUPERADMIN},

    # ─── 系统管理 ───
    (Resource.SYSTEM, Action.READ): {ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.SYSTEM, Action.UPDATE): {ROLE_ADMIN, ROLE_SUPERADMIN},
    (Resource.SYSTEM, Action.DELETE): {ROLE_SUPERADMIN},
    (Resource.SYSTEM, Action.EXECUTE): {ROLE_ADMIN, ROLE_SUPERADMIN},
}


def has_permission(role: str, resource: Resource, action: Action) -> bool:
    """检查角色是否被允许对资源执行操作。

    规则:
      - superadmin 始终允许
      - admin 始终允许
      - 否则查询权限矩阵
    """
    if not role:
        return False
    if role in (ROLE_SUPERADMIN, ROLE_ADMIN):
        return True
    allowed = _PERMISSION_MATRIX.get((resource, action), set())
    return role in allowed


def check_permission(role: str, resource: Resource, action: Action) -> None:
    """权限检查,失败抛出 ForbiddenError。"""
    from app.core.errors import forbidden

    if not has_permission(role, resource, action):
        raise forbidden(
            f"角色 {role} 无权对 {resource.value} 执行 {action.value}",
        )


def is_owner_or_admin(user: dict[str, Any], owner_id: str | None) -> bool:
    """检查用户是否为资源所有者或管理员。"""
    if not user:
        return False
    role = user.get("role", "")
    if role in (ROLE_ADMIN, ROLE_SUPERADMIN):
        return True
    if not owner_id:
        return False
    return str(user.get("id", "")) == str(owner_id)


def assert_owner_or_admin(user: dict[str, Any], owner_id: str | None, resource_label: str = "资源") -> None:
    """校验所有权,失败抛出 ForbiddenError。"""
    from app.core.errors import forbidden

    if not is_owner_or_admin(user, owner_id):
        raise forbidden(f"无权访问其他用户的{resource_label}")


# ─── FastAPI 依赖 ───
def require_action(resource: Resource, action: Action) -> Callable:
    """生成 FastAPI 依赖,要求当前用户具备指定操作的权限。

    用法:
        @router.post("/projects", dependencies=[Depends(require_action(Resource.PROJECT, Action.CREATE))])
    """
    from fastapi import Depends

    from app.api.deps import get_current_user
    from app.core.errors import forbidden

    async def _dep(user: dict = Depends(get_current_user)) -> dict:
        if not has_permission(user.get("role", ""), resource, action):
            raise forbidden(
                f"无权对 {resource.value} 执行 {action.value}",
            )
        return user

    _dep.__name__ = f"require_{resource.value}_{action.value}"
    return _dep


__all__ = [
    "Resource",
    "Action",
    "ROLE_ADMIN",
    "ROLE_SUPERADMIN",
    "ROLE_USER",
    "ROLE_AUDITOR",
    "ROLE_REVIEWER",
    "ROLE_GUEST",
    "ALL_ROLES",
    "has_permission",
    "check_permission",
    "is_owner_or_admin",
    "assert_owner_or_admin",
    "require_action",
]
