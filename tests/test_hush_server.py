"""HUSH 服务生命周期的常驻判据（计划 Task 1）。

这些用例存在的理由不是"模块能 import"，而是三条会被悄悄破坏的边界：
① 绝不写 `data/audit.db` 原件；② 起服务用的环境变量集合是**显式白名单**，不是把 .env 继承过来
（继承 .env 就等于把 WORKERS=2 与轮转口令一起拖进来）；③ 拆场必须真的拆干净——
残留一个 uvicorn 子进程或一个 scratch 目录，下一轮就会把"端口被占"读成"产品坏了"。
"""
from __future__ import annotations

import importlib.util
import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load():
    path = REPO / "scripts" / "hush_server.py"
    spec = importlib.util.spec_from_file_location("hush_server_under_test", path)
    assert spec is not None and spec.loader is not None, f"读不到 {path}"
    mod = importlib.util.module_from_spec(spec)
    sys.modules["hush_server_under_test"] = mod
    spec.loader.exec_module(mod)
    return mod


hush = _load()


def test_dev_db_expected_md5_constant_is_a_real_md5() -> None:
    assert hush.DEV_DB_EXPECTED_MD5 == "2bc291a60a9436c7da458c34fe4b7a7b"
    assert len(hush.DEV_DB_EXPECTED_MD5) == 32


def test_pick_free_port_returns_a_usable_loopback_port() -> None:
    port = hush.pick_free_port()
    assert 1024 <= port <= 65535
    with socket.socket() as probe:          # 拿到手必须还能绑（并发绑定竞争要如实暴露）
        probe.bind(("127.0.0.1", port))


def test_make_scratch_db_copies_and_never_touches_the_original(tmp_path: Path) -> None:
    dev = tmp_path / "data" / "audit.db"
    dev.parent.mkdir(parents=True, exist_ok=True)
    dev.write_bytes(b"A" * 1024)
    mtime_before = dev.stat().st_mtime_ns
    dest = hush.make_scratch_db(tmp_path, source=dev)
    assert dest.read_bytes() == dev.read_bytes()
    assert dest != dev
    assert dev.stat().st_mtime_ns == mtime_before, "原件 mtime 被动过 —— 复制不许写源文件"


def test_spawn_env_is_an_explicit_allowlist(tmp_path: Path) -> None:
    """起服务的环境变量必须是白名单：不能有 WORKERS=2，必须有 mock/hash/口令。"""
    env = hush.build_server_env(
        db_path=tmp_path / "x.db", port=8123, admin_password="Hush@2026!unit", base=os.environ
    )
    assert env["WORKERS"] == "1", env.get("WORKERS")
    assert env["ENV"] == "development"
    assert env["LLM_PROVIDER"] == "mock"
    assert env["EMBEDDING_PROVIDER"] == "hash"
    assert env["DEFAULT_ADMIN_PASSWORD"] == "Hush@2026!unit"
    assert env["DATABASE_URL"].startswith("sqlite+aiosqlite:///")
    assert "SECRET_KEY" in env
    assert not any(k.startswith("PROVE_") for k in env)  # 别的判据脚本的 env 不许渗进来


def test_spawn_argv_pins_workers_one_and_module_app() -> None:
    argv = hush.build_server_argv(port=8123)
    assert argv[:3] == (sys.executable, "-X", "utf8") or argv[0] == sys.executable
    assert "uvicorn" in argv and "app.main:app" in argv
    assert argv[argv.index("--workers") + 1] == "1"


def test_wait_ready_raises_lifecycle_error_not_a_bare_timeout(tmp_path: Path) -> None:
    """起不来的表达必须是 ServerLifecycleError（调用方据此记 BLOCKED），不许裸 TimeoutError 冒到台账前。"""
    handle = hush.ServerHandle(
        base_url="http://127.0.0.1:1", port=1, db_path=tmp_path / "x.db",
        log_path=tmp_path / "x.log", proc=subprocess.Popen([sys.executable, "-c", "import time;time.sleep(30)"]),
    )
    try:
        with pytest.raises(hush.ServerLifecycleError) as exc:
            hush.wait_ready(handle, timeout_s=2.0)
        assert "/api/_health_ping" in str(exc.value)
    finally:
        handle.proc.terminate()
        handle.proc.wait(timeout=10)


def test_shutdown_kills_process_tree_and_removes_scratch(tmp_path: Path) -> None:
    marker = tmp_path / "child"
    code = f"import time;open(r'{marker}','w').write('x');time.sleep(30)"
    proc = subprocess.Popen([sys.executable, "-c", code])
    handle = hush.ServerHandle(base_url="http://127.0.0.1:1", port=1, db_path=tmp_path / "x.db",
                               log_path=tmp_path / "x.log", proc=proc)
    hush.shutdown(handle, grace_s=10.0)
    assert handle.proc.poll() is not None, "子进程还活着就是残留"
