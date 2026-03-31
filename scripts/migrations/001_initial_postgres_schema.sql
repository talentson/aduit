-- PostgreSQL Migration Script for Audit System
-- Initial schema migration from SQLite to PostgreSQL

-- 1. Create tables
CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    email VARCHAR(255) NOT NULL UNIQUE,
    hashed_password VARCHAR(255) NOT NULL,
    full_name VARCHAR(100),
    role VARCHAR(7) CHECK (role IN ('admin', 'auditor', 'viewer')),
    is_active BOOLEAN DEFAULT TRUE,
    is_superuser BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    last_login TIMESTAMP WITH TIME ZONE
);

CREATE TABLE regulations (
    id SERIAL PRIMARY KEY,
    regulation_id VARCHAR(36) NOT NULL UNIQUE,
    title VARCHAR(500) NOT NULL,
    code VARCHAR(100),
    category VARCHAR(100),
    content TEXT,
    source VARCHAR(255),
    effective_date TIMESTAMP WITH TIME ZONE,
    issued_date TIMESTAMP WITH TIME ZONE,
    keywords JSONB,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE audit_rules (
    id SERIAL PRIMARY KEY,
    rule_id VARCHAR(36) NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,
    code VARCHAR(50),
    description TEXT,
    category VARCHAR(100),
    severity VARCHAR(8) CHECK (severity IN ('重大', '重要', '一般')),
    detection_pattern TEXT,
    keywords JSONB,
    model_config JSONB,
    related_regulations JSONB,
    is_active BOOLEAN DEFAULT TRUE,
    version VARCHAR(20) DEFAULT '1.0',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE audit_projects (
    id SERIAL PRIMARY KEY,
    project_id VARCHAR(36) NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    authority VARCHAR(255),
    target VARCHAR(255),
    period_start TIMESTAMP WITH TIME ZONE,
    period_end TIMESTAMP WITH TIME ZONE,
    status VARCHAR(11) CHECK (status IN ('planning', 'in_progress', 'reviewing', 'completed', 'archived')),
    extra_data JSONB,
    created_by INTEGER REFERENCES users(id),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE audit_records (
    id SERIAL PRIMARY KEY,
    record_id VARCHAR(36) NOT NULL UNIQUE,
    project_id INTEGER REFERENCES audit_projects(id),
    auditor_id INTEGER REFERENCES users(id),
    issue_code VARCHAR(50),
    category VARCHAR(100),
    title VARCHAR(500) NOT NULL,
    description TEXT,
    severity VARCHAR(8) CHECK (severity IN ('重大', '重要', '一般')),
    evidence_files JSONB,
    evidence_content TEXT,
    violated_regulations JSONB,
    suggestions TEXT,
    is_resolved BOOLEAN DEFAULT FALSE,
    resolved_at TIMESTAMP WITH TIME ZONE,
    notes TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE documents (
    id SERIAL PRIMARY KEY,
    document_id VARCHAR(36) NOT NULL UNIQUE,
    project_id INTEGER REFERENCES audit_projects(id),
    file_name VARCHAR(255),
    original_name VARCHAR(255) NOT NULL,
    file_type VARCHAR(50),
    file_size INTEGER,
    file_path VARCHAR(500),
    extracted_text TEXT,
    ocr_confidence INTEGER,
    is_processed BOOLEAN DEFAULT FALSE,
    processing_error TEXT,
    extra_data JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE bank_transactions (
    id SERIAL PRIMARY KEY,
    transaction_id VARCHAR(36) NOT NULL UNIQUE,
    project_id INTEGER REFERENCES audit_projects(id),
    date TIMESTAMP WITH TIME ZONE,
    description VARCHAR(500),
    amount NUMERIC,
    balance NUMERIC,
    transaction_type VARCHAR(50),
    counterparty VARCHAR(255),
    is_anomaly BOOLEAN DEFAULT FALSE,
    anomaly_type VARCHAR(100),
    risk_score INTEGER CHECK (risk_score >= 0 AND risk_score <= 100),
    extra_data JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE audit_evidence (
    id SERIAL PRIMARY KEY,
    evidence_id VARCHAR(36) NOT NULL UNIQUE,
    record_id INTEGER REFERENCES audit_records(id),
    evidence_type VARCHAR(50),
    title VARCHAR(255),
    content TEXT,
    source_file VARCHAR(500),
    page_number INTEGER,
    paragraph VARCHAR(100),
    file_name VARCHAR(255),
    file_type VARCHAR(50),
    file_size INTEGER,
    file_path VARCHAR(500),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE system_logs (
    id SERIAL PRIMARY KEY,
    level VARCHAR(20),
    message TEXT NOT NULL,
    module VARCHAR(100),
    function VARCHAR(100),
    line_number INTEGER,
    user_id INTEGER REFERENCES users(id),
    request_path VARCHAR(500),
    ip_address VARCHAR(50),
    user_agent VARCHAR(500),
    extra JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 2. Create indexes for performance
CREATE INDEX idx_users_username ON users(username);
CREATE INDEX idx_users_email ON users(email);
CREATE INDEX idx_regulations_regulation_id ON regulations(regulation_id);
CREATE INDEX idx_audit_rules_rule_id ON audit_rules(rule_id);
CREATE INDEX idx_audit_projects_project_id ON audit_projects(project_id);
CREATE INDEX idx_audit_records_record_id ON audit_records(record_id);
CREATE INDEX idx_audit_records_project_id ON audit_records(project_id);
CREATE INDEX idx_documents_document_id ON documents(document_id);
CREATE INDEX idx_documents_project_id ON documents(project_id);
CREATE INDEX idx_bank_transactions_transaction_id ON bank_transactions(transaction_id);
CREATE INDEX idx_bank_transactions_project_id ON bank_transactions(project_id);
CREATE INDEX idx_bank_transactions_date ON bank_transactions(date);
CREATE INDEX idx_audit_evidence_evidence_id ON audit_evidence(evidence_id);
CREATE INDEX idx_audit_evidence_record_id ON audit_evidence(record_id);
CREATE INDEX idx_system_logs_created_at ON system_logs(created_at);
CREATE INDEX idx_system_logs_level ON system_logs(level);

-- 3. Create search indexes for text columns
CREATE INDEX idx_regulations_title ON regulations USING gin(to_tsvector('chinese', title));
CREATE INDEX idx_regulations_content ON regulations USING gin(to_tsvector('chinese', content));
CREATE INDEX idx_audit_rules_name ON audit_rules USING gin(to_tsvector('chinese', name));
CREATE INDEX idx_audit_records_title ON audit_records USING gin(to_tsvector('chinese', title));
CREATE INDEX idx_documents_extracted_text ON documents USING gin(to_tsvector('chinese', extracted_text));

-- 4. Add audit trail triggers for updated_at
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_users_updated_at BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_regulations_updated_at BEFORE UPDATE ON regulations
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_audit_rules_updated_at BEFORE UPDATE ON audit_rules
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_audit_projects_updated_at BEFORE UPDATE ON audit_projects
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_audit_records_updated_at BEFORE UPDATE ON audit_records
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_documents_updated_at BEFORE UPDATE ON documents
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- 5. Create AI Learning Tables for PostgreSQL (Phase 2 enhancement)
CREATE TABLE ai_learning_patterns (
    id SERIAL PRIMARY KEY,
    pattern_id VARCHAR(64) UNIQUE NOT NULL,
    category VARCHAR(100) NOT NULL,
    pattern_text VARCHAR(500) NOT NULL,
    confidence FLOAT DEFAULT 0.5,
    occurrences INTEGER DEFAULT 1,
    last_detected TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    related_rules JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE ai_training_data (
    id SERIAL PRIMARY KEY,
    audit_id VARCHAR(36),
    project_name VARCHAR(255),
    audit_target VARCHAR(255),
    audit_period VARCHAR(50),
    issues JSONB,
    timestamp TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    metadata JSONB
);

CREATE TABLE ai_model_metadata (
    id SERIAL PRIMARY KEY,
    model_version VARCHAR(50) NOT NULL,
    model_type VARCHAR(50),
    timestamp TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    samples INTEGER,
    categories JSONB,
    model_files JSONB,
    accuracy FLOAT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 6. Create migration log table
CREATE TABLE migration_log (
    id SERIAL PRIMARY KEY,
    migration_name VARCHAR(255) NOT NULL,
    applied_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    status VARCHAR(20) CHECK (status IN ('success', 'failed')),
    error_message TEXT
);

-- 7. Insert initial admin user (password: admin123)
INSERT INTO users (username, email, hashed_password, full_name, role, is_active, is_superuser)
VALUES ('admin', 'admin@audit.system', '$2b$12$EixZaYVK1fsbw1ZfbX3OXePaWxn96p36WQoeG6Lruj3vjPGga31lW', 'System Administrator', 'admin', TRUE, TRUE);

-- Log the migration
INSERT INTO migration_log (migration_name, status) VALUES ('001_initial_postgres_schema', 'success');