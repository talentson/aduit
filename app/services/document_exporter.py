"""
审计文书导出服务
支持Word、PDF、HTML多格式导出
"""

import os
from typing import Any, Dict, Optional
from pathlib import Path
from datetime import datetime

from app.core.logger import logger


class DocumentExporter:
    """文档导出器"""

    def __init__(self, output_dir: str = "outputs"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
        self._check_dependencies()

    def _check_dependencies(self):
        self.docx_available = False
        self.pdf_available = False

        try:
            from docx import Document

            self.docx_available = True
        except ImportError:
            logger.warning("python-docx未安装，Word导出不可用")

        try:
            import weasyprint

            self.pdf_available = True
        except ImportError:
            logger.warning("weasyprint未安装，PDF导出不可用")

    def export(
        self,
        content: str,
        title: str,
        format: str = "docx",
        filename: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not filename:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            safe_title = "".join(c for c in title if c.isalnum() or c in " _-")[:30]
            filename = f"{safe_title}_{timestamp}"

        exporters = {
            "docx": self._export_docx,
            "pdf": self._export_pdf,
            "html": self._export_html,
            "txt": self._export_txt,
        }

        exporter = exporters.get(format.lower())
        if not exporter:
            return {"success": False, "error": f"不支持的格式: {format}"}

        return exporter(content, title, filename)

    def _export_docx(self, content: str, title: str, filename: str) -> Dict[str, Any]:
        if not self.docx_available:
            return {"success": False, "error": "python-docx未安装"}

        try:
            from docx import Document
            from docx.shared import Pt, Cm
            from docx.enum.text import WD_ALIGN_PARAGRAPH

            doc = Document()

            style = doc.styles["Normal"]
            style.font.size = Pt(12)
            style.font.name = "宋体"

            for line in content.split("\n"):
                if line.startswith("#"):
                    level = line.count("#")
                    text = line.lstrip("# ").strip()
                    heading = doc.add_heading(text, level=min(level, 3))
                elif line.strip():
                    doc.add_paragraph(line)
                else:
                    doc.add_paragraph("")

            output_path = self.output_dir / f"{filename}.docx"
            doc.save(str(output_path))

            return {
                "success": True,
                "format": "docx",
                "path": str(output_path),
                "size": output_path.stat().st_size,
            }
        except Exception as e:
            logger.error(f"Word导出失败: {e}")
            return {"success": False, "error": str(e)}

    def _export_pdf(self, content: str, title: str, filename: str) -> Dict[str, Any]:
        html_content = self._content_to_html(content, title)
        html_path = self.output_dir / f"{filename}.html"

        with open(html_path, "w", encoding="utf-8") as f:
            f.write(html_content)

        if not self.pdf_available:
            return {
                "success": True,
                "format": "html",
                "path": str(html_path),
                "note": "PDF导出不可用，已导出HTML格式",
            }

        try:
            import weasyprint

            pdf_path = self.output_dir / f"{filename}.pdf"
            weasyprint.HTML(string=html_content).write_pdf(str(pdf_path))
            html_path.unlink()

            return {
                "success": True,
                "format": "pdf",
                "path": str(pdf_path),
                "size": pdf_path.stat().st_size,
            }
        except Exception as e:
            logger.error(f"PDF导出失败: {e}")
            return {
                "success": True,
                "format": "html",
                "path": str(html_path),
                "note": f"PDF导出失败，已导出HTML格式: {e}",
            }

    def _export_html(self, content: str, title: str, filename: str) -> Dict[str, Any]:
        html_content = self._content_to_html(content, title)
        output_path = self.output_dir / f"{filename}.html"

        with open(output_path, "w", encoding="utf-8") as f:
            f.write(html_content)

        return {
            "success": True,
            "format": "html",
            "path": str(output_path),
            "size": output_path.stat().st_size,
        }

    def _export_txt(self, content: str, title: str, filename: str) -> Dict[str, Any]:
        output_path = self.output_dir / f"{filename}.txt"

        with open(output_path, "w", encoding="utf-8") as f:
            f.write(content)

        return {
            "success": True,
            "format": "txt",
            "path": str(output_path),
            "size": output_path.stat().st_size,
        }

    def _content_to_html(self, content: str, title: str) -> str:
        html_body = ""
        for line in content.split("\n"):
            if line.startswith("#"):
                level = min(line.count("#"), 6)
                text = line.lstrip("# ").strip()
                html_body += f"<h{level}>{text}</h{level}>\n"
            elif line.strip():
                html_body += f"<p>{line}</p>\n"
            else:
                html_body += "<br>\n"

        return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <title>{title}</title>
    <style>
        body {{ font-family: "SimSun", "宋体", serif; font-size: 14px; line-height: 1.8; margin: 40px; }}
        h1 {{ font-size: 22px; text-align: center; margin-bottom: 30px; }}
        h2 {{ font-size: 18px; margin-top: 20px; }}
        h3 {{ font-size: 16px; margin-top: 15px; }}
        p {{ text-indent: 2em; margin: 8px 0; }}
        table {{ border-collapse: collapse; width: 100%; margin: 10px 0; }}
        th, td {{ border: 1px solid #333; padding: 8px; text-align: left; }}
        th {{ background-color: #f0f0f0; }}
    </style>
</head>
<body>
{html_body}
</body>
</html>"""


document_exporter = DocumentExporter()
