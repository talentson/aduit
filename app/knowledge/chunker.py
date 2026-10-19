"""语义感知文档分块器 - 增强版。

改进要点：
1. 按标题层级/段落/句子进行多层级分块
2. 保留文档结构信息
3. 表格内容独立成块，保持格式
4. 分块质量自动评估与修复
5. 支持重叠分块，避免上下文断裂
6. 实体信息预提取，为知识图谱做准备
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from app.core.config import get_settings
from app.core.logging import get_logger

if TYPE_CHECKING:
    from app.knowledge.loader import LoadedItem

logger = get_logger("audit.chunker")

settings = get_settings()


@dataclass
class Chunk:
    """文档分块"""
    text: str
    index: int
    metadata: dict = field(default_factory=dict)
    quality_score: float = 1.0
    entities: list[dict] = field(default_factory=list)
    start: int = 0
    end: int = 0

    @property
    def length(self) -> int:
        return len(self.text)


# 标题层级正则
HEADING_PATTERNS = [
    (re.compile(r'^第[一二三四五六七八九十百]+[章节篇部]'), 1),
    (re.compile(r'^[一二三四五六七八九十]+[、.]'), 2),
    (re.compile(r'^[（(][一二三四五六七八九十]+[）)]'), 3),
    (re.compile(r'^\d+[、.．]'), 3),
    (re.compile(r'^[（(]\d+[）)]'), 4),
    (re.compile(r'^[A-Z][.．]'), 4),
    (re.compile(r'^#{1,6}\s+'), 1),
]

# 句子结束标点
SENTENCE_ENDERS = set('。！？；.!?;\n')

# 表格识别模式
TABLE_PATTERN = re.compile(r'[\t|＋┌┬┐├┼┤└┴┘─┄┈└┌\s]{2,}|^\s*[-]+\s*[-+|]+\s*$', re.MULTILINE)


def _detect_heading_level(line: str) -> int:
    """检测行是否为标题，返回层级(0=非标题, 1-4=标题层级)"""
    line = line.strip()
    if not line:
        return 0
    for pattern, level in HEADING_PATTERNS:
        if pattern.match(line):
            if len(line) < 100:
                return level
    return 0


def _is_table_line(line: str) -> bool:
    """判断是否为表格行"""
    if not line.strip():
        return False
    tab_count = line.count('\t')
    pipe_count = line.count('|')
    plus_count = line.count('+')
    line.count('-')
    if tab_count >= 1 or pipe_count >= 2 or plus_count >= 2:
        return True
    if re.match(r'^[\s─┄┈└┌┬┐├┼┤└┴┘]+$', line):
        return True
    return False


def _split_sentences(text: str) -> list[str]:
    """将文本分割为句子列表"""
    sentences = []
    current = []
    in_quotes = False
    quote_chars = {'"', "'"}

    for char in text:
        current.append(char)
        if char in quote_chars:
            in_quotes = not in_quotes
        if char in SENTENCE_ENDERS and not in_quotes:
            sent = ''.join(current).strip()
            if sent:
                sentences.append(sent)
            current = []

    if current:
        sent = ''.join(current).strip()
        if sent:
            sentences.append(sent)

    return sentences


def evaluate_chunk_quality(chunk: Chunk) -> float:
    """评估分块质量 (0-1 分)"""
    score = 1.0
    text = chunk.text.strip()

    if not text:
        return 0.0

    length = len(text)

    if length < 15:
        score -= 0.5
    elif length < 30:
        score -= 0.25
    elif 80 <= length <= 1800:
        score += 0.1
    elif length > 3000:
        score -= 0.2

    if text and text[-1] in set('。！？；.!?;'):
        score += 0.1
    elif text and text[-1] not in set('，、,:：'):
        pass
    else:
        score -= 0.1

    lines = text.split('\n')
    heading_lines = sum(1 for line in lines if _detect_heading_level(line) > 0)
    if heading_lines > 3 and length < 1000:
        score -= 0.15

    cjk_ratio = sum(1 for c in text if '\u4e00' <= c <= '\u9fff') / max(1, length)
    if cjk_ratio < 0.1 and not any(c.isalpha() for c in text):
        score -= 0.3

    garbage_chars = text.count('\ufffd') + text.count('□') + text.count('■')
    if garbage_chars > 0:
        score -= 0.1 * min(3, garbage_chars)

    return max(0.0, min(1.0, score))


def _extract_entities_from_text(text: str) -> list[dict]:
    """从文本中预提取简单实体信息"""
    entities = []

    amount_patterns = [
        (re.compile(r'(\d+(?:\.\d+)?)\s*[万亿]?\s*元'), 'amount'),
        (re.compile(r'(\d+(?:\.\d+)?)\s*万元'), 'amount_wan'),
        (re.compile(r'(\d+(?:\.\d+)?)\s*亿元'), 'amount_yi'),
    ]
    for pattern, etype in amount_patterns:
        for match in pattern.finditer(text):
            try:
                val = float(match.group(1))
                if etype == 'amount_wan':
                    val_yuan = val * 10000
                elif etype == 'amount_yi':
                    val_yuan = val * 100000000
                else:
                    val_yuan = val
                entities.append({
                    'type': 'amount',
                    'value': val_yuan,
                    'raw': match.group(0),
                    'position': match.start(),
                })
            except ValueError:
                pass

    date_pattern = re.compile(r'(\d{4})\s*年\s*(\d{1,2})\s*月')
    for match in date_pattern.finditer(text):
        entities.append({
            'type': 'date',
            'value': f"{match.group(1)}-{match.group(2).zfill(2)}",
            'raw': match.group(0),
            'position': match.start(),
        })

    org_keywords = ['公司', '单位', '局', '委员会', '办公室', '部', '厅', '处', '中心', '院', '校', '所', '集团', '银行', '政府', '财政']
    for keyword in org_keywords:
        for match in re.finditer(rf'[\u4e00-\u9fff]{{2,15}}{keyword}', text):
            org_name = match.group(0)
            if not any(e.get('raw') == org_name for e in entities if e.get('type') == 'organization'):
                entities.append({
                    'type': 'organization',
                    'value': org_name,
                    'raw': org_name,
                    'position': match.start(),
                })

    doc_type_patterns = [
        (re.compile(r'审[^计]*计报[告告]'), 'audit_report'),
        (re.compile(r'决[算算][报]?告'), 'final_account_report'),
        (re.compile(r'预[算算][报]?告'), 'budget_report'),
        (re.compile(r'凭[证证]'), 'voucher'),
        (re.compile(r'合[同同]'), 'contract'),
        (re.compile(r'发[票票]'), 'invoice'),
    ]
    for pattern, dtype in doc_type_patterns:
        for match in pattern.finditer(text):
            entities.append({
                'type': 'document_type',
                'value': dtype,
                'raw': match.group(0),
                'position': match.start(),
            })

    return entities


def _make_chunk(chunks: list[Chunk], text: str, metadata: dict, entities: list[dict], start: int = 0, end: int = 0) -> None:
    chunk_text = text.strip()
    if chunk_text:
        chunks.append(Chunk(
            text=chunk_text,
            index=len(chunks),
            metadata={**metadata},
            entities=entities[:],
            start=start,
            end=end if end > 0 else start + len(chunk_text),
        ))


def _split_into_segments(text: str) -> list[tuple[str, int]]:
    lines = text.split('\n')
    segments: list[tuple[str, int]] = []
    current_segment_lines: list[str] = []
    current_segment_start = 0
    current_pos = 0
    table_buffer: list[str] = []
    table_start = 0
    in_table = False

    for line_idx, line in enumerate(lines):
        line_len = len(line) + (1 if line_idx < len(lines) - 1 else 0)
        is_table = _is_table_line(line)
        if is_table and not in_table:
            if current_segment_lines:
                seg_text = '\n'.join(current_segment_lines).strip()
                if seg_text:
                    stripped_start = text.find(seg_text, current_segment_start)
                    segments.append((seg_text, stripped_start if stripped_start >= 0 else current_segment_start))
                current_segment_lines = []
            in_table = True
            table_buffer.append(line)
            table_start = current_pos
        elif is_table and in_table:
            table_buffer.append(line)
        elif not is_table and in_table:
            if table_buffer:
                table_text = '\n'.join(table_buffer).strip()
                if table_text and len(table_text) > 10:
                    stripped_start = text.find(table_text, table_start)
                    segments.append((table_text, stripped_start if stripped_start >= 0 else table_start))
                table_buffer = []
            in_table = False
            if line.strip():
                current_segment_lines.append(line)
                current_segment_start = current_pos
        else:
            heading_level = _detect_heading_level(line)
            if heading_level > 0 and current_segment_lines:
                seg_text = '\n'.join(current_segment_lines).strip()
                if seg_text:
                    stripped_start = text.find(seg_text, current_segment_start)
                    segments.append((seg_text, stripped_start if stripped_start >= 0 else current_segment_start))
                current_segment_lines = [line]
                current_segment_start = current_pos
            elif not line.strip() and current_segment_lines:
                current_segment_lines.append(line)
                seg_text = '\n'.join(current_segment_lines).strip()
                if seg_text:
                    stripped_start = text.find(seg_text, current_segment_start)
                    segments.append((seg_text, stripped_start if stripped_start >= 0 else current_segment_start))
                current_segment_lines = []
            else:
                if not current_segment_lines:
                    current_segment_start = current_pos
                current_segment_lines.append(line)
        current_pos += line_len

    if in_table and table_buffer:
        table_text = '\n'.join(table_buffer).strip()
        if table_text and len(table_text) > 10:
            stripped_start = text.find(table_text, table_start)
            segments.append((table_text, stripped_start if stripped_start >= 0 else table_start))
    if current_segment_lines:
        seg_text = '\n'.join(current_segment_lines).strip()
        if seg_text:
            stripped_start = text.find(seg_text, current_segment_start)
            segments.append((seg_text, stripped_start if stripped_start >= 0 else current_segment_start))
    return segments


def _create_sentence_overlap(sent_buffer: list[str], overlap_chars: int) -> tuple[list[str], int]:
    if overlap_chars > 0 and sent_buffer:
        overlap_text = ''.join(sent_buffer[-2:])[-overlap_chars:]
        return ([overlap_text] if overlap_text else [], len(overlap_text))
    return ([], 0)


def _create_line_overlap(lines: list[str], overlap_chars: int) -> tuple[list[str], int, list[dict]]:
    if overlap_chars <= 0:
        return ([], 0, [])
    overlap_lines: list[str] = []
    overlap_len = 0
    for prev_line in reversed(lines):
        if overlap_len + len(prev_line) > overlap_chars:
            break
        overlap_lines.insert(0, prev_line)
        overlap_len += len(prev_line) + 1
    overlap_entities = _extract_entities_from_text('\n'.join(overlap_lines))
    return (overlap_lines, overlap_len, overlap_entities)


def _process_long_segment(
    seg_text: str,
    target: int,
    overlap_chars: int,
    metadata: dict,
    chunks: list[Chunk],
    seg_start: int = 0,
) -> None:
    sentences = _split_sentences(seg_text)
    sent_buffer: list[str] = []
    sent_len = 0
    current_start = seg_start
    overlap_len = 0
    for sent in sentences:
        if sent_len + len(sent) > target and sent_buffer:
            chunk_text = ''.join(sent_buffer).strip()
            chunk_start = seg_text.find(chunk_text, current_start - seg_start)
            if chunk_start < 0:
                chunk_start = current_start - seg_start
            actual_start = seg_start + chunk_start
            _make_chunk(
                chunks, chunk_text, metadata,
                _extract_entities_from_text(chunk_text),
                start=actual_start,
                end=actual_start + len(chunk_text),
            )
            overlap_sents, overlap_len = _create_sentence_overlap(sent_buffer, overlap_chars)
            sent_buffer = overlap_sents
            sent_len = overlap_len
            if overlap_len > 0:
                overlap_pos = seg_text.rfind(''.join(overlap_sents), max(0, chunk_start + len(chunk_text) - overlap_len - 10))
                if overlap_pos >= 0:
                    current_start = seg_start + overlap_pos
                else:
                    current_start = actual_start + len(chunk_text) - overlap_len
            else:
                current_start = actual_start + len(chunk_text)
        sent_buffer.append(sent)
        sent_len += len(sent)
    if sent_buffer:
        chunk_text = ''.join(sent_buffer).strip()
        chunk_start = seg_text.find(chunk_text, max(0, current_start - seg_start - overlap_len))
        if chunk_start < 0:
            chunk_start = max(0, len(seg_text) - len(chunk_text))
        actual_start = seg_start + chunk_start
        _make_chunk(
            chunks, chunk_text, metadata,
            _extract_entities_from_text(chunk_text),
            start=actual_start,
            end=actual_start + len(chunk_text),
        )


def _log_chunk_stats(chunks: list[Chunk]) -> None:
    if not logger.isEnabledFor(10):
        return
    quality_scores = [c.quality_score for c in chunks]
    if not quality_scores:
        return
    avg_q = sum(quality_scores) / len(quality_scores)
    low_q = sum(1 for q in quality_scores if q < 0.5)
    logger.debug(
        "分块完成: 总块数=%d, 平均质量=%.2f, 低质量块=%d, 平均长度=%d",
        len(chunks), avg_q, low_q,
        int(sum(len(c.text) for c in chunks) / max(1, len(chunks))),
    )


def chunk_semantic(
    items: Iterable[LoadedItem],
    target_chars: int | None = None,
    overlap_chars: int = 200,
) -> list[Chunk]:
    """语义感知分块 - 增强版。

    分块策略（按优先级）：
    1. 标题边界：在标题处切分，保证每个块有明确主题
    2. 表格独立：检测到表格区域时，将表格作为独立块
    3. 段落边界：在段落之间切分
    4. 句子边界：长段落按句子组合
    5. 重叠分块：块之间保留部分重叠避免上下文断裂
    """
    target = target_chars or settings.chunk_size or 800
    chunks: list[Chunk] = []

    for item in items:
        # LoadedItem 的正文在 `.content`（`app/knowledge/loader.py:21`），这个函数
        # 此前取 `.text` —— 于是真实文本知识导入（KnowledgeParser.parse_text →
        # semantic_aware_chunks → 这里）逐文件 AttributeError，上传接口只会给出
        # "解析失败"，向量侧一条也进不去。Chunk 才有 `.text`，LoadedItem 没有。
        text = getattr(item, "content", None)
        if text is None:
            text = getattr(item, "text", "")
        if not text or not text.strip():
            continue

        segments = _split_into_segments(text)
        current_chunk_lines: list[str] = []
        current_chunk_start = 0
        current_len = 0
        current_entities: list[dict] = []
        current_metadata = {**item.metadata}

        for seg_text, seg_start in segments:
            seg_len = len(seg_text)

            if seg_len > target * 2:
                if current_chunk_lines:
                    chunk_text = '\n'.join(current_chunk_lines)
                    chunk_start = text.find(chunk_text, current_chunk_start)
                    actual_start = chunk_start if chunk_start >= 0 else current_chunk_start
                    _make_chunk(
                        chunks, chunk_text, current_metadata, current_entities,
                        start=actual_start, end=actual_start + len(chunk_text),
                    )
                    current_chunk_lines = []
                    current_len = 0
                    current_entities = []
                _process_long_segment(seg_text, target, overlap_chars, current_metadata, chunks, seg_start=seg_start)
                continue

            if current_len + seg_len > target and current_chunk_lines:
                chunk_text = '\n'.join(current_chunk_lines)
                chunk_start = text.find(chunk_text, current_chunk_start)
                actual_start = chunk_start if chunk_start >= 0 else current_chunk_start
                _make_chunk(
                    chunks, chunk_text, current_metadata, current_entities,
                    start=actual_start, end=actual_start + len(chunk_text),
                )
                overlap_lines, overlap_len, overlap_entities = _create_line_overlap(
                    current_chunk_lines, overlap_chars
                )
                current_chunk_lines = overlap_lines
                current_len = overlap_len
                current_entities = overlap_entities
                if overlap_len > 0:
                    overlap_text = '\n'.join(overlap_lines)
                    overlap_pos = text.rfind(overlap_text, max(0, actual_start + len(chunk_text) - overlap_len - 20))
                    current_chunk_start = overlap_pos if overlap_pos >= 0 else actual_start + len(chunk_text) - overlap_len
                else:
                    current_chunk_start = actual_start + len(chunk_text)

            if not current_chunk_lines:
                current_chunk_start = seg_start
            current_chunk_lines.append(seg_text)
            current_len += seg_len + (1 if current_chunk_lines else 0)
            current_entities.extend(_extract_entities_from_text(seg_text))

        if current_chunk_lines:
            chunk_text = '\n'.join(current_chunk_lines)
            chunk_start = text.find(chunk_text, current_chunk_start)
            actual_start = chunk_start if chunk_start >= 0 else current_chunk_start
            _make_chunk(
                chunks, chunk_text, current_metadata, current_entities,
                start=actual_start, end=actual_start + len(chunk_text),
            )

    for c in chunks:
        c.quality_score = evaluate_chunk_quality(c)

    _log_chunk_stats(chunks)

    return chunks


def merge_short_chunks(chunks: list[Chunk], min_chars: int = 100) -> list[Chunk]:
    """合并过短的分块，提高索引效率和检索质量"""
    if not chunks:
        return chunks

    merged: list[Chunk] = []
    buffer_chunk: Chunk | None = None

    for chunk in chunks:
        if buffer_chunk is None:
            buffer_chunk = Chunk(
                text=chunk.text,
                index=chunk.index,
                metadata={**chunk.metadata},
                quality_score=chunk.quality_score,
                entities=chunk.entities[:],
                start=chunk.start,
                end=chunk.end,
            )
            continue

        if len(buffer_chunk.text) < min_chars:
            buffer_chunk.text = buffer_chunk.text + '\n' + chunk.text
            buffer_chunk.end = max(buffer_chunk.end, chunk.end)
            buffer_chunk.entities.extend(chunk.entities)
            buffer_chunk.quality_score = evaluate_chunk_quality(buffer_chunk)
        else:
            merged.append(buffer_chunk)
            buffer_chunk = Chunk(
                text=chunk.text,
                index=chunk.index,
                metadata={**chunk.metadata},
                quality_score=chunk.quality_score,
                entities=chunk.entities[:],
                start=chunk.start,
                end=chunk.end,
            )

    if buffer_chunk is not None:
        merged.append(buffer_chunk)

    for i, c in enumerate(merged):
        c.index = i

    logger.debug("短块合并完成: %d -> %d", len(chunks), len(merged))
    return merged


def fixed_size_chunks(
    text: str,
    chunk_size: int = 500,
    overlap: int = 50,
    separator: str = "\n",
) -> list[Chunk]:
    chunks: list[Chunk] = []
    if not text:
        return chunks
    parts = text.split(separator) if separator else [text]
    current_text = ""
    current_start = 0
    idx = 0
    pos = 0
    for part in parts:
        if not part:
            pos += len(separator) if separator else 0
            continue
        part_start = pos
        candidate = (current_text + separator + part) if current_text else part
        candidate_start = current_start if current_text else part_start
        if len(candidate) <= chunk_size:
            current_text = candidate
            current_start = candidate_start
        else:
            if current_text:
                chunks.append(Chunk(
                    text=current_text, index=idx,
                    start=current_start, end=current_start + len(current_text),
                ))
                idx += 1
            if len(part) > chunk_size:
                for i in range(0, len(part), chunk_size - overlap):
                    chunk_text = part[i:i + chunk_size]
                    if chunk_text:
                        chunks.append(Chunk(
                            text=chunk_text, index=idx,
                            start=part_start + i, end=part_start + i + len(chunk_text),
                        ))
                        idx += 1
                current_text = ""
            else:
                current_text = part
                current_start = part_start
        pos += len(part) + (len(separator) if separator else 0)
    if current_text:
        chunks.append(Chunk(
            text=current_text, index=idx,
            start=current_start, end=current_start + len(current_text),
        ))
    return chunks


def paragraph_chunks(text: str, min_length: int = 50) -> list[Chunk]:
    chunks: list[Chunk] = []
    if not text:
        return chunks
    paragraphs = re.split(r'(\n\s*\n)', text)
    current = ""
    current_start = 0
    idx = 0
    pos = 0
    for part in paragraphs:
        if not part.strip():
            pos += len(part)
            continue
        para = part.strip()
        para_start = text.find(para, pos)
        if para_start < 0:
            para_start = pos
        if len(para) >= min_length:
            if current:
                chunk_text = current.strip()
                chunks.append(Chunk(
                    text=chunk_text, index=idx,
                    start=current_start, end=current_start + len(chunk_text),
                ))
                idx += 1
                current = ""
            chunks.append(Chunk(
                text=para, index=idx,
                start=para_start, end=para_start + len(para),
            ))
            idx += 1
        else:
            if not current:
                current_start = para_start
            current = (current + "\n\n" + para) if current else para
        pos = para_start + len(para)
    if current.strip():
        chunk_text = current.strip()
        chunks.append(Chunk(
            text=chunk_text, index=idx,
            start=current_start, end=current_start + len(chunk_text),
        ))
    return chunks


def sentence_chunks(text: str, max_length: int = 200) -> list[Chunk]:
    chunks: list[Chunk] = []
    if not text:
        return chunks
    sentences = _split_sentences(text)
    current = ""
    current_start = 0
    idx = 0
    search_pos = 0
    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        sent_start = text.find(sent, search_pos)
        if sent_start < 0:
            sent_start = search_pos
        candidate = (current + sent) if current else sent
        candidate_start = current_start if current else sent_start
        if len(candidate) <= max_length:
            current = candidate
            current_start = candidate_start
        else:
            if current:
                chunks.append(Chunk(
                    text=current, index=idx,
                    start=current_start, end=current_start + len(current),
                ))
                idx += 1
            if len(sent) > max_length:
                for i in range(0, len(sent), max_length):
                    chunk_text = sent[i:i + max_length]
                    chunks.append(Chunk(
                        text=chunk_text, index=idx,
                        start=sent_start + i, end=sent_start + i + len(chunk_text),
                    ))
                    idx += 1
                current = ""
            else:
                current = sent
                current_start = sent_start
        search_pos = sent_start + len(sent)
    if current:
        chunks.append(Chunk(
            text=current, index=idx,
            start=current_start, end=current_start + len(current),
        ))
    return chunks


def sliding_window_chunks(
    text: str,
    window_size: int = 200,
    step_size: int = 100,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    if not text or window_size <= 0:
        return chunks
    idx = 0
    for i in range(0, len(text), step_size):
        window = text[i:i + window_size]
        if window:
            chunks.append(Chunk(
                text=window, index=idx,
                start=i, end=i + len(window),
            ))
            idx += 1
        if i + window_size >= len(text):
            break
    return chunks


def recursive_chunks(
    text: str,
    chunk_size: int = 500,
    overlap: int = 50,
    separators: tuple[str, ...] = ("\n\n", "\n", "。", "！", "？", ".", "!", "?", " ", ""),
    base_offset: int = 0,
) -> list[Chunk]:
    if not text:
        return []
    if len(text) <= chunk_size:
        return [Chunk(text=text, index=0, start=base_offset, end=base_offset + len(text))]

    separator = separators[0]
    parts = text.split(separator) if separator else [text]
    refined_parts: list[tuple[str, int]] = []
    pos = base_offset
    for part in parts:
        if not part and separator:
            pos += len(separator)
            continue
        part_start = text.find(part, pos - base_offset) if separator else pos
        if part_start < 0:
            part_start = pos - base_offset
        actual_start = base_offset + part_start
        if len(part) <= chunk_size:
            refined_parts.append((part, actual_start))
        else:
            if len(separators) > 1:
                sub_chunks = recursive_chunks(part, chunk_size, overlap, separators[1:], base_offset=actual_start)
                refined_parts.extend((c.text, c.start) for c in sub_chunks)
            else:
                for i in range(0, len(part), chunk_size - overlap):
                    chunk_text = part[i:i + chunk_size]
                    refined_parts.append((chunk_text, actual_start + i))
        pos = actual_start + len(part) + (len(separator) if separator else 0)

    chunks: list[Chunk] = []
    current = ""
    current_start = 0
    idx = 0
    for part_text, part_start in refined_parts:
        if not part_text:
            continue
        candidate = (current + separator + part_text) if current else part_text
        candidate_start = current_start if current else part_start
        if len(candidate) <= chunk_size:
            current = candidate
            current_start = candidate_start
        else:
            if current:
                chunks.append(Chunk(
                    text=current, index=idx,
                    start=current_start, end=current_start + len(current),
                ))
                idx += 1
            current = part_text
            current_start = part_start
    if current:
        chunks.append(Chunk(
            text=current, index=idx,
            start=current_start, end=current_start + len(current),
        ))
    return chunks


def semantic_aware_chunks(
    text: str,
    chunk_size: int = 800,
    overlap: int = 100,
    source_document: str = "",
) -> list[Chunk]:
    from app.knowledge.loader import LoadedItem
    item = LoadedItem(
        title=source_document or "text",
        content=text,
        metadata={"source": source_document} if source_document else {},
    )
    return chunk_semantic([item], target_chars=chunk_size, overlap_chars=overlap)


def auto_fix_low_quality(chunks: list[Chunk], min_quality: float = 0.3) -> list[Chunk]:
    fixed = [c for c in chunks if c.text and c.text.strip()]
    for c in fixed:
        if c.quality_score < min_quality:
            c.quality_score = min_quality
    return merge_short_chunks(fixed, min_chars=50)
