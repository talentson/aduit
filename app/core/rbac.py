"""
基于角色的访问控制(RBAC)系统
提供细粒度的权限管理和访问控制
"""

from enum import Enum
from functools import wraps
from typing import Callable, Dict, List, Optional, Set, Union

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import decode_token
from app.core.logger import logger
from app.database.config import get_db


class Permission(Enum):
    """权限枚举"""

    # 审计记录权限
    AUDIT_READ = "audit:read"
    AUDIT_WRITE = "audit:write"
    AUDIT_DELETE = "audit:delete"
    AUDIT_EXPORT = "audit:export"

    # 用户管理权限
    USER_MANAGE = "user:manage"
    USER_READ = "user:read"
    USER_DELETE = "user:delete"

    # 项目管理权限
    PROJECT_CREATE = "project:create"
    PROJECT_READ = "project:read"
    PROJECT_UPDATE = "project:update"
    PROJECT_DELETE = "project:delete"

    # 文档管理权限
    DOCUMENT_UPLOAD = "document:upload"
    DOCUMENT_READ = "document:read"
    DOCUMENT_DELETE = "document:delete"

    # 规则管理权限
    RULE_MANAGE = "rule:manage"
    RULE_READ = "rule:read"

    # 系统管理权限
    SYSTEM_ADMIN = "system:admin"
    SYSTEM_CONFIG = "system:config"
    SYSTEM_MONITOR = "system:monitor"

    # 报告生成权限
    REPORT_GENERATE = "report:generate"
    REPORT_READ = "report:read"

    # 投标审查权限
    BID_REVIEW_ACCESS = "bid_review:access"
    BID_REVIEW_EXECUTE = "bid_review:execute"
    BID_REVIEW_MANAGE = "bid_review:manage"


class Role(Enum):
    """角色枚举"""

    ADMIN = "admin"
    AUDITOR = "auditor"
    VIEWER = "viewer"
    GUEST = "guest"


# 角色权限映射
ROLE_PERMISSIONS: Dict[Role, Set[Permission]] = {
    Role.ADMIN: {
        # 管理员拥有所有权限
        Permission.AUDIT_READ,
        Permission.AUDIT_WRITE,
        Permission.AUDIT_DELETE,
        Permission.AUDIT_EXPORT,
        Permission.USER_MANAGE,
        Permission.USER_READ,
        Permission.USER_DELETE,
        Permission.PROJECT_CREATE,
        Permission.PROJECT_READ,
        Permission.PROJECT_UPDATE,
        Permission.PROJECT_DELETE,
        Permission.DOCUMENT_UPLOAD,
        Permission.DOCUMENT_READ,
        Permission.DOCUMENT_DELETE,
        Permission.RULE_MANAGE,
        Permission.RULE_READ,
        Permission.SYSTEM_ADMIN,
        Permission.SYSTEM_CONFIG,
        Permission.SYSTEM_MONITOR,
        Permission.REPORT_GENERATE,
        Permission.REPORT_READ,
        Permission.BID_REVIEW_ACCESS,
        Permission.BID_REVIEW_EXECUTE,
        Permission.BID_REVIEW_MANAGE,
    },
    Role.AUDITOR: {
        # 审计师权限
        Permission.AUDIT_READ,
        Permission.AUDIT_WRITE,
        Permission.AUDIT_EXPORT,
        Permission.PROJECT_CREATE,
        Permission.PROJECT_READ,
        Permission.PROJECT_UPDATE,
        Permission.DOCUMENT_UPLOAD,
        Permission.DOCUMENT_READ,
        Permission.RULE_READ,
        Permission.REPORT_GENERATE,
        Permission.REPORT_READ,
        Permission.SYSTEM_MONITOR,
        Permission.BID_REVIEW_ACCESS,
        Permission.BID_REVIEW_EXECUTE,
    },
    Role.VIEWER: {
        # 查看者权限
        Permission.AUDIT_READ,
        Permission.PROJECT_READ,
        Permission.DOCUMENT_READ,
        Permission.RULE_READ,
        Permission.REPORT_READ,
        Permission.BID_REVIEW_ACCESS,
    },
    Role.GUEST: {
        # 访客权限(仅读部分公开信息)
        Permission.AUDIT_READ,
        Permission.PROJECT_READ,
    },
}


class RBACManager:
    """RBAC管理器"""

    def __init__(self):
        self._role_permissions = ROLE_PERMISSIONS
        self._user_roles: Dict[int, Role] = {}  # {user_id: role}

    def get_role_permissions(self, role: Role) -> Set[Permission]:
        """
        获取角色的所有权限
        
        Args:
            role: 角色
        
        Returns:
            权限集合
        """
        return self._role_permissions.get(role, set())

    def has_permission(self, role: Role, permission: Permission) -> bool:
        """
        检查角色是否有指定权限
        
        Args:
            role: 角色
            permission: 权限
        
        Returns:
            是否有权限
        """
        return permission in self.get_role_permissions(role)

    def has_any_permission(self, role: Role, permissions: List[Permission]) -> bool:
        """
        检查角色是否有任意一个权限
        
        Args:
            role: 角色
            permissions: 权限列表
        
        Returns:
            是否有任意权限
        """
        return any(p in self.get_role_permissions(role) for p in permissions)

    def has_all_permissions(self, role: Role, permissions: List[Permission]) -> bool:
        """
        检查角色是否有所有指定权限
        
        Args:
            role: 角色
            permissions: 权限列表
        
        Returns:
            是否有所有权限
        """
        return all(p in self.get_role_permissions(role) for p in permissions)

    async def get_user_role(self, user_id: int, db: AsyncSession) -> Role:
        """
        获取用户角色
        
        Args:
            user_id: 用户ID
            db: 数据库会话
        
        Returns:
            用户角色
        """
        # 先从缓存获取
        if user_id in self._user_roles:
            return self._user_roles[user_id]

        # 从数据库获取
        from app.database.models import User
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()

        if not user:
            raise ValueError(f"User not found: {user_id}")

        role = Role(user.role.value) if user.role else Role.GUEST
        self._user_roles[user_id] = role

        return role

    async def check_user_permission(
        self,
        user_id: int,
        permission: Permission,
        db: AsyncSession
    ) -> bool:
        """
        检查用户是否有指定权限
        
        Args:
            user_id: 用户ID
            permission: 权限
            db: 数据库会话
        
        Returns:
            是否有权限
            
        Raises:
            HTTPException: 如果权限检查过程中发生错误，记录详细信息并抛出异常
        """
        try:
            role = await self.get_user_role(user_id, db)
            has_perm = self.has_permission(role, permission)
            if not has_perm:
                logger.warning(f"Permission denied: user={user_id}, permission={permission.value}")
            return has_perm
        except Exception as e:
            logger.error(f"Error checking user permission: user_id={user_id}, permission={permission.value}, error={str(e)}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Internal server error during permission check"
            )

    async def check_user_permissions(
        self,
        user_id: int,
        permissions: List[Permission],
        require_all: bool = False,
        db: AsyncSession = None
    ) -> bool:
        """
        检查用户权限
        
        Args:
            user_id: 用户ID
            permissions: 权限列表
            require_all: 是否需要所有权限
            db: 数据库会话
        
        Returns:
            是否有权限
        """
        role = await self.get_user_role(user_id, db)

        if require_all:
            return self.has_all_permissions(role, permissions)
        else:
            return self.has_any_permission(role, permissions)

    def invalidate_user_cache(self, user_id: int):
        """
        使用户角色缓存失效
        
        Args:
            user_id: 用户ID
        """
        self._user_roles.pop(user_id, None)


# 全局RBAC管理器
rbac_manager = RBACManager()


def get_current_user_id(request: Request) -> Optional[int]:
    """
    从请求中获取当前用户ID
    
    Args:
        request: FastAPI请求对象
    
    Returns:
        用户ID或None
    """
    authorization = request.headers.get("Authorization")

    if not authorization:
        return None

    try:
        token = authorization.replace("Bearer ", "")
        payload = decode_token(token)
        return payload.get("user_id")
    except Exception as e:
        logger.warning(f"Failed to decode token: {e}")
        return None


def require_permission(required_permission: Permission):
    """
    权限装饰器 - 要求单个权限
    
    Args:
        required_permission: 需要的权限
    
    Usage:
        @router.delete("/audit-records/{record_id}")
        @require_permission(Permission.AUDIT_DELETE)
        async def delete_audit_record(record_id: str):
            pass
    """
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # 获取FastAPI依赖注入的request对象
            request = None
            # 先从位置参数中查找
            for arg in args:
                if isinstance(arg, Request):
                    request = arg
                    break
            # 再从关键字参数中查找
            if not request:
                request = kwargs.get("request")

            if not request:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Request object not found"
                )

            # 获取用户ID
            user_id = get_current_user_id(request)
            if not user_id:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required"
                )

            # 获取数据库会话
            db = kwargs.get("db")
            if not db:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Database session not found"
                )

            # 检查权限
            has_permission = await rbac_manager.check_user_permission(
                user_id,
                required_permission,
                db
            )

            if not has_permission:
                logger.warning(
                    f"Permission denied: user={user_id}, "
                    f"permission={required_permission.value}"
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Permission required: {required_permission.value}"
                )

            # 执行原函数
            return await func(*args, **kwargs)

        return wrapper

    return decorator


def require_any_permission(*permissions: Permission):
    """
    权限装饰器 - 要求任意一个权限
    
    Args:
        *permissions: 权限列表
    
    Usage:
        @router.post("/documents/upload")
        @require_any_permission(Permission.DOCUMENT_UPLOAD, Permission.DOCUMENT_WRITE)
        async def upload_document(file: UploadFile):
            pass
    """
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            request = None
            # 先从位置参数中查找
            for arg in args:
                if isinstance(arg, Request):
                    request = arg
                    break
            # 再从关键字参数中查找
            if not request:
                request = kwargs.get("request")

            if not request:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Request object not found"
                )

            user_id = get_current_user_id(request)
            if not user_id:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required"
                )

            db = kwargs.get("db")
            if not db:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Database session not found"
                )

            has_permission = await rbac_manager.check_user_permissions(
                user_id,
                list(permissions),
                require_all=False,
                db=db
            )

            if not has_permission:
                logger.warning(
                    f"Permission denied: user={user_id}, "
                    f"required_any={[p.value for p in permissions]}"
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"One of the following permissions required: "
                           f"{', '.join([p.value for p in permissions])}"
                )

            return await func(*args, **kwargs)

        return wrapper

    return decorator


def require_all_permissions(*permissions: Permission):
    """
    权限装饰器 - 要求所有权限
    
    Args:
        *permissions: 权限列表
    
    Usage:
        @router.post("/system/config")
        @require_all_permissions(Permission.SYSTEM_CONFIG, Permission.SYSTEM_ADMIN)
        async def update_system_config(config: dict):
            pass
    """
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            request = None
            # 先从位置参数中查找
            for arg in args:
                if isinstance(arg, Request):
                    request = arg
                    break
            # 再从关键字参数中查找
            if not request:
                request = kwargs.get("request")

            if not request:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Request object not found"
                )

            user_id = get_current_user_id(request)
            if not user_id:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required"
                )

            db = kwargs.get("db")
            if not db:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Database session not found"
                )

            has_permission = await rbac_manager.check_user_permissions(
                user_id,
                list(permissions),
                require_all=True,
                db=db
            )

            if not has_permission:
                logger.warning(
                    f"Permission denied: user={user_id}, "
                    f"required_all={[p.value for p in permissions]}"
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"All of the following permissions required: "
                           f"{', '.join([p.value for p in permissions])}"
                )

            return await func(*args, **kwargs)

        return wrapper

    return decorator


def require_role(required_role: Role):
    """
    角色装饰器 - 要求特定角色
    
    Args:
        required_role: 需要的角色
    
    Usage:
        @router.post("/admin/users")
        @require_role(Role.ADMIN)
        async def create_user(user: UserCreate):
            pass
    """
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            request = None
            # 先从位置参数中查找
            for arg in args:
                if isinstance(arg, Request):
                    request = arg
                    break
            # 再从关键字参数中查找
            if not request:
                request = kwargs.get("request")

            if not request:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Request object not found"
                )

            user_id = get_current_user_id(request)
            if not user_id:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required"
                )

            db = kwargs.get("db")
            if not db:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Database session not found"
                )

            user_role = await rbac_manager.get_user_role(user_id, db)

            if user_role != required_role:
                logger.warning(
                    f"Role required: user={user_id}, "
                    f"current={user_role.value}, required={required_role.value}"
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Role required: {required_role.value}"
                )

            return await func(*args, **kwargs)

        return wrapper

    return decorator


# 权限检查依赖
async def check_permission(
    permission: Permission,
    user_id: int = None,
    db: AsyncSession = Depends(get_db)
) -> bool:
    """
    检查权限的依赖函数
    
    Args:
        permission: 权限
        user_id: 用户ID(可选)
        db: 数据库会话
    
    Returns:
        是否有权限
    
    Usage:
        @router.get("/audit-records")
        async def get_audit_records(
            has_permission: bool = Depends(check_permission(Permission.AUDIT_READ))
        ):
            if not has_permission:
                raise HTTPException(403, "Access denied")
    """
    return await rbac_manager.check_user_permission(user_id, permission, db)


# 资源所有权检查
async def check_resource_ownership(
    resource_id: int,
    resource_type: str,
    user_id: int,
    db: AsyncSession
) -> bool:
    """
    检查资源所有权
    
    Args:
        resource_id: 资源ID
        resource_type: 资源类型(project, record, document等)
        user_id: 用户ID
        db: 数据库会话
    
    Returns:
        是否拥有资源
    """
    from app.database.models import AuditProject, AuditRecord, Document

    # 管理员拥有所有资源
    user_role = await rbac_manager.get_user_role(user_id, db)
    if user_role == Role.ADMIN:
        return True

    # 检查资源所有权
    if resource_type == "project":
        result = await db.execute(
            select(AuditProject).where(
                AuditProject.id == resource_id,
                AuditProject.created_by == user_id
            )
        )
        return result.scalar_one_or_none() is not None

    elif resource_type == "record":
        result = await db.execute(
            select(AuditRecord).where(
                AuditRecord.id == resource_id,
                AuditRecord.auditor_id == user_id
            )
        )
        return result.scalar_one_or_none() is not None

    elif resource_type == "document":
        result = await db.execute(
            select(Document).where(
                Document.id == resource_id,
                Document.project_id.in_(
                    select(AuditProject.id).where(
                        AuditProject.created_by == user_id
                    )
                )
            )
        )
        return result.scalar_one_or_none() is not None

    return False


def require_ownership(resource_type: str, resource_id_param: str = "id"):
    """
    资源所有权装饰器
    
    Args:
        resource_type: 资源类型
        resource_id_param: 资源ID参数名
    
    Usage:
        @router.put("/projects/{id}")
        @require_ownership("project")
        async def update_project(id: int, project_update: ProjectUpdate):
            pass
    """
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            request = None
            # 先从位置参数中查找
            for arg in args:
                if isinstance(arg, Request):
                    request = arg
                    break
            # 再从关键字参数中查找
            if not request:
                request = kwargs.get("request")

            if not request:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Request object not found"
                )

            user_id = get_current_user_id(request)
            if not user_id:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required"
                )

            db = kwargs.get("db")
            if not db:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Database session not found"
                )

            resource_id = kwargs.get(resource_id_param)
            if not resource_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Resource ID not found"
                )

            # 检查所有权
            is_owner = await check_resource_ownership(
                resource_id,
                resource_type,
                user_id,
                db
            )

            if not is_owner:
                logger.warning(
                    f"Ownership check failed: user={user_id}, "
                    f"resource={resource_type}:{resource_id}"
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You don't have permission to access this resource"
                )

            return await func(*args, **kwargs)

        return wrapper

    return decorator
