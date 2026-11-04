# -*- coding: utf-8 -*-
"""台账库（`<业务根>\\_系统\\台账.db`）的连接与小迁移器。

选型（用户 2026-11-04 改判，见 spec §5）：只用标准库 `sqlite3`，不引
SQLAlchemy/alembic。理由实测过：引擎包 19 个顶层 import 里第三方只有 3 个
（docx/openpyxl/yaml），纯 CLI 不该为"单文件、单写者、无 ORM"的库背上
autogenerate 那套机制。平台侧 `alembic/versions/` 那 8 条与这里的版本表
**互不相干**，两边不许互相引用。

三条不可让步的行为：
1. **每个迁移文件跑在一个事务里**，失败即整体回滚——半套 schema 比没有 schema 更坏：
   表存在但缺列时，读写它的代码会各自以自己的方式崩，而 `PRAGMA table_info`
   看起来"表都在"。
2. **编号必须连续唯一**：出现重号或断号一律拒绝，不"跳过继续"。迁移器静默跳过一个
   脚本，等价于那台"结构上必定为空于是永远 OK"的门禁。
3. 每个连接都开 `foreign_keys`（SQLite 默认关，这是下一个静默不检查外键的坑）、
   `WAL` 与 `busy_timeout`；单写者靠 `BEGIN IMMEDIATE` 串行化，不假装有跨进程锁。
"""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime, UTC
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
DB_NAME = "_系统/台账.db"
VERSION_TABLE = "schema_version"   # 迁移器自己的记账表，不由任何 .sql 建 —— schema 判据要认得它
_SCRIPT_RE = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")


class MigrationError(Exception):
    """迁移包本身不合法（重号、断号、缺文件、脚本执行失败）。"""


def db_path(root) -> Path:
    return Path(root) / DB_NAME


def connect(root) -> sqlite3.Connection:
    """打开台账库；文件所在目录不存在则建。

    `foreign_keys=ON` 每条连接都要设 —— SQLite 默认不开，连接级不继承，
    所以"建表时写了 REFERENCES"完全不等于"运行时真的检查外键"。
    """
    p = db_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p), timeout=5.0)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def read_scripts(migrations_dir: Path) -> list[tuple[int, Path]]:
    """校验并返回有序迁移脚本；名字不合规定的一律无视（不猜）。"""
    d = Path(migrations_dir)
    if not d.is_dir():
        raise MigrationError(f"迁移目录不存在：{d}")
    found: list[tuple[int, Path]] = []
    for p in sorted(d.glob("*.sql")):
        m = _SCRIPT_RE.match(p.name)
        if not m:
            raise MigrationError(
                f"迁移文件名不合规定 NNNN_名字.sql：{p.name}")
        found.append((int(m.group(1)), p))
    if not found:
        raise MigrationError(f"迁移目录里没有任何脚本：{d}")
    nums = [n for n, _ in found]
    dupes = sorted({n for n in nums if nums.count(n) > 1})
    if dupes:
        raise MigrationError(f"迁移编号重复：{dupes} —— 重复号会让其中一个静默不执行")
    gaps = [n for n in range(min(nums), max(nums) + 1) if n not in nums]
    if gaps:
        raise MigrationError(f"迁移编号断号：{gaps} —— 断号说明有脚本被删过，不许跳过")
    return found


def current_version(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (VERSION_TABLE,)).fetchone()
    if row is None:
        return 0
    r = conn.execute(f"SELECT MAX(version) FROM {VERSION_TABLE}").fetchone()
    return int(r[0]) if r and r[0] is not None else 0


def applied_versions(conn: sqlite3.Connection) -> list[int]:
    if current_version(conn) == 0 and not conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
            (VERSION_TABLE,)).fetchone():
        return []
    return [int(r[0]) for r in conn.execute(
        f"SELECT version FROM {VERSION_TABLE} ORDER BY version")]


def _iter_statements(sql: str, name: str):
    """按 `sqlite3.complete_statement` 切语句，好让整段能包进一个显式事务。

    为什么不用 `executescript()`：它**会先提交挂起的事务再跑脚本**，于是
    "失败即整体回滚"直接失效 —— 实测就是这样留下半张表（`CREATE TABLE half` 成功、
    后面的语法错回滚不掉）。这条不是洁癖，是被用例打出来的。
    """
    buf = ""
    for ch in sql:
        buf += ch
        if ch == ";" and sqlite3.complete_statement(buf):
            yield buf
            buf = ""
    tail = buf.strip()
    if tail and tail != ";":
        # 走到这里说明末尾还有没闭合的语句（比如未终止的字符串），必须响亮失败：
        # 静默丢掉最后一条语句 = 库比脚本少一张表，而版本号照样被记成已应用
        raise MigrationError(f"迁移 {name} 末尾有未闭合的语句，拒绝执行：{tail[:60]!r}")


_TXN_WORDS = ("begin", "commit", "rollback")


def _check_no_transaction_control(stmt: str, name: str) -> None:
    body = stmt.lstrip().lower()
    if any(body.startswith(w) for w in _TXN_WORDS):
        raise MigrationError(
            f"迁移 {name} 里不许自带事务语句（{stmt.strip()[:40]!r}）——"
            "脚本自己开事务会让「整段原子性」变成一句空话")


def _ensure_version_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        f"CREATE TABLE IF NOT EXISTS {VERSION_TABLE} ("
        "  version INTEGER PRIMARY KEY,"
        "  applied_at TEXT NOT NULL,"
        "  script TEXT NOT NULL)")


def migrate(conn: sqlite3.Connection, migrations_dir: Path | None = None) -> list[int]:
    """按序应用未应用过的脚本，返回本次应用的编号列表。

    每个脚本单独一个 `BEGIN IMMEDIATE` 事务：脚本内部多语句要么全成要么全无。
    `BEGIN IMMEDIATE` 是这里唯一的串行化手段——SQLite 没有跨进程咨询锁，
    声称"有锁"而不持有它是自欺。
    """
    d = Path(migrations_dir) if migrations_dir else MIGRATIONS_DIR
    scripts = read_scripts(d)
    done = set(applied_versions(conn))
    # 已经应用过但目录里少了文件 ⇒ 库比迁移包新，说明包被删过：响亮拒绝
    missing = sorted(done - {n for n, _ in scripts})
    if missing:
        raise MigrationError(
            f"库里记录了版本 {missing} 但迁移目录里没有对应脚本 —— 不许静默忽略")
    applied: list[int] = []
    for num, path in scripts:
        if num in done:
            continue
        sql = path.read_text(encoding="utf-8")
        _ensure_version_table(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            for stmt in _iter_statements(sql, path.name):
                _check_no_transaction_control(stmt, path.name)
                conn.execute(stmt)
            conn.execute(
                f"INSERT INTO {VERSION_TABLE}(version, applied_at, script) VALUES (?,?,?)",
                (num, datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), path.name))
            conn.commit()
        except sqlite3.Error as exc:
            conn.rollback()
            raise MigrationError(f"迁移 {path.name} 失败并已整体回滚：{exc}") from exc
        applied.append(num)
    return applied


def table_columns(conn: sqlite3.Connection, table: str) -> list[str]:
    """给 schema 漂移闸用：期望列集与实际列集在这里比对。"""
    return [r[1] for r in conn.execute(f"PRAGMA table_info('{table}')")]
