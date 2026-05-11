"""
工作流重构数据库迁移
创建审计系统工作流重构相关的所有表
"""

import asyncpg
from app.core.logger import logger


class Migration002CreateWorkflowTables:
    """工作流重构表迁移"""
    
    VERSION = "002"
    NAME = "create_workflow_tables"
    
    def __init__(self, connection: asyncpg.Connection):
        self.conn = connection
    
    async def up(self):
        """执行迁移 - 创建所有工作流表"""
        
        # 1. 创建审计项目表(工作流重构)
        await self.conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_projects_workflow (
                id SERIAL PRIMARY KEY,
                project_id VARCHAR(36) UNIQUE NOT NULL,
                project_name VARCHAR(200) NOT NULL,
                fiscal_year VARCHAR(4) NOT NULL,
                lead_auditor_id INTEGER NOT NULL REFERENCES users(id),
                team_members JSONB NOT NULL,
                status VARCHAR(20) NOT NULL DEFAULT 'draft',
                description VARCHAR(1000),
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP WITH TIME ZONE,
                
                CONSTRAINT chk_project_status CHECK (status IN ('draft', 'in_progress', 'completed', 'archived'))
            )
        """)
        
        # 创建索引
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_project_workflow_id ON audit_projects_workflow(project_id)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_project_workflow_name ON audit_projects_workflow(project_name)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_project_workflow_fiscal ON audit_projects_workflow(fiscal_year)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_project_workflow_status ON audit_projects_workflow(status)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_project_workflow_created ON audit_projects_workflow(created_at)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_project_workflow_fiscal_name ON audit_projects_workflow(fiscal_year, project_name)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_project_workflow_status_created ON audit_projects_workflow(status, created_at)")
        
        logger.info("创建 audit_projects_workflow 表成功")
        
        # 2. 创建审计通知书表
        await self.conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_notifications (
                id SERIAL PRIMARY KEY,
                notification_id VARCHAR(36) UNIQUE NOT NULL,
                project_id VARCHAR(36) NOT NULL REFERENCES audit_projects_workflow(project_id),
                document_path VARCHAR(500) NOT NULL,
                generated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                generated_by INTEGER NOT NULL REFERENCES users(id)
            )
        """)
        
        # 创建索引
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_notification_id ON audit_notifications(notification_id)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_notification_project ON audit_notifications(project_id)")
        
        logger.info("创建 audit_notifications 表成功")
        
        # 3. 创建审计实施方案表
        await self.conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_plans (
                id SERIAL PRIMARY KEY,
                plan_id VARCHAR(36) UNIQUE NOT NULL,
                project_id VARCHAR(36) NOT NULL REFERENCES audit_projects_workflow(project_id),
                version INTEGER NOT NULL DEFAULT 1,
                content JSONB NOT NULL,
                created_by INTEGER NOT NULL REFERENCES users(id),
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP WITH TIME ZONE
            )
        """)
        
        # 创建索引
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_plan_id ON audit_plans(plan_id)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_plan_project ON audit_plans(project_id)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_plan_project_version ON audit_plans(project_id, version)")
        
        logger.info("创建 audit_plans 表成功")
        
        # 4. 创建计划版本历史表
        await self.conn.execute("""
            CREATE TABLE IF NOT EXISTS plan_version_history (
                id SERIAL PRIMARY KEY,
                plan_id VARCHAR(36) NOT NULL REFERENCES audit_plans(plan_id),
                version_number INTEGER NOT NULL,
                content JSONB NOT NULL,
                created_by INTEGER NOT NULL REFERENCES users(id),
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 创建索引
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_plan_version_history ON plan_version_history(plan_id, version_number)")
        
        logger.info("创建 plan_version_history 表成功")
        
        # 5. 创建上传文档表
        await self.conn.execute("""
            CREATE TABLE IF NOT EXISTS uploaded_documents (
                id SERIAL PRIMARY KEY,
                document_id VARCHAR(36) UNIQUE NOT NULL,
                project_id VARCHAR(36) NOT NULL REFERENCES audit_projects_workflow(project_id),
                original_name VARCHAR(500) NOT NULL,
                original_format VARCHAR(50) NOT NULL,
                original_path VARCHAR(500) NOT NULL,
                converted_path VARCHAR(500) NOT NULL,
                ocr_result TEXT,
                analysis_result JSONB,
                uploaded_by INTEGER NOT NULL REFERENCES users(id),
                uploaded_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 创建索引
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_uploaded_document_id ON uploaded_documents(document_id)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_uploaded_document_project ON uploaded_documents(project_id)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_uploaded_document_project_uploaded ON uploaded_documents(project_id, uploaded_at)")
        
        logger.info("创建 uploaded_documents 表成功")
        
        # 6. 创建审计证据表单表
        await self.conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_evidence_forms (
                id SERIAL PRIMARY KEY,
                evidence_id VARCHAR(36) UNIQUE NOT NULL,
                project_id VARCHAR(36) NOT NULL REFERENCES audit_projects_workflow(project_id),
                evidence_title VARCHAR(200) NOT NULL,
                evidence_content TEXT NOT NULL,
                issue_type VARCHAR(50),
                severity VARCHAR(20),
                attachments JSONB NOT NULL,
                version INTEGER NOT NULL DEFAULT 1,
                created_by INTEGER NOT NULL REFERENCES users(id),
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP WITH TIME ZONE
            )
        """)
        
        # 创建索引
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_evidence_id ON audit_evidence_forms(evidence_id)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_evidence_project ON audit_evidence_forms(project_id)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_evidence_project_created ON audit_evidence_forms(project_id, created_at)")
        
        logger.info("创建 audit_evidence_forms 表成功")
        
        # 7. 创建证据版本历史表
        await self.conn.execute("""
            CREATE TABLE IF NOT EXISTS evidence_version_history (
                id SERIAL PRIMARY KEY,
                evidence_id VARCHAR(36) NOT NULL REFERENCES audit_evidence_forms(evidence_id),
                version_number INTEGER NOT NULL,
                content JSONB NOT NULL,
                created_by INTEGER NOT NULL REFERENCES users(id),
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 创建索引
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_evidence_version_history ON evidence_version_history(evidence_id, version_number)")
        
        logger.info("创建 evidence_version_history 表成功")
        
        # 8. 创建审计工作底稿表
        await self.conn.execute("""
            CREATE TABLE IF NOT EXISTS workpapers (
                id SERIAL PRIMARY KEY,
                workpaper_id VARCHAR(36) UNIQUE NOT NULL,
                project_id VARCHAR(36) NOT NULL REFERENCES audit_projects_workflow(project_id),
                evidence_id VARCHAR(36) NOT NULL REFERENCES audit_evidence_forms(evidence_id),
                content TEXT NOT NULL,
                version INTEGER NOT NULL DEFAULT 1,
                created_by INTEGER NOT NULL REFERENCES users(id),
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP WITH TIME ZONE
            )
        """)
        
        # 创建索引
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_workpaper_id ON workpapers(workpaper_id)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_workpaper_project ON workpapers(project_id)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_workpaper_evidence ON workpapers(evidence_id)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_workpaper_project_created ON workpapers(project_id, created_at)")
        
        logger.info("创建 workpapers 表成功")
        
        # 9. 创建工作底稿版本历史表
        await self.conn.execute("""
            CREATE TABLE IF NOT EXISTS workpaper_version_history (
                id SERIAL PRIMARY KEY,
                workpaper_id VARCHAR(36) NOT NULL REFERENCES workpapers(workpaper_id),
                version_number INTEGER NOT NULL,
                content TEXT NOT NULL,
                created_by INTEGER NOT NULL REFERENCES users(id),
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 创建索引
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_workpaper_version_history ON workpaper_version_history(workpaper_id, version_number)")
        
        logger.info("创建 workpaper_version_history 表成功")
        
        # 10. 创建审计报告表
        await self.conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_reports (
                id SERIAL PRIMARY KEY,
                report_id VARCHAR(36) UNIQUE NOT NULL,
                project_id VARCHAR(36) NOT NULL REFERENCES audit_projects_workflow(project_id),
                content TEXT NOT NULL,
                issue_list JSONB NOT NULL,
                status VARCHAR(20) NOT NULL DEFAULT 'draft',
                document_path VARCHAR(500),
                is_optimized BOOLEAN NOT NULL DEFAULT FALSE,
                is_compliance_verified BOOLEAN NOT NULL DEFAULT FALSE,
                version INTEGER NOT NULL DEFAULT 1,
                created_by INTEGER NOT NULL REFERENCES users(id),
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP WITH TIME ZONE,
                published_at TIMESTAMP WITH TIME ZONE,
                
                CONSTRAINT chk_report_status CHECK (status IN ('draft', 'pending_review', 'approved', 'published'))
            )
        """)
        
        # 创建索引
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_report_id ON audit_reports(report_id)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_report_project ON audit_reports(project_id)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_report_status ON audit_reports(status)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_report_project_status ON audit_reports(project_id, status)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_report_created ON audit_reports(created_at)")
        
        logger.info("创建 audit_reports 表成功")
        
        # 11. 创建报告审查表
        await self.conn.execute("""
            CREATE TABLE IF NOT EXISTS report_reviews (
                id SERIAL PRIMARY KEY,
                review_id VARCHAR(36) UNIQUE NOT NULL,
                report_id VARCHAR(36) NOT NULL REFERENCES audit_reports(report_id),
                reviewer_id INTEGER NOT NULL REFERENCES users(id),
                result VARCHAR(20),
                opinion TEXT NOT NULL,
                suggestions JSONB,
                reviewed_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                
                CONSTRAINT chk_review_result CHECK (result IN ('approved', 'rejected'))
            )
        """)
        
        # 创建索引
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_review_id ON report_reviews(review_id)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_review_report ON report_reviews(report_id)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_review_report_reviewer ON report_reviews(report_id, reviewer_id)")
        
        logger.info("创建 report_reviews 表成功")
        
        # 12. 创建报告版本历史表
        await self.conn.execute("""
            CREATE TABLE IF NOT EXISTS report_version_history (
                id SERIAL PRIMARY KEY,
                report_id VARCHAR(36) NOT NULL REFERENCES audit_reports(report_id),
                version_number INTEGER NOT NULL,
                content TEXT NOT NULL,
                created_by INTEGER NOT NULL REFERENCES users(id),
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 创建索引
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_report_version_history ON report_version_history(report_id, version_number)")
        
        logger.info("创建 report_version_history 表成功")
        
        # 13. 创建通用文档版本历史表
        await self.conn.execute("""
            CREATE TABLE IF NOT EXISTS document_version_history (
                id SERIAL PRIMARY KEY,
                version_id VARCHAR(36) UNIQUE NOT NULL,
                document_type VARCHAR(20) NOT NULL,
                document_id VARCHAR(36) NOT NULL,
                version_number INTEGER NOT NULL,
                content JSONB NOT NULL,
                created_by INTEGER NOT NULL REFERENCES users(id),
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                
                CONSTRAINT chk_document_type CHECK (document_type IN ('audit_plan', 'evidence_form', 'workpaper', 'audit_report'))
            )
        """)
        
        # 创建索引
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_document_version ON document_version_history(document_type, document_id, version_number)")
        
        logger.info("创建 document_version_history 表成功")
        
        logger.info("工作流重构表迁移完成")
    
    async def down(self):
        """回滚迁移 - 删除所有工作流表"""
        
        # 按照依赖关系逆序删除表
        tables = [
            "document_version_history",
            "report_version_history",
            "report_reviews",
            "audit_reports",
            "workpaper_version_history",
            "workpapers",
            "evidence_version_history",
            "audit_evidence_forms",
            "uploaded_documents",
            "plan_version_history",
            "audit_plans",
            "audit_notifications",
            "audit_projects_workflow"
        ]
        
        for table in tables:
            await self.conn.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
            logger.info(f"删除表 {table} 成功")
        
        logger.info("工作流重构表回滚完成")
