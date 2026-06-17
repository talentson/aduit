"""上下文合成 - Round 39 增强。

将检索到的多个 chunk 合并、压缩、格式化,
生成适合喂给 LLM 的上下文。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.knowledge.retriever import RetrievalResult


@dataclass
class SynthContext:
    """合成后的上下文。"""

    text: str
    sources: list[dict] = field(default_factory=list)
    total_chunks: int = 0
    truncated: bool = False
    original_length: int = 0
    final_length: int = 0

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "sources": self.sources,
            "total_chunks": self.total_chunks,
            "truncated": self.truncated,
            "original_length": self.original_length,
            "final_length": self.final_length,
        }


def _dedup_text(texts: list[str]) -> list[str]:
    """去重 - 简单按子串与完全相等。"""
    seen: list[str] = []
    for t in texts:
        t = t.strip()
        if not t:
            continue
        # 完全相等
        if any(t == s for s in seen):
            continue
        # 是已存在文本的子串
        if any(t in s for s in seen):
            continue
        # 已存在文本是它的子串 - 替换
        merged_with: int | None = None
        for i, s in enumerate(seen):
            if s in t and len(s) < len(t):
                merged_with = i
                break
        if merged_with is not None:
            seen[merged_with] = t
        else:
            seen.append(t)
    return seen


def synthesize(
    results: list[RetrievalResult],
    max_length: int = 4000,
    per_chunk_max: int = 1000,
    include_scores: bool = False,
    template: str | None = None,
) -> SynthContext:
    """将检索结果合并为单一上下文。"""
    if not results:
        return SynthContext(
            text="(无检索结果)",
            total_chunks=0,
        )

    # 单 chunk 截断
    truncated_chunks: list[RetrievalResult] = []
    for r in results:
        if len(r.chunk.text) > per_chunk_max:
            r.chunk.text = r.chunk.text[:per_chunk_max] + "..."
            r.metadata["truncated"] = True
        truncated_chunks.append(r)

    # 收集文本
    texts = [r.chunk.text for r in truncated_chunks]
    unique_texts = _dedup_text(texts)
    original_length = sum(len(t) for t in unique_texts)

    # 构建 sources
    sources: list[dict] = []
    for i, r in enumerate(truncated_chunks):
        sources.append({
            "id": i + 1,
            "score": round(r.score, 4),
            "index": r.chunk.index,
            "metadata": {**r.chunk.metadata, **r.metadata},
        })

    # 渲染
    if template is None:
        template = "[{i}] {text}"

    parts: list[str] = []
    current_length = 0
    truncated = False
    for i, t in enumerate(unique_texts, 1):
        chunk_text = template.format(i=i, text=t)
        if include_scores:
            r = truncated_chunks[i - 1] if i - 1 < len(truncated_chunks) else None
            if r:
                chunk_text = f"[{i}|score={r.score:.2f}] {t}"
        if current_length + len(chunk_text) > max_length:
            truncated = True
            remaining = max_length - current_length
            if remaining > 100:
                parts.append(chunk_text[:remaining] + "...")
            break
        parts.append(chunk_text)
        current_length += len(chunk_text) + 2  # for separator

    final_text = "\n\n".join(parts)
    return SynthContext(
        text=final_text,
        sources=sources,
        total_chunks=len(results),
        truncated=truncated,
        original_length=original_length,
        final_length=len(final_text),
    )


def build_prompt(
    question: str,
    context: SynthContext,
    system: str | None = None,
    citation_style: str = "bracket",  # bracket / inline
) -> list[dict[str, str]]:
    """根据问题 + 上下文构造 LLM 提示词。"""
    if system is None:
        system = (
            "你是审计领域的专家助手。请根据提供的参考资料回答用户的问题。"
            "回答时:\n"
            "1. 仅使用参考资料中的信息,如资料不足请明确说明\n"
            "2. 引用具体法规或来源时使用 [n] 编号标注\n"
            "3. 保持专业、严谨的语言风格"
        )

    user_parts = [
        f"参考资料:\n{context.text}",
        f"\n问题: {question}",
        "\n请给出回答(引用以 [n] 形式标注):",
    ]
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": "\n".join(user_parts)},
    ]


__all__ = ["SynthContext", "synthesize", "build_prompt"]
