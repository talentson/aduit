"""启动失败恢复器 (Round 9) — 自动重试 + 熔断。

设计要点:
  - 在 create_app() 内部调用 wrap_with_recovery()
  - 失败后最多重试 3 次,指数退避
  - 每次重试写入 data/.recovery_log
  - 仍失败时,把异常交给 _app_or_error() 处理(降级应用)
"""
from __future__ import annotations

import json
import time
import traceback
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from app.core.logging import get_logger

logger = get_logger("audit.recovery")

_RECOVERY_LOG = Path("./data/.recovery_log")
_MAX_RETRIES = 3
_BACKOFF_BASE = 0.5  # 秒


def _append_log(attempt: int, exc: BaseException) -> None:
    """记录每次重试。"""
    try:
        _RECOVERY_LOG.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "ts": datetime.now().isoformat(),
            "attempt": attempt,
            "type": type(exc).__name__,
            "message": str(exc),
            "trace": traceback.format_exc()[:1500],
        }
        with _RECOVERY_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass


def clear_recovery_log() -> None:
    """启动成功时清空日志。"""
    try:
        if _RECOVERY_LOG.exists():
            _RECOVERY_LOG.unlink()
    except Exception:
        pass


def wrap_with_recovery(fn: Callable[[], Any]) -> Any:
    """包装一个工厂函数(无参),失败时自动重试。

    Args:
        fn: 工厂函数,返回应用对象。调用时机由 main.py 控制。

    Returns:
        工厂函数的返回值。

    Raises:
        最后一次失败的异常(由 _app_or_error() 兜底)。
    """
    last_exc: BaseException | None = None
    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            result = fn()
            if attempt > 1:
                logger.info("Round 9: 第 %d 次重试成功", attempt)
            clear_recovery_log()
            return result
        except Exception as e:
            last_exc = e
            logger.warning("Round 9: 第 %d/%d 次启动失败: %s", attempt, _MAX_RETRIES, e)
            _append_log(attempt, e)
            if attempt < _MAX_RETRIES:
                backoff = _BACKOFF_BASE * (2 ** (attempt - 1))
                logger.info("Round 9: %.2fs 后重试...", backoff)
                time.sleep(backoff)
    # 所有重试都失败,抛出最后一次
    assert last_exc is not None
    raise last_exc


__all__ = ["wrap_with_recovery", "clear_recovery_log", "_RECOVERY_LOG"]
