"""解析不得冻结事件循环（KNOWN_GAPS.md P2-1）。"""
from __future__ import annotations

import asyncio
import io
import time
from pathlib import Path

import pytest

from app.core.errors import ServiceError, service_error
from app.core.offload import run_blocking


async def test_run_blocking_moves_work_off_the_loop() -> None:
    """一次"慢解析"期间，同循环上的 ticker 必须照常走。"""
    ticks = 0

    async def ticker(stop: asyncio.Event) -> None:
        nonlocal ticks
        while not stop.is_set():
            await asyncio.sleep(0.01)
            ticks += 1

    def slow_sync_parse(seconds: float) -> str:
        time.sleep(seconds)          # 模拟 pdfplumber 的同步阻塞
        return "ok"

    stop = asyncio.Event()
    task = asyncio.create_task(ticker(stop))
    try:
        assert await run_blocking(slow_sync_parse, 0.5, label="pdf") == "ok"
    finally:
        stop.set()
        await task
    # 0.5 秒里每 10ms 一跳：修好前事件循环被 sleep 占死 → ticks == 0
    assert ticks >= 30, f"事件循环被阻塞了：只跳了 {ticks} 次"


async def test_run_blocking_raises_service_error_on_timeout() -> None:
    def hang() -> None:
        time.sleep(5)

    with pytest.raises(ServiceError) as exc:
        await run_blocking(hang, timeout=0.2, label="odf")
    assert exc.value.status_code == 503
    # F1：真实 503 类型，`code` 必须可与 500 的 service_error 区分
    assert exc.value.code == "service_unavailable"
    assert "odf" in str(exc.value.message)


def test_service_error_factory_still_produces_500() -> None:
    """F1 的加性证明：普通 `service_error(...)` 调用方不受 503 类型引入的影响。"""
    err = service_error("some_service", "内部错误")
    assert err.status_code == 500
    assert err.code == "service_error"
    assert isinstance(err, ServiceError)


async def test_run_blocking_uses_dedicated_parse_pool() -> None:
    """F2.1：阻塞工作必须落在专用 "parse" 线程池，而不是事件循环默认 executor。

    默认 executor 的线程名以 "ThreadPoolExecutor-" 开头（asyncio.to_thread 用的就是它）；
    专用池的 thread_name_prefix="parse"，OCR/embeddings/同步任务因此不再被解析饿死。
    """
    import threading

    def _whoami() -> str:
        return threading.current_thread().name

    name = await run_blocking(_whoami, label="pool_probe")
    assert name.startswith("parse"), f"run_blocking 没有用专用池，线程名: {name}"


async def test_ocr_timeout_maps_to_explicit_503(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F2.3：`ocr_timeout_seconds` 必须有真实调用点——OCR 裸 await 就是请求级挂死。"""
    from app.services.document_service import DocumentService

    service = DocumentService(upload_dir=str(tmp_path))

    class _StubSettings:
        ocr_timeout_seconds = 1

    monkeypatch.setattr(
        "app.services.document_service.get_settings", lambda: _StubSettings()
    )

    async def slow_ocr(_image):
        await asyncio.sleep(5)
        return "不该到达"

    monkeypatch.setattr(service, "_ocr_image_async", slow_ocr, raising=False)
    with pytest.raises(ServiceError) as exc:
        await service._ocr_or_fail(b"fake-image-bytes", "timeout_probe")
    assert exc.value.status_code == 503
    assert exc.value.code == "service_unavailable"
    assert "超时" in str(exc.value.message)


# ─── P2-1 副产物：PDF 无文本层时的 OCR 兜底（旧实现在同步函数里 new_event_loop） ───


async def test_pdf_without_text_layer_uses_ocr_not_silence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """旧行为：同步函数里 new_event_loop → 必然异常 → 被吞 → 返回 ""。"""
    from app.services.document_service import DocumentService

    # 一份"没有文本层"的 PDF：文本提取抽出空串，本该走图片 OCR
    pdf = tmp_path / "scan.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    service = DocumentService(upload_dir=str(tmp_path))
    monkeypatch.setattr(service, "_extract_pdf_text_sync", lambda _p: "")

    async def fake_ocr(image_bytes: bytes) -> str:
        assert image_bytes, "OCR 拿到的是空图"
        return "截留挪用专项资金"

    monkeypatch.setattr(service, "_ocr_image_async", fake_ocr, raising=False)
    text = await service.extract_text(pdf)
    assert "截留挪用" in text, f"OCR 兜底没生效，拿到的是 {text!r}"


async def test_ocr_failure_is_reported_not_swallowed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """OCR 真挂掉时必须显式失败，不能返回 ""（空串读起来像"这份文档没问题"）。"""
    from app.services.document_service import DocumentService

    pdf = tmp_path / "scan2.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    service = DocumentService(upload_dir=str(tmp_path))
    monkeypatch.setattr(service, "_extract_pdf_text_sync", lambda _p: "")

    async def broken_ocr(_b: bytes) -> str:
        raise RuntimeError("tesseract missing")

    monkeypatch.setattr(service, "_ocr_image_async", broken_ocr, raising=False)
    with pytest.raises(ServiceError) as exc:
        await service.extract_text(pdf)
    assert exc.value.status_code == 503
    assert exc.value.code == "service_unavailable"


# ─── 改动过的其它同步入口：留最小行为护栏 ───


async def test_save_upload_still_persists_content(tmp_path: Path) -> None:
    """落盘挪到线程里之后，上传结果必须仍然可读。"""
    from app.services.document_service import DocumentService

    service = DocumentService(upload_dir=str(tmp_path / "uploads"))
    payload = "审计报告正文".encode()
    info = await service.save_upload(io.BytesIO(payload), "报告.txt")
    saved = Path(info["file_path"])
    assert saved.read_text(encoding="utf-8") == "审计报告正文"
    assert info["file_size"] == len(payload)
