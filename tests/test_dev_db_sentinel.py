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
from pathlib import Path

import pytest
from conftest import (
    _CREATION_TRIPWIRE,
    _DEV_DB_PATH_ENV,
    _creation_tripwire_check,
    _dev_db_fingerprint,
    _dev_db_path,
    _fingerprint_diff,
    arm_creation_tripwire,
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
# 用例的人，并把真正的造库者顶掉。只有在**必须验证接线**的三条里才碰全局，
# 且在函数体内 try/finally 还原（test body 一定早于 teardown 结束，与钩子顺序无关）。


def _armed(path: Path) -> dict:
    return {"armed": True, "path": str(path), "culprits": [], "stuck": False}


def test_disarmed_tripwire_never_fires(tmp_path: Path) -> None:
    """没武装 ⇒ 文件在不在都不开口。这条钉住"本地开发机上一律静默"那一侧：
    仓库里有 `data/audit.db` 是正常状态，陷阱只在开局缺失时才有资格响。"""
    path = tmp_path / "audit.db"
    path.write_bytes(b"x")
    state = {"armed": False, "path": str(path), "culprits": [], "stuck": False}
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


def test_stuck_state_shuts_it_up(tmp_path: Path) -> None:
    """删不掉残渣时只能闭嘴：否则从这条开始**每条**用例都造一个红，把噪声变成武器。"""
    path = tmp_path / "audit.db"
    path.write_bytes(b"x")
    state = _armed(path)
    state["stuck"] = True
    assert _creation_tripwire_check(state, "tests/a.py::t1", str(path)) is None


def test_armed_without_path_is_quiet() -> None:
    state = {"armed": True, "path": "", "culprits": [], "stuck": False}
    assert _creation_tripwire_check(state, "tests/a.py::t1", "") is None


def test_arm_points_at_the_path_it_was_given(tmp_path: Path) -> None:
    """`arm_creation_tripwire` 的接线：会话哨兵把**真实**路径交给它，别悄悄盯着别处。
    这里指向一个不存在的临时文件，且在整个函数体内还原 ⇒ 不会被本会话的钩子读到。"""
    saved = dict(_CREATION_TRIPWIRE)
    try:
        arm_creation_tripwire(tmp_path / "audit.db")
        assert _CREATION_TRIPWIRE["armed"] is True
        assert _CREATION_TRIPWIRE["path"] == str(tmp_path / "audit.db")
        assert _CREATION_TRIPWIRE["culprits"] == [] and _CREATION_TRIPWIRE["stuck"] is False
    finally:
        _CREATION_TRIPWIRE.clear()
        _CREATION_TRIPWIRE.update(saved)


def test_teardown_hook_raises_records_and_clears_the_residue(tmp_path: Path) -> None:
    """接线的三件事一起钉：喊出来（raise）、记下来（culprits）、**把残渣删掉**（好让第二个
    造库者也现形 —— 只报第一个的话，找到全部造库门要一趟一趟二分）。"""
    path = tmp_path / "audit.db"
    (path.with_name(path.name + "-wal")).write_bytes(b"frames")
    path.write_bytes(b"x")
    saved = dict(_CREATION_TRIPWIRE)

    class _Item:
        nodeid = "tests/test_e2e_core.py::test_login"

    try:
        arm_creation_tripwire(path)
        with pytest.raises(RuntimeError) as exc:
            pytest_runtest_teardown(_Item())  # type: ignore[arg-type]
        assert _Item.nodeid in str(exc.value)
        assert _CREATION_TRIPWIRE["culprits"] == [_Item.nodeid]
        assert not path.exists() and not path.with_name(path.name + "-wal").exists()
        assert _CREATION_TRIPWIRE["stuck"] is False
    finally:
        _CREATION_TRIPWIRE.clear()
        _CREATION_TRIPWIRE.update(saved)


def test_teardown_hook_catches_a_second_creator_after_the_first(tmp_path: Path) -> None:
    """删掉残渣之后陷阱必须还能再抓第二个 —— 这是"一趟跑完就知道有几扇门"的前提。"""
    path = tmp_path / "audit.db"
    saved = dict(_CREATION_TRIPWIRE)

    class _Item1:
        nodeid = "tests/a.py::t1"

    class _Item2:
        nodeid = "tests/b.py::t2"

    try:
        arm_creation_tripwire(path)
        path.write_bytes(b"first")
        with pytest.raises(RuntimeError):
            pytest_runtest_teardown(_Item1())  # type: ignore[arg-type]
        path.write_bytes(b"second")
        with pytest.raises(RuntimeError):
            pytest_runtest_teardown(_Item2())  # type: ignore[arg-type]
        assert _CREATION_TRIPWIRE["culprits"] == [_Item1.nodeid, _Item2.nodeid]
    finally:
        _CREATION_TRIPWIRE.clear()
        _CREATION_TRIPWIRE.update(saved)


def test_teardown_hook_is_silent_while_the_dev_db_is_absent(tmp_path: Path) -> None:
    """武装着、但文件不存在 ⇒ 钩子必须一声不响（这才是"干净检出正常跑"那一整趟的形状）。

    这条原来断的是 `_CREATION_TRIPWIRE["armed"] is False`，而那句话只在"这台机器开局就有
    开发库"时成立：D6 的干净检出判据（`scripts/prove_fresh_checkout_tests.py`）第一趟就把
    它抓出来了 —— 干净树上陷阱**本来就该是武装的**，于是我自己的仪器红在自己的机器前提上。
    现在两条路径都在函数体内把状态摆好并还原，与本机有没有开发库无关：
    钩子跑的时机（fixture finalizer 之前）也一并绕开 —— 结束时全局已还原。
    """

    class _Item:
        nodeid = "tests/test_dev_db_sentinel.py::test_x"

    saved = dict(_CREATION_TRIPWIRE)
    try:
        armed_quietly = tmp_path / "audit.db"
        arm_creation_tripwire(armed_quietly)  # 故意不创建它
        assert armed_quietly.exists() is False
        assert pytest_runtest_teardown(_Item()) is None  # type: ignore[arg-type]

        _CREATION_TRIPWIRE.update(armed=False, path=str(armed_quietly), culprits=[], stuck=False)
        assert pytest_runtest_teardown(_Item()) is None  # type: ignore[arg-type]
    finally:
        _CREATION_TRIPWIRE.clear()
        _CREATION_TRIPWIRE.update(saved)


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
