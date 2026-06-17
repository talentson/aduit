"""输入清洗器 - Round 86。

提供 HTML/SQL 标识符/路径/文件名的安全清洗。
"""
from __future__ import annotations

import html
import os
import re
import unicodedata
from pathlib import Path
from typing import Any


# 危险 HTML 标签与属性黑名单
_DANGEROUS_TAGS = {
    "script", "iframe", "object", "embed", "applet", "form",
    "meta", "link", "style", "base", "frame", "frameset",
}

_DANGEROUS_ATTRS = {
    "onload", "onerror", "onclick", "onmouseover", "onfocus",
    "onblur", "onchange", "onsubmit", "onkeydown", "onkeyup",
    "onkeypress", "style",
}


def sanitize_html(text: str, allow_tags: set[str] | None = None) -> str:
    """清洗 HTML 文本 - 移除危险标签与属性。

    Args:
        text: 原始 HTML
        allow_tags: 白名单标签(默认全部移除危险标签)
    """
    if not text:
        return text
    # 移除 script/style 块内容
    text = re.sub(
        r"<(script|style)[^>]*>.*?</\1>",
        "",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    # 移除危险标签(包括开闭标签)
    def _strip_tag(m: re.Match) -> str:
        tag = m.group(1).lower()
        if allow_tags and tag in allow_tags:
            return m.group(0)
        if tag in _DANGEROUS_TAGS:
            return ""
        return m.group(0)

    text = re.sub(
        r"<\s*/?\s*([a-zA-Z][a-zA-Z0-9]*)\b[^>]*>",
        _strip_tag,
        text,
        flags=re.IGNORECASE,
    )
    # 移除危险属性
    def _strip_attr(m: re.Match) -> str:
        attr = m.group(1).lower()
        if attr in _DANGEROUS_ATTRS:
            return ""
        return m.group(0)

    text = re.sub(
        r"\s+([a-zA-Z\-]+)\s*=\s*['\"][^'\"]*['\"]",
        _strip_attr,
        text,
    )
    return text


_SQL_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def sanitize_sql_identifier(name: str, max_length: int = 64) -> str:
    """校验并清洗 SQL 标识符(表名/列名)。

    Raises:
        ValueError: 标识符非法
    """
    if not name:
        raise ValueError("标识符不能为空")
    if len(name) > max_length:
        raise ValueError(f"标识符超过最大长度 {max_length}")
    if not _SQL_IDENTIFIER_RE.match(name):
        raise ValueError(f"非法 SQL 标识符: {name}")
    return name


def sanitize_path(path: str, base: str | None = None) -> str:
    """清洗并校验路径,防止目录穿越。

    Args:
        path: 用户提供的路径
        base: 允许的根目录;若提供,结果必须在 base 下
    """
    if not path:
        raise ValueError("路径不能为空")
    # 禁止 NUL 字节
    if "\x00" in path:
        raise ValueError("路径包含非法字符")
    # 规范化:仅折叠 ./ 与 ../(保留分隔符原样)
    parts: list[str] = []
    is_abs = path.startswith("/") or (len(path) >= 2 and path[1] == ":")
    for seg in re.split(r"[\\/]+", path):
        if seg in ("", "."):
            continue
        if seg == "..":
            if parts:
                parts.pop()
            else:
                raise ValueError(f"路径包含非法穿越: {path}")
        else:
            parts.append(seg)
    if is_abs and not parts:
        # 根目录
        return path[0] if path.startswith("/") else path[:2]
    if not parts:
        return "" if not is_abs else path
    sep = "\\" if "\\" in path else "/"
    prefix = path[: len(path) - len(path.lstrip("/\\"))] if path[0] in "/\\" else ""
    normalized = prefix + sep.join(parts)
    if base:
        base_norm = base.replace("\\", "/")
        full_norm = (base_norm.rstrip("/") + "/" + normalized.replace("\\", "/")).replace("//", "/")
        if not (full_norm == base_norm or full_norm.startswith(base_norm.rstrip("/") + "/")):
            raise ValueError(f"路径越界: {path}")
        return full_norm
    return normalized


_FILENAME_SAFE = re.compile(r"[^A-Za-z0-9._\-一-鿿]")


def sanitize_filename(name: str, max_length: int = 200, replacement: str = "_") -> str:
    """生成安全的文件名。

    - 移除路径分隔符
    - 替换不安全字符
    - 限制长度
    - 防止保留名
    """
    if not name:
        return "unnamed"
    # 移除路径分隔符
    name = name.replace("/", replacement).replace("\\", replacement)
    # 移除控制字符
    name = "".join(c for c in name if unicodedata.category(c)[0] != "C")
    # Unicode 标准化(NFC)
    name = unicodedata.normalize("NFC", name)
    # 替换不安全字符
    name = _FILENAME_SAFE.sub(replacement, name)
    # 折叠连续 ..(防路径穿越) - 必须在 strip 之前,否则 . 会先被吞掉
    name = re.sub(r"\.{2,}", replacement, name)
    # 防止首尾的点
    name = name.strip(" .") or "unnamed"
    # 若仅含替换字符(说明原始内容完全无效)
    if name and all(c == replacement for c in name):
        name = "unnamed"
    # 长度限制
    if len(name) > max_length:
        # 保留扩展名
        stem, ext = os.path.splitext(name)
        stem = stem[: max_length - len(ext)]
        name = stem + ext
    # 禁止 Windows 保留名
    upper = name.upper()
    reserved = {
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
    base_upper = upper.split(".")[0]
    if base_upper in reserved:
        name = "_" + name
    return name


def escape_sql_string(s: str) -> str:
    """转义 SQL 字符串字面量(仅用于日志/调试,不要直接拼 SQL)。"""
    return s.replace("'", "''")


__all__ = [
    "sanitize_html",
    "sanitize_sql_identifier",
    "sanitize_path",
    "sanitize_filename",
    "escape_sql_string",
]
