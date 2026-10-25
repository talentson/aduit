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

import os
import re
from pathlib import Path

import pytest
from conftest import (
    _CREATION_TRIPWIRE,
    _DEV_DB_PATH_ENV,
    _SESSION_DB_DIR,
    _UNATTRIBUTABLE,
    _creation_tripwire_check,
    _dev_db_fingerprint,
    _dev_db_path,
    _expected_md5_default,
    _fingerprint_diff,
    arm_creation_tripwire,
    pytest_runtest_setup,
    pytest_runtest_teardown,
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


# ─── 造库陷阱（N71 的另一半：会话末守卫报警，但说不出"是谁"）──────────────────
#
# 这些用例**不去改模块级的 `_CREATION_TRIPWIRE`**（判据收 state 显式参数就是这个原因）：
# conftest 自己的 `pytest_runtest_teardown` 会在每条用例结束后跑一次，而它在 fixture
# finalizer **之前**执行 —— 用例若把全局留在"武装 + 文件已存在"，陷阱就会抓到写出这条
# 用例的人，并把真正的造库者顶掉。只有在**必须验证接线**的几条里才碰全局，
# 且在函数体内 try/finally 还原（test body 一定早于 teardown 结束，与钩子顺序无关）。
#
# 这一族的形状是 D6 独立复审（`.superpowers/d6/verify/D6_review_R1.md`）改的：
# 原来钩子**当场 raise**、还**把文件删掉**。复审实测一次造库动作产出 13 条名单外红
# （teardown 里抛会打断 pytest 的 setupstate，下一条无辜用例在 setup 红），
# 而删除会把并发会话/子进程落在同一路径的库当残渣删掉 —— 那是真数据损失。
# 现在：钩子只记账；名字由会话 fixture 在末尾抛一次；文件一个字节都不动。
# 代价如实写在下面 `test_only_the_first_creator_is_recorded` 那条里。


def _armed(path: Path) -> dict:
    return {"armed": True, "path": str(path), "culprits": []}


def test_disarmed_tripwire_never_fires(tmp_path: Path) -> None:
    """没武装 ⇒ 文件在不在都不开口。这条钉住"本地开发机上一律静默"那一侧：
    仓库里有 `data/audit.db` 是正常状态，陷阱只在开局缺失时才有资格响。"""
    path = tmp_path / "audit.db"
    path.write_bytes(b"x")
    state = {"armed": False, "path": str(path), "culprits": []}
    assert _creation_tripwire_check(state, "tests/anything.py::test_x", str(path)) is None


def test_armed_but_absent_is_quiet(tmp_path: Path) -> None:
    path = tmp_path / "audit.db"
    assert _creation_tripwire_check(_armed(path), "tests/anything.py::test_x", str(path)) is None


def test_appearing_file_names_the_test_that_made_it(tmp_path: Path) -> None:
    """陷阱的全部价值在于喊出**那条用例**：消息里必须同时有 nodeid 和路径。"""
    path = tmp_path / "audit.db"
    nodeid = "tests/test_e2e_core.py::test_login"
    path.write_bytes(b"created by the suite")
    message = _creation_tripwire_check(_armed(path), nodeid, str(path))
    assert message is not None
    assert nodeid in message and str(path) in message
    assert "isolated_settings" in message  # 修法直接写在报错里，别让人去关陷阱


def test_already_named_shuts_it_up(tmp_path: Path) -> None:
    """点过一次名就不该再点 —— 文件从那一刻起一直在，
    否则后面每条用例都会被记成造库者（1800 条假红）。"""
    path = tmp_path / "audit.db"
    path.write_bytes(b"x")
    state = _armed(path)
    assert _creation_tripwire_check(state, "tests/a.py::t1", str(path)) is not None
    state["culprits"].append("tests/a.py::t1")
    assert _creation_tripwire_check(state, "tests/b.py::t2", str(path)) is None


def test_armed_without_path_is_quiet() -> None:
    state = {"armed": True, "path": "", "culprits": []}
    assert _creation_tripwire_check(state, "tests/a.py::t1", "") is None


def test_arm_points_at_the_path_it_was_given(tmp_path: Path) -> None:
    """`arm_creation_tripwire` 的接线：把**真实**路径交给它，别悄悄盯着别处。
    这里指向一个不存在的临时文件，且在整个函数体内还原 ⇒ 不会被本会话的钩子读到。"""
    saved = dict(_CREATION_TRIPWIRE)
    try:
        arm_creation_tripwire(tmp_path / "audit.db")
        assert _CREATION_TRIPWIRE["armed"] is True
        assert _CREATION_TRIPWIRE["path"] == str(tmp_path / "audit.db")
        assert _CREATION_TRIPWIRE["culprits"] == []
    finally:
        _CREATION_TRIPWIRE.clear()
        _CREATION_TRIPWIRE.update(saved)


def test_teardown_hook_records_without_raising_or_deleting(tmp_path: Path) -> None:
    """接线三件事一起钉，其中两件是复审改出来的：
    ① 记账（点名）；② **不抛**（抛会 cascade 到下一条无辜用例）；
    ③ **不删**（那可能是别人正在用的文件）。"""
    path = tmp_path / "audit.db"
    path.write_bytes(b"x")
    saved = dict(_CREATION_TRIPWIRE)

    class _Item:
        nodeid = "tests/test_e2e_core.py::test_login"

    try:
        arm_creation_tripwire(path)
        assert pytest_runtest_teardown(_Item()) is None  # type: ignore[arg-type]
        assert _CREATION_TRIPWIRE["culprits"] == [_Item.nodeid]
        assert path.exists(), "钩子把文件删了 —— 它没有权力删不是自己造的东西"
    finally:
        _CREATION_TRIPWIRE.clear()
        _CREATION_TRIPWIRE.update(saved)


def test_only_the_first_creator_is_recorded(tmp_path: Path) -> None:
    """诚实登记**这轮丢掉的能力**：不删残渣 ⇒ 第二个造库者不会被同一点名。
    以前删掉能一趟抓完，但那删除是不安全的（复审反例 C），所以这里钉的是"只记第一个"，
    而不是"能连抓两个"。要找到余下的门：修完这一条再跑一趟。"""
    path = tmp_path / "audit.db"
    saved = dict(_CREATION_TRIPWIRE)

    class _Item1:
        nodeid = "tests/a.py::t1"

    class _Item2:
        nodeid = "tests/b.py::t2"

    try:
        arm_creation_tripwire(path)
        path.write_bytes(b"first")
        pytest_runtest_teardown(_Item1())  # type: ignore[arg-type]
        path.write_bytes(b"second")
        pytest_runtest_teardown(_Item2())  # type: ignore[arg-type]
        assert _CREATION_TRIPWIRE["culprits"] == [_Item1.nodeid]
    finally:
        _CREATION_TRIPWIRE.clear()
        _CREATION_TRIPWIRE.update(saved)


def test_setup_hook_refuses_to_blame_an_innocent_test(tmp_path: Path) -> None:
    """文件在**第一条用例开始之前**就在了 ⇒ 不是任何用例造的，不许乱指（复审反例 E 的另一半）。
    记的是"不可指认"这个窗口，而不是第一个跑到的用例 —— 指错了比指不出更糟。"""
    path = tmp_path / "audit.db"
    saved = dict(_CREATION_TRIPWIRE)

    class _Item:
        nodeid = "tests/a.py::t1"

    try:
        arm_creation_tripwire(path)
        path.write_bytes(b"already there before the first test")
        pytest_runtest_setup(_Item())  # type: ignore[arg-type]
        assert _CREATION_TRIPWIRE["culprits"] == [_UNATTRIBUTABLE], _CREATION_TRIPWIRE["culprits"]
        pytest_runtest_teardown(_Item())  # type: ignore[arg-type]
        assert _CREATION_TRIPWIRE["culprits"] == [_UNATTRIBUTABLE], "teardown 又把无辜用例记成了造库者"
    finally:
        _CREATION_TRIPWIRE.clear()
        _CREATION_TRIPWIRE.update(saved)


def test_teardown_hook_is_silent_while_the_dev_db_is_absent(tmp_path: Path) -> None:
    """武装着、文件不存在 ⇒ 一声不响（这才是"干净检出正常跑"那一整趟的形状）。

    这条原来断的是 `armed is False`，而那句话只在"这台机器开局就有开发库"时成立 ——
    干净检出判据第一趟把它抓出来了（它红在唯一需要它的那棵树上）。现在两种状态
    都在函数体内摆好再还原，与本机无关。
    """

    class _Item:
        nodeid = "tests/test_dev_db_sentinel.py::test_x"

    saved = dict(_CREATION_TRIPWIRE)
    try:
        armed_quietly = tmp_path / "audit.db"
        arm_creation_tripwire(armed_quietly)
        assert pytest_runtest_teardown(_Item()) is None  # type: ignore[arg-type]

        _CREATION_TRIPWIRE.update(armed=False, path=str(armed_quietly), culprits=[])
        assert pytest_runtest_teardown(_Item()) is None  # type: ignore[arg-type]
    finally:
        _CREATION_TRIPWIRE.clear()
        _CREATION_TRIPWIRE.update(saved)


def test_sentinel_default_baseline_is_the_pinned_good_value() -> None:
    """哨兵的**默认**期望值不再"拿运行前读到的值当基线"（复审 F）。

    复审量的形状：把 `data/audit.db` 换成一个 42 字节的垃圾文件，旧口径下会话照样打
    「CLEAN：指纹一致」—— 那句话证的是"这趟没写"，却被读成"库是好的"。
    现在不设环境变量也以 `scripts/hush_server.py` 的钉值为准，两处不许各写一份好值。
    """
    repo_db = Path(__file__).resolve().parent.parent / "data" / "audit.db"
    default = _expected_md5_default(repo_db)
    assert len(default) == 32, default
    assert default == _hush_pinned_md5(), "哨兵与 HUSH 的好值分家了"
    # 演示/自证用的副本路径**不套**默认：否则"红能自己演示"这个能力就没了
    assert _expected_md5_default(Path("C:/somewhere/else/copy.sqlite")) == ""


def _hush_pinned_md5() -> str:
    source = Path(__file__).resolve().parent.parent / "scripts" / "hush_server.py"
    match = re.search(r'^DEV_DB_EXPECTED_MD5\s*=\s*"([0-9a-f]{32})"', source.read_text(encoding="utf-8"), re.M)
    assert match, f"{source} 里读不到 DEV_DB_EXPECTED_MD5"
    return match.group(1)


def test_conftest_pinned_the_url_away_from_the_dev_db() -> None:
    """治本那一半的常驻判据：进程环境里的 `DATABASE_URL` 绝不能是仓库那个开发库。

    为什么盯环境变量而不是 `get_settings()`：`isolated_settings` 会在用例里 monkeypatch
    自己的 URL，而**决定"没请求隔离的那条用例连哪儿"**的正是进程这一条 —— 2026-10-25
    造库陷阱在干净检出里抓到的 `tests/test_api.py::TestAuthAPI::test_login_missing_fields`
    走的就是它（那一条连 fixture 都不用，`setup_method` 里自己 `create_app()`）。
    允许两种形状：conftest 给的一次性目录，或进程显式导出的 PG（CI 的 PG job、
    手工 `DATABASE_URL=… pytest` 的 PG 对照）—— 后者必须原样生效，不然"在真 PG 上跑"
    会被悄悄降级成"在临时 SQLite 上跑"，那是另一种假绿。
    失败信息只打 scheme，不打整条 URL：PG 串里可能带口令，常驻输出不是贴口令的地方。
    """
    url = os.environ.get("DATABASE_URL", "")
    scheme = url.split("://", 1)[0] if url else "(空)"
    normalized = url.replace("\\", "/")
    assert url, "conftest 应当在模块级就把 DATABASE_URL 钉好（见 tests/conftest.py 的 _SESSION_DB_DIR）"
    pinned_to_session_dir = "audit_session_db_" in normalized
    explicit_pg = scheme.startswith("postgresql")
    assert pinned_to_session_dir or explicit_pg, f"DATABASE_URL 没被钉住（scheme={scheme}）"
    assert "data/audit.db" not in normalized, f"DATABASE_URL 指回了开发库（scheme={scheme}）"

def test_runtime_paths_are_redirected_off_the_repo() -> None:
    """跑一趟测试不许在**被检查的那棵树**里留下东西（任务 #30 的常驻判据）。

    来历：D6 判据改成"跑前/跑后逐文件快照"之后，第一趟就在干净检出里读出 12 项新增 ——
    `data/backups/*.gz(+.meta.json)`、`data/state_snapshot.json`、`data/sync_tasks.json`，
    全部由产品端点在请求里写出，且全在 `.gitignore` 里 ⇒ `git status` 永远看不见。
    这一条把"它们必须在一次性目录里"钉住：谁把 conftest 的重定向或 `BACKUP_DIR` 的钉法删掉，
    这条就红，而不是等下一次判据跑 24 分钟才发现。

    只钉三个"测试写的东西不该落在仓库里"的落点；`data/.secret_key` 那类属于
    "应用第一次启动自己的配置"，仍按临时状态登记在名单里（见 #30 的收尾说明）。
    """
    from app.api import state as state_api, sync_tasks as sync_api
    from app.core.config import get_settings

    root = _SESSION_DB_DIR.resolve().as_posix()
    checked = {
        "state snapshot 落点": Path(str(state_api._SNAPSHOT_FILE)),
        "sync tasks 落点": Path(str(sync_api._SYNC_FILE)),
        "备份目录": Path(get_settings().backup_dir),
    }
    for label, value in checked.items():
        got = value.resolve().as_posix()
        assert got.startswith(root), f"{label} 仍然指向工作树：{got} 不在 {root} 之下"
