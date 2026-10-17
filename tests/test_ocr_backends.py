"""OCR 后端测试 - 覆盖抽象层、注册表、降级链、配置。

测试覆盖:
  - OcrBackend 枚举与 OcrResult 数据结构
  - 每个后端适配器的 is_available / 初始化失败处理
  - 注册表优先级与降级行为
  - OCR 同步/异步执行路径
"""
from __future__ import annotations

import sys
import types
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

# ─── 跳过 paddle/easyocr/tesseract 真实依赖 ───
# 测试使用 mock 替代实际 OCR 引擎


class TestOcrBackend:
    """OCR 后端枚举测试。"""

    def test_backends_defined(self) -> None:
        from app.services.ocr.base import OcrBackend

        assert OcrBackend.PADDLE.value == "paddle"
        assert OcrBackend.EASY.value == "easy"
        assert OcrBackend.TESSERACT.value == "tesseract"
        assert OcrBackend.NONE.value == "none"

    def test_default_priority(self) -> None:
        from app.services.ocr.base import OcrBackend
        from app.services.ocr.registry import DEFAULT_PRIORITY

        assert DEFAULT_PRIORITY[0] == OcrBackend.PADDLE  # PaddleOCR 优先级最高
        assert DEFAULT_PRIORITY[1] == OcrBackend.EASY
        assert DEFAULT_PRIORITY[2] == OcrBackend.TESSERACT


class TestOcrResult:
    """OcrResult 数据结构测试。"""

    def test_empty_result(self) -> None:
        from app.services.ocr.base import OcrBackend, OcrResult

        r = OcrResult(text="", backend=OcrBackend.PADDLE)
        assert r.is_empty is True
        assert r.is_success is False

    def test_success_result(self) -> None:
        from app.services.ocr.base import OcrBackend, OcrResult

        r = OcrResult(text="审计报告", backend=OcrBackend.PADDLE, confidence=0.95)
        assert r.is_empty is False
        assert r.is_success is True
        assert r.confidence == 0.95

    def test_error_result(self) -> None:
        from app.services.ocr.base import OcrBackend, OcrResult

        r = OcrResult(text="", backend=OcrBackend.PADDLE, error="model not loaded")
        assert r.is_success is False
        assert r.error == "model not loaded"

    def test_whitespace_only(self) -> None:
        from app.services.ocr.base import OcrBackend, OcrResult

        r = OcrResult(text="   \n  ", backend=OcrBackend.PADDLE)
        assert r.is_empty is True
        assert r.is_success is False


class TestBackendAvailability:
    """后端可用性检测。"""

    def test_paddle_unavailable_when_not_installed(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from app.services.ocr import paddle_ocr

        # 模拟 paddleocr 未安装
        with patch.dict(sys.modules, {"paddleocr": None}):
            backend = paddle_ocr.PaddleOcrBackend()
            assert backend.is_available() is False

    def test_paddle_available_when_installed(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from app.services.ocr import paddle_ocr

        fake_module = types.ModuleType("paddleocr")
        monkeypatch.setitem(sys.modules, "paddleocr", fake_module)
        backend = paddle_ocr.PaddleOcrBackend()
        assert backend.is_available() is True

    def test_easy_unavailable_when_not_installed(self) -> None:
        from app.services.ocr import easy_ocr

        with patch.dict(sys.modules, {"easyocr": None}):
            backend = easy_ocr.EasyOcrBackend()
            assert backend.is_available() is False

    def test_tesseract_unavailable_when_not_installed(self) -> None:
        from app.services.ocr import tesseract_ocr

        with patch.dict(sys.modules, {"pytesseract": None}):
            backend = tesseract_ocr.TesseractBackend()
            assert backend.is_available() is False


class TestPaddleOcrBackend:
    """PaddleOCR 后端测试。"""

    def test_initialize_raises_when_missing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from app.services.ocr import paddle_ocr

        # 模拟 paddleocr 未安装
        with patch.dict(sys.modules, {"paddleocr": None}):
            backend = paddle_ocr.PaddleOcrBackend()
            with pytest.raises(RuntimeError, match="paddleocr 未安装"):
                backend.initialize()

    def test_initialize_raises_when_load_fails(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from app.services.ocr import paddle_ocr

        fake = types.ModuleType("paddleocr")

        def _boom(*args: Any, **kwargs: Any) -> None:
            raise OSError("model file not found")

        fake.PaddleOCR = _boom
        monkeypatch.setitem(sys.modules, "paddleocr", fake)

        backend = paddle_ocr.PaddleOcrBackend()
        with pytest.raises(RuntimeError, match="PaddleOCR 初始化失败"):
            backend.initialize()

    def test_prepare_succeeds_when_installed(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from app.services.ocr import paddle_ocr

        fake_ocr = MagicMock()
        fake = types.ModuleType("paddleocr")
        fake.PaddleOCR = MagicMock(return_value=fake_ocr)
        monkeypatch.setitem(sys.modules, "paddleocr", fake)

        backend = paddle_ocr.PaddleOcrBackend()
        backend.prepare()
        assert backend.initialized is True
        assert backend._ocr is fake_ocr

    def test_recognize_parses_paddle_v2_format(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from app.services.ocr import paddle_ocr

        # 模拟 PaddleOCR 返回 2.x 格式
        fake_ocr = MagicMock()
        fake_ocr.ocr = MagicMock(return_value=[[
            ([[0, 0], [100, 0], [100, 20], [0, 20]], ("审计报告", 0.98)),
            ([[0, 30], [50, 30], [50, 50], [0, 50]], ("超概算", 0.85)),
        ]])
        fake = types.ModuleType("paddleocr")
        fake.PaddleOCR = MagicMock(return_value=fake_ocr)
        monkeypatch.setitem(sys.modules, "paddleocr", fake)

        backend = paddle_ocr.PaddleOcrBackend()
        backend.prepare()
        result = backend._recognize_sync("dummy.png")

        assert result.backend.value == "paddle"
        assert "审计报告" in result.text
        assert "超概算" in result.text
        assert result.confidence > 0
        assert len(result.blocks) == 2
        assert result.error is None


class TestEasyOcrBackend:
    """EasyOCR 后端测试。"""

    def test_initialize_raises_when_missing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from app.services.ocr import easy_ocr

        with patch.dict(sys.modules, {"easyocr": None}):
            backend = easy_ocr.EasyOcrBackend()
            with pytest.raises(RuntimeError, match="EasyOCR 初始化失败"):
                backend.initialize()

    def test_recognize_parses_easyocr_format(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from app.services.ocr import easy_ocr

        fake_reader = MagicMock()
        fake_reader.readtext = MagicMock(return_value=[
            ([[0, 0], [100, 0], [100, 20], [0, 20]], "审计报告", 0.92),
            ([[0, 30], [50, 30], [50, 50], [0, 50]], "超概算", 0.88),
        ])
        fake = types.ModuleType("easyocr")
        fake.Reader = MagicMock(return_value=fake_reader)
        monkeypatch.setitem(sys.modules, "easyocr", fake)

        backend = easy_ocr.EasyOcrBackend()
        backend.prepare()
        result = backend._recognize_sync("dummy.png")

        assert result.backend.value == "easy"
        assert "审计报告" in result.text
        assert result.confidence == pytest.approx(0.90, abs=0.01)


class TestTesseractBackend:
    """Tesseract 后端测试。"""

    def test_initialize_raises_when_missing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from app.services.ocr import tesseract_ocr

        with patch.dict(sys.modules, {"pytesseract": None}):
            backend = tesseract_ocr.TesseractBackend()
            with pytest.raises(RuntimeError, match="Tesseract 不可用"):
                backend.initialize()

    def test_recognize_success(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from app.services.ocr import tesseract_ocr

        fake_pt = types.ModuleType("pytesseract")
        fake_pt.get_tesseract_version = MagicMock(return_value="5.0.0")
        fake_pt.image_to_string = MagicMock(return_value="审计报告 文本")
        monkeypatch.setitem(sys.modules, "pytesseract", fake_pt)

        # mock PIL.Image.open
        from PIL import Image
        fake_img = Image.new("RGB", (10, 10))

        backend = tesseract_ocr.TesseractBackend()
        backend.prepare()
        result = backend._recognize_sync(fake_img)

        assert result.backend.value == "tesseract"
        assert result.text == "审计报告 文本"
        assert result.error is None


class TestOcrRegistry:
    """注册表测试 - 优先级与降级。"""

    @pytest.fixture(autouse=True)
    def reset_singleton(self) -> Any:
        from app.services.ocr.registry import reset_ocr_registry

        reset_ocr_registry()
        yield
        reset_ocr_registry()

    @pytest.mark.asyncio
    async def test_no_backend_when_none_available(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from app.services.ocr import easy_ocr, paddle_ocr, tesseract_ocr
        from app.services.ocr.registry import OcrRegistry

        with patch.object(paddle_ocr.PaddleOcrBackend, "is_available", return_value=False), \
             patch.object(easy_ocr.EasyOcrBackend, "is_available", return_value=False), \
             patch.object(tesseract_ocr.TesseractBackend, "is_available", return_value=False):
            reg = OcrRegistry()
            await reg.initialize()
            assert reg.active_backend is None
            result = await reg.recognize("dummy.png")
            assert result.is_success is False
            assert "无可用" in (result.error or "")

    @pytest.mark.asyncio
    async def test_paddle_preferred_over_easy(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """PaddleOCR 存在时应优先于 EasyOCR。"""
        from app.services.ocr import easy_ocr, paddle_ocr
        from app.services.ocr.registry import OcrRegistry

        # prepare() = is_available() + initialize()，因此必须同时 patch
        # initialize：只 patch is_available 时，registry 仍会调用真实的
        # initialize()，在未安装 paddleocr 的机器上抛 RuntimeError，
        # 于是这条"优先级选择"用例实际测的是依赖是否装在本机。
        with patch.object(paddle_ocr.PaddleOcrBackend, "is_available", return_value=True), \
             patch.object(paddle_ocr.PaddleOcrBackend, "initialize", return_value=None), \
             patch.object(easy_ocr.EasyOcrBackend, "is_available", return_value=True), \
             patch.object(easy_ocr.EasyOcrBackend, "initialize", return_value=None):
            reg = OcrRegistry()
            await reg.initialize()
            # PaddleOCR 应被选中
            assert reg.active_backend is not None
            assert reg.active_backend.value == "paddle"

    @pytest.mark.asyncio
    async def test_fallback_when_paddle_fails(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """PaddleOCR 初始化失败时应降级到 EasyOCR。"""
        from app.services.ocr import easy_ocr, paddle_ocr
        from app.services.ocr.registry import OcrRegistry

        with patch.object(paddle_ocr.PaddleOcrBackend, "is_available", return_value=True), \
             patch.object(paddle_ocr.PaddleOcrBackend, "initialize",
                          side_effect=RuntimeError("paddle model missing")), \
             patch.object(easy_ocr.EasyOcrBackend, "is_available", return_value=True), \
             patch.object(easy_ocr.EasyOcrBackend, "initialize", return_value=None):
            reg = OcrRegistry()
            await reg.initialize()
            assert reg.active_backend is not None
            assert reg.active_backend.value == "easy"

    @pytest.mark.asyncio
    async def test_fallback_to_tesseract(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Paddle 和 Easy 都失败时降级到 Tesseract。"""
        from app.services.ocr import easy_ocr, paddle_ocr, tesseract_ocr
        from app.services.ocr.registry import OcrRegistry

        with patch.object(paddle_ocr.PaddleOcrBackend, "is_available", return_value=False), \
             patch.object(easy_ocr.EasyOcrBackend, "is_available", return_value=False), \
             patch.object(tesseract_ocr.TesseractBackend, "is_available", return_value=True), \
             patch.object(tesseract_ocr.TesseractBackend, "initialize", return_value=None):
            reg = OcrRegistry()
            await reg.initialize()
            assert reg.active_backend is not None
            assert reg.active_backend.value == "tesseract"

    @pytest.mark.asyncio
    async def test_recognize_updates_stats(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """识别调用应更新统计。"""
        from app.services.ocr import paddle_ocr
        from app.services.ocr.registry import OcrRegistry

        with patch.object(paddle_ocr.PaddleOcrBackend, "is_available", return_value=True), \
             patch.object(paddle_ocr.PaddleOcrBackend, "initialize", return_value=None):
            # mock 同步识别
            fake_backend = paddle_ocr.PaddleOcrBackend.__new__(paddle_ocr.PaddleOcrBackend)
            fake_backend._initialized = True
            fake_backend.name = paddle_ocr.OcrBackend.PADDLE

            from app.services.ocr.base import OcrResult
            fake_backend._recognize_sync = MagicMock(
                return_value=OcrResult(text="测试", backend=paddle_ocr.OcrBackend.PADDLE, confidence=0.9)
            )

            reg = OcrRegistry()
            reg._initialized = True
            reg._backends[paddle_ocr.OcrBackend.PADDLE] = fake_backend

            await reg.recognize("dummy.png")
            assert reg.stats.total_calls == 1
            assert reg.stats.success_calls == 1
            assert reg.stats.by_backend.get("paddle") == 1

    @pytest.mark.asyncio
    async def test_recognize_records_fallback(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """主后端失败后应记录降级。"""
        from app.services.ocr import easy_ocr, paddle_ocr
        from app.services.ocr.base import OcrResult
        from app.services.ocr.registry import OcrRegistry

        # mock 后端创建,使 fallback 路径直接返回已就绪的 fake easy
        fake_easy_instance = easy_ocr.EasyOcrBackend.__new__(easy_ocr.EasyOcrBackend)
        fake_easy_instance._initialized = True
        fake_easy_instance.name = easy_ocr.OcrBackend.EASY
        fake_easy_instance._reader = MagicMock()
        fake_easy_instance._recognize_sync = MagicMock(
            return_value=OcrResult(text="成功", backend=easy_ocr.OcrBackend.EASY, confidence=0.8)
        )
        # mock prepare() 使其不调用真实的 initialize
        fake_easy_instance.prepare = MagicMock()

        def fake_create_easy(self=None) -> Any:  # noqa: ARG001
            return fake_easy_instance

        # paddle 初始化成功但识别失败
        fake_paddle = paddle_ocr.PaddleOcrBackend.__new__(paddle_ocr.PaddleOcrBackend)
        fake_paddle._initialized = True
        fake_paddle.name = paddle_ocr.OcrBackend.PADDLE
        fake_paddle._recognize_sync = MagicMock(
            return_value=OcrResult(text="", backend=paddle_ocr.OcrBackend.PADDLE, error="bad image")
        )

        with patch.object(paddle_ocr.PaddleOcrBackend, "is_available", return_value=True), \
             patch.object(easy_ocr.EasyOcrBackend, "is_available", return_value=True), \
             patch.object(OcrRegistry, "_create_backend", side_effect=lambda n: fake_paddle if n == paddle_ocr.OcrBackend.PADDLE else fake_easy_instance):
            reg = OcrRegistry()
            reg._initialized = True
            reg._backends[paddle_ocr.OcrBackend.PADDLE] = fake_paddle

            result = await reg.recognize("dummy.png")
            assert result.is_success is True
            assert result.backend.value == "easy"
            assert reg.stats.fallbacks == 1


class TestOcrSingleton:
    """单例模式测试。"""

    @pytest.mark.asyncio
    async def test_singleton_returns_same_instance(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from app.services.ocr import paddle_ocr
        from app.services.ocr.registry import get_ocr_registry

        with patch.object(paddle_ocr.PaddleOcrBackend, "is_available", return_value=False):
            r1 = await get_ocr_registry()
            r2 = await get_ocr_registry()
            assert r1 is r2


class TestDocumentServiceOcrIntegration:
    """DocumentService 集成 OCR 门面测试。"""

    def test_ocr_info_when_only_easyocr_installed(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """OCR 后端信息函数应正确反映可用后端。"""
        from app.services import document_service

        # 模拟只有 tesseract 可用
        with patch.dict(sys.modules, {"paddleocr": None, "easyocr": None}):
            fake_pt = types.ModuleType("pytesseract")
            monkeypatch.setitem(sys.modules, "pytesseract", fake_pt)

            info = document_service.get_ocr_backend_info()
            assert "tesseract" in info["available_backends"]
            assert "paddle" not in info["available_backends"]
            assert "easy" not in info["available_backends"]
            assert info["configured_backend"] == "paddle"  # 配置的优先后端
            assert info["fallback_enabled"] is True

    def test_ocr_info_with_all_backends(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """全部 OCR 后端可用时。"""
        from app.services import document_service

        monkeypatch.setitem(sys.modules, "paddleocr", types.ModuleType("paddleocr"))
        monkeypatch.setitem(sys.modules, "easyocr", types.ModuleType("easyocr"))
        monkeypatch.setitem(sys.modules, "pytesseract", types.ModuleType("pytesseract"))

        info = document_service.get_ocr_backend_info()
        assert "paddle" in info["available_backends"]
        assert "easy" in info["available_backends"]
        assert "tesseract" in info["available_backends"]


class TestOcrAsyncExecution:
    """异步执行路径测试。"""

    @pytest.mark.asyncio
    async def test_recognize_runs_in_executor(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from app.services.ocr import paddle_ocr
        from app.services.ocr.base import OcrResult

        fake_paddle = paddle_ocr.PaddleOcrBackend.__new__(paddle_ocr.PaddleOcrBackend)
        fake_paddle._initialized = True
        fake_paddle.name = paddle_ocr.OcrBackend.PADDLE
        fake_paddle._recognize_sync = MagicMock(
            return_value=OcrResult(text="异步测试", backend=paddle_ocr.OcrBackend.PADDLE, confidence=0.95)
        )

        result = await fake_paddle.recognize("dummy.png")
        # 异步方法应已调用同步方法
        assert fake_paddle._recognize_sync.called
        assert result.text == "异步测试"
        assert result.is_success is True
