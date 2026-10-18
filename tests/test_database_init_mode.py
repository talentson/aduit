"""QW-3.3: Database.init() 模式分流测试。

dev/test 模式必须用 create_all 兜底;
production 模式必须禁用 create_all,只做 SELECT 1 校验。
"""
from __future__ import annotations

import pytest
from sqlalchemy import text

from app.core.config import Settings
from app.infrastructure.database import Database

pytestmark = pytest.mark.asyncio


def _make_settings(env: str, database_url: str) -> Settings:
    """构造测试用 Settings,绕开 .env 校验(避免强 SECRET_KEY 要求)。

    R7 之后 `ENV=production` + `LLM_PROVIDER=openai` + 无 key 会在构造时就抛
    （完成定义 #5），所以这里显式选 mock：本文件测的是 Database.init() 的建表分流，
    不该被 LLM 配置决定。不写这一行时它靠本机 .env 的 `LLM_PROVIDER=ollama` 才通过，
    换台机器（或 CI 上没有 .env）就会假红 —— 见 docs/KNOWN_GAPS.md N37/N38。
    """
    return Settings(
        _env_file=None,  # N38：不写这行，其余字段仍从仓库根 .env 读，测试就依赖开发机配置
        env=env,
        database_url=database_url,
        secret_key="x" * 64,  # 显式强密钥,跳过 model_post_init 重新生成
        default_admin_password="Test@2026!",  # production 模式校验必需
        debug=False,
        llm_provider="mock",
    )


async def test_init_dev_uses_create_all(tmp_path):
    """dev 模式:init() 应触发 create_all(等价于会建表)。"""
    db_path = tmp_path / "dev.db"
    settings = _make_settings("dev", f"sqlite+aiosqlite:///{db_path}")
    db = Database(settings)

    await db.init()
    try:
        # 关键不变量: db.dev 模式应该建出 users 表
        async with db._engine.connect() as conn:
            rows = await conn.execute(
                text("SELECT name FROM sqlite_master WHERE type='table' AND name='users'")
            )
            tables = [r[0] for r in rows]
        assert "users" in tables, f"dev 模式应建 users 表,实际表: {tables}"
    finally:
        await db.close()


async def test_init_production_skips_create_all(tmp_path):
    """production 模式:init() 不应触发 create_all;空 DB 时 SELECT 1 仍然 OK。

    验证方式: 准备一个空 DB(没有任何表),
    用 prod 模式 init,确认 init 不报错且不会新建任何表。
    """
    db_path = tmp_path / "prod.db"
    settings = _make_settings("production", f"sqlite+aiosqlite:///{db_path}")
    db = Database(settings)

    # 在 init 之前先"伪造"一个空 DB 文件,确保 prod 模式不会偷偷建表
    db_path.touch()

    await db.init()
    try:
        async with db._engine.connect() as conn:
            rows = await conn.execute(
                text("SELECT name FROM sqlite_master WHERE type='table'")
            )
            tables = [r[0] for r in rows]
        # 不应有应用业务表(可能有 alembic_version 或 sqlite 内部表,但绝不应有 users / projects)
        business_tables = {"users", "projects", "knowledge_items", "evidences"}
        assert business_tables.isdisjoint(set(tables)), (
            f"production 模式不应建业务表,实际表: {tables}"
        )
    finally:
        await db.close()


async def test_init_test_uses_create_all(tmp_path):
    """test 模式:同 dev,应触发 create_all。"""
    db_path = tmp_path / "test.db"
    settings = _make_settings("test", f"sqlite+aiosqlite:///{db_path}")
    db = Database(settings)

    await db.init()
    try:
        async with db._engine.connect() as conn:
            rows = await conn.execute(
                text("SELECT name FROM sqlite_master WHERE type='table' AND name='users'")
            )
            tables = [r[0] for r in rows]
        assert "users" in tables, f"test 模式应建 users 表,实际表: {tables}"
    finally:
        await db.close()
