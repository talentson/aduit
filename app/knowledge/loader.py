"""知识库加载器 - 从 JSON / Markdown 文件批量入库 - Round 38 增强。

支持格式:
  - JSON 数组 / JSONL
  - Markdown 文件(按 frontmatter + 段落切分)
  - 嵌套目录递归扫描
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.knowledge.chunker import Chunk, fixed_size_chunks


@dataclass
class LoadedItem:
    """加载后的知识条目。"""

    title: str
    content: str
    category: str = "general"
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "content": self.content,
            "category": self.category,
            "metadata": self.metadata,
        }


# ─── JSON 加载 ───
def load_json(path: str | Path) -> list[LoadedItem]:
    """从 JSON 文件加载(支持数组与 JSONL)。"""
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    items: list[LoadedItem] = []
    # 尝试 JSON 数组
    try:
        data = json.loads(text)
        if isinstance(data, list):
            for obj in data:
                items.append(_parse_kb_obj(obj, source=str(p)))
            return items
    except json.JSONDecodeError:
        pass
    # JSONL fallback
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            items.append(_parse_kb_obj(obj, source=str(p)))
        except json.JSONDecodeError:
            continue
    return items


def _parse_kb_obj(obj: Any, source: str = "") -> LoadedItem:
    """将任意 dict 转为 LoadedItem(容错字段名)。"""
    if not isinstance(obj, dict):
        return LoadedItem(title=str(obj)[:100], content=str(obj))
    title = (
        obj.get("title")
        or obj.get("name")
        or obj.get("question")
        or obj.get("法规名称")
        or "(无标题)"
    )
    content = (
        obj.get("content")
        or obj.get("text")
        or obj.get("answer")
        or obj.get("条文")
        or obj.get("内容")
        or ""
    )
    category = (
        obj.get("category")
        or obj.get("type")
        or obj.get("类别")
        or obj.get("分类")
        or "general"
    )
    metadata = {
        k: v
        for k, v in obj.items()
        if k not in {"title", "name", "content", "text", "category", "type", "answer"}
    }
    if source:
        metadata["source"] = source
    return LoadedItem(
        title=str(title),
        content=str(content),
        category=str(category),
        metadata=metadata,
    )


# ─── Markdown 加载 ───
_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)


def load_markdown(path: str | Path) -> list[LoadedItem]:
    """从单个 Markdown 文件加载 - 支持 YAML frontmatter。"""
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    items: list[LoadedItem] = []

    # frontmatter
    metadata: dict = {}
    m = _FRONTMATTER_RE.match(text)
    if m:
        fm_text = m.group(1)
        text = text[m.end():]
        for line in fm_text.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                metadata[k.strip()] = v.strip().strip('"').strip("'")
    metadata.setdefault("source", str(p))

    # 按 H1 / H2 切分章节
    sections = re.split(r"^#{1,2}\s+(.+)$", text, flags=re.MULTILINE)
    if len(sections) < 2:
        # 无标题 - 整文件作为一条
        items.append(LoadedItem(
            title=p.stem,
            content=text.strip(),
            category=metadata.get("category", "general"),
            metadata=metadata,
        ))
    else:
        # sections[0] 是头部空,后续为 [title, content, title, content, ...]
        for i in range(1, len(sections), 2):
            if i + 1 >= len(sections):
                break
            title = sections[i].strip()
            content = sections[i + 1].strip()
            if not content:
                continue
            items.append(LoadedItem(
                title=title,
                content=content,
                category=metadata.get("category", "general"),
                metadata={**metadata, "section": title},
            ))
    return items


def load_markdown_dir(path: str | Path, recursive: bool = True) -> list[LoadedItem]:
    """递归加载目录下所有 Markdown。"""
    p = Path(path)
    if not p.exists():
        return []
    pattern = "**/*.md" if recursive else "*.md"
    items: list[LoadedItem] = []
    for md in p.glob(pattern):
        try:
            items.extend(load_markdown(md))
        except Exception:
            continue
    return items


# ─── 加载 → 块 ───
def loaded_to_chunks(
    items: Iterable[LoadedItem],
    chunk_size: int = 500,
    overlap: int = 50,
) -> list[Chunk]:
    """将加载的条目切分为 Chunk,带上元数据。"""
    chunks: list[Chunk] = []
    for item in items:
        text = f"{item.title}\n\n{item.content}"
        sub = fixed_size_chunks(text, chunk_size=chunk_size, overlap=overlap)
        for c in sub:
            c.metadata.update(item.metadata)
            c.metadata["title"] = item.title
            c.metadata["category"] = item.category
            chunks.append(c)
    return chunks


# ─── 统一入口 ───
def load_kb(source: str | Path, format: str | None = None) -> list[LoadedItem]:
    """统一加载入口 - 根据扩展名自动选择。"""
    p = Path(source)
    if not p.exists():
        return []
    if format == "json" or p.suffix == ".json":
        return load_json(p)
    if format == "md" or p.suffix in (".md", ".markdown"):
        return load_markdown(p)
    if p.is_dir():
        # 目录:扫描 JSON 与 MD
        items: list[LoadedItem] = []
        items.extend(load_json(p) if (p / "knowledge.json").exists() else [])
        items.extend(load_markdown_dir(p))
        return items
    # 默认尝试 JSON
    try:
        return load_json(p)
    except Exception:
        return []


__all__ = [
    "LoadedItem",
    "load_json",
    "load_markdown",
    "load_markdown_dir",
    "loaded_to_chunks",
    "load_kb",
]
