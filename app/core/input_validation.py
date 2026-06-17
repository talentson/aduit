"""输入验证强化 (R95) — 集中式校验工具。

涵盖:
  - 请求体大小限制
  - 字符串长度/字符集校验
  - SQL/命令注入特征检测
  - 文件名/路径安全校验

设计:
  - 纯函数,无副作用
  - 抛出 ValidationError 由全局 handler 转 422
"""
from __future__ import annotations

import re
from typing import Any

from app.core.exceptions import ValidationError


# ─── 大小限制 ───
MAX_BODY_SIZE_BYTES = 50 * 1024 * 1024        # 50MB 普通请求体上限
MAX_UPLOAD_SIZE_BYTES = 200 * 1024 * 1024     # 200MB 文件上传上限
MAX_STRING_LENGTH = 100_000                    # 100KB 文本字段上限
MAX_LIST_LENGTH = 10_000                       # 列表元素上限


def validate_body_size(size: int, max_size: int = MAX_BODY_SIZE_BYTES) -> None:
    """校验请求体大小。"""
    if size < 0:
        raise ValidationError("请求体大小非法", details={"size": size})
    if size > max_size:
        raise ValidationError(
            f"请求体过大: {size} bytes (上限 {max_size})",
            details={"size": size, "max_size": max_size},
        )


# ─── 字符串校验 ───
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def validate_string(
    value: Any,
    *,
    field: str = "value",
    max_length: int = MAX_STRING_LENGTH,
    min_length: int = 0,
    allow_none: bool = False,
    allow_control_chars: bool = False,
) -> str:
    """统一字符串字段校验。"""
    if value is None:
        if allow_none:
            return ""
        raise ValidationError(f"{field} 不能为空", details={"field": field})
    if not isinstance(value, str):
        raise ValidationError(f"{field} 必须是字符串", details={"field": field, "type": type(value).__name__})
    if len(value) < min_length:
        raise ValidationError(f"{field} 长度不足 {min_length}", details={"field": field, "min": min_length})
    if len(value) > max_length:
        raise ValidationError(f"{field} 超过最大长度 {max_length}", details={"field": field, "max": max_length, "actual": len(value)})
    if not allow_control_chars and _CONTROL_CHARS_RE.search(value):
        raise ValidationError(f"{field} 包含非法控制字符", details={"field": field})
    return value


def validate_list(
    value: Any,
    *,
    field: str = "value",
    max_length: int = MAX_LIST_LENGTH,
    item_max_length: int = MAX_STRING_LENGTH,
) -> list:
    """统一列表字段校验(对字符串元素也校验长度)。"""
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValidationError(f"{field} 必须是列表", details={"field": field})
    if len(value) > max_length:
        raise ValidationError(
            f"{field} 元素过多: {len(value)} (上限 {max_length})",
            details={"field": field, "count": len(value), "max": max_length},
        )
    for i, item in enumerate(value):
        if isinstance(item, str) and len(item) > item_max_length:
            raise ValidationError(
                f"{field}[{i}] 超过最大长度 {item_max_length}",
                details={"field": field, "index": i, "max": item_max_length},
            )
    return value


# ─── 注入检测 ───
# 常见 SQL 注入 / 命令注入 / XSS 模式(精确匹配,避免误报)
_INJECTION_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("sql_union", re.compile(r"\bunion\s+select\b", re.IGNORECASE)),
    ("sql_drop", re.compile(r"\bdrop\s+(table|database|schema)\b", re.IGNORECASE)),
    ("sql_insert", re.compile(r"\binsert\s+into\b", re.IGNORECASE)),
    ("sql_delete", re.compile(r"\bdelete\s+from\b", re.IGNORECASE)),
    ("sql_update", re.compile(r"\bupdate\s+\w+\s+set\b", re.IGNORECASE)),
    ("sql_comment", re.compile(r"(--\s|#\s|/\*.*?\*/)", re.IGNORECASE | re.DOTALL)),
    ("sql_exec", re.compile(r"\bexec\s*\(", re.IGNORECASE)),
    ("sql_or_true", re.compile(r"'\s*or\s+['\d]+['\s]*=\s*['\d]+", re.IGNORECASE)),
    ("cmd_chain", re.compile(r"[;&|`]\s*(rm|del|format|wget|curl|chmod|chown)\b", re.IGNORECASE)),
    ("cmd_subst", re.compile(r"\$\([^)]+\)|\${[^}]+}")),
    ("path_traversal", re.compile(r"\.\.[\\/]")),
    ("xss_script", re.compile(r"<\s*script\b", re.IGNORECASE)),
    ("xss_event", re.compile(r"\bon\w+\s*=\s*['\"]?(?:javascript|alert|eval|confirm|prompt)", re.IGNORECASE)),
    ("null_byte", re.compile(r"\x00")),
]


def detect_injection(text: str, *, strict: bool = False) -> list[str]:
    """检测文本中的注入特征。

    Args:
        text: 待检测文本
        strict: True 时任何匹配都返回;False 时只返回高危匹配

    Returns:
        匹配到的特征名列表(空列表表示安全)
    """
    if not text:
        return []
    hits: list[str] = []
    for name, pat in _INJECTION_PATTERNS:
        if pat.search(text):
            # 严格模式全报;非严格模式只报高危(SQL/命令/路径/NUL/XSS)
            if strict or name.startswith(("sql_", "cmd_", "path_", "null_", "xss_")):
                hits.append(name)
    return hits


def assert_safe_text(
    text: str,
    *,
    field: str = "text",
    strict: bool = False,
    allow_null_byte: bool = False,
) -> str:
    """断言文本不含注入特征,失败抛 ValidationError。"""
    if not text:
        return text
    if not allow_null_byte and "\x00" in text:
        raise ValidationError(f"{field} 包含 NUL 字节", details={"field": field})
    hits = detect_injection(text, strict=strict)
    if hits:
        raise ValidationError(
            f"{field} 包含可疑特征: {', '.join(hits)}",
            details={"field": field, "patterns": hits},
        )
    return text


# ─── Pydantic 集成 ───
SAFE_TEXT_FIELD = {
    "max_length": MAX_STRING_LENGTH,
    "description": f"纯文本,上限 {MAX_STRING_LENGTH} 字符,自动过滤控制字符",
}


__all__ = [
    "MAX_BODY_SIZE_BYTES",
    "MAX_UPLOAD_SIZE_BYTES",
    "MAX_STRING_LENGTH",
    "MAX_LIST_LENGTH",
    "validate_body_size",
    "validate_string",
    "validate_list",
    "detect_injection",
    "assert_safe_text",
    "SAFE_TEXT_FIELD",
]
