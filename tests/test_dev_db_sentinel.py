"""N71 哨兵自身的常驻用例（Phase 2 Task 6 修复轮 1 工作项 1）。

`tests/conftest.py` 里那条 session autouse 的 `guard_dev_database` 是"测试不许把开发库
当测试库"的结构性防线。防线自己必须是**能红的**：判据（两次指纹的差集）今天被抽成
`_fingerprint_diff()`，本文件就是钉住它的用例 —— 全部在临时目录的小文件上跑，
`data/audit.db` 一个字节都不读不写。

为什么不是只跑一次"人为触发"就算完：那类一次性演示（本任务确实也跑了，输出见
`task-6-fix-1-report.md` 工作项 1）只能证明"装上那天它是能红的"。而这条判据的两次击穿
（N71：`bid_review_artifacts`、`audit_seq_counter`）都是**判据本身烂掉没人发现**那一族，
所以判据得有用例兜着。特别是 `-wal` 的归一口径：修这一版时第一版把"旁路文件出现与否"
也算进差集，结果跑 27 条只读打开开发库的用例就当场假红（`wal=None` → `wal=(0, '')`，
md5/size 全程没动），实测之后才改成"不存在 == 存在但 0 字节"。下面第 1 条钉的就是这个。
"""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import (
    _DEV_DB_PATH_ENV,
    _dev_db_fingerprint,
    _dev_db_path,
    _fingerprint_diff,
)


@pytest.fixture
def target(tmp_path) -> Path:
    """一个"像开发库"的一次性文件（内容随便，哨兵只看字节形状）。"""
    path = tmp_path / "audit.db"
    path.write_bytes(b"page-1" * 100)
    return path


def test_absent_and_empty_wal_fingerprint_identically(target: Path) -> None:
    """光"打开"WAL 库会生成再删掉 `-wal`/`-shm`：不存在与 0 字节必须是同一个指纹值。

    这条是假红防线。第一版把 `-wal` 的存在性算进判据，跑 `tests/test_api.py
    tests/test_e2e_smoke.py tests/test_routing_registry.py`（27 passed，md5 与 size
    没动过）就报了 BREACH —— 那正是"哨兵自己被关掉"的开局，所以这条必须常驻。
    """
    before = _dev_db_fingerprint(target)
    target.with_name(target.name + "-wal").write_bytes(b"")
    after_empty = _dev_db_fingerprint(target)
    assert _fingerprint_diff(before, after_empty) == []

    # 反过来：非空的 -wal 意味着"写了还没 checkpoint 回主文件"，必须算漂移。
    target.with_name(target.name + "-wal").write_bytes(b"un-checkpointed frames")
    after_dirty = _dev_db_fingerprint(target)
    assert _fingerprint_diff(before, after_dirty) == ["wal"], after_dirty["wal"]


def test_a_real_write_shows_up_in_the_diff(target: Path) -> None:
    """补一张空表那种写入（N71 两次的形状）一定落在 size/md5 上，不可能全绿。"""
    before = _dev_db_fingerprint(target)
    target.write_bytes(target.read_bytes() + b"\x00" * 4096)
    after = _dev_db_fingerprint(target)
    diff = _fingerprint_diff(before, after)
    assert "size" in diff and "md5" in diff, diff
    assert after["size"] != before["size"] or after["md5"] != before["md5"]


def test_identical_session_gives_empty_diff(target: Path) -> None:
    """同内容重复取指纹必须完全相等（哨兵的"绿"这一侧也要能测）。"""
    first = _dev_db_fingerprint(target)
    second = _dev_db_fingerprint(target)
    assert _fingerprint_diff(first, second) == []
    assert first["md5"] == second["md5"] and first["wal"] == second["wal"]


def test_default_watch_target_is_the_repo_dev_db(monkeypatch, tmp_path: Path) -> None:
    """默认盯的就是 `data/audit.db`；开关只用于自证，不设就回到仓库根。"""
    monkeypatch.delenv(_DEV_DB_PATH_ENV, raising=False)
    assert _dev_db_path() == Path(__file__).resolve().parent.parent / "data" / "audit.db"
    # 演示开关（红/绿两次真实触发用的就是它，指的是副本，原件不碰）
    knob = tmp_path / "copy-of-dev-db.sqlite"
    monkeypatch.setenv(_DEV_DB_PATH_ENV, str(knob))
    assert _dev_db_path() == knob
