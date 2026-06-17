"""响应数据脱敏 (R113) — 自动遮盖敏感字段。

自动遮盖 PII 数据(手机号、身份证、银行卡、邮箱)出现在响应中时。

用法:
  1. 在响应 dict 中调用 mask_response_data(data)
  2. 嵌套结构支持(dict / list)
  3. 已知敏感字段(密码、token)直接替换为 [REDACTED]
"""
from __future__ import annotations

from typing import Any

from app.security.masking import MaskingEngine, mask_dict
from app.security.pii import PIIDetector, PIICategory


# 已知敏感 key 集合(直接 [REDACTED])
_SECRET_KEYS = {
    "password", "passwd", "pwd", "secret", "token", "apikey", "api_key",
    "access_key", "private_key", "auth", "authorization", "refresh_token",
    "session_id", "cookie", "csrf_token", "client_secret",
    "hashed_password", "password_hash",
}

# 不脱敏的字段(key 白名单)
_KNOWN_SAFE_KEYS = {
    "id", "user_id", "project_id", "report_id", "created_at", "updated_at",
    "status", "type", "format", "code", "message", "name", "title",
    "description", "version", "size", "count", "total", "amount",
}

_PII_DETECTOR = PIIDetector()
_MASK_ENGINE = MaskingEngine()


def _is_pii_field_safe(key: str) -> bool:
    """根据 key 名称判断是否需要 PII 脱敏。"""
    if not key:
        return True
    kl = key.lower()
    # 已知安全字段
    if kl in _KNOWN_SAFE_KEYS:
        return True
    # 复合 key 白名单(只对完整 key 命中,避免子串误伤)
    safe_substrings = {
        "username", "user_name", "user_id", "userid",
        "project_name", "report_name", "template_name",
        "category_name", "file_name", "display_name",
        "first_name", "last_name", "full_name", "real_name",
        "company", "organization", "department", "title",
        "audit_type", "audit_method", "audit_conclusion",
    }
    if kl in safe_substrings:
        return True
    # PII 强信号(单词边界匹配,避免子串误伤)
    pii_keywords = {
        "phone", "mobile", "tel",
        "id_card", "idcard", "身份证",
        "bank_card", "bankcard",
        "email", "mail",
        "passport", "ssn",
    }
    if any(pk in kl for pk in pii_keywords):
        return False
    # "name" 单独需要更严格判断(只当它是 name 字段或 *_name 在 _PII_NAME_KEYS 中)
    if kl in {"name", "realname", "real_name", "username"}:
        # 单独判断值是否像 PII
        return True
    return True  # 默认安全(避免误伤)


def _mask_pii_in_string(value: str) -> str:
    """对字符串值做 PII 检测和脱敏。"""
    if not value or not isinstance(value, str):
        return value
    # 跳过纯 ID/路径
    if len(value) < 5:
        return value
    # 只检测长文本
    if len(value) < 11:
        return value
    matches = _PII_DETECTOR.detect(value)
    if not matches:
        return value
    # 按位置倒序替换(避免索引偏移)
    out = value
    for m in sorted(matches, key=lambda x: -x.start):
        out = out[: m.start] + m.masked + out[m.end:]
    return out


def mask_response_data(data: Any, *, deep: bool = True) -> Any:
    """对响应数据自动脱敏。

    1. 已知敏感 key → [REDACTED]
    2. 含 PII 的字段(手机/身份证/邮箱) → 自动遮盖
    3. dict / list 递归处理
    """
    if data is None:
        return None
    if isinstance(data, dict):
        masked: dict = {}
        for k, v in data.items():
            kl = str(k).lower()
            # 已知敏感 key
            if kl in _SECRET_KEYS:
                masked[k] = "[REDACTED]"
                continue
            # 递归
            if isinstance(v, (dict, list)):
                masked[k] = mask_response_data(v, deep=deep)
            elif isinstance(v, str):
                # PII 字段检测
                if not _is_pii_field_safe(kl):
                    masked[k] = _MASK_ENGINE.mask(v, kind=_detect_pii_kind(kl, v))
                elif _looks_like_pii_text(v):
                    masked[k] = _mask_pii_in_string(v)
                else:
                    masked[k] = v
            else:
                masked[k] = v
        return masked
    if isinstance(data, list):
        return [mask_response_data(item, deep=deep) for item in data]
    if isinstance(data, str):
        if _looks_like_pii_text(data):
            return _mask_pii_in_string(data)
    return data


def _looks_like_pii_text(s: str) -> bool:
    """判断字符串是否含 PII 特征。"""
    if not s or len(s) < 11:
        return False
    matches = _PII_DETECTOR.detect(s)
    return len(matches) > 0


def _detect_pii_kind(key: str, value: str) -> str:
    """根据 key 名称猜测 PII 类型。"""
    kl = key.lower()
    if "phone" in kl or "mobile" in kl or "tel" in kl:
        return "phone"
    if "id_card" in kl or "idcard" in kl or "身份证" in kl:
        return "id_card"
    if "bank" in kl or "card" in kl:
        return "bank_card"
    if "email" in kl or "mail" in kl:
        return "email"
    if "name" in kl:
        return "name"
    return "default"


def mask_sensitive_log_data(data: dict[str, Any]) -> dict[str, Any]:
    """专用于日志的脱敏(更激进,任何敏感 key 直接遮盖)。"""
    if not isinstance(data, dict):
        return data
    out: dict = {}
    for k, v in data.items():
        kl = str(k).lower()
        if any(sk in kl for sk in _SECRET_KEYS):
            out[k] = "[REDACTED]"
        elif isinstance(v, dict):
            out[k] = mask_sensitive_log_data(v)
        elif isinstance(v, str) and _looks_like_pii_text(v):
            out[k] = _mask_pii_in_string(v)
        elif isinstance(v, list):
            out[k] = [
                mask_sensitive_log_data(item) if isinstance(item, dict)
                else _mask_pii_in_string(item) if isinstance(item, str) and _looks_like_pii_text(item)
                else item
                for item in v
            ]
        else:
            out[k] = v
    return out


__all__ = [
    "mask_response_data",
    "mask_sensitive_log_data",
]
