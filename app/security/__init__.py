"""安全子包 - Round 81。

模块:
  - masking:数据脱敏
  - pii:PII 检测与脱敏
  - headers:安全响应头
  - secrets:密钥检测
  - sanitizer:输入清洗
  - audit:审计日志
"""
from app.security.masking import MaskingEngine, mask_string, mask_dict, mask_pii
from app.security.pii import PIIDetector, PIICategory, PIIMatch
from app.security.headers import SecurityHeaders, DEFAULT_HEADERS
from app.security.secrets import SecretScanner, SecretType, SecretMatch, scan_text
from app.security.sanitizer import (
    sanitize_html,
    sanitize_sql_identifier,
    sanitize_path,
    sanitize_filename,
)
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
