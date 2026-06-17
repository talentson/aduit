"""密钥扫描器 - Round 85。

检测文本中是否包含常见模式的密钥/令牌。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class SecretType(str, Enum):
    """密钥类型。"""

    AWS_ACCESS_KEY = "aws_access_key"
    AWS_SECRET_KEY = "aws_secret_key"
    GITHUB_TOKEN = "github_token"
    SLACK_TOKEN = "slack_token"
    JWT = "jwt"
    PRIVATE_KEY = "private_key"
    GENERIC_API_KEY = "generic_api_key"
    PASSWORD_ASSIGN = "password_assignment"
    DOCKER_AUTH = "docker_auth"


@dataclass
class SecretMatch:
    """密钥匹配项。"""

    type: SecretType
    value: str
    start: int
    end: int
    severity: str = "high"  # high / medium / low
    masked: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type.value,
            "value": self.value,
            "masked": self.masked,
            "start": self.start,
            "end": self.end,
            "severity": self.severity,
        }


_PATTERNS: list[tuple[SecretType, re.Pattern, str]] = [
    (SecretType.AWS_ACCESS_KEY, re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b"), "critical"),
    (SecretType.AWS_SECRET_KEY, re.compile(r"(?i)aws(.{0,20})?(secret|sk)[^a-z0-9].{0,5}['\"][0-9a-zA-Z/+]{40}['\"]"), "critical"),
    (SecretType.GITHUB_TOKEN, re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"), "high"),
    (SecretType.SLACK_TOKEN, re.compile(r"\bxox[abpr]-[0-9a-zA-Z]{10,48}\b"), "high"),
    (SecretType.JWT, re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"), "medium"),
    (SecretType.PRIVATE_KEY, re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----"), "critical"),
    (SecretType.GENERIC_API_KEY, re.compile(r"(?i)(api[_-]?key|apikey|access[_-]?key|secret[_-]?key)\s*[:=]\s*['\"]([a-zA-Z0-9_\-]{20,})['\"]"), "high"),
    (SecretType.PASSWORD_ASSIGN, re.compile(r"(?i)(password|passwd|pwd)\s*[:=]\s*['\"]([^'\"]{6,})['\"]"), "high"),
]


@dataclass
class SecretScanner:
    """密钥扫描器。"""

    enabled_types: set[SecretType] | None = None  # None = 全部
    min_severity: str = "low"

    _sev_order = {"critical": 3, "high": 2, "medium": 1, "low": 0}

    def scan(self, text: str) -> list[SecretMatch]:
        """扫描文本中的密钥。"""
        if not text:
            return []
        results: list[SecretMatch] = []
        for st, pat, sev in _PATTERNS:
            if self.enabled_types and st not in self.enabled_types:
                continue
            if self._sev_order.get(sev, 0) < self._sev_order.get(self.min_severity, 0):
                continue
            for m in pat.finditer(text):
                # password 匹配要取 group(2) 才是密码本身
                if st == SecretType.PASSWORD_ASSIGN or st == SecretType.GENERIC_API_KEY:
                    val = m.group(2) if m.lastindex and m.lastindex >= 2 else m.group(0)
                else:
                    val = m.group(0)
                results.append(
                    SecretMatch(
                        type=st,
                        value=val,
                        start=m.start(),
                        end=m.end(),
                        severity=sev,
                        masked=self._mask(val),
                    )
                )
        return results

    def is_clean(self, text: str) -> bool:
        """是否不含密钥。"""
        return len(self.scan(text)) == 0

    def _mask(self, value: str) -> str:
        if len(value) <= 8:
            return "*" * len(value)
        return value[:4] + "*" * (len(value) - 8) + value[-4:]


def scan_text(text: str) -> list[SecretMatch]:
    return SecretScanner().scan(text)


__all__ = ["SecretType", "SecretMatch", "SecretScanner", "scan_text"]
