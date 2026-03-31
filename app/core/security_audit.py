"""
安全审计日志系统
记录所有安全相关操作,提供完整的审计追踪
"""

import json
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Union
from uuid import uuid4

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logger import logger
from app.database.models import SystemLog


class AuditAction(Enum):
    """审计操作类型"""

    # 认证相关
    LOGIN = "login"
    LOGOUT = "logout"
    PASSWORD_CHANGE = "password_change"
    TOKEN_REFRESH = "token_refresh"

    # 用户管理
    USER_CREATE = "user_create"
    USER_UPDATE = "user_update"
    USER_DELETE = "user_delete"
    USER_ROLE_CHANGE = "user_role_change"

    # 审计项目
    PROJECT_CREATE = "project_create"
    PROJECT_UPDATE = "project_update"
    PROJECT_DELETE = "project_delete"
    PROJECT_ACCESS = "project_access"

    # 审计记录
    AUDIT_RECORD_CREATE = "audit_record_create"
    AUDIT_RECORD_UPDATE = "audit_record_update"
    AUDIT_RECORD_DELETE = "audit_record_delete"
    AUDIT_RECORD_VIEW = "audit_record_view"

    # 文档操作
    DOCUMENT_UPLOAD = "document_upload"
    DOCUMENT_DOWNLOAD = "document_download"
    DOCUMENT_DELETE = "document_delete"
    DOCUMENT_VIEW = "document_view"

    # 规则管理
    RULE_CREATE = "rule_create"
    RULE_UPDATE = "rule_update"
    RULE_DELETE = "rule_delete"
    RULE_DISABLE = "rule_disable"

    # 系统配置
    CONFIG_CHANGE = "config_change"
    SYSTEM_START = "system_start"
    SYSTEM_STOP = "system_stop"

    # 数据导出
    DATA_EXPORT = "data_export"
    DATA_IMPORT = "data_import"

    # 权限变更
    PERMISSION_GRANT = "permission_grant"
    PERMISSION_REVOKE = "permission_revoke"

    # 敏感操作
    SENSITIVE_DATA_ACCESS = "sensitive_data_access"
    MASS_OPERATION = "mass_operation"


class AuditLevel(Enum):
    """审计日志级别"""
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class SecurityAuditLogger:
    """
    安全审计日志记录器
    """

    def __init__(self):
        self._logs: List[Dict[str, Any]] = []

    def log(
        self,
        action: Union[AuditAction, str],
        level: AuditLevel = AuditLevel.INFO,
        user_id: Optional[int] = None,
        resource: Optional[str] = None,
        resource_id: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        success: bool = True,
        error_message: Optional[str] = None
    ) -> str:
        """
        记录审计日志
        
        Args:
            action: 操作类型
            level: 日志级别
            user_id: 用户ID
            resource: 资源类型
            resource_id: 资源ID
            details: 详细信息
            ip_address: IP地址
            user_agent: 用户代理
            success: 操作是否成功
            error_message: 错误信息
        
        Returns:
            日志ID
        """
        log_id = str(uuid4())

        # 构建日志条目
        log_entry = {
            "log_id": log_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": action.value if isinstance(action, AuditAction) else action,
            "level": level.value,
            "user_id": user_id,
            "resource": resource,
            "resource_id": resource_id,
            "details": details or {},
            "ip_address": ip_address,
            "user_agent": user_agent,
            "success": success,
            "error_message": error_message,
        }

        # 添加到内存缓存
        self._logs.append(log_entry)

        # 写入应用日志
        self._write_to_logger(log_entry)

        # 异步写入数据库
        # 注意: 这里需要异步处理,在FastAPI中可以通过后台任务实现

        return log_id

    def _write_to_logger(self, log_entry: Dict[str, Any]):
        """
        写入应用日志
        
        Args:
            log_entry: 日志条目
        """
        log_message = (
            f"[AUDIT] {log_entry['action']} | "
            f"User: {log_entry['user_id']} | "
            f"Resource: {log_entry['resource']}:{log_entry['resource_id']} | "
            f"Success: {log_entry['success']}"
        )

        if log_entry['success']:
            if log_entry['level'] == AuditLevel.INFO:
                logger.info(log_message, extra=log_entry['details'])
            elif log_entry['level'] == AuditLevel.WARNING:
                logger.warning(log_message, extra=log_entry['details'])
        else:
            error_msg = f"{log_message} | Error: {log_entry['error_message']}"
            if log_entry['level'] == AuditLevel.ERROR:
                logger.error(error_msg, extra=log_entry['details'])
            else:
                logger.critical(error_msg, extra=log_entry['details'])

    async def save_to_database(self, db: AsyncSession, log_entry: Dict[str, Any]):
        """
        异步保存到数据库
        
        Args:
            db: 数据库会话
            log_entry: 日志条目
        """
        try:
            db_log = SystemLog(
                level=log_entry['level'],
                message=f"{log_entry['action']} - {log_entry.get('resource', '')}",
                module="security_audit",
                function=log_entry['action'],
                user_id=log_entry['user_id'],
                ip_address=log_entry['ip_address'],
                user_agent=log_entry['user_agent'],
                extra={
                    'action': log_entry['action'],
                    'resource': log_entry['resource'],
                    'resource_id': log_entry['resource_id'],
                    'details': log_entry['details'],
                    'success': log_entry['success'],
                    'error_message': log_entry['error_message'],
                    'log_id': log_entry['log_id'],
                }
            )

            db.add(db_log)
            await db.commit()

        except Exception as e:
            logger.error(f"Failed to save audit log to database: {e}")

    async def get_user_activity(
        self,
        db: AsyncSession,
        user_id: int,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        action_filter: Optional[List[str]] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        获取用户活动日志
        
        Args:
            db: 数据库会话
            user_id: 用户ID
            start_time: 开始时间
            end_time: 结束时间
            action_filter: 操作类型过滤
            limit: 返回数量限制
        
        Returns:
            活动日志列表
        """
        query = select(SystemLog).where(SystemLog.user_id == user_id)

        if start_time:
            query = query.where(SystemLog.created_at >= start_time)

        if end_time:
            query = query.where(SystemLog.created_at <= end_time)

        if action_filter:
            query = query.where(
                SystemLog.extra['action'].astext.in_(action_filter)
            )

        query = query.order_by(SystemLog.created_at.desc()).limit(limit)

        result = await db.execute(query)
        logs = result.scalars().all()

        return [self._convert_to_dict(log) for log in logs]

    async def get_resource_history(
        self,
        db: AsyncSession,
        resource: str,
        resource_id: Optional[str] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        获取资源操作历史
        
        Args:
            db: 数据库会话
            resource: 资源类型
            resource_id: 资源ID
            limit: 返回数量限制
        
        Returns:
            资源操作历史
        """
        query = select(SystemLog).where(
            SystemLog.extra['resource'].astext == resource
        )

        if resource_id:
            query = query.where(
                SystemLog.extra['resource_id'].astext == resource_id
            )

        query = query.order_by(SystemLog.created_at.desc()).limit(limit)

        result = await db.execute(query)
        logs = result.scalars().all()

        return [self._convert_to_dict(log) for log in logs]

    async def get_failed_operations(
        self,
        db: AsyncSession,
        start_time: Optional[datetime] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        获取失败的操作
        
        Args:
            db: 数据库会话
            start_time: 开始时间
            limit: 返回数量限制
        
        Returns:
            失败操作列表
        """
        query = select(SystemLog).where(
            SystemLog.extra['success'].astext == 'false'
        )

        if start_time:
            query = query.where(SystemLog.created_at >= start_time)

        query = query.order_by(SystemLog.created_at.desc()).limit(limit)

        result = await db.execute(query)
        logs = result.scalars().all()

        return [self._convert_to_dict(log) for log in logs]

    async def get_security_events(
        self,
        db: AsyncSession,
        start_time: Optional[datetime] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        获取安全事件
        
        Args:
            db: 数据库会话
            start_time: 开始时间
            limit: 返回数量限制
        
        Returns:
            安全事件列表
        """
        critical_actions = [
            AuditAction.USER_DELETE.value,
            AuditAction.SENSITIVE_DATA_ACCESS.value,
            AuditAction.MASS_OPERATION.value,
            AuditAction.PERMISSION_GRANT.value,
            AuditAction.PERMISSION_REVOKE.value,
        ]

        # 简化查询，不使用JSON字段过滤
        query = select(SystemLog)

        if start_time:
            query = query.where(SystemLog.created_at >= start_time)

        query = query.order_by(SystemLog.created_at.desc()).limit(limit)

        result = await db.execute(query)
        logs = result.scalars().all()

        # 在内存中过滤
        filtered_logs = []
        for log in logs:
            if log.extra and isinstance(log.extra, dict):
                action = log.extra.get('action')
                if action in critical_actions:
                    filtered_logs.append(log)

        return [self._convert_to_dict(log) for log in filtered_logs]

    async def get_audit_statistics(
        self,
        db: AsyncSession,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """
        获取审计统计信息
        
        Args:
            db: 数据库会话
            start_time: 开始时间
            end_time: 结束时间
        
        Returns:
            统计信息字典
        """
        query = select(SystemLog)

        if start_time:
            query = query.where(SystemLog.created_at >= start_time)

        if end_time:
            query = query.where(SystemLog.created_at <= end_time)

        result = await db.execute(query)
        logs = result.scalars().all()

        # 统计信息
        total_operations = len(logs)
        failed_operations = 0
        user_counts = {}
        action_counts = {}

        for log in logs:
            # 统计失败操作
            if log.extra and isinstance(log.extra, dict):
                success = log.extra.get('success', True)
                if not success:
                    failed_operations += 1

                # 统计操作类型
                action = log.extra.get('action')
                if action:
                    action_counts[action] = action_counts.get(action, 0) + 1

            # 统计用户操作
            if log.user_id:
                user_counts[log.user_id] = user_counts.get(log.user_id, 0) + 1

        # 计算成功率
        success_rate = 1.0 - (failed_operations / total_operations) if total_operations > 0 else 0

        # 排序用户和操作
        top_users = sorted(user_counts.items(), key=lambda x: x[1], reverse=True)[:10]
        top_actions = sorted(action_counts.items(), key=lambda x: x[1], reverse=True)[:10]

        return {
            "total_operations": total_operations,
            "failed_operations": failed_operations,
            "success_rate": success_rate,
            "top_users": [
                {"user_id": user_id, "count": count}
                for user_id, count in top_users
            ],
            "top_actions": [
                {"action": action, "count": count}
                for action, count in top_actions
            ],
        }

    def _convert_to_dict(self, log: SystemLog) -> Dict[str, Any]:
        """
        将数据库日志对象转换为字典
        
        Args:
            log: 数据库日志对象
        
        Returns:
            日志字典
        """
        return {
            "id": log.id,
            "timestamp": log.created_at.isoformat() if log.created_at else None,
            "level": log.level,
            "message": log.message,
            "module": log.module,
            "function": log.function,
            "user_id": log.user_id,
            "ip_address": log.ip_address,
            "user_agent": log.user_agent,
            "extra": log.extra or {},
        }


# 全局安全审计日志记录器
security_audit_logger = SecurityAuditLogger()


# FastAPI中间件
async def audit_middleware(request, call_next):
    """
    审计日志中间件
    
    记录所有HTTP请求到审计日志
    """
    from fastapi import Request

    # 获取请求信息
    path = request.url.path
    method = request.method

    # 记录API请求
    if path.startswith("/api/"):
        user_id = request.state.user_id if hasattr(request.state, 'user_id') else None
        ip_address = request.client.host if request.client else None
        user_agent = request.headers.get("user-agent")

        response = await call_next(request)

        # 记录日志
        action = f"{method}_{path.replace('/', '_').strip('_')}"
        resource = path.split('/')[-1] if path != '/api/' else 'root'

        security_audit_logger.log(
            action=AuditAction(f"api_{method.lower()}"),
            level=AuditLevel.INFO,
            user_id=user_id,
            resource=resource,
            ip_address=ip_address,
            user_agent=user_agent,
            success=response.status_code < 400,
            details={
                "method": method,
                "path": path,
                "status_code": response.status_code,
            }
        )

        return response

    return await call_next(request)


# 装饰器
def audit_log(
    action: AuditAction,
    resource_param: Optional[str] = None,
    log_result: bool = False
):
    """
    审计日志装饰器
    
    Args:
        action: 操作类型
        resource_param: 资源ID参数名
        log_result: 是否记录结果
    
    Usage:
        @audit_log(AuditAction.AUDIT_RECORD_CREATE, "record_id")
        async def create_audit_record(record_id: str, data: dict):
            pass
    """
    def decorator(func):
        async def wrapper(*args, **kwargs):
            from fastapi import Request

            # 获取request对象
            request = None
            for arg in args:
                if isinstance(arg, Request):
                    request = arg
                    break

            # 获取用户信息
            user_id = getattr(request.state, 'user_id', None) if request else None
            ip_address = request.client.host if request and request.client else None
            user_agent = request.headers.get("user-agent") if request else None

            # 获取资源信息
            resource = func.__name__
            resource_id = kwargs.get(resource_param) if resource_param else None

            success = True
            error_message = None
            result = None

            try:
                result = await func(*args, **kwargs)
                return result

            except Exception as e:
                success = False
                error_message = str(e)
                raise

            finally:
                details = {
                    "function": func.__name__,
                }

                if log_result and result is not None:
                    details["result"] = str(result)[:1000]  # 限制长度

                security_audit_logger.log(
                    action=action,
                    level=AuditLevel.ERROR if not success else AuditLevel.INFO,
                    user_id=user_id,
                    resource=resource,
                    resource_id=str(resource_id) if resource_id else None,
                    details=details,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    success=success,
                    error_message=error_message
                )

        return wrapper

    return decorator
