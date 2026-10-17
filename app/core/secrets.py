"""密钥中心化 - 统一管理敏感配置 (R19)。

设计要点:
  - 所有"敏感字段"统一在此校验
  - 启动时一次校验,失败抛 ValueError 让 main.py 阻断启动
  - 提供 mask() 函数用于脱敏展示
  - 与 app.core.config 协同,不强耦合
"""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger("audit.secrets")


# 敏感字段列表(用于脱敏和审计)
SENSITIVE_FIELDS: tuple[str, ...] = (
    "secret_key",
    "deepseek_api_key",
    "redis_url",
    "default_admin_password",
)


def _is_placeholder(value: str) -> bool:
    """检查是否占位符/空。"""
    if not value:
        return True
    lower = value.lower()
    return any(
        marker in lower
        for marker in (
            "change", "please", "placeholder", "your-",
            "your_", "example", "todo", "fix-me", "fixme",
            "test-key", "temp-", "demo-", "weak",
        )
    )


def validate_secrets(settings: Settings | None = None) -> list[str]:
    """校验所有敏感字段。返回错误列表(空 = 全部 OK)。"""
    settings = settings or get_settings()
    errors: list[str] = []
    is_prod = settings.is_production

    # SECRET_KEY 已在 config.py model_post_init 校验,这里只补充严格检查
    if not settings.secret_key or len(settings.secret_key) < 32:
        errors.append("SECRET_KEY 缺失或过短 (<32 字符)")

    # 生产模式: 强校验
    if is_prod:
        for field in ("deepseek_api_key", "redis_url"):
            v = getattr(settings, field, "")
            if not v or _is_placeholder(str(v)):
                errors.append(f"生产环境 {field} 必须显式配置")

    if errors:
        for e in errors:
            logger.error("[ERROR] Secrets 校验失败: %s", e)
    else:
        logger.info("[OK] Secrets 校验通过")

    return errors


def assert_secrets_valid() -> None:
    """启动时调用,失败则抛 RuntimeError 让 main.py 阻断启动。"""
    errors = validate_secrets()
    if errors:
        raise RuntimeError(
            "敏感配置校验失败:\n  - " + "\n  - ".join(errors)
        )


def mask(value: str, *, head: int = 4, tail: int = 4) -> str:
    """脱敏字符串:保留前 N + 省略 + 后 N。

    Examples:
        "abcdef123456" -> "abcd...3456"
        "short"        -> "***"
    """
    if not value:
        return ""
    if len(value) <= head + tail:
        return "*" * len(value)
    return f"{value[:head]}...{value[-tail:]}"


def masked_settings_dict(fields: Iterable[str] = SENSITIVE_FIELDS) -> dict[str, Any]:
    """返回 settings 的脱敏字典,供 /api/v1/health/config 端点使用。"""
    settings = get_settings()
    out: dict[str, Any] = {}
    for f in fields:
        v = getattr(settings, f, "")
        if isinstance(v, str):
            out[f] = mask(v) if v else "(empty)"
        else:
            out[f] = "(non-string)"
    return out


__all__ = [
    "SENSITIVE_FIELDS",
    "validate_secrets",
    "assert_secrets_valid",
    "mask",
    "masked_settings_dict",
]
