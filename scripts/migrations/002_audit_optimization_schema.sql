-- PostgreSQL Migration Script for Audit System Optimization
-- This migration adds tables for exception handling, degradation strategies,
-- task management, evidence chain tracking, and enhanced security

-- Enable pgvector extension for vector similarity search
CREATE EXTENSION IF NOT EXISTS vector;

-- 1. Exception Records Table
CREATE TABLE exceptions (
    exception_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    exception_type VARCHAR(100) NOT NULL,
    exception_level VARCHAR(20) NOT NULL CHECK (exception_level IN ('致命', '严重', '一般', '轻微')),
    exception_message TEXT NOT NULL,
    exception_context JSONB NOT NULL,
    service_name VARCHAR(100) NOT NULL,
    occurred_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    resolved_at TIMESTAMP WITH TIME ZONE,
    resolution TEXT,
    
    CONSTRAINT chk_exception_level CHECK (exception_level IN ('致命', '严重', '一般', '轻微'))
);

-- Indexes for exception records
CREATE INDEX idx_exceptions_level ON exceptions(exception_level);
CREATE INDEX idx_exceptions_service ON exceptions(service_name);
CREATE INDEX idx_exceptions_occurred_at ON exceptions(occurred_at);
CREATE INDEX idx_exceptions_type ON exceptions(exception_type);

-- 2. Degradation Strategies Table
CREATE TABLE degradation_strategies (
    strategy_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    service_name VARCHAR(100) NOT NULL,
    degradation_level VARCHAR(20) NOT NULL CHECK (degradation_level IN ('完全功能', '核心功能', '最小功能')),
    trigger_conditions JSONB NOT NULL,
    fallback_actions JSONB NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    
    CONSTRAINT chk_degradation_level CHECK (degradation_level IN ('完全功能', '核心功能', '最小功能'))
);

-- Indexes for degradation strategies
CREATE INDEX idx_degradation_service ON degradation_strategies(service_name);
CREATE INDEX idx_degradation_active ON degradation_strategies(is_active);

-- 3. Task States Table (for checkpoint/resume functionality)
CREATE TABLE task_states (
    task_id UUID PRIMARY KEY,
    task_type VARCHAR(100) NOT NULL,
    task_status VARCHAR(20) NOT NULL CHECK (task_status IN ('待执行', '执行中', '已完成', '失败', '已取消')),
    task_progress DECIMAL(3, 2) NOT NULL DEFAULT 0.0,
    checkpoint_data JSONB,
    priority INTEGER NOT NULL DEFAULT 5,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    started_at TIMESTAMP WITH TIME ZONE,
    completed_at TIMESTAMP WITH TIME ZONE,
    error_message TEXT,
    
    CONSTRAINT chk_task_status CHECK (task_status IN ('待执行', '执行中', '已完成', '失败', '已取消')),
    CONSTRAINT chk_task_progress CHECK (task_progress >= 0.0 AND task_progress <= 1.0),
    CONSTRAINT chk_priority CHECK (priority >= 1 AND priority <= 10)
);

-- Indexes for task states
CREATE INDEX idx_task_status ON task_states(task_status);
CREATE INDEX idx_task_created_at ON task_states(created_at);
CREATE INDEX idx_task_type ON task_states(task_type);

-- 4. Enhanced Evidence Table with Vector Support
CREATE TABLE evidences (
    evidence_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    evidence_type VARCHAR(20) NOT NULL CHECK (evidence_type IN ('文档', '图片', '数据', '日志')),
    evidence_content TEXT NOT NULL,
    source VARCHAR(200) NOT NULL,
    collected_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    collected_by UUID NOT NULL,
    hash_value VARCHAR(64) NOT NULL,
    is_verified BOOLEAN DEFAULT FALSE,
    embedding VECTOR(384),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    
    CONSTRAINT chk_evidence_type CHECK (evidence_type IN ('文档', '图片', '数据', '日志'))
);

-- Indexes for evidences
CREATE INDEX idx_evidence_type ON evidences(evidence_type);
CREATE INDEX idx_evidence_collected_at ON evidences(collected_at);
CREATE INDEX idx_evidence_collected_by ON evidences(collected_by);

-- Vector similarity search index (using IVFFlat for better performance)
CREATE INDEX idx_evidence_embedding ON evidences USING ivfflat (embedding vector_cosine_ops)
    WITH (lists = 100);

-- 5. Evidence Relations Table (for evidence chain tracking)
CREATE TABLE evidence_relations (
    relation_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_evidence_id UUID NOT NULL,
    target_evidence_id UUID NOT NULL,
    relation_type VARCHAR(20) NOT NULL CHECK (relation_type IN ('引用', '推导', '支持', '矛盾')),
    relation_strength DECIMAL(3, 2) NOT NULL,
    description TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    
    FOREIGN KEY (source_evidence_id) REFERENCES evidences(evidence_id) ON DELETE CASCADE,
    FOREIGN KEY (target_evidence_id) REFERENCES evidences(evidence_id) ON DELETE CASCADE,
    
    CONSTRAINT chk_relation_type CHECK (relation_type IN ('引用', '推导', '支持', '矛盾')),
    CONSTRAINT chk_relation_strength CHECK (relation_strength >= 0.0 AND relation_strength <= 1.0)
);

-- Indexes for evidence relations
CREATE INDEX idx_evidence_relation_source ON evidence_relations(source_evidence_id);
CREATE INDEX idx_evidence_relation_target ON evidence_relations(target_evidence_id);
CREATE INDEX idx_evidence_relation_type ON evidence_relations(relation_type);

-- 6. Enhanced Documents Table (for document standardization)
CREATE TABLE audit_documents (
    document_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_type VARCHAR(20) NOT NULL CHECK (document_type IN ('审计报告', '审计底稿', '审计意见书', '审计决定书', '审计移送处理书')),
    template_id UUID NOT NULL,
    content JSONB NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    status VARCHAR(20) NOT NULL CHECK (status IN ('草稿', '待审核', '已审核', '已发布')),
    created_by UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    published_at TIMESTAMP WITH TIME ZONE,
    
    CONSTRAINT chk_document_type CHECK (document_type IN ('审计报告', '审计底稿', '审计意见书', '审计决定书', '审计移送处理书')),
    CONSTRAINT chk_document_status CHECK (status IN ('草稿', '待审核', '已审核', '已发布'))
);

-- Indexes for audit documents
CREATE INDEX idx_document_type ON audit_documents(document_type);
CREATE INDEX idx_document_status ON audit_documents(status);
CREATE INDEX idx_document_created_at ON audit_documents(created_at);
CREATE INDEX idx_document_created_by ON audit_documents(created_by);

-- 7. Document Versions Table (for version history)
CREATE TABLE document_versions (
    version_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL,
    version INTEGER NOT NULL,
    content JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    created_by UUID NOT NULL,
    
    FOREIGN KEY (document_id) REFERENCES audit_documents(document_id) ON DELETE CASCADE,
    UNIQUE (document_id, version)
);

-- Indexes for document versions
CREATE INDEX idx_document_version_doc ON document_versions(document_id);
CREATE INDEX idx_document_version_created ON document_versions(created_at);

-- 8. Enhanced Audit Logs Table (partitioned by month)
CREATE TABLE audit_logs (
    log_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    operation VARCHAR(100) NOT NULL,
    resource_type VARCHAR(100) NOT NULL,
    resource_id VARCHAR(200),
    operation_time TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    ip_address INET NOT NULL,
    user_agent VARCHAR(500),
    request_data JSONB,
    response_data JSONB,
    result VARCHAR(20) NOT NULL CHECK (result IN ('成功', '失败', '拒绝')),
    error_message TEXT,
    
    CONSTRAINT chk_result CHECK (result IN ('成功', '失败', '拒绝'))
) PARTITION BY RANGE (operation_time);

-- Create partitions for audit_logs (current month and next 3 months)
CREATE TABLE audit_logs_2024_03 PARTITION OF audit_logs
    FOR VALUES FROM ('2024-03-01') TO ('2024-04-01');

CREATE TABLE audit_logs_2024_04 PARTITION OF audit_logs
    FOR VALUES FROM ('2024-04-01') TO ('2024-05-01');

CREATE TABLE audit_logs_2024_05 PARTITION OF audit_logs
    FOR VALUES FROM ('2024-05-01') TO ('2024-06-01');

CREATE TABLE audit_logs_2024_06 PARTITION OF audit_logs
    FOR VALUES FROM ('2024-06-01') TO ('2024-07-01');

-- Indexes for audit logs
CREATE INDEX idx_audit_log_user ON audit_logs(user_id);
CREATE INDEX idx_audit_log_operation ON audit_logs(operation);
CREATE INDEX idx_audit_log_resource ON audit_logs(resource_type);
CREATE INDEX idx_audit_log_time ON audit_logs(operation_time);

-- 9. Cache Configuration Table
CREATE TABLE cache_config (
    cache_name VARCHAR(100) PRIMARY KEY,
    cache_level VARCHAR(20) NOT NULL CHECK (cache_level IN ('L1内存', 'L2磁盘', 'L3分布式')),
    max_size INTEGER NOT NULL,
    ttl INTEGER NOT NULL,
    eviction_policy VARCHAR(10) DEFAULT 'LRU' CHECK (eviction_policy IN ('LRU', 'LFU', 'FIFO')),
    is_encrypted BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    
    CONSTRAINT chk_cache_level CHECK (cache_level IN ('L1内存', 'L2磁盘', 'L3分布式')),
    CONSTRAINT chk_eviction_policy CHECK (eviction_policy IN ('LRU', 'LFU', 'FIFO'))
);

-- 10. OCR Tasks Table
CREATE TABLE ocr_tasks (
    ocr_task_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL,
    engine_type VARCHAR(20) NOT NULL CHECK (engine_type IN ('商业', '开源')),
    task_status VARCHAR(20) NOT NULL CHECK (task_status IN ('待处理', '处理中', '已完成', '失败')),
    result_data JSONB,
    accuracy_score DECIMAL(3, 2),
    processing_time INTEGER,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP WITH TIME ZONE,
    
    CONSTRAINT chk_ocr_engine CHECK (engine_type IN ('商业', '开源')),
    CONSTRAINT chk_ocr_status CHECK (task_status IN ('待处理', '处理中', '已完成', '失败')),
    CONSTRAINT chk_accuracy CHECK (accuracy_score >= 0.0 AND accuracy_score <= 1.0)
);

-- Indexes for OCR tasks
CREATE INDEX idx_ocr_document ON ocr_tasks(document_id);
CREATE INDEX idx_ocr_status ON ocr_tasks(task_status);
CREATE INDEX idx_ocr_created ON ocr_tasks(created_at);

-- 11. Enhanced Roles Table
CREATE TABLE roles (
    role_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    role_name VARCHAR(50) NOT NULL UNIQUE,
    description TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 12. Enhanced Permissions Table
CREATE TABLE permissions (
    permission_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    role_id UUID NOT NULL,
    resource_type VARCHAR(100) NOT NULL,
    operation VARCHAR(100) NOT NULL,
    is_allowed BOOLEAN NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    
    FOREIGN KEY (role_id) REFERENCES roles(role_id) ON DELETE CASCADE
);

-- Indexes for permissions
CREATE INDEX idx_permission_role ON permissions(role_id);
CREATE INDEX idx_permission_resource ON permissions(resource_type);

-- 13. Add updated_at triggers for new tables
CREATE TRIGGER update_degradation_strategies_updated_at BEFORE UPDATE ON degradation_strategies
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_task_states_updated_at BEFORE UPDATE ON task_states
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_audit_documents_updated_at BEFORE UPDATE ON audit_documents
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_cache_config_updated_at BEFORE UPDATE ON cache_config
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_permissions_updated_at BEFORE UPDATE ON permissions
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- 14. Insert default roles
INSERT INTO roles (role_name, description) VALUES
    ('审计分析师', '执行审计任务、查看审计结果、管理审计证据'),
    ('审计主管', '审核审计报告、分配审计任务、监督审计进度'),
    ('系统管理员', '配置系统参数、管理用户权限、监控系统健康'),
    ('知识管理员', '维护知识库内容、配置审计规则、优化AI模型');

-- 15. Insert default cache configuration
INSERT INTO cache_config (cache_name, cache_level, max_size, ttl, eviction_policy, is_encrypted) VALUES
    ('knowledge_cache', 'L1内存', 10000, 300, 'LRU', FALSE),
    ('user_session', 'L2磁盘', 50000, 3600, 'LRU', TRUE),
    ('ocr_result', 'L3分布式', 100000, 604800, 'LRU', FALSE),
    ('permission_cache', 'L1内存', 5000, 300, 'LRU', TRUE);

-- 16. Log the migration
INSERT INTO migration_log (migration_name, status) VALUES ('002_audit_optimization_schema', 'success');
