-- ============================================================
-- 审计系统数据库初始化脚本
-- ============================================================
-- 注意: 所有表结构由 Alembic 迁移管理，请勿在此文件中创建表。
--       运行本脚本仅用于启用必要的 PostgreSQL 扩展。
--       数据库表通过运行以下命令创建:
--         alembic upgrade head
-- ============================================================

-- 启用UUID扩展（Alembic 迁移依赖此扩展）
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ============================================================
-- 以下为旧版手动建表语句（已废弃），保留供参考。
-- 实际表结构请参见:
--   app/infrastructure/models.py (ORM 模型定义)
--   alembic/versions/        (Alembic 迁移脚本)
-- ============================================================

-- -- 用户表
-- CREATE TABLE IF NOT EXISTS users (
--     id SERIAL PRIMARY KEY,
--     username VARCHAR(50) UNIQUE NOT NULL,
--     email VARCHAR(100) UNIQUE,
--     password_hash VARCHAR(60) NOT NULL,
--     full_name VARCHAR(100),
--     is_active BOOLEAN DEFAULT TRUE,
--     is_superuser BOOLEAN DEFAULT FALSE,
--     created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
--     updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
-- );

-- -- 审计项目表
-- CREATE TABLE IF NOT EXISTS audit_projects (
--     id SERIAL PRIMARY KEY,
--     name VARCHAR(200) NOT NULL,
--     description TEXT,
--     status VARCHAR(20) DEFAULT 'DRAFT',
--     audit_target VARCHAR(200),
--     audit_period VARCHAR(100),
--     created_by INTEGER REFERENCES users(id),
--     created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
--     updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
-- );

-- -- 审计报告表
-- CREATE TABLE IF NOT EXISTS audit_reports (
--     id SERIAL PRIMARY KEY,
--     project_id INTEGER REFERENCES audit_projects(id),
--     title VARCHAR(200) NOT NULL,
--     content JSONB,
--     status VARCHAR(20) DEFAULT 'DRAFT',
--     created_by INTEGER REFERENCES users(id),
--     created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
--     updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
-- );

-- -- 审计发现问题表
-- CREATE TABLE IF NOT EXISTS audit_issues (
--     id SERIAL PRIMARY KEY,
--     project_id INTEGER REFERENCES audit_projects(id),
--     report_id INTEGER REFERENCES audit_reports(id),
--     title VARCHAR(200) NOT NULL,
--     description TEXT,
--     severity VARCHAR(20) DEFAULT 'MEDIUM',
--     status VARCHAR(20) DEFAULT 'OPEN',
--     created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
--     updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
-- );

-- -- 创建索引
-- CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
-- CREATE INDEX IF NOT EXISTS idx_audit_projects_status ON audit_projects(status);
-- CREATE INDEX IF NOT EXISTS idx_audit_reports_project ON audit_reports(project_id);
-- CREATE INDEX IF NOT EXISTS idx_audit_issues_project ON audit_issues(project_id);
-- CREATE INDEX IF NOT EXISTS idx_audit_issues_severity ON audit_issues(severity);
