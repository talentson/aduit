# OCR 注册中心契约（OCR_BACKENDS）

> 版本：v1 (R75+) | 来源：QW-9

## 模块清单

```
app/services/ocr/
├── __init__.py         # 公共导出（OcrBackend / OcrBackendAdapter / OcrResult / OcrRegistry）
├── base.py             # OcrBackend 枚举 + OcrResult + OcrBackendAdapter 抽象基类
├── registry.py         # OcrRegistry 优先级注册表 + OcrStats + get_ocr_registry 单例
├── paddle_ocr.py       # PaddleOcrBackend（中文最优）
├── easy_ocr.py         # EasyOcrBackend（多语言）
└── tesseract_ocr.py    # TesseractBackend（轻量回退）
```

## 后端实现

| 后端 | 适用场景 | 性能 | 准确度 | 依赖 |
|---|---|---|---|---|
| `paddle` | 中文文档 / 表格 / 竖排 / 手写 | CPU 单图 < 500ms；首次加载 5–15s | 高（PP-OCRv6） | `paddleocr>=3.7` + `paddlepaddle>=3.0` |
| `easy` | 多语言（80+） | CPU 1–3s；首次加载 30s+ | 中 | `easyocr` |
| `tesseract` | 简单英文 / 中文（`chi_sim+eng`） | CPU < 100ms；包 ~30MB | 中 | `pytesseract` + 系统 `tesseract-ocr` + `tesseract-ocr-chi-sim` |
| `none` | 全部不可用时的占位 | — | — | — |

`OcrBackend` 枚举（4 值）：

```python
class OcrBackend(str, Enum):
    PADDLE = "paddle"        # 优先级 1
    EASY = "easy"            # 优先级 2
    TESSERACT = "tesseract"  # 优先级 3
    NONE = "none"            # 全部不可用
```

## OcrBackendAdapter 协议

```python
# ─── 统一返回 ───
@dataclass(slots=True, frozen=True)
class OcrResult:
    text: str
    backend: OcrBackend
    confidence: float = 0.0
    blocks: list[dict[str, Any]] = []     # [{bbox, text, confidence}, ...]
    duration_ms: float = 0.0
    error: str | None = None
    @property
    def is_empty(self) -> bool: ...
    @property
    def is_success(self) -> bool: ...     # error is None and not is_empty

# ─── 输入类型 ───
OcrInput = Union[str, Path, bytes, PIL.Image.Image]

# ─── 抽象基类（子类必须实现 name / is_available / initialize / _recognize_sync） ───
class OcrBackendAdapter(abc.ABC):
    name: OcrBackend = OcrBackend.NONE
    _initialized: bool = False

    @abc.abstractmethod
    def is_available(self) -> bool: ...        # 检测依赖是否已安装
    @abc.abstractmethod
    def initialize(self) -> None: ...          # 加载模型（可能耗时，失败抛错）
    @abc.abstractmethod
    def _recognize_sync(self, source, **kw) -> OcrResult: ...

    async def recognize(self, source, **kw) -> OcrResult:
        # 内部用 loop.run_in_executor 包装同步调用，避免阻塞事件循环
        ...
    def prepare(self) -> None:
        # is_available → initialize → 标记可用；依赖缺失或初始化失败抛 RuntimeError
        ...
```

三个具体适配器（`PaddleOcrBackend` / `EasyOcrBackend` / `TesseractBackend`）均继承自 `OcrBackendAdapter`，并通过 `name` 字段标识自身。

## OcrRegistry 协议

```python
@dataclass(slots=True, frozen=True)
class OcrStats:
    total_calls: int = 0
    success_calls: int = 0
    failed_calls: int = 0
    fallbacks: int = 0                       # 降级次数
    avg_duration_ms: float = 0.0
    by_backend: dict[str, int] = {}          # {backend.value: count}


DEFAULT_PRIORITY: list[OcrBackend] = [PADDLE, EASY, TESSERACT]


class OcrRegistry:
    def __init__(self, priority: list[OcrBackend] | None = None) -> None: ...
        # 读取环境变量 OCR_BACKEND，强制指定后端（paddle|easy|tesseract）
    @property
    def active_backend(self) -> OcrBackend | None: ...   # 当前已激活（已初始化）的后端
    @property
    def stats(self) -> OcrStats: ...
    async def initialize(self) -> None:
        # 仅初始化第一个可用的后端（节省资源），其余作为热备
        # 强制指定时只尝试该后端
    async def recognize(self, source: OcrInput, **kw) -> OcrResult:
        # 主流程：active_backend → 调用；失败 → _try_fallback
        # 全失败 → OcrResult(text="", backend=NONE, error="所有 OCR 后端均失败")
    async def recognize_text(self, source: OcrInput, **kw) -> str: ...   # 只返回 text
    async def _try_fallback(self, failed, source, **kw) -> OcrResult: ...

# 全局单例（首次调用惰性初始化并 prepare 首个可用后端）
async def get_ocr_registry() -> OcrRegistry: ...
def reset_ocr_registry() -> None: ...       # 仅测试使用
```

## 选路策略

1. **默认优先级**：`paddle` → `easy` → `tesseract`（`OcrRegistry.DEFAULT_PRIORITY`）。
2. **强制指定**：通过环境变量 `OCR_BACKEND=paddle|easy|tesseract` 覆盖（无效值被忽略）。
3. **初始化策略**：仅 `prepare()` 第一个可用的后端，其余按需动态激活（热备）。
4. **运行期降级**：当前后端识别失败（含异常）时按优先级列表尝试其它后端，统计 `OcrStats.fallbacks += 1`。
5. **全部失败**：返回 `OcrResult(text="", backend=OcrBackend.NONE, error="所有 OCR 后端均失败")`。

## 外部 API

| 端点 | 方法 | 说明 |
|---|---|---|
| `/api/v1/document/ocr/recognize` | POST | 单文件识别（PDF / 图片），内部走 `await get_ocr_registry()` |
| `/api/v1/document/ocr/status` | GET | 后端可用性 + 优先级摘要（`get_ocr_backend_info`） |
| `/api/v1/document/ocr/stats` | GET | `OcrStats` JSON 序列化（`registry.stats`） |

> 详细路由前缀见 `app/api/document.py`（`@router.get/post("/ocr/…")`）。

## 配置项

| 来源 | 字段 | 说明 |
|---|---|---|
| `settings.ocr_max_image_mb` | int | 图片大小上限（默认 10MB） |
| `settings.ocr_backend` | str | 后端偏好（默认 `"paddle"`），与 `OCR_BACKEND` 环境变量作用一致 |
| `OCR_BACKEND` (env) | `"paddle"` / `"easy"` / `"tesseract"` | 进程级强制后端 |
| `PaddleOcrBackend(lang="ch", use_angle_cls=True, use_gpu=False, enable_mkldnn=True, show_log=False)` | — | PaddleOCR 初始化参数 |
| `EasyOcrBackend(lang_list=None, gpu=False)` | — | EasyOCR 初始化参数（默认按需推导） |
| `TesseractBackend(lang="chi_sim+eng")` | — | Tesseract 语言组合 |

## 错误码 / 失败模式

| 场景 | 行为 |
|---|---|
| 依赖未安装 | `backend.is_available()` 返回 `False` → registry 跳过该后端 |
| 初始化抛异常 | `backend.prepare()` 抛 `RuntimeError` → registry 跳过 |
| 识别过程异常 | `backend.recognize` 内部捕获 → 返回 `OcrResult(error=str(e))` |
| 当前后端失败 + 有其它热备 | `_try_fallback` 遍历剩余后端，统计 `fallbacks += 1` |
| 全部后端失败 | `OcrResult(text="", backend=NONE, error="所有 OCR 后端均失败")` |
| 未调用 `initialize` 之前调用 `recognize` | `registry` 自动惰性调用 `initialize()` |
