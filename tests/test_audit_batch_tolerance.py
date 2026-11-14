"""目录扫描型批量端点的逐文件容错必须被钉住（Phase 2 Task 2 C3.1）。

钉的是 `app/api/audit.py` 里两处"聚合式"端点——它们把整批文件的文本拼成一个提示词，
响应里没有逐条目结构，所以一份坏文件既不能否决整批（必须还是 200），
也不能被静默吃掉（必须在日志里留下点名该文件的 warning）：

  - `app/api/audit.py:916-932`  `POST /api/v1/projects/evidence/ai-generate` 的目录扫描
  - `app/api/audit.py:1315-1325` `POST /api/v1/projects/plan/generate`（mode=documents）的目录扫描

两处都是 `except AppError → logger.warning + 跳过` + `except Exception → logger.debug`
的双层容错。红色侧的两个形状，本用例组各自钉住一头：
  1. 删掉 `except AppError` 那半 → 坏文件的 503 会穿过外层 `except AppError: raise`
     把**整个请求**变成 503（本用例的 `status_code == 200` 当场红）；
  2. 让它改走 `except Exception` 那半（或解析改抛非 AppError 异常）→ 请求仍 200，
     但失败退化成 debug 级"提取文档文本失败"，那份资料**静默**从取证单/实施方案的
     依据里消失。对一个证据链产品，"少了一份资料却没人知道"比报错更糟
     （本用例的 warning 断言 + "不得由 debug 兜底记账"反向断言当场红）。

日志断言为什么不用 `caplog`（KNOWN_GAPS.md N57(a)）：`create_app()` 在 `app/main.py`
模块底部执行，`setup_logging()` 曾在 root 上摘掉全部 handler，测试体内才 import 的
用例此后 `caplog` 一条都收不到（`app/core/logging.py:236` 的 docstring 记着这个坑，
F5.1 只修掉了"摘别人的 handler"这半）。沿用 `tests/test_audit_chain.py:1387` 的
`_MessageRecorder`：handler 直接挂在 `audit.api` 这棵子 logger 上
（`app/api/audit.py:44` 用的就是它），不受 root 级别、别人装的 handler、`-o log_cli`
与装配顺序影响；并且这里把级别开到 DEBUG，负向断言收得到 debug，不是"收不到所以绿"。
"""
from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from app.core.errors import unavailable

_BAD_NAME = "证据材料.docx"
_GOOD_NAME = "好资料.txt"
_GOOD_TEXT = "审计发现：多支付工程款 1.2 万元"
_BOOM = "模拟解析崩溃"


class _MessageRecorder(logging.Handler):
    """把 (级别, 消息) 收进内存；理由见模块 docstring。"""

    def __init__(self) -> None:
        super().__init__()
        self.records: list[tuple[int, str]] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append((record.levelno, record.getMessage()))

    @property
    def messages(self) -> list[str]:
        return [msg for _level, msg in self.records]

    @property
    def warnings(self) -> list[str]:
        return [msg for level, msg in self.records if level == logging.WARNING]

    @property
    def debugs(self) -> list[str]:
        return [msg for level, msg in self.records if level <= logging.DEBUG]


@pytest.fixture
def audit_api_recorder() -> Iterator[_MessageRecorder]:
    """只挂在 `audit.api` 这棵子 logger 上（`app/api/audit.py:44`）。"""
    target = logging.getLogger("audit.api")
    handler = _MessageRecorder()
    previous_level = target.level
    target.addHandler(handler)
    target.setLevel(logging.DEBUG)
    try:
        yield handler
    finally:
        target.removeHandler(handler)
        target.setLevel(previous_level)


def _make_one_file_fail(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """让 `_BAD_NAME` 的文本提取必抛 `unavailable(...)`（503 形状），其余走真实实现。

    返回调用计数器：没有它就证不出扫描真的碰过这两份文件（空测防护）。
    """
    from app.services.document_service import DocumentService

    orig = DocumentService.extract_text
    calls: list[str] = []

    async def fake_extract(self, source):  # type: ignore[no-untyped-def]
        calls.append(str(source))
        if _BAD_NAME in str(source):
            raise unavailable("document_parse", _BOOM)
        return await orig(self, source)

    monkeypatch.setattr(DocumentService, "extract_text", fake_extract)
    return calls


def _stub_llm_capture(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """把送进 LLM 的那串提示词原样收起来，返回 canned JSON。

    为什么必须这么断言：这两个端点的产出是"整批文本拼成一个提示词"，响应体里没有
    逐文件条目，光看 200 分不清"跳过了 1 份"和"两份都没扫到"。抓到提示词才能同时钉住
    好文件的正文进了依据、坏文件的名字没被当成依据引用。
    """
    from app.services.ai_service import AIService

    prompts: list[str] = []

    async def spy_chat(self: Any, messages: list[dict], temperature: float = 0.1) -> str:
        prompts.append(str(messages[-1].get("content", "")))
        return json.dumps({"basic_situation": "被测单位：某某单位", "issues": []},
                          ensure_ascii=False)

    monkeypatch.setattr(AIService, "chat", spy_chat)
    return prompts


def _seed_upload_dir(isolated_settings: Any) -> Path:
    upload_dir = Path(isolated_settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    (upload_dir / _GOOD_NAME).write_text(_GOOD_TEXT, encoding="utf-8")
    (upload_dir / _BAD_NAME).write_bytes(b"not-a-real-docx")
    return upload_dir


def _create_project(client, auth_headers: dict[str, str]) -> str:
    """走真实 API 建项目：这两个端点都要 `project_id`，且鉴权以库为准（P1-2）。"""
    r = client.post(
        "/api/v1/projects/",
        headers=auth_headers,
        json={"name": "批量容错用例项目", "description": "一份坏文件不得否决整批扫描",
              "auto_scaffold": False},
    )
    assert r.status_code in (200, 201), f"建项目失败，用例前提不成立: {r.status_code} {r.text[:300]}"
    project_id = str(r.json()["data"]["id"])
    assert project_id, "项目响应里没有 id"
    return project_id


def _assert_scanned_both(calls: list[str]) -> None:
    """非空测：扫描必须真的把好坏两份文件都交给了解析器。"""
    assert any(_BAD_NAME in c for c in calls), (
        f"坏文件从未被扫描，本用例什么都没测到: {calls}"
    )
    assert any(_GOOD_NAME in c for c in calls), (
        f"好文件从未被扫描，本用例什么都没测到: {calls}"
    )


def _assert_bookkeeping_is_a_warning(
    recorder: _MessageRecorder, prompt: str
) -> None:
    """三件事一起钉：警告点名、带上原因、不得由 debug 兜底记账。"""
    warned = [m for m in recorder.warnings if _BAD_NAME in m]
    assert warned, (
        "跳过坏文件必须点名留下 warning：这两个端点是聚合文本、响应里没有逐条目结构，"
        f"日志是唯一的可见性出口。实收: {recorder.messages}"
    )
    assert _BOOM in warned[0], f"warning 必须带上失败原因，不许只说'失败了': {warned[0]}"
    generic = [m for m in recorder.debugs if "提取文档文本失败" in m and _BAD_NAME in m]
    assert not generic, (
        "坏文件只能由 batch-tolerance（warning）那一处记账；落进 debug 兜底就等于"
        f"静默丢弃一份证据来源: {generic}"
    )
    assert _GOOD_TEXT in prompt, (
        f"好文件的正文必须进了送模型的依据（整批不是被'全部跳过'糊过去的）: {prompt[:400]}"
    )
    assert _BOOM not in prompt, "失败原因不该被当成资料文本塞进提示词"


def test_ai_generate_evidence_survives_one_unparsable_file(
    client, auth_headers: dict[str, str], isolated_settings: Any,
    audit_api_recorder: _MessageRecorder, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`app/api/audit.py:916-932`：一份 503 形状的坏文件 → 整批仍 200，且留下 warning。"""
    calls = _make_one_file_fail(monkeypatch)
    prompts = _stub_llm_capture(monkeypatch)
    _seed_upload_dir(isolated_settings)
    project_id = _create_project(client, auth_headers)

    audit_api_recorder.records.clear()  # 建项目期间的日志不参与断言
    r = client.post(
        "/api/v1/projects/evidence/ai-generate",
        headers=auth_headers,
        json={"project_id": project_id},
    )
    assert r.status_code == 200, (
        f"一份坏文件否决了整批目录扫描: {r.status_code} {r.text[:300]}"
    )
    assert len(prompts) == 1, f"端点没有走到送模型那一步，扫描循环根本没被测到: {len(prompts)}"
    _assert_scanned_both(calls)
    _assert_bookkeeping_is_a_warning(audit_api_recorder, prompts[0])
    assert _GOOD_NAME in prompts[0], "提示词里必须保留好文件的引用名"


def test_plan_generate_documents_mode_survives_one_unparsable_file(
    client, auth_headers: dict[str, str], isolated_settings: Any,
    audit_api_recorder: _MessageRecorder, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`app/api/audit.py:1315-1325`：同一形状的第二处（实施方案资料扫描）。"""
    calls = _make_one_file_fail(monkeypatch)
    prompts = _stub_llm_capture(monkeypatch)
    _seed_upload_dir(isolated_settings)
    project_id = _create_project(client, auth_headers)

    audit_api_recorder.records.clear()
    r = client.post(
        "/api/v1/projects/plan/generate",
        headers=auth_headers,
        json={"project_id": project_id, "mode": "documents", "template_key": "fiscal"},
    )
    assert r.status_code == 200, (
        f"一份坏文件否决了整批资料扫描: {r.status_code} {r.text[:300]}"
    )
    assert len(prompts) == 1, f"没走到送模型那一步，扫描循环没被测到: {len(prompts)}"
    _assert_scanned_both(calls)
    _assert_bookkeeping_is_a_warning(audit_api_recorder, prompts[0])

    body = r.json()["data"]
    assert body.get("mode") == "documents", f"响应形状不对，可能没走到被钉的分支: {body}"


# ─── 修复轮 1 F-1：上传型批次不得被 `run_blocking` 的 503 形状否决 ───
#
# 上面两条钉的是 `app/api/audit.py` 的目录扫描（它们本来就是"就地记账 + warning"）。
# 上传型批次是 Task 2 新引入的同一形状：`zipfile` 解压与落盘挪进 `run_blocking` 之后，
# 线程里的**任何**异常（`zipfile.BadZipFile`、`OSError`）都被
# `app/core/offload.py:112-118` 统一翻成 `ServiceUnavailableError`
# （`app/core/exceptions.py:146`，`AppError` 子类），而调用点下面紧跟着
# `except AppError: raise`（`app/api/document.py:1046`、`:1069`、
# `app/api/knowledge.py:989`）—— 于是**一份坏文件否决整批请求**，
# 同批其余文件连落盘的机会都没有。这正是 Phase 1 修复轮 1 F3 已经清过两次的回归类。
#
# 修的方向只有"逐文件容错 + 把原因记进响应"这一条：
# 单文件请求的 503 契约由 `tests/test_parse_offload.py::test_single_file_extract_still_returns_503`
# 钉住，本轮一行不动（裁定：不许靠削弱 `run_blocking` 来"修"批次）。


_BAD_ZIP_NAME = "坏包.zip"
_BAD_ZIP_BYTES = "PK\x03\x04 这不是一个真正的压缩包".encode()


def _batch_items_by_name(data: dict) -> dict[str, list[dict]]:
    """按 filename 归堆：坏压缩包那条会同时留下"解压失败"与"原始文件已保存"两种记账。"""
    grouped: dict[str, list[dict]] = {}
    for item in data["items"]:
        grouped.setdefault(str(item.get("filename")), []).append(item)
    return grouped


def test_upload_batch_survives_corrupt_zip_and_keeps_the_rest(
    client, auth_headers: dict[str, str], isolated_settings: Any
) -> None:
    """`[corrupt.zip, 好文件]` → 200：坏包自己带原因，好文件必须真的落盘并被报告。"""
    r = client.post(
        "/api/v1/documents/upload-batch",
        headers=auth_headers,
        files=[
            ("files", (_BAD_ZIP_NAME, _BAD_ZIP_BYTES, "application/zip")),
            ("files", (_GOOD_NAME, _GOOD_TEXT.encode("utf-8"), "text/plain")),
        ],
        data={"project_id": "11111111-1111-4111-8111-111111111111", "auto_extract_zip": "true"},
    )
    assert r.status_code != 503, (
        "坏压缩包里线程抛出的 BadZipFile 被 run_blocking 翻成 503 后，"
        f"被 except AppError: raise 升级成了整批失败: {r.text[:300]}"
    )
    assert r.status_code == 200, f"一份坏压缩包否决了整批上传: {r.status_code} {r.text[:300]}"

    data = r.json()["data"]
    grouped = _batch_items_by_name(data)
    assert _BAD_ZIP_NAME in grouped and _GOOD_NAME in grouped, f"条目丢了: {sorted(grouped)}"

    # 1) 失败必须显式记账，且原因点名"这个包不是压缩包"（不许静默、不许只留日志）
    failures = [i for i in grouped[_BAD_ZIP_NAME] if i.get("status") == "failed"]
    assert failures, f"坏压缩包没有留下 failed 记账: {grouped[_BAD_ZIP_NAME]}"
    reason = str(failures[0]["error"])
    assert "zip" in reason.lower(), (
        "失败原因必须点名压缩包本身的问题（File is not a zip file），"
        f"不能只说'上传失败': {reason}"
    )

    # 2) 坏包那次的原始字节仍然保住（改动前的形状就是"保存原始文件"）
    raw_path = failures[0].get("file_path")
    assert raw_path, f"解压失败也要保住用户上传的原始文件，不许凭空丢一份: {failures[0]}"
    saved_raw = Path(raw_path)
    assert saved_raw.is_file(), f"原始文件没落盘: {raw_path}"
    assert saved_raw.read_bytes() == _BAD_ZIP_BYTES

    # 3) 同批的好文件必须"真的保存了并且被报告了"
    good = grouped[_GOOD_NAME][0]
    assert good.get("status") == "success", f"好文件没救出来: {good}"
    assert good.get("id"), f"好条目必须带上文件 id: {good}"
    good_path = Path(str(good["file_path"]))
    assert good_path.is_file(), f"响应说有，磁盘上没有: {good_path}"
    assert good_path.read_text(encoding="utf-8") == _GOOD_TEXT

    assert data["total"] == 2, data["total"]
    assert data["failed"] == 1, f"解压失败要计一次: {data}"
    assert data["success"] == 1, f"落盘成功的只有好文件那一份: {data}"


def test_upload_batch_records_per_file_write_failure(
    client, auth_headers: dict[str, str], isolated_settings: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`upload_batch.write` 的落盘失败同样是逐文件的事，不是整批的 503。"""
    import app.api.document as document_api

    real_write = document_api._write_upload_bytes_sync
    bad_name = "坏文件.txt"
    good_name = "正常文件.txt"

    def flaky_write(target_path: Path, content: bytes) -> int:
        if bad_name in Path(target_path).name:
            raise OSError(28, "模拟磁盘已满 ENOSPC")
        return real_write(target_path, content)

    monkeypatch.setattr(document_api, "_write_upload_bytes_sync", flaky_write)

    r = client.post(
        "/api/v1/documents/upload-batch",
        headers=auth_headers,
        files=[
            ("files", (bad_name, "要写进磁盘的内容".encode(), "text/plain")),
            ("files", (good_name, _GOOD_TEXT.encode("utf-8"), "text/plain")),
        ],
        data={"project_id": "22222222-2222-4222-8222-222222222222"},
    )
    assert r.status_code == 200, (
        f"一次落盘失败否决了整批上传: {r.status_code} {r.text[:300]}"
    )
    data = r.json()["data"]
    grouped = _batch_items_by_name(data)
    failed = [i for i in grouped[bad_name] if i.get("status") == "failed"]
    assert failed, f"落盘失败没有记账: {grouped[bad_name]}"
    assert "模拟磁盘已满" in str(failed[0]["error"]), f"原因必须原样可见: {failed[0]}"
    assert "file_path" not in failed[0], (
        f"没写成的文件不许在响应里声称有路径: {failed[0]}"
    )
    good = grouped[good_name][0]
    assert good.get("status") == "success", f"第二份文件被一起丢了: {good}"
    assert Path(str(good["file_path"])).is_file()
    assert data["failed"] == 1 and data["success"] == 1, data


def test_knowledge_upload_survives_write_failure(
    client, auth_headers: dict[str, str], isolated_settings: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """知识库批量导入的落盘（`app/api/knowledge.py` 的 run_blocking write_bytes）同形。

    等价于上面那条坏压缩包用例（裁定要求"One equivalent test for the knowledge
    upload batch path"）：一份文件写盘失败只能让它自己走既有的 skip/reason 记账，
    同批另一份必须照常入库。
    """
    import pathlib

    from app.services.knowledge_parser import KnowledgeParser

    real_write_bytes = pathlib.Path.write_bytes

    def flaky_write_bytes(self: pathlib.Path, data: bytes) -> int:
        if self.suffix == ".docx":
            raise OSError(28, "模拟磁盘已满 ENOSPC")
        return real_write_bytes(self, data)

    monkeypatch.setattr(pathlib.Path, "write_bytes", flaky_write_bytes)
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
    assert r.status_code == 200, (
        f"知识库批量导入被一次落盘失败否决了: {r.status_code} {r.text[:300]}"
    )
    data = r.json()["data"]
    results = {i["filename"]: i for i in data["items"]}
    assert results["规定.txt"]["status"] == "created", f"好文件必须照常入库: {results}"
    bad = results["法规.docx"]
    assert bad["status"] == "skipped", (
        "写盘失败（503 形状的 AppError）必须走 knowledge 既有的 skip/reason 记账，"
        f"不许退化成整批 503，也不许变成静默: {bad}"
    )
    assert "模拟磁盘已满" in str(bad["reason"]), f"原因必须原样可见: {bad}"
    assert any("法规.docx" in e for e in data["errors"]), (
        f"errors 里要有这条点名记账: {data['errors']}"
    )
