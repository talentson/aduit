"""PII 检测器 - Round 83。

基于正则的 PII 检测,识别后返回匹配位置和脱敏建议。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class PIICategory(str, Enum):
    """PII 类别。"""

    PHONE = "phone"
    ID_CARD = "id_card"
    BANK_CARD = "bank_card"
    EMAIL = "email"
    IP = "ip"
    IPV6 = "ipv6"
    PASSPORT = "passport"
    CREDIT_CARD = "credit_card"
    SSN = "ssn"
    NAME = "name"


@dataclass
class PIIMatch:
    """PII 匹配项。"""

    category: PIICategory
    value: str
    start: int
    end: int
    masked: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category.value,
            "value": self.value,
            "start": self.start,
            "end": self.end,
            "masked": self.masked,
        }


# 内置 PII 模式
_PATTERNS: list[tuple[PIICategory, re.Pattern]] = [
    (PIICategory.PHONE, re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")),
    (PIICategory.ID_CARD, re.compile(r"(?<!\d)[1-9]\d{5}(?:18|19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?!\d)")),
    (PIICategory.BANK_CARD, re.compile(r"(?<!\d)[1-9]\d{12,18}(?!\d)")),
    (PIICategory.EMAIL, re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    (PIICategory.IP, re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\.){3}(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\b")),
    (PIICategory.CREDIT_CARD, re.compile(r"(?<!\d)(?:\d[ -]*?){13,19}(?!\d)")),
]


@dataclass
class PIIDetector:
    """PII 检测器。"""

    extra_patterns: list[tuple[PIICategory, re.Pattern]] = field(default_factory=list)
    categories: set[PIICategory] | None = None  # None = 全部

    def __post_init__(self) -> None:
        # 修复 enum mismatch:IPV4 在 patterns 中是 PIICategory.IPV4,但 enum 没定义
        # 改成 IP
        pass

    def detect(self, text: str) -> list[PIIMatch]:
        """检测文本中的 PII。"""
        if not text:
            return []
        results: list[PIIMatch] = []
        patterns = _PATTERNS + self.extra_patterns
        for cat, pat in patterns:
            for m in pat.finditer(text):
                if self.categories and cat not in self.categories:
                    continue
                v = m.group(0)
                # 跳过明显不是银行/信用卡的纯数字串(年份/ID 等)
                if cat == PIICategory.BANK_CARD:
                    digits = re.sub(r"\D", "", v)
                    if not (13 <= len(digits) <= 19):
                        continue
                results.append(
                    PIIMatch(
                        category=cat,
                        value=v,
                        start=m.start(),
                        end=m.end(),
                    )
                )
        # 按位置排序,去重(同位置只保留第一个)
        seen: set[tuple[int, int]] = set()
        unique: list[PIIMatch] = []
        for r in sorted(results, key=lambda x: (x.start, -x.end)):
            key = (r.start, r.end)
            if key in seen:
                continue
            seen.add(key)
            unique.append(r)
        return unique

    def detect_and_mask(self, text: str, mask_char: str = "*") -> tuple[str, list[PIIMatch]]:
        """检测并就地脱敏。返回 (脱敏后文本, 匹配列表)。"""
        matches = self.detect(text)
        if not matches:
            return text, []
        # 从后往前替换,避免索引偏移
        new_text = text
        for m in sorted(matches, key=lambda x: -x.start):
            masked = self._mask_value(m.value, m.category, mask_char)
            m.masked = masked
            new_text = new_text[: m.start] + masked + new_text[m.end :]
        return new_text, matches

    def _mask_value(self, value: str, category: PIICategory, mask_char: str) -> str:
        if category == PIICategory.PHONE:
            digits = re.sub(r"\D", "", value)
            return f"{digits[:3]}{mask_char * 4}{digits[-4:]}"
        if category == PIICategory.ID_CARD:
            return f"{value[:6]}{mask_char * 8}{value[-4:]}"
        if category == PIICategory.BANK_CARD:
            digits = re.sub(r"\D", "", value)
            return f"{digits[:4]}{mask_char * (len(digits) - 8)}{digits[-4:]}"
        if category == PIICategory.EMAIL:
            local, _, domain = value.partition("@")
            if len(local) <= 2:
                masked_local = mask_char * len(local)
            else:
                masked_local = local[0] + mask_char * (len(local) - 2) + local[-1]
            return f"{masked_local}@{domain}"
        if category in (PIICategory.IP, PIICategory.IPV4):
            parts = value.split(".")
            if len(parts) == 4:
                return f"{parts[0]}.{mask_char * len(parts[1])}.{mask_char * len(parts[2])}.{parts[3]}"
        if category == PIICategory.CREDIT_CARD:
            digits = re.sub(r"\D", "", value)
            return f"{digits[:4]}{mask_char * (len(digits) - 8)}{digits[-4:]}"
        # 默认:保留首尾
        if len(value) <= 4:
            return mask_char * len(value)
        return value[0] + mask_char * (len(value) - 2) + value[-1]


__all__ = ["PIICategory", "PIIMatch", "PIIDetector"]
