"""
Database Migration Runner
Executes SQL migration scripts for the audit system
"""

import asyncio
import os
import sys
from pathlib import Path
from typing import List

import asyncpg
from loguru import logger

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.config import settings


class MigrationRunner:
    """Database migration runner"""

    def __init__(self, database_url: str):
        self.database_url = database_url
        self.migrations_dir = Path(__file__).parent / "migrations"

    async def get_connection(self):
        """Get database connection"""
        return await asyncpg.connect(self.database_url)

    async def get_applied_migrations(self, conn) -> List[str]:
        """Get list of applied migrations"""
        try:
            rows = await conn.fetch(
                "SELECT migration_name FROM migration_log WHERE status = 'success' ORDER BY applied_at"
            )
            return [row["migration_name"] for row in rows]
        except asyncpg.UndefinedTableError:
            # Migration log table doesn't exist yet
            return []

    async def get_pending_migrations(self, applied: List[str]) -> List[Path]:
        """Get list of pending migration files"""
        all_migrations = sorted(self.migrations_dir.glob("*.sql"))
        pending = []

        for migration_file in all_migrations:
            migration_name = migration_file.stem
            if migration_name not in applied:
                pending.append(migration_file)

        return pending

    async def apply_migration(self, conn, migration_file: Path):
        """Apply a single migration"""
        migration_name = migration_file.stem
        logger.info(f"Applying migration: {migration_name}")

        try:
            # Read migration SQL
            with open(migration_file, "r", encoding="utf-8") as f:
                sql = f.read()

            # Execute migration
            await conn.execute(sql)

            logger.success(f"Migration applied successfully: {migration_name}")
            return True

        except Exception as e:
            logger.error(f"Migration failed: {migration_name}")
            logger.error(f"Error: {str(e)}")

            # Log failure
            try:
                await conn.execute(
                    """
                    INSERT INTO migration_log (migration_name, status, error_message)
                    VALUES ($1, 'failed', $2)
                    """,
                    migration_name,
                    str(e),
                )
            except:
                pass

            return False

    async def run_migrations(self):
        """Run all pending migrations"""
        logger.info("Starting database migration...")

        conn = await self.get_connection()

        try:
            # Get applied migrations
            applied = await self.get_applied_migrations(conn)
            logger.info(f"Applied migrations: {len(applied)}")

            # Get pending migrations
            pending = await self.get_pending_migrations(applied)
            logger.info(f"Pending migrations: {len(pending)}")

            if not pending:
                logger.info("No pending migrations found")
                return

            # Apply each migration
            for migration_file in pending:
                success = await self.apply_migration(conn, migration_file)
                if not success:
                    logger.error("Migration failed, stopping...")
                    sys.exit(1)

            logger.success("All migrations applied successfully!")

        finally:
            await conn.close()

    async def rollback_migration(self, migration_name: str):
        """Rollback a specific migration"""
        logger.info(f"Rolling back migration: {migration_name}")

        # Look for rollback file
        rollback_file = self.migrations_dir / f"{migration_name}_rollback.sql"

        if not rollback_file.exists():
            logger.error(f"Rollback file not found: {rollback_file}")
            return False

        conn = await self.get_connection()

        try:
            # Read rollback SQL
            with open(rollback_file, "r", encoding="utf-8") as f:
                sql = f.read()

            # Execute rollback
            await conn.execute(sql)

            # Remove from migration log
            await conn.execute(
                "DELETE FROM migration_log WHERE migration_name = $1",
                migration_name,
            )

            logger.success(f"Rollback successful: {migration_name}")
            return True

        except Exception as e:
            logger.error(f"Rollback failed: {migration_name}")
            logger.error(f"Error: {str(e)}")
            return False

        finally:
            await conn.close()


async def main():
    """Main entry point"""
    # Get database URL from settings
    database_url = settings.DATABASE_URL

    if not database_url:
        logger.error("DATABASE_URL not configured")
        sys.exit(1)

    # Create migration runner
    runner = MigrationRunner(database_url)

    # Run migrations
    await runner.run_migrations()


if __name__ == "__main__":
    asyncio.run(main())
