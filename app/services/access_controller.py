"""
知识访问控制器
实现JWT认证、RBAC权限验证、审计日志记录
"""

import os
import uuid
import jwt
from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta, timezone
from functools import wraps
import asyncpg
from app.core.logger import logger
from fastapi import HTTPException, Request
from app.core.container import injectable
from app.services.interfaces.database_connection import IDatabaseConnection


class AuthConfig:
    """认证配置"""

    # JWT配置 - 从环境变量读取，必须配置
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
    JWT_ALGORITHM = "HS256"
    JWT_EXPIRATION_HOURS = int(os.getenv("JWT_EXPIRATION_HOURS", "2"))

    # 危险的默认密钥列表
    DANGEROUS_SECRETS = [
        "your-secret-key-change-in-production",
        "secret",
        "password",
        "123456",
        "jwt-secret",
        "",
    ]

    @classmethod
    def validate_secret_key(cls) -> bool:
        """验证JWT密钥强度"""
        if not cls.JWT_SECRET_KEY:
            raise ValueError("JWT_SECRET_KEY环境变量未设置！请配置强密钥。")

        if cls.JWT_SECRET_KEY in cls.DANGEROUS_SECRETS:
            raise ValueError(f"JWT_SECRET_KEY使用了不安全的默认值！请配置强密钥。")

        if len(cls.JWT_SECRET_KEY) < 32:
            raise ValueError("JWT_SECRET_KEY长度不足32字符！请使用更强的密钥。")

        return True

    # 权限配置
    ROLE_PERMISSIONS = {
        "审计分析师": ["法规", "案例", "最佳实践"],
        "知识管理员": ["法规", "案例", "最佳实践", "技术文档"],
        "系统管理员": ["法规", "案例", "最佳实践", "技术文档", "sensitive_access"],
    }


class UserInfo:
    """用户信息模型"""

    def __init__(
        self,
        user_id: str,
        username: str,
        role: str,
        permissions: List[str],
        exp: datetime,
    ):
        self.user_id = user_id
        self.username = username
        self.role = role
        self.permissions = permissions
        self.exp = exp

    def to_dict(self) -> Dict[str, Any]:
        return {
            "user_id": self.user_id,
            "username": self.username,
            "role": self.role,
            "permissions": self.permissions,
            "exp": self.exp.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "UserInfo":
        return cls(
            user_id=data["user_id"],
            username=data["username"],
            role=data["role"],
            permissions=data["permissions"],
            exp=datetime.fromisoformat(data["exp"])
            if isinstance(data["exp"], str)
            else data["exp"],
        )


@injectable()
class AccessController:
    """知识访问控制器"""

    def __init__(self, db_connection: IDatabaseConnection):
        self.db_connection = db_connection
        self.config = AuthConfig()
        # 验证JWT密钥强度
        self.config.validate_secret_key()

    def generate_token(self, user_id: str, username: str, role: str) -> str:
        """
        生成JWT令牌

        Args:
            user_id: 用户ID
            username: 用户名
            role: 用户角色

        Returns:
            JWT令牌
        """
        # 获取角色权限
        permissions = self.config.ROLE_PERMISSIONS.get(role, [])

        # 计算过期时间
        exp = datetime.now(timezone.utc) + timedelta(hours=self.config.JWT_EXPIRATION_HOURS)

        # 创建payload
        payload = {
            "user_id": user_id,
            "username": username,
            "role": role,
            "permissions": permissions,
            "exp": exp,
        }

        # 生成令牌
        token = jwt.encode(
            payload, self.config.JWT_SECRET_KEY, algorithm=self.config.JWT_ALGORITHM
        )

        logger.info(f"生成JWT令牌: user_id={user_id}, role={role}")
        return token

    def verify_token(self, token: str) -> Optional[UserInfo]:
        """
        验证JWT令牌

        Args:
            token: JWT令牌

        Returns:
            用户信息或None
        """
        try:
            # 解码令牌
            payload = jwt.decode(
                token,
                self.config.JWT_SECRET_KEY,
                algorithms=[self.config.JWT_ALGORITHM],
            )

            # 转换为UserInfo
            user_info = UserInfo(
                user_id=payload["user_id"],
                username=payload["username"],
                role=payload["role"],
                permissions=payload["permissions"],
                exp=datetime.fromtimestamp(payload["exp"]),
            )

            return user_info

        except jwt.ExpiredSignatureError:
            logger.warning("JWT令牌已过期")
            return None
        except jwt.InvalidTokenError as e:
            logger.warning(f"JWT令牌无效: {e}")
            return None

    async def check_permission(
        self, user_info: UserInfo, knowledge_category: str, is_sensitive: bool = False
    ) -> bool:
        """
        检查用户权限

        Args:
            user_info: 用户信息
            knowledge_category: 知识分类
            is_sensitive: 是否为敏感知识

        Returns:
            是否有权限
        """
        # 检查分类权限
        if knowledge_category not in user_info.permissions:
            logger.warning(
                f"用户 {user_info.username} 无权访问分类 {knowledge_category}"
            )
            return False

        # 检查敏感知识权限
        if is_sensitive and "sensitive_access" not in user_info.permissions:
            logger.warning(f"用户 {user_info.username} 无权访问敏感知识")
            return False

        return True

    async def log_audit(
        self,
        user_id: str,
        operation: str,
        knowledge_id: Optional[str],
        ip_address: str,
        user_agent: Optional[str],
        result: str,
        error_message: Optional[str] = None,
    ):
        """
        记录审计日志

        Args:
            user_id: 用户ID
            operation: 操作类型
            knowledge_id: 知识ID
            ip_address: IP地址
            user_agent: 用户代理
            result: 操作结果
            error_message: 错误信息
        """
        connection = None
        try:
            connection = await self.db_connection.get_connection()
            await connection.execute(
                """
                INSERT INTO audit_logs (
                    log_id, user_id, operation, knowledge_id,
                    operation_time, ip_address, user_agent, result, error_message
                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
            """,
                str(uuid.uuid4()),
                user_id,
                operation,
                knowledge_id,
                datetime.now(timezone.utc),
                ip_address,
                user_agent,
                result,
                error_message,
            )

            logger.debug(
                f"审计日志记录成功: user={user_id}, op={operation}, result={result}"
            )

        except Exception as e:
            logger.error(f"审计日志记录失败: {e}")
        finally:
            if connection is not None:
                await self.db_connection.release_connection(connection)

    async def check_access(
        self,
        token: str,
        knowledge_id: str,
        operation: str,
        knowledge_category: str,
        is_sensitive: bool,
        request: Optional[Request] = None,
    ) -> UserInfo:
        """
        检查访问权限（完整流程）

        Args:
            token: JWT令牌
            knowledge_id: 知识ID
            operation: 操作类型
            knowledge_category: 知识分类
            is_sensitive: 是否敏感
            request: FastAPI请求对象

        Returns:
            用户信息

        Raises:
            HTTPException: 权限验证失败
        """
        # 验证令牌
        user_info = self.verify_token(token)
        if not user_info:
            await self.log_audit(
                user_id="unknown",
                operation=operation,
                knowledge_id=knowledge_id,
                ip_address=request.client.host if request else "unknown",
                user_agent=request.headers.get("user-agent") if request else None,
                result="失败",
                error_message="令牌无效或已过期",
            )
            raise HTTPException(status_code=401, detail="令牌无效或已过期")

        # 检查权限
        has_permission = await self.check_permission(
            user_info, knowledge_category, is_sensitive
        )

        if not has_permission:
            await self.log_audit(
                user_id=user_info.user_id,
                operation=operation,
                knowledge_id=knowledge_id,
                ip_address=request.client.host if request else "unknown",
                user_agent=request.headers.get("user-agent") if request else None,
                result="拒绝",
                error_message="权限不足",
            )
            raise HTTPException(status_code=403, detail="权限不足")

        # 记录成功审计
        await self.log_audit(
            user_id=user_info.user_id,
            operation=operation,
            knowledge_id=knowledge_id,
            ip_address=request.client.host if request else "unknown",
            user_agent=request.headers.get("user-agent") if request else None,
            result="成功",
        )

        return user_info

    async def get_audit_logs(
        self,
        user_id: Optional[str] = None,
        knowledge_id: Optional[str] = None,
        operation: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Dict[str, Any]:
        """
        查询审计日志

        Args:
            user_id: 用户ID过滤
            knowledge_id: 知识ID过滤
            operation: 操作类型过滤
            start_time: 开始时间
            end_time: 结束时间
            page: 页码
            page_size: 每页数量

        Returns:
            审计日志列表和总数
        """
        connection = None
        try:
            connection = await self.db_connection.get_connection()
            
            # 构建查询条件
            conditions = ["1=1"]
            params = []

            if user_id:
                params.append(user_id)
                conditions.append(f"user_id = ${len(params)}")

            if knowledge_id:
                params.append(knowledge_id)
                conditions.append(f"knowledge_id = ${len(params)}")

            if operation:
                params.append(operation)
                conditions.append(f"operation = ${len(params)}")

            if start_time:
                params.append(start_time)
                conditions.append(f"operation_time >= ${len(params)}")

            if end_time:
                params.append(end_time)
                conditions.append(f"operation_time <= ${len(params)}")

            where_clause = " AND ".join(conditions)

            # 查询总数
            count_query = f"SELECT COUNT(*) FROM audit_logs WHERE {where_clause}"
            total = await connection.fetchval(count_query, *params)

            # 查询数据
            offset = (page - 1) * page_size
            params.extend([page_size, offset])

            data_query = f"""
                SELECT * FROM audit_logs
                WHERE {where_clause}
                ORDER BY operation_time DESC
                LIMIT ${len(params) - 1} OFFSET ${len(params)}
            """

            rows = await connection.fetch(data_query, *params)

            # 转换为字典列表
            logs = [dict(row) for row in rows]

            return {
                "logs": logs,
                "total": total,
                "page": page,
                "page_size": page_size,
                "total_pages": (total + page_size - 1) // page_size,
            }
        except Exception as e:
            logger.error(f"查询审计日志失败: {e}")
            return {
                "logs": [],
                "total": 0,
                "page": page,
                "page_size": page_size,
                "total_pages": 0,
            }
        finally:
            if connection is not None:
                await self.db_connection.release_connection(connection)


def require_auth(operation: str):
    """
    权限验证装饰器

    Args:
        operation: 操作类型
    """

    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # 从kwargs获取必要参数
            token = kwargs.get("token")
            knowledge_id = kwargs.get("knowledge_id")
            knowledge_category = kwargs.get("knowledge_category")
            is_sensitive = kwargs.get("is_sensitive", False)
            request = kwargs.get("request")
            access_controller = kwargs.get("access_controller")

            if not access_controller:
                raise ValueError("缺少access_controller参数")

            # 检查访问权限
            user_info = await access_controller.check_access(
                token=token,
                knowledge_id=knowledge_id,
                operation=operation,
                knowledge_category=knowledge_category,
                is_sensitive=is_sensitive,
                request=request,
            )

            # 将用户信息注入kwargs
            kwargs["user_info"] = user_info

            # 执行原函数
            return await func(*args, **kwargs)

        return wrapper

    return decorator


_access_controller: Optional[AccessController] = None


async def get_access_controller() -> AccessController:
    """获取访问控制器实例"""
    global _access_controller

    if _access_controller is None:
        import asyncpg

        database_url = os.getenv("DATABASE_URL")
        if not database_url:
            raise ValueError("DATABASE_URL环境变量未设置")

        db_conn = await asyncpg.connect(database_url)
        _access_controller = AccessController(db_conn)

    return _access_controller


if __name__ == "__main__":
    import asyncio

    async def test_access_controller():
        """测试访问控制器"""
        controller = await get_access_controller()

        # 生成令牌
        token = controller.generate_token(
            user_id="user-123", username="test_user", role="知识管理员"
        )
        logger.info(f"生成令牌: {token[:50]}...")

        # 验证令牌
        user_info = controller.verify_token(token)
        if user_info:
            logger.info(f"验证成功: {user_info.username}, 角色: {user_info.role}")

        # 检查权限
        has_perm = await controller.check_permission(user_info, "法规", False)
        logger.info(f"权限检查: {'通过' if has_perm else '拒绝'}")

    asyncio.run(test_access_controller())
