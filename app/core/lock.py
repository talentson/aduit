"""Round 10 — 文件锁,防止多进程并发启动。

设计要点:
  - 跨平台:用 O_CREAT|O_EXCL 原子创建实现"互斥",而非 msvcrt/fcntl
  - 后台心跳:持锁进程每 5 秒写一次时间戳
  - 僵尸锁自愈:超过 max_age 秒未心跳,自动接管
  - 进程级:锁文件保留 PID + 心跳时间戳
  - 上下文管理器:支持 with 语法
"""
from __future__ import annotations

import os
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.core.logging import get_logger

logger = get_logger("audit.lock")


class LockedError(RuntimeError):
    """文件锁已被占用时抛出。"""


def _is_process_alive(pid: int) -> bool:
    """检查 PID 是否还活着。Windows 用 OpenProcess,POSIX 用 kill(pid, 0)。"""
    if pid <= 0:
        return False
    try:
        if sys.platform == "win32":
            import ctypes
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if handle == 0:
                return False
            try:
                exit_code = ctypes.c_ulong()
                if kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)) == 0:
                    return False
                return exit_code.value == STILL_ACTIVE
            finally:
                kernel32.CloseHandle(handle)
        else:
            import signal
            try:
                os.kill(pid, 0)
                return True
            except (OSError, ProcessLookupError):
                return False
    except Exception:
        return False


class FileLock:
    """跨平台进程文件锁(基于 O_EXCL 原子创建)。

    用法:
        lock = FileLock(Path("./data/.lock"))
        if lock.acquire(timeout=2.0):
            try:
                # 关键区
                ...
            finally:
                lock.release()
        else:
            raise LockedError("另一实例正在运行")
    """

    def __init__(self, path: Path, max_age: float = 30.0, heartbeat: bool = True) -> None:
        self.path = Path(path)
        self.max_age = max_age
        self._heartbeat_enabled = heartbeat
        self._held = False
        self._hb_thread = None

    def _try_takeover_stale(self) -> bool:
        """检测并接管僵尸锁:文件存在但进程已死 / 心跳已超期。"""
        if not self.path.exists():
            return True  # 没人持锁,可用

        try:
            content = self.path.read_text(encoding="utf-8").strip()
            parts = content.split("|")
            pid = int(parts[0]) if parts and parts[0].isdigit() else 0
            last_heartbeat = float(parts[1]) if len(parts) > 1 else 0.0
        except Exception:
            pid = 0
            last_heartbeat = 0.0

        # 1. 进程已死 → 接管
        if pid and not _is_process_alive(pid):
            logger.warning("检测到僵尸锁(进程 %d 已死),自动接管: %s", pid, self.path)
            try:
                self.path.unlink(missing_ok=True)
            except Exception:
                pass
            return True

        # 2. 心跳超期 → 接管
        if last_heartbeat and (time.time() - last_heartbeat) > self.max_age:
            logger.warning("检测到僵尸锁(心跳超时 %.1fs),自动接管: %s", self.max_age, self.path)
            try:
                self.path.unlink(missing_ok=True)
            except Exception:
                pass
            return True

        return False  # 锁仍有效

    def _write_lock_meta(self) -> None:
        """写入 PID + 心跳时间戳。"""
        try:
            self.path.write_text(
                f"{os.getpid()}|{time.time():.3f}\n",
                encoding="utf-8",
            )
        except Exception as e:
            logger.debug("写锁元数据失败: %s", e)

    def _start_heartbeat(self) -> None:
        """启动后台心跳线程,每 5 秒刷一次时间戳。"""
        if not self._heartbeat_enabled:
            return
        import threading

        def _hb_loop() -> None:
            while self._held:
                try:
                    self._write_lock_meta()
                except Exception:
                    pass
                time.sleep(5.0)

        self._hb_thread = threading.Thread(target=_hb_loop, daemon=True, name="file-lock-hb")
        self._hb_thread.start()

    def acquire(self, timeout: float = 0.0) -> bool:
        """尝试获取锁。

        Args:
            timeout: 等待秒数,0 = 立即返回
        """
        # 1. 确保目录存在
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass

        deadline = time.time() + timeout

        while True:
            # 先清理僵尸锁
            self._try_takeover_stale()

            # 原子创建:成功就拿到锁
            try:
                fd = os.open(
                    str(self.path),
                    os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                    0o644,
                )
                os.close(fd)
                self._write_lock_meta()
                self._held = True
                self._start_heartbeat()
                logger.info("文件锁已获取: %s (pid=%d)", self.path, os.getpid())
                return True
            except FileExistsError:
                # 锁被占用
                if time.time() >= deadline:
                    return False
                time.sleep(0.2)
            except Exception as e:
                logger.warning("获取锁失败: %s", e)
                return False

    def release(self) -> None:
        """释放锁。"""
        if not self._held:
            return
        self._held = False
        try:
            if self.path.exists():
                # 只删自己持有的锁
                try:
                    content = self.path.read_text(encoding="utf-8").strip()
                    parts = content.split("|")
                    if parts and parts[0].isdigit() and int(parts[0]) == os.getpid():
                        self.path.unlink(missing_ok=True)
                except Exception:
                    self.path.unlink(missing_ok=True)
        except Exception as e:
            logger.debug("释放锁失败: %s", e)
        logger.info("文件锁已释放: %s", self.path)

    def __enter__(self) -> "FileLock":
        if not self.acquire(timeout=5.0):
            raise LockedError(f"无法获取文件锁: {self.path}")
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.release()

    def __del__(self) -> None:
        if self._held:
            try:
                self.release()
            except Exception:
                pass


@contextmanager
def acquire_or_raise(path: Path, timeout: float = 5.0) -> Iterator[FileLock]:
    """上下文管理器版本,失败时直接抛 LockedError。"""
    lock = FileLock(path)
    try:
        if not lock.acquire(timeout=timeout):
            raise LockedError(f"无法获取文件锁(超时 {timeout}s): {path}")
        yield lock
    finally:
        lock.release()


def is_lock_held(path: Path, max_age: float = 30.0) -> bool:
    """非破坏性探测:锁文件是否存在且未过期。"""
    p = Path(path)
    if not p.exists():
        return False
    try:
        content = p.read_text(encoding="utf-8").strip()
        parts = content.split("|")
        if parts and parts[0].isdigit():
            pid = int(parts[0])
            if not _is_process_alive(pid):
                return False
        if len(parts) > 1:
            ts = float(parts[1])
            if (time.time() - ts) > max_age:
                return False
        return True
    except Exception:
        return False


__all__ = [
    "FileLock",
    "LockedError",
    "acquire_or_raise",
    "is_lock_held",
]
