"""
日志管理模块

该模块负责设置和配置应用的日志系统，包括：
- 控制台日志输出
- 文件日志记录
- 统一的日志格式
- 日志轮转支持（防止磁盘空间耗尽）
- PII（个人身份信息）过滤（防止敏感信息泄露）

提供了便捷的setup_logger函数来创建和配置日志记录器。
"""

import logging
import logging.handlers
import os
import re
import sys
import json
import uuid
from datetime import datetime
from pathlib import Path
from contextvars import ContextVar

# Correlation ID for request tracing
correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="")


class CorrelationFilter(logging.Filter):
    """Inject correlation_id into log records."""

    def filter(self, record):
        record.correlation_id = correlation_id_var.get() or "-"
        return True


class JSONFormatter(logging.Formatter):
    """Structured JSON log formatter for production."""

    def format(self, record):
        log_entry = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "correlation_id": getattr(record, "correlation_id", "-"),
        }
        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(log_entry, ensure_ascii=False)


class PIIFilter(logging.Filter):
    """个人身份信息(PII)过滤器，用于在日志中红acting敏感数据"""
    
    # 定义PII模式及其替换内容
    PII_PATTERNS = [
        # 电子邮件
        (r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', '[EMAIL_REDACTED]'),
        # 中国手机号
        (r'1[3-9]\d{9}', '[PHONE_REDACTED]'),
        # 身份证号（18位）
        (r'[1-9]\d{5}(19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{3}[0-9Xx]', '[ID_CARD_REDACTED]'),
        # 银行卡号（简化模式，实际可能需要更复杂的校验）
        (r'\d{16,19}', '[BANK_CARD_REDACTED]'),
        # 可能的密码或密钥模式（示例）
        (r'(?i)(password|secret|key|token)["\']?\s*[:=]\s*["\']?[^\s]+', r'\1="[REDACTED]"'),
    ]
    
    def filter(self, record: logging.LogRecord) -> bool:
        """过滤日志记录，红acting敏感信息"""
        if hasattr(record, 'msg') and isinstance(record.msg, str):
            message = record.msg
            for pattern, replacement in self.PII_PATTERNS:
                message = re.sub(pattern, replacement, message, flags=re.IGNORECASE)
            record.msg = message
        # 也处理args中的字符串
        if hasattr(record, 'args') and record.args:
            new_args = []
            for arg in record.args:
                if isinstance(arg, str):
                    for pattern, replacement in self.PII_PATTERNS:
                        arg = re.sub(pattern, replacement, arg, flags=re.IGNORECASE)
                new_args.append(arg)
            record.args = tuple(new_args)
        return True


def setup_logger(name: str = "audit_system", level: int = logging.INFO, json_format: bool = False) -> logging.Logger:
    """Configure logging system with optional JSON output and correlation ID tracking."""
    logger = logging.getLogger(name)
    logger.setLevel(level)

    if logger.handlers:
        has_pii_filter = any(isinstance(f, PIIFilter) for f in logger.filters)
        if not has_pii_filter:
            logger.addFilter(PIIFilter())
        return logger

    if json_format:
        formatter = JSONFormatter()
    else:
        formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - [%(correlation_id)s] - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    logger.addFilter(PIIFilter())
    logger.addFilter(CorrelationFilter())

    return logger


logger = setup_logger()
