"""
Migration 004: Add rectification tracking tables
Adds tables for rectification items, milestones, and alerts
"""

from app.core.logger import logger
from sqlalchemy import text
from app.database.config import engine

# logger migrated to app.core.logger
def upgrade():
    """Create new tables for rectification tracking"""
    try:
        with engine.connect() as conn:
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS rectification_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    item_id VARCHAR(36) UNIQUE,
                    project_id INTEGER REFERENCES audit_projects(id),
                    issue_id INTEGER REFERENCES audit_records(id),
                    issue_title VARCHAR(500),
                    issue_description TEXT,
                    severity VARCHAR(20) DEFAULT 'medium',
                    responsible_department VARCHAR(255),
                    responsible_person VARCHAR(100),
                    contact_phone VARCHAR(50),
                    deadline TIMESTAMP,
                    extended_deadline TIMESTAMP,
                    extension_reason TEXT,
                    status VARCHAR(20) DEFAULT 'pending',
                    rectification_plan TEXT,
                    rectification_result TEXT,
                    verification_result TEXT,
                    created_by INTEGER REFERENCES users(id),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP
                )
            """))
            
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS rectification_milestones (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    milestone_id VARCHAR(36) UNIQUE,
                    rectification_item_id INTEGER REFERENCES rectification_items(id),
                    name VARCHAR(255) NOT NULL,
                    description TEXT,
                    target_date TIMESTAMP,
                    completed_date TIMESTAMP,
                    status VARCHAR(20) DEFAULT 'pending',
                    evidence_files JSON DEFAULT '[]',
                    notes TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP
                )
            """))
            
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS rectification_alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    alert_id VARCHAR(36) UNIQUE,
                    rectification_item_id INTEGER REFERENCES rectification_items(id),
                    alert_type VARCHAR(50),
                    alert_level VARCHAR(20),
                    message TEXT,
                    is_read BOOLEAN DEFAULT 0,
                    is_resolved BOOLEAN DEFAULT 0,
                    resolved_at TIMESTAMP,
                    resolved_by INTEGER REFERENCES users(id),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """))
            
            conn.commit()
            logger.info("Successfully created rectification tracking tables")
    except Exception as e:
        logger.error(f"Failed to create rectification tracking tables: {e}")
        raise


def downgrade():
    """Drop rectification tracking tables"""
    try:
        with engine.connect() as conn:
            conn.execute(text("DROP TABLE IF EXISTS rectification_alerts"))
            conn.execute(text("DROP TABLE IF EXISTS rectification_milestones"))
            conn.execute(text("DROP TABLE IF EXISTS rectification_items"))
            conn.commit()
            logger.info("Successfully dropped rectification tracking tables")
    except Exception as e:
        logger.error(f"Failed to drop rectification tracking tables: {e}")
        raise
