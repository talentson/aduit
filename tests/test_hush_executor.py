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
（tests/test_hush_server.py，27 条）。测的是"执行器会不会说谎"。
"""

from __future__ import annotations

import importlib.util
import json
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
# tests/test_scripts_importable.py:86 的 `sys.modules.pop(module_name, None)`；
# 实测判据见 .superpowers/tmp/ 里的探针跑法（修复轮 1 报告"小账 3"）。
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
    """

    PROJECT_ID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    DOC_ID = "11111111-2222-3333-4444-555555555555"
    FID = "ffffffff-0000-1111-2222-333333333333"
    RID = "99999999-8765-4321-fedc-baaaaaaaaaaa"
    #: j7 拿去文书正文里找的那条结论的标题（与 `_materialize_journey_tables` 种进行同一个串）
    FINDING_TITLE = "连号发票疑似重复报销"

    def __init__(self) -> None:
        self.logins: list[tuple[str, str]] = []
        self.project_name: str | None = None
        self.registrations: list[dict] = []
        self.report_requests: list[str] = []
        self.verify_calls = 0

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
        return httpx.Response(404, json={"code": 404, "message": f"虚拟服务不认识 {path}", "data": None})


class _RecordingClient:
    """替 main() 把"起服务/等就绪/拆场"这几件事换成假动作，好让整条最小闭环
    在没有真子进程的情况下被跑一遍（真跑另见报告的 Step 4 原样输出）。

    `make_scratch_db` 不在这里换 —— 由 `synthetic_dev_db` 换成"从合成靶复制一份"（I-3），
    所以用这个类的用例**必须**带上那个 fixture，否则副本会去读真 `data/audit.db`。

    Task 3 起还多一件事：`_client_for` 换成"虚拟套接字的真 JourneyClient"（`_JourneyFakeServer`），
    否则 j1 会对假句柄那个不存在的端口发真连接、整本台账永远 BLOCKED。
    `journey=False` 时**不**换 —— 用于"服务在跑但没人答话"这一类形状。
    """

    def __init__(self, *, journey: bool = True) -> None:
        self.spawned_password: str | None = None
        self.spawn_calls: list[Path] = []
        self.shutdowns = 0
        self.removes = 0
        self.stdin_waits = 0
        self.server = _JourneyFakeServer() if journey else None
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
    assert payload["counts"][jh.CHECK_PASS] == len(payload["checks"])
    assert sentinel not in raw and "SENTINEL" not in raw, raw
    assert jh.AUDITOR_DEMO_PASSWORD not in raw, raw
    if client.server.registrations:
        assert str(client.server.registrations[-1]["password"]) not in raw, "本轮生成的口令漏进 JSON 报告"
    # detail 也只准有语义，不准有 token（access_token 是凭据，跟口令同一条红线）
    assert "tok-admin" not in raw and "access_token" not in raw, raw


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

    形状是 brief 给的 (a)+(c)：计划里点名 `j4_mock_provenance_honest`（Task 4 的步骤，声明过但
    本轮**还没接线**，所以永远不会被产出）、实发里没有它 → 台账必须报 `没跑到 [...]` 且退出码 1，
    而"期望 N 项"这个数必须等于**计划**数（5）、不等于实发数（4）。回填的实现会算出
    "期望 4 项；实发 4 项"并把那一行凭空抹掉 —— 那正是评审测到的 `EXIT=1 → EXIT=0` 退化。

    （Task 3 偏离申报：原用例点的是 `j1_login_two_roles`，那是骨架时代"声明了但没人产出"的
    现成名字；J1 接线之后它会被真的跑出来，这个形状必须换成一个本轮确实没接线的名字才成立。
    名字换成 j4 不是放宽断言 —— 判据断的还是"计划过却没产出的那一项必须点名"。

    Task 4 把 j4/j5/j6/j6b 都接线了，同一个名字因此不再成立 → 换成 `j7_report_gate_two_states`
    （Task 5 才接线）。Task 5 把 J7–J9 接线之后那个名字又不再成立 → 换成 `breadth_summary`
    （声明面里有、Task 6 才接线）。**换名字不是放宽断言**：期望数 5、实发数 4、
    "没跑到 ['…']"、"期望 4 项不许出现"这四句一条都没动，判的还是同一件事。）
    """
    never_wired = "breadth_summary"
    planned = jh.planned_names(own_service=True, only=never_wired)
    assert len(planned) == 5, planned              # 声明面加项时这条要显式跟着改，不许静默
    assert never_wired in planned, planned

    client = _RecordingClient()
    client.install(monkeypatch, tmp_path)
    code = jh.main(["--only", never_wired])
    out = capsys.readouterr().out

    assert client.spawn_calls, "前置自证：这一轮真的走到了 spawn_server"
    assert client.server is not None and client.server.logins == [], \
        f"--only {never_wired} 却把已接线的 J1–J6b 也跑了：{client.server.logins}"
    assert code == jh.EXIT_FAIL, out
    assert f"没跑到 ['{never_wired}']" in out, out
    assert f"期望 {len(planned)} 项（从输入派生）" in out, out
    assert "实发 4 项" in out, out
    assert f"期望 {len(planned) - 1} 项" not in out, "回填算出来的那个期望数不许出现在台账里"


def test_main_asks_planned_names_for_the_expectation(monkeypatch, tmp_path, capsys, synthetic_dev_db) -> None:
    """C-1 的 (b) 面：直接断言 `main()` 用的期望集**就是 planned_names() 的返回值**。

    桩返回一个实发里永远不会出现的名字。实现改成从 checks 反推时这条桩不会被调用
    （`seen` 为空 → 第一条断言就炸）；即便被调用却又被实发行覆盖，那句"没跑到"也不会出现。
    """
    seen: list[tuple[bool, str]] = []
    plan = (
        "boot_server",
        "j9_plan_only_step_never_emitted",
        "teardown_clean",
        "teardown_scratch_removed",
        "teardown_no_repo_writes",
    )

    def fake_planned(*, own_service, only="", breadth_ran=None):
        seen.append((bool(own_service), str(only)))
        return plan

    monkeypatch.setattr(jh, "planned_names", fake_planned)
    client = _RecordingClient()
    client.install(monkeypatch, tmp_path)
    code = jh.main([])
    out = capsys.readouterr().out

    # Task 3：main() 喂给 planned_names 的不再是"原样 argv"，而是 `expectation_input()` 从输入
    # 算出的那份步骤名（`--only` 为空 = 全部已接线步骤）。这里**独立重算**一遍拼起来的字符串，
    # 不抄 `expectation_input` 本身 —— 抄了就等于用被测函数验被测函数。
    assert seen == [(True, ",".join(jh.planned_row_names("")))], \
        f"main() 没有用本轮输入去向 planned_names() 要期望集：{seen}"
    assert code == jh.EXIT_FAIL, out
    assert "没跑到 ['j9_plan_only_step_never_emitted']" in out, out
    emitted = 1 + len(jh.planned_row_names("")) + len(jh.TEARDOWN_CHECKS)  # boot + 全部行 + 拆场三判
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
    """
    client = _RecordingClient()
    client.install(monkeypatch, tmp_path)
    undeclared = "j9_row_nobody_declared"
    # "声明过、本轮没计划"这个名字要跟着接线进度走：Task 3/4/5 一路把 j1–j9 都产出了，
    # 现在只剩 `breadth_summary` 在声明面里而无人产出（Task 6 才接线）——
    # 它正是 `planned ∪ (emitted ∩ DECLARED)` 那种回填会吞掉的那一类。
    declared_not_planned = "breadth_summary"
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

    # 判据**自己重算一遍**"本轮输入 → 喂给 planned_names 的那份步骤名"（不抄 expectation_input，
    # 抄了就是用被测函数验被测函数）：已接线且被 --only 选中的 + argv 里写了的原始名字。
    only_input = _only_of(argv)
    fed_into_plan = ",".join(dict.fromkeys(
        jh.planned_row_names(only_input) + tuple(p.strip() for p in only_input.split(",") if p.strip())
    ))
    planned = jh.planned_names(own_service=own_service, only=fed_into_plan)
    code = jh.main(argv)
    out = capsys.readouterr().out
    assert client.stdin_waits == 0, "这条判据必须走普通路径（serve-only 的 stdout 是另一套契约）"
    assert code == jh.EXIT_FAIL, out
    # 断在**自检那一行**上，不是"整个 stdout 里找得到这个名字"：台账会把每一行自己的名字都印出来，
    # 被吸收掉的判据名照样在 stdout 里 —— 只在文案上找名字的那句断言是空的（复审 N-8 的点正在这里）。
    ledger_line = next((ln for ln in out.splitlines() if "check_ledger_complete" in ln), out)
    assert "未登记" in ledger_line, ledger_line
    assert undeclared in ledger_line, ledger_line
    if own_service:
        assert declared_not_planned in ledger_line, ledger_line
    assert f"期望 {len(planned)} 项" in ledger_line, ledger_line  # N-10：数从计划算出来，不硬编码
    assert f"期望 {len(planned) + 1} 项" not in ledger_line, "实发行的名字被并进期望集了"
    # Task 3 的另一面：**已接线又被计划**的步骤必须真被产出 —— 少产出一行时，吸收型实现
    # （`expected |= emitted`）会把那一行读成"完整"，台账自检于是自己给自己发合格证。
    missing_part = ledger_line.split("没跑到")[1].split("；")[0] if "没跑到" in ledger_line else ""
    for step in jh.planned_steps(only_input):
        assert step not in missing_part, f"{step} 计划过、也接了线，却被台账报成没跑到：{ledger_line}"


def _only_of(argv: list[str]) -> str:
    """把 argv 里的 `--only` 值取出来喂给 `planned_names`（判据的期望集必须与 main 同一口径来源）。"""
    return argv[argv.index("--only") + 1] if "--only" in argv else ""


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
