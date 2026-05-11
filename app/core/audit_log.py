import json
from app.core.logger import logger
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

# logger migrated to app.core.logger
class AuditLogger:
    """审计操作日志记录器"""

    def __init__(self, log_dir: str = "app/data/audit_history"):
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.log_file = self.log_dir / "audit_operations.json"
        self.security_log_file = self.log_dir / "security_events.json"
        self._file_lock = threading.Lock()

    def log_operation(
        self,
        user_id: int,
        username: str,
        operation: str,
        resource: str,
        success: bool,
        details: Optional[Dict[str, Any]] = None,
        error_message: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ):
        """记录操作日志"""
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "user_id": user_id,
            "username": username,
            "operation": operation,
            "resource": resource,
            "success": success,
            "details": details or {},
            "error_message": error_message,
            "ip_address": ip_address,
            "user_agent": user_agent,
        }

        # 写入日志文件
        try:
            with self._file_lock:
                # 读取现有日志
                logs = []
                if self.log_file.exists():
                    with open(self.log_file, "r", encoding="utf-8") as f:
                        try:
                            logs = json.load(f)
                        except json.JSONDecodeError:
                            logs = []

                # 添加新日志
                logs.append(log_entry)

                # 保持日志文件大小合理，只保留最近10000条记录
                if len(logs) > 10000:
                    logs = logs[-10000:]

                # 写入文件
                with open(self.log_file, "w", encoding="utf-8") as f:
                    json.dump(logs, f, ensure_ascii=False, indent=2)

            # 同时记录到系统日志
            log_message = f"User {username} ({user_id}) performed {operation} on {resource} - {'Success' if success else 'Failed'}"
            if success:
                logger.info(log_message)
            else:
                logger.error(f"{log_message}: {error_message}")

        except Exception as e:
            logger.error(f"Failed to log operation: {str(e)}")

    def log_security_event(
        self,
        event_type: str,
        severity: str,
        message: str,
        user_id: Optional[int] = None,
        username: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        """记录安全事件日志"""
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "event_type": event_type,
            "severity": severity,
            "message": message,
            "user_id": user_id,
            "username": username,
            "ip_address": ip_address,
            "user_agent": user_agent,
            "details": details or {},
        }

        # 写入安全事件日志文件
        try:
            with self._file_lock:
                # 读取现有日志
                logs = []
                if self.security_log_file.exists():
                    with open(self.security_log_file, "r", encoding="utf-8") as f:
                        try:
                            logs = json.load(f)
                        except json.JSONDecodeError:
                            logs = []

                # 添加新日志
                logs.append(log_entry)

                # 保持日志文件大小合理，只保留最近10000条记录
                if len(logs) > 10000:
                    logs = logs[-10000:]

                # 写入文件
                with open(self.security_log_file, "w", encoding="utf-8") as f:
                    json.dump(logs, f, ensure_ascii=False, indent=2)

            # 同时记录到系统日志
            if severity == "CRITICAL":
                logger.critical(f"SECURITY: {message}")
            elif severity == "HIGH":
                logger.error(f"SECURITY: {message}")
            elif severity == "MEDIUM":
                logger.warning(f"SECURITY: {message}")
            else:
                logger.info(f"SECURITY: {message}")

        except Exception as e:
            logger.error(f"Failed to log security event: {str(e)}")

    def get_security_logs(self, limit: int = 100, offset: int = 0) -> list:
        """获取安全事件日志"""
        try:
            if self.security_log_file.exists():
                with open(self.security_log_file, "r", encoding="utf-8") as f:
                    logs = json.load(f)
                    return logs[offset : offset + limit]
            return []
        except Exception as e:
            logger.error(f"Failed to get security logs: {str(e)}")
            return []

    def get_security_events_by_type(self, event_type: str, limit: int = 100) -> list:
        """获取指定类型的安全事件"""
        try:
            if self.security_log_file.exists():
                with open(self.security_log_file, "r", encoding="utf-8") as f:
                    logs = json.load(f)
                    event_logs = [log for log in logs if log.get("event_type") == event_type]
                    return event_logs[-limit:]
            return []
        except Exception as e:
            logger.error(f"Failed to get security events by type: {str(e)}")
            return []

    def get_logs(self, limit: int = 100, offset: int = 0) -> list:
        """获取操作日志"""
        try:
            if self.log_file.exists():
                with open(self.log_file, "r", encoding="utf-8") as f:
                    logs = json.load(f)
                    return logs[offset : offset + limit]
            return []
        except Exception as e:
            logger.error(f"Failed to get logs: {str(e)}")
            return []

    def get_user_logs(self, user_id: int, limit: int = 100) -> list:
        """获取指定用户的操作日志"""
        try:
            if self.log_file.exists():
                with open(self.log_file, "r", encoding="utf-8") as f:
                    logs = json.load(f)
                    user_logs = [log for log in logs if log.get("user_id") == user_id]
                    return user_logs[-limit:]
            return []
        except Exception as e:
            logger.error(f"Failed to get user logs: {str(e)}")
            return []

    def get_operation_logs(self, operation: str, limit: int = 100) -> list:
        """获取指定操作的日志"""
        try:
            if self.log_file.exists():
                with open(self.log_file, "r", encoding="utf-8") as f:
                    logs = json.load(f)
                    operation_logs = [log for log in logs if log.get("operation") == operation]
                    return operation_logs[-limit:]
            return []
        except Exception as e:
            logger.error(f"Failed to get operation logs: {str(e)}")
            return []


# 全局审计日志记录器实例
audit_logger = AuditLogger()
