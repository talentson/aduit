"""把同步阻塞的解析工作移出事件循环（docs/KNOWN_GAPS.md P2-1）。

为什么要有这一个出口：`DocumentService.extract_text` 是 `async def`，但它每个分支
调的都是同步实现（pdfplumber 逐页、python-docx、pandas、LibreOffice 子进程），
`workers=1` 时一份大 PDF 会把整站的心跳端点一起拖死。散落各处写 `to_thread`
一定漏，所以集中成一个函数，顺便统一超时与错误形状。

超时语义要说清楚：`asyncio.wait_for` 只能取消"等待"，Python 无法强杀线程，
所以超时后那次解析仍会在线程里跑完才被回收 —— 事件循环立刻恢复可用，
但 CPU/内存要等它自己结束。这是显式 503 换来的代价，不是隐藏问题的手段。
"""
from __future__ import annotations

import asyncio
import functools
import time
from collections.abc import Callable
from typing import Any

from app.core.errors import ServiceError, service_error
from app.core.logging import get_logger

logger = get_logger("audit.offload")

# 解析默认上限：比 LibreOffice 子进程的 60s 略长，比"用户等得起"短。
DEFAULT_PARSE_TIMEOUT_SECONDS: float = 90.0

# 依赖暂时不可用（超时 / 解析或 OCR 失败）要回 503，而不是 500。
# 500 读起来像"我们的 bug"，503 读起来像"稍后重试"，语义差别很重要。
UNAVAILABLE_STATUS_CODE: int = 503


def unavailable_error(
    service: str, message: str, details: dict[str, Any] | None = None
) -> ServiceError:
    """构造"服务暂时不可用"的 `ServiceError`（HTTP 503）。

    形状仍然由 `app/core/errors.py` 的 `service_error(...)` 决定 —— 这里只把状态码
    抬到 503：`ServiceError` 当前默认 500，而它没有 `status_code` 形参，改它的签名
    会波及全部调用方，所以在本模块（唯一的 503 生产者）里集中改这一个属性。
    """
    error = service_error(service, message, details)
    error.status_code = UNAVAILABLE_STATUS_CODE
    return error


async def run_blocking(
    fn: Callable[..., Any],
    *args: Any,
    timeout: float | None = None,
    label: str = "",
) -> Any:
    """在线程里跑同步函数，带超时；绝不占用事件循环。

    `fn` 必须是同步纯函数式的调用（自己开自己的临时文件/子进程），不得在内部
    碰 asyncio —— 否则会踩 `asyncio.run()` in a running loop 那条坑。
    """
    limit = timeout if timeout is not None else DEFAULT_PARSE_TIMEOUT_SECONDS
    name = label or getattr(fn, "__name__", "blocking-call")
    started = time.perf_counter()
    try:
        result = await asyncio.wait_for(
            asyncio.to_thread(functools.partial(fn, *args)), timeout=limit
        )
    except TimeoutError as e:
        # 显式失败：宁可 503，也不要"看起来成功了但结果为空"
        logger.error("解析超时（%s，上限 %.0fs）: %s", name, limit, e, exc_info=True)
        raise unavailable_error(
            "document_parse",
            f"文档解析超时（{name}，超过 {limit:.0f} 秒未完成）。"
            "请缩小文档或稍后重试；服务本身仍在运行。",
            details={"label": name, "timeout_seconds": limit},
        ) from e
    except Exception as e:
        logger.error("解析失败（%s）: %s", name, e, exc_info=True)
        raise unavailable_error(
            "document_parse",
            f"文档解析失败（{name}）：{e}",
            details={"label": name},
        ) from e
    elapsed_ms = (time.perf_counter() - started) * 1000
    logger.info("解析完成 %s 用时 %.0f ms", name, elapsed_ms)
    return result
