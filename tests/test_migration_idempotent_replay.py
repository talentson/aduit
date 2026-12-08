"""存量库（被 create_all 塑形过）必须能补跑尾部迁移（KNOWN_GAPS N74 的常驻判据）。

形状说明：本用例**不碰 data/audit.db**，只把它当"真实形状的样本"复制一份 ——
判据要的是那个形状（库里已有 audit_findings/audit_events/bid_review_artifacts，
而 alembic_version 停在 2026_06_23_knowledge_title_idx），不是那份数据。
没有开发库的机器（例如 CI 的全新 checkout）上，前两条**不是通过而是跳过**，
并且跳过原因里写明"没验到 N74 的形状"——见 skip 文案；
`test_downgrade_guards_run_on_a_stamped_empty_db` 不需要开发库，任何机器都判。

四条判据各自钉什么（Phase 3 Task 1 修复轮 1，裁定 R8/R9/R11）：
  1. 副本能 `upgrade head`（rc 0）且 stamp 落在唯一 head —— N74 的第一半。
  2. **模型/修订声明的全列在重放之后都必须查得动** —— N74 的第二半（R8）。
     `data/audit.db` 的 `audit_findings` 只有 12 列，`2026_10_18_audit_trust_tables`
     的 create_table 声明 14 列（`reviewed_by`/`reviewed_at` 是就地改写 FIX-1 加的，
     `create_all` 先建的表不会被 ALTER）。"跳过建表"只让迁移能跑，代码在这个库上
     仍然 500，所以这一条必须红着把补齐逼出来，不能靠"少查几列"绕过去。
  3. `stamp --purge <尾部前一个修订>` 后再 `upgrade head`：**真有修订跑过**
     （stderr 的 Running upgrade 行数 > 0）且 rc 0（R9(i) + R11 的 seeded 判据）。
     这条同时杀掉两件事：守卫从没被走到（空过的判据），以及播种行级探测被删掉
     （`audit_seq_counter` 那一行此时已在库里，再裸 INSERT 一次必撞主键）。
     —— 原来的"第二次 upgrade head 也该是 0"是 alembic 短路（current==head 时
     一行修订都不跑，实测 Running 行数 0），永远红不了，已按 R9 删除。
  4. 空库 `stamp head` 后 `downgrade -4`：4 条降级修订**逐条跑过**且 rc 0（R9(ii)）。
     库里一张表都没有，降级守卫没写就等于 `DROP TABLE` 当场炸 —— 这是
     `downgrade()` 幂等性唯一走得到的判据（存量库里表都在，只走 has_table=True 分支）。

列清单的口径：**从修订文件自己读**（`sa.Column("名字"` 的声明），测试里不重抄一遍，
否则"清单等于 create_table 全部列"这条裁定会变成另一个会过期的常量。
"""
from __future__ import annotations

import os
import re
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
VERSIONS_DIR = REPO / "alembic" / "versions"
HEAD = "2026_12_04_workbench_binding"  # 当前唯一 head；新增工作台三表接在 N74 尾部之后
N74_HEAD = "2026_10_20_audit_seq_allocation"  # N74 尾部 4 条的终点，保持原判据口径
# 尾部 4 个修订（按链条顺序）与它们各自的表名；`PRE_TRAILING` 是第一个尾部修订的 down_revision。
PRE_TRAILING = "2026_07_26_project_audit_type"
TRAILING: tuple[tuple[str, str], ...] = (
    ("2026_10_18_audit_trust_tables", "audit_findings"),
    ("2026_10_18_audit_events_chain", "audit_events"),
    ("2026_10_20_bid_review_artifacts", "bid_review_artifacts"),
    ("2026_10_20_audit_seq_allocation", "audit_seq_counter"),
)


def _python() -> str:
    """用跑 pytest 的这个解释器，别再指 `.venv/Scripts/python.exe`（换机/换 venv 名字就红）。"""
    override = os.environ.get("MIGRATION_REPLAY_PYTHON")
    return override if override else sys.executable


def _alembic(db: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["DATABASE_URL"] = f"sqlite+aiosqlite:///{db.as_posix()}"
    return subprocess.run(
        [_python(), "-X", "utf8", "-m", "alembic", *args],
        cwd=str(REPO),
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=600,
    )


@pytest.fixture
def shaped_copy(tmp_path: Path, alembic_shaped_db: Path) -> Path:
    """N74 本尊的形状：**表已在库里、但缺尾部修订要加的那两列、且版本号落在尾部之前**。

    为什么必须主动把副本降级（终审 C-1，Critical）：2026-10-21 的存量库真修（R21）让
    `data/audit.db` 已经是 14 列且 stamp 在 head，于是"拷一份再 `upgrade head`"变成**跑 0 条修订** ——
    评审实测把 `ensure_columns(...)` 整行删掉，本文件 6 条用例**一条都不红**。
    一条测不到的判据不是判据，它只是给坏库发的健康证明（R8 当初就是为了治这个）。

    形状来源在 2026-10-25 从"拷 `data/audit.db`"换成"alembic 从零造的那份"（任务 #29）：
    一条**要求可复现**的迁移判据，输入不该是一个不在版本控制里的文件 ——
    旧做法在干净检出/CI 上只能跳过（D6 判据把它数成 16 条里的 4 条），而且换台机器测的就不是同一份形状。
    降级这一步一个字没少：不主动降回 12 列，删掉补列代码照样不会红。
    """
    dest = tmp_path / "replay.db"
    shutil.copy2(alembic_shaped_db, dest)
    _descend_to_n74_shape(dest)
    return dest


# R8 的补列路要补的就是这两列（`2026_10_18_audit_trust_tables` 就地改写加的那两列，均 nullable、无索引）
N74_REPAIR_COLUMNS = ("reviewed_by", "reviewed_at")


def _table_columns(db: Path, table: str) -> set[str]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        return {r[1] for r in con.execute(f'PRAGMA table_info("{table}")')}
    finally:
        con.close()


def _descend_to_n74_shape(db: Path) -> None:
    """把副本降回真修**之前**的形状，并硬核对降成功 —— 降不动就当场红，不许悄悄退回"跑 0 条"。"""
    if "audit_findings" not in {
        r[0]
        for r in sqlite3.connect(f"file:{db}?mode=ro", uri=True).execute(
            "select name from sqlite_master where type='table'"
        )
    }:
        raise AssertionError(
            f"{db} 里没有 audit_findings：那不是 N74 说的'被 create_all 塑形过的存量库'，"
            "补列路无从被验。请确认 data/audit.db 的形状（本判据不许用 skip 兜底）。"
        )
    present = _table_columns(db, "audit_findings")
    for col in N74_REPAIR_COLUMNS:
        if col in present:
            con = sqlite3.connect(db)
            try:
                con.execute(f"ALTER TABLE audit_findings DROP COLUMN {col}")
                con.commit()
            finally:
                con.close()
    after = _table_columns(db, "audit_findings")
    still_there = [c for c in N74_REPAIR_COLUMNS if c in after]
    assert not still_there, f"降级失败：audit_findings 仍有 {still_there}，补列路不会被走到"
    stamp = _alembic(db, "stamp", "--purge", PRE_TRAILING)
    assert stamp.returncode == 0, (stamp.stdout + stamp.stderr)[-1500:]
    assert _versions(db) == [PRE_TRAILING], f"stamp 之后版本号不对：{_versions(db)}"


def _versions(db: Path) -> list[str]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        return sorted(r[0] for r in con.execute("select version_num from alembic_version"))
    finally:
        con.close()


def _revision_columns(revision: str) -> list[str]:
    """该修订自己声明的全部列（`sa.Column(<引号>名字<引号>` 逐字取自版本文件，与 create_table 同源）。

    引号两种都认（终审 M-3）：只认双引号时，将来有人写成 `sa.Column("id", ...)` 之外的单引号形式
    会让这份清单**静默变少**，判据跟着变松而不报 —— 脚本侧那份是从版本文件 import `_table_columns()`，
    两边口径必须一样硬。
    """
    src = (VERSIONS_DIR / f"{revision}.py").read_text(encoding="utf-8")
    names = re.findall(r"""sa\.Column\(\s*["']([A-Za-z_][A-Za-z0-9_]*)["']""", src)
    seen: list[str] = []
    for name in names:
        if name not in seen:
            seen.append(name)
    if len(seen) < 2:
        raise AssertionError(f"{revision}.py 里只读到 {seen}：列清单口径本身失效了，这条判据不能空过")
    return seen


def _running_lines(proc: subprocess.CompletedProcess[str], direction: str) -> int:
    """数 alembic 真正跑了几条修订。

    alembic 把 `INFO [alembic.runtime.migration] Running upgrade …` 写在 **stderr**
    （Phase 3 Task 1 复测教训：只数 stdout 会得到 0，判据于是自己空过），
    所以这里必须 stdout+stderr 合起来数。
    """
    text = (proc.stdout or "") + (proc.stderr or "")
    return len(re.findall(rf"Running {direction} ", text))


def test_existing_shaped_db_can_replay_trailing_migrations(shaped_copy: Path) -> None:
    up = _alembic(shaped_copy, "upgrade", N74_HEAD)
    assert up.returncode == 0, "存量库补跑尾部迁移失败（N74 回来了）。输出尾部：\n" + (up.stdout + up.stderr)[-1500:]
    assert _versions(shaped_copy) == [N74_HEAD]


def test_shaped_replay_leaves_every_column_the_revisions_declare(shaped_copy: Path) -> None:
    """R8：重放到 head 之后，用每个修订自己声明的**全列**去 SELECT 必须查得动。

    今天会红：`audit_findings` 缺 `reviewed_by`/`reviewed_at`，报
    `sqlite3.OperationalError: no such column: reviewed_by` —— 那正是"守卫让迁移能跑、
    代码却在这个库上 500"的形状（`app/api/findings.py:203` 与报告生成读路径都读这两列）。
    """
    up = _alembic(shaped_copy, "upgrade", N74_HEAD)
    assert up.returncode == 0, (up.stdout + up.stderr)[-1500:]
    ran = _running_lines(up, "upgrade")
    assert ran == len(TRAILING), (
        f"upgrade head 只跑了 {ran} 条修订，期望 {len(TRAILING)} 条 —— 副本不是 repair-pending 形状，"
        "这条判据会像终审 C-1 抓到的那样空过（删掉 ensure_columns 也测不出来）"
    )
    assert [c for c in N74_REPAIR_COLUMNS if c not in _table_columns(shaped_copy, "audit_findings")] == [], (
        "重放之后 audit_findings 仍缺 "
        f"{[c for c in N74_REPAIR_COLUMNS if c not in _table_columns(shaped_copy, 'audit_findings')]} —— "
        "守卫只跳过建表、没补列（R8 的病回来了）"
    )

    problems: list[str] = []
    con = sqlite3.connect(f"file:{shaped_copy}?mode=ro", uri=True)
    try:
        for revision, table in TRAILING:
            declared = _revision_columns(revision)
            # 列名**不加引号**：SQLite 会把库里不存在的 `"列名"` 当字符串字面量收下
            # （双引号 misfeature），于是 select 假成功、这条判据跟着空过；裸名才复现
            # 应用真实踩到的 `no such column`（口径与 `app/api/findings.py:203` 一致）。
            cols = ", ".join(declared)
            try:
                con.execute(f"select {cols} from {table}").fetchall()
            except sqlite3.OperationalError as exc:
                problems.append(f"{revision} → {table}：查 {declared} 失败：{type(exc).__name__}: {exc}")
                continue
            present = {r[1] for r in con.execute(f'PRAGMA table_info("{table}")')}
            absent = [c for c in declared if c not in present]
            if absent:
                problems.append(f"{revision} → {table}：PRAGMA 里没有 {absent}")
    finally:
        con.close()
    assert not problems, (
        "存量副本重放到 head 之后仍缺列 —— 守卫只跳过建表不补列，N74 就只是从启动失败换成运行时 500：\n"
        + "\n".join(problems)
    )


def test_forced_replay_after_head_actually_runs_revisions(shaped_copy: Path) -> None:
    """R9(i) + R11(seeded)：先升到 head，再 `stamp --purge <尾部前一个修订>` 强制重跑尾部 4 条。

    可红性有两处：
      * Running upgrade 行数必须是 4（不是 alembic 短路的 0）—— 守卫这条路真的被走到；
      * 此时 `audit_seq_counter` 里那一行已经播过种，若播种的行级探测被删，
        重跑直接 `UNIQUE constraint failed: audit_seq_counter.name` → rc 非 0。
    """
    first = _alembic(shaped_copy, "upgrade", N74_HEAD)
    assert first.returncode == 0, (first.stdout + first.stderr)[-1500:]

    stamp = _alembic(shaped_copy, "stamp", "--purge", PRE_TRAILING)
    assert stamp.returncode == 0, (stamp.stdout + stamp.stderr)[-1500:]
    assert _versions(shaped_copy) == [PRE_TRAILING]

    again = _alembic(shaped_copy, "upgrade", N74_HEAD)
    ran = _running_lines(again, "upgrade")
    assert again.returncode == 0, (again.stdout + again.stderr)[-1500:]
    assert ran == len(TRAILING), f"强制重放只跑了 {ran} 条修订，期望 {len(TRAILING)} 条（守卫没被走到 = 判据空过）"
    assert _versions(shaped_copy) == [N74_HEAD]

    con = sqlite3.connect(f"file:{shaped_copy}?mode=ro", uri=True)
    try:
        rows = con.execute("select name, value from audit_seq_counter").fetchall()
    finally:
        con.close()
    assert [r[0] for r in rows] == ["audit_events"], f"重放之后播种行不对：{rows}"


def test_replay_short_circuit_is_not_counted_as_coverage(shaped_copy: Path) -> None:
    """把 R9 的教训钉成一条判据：current == head 时 `upgrade head` 什么都不跑。

    这条不是"幂等性证明"（那是上一那条的事），而是**防止下一个人再写出
    "第二次 upgrade head 也是 0" 那种永远红不了的断言**：这里的期望值是 Running 行数
    **恰好为 0**，一旦 alembic 的行为变了、真的又跑了一遍，这条就红，逼着发现它。
    """
    first = _alembic(shaped_copy, "upgrade", N74_HEAD)
    assert first.returncode == 0, (first.stdout + first.stderr)[-1500:]
    second = _alembic(shaped_copy, "upgrade", N74_HEAD)
    assert second.returncode == 0, (second.stdout + second.stderr)[-1500:]
    assert _running_lines(second, "upgrade") == 0, (
        "已 stamp 在 N74_HEAD 的库上再次 upgrade 现在又跑了修订 —— 原先"
        '"第二次 upgrade 也该是 0" 之所以是空断言的口径变了，本文件所有"数 Running 行数"的判据要重新核'
    )
    assert _versions(shaped_copy) == [N74_HEAD]


def test_downgrade_guards_run_on_a_stamped_empty_db(tmp_path: Path) -> None:
    """R9(ii)：空库 `stamp head` 后 `downgrade -4`，4 条降级逐条跑过且 rc 0。

    这是 `downgrade()` 守卫唯一走得到的判据 —— 存量库里四张表都在，
    降级只会走 has_table=True 那一支，测不到"表不存在时不许炸在 DROP TABLE 上"。
    """
    db = tmp_path / "empty_stamped.db"
    assert not db.exists()
    stamp = _alembic(db, "stamp", N74_HEAD)
    assert stamp.returncode == 0, (stamp.stdout + stamp.stderr)[-1500:]
    assert _versions(db) == [N74_HEAD]

    down = _alembic(db, "downgrade", "-4")
    assert down.returncode == 0, (down.stdout + down.stderr)[-1500:]
    ran = _running_lines(down, "downgrade")
    assert ran == len(TRAILING), f"降级只跑了 {ran} 条修订，期望 {len(TRAILING)} 条（判据空过）"
    assert _versions(db) == [PRE_TRAILING]

    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        tables = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
    finally:
        con.close()
    leftover = [t for _rev, t in TRAILING if t in tables]
    assert not leftover, f"库里本来没有这些表，降级却报建过/留下：{leftover}"


def _load_prove_module():
    """按文件路径加载 `scripts/prove_migration_paths.py`（scripts/ 不是包）。

    和 `test_scripts_importable.py` 一个姿势：先把模块登记进 `sys.modules` 再 exec，
    否则 `@dataclass` 的字符串注解解析不开，抛的是与判据无关的 AttributeError。
    """
    import importlib.util

    path = REPO / "scripts" / "prove_migration_paths.py"
    spec = importlib.util.spec_from_file_location("_pmp_under_test", str(path))
    assert spec is not None and spec.loader is not None, f"加载不到 {path}"
    mod = importlib.util.module_from_spec(spec)
    sys.modules["_pmp_under_test"] = mod
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.modules.pop("_pmp_under_test", None)
    return mod


def test_x_group_descent_really_produces_a_repair_pending_db(tmp_path: Path) -> None:
    """X 组那份降级必须真造出"表在、缺两列、版本号落在尾部之前"的形状（终审 C-1 的脚本半）。

    整跑 X 组要起好几条 alembic 子进程，这里用一张最小库直接判 `_descend_to_n74_shape` 的两支：
    列在 → 掉光并 stamp 到 PRE_TRAILING；表根本不在（不是 N74 的形状）→ **报问题**而不是返回空列表，
    因为调用方是靠"问题列表为空"来决定要不要念绿的。
    """
    mod = _load_prove_module()
    db = tmp_path / "minimal.db"
    con = sqlite3.connect(db)
    con.execute(
        "create table audit_findings (id varchar(36) primary key, "
        "reviewed_by varchar(64), reviewed_at datetime)"
    )
    con.commit()
    con.close()

    problems, dropped = mod._descend_to_n74_shape(db, f"sqlite+aiosqlite:///{db.as_posix()}")
    assert problems == [], problems
    assert dropped == 2, f"应该掉两列，实报 {dropped}"
    cols = {r[1] for r in sqlite3.connect(db).execute('PRAGMA table_info("audit_findings")')}
    assert "reviewed_by" not in cols and "reviewed_at" not in cols, cols
    assert _versions(db) == [PRE_TRAILING], f"stamp 之后版本号不对：{_versions(db)}"

    other = tmp_path / "no_table.db"
    sqlite3.connect(other).close()
    problems2, dropped2 = mod._descend_to_n74_shape(other, f"sqlite+aiosqlite:///{other.as_posix()}")
    assert problems2 and "audit_findings" in problems2[0], problems2
    assert dropped2 == 0


def test_missing_psql_is_blocked_not_a_traceback(monkeypatch: pytest.MonkeyPatch) -> None:
    """R22 / N89：`psql` 不在 PATH 时必须是 EnvError（→BLOCKED），不是 FileNotFoundError（→崩溃）。

    上一版 `_run_psql` 写的是 `shutil.which("psql.exe") or shutil.which("psql") or "psql"` ——
    "找不到也照样调用"。于是 subprocess 抛 FileNotFoundError；它不是 EnvError，会一路穿出 P 组，
    在台账装配之前把进程打死：输出退化成 traceback + 退出码 1（= FAIL），
    而"声明过的判据必须逐条出现、跑不到要铺成 BLOCKED"那套保证被整个绕过。
    判据脚本不许用崩溃来表达"缺东西"。这条测试就是钉住这一句。
    """
    import importlib.util

    path = Path(__file__).resolve().parents[1] / "scripts" / "prove_migration_paths.py"
    spec = importlib.util.spec_from_file_location("_pmp_probe", str(path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["_pmp_probe"] = mod  # dataclass 的字符串注解要模块先进 sys.modules 才解析得开
    try:
        spec.loader.exec_module(mod)
        monkeypatch.setattr(mod.shutil, "which", lambda _name: None)
        try:
            mod._run_psql("postgresql+asyncpg://u:p@127.0.0.1:59999/postgres", "postgres", "SELECT 1;")
        except mod.EnvError as exc:
            assert "psql" in str(exc), f"报错没点名缺的是 psql：{exc}"
        else:
            pytest.fail("找不到 psql 却没有抛 EnvError —— 判据脚本又打算用崩溃表达缺东西")
    finally:
        sys.modules.pop("_pmp_probe", None)
