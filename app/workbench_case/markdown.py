"""Markdown 项目卡、front-matter 与准备文书的受控定向替换。

默认只生成 dry-run 计划，不写文件；只有显式调用 :func:`apply_replacement_plan`
才会落盘。项目卡使用 ``- 键：值``，绝不是 YAML。正文未知段落保持原样；
未能明确映射的 ``〔待补…〕``、``〔待填…〕``、``YYYYMMDD`` 会阻止 apply。

本模块不写项目台账 CSV，也不负责跨文件事务；Task 3 需通过引擎台账入口
写台账，并处理跨存储恢复。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .fields import (
    ACCEPTANCE_DOCUMENT_PATHS,
    CARD_ORDER,
    FIELD_BY_KEY,
    KNOWN_TOKENS,
    WRITABLE_DOCUMENT_PATHS,
    BodyTarget,
    FieldSpec,
    FieldValidationError,
    display_value,
    normalize_values,
)

CARD_RELATIVE = "00_项目信息.md"
DRILL_STATUS_DECLARATION = (
    "【演练样本·非真实文书】单位、人员、日期及程序状态均为虚构或模拟，"
    "不得送达、作为审计证据或写回真实案卷。"
)
STALE_STATUS_MARKER = "【待补项】"
STALE_STATUS_PHRASE = "尚未提供"
PLACEHOLDER_RE = re.compile(
    # 允许文号占位内部出现一组 `〔20**〕`，不能在第一个内层右括号处截断。
    r"〔(?:待补|待填)(?:：(?:[^〔〕]|〔[^〕]*〕)*)?〕"
    r"|YYYY(?:-MM-DD|MMDD)?"
)
CARD_LINE_RE = re.compile(r"^(\s*)-\s+([^：\n]+)：(.*)$")
FM_LINE_RE = re.compile(r"^([^:：]+)[:：](.*)$")


class WorkbenchMarkdownError(ValueError):
    """可定位的案卷 Markdown 处理错误。"""


class PlanBlockedError(WorkbenchMarkdownError):
    def __init__(self, issues: list[Issue]):
        self.issues = list(issues)
        details = "\n".join(str(issue) for issue in self.issues[:20])
        more = f"\n……另有 {len(self.issues) - 20} 项" if len(self.issues) > 20 else ""
        super().__init__(f"替换计划存在 {len(self.issues)} 项未解决问题，已阻止写入：\n{details}{more}")


class FileChangedError(WorkbenchMarkdownError):
    def __init__(self, relative: str):
        self.relative = relative
        super().__init__(f"文件在读取后已被外部修改：{relative}；请重新加载并重新生成替换计划")


class ApplyError(WorkbenchMarkdownError):
    def __init__(self, relative: str, message: str, completed: list[str]):
        self.relative = relative
        self.completed = completed
        super().__init__(f"写入 {relative} 失败：{message}；已完成文件：{completed or '无'}；请核对后重试")


@dataclass(frozen=True)
class Issue:
    code: str
    file: str
    line: int | None
    message: str
    column: int | None = None
    token: str = ""
    field: str | None = None

    def __str__(self) -> str:
        location = self.file
        if self.line is not None:
            location += f":{self.line}"
            if self.column is not None:
                location += f":{self.column}"
        target = f" [{self.field}]" if self.field else ""
        token = f" {self.token!r}" if self.token else ""
        return f"{location} {self.code}{target}{token}：{self.message}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "file": self.file,
            "line": self.line,
            "column": self.column,
            "field": self.field,
            "token": self.token,
            "message": self.message,
        }


@dataclass(frozen=True)
class Replacement:
    file: str
    target: str
    field: str
    token: str
    count: int
    line: int | None = None
    column: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "file": self.file,
            "target": self.target,
            "field": self.field,
            "token": self.token,
            "count": self.count,
            "line": self.line,
            "column": self.column,
        }


@dataclass
class FilePlan:
    relative: str
    original_bytes: bytes = field(repr=False)
    new_text: str = field(repr=False)
    original_sha256: str
    planned_bytes: bytes = field(default=b"", repr=False)
    replacements: list[Replacement] = field(default_factory=list)
    added_keys: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        grouped: dict[tuple[str, str, str, int | None, int | None], int] = {}
        first: dict[tuple[str, str, str, int | None, int | None], Replacement] = {}
        for item in self.replacements:
            key = (item.target, item.field, item.token, item.line, item.column)
            grouped[key] = grouped.get(key, 0) + item.count
            first.setdefault(key, item)
        replacements = []
        for key, count in grouped.items():
            item = first[key]
            replacements.append({**item.to_dict(), "count": count})
        return {
            "file": self.relative,
            "sha256": self.original_sha256,
            "changed": self.planned_bytes != self.original_bytes,
            "added_keys": list(self.added_keys),
            "replacements": replacements,
        }


@dataclass
class ReplacementPlan:
    project_dir: Path
    files: list[FilePlan]
    issues: list[Issue]
    scanned_files: list[str]
    absent_documents: list[str]
    values: dict[str, str]
    warnings: list[Issue] = field(default_factory=list)
    unapplied_values: dict[str, str] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.issues

    @property
    def total_occurrences(self) -> int:
        return sum(item.count for file_plan in self.files for item in file_plan.replacements)

    @property
    def unresolved(self) -> list[Issue]:
        return list(self.issues)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "dry_run": True,
            "project_dir": str(self.project_dir),
            "scanned_files": list(self.scanned_files),
            "absent_documents": list(self.absent_documents),
            "total_occurrences": self.total_occurrences,
            "files": [item.to_dict() for item in self.files],
            "unresolved": [issue.to_dict() for issue in self.issues],
            "ledger_write": "not_performed; use auditengine.ledger.update_project",
        }

    def format_report(self) -> str:
        lines = [
            f"扫描文件：{len(self.scanned_files)}；待替换：{self.total_occurrences} 处；"
            f"未解决：{len(self.issues)} 项；状态：{'可 apply' if self.ok else '已阻断'}",
        ]
        for file_plan in self.files:
            if not file_plan.replacements and not file_plan.added_keys:
                continue
            lines.append(f"- {file_plan.relative}")
            for item in file_plan.to_dict()["replacements"]:
                lines.append(
                    f"  {item['target']} [{item['field']}] {item['token'] or '（现有值）'}"
                    f" × {item['count']}"
                )
            for key in file_plan.added_keys:
                lines.append(f"  card:{key} × 1（缺失键补充）")
        if self.absent_documents:
            lines.append("暂缺文书（本模块不新建）：" + "、".join(self.absent_documents))
        for issue in self.issues:
            lines.append(f"阻断：{issue}")
        return "\n".join(lines)


@dataclass(frozen=True)
class WhitelistEntry:
    file: str
    line: int | None
    line_text: str
    token: str
    reason: str

    def matches(self, relative: str, line_number: int, line_text: str, token: str) -> bool:
        return (
            self.file == relative
            and self.line_text == line_text
            and self.token == token
            and (self.line is None or self.line == line_number)
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "file": self.file, "line": self.line, "line_text": self.line_text,
            "token": self.token, "reason": self.reason,
        }


@dataclass
class AcceptanceScan:
    project_dir: Path
    scanned_files: list[str]
    absent_documents: list[str]
    issues: list[Issue]
    whitelisted: list[WhitelistEntry]
    unused_whitelist: list[WhitelistEntry]

    @property
    def ok(self) -> bool:
        return not self.issues and not self.absent_documents

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "project_dir": str(self.project_dir),
            "scanned_files": self.scanned_files,
            "absent_documents": self.absent_documents,
            "issues": [issue.to_dict() for issue in self.issues],
            "whitelisted": [entry.to_dict() for entry in self.whitelisted],
            "unused_whitelist": [entry.to_dict() for entry in self.unused_whitelist],
        }

    def format_report(self) -> str:
        lines = [
            f"六份准备文书验收：扫描 {len(self.scanned_files)}；缺失 {len(self.absent_documents)}；"
            f"未处理 {len(self.issues)}；白名单命中 {len(self.whitelisted)}；"
            f"状态：{'通过' if self.ok else '未通过'}",
        ]
        lines.extend(f"缺失文件：{relative}" for relative in self.absent_documents)
        lines.extend(str(issue) for issue in self.issues)
        lines.extend(f"白名单已命中：{entry.file} {entry.token}" for entry in self.whitelisted)
        lines.extend(f"白名单未命中（需清理或复核）：{entry.file} {entry.token}" for entry in self.unused_whitelist)
        return "\n".join(lines)


@dataclass(frozen=True)
class ApplyResult:
    changed_files: list[str]
    unchanged_files: list[str]
    occurrence_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "applied": True,
            "changed_files": self.changed_files,
            "unchanged_files": self.unchanged_files,
            "occurrence_count": self.occurrence_count,
        }


@dataclass
class _Occurrence:
    line_index: int
    start: int
    end: int
    token: str
    handled: bool = False


@dataclass
class _LineEdit:
    start: int
    end: int
    text: str


@dataclass
class _Scalar:
    key: str
    line_index: int
    value_start: int
    value: str


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_lines(path: Path) -> tuple[bytes, list[str], str, bool]:
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig")
    newline = "\r\n" if "\r\n" in text else "\n"
    had_final_newline = text.endswith(("\n", "\r"))
    return raw, text.splitlines(), newline, had_final_newline


def _new_bytes(text: str, newline: str, had_final_newline: bool, had_bom: bool) -> bytes:
    # splitlines 已去掉行尾；统一沿用原文件的 CRLF/LF 与末尾换行习惯。
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    if newline == "\r\n":
        normalized = normalized.replace("\n", "\r\n")
    if had_final_newline and not normalized.endswith(newline):
        normalized += newline
    return (b"\xef\xbb\xbf" if had_bom else b"") + normalized.encode("utf-8")


def _front_matter_bounds(lines: list[str]) -> tuple[int, int] | None:
    if not lines or lines[0].strip() != "---":
        return None
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            return 1, index
    return None


def _parse_front_matter(lines: list[str], bounds: tuple[int, int] | None) -> dict[str, list[_Scalar]]:
    if bounds is None:
        return {}
    start, end = bounds
    result: dict[str, list[_Scalar]] = {}
    for index in range(start, end):
        match = FM_LINE_RE.match(lines[index])
        if not match:
            continue
        key = match.group(1).strip()
        prefix_end = match.start(2)
        line = lines[index]
        value_start = prefix_end
        while value_start < len(line) and line[value_start] in " \t":
            value_start += 1
        result.setdefault(key, []).append(_Scalar(key, index, value_start, line[value_start:].strip()))
    return result


def _parse_card(lines: list[str]) -> dict[str, list[_Scalar]]:
    result: dict[str, list[_Scalar]] = {}
    for index, line in enumerate(lines):
        match = CARD_LINE_RE.match(line)
        if not match:
            continue
        key = match.group(2).strip()
        value_start = match.start(3)
        result.setdefault(key, []).append(_Scalar(key, index, value_start, line[value_start:].strip()))
    return result


def _occurrences(lines: list[str], *, include_line: Any = None) -> list[_Occurrence]:
    result = []
    for index, line in enumerate(lines):
        if include_line is not None and not include_line(index):
            continue
        for match in PLACEHOLDER_RE.finditer(line):
            result.append(_Occurrence(index, match.start(), match.end(), match.group(0)))
    return result


def _cell_spans(line: str) -> list[tuple[int, int, str]]:
    """返回 Markdown 表格单元格的内容区间（去掉两侧空白）。"""
    pipes = [index for index, char in enumerate(line) if char == "|" and (index == 0 or line[index - 1] != "\\")]
    cells: list[tuple[int, int, str]] = []
    for left, right in zip(pipes, pipes[1:], strict=False):
        start, end = left + 1, right
        while start < end and line[start] in " \t":
            start += 1
        while end > start and line[end - 1] in " \t":
            end -= 1
        cells.append((start, end, line[start:end].strip()))
    return cells


def _table_row(lines: list[str], label: str) -> int | None:
    hits = []
    for index, line in enumerate(lines):
        cells = _cell_spans(line)
        if cells and cells[0][2] == label:
            hits.append(index)
    if len(hits) > 1:
        raise WorkbenchMarkdownError(f"表格行 {label!r} 不唯一（行 {[i + 1 for i in hits]}）")
    return hits[0] if hits else None


def _table_data_cell(lines: list[str], header: str, column: str) -> tuple[int, int, int] | None:
    headers = []
    for index, line in enumerate(lines):
        cells = _cell_spans(line)
        if any(text == header for _, _, text in cells):
            headers.append((index, cells))
    if len(headers) != 1:
        return None
    header_index, cells = headers[0]
    indexes = [i for i, (_, _, text) in enumerate(cells) if text == column]
    if len(indexes) != 1 or header_index + 2 >= len(lines):
        return None
    data_cells = _cell_spans(lines[header_index + 2])
    column_index = indexes[0]
    if column_index >= len(data_cells):
        return None
    start, end, _ = data_cells[column_index]
    return header_index + 2, start, end


def _edit_scalar(
    file_plan: FilePlan,
    lines: list[str],
    edits: dict[int, list[_LineEdit]],
    occurrences: list[_Occurrence],
    scalar: _Scalar,
    spec: FieldSpec,
    value: str,
    target: str,
    add_issue: Any,
    *,
    whole_value: bool,
) -> None:
    old_value = scalar.value
    if old_value == value:
        return
    start = scalar.value_start
    end = len(lines[scalar.line_index])
    value_occurrences = [
        item for item in occurrences
        if item.line_index == scalar.line_index and item.start >= start and item.end <= end
    ]
    if whole_value:
        if any(item.token not in KNOWN_TOKENS for item in value_occurrences):
            # front-matter 整值更新不能抹掉未知占位；交给末尾扫描阻断。
            return
        own_occurrences = [item for item in value_occurrences if not item.handled]
    else:
        own_occurrences = [
            item for item in value_occurrences
            if item.token in spec.aliases and not item.handled
        ]
        if not own_occurrences and any(not item.handled for item in value_occurrences):
            add_issue(
                "AMBIGUOUS_TARGET",
                "当前项目卡值没有本字段可替换的占位，但同一行有其他字段占位；"
                "为避免误覆盖，未整行更新，请人工核对",
                line=scalar.line_index + 1,
                column=start + 1,
                field=spec.key,
            )
            return
        if any(item.token in spec.aliases and item.handled for item in value_occurrences):
            # 同一别名已由另一处唯一目标处理，不能对原坐标重复添加编辑。
            return
    if not whole_value and own_occurrences:
        # 项目卡可能在同一字段后附人工说明：只替换本字段占位，不吞掉周边文字。
        for occurrence in own_occurrences:
            _add_occurrence_edit(
                file_plan, edits, occurrence, spec, value, target,
            )
        return
    if not whole_value and not own_occurrences and _has_manual_note(old_value):
        add_issue(
            "AMBIGUOUS_TARGET",
            "当前值没有可替换的本字段占位，且含括号、备注/说明或分号等人工附加文字；"
            "为避免删除备注，未整行覆盖，请人工核对",
            line=scalar.line_index + 1,
            column=start + 1,
            field=spec.key,
        )
        return
    edits[scalar.line_index].append(_LineEdit(start, end, value))
    for occurrence in value_occurrences:
        occurrence.handled = True
    token = next(
        (item.token for item in value_occurrences),
        old_value if PLACEHOLDER_RE.fullmatch(old_value) else "",
    )
    file_plan.replacements.append(Replacement(
        file_plan.relative, target, spec.key, token, 1,
        scalar.line_index + 1, start + 1,
    ))


def _add_occurrence_edit(
    file_plan: FilePlan,
    edits: dict[int, list[_LineEdit]],
    occurrence: _Occurrence,
    spec: FieldSpec,
    value: str,
    target: str,
) -> None:
    edits[occurrence.line_index].append(_LineEdit(occurrence.start, occurrence.end, value))
    occurrence.handled = True
    file_plan.replacements.append(Replacement(
        file_plan.relative, target, spec.key, occurrence.token, 1,
        occurrence.line_index + 1, occurrence.start + 1,
    ))


def _apply_line_edits(lines: list[str], edits: dict[int, list[_LineEdit]]) -> None:
    for index, items in edits.items():
        unique: dict[tuple[int, int, str], _LineEdit] = {}
        for edit in items:
            unique[(edit.start, edit.end, edit.text)] = edit
        ordered = sorted(unique.values(), key=lambda item: (item.start, item.end))
        for left, right in zip(ordered, ordered[1:], strict=False):
            if right.start < left.end:
                raise WorkbenchMarkdownError(
                    f"第 {index + 1} 行存在重叠或包含关系不同的替换区间；已阻止写入"
                )
        # 同一行多个不重叠占位：从后向前替换，原偏移保持有效。
        for edit in reversed(ordered):
            lines[index] = lines[index][:edit.start] + edit.text + lines[index][edit.end:]


def _insert_card_keys(
    lines: list[str],
    card: dict[str, list[_Scalar]],
    additions: list[tuple[str, str]],
) -> None:
    if not additions:
        return
    order = {key: index for index, key in enumerate(CARD_ORDER)}
    existing = set(card)
    by_anchor_after: dict[int, list[str]] = {}
    by_anchor_before: dict[int, list[str]] = {}
    trailing: list[str] = []

    for key, value in additions:
        position = order.get(key, len(CARD_ORDER))
        previous = [k for k in existing if k in order and order[k] < position]
        following = [k for k in existing if k in order and order[k] > position]
        if previous:
            anchor = card[max(previous, key=lambda k: order[k])][0].line_index
            by_anchor_after.setdefault(anchor, []).append(f"- {key}：{value}")
        elif following:
            anchor = card[min(following, key=lambda k: order[k])][0].line_index
            by_anchor_before.setdefault(anchor, []).append(f"- {key}：{value}")
        elif card:
            anchor = max(item[0].line_index for item in card.values())
            by_anchor_after.setdefault(anchor, []).append(f"- {key}：{value}")
        else:
            trailing.append(f"- {key}：{value}")

    # 同一锚点的多个新键按 CARD_ORDER 排序，避免字典/输入顺序影响结果。
    for values in by_anchor_after.values():
        values.sort(key=lambda line: order.get(line[2:].split("：", 1)[0], len(CARD_ORDER)))
    for values in by_anchor_before.values():
        values.sort(key=lambda line: order.get(line[2:].split("：", 1)[0], len(CARD_ORDER)))

    output: list[str] = []
    for index, line in enumerate(lines):
        if index in by_anchor_before:
            output.extend(by_anchor_before[index])
        output.append(line)
        if index in by_anchor_after:
            output.extend(by_anchor_after[index])
    output.extend(trailing)
    lines[:] = output


def _parse_whitelist(
    whitelist: list[Mapping[str, Any] | WhitelistEntry] | None,
) -> list[WhitelistEntry]:
    entries: list[WhitelistEntry] = []
    for raw in whitelist or []:
        if isinstance(raw, WhitelistEntry):
            entries.append(raw)
            continue
        try:
            entry = WhitelistEntry(
                file=str(raw["file"]),
                line=int(raw["line"]) if raw.get("line") is not None else None,
                line_text=str(raw["line_text"]),
                token=str(raw["token"]),
                reason=str(raw.get("reason", "")),
            )
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise WorkbenchMarkdownError(
                "白名单条目必须包含合法的 file/line_text/token，line 若提供必须是整数",
            ) from exc
        if not entry.file or not entry.line_text or not entry.token:
            raise WorkbenchMarkdownError("白名单的 file、line_text、token 不得为空")
        entries.append(entry)
    return entries


def _whitelist_match(
    entries: list[WhitelistEntry],
    relative: str,
    line_number: int,
    line_text: str,
    token: str,
) -> list[int]:
    return [
        index for index, entry in enumerate(entries)
        if entry.matches(relative, line_number, line_text, token)
    ]


def _is_stale_status_line(line: str) -> bool:
    return (
        line.lstrip().startswith(">")
        and STALE_STATUS_MARKER in line
        and STALE_STATUS_PHRASE in line
    )


def _has_manual_note(value: str) -> bool:
    """识别标量值后的人工说明，而不是名称内部的括号。

    演练单位名称本身常带“（虚构）”，成对括号属于值；只有括号外还跟有
    说明性文字，或出现分号/备注字样时，才禁止整值覆盖。
    """
    stripped = value.strip()
    allowed_name_qualifiers = {"虚构", "演练", "模拟", "暂定"}
    while stripped:
        match = re.search(r"[（(]", stripped)
        if not match:
            break
        opening = match.start()
        closing = "）" if stripped[opening] == "（" else ")"
        end = stripped.find(closing, opening + 1)
        if end < 0:
            return True
        content = stripped[opening + 1:end].strip()
        if content not in allowed_name_qualifiers:
            return True
        stripped = (stripped[:opening] + stripped[end + 1:]).strip()
    return any(marker in stripped for marker in ("备注", "说明", "；", ";"))


def build_replacement_plan(
    project_dir: str | Path,
    values: Mapping[str, Any],
    *,
    whitelist: list[Mapping[str, Any] | WhitelistEntry] | None = None,
    previous_locations: Mapping[str, list[Mapping[str, Any]]] | None = None,
) -> ReplacementPlan:
    """扫描现有目标文件并生成 dry-run 计划；不创建缺失文书、不写任何文件。

    白名单仅可精确豁免未映射占位；重复/缺失目标、人工备注保护等结构
    问题不受白名单影响。
    """
    project = Path(project_dir)
    if not project.is_dir():
        raise WorkbenchMarkdownError(f"项目目录不存在或不是目录：{project}")
    whitelist_entries = _parse_whitelist(whitelist)
    normalized = normalize_values(values, include_readonly=True)
    submitted_keys = set(normalized)
    for spec in FIELD_BY_KEY.values():
        if spec.default_value is not None and spec.key not in normalized:
            normalized[spec.key] = spec.default_value
    issues: list[Issue] = []
    warnings: list[Issue] = []
    unapplied_values: dict[str, str] = {}
    files: list[FilePlan] = []
    scanned: list[str] = []
    absent: list[str] = []

    targets = (CARD_RELATIVE, *WRITABLE_DOCUMENT_PATHS.values())
    for relative in targets:
        path = project / relative
        if not path.is_file():
            if relative != CARD_RELATIVE:
                absent.append(relative)
            continue
        scanned.append(relative)
        try:
            raw, lines, _newline, _final_newline = _read_lines(path)
        except UnicodeDecodeError as exc:
            raise WorkbenchMarkdownError(f"{relative} 不是可识别的 UTF-8 Markdown：{exc}") from exc
        except OSError as exc:
            raise WorkbenchMarkdownError(f"读取 {relative} 失败：{exc}") from exc

        file_plan = FilePlan(relative, raw, "", _sha(raw))
        bounds = _front_matter_bounds(lines) if relative != CARD_RELATIVE else None
        fm = _parse_front_matter(lines, bounds) if bounds else {}
        card = _parse_card(lines) if relative == CARD_RELATIVE else {}
        occurrences = _occurrences(lines)
        stale_status_lines: set[int] = set()

        edits: dict[int, list[_LineEdit]] = defaultdict(list)
        fm_additions: list[tuple[str, str]] = []

        def add_issue(
            code: str,
            message: str,
            *,
            relative: str = relative,
            line: int | None = None,
            column: int | None = None,
            token: str = "",
            field: str | None = None,
        ) -> None:
            issues.append(Issue(code, relative, line, message, column, token, field))

        def value_for(spec: FieldSpec) -> tuple[bool, str]:
            value = normalized.get(spec.key, "")
            return bool(value), value

        # 项目卡：键是字段更新的权威定位，但所有行的占位都参与最终阻断扫描。
        # 唯一过期状态声明由专用目标整行替换；其他引用块不获得普遍豁免。
        if relative == CARD_RELATIVE:
            stale_lines = [index for index, line in enumerate(lines) if _is_stale_status_line(line)]
            if len(stale_lines) > 1:
                add_issue(
                    "AMBIGUOUS_TARGET",
                    f"过期状态声明出现 {len(stale_lines)} 次，无法唯一替换；请人工核对",
                    line=stale_lines[1] + 1,
                    field="drill_status_declaration",
                )
            elif stale_lines:
                index = stale_lines[0]
                stale_status_lines.add(index)
                prefix_match = re.match(r"^\s*>\s?", lines[index])
                prefix = prefix_match.group(0) if prefix_match else "> "
                edits[index].append(_LineEdit(0, len(lines[index]), prefix + DRILL_STATUS_DECLARATION))
                file_plan.replacements.append(Replacement(
                    relative, "card:status_declaration", "drill_status_declaration",
                    f"{STALE_STATUS_MARKER}…{STALE_STATUS_PHRASE}", 1, index + 1, 1,
                ))
                for occurrence in occurrences:
                    if occurrence.line_index == index:
                        occurrence.handled = True

            for spec in FIELD_BY_KEY.values():
                if spec.card is None:
                    continue
                key = spec.card.key
                entries = card.get(key, [])
                supplied, value = value_for(spec)
                if len(entries) > 1:
                    if supplied or any(PLACEHOLDER_RE.search(entry.value) for entry in entries):
                        add_issue(
                            "AMBIGUOUS_TARGET", f"项目卡键 {key!r} 出现 {len(entries)} 次，无法唯一更新",
                            line=entries[1].line_index + 1, field=spec.key,
                        )
                    continue
                if not entries:
                    continue
                scalar = entries[0]
                line_occurrences = [
                    item for item in occurrences
                    if item.line_index == scalar.line_index
                    and item.start >= scalar.value_start
                ]
                own_occurrences = [
                    item for item in line_occurrences
                    if item.token in spec.aliases and not item.handled
                ]
                has_placeholder = bool(own_occurrences)
                if has_placeholder and not value:
                    missing_token = own_occurrences[0].token
                    line_text = lines[scalar.line_index]
                    unwhitelisted = [
                        item for item in own_occurrences
                        if not _whitelist_match(
                            whitelist_entries, relative, scalar.line_index + 1,
                            line_text, item.token,
                        )
                    ]
                    if unwhitelisted:
                        add_issue(
                            "MISSING_VALUE", f"项目卡 {key!r} 有待补占位，但未提供 {spec.key!r} 的值",
                            line=scalar.line_index + 1, column=scalar.value_start + 1,
                            token=missing_token, field=spec.key,
                        )
                    for occurrence in own_occurrences:
                        occurrence.handled = True
                    continue
                if supplied and value:
                    if spec.card.strategy == "scalar" and scalar.value == value:
                        continue
                    if spec.card.strategy == "scalar":
                        _edit_scalar(
                            file_plan, lines, edits, occurrences, scalar, spec, value,
                            f"card:{key}", add_issue, whole_value=False,
                        )
                    elif spec.card.strategy == "network_enum":
                        # 只替换“是/否”，保留后面的授权说明与日期。
                        match = re.match(r"^(是|否)", scalar.value)
                        if not match:
                            add_issue(
                                "TARGET_NOT_FOUND", "联网授权行缺少开头的“是/否”，未猜测修改位置",
                                line=scalar.line_index + 1, column=scalar.value_start + 1,
                                field=spec.key,
                            )
                        elif match.group(1) != value:
                            start = scalar.value_start
                            end = start + len(match.group(1))
                            edits[scalar.line_index].append(_LineEdit(start, end, value))
                            file_plan.replacements.append(Replacement(
                                relative, f"card:{key}", spec.key, match.group(1), 1,
                                scalar.line_index + 1, start + 1,
                            ))
                    elif spec.card.strategy == "network_date":
                        date_match = re.search(r"\d{4}-\d{2}-\d{2}", scalar.value)
                        if not date_match:
                            if value and spec.key in submitted_keys:
                                # 旧模板可能只有“是/否”和文字说明。保守模式不改变
                                # 行结构、不追加日期，也不阻断其余字段；但必须明确
                                # 告知该提交值未写入，不能回显为已保存。
                                warnings.append(Issue(
                                    "MANUAL_CONFIRMATION_REQUIRED",
                                    relative,
                                    scalar.line_index + 1,
                                    "旧模板联网授权行没有明确的 YYYY-MM-DD 日期位置；"
                                    "确认日期未写入，请人工补充或调整模板。其他字段已正常保存。",
                                    field=spec.key,
                                ))
                                unapplied_values[spec.key] = value
                        elif date_match.group(0) != value:
                            start = scalar.value_start + date_match.start()
                            end = scalar.value_start + date_match.end()
                            edits[scalar.line_index].append(_LineEdit(start, end, value))
                            file_plan.replacements.append(Replacement(
                                relative, f"card:{key}:确认日期", spec.key, date_match.group(0), 1,
                                scalar.line_index + 1, start + 1,
                            ))

            additions: list[tuple[str, str]] = []
            for spec in FIELD_BY_KEY.values():
                if spec.card is None or spec.card.key in card:
                    continue
                supplied, value = value_for(spec)
                if not supplied or not value:
                    continue
                if spec.card.strategy == "scalar":
                    additions.append((spec.card.key, value))
                elif spec.card.strategy == "network_enum":
                    confirmation = normalized.get("network_confirmation_date", "")
                    suffix = f"；授权确认日期：{confirmation}" if confirmation else ""
                    additions.append((spec.card.key, value + suffix))
                else:
                    # 日期依附于联网授权行；缺少授权键时由 network_enum 一并补充。
                    continue
                file_plan.replacements.append(Replacement(
                    relative, f"card:{spec.card.key}", spec.key, "", 1,
                    None, None,
                ))
                file_plan.added_keys.append(spec.card.key)
        else:
            # front-matter：只更新唯一已存在键；仅两个获批的演练语义键可在
            # 已有 YAML 块内新增，其他缺失键或整块缺失仍阻断。
            for spec in FIELD_BY_KEY.values():
                for target in spec.front_matter:
                    if target.document != _document_key(relative):
                        continue
                    entries = fm.get(target.key, [])
                    explicitly_supplied = spec.key in submitted_keys
                    supplied, value = value_for(spec)
                    if len(entries) > 1:
                        add_issue(
                            "AMBIGUOUS_TARGET", f"front-matter 键 {target.key!r} 重复 {len(entries)} 次",
                            line=entries[1].line_index + 1, field=spec.key,
                        )
                        continue
                    if not entries:
                        if supplied and value and target.create_if_missing and bounds is not None:
                            if not any(key == target.key for key, _value in fm_additions):
                                fm_additions.append((target.key, value))
                                file_plan.replacements.append(Replacement(
                                    relative, f"front-matter:{target.key}:create",
                                    spec.key, "", 1, bounds[1] + 1, 1,
                                ))
                        elif supplied and value:
                            structure_hint = (
                                "；完整 front-matter 不存在时也不会新建 YAML 块"
                                if target.create_if_missing and bounds is None else ""
                            )
                            add_issue(
                                "MISSING_TARGET",
                                f"front-matter 缺少已映射键 {target.key!r}；为避免改变文书结构而未新增"
                                f"{structure_hint}，请先核对并补齐模板键",
                                field=spec.key,
                            )
                        continue
                    scalar = entries[0]
                    has_placeholder = bool(PLACEHOLDER_RE.search(scalar.value))
                    should_delete_empty = (
                        target.delete_when_empty
                        and not value
                        and (has_placeholder or explicitly_supplied)
                    )
                    if should_delete_empty:
                        line_occurrences = [
                            item for item in occurrences
                            if item.line_index == scalar.line_index
                            and item.start >= scalar.value_start
                        ]
                        only_single_value = (
                            lines[scalar.line_index][:scalar.value_start].strip()
                            == f"{target.key}:"
                            and (
                                (
                                    len(line_occurrences) == 1
                                    and line_occurrences[0].token in spec.aliases
                                    and not lines[scalar.line_index][line_occurrences[0].end:].strip()
                                )
                                or (not line_occurrences and not has_placeholder)
                            )
                        )
                        if not only_single_value:
                            add_issue(
                                "AMBIGUOUS_TARGET",
                                "抄送行含其他占位或附加文字；为空时也不能整行删除，需人工核对",
                                line=scalar.line_index + 1, field=spec.key,
                            )
                            continue
                        edits[scalar.line_index].append(
                            _LineEdit(0, len(lines[scalar.line_index]), ""),
                        )
                        for item in line_occurrences:
                            item.handled = True
                        file_plan.replacements.append(Replacement(
                            relative, f"front-matter:{target.key}:delete_line",
                            spec.key, line_occurrences[0].token if line_occurrences else scalar.key,
                            1, scalar.line_index + 1, scalar.value_start + 1,
                        ))
                        continue
                    if has_placeholder and not value:
                        add_issue(
                            "MISSING_VALUE", f"front-matter {target.key!r} 有待补占位，但未提供值",
                            line=scalar.line_index + 1, column=scalar.value_start + 1,
                            token=target.key, field=spec.key,
                        )
                        for occurrence in occurrences:
                            if (
                                occurrence.token in KNOWN_TOKENS
                                and occurrence.line_index == scalar.line_index
                                and occurrence.start >= scalar.value_start
                            ):
                                occurrence.handled = True
                        continue
                    if supplied:
                        if not has_placeholder and scalar.value == value:
                            continue
                        is_unsubmitted_default = (
                            spec.default_value is not None
                            and not explicitly_supplied
                        )
                        if is_unsubmitted_default and not has_placeholder:
                            # 模拟签字/盖章等默认值只能填空占位，不能覆盖真实
                            # 或人工已经填写的姓名、印章说明。
                            continue
                        _edit_scalar(
                            file_plan, lines, edits, occurrences, scalar, spec, value,
                            f"front-matter:{target.key}", add_issue, whole_value=True,
                        )

            _plan_body_targets(
                relative, lines, occurrences, edits, file_plan, normalized, add_issue,
                previous_locations,
            )

        # 所有仍未处理的待补标记都必须显式报告；不能静默保留或猜填。
        for occurrence in occurrences:
            if occurrence.handled:
                continue
            if occurrence.line_index in stale_status_lines:
                # 状态行整行替换由专用目标负责，不重复报告行内普通占位。
                continue
            line_number = occurrence.line_index + 1
            if _whitelist_match(
                whitelist_entries, relative, line_number,
                lines[occurrence.line_index], occurrence.token,
            ):
                continue
            known = occurrence.token in KNOWN_TOKENS
            code = "UNMAPPED_PLACEHOLDER" if known else "UNKNOWN_PLACEHOLDER"
            message = (
                "该占位符已登记，但当前文件/位置没有唯一映射；已停止自动填充"
                if known else
                "未登记的占位符；请先补充集中映射或由人工处理，不得猜测填值"
            )
            add_issue(
                code, message,
                line=line_number,
                column=occurrence.start + 1,
                token=occurrence.token,
            )

        _apply_line_edits(lines, edits)
        if relative == CARD_RELATIVE:
            _insert_card_keys(lines, card, additions)
        elif fm_additions and bounds is not None:
            # 插到现有闭合分隔符之前；逆序插入以保持登记顺序。
            for key, value in reversed(fm_additions):
                lines.insert(bounds[1], f"{key}: {value}")
        file_plan.new_text = "\n".join(lines)
        # 用原始换行口径比较字节，避免把 CRLF/BOM 造成的“假变更”写入磁盘。
        raw, _checked_lines, checked_newline, checked_final = _read_lines(path)
        planned_bytes = _new_bytes(
            file_plan.new_text, checked_newline, checked_final,
            raw.startswith(b"\xef\xbb\xbf"),
        )
        file_plan.planned_bytes = planned_bytes
        if planned_bytes == file_plan.original_bytes:
            file_plan.new_text = file_plan.original_bytes.decode("utf-8-sig")
        files.append(file_plan)

    plan = ReplacementPlan(
        project, files, issues, scanned, absent, normalized,
        warnings=warnings, unapplied_values=unapplied_values,
    )
    return plan


def _clean_preparation_value(raw: str, spec: FieldSpec) -> str:
    value = raw.strip().strip("*").strip()
    if spec.value_type == "percent":
        value = value.removesuffix("%")
    return value


def _document_key(relative: str) -> str:
    for key, path in WRITABLE_DOCUMENT_PATHS.items():
        if path == relative:
            return key
    raise KeyError(relative)


def _plan_body_targets(
    relative: str,
    lines: list[str],
    occurrences: list[_Occurrence],
    edits: dict[int, list[_LineEdit]],
    file_plan: FilePlan,
    normalized: Mapping[str, str],
    add_issue: Any,
    previous_locations: Mapping[str, list[Mapping[str, Any]]] | None = None,
) -> None:
    document = _document_key(relative)
    for spec in FIELD_BY_KEY.values():
        for target in spec.body:
            if target.document != document:
                continue
            token = spec.aliases[target.alias]
            supplied = bool(normalized.get(spec.key, ""))
            if not supplied and target.optional:
                continue
            try:
                value = display_value(spec, normalized.get(spec.key, ""), target.part)
            except FieldValidationError:
                if not supplied:
                    continue
                raise
            previous = (previous_locations or {}).get(spec.key, [])
            prior_hits = [
                loc for loc in previous
                if loc.get("kind") == "body"
                and loc.get("line_index") is not None
                and loc.get("start") is not None
                and loc.get("end") is not None
                and loc.get("file") == relative
                and 0 <= int(loc["line_index"]) < len(lines)
                and _clean_preparation_value(
                    lines[int(loc["line_index"])][int(loc["start"]):int(loc["end"])], spec,
                ) == loc.get("value")
            ]
            if prior_hits:
                for loc in prior_hits:
                    line_index = int(loc["line_index"])
                    start, end = int(loc["start"]), int(loc["end"])
                    old_value = str(loc.get("value", ""))
                    if display_value(spec, old_value, target.part) == value:
                        continue
                    if any(
                        edit.start == start and edit.end == end
                        for edit in edits[line_index]
                    ):
                        continue
                    edits[line_index].append(_LineEdit(start, end, value))
                    file_plan.replacements.append(Replacement(
                        relative, _body_target_name(target), spec.key, old_value, 1,
                        line_index + 1, start + 1,
                    ))
                continue
            candidates = _candidate_occurrences(lines, occurrences, target, token)

            if target.line_number is not None:
                expected_index = target.line_number - 1
                if not (0 <= expected_index < len(lines)) or (
                    target.line_contains and target.line_contains not in lines[expected_index]
                ):
                    add_issue(
                        "STRUCTURE_CHANGED",
                        f"固定正文第 {target.line_number} 行与已核对模板不符；已停止自动写入",
                        line=expected_index + 1, token=token, field=spec.key,
                    )
                    continue
                candidates = [
                    occurrence for occurrence in occurrences
                    if occurrence.line_index == expected_index
                ]
            elif target.line_contains and not candidates:
                anchors = [
                    index for index, line in enumerate(lines)
                    if target.line_contains in line and _is_body_line(index, lines)
                    and not (target.exclude_line_contains and target.exclude_line_contains in line)
                    and (not target.require_line_contains or target.require_line_contains in line)
                ]
                if len(anchors) > 1:
                    add_issue(
                        "AMBIGUOUS_TARGET",
                        f"正文定位文字 {target.line_contains!r} 出现 {len(anchors)} 次，无法唯一匹配",
                        line=anchors[1] + 1, token=token, field=spec.key,
                    )
                elif not anchors and target.optional:
                    continue
                elif not anchors and supplied:
                    try:
                        expected_value = display_value(
                            spec, normalized.get(spec.key, ""), target.part,
                        )
                    except FieldValidationError:
                        expected_value = ""
                    already_filled = bool(expected_value) and any(
                        expected_value in line for index, line in enumerate(lines)
                        if _is_body_line(index, lines)
                    )
                    if not already_filled:
                        add_issue(
                            "MISSING_TARGET",
                            f"找不到正文定位文字 {target.line_contains!r}；文书结构可能已变化",
                            token=token, field=spec.key,
                        )
                elif len(anchors) == 1 and supplied:
                    same_line = lines[anchors[0]]
                    same_token = [
                        item for item in occurrences
                        if item.line_index == anchors[0] and item.token == token
                    ]
                    expected_value = display_value(
                        spec, normalized.get(spec.key, ""), target.part,
                    )
                    if target.occurrence is not None and target.occurrence >= len(same_token):
                        # 已完成的文件不再含占位。只有目标值也不在定位行时，
                        # 才说明是结构变化，而不是第二次幂等扫描。
                        if expected_value and expected_value in same_line:
                            continue
                        ordinal = target.occurrence + 1
                        add_issue(
                            "MISSING_TARGET",
                            f"定位行 {target.line_contains!r} 中找不到第 {ordinal} 个 {token!r}，"
                            f"也未见已填值；文书结构或占位数量已变化，未猜测填充",
                            line=anchors[0] + 1, token=token, field=spec.key,
                        )
                continue

            if target.row_label and not candidates:
                try:
                    row = _table_row(lines, target.row_label)
                except WorkbenchMarkdownError as exc:
                    add_issue("AMBIGUOUS_TARGET", str(exc), token=token, field=spec.key)
                    continue
                if row is None and supplied:
                    add_issue(
                        "MISSING_TARGET", f"找不到表格行 {target.row_label!r}",
                        token=token, field=spec.key,
                    )
                continue

            if target.table_header and not candidates:
                cell = _table_data_cell(lines, target.table_header, target.column or "")
                if cell is None and supplied:
                    add_issue(
                        "MISSING_TARGET",
                        f"找不到表格 {target.table_header!r} 的数据列 {target.column!r}",
                        token=token, field=spec.key,
                    )
                continue

            if not candidates:
                continue

            value = display_value(spec, normalized.get(spec.key, ""), target.part)
            if not value:
                for occurrence in candidates:
                    add_issue(
                        "MISSING_VALUE", f"占位 {token!r} 需要字段 {spec.key!r}，但未提供非空值",
                        line=occurrence.line_index + 1, column=occurrence.start + 1,
                        token=occurrence.token, field=spec.key,
                    )
                    occurrence.handled = True
                continue

            # 表格行/指标列替换整个单元格，避免把现有百分号留下形成 0%%。
            cell_span: tuple[int, int] | None = None
            if target.row_label:
                row_index = candidates[0].line_index
                cells = _cell_spans(lines[row_index])
                if len(cells) >= 2:
                    cell_span = (cells[1][0], cells[1][1])
            elif target.table_header:
                cell = _table_data_cell(lines, target.table_header, target.column or "")
                if cell is not None:
                    _, start, end = cell
                    cell_span = (start, end)

            if cell_span is not None:
                line_index = candidates[0].line_index
                start, end = cell_span
                edits[line_index].append(_LineEdit(start, end, value))
                for occurrence in candidates:
                    occurrence.handled = True
                file_plan.replacements.append(Replacement(
                    relative, _body_target_name(target), spec.key, token, len(candidates),
                    line_index + 1, start + 1,
                ))
                continue

            for occurrence in candidates:
                _add_occurrence_edit(
                    file_plan, edits, occurrence, spec, value, _body_target_name(target),
                )


def _is_body_line(index: int, lines: list[str]) -> bool:
    bounds = _front_matter_bounds(lines)
    return bounds is None or index >= bounds[1] + 1


def _candidate_occurrences(
    lines: list[str],
    occurrences: list[_Occurrence],
    target: BodyTarget,
    token: str,
) -> list[_Occurrence]:
    matching = [
        item for item in occurrences
        if item.token == token and _is_body_line(item.line_index, lines)
    ]
    if target.row_label:
        try:
            row = _table_row(lines, target.row_label)
        except WorkbenchMarkdownError:
            return []
        if row is None:
            return []
        row_index = row
        cells = _cell_spans(lines[row_index])
        if len(cells) < 2:
            return []
        start, end = cells[1][0], cells[1][1]
        return [
            item for item in matching
            if item.line_index == row_index and not item.handled
            and item.start >= start and item.end <= end
        ]
    if target.table_header:
        cell = _table_data_cell(lines, target.table_header, target.column or "")
        if cell is None:
            return []
        line_index, start, end = cell
        return [
            item for item in matching
            if item.line_index == line_index and not item.handled
            and item.start >= start and item.end <= end
        ]
    if target.line_contains:
        anchors = [
            index for index, line in enumerate(lines)
            if target.line_contains in line and _is_body_line(index, lines)
            and not (target.exclude_line_contains and target.exclude_line_contains in line)
            and (not target.require_line_contains or target.require_line_contains in line)
        ]
        if len(anchors) != 1:
            return []
        on_line = [item for item in matching if item.line_index == anchors[0]]
        if target.occurrence is not None:
            if target.occurrence >= len(on_line):
                return []
            selected = on_line[target.occurrence]
            return [] if selected.handled else [selected]
        return [item for item in on_line if not item.handled]
    return [item for item in matching if not item.handled]


def _body_target_name(target: BodyTarget) -> str:
    if target.row_label:
        return f"body:row:{target.row_label}"
    if target.table_header:
        return f"body:table:{target.column}"
    if target.line_contains:
        return f"body:line:{target.line_contains}#{target.occurrence or 0}"
    return f"body:alias[{target.alias}]"


def apply_replacement_plan(plan: ReplacementPlan) -> ApplyResult:
    """显式应用 dry-run 计划；写入前再次校验每个文件 SHA-256。

    全部文件先做冲突检查，再逐文件临时写入和 ``os.replace``。这不是跨文件
    事务：若中途 I/O 失败，异常会报告已完成文件，由 Task 3 的恢复日志处理。
    """
    if not plan.ok:
        raise PlanBlockedError(plan.issues)

    changed: list[FilePlan] = []
    unchanged: list[str] = []
    for file_plan in plan.files:
        path = plan.project_dir / file_plan.relative
        try:
            current = path.read_bytes()
        except OSError as exc:
            raise ApplyError(file_plan.relative, f"重新读取失败：{exc}", []) from exc
        if _sha(current) != file_plan.original_sha256:
            raise FileChangedError(file_plan.relative)
        planned_bytes = file_plan.planned_bytes
        if planned_bytes == file_plan.original_bytes:
            unchanged.append(file_plan.relative)
        else:
            changed.append(file_plan)

    completed: list[str] = []
    for file_plan in changed:
        path = plan.project_dir / file_plan.relative
        try:
            _atomic_write(path, file_plan.planned_bytes)
        except OSError as exc:
            raise ApplyError(file_plan.relative, str(exc), completed) from exc
        completed.append(file_plan.relative)

    return ApplyResult(completed, unchanged, plan.total_occurrences)


def _atomic_write(path: Path, data: bytes) -> None:
    directory = path.parent
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=directory,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            mode = path.stat().st_mode
            os.chmod(temporary, mode)
        except OSError:
            pass
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink(missing_ok=True)


def scan_preparation_acceptance(
    project_dir: str | Path,
    *,
    whitelist: list[Mapping[str, Any] | WhitelistEntry] | None = None,
) -> AcceptanceScan:
    """只读验收六份准备文书，并扫描项目卡全部占位及过期状态声明。

    白名单条目必须显式给出 ``file``、``line_text``、``token``，可选 ``line``
    和 ``reason``。匹配是精确整行文本＋token（以及可选行号），不接受全局
    正则或单文件通配，避免把未填字段一并豁免。
    """
    project = Path(project_dir)
    if not project.is_dir():
        raise WorkbenchMarkdownError(f"项目目录不存在或不是目录：{project}")

    entries = _parse_whitelist(whitelist)

    used: set[int] = set()
    issues: list[Issue] = []
    scanned: list[str] = []
    absent: list[str] = []

    def scan_file(relative: str, *, is_card: bool = False) -> None:
        path = project / relative
        if not path.is_file():
            if is_card:
                issues.append(Issue("MISSING_FILE", relative, None, "项目卡不存在"))
            else:
                absent.append(relative)
            return
        try:
            _raw, lines, _newline, _final = _read_lines(path)
        except UnicodeDecodeError as exc:
            raise WorkbenchMarkdownError(f"{relative} 不是可识别的 UTF-8 Markdown：{exc}") from exc
        if not is_card:
            scanned.append(relative)

        for index, line in enumerate(lines):
            line_number = index + 1
            stale_status = is_card and _is_stale_status_line(line)
            if stale_status:
                candidates = [(
                    max(line.find(STALE_STATUS_MARKER), 0),
                    f"{STALE_STATUS_MARKER}…{STALE_STATUS_PHRASE}",
                )]
            else:
                candidates = [
                    (match.start(), match.group(0))
                    for match in PLACEHOLDER_RE.finditer(line)
                ]

            for column, token in candidates:
                matched_indexes = [
                    entry_index for entry_index, entry in enumerate(entries)
                    if entry.matches(relative, line_number, line, token)
                ]
                if matched_indexes:
                    used.update(matched_indexes)
                    continue
                issues.append(Issue(
                    "STALE_STATUS_DECLARATION" if stale_status else "UNRESOLVED_PLACEHOLDER",
                    relative, line_number,
                    "发现过期待补状态声明" if stale_status else "发现未处理的字段占位",
                    column + 1, token,
                    "drill_status_declaration" if stale_status else None,
                ))

    scan_file(CARD_RELATIVE, is_card=True)
    acceptance_order = (
        "item_reference", "implementation_plan", "audit_notice",
        "data_notice", "handover", "commitment",
    )
    for key in acceptance_order:
        scan_file(ACCEPTANCE_DOCUMENT_PATHS[key])

    return AcceptanceScan(
        project_dir=project,
        scanned_files=scanned,
        absent_documents=absent,
        issues=issues,
        whitelisted=[entry for index, entry in enumerate(entries) if index in used],
        unused_whitelist=[entry for index, entry in enumerate(entries) if index not in used],
    )


def main(argv: list[str] | None = None) -> int:
    """命令行 dry-run/apply 入口；值 JSON 必须是字段键到合成/演练值的对象。"""
    import argparse

    parser = argparse.ArgumentParser(description="定向替换准备阶段 Markdown 字段")
    parser.add_argument("--project", required=True, help="已解析的项目目录（不是任意业务根）")
    parser.add_argument("--values-json", required=True, help="UTF-8 JSON 对象文件")
    parser.add_argument("--apply", action="store_true", help="显式写入；缺省只做 dry-run")
    args = parser.parse_args(argv)

    values = json.loads(Path(args.values_json).read_text(encoding="utf-8"))
    if not isinstance(values, dict):
        parser.error("values JSON 顶层必须是对象")
    plan = build_replacement_plan(args.project, values)
    print(plan.format_report())
    if not plan.ok:
        return 2
    if args.apply:
        result = apply_replacement_plan(plan)
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
