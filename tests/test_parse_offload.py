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

            # 先把 OCR registry 的惰性初始化做掉：`get_ocr_registry()` 第一次会在
            # 事件循环上 import paddleocr/easyocr/tesseract（秒级的同步导入，
            # app/services/ocr/registry.py:90 的事，不在本任务文件范围）。
            # 它与被测对象（"端点批量循环有没有占死 loop"）无关，不该混进测量。
            from app.services.ocr import get_ocr_registry

            await get_ocr_registry()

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
        data={"project_id": "zipcase", "auto_extract_zip": "true"},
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

    project_dir = Path(isolated_settings.upload_dir) / "project_zipcase"
    saved = list(project_dir.rglob("*审计.txt"))
    assert len(saved) == 1, f"落盘结果不对: {saved}"
    assert saved[0].read_text(encoding="utf-8") == "多支付工程款 1.2 万元"
    assert not list(project_dir.rglob("*恶意.exe")), "白名单外条目在磁盘上留了文件"



