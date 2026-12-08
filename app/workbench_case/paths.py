"""服务器端演练根 allow-list 与案卷目录安全解析。

浏览器只能提交逻辑 ``root_key`` 和固定项目编号，不能提交路径。解析时同时检查
名称形状、目录存在性、直接子目录约束以及 ``resolve()`` 后的根内包含关系，
从而拒绝绝对路径、``..``、符号链接/目录联接逃逸和重复项目目录。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from typing import Any

APPROVED_DRILL_PROJECT_CODE = "2026-101"
ROOT_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
PROJECT_CODE_RE = re.compile(r"^\d{4}-\d{3}$")


class CasePathError(ValueError):
    """案卷路径解析的可预期错误基类。"""

    status_code = 400
    code = "workbench_case_path_invalid"


class RootNotConfiguredError(CasePathError):
    status_code = 404
    code = "workbench_case_root_not_configured"


class ProjectDirectoryNotFoundError(CasePathError):
    status_code = 404
    code = "workbench_project_directory_not_found"


class InvalidProjectPathError(CasePathError):
    """非法编号、路径穿越、重复匹配或链接逃逸。"""


@dataclass(frozen=True)
class ResolvedProjectDirectory:
    root_key: str
    project_code: str
    root: Path
    project_dir: Path
    relative_dir: str


def _root_map(settings: Any) -> dict[str, str]:
    roots = getattr(settings, "workbench_case_roots", {}) or {}
    if not isinstance(roots, dict):
        raise InvalidProjectPathError("工作台根目录配置格式无效")
    return roots


def get_configured_root(settings: Any, root_key: str) -> Path:
    if not isinstance(root_key, str) or not ROOT_KEY_RE.fullmatch(root_key):
        raise InvalidProjectPathError("非法 root_key；只允许服务器配置的逻辑名称")
    raw = _root_map(settings).get(root_key)
    if raw is None or not str(raw).strip():
        raise RootNotConfiguredError("该演练根未在服务器配置中登记")
    try:
        root = Path(str(raw)).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise InvalidProjectPathError("配置的演练根无法解析，请联系管理员") from exc
    if not root.is_dir():
        raise InvalidProjectPathError("配置的演练根不是目录")
    return root


def _is_within(root: Path, candidate: Path) -> bool:
    try:
        candidate.relative_to(root)
        return True
    except ValueError:
        return False


def _validate_project_code(project_code: str) -> None:
    if not isinstance(project_code, str) or not PROJECT_CODE_RE.fullmatch(project_code.strip()):
        raise InvalidProjectPathError("项目编号必须形如 2026-101，不得包含路径")
    if project_code.strip() != APPROVED_DRILL_PROJECT_CODE:
        raise InvalidProjectPathError("本阶段仅允许进入已批准的 2026-101 演练项目")


def resolve_project_directory(
    settings: Any,
    root_key: str,
    project_code: str = APPROVED_DRILL_PROJECT_CODE,
) -> ResolvedProjectDirectory:
    """在允许根的**直接子目录**中查找唯一 ``<project_code>_*`` 目录。"""
    _validate_project_code(project_code)
    code = project_code.strip()
    root = get_configured_root(settings, root_key)
    try:
        candidates = [
            path for path in root.iterdir()
            if path.name.startswith(f"{code}_") and path.is_dir()
        ]
    except OSError as exc:
        raise InvalidProjectPathError("读取演练根目录失败，请检查服务器配置") from exc
    if not candidates:
        raise ProjectDirectoryNotFoundError("演练根中找不到匹配的项目目录")
    if len(candidates) != 1:
        raise InvalidProjectPathError("匹配项目编号的目录不唯一；为避免绑错案卷，已阻止进入")

    candidate = candidates[0]
    # 名称本身由 iterdir 给出，不可能含分隔符；仍显式拒绝任何异常名称。
    if candidate.name in {".", ".."} or "/" in candidate.name or "\\" in candidate.name:
        raise InvalidProjectPathError("非法项目目录名")
    try:
        resolved = candidate.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise InvalidProjectPathError("项目目录无法解析或链接循环") from exc
    if not _is_within(root, resolved) or resolved == root:
        raise InvalidProjectPathError("项目目录经符号链接逃逸出允许根，已拒绝")
    if not resolved.is_dir():
        raise InvalidProjectPathError("项目路径不是目录")
    return ResolvedProjectDirectory(root_key, code, root, resolved, resolved.name)


def resolve_binding_directory(settings: Any, root_key: str, relative_dir: str) -> Path:
    """重新解析已存储的相对目录；不接受绝对路径、父目录或根外链接。"""
    root = get_configured_root(settings, root_key)
    if not isinstance(relative_dir, str) or not relative_dir.strip():
        raise InvalidProjectPathError("绑定缺少项目相对目录")
    # 同时按 POSIX 与 Windows 语法识别绝对路径，避免跨平台配置/库数据绕过。
    posix = Path(relative_dir)
    windows = PureWindowsPath(relative_dir)
    if (
        posix.is_absolute()
        or windows.is_absolute()
        or windows.drive
        or relative_dir.startswith(("/", "\\"))
    ):
        raise InvalidProjectPathError("绑定目录必须是相对目录，不得为绝对路径")
    if "/" in relative_dir or "\\" in relative_dir or relative_dir in {".", ".."}:
        raise InvalidProjectPathError("绑定只允许根目录下的单层项目目录名")
    if "\x00" in relative_dir:
        raise InvalidProjectPathError("绑定目录含非法字符")

    candidate = root / relative_dir
    try:
        resolved = candidate.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise ProjectDirectoryNotFoundError("绑定的项目目录不存在或无法解析") from exc
    if not _is_within(root, resolved) or resolved == root:
        raise InvalidProjectPathError("绑定目录逃逸出允许根，已拒绝")
    if not resolved.is_dir():
        raise InvalidProjectPathError("绑定路径不是目录")
    project_code = relative_dir.split("_", 1)[0]
    same_code: list[Path] = []
    try:
        for candidate_dir in root.iterdir():
            if candidate_dir.name.startswith(f"{project_code}_") and candidate_dir.is_dir():
                same_code.append(candidate_dir)
    except OSError as exc:
        raise InvalidProjectPathError("无法核对同编号项目目录") from exc
    if len(same_code) != 1 or same_code[0].resolve(strict=False) != resolved:
        raise InvalidProjectPathError("同一项目编号存在多个目录或绑定不是唯一目录，已拒绝写入")
    # 项目目录内部的联接/符号链接也不能把准备文书、事项或索引带到根外。
    for relative in ("00_项目信息.md", "02_准备", "事项清单.csv", "索引.md"):
        internal = resolved / relative
        try:
            real = internal.resolve(strict=False)
        except (OSError, RuntimeError) as exc:
            raise InvalidProjectPathError("项目内部路径无法解析") from exc
        if not _is_within(resolved, real):
            raise InvalidProjectPathError(f"项目内部路径 {relative} 链接逃逸，已拒绝")
    shared_system = root / "_系统"
    try:
        system_real = shared_system.resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        raise InvalidProjectPathError("共享系统目录无法解析") from exc
    if not _is_within(root, system_real):
        raise InvalidProjectPathError("共享系统目录链接逃逸，已拒绝")
    return resolved
