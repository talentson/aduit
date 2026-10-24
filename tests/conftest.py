"""Round 18 — pytest 共享 fixtures。

集中管理:
  - 临时数据库
  - 默认 settings
  - FastAPI TestClient
  - Auth headers
"""
from __future__ import annotations

import hashlib
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

# 把项目根加入 path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 模块级固定测试凭据(必须在任何 Settings 实例化之前)
# 与 tests/test_e2e_core.py 中硬编码的登录密码保持一致
os.environ.setdefault("DEFAULT_ADMIN_PASSWORD", "Audit@2026!")

# ─── N71 的治本那一半：在任何 `app.*` 被 import 之前钉住进程级 DATABASE_URL ───
# 为什么必须在模块级而不是 fixture 里：`isolated_settings` 不是 autouse，而 2026-10-25
# 用造库陷阱在一棵干净检出里当场抓到的那条用例
# （`tests/test_api.py::TestAuthAPI::test_login_missing_fields`）**根本不用任何 fixture** ——
# 它在 `setup_method` 里自己 `create_app()` + `TestClient(...)`，于是拿到的是
# `Settings` 的默认值 `sqlite+aiosqlite:///./data/audit.db`，把开发库建了出来
# （size 0→348160，与整轮守卫报的数一致）。这类"绕开 fixture 的门"堵不完，
# 但进程环境变量是所有门都要经过的那一条：pydantic-settings 里 os.environ 优先于
# `.env`，所以在 conftest 顶部 setdefault 一次，`.env` 里那条指向开发库的
# `DATABASE_URL` 就再也决定不了测试连哪里。
# 用 setdefault 而不是直接赋值：显式导出过 `DATABASE_URL` 的场合（CI 的 PG job、
# 手工 `DATABASE_URL=…pytest` 的 PG 对照）**必须原样生效**，否则会把"在真 PG 上跑"
# 这些用例悄悄改成"在临时 SQLite 上跑"，那是另一种假绿。
_SESSION_DB_DIR = Path(tempfile.mkdtemp(prefix="audit_session_db_"))
_DATABASE_URL_PRESET = bool(os.environ.get("DATABASE_URL", "").strip())
os.environ.setdefault("DATABASE_URL", f"sqlite+aiosqlite:///{_SESSION_DB_DIR / 'audit.db'}")


@pytest.fixture(scope="session", autouse=True)
def cleanup_session_db_dir():
    """会话结束把那个一次性目录收掉 —— 钉住开发库不等于在 /tmp 里堆垃圾。"""
    yield
    shutil.rmtree(_SESSION_DB_DIR, ignore_errors=True)


# ─── N71 的结构性防线：会话级哨兵盯住 data/audit.db ───
# 好值当前为 e3bc3f69e50025fdcd4ce927bd4cdc18（2026-10-23 决策 A 产生的：开发态口令与库内
# admin 哈希不匹配，bootstrap 一次性重写那一行哈希 ⇒ 库换值；内容无损失，逐表计数改前后一致）。
# 前值 2bc291a6…（2026-10-21 的"存量库真修"产生，那次是 12 列补成 14 列），更早
# 34f932625de00348c203cf15c5c78369、77b52d1…；见 docs/KNOWN_GAPS.md N71/N74 与 docs/OPERATIONS.md §0.7。
# 这里只是**记账**：哨兵不硬编码它，默认以会话开始时的指纹为基线，`AUDIT_DB_EXPECTED_MD5`
# 设了才以环境变量为准（口径见下面 guard_dev_database 的 docstring）。
_DEV_DB_RELATIVE = Path("data") / "audit.db"
_DEV_DB_EXPECTED_MD5_ENV = "AUDIT_DB_EXPECTED_MD5"
# 只用来给哨兵**自证**（红/绿都得能演示）：默认盯仓库根的 data/audit.db，
# 演示触发时指向 data/audit.db 的字节级副本，原件一个字节都不碰。
_DEV_DB_PATH_ENV = "AUDIT_DB_SENTINEL_PATH"
_DEV_DB_STATE: dict[str, Any] = {}


def _dev_db_path() -> Path:
    """哨兵要盯的那个文件（默认仓库根的 data/audit.db）。"""
    raw = os.environ.get(_DEV_DB_PATH_ENV, "").strip()
    if raw:
        return Path(raw)
    return Path(__file__).resolve().parent.parent / _DEV_DB_RELATIVE


def _file_md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _dev_db_fingerprint(path: Path) -> dict[str, Any]:
    """(size, mtime_ns, md5) + WAL 旁路文件的 (size, md5)。会话首尾**各算一次**。

    为什么连 `audit.db-wal` 一起算：这台机器上的开发库是 WAL 模式（文件头第 18/19 字节
    实测 = 2），写先进 `-wal`、checkpoint 才回主文件。只盯 `audit.db` 会漏掉
    "写了、但还没落回主文件"的那一半 —— 而那正好够把一次真实写入读成"什么都没发生"。
    口径（**实测校准过，不是拍的**）：不存在与"存在但 0 字节"归一成同一个值 `(0, "")`，
    只有**非空**才算漂移。理由：2026-10-20 修这一版时实测跑 `tests/test_api.py
    tests/test_e2e_smoke.py tests/test_routing_registry.py`（27 passed，md5 与 size 全程没动），
    会话开始时 `-wal` 不存在、结束时它是 0 字节 —— 光"打开"WAL 库就会生成再删掉这两个旁路
    文件。按"存在与否"比会当场造出一个假红（第一条版本就红了，输出贴在 task-6-fix-1-report.md）。
    `-shm` 刻意不算：只读连接也会动它（它是共享索引），算进去只会造假红。
    22 MB 的 md5 每条用例算一次会把套件跑死，所以这里只在会话首尾各算一次。
    """
    st = path.stat()
    wal = path.with_name(path.name + "-wal")
    wal_state: tuple[int, str] = (0, "")
    if wal.exists():
        wal_st = wal.stat()
        if wal_st.st_size:
            wal_state = (wal_st.st_size, _file_md5(wal))
    return {
        "size": st.st_size,
        "mtime_ns": st.st_mtime_ns,
        "md5": _file_md5(path),
        "wal": wal_state,
    }


_FINGERPRINT_KEYS = ("size", "mtime_ns", "md5", "wal")


def _fingerprint_diff(before: dict[str, Any], after: dict[str, Any]) -> list[str]:
    """会话首尾两次指纹的差集 —— 哨兵唯一的判据（`tests/test_dev_db_sentinel.py` 钉住它）。"""
    return [key for key in _FINGERPRINT_KEYS if before[key] != after[key]]


@pytest.fixture(scope="session", autouse=True)
def guard_dev_database():
    """会话首尾各取一次指纹，比对 `data/audit.db` —— 一致才允许绿。

    这条 fixture 存在的理由：判据"测试绝不写开发库"在 2026-10-20 被**同一个机制**击穿两次
    （N71：第一次是 `bid_review_artifacts`，第二次是空的 `audit_seq_counter`，两次都是
    dev/test 模式下 `Database.init()` 里的 `create_all(checkfirst=True)` 直接打在 `.env`
    的开发库上），而两次都靠人肉跑 md5 才发现。机制要点：`isolated_settings` **不是 autouse**，
    所以任何没请求它的用例拿到的都是 `.env` 里那个 `./data/audit.db`。

    - 会话开始记一次 `(size, mtime_ns, md5, wal)`，结束再记一次；任何一项不一致就 raise。
    - `AUDIT_DB_EXPECTED_MD5` 设了就以它为准（会话开始时就把不吻合判成既有漂移，
      不给你"拿漂移后的值当基线"的机会）；**不设**就按运行前读到的值 —— 也就是
      "这一趟套件不许把开发库跑出漂移"。
    - 没有开发库的机器/CI：打印一行原因并跳过（跳过是**可见**的，见 pytest_terminal_summary），
      绝不静默假绿。
    - 它是**探测器**不是** prevention**：真正防住要靠把 `isolated_settings` 改成 autouse，
      那条属于最终派发（N71(iii)/(iv)）。
    """
    path = _dev_db_path()
    if not path.exists():
        _DEV_DB_STATE.update(
            status="skipped",
            path=str(path),
            reason=(
                f"{path} 不存在（CI 或空检出上没有开发库）—— 本会话无事可盯，"
                "但已武装造库陷阱：谁把它建出来谁当场红"
            ),
        )
        arm_creation_tripwire(path)
        try:
            yield
        finally:
            if _CREATION_TRIPWIRE["culprits"]:
                _DEV_DB_STATE["tripwire"] = list(_CREATION_TRIPWIRE["culprits"])
        return

    before = _dev_db_fingerprint(path)
    pinned = os.environ.get(_DEV_DB_EXPECTED_MD5_ENV, "").strip()
    if pinned and pinned != before["md5"]:
        _DEV_DB_STATE.update(status="error", path=str(path), before=before, pinned=pinned)
        raise RuntimeError(
            f"N71 哨兵：{path} 的 md5 是 {before['md5']}，与环境变量 {_DEV_DB_EXPECTED_MD5_ENV} "
            f"显式钉住的期望值 {pinned} 不符 —— 漂移在本会话**开始之前**就发生了，"
            "不是这次套件写的。先查清是谁写的（N71 的机制：`isolated_settings` 不是 autouse，"
            "没请求它的用例打的就是 .env 的开发库），确认无损后再显式更新期望值。"
        )

    _DEV_DB_STATE.update(status="monitor", path=str(path), before=before, pinned=pinned or None)
    yield
    after = _dev_db_fingerprint(path)
    _DEV_DB_STATE["after"] = after
    changed = _fingerprint_diff(before, after)
    if pinned and after["md5"] != pinned:
        changed.append(f"{os.environ.get(_DEV_DB_EXPECTED_MD5_ENV)}不符")
    if not changed:
        _DEV_DB_STATE.update(status="clean")
        return

    _DEV_DB_STATE.update(status="breach", after=after, changed=changed)
    raise RuntimeError(
        "N71 哨兵：**本趟套件把开发库当了测试库**（机制与 N71 记的两次击穿同源 —— "
        "dev/test 模式下 `Database.init()` 的 `create_all(checkfirst=True)` 打在 `.env` 的 "
        "`./data/audit.db` 上，因为 `isolated_settings` 不是 autouse，没请求它的用例照样开真库；"
        "N71 第一次是 `bid_review_artifacts`、第二次是空的 `audit_seq_counter`）。"
        f"\n  漂移项: {changed}"
        f"\n  会话前: size={before['size']} mtime_ns={before['mtime_ns']} md5={before['md5']} wal={before['wal']}"
        f"\n  会话后: size={after['size']} mtime_ns={after['mtime_ns']} md5={after['md5']} wal={after['wal']}"
        f"\n  文件  : {path}"
        "\n  怎么处置: (1) 先找出是哪条用例没隔离（`-p no:cacheprovider` 逐文件二分，"
        "或按 N71 行的清单补 `isolated_settings`）；(2) 只读核对内容有没有损失"
        "（新表是否 0 行、既有行数是否不变）；(3) 确认无损且**有意**接受新形状时，"
        f"显式设 {_DEV_DB_EXPECTED_MD5_ENV}=<新 md5> "
        "并重跑，同时把新好值写进 docs/KNOWN_GAPS.md N71 与 docs/OPERATIONS.md 8.6。"
        "不许直接把本条 fixture 关掉或删掉来『消掉』这个红。"
    )


# ─── N71 缺口的另一半：会话末的守卫能报警，但说不出"是谁" ───────────────────
# 2026-10-25 在一棵干净 worktree 里实测：`data/audit.db` 开局不存在，跑完整趟却在了
# （`audit.db.exists: False → True`、size 0 → 348160）。整轮守卫如实报了漂移，
# 却只能给出"机制大概是 N71 那一族"的猜测，指不出用例 —— 而它顺带把两条本应红的
# HUSH 用例喂绿了（有了库就能拷）。所以这里加一条**便宜到可以每条用例都问一次**的陷阱：
# 只在"开局不存在"时武装，一旦发现文件出现就当场把那条用例的名字喊出来。
#
# 为什么抓到之后要**把文件删掉**（而不是抓到第一条就闭嘴）：造库的门可能不止一条。
# 只报第一个就得一趟一趟地二分。而这条路径只在"会话开始时它不存在"时才可达 ——
# 也就是说删掉的永远是**本趟套件自己造出来的残渣**，删掉它恰恰是把检出恢复成
# 它被检出时的状态（那才是干净检出的真值）。删不掉（句柄被占）时置 stuck，
# 宁可少报也不给后面每条用例都造一个红。
_CREATION_TRIPWIRE: dict[str, Any] = {"armed": False, "path": "", "culprits": [], "stuck": False}


def arm_creation_tripwire(path: Path) -> None:
    """开局发现那个开发库**不存在**时调用：从此刻起，谁把它造出来谁就地红。"""
    _CREATION_TRIPWIRE.update(armed=True, path=str(path), culprits=[], stuck=False)


def _creation_tripwire_check(state: dict[str, Any], test_id: str, path_str: str) -> str | None:
    """纯决策函数（所以可被单测钉住）：陷阱没武装 / 已经删不掉而闭嘴 / 文件还不存在 ⇒ None。

    状态显式传进来，而不是让用例去改 `_CREATION_TRIPWIRE` —— conftest 自己的
    `pytest_runtest_teardown` 在 fixture finalizer **之前**执行，用例若把全局留在
    "武装且文件已存在"，陷阱就会抓到**它自己**，把真正的造库者顶掉。
    """
    if not state.get("armed") or state.get("stuck"):
        return None
    if not path_str or not Path(path_str).exists():
        return None
    return (
        f"N71 造库陷阱：{path_str} 在本会话开始时**不存在**，却在用例 `{test_id}` 之后出现了。"
        "\n  含义：这条用例把真实路径当成了靶（机制就是 N71 记的那一条 —— "
        "`isolated_settings` 不是 autouse，没请求它的用例拿到的都是 `.env`/默认的 "
        "`./data/audit.db`，dev/test 下 `Database.init()` 的 `create_all(checkfirst=True)` "
        "会把库直接建出来）。"
        "\n  为什么不在会话末说：会话末只能报警，指不出是谁；而在干净检出里，它还会**掩盖**"
        "另外几条依赖真库形状的用例（库被造出来后它们就'有库可拷'了）。"
        "\n  修法：给这条用例加 `isolated_settings`（或让它显式用一次性副本），"
        "不要关掉本陷阱。"
    )


def _remove_created_db(path: Path) -> None:
    """删掉本趟造出来的残渣（含 `-wal`/`-shm`），让下一个造库者也能现形。"""
    for candidate in (path, path.with_name(path.name + "-wal"), path.with_name(path.name + "-shm")):
        try:
            candidate.unlink(missing_ok=True)
        except OSError:
            pass


def pytest_runtest_teardown(item: pytest.Item) -> None:
    """每条用例结束后问一次（只 `exists()`，一条 stat 的代价）。"""
    state = _CREATION_TRIPWIRE
    path_str = str(state.get("path") or "")
    message = _creation_tripwire_check(state, item.nodeid, path_str)
    if not message:
        return
    state["culprits"].append(item.nodeid)
    _remove_created_db(Path(path_str))
    if Path(path_str).exists():
        state["stuck"] = True
    raise RuntimeError(message)


def pytest_terminal_summary(terminalreporter) -> None:
    """把哨兵的状态打在摘要里 —— 跳过也必须可见，不许静默。"""
    if _DATABASE_URL_PRESET:
        terminalreporter.write_line(
            "[N71 钉库] 进程环境里本来就导出了 DATABASE_URL ⇒ 原样尊重，不替换"
            "（CI 的 PG job、手工 `DATABASE_URL=… pytest` 的 PG 对照走这条）"
        )
    else:
        terminalreporter.write_line(
            f"[N71 钉库] DATABASE_URL 已钉到一次性目录 {_SESSION_DB_DIR} —— "
            "`.env` 里那条开发库路径决定不了测试连哪里"
        )
    status = _DEV_DB_STATE.get("status", "not-run")
    path = _DEV_DB_STATE.get("path", _dev_db_path())
    if status == "skipped":
        terminalreporter.write_line(
            f"[N71 哨兵] SKIPPED：{_DEV_DB_STATE.get('reason')}（不是绿，是没东西可盯）"
        )
        culprits = _CREATION_TRIPWIRE["culprits"]
        if culprits:
            terminalreporter.write_line(
                f"[N71 造库陷阱] 抓到 {len(culprits)} 个造库动作：" + "、".join(culprits)
                + ("（残渣删不掉，之后本陷阱已闭嘴，实际数量可能更多）" if _CREATION_TRIPWIRE["stuck"] else "")
            )
        elif _CREATION_TRIPWIRE.get("armed"):
            terminalreporter.write_line("[N71 造库陷阱] 已武装，本趟未触发（干净检出没被写过）")
    elif status == "clean":
        terminalreporter.write_line(
            f"[N71 哨兵] CLEAN：{path} 会话首尾指纹一致（md5={_DEV_DB_STATE['before']['md5']}）"
        )
    elif status == "breach":
        terminalreporter.write_line(
            f"[N71 哨兵] BREACH：{path} 被本趟套件写过了，见上面的 raise"
        )
    elif status == "error":
        terminalreporter.write_line(
            f"[N71 哨兵] PRE-EXISTING DRIFT：{path} 开局就与期望值不符"
        )
    else:
        terminalreporter.write_line("[N71 哨兵] 未运行（本会话没进过 tests/conftest.py 的会话 fixture）")


# ─── 重要:测试前清理 data/.startup.lock + 设置 SKIP_LOCK ───
@pytest.fixture(scope="session", autouse=True)
def setup_test_env():
    # 跳过文件锁(测试用 in-memory/临时 DB,不需要)
    os.environ["SKIP_STARTUP_LOCK"] = "1"
    # 测试环境强制使用 Mock LLM,避免连接 Ollama/OpenAI 重试导致超时
    os.environ.setdefault("LLM_PROVIDER", "mock")
    os.environ.setdefault("LLM_FALLBACK_PROVIDER", "mock")
    # 清理残留锁
    lock = Path("./data/.startup.lock")
    if lock.exists():
        try:
            lock.unlink()
        except Exception:
            pass
    yield
    # 清理
    os.environ.pop("SKIP_STARTUP_LOCK", None)


# ─── Settings / DB fixtures ───
@pytest.fixture(scope="session")
def project_root() -> Path:
    return Path(__file__).resolve().parent.parent


@pytest.fixture
def temp_db_dir() -> Path:
    """临时数据库目录,自动清理。"""
    d = Path(tempfile.mkdtemp(prefix="audit_test_"))
    yield d
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def isolated_settings(temp_db_dir: Path, monkeypatch):
    """隔离的 Settings 实例,使用临时 DB。"""
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{temp_db_dir}/test.db")
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(temp_db_dir / "chroma"))
    monkeypatch.setenv("UPLOAD_DIR", str(temp_db_dir / "uploads"))
    monkeypatch.setenv("LOG_LEVEL", "WARNING")
    monkeypatch.setenv("ENV", "test")

    # 清空 lru_cache
    from app.core.config import get_settings
    get_settings.cache_clear()

    from app.core.container import reset_container
    reset_container()

    settings = get_settings()
    yield settings

    # R81-R90: Dispose of the database engine before resetting the container.
    # This closes aiosqlite background threads cleanly, preventing
    # "Event loop is closed" warnings. Must happen before reset_container()
    # because reset_container() sets _container = None, making the database
    # instance unreachable.
    try:
        from app.core.container import get_container
        container = get_container()
        if container is not None and container.is_initialized("database"):
            db = container.database()
            engine = getattr(db, "_engine", None)
            if engine is not None:
                # sync_engine.dispose() is synchronous and closes all
                # pooled connections without needing a running event loop.
                engine.sync_engine.dispose()
                db._initialized = False
                db._engine = None
    except Exception:
        pass
    # 清理
    get_settings.cache_clear()
    reset_container()


# ─── FastAPI TestClient ───
@pytest.fixture
def client(isolated_settings) -> TestClient:
    """FastAPI TestClient,带隔离的 settings。"""
    # 显式导入并重置 main 模块
    from app.main import create_app
    app = create_app()
    with TestClient(app) as c:
        yield c


# ─── Auth fixtures ───
@pytest.fixture
def admin_user() -> dict[str, Any]:
    """默认管理员凭据。"""
    from app.core.config import get_settings
    s = get_settings()
    return {
        "username": s.default_admin_username,
        "password": s.default_admin_password,
    }


@pytest.fixture
def auth_headers(client: TestClient, admin_user: dict[str, Any]) -> dict[str, str]:
    """登录后拿到 Authorization headers。

    P2 修复: 原实现在登录失败时调用 pytest.skip()，导致**认证链路整体故障时
    依赖本 fixture 的全部测试被静默跳过 → CI 反而变绿**。对安全测试而言这是
    最危险的假绿来源。改为 pytest.fail()：认证坏了必须让流水线红。
    """
    r = client.post("/api/v1/auth/login", json=admin_user)
    if r.status_code != 200:
        pytest.fail(
            f"管理员登录失败 (HTTP {r.status_code})，认证链路异常: {r.text[:500]}"
        )
    token = r.json().get("data", {}).get("access_token")
    if not token:
        pytest.fail(f"登录响应中缺少 access_token: {r.text[:500]}")
    return {"Authorization": f"Bearer {token}"}


# ─── Service fixtures ───
@pytest.fixture
def container(isolated_settings):
    """获取全局容器。"""
    from app.core.container import get_container
    return get_container()


# ─── Auto-cleanup ───
@pytest.fixture(autouse=True)
def reset_global_state():
    """每个测试后清理全局状态。"""
    yield
    # 防止 lru_cache 跨测试污染
    try:
        from app.core.config import get_settings
        get_settings.cache_clear()
    except Exception:
        pass
    # R81-R90: Dispose of the database engine's connection pool before
    # resetting the container. This closes aiosqlite background threads
    # cleanly, preventing "Event loop is closed" warnings that occur when
    # the thread tries to call back into an already-closed loop.
    try:
        from app.core.container import get_container, reset_container
        container = get_container()
        if container is not None and container.is_initialized("database"):
            db = container.database()
            engine = getattr(db, "_engine", None)
            if engine is not None:
                # sync_engine.dispose() is synchronous and closes all
                # pooled connections without needing a running event loop.
                engine.sync_engine.dispose()
                db._initialized = False
                db._engine = None
        reset_container()
    except Exception:
        try:
            from app.core.container import reset_container
            reset_container()
        except Exception:
            pass
    # R51-R60: Reset slowapi rate limiter storage so rate limits don't
    # accumulate across tests (login endpoint is now rate-limited).
    try:
        from app.core.limiter import _SLOWAPI_AVAILABLE, limiter
        if _SLOWAPI_AVAILABLE and hasattr(limiter, "_limiter"):
            storage = getattr(limiter._limiter, "storage", None)
            if storage is not None and hasattr(storage, "reset"):
                storage.reset()
    except Exception:
        pass
    # Reset brute force guard so lockouts don't carry over
    try:
        from app.core.brute_force import reset_guard
        reset_guard()
    except Exception:
        pass
    # N66（Phase 2 Task 5B）：`app/core/knowledge_init._global_initializer` 是模块级单例，
    # 而"已经播种过了"这个判据（`KnowledgeInitializer._initialized`）挂在**实例**上。
    # 上面已经把 engine/container 换成新临时库了，却没人把这个实例丢掉，于是同一进程里
    # **第二条**走 `client` fixture 的用例拿到一个空的临时库、lifespan 直接跳过播种，
    # 断言照样全绿（实测：`/api/v1/knowledge/stats` 的 total 第一条 >0、第二条 ==0）。
    # 这里刻意不包 try/except —— 播种复位失败必须让套件红，静默跳过就是本条缺陷的成因。
    from app.core.knowledge_init import reset_global_initializer

    reset_global_initializer()
