"""N54 的 FK 现实核对（Phase 2 Task 6A 工作项 2，全部是实测结论的用例化）.

PG 17.11 一次性库上的实测（原文输出在 task-6a-report.md 工作项 2）：

* 插 `reports.project_id` 指向不存在的项目 → PG 拒：
  `sqlalchemy.exc.IntegrityError`（asyncpg 适配）包着
  `ForeignKeyViolationError: insert or update on table "reports" violates
  foreign key constraint "reports_project_id_fkey"`
* 同一件事在 SQLite 上**照收**（`app/infrastructure/database.py:52-82` 的 PRAGMA
  清单里没有 `foreign_keys`，实测读回 0），当时 schema 里那 7 处 `ForeignKey(...)`
  并不强制 —— Phase 1 批 2 里 `POST /reports/` 能被凭空句柄绕过去，根因就在这
* `audit_findings.project_id` **没有** FK 约束（N42 的复用列）：
  `pg_constraint` 查它得 0 行，DDL 里 `REFERENCES` 出现 0 次，PG 也照样接受凭空值

本文件把这三件事钉成回归防线：将来谁要真的开 `PRAGMA foreign_keys=ON`、或者给
`audit_findings.project_id` 补 FK，**必须是一次显式的、看得见的改动**（用例会红），
而不是顺手带出来的行为变化。2026-12-04 工作台 Task2 新增三个 `project_id` FK，
因此当前元数据清单由历史 7 条变为 10 条；原 7 条及 SQLite 不强制 FK 的结论不变。
开发库的违规清点（`reports.project_id` 0 条、
`evidences` 3 条、`work_papers` 1 条、`workflow_instances` 6 条，
`PRAGMA foreign_key_check` 共 10 行）说明今天**不敢**开，开不开不在本回合决定。
"""

from __future__ import annotations

import pytest
from sqlalchemy import Table, insert, text

import app.infrastructure.audit_models  # noqa: F401  (audit_findings / audit_events)
import app.infrastructure.bid_models  # noqa: F401
import app.infrastructure.models  # noqa: F401  (reports / evidences / ...)
from app.core.config import Settings
from app.infrastructure.database import Base, Database

# 仓库的 pytest 配置是 asyncio_mode=auto，异步用例自动识别，
# 不要再加 `pytestmark = pytest.mark.asyncio`（那会让本文件里的同步用例吃一堆 warning）。

BOGUS_PROJECT_ID = "no-such-project-0000000000000000000000"


def _settings(db_url: str) -> Settings:
    """照 tests/test_database_init_mode.py 的做法：绕开本机 .env，别让它决定结果。"""
    return Settings(
        _env_file=None,
        env="test",
        database_url=db_url,
        secret_key="x" * 64,
        llm_provider="mock",
        debug=False,
    )


def _all_fks() -> list[tuple[str, str, str, str]]:
    out: list[tuple[str, str, str, str]] = []
    for table in Base.metadata.tables.values():
        for fk in table.foreign_keys:
            out.append((table.name, fk.parent.name, fk.column.table.name, fk.column.name))
    return out


def test_metadata_declares_eleven_fks() -> None:
    """当前元数据共 11 条：原 N54 的 7 条 + 工作台四表各一条 project FK。

    原 7 条仍与 PG `pg_constraint` 的历史实测一一对应；工作台绑定、操作、幂等
    和脱敏导出批次各声明一条 project FK。本测试只核对元数据清单，
    不改变 SQLite 全局 PRAGMA，也不代表旧库已清理或强制 FK。
    """
    fks = _all_fks()
    assert len(fks) == 11, f"FK 清单变了（当前应为原 7 + 工作台 4）：{sorted(fks)}"
    assert sorted(fks) == sorted(
        [
            ("evidences", "project_id", "projects", "id"),
            ("work_papers", "project_id", "projects", "id"),
            ("workflow_instances", "project_id", "projects", "id"),
            ("reports", "project_id", "projects", "id"),
            ("reports", "work_paper_id", "work_papers", "id"),
            ("work_paper_evidence_links", "evidence_id", "evidences", "id"),
            ("work_paper_evidence_links", "work_paper_id", "work_papers", "id"),
            ("workbench_case_bindings", "project_id", "projects", "id"),
            ("workbench_case_operations", "project_id", "projects", "id"),
            ("workbench_case_idempotency", "project_id", "projects", "id"),
            ("workbench_masked_exports", "project_id", "projects", "id"),
        ]
    )


def test_audit_findings_project_id_has_no_fk_constraint() -> None:
    """N42 的复用列不受数据库保护（N54 实测第 ② 例）。"""
    audit_findings: Table = Base.metadata.tables["audit_findings"]
    assert "project_id" in audit_findings.columns
    assert list(audit_findings.foreign_keys) == [], "audit_findings 上出现了 FK，N42 已拆分？同步改文档"
    assert all(fk.parent.name != "project_id" for fk in audit_findings.foreign_keys)


@pytest.mark.parametrize("table_name", ["reports", "work_papers", "evidences", "workflow_instances"])
def test_fk_columns_are_marked_in_metadata(table_name: str) -> None:
    """反向核对：库里真的建出这些约束的表，模型里必须还标着 ForeignKey。"""
    cols = {fk.parent.name for fk in Base.metadata.tables[table_name].foreign_keys}
    assert "project_id" in cols, f"{table_name}.project_id 的 FK 声明丢了（PG 会拒、SQLite 不拒）"


async def test_sqlite_accepts_dangling_report_project_id_today(tmp_path) -> None:
    """N54 实测第 ① 例的 SQLite 半边：凭空 project_id 照收，而且 PRAGMA 读回 0。

    这条用例断言的是**当下这个不安全的事实**，不是认可它：它存在的意义是让
    "开 PRAGMA foreign_keys=ON" 变成一次显式决策（一改就会红）。
    """
    db = Database(_settings(f"sqlite+aiosqlite:///{tmp_path / 'fk_reality.db'}"))
    async with db.transaction() as session:
        await session.execute(
            insert(Base.metadata.tables["reports"]).values(
                id="fk-dangling-report",
                project_id=BOGUS_PROJECT_ID,
                title="凭空句柄",
            )
        )
    # 上面那次提交如果 SQLite 强制了 FK，就会在这里抛 IntegrityError。
    # 现在读回来证明：行进去了，而且 SQLite 自己也知道这是违反行。
    async with db.session() as session:
        conn = await session.connection()
        fk_pragma = (await conn.exec_driver_sql("PRAGMA foreign_keys")).scalar()
        assert fk_pragma == 0, "PRAGMA foreign_keys 竟然开了 —— 本用例断言的是 N54 现状，需同步改文档"
        stored = (
            await session.execute(
                text("select project_id from reports where id = 'fk-dangling-report'")
            )
        ).scalar()
        assert stored == BOGUS_PROJECT_ID, "凭空 project_id 没落库，与 N54 实测不符"
        violations = (await conn.exec_driver_sql("PRAGMA foreign_key_check")).fetchall()
    assert any(v[0] == "reports" for v in violations), (
        "PRAGMA foreign_key_check 没报出这条凭空行（N54 的依据就是它报得出但不强制）"
    )
    await db.close()
