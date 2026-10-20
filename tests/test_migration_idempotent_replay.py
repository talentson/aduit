"""存量库（被 create_all 塑形过）必须能补跑尾部迁移（KNOWN_GAPS N74 的常驻判据）。

形状说明：本用例**不碰 data/audit.db**，只把它当"真实形状的样本"复制一份 ——
判据要的是那个形状（库里已有 audit_findings/audit_events/bid_review_artifacts，
而 alembic_version 停在 2026_06_23_knowledge_title_idx），不是那份数据。
没有开发库的机器（例如 CI 的全新 checkout）上，这条**不是通过而是跳过**，
并且跳过原因里写明"没验到 N74 的形状"——见 skip 文案。
"""
from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
DEV_DB = REPO / "data" / "audit.db"
HEAD = "2026_10_20_audit_seq_allocation"  # 已核：alembic/versions/2026_10_20_audit_seq_allocation.py 的 revision


def _alembic(db: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["DATABASE_URL"] = f"sqlite+aiosqlite:///{db.as_posix()}"
    return subprocess.run(
        [str(REPO / ".venv" / "Scripts" / "python.exe"), "-X", "utf8", "-m", "alembic", *args],
        cwd=str(REPO),
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=600,
    )


@pytest.fixture
def shaped_copy(tmp_path: Path) -> Path:
    if not DEV_DB.exists():
        pytest.skip("本机没有 data/audit.db，拿不到 N74 说的真实形状（未验证，不等于通过）")
    dest = tmp_path / "replay.db"
    shutil.copy2(DEV_DB, dest)
    return dest


def _versions(db: Path) -> list[str]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        return sorted(r[0] for r in con.execute("select version_num from alembic_version"))
    finally:
        con.close()


def test_existing_shaped_db_can_replay_trailing_migrations(shaped_copy: Path) -> None:
    up = _alembic(shaped_copy, "upgrade", "head")
    assert up.returncode == 0, "存量库补跑尾部迁移失败（N74 回来了）。输出尾部：\n" + (up.stdout + up.stderr)[-1500:]
    assert _versions(shaped_copy) == [HEAD]


def test_replay_is_idempotent_a_second_time(shaped_copy: Path) -> None:
    """跑第二次必须还是 0：守卫不仅要救"表已存在"，也要救"已 stamp 到 head 后再 upgrade"。"""
    first = _alembic(shaped_copy, "upgrade", "head")
    assert first.returncode == 0, (first.stdout + first.stderr)[-1500:]
    second = _alembic(shaped_copy, "upgrade", "head")
    assert second.returncode == 0, (second.stdout + second.stderr)[-1500:]
    assert _versions(shaped_copy) == [HEAD]
