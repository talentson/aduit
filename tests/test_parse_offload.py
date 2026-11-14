"""解析不得冻结事件循环（KNOWN_GAPS.md P2-1）。"""
from __future__ import annotations

import asyncio
import io
import threading
import time
from pathlib import Path
from typing import Any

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
    # 判据要分的两端是实测出来的：健康循环 29–33 跳（本机 7 轮），事件循环被占死 0 跳。
    # 原来这里写的是 `>= 30` —— 那个数落在健康分布**内部**（29 就是它的一次正常抖动），
    # 等于一枚会随机误报的红牌；本文件另外两条同族判据（`:492`、`:934`）用的都是 15，
    # 离 0 足够远、离抖动下沿也足够远。阈值不改结论，只改误报率。
    assert ticks >= 15, f"事件循环被阻塞了：只跳了 {ticks} 次"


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
        "/api/v1/documents/project/44444444-4444-4444-8444-444444444444?include_text=true", headers=auth_headers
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

    注：这里桩掉 `KnowledgeParser.parse_text` 只是为了把用例收窄在"逐文件容错"这一件事上，
    不再顺带测解析分块；`app/knowledge/chunker.py` 里那个对 LoadedItem 取 `.text` 的缺陷
    已在 Phase 2 Task 3（commit bb71e15）改掉，不再是"绕开既有缺陷"的理由。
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
    # C3.2：这里原来写的是 `status in ("skipped", "error")` —— "两个都接受"恰好会放过
    # 它最该拦的那次回归。本端点有两条不同的记账路径：
    #   `except AppError`（`app/api/knowledge.py:943-956`）→ status="skipped"
    #     + reason="解析失败: {pe.message}"，这是这个端点既有的 skip/reason 契约；
    #   通用 `except Exception`（`app/api/knowledge.py:991-998`）→ status="error"
    #     + reason=str(e)。503 形状的解析失败一旦落进后者，运维读到的是
    #     "未知上传故障"而不是"这份文件的解析服务不可用"，可恢复性判断随之失真。
    # 所以钉死成 skipped 那一条，并把 reason 全文与 errors 的点名条目一起钉住。
    assert results["法规.docx"]["status"] == "skipped", (
        "解析失败（503）必须走 knowledge 既有的 skip/reason 记账，"
        f"不许退化成通用 except Exception 的 error 分支：实际 {results['法规.docx']}"
    )
    assert results["法规.docx"]["reason"] == "解析失败: 模拟解析崩溃"
    assert "法规.docx: 模拟解析崩溃" in data["errors"], (
        f"errors 里必须带上『文件名: 原因』这条点名记账：{data['errors']}"
    )


# ─── Task 2 Step 1：端点层的批量循环不得占死事件循环 ───


async def test_twenty_concurrent_parses_do_not_starve_the_loop(
    isolated_settings, admin_user: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """20 份"慢解析"同时在跑时，同一个事件循环上的心跳协程必须照常跳。

    打的是 `/documents/process` 的扫描件兜底：`pdf2image.convert_from_path`（起 poppler
    子进程逐页渲染）+ 逐页 OCR 在修复前是直接串在协程里的，`workers=1` 时一份扫描版
    PDF 能把整站心跳一起拖死。Task 1 只把 `DocumentService` 内部挪出了循环，这个端点
    自己那份重复实现的 OCR 循环没被覆盖 —— 本用例钉的就是它。

    为什么这里不断言 P99：量的只是"心跳有没有跳"。P99 < 200ms 归 Step 5 的
    `scripts/prove_event_loop_responsiveness.py`，对着真实 uvicorn 量。

    为什么用 `httpx.AsyncClient(ASGITransport(app))` 而不是 `client`/`auth_headers`
    fixture：那两个是 `TestClient`，内部自己起一个 portal（独立线程 + 独立事件循环）。
    把 20 个并发请求压进同一个 portal，量到的是客户端自己的排队噪声，而不是服务端
    这个循环有没有被占死 —— 和"不在这里断言 P99"是同一个理由。AsyncClient 必须跑在
    **心跳所在的同一个 loop** 上，所以登录也在这个用例里现场做一次（`auth_headers`
    拿到的 token 属于 TestClient 那个 loop 的装配，不通用；见分派说明的替代路径）。
    """
    import sys
    import types

    from httpx import ASGITransport, AsyncClient

    from app.main import create_app
    from app.services.document_service import DocumentService

    ocr_units: list[object] = []

    def slow_convert(_path, *_a, **_k):
        ocr_units.append(_path)
        time.sleep(0.2)          # 同步阻塞，形状与 pdf2image 逐页渲染一致
        return ["<fake-page-image>"]

    def no_text_layer(_self, _path):
        return ""               # 无文本层：把请求推进 OCR 兜底分支

    async def service_ocr_disabled(_self, _path):
        return ""               # 服务内部的 OCR 兜底先关掉，只测端点这一层

    monkeypatch.setitem(
        sys.modules, "pdf2image", types.SimpleNamespace(convert_from_path=slow_convert)
    )
    monkeypatch.setattr(DocumentService, "_extract_pdf_text_sync", no_text_layer, raising=False)
    monkeypatch.setattr(
        DocumentService, "_ocr_pdf_pages_async", service_ocr_disabled, raising=False
    )

    app = create_app()
    stamps: list[float] = []
    stop = asyncio.Event()

    async def heartbeat() -> None:
        while not stop.is_set():
            await asyncio.sleep(0.01)
            stamps.append(time.perf_counter())

    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test", timeout=60.0
        ) as ac:
            login = await ac.post("/api/v1/auth/login", json=admin_user)
            assert login.status_code == 200, f"登录失败: {login.status_code} {login.text[:200]}"
            token = login.json()["data"]["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            # B0.2：这里**不再**预热 OCR registry。
            # 旧写法要先 `await get_ocr_registry()` 把首次初始化做掉，因为
            # `OcrRegistry.initialize()` 会在事件循环上同步 import
            # paddleocr/easyocr/tesseract（分派 A 实测 534ms 的单次空洞），
            # 不预热就会把一次性的装配成本算进"端点批量循环"的测量里。
            # 现在那份同步 import 已经挪进解析线程池（见
            # app/services/ocr/registry.py 的 initialize/_ensure_backends_sync），
            # workaround 随之删除；反过来还要**主动**重置单例，让首次初始化真的落在
            # 测量窗口内 —— 全量跑时 registry 很可能已被前面的用例初始化过，
            # 不重置就等于这条断言从没覆盖过 OCR 初始化。
            from app.services.ocr import reset_ocr_registry

            reset_ocr_registry()

            hb = asyncio.create_task(heartbeat())
            try:
                responses = await asyncio.gather(
                    *(
                        ac.post(
                            "/api/v1/documents/process",
                            headers=headers,
                            files={"file": (f"scan{i}.pdf", b"%PDF-1.4\n", "application/pdf")},
                        )
                        for i in range(20)
                    )
                )
            finally:
                stop.set()
                await hb

    bad = [(r.status_code, r.text[:200]) for r in responses if r.status_code != 200]
    assert not bad, f"20 份解析里有非 200 的: {bad[:3]}"
    # 先证明这 20 次请求真的走到了被钉的那段代码，否则下面的断言全是空的
    assert len(ocr_units) == 20, f"OCR 兜底只被调到 {len(ocr_units)}/20 次，用例没测到东西"

    ticks = len(stamps)
    # 20 份 0.2s 的渲染并发 ⇒ 至少 ~0.2s 墙钟；这期间每 10ms 一跳应得 ~20 跳以上。
    assert ticks >= 15, f"事件循环被解析占死：只跳了 {ticks} 次"
    # 光数跳数还不够：心跳每被唤醒一次只 +1，被 20×0.2s 分段占死的循环照样能凑够 15
    # （落地前第一版就是这么"绿"的，据此改成测空洞）。实测对照 ——
    #   修复前：9 个 >200ms 的空洞，最长 1807ms（最慢 5 个 [1807,405,404,402,202] ms）
    #   修复后：0 个 >200ms 的空洞，最长 122ms（其余都在 25ms 内）
    gaps = sorted(
        (stamps[i] - stamps[i - 1] for i in range(1, len(stamps))),
        reverse=True,
    )
    worst_gap = gaps[0] if gaps else 0.0
    median_gap = gaps[len(gaps) // 2] if gaps else 0.0
    # 判定口径要说清楚，别把环境抖动算成缺陷：
    #   反复占死（本缺陷的形状）= 每个请求都堵一下 ⇒ 一堆 >200ms 的空洞；
    #   一次性抖动（OS 调度 / 日志刷新 / 磁盘同步）= 最多冒一两个。
    # 所以这里同时看数量、中位数和绝对上限，三个一起才既红得下来又不至于随机飘。
    long_gaps = [g for g in gaps if g > 0.2]
    assert len(long_gaps) <= 2, (
        f"事件循环被同步工作反复占死：{len(long_gaps)} 个 >200ms 的心跳空洞，"
        f"最长 {worst_gap * 1000:.0f}ms，中位 {median_gap * 1000:.0f}ms，"
        f"最慢 5 个间隔 {[round(g * 1000) for g in gaps[:5]]} ms"
    )
    assert median_gap < 0.05, (
        f"心跳中位间隔 {median_gap * 1000:.0f}ms：循环几乎一直在忙"
    )
    assert worst_gap < 0.8, (
        f"事件循环被同步工作占死：心跳最长 {worst_gap * 1000:.0f}ms 没跳"
    )


def test_upload_batch_zip_branch_keeps_per_member_accounting(
    client, auth_headers, isolated_settings
) -> None:
    """upload-batch 的 zip 分支整体进线程池后，逐条目记账形状一个字不许变。

    这条是被 Step 2 的重构逼出来的：`_extract_zip_members_sync` 把"边解边 append"
    改成了"返回条目列表再由端点记账"，仓里没有别的用例碰过这个分支。
    钉三件事：白名单外条目不落盘、`relative_path`/`source`/`size` 原样、
    汇总条目按解压条数计数（`success` 不含汇总本身）。
    """
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("报告/审计.txt", "多支付工程款 1.2 万元")
        zf.writestr("附件.docx", b"not-a-real-docx")
        zf.writestr("恶意.exe", b"MZ")          # 白名单外：必须被跳过，不许落盘
    zip_bytes = buf.getvalue()

    r = client.post(
        "/api/v1/documents/upload-batch",
        headers=auth_headers,
        files=[("files", ("材料.zip", zip_bytes, "application/zip"))],
        data={"project_id": "33333333-3333-4333-8333-333333333333", "auto_extract_zip": "true"},
    )
    assert r.status_code == 200, f"{r.status_code} {r.text[:300]}"
    data = r.json()["data"]
    by_name = {i["filename"]: i for i in data["items"] if "filename" in i}

    assert "审计.txt" in by_name and "附件.docx" in by_name, f"条目丢了: {sorted(by_name)}"
    assert "恶意.exe" not in by_name, "白名单外条目被解压落盘了"
    assert by_name["审计.txt"]["relative_path"] == "报告/审计.txt"
    assert by_name["审计.txt"]["source"] == "zip_extracted"
    assert by_name["审计.txt"]["size"] == len("多支付工程款 1.2 万元".encode())
    assert by_name["材料.zip"]["extracted_count"] == 2
    assert data["success"] == 2, f"汇总条目不该算进 success: {data['success']}"

    project_dir = Path(isolated_settings.upload_dir) / "project_33333333-3333-4333-8333-333333333333"
    saved = list(project_dir.rglob("*审计.txt"))
    assert len(saved) == 1, f"落盘结果不对: {saved}"
    assert saved[0].read_text(encoding="utf-8") == "多支付工程款 1.2 万元"
    assert not list(project_dir.rglob("*恶意.exe")), "白名单外条目在磁盘上留了文件"


# ─── 修复轮 1 F-2：preview 的"找文件 + 取尺寸"必须离开事件循环，且形状一字不变 ───


async def test_preview_locate_and_stat_run_off_the_loop(
    isolated_settings, admin_user: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fix round 1 F-2：`GET /documents/{id}/preview` 的 glob + stat 进解析池。

    这条同时钉三件事，缺一不可：

    1. **行为不变**：预览响应的每个字段都按磁盘上的真实文件独立算出来再比对
       （display name、size、ctime 渲染、text/text_length/truncated、两个 URL、
       is_text/is_pdf/is_image）。只断言"端点跑通了"对本改动完全无感 —— 重构
       `preview_document` 时最容易丢的正是这些投影字段。
    2. **真的不在循环上**：被 offload 的那个单元记录自己的线程名，必须是解析池的
       `parse*`，不是 `MainThread`。
    3. **循环还活着**：该单元被人为拖慢到 0.3s（真实的目录扫描就是这个量级），
       期间心跳照常跳且不出现 >200ms 空洞。判据口径沿用
       `test_twenty_concurrent_parses_do_not_starve_the_loop`（数空洞，不是数跳数）。

    用 `httpx.AsyncClient(ASGITransport(app))` 而不是 `client` fixture 的理由同那条：
    要量的是**心跳所在这个 loop**，TestClient 的 portal 是另一个线程上的 loop。
    """
    import uuid as _uuid

    from httpx import ASGITransport, AsyncClient

    import app.api.document as document_api
    from app.main import create_app

    upload_dir = Path(isolated_settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    document_id = str(_uuid.uuid4())
    stored_name = f"{document_id}_审计说明.txt"
    body_text = "审计发现：专项资金不得截留挪用，须追回多付部分。"
    stored = upload_dir / stored_name
    stored.write_text(body_text, encoding="utf-8")
    st = stored.stat()

    real_locate = document_api._preview_locate_sync
    locate_threads: list[str] = []

    def spy_locate(scan_dir: Path, doc_id: str):
        locate_threads.append(threading.current_thread().name)
        time.sleep(0.3)              # 真实目录扫描 + stat 的量级
        return real_locate(scan_dir, doc_id)

    monkeypatch.setattr(document_api, "_preview_locate_sync", spy_locate)

    app = create_app()
    stamps: list[float] = []
    stop = asyncio.Event()

    async def heartbeat() -> None:
        while not stop.is_set():
            await asyncio.sleep(0.01)
            stamps.append(time.perf_counter())

    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test", timeout=60.0
        ) as ac:
            login = await ac.post("/api/v1/auth/login", json=admin_user)
            assert login.status_code == 200, f"登录失败: {login.status_code} {login.text[:200]}"
            headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

            hb = asyncio.create_task(heartbeat())
            try:
                r = await ac.get(f"/api/v1/documents/{document_id}/preview", headers=headers)
            finally:
                stop.set()
                await hb
            missing = await ac.get(
        "/api/v1/documents/55555555-5555-4555-8555-555555555555/preview", headers=headers
    )

    assert r.status_code == 200, f"预览端点被这次重构改坏了: {r.status_code} {r.text[:300]}"
    data = r.json()["data"]
    assert data["document_id"] == document_id
    assert data["original_filename"] == stored_name, "原始文件名投影变了"
    assert data["filename"] == "审计说明", f"id_前缀剥离的投影变了: {data['filename']}"
    assert data["extension"] == "txt"
    assert data["file_type"] == "文本文档"
    assert data["file_size"] == st.st_size == data["size"], "size 必须来自那次 stat"
    assert data["text"] == body_text and data["content"] == body_text
    assert data["text_length"] == len(body_text)
    assert data["truncated"] is False
    assert data["is_text"] is True and data["is_image"] is False and data["is_pdf"] is False
    assert data["preview_url"] is None
    assert data["download_url"] == f"/api/v1/documents/{document_id}/download"
    assert data["created_at"] == time.strftime(
        "%Y-%m-%dT%H:%M:%S", time.localtime(st.st_ctime)
    ), "created_at 的口径变了（原来就是 stat.st_ctime）"

    # 2) 找文件 + 取尺寸确实落在解析池线程里
    assert locate_threads, "预览的 locate 单元根本没被执行，用例是空的"
    assert locate_threads[0].startswith("parse"), (
        f"preview 的目录扫描/stat 仍在事件循环线程上做，线程名: {locate_threads[0]}"
    )

    # 3) 那 0.3s 期间循环照常响应
    gaps = sorted(
        (stamps[i] - stamps[i - 1] for i in range(1, len(stamps))), reverse=True
    )
    long_gaps = [g for g in gaps if g > 0.2]
    assert len(stamps) >= 15, f"0.3s 的同步工作占死了循环：心跳只跳了 {len(stamps)} 次"
    assert not long_gaps, (
        f"preview 的 glob/stat 仍把事件循环占死：{len(long_gaps)} 个 >200ms 空洞，"
        f"最长 {gaps[0] * 1000:.0f}ms"
    )

    # 4) 找不到文件仍然是 404（这条既不是 500 也不是 run_blocking 的 503）
    assert missing.status_code == 404, (
        f"无候选时的形状变了（必须仍是 404 文档不存在）: {missing.status_code} {missing.text[:200]}"
    )


# ─── Task 2 B0.1：公开的同步 OCR 入口必须带回热备降级 ───


class _FakeOcrBackend:
    """最小可用的假后端：只实现 registry 真正会调的那几个方法。

    `prepare()` = `is_available()` + `initialize()`（见 `app/services/ocr/base.py`），
    registry 侧只用到 `is_available` / `prepare` / `recognize_sync`（F-5.2 起的公开同步入口）。
    """

    def __init__(self, name: Any, text: str = "", error: str | None = None) -> None:
        self.name = name
        self._text = text
        self._error = error
        self.prepared = False
        self.calls = 0

    def is_available(self) -> bool:
        return True

    def prepare(self) -> None:
        self.prepared = True

    def _recognize_sync(self, source: Any, **_kw: Any):
        from app.services.ocr.base import OcrResult

        self.calls += 1
        if self._error:
            raise RuntimeError(self._error)
        return OcrResult(text=self._text, backend=self.name, confidence=0.9)

    def recognize_sync(self, source: Any, **_kw: Any):  # F-5.2 的公开同步入口
        if not self.prepared:
            raise RuntimeError(f"{self.name.value} 未初始化")
        return self._recognize_sync(source)

    async def recognize(self, source: Any, **_kw: Any):
        if not self.prepared:
            raise RuntimeError(f"{self.name.value} 未初始化")
        return self._recognize_sync(source)


def _make_registry_with_backends(
    monkeypatch: pytest.MonkeyPatch, backends: dict[Any, _FakeOcrBackend]
):
    """造一个后端全部替换成假对象的 registry（不依赖本机装没装 paddleocr）。"""
    from app.services.ocr.registry import OcrRegistry

    monkeypatch.delenv("OCR_BACKEND", raising=False)
    registry = OcrRegistry()
    monkeypatch.setattr(registry, "_create_backend", lambda name: backends[name])
    return registry


def test_recognize_sync_falls_back_to_standbed_backend(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """B0.1：主后端失败必须**换后端重认**，不是"这一页作废"。

    这是分派 A 留下的语义差：`app/api/document.py` 当时的权宜实现直接读
    `registry._backends` 调 `backend._recognize_sync`，于是扫描件某一页识别失败
    时那一页文本直接消失；异步侧 `recognize()` 走的是 `_try_fallback`，会按
    paddle → easy → tesseract 激活热备再试。对审计产品而言这个差别就是
    "少一页证据"，公开同步入口必须复刻完整语义。

    本机没有装任何 OCR 后端，所以这里用假后端把降级路径真的跑一遍
    （分派 A 关注点 4 说的"这条差异无法用现有用例覆盖"到此结束）。
    """
    from app.services.ocr.base import OcrBackend

    primary = _FakeOcrBackend(OcrBackend.PADDLE, error="paddle 模型缺失")
    standby = _FakeOcrBackend(OcrBackend.EASY, text="截留挪用专项资金 1200 万元")
    last = _FakeOcrBackend(OcrBackend.TESSERACT, text="")
    registry = _make_registry_with_backends(
        monkeypatch,
        {OcrBackend.PADDLE: primary, OcrBackend.EASY: standby, OcrBackend.TESSERACT: last},
    )

    result = registry.recognize_sync(b"fake-image-bytes")

    assert primary.calls == 1, "主后端没有被调用，用例没测到东西"
    assert standby.prepared is True, (
        "主后端失败后没有惰性激活热备后端 —— 退回了分派 A 权宜实现的'作废'语义"
    )
    assert standby.calls == 1, f"热备后端没有被重认，降级链断了：{result.error!r}"
    assert result.is_success is True, f"降级后仍失败: {result.error!r}"
    assert result.text == "截留挪用专项资金 1200 万元"
    assert result.backend == OcrBackend.EASY
    # 统计口径与异步侧一致：主后端那次计 total，热备只加 fallbacks
    assert registry.stats.total_calls == 1
    assert registry.stats.failed_calls == 1
    assert registry.stats.fallbacks == 1


def test_recognize_sync_reports_all_backends_failed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """热备也救不回来时：显式 error，绝不返回"空文本 = 这一页没问题"的假成功。"""
    from app.services.ocr.base import OcrBackend

    primary = _FakeOcrBackend(OcrBackend.PADDLE, error="paddle 崩了")
    standby = _FakeOcrBackend(OcrBackend.EASY, error="easy 也崩了")
    last = _FakeOcrBackend(OcrBackend.TESSERACT, error="tesseract 没装")
    registry = _make_registry_with_backends(
        monkeypatch,
        {OcrBackend.PADDLE: primary, OcrBackend.EASY: standby, OcrBackend.TESSERACT: last},
    )

    result = registry.recognize_sync(b"fake-image-bytes")

    assert result.is_success is False
    assert result.text == ""
    assert result.error == "所有 OCR 后端均失败"
    assert (primary.calls, standby.calls, last.calls) == (1, 1, 1), "降级链没走到底"


def test_pdf_ocr_pages_sync_uses_public_recognize_sync(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """B0.1 的收口证明：`_pdf_ocr_pages_sync` 只准走公开同步入口。

    假 registry 只暴露 `recognize_sync`，**没有** `_backends` / `active_backend`
    之外的私有成员，所以权宜版实现（读 `registry._backends`、调
    `backend._recognize_sync`）在这里直接 AttributeError —— 这条用例在修复前是红的。
    """
    import sys
    import types as _types

    from app.api.document import _pdf_ocr_pages_sync
    from app.services.ocr.base import OcrBackend, OcrResult

    pages = ["第一页：多计工程款", "第二页：虚列支出"]
    seen: list[object] = []

    class _PublicOnlyRegistry:
        def recognize_sync(self, source: object, **_kw: Any) -> OcrResult:
            seen.append(source)
            return OcrResult(
                text=pages[len(seen) - 1],
                backend=OcrBackend.PADDLE,
                confidence=0.9,
            )

    monkeypatch.setitem(
        sys.modules,
        "pdf2image",
        _types.SimpleNamespace(
            convert_from_path=lambda *_a, **_k: ["<page-1>", "<page-2>"]
        ),
    )

    texts, backend_label = _pdf_ocr_pages_sync(
        _PublicOnlyRegistry(), str(tmp_path / "scan.pdf"), max_pages=2
    )

    assert seen == ["<page-1>", "<page-2>"], f"逐页识别没走公开入口: {seen}"
    assert texts == pages
    assert backend_label == "paddle"


def test_pdf_ocr_pages_sync_keeps_document_when_a_page_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """一页识别失败只作废那一页，其余页与整篇结果都要保住（逐文件容错的同一条线）。"""
    import sys
    import types as _types

    from app.api.document import _pdf_ocr_pages_sync
    from app.services.ocr.base import OcrBackend, OcrResult

    responses = [
        OcrResult(text="第一页正文", backend=OcrBackend.PADDLE),
        OcrResult(text="", backend=OcrBackend.NONE, error="所有 OCR 后端均失败"),
        OcrResult(text="第三页正文", backend=OcrBackend.PADDLE),
    ]

    class _OnePageFailsRegistry:
        def __init__(self) -> None:
            self.n = 0

        def recognize_sync(self, source: object, **_kw: Any) -> OcrResult:
            r = responses[self.n]
            self.n += 1
            return r

    monkeypatch.setitem(
        sys.modules,
        "pdf2image",
        _types.SimpleNamespace(convert_from_path=lambda *_a, **_k: ["p1", "p2", "p3"]),
    )

    texts, backend_label = _pdf_ocr_pages_sync(
        _OnePageFailsRegistry(), str(tmp_path / "scan.pdf"), max_pages=3
    )

    assert texts == ["第一页正文", "第三页正文"], f"失败页把整篇拖下去了: {texts}"
    assert backend_label == "paddle"


async def test_registry_initialize_does_not_block_the_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """B0.2：`initialize()` 的后端准备（同步 import + prepare）不得再压在事件循环上。

    判据不是"初始化跑成功了"——那对本缺陷完全无感。这里钉两件事：
      1. `prepare()` 真的落在 **解析池线程**里（线程名以 "parse" 开头），
         修复前它就是 `MainThread`；
      2. 一次 0.3s 的准备期间心跳照常跳、且不出现 >200ms 空洞，
         修复前 0.3s 是把循环一次性占死（分派 A 实测真实 import 是 534ms 量级）。

    用假后端把准备做慢，是为了不让用例成败取决于本机装没装 paddleocr：
    真实的 `is_available()` 在未安装时只是一次快速 ImportError，
    拿它量"有没有阻塞"会得到一条恒绿的假用例。
    """
    from app.services.ocr.base import OcrBackend
    from app.services.ocr.registry import OcrRegistry

    worker_threads: list[str] = []

    class _SlowBackend(_FakeOcrBackend):
        def prepare(self) -> None:
            worker_threads.append(threading.current_thread().name)
            time.sleep(0.3)          # 真实的 import + 模型加载就是这个量级
            self.prepared = True

    monkeypatch.delenv("OCR_BACKEND", raising=False)
    registry = OcrRegistry(priority=[OcrBackend.PADDLE, OcrBackend.EASY])
    backends = {
        OcrBackend.PADDLE: _SlowBackend(OcrBackend.PADDLE, text="正文"),
        OcrBackend.EASY: _SlowBackend(OcrBackend.EASY, text="正文"),
    }
    monkeypatch.setattr(registry, "_create_backend", lambda name: backends[name])

    stamps: list[float] = []
    stop = asyncio.Event()

    async def heartbeat() -> None:
        while not stop.is_set():
            await asyncio.sleep(0.01)
            stamps.append(time.perf_counter())

    task = asyncio.create_task(heartbeat())
    try:
        await registry.initialize()
    finally:
        stop.set()
        await task

    assert worker_threads, "后端 prepare() 根本没被执行，用例没测到东西"
    assert worker_threads[0].startswith("parse"), (
        f"OCR 后端准备仍在事件循环线程上做，线程名: {worker_threads[0]}"
    )
    ticks = len(stamps)
    assert ticks >= 15, f"0.3s 的准备工作占死了循环：心跳只跳了 {ticks} 次"
    gaps = sorted(
        (stamps[i] - stamps[i - 1] for i in range(1, len(stamps))), reverse=True
    )
    long_gaps = [g for g in gaps if g > 0.2]
    assert not long_gaps, (
        f"OCR 初始化仍在事件循环上跑：{len(long_gaps)} 个 >200ms 空洞，"
        f"最长 {gaps[0] * 1000:.0f}ms"
    )


# ─── 修复轮 1 F-5.1：主后端失败后的热备降级也不许占事件循环 ───


async def test_ocr_fallback_prepare_does_not_block_the_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`initialize()` 出了循环，但 async `_try_fallback()` 里还留着同一份同步工作。

    病形与 B0.2 完全相同，只是触发条件不同：**只有主后端识别失败时**才走这条路，
    所以本机没装任何 OCR 后端时它平时根本不执行 —— 一次 paddle 崩掉就是
    `is_available()`（import）+ `prepare()`（加载模型）的秒级空洞，
    正好落在"扫描件正在被逐页识别"那种最不该卡的时候。

    判据沿用 `test_registry_initialize_does_not_block_the_loop` 的三条，一条都不能少：
    热备的 `prepare()` 自报线程名必须是 `parse*`；0.3s 期间心跳不得出现 >200ms 空洞；
    降级本身必须仍然工作（换后端成功 + `fallbacks` 计数），否则就是"为了不出循环
    把降级删掉了"这种假绿。
    """
    from app.services.ocr.base import OcrBackend
    from app.services.ocr.registry import OcrRegistry

    prep_threads: list[str] = []

    class _SlowStandby(_FakeOcrBackend):
        def prepare(self) -> None:
            prep_threads.append(threading.current_thread().name)
            time.sleep(0.3)          # 真实的 import + 模型加载就是这个量级
            self.prepared = True

    monkeypatch.delenv("OCR_BACKEND", raising=False)
    registry = OcrRegistry(priority=[OcrBackend.PADDLE, OcrBackend.EASY])
    primary = _FakeOcrBackend(OcrBackend.PADDLE, error="paddle 主后端崩了")
    standby = _SlowStandby(OcrBackend.EASY, text="截留挪用专项资金 1200 万元")
    backends = {OcrBackend.PADDLE: primary, OcrBackend.EASY: standby}
    monkeypatch.setattr(registry, "_create_backend", lambda name: backends[name])

    stamps: list[float] = []
    stop = asyncio.Event()

    async def heartbeat() -> None:
        while not stop.is_set():
            await asyncio.sleep(0.01)
            stamps.append(time.perf_counter())

    task = asyncio.create_task(heartbeat())
    try:
        result = await registry.recognize(b"fake-image-bytes")
    finally:
        stop.set()
        await task

    assert result.is_success is True, f"降级链断了: {result.error!r}"
    assert result.backend == OcrBackend.EASY
    assert standby.calls == 1, "热备后端没有被重认"
    assert registry.stats.fallbacks == 1, f"降级计数丢了: {registry.stats}"

    assert prep_threads, "热备后端的 prepare() 根本没被执行，用例是空的"
    assert prep_threads[0].startswith("parse"), (
        f"热备后端的可用性检测/准备仍在事件循环线程上做，线程名: {prep_threads[0]}"
    )
    gaps = sorted(
        (stamps[i] - stamps[i - 1] for i in range(1, len(stamps))), reverse=True
    )
    long_gaps = [g for g in gaps if g > 0.2]
    assert len(stamps) >= 15, f"0.3s 的降级准备占死了循环：心跳只跳了 {len(stamps)} 次"
    assert not long_gaps, (
        f"async _try_fallback 仍在循环上跑同步 import/prepare："
        f"{len(long_gaps)} 个 >200ms 空洞，最长 {gaps[0] * 1000:.0f}ms"
    )


async def test_initialize_from_a_parse_thread_does_not_queue_a_second_slot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """解析线程里自建的临时 loop 调 `initialize()` 时，不许再去排解析池的第二个槽。

    这是本轮最容易自己踩的坑：`app/services/bank_flow_analyzer.py:517,540` 与
    `app/services/bid_doc_parser.py` 都会在线程里 `asyncio.run(...)`，那种线程
    **已经**占着 `parse_max_workers` 的一个槽；若 `initialize()` 无脑再
    `run_blocking` 一次，就变成"持有一个槽位、等另一个槽位"，
    `parse_max_workers=4` 时 4 个并发即自锁（等到超时才散）。
    判据因此不是"跑没跑在线程里"，而是**嵌套排队次数必须为 0**。
    """
    from app.core import offload
    from app.services.ocr import registry as registry_module
    from app.services.ocr.base import OcrBackend
    from app.services.ocr.registry import OcrRegistry

    nested_submissions = {"count": 0}
    real_run_blocking = registry_module.run_blocking

    async def _spy(fn: Any, *args: Any, **kwargs: Any) -> Any:
        if threading.current_thread().name.startswith("parse"):
            nested_submissions["count"] += 1
        return await real_run_blocking(fn, *args, **kwargs)

    monkeypatch.setattr(registry_module, "run_blocking", _spy)
    monkeypatch.delenv("OCR_BACKEND", raising=False)

    seen: dict[str, str] = {}

    class _RecordingBackend(_FakeOcrBackend):
        def prepare(self) -> None:
            seen["thread"] = threading.current_thread().name
            self.prepared = True

    registry = OcrRegistry(priority=[OcrBackend.PADDLE])
    monkeypatch.setattr(
        registry, "_create_backend", lambda name: _RecordingBackend(OcrBackend.PADDLE, text="x")
    )

    def drive_inside_worker() -> str:
        async def _inner() -> None:
            await registry.initialize()

        asyncio.run(_inner())
        return seen.get("thread", "<prepare 没执行>")

    where = offload._get_pool().submit(drive_inside_worker).result(timeout=30)

    assert where.startswith("parse"), f"prepare 没落在调用方所在线程: {where}"
    assert registry._initialized is True
    assert nested_submissions["count"] == 0, (
        "解析线程里又排了一次解析池：槽位嵌套，4 个并发就能把解析池锁死"
    )


# ─── Task 2 B1：线程专属 collector / bank_flow / bid_review 的线程安全与挪出循环 ───


def _csv_bytes() -> bytes:
    return "交易日期,摘要,收入金额,支出金额\n2026-01-01,拨款,100.00,\n2026-01-02,采购,,50.00\n".encode(
        "utf-8-sig"
    )


def test_thread_scoped_collector_is_fresh_and_closes_itself(
    isolated_settings,
) -> None:
    """B1：`with_thread_scoped_collector()` 每次新建、退出即关、且绝不碰全局单例。

    `UniversalDataCollector` 自带 sqlite 连接（`_connections`），
    `sqlite3.connect(check_same_thread=False)` 只是**不报错**，不给线程安全；
    线程里复用 `get_data_collector()` 单例 = 两个解析线程共用一条连接。
    """
    from app.services.data_collector import get_data_collector, with_thread_scoped_collector

    singleton = get_data_collector()

    with with_thread_scoped_collector() as dc:
        assert dc is not singleton, "线程里发出去的还是全局单例"
        assert dc.list_tables() is not None          # 连接真的建起来了
        first = dc
    assert first._closed is True, "退出上下文没关连接"

    with with_thread_scoped_collector() as dc2:
        assert dc2 is not first, "两次进入复用了同一个 collector（连接会跨请求悬挂）"

    # close() 的幂等性是上面 finally 的前提，这里直接钉住
    first.close()
    first.close()
    with pytest.raises(RuntimeError):
        first._get_conn()


def test_data_collection_upload_imports_off_the_loop_on_its_own_collector(
    client, auth_headers, isolated_settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """B1：`/data-collection/upload` 的导入与行业检测都不得在事件循环上跑。"""
    from app.services.data_collector import UniversalDataCollector, get_data_collector

    calls: list[tuple[str, str, object]] = []
    real_import = UniversalDataCollector.import_file
    real_detect = UniversalDataCollector.detect_industry

    def spy_import(self, file_path, *a, **kw):
        calls.append(("import_file", threading.current_thread().name, self))
        return real_import(self, file_path, *a, **kw)

    def spy_detect(self, *a, **kw):
        calls.append(("detect_industry", threading.current_thread().name, self))
        return real_detect(self, *a, **kw)

    monkeypatch.setattr(UniversalDataCollector, "import_file", spy_import)
    monkeypatch.setattr(UniversalDataCollector, "detect_industry", spy_detect)
    singleton = get_data_collector()

    r = client.post(
        "/api/v1/data-collection/upload",
        headers=auth_headers,
        files={"file": ("拨款流水.csv", _csv_bytes(), "text/csv")},
    )
    assert r.status_code == 200, f"{r.status_code} {r.text[:300]}"
    assert {c[0] for c in calls} == {"import_file", "detect_industry"}, (
        f"导入或行业检测没被走到，用例是空的: {calls}"
    )
    for kind, thread, instance in calls:
        assert thread.startswith("parse"), f"{kind} 仍在事件循环上跑: {thread}"
        assert instance is not singleton, f"{kind} 用了全局单例 collector（跨线程共用连接）"
        assert getattr(instance, "_closed", False) is True, f"{kind} 的 collector 没关连接"

    # 单例本身必须还是可用状态：线程专属实例关掉的是自己的连接，不是共享对象
    assert singleton._closed is False
    assert singleton.list_tables() is not None


def test_data_collection_batch_upload_survives_one_failing_file(
    client, auth_headers, isolated_settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """B1 的容错回归防线：`run_blocking` 把异常翻成 503，而 503 是 AppError 子类。

    端点原有的 `except AppError: raise` 会把它当"不该吞的错"整批 503 ——
    那正是 Task 1 F3 清掉过的缺陷。这里钉住：坏文件记 failed，整批照样 200。
    """
    from app.services.data_collector import UniversalDataCollector

    real_import = UniversalDataCollector.import_file

    def flaky(self, file_path, *a, **kw):
        if b"BOOM" in Path(file_path).read_bytes():
            raise RuntimeError("模拟导入崩溃")
        return real_import(self, file_path, *a, **kw)

    monkeypatch.setattr(UniversalDataCollector, "import_file", flaky)

    r = client.post(
        "/api/v1/data-collection/batch-upload",
        headers=auth_headers,
        files=[
            ("files", ("拨款.csv", _csv_bytes(), "text/csv")),
            ("files", ("坏文件.csv", b"BOOM,1,2\n", "text/csv")),
        ],
    )
    assert r.status_code == 200, f"一份坏文件否决了整批: {r.status_code} {r.text[:300]}"
    data = r.json()["data"]
    by_name = {i["filename"]: i for i in data["results"]}
    assert set(by_name) == {"拨款.csv", "坏文件.csv"}, f"条目丢了: {sorted(by_name)}"
    assert by_name["拨款.csv"]["status"] == "completed"
    assert by_name["拨款.csv"]["table_count"] >= 1
    assert by_name["坏文件.csv"]["status"] == "failed"
    assert "模拟导入崩溃" in by_name["坏文件.csv"]["error"]
    assert len(data["errors"]) == 1


def test_bank_flow_import_runs_off_the_loop_on_the_parse_pool(
    client, auth_headers, monkeypatch: pytest.MonkeyPatch
) -> None:
    """B1：`/bank-flow/import` 的 Excel/CSV 解析进解析池（无嵌套风险的那两类）。"""
    from app.services.bank_flow_analyzer import BankFlowAnalyzer

    seen: list[str] = []
    real_csv = BankFlowAnalyzer.parse_csv

    def spy_csv(self, path, *a, **kw):
        seen.append(threading.current_thread().name)
        return real_csv(self, path, *a, **kw)

    monkeypatch.setattr(BankFlowAnalyzer, "parse_csv", spy_csv)

    r = client.post(
        "/api/v1/bank-flow/import",
        headers=auth_headers,
        files={"file": ("流水.csv", _csv_bytes(), "text/csv")},
    )
    assert r.status_code == 200, f"{r.status_code} {r.text[:300]}"
    assert seen, "parse_csv 没被调用，用例没测到东西"
    assert seen[0].startswith("parse"), f"银行流水解析仍占着事件循环: {seen[0]}"
    body = r.json()["data"]
    assert body["transactions_imported"] == 2, f"解析结果不对: {body}"


def test_bank_flow_ocr_branches_do_not_hold_a_parse_slot(
    client, auth_headers, monkeypatch: pytest.MonkeyPatch
) -> None:
    """B1 测量结论的形状锁：PDF/图片导入的外壳**不许**占解析池槽位。

    `BankFlowAnalyzer._parse_pdf_with_ocr` / `_parse_image_with_ocr`
    （app/services/bank_flow_analyzer.py:517,540）会在自己所在线程里
    `asyncio.run(DocumentService.extract_text(...))`，而 `extract_text` 内部
    就是 `run_blocking` → 解析池。外层再占一个槽位就成了"持一等二"，
    实测 4 个并发（= 默认 parse_max_workers）时 4 个导入全部超时，
    **且之后解析池探针仍然失败**（文档/知识库/数据采集一起陪葬）：

        [A 全程 run_blocking] n=4: 4.01s, 异常=4, 之后解析池探针=-2.00s
        [B 外壳走 to_thread ] n=4: 0.51s, 异常=0, 之后解析池探针=0.05s

    所以这两类走"外壳不占池"的写法。本用例只钉形状：既不在 MainThread（循环）上，
    也不在 parse* 线程上。Phase 3 若拆掉那两个 asyncio.run，这条要跟着改回
    `startswith("parse")`，不是删掉。
    """
    from app.services.bank_flow_analyzer import BankFlowAnalyzer

    seen: list[str] = []
    real_pdf = BankFlowAnalyzer.parse_pdf

    def spy_pdf(self, path):
        seen.append(threading.current_thread().name)
        return real_pdf(self, path)

    monkeypatch.setattr(BankFlowAnalyzer, "parse_pdf", spy_pdf)

    r = client.post(
        "/api/v1/bank-flow/import",
        headers=auth_headers,
        files={"file": ("对账单.pdf", b"%PDF-1.4\n", "application/pdf")},
    )
    assert r.status_code == 200, f"{r.status_code} {r.text[:300]}"
    assert seen, "parse_pdf 没被调用，用例没测到东西"
    assert seen[0] != "MainThread", "扫描件导入仍在事件循环上阻塞"
    assert not seen[0].startswith("parse"), (
        f"外壳占了解析池槽位（{seen[0]}）：内层 OCR 再排一次就是自锁"
    )


async def test_bid_review_batch_analysis_is_offloaded_and_serialized(
    isolated_settings, admin_user: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """B1：投标批量分析既不能占循环，也必须串行（共享可变对象）。

    用 AsyncClient 而不是 `client` fixture：要的是**同循环上的两个并发请求**，
    TestClient 的 portal 测不出交叠。判据两条：
      1. `analyze_batch` 落在解析线程（不是 MainThread）；
      2. enter/exit 事件绝不交叠 —— 少了那把 `asyncio.Lock`，
         两个请求会在池里真的同时跑（这里每次 sleep 0.1s，交叠必现）。
    """
    from httpx import ASGITransport, AsyncClient

    import app.api.bid_review as bid_api
    from app.main import create_app
    from app.services import bid_doc_parser

    # 两个进程级单例绑的是"第一次构造时的 upload_dir"，全量跑时那是别的临时目录
    monkeypatch.setattr(bid_doc_parser, "_parser_instance", None)
    monkeypatch.setattr(bid_doc_parser, "_analyzer_instance", None)

    events: list[tuple[str, str]] = []
    real_analyze = bid_api._analyze_bid_batch_sync

    def traced(analyzer, project_name, documents):
        name = threading.current_thread().name
        events.append(("enter", name))
        time.sleep(0.1)
        out = real_analyze(analyzer, project_name, documents)
        events.append(("exit", name))
        return out

    monkeypatch.setattr(bid_api, "_analyze_bid_batch_sync", traced)

    app = create_app()
    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test", timeout=60.0
        ) as ac:
            login = await ac.post("/api/v1/auth/login", json=admin_user)
            assert login.status_code == 200, f"登录失败: {login.status_code} {login.text[:200]}"
            headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

            responses = await asyncio.gather(
                *(
                    ac.post(
                        "/api/v1/bid-review/documents/upload",
                        headers=headers,
                        data={"project_name": f"项目{i}"},
                        files=[
                            (
                                "files",
                                (f"甲公司{i}_标书.txt", f"投标人：甲公司{i}".encode(), "text/plain"),
                            )
                        ],
                    )
                    for i in range(3)
                )
            )

    bad = [(r.status_code, r.text[:200]) for r in responses if r.status_code != 200]
    assert not bad, f"批量上传里有非 200 的: {bad[:2]}"
    assert len([e for e in events if e[0] == "enter"]) == 3, (
        f"3 个请求里只有 {len(events)} 个事件落进了被测代码，用例是空的"
    )
    for kind, name in events:
        assert name != "MainThread", f"{kind} 仍在事件循环上跑"
        assert name.startswith("parse"), f"{kind} 没进解析池，线程名: {name}"

    depth = 0
    max_depth = 0
    for kind, _name in events:
        depth += 1 if kind == "enter" else -1
        assert depth >= 0, f"事件序列不合法（先 exit 后 enter）: {events}"
        max_depth = max(max_depth, depth)
    assert max_depth == 1, (
        f"两次 analyze_batch 交叠了（最大并发 {max_depth}）：共享指纹对象被并发读写，"
        f"结果取决于调度顺序。事件序列: {events}"
    )


# ─── 修复轮 1 F-5.3：模块级 asyncio.Lock 绑的是第一个被争用的 loop ───


def test_bid_review_batch_guard_survives_a_second_contended_loop(
    isolated_settings, admin_user: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """第二个**被争用**的 loop 必须也能串行，而不是炸在 loop 绑定上。

    `app/api/bid_review.py` 的 `_batch_analysis_guard = asyncio.Lock()` 写在模块级。
    3.12 的 `asyncio.Lock` 由 `_LoopBoundMixin` 在**第一次需要等待**时才绑定当前 loop
    （无争用的 `acquire()` 快路径根本不碰 `_get_loop()`），所以今天只有一条用例争用
    它，这个缺陷就是隐形的；一旦出现第二个争用的 loop（第二个测试、第二个 app、
    或任何在这个进程里另起 loop 的调用方），那一次 `await acquire()` 直接
    `RuntimeError: ... is bound to a different event loop`，端点变 500。

    所以这条用例刻意跑**两轮**：每轮两个并发请求（每次都让被桩慢化的 analyze 真的
    排队），第一轮把锁绑到 loop#1，第二轮换新 loop 再来一次。断言两轮的响应都是
    200，且**每一轮内部**串行度仍是 1（防止"把锁删掉"被读成修好了）。
    """
    from httpx import ASGITransport, AsyncClient

    import app.api.bid_review as bid_api
    from app.core.container import get_container, reset_container
    from app.main import create_app
    from app.services import bid_doc_parser

    monkeypatch.setattr(bid_doc_parser, "_parser_instance", None, raising=False)
    monkeypatch.setattr(bid_doc_parser, "_analyzer_instance", None, raising=False)

    events: list[tuple[str, str]] = []
    real_analyze = bid_api._analyze_bid_batch_sync

    def traced(analyzer, project_name, documents):  # noqa: ANN001
        events.append(("enter", threading.current_thread().name))
        time.sleep(0.08)             # 两个并发请求必然在锁上排队
        out = real_analyze(analyzer, project_name, documents)
        events.append(("exit", threading.current_thread().name))
        return out

    monkeypatch.setattr(bid_api, "_analyze_bid_batch_sync", traced)

    def _drop_container_between_loops() -> None:
        """换一个 loop 之前先把上一轮的引擎拆掉（口径同 conftest 的收尾）。"""
        container = get_container()
        if container is not None and container.is_initialized("database"):
            db = container.database()
            engine = getattr(db, "_engine", None)
            if engine is not None:
                engine.sync_engine.dispose()
                db._initialized = False
                db._engine = None
        reset_container()

    async def one_round() -> list[int]:
        events.clear()
        app = create_app()
        async with app.router.lifespan_context(app):
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test", timeout=60.0
            ) as ac:
                login = await ac.post("/api/v1/auth/login", json=admin_user)
                assert login.status_code == 200, (
                    f"登录失败，用例前提不成立: {login.status_code} {login.text[:200]}"
                )
                headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}
                responses = await asyncio.gather(
                    *(
                        ac.post(
                            "/api/v1/bid-review/documents/upload",
                            headers=headers,
                            data={"project_name": f"串行第二轮-{i}"},
                            files=[
                                (
                                    "files",
                                    (f"乙公司{i}_标书.txt", f"投标人：乙公司{i}".encode(), "text/plain"),
                                )
                            ],
                        )
                        for i in range(2)
                    )
                )
                codes = [r.status_code for r in responses]
                if codes != [200, 200]:
                    # 把响应体留下：修前这一轮炸的是 RuntimeError（bound to a different event loop）
                    raise AssertionError(
                        f"非 200 的响应: {list(zip(codes, [r.text[:200] for r in responses], strict=True))}"
                    )
                return codes

    _drop_container_between_loops()
    first = asyncio.run(one_round())
    first_events = list(events)

    _drop_container_between_loops()
    second = asyncio.run(one_round())
    second_events = list(events)

    assert first == [200, 200] and second == [200, 200]
    for label, evs in (("第一轮", first_events), ("第二轮", second_events)):
        assert len([e for e in evs if e[0] == "enter"]) == 2, (
            f"{label}：两个请求没有都走到被串行化的那段，用例是空的: {evs}"
        )
        depth = 0
        max_depth = 0
        for kind, _name in evs:
            depth += 1 if kind == "enter" else -1
            max_depth = max(max_depth, depth)
        assert max_depth == 1, (
            f"{label}：串行丢了（最大并发 {max_depth}）—— 换 per-loop 锁不许把锁本身换没: {evs}"
        )


# ─── Task 2 B2：workers 策略（SQLite 只能单进程，>1 是启动拒绝） ───
#
# 本用例组放在 tests/test_parse_offload.py 而不是 tests/test_core.py：分派给的
# 测试面只有这几个文件，而 B2 与 P2-1 同属"单进程约束"这一条线。
#
# **BLOCKED 说明（不许用推理代替实测）**：这里能测的是策略函数与 create_app 的
# 拒绝路径，两者都不需要真的连库。"PostgreSQL 上 WORKERS>1 真的能跑"这一条
# 本机没有 PG 实例（`where psql` 无、5432 未监听），属于 KNOWN_GAPS.md N46 的
# 待验证项，报告里按 BLOCKED 记录，不在这里假装通过。


_PG_URL = "postgresql+asyncpg://audit:audit@127.0.0.1:5432/audit"
_FAKE_SECRET = "unit-test-secret-key-0123456789-0123456789-abcd"


def _settings(tmp_path: Path | None = None, **overrides: Any):
    """构造一份与本机和仓库 `.env` 无关的 Settings。

    C1 复核时改过两处（都是**用例侧**缺陷，不是策略缺陷；策略本身在
    `python -m app.main` 上实测确实拒绝）：

    1. `_env_file=None`：仓库根的 `.env` 写着 `WORKERS=2`（本机实测
       `grep '^WORKERS' .env` = 2），而 `Settings.model_config` 是
       `env_file=".env"`，于是"默认就是 1 个进程"这类断言在一台开发机上必然红
       —— 全量跑就是这么炸的（`assert 2 == 1`）。显式关掉 env_file 才是本仓
       既有做法（`tests/test_database_init_mode.py` 的 `_env_file=None` 同规），
       N57(b) 也记着"实例化 Settings 会带副作用"这类串味问题。
    2. 三个会落盘的目录一律钉进临时树：`Settings` 的校验器在**构造期**就 mkdir
       （`app/core/config.py:572-582`），不钉住就会写到 `./data` 与 `./output`
       ——本任务硬约束是不写 `data/`。
    """
    from app.core.config import Settings

    base: dict[str, Any] = {
        "env": "development",
        "debug": False,
        "secret_key": _FAKE_SECRET,
        "default_admin_password": "unit-admin-password",
    }
    if tmp_path is not None:
        base.update({
            "database_url": f"sqlite+aiosqlite:///{tmp_path / 'settings.db'}",
            "upload_dir": str(tmp_path / "uploads"),
            "chroma_persist_dir": str(tmp_path / "chroma"),
        })
    base.update(overrides)
    return Settings(_env_file=None, **base)


def test_sqlite_workers_gt1_is_refused_with_a_readable_reason(
    tmp_path: Path,
) -> None:
    """SQLite + WORKERS=4 → 拒绝启动，并且原因要说清"为什么"和"怎么办"。"""
    from app.main import resolve_worker_count

    settings = _settings(
        tmp_path,
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'w.db'}",
        workers=4,
        upload_dir=str(tmp_path / "uploads"),
        chroma_persist_dir=str(tmp_path / "chroma"),
    )
    assert settings.is_sqlite is True
    with pytest.raises(RuntimeError) as exc:
        resolve_worker_count(settings)
    reason = str(exc.value)
    assert "WORKERS=4" in reason, f"拒绝原因没点名请求的进程数: {reason}"
    assert "SQLite" in reason
    assert "chain_audit" in reason, f"没说明真实原因是链式留痕的进程内锁: {reason}"
    assert "N46" in reason, f"没把缺口编号交给运维去查: {reason}"
    assert "WORKERS=1" in reason or "postgresql" in reason, (
        f"只报错不给处置路径: {reason}"
    )


def test_sqlite_workers_gt1_refuses_production_create_app(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """生产形态下 `create_app()` 必须拒绝，而且要在任何副作用之前。

    这条钉的是 compose/Dockerfile 那条真实启动路径
    （`python -m uvicorn app.main:app --workers ${WORKERS}`，`Dockerfile:116-118`、
    `docker-entrypoint.sh:47-49`）：`run()` 根本不在这条路上，只在 `run()` 里判
    等于没判。
    """
    from app.core.config import get_settings
    from app.main import create_app

    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path / 'w2.db'}")
    monkeypatch.setenv("WORKERS", "4")
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("DEBUG", "false")
    monkeypatch.setenv("SECRET_KEY", _FAKE_SECRET)
    monkeypatch.setenv("DEFAULT_ADMIN_PASSWORD", "unit-admin-password")
    monkeypatch.setenv("LLM_AUTO_FALLBACK_TO_MOCK", "false")  # N37：生产环境带 true 现在直接拒绝启动
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path / "chroma"))
    get_settings.cache_clear()
    try:
        with pytest.raises(RuntimeError) as exc:
            create_app()
        assert "SQLite" in str(exc.value)
        assert "WORKERS=4" in str(exc.value)
        # 拒绝必须早于"碰数据库"这段副作用。C1 复核时这里写的是 `not
        # (tmp_path/"uploads").exists()`，全量跑当场红 —— 那条断言在这套装配下**不可能
        # 成立**：目录是 `Settings` 自己的校验器在构造期 mkdir 的
        # （`app/core/config.py:572-582`），而 `create_app()` 必然先 `get_settings()`
        # 才能拿到 settings 去过守卫。改钉真正要紧的那两件事：没建库、容器没初始化过
        # database（连库/建表都在 `init_container()` 之后，非法配置不该留下库文件）。
        assert not (tmp_path / "w2.db").exists(), (
            "create_app 在拒绝之前已经建库/连库：非法 worker 配置不该留下任何库痕迹"
        )
        from app.core.container import get_container

        container = get_container()
        assert container is None or not container.is_initialized("database"), (
            "拒绝启动之前容器的 database 已初始化：策略检查被排到了副作用之后"
        )
    finally:
        get_settings.cache_clear()


def test_development_create_app_is_not_blocked_but_run_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """边界钉two半：开发形态 `create_app()` 放行（否则整个测试面在收集阶段就炸），
    但 `run()` 这个入口无论什么环境都拒绝。

    背景是本机实测：仓库里的 `./.env` 带着 `WORKERS=2` + SQLite 的非法组合，
    无条件在 `create_app()` 里抛会让 `import app.main` 直接失败
    （`tests/test_api.py`、`tests/test_core.py` 都成 collection error）。
    """
    from app.core.config import get_settings
    from app.main import create_app, run

    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path / 'w4.db'}")
    monkeypatch.setenv("WORKERS", "2")
    monkeypatch.setenv("ENV", "development")
    monkeypatch.setenv("DEBUG", "true")
    monkeypatch.setenv("SECRET_KEY", _FAKE_SECRET)
    monkeypatch.setenv("DEFAULT_ADMIN_PASSWORD", "unit-admin-password")
    monkeypatch.setenv("LLM_AUTO_FALLBACK_TO_MOCK", "false")  # N37：生产环境带 true 现在直接拒绝启动
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path / "chroma"))
    get_settings.cache_clear()

    started: list[int] = []
    import uvicorn

    def fake_run(*args: Any, **kwargs: Any) -> None:
        started.append(int(kwargs.get("workers", -1)))

    monkeypatch.setattr(uvicorn, "run", fake_run)
    monkeypatch.setattr("app.main._is_port_in_use", lambda *_a: (False, "not in use"))
    monkeypatch.setattr("app.main._find_available_port", lambda *_a, **_k: 8000)
    try:
        assert create_app() is not None, "开发形态被误拦：测试装配将全部无法导入 app.main"
        with pytest.raises(RuntimeError) as exc:
            run()
        assert "WORKERS=2" in str(exc.value)
        assert not started, f"拒绝之前竟然已经把 uvicorn.run 叫起来了: {started}"
    finally:
        get_settings.cache_clear()


def test_postgres_workers_gt1_is_passed_to_uvicorn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PostgreSQL 时 `run()` 尊重 settings.workers —— 不是永远 1。

    这条同样只构造配置、不连库（`uvicorn.run` 被桩掉），所以不需要 PG 实例；
    真机 PG 上的多进程启动仍是 BLOCKED，见本节开头的说明。
    """
    from app.core.config import get_settings

    monkeypatch.setenv("DATABASE_URL", _PG_URL)
    monkeypatch.setenv("WORKERS", "3")
    monkeypatch.setenv("ENV", "development")
    monkeypatch.setenv("DEBUG", "true")
    monkeypatch.setenv("SECRET_KEY", _FAKE_SECRET)
    monkeypatch.setenv("DEFAULT_ADMIN_PASSWORD", "unit-admin-password")
    monkeypatch.setenv("LLM_AUTO_FALLBACK_TO_MOCK", "false")  # N37：生产环境带 true 现在直接拒绝启动
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path / "chroma"))
    get_settings.cache_clear()

    started: list[int] = []
    import uvicorn

    monkeypatch.setattr(
        uvicorn, "run", lambda *a, **kw: started.append(int(kw.get("workers", -1)))
    )
    monkeypatch.setattr("app.main._is_port_in_use", lambda *_a: (False, "not in use"))
    monkeypatch.setattr("app.main._find_available_port", lambda *_a, **_k: 8000)
    try:
        from app.main import run

        run()
    finally:
        get_settings.cache_clear()

    assert started == [3], f"PG 下 workers 没按配置传给 uvicorn: {started}"


def test_sqlite_default_still_starts_with_one_worker(tmp_path: Path) -> None:
    """默认配置（WORKERS 未设）必须还是 1 —— 不能把"拒绝 >1"做成"拒绝一切"。"""
    from app.main import resolve_worker_count

    settings = _settings(
        tmp_path, database_url=f"sqlite+aiosqlite:///{tmp_path / 'w3.db'}"
    )
    assert settings.workers == 1, (
        "这里测的是没设 WORKERS 时的字段默认值；若读到开发机 .env 里的 WORKERS=2，"
        "测到的就是那台机器的配置而不是默认策略（_settings 已用 _env_file=None 断开）"
    )
    assert resolve_worker_count(settings) == 1


def test_postgres_shaped_config_honours_workers(tmp_path: Path) -> None:
    """PostgreSQL 时按 settings.workers 放行（**策略**层面，不需要 PG 实例）。

    这条只构造 Settings、不连库：`resolve_worker_count` 读的是 `is_sqlite` 与
    `workers` 两个字段，没有 IO。真机 PG 上的多进程启动是另一件事，本机没有实例，
    见上面的 BLOCKED 说明与报告的 KNOWN_GAPS N46 待验证项。
    """
    from app.main import resolve_worker_count

    settings = _settings(tmp_path, database_url=_PG_URL, workers=4)
    assert settings.is_sqlite is False, "database_url 没被认成非 SQLite，策略分支就测错了"
    assert resolve_worker_count(settings) == 4


def test_workers_config_field_bounds(tmp_path: Path) -> None:
    """`WORKERS` 必须是活旋钮：默认 1、下限 1（0/负数属配置故障，不许静默变 1）。"""
    from pydantic import ValidationError

    from app.core.config import Settings

    assert Settings.model_fields["workers"].default == 1
    with pytest.raises(ValidationError):
        _settings(tmp_path, workers=0)


# ─── 修复轮 1 F-3：验收证据本体不许在"探针从来没成功"时给出 PASS ───


def _load_probe_script():
    """按文件路径加载 `scripts/prove_event_loop_responsiveness.py`（scripts/ 不是包）。

    做法沿用 `tests/test_audit_chain.py:691`。这条脚本是阶段验收 #3 唯一的证据本体，
    所以它的判定逻辑也得有用例钉住 —— 否则"证据"本身仍然是人工读一遍的输出。
    """
    import importlib.util

    script = Path(__file__).resolve().parent.parent / "scripts" / "prove_event_loop_responsiveness.py"
    spec = importlib.util.spec_from_file_location("prove_event_loop_responsiveness", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def test_probe_non_200_voids_the_measurement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """每一次 `GET /healthz` 都回 500 时：样本不进百分位、整轮按 exit 2 作废。

    红得很难看的那一面：修前这些 500 的往返时间照样进 `samples_ms`，
    只有 `probe_errors` 计数 + 一行 `[WARN]`，于是 P99 很低、结论 **PASS、exit 0**。
    一个能为"探针从来没成功过"发 PASS 的测量仪，量不出任何东西。
    """
    import asyncio as _asyncio

    from fastapi import FastAPI
    from fastapi.responses import JSONResponse

    module = _load_probe_script()

    fake = FastAPI()

    @fake.get("/healthz")
    async def _healthz() -> JSONResponse:   # pragma: no cover - 被测的就是这条
        return JSONResponse({"detail": "boom"}, status_code=500)

    @fake.post("/api/v1/documents/parse")
    async def _parse() -> dict[str, str]:   # pragma: no cover
        await _asyncio.sleep(0.25)          # 让采样协程真的攒够样本
        return {"text": "ok"}

    import app.main as app_main

    monkeypatch.setattr(app_main, "create_app", lambda: fake, raising=False)

    result, code = await module._measure(
        requests=3,
        slow_seconds=0.25,
        interval=0.005,
        probe="/healthz",
        url=None,
        token="fake-token",
        username="u",
        password="p",
        calls=["a", "b", "c"],
    )

    assert code == 2, f"探针全程 500 却没有以 exit 2 作废这次测量: code={code} verdict={result['verdict']}"
    assert result["verdict"] == "PROBE_FAILED"
    assert result["probe_failures"] >= 1, f"非 200 的采样必须被记账: {result}"
    first = result["probe_first_failure"]
    assert first["status"] == 500, f"要能报出失败状态码: {first}"
    assert "boom" in str(first["body"]), f"要能报出响应体前缀: {first}"
    # 非 200 的样本绝不进百分位：这里 200 样本为 0，任何分位数都必须是 null
    assert result["samples"] == 0, f"500 的往返被算进了百分位: {result['samples']}"
    assert result["p99_ms"] is None and result["pass_p99_under_threshold"] is False


def test_small_sample_count_is_printed_with_the_verdict(
    capsys: pytest.CaptureManager[str],
) -> None:
    """结论必须与 `n` 一起印出来，且 `n < 200` 要明说"最近秩 P99 就是最大值"。

    这条钉的是可读性缺陷的另一半：`/readyz` 那次单点 447ms 之所以被当成
    "百分位结论"，就是因为小样本下 P99 与 max 是同一个数而输出没写明 n。
    裁定要求的是**披露**，不是调阈值或调采样数 —— 本用例不引入任何开关。
    """
    module = _load_probe_script()

    samples = [float(i) for i in range(1, 46)]           # n=45
    stamps = [float(i) / 100.0 for i in range(1, 46)]
    result: dict[str, object] = {
        "mode": "in-process-asgi",
        "probe": "/healthz",
        "requests": 20,
        "slow_seconds": 0.2,
        "stubbed_parser": True,
        "login_ok": True,
        "parse_statuses_ok": 20,
        "parse_statuses_nonok": [],
        "threshold_ms": module.P99_THRESHOLD_MS,
        "min_samples_required": module.MIN_SAMPLES,
        "probe_failures": 0,
        "verdict": "PASS",
    }
    result.update(module._describe(samples, stamps))
    assert result["samples"] == 45 and result["p99_ms"] == 45.0, (
        "前提：最近秩 P99 在 n=45 时**就是**最大值 45.0ms（这正是本用例要说清的事）"
    )

    module._print_human(result)   # type: ignore[arg-type]
    printed = capsys.readouterr()
    text = printed.out + printed.err
    assert "n=45" in text, f"判定那行必须带上样本数: {text}"
    assert "200" in text and "最大值" in text, (
        f"n<200 时必须明说最近秩 P99 等于最大值: {text}"
    )


def test_probe_script_default_workdir_follows_the_temp_dir() -> None:
    """复现性工件不能把某台开发机的目录写进源码（`C:/Users/admin/...`）。

    判据是两条一起：`DEFAULT_WORKDIR` 的父目录必须是 `tempfile.gettempdir()`
    （本机它恰好也在某个用户目录下 —— 那不是缺陷，写死才是），
    且脚本源码里不再出现那台机器的字面路径。
    """
    import tempfile

    module = _load_probe_script()
    assert Path(module.DEFAULT_WORKDIR).parent == Path(tempfile.gettempdir()), (
        f"DEFAULT_WORKDIR 必须由 tempfile.gettempdir() 推导，实际: {module.DEFAULT_WORKDIR}"
    )
    script = (
        Path(__file__).resolve().parent.parent / "scripts" / "prove_event_loop_responsiveness.py"
    )
    source = script.read_text(encoding="utf-8")
    assert "C:/Users/admin" not in source, "脚本源码里仍写着某台开发机的绝对路径"
