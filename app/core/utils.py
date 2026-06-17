"""跨模块工具 - 集中 ID/UUID/字符串处理。

所有 ID 处理统一通过此模块,避免散落各处的 _to_uuid_str 重复实现。
"""
from __future__ import annotations

import re
import uuid
from typing import Any


def to_uuid_str(value: Any) -> str:
    """安全地将值规范化为 UUID 字符串。

    规则:
      - None / 空字符串 → 抛 ValueError
      - uuid.UUID → str(uuid)
      - 已是合法 UUID 字符串 → 原样返回
      - 其他字符串 → 原样返回 (业务可接受短 ID)

    Raises:
        ValueError: 当值为 None 或空字符串
    """
    if value is None:
        raise ValueError("ID 不能为空")
    if isinstance(value, uuid.UUID):
        return str(value)
    s = str(value).strip()
    if not s:
        raise ValueError("ID 不能为空字符串")
    try:
        uuid.UUID(s)
        return s
    except (ValueError, AttributeError):
        return s


def safe_uuid(value: Any) -> uuid.UUID | None:
    """尽力转换为 UUID 对象,失败返回 None。"""
    if not value:
        return None
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        return None


def is_valid_uuid(value: Any) -> bool:
    """检查是否为合法 UUID (字符串或对象)。"""
    if not value:
        return False
    if isinstance(value, uuid.UUID):
        return True
    try:
        uuid.UUID(str(value))
        return True
    except (ValueError, TypeError, AttributeError):
        return False


def safe_str(value: Any, default: str = "", max_length: int | None = None) -> str:
    """安全转换为字符串,可指定最大长度截断。"""
    if value is None:
        return default
    s = str(value)
    if max_length is not None and len(s) > max_length:
        s = s[:max_length]
    return s


_EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")


def is_valid_email(value: str) -> bool:
    """简单邮箱格式校验。"""
    if not value or len(value) > 255:
        return False
    return bool(_EMAIL_RE.match(value))


__all__ = [
    "to_uuid_str",
    "safe_uuid",
    "is_valid_uuid",
    "safe_str",
    "is_valid_email",
]
