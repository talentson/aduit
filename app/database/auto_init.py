"""
Database auto-initialization module.
Ensures database tables exist on first startup.
"""
from app.core.logger import logger
from app.core.settings import settings


def auto_init_database():
    """Automatically initialize database tables if they don't exist."""
    try:
        from app.database.config import init_db, get_engine
        from app.database.models import Base

        engine = get_engine()
        inspector = engine.dialect.has_table

        with engine.connect() as conn:
            existing_tables = set(
                conn.dialect.get_table_names(conn)
            )

        required_tables = [
            table.name
            for table in Base.metadata.sorted_tables
        ]

        missing_tables = [
            t for t in required_tables if t not in existing_tables
        ]

        if missing_tables:
            logger.info(f"Database tables missing: {missing_tables}")
            init_db()
            logger.info(f"Created {len(missing_tables)} database tables")
        else:
            logger.info(f"Database tables already exist ({len(existing_tables)} tables)")

        return {"status": "success", "tables": len(required_tables)}

    except Exception as e:
        logger.error(f"Database auto-initialization failed: {e}")
        return {"status": "failed", "error": str(e)}
