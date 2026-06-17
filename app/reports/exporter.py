"""报告导出与文件管理 - Round 49/50 增强。

支持:
  - 多格式导出(MD/HTML/JSON/Text)
  - DOCX 导出(可选依赖 python-docx,缺失时优雅降级)
  - 文件路径生成
  - 元数据 sidecar
  - 批量导出
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.reports.renderers import render
from app.reports.types import Report


SUPPORTED_FORMATS = ("md", "markdown", "html", "json", "txt", "text", "docx")


def _safe_filename(name: str) -> str:
    """生成安全的文件名(去除非法字符)。"""
    import re
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)
    safe = safe.strip(" .")
    if not safe:
        safe = "report"
    return safe[:200]


@dataclass
class ExportResult:
    """导出结果。"""

    path: Path
    format: str
    size_bytes: int
    sidecar_path: Path | None = None
    duration_ms: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "format": self.format,
            "size_bytes": self.size_bytes,
            "sidecar_path": str(self.sidecar_path) if self.sidecar_path else None,
            "duration_ms": round(self.duration_ms, 2),
        }


def _export_docx(report: Report, path: Path) -> None:
    """导出为 DOCX(使用 python-docx,缺失时降级为 HTML 包装提示)。"""
    try:
        from docx import Document
        from docx.shared import Pt, RGBColor
    except ImportError:
        # 优雅降级 - 写入 HTML 占位
        path.write_text(
            "<!-- DOCX export requires python-docx package. -->\n"
            + render(report, format="html"),
            encoding="utf-8",
        )
        return

    doc = Document()
    # 标题
    h = doc.add_heading(report.title, level=0)

    # 元信息
    p = doc.add_paragraph()
    p.add_run(f"项目名称: {report.project_name}\n").bold = True
    p.add_run(f"被审计单位: {report.audited_unit}\n")
    p.add_run(f"审计期间: {report.audit_period}\n")
    p.add_run(f"生成时间: {report.generated_at}\n")
    p.add_run(f"风险等级: {report.risk_level.value}  涉及金额: {report.total_amount:,.2f} 元\n")

    if report.summary:
        doc.add_heading("摘要", level=1)
        doc.add_paragraph(report.summary)

    # 章节
    for section in report.sections:
        if section.level == 0:
            continue
        doc.add_heading(section.title, level=min(section.level, 4))
        if section.content:
            for para in section.content.split("\n"):
                if para.strip():
                    doc.add_paragraph(para)
        if section.findings:
            tbl = doc.add_table(rows=1, cols=4)
            tbl.style = "Light Grid Accent 1"
            hdr = tbl.rows[0].cells
            hdr[0].text = "严重度"
            hdr[1].text = "问题"
            hdr[2].text = "金额(元)"
            hdr[3].text = "状态"
            for f in section.findings:
                row = tbl.add_row().cells
                row[0].text = f.severity.value
                row[1].text = f.issue
                row[2].text = f"{f.amount:,.2f}"
                row[3].text = f.status
        for sub in section.subsections:
            doc.add_heading(sub.title, level=min(sub.level + 1, 4))
            for f in sub.findings:
                doc.add_paragraph(f"[{f.severity.value}] {f.issue} ({f.amount:,.2f} 元)")

    if report.recommendations:
        doc.add_heading("处理建议", level=1)
        for r in report.recommendations:
            doc.add_paragraph(r, style="List Bullet")

    doc.save(str(path))


def export_report(
    report: Report,
    output_dir: str | Path,
    format: str = "markdown",
    write_sidecar: bool = True,
    filename: str | None = None,
) -> ExportResult:
    """导出报告到文件。

    Args:
        report: Report 对象
        output_dir: 输出目录
        format: 格式 (md/markdown/html/json/txt)
        write_sidecar: 是否同时生成 .meta.json 元数据文件
        filename: 自定义文件名(不含后缀),默认使用 report.title
    """
    if format not in SUPPORTED_FORMATS:
        raise ValueError(f"不支持的格式: {format}; 可用: {SUPPORTED_FORMATS}")

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 文件名 - 先 sanitize,再拼路径(避免把 / 解释为目录)
    name = _safe_filename(filename) if filename else _safe_filename(report.title) or "report"
    if format == "markdown" or format == "md":
        ext = "md"
    elif format == "text":
        ext = "txt"
    else:
        ext = format
    path = out_dir / f"{name}.{ext}"

    # 渲染并写入
    start = time.time()
    if format == "docx":
        _export_docx(report, path)
    else:
        content = render(report, format=format)
        path.write_text(content, encoding="utf-8")
    duration = (time.time() - start) * 1000

    # sidecar 元数据
    sidecar_path: Path | None = None
    if write_sidecar:
        sidecar_path = out_dir / f"{name}.meta.json"
        sidecar_path.write_text(
            json.dumps(report.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    size = path.stat().st_size
    return ExportResult(
        path=path,
        format=format,
        size_bytes=size,
        sidecar_path=sidecar_path,
        duration_ms=duration,
    )


def export_multi_format(
    report: Report,
    output_dir: str | Path,
    formats: list[str] | None = None,
    write_sidecar: bool = True,
) -> list[ExportResult]:
    """批量导出为多种格式。"""
    formats = formats or ["markdown", "html", "json"]
    results: list[ExportResult] = []
    for fmt in formats:
        try:
            r = export_report(report, output_dir, format=fmt, write_sidecar=write_sidecar)
            results.append(r)
        except Exception as e:
            # 单个失败不影响其他
            err = ExportResult(
                path=Path(""),
                format=fmt,
                size_bytes=0,
            )
            err.error = str(e)  # type: ignore
            results.append(err)
    return results


__all__ = [
    "ExportResult",
    "export_report",
    "export_multi_format",
    "SUPPORTED_FORMATS",
    "EXPORT_FORMAT_EXT",
]


# 格式到扩展名的映射(单一来源)
EXPORT_FORMAT_EXT: dict[str, str] = {
    "markdown": "md",
    "md": "md",
    "html": "html",
    "json": "json",
    "txt": "txt",
    "text": "txt",
    "docx": "docx",
}
