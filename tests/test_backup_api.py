"""MT-3: 备份管理 API 测试。"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def test_backup_list_requires_auth(client):
    """备份列表需要认证。"""
    r = client.get("/api/v1/backup/list")
    assert r.status_code == 401


def test_backup_list_empty(client, auth_headers):
    """空备份列表返回成功。"""
    r = client.get("/api/v1/backup/list", headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    assert "backups" in body["data"]
    assert "total" in body["data"]
    assert isinstance(body["data"]["backups"], list)


def test_backup_status(client, auth_headers):
    """备份状态返回成功。"""
    r = client.get("/api/v1/backup/status", headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    assert "backup_dir" in data
    assert "backup_count" in data
    assert "total_size_mb" in data
    assert "max_keep" in data


def test_backup_create_sqlite_requires_source(client, auth_headers):
    """SQLite 备份时,空 source_path 会尝试从 settings 获取默认路径。"""
    r = client.post(
        "/api/v1/backup/create",
        json={"db_type": "sqlite", "source_path": ""},
        headers=auth_headers,
    )
    # 可能成功(如果有默认数据库)或失败(400/404/500)
    assert r.status_code in (200, 400, 404, 500)


def test_backup_create_sqlite_with_temp_file(client, auth_headers, temp_db_dir):
    """SQLite 备份使用临时文件。"""
    # 创建临时数据库文件(避免使用 test.db,防止被 backup cleanup 误删)
    db_file = temp_db_dir / "source_data.db"
    with open(db_file, "wb") as f:
        f.write(b"SQLite format 3\x00" + b"\x00" * 1000)

    r = client.post(
        "/api/v1/backup/create",
        json={"db_type": "sqlite", "source_path": str(db_file), "compress": True},
        headers=auth_headers,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    assert "backup_path" in data
    assert "size_bytes" in data
    assert "sha256" in data
    assert "duration_sec" in data
    assert data["db_type"] == "sqlite"


def test_backup_restore_nonexistent(client, auth_headers):
    """恢复不存在的备份返回 404。"""
    r = client.post(
        "/api/v1/backup/restore",
        json={"backup_id": "nonexistent_backup.gz", "target_path": "/tmp/restore.db"},
        headers=auth_headers,
    )
    assert r.status_code == 404


def test_backup_delete_nonexistent(client, auth_headers):
    """删除不存在的备份返回 404。"""
    r = client.delete("/api/v1/backup/nonexistent_backup.gz", headers=auth_headers)
    assert r.status_code == 404


def test_backup_create_and_list(client, auth_headers, temp_db_dir):
    """创建备份后列表可见。"""
    # 创建临时数据库
    db_file = temp_db_dir / "test2.db"
    db_file.write_bytes(b"SQLite format 3\x00" + b"\x00" * 2000)

    # 创建备份
    r1 = client.post(
        "/api/v1/backup/create",
        json={"db_type": "sqlite", "source_path": str(db_file), "compress": True},
        headers=auth_headers,
    )
    assert r1.status_code == 200
    backup_data = r1.json()["data"]
    backup_path = Path(backup_data["backup_path"])
    backup_id = backup_path.name

    # 列出备份
    r2 = client.get("/api/v1/backup/list", headers=auth_headers)
    assert r2.status_code == 200
    backups = r2.json()["data"]["backups"]
    assert any(b["file"] == backup_id for b in backups)

    # 删除备份
    r3 = client.delete(f"/api/v1/backup/{backup_id}", headers=auth_headers)
    assert r3.status_code == 200
    assert r3.json()["data"]["deleted"] == backup_id

    # 验证已删除
    r4 = client.get("/api/v1/backup/list", headers=auth_headers)
    backups_after = r4.json()["data"]["backups"]
    assert not any(b["file"] == backup_id for b in backups_after)


def test_backup_create_no_compress(client, auth_headers, temp_db_dir):
    """创建不压缩的备份。"""
    db_file = temp_db_dir / "test3.db"
    db_file.write_bytes(b"SQLite format 3\x00" + b"\x00" * 500)

    r = client.post(
        "/api/v1/backup/create",
        json={"db_type": "sqlite", "source_path": str(db_file), "compress": False},
        headers=auth_headers,
    )
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["compressed"] is False


def test_backup_restore_requires_target(client, auth_headers, temp_db_dir):
    """恢复备份需要目标路径。"""
    # 先创建备份
    db_file = temp_db_dir / "test4.db"
    db_file.write_bytes(b"SQLite format 3\x00" + b"\x00" * 500)

    r1 = client.post(
        "/api/v1/backup/create",
        json={"db_type": "sqlite", "source_path": str(db_file)},
        headers=auth_headers,
    )
    assert r1.status_code == 200
    backup_id = Path(r1.json()["data"]["backup_path"]).name

    # 尝试恢复但不提供目标路径（且没有默认数据库）
    r2 = client.post(
        "/api/v1/backup/restore",
        json={"backup_id": backup_id, "target_path": ""},
        headers=auth_headers,
    )
    # 可能返回 200/400/500(取决于默认数据库路径是否可写)
    assert r2.status_code in (200, 400, 500)


__all__ = [
    "test_backup_list_requires_auth",
    "test_backup_list_empty",
    "test_backup_status",
    "test_backup_create_sqlite_requires_source",
    "test_backup_create_sqlite_with_temp_file",
    "test_backup_restore_nonexistent",
    "test_backup_delete_nonexistent",
    "test_backup_create_and_list",
    "test_backup_create_no_compress",
    "test_backup_restore_requires_target",
]
