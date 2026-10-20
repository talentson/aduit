"""把同步阻塞的解析工作移出事件循环（docs/KNOWN_GAPS.md P2-1）。

为什么要有这一个出口：`DocumentService.extract_text` 是 `async def`，但它每个分支
调的都是同步实现（pdfplumber 逐页、python-docx、pandas、LibreOffice 子进程），
`workers=1` 时一份大 PDF 会把整站的心跳端点一起拖死。散落各处写 `to_thread`
一定漏，所以集中成一个函数，顺便统一超时与错误形状。

超时语义要说清楚：`asyncio.wait_for` 只能取消"等待"，Python 无法强杀线程，
所以超时后那次解析仍会在线程里跑完才被回收 —— 事件循环立刻恢复可用，
但 CPU/内存要等它自己结束。这是显式 503 换来的代价，不是隐藏问题的手段。

线程池语义也要说清楚：本模块用**专用有界线程池**（`parse_max_workers`），
不再借用事件循环默认 executor —— 那个池同进程还要服务 OCR、embeddings、
同步任务；超时杀不掉的解析线程若占满默认池，会把全进程的后台工作一起饿死。
池满时新任务排队，**排队时间计入调用方超时**——back-pressure 是有意的。

上下文语义：线程池只保证"不在循环上跑"，`loop.run_in_executor` 并**不像
`asyncio.to_thread` 那样复制 contextvars**。本模块必须自己把调用方的上下文带进线程
（见 `run_blocking`），否则解析线程里打的每一行日志都会丢掉 `request_id`
（`app/middleware/request_id.py` 的 `RequestIDFilter` 只能从 contextvar 取值），
一个审计产品如果有自己的日志却对不上是哪次请求打的，就等于没有。
"""
from __future__ import annotations

import asyncio
import contextvars
import functools
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from app.core.config import get_settings
from app.core.errors import unavailable
from app.core.logging import get_logger

logger = get_logger("audit.offload")

# 解析默认上限：比 LibreOffice 子进程的 60s 略长，比"用户等得起"短。
DEFAULT_PARSE_TIMEOUT_SECONDS: float = 90.0

#: `run_blocking` 的默认故障归属。历史上它是**唯一**取值，所以嵌入超时也会顶着
#: "document_parse" 出去（收口轮工作项 2 的账）；现在仍作默认，调用点必须自己传。
DOCUMENT_PARSE_SERVICE: str = "document_parse"

# 专用有界线程池：解析/渲染这类超时后杀不掉的阻塞工作被隔离在这里。
# 收口轮工作项 2 起，**嵌入与模型加载也走这一个口子**
# （`app/knowledge/embedder.py` 的两处 encode 与 `store.py` 的建模型
#   以前是 `run_in_executor(None, …)` 且**没有超时**，嵌入端点挂起就等于请求挂起）。
# 代价要说清（N77）：这一族现在与解析共用 `parse_max_workers` 个槽位，
# 排队时间计入调用方超时 —— 池被占满时嵌入调用显式 503，而不是无限排队。
# 仍在默认 executor 上的：`app/services/ocr/base.py:111`、
# `app/services/knowledge_qa.py:278`、`sync_tasks`（N60 已记名，本轮不动）。
#
# 必须惰性创建、禁止模块导入时 get_settings()：本模块在 app.api.* 的导入链上，
# 导入期实例化 Settings 会让"生产配置非法"在 `import app.main` 阶段裸炸，
# 抢在 app/main.py 的 [FATAL] 应用初始化失败 守卫之前（tests/test_core.py 的
# TestProductionStartup 专门钉这条诊断路径）。首次 run_blocking 时创建，
# 池大小取当时的 settings.parse_max_workers，语义不变。
_POOL: ThreadPoolExecutor | None = None
_POOL_LOCK = threading.Lock()


def _get_pool() -> ThreadPoolExecutor:
    global _POOL
    if _POOL is None:
        with _POOL_LOCK:
            if _POOL is None:
                _POOL = ThreadPoolExecutor(
                    max_workers=get_settings().parse_max_workers,
                    thread_name_prefix="parse",
                )
    return _POOL


async def run_blocking(
    fn: Callable[..., Any],
    *args: Any,
    timeout: float | None = None,
    label: str = "",
    service: str = DOCUMENT_PARSE_SERVICE,
    what: str = "文档解析",
    remedy: str = "请缩小文档或稍后重试；服务本身仍在运行。",
) -> Any:
    """在线程里跑同步函数，带超时；绝不占用事件循环。

    使用模块级专用线程池（`_get_pool()`，上限 `settings.parse_max_workers`，
    首次调用时创建）：池满时排队，排队时间计入 `timeout`——这是有意的
    back-pressure，宁可这批工作显式 503，也不能让杀不掉的线程饿死默认
    executor 上的其它后台工作。

    `fn` 必须是同步纯函数式的调用（自己开自己的临时文件/子进程），不得在内部
    碰 asyncio —— 否则会踩 `asyncio.run()` in a running loop 那条坑。

    **故障归属跟着调用点走**（Phase 2 收口轮工作项 2；整枝的账：`service` 以前被
    硬编码成 `document_parse`，于是嵌入超时在错误体里冒充"文档解析"，
    `store.py` 只能自己重述一份文案，`ocr/registry.py` 干脆没重述）：
      - `service`：进 503 错误体的归属字段（`document_parse` / `ocr` / `vector_store` / …）；
      - `what`：文案里那一族动作的名字（"文档解析"/"嵌入计算"/…）；
      - `remedy`：给运维的处置建议，同样由调用点给，不在下游重述。
    默认值保持"文档解析"那一族的原文，所以既有调用方与既有断言一字不动。

    调用方的 contextvars（`request_id` 等）会被带进线程：线程池执行的是
    `copy_context().run(...)`，不是裸的 `fn(*args)`。
    """
    limit = timeout if timeout is not None else DEFAULT_PARSE_TIMEOUT_SECONDS
    name = label or getattr(fn, "__name__", "blocking-call")
    started = time.perf_counter()
    # 线程池必须在 try **之外**取：`_get_pool()` 第一次会实例化 Settings，
    # 配置非法（如 PARSE_MAX_WORKERS=99 越界）属于**部署期故障**，
    # 一旦被下面的 `except Exception` 接住，就会被重新包装成 503「文档解析失败」
    # 并把 pydantic 的校验文本送到客户端 —— 配置错误不许冒充解析故障。
    pool = _get_pool()
    try:
        loop = asyncio.get_running_loop()
        # contextvars 不会跟着 run_in_executor 走（asyncio.to_thread 才会复制），
        # 所以显式用调用方的上下文快照执行，解析线程里的日志才能带上 request_id。
        call = functools.partial(contextvars.copy_context().run, functools.partial(fn, *args))
        result = await asyncio.wait_for(
            loop.run_in_executor(pool, call), timeout=limit
        )
    except TimeoutError as e:
        # 显式失败：宁可 503，也不要"看起来成功了但结果为空"
        logger.error("%s超时（%s，上限 %.0fs）: %s", what, name, limit, e, exc_info=True)
        raise unavailable(
            service,
            f"{what}超时（{name}，超过 {limit:.0f} 秒未完成）。{remedy}",
            details={"label": name, "timeout_seconds": limit},
        ) from e
    except Exception as e:
        logger.error("%s失败（%s）: %s", what, name, e, exc_info=True)
        raise unavailable(
            service,
            f"{what}失败（{name}）：{e}",
            details={"label": name},
        ) from e
    elapsed_ms = (time.perf_counter() - started) * 1000
    logger.info("%s完成 %s 用时 %.0f ms", what, name, elapsed_ms)
    return result
