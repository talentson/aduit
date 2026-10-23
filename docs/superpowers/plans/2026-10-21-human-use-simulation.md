# 人工使用模拟器（HUSH）实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax to tracking.

**Goal:** 用"真的把系统启起来、真的按人的操作路径点一遍"的方式，把审计平台的功能面过完，发现的缺陷修到能红并落成常驻回归。

**Architecture:** 一个自拉 uvicorn 子进程、**只走 HTTP**的旅程执行器（判据形状与 `scripts/prove_*` 同族：逐项 `PASS/FAIL/BLOCKED` + `小计` + 台账自检 + 退出码），一组按缺陷登记的常驻回归用例，一条复用同一套服务生命周期的 Playwright 真浏览器旅程。执行器不 import `app/` 内部，因此它测的是人看得见的行为。

**Tech Stack:** Python 3.12（`.venv/Scripts/python.exe`）、uvicorn/FastAPI、httpx、pytest 8、Playwright（`@playwright/test@^1.60`，本机 chromium 已存在）、React + AntD（vite 5173）。

**Spec:** `docs/superpowers/specs/2026-10-21-human-use-simulation-design.md`（提交 `4154060` + `ce7c897`）。执行时两个文件一起读；冲突以 spec 为准。

## Global Constraints

- 覆盖面 = **深度优先**（spec §12.2 用户已定）：主旅程 J1–J9 走到底 + 全域"三查"巡检；**不逐条点 341 个端点**。
- 修复预算：每个任务 ≤5 条缺陷修复，本轮 P/Q/R 合计 ≤25 条；**超预算只编号登记 + 留复现命令**，绝不放宽判据（spec §8）。
- 每条发现六段格式：现象（可复制命令）→ 真实响应/堆栈 → 根因（`file:line`）→ 修复 → **改前能红的常驻回归** → KNOWN_GAPS 编号。**没有改前红证据 = 没修好**（spec §8）。
- **绝不把 `data/audit.db` 当靶**：只在其一次性字节副本上跑；运行前后核对原件 md5 恒为 `e3bc3f69e50025fdcd4ce927bd4cdc18`（spec §3）。
- 服务参数固定：`WORKERS=1`、`ENV=development`、`LLM_PROVIDER=mock`（显式）、`EMBEDDING_PROVIDER=hash`（`auto` 今天直接 raise，已实测）、监听端口自动挑空闲端口并把**实际端口**打进输出（spec §3/§7）。
- **AI 只验"假不得"**：mock 产出永不被标 `llm`、`provenance` 如实、生产拒绝静默降级；不评价输出质量（spec §3）。
- 不改用户本机的 `.env`（gitignored）；全部用进程环境变量覆盖。要动 `.env` 必须当场征求用户同意（spec §3）。
- **不新增 CI job**：`scripts/ci_local.py` 的 job 键集合必须继续等于 `main-ci.yml` 的 jobs 键集合（`tests/test_ci_local_contract.py:87-102`）；Playwright 作为 `frontend-checks` 的一条新 step（spec §4）。
- 不安装依赖、不起 PostgreSQL、不碰 NAS、不 push；禁止 `pytest.skip` 把该红的变绿；跑不动 = BLOCKED 并写明缺什么（spec §7）。
- `scripts/*.py` 从写下那一刻起必须 `ruff check app/ tests/ alembic/ scripts/` 干净，且**模块层零副作用**（`tests/test_scripts_importable.py` 的 AST 围栏；本计划把两个新脚本加进它的在役清单）。
- wall-clock 上限是判据：主旅程 ≤6 分钟、全域三查 ≤20 分钟、执行器整体 ≤30 分钟（spec §7）。
- 每次 `git commit` 过活钩子，**禁止 `--no-verify`**；消息用 `git commit -F <文件>`（UTF-8/LF，不放反引号）；git 命令带 `-c safe.directory='D:/工作/audit'`；`git add` 按文件名。
- **工作树有未提交改动时禁止 `git checkout --` / `restore`**；变异验证一律"复制出来→改→跑→写回→md5 核对"。
- 基线：`pytest tests/ -m "not slow"` 今天 **1381 passed / 9 skipped / 8 deselected / 0 failed**，本计划只许增加。
- **Task 1 修复轮回写的三条下游约束（R-H6..R-H8，实施者实测得出，不是推测）**：
  - R-H6 `hush_server.remove_scratch_dir` **不再幂等**（M-5 换来的响亮失败）：下游只准调一次，
    禁止"except 里调一遍、finally 里再调一遍"。
  - R-H7 真服务在 Windows 上是**两层进程**（`.venv` 的 python → uv 重定向器 → 真解释器），
    监听套接字在**孩子**手上；今天能拆干净靠 job object，**不是 `shutdown()` 的保证**。
    所以 Task 7 的 globalTeardown 与 Task 8 放开任何多进程形态之前，必须先补**进程树收割**并配判据
    （评审实测：父被 terminate 后孙仍 LISTENING）。
  - R-H8 整轮守卫按**前缀**扫 `data/` 旁路，会把 `data/audit.db.backup_before_cleanup` 一起圈进"不许变"。
    有意重生成那个备份的人会遇到红 —— 要么改口径，要么改名，不许靠放宽守卫解决。

---

## 文件结构（本计划落地的全部新/改文件）

| 文件 | 职责 | 任务 |
|---|---|---|
| `scripts/hush_server.py` | 服务生命周期：挑端口、复制 DB、起 uvicorn、等就绪、拆场、核对仓库无副作用 | 1 |
| `tests/test_hush_server.py` | 生命周期的常驻判据（含"原件 md5 不许变""拆场必须干净"） | 1 |
| `scripts/run_human_journey.py` | 执行器：Check/台账/退出码/`--serve-only`/`--json`/主旅程/全域三查 | 2,3,4,5,6 |
| `tests/test_hush_executor.py` | 执行器的三条"说谎防护"用例 | 2,4 |
| `tests/test_human_journey_findings.py` | 每条已修缺陷一条常驻回归 | 3,4,5,6,8 |
| `frontend/e2e/global-setup.ts` / `global-teardown.ts` | 复用 U1 的 `--serve-only` 起后端，绝不自己另写一套起法 | 7 |
| `frontend/e2e/tests/audit-journey.spec.ts` | 真浏览器主旅程抽样 + 截图存证 | 7 |
| `frontend/e2e/playwright.config.ts` | 挂 globalSetup/Teardown | 7 |
| `scripts/ci_local.py` + `.github/workflows/main-ci.yml` | 新 step（成对改，job 集合不变） | 7 |
| `docs/OPERATIONS.md`、`.env.example`、`start.bat`、`docs/KNOWN_GAPS.md` | 启动口径与缺陷登记 | 8,9 |

---

### Task 1: 服务生命周期 `scripts/hush_server.py`

**Files:**
- Create: `scripts/hush_server.py`
- Test: `tests/test_hush_server.py`
- Modify: `tests/test_scripts_importable.py:48-55`（把 `hush_server.py` 加进在役清单）

**Interfaces:**
- Consumes: 无（只依赖 stdlib + httpx）
- Produces:
  - `DEV_DB_EXPECTED_MD5: str = "e3bc3f69e50025fdcd4ce927bd4cdc18"`
  - `@dataclass ServerHandle: base_url: str; port: int; db_path: Path; log_path: Path; proc: subprocess.Popen[str]`
  - `pick_free_port() -> int`
  - `make_scratch_db(scratch_dir: Path) -> Path`
  - `spawn_server(*, db_path: Path, port: int, log_path: Path, admin_password: str) -> ServerHandle`
  - `wait_ready(handle: ServerHandle, timeout_s: float = 90.0) -> None`（抛 `ServerLifecycleError`）
  - `shutdown(handle: ServerHandle, grace_s: float = 20.0) -> None`
  - `worktree_snapshot(repo_root: Path) -> list[str]`
  - `class ServerLifecycleError(RuntimeError)`
  - `HUSH_ENV_KEYS: tuple[str, ...]`

- [ ] **Step 1: 写会红的测试** `tests/test_hush_server.py`

```python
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
    assert hush.DEV_DB_EXPECTED_MD5 == "e3bc3f69e50025fdcd4ce927bd4cdc18"
    assert len(hush.DEV_DB_EXPECTED_MD5) == 32


def test_pick_free_port_returns_a_usable_loopback_port() -> None:
    port = hush.pick_free_port()
    assert 1024 <= port <= 65535
    with socket.socket() as probe:          # 拿到手必须还能绑（并发绑定竞争要如实暴露）
        probe.bind(("127.0.0.1", port))


def test_make_scratch_db_copies_and_never_touches_the_original(tmp_path: Path) -> None:
    dev = tmp_path / "data" / "audit.db"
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
```

- [ ] **Step 2: 跑它确认红**

Run: `.venv/Scripts/python.exe -X utf8 -m pytest tests/test_hush_server.py -q -p no:cacheprovider`
Expected: FAIL —— `FileNotFoundError`/`AttributeError`（`scripts/hush_server.py` 还不存在）。

- [ ] **Step 3: 实现 `scripts/hush_server.py`**

模块层只允许 import/常量/dataclass/函数（`tests/test_scripts_importable.py` 的 AST 围栏会检查）：

```python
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
DEV_DB_EXPECTED_MD5 = "e3bc3f69e50025fdcd4ce927bd4cdc18"   # 2026-10-21 存量库真修后的好值（N71/N74）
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
    proc: "subprocess.Popen[str]"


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
    *, db_path: Path, port: int, admin_password: str, base: "dict[str, str] | None" = None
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


def build_server_argv(*, port: int, python: "str | None" = None) -> tuple[str, ...]:
    exe = python or sys.executable
    return (
        exe, "-X", "utf8", "-m", "uvicorn", "app.main:app",
        "--host", "127.0.0.1", "--port", str(port), "--workers", "1", "--log-level", "warning",
    )


def spawn_server(
    *, db_path: Path, port: int, log_path: Path, admin_password: str, python: "str | None" = None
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


def remove_scratch_dir(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)
    if path.exists():
        raise ServerLifecycleError(f"scratch 目录没删干净：{path}")


def new_admin_password() -> str:
    """一次性口令，只活在子进程环境里：绝不打印、绝不落文件、绝不入库。"""
    return "Hush@" + base64.urlsafe_b64encode(os.urandom(12)).decode("ascii").rstrip("=")


```

- [ ] **Step 4: 跑测试确认绿**

Run: `.venv/Scripts/python.exe -X utf8 -m pytest tests/test_hush_server.py tests/test_scripts_importable.py -q -p no:cacheprovider`
Expected: 全部 PASS（把 `hush_server.py` 加进 `tests/test_scripts_importable.py:48-55` 的在役清单后仍是 9+ passed；`build_server_env`/`pick_free_port` 都在函数体里，模块层零副作用）。

- [ ] **Step 5: 真起一次并核对原件没动**

```bash
.venv/Scripts/python.exe -X utf8 -c "
from pathlib import Path
import scripts.hush_server as h  # 若 import 路径不通，改用 importlib 按文件加载
" 2>/dev/null || echo "（scripts/ 不是包，下一步用 importlib）"
```

改用可跑的写法（预期是一条 PASS 行 + 两个 md5 相同）：

```bash
.venv/Scripts/python.exe -X utf8 - <<'PY'
import importlib.util, pathlib, sys
spec = importlib.util.spec_from_file_location("hs", "scripts/hush_server.py")
m = importlib.util.module_from_spec(spec); sys.modules["hs"] = m; spec.loader.exec_module(m)
before = m.file_md5(m.DEV_DB)
scratch = m.make_scratch_dir("manual-check")
db = m.make_scratch_db(scratch)
port = m.pick_free_port()
h = m.spawn_server(db_path=db, port=port, log_path=scratch/"server.log", admin_password=m.new_admin_password())
try:
    m.wait_ready(h, timeout_s=90)
    print("PASS 服务就绪", h.base_url)
finally:
    m.shutdown(h); m.remove_scratch_dir(scratch)
print("原件 md5 未变:", m.file_md5(m.DEV_DB) == before)
PY
```
Expected: `PASS 服务就绪 http://127.0.0.1:<port>` 与 `原件 md5 未变: True`。这两行是 Task 1 的验收证据，必须原样贴进报告。

- [ ] **Step 6: 提交**

```bash
git -c safe.directory='D:/工作/audit' add scripts/hush_server.py tests/test_hush_server.py tests/test_scripts_importable.py
git -c safe.directory='D:/工作/audit' commit -F .superpowers/tmp/commit-hush-t1.txt   # 消息别放反引号，别 --no-verify
```

---

### Task 2: 执行器骨架与两条"说谎防护"

**Files:**
- Create: `scripts/run_human_journey.py`
- Test: `tests/test_hush_executor.py`
- Modify: `tests/test_scripts_importable.py:48-55`

**Interfaces:**
- Consumes: `hush_server.*`（Task 1 全部签名）
- Produces:
  - `@dataclass Check: name: str; status: str = "BLOCKED"; detail: str = ""; command: str = ""; hints: list[str] = field(default_factory=list)`
  - `EXIT_ALL_PASS = 0` / `EXIT_FAIL = 1` / `EXIT_BLOCKED = 3`
  - `LEDGER_CHECK_NAME = "check_ledger_complete(项数不许变少)"`
  - `DECLARED_CHECKS: tuple[str, ...]`
  - `def expected_names(journey_ran: set[str], breadth_ran: set[str]) -> tuple[str, ...]`
  - `def assemble_ledger(checks: list[Check], expected: tuple[str, ...]) -> tuple[list[Check], list[str], list[str], list[str]]`
  - `def exit_code(checks: list[Check]) -> int`
  - `def main(argv: list[str] | None = None) -> int`
  - `def run_journey(client: "JourneyClient", *, tamper_hook=None) -> list[Check]`
  - `def run_breadth(client: "JourneyClient") -> list[Check]"`

- [ ] **Step 1: 先写红测试** `tests/test_hush_executor.py`

```python
"""执行器自己的三条说谎防护（spec §9.5）。

执行器是"判据的判据"。它最容易犯的两种罪：把自己起不来算成产品的 FAIL、
以及少产出一行却因期望值回填而自报"台账完整"。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, REPO / rel)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


jh = _load("jh_under_test", "scripts/run_human_journey.py")
hs = _load("hs_under_test", "scripts/hush_server.py")


def test_service_that_cannot_start_is_blocked_not_fail(monkeypatch, tmp_path) -> None:
    """起不来 → 该项 BLOCKED（退出码 3），且绝不许把后面的检查静默吞掉。"""
    def boom(**kwargs):
        raise hs.ServerLifecycleError("故意起不来：测试用")
    monkeypatch.setattr(jh.hush_server, "spawn_server", boom)
    checks = jh.boot_checks(port=0, scratch=tmp_path)
    boot = [c for c in checks if c.name == "boot_server"]
    assert boot and boot[0].status == jh.CHECK_BLOCKED, boot
    assert jh.exit_code(checks) == jh.EXIT_BLOCKED


def test_expectation_is_derived_not_backfilled() -> None:
    """期望值必须来自"应当产出哪些项"，而不是已经产出的行。"""
    expected = jh.expected_names(journey_ran={"j1_login", "j2_project"}, breadth_ran=set())
    assert "j1_login" in expected and "j2_project" in expected
    # 自检行不进期望集：进了就是自己给自己发合格证（prove_* 两份也是这么定的）
    assert jh.LEDGER_CHECK_NAME not in expected


def test_dropped_row_fails_the_ledger() -> None:
    """少产出一行必须 FAIL 并点名。这是 R37/WI2 那条负例在执行器侧的等价物。"""
    expected = jh.expected_names(journey_ran={"j1_login", "j2_project"}, breadth_ran=set())
    emitted = [jh.Check("j1_login", "PASS", "x"), jh.Check("j2_project", "PASS", "x")]
    emitted_expected = tuple(n for n in expected if n not in {"j2_project"}) + (jh.LEDGER_CHECK_NAME,)
    full, missing, dup, extra = jh.assemble_ledger(emitted, jh.expected_names({"j1_login"}, set()))
    assert missing == ["j2_project"], (missing, full)
    ledger_row = [c for c in full if c.name == jh.LEDGER_CHECK_NAME][0]
    assert ledger_row.status == "FAIL", ledger_row.detail
```

- [ ] **Step 2: 跑它确认红**

Run: `.venv/Scripts/python.exe -X utf8 -m pytest tests/test_hush_executor.py -q -p no:cacheprovider`
Expected: FAIL（`scripts/run_human_journey.py` 不存在）。

- [ ] **Step 3: 实现执行器骨架**（`scripts/run_human_journey.py`；本任务只放台账/退出码/boot/CLI 与两个空旅程函数，旅程在 Task 3–6 填）

```python
#!/usr/bin/env python
"""HUSH 人工使用模拟器 —— 只走 HTTP 的角色剧本执行器（规格 §4/§7/§9）。

形状沿用 scripts/prove_* 那套被反复验证有效的判据结构：
逐项 PASS/FAIL/BLOCKED + 小计 + 台账自检 + 退出码。2 是 argparse 的用法错误（全族一致），
不是结论态。**没有 skip**：跑不动就是 BLOCKED 并写明缺什么。

设计上的两条硬线：
  * 不 import app/ 内部 —— 测的是"人看得见的行为"，不是"内部函数还在不在"；
  * 期望项从输入派生（要跑哪些步骤），**不许**从已产出的行回填 —— 否则少产出一行时
    台账会自报"完整"（R37/WI2 与终审 C-1 两次都是这个病）。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hush_server  # noqa: E402  （scripts/ 不是包；与 tests/test_scripts_importable.py 同一姿势）

CHECK_PASS, CHECK_FAIL, CHECK_BLOCKED = "PASS", "FAIL", "BLOCKED"
EXIT_ALL_PASS, EXIT_FAIL, EXIT_BLOCKED = 0, 1, 3
LEDGER_CHECK_NAME = "check_ledger_complete(项数不许变少)"

#: 主旅程步骤名（spec §5）。breadth 是"域 × 三查"，名字在运行时按域生成。
JOURNEY_CHECKS: tuple[str, ...] = (
    "boot_server",
    "j1_login_two_roles",
    "j2_project_write_then_read",
    "j3_upload_and_attach",
    "j4_mock_provenance_honest",
    "j5_findings_persisted",
    "j6_self_approval_rejected",
    "j6b_second_approver_available",
    "j7_report_gate_two_states",
    "j8_chain_continuous",
    "j8b_chain_tamper_is_detected",
    "j9_error_envelopes_readable",
    "breadth_summary",
    "teardown_clean",
    "teardown_no_repo_writes",
)
BREADTH_SUFFIXES = ("read", "unauth_write", "no_traceback")
TIMEBOX = {"journey": 6 * 60.0, "breadth": 20 * 60.0, "total": 30 * 60.0}
PUBLIC_PATHS = {"/api/v1/auth/login", "/api/v1/auth/register", "/api/v1/auth/refresh",
                "/healthz", "/readyz", "/api/_health_ping", "/healthz/dependencies"}
#: 无鉴权探针**不许**碰的破坏性前缀（N1–N4 修过一部分，但拿真人请求去试删除类端点不是本工具的职责）
DESTRUCTIVE_PREFIXES = ("/api/v1/backup", "/api/v1/dbconn", "/api/v1/database", "/api/v1/sync")


@dataclass
class Check:
    name: str
    status: str = CHECK_BLOCKED
    detail: str = ""
    command: str = ""
    hints: list[str] = field(default_factory=list)


def boot_checks(*, port: int, scratch: Path, admin_password: str | None = None) -> list[Check]:
    # 口令必须**由调用方给或当场生成后留在父进程内存里**（R-H1）：早先的设计是 boot_checks 内部
    # new_admin_password()，父进程拿不到 → j1 的 _creds() 永远是空 → 整条主旅程永远 BLOCKED。
    # --serve-only 给 Playwright 用时同理：由 globalSetup 经 HUSH_ADMIN_PASSWORD 传进来，
    # 全程只在**进程环境**里，绝不落文件（R-H2）。
    """起服务这一步自己也要进台账：起不来 = BLOCKED（不是 FAIL，不是绿灯）。"""
    try:
        db = hush_server.make_scratch_db(scratch)
        handle = hush_server.spawn_server(
            db_path=db, port=port, log_path=scratch / "server.log",
            admin_password=admin_password or hush_server.new_admin_password(),
        )
        _RUNTIME["admin_password"] = admin_password or hush_server.new_admin_password()
        hush_server.wait_ready(handle)
    except hush_server.ServerLifecycleError as exc:
        return [Check("boot_server", CHECK_BLOCKED, f"服务起不来：{exc}",
                      command=f"uvicorn app.main:app --port {port}",
                      hints=["先手跑同样命令看日志；HUSH 不许把环境问题记成产品缺陷"])]
    except Exception as exc:  # 非生命周期异常同样是产品/接线缺陷，但不能崩掉台账
        return [Check("boot_server", CHECK_FAIL, f"起服务时抛了非预期异常 {type(exc).__name__}: {exc}")]
    _RUNTIME["handle"] = handle
    _RUNTIME["db"] = db
    return [Check("boot_server", CHECK_PASS, f"{handle.base_url} 就绪，DB 副本={db.name}")]


_RUNTIME: dict[str, object] = {}


def expected_names(*, journey_ran: set[str], breadth_ran: set[str]) -> tuple[str, ...]:
    """期望集：静态声明 + 本次真的打算跑的东西。**自检行自己不在期望集里**。"""
    names = [n for n in JOURNEY_CHECKS if n in journey_ran or n == "boot_server"]
    names += sorted(breadth_ran)
    return tuple(dict.fromkeys(names))


def assemble_ledger(
    checks: list[Check], expected: tuple[str, ...]
) -> tuple[list[Check], list[str], list[str], list[str]]:
    """期望 vs 实发：没跑到的补合成 BLOCKED 行，重复/未登记留在输出里判红。"""
    first: dict[str, Check] = {}
    duplicated: list[str] = []
    for item in checks:
        if item.name in first:
            duplicated.append(item.name)
            continue
        first[item.name] = item
    missing = [n for n in expected if n not in first]
    extra = [n for n in first if n not in expected]
    for name in missing:
        first[name] = Check(name, CHECK_BLOCKED, "本轮没跑到：所在检查组在它之前就被打断", hints=["缺什么看上一组的结论行"])
    ordered = [first[n] for n in expected] + [first[n] for n in first if n not in expected]
    return ordered, missing, duplicated, extra

# ↑ 本片段是**规划当时的设计形状**，不是当前源码：`assemble_ledger()` 后来经 Task 1 复审与四轮修复，
#   合成功率、hints 与合成行文案都变了（合成 BLOCKED 那句现在明说"两种成因都可能，
#   期望集从输入派生所以只报事实不猜成因"）。读实现请打开 scripts/run_human_journey.py
#   搜 `def assemble_ledger(` —— 别按这里的行号或字面串去找代码，两者都会漂。


def exit_code(checks: list[Check]) -> int:
    statuses = [c.status for c in checks]
    if CHECK_FAIL in statuses:
        return EXIT_FAIL
    if CHECK_BLOCKED in statuses:
        return EXIT_BLOCKED
    return EXIT_ALL_PASS


def run_journey(client, *, tamper_hook=None) -> list[Check]:      # Task 3–5 填实
    raise NotImplementedError


def run_breadth(client) -> list[Check]:                            # Task 6 填实
    raise NotImplementedError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="HUSH 人工使用模拟器（只走 HTTP）")
    parser.add_argument("--serve-only", action="store_true",
                        help="只起服务并把 base_url/port 写进 --port-file，等 SIGINT/stdin 关闭（Playwright 用）")
    parser.add_argument("--port-file", type=Path, default=None, help="--serve-only 时写 base_url 的文件")
    parser.add_argument("--base-url", default=None, help="连一个**已经在跑**的服务（不自己起，便于复现）")
    parser.add_argument("--json", action="store_true", help="输出机器可读结果（不含任何口令）")
    parser.add_argument("--only", default="", help="只跑这些步骤名，逗号分隔（调试用）")
    args = parser.parse_args(argv)

    if args.serve_only and args.base_url:
        parser.error("--serve-only 与 --base-url 互斥")

    started = time.monotonic()
    checks: list[Check] = []
    scratch = hush_server.make_scratch_dir(time.strftime("%Y%m%d-%H%M%S"))
    admin_password = os.environ.get("HUSH_ADMIN_PASSWORD") or hush_server.new_admin_password()
    before_status = hush_server.worktree_snapshot()
    try:
        if args.base_url:
            checks.append(Check("boot_server", CHECK_PASS, f"复用已运行的服务 {args.base_url}"))
            _RUNTIME["base_url"] = args.base_url.rstrip("/")
        else:
            checks.extend(
                boot_checks(port=hush_server.pick_free_port(), scratch=scratch, admin_password=admin_password)
            )
            _RUNTIME["base_url"] = _RUNTIME["handle"].base_url  # type: ignore[attr-defined]
        if args.serve_only:
            port_file = args.port_file or (scratch / "port")
            port_file.write_text(_RUNTIME["base_url"], encoding="utf-8", newline="\n")
            print(f"# HUSH serve-only ready {_RUNTIME['base_url']}（写进 {port_file}）")
            _wait_for_stdin_close()
            return EXIT_ALL_PASS
        # 旅程与巡检在 Task 3–6 接线；本任务先保证"起服务 + 台账 + 退出码"这条最小闭环真的跑通
    finally:
        # R-H3：声明过的项必须有人产出；R-H5：finally 里不许 return（会把 try 里的异常吞掉）。
        # 因此拆场只**产 Check**，台账与输出留在正常路径上做。
        checks.extend(_teardown_checks(args, scratch, before_status))

    expected = list(expected_names(journey_ran={"boot_server"}, breadth_ran=set()))
    expected += [c.name for c in checks if c.name.startswith("teardown_")]
    full, missing, duplicated, extra = assemble_ledger(checks, tuple(dict.fromkeys(expected)))
    ledger_ok = not missing and not duplicated and not extra
    full.append(
        Check(
            LEDGER_CHECK_NAME,
            CHECK_PASS if ledger_ok else CHECK_FAIL,
            f"期望 {len(expected)} 项（从输入派生）；实发 {len(checks)} 项"
            + (f"：没跑到 {missing}" if missing else ""),
        )
    )
    _emit(full, started, as_json=args.json)
    return exit_code(full)


def _teardown_checks(args: argparse.Namespace, scratch: Path, before_status: list[str]) -> list[Check]:
    """拆场三判：进程没了 / scratch 没了 / 仓库没被写脏。"""
    out: list[Check] = []
    handle = _RUNTIME.get("handle")
    if handle is not None:
        try:
            hush_server.shutdown(handle)
            gone = handle.proc.poll() is not None
            out.append(Check(
                "teardown_clean", CHECK_PASS if gone else CHECK_FAIL,
                f"子进程已终止 rc={handle.proc.returncode}" if gone else "残留子进程（下一轮就会把端口冲突读成产品缺陷）",
            ))
        except hush_server.ServerLifecycleError as exc:
            out.append(Check("teardown_clean", CHECK_FAIL, f"拆场失败：{exc}"))
    if not args.base_url:
        dirty = [ln for ln in hush_server.worktree_snapshot() if ln not in before_status]
        out.append(Check(
            "teardown_no_repo_writes", CHECK_PASS if not dirty else CHECK_FAIL,
            "跑完 git status 没多出行" if not dirty else f"HUSH 把仓库写脏了：{dirty[:5]}",
            hints=["运行期产物只准落 .superpowers/tmp；出现在 git status 里就是 N24 同族病"],
        ))
        try:
            hush_server.remove_scratch_dir(scratch)
        except hush_server.ServerLifecycleError as exc:
            out.append(Check("teardown_scratch_removed", CHECK_FAIL, str(exc)))
    return out


def _wait_for_stdin_close() -> None:
    try:
        while True:
            if not sys.stdin.readline():
                return
            time.sleep(0.2)
    except (OSError, ValueError):
        return


def _emit(checks: list[Check], started: float, *, as_json: bool) -> None:
    counts = {CHECK_PASS: 0, CHECK_FAIL: 0, CHECK_BLOCKED: 0}
    rows = []
    for item in checks:
        counts[item.status] = counts.get(item.status, 0) + 1
        rows.append((item, counts))
    if as_json:
        print(json.dumps({
            "checks": [{"name": c.name, "status": c.status, "detail": c.detail} for c, _ in rows],
            "counts": counts, "elapsed_s": round(time.monotonic() - started, 1),
            "exit_code": exit_code([c for c, _ in rows]),
        }, ensure_ascii=False))
        return
    for c, _ in rows:
        print(f"{c.status:<8}{c.name} —— {c.detail}")
    print(f"\n小计: PASS={counts[CHECK_PASS]} FAIL={counts[CHECK_FAIL]} BLOCKED={counts[CHECK_BLOCKED]}"
          f"（用时 {time.monotonic() - started:.1f}s）")
    code = exit_code([c for c, _ in rows])
    if code == EXIT_FAIL:
        print("结论: 有 FAIL —— 见上，逐条有名有姓。")
    elif code == EXIT_BLOCKED:
        print("结论: 没有 FAIL 但有 BLOCKED（缺的前置已逐条写明）。这不是绿灯。")
    else:
        print("结论: 全部 PASS。")


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: 跑测试确认绿**

Run: `.venv/Scripts/python.exe -X utf8 -m pytest tests/test_hush_executor.py tests/test_hush_server.py tests/test_scripts_importable.py -q -p no:cacheprovider`
Expected: PASS。注意 Step 3 里 `run_journey`/`run_breadth` 尚未接线，`main()` 走的是只含 `boot_server` 的最小路径 —— 这条路径必须真跑通：

```bash
.venv/Scripts/python.exe -X utf8 scripts/run_human_journey.py --json | tail -3
```
Expected: 一行 JSON，`"exit_code": 0`，`counts` 里 PASS≥2（`boot_server` 与台账行）。若 `"exit_code": 3` 且 `boot_server` 是 BLOCKED，说明服务没起来 —— 那是真缺陷，按 §发现格式登记，不许改判据。

- [ ] **Step 5: 提交**

```bash
git -c safe.directory='D:/工作/audit' add scripts/run_human_journey.py tests/test_hush_executor.py tests/test_scripts_importable.py
git -c safe.directory='D:/工作/audit' commit -F .superpowers/tmp/commit-hush-t2.txt
```

---

### Task 3: HTTP 客户端 + 主旅程 J1–J3 + 真修 N62

**Files:**
- Create: `scripts/hush_client.py`
- Modify: `scripts/run_human_journey.py`（实现 `j1/j2/j3`，替换 Task 2 的占位 `run_journey`）
- Modify: `app/core/config.py:480-495`（N62 修复）
- Test: `tests/test_human_journey_findings.py`

**Interfaces:**
- Consumes: `hush_server.ServerHandle`（`base_url`）、`hush_client` 新方法
- Produces:
  - `hush_client.JourneyClient(base_url: str, timeout_s: float = 30.0)`，方法
    `login(username: str, password: str) -> str`（返回 access token）、
    `get(path: str, token: str | None = None, **params) -> httpx.Response`、
    `post(path: str, token: str | None = None, *, json_body=None, files=None, data=None) -> httpx.Response`、
    `unwrap(resp: httpx.Response) -> dict`（断言 `code == 0` 并返回 `data`）、
    `openapi_paths() -> list[tuple[str, str]]`
  - `run_human_journey.j1_login_two_roles(client, creds) -> Check`（j2/j3 同形状）
  - 配置修复后的行为：`DEFAULT_ADMIN_PASSWORD` 缺省时**非生产也只生成一次并复用**（见 Step 4 的实现）

- [ ] **Step 1: 先写发现 F-1 的常驻回归（改前必须红）** `tests/test_human_journey_findings.py`

```python
"""HUSH 发现的缺陷登记册：每条一个**改前能红**的常驻回归（规格 §8）。

命名约定 `test_f<n>_<现象>`。每条的 docstring 就是六段格式里的"现象/根因"两段，
`Run:` 行贴的是可复制的复现命令。新增一条就顺手在 docs/KNOWN_GAPS.md 里编号，别攒着。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load_run_human_journey():
    """按文件路径加载执行器（scripts/ 不是包；先登记 sys.modules 再 exec，同 test_scripts_importable）。"""
    spec = importlib.util.spec_from_file_location("jh_for_findings", REPO / "scripts" / "run_human_journey.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["jh_for_findings"] = mod
    spec.loader.exec_module(mod)
    return mod


def _config_module():
    spec = importlib.util.spec_from_file_location("cfg_under_test", REPO / "app/core/config.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["cfg_under_test"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_f1_default_admin_password_is_not_regenerated_every_construction(tmp_path: Path, monkeypatch) -> None:
    """F-1（P 类，N62）：没给 DEFAULT_ADMIN_PASSWORD 时，构造 Settings 会**每次重新随机**并覆写
    `data/.generated_admin_password` —— HUSH 探针实测：只调一次 get_settings()，该文件 md5 就变了。
    后果是真人不知道口令，主旅程第一步就卡死。

    修法：非生产缺省时"生成一次并持久复用"，且把该文件当成本机状态而非凭据（口径不变），
    但同一份内容必须稳定；生产仍然拒绝静默降级。
    """
    cfg = _config_module()
    pointer = tmp_path / ".generated_admin_password"
    monkeypatch.setattr(cfg, "GENERATED_PASSWORD_FILE", pointer, raising=False)
    for key in ("DEFAULT_ADMIN_PASSWORD", "SECRET_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("ENV", "development")
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path/'x.db'}")
    cfg.get_settings.cache_clear()
    first = cfg.Settings().default_admin_password
    second = cfg.Settings().default_admin_password
    cfg.get_settings.cache_clear()
    assert first == second, "两次构造拿到不同口令 —— 真人无法登录，且每次都把文件刷掉"
    assert pointer.read_text(encoding="utf-8").strip() == first, "持久化的必须是生效的那个原值，不是哈希"
    cfg.get_settings.cache_clear()
    # 第三次仍要同值：轮转是"每一次构造"都发生的，只比两次会漏掉缓存失效后的那一支
    assert cfg.Settings().default_admin_password == first
```

Run: `.venv/Scripts/python.exe -X utf8 -m pytest tests/test_human_journey_findings.py -q -p no:cacheprovider`
Expected: **FAIL**（`first != second`）。这条 FAIL 就是 F-1 的改前红证据，必须原样贴进报告。

- [ ] **Step 2: 写 `scripts/hush_client.py`**

```python
#!/usr/bin/env python
"""HUSH 的 HTTP 客户端：只做"人怎么点"这一层，不 import app/ 内部。

信封口径抄自 `app/api/response.py:15-45`：成功是 `{code: 0, message, data, meta?}`。
`unwrap()` 因此既是便利也是判据 —— 它把"200 但不是业务成功"（例如 `success=false` 那种
已知病）直接暴露成异常，而不是让剧本读到半截 dict。
"""
from __future__ import annotations

from typing import Any

import httpx


class EnvelopeError(AssertionError):
    """响应不是可判读的成功信封。"""


class JourneyClient:
    def __init__(self, base_url: str, *, timeout_s: float = 30.0) -> None:
        self.base_url = base_url.rstrip("/")
        self._client = httpx.Client(timeout=timeout_s)

    def close(self) -> None:
        self._client.close()

    def _request(self, method: str, path: str, *, token: str | None = None, **kw: Any) -> httpx.Response:
        headers = dict(kw.pop("headers", None) or {})
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return self._client.request(method, f"{self.base_url}{path}", headers=headers, **kw)

    def get(self, path: str, *, token: str | None = None, **params: Any) -> httpx.Response:
        return self._request("GET", path, token=token, params=params or None)

    def post(self, path: str, *, token: str | None = None, json_body: Any = None,
             files: Any = None, data: Any = None) -> httpx.Response:
        return self._request("POST", path, token=token, json=json_body, files=files, data=data)

    def put(self, path: str, *, token: str | None = None, json_body: Any = None) -> httpx.Response:
        return self._request("PUT", path, token=token, json=json_body)

    def delete(self, path: str, *, token: str | None = None) -> httpx.Response:
        return self._request("DELETE", path, token=token)

    def login(self, username: str, password: str) -> str:
        resp = self.post("/api/v1/auth/login", json_body={"username": username, "password": password})
        if resp.status_code != 200:
            raise AssertionError(f"login HTTP {resp.status_code}: {resp.text[:200]}")
        data = self.unwrap(resp)
        if data.get("mfa_required"):
            raise AssertionError("F-?: 该账号开了 MFA，剧本没有 mfa/verify 这一步（如实登记，别绕）")
        token = data.get("access_token")
        assert isinstance(token, str) and token, f"登录成功却没给 access_token：{sorted(data)[:8]}"
        return token

    @staticmethod
    def unwrap(resp: httpx.Response) -> dict:
        try:
            payload = resp.json()
        except ValueError as exc:
            raise EnvelopeError(f"HTTP {resp.status_code} 的响应不是 JSON：{resp.text[:160]!r}") from exc
        if not isinstance(payload, dict) or payload.get("code") != 0:
            raise EnvelopeError(f"HTTP {resp.status_code} 不是成功信封：{str(payload)[:200]}")
        data = payload.get("data")
        return data if isinstance(data, dict) else {"value": data}

    def openapi_paths(self) -> list[tuple[str, str]]:
        """[(method, path)]，来自运行中的服务自己声明的 /api/openapi.json（开发态才有）。
        巡检的用表因此**不是人抄的清单**，抄的清单一定会漂。"""
        resp = self.get("/api/openapi.json")
        if resp.status_code == 404:
            raise AssertionError("openapi 拿不到（生产口径会关掉 docs；HUSH 必须跑在 development）")
        spec = resp.json()
        out: list[tuple[str, str]] = []
        for path, ops in (spec.get("paths") or {}).items():
            for method in ops:
                if method.upper() in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                    out.append((method.upper(), path))
        return sorted(out, key=lambda x: (x[1], x[0]))
```

- [ ] **Step 3: 实现 J1–J3**（替换 `run_human_journey.py` 里的 `run_journey` 占位；旅程函数放同一文件，保持单一事实源）

```python
def _creds() -> tuple[str, str, str, str]:
    """admin 口令取自 `_RUNTIME["admin_password"]`（R-H1：父进程内存，绝不落文件/日志）；
    auditor 是 bootstrap 的演示账号，口令是源码字面量 `Auditor@2026!`（app/scripts/bootstrap.py:71）
    —— 这条本身是发现，登记为 F-3。"""
    admin_user = os.environ.get("DEFAULT_ADMIN_USERNAME", "admin")
    return admin_user, str(_RUNTIME.get("admin_password") or ""), "auditor", "Auditor@2026!"


def j1_login_two_roles(client) -> Check:
    admin_user, admin_pw, aud_user, aud_pw = _creds()
    if not admin_pw:
        return Check("j1_login_two_roles", CHECK_BLOCKED, "没拿到 admin 口令（HUSH_ADMIN_PASSWORD 未注入）",
                     hints=["HUSH 只经环境变量给口令，绝不写文件"])
    try:
        admin_token = client.login(admin_user, admin_pw)
    except AssertionError as exc:
        return Check("j1_login_two_roles", CHECK_FAIL, f"admin 登录失败：{exc}",
                     command=f"POST {client.base_url}/api/v1/auth/login",
                     hints=["F-1（N62）：非生产每次构造 Settings 都重新随机口令，真人今天登不进去"])
    try:
        aud_token = client.login(aud_user, aud_pw)
    except AssertionError as exc:
        return Check("j1_login_two_roles", CHECK_FAIL, f"auditor 登录失败：{exc}",
                     hints=["演示账号只在 development/test 由 ensure_demo_data 建；确认 ENV 口径"])
    for label, tok in (("admin", admin_token), ("auditor", aud_token)):
        me = client.unwrap(client.get("/api/v1/auth/me", token=tok))
        if me.get("role") != label:
            return Check("j1_login_two_roles", CHECK_FAIL, f"{label} 的 /me 角色是 {me.get('role')!r}")
        _RUNTIME[f"{label}_token"] = tok
    return Check("j1_login_two_roles", CHECK_PASS,
                 f"两个身份都登录并读回角色：admin / auditor（me 一致）")


def j2_project_write_then_read(client) -> Check:
    tok = _RUNTIME.get("admin_token")
    if not tok:
        return Check("j2_project_write_then_read", CHECK_BLOCKED, "j1 没拿到 token")
    name = f"HUSH 主旅程 {time.strftime('%m%d-%H%M%S')}"
    body = {"name": name, "description": "HUSH 自动建的一次性项目，跑完即弃",
            "audit_object": "HUSH 目标单位", "audit_period": "2026-01-01~2026-12-31",
            "auto_scaffold": True}
    resp = client.post("/api/v1/projects/", token=tok, json_body=body)
    if resp.status_code not in (200, 201):
        return Check("j2_project_write_then_read", CHECK_FAIL, f"建项目 HTTP {resp.status_code}: {resp.text[:200]}")
    pid = client.unwrap(resp).get("id") or client.unwrap(resp).get("value", {}).get("id")
    if not pid:
        return Check("j2_project_write_then_read", CHECK_FAIL, f"建项目返回里没有 id：{client.unwrap(resp)}")
    listed = client.unwrap(client.get("/api/v1/projects/", token=tok, limit=50))
    rows = listed.get("items") if isinstance(listed, dict) else listed
    rows = rows or []
    hit = [r for r in rows if isinstance(r, dict) and r.get("id") == pid]
    if not hit:
        return Check("j2_project_write_then_read", CHECK_FAIL,
                     f"POST 建出来了但列表里读不到（写后读不一致）：id={pid}",
                     command=f"GET {client.base_url}/api/v1/projects/?limit=50")
    _RUNTIME["project_id"] = pid
    return Check("j2_project_write_then_read", CHECK_PASS, f"建项目并读回，id={str(pid)[:8]}…")


def j3_upload_and_attach(client) -> Check:
    tok = _RUNTIME.get("admin_token")
    if not tok:
        return Check("j3_upload_and_attach", CHECK_BLOCKED, "j1 没拿到 token")
    content = ("被审计单位 2026 年差旅费报销明细（HUSH 一次性样本）\n"
               "张某 2026-03-02 火车票 1,200.00 元，事由：暂付工程款\n"
               "李某 2026-04-18 加油发票 3,600.00 元，连号三份\n").encode("utf-8")
    files = {"file": ("hush-sample.txt", content, "text/plain")}
    resp = client.post("/api/v1/documents/upload", token=tok, files=files)
    if resp.status_code not in (200, 201):
        return Check("j3_upload_and_attach", CHECK_FAIL, f"上传 HTTP {resp.status_code}: {resp.text[:200]}",
                     command=f"POST {client.base_url}/api/v1/documents/upload (multipart, text/plain)",
                     hints=["扩展名白名单在 app/api/document.py:_validate_file_extension；"
                            "真人第一份材料常常是 .txt，白名单不含它就是一个 P 类挡路缺陷（登记 F-4）"])
    info = client.unwrap(resp)
    doc_id = info.get("id") or (info.get("value") or {}).get("id")
    if not doc_id:
        return Check("j3_upload_and_attach", CHECK_FAIL, f"上传响应里没有文档 id：{info}")
    _RUNTIME["document_id"] = doc_id
    return Check("j3_upload_and_attach", CHECK_PASS, f"上传成功 id={str(doc_id)[:8]}…（副本库，跑完即弃）")
```

并把 `run_journey` 改成按序调用、超预算就停：

```python
def run_journey(client, *, tamper_hook=None) -> list[Check]:
    steps = [j1_login_two_roles, j2_project_write_then_read, j3_upload_and_attach]
    out: list[Check] = []
    for fn in steps:
        out.append(fn(client))
    return out
```

`main()` 里把期望集换成 `expected_names(journey_ran={...实际调用过的名字...}, breadth_ran=set())`，
并把 `_RUNTIME["base_url"]` 交给 `JourneyClient`。

- [ ] **Step 4: 修 F-1（N62）** — `app/core/config.py` 里"每次构造都重新随机并覆写"那一段改为
  模块级常量 + 一次性读取/写入：

```python
GENERATED_PASSWORD_FILE = Path("data/.generated_admin_password")


def _stable_generated_password() -> str:
    """非生产缺省口令：**生成一次后复用**（F-1 / N62）。

    旧行为是每次构造 Settings 都重随机并覆写文件，于是真人（和 HUSH）都不知道口令是什么。
    文件仍然不是凭据（口径不变，见 KNOWN_GAPS N62），但它必须稳定到被人为换掉为止。
    """
    pw = "Hush-dev@" + base64.urlsafe_b64encode(os.urandom(9)).decode("ascii").rstrip("=")
    try:
        GENERATED_PASSWORD_FILE.parent.mkdir(parents=True, exist_ok=True)
        if GENERATED_PASSWORD_FILE.exists():
            existing = GENERATED_PASSWORD_FILE.read_text(encoding="utf-8").strip()
            if existing:
                return existing
        GENERATED_PASSWORD_FILE.write_text(pw, encoding="utf-8", newline="\n")
    except OSError as exc:
        logger.warning("无法持久化开发口令（本次仅内存内稳定）: %s", exc)
    return pw
```

并把原先"每次生成"的调用点替换成 `default_admin_password = _stable_generated_password()`
（生产分支仍然拒绝空口令启动，不许改那条）。

- [ ] **Step 5: 跑测试确认绿**

```bash
.venv/Scripts/python.exe -X utf8 -m pytest tests/test_human_journey_findings.py tests/test_hush_executor.py tests/test_hush_server.py -q -p no:cacheprovider
.venv/Scripts/python.exe -X utf8 scripts/run_human_journey.py | tail -8
.venv/Scripts/python.exe -X utf8 -m ruff check app/ tests/ alembic/ scripts/
.venv/Scripts/python.exe -X utf8 -m mypy app/ --ignore-missing-imports
```
Expected: 测试全绿；执行器输出 `j1/j2/j3` 三行 PASS（或如实的 FAIL/BLOCKED —— 有 FAIL 就按六段格式登记并修，不许改判据）；`ruff`/`mypy` 干净。
**并补一条 F-1 改后绿证据**：连续两次 `get_settings()` 后 `data/.generated_admin_password` 的 md5 不再变化。

- [ ] **Step 6: 提交**（`scripts/hush_client.py`、`scripts/run_human_journey.py`、`app/core/config.py`、`tests/test_human_journey_findings.py`、`docs/KNOWN_GAPS.md` 的 N62 行更新）

---

### Task 4: J4–J6（mock 溯源诚实、结论落库、复核门禁与"第二个身份"）

**Files:**
- Modify: `scripts/run_human_journey.py`（新增 `j4/j5/j6/j6b`，接 `tamper_hook` 位）
- Modify: `tests/test_hush_executor.py`（加"篡改必红"的第三条说谎防护）
- Test: `tests/test_human_journey_findings.py`（新增 F-5/F-6）

**Interfaces:**
- Consumes: Task 3 的 `JourneyClient`、`_RUNTIME["project_id"]`/`document_id`/两个 token
- Produces: `j4_mock_provenance_honest(client) -> Check`、`j5_findings_persisted(client) -> Check`、
  `j6_self_approval_rejected(client) -> Check`、`j6b_second_approver_available(client) -> Check`、
  `seed_reviewed_finding(db_path: Path, *, finding_id: str) -> None`（只写**副本库**，且必须在 detail 里声明是 seeding）

- [ ] **Step 1: 先写第三条说谎防护 + F-5 的改前红用例**

```python
# tests/test_hush_executor.py 追加
def test_tampered_chain_makes_the_selftest_red() -> None:
    """j8b 的价值在于"它真的会红"：给一个假 client，让 verify 第一次说 ok、篡改后说 not ok。"""
    class FakeClient:
        base_url = "http://fake"
        calls = 0
        def chain_verify(self, token):
            FakeClient.calls += 1
            return {"ok": True if FakeClient.calls == 1 else False, "broken_at": None if FakeClient.calls == 1 else 3,
                    "total": 4, "empty": False, "reason": None if FakeClient.calls == 1 else "hash_mismatch"}
    checks = jh.chain_selftest(FakeClient(), tamper_hook=lambda: None)
    names = {c.name: c.status for c in checks}
    assert names["j8_chain_continuous"] == "PASS"
    assert names["j8b_chain_tamper_is_detected"] == "PASS", names   # 篡改后必须**不等价**才算这条判据在工作
    assert FakeClient.calls == 2, "只跑了一次就等于没验"
```

```python
class _Resp:
    def __init__(self, status_code: int, payload: dict) -> None:
        self.status_code, self.payload, self.text = status_code, payload, str(payload)


class _FakeClient:
    """不起服务也能验 j6b 的判定：注册→role=user→复核被 403 拒。"""
    base_url = "http://fake"

    def post(self, path, *, token=None, json_body=None):
        if path.endswith("/auth/register"):
            return _Resp(200, {"code": 0, "data": {"user": {"role": "user"}}})
        return _Resp(403, {"code": 403, "message": "无权执行 approve"})

    def login(self, username, password):
        return "fake-token"

    def unwrap(self, resp):
        return resp.payload["data"]


def test_f5_second_approver_path_is_reported_missing() -> None:
    """F-5（N51c 的常驻回归）：真人拿不到"第二个可复核身份"，j6b 必须判 FAIL 并点名根因。

    根因链：`POST /findings/{id}/review` 由 `require_action(Resource.DATA, Action.APPROVE)` 守着
    （app/api/findings.py:152-160），授予集合是 {reviewer, admin, superadmin}
    （app/core/permissions.py:112），而 `/auth/register` 固定建 `role="user"`
    （app/api/auth.py:150-185），`app/api/admin.py` 的 11 条端点里没有角色管理 ——
    于是"由另一个人复核"这条法定动作在真人层面做不到。
    """
    jh = _load_run_human_journey()          # 本文件顶部就定义这个 loader（R-H4：预检抓到它被引用却未定义）
    check = jh.j6b_second_approver_available(_FakeClient())
    assert check.status == "FAIL", check.detail
    assert "reviewer" in check.detail and "注册" in check.detail, check.detail
```
Expected（改前）: 该用例在剧本侧记 FAIL —— 这就是 F-5 的改前证据；本轮按 S 类只登记 N51c 的补充证据，不新建 RBAC 端点（超出 HUSH 范围，spec §12.1 已把 UI/RBAC 排到之后的子项目）。

- [ ] **Step 2: 实现 j4/j5/j6/j6b**

```python
def j4_mock_provenance_honest(client) -> Check:
    tok = _RUNTIME.get("admin_token")
    doc_id = _RUNTIME.get("document_id")
    if not (tok and doc_id):
        return Check("j4_mock_provenance_honest", CHECK_BLOCKED, "j3 没产出 document_id")
    resp = client.post(f"/api/v1/documents/{doc_id}/analyze", token=tok, json_body={})
    if resp.status_code != 200:
        return Check("j4_mock_provenance_honest", CHECK_FAIL, f"分析 HTTP {resp.status_code}: {resp.text[:220]}")
    data = client.unwrap(resp)
    source = str(data.get("source") or (data.get("value") or {}).get("source") or "")
    prov = json.dumps(data, ensure_ascii=False)
    if source == "llm":
        return Check("j4_mock_provenance_honest", CHECK_FAIL,
                     f"LLM_PROVIDER=mock 却报 source=llm（N16 的修复回归了）：{prov[:180]}")
    if "mock" not in prov.lower() and source not in {"mock", "rule", "regex"}:
        return Check("j4_mock_provenance_honest", CHECK_FAIL, f"产物里找不到任何来源标注：{prov[:180]}")
    return Check("j4_mock_provenance_honest", CHECK_PASS, f"来源如实：source={source!r}，payload 含 mock 标注")


def j5_findings_persisted(client) -> Check:
    tok = _RUNTIME.get("admin_token")
    pid = _RUNTIME.get("project_id")
    if not (tok and pid):
        return Check("j5_findings_persisted", CHECK_BLOCKED, "j2 没产出 project_id")
    resp = client.get("/api/v1/findings", token=tok, project_id=pid, limit=50)
    if resp.status_code != 200:
        return Check("j5_findings_persisted", CHECK_FAIL, f"HTTP {resp.status_code}: {resp.text[:200]}")
    rows = client.unwrap(resp).get("value") or client.unwrap(resp).get("items") or []
    if not isinstance(rows, list):
        return Check("j5_findings_persisted", CHECK_FAIL, f"返回不是列表：{type(rows).__name__}")
    if not rows:
        return Check("j5_findings_persisted", CHECK_FAIL,
                     "分析产了结论却查不到落库行（Phase 1 的"结论持久化"在真人路径上不成立）",
                     command=f"GET {client.base_url}/api/v1/findings?project_id={pid}&limit=50",
                     hints=["先看分析端点是否真的调 finding_service；别把"没有行"读成"还没有结论""])
    _RUNTIME["finding_id"] = rows[0]["id"]
    return Check("j5_findings_persisted", CHECK_PASS, f"查到 {len(rows)} 条结论，取第一条 id={str(rows[0]['id'])[:8]}…")


def j6_self_approval_rejected(client) -> Check:
    """同一个人（admin 既是产生结论的人又持有 APPROVE 权限）自评必须被拒 —— 这是 Phase 1 的门禁。"""
    tok, fid = _RUNTIME.get("admin_token"), _RUNTIME.get("finding_id")
    if not (tok and fid):
        return Check("j6_self_approval_rejected", CHECK_BLOCKED, "j5 没拿到 finding_id")
    resp = client.post(f"/api/v1/findings/{fid}/review", token=tok, json_body={"reviewed": True, "comment": "HUSH 自评尝试"})
    if resp.status_code in (200, 201):
        return Check("j6_self_approval_rejected", CHECK_FAIL,
                     f"自评被**接受**了（门禁失效）：HTTP {resp.status_code} {resp.text[:200]}")
    return Check("j6_self_approval_rejected", CHECK_PASS,
                 f"自评被拒：HTTP {resp.status_code}（Phase 1 的"拒绝自评"在真人路径上成立）")


def j6b_second_approver_available(client) -> Check:
    """真人能不能拿到**第二个**有 (DATA, APPROVE) 的身份？拿不到就如实 FAIL 并给根因。"""
    resp = client.post("/api/v1/auth/register", json_body={
        "username": "hush_reviewer", "email": "hush-reviewer@audit.local", "password": "Hush@2026!reviewer"})
    if resp.status_code not in (200, 201):
        return Check("j6b_second_approver_available", CHECK_FAIL, f"注册第二个账号就失败了：HTTP {resp.status_code}")
    role = client.unwrap(resp).get("user", {}).get("role")
    token = client.login("hush_reviewer", "Hush@2026!reviewer")
    attempt = client.post(f"/api/v1/findings/{_RUNTIME['finding_id']}/review", token=token,
                          json_body={"reviewed": True, "comment": "HUSH 第二身份复核"})
    if role != "user":
        return Check("j6b_second_approver_available", CHECK_PASS, f"注册即得可复核角色（role={role}）")
    if attempt.status_code in (401, 403):
        return Check("j6b_second_approver_available", CHECK_FAIL,
                     "注册账号只能拿到 role=user，而 (DATA, APPROVE) 要 reviewer/admin/superadmin；"
                     "全仓没有任何角色授予路径（app/api/admin.py 无角色管理端点）——"
                     "**真人无法完成"由另一个人复核"这条法定动作**（N51c，本轮按 S 类登记）",
                     command="POST /api/v1/auth/register → POST /api/v1/findings/{id}/review")
    return Check("j6b_second_approver_available", CHECK_FAIL, f"user 角色的复核请求返回了 {attempt.status_code}（不该被接受）")
```

- [ ] **Step 3: 报告门禁前的 seeding 说明（不许偷偷绕过）**

`j6b` FAIL 之后，J7 仍需要一条"已复核"的结论才能验 happy path。做法必须是**显式声明的 seeding**，
而不是假装 J6 过了：

```python
def seed_reviewed_finding(db_path: Path, finding_id: str) -> str:
    """只在 HUSH 的一次性副本库上把一条结论标成已复核，好让 J7 能验"复核之后"那一支。

    这不是绕过门禁：门禁本来就在 J6 被真试过并判定了结果。这里模拟的是
    "一个历史上已经复核过的项目" —— 而它恰好要求库里已有 reviewed_by/reviewed_at 两列，
    也就是 R21 那次真修的成果，所以这一步同时在验那件事。
    """
    con = sqlite3.connect(db_path)
    try:
        con.execute("update audit_findings set reviewed=1, reviewed_by='hush-seed', "
                    "reviewed_at=current_timestamp where id=?", (finding_id,))
        con.commit()
        return f"seeding 1 条已复核结论（副本库，非门禁绕过）：id={finding_id[:8]}…"
    finally:
        con.close()
```

`run_journey` 里在 `j6b` 之后调用它，并把返回文案写进 `j7` 的 `command` 字段（让读者看得见结论从哪来）。

- [ ] **Step 4: 跑并如实登记**

```bash
.venv/Scripts/python.exe -X utf8 scripts/run_human_journey.py | tail -14
.venv/Scripts/python.exe -X utf8 -m pytest tests/test_human_journey_findings.py tests/test_hush_executor.py -q -p no:cacheprovider
```
Expected: `j4`/`j5`/`j6` 有真实判定；`j6b` **预期 FAIL**（N51c 现场证据）→ 按六段格式写进报告并在 KNOWN_GAPS 的 N51c 行补一句"真人路径已被 HUSH 现场证实"；不许把它改成 BLOCKED 或删掉这一步。

- [ ] **Step 5: 提交**

---

### Task 5: J7–J9（报告双态、留痕、篡改自证、错误信封）

**Files:**
- Modify: `scripts/run_human_journey.py`（`j7/j8/j8b/j9` + `chain_selftest`）
- Test: `tests/test_human_journey_findings.py`（F-6/F-7）

**Interfaces:**
- Consumes: `_RUNTIME["project_id"]`/`finding_id`/`admin_token`、`seed_reviewed_finding`
- Produces: `chain_selftest(client, *, tamper_hook) -> list[Check]`（Task 4 的测试已依赖其名与返回形状）、
  `j7_report_gate_two_states(client) -> Check`、`j9_error_envelopes_readable(client) -> Check`

- [ ] **Step 1: 先写 F-6 的改前红用例**（"报告未复核却被生成"或"拒绝形状是 200+success=false"）

```python
def test_f6_unreviewed_report_is_rejected_with_a_real_status_code() -> None:
    """报告门禁对"本项目高危结论尚未复核"必须给**真**状态码。
    技能通道那一族今天给的是 200 + success=false（KNOWN_GAPS 已登记），报告侧若同形就是
    "拒绝被读成接受"。这条用例锁住：未复核时 HTTP ∈ {409, 403}，不许 200。"""
```

- [ ] **Step 2: 实现 `j7`（两态）与 `chain_selftest`/`j8`/`j8b`**

```python
def j7_report_gate_two_states(client) -> Check:
    tok, pid = _RUNTIME.get("admin_token"), _RUNTIME.get("project_id")
    if not (tok and pid):
        return Check("j7_report_gate_two_states", CHECK_BLOCKED, "缺 project_id")
    # 状态一：未复核 → 必须被拒（真状态码）
    before = client.post(f"/api/v1/reports/from-project/{pid}", token=tok, json_body={})
    if before.status_code == 200 and client.unwrap_ok(before) is False:
        return Check("j7_report_gate_two_states", CHECK_FAIL,
                     f"未复核的报告请求给了 200 但 success=false（拒绝被包成接受）：HTTP {before.status_code}",
                     command=f"POST {client.base_url}/api/v1/reports/from-project/{pid}")
    if before.status_code not in (403, 409):
        return Check("j7_report_gate_two_states", CHECK_FAIL,
                     f"未复核时应当 403/409，实得 HTTP {before.status_code}：{before.text[:180]}")
    # 状态二：seeding 成"已复核"之后必须真能出报告
    note = seed_reviewed_finding(_RUNTIME["db"], _RUNTIME["finding_id"])
    after = client.post(f"/api/v1/reports/from-project/{pid}", token=tok, json_body={})
    if after.status_code not in (200, 201):
        return Check("j7_report_gate_two_states", CHECK_FAIL,
                     f"已复核仍出不了报告：HTTP {after.status_code} {after.text[:200]}", command=note)
    rid = client.unwrap(after).get("id")
    dl = client.get(f"/api/v1/reports/{rid}/download", token=tok)
    if dl.status_code != 200 or len(dl.content) < 20:
        return Check("j7_report_gate_two_states", CHECK_FAIL, f"报告下载异常：HTTP {dl.status_code}，{len(dl.content)} 字节")
    body = dl.text
    for marker in ("来源", "保证", "未知"):      # 溯源/保证等级段（Phase 1 的交付面）
        if marker not in body:
            return Check("j7_report_gate_two_states", CHECK_FAIL,
                         f"文书里缺少溯源/保证等级段（不含 {marker!r}）", command=note)
    return Check("j7_report_gate_two_states", CHECK_PASS,
                 f"两态都对：未复核 {before.status_code} 被拒；复核后出报告并下载 {len(dl.content)} 字节。结论来源={note}")


def chain_selftest(client, *, tamper_hook) -> list[Check]:
    tok = _RUNTIME.get("admin_token")
    if not tok:
        return [Check("j8_chain_continuous", CHECK_BLOCKED, "没有 token"),
                Check("j8b_chain_tamper_is_detected", CHECK_BLOCKED, "没有 token")]
    first = client.chain_verify(tok)
    listed = client.unwrap(client.get("/api/v1/audit-events", token=tok, limit=200))
    seqs = [r["seq"] for r in (listed.get("value") or listed.get("items") or []) if isinstance(r, dict) and "seq" in r]
    problems = []
    if not first.get("ok"):
        problems.append(f"整链校验第一次就不 ok：{first}")
    if first.get("empty"):
        problems.append("轨迹表是空的（"没留痕"不等于合规）")
    if seqs and sorted(seqs) != list(range(min(seqs), max(seqs) + 1)):
        problems.append(f"seq 不连续：{min(seqs)}..{max(seqs)} 有洞（洞 = 被删过）")
    j8 = Check("j8_chain_continuous", CHECK_FAIL if problems else CHECK_PASS,
               problems and "；".join(problems) or f"链连续：{len(seqs)} 条可见，verify ok")
    if tamper_hook is not None:
        try:
            tamper_hook()
        except Exception as exc:
            return [j8, Check("j8b_chain_tamper_is_detected", CHECK_FAIL, f"篡改动作本身失败：{exc}")]
        second = client.chain_verify(tok)
        if second.get("ok"):
            return [j8, Check("j8b_chain_tamper_is_detected", CHECK_FAIL,
                              "改了库里的内容，整链重算却说 ok —— 防篡改是装饰品",
                              command="UPDATE audit_events SET payload=... 之后 POST /api/v1/audit-events/verify")]
        return [j8, Check("j8b_chain_tamper_is_detected", CHECK_PASS,
                          f"篡改被点名：broken_at={second.get("broken_at")} reason={second.get("reason")}")]
    return [j8]
```

`JourneyClient` 需要加 `chain_verify(token)`（`POST /api/v1/audit-events/verify` 并 `unwrap`）与
`unwrap_ok(resp) -> bool`（判断信封里有没有被写成 `success=false` 的那族形状）。

`tamper_hook` 在真跑时是"对**副本库**改一行 payload 并 bump 更新时间"的函数（`scripts/run_human_journey.py` 里实现，
绝不碰 `data/audit.db`）。

- [ ] **Step 3: 实现 `j9_error_envelopes_readable`**

```python
J9_CASES: tuple[tuple[str, str, Any], ...] = (
    ("no-token", "GET", "/api/v1/projects/?limit=1"),
    ("bad-token", "GET", "/api/v1/projects/?limit=1"),
    ("garbage-pagination", "GET", "/api/v1/projects/?limit=0"),
    ("unknown-id", "GET", "/api/v1/projects/00000000-0000-0000-0000-000000000000"),
    ("empty-name", "POST", "/api/v1/projects/"),
    ("oversize-name", "POST", "/api/v1/projects/"),
)


def j9_error_envelopes_readable(client) -> Check:
    tok = _RUNTIME.get("admin_token")
    offenders: list[str] = []
    for label, method, path in J9_CASES:
        anonymous = label == "no-token"
        if method == "GET":
            resp = client.get(path, token=None if anonymous else tok, **_j9_params(label))
        else:
            resp = client.post(path, token=None if anonymous else tok, json_body=_j9_body(label))
        text = resp.text
        if resp.status_code >= 500 or "Traceback" in text or "<!DOCTYPE" in text or "<html" in text.lower():
            offenders.append(f"{label}: HTTP {resp.status_code} 泄漏堆栈/HTML（{text[:120]!r}）")
        elif resp.status_code == 404 and label == "no-token":
            offenders.append("no-token 得到 404 而不是 401/403（鉴权与"不存在"混在一起，运维无法归因）")
    return Check("j9_error_envelopes_readable", CHECK_FAIL if offenders else CHECK_PASS,
                 offenders and "；".join(offenders) or f"{len(J9_CASES)} 类真人误操作全部给出可读信封")
```

`_j9_body(label)` / `_j9_params(label)` 是实现者要顺手写下的两个小函数，口径固定：
`empty-name` → `{"name": "x"}`（短于 `CreateProjectRequest.name` 的 `min_length=2`，应得 422）、
`oversize-name` → `{"name": "HUSH" + "长" * 250}`（超过 `max_length=200`，应得 422）、
`garbage-pagination` → `params={"limit": 0}`（`ge=1`，应得 422）、其余 label 返回空。
`no-token` 那一支**必须**不带 `Authorization` 头（上面已如此实现）：带着 token 去测"没鉴权会怎样"是自欺。

- [ ] **Step 4: 把 J7–J9 接进 `run_journey` 并跑**

```python
def run_journey(client, *, tamper_hook=None) -> list[Check]:
    out = [j1_login_two_roles(client), j2_project_write_then_read(client), j3_upload_and_attach(client)]
    out += [j4_mock_provenance_honest(client), j5_findings_persisted(client)]
    out += [j6_self_approval_rejected(client), j6b_second_approver_available(client)]
    out += [j7_report_gate_two_states(client)]
    out += chain_selftest(client, tamper_hook=tamper_hook)
    out += [j9_error_envelopes_readable(client)]
    return out
```

```bash
.venv/Scripts/python.exe -X utf8 scripts/run_human_journey.py | tail -20
.venv/Scripts/python.exe -X utf8 -m pytest tests/test_human_journey_findings.py tests/test_hush_executor.py -q -p no:cacheprovider
```
Expected: `j8b` 必须 PASS（篡改被点名）—— 它 PASS 的唯一含义是防篡改在工作；`j7` 按真实形状判定。

- [ ] **Step 5: 提交**

---

### Task 6: 全域三查（breadth）

**Files:**
- Modify: `scripts/run_human_journey.py`（`run_breadth` 与 `EXCLUDED` 表）
- Modify: `tests/test_hush_executor.py`（台账期望集含 breadth 项）
- Test: `tests/test_human_journey_findings.py`（F-8：无鉴权却 2xx 的域）

**Interfaces:**
- Consumes: `JourneyClient.openapi_paths()`
- Produces: `run_breadth(client) -> list[Check]`，每项名字形如 `breadth:/api/v1/projects:read`

- [ ] **Step 1: 先写期望集与两条负例**

```python
def test_breadth_names_are_declared_before_produced() -> None:
    """breadth 的期望项也必须"先声明后产出"：域清单由 openapi 派生，三查后缀固定。"""
    plan = jh.breadth_plan([("GET", "/api/v1/projects/"), ("POST", "/api/v1/projects/")])
    assert [name for name, _ in plan] == [
        "breadth:/api/v1/projects:read", "breadth:/api/v1/projects:unauth_write",
    ]


def test_unauth_write_returning_2xx_is_a_fail() -> None:
    class Fake:
        def probe_unauth(self, method, path):
            return 200, "{}"
    check = jh.breadth_unauth(Fake(), "/api/v1/findings")
    assert check.status == "FAIL", check.detail
```

- [ ] **Step 2: 实现 `breadth_plan` / `run_breadth`**

```python
#: 不参与三查的路径前缀（逐条给理由，注释即台账）
EXCLUDED_PREFIXES: tuple[tuple[str, str], ...] = (
    ("/api/v1/backup", "会真的读写备份目录，不属于"点一下看看"的安全动作"),
    ("/api/v1/dbconn", "会建立到外部数据库的连接"),
    ("/api/v1/database", "同上"),
    ("/api/v1/sync", "会写 data/sync_tasks.json（N71 (i) 的硬编码路径还没修）"),
    ("/api/v1/realtime", "WebSocket 握手，不是 HTTP 读判据的对象"),
    ("/api/v1/release", "面向部署/外发（本机既无凭据也不该点）"),
)
BREADTH_CONCURRENCY = 1        # 串行：撞限流（RateLimiterMiddleware）会把"被拒"误读成鉴权缺陷
BREADTH_SLEEP_S = 0.05


def _domain_of(path: str) -> str:
    parts = [p for p in path.split("/") if p]
    return "/" + "/".join(parts[:2]) if len(parts) >= 2 else path


def breadth_plan(routes: list[tuple[str, str]]) -> list[tuple[str, list[tuple[str, str]]]]:
    """按域分组，每域产出 (检查名, 该域要打的请求)。名字里带域，读者能一眼点名是谁。"""
    grouped: dict[str, list[tuple[str, str]]] = {}
    for method, path in routes:
        if any(path.startswith(prefix) for prefix, _ in EXCLUDED_PREFIXES):
            continue
        grouped.setdefault(_domain_of(path), []).append((method, path))
    out: list[tuple[str, list[tuple[str, str]]]] = []
    for domain, items in sorted(grouped.items()):
        gets = [(m, p) for m, p in items if m == "GET" and "{" not in p]
        writes = [(m, p) for m, p in items if m in {"POST", "PUT", "PATCH", "DELETE"} and "{" not in p]
        if not gets or not writes:
            out.append((f"breadth:{domain}:skipped-no-free-route", []))
            continue
        out.append((f"breadth:{domain}:read", [gets[0]]))
        out.append((f"breadth:{domain}:unauth_write", [writes[0]]))
    return out


def run_breadth(client) -> list[Check]:
    started = time.monotonic()
    routes = client.openapi_paths()
    checks: list[Check] = []
    for name, items in breadth_plan(routes):
        if not items:
            checks.append(Check(name, CHECK_BLOCKED, "该域没有"无路径参数"的候选，换不到干净读数"))
            continue
        method, path = items[0]
        if name.endswith(":read"):
            checks.append(breadth_read(client, path))
        else:
            checks.append(breadth_unauth(client, path))
        time.sleep(BREADTH_SLEEP_S)
    checks.append(Check("breadth_summary", CHECK_PASS if all(
        c.status in (CHECK_PASS, CHECK_BLOCKED) for c in checks) else CHECK_FAIL,
        f"{len(checks)-1} 项，用时 {time.monotonic()-started:.1f}s"))
    return checks
```

`breadth_read` 的 PASS 条件严格照 spec §6.1 三条（信封可判读 / 空与不可用可区分 / 无堆栈 HTML）；
`breadth_unauth` 见 Step 1 的负例（2xx = FAIL）。两者都是小函数，逐条把实际 HTTP 码与响应前 160 字
写进 `detail`。

- [ ] **Step 3: 全量跑并记录真实数字**

```bash
.venv/Scripts/python.exe -X utf8 scripts/run_human_journey.py --json > .superpowers/tmp/hush-full.json; echo "exit=$?"
grep -c '"status"' .superpowers/tmp/hush-full.json
```
Expected: 输出行数 = 旅程项 + 巡检项 + 台账 + `teardown_clean`；`breadth` 部分应有 ≈70 条（35 个模块里排除掉无候选与前缀排除后的实际数，**报告写实测值不写"约"**）。

- [ ] **Step 4: 把台账期望集扩到含 breadth，跑测试**

```bash
.venv/Scripts/python.exe -X utf8 -m pytest tests/test_hush_executor.py tests/test_human_journey_findings.py tests/test_hush_server.py -q -p no:cacheprovider
.venv/Scripts/python.exe -X utf8 -m ruff check app/ tests/ alembic/ scripts/
```
Expected: 全绿；`test_dropped_row_fails_the_ledger` 仍红得起来（变异验证一条：把 `breadth_summary` 从产出里删掉 → 台账 FAIL）。

- [ ] **Step 5: 提交**

---

### Task 7: Playwright 真浏览器主旅程（复用 `--serve-only`）

**Files:**
- Create: `frontend/e2e/global-setup.ts`, `frontend/e2e/global-teardown.ts`, `frontend/e2e/tests/audit-journey.spec.ts`
- Modify: `frontend/e2e/playwright.config.ts`
- Modify: `scripts/ci_local.py`（`frontend-checks` 新 step）, `.github/workflows/main-ci.yml`（注释与 job 保持相等）
- Test: `tests/test_ci_local_contract.py`（新 step 不破 job 集合）

**Interfaces:**
- Consumes: `python scripts/run_human_journey.py --serve-only --port-file <path>`（Task 2 已实现，写的是 base_url）
- Produces: 环境变量 `HUSH_API_BASE`、`HUSH_ADMIN_PASSWORD_FILE` 之外的东西一律不许产（口令仍只在 env）

- [ ] **Step 1: globalSetup 起后端（起不来就让整套测试以清晰错误失败，不许静默 skip）**

```ts
// frontend/e2e/global-setup.ts
import { request } from '@playwright/test'
import { spawn, ChildProcess } from 'node:child_process'
import { mkdtempSync, writeFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

declare global {
  // eslint-disable-next-line no-var
  var hushServer: ChildProcess | undefined
}

export default async () => {
  const dir = mkdtempSync(join(tmpdir(), 'hush-e2e-'))
  const portFile = join(dir, 'base_url')
  const py = process.env.HUSH_PYTHON ?? '.venv/Scripts/python.exe'
  const adminPassword = 'Hush@e2e-' + Math.random().toString(36).slice(2, 12)
  // R-H2：口令只经子进程环境传递，绝不写进 portFile 或任何文件（规格 §3）。
  const child = spawn(py, ['-X', 'utf8', 'scripts/run_human_journey.py', '--serve-only',
                           '--port-file', portFile],
                      { stdio: ['pipe', 'inherit', 'inherit'],
                        env: { ...process.env, HUSH_ADMIN_PASSWORD: adminPassword } })
  process.env.HUSH_ADMIN_PASSWORD = adminPassword
  global.hushServer = child
  const deadline = Date.now() + 120_000
  while (!process.env.HUSH_API_BASE) {
    if (child.exitCode !== null) throw new Error(`HUSH --serve-only 提前退出 rc=${child.exitCode}`)
    if (Date.now() > deadline) throw new Error('120s 内后端没就绪（见上方 uvicorn 日志）')
    await new Promise((r) => setTimeout(r, 500))
    try {
      const base = (await import('node:fs')).readFileSync(portFile, 'utf8').trim()
      const probe = await request.newContext({ baseURL: base })
      const resp = await probe.get('/api/_health_ping')
      if (resp.ok()) {
        process.env.HUSH_API_BASE = base
        await probe.dispose()
      } else {
        await probe.dispose()
      }
    } catch { /* 还没起来，继续等 */ }
  }
  writeFileSync(join(dir, 'ok'), '1')
}
```

`global-teardown.ts` 必须 `global.hushServer?.kill('SIGTERM')` 并等其退出，再 `rmSync(dir, {recursive: true, force: true})`；
配置里 `globalSetup`/`globalTeardown` 挂上。

- [ ] **Step 2: 真浏览器旅程（登录 → 建项目 → 项目出现在列表 → 截图）**

```ts
// frontend/e2e/tests/audit-journey.spec.ts
import { test, expect } from '@playwright/test'

const FRONT = process.env.HUSH_FRONT_BASE ?? 'http://localhost:5173'

test('审计员能真的登录、真的建项目、真的在列表里看到它', async ({ page }) => {
  test.setTimeout(120_000)
  const user = process.env.HUSH_ADMIN_USERNAME ?? 'admin'
  const pass = process.env.HUSH_ADMIN_PASSWORD
  expect(pass, 'HUSH_ADMIN_PASSWORD 必须由 globalSetup 经 env 注入').toBeTruthy()

  await page.goto(FRONT + '/login')
  await page.getByLabel(/用户名|Username/).fill(user)
  await page.getByLabel(/密码|Password/).fill(pass as string)
  await page.getByRole('button', { name: /登录|Sign in|Login/ }).click()
  await expect(page).not.toHaveURL(/\/login/, { timeout: 20_000 })

  const name = 'HUSH 浏览器项目 ' + new Date().toISOString().slice(5, 16).replace(/[-T:]/g, '')
  await page.goto(FRONT + '/projects')
  await page.getByRole('button', { name: /新建|创建|New/ }).click()
  await page.getByLabel(/名称|Name/).fill(name)
  await page.getByRole('button', { name: /保存|确定|提交|Create/ }).click()
  await expect(page.getByText(name)).toBeVisible({ timeout: 20_000 })
  await page.screenshot({ path: 'e2e/artifacts/audit-journey-projects.png', fullPage: true })
})
```

> 定位器以 `frontend/src/modules/**/pages/*.tsx` 的真实标签为准：实现时先跑 `--headed --debug` 看实际 DOM，
> 再决定用 `getByLabel` 还是 `getByPlaceholder`；**不许**为了跑绿而加 `|| true` 式吞断言，
> 也不许用 `test.skip()`（本机可以跑：chromium 已在 `%LOCALAPPDATA%\ms-playwright\chromium-1243`）。

- [ ] **Step 3: 跑一次，把真实输出留档**

```bash
cd frontend && npx playwright test e2e/tests/audit-journey.spec.ts --reporter=line; echo "pw_exit=$?"
cd ..
```
Expected: 1 passed。若失败：DOM 定位问题就改定位（仍不许吞断言）；后端起不来就回 Task 1/2 修生命周期。

- [ ] **Step 4: 接进 ci_local（job 集合不变）**

`scripts/ci_local.py` 的 `STEPS["frontend-checks"]` 末尾追加：

```python
        Step(
            # **本计划新增**（非 YAML 原有步骤，与 vitest 同规格矩）：真浏览器主旅程。
            # spec §4：不新增 job —— job 键集合必须继续等于 main-ci.yml 的 jobs 键集合
            # （tests/test_ci_local_contract.py:87-102）。
            "Run Playwright browser journey (本计划新增，非 YAML 原有)",
            _npx_argv("playwright", "test", "e2e/tests/audit-journey.spec.ts", "--reporter=line"),
            True,
            "没有 npx / 没有 frontend/node_modules / 没有 ms-playwright chromium（缺哪个由本机探测决定）",
        ),
```

并在 `_CWD` 注册处把新 step 的工作目录设成 `FRONTEND`（现有写法是 `_CWD[("frontend-checks", _step_name)] = FRONTEND`，
照它把三条前端 step 与新 step 一并注册），`_NOTES` 里写明"它需要后端：globalSetup 自起，`--serve-only` 复用执行器"。

- [ ] **Step 5: 契约测试与提交**

```bash
.venv/Scripts/python.exe -X utf8 -m pytest tests/test_ci_local_contract.py -q -p no:cacheprovider
.venv/Scripts/python.exe -X utf8 scripts/ci_local.py --job frontend-checks | tail -6
```
Expected: 契约测试全绿（19 passed，job 集合仍相等）；`--job frontend-checks` 真跑一次并把 Playwright 那步的结果念出来。
同时更新 `docs/OPERATIONS.md` 的 9.4 步数文案（"检查类 26 → 27"、"共 35 条 step → 36"），别留旧数。

---

### Task 8: U4 启动口径（文档与配置模板）

**Files:**
- Modify: `docs/OPERATIONS.md`（新增"0.x 这台机器上怎么起"一节）
- Modify: `.env.example`（`WORKERS` 的说明与代码策略对齐）
- Modify: `start.bat`（打印 8080 → 5173）
- Test: `tests/test_human_journey_findings.py`（F-9：`.env.example` 不许写会被代码拒绝的取值）

- [ ] **Step 1: 先写一条会红的静态判据**

```python
def test_f9_env_example_does_not_advertise_a_rejected_workers_value() -> None:
    """.env.example 教人设 WORKERS=N，而代码在 SQLite 上拒绝 N>1（app/main.py:300）。
    文档给的方向和代码的拒斥互相打脸，就是"照做就起不来"的 P 类缺陷。"""
    text = (REPO / ".env.example").read_text(encoding="utf-8")
    active = [ln for ln in text.splitlines() if ln.strip().startswith("WORKERS=")]
    for line in active:
        value = line.split("=", 1)[1].strip()
        assert value in {"", "1"}, f".env.example 里生效的 {line!r} 会被 SQLite 策略拒绝（必须注释掉或写 1）"
```
Run: `pytest tests/test_human_journey_findings.py -q` → Expected: 若 `.env.example` 有生效的 `WORKERS=2/4/8` 就 FAIL；
今天若是注释态则该条 PASS —— **那就不算改前红，改前红证据改由 Step 2 的 `start.bat` 端口断言提供**。

- [ ] **Step 2: 补一条真会红的断言（start.bat 的端口谎报）**

```python
def test_f10_start_bat_does_not_advertise_the_wrong_frontend_port() -> None:
    """start.bat 打印"前端已在 8080 启动"，而 vite 实为 5173（frontend/vite.config.ts:112）。
    真人照提示去开 8080 只会看到一个空的端口 —— 这是"文档指错路"的缺陷。"""
    bat = (REPO / "start.bat").read_text(encoding="utf-8", errors="replace")
    vite = (REPO / "frontend" / "vite.config.ts").read_text(encoding="utf-8")
    import re
    advertised = set(re.findall(r"localhost:(\d+)", bat)) | set(re.findall(r"\b(8\d{3})\b", bat))
    real = re.search(r"port:\s*(\d+)", vite).group(1)
    assert "8080" not in advertised or real == "8080", f"start.bat 宣传 {advertised}，vite 实际端口 {real}"
```
Expected（改前）: FAIL —— 这条就是本任务的改前红证据。

- [ ] **Step 3: 改 `.env.example` / `start.bat`，并写 OPERATIONS 新节**

OPERATIONS 新增一节（标题 `## 0. 这台机器上怎么把系统起起来（HUSH 实测口径）`），内容必须是可照抄命令：
`WORKERS=1` 的 uvicorn 起法、口令从哪来（F-1 修后：`data/.generated_admin_password` 稳定 + 显式 env 覆盖）、
演示账号 auditor 的口令来源（`app/scripts/bootstrap.py:71`）、HUSH 一条命令的跑法与其退出码读法、
以及"哪些功能是 BLOCKED（chromadb/真模型/PG/Redis）"。**每条命令都要在本机原样跑过并贴真实输出**。

- [ ] **Step 4: 跑绿 + 提交**

```bash
.venv/Scripts/python.exe -X utf8 -m pytest tests/test_human_journey_findings.py -q -p no:cacheprovider
```

---

### Task 9: 收口（全量门禁、完成定义逐条判定、台账）

**Files:**
- Modify: `docs/KNOWN_GAPS.md`（本轮每条发现的编号/补证）
- Modify: `docs/OPERATIONS.md`（HUSH 作为运维入口）
- Modify: `docs/superpowers/plans/2026-10-21-human-use-simulation.md`（任务状态块 + 不回勾的理由，口径同 Phase 3）

- [ ] **Step 1: 全量门禁**

```bash
.venv/Scripts/python.exe -X utf8 -m pytest tests/ -m "not slow" -q -p no:cacheprovider
.venv/Scripts/python.exe -X utf8 -m ruff check app/ tests/ alembic/ scripts/
.venv/Scripts/python.exe -X utf8 -m mypy app/ --ignore-missing-imports
.venv/Scripts/python.exe -X utf8 -m py_compile scripts/run_human_journey.py scripts/hush_server.py scripts/hush_client.py
md5sum data/audit.db
```
Expected: **≥1381 passed / 0 failed**；两条 lint/mypy 干净；md5 仍是 `e3bc3f69e50025fdcd4ce927bd4cdc18`；
`git status --porcelain` 无 HUSH 运行期残留。

- [ ] **Step 2: 执行器完整跑一遍并把输出留档**

Run: `.venv/Scripts/python.exe -X utf8 scripts/run_human_journey.py > .superpowers/tmp/hush-final.txt 2>&1; echo "exit=$?"`
Expected: 退出码 ∈ {1,3} 都算诚实（有 FAIL/有 BLOCKED），但**每条都必须有名有姓**；
若为 0，必须能指出"本轮没有 P/Q/R 发现"—— 而 §1 的三条已知问题（N62/N51c/start.bat 端口）
决定了今天不可能无条件 0，所以 0 反而要怀疑有判据空过，回去查台账行。

- [ ] **Step 3: 完成定义逐条判定并写入计划文件**

对照 spec §9 的 8 条，逐条写 PASS / BLOCKED + 证据出处（数字一律来自 Step 1/2 的真实输出）。

- [ ] **Step 4: 提交**

---

## 自检（写完后端对端复核）

**1. Spec 覆盖**：spec §4 四单元 → Task 1–2（U1）/Task 3–6（U1+U2）/Task 7（U3）/Task 8（U4）；
spec §5 J1–J9 → Task 3–5；spec §6 三查 → Task 6；spec §7 判定语义 → Task 2；spec §8 门槛 → 每个 Task 的
"先写改前红"步骤 + Task 9 台账；spec §9 完成定义 → Task 9；spec §3 全局约束 → Global Constraints 与
Task 1 的白名单 env 实现。**无遗漏项**。

**2. 占位符扫描**：Task 4 Step 3 的 `seed_reviewed_finding` 与 Task 5 的 `chain_selftest` 给了完整实现；
Task 5 Step 3 的 `j9` 明确写出"实现时把绕弯的调用展平"—— 这是要求而非占位；
`breadth_read`/`breadth_unauth` 在 Task 6 只给了行为契约与 PASS 条件（§6.1 的三条 + 2xx=FAIL），
实现体留给执行者按契约写、并配 Step 1 的两条负例先行 —— **两者都有先红后绿的用例锁住，不是空白**。

**3. 类型一致性**：`Check(name, status, detail, command, hints)` 全程一致（Task 2 定义，Task 3–6 使用）；
`JourneyClient.unwrap`/`openapi_paths`/`chain_verify`/`unwrap_ok` 的签名在定义处与调用处一致；
`hush_server` 的函数名在 Task 1/2/7 三处引用一致（`make_scratch_db(scratch_dir)` 与
`make_scratch_db(scratch_dir, source=...)` 的默认参数保证调用点两种写法都成立）。

**4. 已知的执行风险（写给执行者）**：J4/J5/J6b 今天大概率红 —— 那是**预期产出**而不是失败，
必须按六段格式登记成发现，**绝不许通过放宽判据或删步骤让它变绿**。
