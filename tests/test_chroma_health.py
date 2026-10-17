"""Chroma 健康自检 + 修复 (R26) 单元测试。

覆盖:
  - 正常情况: 目录不存在 → 通过
  - schema 完整: 通过
  - schema 损坏: 修复后通过
  - 生产模式: 不自动修复,返回 False
"""
from __future__ import annotations

import sqlite3
import tempfile
from pathlib import Path

import pytest

from app.core.chroma_health import (
    auto_repair_if_needed,
    check_chroma_integrity,
    reset_chroma,
)


@pytest.fixture
def temp_chroma_dir():
    """临时 chroma 目录。"""
    with tempfile.TemporaryDirectory(prefix="chroma_test_") as d:
        yield Path(d)


def test_check_chroma_integrity_missing_dir(temp_chroma_dir: Path):
    """目录不存在 → 通过(无需修复)。"""
    ok, msg = check_chroma_integrity(temp_chroma_dir)
    assert ok is True
    assert "无需修复" in msg or "空" in msg


def test_check_chroma_integrity_intact(temp_chroma_dir: Path):
    """完整 schema → 通过。"""
    # 模拟 chroma 完整数据库(与当前安装的 chromadb 0.4.x 期望一致: 需要 topic 列)
    db_path = temp_chroma_dir / "chroma.sqlite3"
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        "CREATE TABLE collections (id TEXT PRIMARY KEY, name TEXT, topic TEXT, dimension INTEGER, metadata TEXT)"
    )
    conn.execute(
        "CREATE TABLE embeddings (id TEXT PRIMARY KEY, embedding BLOB)"
    )
    conn.commit()
    conn.close()
    ok, msg = check_chroma_integrity(temp_chroma_dir)
    assert ok is True
    assert "完整" in msg


def test_check_chroma_integrity_corrupted(temp_chroma_dir: Path):
    """缺列 → 不通过。"""
    db_path = temp_chroma_dir / "chroma.sqlite3"
    conn = sqlite3.connect(str(db_path))
    # 故意缺 dimension 和 metadata 列
    conn.execute("CREATE TABLE collections (id TEXT PRIMARY KEY, name TEXT)")
    conn.commit()
    conn.close()
    ok, msg = check_chroma_integrity(temp_chroma_dir)
    assert ok is False
    assert "缺少列" in msg


def test_check_chroma_integrity_version_mismatch(temp_chroma_dir: Path):
    """chromadb 0.4.x 环境下库无 topic 列(0.5+ 创建) → 版本错配检测。"""
    from app.core.chroma_health import _chromadb_needs_topic

    db_path = temp_chroma_dir / "chroma.sqlite3"
    conn = sqlite3.connect(str(db_path))
    # 0.5+ 风格 schema: 无 topic 列,但必需列齐全
    conn.execute(
        "CREATE TABLE collections (id TEXT PRIMARY KEY, name TEXT, dimension INTEGER)"
    )
    conn.commit()
    conn.close()
    ok, msg = check_chroma_integrity(temp_chroma_dir)
    if _chromadb_needs_topic():  # 当前安装 0.4.x → 必须报错配
        assert ok is False
        assert "版本错配" in msg
    else:  # 未来升级到 0.5+ → 此 schema 合法
        assert ok is True


def test_reset_chroma_backup(temp_chroma_dir: Path):
    """reset 时备份到 .bak-xxx(放在父目录,因 shutil.move 不能移到自身子目录)。"""
    db_path = temp_chroma_dir / "chroma.sqlite3"
    db_path.write_text("test")
    assert db_path.exists()

    result = reset_chroma(temp_chroma_dir, backup=True)
    assert result is True
    # 原文件被备份(到父目录,带 .bak- 时间戳后缀)
    bak_files = list(temp_chroma_dir.parent.glob(f"{temp_chroma_dir.name}.bak-*"))
    assert len(bak_files) == 1, f"expected 1 backup, got {bak_files}"
    # 原目录被重建为空
    assert temp_chroma_dir.exists()
    assert not db_path.exists() or db_path.stat().st_size == 0


def test_auto_repair_dev_mode(temp_chroma_dir: Path):
    """开发模式自动修复。"""
    db_path = temp_chroma_dir / "chroma.sqlite3"
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE collections (id TEXT PRIMARY KEY, name TEXT)")
    conn.commit()
    conn.close()

    result = auto_repair_if_needed(temp_chroma_dir, env="development", debug=True)
    assert result is True
    # 修复后目录已重建
    assert not (temp_chroma_dir / "chroma.sqlite3").exists() or \
        (temp_chroma_dir / "chroma.sqlite3").stat().st_size == 0


def test_auto_repair_production_mode_no_fix(temp_chroma_dir: Path):
    """生产模式不修复,返回 False。"""
    db_path = temp_chroma_dir / "chroma.sqlite3"
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE collections (id TEXT PRIMARY KEY, name TEXT)")
    conn.commit()
    conn.close()

    result = auto_repair_if_needed(temp_chroma_dir, env="production", debug=False)
    assert result is False
    # 文件未被删除
    assert db_path.exists()
