#!/usr/bin/env python
"""HUSH 的服务生命周期：挑端口、复制 DB、起 uvicorn、等就绪、拆场、核对仓库没被弄脏。

被 `scripts/run_human_journey.py` 与 `frontend/e2e/global-setup.ts`（经 `--serve-only`）**同一份**
复用 —— 出现两套"怎么起服务"就是漂移的开始。

边界（每条都有常驻判据，见 tests/test_hush_server.py）：
  * 服务只连 `data/audit.db` 的一次性**副本**，原件 md5 必须与运行前一致；
  * 环境变量是**白名单**，不是继承 .env：`.env` 今天写着 WORKERS=2，而代码在 SQLite 上拒绝
    workers>1（`app/main.py:300` 实跑抛 RuntimeError），继承过来就必然起不来；
  * 起不来必须抛 ServerLifecycleError（调用方记 BLOCKED），不许裸 TimeoutError 冒到台账装配之前
    —— 那是 N89 已经修过的同族病（判据脚本不许用崩溃表达"缺东西"）。
"""
from __future__ import annotations

import base64
import hashlib
import os
import shutil
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parent.parent
DEV_DB = REPO_ROOT / "data" / "audit.db"
DEV_DB_EXPECTED_MD5 = "2bc291a60a9436c7da458c34fe4b7a7b"   # 2026-10-21 存量库真修后的好值（N71/N74）
READY_PATH = "/api/_health_ping"                            # 最外层无认证探针（app/main.py:386）
READY_TIMEOUT_DEFAULT_S = 90.0
GIT_CONFIG_ENV = {
    "GIT_CONFIG_COUNT": "1",
    "GIT_CONFIG_KEY_0": "safe.directory",
    "GIT_CONFIG_VALUE_0": str(REPO_ROOT),
}
# 白名单：除这些键之外，父进程环境里与配置同名的键一律不带过去。
HUSH_ENV_KEYS = (
    "PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP", "PYTHONIOENCODING",
    "LANG", "LC_ALL", "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "PATHEXT",
)


class ServerLifecycleError(RuntimeError):
    """"这台机器上起不来"的表达 —— 调用方必须记 BLOCKED 并贴日志尾部，不许记 FAIL/绿灯。"""


@dataclass
class ServerHandle:
    base_url: str
    port: int
    db_path: Path
    log_path: Path
    proc: subprocess.Popen[str]


def file_md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def pick_free_port() -> int:
    """绑 0 让 OS 分配，立刻关闭。有并发竞争的可能，所以调用方起服务失败时要如实报，
    不许把"端口被占"读成"产品坏了"。"""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def make_scratch_db(scratch_dir: Path, *, source: Path = DEV_DB) -> Path:
    """复制一份开发库到 scratch_dir，并当场核对原件 md5 没被我们动过。"""
    if not source.exists():
        raise ServerLifecycleError(f"{source} 不存在，拿不到真实形状（未验证，不等于通过）")
    before = file_md5(source)
    scratch_dir.mkdir(parents=True, exist_ok=True)
    dest = scratch_dir / "hush-audit.db"
    shutil.copy2(source, dest)
    for suffix in ("-wal", "-shm"):
        side = Path(str(source) + suffix)
        if side.exists():
            shutil.copy2(side, Path(str(dest) + suffix))   # 副本必须带旁路文件，否则 WAL 里未落盘的写看不见
    after = file_md5(source)
    if after != before:
        raise ServerLifecycleError(f"复制过程中原件 md5 变了：{before} → {after}（这本身就是缺陷）")
    return dest


def build_server_env(
    *, db_path: Path, port: int, admin_password: str, base: dict[str, str] | None = None
) -> dict[str, str]:
    """**白名单**构造子进程环境（父环境只带 HUSH_ENV_KEYS 里的东西）。"""
    src = dict(os.environ if base is None else base)
    env: dict[str, str] = {k: v for k, v in src.items() if k in HUSH_ENV_KEYS}
    env.update(
        {
            "PYTHONIOENCODING": "utf-8",
            "ENV": "development",
            "DEBUG": "false",
            "WORKERS": "1",
            "HOST": "127.0.0.1",
            "PORT": str(port),
            "DATABASE_URL": f"sqlite+aiosqlite:///{db_path.as_posix()}",
            "LLM_PROVIDER": "mock",
            "LLM_AUTO_FALLBACK_TO_MOCK": "false",
            "EMBEDDING_PROVIDER": "hash",
            "DEFAULT_ADMIN_PASSWORD": admin_password,
            # 一次性 SECRET_KEY：不读也不写 data/.secret_key，免得 HUSH 的运行去动仓库里的文件。
            "SECRET_KEY": base64.urlsafe_b64encode(os.urandom(32)).decode("ascii"),
            "UPLOAD_DIR": str(db_path.parent / "uploads"),
            "LOG_DIR": str(db_path.parent / "logs"),
            "CHROMA_PERSIST_DIR": str(db_path.parent / "chroma"),
            **GIT_CONFIG_ENV,
        }
    )
    return env


def build_server_argv(*, port: int, python: str | None = None) -> tuple[str, ...]:
    exe = python or sys.executable
    return (
        exe, "-X", "utf8", "-m", "uvicorn", "app.main:app",
        "--host", "127.0.0.1", "--port", str(port), "--workers", "1", "--log-level", "warning",
    )


def spawn_server(
    *, db_path: Path, port: int, log_path: Path, admin_password: str, python: str | None = None
) -> ServerHandle:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    env = build_server_env(db_path=db_path, port=port, admin_password=admin_password)
    fh = log_path.open("w", encoding="utf-8", newline="\n")
    proc = subprocess.Popen(
        build_server_argv(port=port, python=python),
        cwd=str(REPO_ROOT), env=env, stdout=fh, stderr=subprocess.STDOUT,
    )
    fh.close()  # 句柄已交给子进程；父进程再握着就没法靠关闭来判退出
    return ServerHandle(
        base_url=f"http://127.0.0.1:{port}", port=port, db_path=db_path, log_path=log_path, proc=proc
    )


def wait_ready(handle: ServerHandle, timeout_s: float = READY_TIMEOUT_DEFAULT_S) -> None:
    deadline = time.monotonic() + timeout_s
    last = ""
    while time.monotonic() < deadline:
        if handle.proc.poll() is not None:
            raise ServerLifecycleError(
                f"服务进程提前退出（rc={handle.proc.returncode}）。日志尾部：\n{_tail(handle.log_path)}"
            )
        try:
            resp = httpx.get(f"{handle.base_url}{READY_PATH}", timeout=2.0)
            if resp.status_code == 200:
                return
            last = f"HTTP {resp.status_code}"
        except Exception as exc:  # 未就绪期间的连接错误是预期噪声，最后一并报到异常里
            last = f"{type(exc).__name__}: {exc}"
        time.sleep(0.5)
    raise ServerLifecycleError(
        f"{timeout_s:.0f}s 内 {READY_PATH} 没起来（最后一次：{last}）。日志尾部：\n{_tail(handle.log_path)}"
    )


def _tail(path: Path, lines: int = 12) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        return f"(读不到日志：{exc})"
    return "\n".join(text[-lines:]) if text else "(空日志)"


def shutdown(handle: ServerHandle, grace_s: float = 20.0) -> None:
    """终止 → 超时 kill。必须留下"进程确实没了"的证据。"""
    if handle.proc.poll() is None:
        handle.proc.terminate()
        try:
            handle.proc.wait(timeout=grace_s)
        except subprocess.TimeoutExpired:
            handle.proc.kill()
            handle.proc.wait(timeout=grace_s)
    if handle.proc.poll() is None:  # pragma: no cover - 防御
        raise ServerLifecycleError(f"pid={handle.proc.pid} 没能终止，属残留，必须人工清")


def worktree_snapshot(repo_root: Path = REPO_ROOT) -> list[str]:
    """`git status --porcelain` 的行列表。执行器跑完再取一次比对，用来证明"跑一遍没把仓库弄脏"。"""
    proc = subprocess.run(
        ["git", "-c", f"safe.directory={repo_root}", "status", "--porcelain"],
        cwd=str(repo_root), capture_output=True, text=True, encoding="utf-8", timeout=120,
    )
    if proc.returncode != 0:
        raise ServerLifecycleError(f"git status 失败（rc={proc.returncode}）：{proc.stderr.strip()[:200]}")
    return [ln for ln in proc.stdout.splitlines() if ln.strip()]


def make_scratch_dir(run_id: str) -> Path:
    root = REPO_ROOT / ".superpowers" / "tmp" / f"hush-{run_id}"
    root.mkdir(parents=True, exist_ok=True)
    return root


def remove_scratch_dir(path: Path, timeout_s: float = 15.0) -> None:
    """删掉 scratch 目录。

    实跑（Step 5 探针）定下的形状：Windows 上刚被 terminate 的子进程还要一两秒才放开
    `hush-audit.db-wal/-shm` 的句柄，"删一次不算成就报错"会把正常的拆场误判成残留。
    所以这里是有上限的重试窗口。窗口耗尽仍在 → ServerLifecycleError —— 残留必须响亮，
    否则下一轮会把"上一轮没拆干净"读成"产品坏了"。
    """
    deadline = time.monotonic() + timeout_s
    while True:
        shutil.rmtree(path, ignore_errors=True)
        if not path.exists():
            return
        if time.monotonic() >= deadline:
            raise ServerLifecycleError(f"scratch 目录没删干净：{path}（{timeout_s:.0f}s 重试窗口耗尽）")
        time.sleep(0.25)


def new_admin_password() -> str:
    """一次性口令，只活在子进程环境里：绝不打印、绝不落文件、绝不入库。"""
    return "Hush@" + base64.urlsafe_b64encode(os.urandom(12)).decode("ascii").rstrip("=")
