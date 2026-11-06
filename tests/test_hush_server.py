"""HUSH 服务生命周期的常驻判据（计划 Task 1 + 评审轮 1 的 I-1..I-7 / M-1..M-6）。

这些用例存在的理由不是"模块能 import"，而是三条会被悄悄破坏的边界：
① 绝不写 `data/audit.db` 原件；② 起服务用的环境变量集合是**显式白名单**，不是把 .env 继承过来
（继承 .env 就等于把 WORKERS=2 与轮转口令一起拖进来）；③ 拆场必须真的拆干净——
残留一个 uvicorn 子进程或一个 scratch 目录，下一轮就会把"端口被占"读成"产品坏了"。

评审轮 1（task--review 那份）用 3 次变异证明这三条里只有①被守住：把白名单过滤改成全量继承、
把 `wait_ready` 的"提前退出"分支删掉、把 `remove_scratch_dir` 窗口耗尽后的 raise 换成 return ——
**17 条全绿**。所以下面每条新判据都按"它针对的东西被改坏时这一条必须红"来写，
并在 task-1-report.md 的"修复轮 1"里贴出每次变异的实际红项。
"""

from __future__ import annotations

import importlib.util
import os
import re
import shutil
import socket
import sqlite3
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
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

# 仅测试用的假口令，不得作为默认值写进任何产品代码（M-6；brief 指定的字面量）。
FAKE_ADMIN_PASSWORD = "Hush@2026!unit"

# `build_server_env` 显式注入/覆写的键 —— **手抄一份字面量，不从实现里读**。
# 于是实现新加一个注入键却没来这里登记时，白名单那条判据会红：
# 白名单的覆盖面必须是被人点名过的，不能是实现加一个、判据跟着默认一个。
HUSH_INJECTED_ENV_KEYS = frozenset(
    {
        "PYTHONIOENCODING",
        "ENV",
        "DEBUG",
        "WORKERS",
        "HOST",
        "PORT",
        "DATABASE_URL",
        "LLM_PROVIDER",
        "LLM_AUTO_FALLBACK_TO_MOCK",
        "EMBEDDING_PROVIDER",
        "DEFAULT_ADMIN_PASSWORD",
        "SECRET_KEY",
        "UPLOAD_DIR",
        "LOG_DIR",
        "CHROMA_PERSIST_DIR",
        "GIT_CONFIG_COUNT",
        "GIT_CONFIG_KEY_0",
        "GIT_CONFIG_VALUE_0",
    }
)

# 可识别的哨兵键（I-1）：父环境里带着它们，产物里出现任何一个就是"继承"而不是"白名单"。
SENTINEL_KEYS = ("PROVE_DEMO", "HUSH_LEAK_PROBE")

# 整轮守卫的基线：在**本文件被收集的那一刻**取，比会话 fixture 更早一点。
_DEV_DB_AT_IMPORT = hush.db_family_fingerprint(hush.DEV_DB)
# 同一时刻的路径基线：钉"会话里没人重指过这个全局"（见 test_real_dev_db_…）。
_DEV_DB_PATH_AT_IMPORT = Path(hush.DEV_DB)


@pytest.fixture(scope="session", autouse=True)
def dev_db_family_untouched_across_the_round():
    """I-6b：`data/audit.db` 原件与其 `-wal/-shm` 旁路文件的 md5/mtime 在整轮之后必须未变。

    与 `tests/conftest.py` 的 N71 哨兵是双保险，不是重复：那条盯"套件里有用例没隔离就打真库"，
    口径是 size/mtime/md5 + `-wal`；这一条多算了 `ctime_ns`、`-shm`，以及**原件旁边被拉出来的
    任何新名字**（`db_family_fingerprint` 按前缀扫，不按固定三个名）。更要紧的是它落在
    `scripts/hush_server.py` 里 —— Task 2 的执行器不是跑在 pytest 里，它只能调用函数版。

    **它的边界（2026-10-23 实测出来的，以前没人写过，读判据的人必须知道）**：这条比的是**净差**
    —— 基线在收集时取一次（见 `_DEV_DB_AT_IMPORT`），teardown 再取一次。所以"某条用例把原件库
    打开又干净关掉"这种**过程**，只要开场与收场都没有旁路文件，它在净差上是**看不见的**；
    反过来，只要上一场操作在 `data/` 里留下了 `-wal`/`-shm`，这一场就会因为"残渣被回收"而红。
    ⇒ 它红 ≠ 一定有写；它绿 ≠ 一定没人打开过原件库。要抓"谁打开了原件库"得换机制
    （会话级 autouse 包一层 `sqlite3.connect`/`aiosqlite.connect`，命中原件路径就记下测试与行号），
    那是 Task 9 的可选做，不是把这条放宽的理由。
    """
    yield
    drift = hush.fingerprint_drift(_DEV_DB_AT_IMPORT, hush.db_family_fingerprint(hush.DEV_DB))
    assert drift == [], (
        f"整轮守卫：{hush.DEV_DB} 的家族在这趟 pytest 会话里被写动了 —— {drift}。"
        "HUSH 只许读写一次性副本。若漂移项是 mtime/ctime 而 md5 没变，也要当写动作处理。"
        "两条排查方向按漂移项的形状分，别再只按第一条想："
        "①漂移项里有**主文件的 md5** ⇒ 真有一次写落到原件上，先查是哪条用例把原件当了靶"
        "（副本必须落在 scratch_dir 里，见 make_scratch_db 的 M-4 把关）；"
        "②只有 `-wal`/`-shm` **出现或消失**而主文件 md5 未变 ⇒ 多半不是本趟写的，"
        "而是上一场手工动作（例如直接对原件库跑 bootstrap）留下的旁路文件被这一场回收了 —— "
        "现量见 docs/OPERATIONS.md §0.8 那条（决策 A 之后第一次全量跑的 ERROR 就是这个形状）。"
    )


def pick_shape_source(dev_db: Path, shaped_db: Path) -> Path:
    """拷贝源怎么选：真开发库在就用它，不在就用迁移从零造的那份形状。

    抽成函数（不埋在 fixture 里）有两个理由：
      * 有真库的机器上，fixture 的合成分支永远走不到，判据若只写死在 fixture 里就没被验过；
      * 它必须**只回路径、不改 `hush.DEV_DB`** —— 只有当函数看得到"传进来的 dev_db"和
        "读到的全局"是两个东西，这条约定才测得出来（见 test_pick_shape_source_…）。
    """
    if dev_db.exists():
        return Path(dev_db)
    return Path(shaped_db)


@pytest.fixture
def real_dev_db(alembic_shaped_db: Path) -> Path:
    """三条"真起一个服务"的用例要一份**形状正确**的库当拷贝源；没有真库就用迁移造的那份。

    优先真开发库（本机）：那才是 HUSH "不许拿空库冒充" 的原意 —— 形状 + 真实行数。
    没有真库的机器（干净检出 / CI）退回 `alembic upgrade head` 从零造的形状，
    这**仍然不是拿空库冒充**：迁移序列就是形状的定义，而且这三条测的是服务生命周期
    （端口有没有人听、/readyz 的 database 是不是 connected、副本被碰而原件没被碰、拆场干净），
    一条都不依赖行数。

    2026-10-25 之前这里是一句 `pytest.skip`（D6 判据把它数进 16 条跳过里的 3 条）：
    那是"不跑了"，不是"治好了"（复审 G 条原话）。换成有来源的形状之后，
    干净检出上这三条第一次真的被执行 —— 名单里的 `skip_locations` 应当因此**变短**，
    那才是这次改动的验收方式（判据会盯：少跳一条就对不上身份表 ⇒ 红，除非同步收缩名单）。

    **这个 fixture 只回路径，不碰 `hush.DEV_DB`**（2026-10-25 干净检出的两条红教的）：
    旧版是会话级的并且 `mp.setattr(hush, "DEV_DB", …)`，两件事都是错的 ——
    ①会话级补丁漏进不请求它的用例：`test_original_db_family_is_anchored_to_the_pinned_md5`
    在运行期读 `hush.DEV_DB`，于是拿迁移库的 md5 去比钉住的好值，红在一个跟改动无关的地方；
    ②补丁本来也换不动拷贝源：`make_scratch_db` 的 `source=DEV_DB` 是定义期绑死的默认参数。
    ⇒ 现在拷贝源经 `server_session(..., source=…)` 显式传，全局保持它是谁就是谁。

    "合成"这一支不能悄悄发生：走没走合成由 `shape_source_is_synthesized()` 说得出，
    并由 `test_shape_source_falls_back_to_the_migrations_built_db` 钉住它的判定与形状。
    """
    return pick_shape_source(Path(hush.DEV_DB), alembic_shaped_db)


def shape_source_is_synthesized() -> bool:
    """服务要拷的那个源是不是"迁移造的"而非真开发库（同一个判据，别只写在注释里）。"""
    return not Path(hush.DEV_DB).exists()


def assert_shape_has_the_columns_migrations_promise(db: Path) -> None:
    """形状核对：表在、N74 那两列在、而**行数是 0**（合成形状不该假装带数据）。"""
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        tables = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
        cols = {r[1] for r in con.execute('PRAGMA table_info("audit_findings")')}
        findings = int(con.execute("select count(*) from audit_findings").fetchone()[0])
    finally:
        con.close()
    missing = {"audit_findings", "audit_events", "alembic_version"} - tables
    assert not missing, f"{db} 缺表 {sorted(missing)}：那不是生产形状，别拿它冒充"
    assert {"reviewed_by", "reviewed_at"} <= cols, sorted(cols)
    assert findings == 0, f"合成形状里竟有 {findings} 条结论：来源被换过，本用例的口径不再成立"


def test_shape_source_falls_back_to_the_migrations_built_db(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, alembic_shaped_db: Path
) -> None:
    """没有真开发库时，源必须是**迁移造的形状**而不是"没有"或空文件（#29 的底线）。

    这里自己不走 fixture 的会话缓存，而是直接核对两件事：
    判定函数说得对（真的没有原件 ⇒ 判"合成"），以及合成那份确实有形状。
    """
    monkeypatch.setattr(hush, "DEV_DB", tmp_path / "nope" / "audit.db")
    assert shape_source_is_synthesized() is True
    assert_shape_has_the_columns_migrations_promise(alembic_shaped_db)

    real = tmp_path / "audit.db"
    real.write_bytes(b"an existing dev db, however it got here")
    monkeypatch.setattr(hush, "DEV_DB", real)
    assert shape_source_is_synthesized() is False, "原件明明在，却判成合成 ⇒ 真库那一条永远测不到"


def test_synthetic_shape_is_not_accepted_from_a_non_database(tmp_path: Path) -> None:
    """合成形状的核对本身必须**能红**：给一个非数据库文件，它要当场拒。

    （复审补的一刀：`real_dev_db` 旧版只判 `exists()` ⇒ 塞一个垃圾文件能把三条用例
    推到"红在错误的地方"。现在核对的是形状，不是存在性。）
    """
    junk = tmp_path / "audit.db"
    junk.write_bytes(b"not a sqlite file at all")
    with pytest.raises(sqlite3.DatabaseError):
        assert_shape_has_the_columns_migrations_promise(junk)


class _StopBeforeSpawn(RuntimeError):
    """spy 用来在"拷库"这一步就掐断 `server_session`：不许为了测一条口径真起一个服务。"""


def _spy_make_scratch_db(seen: dict[str, object]) -> object:
    def _spy(scratch_dir: Path, *, source: Path = hush.DEV_DB) -> Path:
        seen["source"] = Path(source)
        raise _StopBeforeSpawn("spy：到此为止")

    return _spy


def test_server_session_takes_the_copy_source_from_the_argument(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`server_session(source=…)` 必须把那个源**交到手上的** `make_scratch_db`（#29 的第一条红）。

    改之前这里写的是 `make_scratch_db(scratch_dir)`，而 `def make_scratch_db(..., source: Path = DEV_DB)`
    的默认参数在**函数定义那一刻**就固化了 ⇒ 换 `hush.DEV_DB` 换不动拷贝源。
    这条用例把拷贝动作换成 spy，断言 spy 收到的就是传进去的那个路径 ——
    于是"参数被忽略、默认值说了算"这个改动会当场红，而不是等到干净检出上花 6 分钟起服务才发现。
    """
    seen: dict[str, object] = {}
    monkeypatch.setattr(hush, "make_scratch_db", _spy_make_scratch_db(seen))
    wanted = tmp_path / "explicit-source.db"
    with pytest.raises(_StopBeforeSpawn):
        with hush.server_session(
            scratch_dir=tmp_path / "s1", admin_password=FAKE_ADMIN_PASSWORD, source=wanted
        ):
            pytest.fail("spy 已经抛了，不该进到 with 体")
    assert seen["source"] == wanted, f"传了 source={wanted}，拷贝却拿到的 {seen.get('source')} —— 参数没生效"


def test_server_session_without_the_argument_reads_the_global_at_call_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """不传 `source` 时，源必须在**调用时**读 `hush.DEV_DB`（同一处改动的另一半）。

    这一条钉的是"干净检出上换全局到底有没有用"：以前没用（定义期绑定），现在有用。
    两条一起才说明 `server_session` 不再依赖模块导入的顺序。
    """
    seen: dict[str, object] = {}
    monkeypatch.setattr(hush, "make_scratch_db", _spy_make_scratch_db(seen))
    decoy = tmp_path / "call-time.db"
    monkeypatch.setattr(hush, "DEV_DB", decoy)
    with pytest.raises(_StopBeforeSpawn):
        with hush.server_session(scratch_dir=tmp_path / "s2", admin_password=FAKE_ADMIN_PASSWORD):
            pytest.fail("spy 已经抛了，不该进到 with 体")
    assert seen["source"] == decoy, (
        f"运行期把 hush.DEV_DB 换成了 {decoy}，拷贝却拿到 {seen.get('source')} —— "
        "定义期绑死的默认参数又回来了（这正是 #29 在干净检出上红的成因）"
    )


def test_real_dev_db_leaves_the_module_global_alone(
    real_dev_db: Path, tmp_path: Path
) -> None:
    """`real_dev_db` 只回路径，**不许**重指 `hush.DEV_DB`（#29 的第二条红）。

    旧版是会话级 fixture 且 `mp.setattr(hush, "DEV_DB", …)`：补丁活过用例边界，于是
    `test_original_db_family_is_anchored_to_the_pinned_md5` 在自己的机器上被喂了迁移库的 md5
    （实测 9df3959965ff949f62d2ba4986cea0d3 ≠ 钉住的 e3bc3f69e50025fdcd4ce927bd4cdc18）。
    这条故意**先**跑一次那个 fixture 再核对全局，把"补丁会漏"这条路堵死。
    """
    assert Path(hush.DEV_DB) == _DEV_DB_PATH_AT_IMPORT, (
        f"hush.DEV_DB 被从 {_DEV_DB_PATH_AT_IMPORT} 重指成了 {hush.DEV_DB} —— "
        "会话内任何用例读这个全局都会拿到假原件（md5 锚点就是这么红的）"
    )
    assert Path(real_dev_db).exists(), f"拷贝源不存在：{real_dev_db}"
    if shape_source_is_synthesized():
        assert Path(real_dev_db) != Path(hush.DEV_DB), "合成形状应当另有所在，不该顶掉原件路径"
        assert_shape_has_the_columns_migrations_promise(Path(real_dev_db))


def test_the_synthetic_branch_is_reachable_without_touching_the_global(
    tmp_path: Path, alembic_shaped_db: Path
) -> None:
    """合成分支在**有真开发库的机器上**也必须测得到：直接调 `pick_shape_source`。

    只靠上一条的话，本机（有 `data/audit.db`）永远走 fixture 的第一支，"回落到迁移形状"
    这一支就只有干净检出跑过 —— 而干净检出是判据，不是每条口径都重跑一次的回归网。
    """
    absent = tmp_path / "no-such-checkout" / "audit.db"
    assert not absent.exists()
    picked = pick_shape_source(absent, alembic_shaped_db)
    assert picked == Path(alembic_shaped_db), f"没有真库时应当回落到迁移形状，实际给了 {picked}"
    assert picked.exists() and picked != Path(hush.DEV_DB), (
        f"回落到的形状应当是那个**真实存在的迁移库**（{picked}），不是原件路径"
    )
    assert Path(hush.DEV_DB) == _DEV_DB_PATH_AT_IMPORT, "选源函数把全局改了：它只许返回值"


def _poisoned_base() -> dict[str, str]:
    """一个**故意投毒**的父环境：真 `os.environ` 的形状 + HUSH 绝不该继承的东西。

    以前这里传 `base=os.environ`，于是用例测的其实是"这台机器的 shell 干净不干净"
    （评审 I-1：白名单过滤改成全量继承后 17 条全绿）。投毒基环境让同一个改动当场可见。
    下面的口令/密钥值全是**故意投毒的假值**，只用于断言"不许渗进子进程"（M-6 同一口径）。
    """
    base = dict(os.environ)
    base.update(
        {
            "WORKERS": "2",  # .env 今天的真值（SQLite 上 workers>1 直接拒绝启动）
            "DATABASE_URL": "sqlite+aiosqlite:///./data/audit.db",  # 拿原件当靶
            "DEFAULT_ADMIN_PASSWORD": "poison-not-a-real-password",
            "SECRET_KEY": "poison-not-a-real-secret",
            "ENV": "production",
            "LLM_PROVIDER": "ollama",
            "PROVE_MIG_PG_URL": "poison",
            SENTINEL_KEYS[0]: "1",
            SENTINEL_KEYS[1]: "1",
        }
    )
    return base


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
    dev.parent.mkdir(parents=True, exist_ok=True)
    dev.write_bytes(b"A" * 1024)
    mtime_before = dev.stat().st_mtime_ns
    dest = hush.make_scratch_db(tmp_path, source=dev)
    assert dest.read_bytes() == dev.read_bytes()
    assert dest != dev
    assert dev.stat().st_mtime_ns == mtime_before, "原件 mtime 被动过 —— 复制不许写源文件"


def test_make_scratch_db_refuses_a_scratch_dir_inside_the_data_dir(tmp_path: Path) -> None:
    """M-4：副本不许与原件同目录。这里给的是仓库里**真的** `data/`，但只走到抛错为止。"""
    dev = tmp_path / "data" / "audit.db"
    dev.parent.mkdir(parents=True, exist_ok=True)
    dev.write_bytes(b"A" * 1024)

    for scratch in (REPO / "data", REPO / "data" / "hush-nested-scratch"):
        with pytest.raises(hush.ServerLifecycleError) as exc:
            hush.make_scratch_db(scratch, source=dev)
        assert "data" in str(exc.value), str(exc.value)

    assert not (REPO / "data" / "hush-audit.db").exists(), "拒绝归拒绝，不许先把副本建进 data/"
    assert not (REPO / "data" / "hush-nested-scratch").exists(), "拒绝归拒绝，不许先把目录造出来"


def test_make_scratch_db_refuses_to_copy_the_source_onto_itself(tmp_path: Path) -> None:
    """M-4 的另一半：dest 与 source 解析后同一个文件时必须当场拒绝。

    今天这条路径不是"把原件毁掉"那么简单：它当场就是一个**裸异常逃逸**（与 I-5 同族，台账拿到
    traceback 而不是 BLOCKED）。变异 F-M4b 实测这台机器上的形状是
    `PermissionError: [WinError 32] 另一个程序正在使用此文件` —— 崩在 `shutil.copy2` 里的
    `_winapi.CopyFile2`，压根走不到 `SameFileError`（POSIX 上才是另一种裸异常）。
    """
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    same = scratch / "hush-audit.db"
    same.write_bytes(b"B" * 1024)
    before = same.read_bytes()

    with pytest.raises(hush.ServerLifecycleError) as exc:
        hush.make_scratch_db(scratch, source=same)
    assert "同一个文件" in str(exc.value), str(exc.value)
    assert same.read_bytes() == before, "拒绝之前已经把源文件清空了 —— 这才是这条判据真正要防的形状"


def test_spawn_env_is_an_explicit_allowlist(tmp_path: Path) -> None:
    """起服务的环境变量必须是白名单：不能有 WORKERS=2，必须有 mock/hash/口令。

    评审轮 1 的改动只有一处：`base` 从 `os.environ` 换成 `_poisoned_base()`，
    于是这 7 条断言从"这台机器的 shell 干净不干净"变成"投毒值有没有被 HUSH 覆写掉"。
    """
    env = hush.build_server_env(
        db_path=tmp_path / "x.db", port=8123, admin_password=FAKE_ADMIN_PASSWORD, base=_poisoned_base()
    )
    assert env["WORKERS"] == "1", env.get("WORKERS")
    assert env["ENV"] == "development"
    assert env["LLM_PROVIDER"] == "mock"
    assert env["EMBEDDING_PROVIDER"] == "hash"
    assert env["DEFAULT_ADMIN_PASSWORD"] == FAKE_ADMIN_PASSWORD
    assert env["DATABASE_URL"].startswith("sqlite+aiosqlite:///")
    assert "SECRET_KEY" in env
    assert not any(k.startswith("PROVE_") for k in env)  # 别的判据脚本的 env 不许渗进来


def test_spawn_env_carries_no_parent_key_outside_the_allowlist(tmp_path: Path) -> None:
    """I-1 的牙齿：断的是**键集**，不是那几个被强制覆写的值。

    评审变异 A（`hush_server.py` 的过滤行改成 `dict(src)` 全量继承）在旧判据下全绿，理由是
    被断言的 7 个键全部落在 `env.update` 的强制覆写里 —— "继承 vs 白名单"在数学上区分不了。
    这一条把三种坏形状都关进红区：
      * 全量继承 → 基环境里不在白名单上的键（含两个哨兵）渗进来 → 红；
      * 实现新加注入键却没在 `HUSH_INJECTED_ENV_KEYS` 登记 → 红；
      * 过滤过头（一个父键都不带）→ 该带的运行时键缺失 → 红（那服务起不来，也是缺陷）。
    """
    base = _poisoned_base()
    env = hush.build_server_env(
        db_path=tmp_path / "x.db", port=8123, admin_password=FAKE_ADMIN_PASSWORD, base=base
    )
    leaked = sorted(set(env) - (set(hush.HUSH_ENV_KEYS) | HUSH_INJECTED_ENV_KEYS))
    assert leaked == [], f"父环境里不在白名单上的键渗进了子进程：{leaked}"
    for sentinel in SENTINEL_KEYS:
        assert sentinel not in env, f"哨兵键 {sentinel} 出现在子进程环境里 = 这是继承不是白名单"
    assert "PROVE_MIG_PG_URL" not in env, "别的判据脚本的 PG 靶子渗进了子进程"
    carried = sorted(set(hush.HUSH_ENV_KEYS) & set(base))
    assert carried and set(carried) <= set(env), f"白名单里的键没带过来（过滤过头）：缺 {set(carried) - set(env)}"
    # 投毒值一律不许活着（值也断一遍，与键集断言各守一种坏形状）。
    assert env["DATABASE_URL"] == f"sqlite+aiosqlite:///{(tmp_path / 'x.db').as_posix()}"
    assert env["SECRET_KEY"] != base["SECRET_KEY"], "SECRET_KEY 用的是父环境投毒的那个值"
    assert len(env["SECRET_KEY"]) == 44, "SECRET_KEY 不是这里现生成的一次性值（长度不对）"
    assert env["LLM_AUTO_FALLBACK_TO_MOCK"] == "false"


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


def test_wait_ready_reports_an_early_exit_immediately_with_rc(tmp_path: Path) -> None:
    """I-2：进程提前退出要**当场**报 rc，不许把预算烧成"没起来"。

    评审变异 B 删掉 `wait_ready` 的早退分支后 17 条全绿，而行为确实退化：
    实测 0.0s → 10.1s，成因从"提前退出（rc=3）"变成"10s 内 /api/_health_ping 没起来（ConnectTimeout）"
    —— 把"崩了"报成"慢"，台账会记错 BLOCKED 的理由。默认预算 90s ⇒ 每个起不来的服务都要烧满 90 秒。
    所以这里两条都要断：文本含 rc=3，**且**耗时远小于 timeout。
    """
    proc = subprocess.Popen([sys.executable, "-X", "utf8", "-c", "import sys;sys.exit(3)"])
    handle = hush.ServerHandle(
        base_url="http://127.0.0.1:1", port=1, db_path=tmp_path / "x.db", log_path=tmp_path / "x.log", proc=proc
    )
    assert handle.proc.wait(timeout=10) == 3, "子进程没按预期退出（rc=3），这条用例的前提没了"
    started = time.monotonic()
    with pytest.raises(hush.ServerLifecycleError) as exc:
        hush.wait_ready(handle, timeout_s=10.0)
    elapsed = time.monotonic() - started
    text = str(exc.value)
    assert "提前退出" in text, text
    assert "rc=3" in text, f"异常没点名退出码：{text}"
    assert elapsed < 1.0, f"提前退出却花了 {elapsed:.1f}s（预算 10.0s）—— 说明走的是超时分支，不是 rc 分支"


def test_spawn_server_raises_lifecycle_error_naming_the_executable(tmp_path: Path) -> None:
    """I-5：解释器路径不存在 → 必须是 ServerLifecycleError，且要能说清是谁起不来。

    评审探针实测今天逃逸裸 `FileNotFoundError [WinError 2]`（N89 同族病：该记 BLOCKED 的地方给 traceback）。
    这条用例走的是真 `Popen`，不是 mock —— 所以它测到的是这台机器上的真实错误类型。
    """
    bogus = tmp_path / "not-a-real-python.exe"
    with pytest.raises(hush.ServerLifecycleError) as exc:
        hush.spawn_server(
            db_path=tmp_path / "x.db",
            port=hush.pick_free_port(),
            log_path=tmp_path / "server.log",
            admin_password=FAKE_ADMIN_PASSWORD,
            python=str(bogus),
        )
    text = str(exc.value)
    assert "子进程起不来" in text, text
    assert "not-a-real-python.exe" in text, f"异常没点名是哪个可执行文件：{text}"


def test_spawn_server_closes_the_log_handle_when_popen_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """M-3：`fh.close()` 以前排在 `Popen` **之后**，Popen 抛错就跳过 → 父进程泄漏日志句柄。"""
    handed_over: list[object] = []

    def boom(*args, **kwargs):
        handed_over.append(kwargs.get("stdout"))
        raise FileNotFoundError(2, "模拟：解释器路径不存在")

    monkeypatch.setattr(hush.subprocess, "Popen", boom)
    log_path = tmp_path / "server.log"
    with pytest.raises(hush.ServerLifecycleError):
        hush.spawn_server(
            db_path=tmp_path / "x.db", port=8123, log_path=log_path, admin_password=FAKE_ADMIN_PASSWORD
        )
    assert handed_over and handed_over[0] is not None, "fake Popen 没拿到日志句柄，这条用例没测到任何东西"
    assert handed_over[0].closed is True, "Popen 失败后父进程还握着日志句柄 —— 句柄泄漏（M-3）"


class _StuckProc:
    """I-4 的假进程：terminate/kill 都"调用了但没用"，两次 wait 都超时。"""

    pid = 424242

    def __init__(self) -> None:
        self.terminated = 0
        self.killed = 0

    def poll(self) -> None:
        return None

    def terminate(self) -> None:
        self.terminated += 1

    def kill(self) -> None:
        self.killed += 1

    def wait(self, timeout: float | None = None) -> int:
        raise subprocess.TimeoutExpired(cmd="uvicorn", timeout=timeout)


class _ZombieProc(_StuckProc):
    """kill 后 wait 正常返回，但 `poll()` 仍说"还活着"（回收不到的那一种）。"""

    def wait(self, timeout: float | None = None) -> int:
        return 0


def _handle_for(proc: object, tmp_path: Path) -> hush.ServerHandle:
    return hush.ServerHandle(
        base_url="http://127.0.0.1:1", port=1, db_path=tmp_path / "x.db", log_path=tmp_path / "x.log", proc=proc
    )


def test_shutdown_converts_a_stuck_process_into_lifecycle_error(tmp_path: Path) -> None:
    """I-4：`kill()` 之后那第二次 `wait()` 以前不包 → 裸 `subprocess.TimeoutExpired` 冒出去。

    后果不止是类型不对：`hush_server.py` 里"pid=… 没能终止，属残留，必须人工清"那条
    在运行时**不可达**（评审原话：标着 pragma: no cover 的"防御"，实际是把裸异常交给调用方）。
    """
    proc = _StuckProc()
    handle = _handle_for(proc, tmp_path)
    with pytest.raises(hush.ServerLifecycleError) as exc:
        hush.shutdown(handle, grace_s=0.2)
    assert not isinstance(exc.value, subprocess.TimeoutExpired)
    text = str(exc.value)
    assert "424242" in text and "残留" in text, text
    assert (proc.terminated, proc.killed) == (1, 1), f"terminate/kill 没各走一次：{proc.terminated}/{proc.killed}"


def test_shutdown_is_loud_when_the_child_refuses_to_disappear(tmp_path: Path) -> None:
    """I-4 的第二半：wait 回来了但 `poll()` 仍说活着 → 那条"必须人工清"现在真能走到（不再是死代码）。"""
    proc = _ZombieProc()
    handle = _handle_for(proc, tmp_path)
    with pytest.raises(hush.ServerLifecycleError) as exc:
        hush.shutdown(handle, grace_s=0.2)
    assert "没能终止" in str(exc.value), str(exc.value)
    assert "424242" in str(exc.value), str(exc.value)


def test_remove_scratch_dir_deletes_a_normal_directory(tmp_path: Path) -> None:
    """I-3(a)：正常目录必须被删净（这一句以前没有任何常驻判据调用过 `remove_scratch_dir`）。"""
    target = tmp_path / "hush-run-1"
    (target / "nested").mkdir(parents=True)
    (target / "hush-audit.db").write_bytes(b"A" * 64)
    (target / "nested" / "server.log").write_text("x", encoding="utf-8")
    hush.remove_scratch_dir(target, timeout_s=2.0)
    assert not target.exists(), f"正常目录没删干净：{list(target.rglob('*'))}"


def test_remove_scratch_dir_is_loud_when_the_window_runs_out_and_lists_residue(tmp_path: Path) -> None:
    """I-3(b) + M-5：真删不掉的残留要响亮，并把残留文件名逐个列进异常文本。

    构造方式不是猜的：本轮探针 #23（一次性脚本，留在本机 gitignored 的 scratch 树里，未入库）实测 Windows 上
    只读文件能让 `rmtree(ignore_errors=True)` 无效、目录始终还在；POSIX 上则靠只读子目录
    达到同样效果。两种一起造，两个平台都有真残留。评审变异 C（把 raise 换成 return）
    在旧判据下 17 条全绿 —— 那正是 D3 改动保护的那条语义没人守。
    """
    target = tmp_path / "hush-stuck"
    target.mkdir()
    stuck = target / "readonly.db-wal"
    stuck.write_bytes(b"locked")
    inner_dir = target / "nested"
    inner_dir.mkdir()
    (inner_dir / "inner.db").write_bytes(b"y" * 8)
    os.chmod(stuck, stat.S_IREAD)                      # Windows：只读文件删不掉
    os.chmod(inner_dir, stat.S_IREAD | stat.S_IXUSR)   # POSIX：只读目录里的项删不掉
    try:
        with pytest.raises(hush.ServerLifecycleError) as exc:
            hush.remove_scratch_dir(target, timeout_s=0.5)
        text = str(exc.value)
        assert "没删干净" in text, text
        assert "重试窗口耗尽" in text, text
        assert str(target) in text, f"异常没带上是哪个目录：{text}"
        listed = [n for n in ("readonly.db-wal", "nested/inner.db", "inner.db", "nested/") if n in text]
        assert listed, f"残留必须逐个点名（M-5），实际异常文本：{text}"
    finally:
        os.chmod(stuck, stat.S_IREAD | stat.S_IWRITE)
        os.chmod(inner_dir, stat.S_IRUSR | stat.S_IWUSR | stat.S_IXUSR)
        shutil.rmtree(target, ignore_errors=True)


def test_remove_scratch_dir_is_loud_when_the_path_was_never_there(tmp_path: Path) -> None:
    """M-5：路径本来就不存在时今天是静默 `return` —— 传错路径会被记成"拆场成功"。"""
    ghost = tmp_path / "hush-never-created"
    assert not ghost.exists()
    with pytest.raises(hush.ServerLifecycleError) as exc:
        hush.remove_scratch_dir(ghost, timeout_s=0.5)
    text = str(exc.value)
    assert "本来就不存在" in text, text
    assert "hush-never-created" in text, f"异常没带上是哪个路径：{text}"


def test_shutdown_terminates_the_child_it_was_given(tmp_path: Path) -> None:
    """I-7：用例名改到它**实际断言**的事上（原名里的两半都没断言）。

    原名是 `test_shutdown_kills_process_tree_and_removes_scratch`，而评审第 6 节点：
      * "kills process tree" 是空的 —— 被测进程是叶子进程，而 `shutdown` 本来也只做单进程
        terminate→kill，没有树收割；
      * "removes_scratch" 是空的 —— `ServerHandle` 根本没有 scratch 概念，删除动作在另一个
        函数里，而那个函数当时没被任何用例调用过；
      * marker 文件写了却从不读，是死代码。
    本轮探针 #3 实测"树"这一半**做不到**：给 `shutdown` 一个派了孙进程的父进程，父没了、
    孙仍在 127.0.0.1:10624 LISTENING。所以按 brief 给的第二个选项如实改名，不留在一个比断言强的名字上。
    而且探针 #6 把主轮报告"workers 1 时 uvicorn 不另起子进程"这句也推翻了：真服务是两层进程
    （`.venv/Scripts/python.exe` 这个 uv 重定向器 = `proc.pid` → 真解释器，**监听套接字在孩子手上**）；
    terminate 重定向器后孩子确实跟着退了（连测两次），但那是 job object 的性质，不是 `shutdown` 的动作。
    所以树那一半的可观测后果放在
    `test_server_session_leaves_no_listening_port_and_no_scratch_dir` 里断（端口没人接 = 孩子也没了）。
    scratch 那一半同上。
    """
    marker = tmp_path / "child"
    code = f"import time;open(r'{marker}','w').write('x');time.sleep(30)"
    proc = subprocess.Popen([sys.executable, "-c", code])
    handle = hush.ServerHandle(
        base_url="http://127.0.0.1:1", port=1, db_path=tmp_path / "x.db", log_path=tmp_path / "x.log", proc=proc
    )
    deadline = time.monotonic() + 10.0
    while not marker.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert marker.exists() and marker.read_text(encoding="utf-8") == "x", "子进程没跑到写 marker 那一步，前提没了"
    hush.shutdown(handle, grace_s=10.0)
    assert handle.proc.poll() is not None, "子进程还活着就是残留"


def test_server_session_leaves_no_listening_port_and_no_scratch_dir(
    tmp_path: Path, real_dev_db: Path
) -> None:
    """I-7 的第二半 + M-2：真起一个 uvicorn，出去之后端口没人听、scratch 没了，
    而且**用例体自己崩了也必须拆干净**。

    这条是全量拆场判据：`shutdown` + `remove_scratch_dir` 串起来跑一次真服务（评审建议 2(b)），
    用例名的两半各配一条断言。成本 ≈ 一次真起停（实测 6~7s）。
    为什么"端口没人接"这条不是凑数：探针 #6 实测真服务的**监听套接字在子进程手上**
    （uv 的 `.venv/Scripts/python.exe` 重定向器 → 真解释器），所以端口能连上 = 孩子还活着，
    这一条断的是树的可观测后果，而不是一句口号。
    `real_dev_db` 是**拷贝源**，显式经 `source=` 传进 `server_session`：它不是摆设，也不靠
    换全局生效（换不动，见该 fixture 的文档）。没有真库的机器上它是迁移从零造的形状，
    所以这条在干净检出上真的跑 —— 这里不该再出现"没有真库就跳过"。
    """
    scratch = tmp_path / "hush-real-run"

    class _CallerCrash(RuntimeError):
        """模拟调用方拿到服务之后崩在中间某一步 —— M-2 要防的就是这个形状。"""

    handle = None
    started = time.monotonic()
    with pytest.raises(_CallerCrash) as raised:
        with hush.server_session(
            scratch_dir=scratch,
            admin_password=FAKE_ADMIN_PASSWORD,
            ready_timeout_s=90.0,
            source=real_dev_db,
        ) as h:
            handle = h
            resp = hush.probe(f"{handle.base_url}{hush.READY_PATH}", timeout=5.0)
            assert resp.status_code == 200, f"with 体内 {handle.base_url} 已经不在服务了：{resp.status_code}"
            raise _CallerCrash("调用方在 with 体里崩了")
    assert "调用方在 with 体里崩了" in str(raised.value), (
        f"拆场异常把调用方原本的成因盖掉了（实际抛 {type(raised.value).__name__}）—— 台账会记错理由"
    )
    assert handle is not None
    assert handle.proc.poll() is not None, "调用方崩了却没 shutdown = 机器上留了一个连副本库的 uvicorn"
    assert not scratch.exists(), f"scratch 目录还在 = 上一轮没拆干净：{list(scratch.iterdir()) if scratch.exists() else []}"
    refused = None
    with socket.socket() as probe:
        probe.settimeout(3.0)
        try:
            probe.connect(("127.0.0.1", handle.port))
        except OSError as exc:
            refused = type(exc).__name__
    assert refused is not None, f"端口 {handle.port} 拆场之后仍有人接（{refused}）"
    assert time.monotonic() - started < 120.0, "真起停烧了超过 120s，超时口径得重估"


def test_server_session_removes_the_scratch_dir_when_the_spawn_fails(
    tmp_path: Path, real_dev_db: Path
) -> None:
    """M-2 的另一半：连 `Popen` 都失败了，scratch 也不许留下（否则下一轮 ls 到一堆目录）。

    `real_dev_db` 是拷贝源：`server_session` 第一步就是拷库，拷不到会在"spawn 失败"之前就抛，
    那时断 `"子进程起不来"` 会红在错误的理由上 —— 台账会记错成因。所以源显式传进来。
    """
    scratch = tmp_path / "hush-spawn-fails"
    with pytest.raises(hush.ServerLifecycleError) as exc:
        with hush.server_session(
            scratch_dir=scratch,
            admin_password=FAKE_ADMIN_PASSWORD,
            python=str(tmp_path / "not-a-real-python.exe"),
            source=real_dev_db,
        ):
            pytest.fail("spawn 明明失败了，却进到了 with 体里")
    assert "子进程起不来" in str(exc.value), str(exc.value)
    assert not scratch.exists(), f"起服务失败后 scratch 没被拆掉：{list(scratch.iterdir())}"


def test_readyz_proves_the_database_is_connected_and_it_is_the_scratch_copy(
    tmp_path: Path, real_dev_db: Path
) -> None:
    """M-1：就绪 ≠ 连上副本库。`/api/_health_ping` 的 docstring 明写"不依赖任何外部服务"。

    实测两半（`app/main.py:388` 与 `:459`）：
      1) `/readyz` 的 `dependencies.database` 必须是 ok，且 detail 里 status == connected；
      2) "连的是副本"**不能靠读 URL 断言** —— 本轮探针打印过它的 database 字段是
         `{"name":"database","status":"ok","detail":{"status":"connected"}}`，一个路径都没有
         （`app/infrastructure/database.py:219` 的 health() 只回状态）。
         所以这里用**副作用的不对称**来证：服务在的时候副本家族（hush-audit.db 及 -wal/-shm）
         指纹动了，而拷贝源纹丝不动。这比读一个 URL 字符串强 ——
         把 DATABASE_URL 指到别处，副本就不会被碰，而 `_health_ping` 照样 200。

    2026-10-25 干净检出后补的口径：源用 `real_dev_db`（这条真正拷的那个文件），不用全局
    `hush.DEV_DB` —— 后者在干净检出里不存在，两次指纹都是"不存在"，drift 恒为 [] 就绿得没内容。
    源这一侧只比 md5：会话级共享的形状库可能被别人的只读打开留下 `-shm`，那不是"服务写到了源上"，
    把它算进断言会红在无关的地方（副本那一路仍比整个家族，因为"副本被碰"要抓的正是旁路文件）。
    """
    scratch = tmp_path / "hush-readyz"
    scratch.mkdir()
    db = hush.make_scratch_db(scratch, source=real_dev_db)
    assert db.name == "hush-audit.db"
    copy_before = hush.db_family_fingerprint(db)
    source_md5_before = hush.file_md5(real_dev_db)
    port = hush.pick_free_port()
    handle = hush.spawn_server(
        db_path=db, port=port, log_path=scratch / "server.log", admin_password=FAKE_ADMIN_PASSWORD
    )
    try:
        hush.wait_ready(handle, timeout_s=90.0)
        copy_live = hush.db_family_fingerprint(db)
        resp = hush.probe(f"{handle.base_url}{hush.DEPENDENCIES_PATH}", timeout=15.0)
        assert resp.status_code == 200, f"/readyz 回了 {resp.status_code}：{resp.text[:200]}"
        database = resp.json()["dependencies"]["database"]
        assert database["status"] == "ok", f"/readyz 的 database 不是 ok：{database}"
        assert database["detail"]["status"] == "connected", f"库没连上却被当成就绪：{database}"
        assert hush.fingerprint_drift(copy_before, copy_live), (
            f"服务跑了一轮而副本家族指纹没动（{db}）—— 它连的不是这份副本，"
            "而 _health_ping 依然会回 200，所以这条必须断"
        )
        assert hush.file_md5(real_dev_db) == source_md5_before, (
            f"服务把拷贝源 {real_dev_db} 改了（md5 {source_md5_before} → {hush.file_md5(real_dev_db)}）"
            "—— 它连的不是副本，而是被拷的那个库本身"
        )
    finally:
        hush.shutdown(handle, grace_s=20.0)
        hush.remove_scratch_dir(scratch, timeout_s=15.0)


def test_worktree_snapshot_only_sees_tracked_and_untracked_never_gitignored(tmp_path: Path) -> None:
    """I-6a：这条判据真正的强度 —— 只看 `git status --porcelain`，所以它证明的是
    "tracked 面无新增/无改动"，**不是**"跑一遍没在仓库里留下写动作"。

    评审 I-6 的现场：App 每次启动都刷新 `data/.startup_report`（被 .gitignore 屏蔽），
    两次真起停都推进了它的 mtime，而 `git status --short` 全程为空。
    所以在临时仓库里把三种面各造一个：tracked 改动、未跟踪新文件、gitignored 新文件。
    前两个必须看见，第三个必须看不见 —— 看不见这件事本身就是这里要登记的事实。
    """
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args], cwd=str(repo), capture_output=True, text=True, encoding="utf-8", timeout=120
        )

    assert git("init", "-q", "--initial-branch=main").returncode == 0, git("init", "-q", "--initial-branch=main").stderr
    git("config", "user.email", "hush@example.invalid")
    git("config", "user.name", "HUSH probe")
    (repo / ".gitignore").write_text("*.ignored\n", encoding="utf-8")
    (repo / "tracked.py").write_text("A\n", encoding="utf-8")
    assert git("add", ".gitignore", "tracked.py").returncode == 0
    assert git("commit", "-q", "-m", "base").returncode == 0
    assert hush.worktree_snapshot(repo) == [], "干净仓库不该有任何行"

    (repo / "tracked.py").write_text("B\n", encoding="utf-8")
    (repo / "new_untracked.py").write_text("C\n", encoding="utf-8")
    (repo / "runtime.ignored").write_text("D\n", encoding="utf-8")   # gitignored 的运行期写入
    lines = hush.worktree_snapshot(repo)
    text = "\n".join(lines)
    assert "tracked.py" in text, lines
    assert "new_untracked.py" in text, "未跟踪的新文件必须看得见（否则'写脏'更藏不住）"
    assert "runtime.ignored" not in text, (
        "gitignored 的运行期写入不该出现在这里 —— 它正是 I-6 说的'看不见'。"
        "要判'仓库没被写脏'还得配 db_family_fingerprint，别只拿这条当绿灯。"
    )
    assert len(lines) == 2, lines


def test_db_family_fingerprint_sees_a_metadata_only_touch(tmp_path: Path) -> None:
    """I-6b 的牙齿之一：md5 一模一样的写（只动 mtime）也必须被指纹看见 —— md5 单看不够。"""
    fake = tmp_path / "audit.db"
    fake.write_bytes(b"A" * 512)
    before = hush.db_family_fingerprint(fake)
    st = fake.stat()
    os.utime(fake, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
    after = hush.db_family_fingerprint(fake)
    assert hush.file_md5(fake) == before[0][5], "这条用例的前提是 md5 没变"
    drift = hush.fingerprint_drift(before, after)
    assert any("mtime_ns" in item for item in drift), f"只动元数据的写没被抓到：{drift}"


def test_db_family_fingerprint_sees_new_sidecars_but_not_empty_ones(tmp_path: Path) -> None:
    """I-6b 的牙齿之二：原件旁边被拉出一个**新名字**也要看得见；而 0 字节的 WAL 旁路不算漂移。

    按名字前缀扫（不是只盯 -wal/-shm 两个固定名）的理由：`audit.db-journal` 这种新旁路
    同样是"动过原件家族"。0 字节的 -wal/-shm 归一成"不存在"，口径抄 N71 哨兵的实测结论 ——
    光打开一个 WAL 库就会生成再删掉它们，按存在与否比会造出假红。
    """
    fake = tmp_path / "audit.db"
    fake.write_bytes(b"A" * 512)
    before = hush.db_family_fingerprint(fake)

    (tmp_path / "audit.db-shm").write_bytes(b"")  # 存在，但 0 字节
    assert hush.fingerprint_drift(before, hush.db_family_fingerprint(fake)) == [], (
        "0 字节旁路被当成漂移 —— 那每次真起停都会假红（N71 校准过的口径不许破）"
    )
    (tmp_path / "audit.db-shm").unlink()

    (tmp_path / "audit.db-journal").write_bytes(b"Z" * 16)  # 非空的新名字
    drift = hush.fingerprint_drift(before, hush.db_family_fingerprint(fake))
    assert any("audit.db-journal" in item for item in drift), f"非空新旁路没被抓到：{drift}"

    settled = hush.db_family_fingerprint(fake)
    (tmp_path / "audit.db-journal").unlink()
    gone = hush.fingerprint_drift(settled, hush.db_family_fingerprint(fake))
    assert any("audit.db-journal" in item for item in gone), f"旁路被删掉同样是写动作，却没报漂移：{gone}"


def test_fingerprint_drift_is_empty_only_when_nothing_moved(tmp_path: Path) -> None:
    """整轮守卫的判定函数本身：不许"永远返回空列表"，也不许把没动的项报成漂移。"""
    fake = tmp_path / "audit.db"
    fake.write_bytes(b"A" * 512)
    same = hush.db_family_fingerprint(fake)
    assert hush.fingerprint_drift(same, hush.db_family_fingerprint(fake)) == []
    fake.write_bytes(b"B" * 700)  # 换了内容也换了长度：md5 与 size 两项都该报出来
    drift = hush.fingerprint_drift(same, hush.db_family_fingerprint(fake))
    assert any("md5" in item for item in drift), drift
    assert any("size" in item for item in drift), drift
    fake.unlink()
    gone = hush.fingerprint_drift(hush.db_family_fingerprint(fake), hush.db_family_fingerprint(fake))
    assert gone == [], gone


def test_original_db_family_is_anchored_to_the_pinned_md5() -> None:
    """I-6b 的锚点：原件家族的 md5 必须就是 `DEV_DB_EXPECTED_MD5`。
    没有开发库的机器/CI 上，指纹必须老实报"不存在"，而不是拿 0 字节冒充真库。
    """
    entries = {entry[0]: entry for entry in hush.db_family_fingerprint(hush.DEV_DB)}
    main = entries[hush.DEV_DB.name]
    if main[1] is False:
        assert main == (hush.DEV_DB.name, False, 0, 0, 0, ""), main
        return
    assert main[5] == hush.DEV_DB_EXPECTED_MD5, f"原件 md5 与钉住的好值不符：{main[5]}"


def test_gitignored_runtime_artifacts_are_declared_where_the_app_writes_them() -> None:
    """I-6c：不许假装 `data/.startup_report` 没被动过 —— 它是 App 每次启动自己刷新的项，
    HUSH 不据此判脏，但必须**登记**它。这里钉两件事：
      * App 的写入路径变了 → 登记表必须同步（从 `app/core/startup.py` 现读，不靠注释）；
      * 这些项确实被 gitignore 屏蔽，否则它们就该由 `worktree_snapshot` 报出来（那才是真·写脏）。
    """
    source = (REPO / "app" / "core" / "startup.py").read_text(encoding="utf-8")
    match = re.search(r'_STARTUP_REPORT_PATH\s*=\s*Path\("([^"]+)"\)', source)
    assert match, "app/core/startup.py 里找不到 _STARTUP_REPORT_PATH —— App 的运行期报告落点变了，I-6c 的登记表要同步"
    rel = match.group(1).lstrip("./")
    assert rel in hush.GITIGNORED_RUNTIME_ARTIFACTS, (
        f"App 每次启动都会刷新 {rel}，而 GITIGNORED_RUNTIME_ARTIFACTS 没登记它 —— "
        "于是下游会把'git status 为空'误读成'跑一遍没写动作'（评审 I-6 的原病）"
    )
    check = subprocess.run(
        ["git", "-c", f"safe.directory={REPO}", "check-ignore", "-v", rel],
        cwd=str(REPO),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert check.returncode == 0, f"{rel} 不再被 gitignore 屏蔽了（rc={check.returncode}）：{check.stdout} {check.stderr}"

# ─────────── Task 7 WI-2（R-H29）：拆场要收割后代，并复核端口真的空了 ───────────

#: 被测的"孙子"形状：自己绑一个空闲端口开始 LISTENING，把 (pid, port) 报给父进程，然后睡。
_LISTENER_CODE = (
    "import os, socket, sys, time\n"
    "s = socket.socket()\n"
    "s.bind(('127.0.0.1', 0))\n"
    "s.listen(1)\n"
    "print('%d %d' % (os.getpid(), s.getsockname()[1]), flush=True)\n"
    "time.sleep(300)\n"
)
#: 中间那一层：真起一个上面的监听者，把它的 (pid, port) 转印给自己 stdout，然后睡。
_PARENT_CODE = (
    "import subprocess, sys, time\n"
    "child = subprocess.Popen([sys.executable, '-c', {!r}], stdout=subprocess.PIPE, text=True)\n"
    "print(child.pid, child.stdout.readline().strip(), flush=True)\n"
    "time.sleep(300)\n"
)


def _wait_for_line(stream, timeout_s: float = 30.0) -> str:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        line = stream.readline()
        if line.strip():
            return line.strip()
    raise AssertionError(f"{timeout_s:.0f}s 内没读到子进程的任何输出（前置没成立，不是被测行为）")


def _listener_handle(tmp_path: Path, proc: object, port: int) -> hush.ServerHandle:
    return hush.ServerHandle(
        base_url=f"http://127.0.0.1:{port}", port=port, db_path=tmp_path / "x.db",
        log_path=tmp_path / "x.log", proc=proc,  # type: ignore[arg-type]
    )


def test_port_listener_pids_separates_free_from_unmeasurable(tmp_path: Path, monkeypatch) -> None:
    """三态口径（R-H29 的"未验证不等于通过"）：`[]` 是量到的"没人听"，`None` 是**量不到**。

    把 None 折成 [] 就等于让"netstat 挂了"那一支永远绿 —— 本仓已经抓过六次这个形状。
    """
    free = socket.socket()
    free.bind(("127.0.0.1", 0))
    port = free.getsockname()[1]
    free.close()
    assert hush.port_listener_pids(port) == [], "空闲端口必须被量成 []（不是 None、也不是命中）"

    def boom(*a, **kw):
        raise OSError("netstat 没了")

    monkeypatch.setattr(hush.subprocess, "run", boom)
    assert hush.port_listener_pids(port) is None, "netstat 不可用必须报『量不到』，不许报『没人监听』"


def test_shutdown_reaps_a_real_two_level_tree_and_leaves_the_port_free(tmp_path: Path) -> None:
    """R-H29 的正例：真两层进程（父 → 监听套接字的子），`shutdown` 之后端口上没人听。

    这里刻意把"监听者在孩子手上"这句话做成**真进程**，而不是桩：
      * `descendant_pids()` 必须真的在进程表里找到那个 PID（新函数不是装饰）；
      * `shutdown()` 之后 `port_listener_pids()` 现场复核必须是 `[]`。
    本机真服务的孩子是由重定向器的 job object 带走的（见模块 docstring），
    所以"绿"不归功于任何一处自称 —— 归功的是 netstat 那一行。
    """
    parent = subprocess.Popen(
        [sys.executable, "-c", _PARENT_CODE.format(_LISTENER_CODE)],
        stdout=subprocess.PIPE, text=True, encoding="utf-8",
    )
    try:
        parts = _wait_for_line(parent.stdout).split()
        assert len(parts) == 3, f"父进程报回来的形状不对：{parts}"
        outer_pid, listener_pid, port_s = parts[0], parts[1], parts[2]
        port = int(port_s)
        assert hush.port_listener_pids(port) == [str(listener_pid)], (
            f"前置自证：监听者 PID 应当就是那个孩子（netstat 现量），实际 {hush.port_listener_pids(port)}"
        )
        tree = hush.descendant_pids(parent.pid)
        assert tree is not None and str(listener_pid) in tree, (
            f"后代登记没抓到那个监听者（父={parent.pid}/子={outer_pid}/{listener_pid}）：{tree}"
        )
        hush.shutdown(_listener_handle(tmp_path, parent, port), grace_s=10.0)
        assert hush.port_listener_pids(port) == [], "拆场后仍有进程在该端口 LISTENING = 残留"
    finally:
        for pid in (parent,):
            if pid.poll() is None:
                pid.kill()
        parent.wait(timeout=10)


def test_shutdown_is_loud_when_only_the_direct_child_was_reaped(tmp_path: Path) -> None:
    """R-H29 要求的那条**红**：故意只拆直接 child（`harvest_tree=False`）时，
    "拆完端口没人听"那一步必须自己红，并把残留 PID 念出来。

    形状刻意不依赖本机解释器的 job object：监听者是**另一个**真进程（不是那个 child 的后代），
    所以没有任何"父亲带儿子一起死"的机制会替我们收尾 —— 这条红在任何机器上都是红的。
    同一个残留再用默认的 `harvest_tree=True` 跑一次：照样必须红（收割只准碰自己登记过的后代，
    别人的进程不许顺手杀 —— 本任务的硬约束"只准 kill 自己起的进程"在这里同样是判据）。
    """
    listener = subprocess.Popen([sys.executable, "-c", _LISTENER_CODE],
                                stdout=subprocess.PIPE, text=True, encoding="utf-8")
    try:
        listener_pid, port_s = _wait_for_line(listener.stdout).split()
        port = int(port_s)
        # 直接 child：一个立刻自己退出的普通进程（它本来就没有后代可收）
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(0.2)"])
        child.wait(timeout=30)
        handle = _listener_handle(tmp_path, child, port)
        with pytest.raises(hush.ServerLifecycleError) as excinfo:
            hush.shutdown(handle, grace_s=2.0, harvest_tree=False)
        text = str(excinfo.value)
        assert "仍有进程在 LISTENING" in text and str(listener_pid) in text, text
        assert hush.port_listener_pids(port) == [str(listener_pid)], "红完之后残留还在，说明那句红是空的"

        with pytest.raises(hush.ServerLifecycleError) as excinfo:
            hush.shutdown(handle, grace_s=2.0)
        assert str(listener_pid) in str(excinfo.value), "默认路径也必须响亮，而且不许把别人的 PID 杀了了事"
        assert listener.poll() is None, "HUSH 把不是自己后代的监听者杀了 —— 违反「只准 kill 自己起的进程」"
    finally:
        listener.kill()
        listener.wait(timeout=10)
    assert hush.port_listener_pids(port) == [], "用例自己没把残留清掉（下一步会把残留读成被测行为坏了）"


def test_shutdown_refuses_to_claim_clean_when_the_port_cannot_be_measured(
    tmp_path: Path, monkeypatch
) -> None:
    """量不到监听面 = 不许绿（三态口径的第二个面）：`port_listener_pids()` 返回 None 时必须抛。"""
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait(timeout=30)
    monkeypatch.setattr(hush, "port_listener_pids", lambda port: None)
    with pytest.raises(hush.ServerLifecycleError) as excinfo:
        hush.shutdown(_listener_handle(tmp_path, child, 65001), grace_s=5.0)
    assert "量不到" in str(excinfo.value), str(excinfo.value)


def test_probe_survives_the_proxy_env_shape_that_breaks_httpx(monkeypatch) -> None:
    """N109：`NO_PROXY` 里带 IPv6 那两种写法时，探针必须照样能连上自己问的端口。

    两头都有牙，缺一头这条就是摆设：

    * **反证先走**：同一个 URL 用 `httpx.get(..., trust_env=True)` 必须抛 `InvalidURL`。
      这台机器上它是红的，但**不能靠机器** —— 陷阱字符串在这里显式注进环境，
      所以它只取决于 httpx 自己的解析行为。哪天 httpx 修好了、这一句不再抛，本条要红给你看：
      那不是"更保险"，是这条判据的前提没了，得重判"还要不要 trust_env=False"。
    * **正证**：`hush.probe` 拿同一个 URL 必须真收到 200 —— 判的是行为，
      不是"源码里写了 trust_env=False"那个字面量。

    为什么可以在用例里改 `NO_PROXY` 而不出事：`monkeypatch` 用完即还原，而且这一步只影响
    本进程向 127.0.0.1 上自己开的临时端口发的一次请求。

    **这里不要再加一句 `monkeypatch.delenv("no_proxy")`** —— 我第一版加了，整条判据当场变成
    "DID NOT RAISE" 的假绿：Windows 的环境变量名大小写不敏感，`os.environ` 把 `no_proxy` 与
    `NO_PROXY` 当同一个键，delenv 小写那份就是把大写那份删掉了。写这条的人（也就是我）
    是在两次"手工能复现、进 pytest 不复现"的对质里量出来的，不是推出来的。
    """
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class _Ok(BaseHTTPRequestHandler):
        def do_GET(self):                                    # noqa: N802 - http.server 的命名
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"ok": true}')

        def log_message(self, *_a):                          # 别把用例输出刷满屏
            return

    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Ok)
    port = srv.server_address[1]
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{port}{hush.READY_PATH}"
        trap = "localhost,.localhost,127.0.0.1,127.0.0.0/8,[::1],::1"
        monkeypatch.setenv("NO_PROXY", trap)
        # 前提自己也要证一次：这台机器上的 httpx 确实还吃这个陷阱。
        with pytest.raises(httpx.InvalidURL) as raised:
            httpx.get(url, timeout=3.0, trust_env=True)
        assert "Invalid port" in str(raised.value), str(raised.value)

        resp = hush.probe(url, timeout=3.0)
        assert resp.status_code == 200, resp.status_code
        assert resp.json() == {"ok": True}, resp.text
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=10)
        assert not thread.is_alive(), "临时服务线程没收干净，下一族的端口观察会被它污染"


def test_descendant_pids_reports_none_when_the_process_table_is_unavailable(monkeypatch) -> None:
    """`process_table()` 取不到 → `descendant_pids()` 必须是 None，不是 `[]`。

    `[]` 在这里的含义是"这个进程确实没有后代"，把"查不到"写成"没有"就是假绿（同一族病）。
    """
    monkeypatch.setattr(hush, "process_table", lambda: None)
    assert hush.descendant_pids(os.getpid()) is None
    monkeypatch.setattr(hush, "process_table", lambda: {})
    assert hush.descendant_pids(os.getpid()) == []
