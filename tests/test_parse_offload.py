"""解析不得冻结事件循环（KNOWN_GAPS.md P2-1）。"""
from __future__ import annotations

import asyncio
import io
import threading
import time
from pathlib import Path

import pytest

from app.core.errors import ServiceError, service_error, unavailable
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


async def test_run_blocking_generic_failure_maps_to_unavailable_503() -> None:
    """F4.3：钉住 `run_blocking` 的通用 `except Exception` → `unavailable(...)` 路径。

    修复轮 1 之前只覆盖了超时与 OCR 两条路径。`any exception → 503` 的形状本身
    是控制器的裁定（ParseError 分类学留给 Phase 3），本用例只把它钉死：
    非超时的普通异常同样 503 + code="service_unavailable"，且原因与 label 可见。
    """

    def boom() -> None:
        raise RuntimeError("parser exploded")

    with pytest.raises(ServiceError) as exc:
        await run_blocking(boom, label="generic_probe")
    assert exc.value.status_code == 503
    assert exc.value.code == "service_unavailable"
    assert "generic_probe" in str(exc.value.message)
    assert "parser exploded" in str(exc.value.message)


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


async def test_run_blocking_carries_request_id_into_the_worker_thread() -> None:
    """Task 2 第 0 项：`run_in_executor` 不复制 contextvars，本模块必须自己带。

    回归来源：Task 1 把 `asyncio.to_thread`（内部走 `contextvars.copy_context()`）
    换成 `loop.run_in_executor(_POOL, ...)`（不带上下文）。后果是解析线程里的
    每一行日志（document_service.py 的 4 处 logger 调用）在
    `app/core/logging.py:273` 的格式下把 `request_id` 渲染成 `-`
    （`RequestIDFilter` 只能从 contextvar 取值，`app/middleware/request_id.py:129-131`）。
    一个审计产品有自己的日志却对不上是哪次请求打的，正是 Phase 1 清掉的那类缺陷。

    这里断言的是**日志记录上的 request_id**，不是"函数跑成功了"——
    只证明 callable 被调用，对本缺陷完全无感。
    """
    import logging

    from app.core.logging import get_logger
    from app.middleware.request_id import RequestIDFilter, request_id_var

    probe_logger = get_logger("audit.offload_parse_probe")
    records: list[logging.LogRecord] = []

    class _Collector(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record)

    handler = _Collector()
    handler.addFilter(RequestIDFilter())
    previous_level = probe_logger.level
    probe_logger.addHandler(handler)
    probe_logger.setLevel(logging.INFO)
    try:
        token = request_id_var.set("req-offload-42")
        try:
            def log_inside_thread() -> str:
                # 模拟 document_service.py:198 那种"解析线程里打日志"的写法
                probe_logger.info("解析线程内日志")
                return threading.current_thread().name

            worker = await run_blocking(log_inside_thread, label="ctx_probe")
        finally:
            request_id_var.reset(token)
    finally:
        probe_logger.removeHandler(handler)
        probe_logger.setLevel(previous_level)

    assert worker.startswith("parse"), f"活儿没进专用解析池: {worker}"
    assert records, "解析线程里一行日志都没产生，用例没测到东西"
    assert getattr(records[0], "request_id", None) == "req-offload-42", (
        f"request_id 没有跟着上下文进线程，拿到的是 {getattr(records[0], 'request_id', None)!r}"
    )


async def test_invalid_parse_max_workers_is_a_config_fault_not_a_503(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Task 2 第 0 项（后半）：配置非法不许冒充"文档解析失败"。

    `_get_pool()` 原来在 `run_blocking` 的 try 里，第一次解析时才实例化 Settings；
    `PARSE_MAX_WORKERS=99` 越界（`app/core/config.py:335` 限 `le=16`）时
    ValidationError 被 `except Exception` 接住 → 重新包装成 503
    「文档解析失败」，还把 pydantic 的校验文本送进客户端可见的 message。
    部署期故障必须在部署期炸出来，而不是伪装成"稍后重试可能恢复"的运行时故障。
    """
    from pydantic import ValidationError

    from app.core import offload

    monkeypatch.setenv("PARSE_MAX_WORKERS", "99")
    from app.core.config import get_settings

    get_settings.cache_clear()
    # 强制走"首次解析时惰性建池"那条路径，让配置校验在这次调用里发生
    monkeypatch.setattr(offload, "_POOL", None)

    try:
        await run_blocking(lambda: "不该被执行", label="config_fault")
    except Exception as raised:  # noqa: BLE001 - 这里就是要区分故障类型
        assert isinstance(raised, ValidationError), (
            f"配置故障换了形状: {type(raised).__name__}: {raised}"
        )
        assert not isinstance(raised, ServiceError), "配置错误被重新包装成运行时 503"
        assert getattr(raised, "status_code", None) != 503
        assert "文档解析失败" not in str(raised)
    else:
        pytest.fail("PARSE_MAX_WORKERS=99 竟然没报错，配置校验失效了")

    assert offload._POOL is None, "配置已非法却还是建出了池子"
    get_settings.cache_clear()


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


# ─── F3：批量端点必须逐文件容错——一份坏文件不得否决整批请求（Phase 2 可用性目标） ───


def _make_docx_parse_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    """让 .docx 的文本提取必抛 ServiceUnavailableError，其余类型走真实实现。"""
    from app.services.document_service import DocumentService

    orig = DocumentService.extract_text

    async def fake_extract(self, source):  # type: ignore[no-untyped-def]
        if ".docx" in str(source):
            raise unavailable("document_parse", "模拟解析崩溃")
        return await orig(self, source)

    monkeypatch.setattr(DocumentService, "extract_text", fake_extract)


def test_project_documents_list_survives_one_bad_file(
    client, auth_headers, isolated_settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """项目资料列表 include_text=true：坏 docx 只能牺牲自己，不能 503 整个列表。"""
    _make_docx_parse_fail(monkeypatch)
    upload_dir = Path(isolated_settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    (upload_dir / "good.txt").write_text("审计发现：多支付工程款 1.2 万元", encoding="utf-8")
    (upload_dir / "bad.docx").write_bytes(b"not-a-real-docx")

    r = client.get(
        "/api/v1/documents/project/7?include_text=true", headers=auth_headers
    )
    assert r.status_code == 200, f"整批请求被一份坏文件否决了: {r.status_code} {r.text[:300]}"
    items = r.json()["data"]["items"]
    by_name = {i["filename"]: i for i in items}
    assert "good.txt" in by_name and "bad.docx" in by_name, f"两条目都必须在场: {sorted(by_name)}"
    assert "多支付" in by_name["good.txt"]["text"]
    assert "parse_error" not in by_name["good.txt"]
    # 失败必须逐文件显式记账——不是静默空串
    assert by_name["bad.docx"]["text"] == ""
    assert by_name["bad.docx"]["text_length"] == 0
    assert "模拟解析崩溃" in by_name["bad.docx"]["parse_error"]


def test_single_file_extract_still_returns_503(
    client, auth_headers, monkeypatch: pytest.MonkeyPatch
) -> None:
    """单文件请求没有"整批"可保：解析失败仍按 F1 的形状回 503 + service_unavailable。"""
    _make_docx_parse_fail(monkeypatch)
    r = client.post(
        "/api/v1/documents/extract",
        headers=auth_headers,
        files={"file": ("合同.docx", b"garbage", "application/octet-stream")},
    )
    assert r.status_code == 503
    body = r.json()
    assert body["code"] == "service_unavailable"
    assert "模拟解析崩溃" in body["message"]


def test_knowledge_upload_skips_bad_file_and_keeps_good(
    client, auth_headers, monkeypatch: pytest.MonkeyPatch
) -> None:
    """知识库批量导入：坏文件走既有 skip/reason 路径，好文件照常入库。

    注：`KnowledgeParser.parse_text` 被桩掉，绕开 main 上既有的 chunker 缺陷
    （`app/knowledge/chunker.py:417` 对 LoadedItem 取 .text 抛 AttributeError，
    与本任务无关、不在本轮文件范围）；本用例只钉 F3 的逐文件容错行为。
    """
    _make_docx_parse_fail(monkeypatch)

    from app.services.knowledge_parser import KnowledgeParser

    monkeypatch.setattr(
        KnowledgeParser,
        "parse_text",
        lambda self, filename, content, category="general": [
            {"title": f"条目-{filename}", "content": "不得截留挪用专项资金。", "category": category}
        ],
    )
    r = client.post(
        "/api/v1/knowledge/upload",
        headers=auth_headers,
        files=[
            ("files", ("规定.txt", "专项资金不得截留挪用，违规须追责。".encode(), "text/plain")),
            ("files", ("法规.docx", b"garbage", "application/octet-stream")),
        ],
    )
    assert r.status_code == 200, f"批量导入被一份坏文件否决了: {r.status_code} {r.text[:300]}"
    data = r.json()["data"]
    results = {i["filename"]: i for i in data["items"]}
    assert "规定.txt" in results and "法规.docx" in results
    assert results["规定.txt"]["status"] == "created"
    assert results["法规.docx"]["status"] in ("skipped", "error")
    assert "模拟解析崩溃" in results["法规.docx"]["reason"]
    assert any("模拟解析崩溃" in e for e in data["errors"])
