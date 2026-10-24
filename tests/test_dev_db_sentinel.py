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
# 用例的人，并把真正的造库者顶掉。只有在**必须验证接线**的两条里才碰全局，
# 且在函数体内 try/finally 还原（test body 一定早于 teardown 结束，与钩子顺序无关）。


def test_disarmed_tripwire_never_fires(tmp_path: Path) -> None:
    """没武装 ⇒ 文件在不在都不开口。这条钉住"本地开发机上一律静默"那一侧：
    仓库里有 `data/audit.db` 是正常状态，陷阱只在开局缺失时才有资格响。"""
    path = tmp_path / "audit.db"
    path.write_bytes(b"x")
    state = {"armed": False, "path": str(path), "culprit": None}
    assert _creation_tripwire_check(state, "tests/anything.py::test_x", str(path)) is None


def test_armed_but_absent_is_quiet(tmp_path: Path) -> None:
    path = tmp_path / "audit.db"
    state = {"armed": True, "path": str(path), "culprit": None}
    assert _creation_tripwire_check(state, "tests/anything.py::test_x", str(path)) is None


def test_appearing_file_names_the_test_that_made_it(tmp_path: Path) -> None:
    """陷阱的全部价值在于喊出**那条用例**：消息里必须同时有 nodeid 和路径。"""
    path = tmp_path / "audit.db"
    nodeid = "tests/test_e2e_core.py::test_login"
    path.write_bytes(b"created by the suite")
    message = _creation_tripwire_check(
        {"armed": True, "path": str(path), "culprit": None}, nodeid, str(path)
    )
    assert message is not None
    assert nodeid in message and str(path) in message
    assert "isolated_settings" in message  # 修法直接写在报错里，别让人去关陷阱


def test_fires_once_then_stays_shut(tmp_path: Path) -> None:
    """已经抓过人就不该每条用例再喊一次 —— 否则一条污染能造出 1800 条假失败。"""
    path = tmp_path / "audit.db"
    path.write_bytes(b"x")
    state = {"armed": True, "path": str(path), "culprit": None}
    assert _creation_tripwire_check(state, "tests/a.py::t1", str(path)) is not None
    state["culprit"] = "tests/a.py::t1"
    assert _creation_tripwire_check(state, "tests/b.py::t2", str(path)) is None


def test_armed_without_path_is_quiet() -> None:
    state = {"armed": True, "path": "", "culprit": None}
    assert _creation_tripwire_check(state, "tests/a.py::t1", "") is None


def test_arm_points_at_the_path_it_was_given(tmp_path: Path) -> None:
    """`arm_creation_tripwire` 的接线：会话哨兵把**真实**路径交给它，别悄悄盯着别处。
    这里指向一个不存在的临时文件，且在整个函数体内还原 ⇒ 不会被本会话的钩子读到。"""
    saved = dict(_CREATION_TRIPWIRE)
    try:
        arm_creation_tripwire(tmp_path / "audit.db")
        assert _CREATION_TRIPWIRE["armed"] is True
        assert _CREATION_TRIPWIRE["path"] == str(tmp_path / "audit.db")
    finally:
        _CREATION_TRIPWIRE.clear()
        _CREATION_TRIPWIRE.update(saved)


def test_teardown_hook_raises_and_records_the_culprit(tmp_path: Path) -> None:
    """接线本身也要钉住：只测纯函数会漏掉"算出来了但没喊/没记账"这一族。"""
    path = tmp_path / "audit.db"
    path.write_bytes(b"x")
    saved = dict(_CREATION_TRIPWIRE)

    class _Item:
        nodeid = "tests/test_e2e_core.py::test_login"

    try:
        arm_creation_tripwire(path)
        with pytest.raises(RuntimeError) as exc:
            pytest_runtest_teardown(_Item())  # type: ignore[arg-type]
        assert _Item.nodeid in str(exc.value)
        assert _CREATION_TRIPWIRE["culprit"] == _Item.nodeid
    finally:
        _CREATION_TRIPWIRE.clear()
        _CREATION_TRIPWIRE.update(saved)


def test_teardown_hook_is_silent_on_a_normal_machine() -> None:
    """本机（开局就有开发库）必须一条都不喊：哨兵没武装 ⇒ 钩子恒返回 None。"""

    class _Item:
        nodeid = "tests/test_dev_db_sentinel.py::test_x"

    assert _CREATION_TRIPWIRE["armed"] is False, "前面的用例漏了还原全局，这条红才有意义"
    assert pytest_runtest_teardown(_Item()) is None  # type: ignore[arg-type]
