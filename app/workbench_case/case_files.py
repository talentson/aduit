"""案卷内受控文件路径解析；不读取项目根之外或指定目录之外的文件。"""
from __future__ import annotations

import re
from pathlib import Path, PurePosixPath, PureWindowsPath

ID_SPLIT_RE = re.compile(r"[,，;；、\s]+")


class UnsafeCasePath(ValueError):
    """绝对路径、父目录、跨目录或链接逃逸。"""


class CaseFileNotFound(FileNotFoundError):
    """受控路径下没有文件。"""


def split_ids(value: object) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for part in ID_SPLIT_RE.split(str(value or "").strip()):
        item = part.strip()
        if item and item not in seen:
            seen.add(item)
            result.append(item)
    return result


def logical_relative(raw: str) -> str:
    if not isinstance(raw, str) or not raw.strip() or "\x00" in raw:
        raise UnsafeCasePath("缺少合法的项目内相对路径")
    normalized = raw.strip().replace("\\", "/")
    posix = PurePosixPath(normalized)
    windows = PureWindowsPath(raw.strip())
    if (
        posix.is_absolute()
        or windows.is_absolute()
        or windows.drive
        or normalized.startswith("/")
        or ".." in posix.parts
    ):
        raise UnsafeCasePath("非法项目内相对路径")
    return posix.as_posix()


def is_within(base: Path, candidate: Path) -> bool:
    try:
        candidate.relative_to(base)
        return True
    except ValueError:
        return False


def resolve_in_project(project_dir: Path, relative: str) -> tuple[Path, Path, Path]:
    relative = logical_relative(relative)
    project_real = project_dir.resolve(strict=True)
    candidate = project_dir / relative
    resolved = candidate.resolve(strict=False)
    if not is_within(project_real, resolved):
        raise UnsafeCasePath("路径经链接逃逸出当前项目")
    return candidate, resolved, project_real
