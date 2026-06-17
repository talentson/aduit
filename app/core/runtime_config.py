"""R14: 环境变量 / 配置中心化辅助。

提供:
  - env_bool(name, default): 解析布尔环境变量(支持 1/true/yes/on)
  - env_str(name, default): 解析字符串环境变量
  - get_runtime_config(): 返回当前活跃的运行时配置摘要(便于 debug)
"""
from __future__ import annotations

import os
from typing import Any

from app.core.config import get_settings

_TRUTHY = frozenset({"1", "true", "yes", "on", "TRUE", "True", "YES", "ON"})
_FALSY = frozenset({"0", "false", "no", "off", "FALSE", "False", "NO", "OFF"})


def env_bool(name: str, default: bool = False) -> bool:
    """读取布尔环境变量。

    支持的真值: 1, true, yes, on (大小写不敏感)
    支持的假值: 0, false, no, off (大小写不敏感)
    未设置/无法识别: 返回 default
    """
    raw = os.environ.get(name)
    if raw is None:
        return default
    s = raw.strip().lower()
    if s in _TRUTHY:
        return True
    if s in _FALSY:
        return False
    return default


def env_str(name: str, default: str = "") -> str:
    """读取字符串环境变量,strip 前后空白。"""
    return os.environ.get(name, default).strip()


def get_runtime_config() -> dict[str, Any]:
    """返回当前活跃的 Settings 摘要(用于 debug / startup metrics)。

    不包含 secret_key 等敏感字段。
    """
    s = get_settings()
    return {
        "env": s.env,
        "debug": s.debug,
        "version": s.version,
        "host": s.host,
        "port": s.port,
        "log_level": s.log_level,
        "log_json": s.log_json,
        "log_disable_emoji": s.log_disable_emoji,
        "llm_provider": s.llm_provider,
        "llm_fallback_provider": s.llm_fallback_provider,
        "llm_auto_fallback_to_mock": s.llm_auto_fallback_to_mock,
        "chroma_force_repair": s.chroma_force_repair,
        "chroma_no_repair": s.chroma_no_repair,
        "ocr_backend": s.ocr_backend,
        "rate_limit_requests": s.rate_limit_requests,
        "cors_origins_count": len(s.cors_origins or []),
    }


__all__ = ["env_bool", "env_str", "get_runtime_config"]
