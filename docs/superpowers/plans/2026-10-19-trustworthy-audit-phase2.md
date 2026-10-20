# Phase 2 · 可用性与真库落地 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让这套审计平台在真实使用中站得住：解析大文档不再冻结整站，向量检索真的在工作（且坏掉时会明说），`bid_review` 的所有业务数据重启后仍在，并在**真实 PostgreSQL** 上把迁移、外键与审计链跑通一次，而不是"推理上可用"。

**Architecture:** 三处收口都在既有分层内（`api → services → infrastructure`）：① 阻塞解析统一经 `app/core/offload.py` 的 `run_blocking()` 移出事件循环，超时/失败走既有 `app/core/errors.py` 工厂；② 向量侧把**已经写好但从未接线**的 embedder 真正注入 Chroma，并把"不可用"从静默返回 `[]` 改成显式状态与错误；③ `bid_review` 剩余 5 个模块级 dict 落到新表 `bid_review_artifacts`，沿用 Phase 1 的"信封 + 明细 JSON + legacy_payload 原样还原"套路。PostgreSQL 任务不改架构，只把 Phase 1 遗留的"推理未实测"变成实测，并修掉它必然暴露的两件事（链号分配消费语义、`PRAGMA foreign_keys`）。

**Tech Stack:** FastAPI、SQLAlchemy 2.0 async（`aiosqlite` / `asyncpg`，两者都已在 `pyproject.toml:67` 声明）、alembic、ChromaDB、pytest 8（`asyncio_mode=auto`）、ruff 0.17、mypy。

**Spec:** `docs/KNOWN_GAPS.md`（P2-1 第 73 行、N14/N15 第 149-150 行、N42/N43/N46/N54/N55、"内存态存储"那一行）+ `docs/superpowers/plans/2026-10-18-trustworthy-audit-phase1.md` 末尾"后续阶段"一节与"Phase 1 完成状态"一节。**本计划的每条任务都要在这两处能指回一个编号**，指不回的就不该做。

## Global Constraints

- Python 3.12；新文件一律 `from __future__ import annotations`。
- **不新增依赖**。PG 驱动用已经声明的 `asyncpg>=0.29.0,<1.0.0`；不要装 `psycopg2`。
- ORM 只用 SQLAlchemy 2.0 declarative，且新表必须复用 `app.infrastructure.database.Base`；schema 变更只走 alembic，且 `alembic/env.py` 必须显式 `import` 新模型模块（Phase 1 的教训：不 import 就 autogenerate 不到）。
- 鉴权只走 `require_action(Resource.X, Action.Y)`（`app/core/permissions.py`），不得新增裸 `role == "admin"` 判断。
- 禁止 `except Exception: pass`；被吞掉的每一处都要么改成显式失败，要么 `logger.error(..., exc_info=True)` + 状态可见。
- 写文件 UTF-8 + `newline='\n'`；**不要**在 `bash -c` 字符串里放反引号（会被命令替换，Phase 1 已因此丢过文本）。
- git：本仓路径含中文，每条命令都要 `-c safe.directory='D:/工作/audit'`（或导出 `GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='D:/工作/audit'`）；**每条 `git commit`（含 `--amend`）必须带 `--no-verify`**，消息一律 `git commit -F <file>`（本会话已因漏带 `--no-verify` 把 88 行未提交改动 stash 进钩子临时文件并挂死）。
- 门禁基线（Phase 1 收尾实测，控制器本人复核）：`pytest tests/ -m "not slow"` = **1095 passed / 7 deselected / 0 failed**；`ruff check app/ tests/ alembic/` = All checks passed!；`mypy app/ --ignore-missing-imports` = exit 0（269 files）。全量在本机约 9 分钟（并发时 13 分钟），bash timeout 用 600000ms。**这个数字会随任务推进过期**（Task 1 结束时已是 1107）：每个任务开工前先跑一次全量、把看到的数字写进该任务的报告，收尾再跑一次对照，不许沿用计划里的旧数。
- **不许用推理代替实测**：任何"PG 上应该没问题"的结论，必须给出命令与输出；拿不到实例就是 BLOCKED，写清缺什么，不得标 ✅。
- 子代理执行约束（本会话四次撞 harness 150 轮上限的教训）：每次派发 ≤5 个工作项；**每个工作项完成即提交**；报告**边做边追加**到报告文件，绝不攒到最后写；控制者自己复核门禁。
- 开发库 `data/audit.db` 不得被测试写入：已知好值 md5 `25e0e101406d7990b02df2c1ca9f88bd`；每条任务收尾时核对该值不变。
- 涉及系统环境的动作（安装 PostgreSQL、起服务、开放端口、提权）：**先取得用户明确同意再执行**，且优先选不改系统的路径（见 Task 6 Step 1）。

## 文件结构（本计划新增/修改的边界）

| 文件 | 职责 |
|---|---|
| `app/core/offload.py`（新） | 唯一的"把同步阻塞挪出事件循环"出口：`run_blocking()` 负责 `to_thread` + 超时 + 耗时日志 + 统一错误形状 |
| `app/services/document_service.py` | 解析实现所在；本计划只改它如何被调用（同步分支 → `run_blocking`），不改解析算法 |
| `app/api/document.py`、`app/api/knowledge.py`、`app/api/data_collection.py`、`app/api/bank_flow.py`、`app/api/bid_review.py` | 上传/解析端点：把仍留在循环里的同步工作（`read`/`write_bytes`/zipfile、`pdf2image`、逐页 OCR、`rglob` 全目录）挪出去 |
| `app/infrastructure/vector/store.py` | Chroma 封装：本计划把"失败即静默"改成"失败有状态、可被外部读到"，并接受真正注入的 embedding function |
| `app/core/container.py`、`app/services/knowledge_service.py`、`app/knowledge/embedder.py` | 嵌入接线：`_vector()` 不再传 `embedding_fn=None`；`create_embedder()` 不再静默降级到哈希嵌入 |
| `app/core/health.py`、`app/api/knowledge.py`（`/stats`、`/reindex`） | 索引可观测性：状态来自真值而非 `_initialized` 旗标 |
| `app/infrastructure/bid_models.py`（新） | `BidReviewArtifact` 模型（`bid_review_artifacts` 表） |
| `app/services/bid_artifact_service.py`（新） | 该表唯一读写口：`save_artifact` / `get_artifact` / `list_artifacts` / `delete_artifact` / `payload_of` |
| `alembic/versions/2026_10_19_bid_review_artifacts.py`（新） | 上述表的迁移；`down_revision` 指向执行时的真实 head |
| `app/services/chain_audit.py`、`alembic/versions/2026_10_19_audit_seq_allocation.py`（新）、`app/infrastructure/audit_models.py` | PG 并发下的链号分配与串行化（Task 6） |
| `scripts/prove_event_loop_responsiveness.py`、`scripts/prove_pg_readiness.py`（新） | 两条"可复现的证据"脚本：P99 延迟实测、PG 全流程实测。验收靠它们，不靠人眼 |
| `tests/test_parse_offload.py`、`tests/test_vector_wiring.py`、`tests/test_bid_artifact_persistence.py`、`tests/test_chain_concurrency.py`（新） | 各任务的测试面（一律走 `isolated_settings`/临时库，绝不碰 `data/`） |

---

## Task 1: 解析移出事件循环（P2-1 的主干）

**为什么**：`app/services/document_service.py:79` 的 `extract_text` 是 `async def`，但它每个分支调的都是**同步**函数（`_parse_pdf:527` 用 pdfplumber/fitz/pypdf 逐页循环、`_extract_docx_text:141`、`_extract_excel_text:163`、`_extract_pptx_text:211`、`_extract_html_text:241`、`_extract_rtf_text:272`、`_extract_opendocument_text:304` 还会 `subprocess.run(timeout=60)`、`_extract_epub_text:377`）。`workers=1`（`app/main.py:532`）时，一次 40 页 PDF 解析把整个进程的事件循环占死，`/readyz`（`app/main.py:376`）、`/healthz`（`app/main.py:309`）与所有在跑的流式请求一起停。

**Files:**
- Create: `app/core/offload.py`、`tests/test_parse_offload.py`
- Modify: `app/services/document_service.py`（`:79` 起的分支调用、`:32` 的 `save_upload`、`:453-462` 的 `_parse_image_from_pil`、`:136-138` 的吞异常处）
- Test: `tests/test_parse_offload.py`

**Interfaces:**
- Consumes: 无（本任务是其它任务的基座）
- Produces: `run_blocking(fn: Callable[..., Any], *args: Any, timeout: float | None = None, label: str = "") -> Any`（`app/core/offload.py`）——失败/超时抛 `app/core/errors.py:50` 的 `service_error(...)` 产物（`ServiceError`，HTTP 503），并 `logger.error(..., exc_info=True)`；成功返回原函数结果。

- [ ] **Step 1: 写失败测试（事件循环在解析期间必须还能响应）**

```python
# tests/test_parse_offload.py
"""解析不得冻结事件循环（KNOWN_GAPS.md P2-1）。"""
from __future__ import annotations

import asyncio
import time

import pytest

from app.core.errors import ServiceError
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
    assert "odf" in str(exc.value.message)
```

- [ ] **Step 2: 跑测试确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_parse_offload.py -q -p no:cacheprovider`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.core.offload'`

- [ ] **Step 3: 写 `run_blocking`**

```python
# app/core/offload.py
"""把同步阻塞的解析工作移出事件循环（docs/KNOWN_GAPS.md P2-1）。

为什么要有这一个出口：`DocumentService.extract_text` 是 `async def`，但它每个分支
调的都是同步实现（pdfplumber 逐页、python-docx、pandas、LibreOffice 子进程），
`workers=1` 时一份大 PDF 会把整站的心跳端点一起拖死。散落各处写 `to_thread`
一定漏，所以集中成一个函数，顺便统一超时与错误形状。
"""
from __future__ import annotations

import asyncio
import functools
import time
from collections.abc import Callable
from typing import Any

from app.core.errors import service_error
from app.core.logging import get_logger

logger = get_logger("audit.offload")

# 解析默认上限：比 LibreOffice 子进程的 60s 略长，比"用户等得起"短。
DEFAULT_PARSE_TIMEOUT_SECONDS: float = 90.0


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
        raise service_error(
            "document_parse",
            f"文档解析超时（{name}，超过 {limit:.0f} 秒未完成）。"
            "请缩小文档或稍后重试；服务本身仍在运行。",
            details={"label": name, "timeout_seconds": limit},
        ) from e
    except Exception as e:
        logger.error("解析失败（%s）: %s", name, e, exc_info=True)
        raise service_error(
            "document_parse",
            f"文档解析失败（{name}）：{e}",
            details={"label": name},
        ) from e
    elapsed_ms = (time.perf_counter() - started) * 1000
    logger.info("解析完成 %s 用时 %.0f ms", name, elapsed_ms)
    return result
```

- [ ] **Step 4: 把 `DocumentService` 的同步分支挪出去**

`app/services/document_service.py:79` 起的 `extract_text` 每个分支都调同步函数。把这些调用改成经 `run_blocking`，**逐个分支照下面的形状改**（分支与行号已核对）：

```python
# 改前（示意，:527 的 PDF 分支）
text = self._parse_pdf(path_or_stream)

# 改后
text = await run_blocking(self._parse_pdf, path_or_stream, label="pdf")
```

需要改的分支（行号来自当前实现，动手前先 `grep -n "self\._parse\|self\._extract_" app/services/document_service.py` 复核）：`_parse_pdf:527`、`_extract_docx_text:141`、`_extract_excel_text:163`、`_extract_pptx_text:211`、`_extract_html_text:241`、`_extract_rtf_text:272`、`_extract_opendocument_text:304`、`_extract_epub_text:377`。`save_upload:32` 里的 `await file.read()`（`:56`）与 `write_bytes`（`:68`）也要把写盘挪出循环：

```python
        # 读进内存后，落盘这件事本身也是阻塞 IO
        written = await run_blocking(target_path.write_bytes, data, label="save_upload")
```

同文件 `parse_document:464` 与 `analyze_document:486` 内部调同步实现，同样经 `run_blocking`。

- [ ] **Step 5: 修掉那条一直返回空串的 OCR 退路**

`app/services/document_service.py:453-462` 的同步 `_parse_image_from_pil` 里用 `asyncio.new_event_loop()` + `run_until_complete` 调异步 OCR；它在**已运行的循环里必然抛错**，而 `:136-138` 把异常吞掉，于是 PDF 的图片 OCR 兜底**永远返回空串**。修法：`extract_text` 的 pdf 分支拿到文本为空时，改由异步侧直接 `await` OCR（不在同步函数里造循环），并把 `:136-138` 的静默改成 `logger.warning` 且让调用方知道"这份文档的文本要靠 OCR，而 OCR 失败了"。加一条用例钉住：给一份"无文本层的 PDF"，OCR 桩返回已知文本时结果必须非空；OCR 桩抛错时必须是显式失败而不是空串。上面两个桩用的 `_ocr_image_async` 是**本步要新建的异步入口**（现在还没有这个名字），落地前先 `grep -n "ocr\|_parse_image" app/services/document_service.py` 看现有异步 OCR 调用点（`app/services/ocr/base.py:94-97` 是现有的 executor 先例），把新入口命名与实现对齐后再写这两条用例。

```python
async def test_pdf_without_text_layer_uses_ocr_not_silence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """旧行为：同步函数里 new_event_loop → 必然异常 → 被吞 → 返回 ""。"""
    from app.services.document_service import DocumentService

    # 一份"没有文本层"的 PDF：pdfplumber 抽出空串，本该走图片 OCR
    pdf = tmp_path / "scan.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    service = DocumentService(upload_dir=str(tmp_path))
    monkeypatch.setattr(service, "_parse_pdf", lambda _p: "")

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
    monkeypatch.setattr(service, "_parse_pdf", lambda _p: "")

    async def broken_ocr(_b: bytes) -> str:
        raise RuntimeError("tesseract missing")

    monkeypatch.setattr(service, "_ocr_image_async", broken_ocr, raising=False)
    with pytest.raises(ServiceError):
        await service.extract_text(pdf)
```

- [ ] **Step 6: 跑绿 + 全量门禁 + 提交**

```bash
.venv/Scripts/python.exe -m pytest tests/test_parse_offload.py tests/test_ocr_backends.py -q -p no:cacheprovider
.venv/Scripts/python.exe -m ruff check app/ tests/ alembic/
.venv/Scripts/python.exe -m mypy app/ --ignore-missing-imports
.venv/Scripts/python.exe -m pytest tests/ -m "not slow" -q -p no:cacheprovider   # 基线 1095，零失败
```
提交（`--no-verify`，消息用 `-F 文件`）：`perf(parse): 解析移出事件循环，超时显式 503（Phase 2 Task 1 / P2-1）`

---

## Task 2: 其余阻塞点与单进程约束（P2-1 的收尾）

**为什么**：Task 1 只解决了 `DocumentService`。事实清点显示还有 5 处同步工作留在循环里，且两处**不是线程安全**的：`UniversalDataCollector` 自己持有 sqlite 连接（`app/services/data_collector.py:192,228`）且端点用的是全局单例（`:2028-2031`），`BidDocumentParser.analyze_batch` 会改共享 detector（`app/services/bid_doc_parser.py:79`）与内存 dict。仓库里已有正确先例：`app/api/sync_tasks.py:110-112` 是**每个线程新建一个 collector**。

**Files:**
- Modify: `app/api/document.py:902-963`（`upload-batch` 的逐文件 `write_bytes`/`zipfile`）、`:337-363`（`/documents/process` 的 `pdf2image.convert_from_path` + 逐页 OCR）、`:1023-1045`（`/documents/project/{id}?include_text=true` 的 `rglob` 全目录逐个解析）、`:594`（preview）
- Modify: `app/api/knowledge.py:935`（上传逐个 `extract_text`）、`app/api/audit.py:904,913,1307`（`ai-generate` / `plan/generate` 的 `rglob`+解析）
- Modify: `app/api/data_collection.py:113,149`（`dc.import_file`）、`app/api/bank_flow.py:70-76`
- Modify: `app/api/bid_review.py:1106,1116`（`save_upload` / `analyze_batch`）
- Modify: `app/main.py:532` 与 `app/core/config.py`（`workers` 依据 `settings.is_sqlite`，`config.py:566` 已有该属性）
- Test: `tests/test_parse_offload.py`（追加）、`scripts/prove_event_loop_responsiveness.py`（新）

**Interfaces:**
- Consumes: `run_blocking`（Task 1）
- Produces: `with_thread_scoped_collector()`（`app/services/data_collector.py` 新增的同步上下文管理器，供线程内取"本线程专属"的 collector）；`scripts/prove_event_loop_responsiveness.py` 输出的 P50/P95/P99 心跳延迟数字。

- [ ] **Step 1: 写失败测试（并发 20 份解析期间心跳不抖）**

```python
# tests/test_parse_offload.py 追加
async def test_twenty_concurrent_parses_do_not_starve_the_loop(
    client, auth_headers, monkeypatch
) -> None:
    """20 份"慢解析"同时在跑时，同一个事件循环上的心跳协程必须照常跳。

    修往前这些活全串在同一个循环上：任何一次同步 sleep 都直接占死 loop，
    心跳一次也跳不出来 —— 这条断言当场就红。

    为什么这里不断言 P99：`TestClient` 是同步的、内部自己起 portal，跨线程并发调
    它测出来的是客户端噪声不是服务端延迟。P99 < 200ms 归 Step 5 的
    `scripts/prove_event_loop_responsiveness.py`，对着真实 uvicorn 量。
    """
    import time

    from app.services.document_service import DocumentService

    def slow(*_a, **_k):
        time.sleep(0.2)          # 同步阻塞，形状与 pdfplumber 逐页一致
        return "正文"

    monkeypatch.setattr(DocumentService, "_extract_pdf_text_sync", slow, raising=False)

    ticks = 0
    stop = asyncio.Event()

    async def heartbeat() -> None:
        nonlocal ticks
        while not stop.is_set():
            await asyncio.sleep(0.01)
            ticks += 1

    hb = asyncio.create_task(heartbeat())
    try:
        await asyncio.gather(
            *(
                asyncio.to_thread(
                    client.post, "/api/v1/documents/parse",
                    json={"file_path": f"/tmp/x{i}.pdf"}, headers=auth_headers,
                )
                for i in range(20)
            )
        )
    finally:
        stop.set()
        await hb

    # 20 份 0.2s 的解析并发 ⇒ 至少 ~0.2s 墙钟；这期间每 10ms 一跳应得 ~20 跳以上
    assert ticks >= 15, f"事件循环被解析占死：只跳了 {ticks} 次"
```

桩函数名 `_extract_pdf_text_sync` 同样要在 Step 2 落地前先对齐真实同步入口（`grep -n "def _parse_pdf\|def _extract_" app/services/document_service.py`）。这条用例在 Task 1/2 落地前必然红（`ticks` 不够）；Step 5 的脚本负责量真实 P99。

并发发起这 20 个请求要用**异步**客户端：`httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test")`，在同一个 loop 上 `asyncio.gather`。`TestClient` 是同步的、内部一个 portal，多线程并发共用它会测到客户端自身的排队噪声——和上面"P99 不在这里断言"是同一个理由。若 `httpx.ASGITransport` 在本仓的测试装配里跑不通（`auth_headers` 走的是 TestClient 的登录），就在用例内直接构造一次已登录的 token 给 AsyncClient 用；这条替代路径写进报告，别默默退回 `to_thread(client.post, ...)`。

- [ ] **Step 2: 逐处挪出循环**

`app/api/document.py:353-363`（`/documents/process`）——把 `pdf2image.convert_from_path` 与逐页 OCR 整体交给 `run_blocking`，OCR 循环本身留在同步函数里（它就是同步的），但**必须**带 `settings.ocr_timeout_seconds`——该配置目前**零调用点**（`app/core/config.py:331`），本任务把它接成 `run_blocking(..., timeout=settings.ocr_timeout_seconds + 30)`，让"配了没生效"这件事到此为止。

`app/api/document.py:902-963`（`upload-batch`）：`zipfile` 解压与逐文件写盘整体进 `run_blocking`；`app/api/document.py:1023-1045`、`app/api/audit.py:904,913,1307`：`rglob` + 逐个解析的循环体改成 `await run_blocking(...)`，并且**先 `await asyncio.sleep(0)`** 让出，让长目录扫描可被心跳打断。

`app/api/knowledge.py:935`：逐文件 `extract_text` 改 `await run_blocking`；`app/api/data_collection.py:113,149` 与 `app/api/bank_flow.py:70-76`：见 Step 3。

- [ ] **Step 3: 线程安全的 collector（不能直接 to_thread 的那两处）**

```python
# app/services/data_collector.py 末尾新增
@contextmanager
def with_thread_scoped_collector() -> Iterator["UniversalDataCollector"]:
    """给线程内用：每次返回**本线程专属**的 collector。

    `UniversalDataCollector` 持有自己的 sqlite 连接（:192, :228），而端点用的是
    全局单例（:2028-2031）—— 把它丢进 `asyncio.to_thread` 会让两个线程共用一条
    连接。先例见 `app/api/sync_tasks.py:110-112`（每线程新建一个）。
    """
    collector = UniversalDataCollector()
    try:
        yield collector
    finally:
        collector.close()      # 已核实在 data_collector.py:195 存在；调用前先确认它是幂等的
```
`app/api/data_collection.py:113` 改为 `await run_blocking(_import_with_scoped_collector, file_path, label="data_collection")`，其中 `_import_with_scoped_collector` 是模块级同步函数，内部用上面这个上下文管理器。**不要**把 `with_thread_scoped_collector` 用在 async 代码路径里（它是同步上下文，异步侧仍走单例）。

`app/api/bid_review.py:1106,1116`：`save_upload`/`analyze_batch` 里"解析 + 图片落盘"这部分用 `run_blocking`，但**共享 detector 的改动必须串行化**：给该端点加一个模块级 `asyncio.Lock`（`app/api/bid_review.py` 顶部），包住 `analyze_batch` 那一段，注释写明"这是共享可变对象，不是防重入的装饰品"。

- [ ] **Step 4: `workers` 依据 `is_sqlite`**

`app/main.py:532` 现在是硬 `workers=1`。改成：SQLite 时必须 1（并在 `>1` 时**启动即报错**，因为这会同时打开 Phase 1 的链并发问题），PG 时按 `settings.workers`（若字段不存在，就在 `app/core/config.py` 加 `workers: int = Field(default=1, ge=1)`）。测试两条：SQLite + `WORKERS=4` → 拒绝启动并说明原因；PG + `WORKERS=4` → 允许。

- [ ] **Step 5: 证据脚本（不靠人眼）**

`scripts/prove_event_loop_responsiveness.py`：连一个真实服务（可用 `TestClient` + 后台 loop，也可指 `127.0.0.1:8000`），并发起 N 个带 `sleep` 桩的解析请求，采样 `/healthz` 往返，打印 P50/P95/P99。验收要求：脚本文档化用法 + 一次真实输出贴进报告。

- [ ] **Step 6: 全量门禁 + 提交**

同 Task 1 Step 6（含**开工前先量一次**全量基线、收尾再量一次与 `data/audit.db` md5 不变），提交：`perf(parse): 批量上传/OCR/导入路径移出事件循环，workers 依数据库类型收紧（Phase 2 Task 2）`

---

## Task 3: 嵌入真正接线 + 检索失败不得静默（N15 的前半）

**为什么**：清点结果很不好看 —— `app/core/container.py:181` 给 `ChromaVectorStore` 传的是 `embedding_fn=None  # 延迟注入`，而那句"延迟注入"**没有任何实现**：`app/services/knowledge_service.py:650` 的 `_get_embedder()` 全仓零调用点，`store.py:71` 收了 `container` 却从不读它。所以 collection 用的是 Chroma 的默认 embedding function，`store.py:243` 的 `_HashEmbeddingFunction` 是死代码。同时 `app/knowledge/embedder.py:263-264` 是 `except Exception:\n    pass` 然后返回 `HashEmbedding(384)`，`:68-70` 在嵌入服务不可达时**降级成零向量**；调用方永远只看到 `[]`，分不清"没匹配上"和"索引死了"。

**Files:**
- Create: `tests/test_vector_wiring.py`
- Modify: `app/core/container.py:169-186`（`_vector()` 真正注入）、`app/infrastructure/vector/store.py:87-138`（初始化失败不再"标记已尝试就完事"）、`:140-197`（`search`/`add_documents` 显式失败）、`:243`（死掉的 `_HashEmbeddingFunction` 的处置）、`app/knowledge/embedder.py:246-265`（不再静默降级）、`app/services/knowledge_service.py:640-707`（接线与 `_get_vector_store:641-642` 的吞异常）
- Modify: `app/core/config.py`（新增 `embedding_provider` 之类的显式选择，见 Step 3）

**Interfaces:**
- Consumes: Task 1 的 `run_blocking`（嵌入调用是同步阻塞的：`store.py:195` 的 `collection.upsert` 在 async 方法里同步跑）
- Produces:
  - `ChromaVectorStore.state() -> dict[str, Any]`，键固定为 `{"available": bool, "initialized": bool, "embedding": str, "count": int, "last_error": str | None}`
  - `VectorUnavailable(AppError 子类，HTTP 503)`（定义在 `app/infrastructure/vector/store.py`）
  - `create_embedder(explicit: str | None = None) -> tuple[Any, bool]`：签名不变，但**失败时抛**而不是静默换哈希嵌入（除非配置显式允许哈希兜底）

- [ ] **Step 1: 写失败测试**

```python
# tests/test_vector_wiring.py
from __future__ import annotations

import pytest

from app.core.container import get_container
from app.infrastructure.vector.store import VectorUnavailable


async def test_store_uses_the_configured_embedder_not_chromad_default(isolated_settings) -> None:
    """`embedding_fn=None` 时代就结束在这里：collection 用 Chroma 默认函数，
    仓库里那个 embedder 一次都没被调用过。"""
    vs = get_container().vector_store()
    await vs.initialize()
    assert vs.state()["embedding"] != "chroma-default", vs.state()


async def test_embedder_failure_is_loud_not_zero_vector(isolated_settings, monkeypatch) -> None:
    """嵌入服务挂了必须显式失败。旧行为：`[0.0] * dim` 静默写进索引
    （embedder.py:68-70），之后每条检索都返回"看着像结果"的距离。"""

    class _BoomEmbedder:
        async def embed(self, _text: str) -> list[float]:
            raise RuntimeError("embedding endpoint down")

    vs = get_container().vector_store()
    await vs.initialize()
    # 桩的对象取决于 Step 3 选的接法（LazyEmbedder 包装 vs 工厂）：
    # 两处都要覆盖 —— 查询侧走 store.py:152-161 的 `self._embedding_fn.embed(...)`，
    # 写入侧走 collection 的 embedding function（store.py:117-124、:195）。
    monkeypatch.setattr(vs, "_embedding_fn", _BoomEmbedder())
    with pytest.raises(VectorUnavailable):
        await vs.add_documents([{"id": "1", "content": "《预算法》第十四条", "metadata": {}}])


async def test_search_on_dead_index_raises_instead_of_empty(isolated_settings) -> None:
    """`total=0` 现在分不清"没匹配"和"索引死了"（knowledge.py:174 只打印 len(raw)）。

    修往前：`search` 在 `not self._available` 时 `return []`（store.py:148-149），
    调用方永远看到一次成功的空结果。
    """
    vs = get_container().vector_store()
    await vs.initialize()
    vs._available = False          # 模拟 Step 4 之后仍然活着但后端已死
    with pytest.raises(VectorUnavailable):
        await vs.search("预算法 第十四条", top_k=3)
```

- [ ] **Step 2: 跑测试确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_vector_wiring.py -q -p no:cacheprovider`
Expected: FAIL — `AttributeError: 'ChromaVectorStore' object has no attribute 'state'`

- [ ] **Step 3: 把 embedder 接上，并把降级变成显式选择**

`app/core/config.py` 增加一个字段（放 LLM 段附近，风格照 `llm_provider`）：

```python
    embedding_provider: str = Field(
        default="auto",
        description="嵌入来源：ollama | hash | auto。auto=尝试语义嵌入，"
        "失败则**报错**（不再静默退回哈希），除非显式设为 hash。",
    )
```

`app/knowledge/embedder.py:246-265` 改为：语义路径失败时，若 `settings.embedding_provider == "auto"` → 抛 `RuntimeError`（附原因），若是 `"hash"` → 返回 `HashEmbedding(384)` 并 `logger.warning("正在使用哈希嵌入（非语义），检索质量受限，索引需重建")`；`":68-70"` 与 `":98-107"` 的**零向量降级**删掉，改为向上抛。理由：零向量进了索引之后，相似度计算全是垃圾距离，而没有任何一处能看出来。

`app/core/container.py:169-186` 的 `_vector()` 改成真正注入：

```python
    def _vector():
        """容器构造**不得**加载嵌入模型：create_embedder() 里"载入 SentenceTransformer"
        是几秒级 IO，且服务不可达时会抛 —— 在容器构造里调它，等于让"嵌入端点没起"
        变成"应用起不动"，也毁掉本函数现有的懒加载契约（container.py:170-176 的注释）。
        传一个包装器进去，第一次 .embed() 时才真正建模型。"""
        from app.infrastructure.vector.store import ChromaVectorStore, LazyEmbedder

        return ChromaVectorStore(
            persist_dir=settings.chroma_persist_dir,
            embedding_fn=LazyEmbedder(settings.embedding_provider),
            container=container,
        )


# app/infrastructure/vector/store.py 新增
class LazyEmbedder:
    """把 create_embedder() 推迟到第一次真正要 embedding 的时候。

    建不出来就把异常存下来并继续抛给调用方 —— "索引死了"必须是**读得见的状态**
    （state()["last_error"]），不是启动期的一次崩溃。
    """

    def __init__(self, provider: str) -> None:
        self._provider = provider
        self._inner: Any = None

    def _ensure(self):
        if self._inner is None:
            from app.knowledge.embedder import create_embedder

            self._inner, _ = create_embedder(provider=self._provider)
        return self._inner

    async def embed(self, text: str) -> list[float]:
        return await self._ensure().embed(text)
```
（`create_embedder` 的现有签名是 `create_embedder(model_name: str | None = None)`，本任务把它改成接受 `provider` 关键字或直接加一个可选参数 —— 二选一，改完 `grep -rn "create_embedder(" app/ scripts/` 逐个对齐调用点。）
上面两段合起来就是同一件事：容器侧只交包装器，真正的模型加载推迟到第一次 `.embed()`。选包装器而不是工厂函数，因为 `store.py:152-161` 已经在 `await self._embedding_fn.embed(...)`，接口形状不变就不用动查询侧。

- [ ] **Step 4: 状态可读 + 失败上抛**

`store.py:140-197`：`search` 与 `add_documents` 在 `not self._available` 时**抛 `VectorUnavailable`**（`store.py` 内定义，继承 `app.core.exceptions.AppError`，`status_code=503`），并在 `state()["last_error"]` 留下原因；`initialize():130-138` 仍不抛（启动不该因索引挂掉而失败），但必须把异常文本存进 `_last_error`，`state()` 能读到。`add_documents` 改为**返回写入条数**（`int`），供 Task 4 的真值计数用。`store.py:195` 的同步 `upsert` 经 Task 1 的 `run_blocking`。`store.py:243` 的 `_HashEmbeddingFunction`：接线好后若仍无人引用就删掉，并在提交信息里说明（Phase 1 的经验：留着会被读成"有两条路"）。

- [ ] **Step 5: 健康检查读真值**

`app/core/health.py:298-313` 的 `_check_embedding` 现在从 `_initialized` 判"ready"，还读 `vs._backend`（`ChromaVectorStore` **没有这个属性**）。改成读 `vs.state()`，输出 `{available, embedding, count, last_error}`；`app/api/knowledge.py:273-321` 的 `/stats` 里 `vector_status` 同样改源（现在它读 `knowledge_service.py:494` 的 `_initialized`）。`tests/test_health.py:89-95` 目前把 `"unavailable"` 也当通过——改掉：unavailable 必须让检查失败，否则"索引死了"在 CI 里是绿的。

- [ ] **Step 6: 全量门禁 + 提交**

```bash
.venv/Scripts/python.exe -m pytest tests/test_vector_wiring.py tests/test_knowledge_rag.py tests/test_health.py -q -p no:cacheprovider
.venv/Scripts/python.exe -m ruff check app/ tests/ alembic/
.venv/Scripts/python.exe -m mypy app/ --ignore-missing-imports
.venv/Scripts/python.exe -m pytest tests/ -m "not slow" -q -p no:cacheprovider
```
提交：`fix(vector): 嵌入真正接线，索引不可用改为显式 503（Phase 2 Task 3 / N15）`

---

## Task 4: 索引重建可验证（N15 的后半 + N14 依赖事实）

**为什么**：`sync_all_vectors`（`app/services/knowledge_service.py:667-707`）在 `vs.add_documents(docs)` 里**没写任何东西时照样 `count += len(docs)`**（`:699`，而 `store.py:186-187` 在不可用时直接 `return`）—— 于是 `/api/v1/knowledge/reindex` 可以理直气壮地报告"已索引 3524 条"而库里一条都没有。语料是确定的 3524 条：`knowledge_base/regulations/regulations.json` 3106 + `cases` 53 + `methods` 178 + `issues` 187，加载在 `app/core/knowledge_init.py:123-133`。

**Files:**
- Modify: `app/services/knowledge_service.py:667-707`、`app/api/knowledge.py:997-1012`（`/reindex` 返回真值与不一致数）、`scripts/reindex_only.py:29-60`
- Create: `tests/test_vector_reindex.py`
- Modify: `docs/KNOWN_GAPS.md`（N14 的 chroma 依赖坑要写清当前本机装法，N15 状态更新）

**Interfaces:**
- Consumes: Task 3 的 `ChromaVectorStore.state()`、`add_documents() -> int`
- Produces: `sync_all_vectors() -> dict[str, int]`，键 `{"requested", "written", "collection_count", "mismatch"}`；`POST /api/v1/knowledge/reindex` 返回同一形状（`api_success(data=...)`）。

- [ ] **Step 1: 写失败测试**

```python
# tests/test_vector_reindex.py
"""reindex 必须报"真的写进去几条"，不是"打算写几条"（N15）。"""
from __future__ import annotations

import app.infrastructure.audit_models  # noqa: F401
from app.core.container import get_container
from app.infrastructure.database import get_session_context
from app.infrastructure.models import KnowledgeItem


async def _seed_items(count: int) -> None:
    async with get_session_context() as session:
        for i in range(count):
            session.add(
                KnowledgeItem(
                    id=f"11111111-1111-1111-1111-11111111111{i}",
                    title=f"法规条目 {i}",
                    content=f"《预算法》第十四条 第 {i} 款",
                    category="regulation",
                )
            )


async def test_reindex_reports_written_not_requested(isolated_settings, monkeypatch) -> None:
    """旧 bug：add_documents 静默 no-op，count 仍然 +=，接口报 3524 条已索引。"""
    await _seed_items(3)
    svc = get_container().knowledge_service()
    vs = get_container().vector_store()
    await vs.initialize()
    monkeypatch.setattr(svc, "vector_store", vs)

    async def _noop(_docs):           # 复刻 store.py:186-187 那条静默 return
        return 0

    monkeypatch.setattr(vs, "add_documents", _noop)

    result = await svc.sync_all_vectors()
    assert result["requested"] == 3, result
    assert result["written"] == 0, result
    assert result["mismatch"] == 3, result


async def test_reindex_counts_match_when_writing(isolated_settings, monkeypatch) -> None:
    """同一条路走通时四个数必须自洽，否则 #4 的验收数字没有意义。"""
    await _seed_items(2)
    svc = get_container().knowledge_service()
    vs = get_container().vector_store()
    await vs.initialize()
    monkeypatch.setattr(svc, "vector_store", vs)
    result = await svc.sync_all_vectors()
    assert result["requested"] == result["written"] == 2, result
    assert result["mismatch"] == 0, result
    assert result["collection_count"] == vs.state()["count"], result
```

`sync_all_vectors` 目前返回 `int`（`knowledge_service.py:667-707`），所以这两条用例在改动前必然 `TypeError`。若 `_seed_items` 用的固定 id 形状与 `String(36)` 冲突，改用 `str(uuid.uuid4())` 并把条数从查询结果里取，别把断言写成常量。

- [ ] **Step 2: 跑测试确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_vector_reindex.py -q -p no:cacheprovider`
Expected: FAIL — `TypeError: 'int' object is not subscriptable`（因为现在还返回 int）

- [ ] **Step 3: 改成真值计数**

`sync_all_vectors` 累加 `add_documents` 的返回值；结束读 `vs.state()["count"]` 作为 `collection_count`（Chroma `collection.count()`），`mismatch = requested - written`。`/reindex` 端点在 `mismatch > 0` 时**返回 503**（`service_error`），而不是 200 + 一个漂亮的数字。`scripts/reindex_only.py` 复用同一个函数，打印四个数字，非零 `mismatch` 时退出码非零。

- [ ] **Step 4: 一致性检查与"重建真的建了"**

新增 `app/services/knowledge_service.py::verify_vector_consistency() -> dict[str, int]`（DB 条数 vs `collection_count` vs 抽样 id 是否存在）。然后**实机重建一次**并贴出数字：先 `alembic upgrade head` + 启动知识初始化（3524 条），再 `POST /api/v1/knowledge/reindex`（或 `scripts/reindex_only.py`），要求 `written == collection_count == 3524`，`mismatch == 0`。若本机没有可用的语义嵌入端点（Ollama 未起），本步必须**如实记录为 BLOCKED 的替代路径**：`embedding_provider=hash` 下完成计数一致性，并把"语义嵌入待环境具备后重建"作为一句留在 KNOWN_GAPS（不许拿哈希嵌入的结果冒充语义检索已验收）。

- [ ] **Step 5: 检索必须有非空结果**

加一条端到端用例（真实 Chroma + 临时目录）：写入 3 条法规文本后，`GET /api/v1/knowledge/search?query=预算法` 必须返回 ≥1 条且带 `score`；同时 `total=0` 时 `data` 里必须带 `"index_state"`，让人一眼看出是"没匹配"还是"索引死了"。今天所有测试里**没有任何一条**断言检索非空（`tests/test_knowledge_rag.py:254-257` 甚至断言 `== []`）。

- [ ] **Step 6: 全量门禁 + 提交**

同 Task 3 Step 6；提交：`fix(vector): reindex 报真实写入数并做 DB↔Chroma 一致性核对（Phase 2 Task 4 / N15、N14）`

---

## Task 5: `bid_review` 内存态清零

**为什么**：Phase 1 只迁走了 3 个 dict。清点（已核对行号）还剩 5 个，全部无上限增长、全部随进程消失：`_compliance_results:121`、`_full_review_records:122`、`_reports:958`、`_batch_results:1066`、`_bid_documents:1067`。其中 `_reports` 是**交付物**（`:1045-1051` 当"审查报告.txt"发给用户）；`_batch_results` 存的是深度嵌套的批量分析结果（`_batch_to_dict:1272-1283`）；`_bid_documents` **只写不读**（`:1108` 唯一写入，零读取点）。另有两处顺带缺陷：`list_reports` 收了 `page/page_size` 却返回未切片的全量（`:969`），`POST /records` 铸一个 `rec-` 句柄返回给用户但**哪儿都不写**（`:908-916`，幽灵记录）。

**Files:**
- Create: `app/infrastructure/bid_models.py`、`app/services/bid_artifact_service.py`、`tests/test_bid_artifact_persistence.py`、`alembic/versions/2026_10_19_bid_review_artifacts.py`
- Modify: `app/api/bid_review.py`（`:650`、`:676-689`、`:789-830`、`:889-952`、`:958-1060`、`:1066-1180`、`:1249-1283`）、`alembic/env.py`（显式 import 新模型）
- Modify: `docs/KNOWN_GAPS.md`（"内存态存储"那一行改为 ✅ 并附实测；`_reports` 的删除语义并 N43 的账）

**Interfaces:**
- Consumes: 既有先例 —— `finding_service.record_findings:346`、`record_raw_finding:389`、`legacy_payload:294`、`delete_findings_by_ref:514`
- Produces:
  - `BidReviewArtifact`（表 `bid_review_artifacts`）
  - `save_artifact(session, *, kind: str, ref_id: str, payload: dict, project_id: str | None = None, project_name: str = "", title: str, status: str = "completed", user_id: str | None = None) -> str`
  - `get_artifact(session, *, kind: str, ref_id: str) -> BidReviewArtifact | None`
  - `list_artifacts(session, *, kind: str, project_id: str | None = None, page: int = 1, page_size: int = 20) -> tuple[list[BidReviewArtifact], int]`
  - `delete_artifact(session, *, kind: str, ref_id: str) -> int`
  - `payload_of(row: BidReviewArtifact) -> dict`（还原历史响应形状）

- [ ] **Step 1: 写失败测试（重启后仍可查）**

```python
# tests/test_bid_artifact_persistence.py
from __future__ import annotations

import uuid

import app.infrastructure.bid_models  # noqa: F401 —— 建表前必须注册进 Base
from app.core.container import get_container, reset_container
from app.services.bid_artifact_service import (
    get_artifact,
    payload_of,
    save_artifact,
)


async def test_report_survives_process_restart(isolated_settings) -> None:
    """`_reports` 过去是模块 dict：重启即丢，而它是发给用户的审查报告。"""
    ref = f"rpt-{uuid.uuid4().hex[:8]}"
    async with get_container().database().transaction() as session:
        await save_artifact(
            session,
            kind="report",
            ref_id=ref,
            title="市政道路工程审查报告",
            payload={"content": "正文", "summary": "摘要", "status": "completed"},
        )
    # "重启"= 丢容器与引擎，再用同一 DATABASE_URL 新建一套
    reset_container()
    async with get_container().database().session() as session:
        row = await get_artifact(session, kind="report", ref_id=ref)
    assert row is not None, "报告在重启后查不到了"
    assert payload_of(row)["content"] == "正文"
```

- [ ] **Step 2: 跑测试确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_bid_artifact_persistence.py -q -p no:cacheprovider`
Expected: FAIL — `ModuleNotFoundError: app.services.bid_artifact_service`

- [ ] **Step 3: 模型**

```python
# app/infrastructure/bid_models.py
"""招投标审查的过程产物（报告 / 全量审查记录 / 合规检查结果 / 批量分析）。

Phase 2 Task 5：这些过去是 `app/api/bid_review.py` 的模块级 dict，进程一重启就没了。
和 `audit_findings` 分表：那表装"结论"并有门禁语义（severity/reviewed），这里装
"用户可取回的产物"，形状由 payload_json 原样承载、原样还原（legacy_payload 的先例）。
必须和 `app.infrastructure.database.Base` 共用基类，并在 alembic/env.py 显式 import。
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database import Base

# 五种 kind，全部来自历史上那五个 dict 的名字，读代码时能一眼对上
KIND_REPORT = "report"
KIND_FULL_REVIEW = "full_review"
KIND_COMPLIANCE_RESULT = "compliance_result"
KIND_BATCH_RESULT = "batch_result"
KIND_DOCUMENT = "document"
ARTIFACT_KINDS: frozenset[str] = frozenset(
    {KIND_REPORT, KIND_FULL_REVIEW, KIND_COMPLIANCE_RESULT, KIND_BATCH_RESULT, KIND_DOCUMENT}
)


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(UTC)


class BidReviewArtifact(Base):
    __tablename__ = "bid_review_artifacts"
    __table_args__ = (
        Index("ix_artifacts_kind_ref", "kind", "ref_id", unique=True),
        Index("ix_artifacts_project_kind", "project_id", "kind"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    # 对外句柄：历史上是 cc-/fr-/rpt-/batch-uuid 之类，继续原样返回，前端契约不动
    ref_id: Mapped[str] = mapped_column(String(64), nullable=False)
    project_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    project_name: Mapped[str] = mapped_column(String(200), default="")
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="completed")
    payload_json: Mapped[str] = mapped_column(Text, default="{}")
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
```
`alembic/env.py` 加 `import app.infrastructure.bid_models  # noqa: F401`。迁移：`DATABASE_URL="sqlite+aiosqlite:///C:/Users/admin/backups/_mig_artifacts.db" .venv/Scripts/python.exe -X utf8 -m alembic revision --autogenerate -m "bid review artifacts"`，然后 `upgrade head → downgrade -1 → upgrade head → alembic check` 全 exit 0；`downgrade()` **只 drop 表**（Phase 1 的教训：索引随表一起消失，逐条 `drop_index` 会 `no such index`）。

- [ ] **Step 4: 服务层**

`payload_of(row)` 返回 `{**json.loads(row.payload_json), "id": row.ref_id, "created_at": row.created_at.isoformat()}`，但**只有当 payload 自己没有 `id` 时才覆盖**（照 Phase 1 `legacy_payload` 的 `setdefault` 裁定，句柄不能被 uuid 换掉，否则客户端按 `rpt-…` 取回时 404）。`save_artifact` 对 `kind` 不在 `ARTIFACT_KINDS` 时 `raise ValueError`；`ref_id` 去空白、非空、≤64；重复 `kind+ref_id` 走 upsert（同一 ref 重写视为更新，日志记一条）。`list_artifacts` 返回 `(rows, total)`，`total` 用 `func.count()` 单独查（Phase 1 终审 T4-8 的教训：`total` 不能是页长）。

- [ ] **Step 5: 端点改写**

按 kind 对应替换：`_compliance_results[check_id]`（`:650`）→ `save_artifact(kind="compliance_result", ref_id=check_id, project_id=…, title=f"合规检查 {project_name}")`；`/compliance/results`（`:676-689`）→ `list_artifacts(...)` + `payload_of`；`_full_review_records`（`:810`，读 `:796/:820/:902/:933`，删 `:830/:952`）→ kind=`full_review`；`_reports`（`:1015`，读 `:968/:1025/:1034`，删 `:1060`）→ kind=`report`；`_batch_results`（`:1118`，读 `:1161/:1175`）→ kind=`batch_result`；`_bid_documents`（`:1108` 唯一写入、零读取）→ kind=`document` **并且新增一个读取端点** `GET /api/v1/bid-review/documents/{doc_id}`（今天完全读不到，用户上传后的元数据只在 batch payload 里重复一份）。顺带两件：`list_reports:969` 的分页真正切片；`POST /records:908-916` 的幽灵记录——要么写入 `full_review` 要么改成 410 明确"此端点不产生记录"，**本任务选择写入并保留句柄**（回归测试钉住"返回的句柄必须能 GET 到"）。5 个 dict 的声明行（`:121`、`:122`、`:958`、`:1066`、`:1067`）连同全部引用一起删除，验收靠 grep：

```bash
grep -n "^[a-z_]*: dict\[str, dict\] = {}" app/api/bid_review.py    # 必须 0 命中
grep -n "_compliance_results\|_full_review_records\|_reports\|_batch_results\|_bid_documents" app/   # 必须 0 命中
```

- [ ] **Step 6: 回归 + 全量门禁 + 提交**

新加的用例必须包含：五种 kind 各一条 create→list→get→delete；报告下载端点（`:1028-1051`）返回的内容与修复前**字节一致**（前端契约 `items,total,page,page_size` 不变）；一个 `slow` 标记的真实重启证明（同一 sqlite 文件，新进程读到旧数据）。门禁同 Task 3；提交：`feat(bid_review): 五类过程产物落库，模块级 dict 清零（Phase 2 Task 5）`

---

## Task 6: 在真实 PostgreSQL 上跑一遍（把 Phase 1 的"推理"变成实测）

**为什么**：Phase 1 全程在 SQLite 上验证，所有 PG 结论都是推理（见 `progress.md` 与各报告里"no PG host"）。三处已知会在 PG 上出事的地方：① 链号 —— `audit_events.seq` 靠 `sqlite_autoincrement=True` 保证"回滚不消费号"（Phase 1 批1 实测过 SQLite 侧），而 PG 的 identity/serial **不回收**，一次回滚就造出空洞，而 `verify_chain` 把空洞判成删除（假告警，且是永久的）；② 并发写 —— `_LOCK` 只是进程内的，多 worker / 多连接下会分叉，`alembic/env.py:76-91` 已有 `pg_advisory_lock` 先例；③ 外键 —— SQLite 从不 `PRAGMA foreign_keys=ON`（`app/infrastructure/database.py:52-82` 的 PRAGMA 清单里没有），所以 schema 里 7 处 `ForeignKey(...)` 今天是装饰品，PG 会直接拒。`docker-compose.prod.yml:50-65` 和 `.github/workflows/main-ci.yml:132,246` 都写了 `postgres:16-alpine`，但 CI 从未真正跑过。

**前置（必须先做，不可跳过）**：本机无 docker、无 `psql`、无 PG 服务（已实测：`docker: command not found`、`where psql` 无结果、无 postgres 服务）。用户已批准"本机安装 PostgreSQL（需管理员）"。执行顺序与**同意门槛**：
1. 先探可达性：`curl -sI https://get.enterprisedb.com/postgresql/` 或读 `pyproject` 镜像源，确认能下载。取不到就**停在这里**，本任务标 BLOCKED 并写清缺什么，后续步骤不得用推理代替。
2. 优先选**不动系统**的路径：EDB 的 `postgresql-16.x-windows-x64-binaries.zip` 解压到 `C:\Users\admin\backups\pg16\`，用 `initdb` + `pg_ctl -o "-p 5433"` 以当前用户身份起一个临时实例（不装服务、不改 PATH、不注册开机启动）。只有 zip 路径不可行时才用 `.exe --mode unattended` 安装器，且**必须先向用户确认提权**。
3. 任何一步都不要静装别的系统依赖。

**Files:**
- Create: `scripts/prove_pg_readiness.py`、`tests/test_chain_concurrency.py`、`alembic/versions/2026_10_19_audit_seq_allocation.py`
- Modify: `app/services/chain_audit.py`（PG 下链号分配与串行化）、`app/infrastructure/audit_models.py`（若加计数器表）、`app/core/config.py`（`workers` 见 Task 2 Step 4，本任务只核对 PG 路径）、`docs/KNOWN_GAPS.md`（N46、N54、N12 状态改为实测结论）、`docs/OPERATIONS.md`（本机如何起一个 PG 供验证）

**Interfaces:**
- Consumes: `ChainAuditLogger.log()`、`verify_chain()`、`scripts/verify_audit_chain.py` 的四个退出码（Phase 1 已交付）
- Produces: `next_event_seq(session) -> int`（事务内分配，回滚即不消费）；`pg_advisory_xact_lock(session, key: int) -> None`；
  （**实现落地后的形状更正（修复轮 1）**：锁的封装交付为 `acquire_chain_write_lock(session)`，key 是模块常量 `CHAIN_ADVISORY_LOCK_KEY` 而不是入参 —— 调用方选不了 key 比能选更安全，见 `app/services/chain_audit.py:249-256`；本行保留原文以留证据链，最终评审不要再按原文找 `pg_advisory_xact_lock(session, key)`。）`scripts/prove_pg_readiness.py` 的输出清单（每项一个 PASS/FAIL + 命令）

- [ ] **Step 1: 建立 PG 实例并记录它**

命令与输出写进报告：`initdb -D …` → `pg_ctl start` → `createdb audit_test` → 用 asyncpg 连上并 `select version()`。DATABASE_URL 形如 `postgresql+asyncpg://audit_test:…@127.0.0.1:5433/audit_test`（`app/core/config.py:418` 只接受 `sqlite+aiosqlite:///` 与 `postgresql+asyncpg://` 两种前缀，别写 `postgresql://`，CI 在 `main-ci.yml:301-302` 已经踩过）。

- [ ] **Step 2: 迁移全流程实测（先跑，再决定改什么）**

```bash
DATABASE_URL="postgresql+asyncpg://…/audit_test" .venv/Scripts/python.exe -X utf8 -m alembic upgrade head
DATABASE_URL="postgresql+asyncpg://…" .venv/Scripts/python.exe -X utf8 -m alembic downgrade base
DATABASE_URL="postgresql+asyncpg://…" .venv/Scripts/python.exe -X utf8 -m alembic upgrade head
DATABASE_URL="postgresql+asyncpg://…" .venv/Scripts/python.exe -X utf8 -m alembic check
```
断言：`information_schema.tables` 里 ≥15 张域表；`ix_knowledge_title_trgm` 这类 **只在 PG 有意义** 的索引真的存在（Phase 1 的 `_MIGRATION_ONLY_INDEXES` 清单在 SQLite 上被静默忽略，这是 `alembic/env.py` 清单存在的理由，也是它最容易骗人的地方）；`alembic check` 必须 exit 0。任何一条不过 → 就地修迁移（PG 分支语法、`USING gin`、`text[]` 等），**并把修前的真实报错原文留在报告里**。

- [ ] **Step 3: 链号分配在 PG 上必须"回滚不消费"**

失败测试先行：

```python
# tests/test_chain_concurrency.py
"""审计链在多连接/并发下的行为。PG 专属用例只在 PG 上跑，SQLite 上跳过并写明理由。"""
from __future__ import annotations

import pytest
from sqlalchemy import select

from app.core.container import get_container
from app.infrastructure.audit_models import AuditEvent
from app.services.chain_audit import ChainAuditLogger, verify_chain

pytestmark = pytest.mark.asyncio
SECRET = "chain-concurrency-secret-value-long-enough"


def _is_pg() -> bool:
    from app.core.config import get_settings

    return get_settings(_env_file=None).database_url.startswith("postgresql")


needs_pg = pytest.mark.skipif(
    not _is_pg(),
    reason="测的是 PG 序列不回收；SQLite 侧的空洞规则已有用例（Phase 1 批1）",
)


@needs_pg
async def test_rolled_back_audit_write_leaves_no_seq_gap_on_pg() -> None:
    """PG 的 identity 不回收号码：回滚一次就留一个空洞，
    而 verify_chain 把空洞读成"尾部被删过"（Phase 1 批2 已预警，本任务实测）。

    改前必然红：写两条 → 第三条真实回滚 → 第四条落库，seq 变成 [1, 2, 4]，
    `verify_chain` 报 ok=False / reason=seq_gap，且这条链**永远**验不回来。
    改后必须 [1, 2, 3] 且 ok=True：号改由 `audit_seq_counter` 在同一事务里
    `UPDATE … RETURNING` 分配，回滚时那次 +1 一起被带回去。
    """
    log = ChainAuditLogger(secret=SECRET)
    async with get_container().database().transaction() as session:
        await log.log(session, action="a1", username="u")
        await log.log(session, action="a2", username="u")

    async with get_container().database().session() as session:
        await log.log(session, action="a3-rolled-back", username="u")
        await session.rollback()

    async with get_container().database().transaction() as session:
        await log.log(session, action="a4", username="u")

    async with get_container().database().session() as session:
        seqs = [
            r.seq
            for r in (await session.scalars(select(AuditEvent).order_by(AuditEvent.seq))).all()
        ]
        report = await verify_chain(session, secret=SECRET)

    assert seqs == [1, 2, 3], f"回滚消费掉了号，链上留下空洞：{seqs}"
    assert report.ok is True, report.to_dict()
```
修法（本计划选定，不给选择题）：新增一张计数器表并在**同一事务里** `UPDATE … RETURNING`：

```python
class AuditSeqCounter(Base):
    """链号分配器。为什么不用序列/自增：序列一旦发出号就不回来，
    回滚的 INSERT 会在链上留下永久空洞，而空洞检测把它读成删除（假告警）。
    行内计数器的 +1 随事务回滚，因此两个引擎上"空洞 == 删除"都成立。"""

    __tablename__ = "audit_seq_counter"
    name: Mapped[str] = mapped_column(String(32), primary_key=True)
    value: Mapped[int] = mapped_column(Integer, default=0)
```
`next_event_seq(session)`：`pg_advisory_xact_lock`（key 复用 `alembic/env.py:78-91` 的做法，另定一个常量）→ `UPDATE audit_seq_counter SET value = value + 1 WHERE name='audit_events' RETURNING value`；SQLite 侧走同一 SQL（`RETURNING` 在 SQLAlchemy 2.0 + 现代 SQLite 可用），`audit_events.seq` 改为**由应用赋值**而非 autoincrement。`prev_hash` 仍按 `seq-1` 取。这条改动同时需要一次迁移（新表 + 去掉 `sqlite_autoincrement`），并在 SQLite 上重跑 Phase 1 的三态验收（`upgrade/downgrade/check`、`verify_chain` 无空洞、擦库重长仍报断链）。

- [ ] **Step 4: 并发写链的真实测试**

`asyncio.gather` 8 个并发 `log()` 到 PG，之后 `verify_chain()` 必须 `ok=True`、`total=8`、无空洞告警；再并发跑一次 `/api/v1/audit-events/verify` 与 `python scripts/verify_audit_chain.py`。若分叉或误报，锁的范围就是错的（`pg_advisory_xact_lock` 必须在读 prev_hash 之前拿到，覆盖到 INSERT 完成）。

- [ ] **Step 5: 外键现实核对（N54 的账）**

在 PG 上实测三件事并把结果写进 KNOWN_GAPS：① 插入 `reports.project_id` 指向不存在的项目 → PG 拒（SQLite 今天照收，这正是 Phase 1 批2 里 `POST /reports/` 能被凭空句柄绕过的根因）；② `audit_findings.project_id` 无 FK 约束（Phase 1 的 N42 复用列）→ 记录它不会被数据库保护；③ 决定并记录 SQLite 侧是否要 `PRAGMA foreign_keys=ON`（**默认不打开**，因为现存 `data/audit.db` 可能已有违反行；要开就单列一个后续任务，先做违规清点）。同时把 Phase 1 遗留的"用 `project_id` 同时当归档键和运行编号"（N42）拆成两列 —— 本任务顺带做，因为 PG 上 FK 一开就会暴露它。

- [ ] **Step 6: 一条命令能复现全部 PG 证据**

`scripts/prove_pg_readiness.py` 串起 Step 2–5（迁移、索引存在性、并发链、FK 三例），逐项打印 `PASS/FAIL` + 退出码非零表示有 FAIL；在报告里贴一次真实输出。KNOWN_GAPS 更新：N46 从"待上 advisory lock"改成实测结论（含并发数字）、N54 补"PG 会拒、SQLite 今天不拒"的实测、N12 的"首次在 PG 上验证"改成 ✅ 附命令。

- [ ] **Step 7: 全量门禁 + 提交**

SQLite 侧全套不得变差：`.venv/Scripts/python.exe -m pytest tests/ -m "not slow" -q -p no:cacheprovider`（基线是本任务开始时的真实数字）、ruff、mypy 全清；`data/audit.db` md5 仍为 `25e0e101406d7990b02df2c1ca9f88bd`。分两次提交：`fix(audit): 链号改为事务内分配，PG 并发不再误报空洞（Phase 2 Task 6）`、`docs(gaps): PG 实测结论落档（Phase 2 Task 6）`。

---

## 完成定义（整个 Phase 2）

1. `pytest tests/ -m "not slow"` 全绿，新增 ≥25 条测试（基线：本计划开始时**实测**的数字，不得假设 1095）。
2. `ruff check app/ tests/ alembic/` = 0，`mypy app/ --ignore-missing-imports` = exit 0。
3. **解析不冻结进程**：`scripts/prove_event_loop_responsiveness.py` 在 20 份并发"慢解析"期间实测 `/healthz` P99 < 200ms（脚本输出为证）。
4. **检索是真的**：`POST /api/v1/knowledge/reindex` 的 `written == collection_count == DB 条数`（语料为 3524 条时就是这个数），`mismatch == 0`；一条法规关键词检索返回非空且带 `score`；嵌入端点不可达时接口是 503 而不是 `[]`。若本机无语义嵌入服务，允许以 `embedding_provider=hash` 完成计数验收，但必须明写"语义嵌入待环境具备后重建"，不得当作已验收。
5. **内存态清零**：`grep -n "^[a-z_]*: dict\[str, dict\] = {}" app/api/bid_review.py` 与 5 个旧变量名的 grep 均 0 命中；真实重启后 report / full-review / compliance / batch / document 全部可查（`tests/test_bid_artifact_persistence.py` + 一条 `slow` 的真实重启用例）。
6. **PostgreSQL 真跑通**：`scripts/prove_pg_readiness.py` 全项 PASS，退出码 0；迁移 `upgrade head → downgrade base → upgrade head → alembic check` 在 PG 上全部 exit 0；8 并发写链后 `verify_chain` `ok=True` 且无空洞误报；FK 三例实测结论入档。
7. `docs/KNOWN_GAPS.md` 中 P2-1、N15、N14、N42、N46、N54、"内存态存储"各行状态更新为**附命令与数字**的结论；本阶段新发现的问题一律新增编号，不许用文字盖过去。
8. 拿不到的东西如实挂着：PG 实例若装不起来（Step 1 网络受阻），完成定义 #6 就是 BLOCKED，不标 ✅。

## 后续阶段（本计划不展开）

**Phase 3 · 可维护性**：`require_admin` 覆盖率按资源归档到 `require_action`；成员管理端点（让 `auditor`/`reviewer` 真的可授予，从而 `(DATA, APPROVE)` 不再退化成 admin-only，见 N51c）；`is_owner_or_admin` 做数据归属隔离与产出者≠批准者；拆 `data_collector.py`(2,028) / `bid_collusion.py`(2,045)；清理不可达模块与 `R<数字>` 注释；把 `setup_logging()` 从模块级摘 handler 改成可重入（N57a 已部分修，剩 `create_app()` 的模块级执行）。
**Phase 4 · 工程与交付**：`.git/hooks` 重建（ASCII 路径或绝对 LF 包装）+ `pre-commit run --all-files` 建立 `ruff format` 基线；私有远端 + CI 首跑（`main-ci.yml` 的两个 PG job 从未真正跑过）；NAS 第三副本；`vitest` 16 红修完并纳入阻断；前端 i18n 剩余组件；报告正文引用 `audit_findings`（N52/N55 的正解）。
