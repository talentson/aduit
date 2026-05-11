"""
Default user auto-initialization module.
Creates admin user on first startup if no users exist.
"""
from app.core.logger import logger


def create_default_admin():
    """Create default admin user if no users exist."""
    try:
        from app.database import SessionLocal
        from app.database.models import User
        from app.auth.jwt import get_password_hash, UserRole
        from sqlalchemy import func

        with SessionLocal() as session:
            user_count = session.query(func.count(User.id)).scalar()

            if user_count == 0:
                admin_user = User(
                    username="admin",
                    email="admin@audit-system.local",
                    hashed_password=get_password_hash("admin123456"),
                    full_name="系统管理员",
                    role=UserRole.ADMIN,
                    is_active=True,
                    is_superuser=True,
                )
                session.add(admin_user)
                session.commit()
                logger.warning("=" * 60)
                logger.warning("默认管理员账户已创建:")
                logger.warning("  用户名: admin")
                logger.warning("  密码: admin123456")
                logger.warning("  请在首次登录后立即修改密码！")
                logger.warning("=" * 60)
                return {"status": "created", "username": "admin"}
            else:
                logger.info(f"Database already has {user_count} users, skipping admin creation")
                return {"status": "skipped", "user_count": user_count}

    except Exception as e:
        logger.error(f"Default admin creation failed: {e}")
        return {"status": "failed", "error": str(e)}
