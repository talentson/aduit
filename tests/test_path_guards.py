"""`app/services/path_guards.py` 的同步回归测试。

覆盖走查缺陷 #1/#2/#3/#4 的根因修复:
  - `resolve_sync_source`: source_dir 白名单
  - `validate_document_id`: document_id UUID 严校验
  - `validate_project_id_for_path`: project_id 路径穿越防护

纯函数测试,不依赖事件循环、不依赖 DB、不依赖网络,沙盒可跑。
"""
from __future__ import annotations

import uuid

import pytest

from app.core.exceptions import AppError
from app.services.path_guards import (
    allowed_sync_roots,
    resolve_sync_source,
    validate_document_id,
    validate_project_id_for_path,
)

# ─── resolve_sync_source ───

class TestResolveSyncSource:
    def test_empty_string_rejected(self) -> None:
        with pytest.raises(AppError):
            resolve_sync_source("")

    def test_whitespace_only_rejected(self) -> None:
        with pytest.raises(AppError):
            resolve_sync_source("   ")

    def test_non_string_rejected(self) -> None:
        with pytest.raises(AppError):
            resolve_sync_source(None)  # type: ignore[arg-type]

    def test_nonexistent_path_rejected(self) -> None:
        with pytest.raises(AppError):
            resolve_sync_source("/definitely/not/exist/xyzzy-12345")

    def test_file_not_directory_rejected(self, tmp_path: pytest.fixture) -> None:
        f = tmp_path / "afile.txt"
        f.write_text("x", encoding="utf-8")
        with pytest.raises(AppError) as ei:
            resolve_sync_source(str(f))
        assert "必须是目录" in str(ei.value)

    def test_allowed_root_accepted(self) -> None:
        roots = allowed_sync_roots()
        if not roots:
            pytest.skip("白名单根目录都不存在,跳过(沙盒环境)")
        for root in roots:
            resolved = resolve_sync_source(str(root))
            assert resolved == root.resolve()

    def test_subdir_of_allowed_root_accepted(self) -> None:
        roots = allowed_sync_roots()
        if not roots:
            pytest.skip("白名单根目录都不存在,跳过(沙盒环境)")
        root = roots[0]
        sub = root / "subdir_for_test"
        sub.mkdir(exist_ok=True)
        try:
            resolved = resolve_sync_source(str(sub))
            assert resolved == sub.resolve()
        finally:
            sub.rmdir()

    def test_path_outside_whitelist_rejected(self, tmp_path: pytest.fixture) -> None:
        # tmp_path 一定不在白名单内(白名单是仓库子目录)
        with pytest.raises(AppError) as ei:
            resolve_sync_source(str(tmp_path))
        assert "允许的根" in str(ei.value) or "白名单" in str(ei.value)

    def test_dotdot_traversal_rejected(self) -> None:
        # 构造一个明显在白名单外的穿越串
        with pytest.raises(AppError):
            resolve_sync_source("../../../../etc")

    def test_absolute_system_path_rejected(self) -> None:
        # Windows 与 POSIX 都覆盖
        for p in ("C:\\Windows", "C:\\", "/etc", "/"):
            with pytest.raises(AppError):
                resolve_sync_source(p)


# ─── validate_document_id ───

class TestValidateDocumentId:
    def test_valid_uuid_accepted(self) -> None:
        u = uuid.uuid4()
        assert validate_document_id(str(u)) == str(u)

    def test_uppercase_uuid_normalized(self) -> None:
        u = uuid.uuid4()
        assert validate_document_id(str(u).upper()) == str(u)

    def test_braced_uuid_normalized(self) -> None:
        u = uuid.uuid4()
        assert validate_document_id(f"{{{u}}}") == str(u)

    def test_empty_rejected(self) -> None:
        with pytest.raises(AppError):
            validate_document_id("")

    def test_glob_metachar_rejected(self) -> None:
        # 这些都是走查缺陷 #3 的攻击向量
        for bad in ("*", "?", "abc*", "abc[", "abc?", "..", "abc def", "a/b"):
            with pytest.raises(AppError):
                validate_document_id(bad)

    def test_non_uuid_string_rejected(self) -> None:
        for bad in ("not-a-uuid", "12345", "abcdefg", "zzzzzzzz-zzzz-zzzz-zzzz-zzzzzzzzzzzz"):
            with pytest.raises(AppError):
                validate_document_id(bad)

    def test_non_string_rejected(self) -> None:
        with pytest.raises(AppError):
            validate_document_id(None)  # type: ignore[arg-type]
        with pytest.raises(AppError):
            validate_document_id(12345)  # type: ignore[arg-type]


# ─── validate_project_id_for_path ───

class TestValidateProjectIdForPath:
    def test_valid_uuid_accepted(self) -> None:
        u = uuid.uuid4()
        assert validate_project_id_for_path(str(u)) == str(u)

    def test_empty_allowed_when_allow_empty(self) -> None:
        assert validate_project_id_for_path("", allow_empty=True) == ""
        assert validate_project_id_for_path("   ", allow_empty=True) == ""

    def test_empty_rejected_when_not_allow_empty(self) -> None:
        with pytest.raises(AppError):
            validate_project_id_for_path("", allow_empty=False)
        with pytest.raises(AppError):
            validate_project_id_for_path("   ", allow_empty=False)

    def test_path_traversal_rejected(self) -> None:
        # 走查缺陷 #4 的攻击向量
        for bad in (
            "../../../tmp/evil",
            "..\\..\\..\\tmp\\evil",
            "../../etc/passwd",
            "....//....//tmp",
            "/etc",
            "C:\\Windows",
        ):
            with pytest.raises(AppError):
                validate_project_id_for_path(bad)

    def test_non_uuid_rejected(self) -> None:
        for bad in ("not-a-uuid", "12345", "abc def", "a/b"):
            with pytest.raises(AppError):
                validate_project_id_for_path(bad)

    def test_uppercase_normalized(self) -> None:
        u = uuid.uuid4()
        assert validate_project_id_for_path(str(u).upper()) == str(u)

    def test_non_string_rejected(self) -> None:
        with pytest.raises(AppError):
            validate_project_id_for_path(None)  # type: ignore[arg-type]
        with pytest.raises(AppError):
            validate_project_id_for_path(12345)  # type: ignore[arg-type]
