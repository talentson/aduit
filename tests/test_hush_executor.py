"""执行器自己的说谎防护（spec §9 完成定义第 5 条）。

执行器是"判据的判据"。它最容易犯的两种罪：把自己起不来算成产品的 FAIL、
以及少产出一行却因期望值回填而自报"台账完整"。前 3 条就是计划点名的那三条；
其余是评审轮 1 结转的三条约束、两条输出面红线，与修复轮 1 补的 C-1/I-1/I-2/I-3 判据，
它们同样必须"改坏会红"：

  * C-1 台账装配处的**期望集来源**：main() 用的期望必须是 planned_names() 的返回值，
    回填实发行的实现在这里先红（评审 MY-1 那条变异今天靠一行注释守着）；
  * I-1 `--serve-only` 的退出码跟着拆场结论走（Task 7 的 Playwright globalTeardown 只吃这个码）；
  * I-2 "起不来 → BLOCKED" 那条用例必须**必然走到 spawn_server**，锚点那一支单独一条；
  * I-3 套件 hermetic：走 main()/boot_checks 的用例一律在本用例的 tmp_path 里造合成 dev DB
    并注入 `hush_server` 的模块常量，不吃 gitignored 的 `data/audit.db`（fresh clone / CI 会红）；
  * R-H6 `remove_scratch_dir` 不再幂等 —— 拆场只准调一次（见 `_scratch_called_once`）；
  * R-H7 `shutdown` 只收割它拿到的那个直接子进程 —— 拆场判据不许承诺"进程树"；
  * I-6 `worktree_snapshot` 看不见 gitignored 的写动作 —— "没把仓库弄脏"不能只有 git 一面证据；
  * Min-2 BLOCKED 行的日志尾部就地内联（scratch 连同 server.log 随后就被拆场删掉）且先脱敏；
  * Min-5 `--port-file` 有落点栅栏（不许往仓库里写）；
  * 硬约束：口令/密钥只准待在进程环境里，绝不进 stdout/JSON/报告。

这里**不测** J1–J9 的旅程内容（Task 3–6），也不测 hush_server 自己的生命周期
（`tests/test_hush_server.py`；条数以 `--collect-only` 现量为准，2026-10-23 是 **32 collected** ——
上一版写死"27 条"，那个数在 Task 7 加用例时就成了假话，复审 R1 I-2 抓的就是它）。
测的是"执行器会不会说谎"。
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import socket
import sqlite3
import sys
from pathlib import Path

import httpx
import pytest

REPO = Path(__file__).resolve().parent.parent


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, REPO / rel)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


# 加载顺序与本文件的原注释不一样，是**必要修正**（偏离申报 D-T1）：
# 计划原文把 hush_server.py 用别名 `hs_under_test` 加载，于是同一份文件在进程里有两份模块对象，
# `hs.ServerLifecycleError` 与 `jh.hush_server.ServerLifecycleError` 是两个不同的类 ——
# 执行器里任何 `except hush_server.ServerLifecycleError` 都接不住测试抛的那个异常，三条用例
# 会红在"异常类型不匹配"上而不是红在该测的行为上。这里先用**真名**登记 hush_server，
# 再加载 run_human_journey（它那句 `import hush_server` 拿到的就是同一份对象），
# 与生产姿势一致。三条计划点名的用例正文一字未改。
#
# 但"以真名登记"= 把 `sys.modules["hush_server"]` 留给同一会话的后续 import（评审 Min-7）。
# Task 3 起执行器还 `import hush_client`（同一个 scripts/ 目录、同一份污染面），名字一并进还原表。
# 下面成对的 `_PRIOR_MODULES` + 模块级 autouse 用例负责在会话收尾还原，姿势对齐
# tests/test_scripts_importable.py:104 的 `sys.modules.pop(module_name, None)`；
# 实测判据来自修复轮 1 的一次性探针跑法，探针与读数都在本机 gitignored 的 scratch 树里、**未入库**（入库边界见 docs/REPO_HYGIENE.md §2.5）。
_LOADED_NAMES = ("hush_server", "hush_client", "jh_under_test")
_PRIOR_MODULES = {name: sys.modules[name] for name in _LOADED_NAMES if name in sys.modules}

hs = _load("hush_server", "scripts/hush_server.py")
jh = _load("jh_under_test", "scripts/run_human_journey.py")

assert jh.hush_server is hs, "执行器与测试必须用同一份 hush_server 模块对象（见上面 D-T1）"
assert jh.hush_client is sys.modules["hush_client"], "同上：hush_client 也必须是同一份对象（Task 3）"



@pytest.fixture(scope="module", autouse=True)
def _restore_sys_modules_when_this_module_finishes():
    """Min-7：本文件为了 D-T1 必须把 hush_server 以真名登记，但模块跑完要把名字还原，
    不让同会话后面任何 `import hush_server` 拿到这份手工 exec 出来的对象。"""
    yield
    for name in _LOADED_NAMES:
        if name in _PRIOR_MODULES:
            sys.modules[name] = _PRIOR_MODULES[name]
        else:
            sys.modules.pop(name, None)


@pytest.fixture(autouse=True)
def _isolated_runtime():
    """执行器用模块级 `_RUNTIME` 传句柄与口令；用例之间必须清零，
    否则上一条用例留下的 handle 会让下一条的拆场断言测到别的东西。"""
    jh._RUNTIME.clear()
    yield
    jh._RUNTIME.clear()


# ─────────────────── I-3：合成 dev DB（套件必须 hermetic）───────────────────

#: 合成旁路文件：与 `hush_server.db_family_fingerprint` 的"按名字前缀扫"口径对上，
#: 故意含一个非空 `audit.db.backup_*`（R-H8 说它也算"不许变"的家族成员）。
_SYNTH_SIDECARS = ("audit.db-journal", "audit.db-shm", "audit.db.backup_before_cleanup")


def _journey_tables_sql() -> tuple[str, ...]:
    """副本库里旅程真要吃下的两张表（列名按 `app/infrastructure/audit_models.py` 实测）。

    为什么在这里建表：Task 5 之后 j7 的中间一步是 `seed_reviewed_finding` 的 UPDATE、j8b 的
    tamper_hook 也是一条 UPDATE，两者都**真连库**。合成库里没有这两张表时，那两步会 BLOCKED/FAIL，
    于是"理想服务端 main() 全绿"这条判据就再也跑不起来（评审 I-3 的 hermetic 口径：
    要么整条路真跑，要么整条路不许跑，没有"假装跑过"这一档）。
    """
    return (
        "CREATE TABLE audit_findings (id varchar(36) primary key, project_id varchar(36) not null,"
        " module varchar(40) not null, kind varchar(40), title varchar(300) not null,"
        " severity varchar(10), detail_json text, source varchar(20), llm_provider varchar(20),"
        " reviewed boolean, created_by varchar(36), created_at datetime,"
        " reviewed_by varchar(36), reviewed_at datetime)",
        "CREATE TABLE audit_events (seq integer primary key, ts datetime, action varchar(60),"
        " user_id varchar(36), username varchar(100), resource varchar(200), path varchar(300),"
        " method varchar(10), status_code integer, payload_json text, prev_hash varchar(64),"
        " hash varchar(64))",
    )


def _materialize_journey_tables(db: Path) -> None:
    """建两张表并放一行"未复核的高危结论" + 三行留痕（j7 的对象、j8b 的篡改靶）。"""
    con = sqlite3.connect(db)
    try:
        with con:
            for statement in _journey_tables_sql():
                con.execute(statement)
            con.execute(
                "insert or replace into audit_findings (id, project_id, module, kind, title, severity,"
                " detail_json, source, llm_provider, reviewed, created_by) values (?,?,?,?,?,?,?,?,?,?,?)",
                (_JourneyFakeServer.FID, _JourneyFakeServer.PROJECT_ID, "bid_review", "issue",
                 _JourneyFakeServer.FINDING_TITLE, "high", "{}", "rule_engine", "mock", 0, "user-admin"))
            for seq in (1, 2, 3):
                con.execute(
                    "insert or replace into audit_events (seq, action, payload_json, prev_hash, hash)"
                    " values (?,?,?,?,?)",
                    (seq, "login", f'{{"entry_id": "e-{seq}"}}', f"h{seq - 1}", f"h{seq}"))
    finally:
        con.close()


def _synth_make_scratch_db(scratch_dir: Path, **kwargs) -> Path:
    """把副本来源也换成合成靶（`make_scratch_db` 的 `source` 默认值是**定义时**绑定的真路径，
    光换 `hs.DEV_DB` 换不动它 —— 这正是 I-3 在 CI 里会红的第二条路）。"""
    source = Path(hs.DEV_DB)
    dest = Path(scratch_dir) / "hush-audit.db"
    dest.write_bytes(source.read_bytes())
    for suffix in ("-wal", "-shm"):
        side = Path(str(source) + suffix)
        if side.exists():
            Path(str(dest) + suffix).write_bytes(side.read_bytes())
    _materialize_journey_tables(dest)
    return dest


@pytest.fixture
def synthetic_dev_db(tmp_path, monkeypatch):
    """在本用例自己的 `tmp_path` 里造一个几 KB 的真 sqlite 库 + 同名旁路文件，
    再把 `hush_server` 的两个模块常量注入进去（评审 I-3 的修法）。

    为什么不干脆 monkeypatch 掉锚点：锚点是**产品行为**（"原件不是钉住的那个值就别跑"），
    判据要跑的是锚点之后那条路。换成合成靶后 `file_md5` 与 `db_family_fingerprint` 都真的
    读了一遍文件，锚点逻辑本身照跑，而 `data/audit.db` 不再是任何用例的隐含前置。
    真原件的 md5 锚点仍留在执行器路径里（CLI 实跑 + 下面锚点那一支用例各自判一次）。
    """
    data_dir = tmp_path / "synth-data"
    data_dir.mkdir()
    db = data_dir / "audit.db"
    con = sqlite3.connect(db)
    with con:
        con.execute("CREATE TABLE synth_probe (id INTEGER PRIMARY KEY, note TEXT)")
        con.executemany(
            "INSERT INTO synth_probe (note) VALUES (?)", [(f"synthetic-row-{i}",) for i in range(200)]
        )
    con.close()
    for sidecar in _SYNTH_SIDECARS:
        (data_dir / sidecar).write_bytes(b"synthetic sidecar content\n")
    monkeypatch.setattr(hs, "DEV_DB", db)
    monkeypatch.setattr(hs, "DEV_DB_EXPECTED_MD5", hs.file_md5(db))
    monkeypatch.setattr(hs, "make_scratch_db", _synth_make_scratch_db)
    return db


class _FakeProc:
    """假 Popen：`alive=False` 时 `poll()` 返回 rc（等价于"child 已经没了"）。"""

    def __init__(self, *, alive: bool, pid: int = 4242) -> None:
        self._alive = alive
        self.pid = pid
        self.returncode = None if alive else 0

    def poll(self) -> int | None:
        return None if self._alive else 0


def _fake_handle(tmp_path: Path, *, alive: bool) -> hs.ServerHandle:
    return hs.ServerHandle(
        base_url="http://127.0.0.1:59999",
        port=59999,
        db_path=tmp_path / "hush-audit.db",
        log_path=tmp_path / "server.log",
        proc=_FakeProc(alive=alive),  # type: ignore[arg-type]
    )


# ────────────────────────── 计划点名的三条 ──────────────────────────


def test_service_that_cannot_start_is_blocked_not_fail(monkeypatch, tmp_path, synthetic_dev_db) -> None:
    """起不来 → 该项 BLOCKED（退出码 3），且绝不许把后面的检查静默吞掉。

    I-2：这条用例原来是**空真**的（评审 MY-7b 实测：`data/audit.db` 不存在时它仍 1 passed，
    因为 `boot_checks()` 先被原件锚点挡下，`spawn_server` 一次都没被调用，BLOCKED 来自锚点
    而不是"起不来"）。合成靶把锚点那一关真读过去，末尾的 `calls` 自证"这一条 BLOCKED 确实
    经过 spawn_server 抛的那条路" —— 两支现在各有各的判据，锚点那一支在下一条。
    """
    calls: list[dict] = []

    def boom(**kwargs):
        calls.append(dict(kwargs))
        raise hs.ServerLifecycleError("故意起不来：测试用")

    monkeypatch.setattr(jh.hush_server, "spawn_server", boom)
    checks = jh.boot_checks(port=0, scratch=tmp_path)
    boot = [c for c in checks if c.name == "boot_server"]
    assert boot and boot[0].status == jh.CHECK_BLOCKED, boot
    assert jh.exit_code(checks) == jh.EXIT_BLOCKED
    # 前置自证：BLOCKED 的成因必须是"起不来"，不是"锚点不符/读不到原件库"
    assert len(calls) == 1, f"spawn_server 被调了 {len(calls)} 次 —— 这条 BLOCKED 来自哪儿？"
    assert "故意起不来" in boot[0].detail, boot[0].detail
    assert "锚点" not in boot[0].detail and "读不到" not in boot[0].detail, boot[0].detail
    assert Path(calls[0]["log_path"]) == tmp_path / "server.log", calls[0]["log_path"]


def test_original_db_anchor_mismatch_blocks_before_any_spawn(monkeypatch, tmp_path, synthetic_dev_db) -> None:
    """I-2 的另一支，与上一条**分开**：锚点不符 / 原件读不到 → BLOCKED，且一次都不许 spawn。

    换靶、重锚都是人来判的事（`original_db_anchor_check` 的 docstring），执行器不许"锚点不对
    但还是要不起起来再说"。这一条同时是 I-3 的反面教材哨兵：它跑在合成靶上，
    所以 fresh clone 里也照样能判。
    """
    calls: list[int] = []
    monkeypatch.setattr(jh.hush_server, "spawn_server", lambda **kw: calls.append(1))

    # 支 1：原件在，但 md5 不是钉住的那个值
    monkeypatch.setattr(hs, "DEV_DB_EXPECTED_MD5", "0" * 32)
    checks = jh.boot_checks(port=0, scratch=tmp_path)
    assert calls == [], "锚点不符时却已经去起服务了"
    assert not (tmp_path / "hush-audit.db").exists(), "锚点不符时却已经复制了副本"
    assert checks[0].status == jh.CHECK_BLOCKED and "锚点不符" in checks[0].detail, checks[0].detail
    assert jh.exit_code(checks) == jh.EXIT_BLOCKED

    # 支 2：原件读不到（fresh clone 的真实形状）—— 同样 BLOCKED，同样不起服务
    monkeypatch.setattr(hs, "DEV_DB", tmp_path / "nope" / "audit.db")
    checks = jh.boot_checks(port=0, scratch=tmp_path)
    assert calls == [], "读不到原件时却已经去起服务了"
    assert checks[0].status == jh.CHECK_BLOCKED and "读不到原件库" in checks[0].detail, checks[0].detail


def test_expectation_is_derived_not_backfilled() -> None:
    """期望值必须来自"应当产出哪些项"，而不是已经产出的行。"""
    expected = jh.expected_names(journey_ran={"j1_login", "j2_project"}, breadth_ran=set())
    assert "j1_login" in expected and "j2_project" in expected
    # 自检行不进期望集：进了就是自己给自己发合格证（prove_* 两份也是这么定的）
    assert jh.LEDGER_CHECK_NAME not in expected


def test_dropped_row_fails_the_ledger() -> None:
    """少产出一行必须 FAIL 并点名。这是 R37/WI2 那条负例在执行器侧的等价物。

    （偏离申报：计划原文这一条把 j2_project 同时放进"实发"和"未产出"两处，并把算好的
    `emitted_expected` 丢在一旁不用 —— 那个写法在任何实现下都不可能红。这里按该条用例
    的名字（dropped row）修正成"期望两行、只发一行"，其余逐字保留。）
    """
    expected = jh.expected_names(journey_ran={"j1_login", "j2_project"}, breadth_ran=set())
    emitted = [jh.Check("j1_login", "PASS", "x")]  # j2_project 这一行没产出
    full, missing, dup, extra = jh.assemble_ledger(emitted, expected)
    assert missing == ["j2_project"], (missing, full)
    ledger_row = [c for c in full if c.name == jh.LEDGER_CHECK_NAME][0]
    assert ledger_row.status == "FAIL", ledger_row.detail


# ──────────────────────── 台账装配的另外两种坏形状 ────────────────────────


def test_undeclared_emitted_row_is_named_not_absorbed() -> None:
    """产出一行没人登记过的名字 = 台账红并点名（防止旅程函数自造判据名还自认通过）。"""
    expected = jh.expected_names({"j1_login"}, set())
    emitted = [jh.Check("j1_login", "PASS", "x"), jh.Check("j1_login_ghost", "PASS", "x")]
    full, missing, dup, extra = jh.assemble_ledger(emitted, expected)
    assert missing == [] and extra == ["j1_login_ghost"], (missing, dup, extra)
    ledger_row = [c for c in full if c.name == jh.LEDGER_CHECK_NAME][0]
    assert ledger_row.status == "FAIL", ledger_row.detail
    # 未登记的行留在输出里（不是被丢掉），这样"多产出的那行"本身也能被看见
    assert any(c.name == "j1_login_ghost" for c in full), full


def test_duplicated_row_fails_the_ledger() -> None:
    """同一步骤产出两行（例如 except 与 finally 各发一次）必须被点名 —— 它是 R-H6 的镜像病。"""
    expected = jh.expected_names({"j1_login"}, set())
    emitted = [jh.Check("j1_login", "PASS", "a"), jh.Check("j1_login", "FAIL", "b")]
    full, missing, dup, extra = jh.assemble_ledger(emitted, expected)
    assert dup == ["j1_login"], dup
    assert [c for c in full if c.name == jh.LEDGER_CHECK_NAME][0].status == "FAIL"


def test_declared_check_count_is_an_anchor_and_excludes_the_self_check_row() -> None:
    """"项数不许变少"的锚：声明面被静默摘项时这里先红，而不是等到台账自己给自己发合格证。

    Task 3–6 往旅程里加步骤时，这个数必须同步变大 —— 那是一次显式改动，不是一句注释。

    Task 4 把它从 16 抬到 **19**：加的是 R-H11（控制器追加）那三条坏上传
    `j3b_upload_zero_byte_rejected` / `j3b_upload_overlong_name_rejected` /
    `j3b_upload_illegal_type_rejected`；j4/j5/j6/j6b 四个名字本来就在计划的声明面里，
    本轮只是接线，声明面不因它们变大。
    """
    assert len(jh.DECLARED_CHECKS) == 19, jh.DECLARED_CHECKS
    assert jh.LEDGER_CHECK_NAME not in jh.DECLARED_CHECKS
    assert len(set(jh.DECLARED_CHECKS)) == len(jh.DECLARED_CHECKS), "声明面有重名"


# ─────────────────── 拆场三判：R-H6 / R-H7 / I-6 各有牙齿 ───────────────────


def test_teardown_clean_only_promises_the_child_it_was_given(monkeypatch, tmp_path) -> None:
    """R-H7：`shutdown` 不做进程树收割（真服务是两层进程，监听套接字在孩子手上，
    今天拆得干净靠 job object 不是靠它）。所以这一行只断"给它的 child 没了"，
    并且结论文本里不许出现"树"这种它做不到的承诺。"""
    jh._RUNTIME["handle"] = _fake_handle(tmp_path, alive=False)
    monkeypatch.setattr(jh.hush_server, "shutdown", lambda handle, **kw: None)
    monkeypatch.setattr(jh.hush_server, "worktree_snapshot", lambda *a, **kw: [])
    monkeypatch.setattr(jh.hush_server, "db_family_fingerprint", lambda *a, **kw: ())
    monkeypatch.setattr(jh.hush_server, "remove_scratch_dir", lambda *a, **kw: None)
    rows = jh._teardown_checks(scratch=tmp_path, own_service=True, before=([], ()))
    clean = [c for c in rows if c.name == "teardown_clean"]
    assert len(clean) == 1 and clean[0].status == jh.CHECK_PASS, clean
    assert "树" not in clean[0].detail and "tree" not in clean[0].detail.lower(), clean[0].detail

    # 反过来：child 还在 = 这一行必须红（残留服务会把下一轮的"端口被占"读成产品缺陷）
    jh._RUNTIME.clear()
    jh._RUNTIME["handle"] = _fake_handle(tmp_path, alive=True)
    rows = jh._teardown_checks(scratch=tmp_path, own_service=True, before=([], ()))
    clean = [c for c in rows if c.name == "teardown_clean"][0]
    assert clean.status == jh.CHECK_FAIL, clean.detail


def test_repo_dirty_is_caught_by_both_evidence_faces(monkeypatch, tmp_path) -> None:
    """I-6：`worktree_snapshot` 只有 git 一面（gitignored 的写动作一律看不见），
    所以"没把仓库弄脏"必须由 git 新增行 **和** 原件库家族指纹漂移两面各判一次。"""
    jh._RUNTIME.clear()
    monkeypatch.setattr(jh.hush_server, "remove_scratch_dir", lambda *a, **kw: None)
    monkeypatch.setattr(jh.hush_server, "db_family_fingerprint", lambda *a, **kw: ())

    # 面 1：git 面多出一行
    monkeypatch.setattr(jh.hush_server, "worktree_snapshot", lambda *a, **kw: ["?? data/oops.json"])
    rows = jh._teardown_checks(scratch=tmp_path, own_service=True, before=([], ()))
    dirty = [c for c in rows if c.name == "teardown_no_repo_writes"][0]
    assert dirty.status == jh.CHECK_FAIL and "oops.json" in dirty.detail, dirty.detail

    # 面 2：git 面干净，但原件库家族被写动（gitignored / mtime-only 的那一类）
    touched = (("audit.db", True, 3619210, 111, 111, "aaa"),)
    moved = (("audit.db", True, 3619210, 222, 111, "aaa"),)  # 只有 mtime_ns 变了
    monkeypatch.setattr(jh.hush_server, "worktree_snapshot", lambda *a, **kw: [])
    monkeypatch.setattr(jh.hush_server, "db_family_fingerprint", lambda *a, **kw: moved)
    rows = jh._teardown_checks(scratch=tmp_path, own_service=True, before=([], touched))
    dirty = [c for c in rows if c.name == "teardown_no_repo_writes"][0]
    assert dirty.status == jh.CHECK_FAIL and "mtime_ns" in dirty.detail, dirty.detail

    # 两面都没动才允许绿
    monkeypatch.setattr(jh.hush_server, "db_family_fingerprint", lambda *a, **kw: touched)
    rows = jh._teardown_checks(scratch=tmp_path, own_service=True, before=([], touched))
    clean = [c for c in rows if c.name == "teardown_no_repo_writes"][0]
    assert clean.status == jh.CHECK_PASS, clean.detail


def test_scratch_is_removed_exactly_once_and_leftovers_are_loud(monkeypatch, tmp_path) -> None:
    """R-H6：`remove_scratch_dir` 不幂等（路径已不存在会响亮报错），所以拆场路径上
    **只准调一次** —— 这条判据把调用次数本身钉住；删不掉时必须是 FAIL 行，不许静默。"""
    calls: list[Path] = []
    jh._RUNTIME.clear()
    monkeypatch.setattr(jh.hush_server, "worktree_snapshot", lambda *a, **kw: [])
    monkeypatch.setattr(jh.hush_server, "db_family_fingerprint", lambda *a, **kw: ())

    def fake_remove(path: Path, *a, **kw) -> None:
        calls.append(path)
        if Path(path).exists():  # 容忍第二次调用：这条判据断的是**次数**，不是删除动作本身
            Path(path).rmdir()

    scratch = tmp_path / "hush-run"
    scratch.mkdir()
    monkeypatch.setattr(jh.hush_server, "remove_scratch_dir", fake_remove)
    rows = jh._teardown_checks(scratch=scratch, own_service=True, before=([], ()))
    assert calls == [scratch], f"remove_scratch_dir 被调了 {len(calls)} 次（R-H6 只准一次）"
    assert [c for c in rows if c.name == "teardown_scratch_removed"][0].status == jh.CHECK_PASS

    # 删不掉 → 响亮
    calls.clear()
    scratch.mkdir()
    monkeypatch.setattr(
        jh.hush_server,
        "remove_scratch_dir",
        lambda *a, **kw: (_ for _ in ()).throw(hs.ServerLifecycleError("hush-audit.db-wal 还没放开")),
    )
    rows = jh._teardown_checks(scratch=scratch, own_service=True, before=([], ()))
    loud = [c for c in rows if c.name == "teardown_scratch_removed"][0]
    assert loud.status == jh.CHECK_FAIL and "wal" in loud.detail, loud.detail
    assert jh.exit_code(rows) == jh.EXIT_FAIL


# ──────────────────────────── 输出面红线 ────────────────────────────


class _JourneyFakeServer:
    """Task 3 之后执行器会真的跑 J1–J3，所以"台账不说谎"那几条用例需要一个**会答话的靶子**。

    姿势是把 `jh._client_for` 换成带 `httpx.MockTransport` 的**真 `JourneyClient`** ——
    只换掉套接字，`login/unwrap/j1/j2/j3` 的真码照跑（把客户端整个换成桩的话，
    这一层"改坏不红"的病就又回来了）。剧本自己的判据在 `tests/test_human_journey_findings.py`，
    这里只保证"执行器不会因为跑出真行而说谎"。

    `logins` 记的是**送进 login 的凭据**：口令泄漏那条判据因此有前置自证
    （不记的话，`sentinel not in out` 可能是空真 —— 口令压根没走过这条路）。

    Task 6：巡检的用表来自 `/api/openapi.json`，所以这个假服务端也得**真的端出那张表并答那些请求**。
    `OPENAPI_ROUTES` = 旅程自己的两条 projects 路由 + **16 个合成域**（每域一条无路径参数的 GET
    与一条 POST），`breadth_plan` 因此派生 17 域 × 三查 = **51 行 > 地板值 42**（R-H18.2）。
    这张表必须真的大到过地板，而不是让 `main()` 把 `routes_count` 传成 None 绕开地板 ——
    绕开就是**放宽判据**（spec §8），而地板恰恰是本任务最容易说谎那处的第一颗钉子。
    "表小到过不了地板"是另一件事，由 `test_main_breadth_below_the_floor_is_a_fail_row`
    用一张**显式小表**单独钉（那条用例喂 2 行路由，断 `breadth_summary` = FAIL 并带上两个实测数）。
    `handle()` 里巡检那一段是真的把三类请求答成三类 PASS 的形状（读 = items/total 信封、
    其中一个域回**空列表 + total=0** 以走 §6.1 第二条那一支、无鉴权写 = 可读 401、
    页面数据源 = 不 500），所以"理想服务端 main() 全绿"这句话把三查也算过了一遍。

    前端那张表（`frontend_api_routes()`）在本层由 `_BREADTH_UI_ROUTES` **合成**：
    理想服务端端不出真产品的 22 个域，若让运行时派生的真表与合成域表求交，交集为空 →
    每域 BLOCKED → "全绿"那条判据永远跑不起来。第三查的**派生本身**（真表非空、模板路径归域、
    逐条点名缺口）由 `tests/test_human_journey_findings.py` 在活的 openapi + 活的 frontend 上钉，
    本层只钉接线（R-H18.1 的"先派生后进期望集"、地板、预算、台账同源）。
    """

    #: 巡检用的**合成域**（名字前缀一眼是假靶，不与真产品模块名重合）
    BREADTH_DOMAINS: tuple[str, ...] = tuple(f"hushmod{i:02d}" for i in range(1, 17))
    #: 这一域故意回"items 空而 total=0"—— §6.1 第二条那一支（确实是空，不是静默 []）在接线层也得被走到
    EMPTY_LIST_DOMAIN = "hushmod03"
    #: 旅程自己会处理的路径前缀：这些**不**归巡检分支管，否则 projects/documents 的旅程响应会被顶掉
    _JOURNEY_PREFIXES = ("/api/v1/auth", "/api/v1/projects", "/api/v1/documents", "/api/v1/analysis",
                         "/api/v1/findings", "/api/v1/reports", "/api/v1/audit-events")

    #: 假服务端端出来的活路由表（巡检唯一用表的来源）
    OPENAPI_ROUTES: tuple[tuple[str, str], ...] = (
        ("GET", "/api/v1/projects/"),
        ("POST", "/api/v1/projects/"),
    ) + tuple(
        (method, f"/api/v1/{domain}/")
        for domain in BREADTH_DOMAINS
        for method in ("GET", "POST")
    )

    PROJECT_ID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    DOC_ID = "11111111-2222-3333-4444-555555555555"
    FID = "ffffffff-0000-1111-2222-333333333333"
    RID = "99999999-8765-4321-fedc-baaaaaaaaaaa"
    #: j7 拿去文书正文里找的那条结论的标题（与 `_materialize_journey_tables` 种进行同一个串）
    FINDING_TITLE = "连号发票疑似重复报销"

    def __init__(self, *, openapi_status: int = 200,
                 openapi_routes: tuple[tuple[str, str], ...] | None = None) -> None:
        self.logins: list[tuple[str, str]] = []
        self.project_name: str | None = None
        self.registrations: list[dict] = []
        self.report_requests: list[str] = []
        self.verify_calls = 0
        self.openapi_status = openapi_status
        self.openapi_routes = _JourneyFakeServer.OPENAPI_ROUTES if openapi_routes is None else openapi_routes
        self.openapi_requests = 0

    @staticmethod
    def _ok(data: object) -> httpx.Response:
        # 抄 app/api/response.py:api_success 的形状：{code: 0, message, data}
        return httpx.Response(200, json={"code": 0, "message": "success", "data": data})

    @staticmethod
    def _reject(status: int, message: str, *, code: object = None) -> httpx.Response:
        """理想服务端的"可读拒绝"：真状态码 + `code != 0` + 一句人看得懂的 message（app/api/error_handler.py）。"""
        return httpx.Response(status, json={"code": code if code is not None else status,
                                            "message": message, "data": None})

    def _j9_case(self, request: httpx.Request) -> httpx.Response | None:
        """J9 的六类真人误操作（理想服务端 = 每条都给真状态码的可读信封，实测形状见 findings 那组用例）。"""
        path, method = request.url.path, request.method
        auth = request.headers.get("Authorization") or ""
        if path.startswith("/api/v1/projects") and not auth:
            return self._reject(401, "Missing or invalid authorization header")
        if path.startswith("/api/v1/projects") and auth.endswith("not-a-real-token"):
            return self._reject(401, "Invalid credentials")
        if path == "/api/v1/projects/" and request.url.params.get("page_size") not in (None, "", "50"):
            if request.url.params.get("page_size") == "0":
                return self._reject(422, "请求参数验证失败")
        if (path, method) == ("/api/v1/projects/", "POST"):
            name = str(json.loads(request.content or b"{}").get("name") or "")
            if len(name) <= 1:
                return self._reject(422, "请求参数验证失败")
            if len(name) > 200:
                return self._reject(422, "请求参数验证失败")
        return None

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/openapi.json":
            # 巡检唯一用表的来源（`hush_client.openapi_paths()`）：形状照真服务的 openapi，
            # 方法键小写、path item 同级还带 responses —— 白名单之外的键（parameters/summary）
            # 由 openapi_paths() 自己滤掉，这里刻意**也**塞一条 `parameters` 进去，
            # 好让"把白名单简化成遍历 ops.keys()"那种改法当场显形（R-H31 第三条边界）。
            self.openapi_requests += 1
            if self.openapi_status != 200:
                return httpx.Response(self.openapi_status, json={"detail": "Not Found"})
            routes = self.openapi_routes
            return httpx.Response(200, json={"openapi": "3.1.0", "paths": {
                p: {**{m.lower(): {"responses": {"200": {"description": "ok"}}}
                      for m, q in routes if q == p},
                    "parameters": []}
                for _m, p in routes}})
        j9 = self._j9_case(request)
        if j9 is not None:
            return j9
        # 只有 JSON 请求才解 body：真上传走的是 multipart，无条件 json.loads 会在这里炸
        # （执行器把它记成 journey_crashed 行 —— 那正是"执行器不许把崩溃咽下去"的形状，但不是本用例想测的）。
        body: dict = {}
        if request.content and "json" in (request.headers.get("content-type") or "").lower():
            body = json.loads(request.content)
        if path == "/api/v1/auth/login":
            self.logins.append((str(body.get("username")), str(body.get("password"))))
            username = str(body.get("username"))
            role = "reviewer" if username.startswith("hush_rev") else (
                "admin" if username == "admin" else "auditor")
            return self._ok({
                "access_token": f"tok-{role}", "token_type": "bearer", "refresh_token": "r",
                "expires_in": 3600, "mfa_required": False,
                "user": {"id": f"user-{role}", "username": username, "role": role},
            })
        if path == "/api/v1/auth/me":
            token = (request.headers.get("Authorization") or "").replace("Bearer ", "")
            role = token.removeprefix("tok-") or "anonymous"
            return self._ok({"id": f"user-{role}", "username": role, "email": f"{role}@x",
                             "role": role, "is_active": True, "mfa_enabled": False,
                             "last_login": None, "created_at": None})
        if path == "/api/v1/projects/" and request.method == "POST":
            self.project_name = str(body.get("name"))
            return self._ok({"id": self.PROJECT_ID, "name": self.project_name, "audit_type": "financial"})
        if path == "/api/v1/projects/" and request.method == "GET":
            return self._ok({"items": [{"id": self.PROJECT_ID, "name": self.project_name}],
                             "total": 1, "page": 1, "page_size": 50, "total_pages": 1})
        if path.startswith("/api/v1/projects/"):
            if path.rsplit("/", 1)[-1] != self.PROJECT_ID:
                return httpx.Response(404, json={"code": 404, "message": "项目不存在", "data": None})
            return self._ok({"id": self.PROJECT_ID, "name": self.project_name, "audit_type": "financial"})
        if path == "/api/v1/documents/upload":
            # R-H11 的三种坏上传：理想服务端一律给**可读 400 拒绝信封**（本轮真跑的读数不是这样，
            # 见 task-4 报告的 F-25/F-26；这里的理想形状是给"修好之后 main() 仍全绿"留的可测面）。
            form = request.content.decode("utf-8", errors="replace")
            for marker in ("hush-zero-byte.txt", "HUSH 超长文件名", "hush-bad.exe"):
                if marker in form:
                    return httpx.Response(400, json={"code": 400, "message": f"文件不符合要求（{marker}）",
                                                     "data": None})
            # 真上传是 multipart；这里不重新解析表单，只证明"带 project_id 也收得住"
            return self._ok({"id": self.DOC_ID, "filename": "hush-sample.txt",
                             "file_path": f"uploads/project_{self.PROJECT_ID}/hush-sample.txt"})
        if path == "/api/v1/analysis/analyze":
            return self._ok({"issues": [{"issue": f"合成结论 {i}", "severity": "high"} for i in range(3)],
                             "total_issues": 3, "source": "rule_engine",
                             "provenance": {"llm_provider": "mock", "used_mock": True, "truncated": False}})
        if path.startswith("/api/v1/documents/") and path.endswith("/analyze"):
            return self._ok({"title": "合成文档", "detected_issues": [{"type": "no_bidding", "severity": "重大"}]})
        if path == "/api/v1/findings":
            return self._ok({"items": [{"id": self.FID, "project_id": self.PROJECT_ID,
                                        "module": "bid_review", "kind": "detection", "severity": "high",
                                        "title": self.FINDING_TITLE, "source": "rule_engine", "llm_provider": "mock",
                                        "reviewed": False, "reviewed_by": None, "reviewed_at": None,
                                        "created_by": "user-admin", "created_at": None, "detail": {}}],
                             "total": 1})
        if path.startswith("/api/v1/findings/") and path.endswith("/review"):
            token = (request.headers.get("Authorization") or "").replace("Bearer ", "")
            role = token.removeprefix("tok-") or "anonymous"
            if role in {"reviewer", "superadmin"}:
                return self._ok({"id": self.FID, "reviewed": True, "reviewed_by": f"id-{role}"})
            return httpx.Response(403, json={"code": "forbidden", "message": f"无权对 data 执行 approve（{role}）",
                                             "data": None})
        if path == "/api/v1/auth/register":
            self.registrations.append(dict(body))
            return self._ok({"access_token": "tok-reviewer", "token_type": "bearer", "refresh_token": "r",
                             "expires_in": 3600, "mfa_required": False,
                             "user": {"id": "user-reviewer", "username": str(body.get("username")),
                                      "role": "reviewer"}})
        if path.startswith("/api/v1/documents/project/"):
            pid = path.rsplit("/", 1)[-1]
            items = [{"id": self.DOC_ID, "project_id": pid}] if pid == self.PROJECT_ID else []
            return self._ok({"items": items, "total": len(items), "page": 1, "page_size": 50})
        if path == "/api/v1/documents/":
            return self._ok({"items": [{"id": self.DOC_ID, "filename": "hush-sample.txt",
                                       "project_id": self.PROJECT_ID}],
                             "total": 1, "page": 1, "page_size": 100})
        # ── Task 5：J7 报告两态 / J8 链自证（理想服务端 = 两态都对、篡改必被点名）──
        if path.startswith("/api/v1/reports/from-project/"):
            self.report_requests.append(path)
            if len(self.report_requests) == 1:
                return self._reject(409, "存在 1 条高危结论未经复核，不能生成正式报告", code="conflict")
            return self._ok({"id": self.RID, "project_id": self.PROJECT_ID,
                             "title": "HUSH 主旅程 审计报告", "format": "markdown", "byte_size": 2986})
        if path.startswith("/api/v1/reports/") and path.endswith("/download"):
            body = ("# HUSH 主旅程 审计报告\n\n## 四、问题详情\n\n- "
                    + self.FINDING_TITLE + "（重大）\n\n"
                    "## 文书依据与局限（系统自动生成）\n\n"
                    "- **正文条目来自哪里**：evidences + work_papers\n"
                    "- **本次分析结论来源(source)**：未知\n- **报告门禁**：本次生成前已运行并通过\n")
            return httpx.Response(200, text=body, headers={"content-type": "text/markdown; charset=utf-8"})
        if path == "/api/v1/audit-events/verify":
            self.verify_calls += 1
            if self.verify_calls == 1:
                return self._ok({"ok": True, "broken_at": None, "total": 3, "empty": False, "reason": None})
            # 第二次是**篡改之后**：真链会点名（探针实测 reason=hash_mismatch、broken_at=被改那一行的 seq）。
            # 这里刻意不再返回 ok —— 否则 j8b 永远验不到"防篡改是装饰品"那一带的形状。
            return self._ok({"ok": False, "broken_at": 2, "total": 3, "empty": False,
                             "reason": "hash_mismatch"})
        if path == "/api/v1/audit-events":
            return self._ok({"items": [{"seq": seq, "action": "login"} for seq in (3, 2, 1)],
                             "total": 3, "offset": 0, "limit": 200})
        breadth = self._breadth_answer(request)
        if breadth is not None:
            return breadth
        return httpx.Response(404, json={"code": 404, "message": f"虚拟服务不认识 {path}", "data": None})

    def _breadth_answer(self, request: httpx.Request) -> httpx.Response | None:
        """巡检三类请求的应答面（合成域那 16 个域；projects/documents 等旅程域仍走上面那些分支）。

        返回 None = 这不是巡检合成域的请求，交回上面既有的旅程分支。
        三种形状各对应一条 PASS 分支，且都是**真答话**，不是"没有 token 所以没点"：
          * 查1（带合法 token 的列表 GET）→ `items` + `total` + 分页信封，响应体是 JSON、
            没有 HTML/裸堆栈（§6.1 三条齐）；`EMPTY_LIST_DOMAIN` 那一域回**空列表 + total=0**，
            走"确实是空、不是被静默成 []"那一支（§6.1 第二条）；
          * 查2（`probe_unauth` 发的、不带 Authorization 的写）→ 可读 401 信封（§6.2 要的档位，
            过共用表 `_rejection_verdict` 的 `ok` 档）；
          * 查3（前端页面数据源 GET）→ 同一个 200 列表信封，**不 500**（§6.3 的唯一判据）。
        """
        parts = [p for p in request.url.path.split("/") if p]
        if len(parts) < 3 or parts[0] != "api" or parts[1] != "v1":
            return None
        if any(request.url.path.startswith(prefix) for prefix in self._JOURNEY_PREFIXES):
            return None
        domain = "/" + "/".join(parts[:3])
        auth = request.headers.get("Authorization") or ""
        if request.method == "GET":
            if not auth:
                return self._reject(401, "Missing or invalid authorization header")
            if parts[2] == self.EMPTY_LIST_DOMAIN:
                return self._ok({"items": [], "total": 0, "page": 1, "page_size": 50})
            return self._ok({"items": [{"id": self.PROJECT_ID, "name": f"{domain} 的合成行"}],
                             "total": 1, "page": 1, "page_size": 50})
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            if not auth:
                # 查2 要的正是这一档：**不带**凭据就被鉴权拦下（2xx 就是 §6.2 的红线，见 F-8 那一族）
                return self._reject(401, "Missing or invalid authorization header")
            return self._ok({"id": self.PROJECT_ID, "written_by": "authorized"})
        return None


def _breadth_ui_routes_for(routes: tuple[tuple[str, str], ...]) -> tuple[str, ...]:
    """把假服务端端出的 GET 路径当作"前端调过的那些数据源"（合成表，见 `_JourneyFakeServer` 的注释）。

    口径与真派生一致的地方在于：它是**从那张被端出来的表**算的，不是手抄的第二份清单 ——
    真派生的正确性（非空、模板归域、缺口逐条点名）在 `test_human_journey_findings.py` 的活表上钉。
    """
    return tuple(sorted({p for method, p in routes if method == "GET"}))


class _RecordingClient:
    """替 main() 把"起服务/等就绪/拆场"这几件事换成假动作，好让整条最小闭环
    在没有真子进程的情况下被跑一遍（真跑另见报告的 Step 4 原样输出）。

    `make_scratch_db` 不在这里换 —— 由 `synthetic_dev_db` 换成"从合成靶复制一份"（I-3），
    所以用这个类的用例**必须**带上那个 fixture，否则副本会去读真 `data/audit.db`。

    Task 3 起还多一件事：`_client_for` 换成"虚拟套接字的真 JourneyClient"（`_JourneyFakeServer`），
    否则 j1 会对假句柄那个不存在的端口发真连接、整本台账永远 BLOCKED。
    `journey=False` 时**不**换 —— 用于"服务在跑但没人答话"这一类形状。
    """

    def __init__(self, *, journey: bool = True,
                 openapi_routes: tuple[tuple[str, str], ...] | None = None,
                 openapi_status: int = 200) -> None:
        self.spawned_password: str | None = None
        self.spawn_calls: list[Path] = []
        self.shutdowns = 0
        self.removes = 0
        self.stdin_waits = 0
        self.server = (_JourneyFakeServer(openapi_routes=openapi_routes, openapi_status=openapi_status)
                       if journey else None)
        self.base_url_seen: list[str] = []

    def install(self, monkeypatch, tmp_path: Path) -> None:
        monkeypatch.setattr(jh.hush_server, "make_scratch_dir", lambda run_id: tmp_path)
        monkeypatch.setattr(jh.hush_server, "pick_free_port", lambda: 59998)

        def fake_spawn(*, db_path, port, log_path, admin_password, **kw):
            self.spawned_password = admin_password
            self.spawn_calls.append(Path(db_path))
            return _fake_handle(tmp_path, alive=False)

        monkeypatch.setattr(jh.hush_server, "spawn_server", fake_spawn)
        monkeypatch.setattr(jh.hush_server, "wait_ready", lambda handle, **kw: None)
        monkeypatch.setattr(jh.hush_server, "shutdown", lambda handle, **kw: setattr(self, "shutdowns", 1))

        def fake_remove(path, *a, **kw):
            self.removes += 1

        monkeypatch.setattr(jh.hush_server, "remove_scratch_dir", fake_remove)
        monkeypatch.setattr(jh.hush_server, "worktree_snapshot", lambda *a, **kw: [])
        # `db_family_fingerprint` 这里**不**换成桩：拆场的第二面证据真的去读合成靶（I-3），
        # 于是"原件库家族纹丝不动"这句话在测试里也是算出来的，不是桩给的。
        # `--serve-only` 的等 stdin 必须假动作化，否则用例会挂在真实 stdin 上；次数由用例断。
        monkeypatch.setattr(jh, "_wait_for_stdin_close", lambda: setattr(self, "stdin_waits", self.stdin_waits + 1))
        if self.server is not None:
            def fake_client_for(base_url: str):
                self.base_url_seen.append(base_url)
                return jh.hush_client.JourneyClient(
                    base_url, transport=httpx.MockTransport(self.server.handle)  # type: ignore[union-attr]
                )

            monkeypatch.setattr(jh, "_client_for", fake_client_for)
            # 第三查的用表在这一层是**合成**的（理由见 _JourneyFakeServer 的 docstring）：
            # 它是"被端出来的那张表"的投影，不是第二份手抄清单 —— 派生本身在 findings 层的活表上钉。
            monkeypatch.setattr(jh, "frontend_api_routes",
                                lambda *a, **kw: (_breadth_ui_routes_for(self.server.openapi_routes), ""))



def test_main_run_carries_no_password_and_self_checks_its_ledger(
    monkeypatch, tmp_path, capsys, synthetic_dev_db
) -> None:
    """硬约束"口令只准待在进程环境里" + "退出码与内容一致"（spec §9 第 1 条）：
    真跑一遍 main()，stdout/JSON 里都不许出现那串哨兵口令，台账自检行必须是 PASS 且 exit=0。

    I-3：`synthetic_dev_db` 让这条用例在 fresh clone 里也成立（原来它隐含依赖
    本机那个 md5 钉住的 gitignored 文件 —— 评审 MY-7b 实测 2 failed）。
    """
    sentinel = "SENTINEL-HUSH-PASSWD-not-real"
    client = _RecordingClient()
    client.install(monkeypatch, tmp_path)
    monkeypatch.setenv("HUSH_ADMIN_PASSWORD", sentinel)

    code = jh.main([])
    out = capsys.readouterr().out
    # 前置自证：哨兵口令确实走过这条路径（否则下面那句 not in 是空真）
    assert client.spawned_password == sentinel, client.spawned_password
    assert client.spawn_calls == [tmp_path / "hush-audit.db"], client.spawn_calls
    assert client.removes == 1, client.removes
    # Task 3 起这一趟**真的跑了 J1–J3**：口令因此还多走了一条路 —— login()。
    # 这条前置自证是"not in out"有牙齿的关键：不记 login 的入参，泄漏判据就只看 env→子进程那一段。
    logins = client.server.logins if client.server else []
    assert [u for u, _ in logins[:2]] == ["admin", "auditor"], [u for u, _ in logins]
    assert logins[0][1] == sentinel and logins[1][1] == jh.AUDITOR_DEMO_PASSWORD, [u for u, _ in logins]
    # 第三个身份是 j6b 现注册的（Task 4）：口令是当场随机生成、只活在本进程内存里，
    # 所以这里只断"多了一次 hush_rev_* 的登录，且它的口令既不是哨兵也不是演示账号口令"，
    # 绝不把那个口令抄进任何断言消息（抄进去就等于把凭据写进测试输出）。
    assert len(logins) == 3 and logins[2][0].startswith("hush_rev_"), [u for u, _ in logins]
    assert logins[2][1] not in {sentinel, jh.AUDITOR_DEMO_PASSWORD, ""}
    assert client.server.registrations, "j6b 没注册第二个身份"
    # ── Task 6：巡检这一趟也**真的跑了**，而且是"过了地板"地跑的 ──
    # 前置自证 1：期望集的行名确实来自服务端端出的那张表（不是 refusal 兜底那条路）。
    assert client.server.openapi_requests >= 1, "巡检的 plan 没有从假服务端端出的 openapi 派生"
    # 前置自证 2：这张合成表**合法地**过地板（R-H18.2）—— 全绿不是因为绕开了地板。
    derived = jh.breadth_plan(list(client.server.openapi_routes),
                              ui_routes=_breadth_ui_routes_for(client.server.openapi_routes))
    assert len(derived) >= jh.BREADTH_MIN_PLAN_ROWS, (len(derived), jh.BREADTH_MIN_PLAN_ROWS)
    # 前置自证 3：三查各至少有一行**真答话**的 PASS，不是"没有候选所以没点"
    assert f"PASS    {jh.BREADTH_SUMMARY}" in out, out
    read_rows = [name for name, _items in derived if name.endswith(jh.BREADTH_SEP + jh.BREADTH_SUFFIX_READ)]
    assert read_rows and all(f"PASS    {name}" in out for name in read_rows), out
    assert f"PASS    breadth:/api/v1/{client.server.EMPTY_LIST_DOMAIN}{jh.BREADTH_SEP}" in out, out
    assert "确实是空" in out, "§6.1 第二条那一支（空列表 + total=0）没在接线层被走到"
    assert sentinel not in out, "口令漏进 stdout 了"
    assert jh.AUDITOR_DEMO_PASSWORD not in out, "演示账号口令（F-3，源码字面量）漏进 stdout 了"
    assert "HUSH_ADMIN_PASSWORD" not in out and "SECRET_KEY" not in out, out
    assert "小计" in out and jh.LEDGER_CHECK_NAME in out, out
    # 三行旅程都产出了、且台账自检 PASS（自检行 PASS 才等于"名字与项数都对上了"，不是"印过就算"）
    for step in jh.planned_steps(""):
        assert f"PASS    {step}" in out, (step, out)
    assert code == jh.EXIT_ALL_PASS, out


def test_main_json_output_is_machine_readable_and_secret_free(
    monkeypatch, tmp_path, capsys, synthetic_dev_db
) -> None:
    """`--json` 是别的工具要吃的：形状（checks/counts/exit_code）与"不含口令"同时成立（I-3 同上一条）。"""
    sentinel = "SENTINEL-HUSH-PASSWD-not-real"
    client = _RecordingClient()
    client.install(monkeypatch, tmp_path)
    monkeypatch.setenv("HUSH_ADMIN_PASSWORD", sentinel)

    code = jh.main(["--json"])
    raw = capsys.readouterr().out
    payload = json.loads(raw)
    assert client.spawned_password == sentinel  # 前置自证
    assert client.server is not None and [u for u, _ in client.server.logins] == [
        "admin", "auditor", client.server.registrations[-1]["username"]]
    assert payload["exit_code"] == code == jh.EXIT_ALL_PASS
    names = [c["name"] for c in payload["checks"]]
    assert jh.LEDGER_CHECK_NAME in names and "boot_server" in names, names
    # Task 3 起 JSON 里必须看得见三行旅程 —— 看不见就是"跑没跑过"这件事又只能靠信执行器自己
    for step in jh.planned_steps(""):
        assert step in names, (step, names)
    # Task 6：巡检的每一行也要**在 JSON 里数得出来**（别的工具吃的就是这本台账；
    # "期望 = 实发"那句如果不含巡检行，它就还是两查的口径）
    breadth_names = _breadth_names_from_the_fake(client)
    assert len(breadth_names) >= jh.BREADTH_MIN_PLAN_ROWS, (len(breadth_names), jh.BREADTH_MIN_PLAN_ROWS)
    assert all(name in names for name in breadth_names), [n for n in breadth_names if n not in names]
    assert names.count(jh.BREADTH_SUMMARY) == 1, names
    assert client.server.openapi_requests >= 1, "巡检的 plan 没有从假服务端端出的 openapi 派生"
    assert payload["counts"][jh.CHECK_PASS] == len(payload["checks"])
    # 泄漏类断言一律"**先算布尔、消息里只放类别与摘要**"（独立复审 R1 M-5）：
    # pytest 的断言重写会把 `x not in raw` 的**左操作数原值**打进红 trace，而这些用例
    # 恰好只在"真泄漏那一刻"红 —— 那一刻的输出会被归档留证，等于用例自己完成泄漏。
    # 同文件 :763-765 早就立过这条规矩（绝不把口令抄进断言消息），这三行当时没跟着改。
    def _digest(value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]

    registered_password = (
        str(client.server.registrations[-1]["password"]) if client.server.registrations else ""
    )
    leak_candidates = (
        ("父环境哨兵口令", sentinel),
        ("SENTINEL 键名", "SENTINEL"),
        ("演示账号口令", jh.AUDITOR_DEMO_PASSWORD),
        ("本轮注册生成的一次性口令", registered_password),
        ("admin token 值", "tok-admin"),
        ("access_token 字段名", "access_token"),
    )
    leaked = [label for label, needle in leak_candidates if needle and needle in raw]
    assert not leaked, (
        f"JSON 报告里出现了不该有的东西：{leaked} —— 按红线只报**类别 + 摘要**，不印原值："
        f"哨兵={_digest(sentinel)} 演示口令={_digest(jh.AUDITOR_DEMO_PASSWORD)} "
        f"注册口令={_digest(registered_password)}"
    )


def test_reusing_a_dead_base_url_is_blocked_never_green(monkeypatch) -> None:
    """`--base-url` 不许给一个没在答话的端口发合格证（同一条 BLOCKED 口径）。

    这条同时把"别人起的服务连的是哪个库 HUSH 不知道"写进台账：按 `.env` 起的服务连的是
    `data/audit.db` **原件**，拿它跑旅程就是把原件当靶（评审 §12 本机 6 个存量 uvicorn 的形状）。
    """

    class _Httpx:
        def __init__(self, *, exc=None, status=200) -> None:
            self.exc, self.status = exc, status

        def get(self, url, **kw):
            if self.exc is not None:
                raise self.exc
            return type("R", (), {"status_code": self.status})()

    monkeypatch.setattr(jh.hush_server, "httpx", _Httpx(exc=OSError("拒绝连接")))
    dead = jh.reuse_base_url_check("http://127.0.0.1:59997")
    assert dead.status == jh.CHECK_BLOCKED and "不应答" in dead.detail, dead

    monkeypatch.setattr(jh.hush_server, "httpx", _Httpx(status=404))
    wrong = jh.reuse_base_url_check("http://127.0.0.1:59997")
    assert wrong.status == jh.CHECK_BLOCKED and "404" in wrong.detail, wrong

    monkeypatch.setattr(jh.hush_server, "httpx", _Httpx(status=200))
    live = jh.reuse_base_url_check("http://127.0.0.1:59997")
    assert live.status == jh.CHECK_PASS and "原件" in " ".join(live.hints), live


def test_main_blocks_and_still_prints_the_ledger_when_service_never_started(
    monkeypatch, tmp_path, capsys, synthetic_dev_db
) -> None:
    """服务起不来时 `--serve-only` 不许阻塞等待、更不许只印一行就走：
    BLOCKED 的 boot_server 必须连同台账一起打印，退出码 3（spec §9 第 1 条：码与内容一致）。"""
    calls: list[int] = []
    client = _RecordingClient()
    client.install(monkeypatch, tmp_path)

    def boom(**kwargs):
        calls.append(1)
        raise hs.ServerLifecycleError("故意起不来：serve-only 路径")

    monkeypatch.setattr(jh.hush_server, "spawn_server", boom)
    code = jh.main(["--serve-only", "--port-file", str(tmp_path / "port")])
    out = capsys.readouterr().out
    assert calls == [1], f"这条 BLOCKED 的成因不是「起不来」（spawn_server 被调 {len(calls)} 次）"
    assert code == jh.EXIT_BLOCKED, out
    assert "BLOCKED" in out and "boot_server" in out and "小计" in out, out
    assert "故意起不来：serve-only 路径" in out, out
    assert client.stdin_waits == 0, "服务没起来却还去等 stdin（Playwright 会永远挂着）"
    assert not (tmp_path / "port").exists(), "服务没起来却写了 port 文件"
    assert client.removes == 1, client.removes


# ─────────────────── C-1：期望集的来源在装配处也要有判据 ───────────────────


def test_main_expectation_comes_from_the_plan_not_from_the_rows(
    monkeypatch, tmp_path, capsys, synthetic_dev_db
) -> None:
    """C-1（评审 MY-1 那条存活变异）：期望集必须**先于**实发行定下来，回填在这里必须先红。

    形状是 brief 给的 (a)+(c)：计划里点名一个**本轮永远不会被产出**的名字、实发里没有它 →
    台账必须报 `没跑到 [...]` 且退出码 1，而"期望 N 项"这个数必须等于**计划**数（5）、
    不等于实发数（4）。回填的实现会算出"期望 4 项；实发 4 项"并把那一行凭空抹掉 ——
    那正是评审测到的 `EXIT=1 → EXIT=0` 退化。

    （R-H19：这个名字从今天起是**合成**的，由本用例注进 `DECLARED_CHECKS`，不再跟着接线进度换。
    历史上它被换过三次（`j1_login_two_roles` → `j4…` → `j7…` → `breadth_summary`），每接一次线
    就得手动找下一个"声明了但没人产出"的名字，而 Task 6 之后声明面里**再没有**这样的名字了。
    换成 `SENTINEL_ROW` 不是放宽断言：期望数 5、实发数 4、"没跑到 ['…']"、
    "期望 4 项不许出现"这四句一条都没动，判的还是同一件事，只是以后再也不会漂。）
    """
    monkeypatch.setattr(jh, "DECLARED_CHECKS", tuple(jh.DECLARED_CHECKS) + (SENTINEL_ROW,))
    never_wired = SENTINEL_ROW
    planned = jh.planned_names(own_service=True, only=never_wired)
    assert len(planned) == 5, planned              # 声明面加项时这条要显式跟着改，不许静默
    assert never_wired in planned, planned

    client = _RecordingClient()
    client.install(monkeypatch, tmp_path)
    code = jh.main(["--only", never_wired])
    out = capsys.readouterr().out

    assert client.spawn_calls, "前置自证：这一轮真的走到了 spawn_server"
    assert client.server is not None and client.server.logins == [], \
        f"--only {never_wired} 却把已接线的 J1–J9 也跑了：{client.server.logins}"
    assert client.server.openapi_requests == 0, \
        f"--only {never_wired} 那一支却去派生了巡检用表"
    assert code == jh.EXIT_FAIL, out
    assert f"没跑到 ['{never_wired}']" in out, out
    assert f"期望 {len(planned)} 项（从输入派生）" in out, out
    assert "实发 4 项" in out, out
    assert f"期望 {len(planned) - 1} 项" not in out, "回填算出来的那个期望数不许出现在台账里"


def test_main_a_dropped_breadth_summary_row_is_named_not_forgiven(
    monkeypatch, tmp_path, capsys, synthetic_dev_db
) -> None:
    """正文 Step 4 的那半边（R-H19 明写"与上面那半边不是同一件事，别合并"）：
    **少产出一行必须红**。这里摘的正是恒产出的 `breadth_summary`。

    桩只把小计行从 `run_breadth` 的返回值里拿掉，期望集照旧带着它（它是
    `build_breadth_plan` 在第一个请求之前就声明过的名字）→ 台账必须以"没跑到"点名它，
    退出码 FAIL。把这条与上面那条合并成"同一个名字既当'没接线'又当'少产出'"，
    就是 R-H19 要结束的那种借名写法。
    """
    client = _RecordingClient()
    client.install(monkeypatch, tmp_path)
    real_run_breadth = jh.run_breadth

    def without_summary(*args, **kwargs):
        return [row for row in real_run_breadth(*args, **kwargs) if row.name != jh.BREADTH_SUMMARY]

    monkeypatch.setattr(jh, "run_breadth", without_summary)
    code = jh.main([])
    out = capsys.readouterr().out

    assert client.server is not None and client.server.openapi_requests >= 1, "这一轮真去派生过用表"
    assert code == jh.EXIT_FAIL, out
    ledger_line = _row_line(out, jh.LEDGER_CHECK_NAME)
    assert "没跑到" in ledger_line and jh.BREADTH_SUMMARY in ledger_line, ledger_line
    # 其余巡检行仍然一行不少地产出（少的那一行就是被桩摘掉的那一行，不是"整段没跑"）
    for name, _items in jh.breadth_plan(list(client.server.openapi_routes),
                                       ui_routes=_breadth_ui_routes_for(client.server.openapi_routes)):
        assert name in out, name


def test_main_asks_planned_names_for_the_expectation(monkeypatch, tmp_path, capsys, synthetic_dev_db) -> None:
    """C-1 的 (b) 面：直接断言 `main()` 用的期望集**就是 planned_names() 的返回值**。

    桩返回一个实发里永远不会出现的名字。实现改成从 checks 反推时这条桩不会被调用
    （`seen` 为空 → 第一条断言就炸）；即便被调用却又被实发行覆盖，那句"没跑到"也不会出现。

    本轮 Minor 13 起第三个参数还多钉一件事：**顺序**。main() 交的是 plan 顺序的元组，
    于是台账里一个域排成 read → unauth_write → ui_source（点击顺序），不再是字典序的
    read → ui_source → unauth_write；断言从 `set(...)` 换成 `tuple(...)` 是**变严**不是变松
    （换实现把 sorted() 加回来就红，见 test_breadth_rows_are_printed_in_the_order_they_were_clicked）。

    Task 6（R-H18.1）把这一条改成**两次调用**的真相，并把第三个参数也记下来：
      * 第一次在 boot 之前 —— 兜底（连服务都没起来时也要有一本台账可打），`breadth_ran` 必须是 None；
      * 第二次在巡检用表派生之后、第一个巡检请求之前 —— 它带 plan 的名字，期望集**以它为准**。
    断言只认"最后一调用带名字、兜底那一次不带"，因为反过来的实现（先带名字再被兜底覆盖）
    等于期望集回到"不含巡检"，那正是 R-H18 要防的缩水。
    期望的巡检名字由本用例**直接调 `breadth_plan()` 的纯函数面**在假服务端自己的路由表上重算
    （R-H18.3：不许调 `expectation_input()`，用被测函数验被测函数就是装饰）。
    """
    seen: list[tuple[bool, str, object]] = []
    plan = (
        "boot_server",
        "j9_plan_only_step_never_emitted",
        "teardown_clean",
        "teardown_scratch_removed",
        "teardown_no_repo_writes",
    )

    def fake_planned(*, own_service, only="", breadth_ran=None):
        seen.append((bool(own_service), str(only), breadth_ran))
        return plan

    monkeypatch.setattr(jh, "planned_names", fake_planned)
    client = _RecordingClient()
    client.install(monkeypatch, tmp_path)
    assert client.server is not None
    # **独立重算**：巡检的行名 = breadth_plan(假服务端端出的那张表, 合成前端表) + 恒产出的小计行
    routes = list(client.server.openapi_routes)
    derived = jh.breadth_plan(routes, ui_routes=_breadth_ui_routes_for(client.server.openapi_routes))
    expected_breadth = tuple(name for name, _items in derived) + (jh.BREADTH_SUMMARY,)
    fallback_only = ",".join(jh.planned_row_names(""))
    code = jh.main([])
    out = capsys.readouterr().out

    assert seen == [
        (True, fallback_only, None),
        (True, fallback_only + "," + ",".join(expected_breadth), tuple(expected_breadth)),
    ], f"main() 没有按'先兜底、再带巡检名'这两步向 planned_names() 要期望集：{seen}"
    assert code == jh.EXIT_FAIL, out
    assert "没跑到 ['j9_plan_only_step_never_emitted']" in out, out
    emitted = (1 + len(jh.planned_row_names("")) + len(expected_breadth)
               + len(jh.TEARDOWN_CHECKS))  # boot + 全部旅程行 + 巡检行 + 拆场三判
    assert f"期望 {len(plan)} 项" in out and f"实发 {emitted} 项" in out, (out, emitted)


# ───────────── I-1：--serve-only 的退出码必须跟着拆场结论走 ─────────────


def test_serve_only_exit_code_follows_the_teardown_verdict(
    monkeypatch, tmp_path, capsys, synthetic_dev_db
) -> None:
    """I-1：Task 7 的 Playwright `globalTeardown` 只吃 serve-only 的退出码。

    两支各一条：拆场全绿 → 0，并且只印**一行**结论（整本台账不许来干扰 globalSetup
    解析那行 ready）；拆场坏一支 → 非 0 且把坏掉那行的名字印出来。评审 MY-6 实测的形状是
    "普通跑 EXIT=1、--serve-only 仍 EXIT=0 且台账根本没印出来"。
    """
    port_file = tmp_path / "port"
    client = _RecordingClient()
    client.install(monkeypatch, tmp_path)

    code = jh.main(["--serve-only", "--port-file", str(port_file)])
    out = capsys.readouterr().out
    assert client.stdin_waits == 1, "没真的等过 stdin 就等于没进过拆场阶段"
    assert port_file.read_text(encoding="utf-8") == "http://127.0.0.1:59999", port_file
    assert code == jh.EXIT_ALL_PASS, out
    assert "拆场结论" in out, out
    assert len([line for line in out.splitlines() if "拆场结论" in line]) == 1, out
    assert jh.LEDGER_CHECK_NAME not in out, "serve-only 不许把整本台账搬到 stdio 上"
    assert "PASS" in out and "boot_server" not in out, out

    # 坏一支：scratch 删不掉（R-H6 要求它响亮）→ serve-only 的码必须跟着红，且点名
    def boom_remove(path, *a, **kw):
        raise hs.ServerLifecycleError("hush-audit.db-wal 还没放开")

    monkeypatch.setattr(jh.hush_server, "remove_scratch_dir", boom_remove)
    code = jh.main(["--serve-only", "--port-file", str(tmp_path / "port2")])
    out = capsys.readouterr().out
    assert code == jh.EXIT_FAIL, out
    assert "teardown_scratch_removed" in out, out
    assert "拆场结论" in out, out


# ───────────── 小账：BLOCKED 的取证线索 / --port-file 的落点栅栏 ─────────────


def test_serve_only_never_drives_the_service_it_just_started(
    monkeypatch, tmp_path, capsys, synthetic_dev_db
) -> None:
    """Task 3 的新边界：`--serve-only` 那条路上 HUSH **一步都不跑**（使用者是 Playwright）。

    两个面都要断，缺一个就能糊过去：
      * 不产旅程行（`_client_for` 一次都不许被调用）—— 否则 ready 行了还在替人点界面；
      * 期望集里也不许有旅程名（`expectation_input(..., serve_only=True)` 必须是空串）——
        否则台账会一边印"没跑到 j1…"一边把这一轮说成完整。
    """
    client = _RecordingClient()
    client.install(monkeypatch, tmp_path)
    code = jh.main(["--serve-only", "--port-file", str(tmp_path / "port")])
    out = capsys.readouterr().out
    assert client.stdin_waits == 1, client.stdin_waits
    assert client.base_url_seen == [], f"--serve-only 却去驱动服务了：{client.base_url_seen}"
    assert jh.expectation_input("", serve_only=True) == ""
    assert jh.planned_names(own_service=True, only=jh.expectation_input("", serve_only=True)) == (
        "boot_server", "teardown_clean", "teardown_scratch_removed", "teardown_no_repo_writes",
    )
    assert code == jh.EXIT_ALL_PASS, out
    assert "j1_login_two_roles" not in out, out


def test_run_journey_crash_still_prints_a_loud_ledger(monkeypatch, tmp_path, capsys, synthetic_dev_db) -> None:
    """执行器自己炸了不许把台账带走（R-H5 那个形状），也不许把炸点咽成安静的一行。

    做法：让 `run_journey` 抛非预期异常 → `_run_journey_phase` 产一行**故意没登记**的
    `journey_crashed(…)`，于是台账同时报"未登记"与"没跑到"，退出码 1（不是 0、不是崩溃）。
    """
    client = _RecordingClient()
    client.install(monkeypatch, tmp_path)
    real = jh.run_journey

    def explode(*a, **kw):
        raise RuntimeError("执行器自己炸了：测试用")

    monkeypatch.setattr(jh, "run_journey", explode)
    try:
        code = jh.main([])
    finally:
        monkeypatch.setattr(jh, "run_journey", real)
    out = capsys.readouterr().out
    assert code == jh.EXIT_FAIL, out
    assert "journey_crashed" in out, out
    assert "执行器自己炸了：测试用" in out, out
    ledger_line = next((ln for ln in out.splitlines() if "check_ledger_complete" in ln), out)
    assert "未登记" in ledger_line and "没跑到" in ledger_line, ledger_line
    for step in jh.planned_steps(""):
        assert step in ledger_line, (step, ledger_line)  # 少产出的三步逐个点名，不是含糊一句"少了几行"
    assert client.removes == 1, "炸了却没拆场（R-H6 的调用点仍在 finally 上）"


def test_blocked_boot_inlines_a_scrubbed_log_tail(monkeypatch, tmp_path, synthetic_dev_db) -> None:
    """Min-2：BLOCKED 的 hint 原来指向 `scratch/server.log`，而那个目录随后就被拆场删掉。

    现在把尾部**内联**进结论（就地留证），并且先脱敏 —— 硬约束"输出/JSON 绝不含口令"
    在这一行上同样成立：日志里出现本轮口令时，进结论的必须是脱敏后的形状。
    """
    sentinel = "SENTINEL-HUSH-PASSWD-not-real"
    (tmp_path / "server.log").write_text(
        "\n".join([f"INFO boot line {i}" for i in range(30)] + [f"starting with {sentinel}"]),
        encoding="utf-8",
    )

    def boom(**kwargs):
        raise hs.ServerLifecycleError("服务 3 秒内没就绪")

    monkeypatch.setattr(jh.hush_server, "spawn_server", boom)
    checks = jh.boot_checks(port=59998, scratch=tmp_path, admin_password=sentinel)
    row = checks[0]
    blob = " | ".join([row.detail, *row.hints])
    assert row.status == jh.CHECK_BLOCKED, row
    assert sentinel not in blob, "口令顺着日志尾部漏进结论了"
    assert "已脱敏" in blob, blob                      # 哨兵那行确实过了脱敏，不是恰好落在尾部之外
    assert "INFO boot line 29" in blob, blob           # 尾部真的内联进来了
    assert "INFO boot line 0" not in blob, blob        # 只取尾部若干行，不是把整份日志搬出来
    assert "内联" in blob, blob                        # 文案要说明这是内联留证，不是指向将被删掉的文件


@pytest.mark.parametrize(
    "relative",
    [Path("data") / "hush-portfile-probe", Path("hush-portfile-probe"), Path("app") / "port"],
)
def test_port_file_refuses_destinations_inside_the_repo(
    monkeypatch, tmp_path, relative, synthetic_dev_db
) -> None:
    """Min-5：`--port-file` 是个能往任意路径写文件的开关，之前没有落点栅栏。

    口径与 `hush_server.make_scratch_db` 对 `data/` 的拒绝一致并更严一档：仓库内一律拒绝，
    唯一例外是运行期产物根 `.superpowers/tmp/`；仓库外（系统 tmp、Playwright 自己的目录）放行。
    拒绝走 argparse 的用法错误 = 2（与 `--serve-only/--base-url` 互斥同族），不是结论态。
    """
    client = _RecordingClient()
    client.install(monkeypatch, tmp_path)
    bad = REPO / relative
    try:
        with pytest.raises(SystemExit) as excinfo:
            jh.main(["--serve-only", "--port-file", str(bad)])
        assert excinfo.value.code == 2, excinfo.value.code
        assert not bad.exists(), f"栅栏没拦住，port 文件被写进了仓库：{bad}"
    finally:
        bad.unlink(missing_ok=True)  # 栅栏被改坏（本条变异的形状）时这里兜底，不给仓库留脏文件


def test_port_file_guard_admits_runtime_root_and_outside_repo() -> None:
    """栅栏的另一面：合法落点必须放行，否则 I-1 的 serve-only 会把 Playwright 一起挡死。"""
    assert jh.port_file_refusal(Path(hs.REPO_ROOT) / ".superpowers" / "tmp" / "t7" / "port") is None
    assert jh.port_file_refusal(Path(hs.REPO_ROOT) / ".superpowers" / "tmp" / "port") is None
    assert jh.port_file_refusal(Path("C:/Users/other/.cache/hush/port")) is None
    assert jh.port_file_refusal(Path("/tmp/hush/port")) is None
    for blocked in (
        Path(hs.DATA_DIR) / "port",
        Path(hs.REPO_ROOT) / "port",
        Path(hs.REPO_ROOT) / ".superpowers" / "port",
        Path(hs.REPO_ROOT) / ".superpowers" / "sdd" / "port",
    ):
        assert jh.port_file_refusal(blocked) is not None, blocked


# ───────────── 复审轮 1 结转：N-1 并集回填 / N-4 单用 --port-file ─────────────


def test_port_file_without_serve_only_is_a_usage_error(
    monkeypatch, tmp_path, synthetic_dev_db
) -> None:
    """N-4：`--port-file` 单独用今天是**静默忽略**（不写文件、也不报错），使用者以为写了。

    与 `--serve-only/--base-url` 互斥同一族：参数之间的这种搭配是用法错，走 argparse 的 2，
    不是一种结论态。（`_serve_only` 里 `args.port_file or scratch/port` 那条兜底留着 ——
    加了这条栅栏之后，它只在 serve-only 下可达。）
    """
    client = _RecordingClient()
    client.install(monkeypatch, tmp_path)
    with pytest.raises(SystemExit) as excinfo:
        jh.main(["--port-file", str(tmp_path / "port")])
    assert excinfo.value.code == 2, excinfo.value.code
    assert not (tmp_path / "port").exists(), "--port-file 在非 serve-only 模式下却写了文件"
    assert client.stdin_waits == 0, "用法错却已经进到 serve-only 的等待里"


# ─────────── 复审轮 2 结转：N-7 按模式吸收 / N-8 只吸收声明名 / N-9 base-url 装配面 ───────────


def _breadth_names_from_the_fake(client: _RecordingClient) -> tuple[str, ...]:
    """用例侧**独立**重算巡检的行名：直接调 `breadth_plan()` 的纯函数面，
    喂假服务端自己端出的那张路由表（R-H18.3：不许调 `expectation_input()`，
    用被测函数验被测函数就是装饰；也不许抄 `main()` 的返回值）。
    """
    assert client.server is not None
    derived = jh.breadth_plan(list(client.server.openapi_routes),
                              ui_routes=_breadth_ui_routes_for(client.server.openapi_routes))
    return tuple(name for name, _items in derived) + (jh.BREADTH_SUMMARY,)


#: R-H19：台账那颗"声明过、本轮没计划"的 token **不再借接线进度的名字**。
#: 这个名字是合成的、并且由用例自己注进 `DECLARED_CHECKS`，于是以后接线多少步都不必回来改它，
#: 而 `expected = planned ∪ (emitted ∩ DECLARED)` 那种吸收型实现**永远**在这里红。
SENTINEL_ROW = "row_declared_but_never_planned"


@pytest.mark.parametrize(
    "argv",
    (
        [],
        ["--only", "j1_login_two_roles"],
        ["--json"],
        ["--base-url", "http://127.0.0.1:59999"],
    ),
    ids=("普通", "--only", "--json", "--base-url"),
)
def test_no_argv_shape_may_absorb_an_undeclared_row(
    monkeypatch, tmp_path, capsys, argv, synthetic_dev_db
) -> None:
    """N-7/N-8/N-9（复审轮 2 实测存活的三种"换个形状就活了"）：吸收可以**按模式**、可以**只吸声明过的名**。

    上一轮那条判据只跑 `main([])`，于是 `if args.only: expected = planned ∪ emitted` 这种
    "只在某个 argv 下回填"的实现 24 条全绿；`expected = planned ∪ (emitted ∩ DECLARED)` 同样全绿 ——
    Task 3 的真实病状就是"计划与产出同源两处写"，名字声明过、本轮没计划，正会被这种形状抹掉。
    而 `--base-url` 那一支今天**没有任何判据从 `main()` 走过**：它该是"期望 1 项、拆场三判不适用"，
    这个形状只在纯函数面上断过（N9）。这里一次把三面都堵上。

    Task 6（R-H18.3）加进来的两面：期望集里必须有巡检的行名，且**行名与 plan 同源**；
    而 `--only` 那一支巡检的行名必须是**空**（那条路上 plan 根本不派生，`openapi_requests == 0`
    就是它真的一个巡检请求都没发的自证）。
    """
    client = _RecordingClient()
    client.install(monkeypatch, tmp_path)
    undeclared = "j9_row_nobody_declared"
    # "声明过、本轮没计划"这个名字与接线进度无关（R-H19）：合成名 + 用例把它注进声明面。
    # 于是这一支不再需要"每接一次线就找一个还没接的名字"，而吸收型实现照样永远红。
    monkeypatch.setattr(jh, "DECLARED_CHECKS", tuple(jh.DECLARED_CHECKS) + (SENTINEL_ROW,))
    declared_not_planned = SENTINEL_ROW
    own_service = "--base-url" not in argv

    if own_service:
        real_boot = jh.boot_checks

        def boot_with_extra(**kwargs):
            return list(real_boot(**kwargs)) + [
                jh.Check(undeclared, jh.CHECK_PASS, "某个新加的旅程函数自造的判据名"),
                jh.Check(declared_not_planned, jh.CHECK_PASS, "声明过、但本轮没计划到的名字"),
            ]

        monkeypatch.setattr(jh, "boot_checks", boot_with_extra)
    else:
        # `main()` 在这条路上是 `checks.append(reuse_base_url_check(...))`：一行进台账。
        # 桩直接把那一行的名字换成没登记过的，于是"计划要 boot_server、实发给了别的"这个形状成立，
        # 而吸收型实现会把 boot_server 那面报成 missing、把这行悄悄认成期望。
        monkeypatch.setattr(
            jh, "reuse_base_url_check",
            lambda base_url: jh.Check(undeclared, jh.CHECK_PASS, "复用桩：这一行没人登记过"),
        )

    # 判据**自己重算一遍**"本轮输入 → 喂给 planned_names 的那份行名"（不抄 expectation_input，
    # 抄了就是用被测函数验被测函数）：已接线且被 --only 选中的 + argv 里写了的原始名字
    # + 巡检的行名（`--only` 过滤掉巡检 → 空集，R-H18.3 的那个 argv 形状）。
    only_input = _only_of(argv)
    breadth_names = () if only_input else _breadth_names_from_the_fake(client)
    fed_into_plan = ",".join(dict.fromkeys(
        jh.planned_row_names(only_input)
        + tuple(p.strip() for p in only_input.split(",") if p.strip())
        + breadth_names
    ))
    planned = jh.planned_names(own_service=own_service, only=fed_into_plan,
                               breadth_ran=set(breadth_names))
    code = jh.main(argv)
    out = capsys.readouterr().out
    assert client.stdin_waits == 0, "这条判据必须走普通路径（serve-only 的 stdout 是另一套契约）"
    assert code == jh.EXIT_FAIL, out
    if only_input:
        assert client.server is not None and client.server.openapi_requests == 0, \
            "--only 过滤掉了巡检，却仍然去端 openapi 取用表（plan 应为空，R-H18.3）"
        assert jh.BREADTH_SUMMARY not in out, f"--only 那一支却产了巡检行：{out}"
    elif own_service:
        assert client.server is not None and client.server.openapi_requests >= 1, \
            "巡检的行名不是从服务端端出的那张表派生的（期望集没有同源）"
    # 断在**自检那一行**上，不是"整个 stdout 里找得到这个名字"：台账会把每一行自己的名字都印出来，
    # 被吸收掉的判据名照样在 stdout 里 —— 只在文案上找名字的那句断言是空的（复审 N-8 的点正在这里）。
    if "--json" in argv:
        # R-H37 之后 `--json` 是多行、且每行是一整个对象：按行找"名字出现在哪一行"这个
        # 老办法会把 detail 与 name 拆成两行而读空。这里改成**按对象取**那一位的对外文本，
        # 判的还是同一件事（自检那一行说了什么），而且不再依赖输出的排版。
        row = next(item for item in json.loads(out)["checks"] if item["name"] == jh.LEDGER_CHECK_NAME)
        ledger_line = " | ".join([row["detail"], row["command"], *row["hints"]])
    else:
        ledger_line = next((ln for ln in out.splitlines() if "check_ledger_complete" in ln), out)
    assert "未登记" in ledger_line, ledger_line
    assert undeclared in ledger_line, ledger_line
    if own_service:
        assert declared_not_planned in ledger_line, ledger_line
    assert f"期望 {len(planned)} 项" in ledger_line, ledger_line  # N-10：数从计划算出来，不硬编码
    assert f"期望 {len(planned) + 1} 项" not in ledger_line, "实发行的名字被并进期望集了"
    # 巡检的行**全部**在期望集里（少一行就是台账自己给自己发合格证），且真被产出
    for name in breadth_names:
        assert name in planned, f"{name} 是 plan 的行名却不在期望集里"
    assert not breadth_names or breadth_names[-1] == jh.BREADTH_SUMMARY, breadth_names
    # Task 3 的另一面：**已接线又被计划**的步骤必须真被产出 —— 少产出一行时，吸收型实现
    # （`expected |= emitted`）会把那一行读成"完整"，台账自检于是自己给自己发合格证。
    missing_part = ledger_line.split("没跑到")[1].split("；")[0] if "没跑到" in ledger_line else ""
    for step in jh.planned_steps(only_input):
        assert step not in missing_part, f"{step} 计划过、也接了线，却被台账报成没跑到：{ledger_line}"
    if not only_input:
        for name in breadth_names:
            assert name not in missing_part, f"巡检行 {name} 计划过却没被产出：{ledger_line}"


def _only_of(argv: list[str]) -> str:
    """把 argv 里的 `--only` 值取出来喂给 `planned_names`（判据的期望集必须与 main 同一口径来源）。"""
    return argv[argv.index("--only") + 1] if "--only" in argv else ""


# ─────────── Task 6 WI-4a：地板的判别式 + 前端表读不到时巡检仍然逐行点 ───────────


def _row_line(out: str, name: str) -> str:
    """台账里某一行的那一行输出（`_emit` 的形状是 `{状态:<7} {名字} —— {判词}`）。

    按"状态列之后正好是这个名字"来认，不是"整段 stdout 里找得到这个名字" ——
    后者会把台账自检行里那些列名/别名也算进去（复审 N-8 点过的空真）。
    """
    matched = []
    for line in out.splitlines():
        for status in (jh.CHECK_PASS, jh.CHECK_FAIL, jh.CHECK_BLOCKED):
            if line.startswith(status):
                rest = line[len(status):].lstrip()
                if rest == name or rest.startswith(name + " "):
                    matched.append(line)
    assert len(matched) == 1, f"台账里 {name} 应当正好一行，实得 {matched}"
    return matched[0]


def test_main_breadth_below_the_floor_is_a_fail_row(monkeypatch, tmp_path, capsys,
                                                    synthetic_dev_db) -> None:
    """R-H18.2 的**判别式**：用表小到过不了地板时 `breadth_summary` 必须 FAIL，判词带上两个实测数。

    与"理想服务端 main() 全绿"那两条是**两件事**，不许合并（R-H19 说同一句话）：
    那两条证明"合法地过了地板才绿"，这一条证明"过不了地板必红"。只留任一条，地板都是装饰：
    只留前者，把 42 改成 1 没人拦；只留后者，`main()` 传 `routes_count=None` 绕过地板也没人拦
    （那条改法会把这一条也变绿 —— 所以这一条用的是**真走 main() 的 routes_count**：
    小表读回 2 条路由，`build_breadth_plan` 如实报 2，地板如实判 FAIL）。

    这张表**故意**只有 2 行路由 → 派生 3 行 < 地板 42。
    """
    tiny = (("GET", "/api/v1/tinyonly/"), ("POST", "/api/v1/tinyonly/"))
    client = _RecordingClient(openapi_routes=tiny)
    client.install(monkeypatch, tmp_path)
    code = jh.main([])
    out = capsys.readouterr().out

    planned = jh.breadth_plan(list(tiny), ui_routes=_breadth_ui_routes_for(tiny))
    assert len(planned) < jh.BREADTH_MIN_PLAN_ROWS, planned
    assert code == jh.EXIT_FAIL, out
    summary = _row_line(out, jh.BREADTH_SUMMARY)
    assert summary.startswith(jh.CHECK_FAIL), summary
    assert f"读回来 {len(tiny)} 条路由" in summary, summary
    assert f"派生 {len(planned)} 行" in summary, summary
    assert f"地板值是 {jh.BREADTH_MIN_PLAN_ROWS} 行" in summary, summary
    # 地板压不住事实：那三行各自仍然按真响应判（这一域确实读得成人话），台账也确实完整
    read_row = _row_line(out, jh._breadth_name("/api/v1/tinyonly", jh.BREADTH_SUFFIX_READ))
    assert read_row.startswith(jh.CHECK_PASS), read_row
    assert "check_ledger_complete" in out and "没跑到" not in out and "未登记" not in out, out


def test_main_an_empty_openapi_table_is_a_floor_fail_and_still_prints_a_summary_row(
    monkeypatch, tmp_path, capsys, synthetic_dev_db
) -> None:
    """R-H18.2 的第二种说谎形状：**openapi 端出来了，但一条路由都没有**（不是 404，没有异常）。

    这时 plan 是空的、期望集里只剩 `breadth_summary` 一行 —— 台账"期望 1 项 / 实发 1 项"看着像完整。
    所以这一行必须**产出**且是 **FAIL**，判词带上"读回来 0 条路由"。
    它同时钉住 `_run_breadth_phase` 的闸门只看 `skip`/有没有可连的服务：
    闸门里若再写一条"plan 为空就不跑了"，这一行会以"没跑到"出现（BLOCKED），
    于是"执行器什么都没量"被读成"这一轮没有巡检" —— 与回填一个方向，只是把谎挪到了小计行上。
    """
    client = _RecordingClient(openapi_routes=())
    client.install(monkeypatch, tmp_path)
    code = jh.main([])
    out = capsys.readouterr().out

    assert code == jh.EXIT_FAIL, out
    assert client.server is not None and client.server.openapi_requests >= 1, "根本没去端 openapi"
    summary = _row_line(out, jh.BREADTH_SUMMARY)
    assert summary.startswith(jh.CHECK_FAIL), summary
    assert "读回来 0 条路由" in summary and "派生 0 行" in summary, summary
    assert "没跑到" not in out, f"小计行没产出，被台账补了一行合成 BLOCKED：{out}"


def test_main_a_frontend_table_refusal_still_runs_every_breadth_row(
    monkeypatch, tmp_path, capsys, synthetic_dev_db
) -> None:
    """`frontend_api_routes()` 读不到（判词非空）**不是**『巡检没有用表』。

    那一半已经由 `breadth_plan` 逐域折成 BLOCKED 的 `:ui_source` 行（R-H15），巡检照旧逐行点。
    把这句判词当 openapi 的 refusal 传下去会一次犯两个错：一个域都不点（并把成因说成
    『openapi 拿不到』，而 openapi 明明拿到了），并把 plan 里那几十行以『没跑到』点名
    （把事实说错）。`build_breadth_plan` 的第 3 位因此**只装 openapi 的拒绝**。
    """
    client = _RecordingClient()
    client.install(monkeypatch, tmp_path)
    refusal = "前端源码目录读不到：/nowhere —— 第三查没有用表（这是没得查，不是查过且通过）"
    monkeypatch.setattr(jh, "frontend_api_routes", lambda *a, **kw: ((), refusal))
    code = jh.main([])
    out = capsys.readouterr().out

    assert client.server is not None and client.server.openapi_requests >= 1, \
        "前端表读不到时连 openapi 都没去端（那是 refusal 被当成了『没有用表』的形状）"
    summary = _row_line(out, jh.BREADTH_SUMMARY)
    # 小计行不是那句"用表没读回来"的判词（那一支会把整段巡检折成一行 BLOCKED），
    # 也不是地板 FAIL：openapi 真读回了 34 条路由、plan 真派生了 51 行。
    assert "前端源码目录读不到" not in summary, summary
    assert "openapi 拿不到" not in summary and "地板判定" not in summary, summary
    assert summary.startswith(jh.CHECK_PASS), summary
    derived = jh.breadth_plan(list(client.server.openapi_routes), ui_routes=(), ui_refusal=refusal)
    ui_suffix = jh.BREADTH_SEP + jh.BREADTH_SUFFIX_UI
    read_suffix = jh.BREADTH_SEP + jh.BREADTH_SUFFIX_READ
    write_suffix = jh.BREADTH_SEP + jh.BREADTH_SUFFIX_UNAUTH_WRITE
    ui_rows = [name for name, _ in derived if name.endswith(ui_suffix)]
    assert ui_rows, derived
    for name in ui_rows:
        line = _row_line(out, name)
        assert line.startswith(jh.CHECK_BLOCKED) and "前端调用清单派生失败" in line, line
    # 前两查照旧逐行点成 PASS（读与无鉴权写用的是 openapi 那张表，与前端表无关）
    for name, _items in derived:
        if name.endswith(read_suffix) or name.endswith(write_suffix):
            assert _row_line(out, name).startswith(jh.CHECK_PASS), name
    # 台账仍然完整：期望集里有这几十行、实发也产了这几十行，退出码因此是 BLOCKED 而不是 FAIL
    assert "没跑到" not in out and "未登记" not in out, out
    assert code == jh.EXIT_BLOCKED, out


# ─────────── 第三条说谎防护（Task 4 Step 1）："篡改必红"这一条自己也得会红 ───────────


def _blob_of(check) -> str:
    """一行结论的全部对外文本（detail + command + hints），断言"点没点名成因"要看整体。"""
    return " | ".join([check.detail, check.command, *check.hints])


def test_tampered_chain_makes_the_selftest_red() -> None:
    """j8b 的价值在于"它真的会红"：给一个假 client，让 verify 第一次说 ok、篡改后说 not ok。

    存在理由（spec §5 的 J8 右半句 / 计划 Task 4 Step 1）：整链校验如果只在"链是好的"时候跑一次，
    它永远绿，而"永远绿的门禁"等于没有门禁 —— 与本轮前面两条说谎防护（期望集不许回填、少产出一行必红）
    同族，所以计划把它算作第三条。这里喂的是**只实现了 chain_verify 的假 client**：
    第一次 ok=True、第二次 ok=False，`chain_selftest` 必须
      * j8 记 PASS（第一次确实连续）、
      * j8b 记 PASS（篡改后**不等价**，也就是防篡改不是装饰品）、
      * 真的调用两次 verify（`calls == 2`；只调一次就等于没验）。
    改坏形状自证（本轮变异，见报告）：把 `if second.get("ok")` 的反面写错、或把第二次 verify
    省掉，本用例立刻红。
    """

    class FakeClient:
        base_url = "http://fake"
        calls = 0

        def chain_verify(self, token):
            FakeClient.calls += 1
            return {"ok": True if FakeClient.calls == 1 else False,
                    "broken_at": None if FakeClient.calls == 1 else 3,
                    "total": 4, "empty": False,
                    "reason": None if FakeClient.calls == 1 else "hash_mismatch"}

    jh._RUNTIME["admin_token"] = "tok-admin"
    checks = jh.chain_selftest(FakeClient(), tamper_hook=lambda: None)
    names = {c.name: c.status for c in checks}
    assert names["j8_chain_continuous"] == "PASS"
    assert names["j8b_chain_tamper_is_detected"] == "PASS", names   # 篡改后必须**不等价**才算这条判据在工作
    assert FakeClient.calls == 2, "只跑了一次就等于没验"


def test_the_tamper_hook_itself_failing_is_named_not_swallowed() -> None:
    """篡改动作自己炸了 → j8b 记 FAIL 并点名成因，不许冒出去把整本台账带走（R-H5 同族）。"""

    class FakeClient:
        base_url = "http://fake"

        def chain_verify(self, token):
            return {"ok": True, "broken_at": None, "total": 4, "empty": False, "reason": None}

    def boom() -> None:
        raise OSError("副本库被别的会话占着")

    jh._RUNTIME["admin_token"] = "tok-admin"
    names = {c.name: c.status for c in jh.chain_selftest(FakeClient(), tamper_hook=boom)}
    assert names["j8_chain_continuous"] == "PASS"
    assert names["j8b_chain_tamper_is_detected"] == "FAIL", names


def test_a_chain_that_still_verifies_ok_after_tampering_is_a_hard_fail() -> None:
    """改完库、重算还说 ok = 防篡改是装饰品 —— 这一行必须 FAIL，而不是"看起来没事"。"""

    class FakeClient:
        base_url = "http://fake"

        def chain_verify(self, token):
            return {"ok": True, "broken_at": None, "total": 4, "empty": False, "reason": None}

    jh._RUNTIME["admin_token"] = "tok-admin"
    rows = jh.chain_selftest(FakeClient(), tamper_hook=lambda: None)
    bad = next(c for c in rows if c.name == "j8b_chain_tamper_is_detected")
    assert bad.status == "FAIL", _blob_of(bad)
    assert "装饰品" in bad.detail, bad.detail


def test_an_empty_or_broken_chain_is_fail_and_no_tamper_row_is_invented() -> None:
    """空表 / 第一次就不 ok 都是 FAIL（"没留痕"不等于合规）；tamper_hook=None 时**不产** j8b 行。"""

    class FakeClient:
        def chain_verify(self, token):
            return {"ok": True, "broken_at": None, "total": 0, "empty": True, "reason": None}

    jh._RUNTIME["admin_token"] = "tok-admin"
    rows = jh.chain_selftest(FakeClient(), tamper_hook=None)
    assert [c.name for c in rows] == ["j8_chain_continuous"], [c.name for c in rows]
    assert rows[0].status == "FAIL" and "空" in _blob_of(rows[0]), _blob_of(rows[0])


def test_a_chain_that_is_not_empty_but_broken_on_the_first_read_is_fail() -> None:
    """独立评审 I-D：上一条只喂 `empty=True`，于是 `not ok` 那一半**从没被供给过**
    （把那一支删掉，34 条用例全绿）。名字里写着 "empty or broken"，判据却只测了一半 ——
    这就是本项目一直抓的"判据的名字比它的工作范围大"。
    """

    class FakeClient:
        def chain_verify(self, token):
            return {"ok": False, "broken_at": 3, "total": 4, "empty": False, "reason": "hash_mismatch"}

    jh._RUNTIME["admin_token"] = "tok-admin"
    rows = jh.chain_selftest(FakeClient(), tamper_hook=None)
    blob = _blob_of(rows[0])
    assert rows[0].status == "FAIL", blob
    assert "第一次就不 ok" in blob, blob
    assert "broken_at=3" in blob and "hash_mismatch" in blob, blob   # 要点名到能开单的那两个字段
    assert [c.name for c in rows] == ["j8_chain_continuous"], [c.name for c in rows]


def test_chain_selftest_without_a_token_is_blocked_and_still_emits_both_rows() -> None:
    """没 token 时两行都要产出（BLOCKED），否则台账会以"没跑到"再红一次、成因就混了。"""

    class NeverClient:  # 一条请求都不该发出去
        def __getattr__(self, item):  # pragma: no cover - 被调用即测试失败
            raise AssertionError(f"没 token 却去调 {item}")

    rows = jh.chain_selftest(NeverClient(), tamper_hook=lambda: None)
    assert [c.name for c in rows] == ["j8_chain_continuous", "j8b_chain_tamper_is_detected"]
    assert all(c.status == "BLOCKED" for c in rows), rows


# ── 本轮修复 F3 / R-H37：`--json` 的对外形状必须与 stdout 一样诚实 ──


def test_main_json_rows_carry_command_and_hints_not_only_the_verdict(
    monkeypatch, tmp_path, capsys, synthetic_dev_db
) -> None:
    """R-H37（复审 Important 3 的机读那一半）：每行从 {name,status,detail} 扩成
    {name,status,detail,command,hints}。

    存在理由不是"多给两个字段好看"：本轮为诚实新加的两条归因（429 那一族的成因、
    第三查没看到真实数据）走的是 `hints`，而 `_emit` 的 JSON 分支过去只出三个键 ——
    于是**机器可读的那本台账成了更不诚实的那本**，而这一轮所有证据命令（包括报告 F-28 自己那条
    复现命令）都以这份 JSON 为靶。趁 Task 7 的 Playwright globalSetup 读的是端口文件、
    不读这份 JSON，现在改形状是成本最低的时刻（R-H37 的理由）。
    三面都有牙：键集合**恰好**这五个（少一个是本轮要修的病，多一个是没申报的对外形状）；
    每一条巡检行都带非空 `command`（spec §8 第一段，过去 84 行一行都没有）；
    输出是**多行** JSON —— 单行 JSON 让按行的 `grep -c` 只会数出 1，而本轮要的正是可 grep 的账。
    口令红线仍由 `test_main_json_output_is_machine_readable_and_secret_free` 扫整份原文来核。
    """
    client = _RecordingClient()
    client.install(monkeypatch, tmp_path)
    code = jh.main(["--json"])
    raw = capsys.readouterr().out
    assert client.server is not None and client.server.openapi_requests >= 1
    payload = json.loads(raw)
    keys = {tuple(sorted(item)) for item in payload["checks"]}
    assert keys == {("command", "detail", "hints", "name", "status")}, keys
    breadth = [item for item in payload["checks"] if item["name"].startswith("breadth")]
    assert len(breadth) >= jh.BREADTH_MIN_PLAN_ROWS, len(breadth)
    assert all(item["command"] for item in breadth), [i["name"] for i in breadth if not i["command"]]
    assert all(isinstance(item["hints"], list) for item in payload["checks"])
    assert raw.count("\n") > len(payload["checks"]), "JSON 必须多行，否则按行的 grep 数不出账"
    assert code == jh.EXIT_ALL_PASS, code


# ── 本轮修复 F5：Minor 14（派生用表时炸了不许吞掉整本台账）与 Minor 13（台账顺序 == 点击顺序）──


def test_main_survives_a_crash_while_deriving_the_breadth_plan(monkeypatch, tmp_path, capsys,
                                                              synthetic_dev_db) -> None:
    """Minor 14：`build_breadth_plan(plan_client)` 在 `main()` 里过去**没有被包** ——
    外层只有 `try/finally: plan_client.close()`，而 `main` 的那个 `try` 没有 `except`。
    于是"派生"这一步自己炸了（畸形 openapi 让 `breadth_plan` 抛）会直接冲出 `main()`，
    **台账一行都不打** —— 与 R-H31 给 `openapi_paths()` 写的那条"炸台账"同形，只是搬到了调用侧。
    修法和 `_run_breadth_phase` 的 `breadth_crashed` 一模一样：产一行**故意不在声明面里**的响亮行，
    让台账红两次（未登记 + 少产出），而不是把那几十行静默吞掉、也不是让调用方吃到裸异常。

    红在改前：这一条在改前是 `ValueError: 畸形 openapi：paths 是 null` 直接冒出 `main([])`
    （收集阶段就 error，台账一行都没有 —— 正是这条判据要的形状）。
    """
    client = _RecordingClient()
    client.install(monkeypatch, tmp_path)

    def boom(_client: object):
        raise ValueError("畸形 openapi：paths 是 null")

    monkeypatch.setattr(jh, "build_breadth_plan", boom)
    code = jh.main([])
    out = capsys.readouterr().out

    # 前置自证：这一轮真的走到了 `main()` 的服务路径（boot 成功、旅程那一段真跑过），
    # 只是**派生用表**这一步炸了 —— 不是"服务都没起来所以什么都没跑"。
    assert client.server is not None and client.server.logins, client.server
    assert code == jh.EXIT_FAIL, out
    assert "breadth_plan_crashed" in out and "畸形 openapi" in out, out
    assert "小计" in out, f"派生炸了却没打出台账：{out[:400]}"
    ledger_line = next((ln for ln in out.splitlines() if "check_ledger_complete" in ln), out)
    assert "未登记" in ledger_line and "breadth_plan_crashed" in ledger_line, ledger_line
    # 这一支让台账红**一次**（未登记），不是旧版 hint 说的"两次（未登记 + 少产出）"：
    # 用表在这里被清空成 ()，期望集因此不含任何巡检行 ⇒ `missing` 恒为空（独立复审 R3 I-4）。
    # 钉这个区别，是因为"红两次"听着像更严格，没有人会去数它到底红了几次。
    assert "少产出" not in ledger_line and "没跑到" not in ledger_line, ledger_line
    assert "红一次" in out, [ln for ln in out.splitlines() if "↳" in ln][:4]
    assert "红两次" not in out, out[:600]
    # 没有用表就**一个巡检请求都不发**（与 refusal 那一支同一口径），也不凭空产出巡检行
    assert "breadth:" not in out, [ln for ln in out.splitlines() if "breadth:" in ln][:3]
    assert jh.BREADTH_SUMMARY not in ledger_line, ledger_line


def test_breadth_rows_are_printed_in_the_order_they_were_clicked(
    monkeypatch, tmp_path, capsys, synthetic_dev_db
) -> None:
    """Minor 13：`expected_names` 过去对巡检行做 `sorted()`，台账里同一个域就排成
    `read → ui_source → unauth_write`，而 `run_breadth` 的**真点击顺序**是
    `read → unauth_write → ui_source`（`breadth_plan` 就是这个产出顺序）。
    读台账的人把顺序当点击顺序读就会读错，而 spec §8 第一段说的正是"那一次点击"。
    两面钉：
      * 接线面：main() 打出来的巡检行序列 == 用例自己按 `breadth_plan()` 重算的序列（含小计行）；
      * 纯函数面：`planned_names` 对**带顺序**的输入不许重排；给 set 时才退回字典序
        （set 本身没有顺序，稳定性比"猜一个顺序"诚实）。
    """
    derived = None
    client = _RecordingClient()
    client.install(monkeypatch, tmp_path)
    derived = jh.breadth_plan(list(client.server.openapi_routes),
                              ui_routes=_breadth_ui_routes_for(client.server.openapi_routes))
    code = jh.main(["--json"])
    raw = capsys.readouterr().out
    names = [item["name"] for item in json.loads(raw)["checks"]]
    printed = [n for n in names if n.startswith("breadth")]
    assert printed == [n for n, _items in derived] + [jh.BREADTH_SUMMARY], (
        printed[:9], [n for n, _items in derived][:9])
    assert code == jh.EXIT_ALL_PASS, raw[:300]

    ordered = ("breadth:/api/v1/zeta:read", "breadth:/api/v1/zeta:unauth_write",
               "breadth:/api/v1/zeta:ui_source")
    got = jh.planned_names(own_service=False, only="", breadth_ran=ordered)
    assert [n for n in got if n.startswith("breadth")] == list(ordered), got


# ─────────── Task 7 WI-1（R-H25）：--port 钉靶，被占就响亮失败、绝不顺延 ───────────


def test_port_flag_is_not_swallowed_by_argparse_abbreviation() -> None:
    """red-before 实测（2026-10-23，.superpowers/evidence/t7_red_before_port.txt）：

    没有 `--port` 的当天，`--serve-only --port 8123 --port-file X` 会被 argparse 的**前缀匹配**
    静默当成 `--port-file 8123`，于是服务照起、起在随机空闲端口 6713、port-file 写了、退出码 0。
    那就是 R-H25 说的假门禁形状（浏览器按钉死的 :8000 走，连的却是别的靶）。
    这一条只断"现在 `--port` 是一个真参数，并且与 `--port-file` 各归各"。
    """
    args = jh._build_parser().parse_args(["--serve-only", "--port", "8123", "--port-file", "sub/port"])
    assert args.port == 8123, args
    assert args.port_file.as_posix() == "sub/port", args
    assert jh._build_parser().parse_args(["--serve-only"]).port is None, "默认值不再是 None = 现有行为被动过"


def test_serve_only_refuses_an_occupied_port_without_writing_the_port_file(
    monkeypatch, tmp_path, capsys, synthetic_dev_db
) -> None:
    """R-H25 的负例：**被占就非零退出，且不写 port-file**（Playwright 侧靠这一句不静默）。

    占用者是用例自己起的真监听套接字（不是桩），所以"端口被占"这句话是现场量出来的。
    三个面一起断才抓得住偷懒实现：退出码非 0 / port-file 不存在 / `spawn_server` 一次都没被调
    （"照样起在别的端口、只是把红写在台账里"那种顺延实现会在这里红）。
    """
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    occupied = listener.getsockname()[1]
    try:
        client = _RecordingClient()
        client.install(monkeypatch, tmp_path)
        port_file = tmp_path / "port"
        code = jh.main(["--serve-only", "--port-file", str(port_file), "--port", str(occupied)])
        out = capsys.readouterr().out
    finally:
        listener.close()

    assert code == jh.EXIT_BLOCKED, f"被占的靶必须是结论态非 0，实得 rc={code}：{out}"
    assert not port_file.exists(), f"端口被占却写了 port-file（使用者会连上一个不是我们起的靶）：{out}"
    assert client.spawn_calls == [], "被占还去 spawn = 顺延，R-H25 明令禁止的形状"
    assert client.stdin_waits == 0, "没起成服务却去等 stdin（Playwright 会永远挂着）"
    assert "监听" in out and str(occupied) in out, out
    assert "**不**顺延" in out, f"结论必须把「绝不顺延」这句话本身念出来，否则读者会以为换个端口就行：{out}"


def test_explicit_port_is_the_one_bound_and_the_one_written(
    monkeypatch, tmp_path, capsys, synthetic_dev_db
) -> None:
    """R-H25 的正例（"使用指定端口"不许是装饰）：**两侧**一起断。

    只断 port-file 里那个数，抓不住"挑了个空闲端口却把 P 打印出去"的实现；
    只断 spawn 收到的 port，抓不住"spawn 用 P、写文件时却写 handle 之外的值"的实现。
    所以这里让假 spawn **按它收到的 port** 造 base_url（诚实的桩），再断：
      * spawn 收到的 port == P；
      * port-file 内容 == 那个真被 spawn 的端口推出来的 base_url；
      * `pick_free_port()` 一次都没被调用（调了就是顺延）。
    """
    client = _RecordingClient()
    client.install(monkeypatch, tmp_path)
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    wanted = probe.getsockname()[1]
    probe.close()

    bound: list[int] = []

    def fake_spawn(*, db_path, port, log_path, admin_password, **kw):
        bound.append(port)
        return hs.ServerHandle(
            base_url=f"http://127.0.0.1:{port}", port=port,
            db_path=Path(db_path), log_path=Path(log_path),
            proc=_FakeProc(alive=False),  # type: ignore[arg-type]
        )

    monkeypatch.setattr(jh.hush_server, "spawn_server", fake_spawn)
    picked: list[int] = []
    monkeypatch.setattr(jh.hush_server, "pick_free_port",
                        lambda: (picked.append(1), 59998)[1])

    port_file = tmp_path / "port"
    code = jh.main(["--serve-only", "--port-file", str(port_file), "--port", str(wanted)])
    out = capsys.readouterr().out

    assert code == jh.EXIT_ALL_PASS, out
    assert bound == [wanted], f"spawn 收到的端口不是 --port 给的那个：bound={bound}, wanted={wanted}"
    assert picked == [], f"给了 --port 却还去挑空闲端口（顺延）：pick_free_port 被调 {len(picked)} 次"
    written = port_file.read_text(encoding="utf-8")
    assert written == f"http://127.0.0.1:{wanted}", written
    assert written == f"http://127.0.0.1:{bound[0]}", "port-file 与真绑上去的端口不是同一个数 = 换靶"


@pytest.mark.parametrize("argv", (["--port", "0"], ["--port", "65536"], ["--port", "-1"],
                                 ["--port", "8000", "--base-url", "http://127.0.0.1:8000"]))
def test_bad_port_usage_exits_with_argcodes_two_before_any_side_effect(
    argv: list[str], tmp_path, capsys, monkeypatch
) -> None:
    """用法错走 argparse 的 2（全族一致），而且必须在**建 scratch 目录之前**就停下。"""
    made: list[str] = []
    monkeypatch.setattr(jh.hush_server, "make_scratch_dir",
                        lambda run_id: (made.append(run_id), tmp_path)[1])
    with pytest.raises(SystemExit) as excinfo:
        jh.main(argv)
    assert excinfo.value.code == 2, excinfo.value.code
    assert made == [], f"用法错却走到了建 scratch 目录（= 已经在动仓库/进程）：{made}"
    assert "boot_server" not in capsys.readouterr().out
