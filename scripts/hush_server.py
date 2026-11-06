#!/usr/bin/env python
"""HUSH 的服务生命周期：挑端口、复制 DB、起 uvicorn、等就绪、拆场、核对仓库没被弄脏。

被 `scripts/run_human_journey.py` 与 `frontend/e2e/global-setup.ts`（经 `--serve-only`）**同一份**
复用 —— 出现两套"怎么起服务"就是漂移的开始。

边界（每条都有常驻判据，见 tests/test_hush_server.py）：
  * 服务只连 `data/audit.db` 的一次性**副本**，原件家族的 (size, mtime_ns, ctime_ns, md5) 必须与
    运行前一致 —— 见 `db_family_fingerprint` / `fingerprint_drift`（I-6）。位置这件事由
    `make_scratch_db` 自己把关（拒绝把副本落进 `data/`、拒绝 dest == source），不再全靠调用方自觉；
  * 环境变量是**白名单**，不是继承 .env：`.env` 今天写着 WORKERS=2，而代码在 SQLite 上拒绝
    workers>1（`app/main.py:300` 实跑抛 RuntimeError），继承过来就必然起不来；
  * 起不来必须抛 ServerLifecycleError（调用方记 BLOCKED），不许裸 TimeoutError 冒到台账装配之前
    —— 那是 N89 已经修过的同族病（判据脚本不许用崩溃表达"缺东西"）。`spawn_server` 的 `Popen`
    与 `shutdown` 的**两处** `wait()` 都在这条口径里被包住（评审轮 1 的 I-4/I-5：今天这两处
    实测会逃逸裸 `FileNotFoundError` / `subprocess.TimeoutExpired`）；
  * 拆场必须真的拆干净：`remove_scratch_dir` 对"删不掉"和"路径本来就不存在"都响亮报错，
    并把残留文件名逐个列进异常文本（M-5）。

如实的边界（不是绿灯，是登记）：
  * `shutdown` 从 Task 7（R-H29）起做三件事，顺序是刻意的：
      1. **趁直接 child 还活着**把后代 PID 登记下来（`descendant_pids`）—— 父一死，进程表里
         那条父子关系就再也查不回来，所以这一步没有第二次机会；
      2. 直接 child 按原路 terminate → kill；随后对登记到的后代各发一次终止信号；
      3. **复核端口**：`port_listener_pids(handle.port)` 在窗口内仍是非空 → 抛
         `ServerLifecycleError` 并把 PID 与子孙清单一起写进异常文本。
    实测根据（修复轮 1 探针 #3/#4/#6；那批探针脚本是一次性的，留在本机 gitignored 的 scratch 树里**未入库**，读数抄在上面这几行里）：真起来的
      uvicorn(`--workers 1`) **确实有两层进程** —— `.venv/Scripts/python.exe`（uv 的重定向器，
      就是 `handle.proc.pid`）→ 真解释器 `cpython-3.12`，而**监听套接字在孩子手上**（netstat 实测归属）；
      人工造的"父 → 孙"里，父被 terminate 之后**孙仍在 LISTENING**。今天真服务拆得干净靠的是
      重定向器的 job object，不是 `shutdown` 的动作 —— 所以这里把"孩子没了"与"端口空了"分成
      两个断言，后者由 netstat 现场核，不以前者自称。
    主轮报告"workers 1 时 uvicorn 不另起 worker 子进程"这句已被探针 #6 推翻。
    口径限制（照实说）：`process_table()` 的 PowerShell 那一支只在本机 Windows 实测过，
    POSIX 的 `ps` 那一支是照形状写的**未实测**分支；`port_listener_pids` 取不到时返回 None，
    调用方一律按"未验证"处理，不许读成"没人监听"。
  * `worktree_snapshot` 只看 `git status --porcelain`，因此**看不见 gitignored 的写动作**。
    App 每次启动都会刷新 `data/.startup_report`（`app/core/startup.py:29`，实测 mtime 推进），
    而该文件被 `.gitignore` 屏蔽 —— 所以"git status 为空"只等于"tracked 没动"，不等于"没写脏"。
    运行期由 App 自己刷新、HUSH 不据此判脏的项列在 `GITIGNORED_RUNTIME_ARTIFACTS` 里。
    现场证据：本轮把 `make_scratch_db` 的 `data/` 把关摘掉做变异时，它真的往 `data/` 写了
    一个 `hush-audit.db`，而 `git status --short` 全程为空。
"""
from __future__ import annotations

import base64
import hashlib
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass, field as dataclass_field
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parent.parent
DEV_DB = REPO_ROOT / "data" / "audit.db"
DATA_DIR = REPO_ROOT / "data"
DEV_DB_EXPECTED_MD5 = "e3bc3f69e50025fdcd4ce927bd4cdc18"   # 2026-10-23 决策 A 换值后的好值（N71/N74；前一钉值 2bc291a6…）
READY_PATH = "/api/_health_ping"                            # 最外层无认证探针（app/main.py:386）
# M-1：上面那条按 `app/main.py:388` 的 docstring 明写"不依赖任何外部服务"，所以它只证明**进程活着**。
# 库连没连上、连的是不是副本，要读 /readyz 的 dependencies.database（app/main.py:459）。
DEPENDENCIES_PATH = "/readyz"
READY_TIMEOUT_DEFAULT_S = 90.0
# 运行期由 App 自己刷新、HUSH 不据此判脏的 gitignored 产物（I-6c）。
# 依据不是"应该不会动"，是实测：修复轮 1 的探针里 `data/.startup_report` 的 mtime
# 从 1792570356282965600 被推进到 1792571577342341300，而 `git status` 全程为空。
# 这些项**不许**当"仓库没被写脏"的证据用；`worktree_snapshot` 也看不见它们（gitignored）。
GITIGNORED_RUNTIME_ARTIFACTS = ("data/.startup_report",)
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
    #: N-2（Task 2 复审结转）：`spawn_server` 注进这个孩子的**一次性秘密**（口令 + 临时 SECRET_KEY）。
    #: 以前父进程拿不到 SECRET_KEY（它生成在 `build_server_env` 内部），于是 BLOCKED 行内联日志尾部时
    #: 只抹得掉口令、抹不掉密钥。句柄把这份表带回来，脱敏表就与"我们到底注入了什么"对齐。
    #: `repr=False`：`repr(handle)` 不该在任何一个日志/台账里把口令或密钥吐出来。
    ephemeral_secrets: tuple[str, ...] = dataclass_field(default=(), repr=False)


#: 会被写进子进程环境、且**必须**在日志尾部里抹掉的键名（N-2 的口径：按"注进去的秘密"算，
#: 不是按"父进程知道哪个口令"算）。
SECRET_ENV_KEYS = ("DEFAULT_ADMIN_PASSWORD", "SECRET_KEY")



def file_md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def db_family_fingerprint(db_path: Path) -> tuple[tuple[str, bool, int, int, int, str], ...]:
    """一个 SQLite 库**家族**的指纹：主文件 + 同目录下所有以它名字开头的旁路文件。

    为什么不是"只 md5 主文件"（I-6 的来由）：
      * md5 看不见只动元数据的写（`os.utime`、被别的进程打开后落一次 checkpoint 又回滚）；
      * WAL 模式的写先进 `audit.db-wal`，主文件可以纹丝不动 —— 只盯主文件的 md5 会把一次
        真实写入读成"什么都没发生"（这个口径与 `tests/conftest.py` 的 N71 哨兵同源）；
      * "原件旁边被拉出一个新文件"（`audit.db-journal`、`audit.db.hush-probe` 之类）同样是写动作，
        所以这里按**名字前缀扫**，不是只盯 `-wal/-shm` 两个固定名。
    口径：旁路文件"不存在"与"存在但 0 字节"归一成同一个形状（都不产生条目）—— 光打开一个 WAL
    库就会生成再删掉 `-wal/-shm`，按存在与否比会造出假红（N71 修那一版时实测过）。只有非空才算漂移。
    主文件不参与归一：它的 (exists, size, mtime_ns, ctime_ns, md5) 逐项算，不存在也是一条明确记录。
    """
    parent = db_path.parent
    name = db_path.name
    candidates = [db_path]
    if parent.is_dir():
        candidates.extend(sorted(p for p in parent.iterdir() if p.name != name and p.name.startswith(name)))
    entries: list[tuple[str, bool, int, int, int, str]] = []
    seen: set[str] = set()
    for path in candidates:
        if path.name in seen:
            continue
        seen.add(path.name)
        sidecar = path.name != name
        if not path.is_file():
            if sidecar:
                continue  # 不存在（或同名目录）与"0 字节"同一个形状
            entries.append((path.name, False, 0, 0, 0, ""))
            continue
        st = path.stat()
        if sidecar and st.st_size == 0:
            continue
        entries.append((path.name, True, st.st_size, st.st_mtime_ns, st.st_ctime_ns, file_md5(path)))
    return tuple(entries)


def fingerprint_drift(
    before: tuple[tuple[str, bool, int, int, int, str], ...],
    after: tuple[tuple[str, bool, int, int, int, str], ...],
) -> list[str]:
    """两次 `db_family_fingerprint` 的差集，逐项点名（文件名字段:前值:后值）。

    空列表才允许绿。执行器（Task 2）在起跑前后各取一次，把结果写进台账 —— 这句话的强度
    就是这条函数的强度，所以它自己也有判据（见 tests/test_hush_server.py 的 I-6 那组）。
    """
    if before == after:
        return []
    before_map = {entry[0]: entry for entry in before}
    after_map = {entry[0]: entry for entry in after}
    fields = ("exists", "size", "mtime_ns", "ctime_ns", "md5")
    drift: list[str] = []
    for name in sorted(set(before_map) | set(after_map)):
        b, a = before_map.get(name), after_map.get(name)
        if b is None:
            drift.append(f"{name}: 新增（原本不存在）→ {a}")
            continue
        if a is None:
            drift.append(f"{name}: 消失了（原本 {b}）")
            continue
        for index, field in enumerate(fields, start=1):
            if b[index] != a[index]:
                drift.append(f"{name}.{field}: {b[index]} → {a[index]}")
    return drift


def pick_free_port() -> int:
    """绑 0 让 OS 分配，立刻关闭。有并发竞争的可能，所以调用方起服务失败时要如实报，
    不许把"端口被占"读成"产品坏了"。"""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def port_listener_pids(port: int) -> list[str] | None:
    """谁在 LISTENING 这个端口：netstat 那些行的 PID 列（字符串原样带出，不去重不改写）。

    三态是刻意的（R-H29 的"改坏必红"要能落在观察面上）：
      * `[]`  = 现场量到了"确实没人监听"；
      * `[..]`= 有人监听，PID 逐个点名（错误信息里要能直接拿去 tasklist 查）；
      * `None`= **这台机器上量不到**（netstat 不可用/超时/输出解析不了）。
        调用方不许把 None 当 []：那正是本仓已经抓过六次的"印自己没量过的话"那一族。
    """
    try:
        proc = subprocess.run(
            ["netstat", "-ano"], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    pattern = re.compile(rf"^\s*TCP\s+\S+:{port}\s+\S+\s+LISTENING\s+(\S+)", re.MULTILINE | re.IGNORECASE)
    return [m.group(1) for m in pattern.finditer(proc.stdout)]


def process_table() -> dict[str, str] | None:
    """全量 (pid → ppid) 表。量不到返回 **None**（不是空表）—— 空表会把"谁都查不到"
    读成"这进程没有后代"，那是假绿（与 `port_listener_pids` 同一个三态口径）。

    口径只在本机 Windows 上实测过（PowerShell 的 `Get-CimInstance Win32_Process`，2026-10-23）；
    POSIX 走 `ps -eo pid=,ppid=` 那一支是照形状写的**未实测**分支。
    """
    if os.name == "nt":
        cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command",
               "Get-CimInstance Win32_Process | ForEach-Object { '{0}|{1}' -f $_.ProcessId, $_.ParentProcessId }"]
    else:
        cmd = ["ps", "-eo", "pid=,ppid="]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    table: dict[str, str] = {}
    for line in proc.stdout.splitlines():
        parts = line.replace("|", " ").split()
        if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
            table[parts[0]] = parts[1]
    return table or None


def descendant_pids(pid: int) -> list[str] | None:
    """`pid` 的**全部**后代（广度优先，带环路保护）。None = 表取不到，未验证。

    R-H7/R-H29 的根据：真起来的 uvicorn 在本机是两层进程 —— `.venv/Scripts/python.exe`
    是 uv 的重定向器（`handle.proc.pid`），监听套接字在它生出来的**真解释器**手上。
    要"拆干净"就得在孩子还活着的时候先把孙子登记下来：孩子一死，进程表里那条父子关系就查不回来了。
    """
    table = process_table()
    if table is None:
        return None
    out: list[str] = []
    queue = [str(pid)]
    seen = {queue[0]}
    while queue:
        parent = queue.pop(0)
        for child, ppid in table.items():
            if ppid == parent and child not in seen:
                seen.add(child)
                out.append(child)
                queue.append(child)
    return out


def _terminate_pid(pid: str) -> bool:
    """尽力终止一个**我们自己登记过**的 pid；成功发出信号返回 True。

    Windows 上 `os.kill` 对非 CTRL_* 信号就是 OpenProcess+TerminateProcess（硬杀，没有优雅期），
    POSIX 上是 SIGTERM。这里要的是"别留下一个连着副本库的活服务"，不是"给它写完 last call"；
    真正的保证由调用方的 `port_listener_pids()` 复核给出，不靠这一句自称。
    """
    try:
        os.kill(int(pid), signal.SIGTERM)
    except (OSError, ValueError):
        return False
    return True


def make_scratch_db(scratch_dir: Path, *, source: Path = DEV_DB) -> Path:
    """复制一份开发库到 scratch_dir，并当场核对原件 md5 没被我们动过。

    M-4：副本的位置由这里把关，不再"全靠调用方自觉"——
      * `scratch_dir` 落进 `data/` 一律拒绝：副本与原件同目录时，任何一次路径拼错都可能把
        `data/audit.db` 当靶（HUSH 的硬约束），而"同目录"本身就是最容易拼错的那一种；
      * `dest` 与 `source` 解析后同一路径一律拒绝：这一条今天不是"静默成功"，而是**裸异常逃逸**
        —— 修复轮 1 的变异 F-M4b 实测这台机器上是 `PermissionError: [WinError 32]`
        （崩在 `shutil.copy2` → `_winapi.CopyFile2`，走不到 `SameFileError`），POSIX 上则是另一种
        裸异常。台账要的是 `ServerLifecycleError`（记 BLOCKED），不是 traceback。
    两条都抛 `ServerLifecycleError` 而不是 assert —— 生产路径不许用 `-O` 能关掉的断言来表达"这不能发生"。
    """
    resolved_scratch = scratch_dir.resolve()
    data_dir = DATA_DIR.resolve()
    if resolved_scratch == data_dir or data_dir in resolved_scratch.parents:
        raise ServerLifecycleError(
            f"scratch_dir 不许落在 {data_dir} 里面：{scratch_dir} —— 副本必须与原件分目录，"
            "否则一次路径误判就把 data/audit.db 原件当靶（HUSH 硬约束）。"
        )
    dest = scratch_dir / "hush-audit.db"
    if dest.resolve() == source.resolve():
        raise ServerLifecycleError(
            f"副本路径与原件解析后是同一个文件：{dest} —— 复制自己会先把源文件清掉，绝不许可。"
        )
    if not source.exists():
        raise ServerLifecycleError(f"{source} 不存在，拿不到真实形状（未验证，不等于通过）")
    before = file_md5(source)
    scratch_dir.mkdir(parents=True, exist_ok=True)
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
    """**白名单**构造子进程环境（父环境只带 HUSH_ENV_KEYS 里的东西）。

    这一行过滤就是 Global Constraint ② 的全部实现（"不继承 .env"）：把它改成 `dict(src)`
    全量继承，`WORKERS=2`、轮转口令、`PROVE_*` 会一起进来。评审轮 1 的 I-1 记录的正是
    "这行改坏后一条判据都不红"，现在 `tests/test_hush_server.py` 用投毒基环境 + 哨兵键钉住它。
    """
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
    argv = build_server_argv(port=port, python=python)
    fh = log_path.open("w", encoding="utf-8", newline="\n")
    try:
        proc = subprocess.Popen(
            argv, cwd=str(REPO_ROOT), env=env, stdout=fh, stderr=subprocess.STDOUT,
        )
    except OSError as exc:
        # I-5：venv 没建 / 解释器路径不对是"这台机器上起不来"最典型的形态（N89 同族病）。
        # 今天它逃逸裸 FileNotFoundError [WinError 2]，台账拿的是 traceback 而不是 BLOCKED。
        # 异常文本必须点名是哪个可执行文件 —— "起不来"要能说清是谁起不来。
        raise ServerLifecycleError(
            f"子进程起不来：可执行文件 {argv[0]!r} 不可用（cwd={REPO_ROOT}，port={port}）"
            f" —— {type(exc).__name__}: {exc}"
        ) from exc
    finally:
        fh.close()  # M-3：句柄已交给子进程，父进程这一侧无论成败都要关掉（成功时握着也没法靠关闭判退出）
    return ServerHandle(
        base_url=f"http://127.0.0.1:{port}", port=port, db_path=db_path, log_path=log_path, proc=proc,
        # N-2：秘密是在这里注进去的，所以只有这里能把它交回父进程（供日志尾部脱敏）。
        ephemeral_secrets=tuple(env[k] for k in SECRET_ENV_KEYS if k in env),
    )


@contextmanager
def server_session(
    *,
    scratch_dir: Path,
    admin_password: str,
    ready_timeout_s: float = READY_TIMEOUT_DEFAULT_S,
    shutdown_grace_s: float = 20.0,
    python: str | None = None,
    source: Path | None = None,
):
    """M-2：把"起服务 → 等就绪 → 交出去 → 无论成败都拆场"收成一个出口。

    存在的理由：`spawn_server` 成功后，调用方在任何一步崩掉都会留下一个活 uvicorn 加一个
    scratch 目录，而下游 8 个任务都要各自记得 try/finally —— 那是漂移的温床。这里兜底的形状：
      * 先把 scratch_dir 建出来，后面任何一步失败都有东西可拆（`remove_scratch_dir` 对
        "路径本来就不存在"是响亮报错的，不能靠它吞掉"根本没建"）；
      * `shutdown` 与 `remove_scratch_dir` 各包一次，保证前者的残留不会让后者不被执行；
      * 拆场自己出问题一定重新抛出，不静默。
    口令仍由调用方传入（R-H1：HUSH 不轮转、不读取仓库里的口令）。

    `source` 在这里**在调用时**读 `DEV_DB`，不是 `make_scratch_db` 那种定义期绑死的默认参数：
    `def make_scratch_db(..., source: Path = DEV_DB)` 的默认值在函数定义那一刻就固化了，
    所以 `monkeypatch.setattr(hush, "DEV_DB", …)` 换不动它 —— 2026-10-25 干净检出第一次真跑
    这三条生命周期用例时，红就是这么来的（见 tests/test_hush_server.py 的 `real_dev_db`）。
    要换拷贝源，走这个参数。
    """
    scratch_dir.mkdir(parents=True, exist_ok=True)
    handle: ServerHandle | None = None
    try:
        db_path = make_scratch_db(scratch_dir, source=source if source is not None else DEV_DB)
        port = pick_free_port()
        handle = spawn_server(
            db_path=db_path,
            port=port,
            log_path=scratch_dir / "server.log",
            admin_password=admin_password,
            python=python,
        )
        wait_ready(handle, timeout_s=ready_timeout_s)
        yield handle
    finally:
        leftovers: list[str] = []
        if handle is not None:
            try:
                shutdown(handle, grace_s=shutdown_grace_s)
            except ServerLifecycleError as exc:
                leftovers.append(f"shutdown: {exc}")
        try:
            remove_scratch_dir(scratch_dir)
        except ServerLifecycleError as exc:
            leftovers.append(f"remove_scratch_dir: {exc}")
        if leftovers:
            raise ServerLifecycleError("拆场没拆干净 —— " + " ; ".join(leftovers))


def probe(url: str, *, timeout: float):
    """HUSH 自己发 HTTP 的**唯一出口**：`trust_env=False`，理由不是风格而是实测。

    这台机器的 `NO_PROXY` 是 `localhost,.localhost,127.0.0.1,127.0.0.0/8,[::1],::1`，
    而 httpx 0.28 解析这串代理豁免时会把 IPv6 那两段的 `[::1]` / `::1` 当端口去读，
    于是**请求还没出门**就抛 `InvalidURL: Invalid port: ':1]'`（2026-11-06 登记 N109；
    同一解释器只改这一个变量：含 `[::1]` ⇒ InvalidURL，换成 `localhost,127.0.0.1` ⇒
    ConnectTimeout；而 `httpx.URL(...)` 一直解析得对，所以那句报错会把人领到 URL 拼接上去找 bug）。

    为什么这里可以、也应该关掉环境：探针问的是**本模块自己 spawn 的那个回环端口**，
    走不走系统代理、有没有 .netrc 与它要证明的事（进程活着 / 库连没连）毫无关系。
    留着 trust_env 的后果不是"少一条测试"，是**一整族生命周期用例随机器代理设置变形** ——
    症状正是"2593 passed / 2 failed"这种看着像产品坏了的样子。
    新发 HTTP 的地方一律走这里，别再直接 `httpx.get`。
    """
    return httpx.get(url, timeout=timeout, trust_env=False)


def wait_ready(handle: ServerHandle, timeout_s: float = READY_TIMEOUT_DEFAULT_S) -> None:
    """等 `/api/_health_ping` 答 200。注意 M-1：那根探针明写"不依赖任何外部服务"
    （`app/main.py:388`），所以它只证明**进程活着**；库连没连上要靠 `/readyz`
    的 dependencies.database（`DEPENDENCIES_PATH`），判据在 tests 里。

    循环里第一件事是 `poll()`：进程已经退出了就该**当场**报"提前退出（rc=…）"，
    不许继续把预算烧成"90s 内没起来"这种把"崩了"报成"慢"的错误成因（I-2）。
    """
    deadline = time.monotonic() + timeout_s
    last = ""
    while time.monotonic() < deadline:
        if handle.proc.poll() is not None:
            raise ServerLifecycleError(
                f"服务进程提前退出（rc={handle.proc.returncode}）。日志尾部：\n{_tail(handle.log_path)}"
            )
        try:
            resp = probe(f"{handle.base_url}{READY_PATH}", timeout=2.0)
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


def shutdown(handle: ServerHandle, grace_s: float = 20.0, *, harvest_tree: bool = True) -> None:
    """终止 → 超时 kill → **收割后代** → 复核端口真的没人听了。

    I-4：两处 `wait()` 都要包。以前只包了 terminate 那一次，kill 之后的第二次
    直接逃逸裸 `subprocess.TimeoutExpired`，结果是旁边那条"pid=… 属残留，必须人工清"
    的 `ServerLifecycleError` 在运行时**不可达**（评审探针实测：假 proc 的 wait 恒超时
    → 冒出去的是 TimeoutExpired）。现在两个分支都能被走到，也都不是死代码。

    R-H29（Task 7 还 Task 1/2 留下的那笔树收割债）：
      * 第一件事是**趁孩子还活着**把后代登记下来（`descendant_pids`）—— 顺序错了就永远查不到，
        进程表在父进程一死就不再记录它的父子关系；
      * 直接 child 按原路 terminate→kill；随后逐个终止登记到的后代；
      * 最后**复核端口**：`port_listener_pids(handle.port)` 在窗口内仍不为空就抛
        `ServerLifecycleError` 并点名 PID。这一句是外部保证，不指望"信号发出去了"自称成功。
      * `harvest_tree=False` 是判据用的口子（只拆直接 child），常驻回归用它证明
        "无监听残留"那一步真的能红（见 tests/test_hush_server.py 的 R-H29 那组）。
    """
    tree = descendant_pids(handle.proc.pid) if harvest_tree else None
    if handle.proc.poll() is None:
        handle.proc.terminate()
        try:
            handle.proc.wait(timeout=grace_s)
        except subprocess.TimeoutExpired:
            handle.proc.kill()
            try:
                handle.proc.wait(timeout=grace_s)
            except subprocess.TimeoutExpired as exc:
                raise ServerLifecycleError(
                    f"pid={handle.proc.pid} terminate+kill 之后 {grace_s:.0f}s 内仍不到场，"
                    f"属残留，必须人工清（{type(exc).__name__}: {exc}）"
                ) from exc
    if handle.proc.poll() is None:
        raise ServerLifecycleError(f"pid={handle.proc.pid} 没能终止，属残留，必须人工清")

    if harvest_tree:
        if tree is None:
            raise ServerLifecycleError(
                f"进程表取不到（pid={handle.proc.pid} 的后代无从登记）—— 未验证不等于拆干净（R-H29）"
            )
        if tree:
            # 一次全表就够：`process_table()` 每次是一整个 PowerShell 调用，别按 pid 各问一遍。
            alive = process_table()
            for pid in tree:
                if alive is None or pid in alive:
                    _terminate_pid(pid)

    deadline = time.monotonic() + min(grace_s, 10.0)
    while True:
        holders = port_listener_pids(handle.port)
        if holders is None:
            raise ServerLifecycleError(
                f"netstat 量不到 :{handle.port} 的监听面 —— 未验证不等于没人监听（R-H29）"
            )
        if not holders:
            return
        if time.monotonic() >= deadline:
            raise ServerLifecycleError(
                f"拆场后 :{handle.port} 仍有进程在 LISTENING（netstat PID {' '.join(holders)}）—— "
                f"直接 child pid={handle.proc.pid} 已离场，所以这是**后代残留**（R-H7 说的那个形状）；"
                f"harvest_tree={harvest_tree}，登记的子孙={tree}"
            )
        time.sleep(0.25)


def worktree_snapshot(repo_root: Path = REPO_ROOT) -> list[str]:
    """`git status --porcelain` 的行列表 —— **只证明 tracked 面无新增/无改动**（I-6a）。

    它证明不了"跑一遍没在仓库里留下写动作"：gitignored 的写入一律看不见，而 App 每次启动
    都会刷新 `data/.startup_report`（`app/core/startup.py:29`，实测 mtime 推进）。
    要那句结论得用 `db_family_fingerprint` + `fingerprint_drift`（原件家族），
    加上 `GITIGNORED_RUNTIME_ARTIFACTS` 这份"已知会被 App 自己刷新、HUSH 不据此判脏"的登记。
    前后各取一次比对，差集非空 = tracked 面被写过。
    """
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


def _residue_list(path: Path) -> str:
    """把删不掉的目录里还剩什么逐个列出来（M-5：取证不必再跑一次 ls）。"""
    try:
        names = sorted(p.relative_to(path).as_posix() + ("/" if p.is_dir() else "") for p in path.rglob("*"))
    except OSError as exc:
        return f"(列不出来：{type(exc).__name__}: {exc})"
    return ", ".join(names) if names else "(空目录本身删不掉)"


def remove_scratch_dir(path: Path, timeout_s: float = 15.0) -> None:
    """删掉 scratch 目录。

    实跑（Step 5 探针）定下的形状：Windows 上刚被 terminate 的子进程还要一两秒才放开
    `hush-audit.db-wal/-shm` 的句柄，"删一次不算成就报错"会把正常的拆场误判成残留。
    所以这里是有上限的重试窗口。窗口耗尽仍在 → ServerLifecycleError —— 残留必须响亮，
    否则下一轮会把"上一轮没拆干净"读成"产品坏了"。

    M-5 收敛的两处：
      * 路径本来就不存在 → 响亮报错。传错路径静默 return 的形状，等于把"根本没拆"
        记成"拆干净了"，与 I-3 担心的"残留被吞"是同一个病的两面。
        （副作用：本函数不再幂等 —— 同一个 scratch 只许拆一次，`server_session` 已经把它
        收成一个出口，下游别在 except 和 finally 里各调一遍。）
      * 窗口耗尽 → 异常文本里逐个列出残留文件名。
    """
    if not path.exists():
        raise ServerLifecycleError(
            f"scratch 目录本来就不存在：{path} —— 是路径传错了，还是已经被拆过一遍？"
            "这里不许静默返回，否则'没东西可删'会被记成'拆场成功'。"
        )
    deadline = time.monotonic() + timeout_s
    while True:
        shutil.rmtree(path, ignore_errors=True)
        if not path.exists():
            return
        if time.monotonic() >= deadline:
            raise ServerLifecycleError(
                f"scratch 目录没删干净：{path}（{timeout_s:.0f}s 重试窗口耗尽）；"
                f"残留清单 {_residue_list(path)}"
            )
        time.sleep(0.25)


def new_admin_password() -> str:
    """一次性口令，只活在子进程环境里：绝不打印、绝不落文件、绝不入库。"""
    return "Hush@" + base64.urlsafe_b64encode(os.urandom(12)).decode("ascii").rstrip("=")
