"""
Migration 003: Add working paper, evidence form, and report tables
Adds tables for audit working papers, evidence forms, and reports
"""

from app.core.logger import logger
from sqlalchemy import text
from app.database.config import engine

# logger migrated to app.core.logger
def upgrade():
    """Create new tables for working papers, evidence forms, and reports"""
    try:
        with engine.connect() as conn:
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS audit_working_papers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    paper_id VARCHAR(36) UNIQUE,
                    forensics_id VARCHAR(36),
                    project_id INTEGER REFERENCES audit_projects(id),
                    project_name VARCHAR(255),
                    template VARCHAR(50) DEFAULT 'standard',
                    status VARCHAR(20) DEFAULT 'draft',
                    content TEXT,
                    conclusion TEXT,
                    findings JSON DEFAULT '[]',
                    attachments JSON DEFAULT '[]',
                    created_by INTEGER REFERENCES users(id),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP
                )
            """))
            
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS audit_evidence_forms (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    evidence_id VARCHAR(36) UNIQUE,
                    project_id INTEGER REFERENCES audit_projects(id),
                    document_id VARCHAR(255),
                    issue_title VARCHAR(255),
                    issue_description TEXT,
                    evidence_content TEXT,
                    source_file VARCHAR(500),
                    file_path VARCHAR(500),
                    status VARCHAR(20) DEFAULT 'draft',
                    created_by INTEGER REFERENCES users(id),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP
                )
            """))
            
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS audit_reports (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    report_id VARCHAR(36) UNIQUE,
                    project_id INTEGER REFERENCES audit_projects(id),
                    report_type VARCHAR(50),
                    title VARCHAR(255),
                    content TEXT,
                    sections JSON DEFAULT '[]',
                    issues_found JSON DEFAULT '[]',
                    suggestions JSON DEFAULT '[]',
                    status VARCHAR(20) DEFAULT 'draft',
                    created_by INTEGER REFERENCES users(id),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP
                )
            """))
            
            conn.execute(text("CREATE INDEX IF NOT EXISTS idx_working_paper_project ON audit_working_papers(project_id)"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS idx_working_paper_forensics ON audit_working_papers(forensics_id)"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS idx_evidence_form_project ON audit_evidence_forms(project_id)"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS idx_report_project ON audit_reports(project_id)"))
            
            conn.commit()
            logger.info("Migration 003 completed successfully")
    except Exception as e:
        logger.error(f"Migration 003 failed: {e}")
        raise


def downgrade():
    """Drop the new tables"""
    try:
        with engine.connect() as conn:
            conn.execute(text("DROP TABLE IF EXISTS audit_reports"))
            conn.execute(text("DROP TABLE IF EXISTS audit_evidence_forms"))
            conn.execute(text("DROP TABLE IF EXISTS audit_working_papers"))
            conn.commit()
            logger.info("Migration 003 downgrade completed")
    except Exception as e:
        logger.error(f"Migration 003 downgrade failed: {e}")
        raise


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    upgrade()
