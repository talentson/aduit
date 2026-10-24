"""备份必须是一把**一致快照**（D4 / 2026-10-25）。

守的性质：`data/audit.db` 跑在 WAL 模式下（`app/infrastructure/database.py:67`），
未回写的写在 `audit.db-wal` 里。R226 的 `scripts/backup_db.py` 原本只做
`shutil.copy2(src, dest)` —— 只拷主文件，于是**系统一边跑一边备份会静默少备数据**，
而它照样打印「✅ 备份完成」。D4 在副本库上实测（我独立重跑一遍）：

```
   经 WAL 连接读到的权威行数 = {"projects": 1, "evidences": 4, "audit_events": 1, ...}
   跑 scripts/backup_db.py：rc=0 ✅ 备份完成: ... (8000.0 KB)
   恢复件行数               = {"projects": 0, "evidences": 0, "audit_events": 0, ...}
   恢复件 quick_check = ['ok']        ← 备份件自己完全"健康"，它只是少了那些行
   [少备的恢复件 / 同密钥] ok=true, total=0, empty=true   ← 防篡改链也说"没问题"
```

这条用例不看实现细节，只看一件事：**从备份件里恢复出来的世界，必须等于备份那一刻
正在运行的世界**。用 sqlite3 直接造这个形状（一个开着 WAL、写了但没 checkpoint 的连接），
不起服务，免得把它变成一个 60 秒的集成用例。
"""
from __future__ import annotations

import importlib.util
import sqlite3
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parent.parent


def _load_backup_module():
    """按文件路径加载 `scripts/backup_db.py`（`scripts` 不是包，不能 import scripts.backup_db）。"""
    spec = importlib.util.spec_from_file_location("backup_db_under_test", _REPO / "scripts" / "backup_db.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _open_wal_source(path: Path, rows: int) -> sqlite3.Connection:
    """建一个 WAL 库、写 `rows` 行，并**保持连接开着、不做 checkpoint**。

    这就是运维每天备份时的真实形状：服务在跑，最新的那批页还在 `-wal` 里。
    """
    con = sqlite3.connect(str(path))
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA wal_autocheckpoint=1000000000")  # 别让 SQLite 替我把 WAL 回写掉
    con.execute("create table evidences (id integer primary key, payload text)")
    con.executemany("insert into evidences (payload) values (?)", [(f"row{i}",) for i in range(rows)])
    con.commit()
    return con


def _count(path: Path, *, strict: bool = True) -> int:
    """从**这个文件本身**读行数（旁路只读，不留侧车）。

    `strict=False` 时把 `no such table` 当成 -1：那正是"表还只在 WAL 里、主文件还没有"
    的形状，是这条用例要的前提，不是错误。
    """
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro&immutable=1", uri=True)
    try:
        return int(con.execute("select count(*) from evidences").fetchone()[0])
    except sqlite3.OperationalError:
        if not strict:
            return -1
        raise
    finally:
        con.close()


def test_backup_of_a_live_wal_database_is_a_complete_snapshot(tmp_path: Path) -> None:
    mod = _load_backup_module()
    src = tmp_path / "audit.db"
    rows = 40

    live = _open_wal_source(src, rows)
    try:
        assert live.execute("select count(*) from evidences").fetchone()[0] == rows
        # 前提必须成立：此刻主文件里确实还没有那些行，否则这条用例是自证空转
        assert _count(src, strict=False) < rows, (
            f"主文件里已经有 {_count(src, strict=False)} 行 —— WAL 已回写，这个形状没造出来，用例什么都没测到"
        )

        dest = mod.backup_database(src, tmp_path / "bk", compress=False, keep_days=7)

        restored = Path(dest)
        assert restored.exists(), f"备份没产出文件：{dest}"
        got = _count(restored, strict=False)
        assert got == rows, (
            f"备份件里只有 {got}/{rows} 行（-1 = 连表结构都不在备份件里）—— "
            "系统运行时备份会静默丢掉还在 WAL 里的写，而它照样打印「✅ 备份完成」"
        )
    finally:
        live.close()


def test_backup_reports_what_it_verified(tmp_path: Path, capsys) -> None:
    """备份必须**自证**它备全了：输出里要能看见源与备份件的行数对照。

    今天的事实是它只说「✅ 备份完成 (8000.0 KB)」—— 大小与完整性无关，
    一把少了 40 行的备份照样报成 8000.0 KB 的成功。运维照这句走，
    出了事才发现"我们有备份"和"备份里有东西"是两句话。
    """
    mod = _load_backup_module()
    src = tmp_path / "audit.db"
    live = _open_wal_source(src, 12)
    try:
        mod.backup_database(src, tmp_path / "bk", compress=False, keep_days=7)
    finally:
        live.close()
    out = capsys.readouterr().out
    assert "源" in out and "备份" in out and "行" in out, (
        f"备份的输出里没有行数对照，只有：{out!r}"
    )


def test_backup_refuses_a_source_that_does_not_exist(tmp_path: Path) -> None:
    """既有行为别退化：源库不存在必须抛，不能产出一个空文件当成功。"""
    mod = _load_backup_module()
    with pytest.raises(FileNotFoundError):
        mod.backup_database(tmp_path / "nope.db", tmp_path / "bk")
