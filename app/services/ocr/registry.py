"""OCR backend registry - priority-based selection with graceful degradation.

设计目标:
  - 按优先级尝试后端: paddle → easy → tesseract
  - 后端不可用时自动降级,无需上层处理
  - 单例模式: 进程级共享 reader 池
  - 配置覆盖: 允许通过设置指定首选后端
"""
from __future__ import annotations

import os
import threading
from dataclasses import dataclass
from typing import Any

from app.core.logging import get_logger
from app.core.offload import run_blocking
from app.services.ocr.base import OcrBackend, OcrBackendAdapter, OcrInput, OcrResult

logger = get_logger("audit.ocr.registry")

#: 503 错误体里的故障归属。收口轮工作项 2 之前，`run_blocking` 把 `service`
#: 硬编码成 `document_parse`，于是"OCR 后端起不来"在错误体里冒充文档解析，
#: 而 `store.py` 那边只能自己重述一份文案（同一个形状两处说法不一）。
#: 归属跟着调用点走：这里就是 OCR。
OCR_SERVICE = "ocr"

# `app/core/offload.py` 的专用线程池 thread_name_prefix="parse"（见该文件 `_get_pool`）。
_PARSE_THREAD_PREFIX = "parse"


def _caller_is_already_off_the_loop() -> bool:
    """当前线程是否已经不在事件循环线程上（具体地：已在解析池线程里）。

    为什么要单独判这一条：解析池线程里可能存在**自己** `asyncio.run()` 出来的临时
    loop（既有写法见 `app/services/bank_flow_analyzer.py` 的 OCR 分支与
    `app/services/bid_doc_parser.py`）。从那种 loop 里再调 `run_blocking`，等于
    让一个已经占着解析池槽位的线程去排队等第二个槽位——4 个并发就把自己锁死。
    已经在线程里了，就直接把同步核心跑完：阻塞的是这个线程，不是服务循环，
    这正是 P2-1 想要的结果。
    """
    return threading.current_thread().name.startswith(_PARSE_THREAD_PREFIX)


# 后端优先级顺序 - PaddleOCR 最高优先级
DEFAULT_PRIORITY: list[OcrBackend] = [
    OcrBackend.PADDLE,
    OcrBackend.EASY,
    OcrBackend.TESSERACT,
]


@dataclass(slots=True, frozen=True)
class OcrStats:
    """OCR 调用统计 - 用于监控与降级决策。"""

    total_calls: int = 0
    success_calls: int = 0
    failed_calls: int = 0
    fallbacks: int = 0  # 降级次数
    avg_duration_ms: float = 0.0
    by_backend: dict[str, int] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.by_backend is None:
            # frozen dataclass 不允许直接赋值,改用 object.__setattr__
            object.__setattr__(self, "by_backend", {})


class OcrRegistry:
    """OCR 后端注册表(单例)。

    用法:
        registry = OcrRegistry()
        result = await registry.recognize("image.png")

    内部:
        - 按优先级维护已初始化的后端
        - 首个可用的后端完成识别即返回
        - 全部失败时返回错误结果
    """

    def __init__(self, priority: list[OcrBackend] | None = None) -> None:
        self._priority: list[OcrBackend] = list(priority or DEFAULT_PRIORITY)
        self._backends: dict[OcrBackend, OcrBackendAdapter] = {}
        # 后端准备与统计的互斥量必须是**线程锁**而不是 asyncio.Lock：
        # 同步入口 `recognize_sync()` 跑在解析池线程里，那里没有、也不该有
        # `async with`。两条路径（异步 `recognize()` / 同步 `recognize_sync()`）
        # 共用同一份 `_stats`，所以只能有一把锁。锁内只做纯 Python 记账
        # （dataclass 重建 + 字典赋值），无 IO、无 await，持有时间是微秒级。
        #
        # 这里**不再**放 asyncio.Lock：旧版 initialize 用 `async with self._lock`
        # 串行化，而本类的初始化现在既可能在服务循环上、也可能在解析线程自建的
        # 临时 loop 上发生（见 `_caller_is_already_off_the_loop`），一把
        # asyncio.Lock 跨两个 loop 用正是它不该存在的理由。`threading.Lock`
        # 对两种调用方都成立。
        self._prepare_lock = threading.Lock()
        self._stats_lock = threading.Lock()
        self._initialized = False
        self._stats = OcrStats()
        # 强制指定后端(环境变量 OCR_BACKEND=paddle|easy|tesseract)
        forced = os.environ.get("OCR_BACKEND", "").strip().lower()
        if forced:
            try:
                self._forced_backend = OcrBackend(forced)
                logger.info("OCR 后端被环境变量强制指定: %s", forced)
            except ValueError:
                self._forced_backend = None
        else:
            self._forced_backend = None

    @property
    def active_backend(self) -> OcrBackend | None:
        """返回当前已激活的后端(已初始化且可用)。"""
        for backend_name in self._priority:
            if backend_name in self._backends:
                return backend_name
        return None

    @property
    def stats(self) -> OcrStats:
        return self._stats

    async def initialize(self) -> None:
        """初始化所有可用后端(按优先级)——**不在事件循环上做**。

        为什么这条属于 P2-1：`_create_backend` 的模块 import 与 `prepare()`
        （`is_available()` 里 `import paddleocr/easyocr/tesseract`，
        `initialize()` 里加载模型）全是秒级的同步工作，旧实现直接串在协程里
        跑完，分派 A 实测第一次 OCR 调用给事件循环留下 **534ms** 的单次空洞
        —— 和"一份 PDF 把整站心跳拖死"是同一个病，只是形状更短。
        现在把它整体交给解析线程池；已在解析线程里的调用方走同步核心，
        不去排第二个槽位（见 `_caller_is_already_off_the_loop`）。
        """
        if self._initialized:
            return
        if _caller_is_already_off_the_loop():
            self._ensure_backends_sync()
            return
        await run_blocking(
            self._ensure_backends_sync,
            label="ocr.initialize",
            service=OCR_SERVICE,
            what="OCR 后端准备",
            remedy="请检查 OCR 依赖（paddleocr/easyocr/tesseract）是否可用；服务本身仍在运行。",
        )

    def _ensure_backends_sync(self) -> None:
        """后端准备核心：纯同步、幂等、线程安全。

        - 仅初始化第一个可用的后端(节省资源)
        - 其余作为热备,在 `recognize()` / `recognize_sync()` 失败时动态激活
        """
        if self._initialized:
            return
        with self._prepare_lock:
            if self._initialized:
                return
            self._initialized = True

            # 如果强制指定了后端,只尝试该后端
            if self._forced_backend is not None:
                self._priority = [self._forced_backend]

            for backend_name in self._priority:
                backend = self._create_backend(backend_name)
                if backend is None:
                    continue
                try:
                    backend.prepare()
                    self._backends[backend_name] = backend
                    logger.info("OCR 后端激活: %s", backend_name.value)
                    # 首个可用后端就够了,其余热备
                    break
                except Exception as e:
                    logger.warning(
                        "OCR 后端 %s 初始化失败: %s", backend_name.value, e,
                    )

            if not self._backends:
                logger.error("所有 OCR 后端均不可用,系统将降级返回空文本")

    def _create_backend(self, name: OcrBackend) -> OcrBackendAdapter | None:
        """按名称创建后端实例。"""
        if name == OcrBackend.PADDLE:
            from app.services.ocr.paddle_ocr import PaddleOcrBackend
            return PaddleOcrBackend()
        if name == OcrBackend.EASY:
            from app.services.ocr.easy_ocr import EasyOcrBackend
            return EasyOcrBackend()
        if name == OcrBackend.TESSERACT:
            from app.services.ocr.tesseract_ocr import TesseractBackend
            return TesseractBackend()
        return None

    def _record_stats(self, result: OcrResult) -> None:
        """把一次识别结果计入统计（同步/异步两条路径共用同一口径）。"""
        with self._stats_lock:
            total = self._stats.total_calls + 1
            success = self._stats.success_calls + (1 if result.is_success else 0)
            failed = self._stats.failed_calls + (0 if result.is_success else 1)
            by_b = dict(self._stats.by_backend)
            by_b[result.backend.value] = by_b.get(result.backend.value, 0) + 1
            avg = (
                (self._stats.avg_duration_ms * self._stats.total_calls + result.duration_ms)
                / total
            )
            self._stats = OcrStats(
                total_calls=total,
                success_calls=success,
                failed_calls=failed,
                fallbacks=self._stats.fallbacks,
                avg_duration_ms=avg,
                by_backend=by_b,
            )

    def _count_fallback(self) -> None:
        """热备后端被激活一次就计一次（与异步侧旧写法同口径）。"""
        with self._stats_lock:
            self._stats = OcrStats(
                total_calls=self._stats.total_calls,
                success_calls=self._stats.success_calls,
                failed_calls=self._stats.failed_calls,
                fallbacks=self._stats.fallbacks + 1,
                avg_duration_ms=self._stats.avg_duration_ms,
                by_backend=dict(self._stats.by_backend),
            )

    def _no_backend_result(self) -> OcrResult:
        return OcrResult(
            text="",
            backend=OcrBackend.NONE,
            error="无可用 OCR 后端",
        )

    def _all_failed_result(self) -> OcrResult:
        return OcrResult(
            text="",
            backend=OcrBackend.NONE,
            error="所有 OCR 后端均失败",
        )

    def _activate_standby_backend_sync(self, backend_name: OcrBackend) -> OcrBackendAdapter | None:
        """热备后端的"检测 + 准备 + 登记"核心：**纯同步、两条调用路径共用**。

        `recognize_sync()` 侧原来把这三步直接串在 `_try_fallback_sync()` 里，
        `recognize()` 侧则串在协程里 —— 后者正是 F-5.1 要修的洞（见 `_try_fallback`）。
        抽成一个同步核心之后，异步侧只能经 `run_blocking` 进来，
        两侧的语义（含统计与日志）就不可能再各自漂移。

        失败一律**内消化**成"这个后端不能用"（返回 `None` + 一条 warning），
        不往外抛：`run_blocking` 会把线程里的异常统一翻成 503 形状的 `AppError`，
        而"某个热备后端装不上"从来不是服务不可用，是降级链上的一次正常尝试。
        """
        try:
            backend = self._create_backend(backend_name)
            if backend is None or not backend.is_available():
                return None
            backend.prepare()
        except Exception as e:
            logger.warning("降级后端 %s 不可用: %s", backend_name.value, e)
            return None
        self._backends[backend_name] = backend
        logger.info("OCR 降级到后端: %s", backend_name.value)
        return backend

    def _try_fallback_sync(self, failed: OcrBackend, source: OcrInput, **kwargs: Any) -> OcrResult:
        """`_try_fallback()` 的同步孪生：热备后端的激活与识别都不碰事件循环。

        降级顺序按 `self._priority`（默认 `paddle → easy → tesseract`），
        逐个跳过"刚刚失败的那一个"，其余交给 `_activate_standby_backend_sync()`
        （`is_available()` → `prepare()` → 登记），再 `recognize_sync()` 重认；
        任一后端识别成功即返回，全部失败返回 `error="所有 OCR 后端均失败"`。
        与异步侧一致：**热备成功只加 `fallbacks`，不重复计入 `total_calls`**
        （那一次已经在主后端记过了）。
        """
        for backend_name in self._priority:
            if backend_name == failed:
                continue
            backend = self._activate_standby_backend_sync(backend_name)
            if backend is None:
                continue
            self._count_fallback()
            try:
                result = backend.recognize_sync(source, **kwargs)
            except Exception as e:
                # 识别本身抛异常（真实后端的 `_recognize_sync` 会）：只作废这一个后端，
                # 点名留下 warning 后继续往下一个热备试 —— 与异步侧 `_try_fallback` 同形状。
                logger.warning("降级后端 %s 识别失败: %s", backend_name.value, e)
                continue
            if result.is_success:
                return result
        # 全部失败
        return self._all_failed_result()

    async def _try_fallback(
        self, failed: OcrBackend, source: OcrInput, **kwargs: Any
    ) -> OcrResult:
        """当前后端失败时,尝试其他后端 —— **准备过程不占事件循环**（Fix round 1 F-5.1）。

        `backend.is_available()` 与 `backend.prepare()` 是秒级的同步工作
        （`import paddleocr/easyocr/tesseract` + 加载模型），旧实现把它们直接串在
        协程里 —— 那与 B0.2 修掉的 `initialize()` 空洞是同一件事，只是触发条件换成
        "主后端刚好失败"，于是本机平时跑不到、真出事时正好卡住整站心跳。
        现在整体走 `_activate_standby_backend_sync()`：服务循环上 `run_blocking`，
        已经在解析线程里的调用方直接跑同步核心（同 `initialize()` 的口径，
        不去排第二个槽位）。识别本身仍用适配器的 `await recognize()`
        （它在调用方那个 loop 的 executor 里跑），两条路径的形状不变。
        """
        for backend_name in self._priority:
            if backend_name == failed:
                continue
            if _caller_is_already_off_the_loop():
                backend = self._activate_standby_backend_sync(backend_name)
            else:
                backend = await run_blocking(
                    self._activate_standby_backend_sync,
                    backend_name,
                    label=f"ocr.fallback_prepare.{backend_name.value}",
                    service=OCR_SERVICE,
                    what="OCR 降级后端准备",
                    remedy="请检查该 OCR 后端依赖是否可用；服务本身仍在运行。",
                )
            if backend is None:
                continue
            self._count_fallback()
            try:
                result = await backend.recognize(source, **kwargs)
            except Exception as e:
                logger.warning("降级后端 %s 识别失败: %s", backend_name.value, e)
                continue
            if result.is_success:
                return result
        # 全部失败
        return self._all_failed_result()

    def recognize_sync(self, source: OcrInput, **kwargs: Any) -> OcrResult:
        """**公开**的同步识别入口：语义与 `recognize()` 完全一致，含热备降级。

        给谁用：已经跑在线程里的调用方（`app/api/document.py` 的扫描件 PDF 兜底
        整体在解析线程池里，那里不能 `await`）。这类调用方此前只能读
        `registry._backends` 再调 `backend._recognize_sync`——私有访问版本丢掉的是
        **热备降级**：主后端失败时异步侧会按 `paddle → easy → tesseract`
        （`DEFAULT_PRIORITY`，可被环境变量 `OCR_BACKEND` 强制成单后端）依次惰性
        `prepare()` 其它后端并重认，而私有访问版本是"这一页作废、整篇继续"。
        对审计产品来说这两种行为的差别就是"证据少了一页"，所以这里复刻完整语义。

        失败语义（与 `recognize()` 一致，永远返回 `OcrResult`，不抛）:
          - 无任何可用后端 → `backend=NONE`, `error="无可用 OCR 后端"`
          - 主后端异常/空结果 → 依次尝试其它后端；全部失败
            → `backend=NONE`, `error="所有 OCR 后端均失败"`
          - 统计口径：主后端那次计入 `total_calls`/`success|failed_calls`/`by_backend`，
            热备激活另计 `fallbacks`（不重复计 `total_calls`）。

        本函数**会阻塞调用线程**（首次使用的 import + `prepare()` 是秒级的，
        识别本身是 CPU 密集），因此只允许在线程内调用；从事件循环上调它就是
        把 P2-1 又请回来。异步调用方请用 `recognize()`。
        """
        self._ensure_backends_sync()

        active_name = self.active_backend
        if active_name is None:
            return self._no_backend_result()

        active = self._backends.get(active_name)
        if active is None:
            return self._no_backend_result()

        try:
            result = active.recognize_sync(source, **kwargs)
        except Exception as e:
            logger.warning("OCR 后端 %s 调用异常: %s", active_name.value, e)
            result = OcrResult(
                text="",
                backend=active_name,
                error=str(e),
            )

        self._record_stats(result)

        if not result.is_success and len(self._priority) > 1:
            return self._try_fallback_sync(active_name, source, **kwargs)

        return result

    async def recognize(self, source: OcrInput, **kwargs: Any) -> OcrResult:
        """识别输入,自动选择最优后端并处理降级。

        Returns:
            OcrResult - 始终返回,失败时 text="" 且 error 非空
        """
        if not self._initialized:
            await self.initialize()

        # 按优先级尝试已激活的后端
        active_name = self.active_backend
        if active_name is None:
            return self._no_backend_result()

        # F-5.2：与 `recognize_sync()` 走同一条取值路径。旧写法是 `self._backends[active_name]`，
        # 两条路径一旦漂移（`active_backend` 认"在 dict 里"、这里认"键一定在"），
        # 异步侧就会 KeyError 而同步侧只会规规矩矩回"无可用后端"。
        active = self._backends.get(active_name)
        if active is None:
            return self._no_backend_result()

        try:
            result = await active.recognize(source, **kwargs)
        except Exception as e:
            logger.warning("OCR 后端 %s 调用异常: %s", active_name.value, e)
            result = OcrResult(
                text="",
                backend=active_name,
                error=str(e),
            )

        # 更新统计
        self._record_stats(result)

        # 失败时尝试降级
        if not result.is_success and len(self._priority) > 1:
            return await self._try_fallback(active_name, source, **kwargs)

        return result

    async def recognize_text(self, source: OcrInput, **kwargs: Any) -> str:
        """便捷方法: 只返回识别文本(降级为字符串)。"""
        result = await self.recognize(source, **kwargs)
        return result.text


# ─── 全局单例 ───
_REGISTRY: OcrRegistry | None = None
# 同样是线程锁而不是 asyncio.Lock：`get_ocr_registry()` 既可能在服务循环上被
# await，也可能在解析线程自建的临时 loop 上被 await（`app/services/bid_doc_parser.py`
# 的 OCR 分支）。一把 asyncio.Lock 跨两个 loop 等待会直接炸。锁内只构造对象
# （读环境变量、建锁），真正的秒级准备工作在锁**外**由 `initialize()` 完成。
_REGISTRY_LOCK = threading.Lock()


async def get_ocr_registry() -> OcrRegistry:
    """获取全局 OCR 注册表(单例,惰性初始化)。"""
    global _REGISTRY
    if _REGISTRY is None:
        with _REGISTRY_LOCK:
            if _REGISTRY is None:
                _REGISTRY = OcrRegistry()
    # initialize() 幂等，且已经把 import + prepare() 挪进解析线程池；
    # 不在锁内 await 它，避免"初始化排队 90s"把单例创建一起卡住。
    await _REGISTRY.initialize()
    return _REGISTRY


def reset_ocr_registry() -> None:
    """重置全局注册表(仅供测试使用)。"""
    global _REGISTRY
    _REGISTRY = None
