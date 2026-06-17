"""文档分块策略 - Round 34 增强。

策略:
  - 固定大小分块(字符 / token)
  - 按段落分块
  - 按句子分块
  - 滑动窗口分块(带 overlap)
  - 递归分块
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable


@dataclass
class Chunk:
    """文档块。"""

    text: str
    index: int
    start: int
    end: int
    metadata: dict = field(default_factory=dict)

    @property
    def length(self) -> int:
        return len(self.text)

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "index": self.index,
            "start": self.start,
            "end": self.end,
            "metadata": self.metadata,
        }


# ─── 策略实现 ───
def fixed_size_chunks(
    text: str,
    chunk_size: int = 500,
    overlap: int = 50,
    separator: str = "\n",
) -> list[Chunk]:
    """固定大小分块(带 overlap)。

    先按 separator 切分,再按 chunk_size 合并。
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size 必须 > 0")
    overlap = max(0, min(overlap, chunk_size // 2))
    parts = [p for p in text.split(separator) if p.strip()]
    chunks: list[Chunk] = []
    current = ""
    current_start = 0
    pos = 0
    for p in parts:
        if len(current) + len(p) > chunk_size and current:
            chunks.append(Chunk(text=current.strip(), index=len(chunks), start=current_start, end=pos))
            # overlap:保留末尾
            if overlap > 0 and len(current) > overlap:
                current = current[-overlap:] + separator + p
                current_start = pos - overlap
            else:
                current = p
                current_start = pos
        else:
            if not current:
                current_start = pos
            current = (current + separator + p) if current else p
        pos += len(p) + len(separator)
    if current.strip():
        chunks.append(Chunk(text=current.strip(), index=len(chunks), start=current_start, end=pos))
    return chunks


def paragraph_chunks(text: str, min_length: int = 50) -> list[Chunk]:
    """按段落分块 - 适合结构化文档。"""
    paragraphs = re.split(r"\n\s*\n", text)
    chunks: list[Chunk] = []
    pos = 0
    for p in paragraphs:
        p = p.strip()
        if not p:
            continue
        if len(p) < min_length:
            # 短段落合并到下一块
            pos += len(p) + 2
            continue
        chunks.append(Chunk(text=p, index=len(chunks), start=pos, end=pos + len(p)))
        pos += len(p) + 2
    return chunks


def sentence_chunks(
    text: str,
    max_length: int = 300,
    language: str = "zh",
) -> list[Chunk]:
    """按句子分块 - 中文按 。！？ 切分。"""
    if language == "zh":
        sentence_end = r"(?<=[。！？!?])\s*"
    else:
        sentence_end = r"(?<=[.!?])\s+"
    sentences = re.split(sentence_end, text)
    chunks: list[Chunk] = []
    current = ""
    current_start = 0
    pos = 0
    for s in sentences:
        s = s.strip()
        if not s:
            continue
        if len(current) + len(s) > max_length and current:
            chunks.append(Chunk(text=current, index=len(chunks), start=current_start, end=pos))
            current = s
            current_start = pos
        else:
            if not current:
                current_start = pos
            current = current + s
        pos += len(s) + 1
    if current:
        chunks.append(Chunk(text=current, index=len(chunks), start=current_start, end=pos))
    return chunks


def sliding_window_chunks(
    text: str,
    window_size: int = 500,
    step_size: int = 250,
) -> list[Chunk]:
    """滑动窗口分块(无 separator)。"""
    if step_size <= 0:
        raise ValueError("step_size 必须 > 0")
    chunks: list[Chunk] = []
    i = 0
    idx = 0
    while i < len(text):
        end = min(i + window_size, len(text))
        chunk_text = text[i:end]
        chunks.append(Chunk(text=chunk_text, index=idx, start=i, end=end))
        idx += 1
        if end >= len(text):
            break
        i += step_size
    return chunks


def recursive_chunks(
    text: str,
    chunk_size: int = 500,
    overlap: int = 50,
    separators: list[str] | None = None,
) -> list[Chunk]:
    """递归分块 - 优先按大粒度切分,过大再细分。

    默认按:段落 → 句子 → 字符 递归。
    """
    if separators is None:
        separators = ["\n\n", "\n", "。", ".", " "]
    return _recursive_split(text, separators, chunk_size, overlap, depth=0)


def _recursive_split(
    text: str,
    separators: list[str],
    chunk_size: int,
    overlap: int,
    depth: int,
) -> list[Chunk]:
    if not text.strip():
        return []
    if len(text) <= chunk_size or depth >= len(separators) - 1:
        return [Chunk(text=text.strip(), index=0, start=0, end=len(text))]
    sep = separators[depth]
    parts = text.split(sep) if sep else [text]
    chunks: list[Chunk] = []
    current = ""
    current_start = 0
    pos = 0
    for p in parts:
        piece = (sep + p) if current and sep else p
        if len(current) + len(piece) > chunk_size and current:
            # 进一步切分
            if len(current) > chunk_size:
                chunks.extend(_recursive_split(current, separators, chunk_size, overlap, depth + 1))
            else:
                chunks.append(Chunk(text=current.strip(), index=len(chunks), start=current_start, end=pos))
            current = piece
            current_start = pos
        else:
            current += piece
        pos += len(piece)
    if current.strip():
        if len(current) > chunk_size:
            chunks.extend(_recursive_split(current, separators, chunk_size, overlap, depth + 1))
        else:
            chunks.append(Chunk(text=current.strip(), index=len(chunks), start=current_start, end=pos))
    # 重新编号
    for i, c in enumerate(chunks):
        c.index = i
    return chunks


__all__ = [
    "Chunk",
    "fixed_size_chunks",
    "paragraph_chunks",
    "sentence_chunks",
    "sliding_window_chunks",
    "recursive_chunks",
]
