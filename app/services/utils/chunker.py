"""
统一文本分块工具

从多个服务文件中提取的公共文本分块逻辑。
所有分块算法使用相同的实现，避免重复定义。
"""

import re
from typing import List


def chunk_text(
    text: str,
    chunk_size: int = 500,
    overlap: int = 50,
    respect_newlines: bool = True,
) -> List[str]:
    """将长文本按固定大小分块，支持重叠和换行符对齐。

    Args:
        text: 待分块的原始文本
        chunk_size: 每块最大字符数
        overlap: 相邻块之间的重叠字符数
        respect_newlines: 是否在换行符处截断（避免切断句子）

    Returns:
        分块后的文本列表
    """
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= chunk_size:
        return [text] if text else []

    chunks: List[str] = []
    start = 0

    while start < len(text):
        end = start + chunk_size

        if respect_newlines and end < len(text):
            newline_pos = text.rfind("\n", start, end)
            if newline_pos > start:
                end = newline_pos

        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)

        start = end - overlap

    return chunks
