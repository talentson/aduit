"""知识文件上传解析器。

支持格式:
  - .txt: 纯文本
  - .md: Markdown(移除标记)
  - .json: 结构化知识(与knowledge_base格式兼容)
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

from app.knowledge.chunker import auto_fix_low_quality, semantic_aware_chunks

logger = logging.getLogger(__name__)


class KnowledgeParser:
    """知识文件解析器。"""

    SUPPORTED_EXTENSIONS = {
        # 文本类
        ".txt", ".md", ".json", ".csv", ".xml",
        # Office 文档
        ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt",
        # 网页/富文本
        ".html", ".htm", ".rtf",
        # LibreOffice/OpenDocument
        ".ods", ".odt", ".odp",
        # 电子书
        ".epub",
        # PDF
        ".pdf",
    }

    def parse_text(self, filename: str, content: str, category: str = "general") -> list[dict]:
        """解析文本内容为知识条目列表。

        Returns:
            list of {title, content, category}
        """
        ext = Path(filename).suffix.lower()
        if ext == ".json":
            return self._parse_json(content, category)
        elif ext == ".md":
            return self._parse_markdown(filename, content, category)
        elif ext == ".txt":
            return self._parse_plain(filename, content, category)
        else:
            return self._parse_plain(filename, content, category)

    def parse_file(self, file_path: str, category: str = "general") -> list[dict]:
        """从文件路径解析。"""
        path = Path(file_path)
        if not path.exists():
            logger.warning("文件不存在: %s", file_path)
            return []
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            try:
                content = path.read_text(encoding="gbk")
            except Exception:
                content = path.read_text(encoding="utf-8", errors="ignore")
        return self.parse_text(path.name, content, category)

    def _parse_json(self, content: str, default_category: str) -> list[dict]:
        """解析JSON结构化知识。

        兼容两种格式:
        1. knowledge_base格式: {"KEY": {"name_field": "...", ...}}
        2. 数组格式: [{"title": "...", "content": "...", "category": "..."}]
        """
        items: list[dict] = []
        try:
            data = json.loads(content)
        except json.JSONDecodeError as e:
            logger.warning("JSON解析失败: %s", e)
            return items

        if isinstance(data, list):
            for entry in data:
                item = self._parse_json_list_entry(entry, default_category)
                if item:
                    items.append(item)
        elif isinstance(data, dict):
            for key, entry in data.items():
                item = self._parse_json_dict_entry(key, entry, default_category)
                if item:
                    items.append(item)

        return items

    def _parse_json_list_entry(self, entry: Any, default_category: str) -> dict | None:
        if not isinstance(entry, dict):
            return None
        title = entry.get("title") or entry.get("name") or ""
        text = entry.get("content") or entry.get("text") or entry.get("description") or ""
        cat = entry.get("category", default_category)
        if not title or not text:
            return None
        return {"title": title, "content": f"{title}\n{text}" if title not in text else text, "category": cat}

    def _parse_json_dict_entry(self, key: str, entry: Any, default_category: str) -> dict | None:
        if not isinstance(entry, dict):
            return None
        title = (
            entry.get("regulation_name")
            or entry.get("method_name")
            or entry.get("issue_name")
            or entry.get("case_name")
            or entry.get("title")
            or entry.get("name")
            or key
        )
        if not title:
            return None
        cat = self._determine_category(key, entry, default_category)
        content_text = self._build_entry_content(entry)
        return {"title": title, "content": f"{title}\n{content_text}", "category": cat}

    def _determine_category(self, key: str, entry: dict, default_category: str) -> str:
        key_lower = key.lower()
        if "regulation" in key_lower or "regulation_name" in entry:
            return "法规"
        if "method" in key_lower or "method_name" in entry:
            return "审计方法"
        if "issue" in key_lower or "issue_name" in entry:
            return "问题"
        if "case" in key_lower or "case_name" in entry:
            return "案例"
        return default_category

    def _build_entry_content(self, entry: dict) -> str:
        text_parts = []
        skip_keys = {"regulation_name", "method_name", "issue_name", "case_name", "title", "name"}
        for k, v in entry.items():
            if k in skip_keys:
                continue
            if isinstance(v, str):
                text_parts.append(f"{k}: {v}")
            elif isinstance(v, list):
                parts_list = self._flatten_list_value(v)
                if parts_list:
                    text_parts.append(f"{k}: {'; '.join(parts_list)}")
        return "\n".join(text_parts)

    def _flatten_list_value(self, v: list) -> list[str]:
        parts_list = []
        for item in v:
            if isinstance(item, str):
                parts_list.append(item)
            elif isinstance(item, dict):
                parts_list.append(json.dumps(item, ensure_ascii=False))
        return parts_list

    def _parse_markdown(self, filename: str, content: str, category: str) -> list[dict]:
        """解析Markdown,按语义感知分块策略切分。

        注意: 不再提前移除Markdown标题标记,保留标题结构供分块策略识别章节。
        仅在分块后对每个chunk内容清理格式标记。
        """
        # 先用语义感知分块,再清理每个chunk内的格式标记
        items = self._split_by_sections(filename, content, category)
        for item in items:
            item["content"] = self._clean_markdown(item["content"])
        return items

    def _parse_plain(self, filename: str, content: str, category: str) -> list[dict]:
        """解析纯文本,按段落/空行切分。"""
        text = content.strip()
        if not text:
            return []
        return self._split_by_sections(filename, text, category)

    def _clean_markdown(self, text: str) -> str:
        """移除Markdown标记,保留纯文本。"""
        text = re.sub(r"^#+\s*", "", text, flags=re.MULTILINE)
        text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
        text = re.sub(r"\*(.+?)\*", r"\1", text)
        text = re.sub(r"`([^`]+)`", r"\1", text)
        text = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", text)
        text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
        text = re.sub(r"^>\s*", "", text, flags=re.MULTILINE)
        text = re.sub(r"^[-*+]\s+", "• ", text, flags=re.MULTILINE)
        text = re.sub(r"^\d+\.\s+", "", text, flags=re.MULTILINE)
        return text

    def _split_by_sections(self, filename: str, text: str, category: str) -> list[dict]:
        """按语义感知策略切分长文本。"""
        base_title = Path(filename).stem

        # 使用语义感知分块策略
        chunks = semantic_aware_chunks(
            text,
            chunk_size=800,
            overlap=100,
            source_document=filename,
        )

        # 自动修复低质量分块
        chunks = auto_fix_low_quality(chunks, min_quality=0.3)

        items: list[dict] = []
        for chunk in chunks:
            if not chunk.text.strip():
                continue

            # 提取章节路径作为标题的一部分
            section_path = chunk.metadata.get("section_path", "")
            if section_path and section_path != "正文":
                title = f"{base_title} - {section_path}"
            else:
                title = base_title

            # 若有多个chunk,用序号区分
            if len(chunks) > 1:
                first_line = chunk.text.split("\n")[0][:50]
                title = f"{title} - 第{chunk.index + 1}部分: {first_line}"

            items.append({
                "title": title,
                "content": chunk.text,
                "category": category,
                # 新增元数据字段
                "source_document": filename,
                "section_path": section_path,
                "chunk_quality": chunk.metadata.get("quality_score", 0.0),
            })

        return [it for it in items if it.get("title") and it.get("content")]
