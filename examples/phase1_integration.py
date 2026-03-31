"""
第一阶段优化功能集成示例
演示如何使用新增的异步数据库、Redis缓存、RBAC权限、数据加密和安全审计功能
"""

import asyncio
from datetime import datetime, timedelta
from typing import Dict, List

from fastapi import Depends, FastAPI, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import cache_manager, cached
from app.core.crypto import crypto_manager
from app.core.rbac import Permission, Role, require_permission, rbac_manager
from app.core.security_audit import AuditAction, audit_log, security_audit_logger
from app.database.async_repository import BaseRepository, QueryBuilder
from app.database.config import get_db
from app.database.models import AuditProject, User


# ============================================
# 1. 异步数据库操作示例
# ============================================

class AuditProjectRepository(BaseRepository[AuditProject, dict, dict]):
    """审计项目仓储"""

    async def get_user_projects(
        self,
        db: AsyncSession,
        user_id: int,
        status: str = None
    ) -> List[AuditProject]:
        """
        获取用户的项目列表
        
        使用QueryBuilder构建复杂查询
        """
        builder = QueryBuilder(AuditProject)

        builder.filter(created_by=user_id)
        if status:
            builder.filter(status=status)

        builder.sort("created_at", desc=True)
        builder.load("records", "documents")

        projects, total = await builder.execute(
            db,
            skip=0,
            limit=100
        )

        return projects


# ============================================
# 2. Redis缓存使用示例
# ============================================

@cached(ttl=600, key_prefix="audit_rules")
async def get_audit_rules_from_db(category: str = None) -> List[Dict]:
    """
    从数据库获取审计规则(带缓存)
    
    结果会被缓存10分钟,避免频繁查询数据库
    """
    # 模拟数据库查询
    return [
        {"id": 1, "category": "财务违规", "content": "..."},
        {"id": 2, "category": "预算管理", "content": "..."},
    ]


async def cache_example():
    """缓存使用示例"""

    # 基本缓存操作
    await cache_manager.set("key", "value", ttl=3600)
    value = await cache_manager.get("key")
    print(f" cached value: {value}")

    # 批量操作
    data = {"key1": "value1", "key2": "value2"}
    await cache_manager.set_many(data, ttl=3600)
    results = await cache_manager.get_many(["key1", "key2"])
    print(f"batch cached: {results}")

    # 缓存预热
    warmup_data = {
        "audit:rules:category1": [{"id": 1, "rule": "..."}],
        "audit:rules:category2": [{"id": 2, "rule": "..."}],
    }
    await cache_manager.warm_up(warmup_data, ttl=3600)

    # 获取缓存统计
    stats = await cache_manager.cache.get_stats()
    print(f"cache stats: {stats}")

    # 按模式清除缓存
    await cache_manager.invalidate_pattern("audit:rules:*")


# ============================================
# 3. RBAC权限控制示例
# ============================================

app = FastAPI()


@app.get("/api/projects")
@require_permission(Permission.PROJECT_READ)
async def get_projects(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    获取项目列表
    需要PROJECT_READ权限
    """
    # 获取当前用户ID(从JWT token)
    user_id = request.state.user_id

    # 检查用户角色
    user_role = await rbac_manager.get_user_role(user_id, db)

    # 只有管理员和审计师可以查看所有项目
    if user_role == Role.ADMIN or user_role == Role.AUDITOR:
        result = await db.execute(select(AuditProject))
        projects = result.scalars().all()
    else:
        # 普通用户只能看到自己的项目
        result = await db.execute(
            select(AuditProject).where(AuditProject.created_by == user_id)
        )
        projects = result.scalars().all()

    return {"projects": projects}


@app.post("/api/projects")
@require_all_permissions(Permission.PROJECT_CREATE, Permission.AUDIT_WRITE)
async def create_project(
    project_data: dict,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    创建项目
    需要同时拥有PROJECT_CREATE和AUDIT_WRITE权限
    """
    user_id = request.state.user_id

    # 创建项目
    project = AuditProject(
        name=project_data["name"],
        description=project_data.get("description"),
        authority=project_data.get("authority"),
        target=project_data.get("target"),
        created_by=user_id,
    )

    db.add(project)
    await db.commit()
    await db.refresh(project)

    # 记录审计日志
    security_audit_logger.log(
        action=AuditAction.PROJECT_CREATE,
        user_id=user_id,
        resource="project",
        resource_id=str(project.id),
        details={"project_name": project.name},
        success=True
    )

    return {"project_id": project.id}


# ============================================
# 4. 数据加密示例
# ============================================

async def encryption_example():
    """数据加密使用示例"""

    # 加密敏感数据(API密钥)
    api_key = "sk-1234567890abcdef"
    encrypted_key = crypto_manager.encrypt_sensitive_data(api_key)
    print(f" encrypted API key: {encrypted_key}")

    # 解密数据
    decrypted_key = crypto_manager.decrypt_sensitive_data(encrypted_key)
    print(f" decrypted API key: {decrypted_key}")

    # 密码哈希
    password = "user_password_123"
    hashed_password = crypto_manager.hash_password(password)
    print(f" hashed password: {hashed_password}")

    # 验证密码
    is_valid = crypto_manager.verify_password(password, hashed_password)
    print(f" password valid: {is_valid}")

    # 生成安全令牌
    reset_token = crypto_manager.generate_secure_token(48)
    print(f" reset token: {reset_token}")

    # 加密数据库字段
    sensitive_value = "confidential_data"
    encrypted_value = crypto_manager.encrypt_field(sensitive_value, field_type="text")
    print(f" encrypted field: {encrypted_value}")

    # 解密数据库字段
    decrypted_value = crypto_manager.decrypt_field(encrypted_value, field_type="text")
    print(f" decrypted field: {decrypted_value}")


# ============================================
# 5. 安全审计日志示例
# ============================================

@app.post("/api/audit-records")
@audit_log(AuditAction.AUDIT_RECORD_CREATE, resource_param="record_id")
@require_permission(Permission.AUDIT_WRITE)
async def create_audit_record(
    record_data: dict,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    创建审计记录
    自动记录审计日志
    """
    user_id = request.state.user_id

    # 创建审计记录
    # ... 实际创建逻辑 ...

    return {"record_id": "123"}


async def audit_log_example(db: AsyncSession, user_id: int):
    """审计日志使用示例"""

    # 记录登录事件
    security_audit_logger.log(
        action=AuditAction.LOGIN,
        level="INFO",
        user_id=user_id,
        ip_address="192.168.1.100",
        user_agent="Mozilla/5.0...",
        success=True
    )

    # 记录敏感数据访问
    security_audit_logger.log(
        action=AuditAction.SENSITIVE_DATA_ACCESS,
        level="WARNING",
        user_id=user_id,
        resource="user_profile",
        resource_id=str(user_id),
        details={"fields": ["salary", "ssn"]},
        ip_address="192.168.1.100",
        success=True
    )

    # 获取用户活动日志
    start_time = datetime.utcnow() - timedelta(days=7)
    user_activity = await security_audit_logger.get_user_activity(
        db,
        user_id=user_id,
        start_time=start_time,
        limit=50
    )
    print(f" user activity (last 7 days): {len(user_activity)} records")

    # 获取失败的操作
    failed_ops = await security_audit_logger.get_failed_operations(
        db,
        start_time=start_time,
        limit=20
    )
    print(f" failed operations: {len(failed_ops)} records")

    # 获取安全事件
    security_events = await security_audit_logger.get_security_events(
        db,
        start_time=start_time,
        limit=20
    )
    print(f" security events: {len(security_events)} records")

    # 获取审计统计
    stats = await security_audit_logger.get_audit_statistics(
        db,
        start_time=start_time
    )
    print(f" audit statistics: {stats}")


# ============================================
# 6. 综合使用示例
# ============================================

async def comprehensive_example():
    """综合使用所有优化功能的示例"""

    # 模拟数据库会话
    async with get_db() as db:
        # 1. 使用缓存获取规则
        rules = await get_audit_rules_from_db(category="财务违规")

        # 2. 使用权限系统检查
        user_id = 1
        has_permission = await rbac_manager.check_user_permission(
            user_id,
            Permission.AUDIT_WRITE,
            db
        )
        print(f" user has write permission: {has_permission}")

        # 3. 使用加密处理敏感数据
        api_key = "sk-sensitive-key"
        encrypted_key = crypto_manager.encrypt_sensitive_data(api_key)

        # 4. 记录审计日志
        security_audit_logger.log(
            action=AuditAction.USER_UPDATE,
            user_id=user_id,
            resource="user",
            resource_id=str(user_id),
            details={"updated_fields": ["api_key"]},
            success=True
        )

        # 5. 使用仓储查询数据
        repo = AuditProjectRepository(AuditProject)
        projects = await repo.get_user_projects(db, user_id=user_id)
        print(f" user projects: {len(projects)}")

        # 6. 获取审计统计
        stats = await security_audit_logger.get_audit_statistics(db)
        print(f" system audit stats: {stats}")


# ============================================
# 7. FastAPI中间件集成示例
# ============================================

def setup_middleware(app: FastAPI):
    """设置所有中间件"""

    from app.core.security_audit import audit_middleware

    # 添加审计日志中间件
    app.middleware("http")(audit_middleware)

    # 添加请求处理中间件(提取用户信息)
    @app.middleware("http")
    async def user_context_middleware(request: Request, call_next):
        # 从JWT token提取用户ID
        authorization = request.headers.get("Authorization")
        if authorization and authorization.startswith("Bearer "):
            token = authorization[7:]
            try:
                from app.auth.jwt import decode_token
                payload = decode_token(token)
                request.state.user_id = payload.get("user_id")
                request.state.user_role = payload.get("role")
            except Exception:
                pass

        response = await call_next(request)
        return response


# ============================================
# 主函数
# ============================================

async def main():
    """运行所有示例"""

    print("=== 第一阶段优化功能集成示例 ===\n")

    print("1. 异步数据库操作示例")
    # 异步数据库操作需要实际的数据库连接
    print("   (需要数据库连接)\n")

    print("2. Redis缓存使用示例")
    # await cache_example()
    print("   (需要Redis连接)\n")

    print("3. 数据加密示例")
    await encryption_example()
    print()

    print("4. RBAC权限控制示例")
    # 权限控制需要FastAPI请求上下文
    print("   (需要HTTP请求)\n")

    print("5. 安全审计日志示例")
    # 审计日志需要数据库连接
    print("   (需要数据库连接)\n")

    print("6. 综合使用示例")
    # await comprehensive_example()
    print("   (需要数据库和Redis连接)\n")

    print("=== 示例执行完成 ===")


if __name__ == "__main__":
    asyncio.run(main())
