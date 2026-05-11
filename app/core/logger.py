"""
统一日志模块 — 基于 loguru

提供:
- PII过滤
- Correlation ID 追踪
- 结构化日志输出
- 兼容原有 setup_logger 接口
"""

import re
import sys
from contextvars import ContextVar
from loguru import logger as _loguru_logger

correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="")

PII_PATTERNS = [
    (r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', '[EMAIL_REDACTED]'),
    (r'1[3-9]\d{9}', '[PHONE_REDACTED]'),
    (r'[1-9]\d{5}(19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{3}[0-9Xx]', '[ID_CARD_REDACTED]'),
    (r'\d{16,19}', '[BANK_CARD_REDACTED]'),
    (r'(?i)(password|secret|key|token)["\']?\s*[:=]\s*["\']?[^\s]+', r'\1="[REDACTED]"'),
]


def _redact_pii(message: str) -> str:
    for pattern, replacement in PII_PATTERNS:
        message = re.sub(pattern, replacement, message, flags=re.IGNORECASE)
    return message


def _pii_filter(record: dict) -> bool:
    message = record["message"]
    if isinstance(message, str):
        record["message"] = _redact_pii(message)
    cid = correlation_id_var.get()
    record["extra"]["correlation_id"] = cid if cid else "-"
    return True


_loguru_logger.remove()
_loguru_logger.add(
    sys.stdout,
    format="{time:YYYY-MM-DD HH:mm:ss} - {name} - {level} - [{extra[correlation_id]}] - {message}",
    level="INFO",
    enqueue=True,
    filter=_pii_filter,
)


def setup_logger(name: str = "audit_system", level: str = "INFO", json_format: bool = False):
    return _loguru_logger


logger = _loguru_logger