"""安全子包 - Round 81。

模块:
  - masking:数据脱敏
  - pii:PII 检测与脱敏
  - headers:安全响应头
  - secrets:密钥检测
  - sanitizer:输入清洗
  - audit:审计日志
"""
from app.security.audit import (
    AuditEvent,
    AuditEventType,
    AuditLogger,
    AuditSeverity,
    AuditSink,
    CallbackSink,
    InMemorySink,
    JsonFileSink,
    filter_events,
    verify_hash_chain,
)
from app.security.headers import DEFAULT_HEADERS, SecurityHeaders
from app.security.masking import MaskingEngine, mask_dict, mask_pii, mask_string
from app.security.pii import PIICategory, PIIDetector, PIIMatch
from app.security.sanitizer import (
    sanitize_filename,
    sanitize_html,
    sanitize_path,
    sanitize_sql_identifier,
)
from app.security.secrets import SecretMatch, SecretScanner, SecretType, scan_text

__all__ = [
    "MaskingEngine",
    "mask_string",
    "mask_dict",
    "mask_pii",
    "PIIDetector",
    "PIICategory",
    "PIIMatch",
    "SecurityHeaders",
    "DEFAULT_HEADERS",
    "SecretScanner",
    "SecretType",
    "SecretMatch",
    "scan_text",
    "sanitize_html",
    "sanitize_sql_identifier",
    "sanitize_path",
    "sanitize_filename",
    "AuditEvent",
    "AuditEventType",
    "AuditLogger",
    "AuditSeverity",
    "AuditSink",
    "CallbackSink",
    "InMemorySink",
    "JsonFileSink",
    "filter_events",
    "verify_hash_chain",
]
