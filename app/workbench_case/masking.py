"""外发副本的纯文本与 DOCX 转换；不读写文件、不记录命中原文。

自动规则只能发现固定格式信息，中文姓名、单位、项目名等依赖调用方提供精确词。
DOCX 转换按段落重写文本，会丢失段内混合字符格式；不处理图片、文本框、批注、
脚注、嵌入对象等位置，因此产物始终只是“待人工复核副本”。
"""
from __future__ import annotations

import csv
import io
import posixpath
import re
import zipfile
from dataclasses import dataclass, field
from typing import Any

from lxml import etree

RULE_VERSION = "pii-v2"
MAX_EXTRA_TERMS = 100
MAX_EXTRA_TERM_LENGTH = 200
REVIEW_WARNINGS = [
    "自动规则可能漏识别中文姓名、单位、地址、账号及其他上下文敏感信息。",
    "DOCX 已扫描正文、表格、文本框、批注、脚注/尾注及文档属性，但不识别图片、扫描件、嵌入对象和复杂图形中的信息。",
    "DOCX 同一文本节点内的混合字体、加粗等字符格式可能被合并；段落、表格和页眉页脚结构保留。",
    "复核通过仅表示本次人工检查流程完成，不证明副本已彻底脱敏或适合任意外发。",
]

_PHONE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
_ID_CARD = re.compile(r"(?<!\d)[1-9]\d{5}(?:18|19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?!\d)")
_EMAIL = re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?![A-Za-z0-9.-])")
_NUMBER = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")


class MaskingConversionError(ValueError):
    """输入无法安全转换；消息不包含命中内容。"""


@dataclass
class MaskingStats:
    counts: dict[str, int] = field(default_factory=dict)

    @property
    def total(self) -> int:
        return sum(self.counts.values())

    def add(self, category: str, amount: int = 1) -> None:
        if amount:
            self.counts[category] = self.counts.get(category, 0) + amount

    def as_dict(self) -> dict[str, Any]:
        return {"rule_version": RULE_VERSION, "counts": dict(sorted(self.counts.items())), "total": self.total}


@dataclass(frozen=True)
class MaskedText:
    text: str
    counts: dict[str, int]

    @property
    def rule_version(self) -> str:
        return RULE_VERSION


def _luhn_valid(value: str) -> bool:
    digits = [int(char) for char in value if char.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    checksum = 0
    parity = len(digits) % 2
    for index, digit in enumerate(digits):
        if index % 2 == parity:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


def normalize_extra_terms(terms: list[str] | None) -> list[str]:
    clean: set[str] = set()
    for raw in terms or []:
        if not isinstance(raw, str):
            raise MaskingConversionError("附加精确词必须是文本")
        term = raw.strip()
        if not term:
            continue
        if len(term) > MAX_EXTRA_TERM_LENGTH:
            raise MaskingConversionError("单个附加精确词过长")
        clean.add(term)
    if len(clean) > MAX_EXTRA_TERMS:
        raise MaskingConversionError("附加精确词数量超过限制")
    return sorted(clean, key=lambda value: (-len(value), value))


def mask_text(text: str, extra_terms: list[str] | None = None) -> MaskedText:
    if not isinstance(text, str):
        raise MaskingConversionError("只能脱敏文本")
    return _mask_normalized_text(text, normalize_extra_terms(extra_terms))


def _mask_normalized_text(text: str, terms: list[str]) -> MaskedText:
    matches: list[tuple[int, int, str, str]] = []

    for pattern, category, replacement in (
        (_ID_CARD, "id_card", "[身份证号已脱敏]"),
        (_PHONE, "phone", "[手机号已脱敏]"),
        (_EMAIL, "email", "[邮箱已脱敏]"),
    ):
        for match in pattern.finditer(text):
            matches.append((match.start(), match.end(), category, replacement))
    for match in _NUMBER.finditer(text):
        if _luhn_valid(match.group(0)):
            matches.append((match.start(), match.end(), "bank_card", "[银行卡号已脱敏]"))
    for term in terms:
        start = 0
        while True:
            index = text.find(term, start)
            if index < 0:
                break
            matches.append((index, index + len(term), "custom_term", "[指定内容已脱敏]"))
            start = index + len(term)

    # 合并所有相交区间：只丢弃重叠部分会在“附加词只覆盖号码前缀”时留下号码尾部。
    # 每个合并区域只输出一个占位符；计数归因于该区域内最长的命中，避免重复计数。
    ordered = sorted(matches, key=lambda item: (item[0], -(item[1] - item[0]), item[2]))
    groups: list[list[tuple[int, int, str, str]]] = []
    for match in ordered:
        if not groups or match[0] >= max(item[1] for item in groups[-1]):
            groups.append([match])
        else:
            groups[-1].append(match)

    stats = MaskingStats()
    pieces: list[str] = []
    cursor = 0
    for group in groups:
        start = min(item[0] for item in group)
        end = max(item[1] for item in group)
        primary = min(group, key=lambda item: (-(item[1] - item[0]), item[0], item[2]))
        pieces.append(text[cursor:start])
        pieces.append(primary[3])
        stats.add(primary[2])
        cursor = end
    pieces.append(text[cursor:])
    return MaskedText("".join(pieces), dict(sorted(stats.counts.items())))


_CSV_NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?")


def _neutralize_csv_formula(value: str) -> str:
    """阻止公式执行，同时保留普通数值和负数的单元格类型。"""
    normalized = value.lstrip(" \t\r\n")
    if normalized.startswith(("=", "+", "-", "@")) and not _CSV_NUMBER.fullmatch(normalized):
        return "'" + value
    return value


def mask_csv(raw: bytes, extra_terms: list[str] | None = None) -> tuple[bytes, MaskingStats]:
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise MaskingConversionError("CSV 仅支持 UTF-8 或 UTF-8 BOM，未强行转换其他编码") from exc
    had_bom = raw.startswith(b"\xef\xbb\xbf")
    input_stream = io.StringIO(text, newline="")
    output_stream = io.StringIO(newline="")
    reader = csv.reader(input_stream)
    writer = csv.writer(output_stream, lineterminator="\r\n")
    stats = MaskingStats()
    try:
        for row in reader:
            masked_row = []
            for cell in row:
                result = mask_text(cell, extra_terms)
                for category, count in result.counts.items():
                    stats.add(category, count)
                masked_row.append(_neutralize_csv_formula(result.text))
            writer.writerow(masked_row)
    except csv.Error as exc:
        raise MaskingConversionError("CSV 结构无法安全解析") from exc
    encoded = output_stream.getvalue().encode("utf-8")
    if had_bom:
        encoded = b"\xef\xbb\xbf" + encoded
    return encoded, stats


_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_CP_NS = "http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
_DC_NS = "http://purl.org/dc/elements/1.1/"
_VT_NS = "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"
_CLEAR_METADATA_TAGS = {
    f"{{{_CP_NS}}}lastModifiedBy", f"{{{_DC_NS}}}creator",
}
_METADATA_TAGS = {
    f"{{{_CP_NS}}}keywords", f"{{{_CP_NS}}}description", f"{{{_CP_NS}}}category",
    f"{{{_CP_NS}}}contentStatus", f"{{{_CP_NS}}}identifier", f"{{{_CP_NS}}}language",
    f"{{{_CP_NS}}}version", f"{{{_DC_NS}}}title", f"{{{_DC_NS}}}subject",
    f"{{{_DC_NS}}}creator", f"{{{_DC_NS}}}description", f"{{{_DC_NS}}}language",
    f"{{{_VT_NS}}}Manager", f"{{{_VT_NS}}}Company", f"{{{_VT_NS}}}HyperlinkBase",
}
_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
_EXTERNAL_REL_ATTRIBUTE = "Target"


def _mask_text_group(nodes: list[Any], stats: MaskingStats, terms: list[str]) -> None:
    nodes = [node for node in nodes if node.text]
    if not nodes:
        return
    original = "".join(node.text or "" for node in nodes)
    result = _mask_normalized_text(original, terms)
    if result.text == original:
        return
    for category, count in result.counts.items():
        stats.add(category, count)
    nodes[0].text = result.text
    nodes[0].set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    for node in nodes[1:]:
        node.text = ""


def _mask_word_xml(content: bytes, stats: MaskingStats, terms: list[str]) -> bytes:
    parser = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False)
    root = etree.fromstring(content, parser=parser)
    for paragraph in root.iter(f"{{{_W_NS}}}p"):
        for kind in ("t", "delText", "instrText"):
            nodes = [
                node for node in paragraph.iter(f"{{{_W_NS}}}{kind}")
                if not any(
                    ancestor is not paragraph and ancestor.tag == f"{{{_W_NS}}}p"
                    for ancestor in node.iterancestors()
                )
            ]
            _mask_text_group(nodes, stats, terms)
    for element in root.iter():
        if element.tag in _CLEAR_METADATA_TAGS:
            element.text = ""
            continue
        if element.tag in _METADATA_TAGS and element.text:
            result = _mask_normalized_text(element.text, terms)
            for category, count in result.counts.items():
                stats.add(category, count)
            element.text = result.text
        elif len(element) == 0 and element.text and element.text.strip():
            # SmartArt、customXml 和自定义属性不一定使用 w:t；对叶子文本节点兜底。
            result = _mask_normalized_text(element.text, terms)
            for category, count in result.counts.items():
                stats.add(category, count)
            element.text = result.text
        for attribute in (f"{{{_W_NS}}}author", f"{{{_W_NS}}}initials", f"{{{_W_NS}}}userID"):
            if element.get(attribute):
                result = _mask_normalized_text(element.get(attribute, ""), terms)
                element.set(attribute, result.text)
                for category, count in result.counts.items():
                    stats.add(category, count)
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _mask_relationships(content: bytes, stats: MaskingStats, terms: list[str]) -> bytes:
    parser = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False)
    root = etree.fromstring(content, parser=parser)
    for relationship in root.findall(f"{{{_REL_NS}}}Relationship"):
        if relationship.get("TargetMode") != "External":
            continue
        target = relationship.get(_EXTERNAL_REL_ATTRIBUTE, "")
        if not target:
            continue
        result = _mask_normalized_text(target, terms)
        for category, count in result.counts.items():
            stats.add(category, count)
        if result.text != target:
            relationship.set(_EXTERNAL_REL_ATTRIBUTE, "about:blank")
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _safe_docx_members(package: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    members = package.infolist()
    if len(members) > 5000 or sum(item.file_size for item in members) > 100 * 1024 * 1024:
        raise MaskingConversionError("DOCX 包含过多或过大的内部文件，已停止转换")
    for item in members:
        name = item.filename.replace("\\", "/")
        if name.startswith("/") or ".." in posixpath.normpath(name).split("/"):
            raise MaskingConversionError("DOCX 包内路径不安全，已停止转换")
    return members


def mask_docx(raw: bytes, extra_terms: list[str] | None = None) -> tuple[bytes, MaskingStats]:
    terms = normalize_extra_terms(extra_terms)
    stats = MaskingStats()
    output = io.BytesIO()
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as source:
            members = _safe_docx_members(source)
            if "word/document.xml" not in source.namelist():
                raise MaskingConversionError("DOCX 缺少主文档，未生成副本")
            with zipfile.ZipFile(output, "w") as destination:
                for item in members:
                    data = source.read(item)
                    name = item.filename
                    if (
                        (name.startswith("word/") or name.startswith("customXml/") or name.startswith("docProps/"))
                        and name.endswith(".xml")
                    ):
                        try:
                            data = _mask_word_xml(data, stats, terms)
                        except etree.XMLSyntaxError as exc:
                            raise MaskingConversionError("DOCX 的 XML 或文档属性无法安全解析") from exc
                    elif name.endswith(".rels"):
                        try:
                            data = _mask_relationships(data, stats, terms)
                        except etree.XMLSyntaxError as exc:
                            raise MaskingConversionError("DOCX 关系文件无法安全解析") from exc
                    destination.writestr(item, data)
        return output.getvalue(), stats
    except MaskingConversionError:
        raise
    except (zipfile.BadZipFile, OSError, RuntimeError, etree.LxmlError) as exc:
        raise MaskingConversionError("DOCX 无法安全解析或重写，未生成脱敏副本") from exc
