"""Round 10 测试 - 文件锁跨进程行为。"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest

# 把项目根目录加入 path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.lock import FileLock, LockedError, acquire_or_raise, is_lock_held


def test_basic_acquire_release(tmp_path: Path) -> None:
    """基本获取/释放。"""
    lock_path = tmp_path / "test.lock"
    lock = FileLock(lock_path, heartbeat=False)
    assert lock.acquire(timeout=1.0) is True
    assert lock_path.exists()
    lock.release()
    # 释放后 held 应清零
    assert lock._held is False


def test_double_lock_same_process(tmp_path: Path) -> None:
    """同一进程内连续两次 lock 互不冲突(第二个必须失败)。"""
    lock_path = tmp_path / "double.lock"
    a = FileLock(lock_path, heartbeat=False)
    b = FileLock(lock_path, heartbeat=False)
    assert a.acquire(timeout=0.5) is True
    # 第二个会失败(O_EXCL 文件已存在)
    assert b.acquire(timeout=0.5) is False
    a.release()
    # 释放后第二个能拿到
    assert b.acquire(timeout=0.5) is True
    b.release()


def test_stale_lock_self_heal(tmp_path: Path) -> None:
    """僵尸锁(进程已死)会被新进程接管。"""
    lock_path = tmp_path / "stale.lock"
    # 写一个不存在的 PID + 1 小时前的时间戳
    old_ts = time.time() - 3600
    lock_path.write_text(f"99999999|{old_ts}\n", encoding="utf-8")

    lock = FileLock(lock_path, max_age=10.0, heartbeat=False)
    # 进程 99999999 不存在,应当自愈后拿到
    assert lock.acquire(timeout=0.5) is True
    lock.release()


def test_context_manager(tmp_path: Path) -> None:
    """with 语法应当自动释放。"""
    lock_path = tmp_path / "ctx.lock"
    with FileLock(lock_path, heartbeat=False) as lock:
        assert lock._held is True
    assert lock._held is False


def test_acquire_or_raise_raises(tmp_path: Path) -> None:
    """acquire_or_raise 在持锁时应当抛 LockedError。"""
    lock_path = tmp_path / "raise.lock"
    a = FileLock(lock_path, heartbeat=False)
    assert a.acquire(timeout=0.5) is True
    try:
        with pytest.raises(LockedError):
            with acquire_or_raise(lock_path, timeout=0.3):
                pass
    finally:
        a.release()


def test_is_lock_held(tmp_path: Path) -> None:
    """is_lock_held 应能识别锁文件。"""
    lock_path = tmp_path / "held.lock"
    assert is_lock_held(lock_path) is False
    lock_path.write_text(f"{os.getpid()}|{time.time()}\n", encoding="utf-8")
    assert is_lock_held(lock_path) is True
    # 僵尸锁(进程已死)应被识别为未持锁
    lock_path.write_text(f"99999999|{time.time()}\n", encoding="utf-8")
    assert is_lock_held(lock_path) is False


def test_concurrent_process_blocks() -> None:
    """子进程持锁,父进程应当获取失败。"""
    import subprocess

    lock_path = Path("./data/test_concurrent.lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    # 清理可能残留
    if lock_path.exists():
        lock_path.unlink(missing_ok=True)

    # 启动子进程持锁 1.5 秒(无心跳,避免后台线程被自动 kill)
    code = f"""
import time
from pathlib import Path
from app.core.lock import FileLock
lock = FileLock(Path(r'{lock_path}'), heartbeat=False)
assert lock.acquire(timeout=1.0)
time.sleep(1.5)
lock.release()
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path.cwd())
    proc = subprocess.Popen(
        [sys.executable, "-c", code],
        env=env,
        cwd=str(Path.cwd()),
    )
    # 等子进程拿到锁(轮询锁文件,最多 15 秒,避免进程启动竞态)
    deadline = time.time() + 15.0
    while time.time() < deadline:
        if is_lock_held(lock_path):
            break
        time.sleep(0.2)
    assert is_lock_held(lock_path), "子进程 15s 内未取得锁(启动过慢)"

    # 父进程尝试,应当失败(timeout=0.3)
    parent_lock = FileLock(lock_path, heartbeat=False)
    try:
        result = parent_lock.acquire(timeout=0.3)
        assert result is False, "子进程持锁,父进程不应能获取"
    finally:
        proc.wait(timeout=5.0)
        if lock_path.exists():
            lock_path.unlink(missing_ok=True)
