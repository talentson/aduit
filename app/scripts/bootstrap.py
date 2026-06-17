"""统一应用初始化入口 - 单一可信入口。

设计原则:
  - 不再自建 Settings/Database,统一接收已初始化的实例
  - 仅做"补全"逻辑: 缺则建,密码错则重置(开发模式)
  - 全部输出走 logger,严禁 print
  - CLI 入口仅用于独立部署场景

使用:
  from app.scripts.bootstrap import ensure_default_admin
  await ensure_default_admin(settings, db)
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from app.core.config import Settings
from app.core.logging import get_logger, setup_logging
from app.core.security import hash_password, verify_password
from app.infrastructure.database import Database
from app.infrastructure.models import User


logger = get_logger("audit.bootstrap")


async def ensure_default_admin(settings: Settings, db: Database) -> None:
    """确保默认管理员存在 - 必须由 lifespan 显式调用。

    行为:
      - 无 admin: 创建,日志记录凭据(警告级别)
      - admin 存在且密码匹配: 跳过
      - admin 存在但密码不匹配:
          - 开发/测试模式 → 重置密码
          - 生产模式 → 仅警告,不重置

    修复要点:
      - 使用 db.transaction() 替代 db.session()，确保显式 commit
      - 增强错误处理和日志
    """
    try:
        async with db.transaction() as session:
            result = await session.execute(
                select(User)
                .where(User.role == "admin")
                .order_by(User.created_at.asc())
            )
            existing = result.scalars().first()

            if existing:
                if verify_password(settings.default_admin_password, existing.hashed_password):
                    logger.info("默认管理员已就绪: username=%s", existing.username)
                    return

                if settings.env in ("development", "test") or settings.debug:
                    existing.hashed_password = hash_password(settings.default_admin_password)
                    existing.updated_at = datetime.now(UTC)
                    # transaction 上下文管理器会在退出时自动 commit
                    logger.warning(
                        "🔧 管理员密码已重置 (开发模式): username=%s",
                        existing.username,
                    )
                else:
                    logger.warning(
                        "⚠️ 管理员存在但密码与默认值不匹配,生产模式不重置: username=%s",
                        existing.username,
                    )
                return

            # 创建新管理员
            admin = User(
                id=str(uuid.uuid4()),
                username=settings.default_admin_username,
                email=settings.default_admin_email,
                hashed_password=hash_password(settings.default_admin_password),
                role="admin",
                is_active=True,
            )
            session.add(admin)
            # transaction 上下文管理器会在退出时自动 commit
            logger.warning(
                "🔐 默认管理员已创建 - 用户名: %s | 密码: %s | (请首次登录后立即修改!)",
                settings.default_admin_username,
                settings.default_admin_password,
            )
    except Exception as e:
        logger.error("ensure_default_admin 失败: %s", e, exc_info=True)
        raise


async def ensure_demo_data(settings: Settings, db: Database) -> None:
    """创建演示数据: 1 个 auditor 测试账户。仅开发/测试环境执行。

    修复要点: 使用 db.transaction() 确保显式 commit。
    """
    if settings.env not in ("development", "test") and not settings.debug:
        return

    demo_password = "Auditor@2026!"  # 满足强度规则
    try:
        async with db.transaction() as session:
            result = await session.execute(
                select(User).where(User.username == "auditor")
            )
            if not result.scalar_one_or_none():
                auditor = User(
                    id=str(uuid.uuid4()),
                    username="auditor",
                    email="auditor@audit.local",
                    hashed_password=hash_password(demo_password),
                    role="auditor",
                    is_active=True,
                )
                session.add(auditor)
                # transaction 上下文管理器会在退出时自动 commit
                logger.warning(
                    "🧪 演示 auditor 账户已创建 - 用户名: auditor | 密码: %s",
                    demo_password,
                )
    except Exception as e:
        logger.warning("ensure_demo_data 失败 (非致命): %s", e)


async def run_full_bootstrap() -> None:
    """CLI 入口 - 独立运行完整的 bootstrap 流程。

    使用: python -m app.scripts.bootstrap
    """
    setup_logging(level="INFO")
    settings = Settings()
    # R5: 改用 logger,避免 Windows GBK print 崩溃
    logger.info(
        "开始 bootstrap - env=%s, db=%s, port=%s",
        settings.env,
        "sqlite" if settings.is_sqlite else "postgresql",
        settings.effective_port,
    )
    db = Database(settings)
    try:
        await db.init()
        await ensure_default_admin(settings, db)
        await ensure_demo_data(settings, db)
        logger.info("✅ Bootstrap 完成.")
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(run_full_bootstrap())
