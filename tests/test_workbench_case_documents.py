"""准备文书的受控渲染与下载测试，不依赖真实机关模板或案卷。"""
from __future__ import annotations

from pathlib import Path

import pytest
from docx import Document

from app.workbench_case.documents import (
    MARKER,
    DocumentConflict,
    ensure_docx_marker,
    md_hashes,
    render_documents,
    resolve_registered_download,
)


def _five_markdown_docs(project: Path) -> None:
    directory = project / "02_准备"
    directory.mkdir(parents=True)
    for name in ("审计通知书", "审计实施方案", "提供资料通知书", "资料交接台账", "被审计单位承诺书"):
        (directory / f"{name}.md").write_text(
            f"---\n文书类型: {name}\n---\n# {name}\n\n合成演练正文。\n",
            encoding="utf-8",
        )


def test_partial_failure_and_registered_tamper_detection(tmp_path: Path, monkeypatch):
    project = tmp_path / "case"
    project.mkdir()
    _five_markdown_docs(project)
    from auditengine import render as engine_render

    def selective_render(md_path, *args, **kwargs):
        if Path(md_path).stem == "被审计单位承诺书":
            raise engine_render.RenderInputError("合成失败：缺栏目")
        target = Path(md_path).with_suffix(".docx")
        Document().save(str(target))
        return target

    monkeypatch.setattr(engine_render, "render", selective_render)
    result = render_documents(project, md_hashes(project))
    assert result["status"] == "partial"
    assert len(result["documents"]) == 5
    failed = next(item for item in result["documents"] if item["status"] == "failed")
    assert failed["document"] == "commitment"
    assert "合成失败" in failed["error"]

    good = next(item for item in result["documents"] if item["status"] == "rendered")
    target, _ = resolve_registered_download(project, good["docx_path"])
    target.write_bytes(target.read_bytes() + b"\x00")  # 任何产物改动都必须重新核对。
    with pytest.raises(Exception) as exc:
        resolve_registered_download(project, good["docx_path"])
    assert getattr(exc.value, "detail", {}).get("data", {}).get("code") == "document_changed"


def test_hash_conflict_stops_before_render(tmp_path: Path):
    project = tmp_path / "case"
    project.mkdir()
    _five_markdown_docs(project)
    hashes = md_hashes(project)
    (project / "02_准备" / "审计通知书.md").write_text("changed", encoding="utf-8")
    with pytest.raises(DocumentConflict) as exc:
        render_documents(project, hashes)
    assert exc.value.data["code"] == "file_changed"
    assert not list((project / "02_准备").glob("*.docx"))


def test_marker_idempotent_and_path_allowlist(tmp_path: Path):
    project = tmp_path / "case"
    project.mkdir()
    target = project / "sample.docx"
    Document().save(str(target))
    ensure_docx_marker(target)
    ensure_docx_marker(target)
    document = Document(str(target))
    assert [p.text for p in document.paragraphs].count(MARKER) == 1
    with pytest.raises(Exception):
        resolve_registered_download(project, "../secret.docx")
    with pytest.raises(Exception):
        resolve_registered_download(project, "unregistered.docx")
