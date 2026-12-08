"""Task 2 迁移：SQLite 实际升降级/重放，以及 PostgreSQL 离线 SQL 渲染。"""
from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PREVIOUS = "2026_10_20_audit_seq_allocation"
REVISION = "2026_12_04_workbench_binding"
MASK_REVISION = "2026_12_08_masked_exports"
TABLES = (
    "workbench_case_bindings",
    "workbench_case_operations",
    "workbench_case_idempotency",
)
MASK_TABLE = "workbench_masked_exports"


def _alembic(db: Path | None, *args: str, database_url: str | None = None) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["DATABASE_URL"] = database_url or f"sqlite+aiosqlite:///{db.as_posix()}"
    env["DEFAULT_ADMIN_PASSWORD"] = "synthetic-placeholder-not-a-credential"
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "alembic", *args],
        cwd=REPO,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=600,
        check=False,
    )


def _run(proc: subprocess.CompletedProcess[str]) -> None:
    assert proc.returncode == 0, (proc.stdout + proc.stderr)[-3000:]


def _table_names(db: Path) -> set[str]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        return {
            row[0]
            for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
    finally:
        con.close()


def test_upgrade_from_previous_head_downgrade_and_guarded_replay(tmp_path: Path):
    db = tmp_path / "workbench-migration.db"
    _run(_alembic(db, "upgrade", PREVIOUS))
    assert not set(TABLES) & _table_names(db)

    _run(_alembic(db, "upgrade", REVISION))
    assert set(TABLES) <= _table_names(db)

    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        binding_columns = {
            row[1] for row in con.execute('PRAGMA table_info("workbench_case_bindings")')
        }
        idempotency_columns = {
            row[1] for row in con.execute('PRAGMA table_info("workbench_case_idempotency")')
        }
        indexes = {
            row[1] for row in con.execute('PRAGMA index_list("workbench_case_idempotency")')
        }
    finally:
        con.close()
    assert {
        "id", "project_id", "created_by", "root_key", "project_code",
        "relative_dir", "version", "created_at", "updated_at",
    } <= binding_columns
    assert {
        "id", "actor", "idempotency_key", "action", "request_hash",
        "response_json", "status", "created_at", "updated_at",
    } <= idempotency_columns
    assert any("idempotency" in name for name in indexes)

    # 模拟 create_all 已建表但版本仍在上一修订：强制重放必须走存在性守卫。
    _run(_alembic(db, "stamp", "--purge", PREVIOUS))
    replay = _alembic(db, "upgrade", REVISION)
    _run(replay)
    assert "Running upgrade" in replay.stderr + replay.stdout

    _run(_alembic(db, "downgrade", PREVIOUS))
    assert not set(TABLES) & _table_names(db)
    _run(_alembic(db, "upgrade", REVISION))
    assert set(TABLES) <= _table_names(db)
    _run(_alembic(db, "upgrade", MASK_REVISION))
    _run(_alembic(db, "check"))


def test_create_all_shaped_empty_database_replays_without_duplicate_tables(tmp_path: Path):
    """复现 dev/test create_all 先建表、Alembic 版本仍在旧 head 的真实冲突。"""
    import asyncio

    from sqlalchemy.ext.asyncio import create_async_engine

    from app.infrastructure.models import Base

    db = tmp_path / "create-all-shaped.db"
    url = f"sqlite+aiosqlite:///{db.as_posix()}"

    async def create_schema() -> None:
        engine = create_async_engine(url)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
        finally:
            await engine.dispose()

    asyncio.run(create_schema())
    assert set(TABLES) <= _table_names(db)
    _run(_alembic(db, "stamp", "--purge", PREVIOUS))
    replay = _alembic(db, "upgrade", REVISION)
    _run(replay)
    assert "Running upgrade" in replay.stderr + replay.stdout
    assert set(TABLES) <= _table_names(db)
    _run(_alembic(db, "upgrade", MASK_REVISION))
    assert MASK_TABLE in _table_names(db)
    assert _alembic(db, "current").returncode == 0


def test_downgrade_guards_when_tables_absent(tmp_path: Path):
    db = tmp_path / "empty-stamped.db"
    _run(_alembic(db, "stamp", REVISION))
    _run(_alembic(db, "downgrade", PREVIOUS))
    assert not set(TABLES) & _table_names(db)


def test_masked_export_migration_upgrade_replay_downgrade_and_postgres_sql(tmp_path: Path):
    db = tmp_path / "masked-export-migration.db"
    _run(_alembic(db, "upgrade", REVISION))
    assert MASK_TABLE not in _table_names(db)

    _run(_alembic(db, "upgrade", MASK_REVISION))
    assert MASK_TABLE in _table_names(db)
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        columns = {row[1] for row in con.execute(f'PRAGMA table_info("{MASK_TABLE}")')}
    finally:
        con.close()
    assert {
        "id", "project_id", "created_by", "source_path", "source_sha256",
        "output_path", "output_sha256", "replacement_json", "status",
        "review_note", "reviewed_by", "reviewed_at", "downloaded_at",
    } <= columns

    _run(_alembic(db, "downgrade", REVISION))
    assert MASK_TABLE not in _table_names(db)
    _run(_alembic(db, "upgrade", MASK_REVISION))
    _run(_alembic(db, "check"))

    proc = _alembic(
        None, "upgrade", f"{REVISION}:{MASK_REVISION}", "--sql",
        database_url="postgresql+asyncpg://user:password@localhost:5432/synthetic",
    )
    _run(proc)
    assert f"CREATE TABLE {MASK_TABLE}" in proc.stdout + proc.stderr


def test_postgresql_offline_sql_renders_new_tables_and_guards_import():
    proc = _alembic(
        None,
        "upgrade",
        f"{PREVIOUS}:{REVISION}",
        "--sql",
        database_url="postgresql+asyncpg://user:password@localhost:5432/synthetic",
    )
    _run(proc)
    sql = proc.stdout + proc.stderr
    for table in TABLES:
        assert f"CREATE TABLE {table}" in sql
    assert "workbench_case_bindings_project_id_key" in sql or "UNIQUE (project_id)" in sql
    assert "uq_workbench_idempotency_actor_key_action" in sql
    assert "UNIQUE (actor, idempotency_key, action)" in sql

    down = _alembic(
        None,
        "downgrade",
        f"{REVISION}:{PREVIOUS}",
        "--sql",
        database_url="postgresql+asyncpg://user:password@localhost:5432/synthetic",
    )
    _run(down)
    down_sql = down.stdout + down.stderr
    for table in TABLES:
        assert f"DROP TABLE {table}" in down_sql
