"""数据脱敏 - Round 82。

支持:
  - 中国大陆手机号 / 身份证 / 银行卡
  - 邮箱 / 姓名
  - 自定义保留位
  - 字典/列表深度脱敏
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


@dataclass
class MaskingEngine:
    """脱敏引擎。"""

    keep_prefix: int = 3
    keep_suffix: int = 4
    mask_char: str = "*"
    sensitive_keys: set[str] = field(default_factory=lambda: {
        "password", "passwd", "pwd", "secret", "token", "apikey",
        "api_key", "access_key", "private_key", "auth", "authorization",
    })

    def mask(self, value: str, kind: str = "default") -> str:
        """按类型脱敏字符串。"""
        if not value:
            return value
        if kind == "phone":
            return self._mask_chinese_phone(value)
        if kind == "id_card":
            return self._mask_id_card(value)
        if kind == "bank_card":
            return self._mask_bank_card(value)
        if kind == "email":
            return self._mask_email(value)
        if kind == "name":
            return self._mask_name(value)
        return self._mask_default(value)

    def _mask_default(self, s: str) -> str:
        if len(s) <= self.keep_prefix + self.keep_suffix:
            return self.mask_char * len(s)
        prefix = s[: self.keep_prefix]
        suffix = s[-self.keep_suffix :] if self.keep_suffix else ""
        middle = self.mask_char * max(2, len(s) - self.keep_prefix - self.keep_suffix)
        return f"{prefix}{middle}{suffix}"

    def _mask_chinese_phone(self, s: str) -> str:
        # 11 位中国大陆手机号:前 3 + **** + 后 4
        digits = re.sub(r"\D", "", s)
        if len(digits) == 11 and digits.startswith("1"):
            return f"{digits[:3]}****{digits[-4:]}"
        return self._mask_default(s)

    def _mask_id_card(self, s: str) -> str:
        # 18 位身份证:前 6 + ******** + 后 4
        digits = re.sub(r"\D", "", s)
        if len(digits) == 15:
            return f"{digits[:6]}******{digits[-3:]}"
        if len(digits) == 18:
            return f"{digits[:6]}********{digits[-4:]}"
        return self._mask_default(s)

    def _mask_bank_card(self, s: str) -> str:
        digits = re.sub(r"\D", "", s)
        if 13 <= len(digits) <= 19:
            return f"{digits[:4]}{'*' * (len(digits) - 8)}{digits[-4:]}"
        return self._mask_default(s)

    def _mask_email(self, s: str) -> str:
        if "@" not in s:
            return self._mask_default(s)
        local, domain = s.split("@", 1)
        if len(local) <= 2:
            masked_local = self.mask_char * len(local)
        else:
            masked_local = local[0] + self.mask_char * (len(local) - 2) + local[-1]
        return f"{masked_local}@{domain}"

    def _mask_name(self, s: str) -> str:
        # 中文姓名:保留姓,其余 *
        if not s:
            return s
        if len(s) == 1:
            return s
        if len(s) == 2:
            return s[0] + self.mask_char
        return s[0] + self.mask_char * (len(s) - 2) + s[-1]

    def mask_value(self, value: Any) -> Any:
        """智能脱敏(自动识别类型)。"""
        if not isinstance(value, str):
            return value
        if re.fullmatch(r"1[3-9]\d{9}", re.sub(r"\D", "", value)):
            return self._mask_chinese_phone(value)
        if re.fullmatch(r"\d{17}[\dXx]", value):
            return self._mask_id_card(value)
        if "@" in value and "." in value.split("@", 1)[1]:
            return self._mask_email(value)
        return value

    def mask_dict(
        self,
        data: dict[str, Any],
        recursive: bool = True,
    ) -> dict[str, Any]:
        """脱敏字典(根据 key 名判断是否敏感)。"""
        result: dict[str, Any] = {}
        for k, v in data.items():
            key_lower = k.lower()
            if any(s in key_lower for s in self.sensitive_keys):
                result[k] = "******" if not v else self.mask_default(str(v))
            elif recursive and isinstance(v, dict):
                result[k] = self.mask_dict(v, recursive=recursive)
            elif recursive and isinstance(v, list):
                result[k] = [
                    self.mask_dict(x, recursive=recursive) if isinstance(x, dict)
                    else self.mask_value(x) if isinstance(x, str)
                    else x
                    for x in v
                ]
            elif isinstance(v, str):
                result[k] = self.mask_value(v)
            else:
                result[k] = v
        return result

    def mask_default(self, s: str) -> str:
        return self._mask_default(s)


# ─── 模块级便捷函数 ───
_default_engine = MaskingEngine()


def mask_string(value: str, kind: str = "default") -> str:
    return _default_engine.mask(value, kind)


def mask_dict(data: dict[str, Any]) -> dict[str, Any]:
    return _default_engine.mask_dict(data)


def mask_pii(value: str) -> str:
    """自动识别并脱敏 PII。"""
    return _default_engine.mask_value(value)


__all__ = ["MaskingEngine", "mask_string", "mask_dict", "mask_pii"]
