"""执行器自己的说谎防护（spec §9 完成定义第 5 条）。

执行器是"判据的判据"。它最容易犯的两种罪：把自己起不来算成产品的 FAIL、
以及少产出一行却因期望值回填而自报"台账完整"。前 3 条就是计划点名的那三条；
其余 7 条是评审轮 1 结转给 Task 2 的三条约束与两条输出面红线，它们同样必须"改坏会红"：

  * R-H6 `remove_scratch_dir` 不再幂等 —— 拆场只准调一次（见 `_scratch_called_once`）；
  * R-H7 `shutdown` 只收割它拿到的那个直接子进程 —— 拆场判据不许承诺"进程树"；
  * I-6 `worktree_snapshot` 看不见 gitignored 的写动作 —— "没把仓库弄脏"不能只有 git 一面证据；
  * 硬约束：口令/密钥只准待在进程环境里，绝不进 stdout/JSON/报告。

这里**不测** J1–J9 的旅程内容（Task 3–6），也不测 hush_server 自己的生命周期
（tests/test_hush_server.py，27 条）。测的是"执行器会不会说谎"。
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


# 加载顺序与本文件的原注释不一样，是**必要修正**（偏离申报 D-T1）：
# 计划原文把 hush_server.py 用别名 `hs_under_test` 加载，于是同一份文件在进程里有两份模块对象，
# `hs.ServerLifecycleError` 与 `jh.hush_server.ServerLifecycleError` 是两个不同的类 ——
# 执行器里任何 `except hush_server.ServerLifecycleError` 都接不住测试抛的那个异常，三条用例
# 会红在"异常类型不匹配"上而不是红在该测的行为上。这里先用**真名**登记 hush_server，
# 再加载 run_human_journey（它那句 `import hush_server` 拿到的就是同一份对象），
# 与生产姿势一致。三条计划点名的用例正文一字未改。
hs = _load("hush_server", "scripts/hush_server.py")
jh = _load("jh_under_test", "scripts/run_human_journey.py")

assert jh.hush_server is hs, "执行器与测试必须用同一份 hush_server 模块对象（见上面 D-T1）"


@pytest.fixture(autouse=True)
def _isolated_runtime():
    """执行器用模块级 `_RUNTIME` 传句柄与口令；用例之间必须清零，
    否则上一条用例留下的 handle 会让下一条的拆场断言测到别的东西。"""
    jh._RUNTIME.clear()
    yield
    jh._RUNTIME.clear()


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
    """
    assert len(jh.DECLARED_CHECKS) == 16, jh.DECLARED_CHECKS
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


class _RecordingClient:
    """替 main() 把"起服务/等就绪/拆场"这四件事换成假动作，好让整条最小闭环
    在没有真子进程的情况下被跑一遍（真跑另见报告的 Step 4 原样输出）。"""

    def __init__(self) -> None:
        self.spawned_password: str | None = None
        self.shutdowns = 0
        self.removes = 0

    def install(self, monkeypatch, tmp_path: Path) -> None:
        monkeypatch.setattr(jh.hush_server, "make_scratch_dir", lambda run_id: tmp_path)
        monkeypatch.setattr(jh.hush_server, "pick_free_port", lambda: 59998)
        monkeypatch.setattr(jh.hush_server, "make_scratch_db", lambda scratch, **kw: scratch / "hush-audit.db")

        def fake_spawn(*, db_path, port, log_path, admin_password, **kw):
            self.spawned_password = admin_password
            return _fake_handle(tmp_path, alive=False)

        monkeypatch.setattr(jh.hush_server, "spawn_server", fake_spawn)
        monkeypatch.setattr(jh.hush_server, "wait_ready", lambda handle, **kw: None)
        monkeypatch.setattr(jh.hush_server, "shutdown", lambda handle, **kw: setattr(self, "shutdowns", 1))

        def fake_remove(path, *a, **kw):
            self.removes += 1

        monkeypatch.setattr(jh.hush_server, "remove_scratch_dir", fake_remove)
        monkeypatch.setattr(jh.hush_server, "worktree_snapshot", lambda *a, **kw: [])
        monkeypatch.setattr(jh.hush_server, "db_family_fingerprint", lambda *a, **kw: ())


def test_main_run_carries_no_password_and_self_checks_its_ledger(monkeypatch, tmp_path, capsys) -> None:
    """硬约束"口令只准待在进程环境里" + "退出码与内容一致"（spec §9 第 1 条）：
    真跑一遍 main()，stdout/JSON 里都不许出现那串哨兵口令，台账自检行必须是 PASS 且 exit=0。"""
    sentinel = "SENTINEL-HUSH-PASSWD-not-real"
    client = _RecordingClient()
    client.install(monkeypatch, tmp_path)
    monkeypatch.setenv("HUSH_ADMIN_PASSWORD", sentinel)

    code = jh.main([])
    out = capsys.readouterr().out
    # 前置自证：哨兵口令确实走过这条路径（否则下面那句 not in 是空真）
    assert client.spawned_password == sentinel, client.spawned_password
    assert client.removes == 1, client.removes
    assert sentinel not in out, "口令漏进 stdout 了"
    assert "HUSH_ADMIN_PASSWORD" not in out and "SECRET_KEY" not in out, out
    assert "小计" in out and jh.LEDGER_CHECK_NAME in out, out
    assert code == jh.EXIT_ALL_PASS, out


def test_main_json_output_is_machine_readable_and_secret_free(monkeypatch, tmp_path, capsys) -> None:
    """`--json` 是别的工具要吃的：形状（checks/counts/exit_code）与"不含口令"同时成立。"""
    import json

    sentinel = "SENTINEL-HUSH-PASSWD-not-real"
    client = _RecordingClient()
    client.install(monkeypatch, tmp_path)
    monkeypatch.setenv("HUSH_ADMIN_PASSWORD", sentinel)

    code = jh.main(["--json"])
    raw = capsys.readouterr().out
    payload = json.loads(raw)
    assert client.spawned_password == sentinel  # 前置自证
    assert payload["exit_code"] == code == jh.EXIT_ALL_PASS
    names = [c["name"] for c in payload["checks"]]
    assert jh.LEDGER_CHECK_NAME in names and "boot_server" in names, names
    assert payload["counts"][jh.CHECK_PASS] == len(payload["checks"])
    assert sentinel not in raw and "SENTINEL" not in raw, raw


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


def test_main_blocks_and_still_prints_the_ledger_when_service_never_started(monkeypatch, tmp_path, capsys) -> None:
    """服务起不来时 `--serve-only` 不许阻塞等待、更不许只印一行就走：
    BLOCKED 的 boot_server 必须连同台账一起打印，退出码 3（spec §9 第 1 条：码与内容一致）。"""
    client = _RecordingClient()
    client.install(monkeypatch, tmp_path)

    def boom(**kwargs):
        raise hs.ServerLifecycleError("故意起不来：serve-only 路径")

    monkeypatch.setattr(jh.hush_server, "spawn_server", boom)
    code = jh.main(["--serve-only", "--port-file", str(tmp_path / "port")])
    out = capsys.readouterr().out
    assert code == jh.EXIT_BLOCKED, out
    assert "BLOCKED" in out and "boot_server" in out and "小计" in out, out
    assert not (tmp_path / "port").exists(), "服务没起来却写了 port 文件"
