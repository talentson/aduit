# 审计系统综合分析报告

## 1. 前端版本同步状态

**当前版本**: 5.1.0
**版本管理**: app/core/version.py

### 前端页面清单 (16个模板)
- index.html - 主页面
- optimized_index.html - 优化版主页
- complete_index.html - 完整版主页
- main_index.html - 主索引页
- audit_system.html - 审计系统页
- dashboard.html - 仪表盘
- analytics_dashboard.html - 分析仪表盘
- knowledge.html - 知识库
- knowledge_management.html - 知识管理
- knowledge_management_enhanced.html - 增强版知识管理
- knowledge_graph.html - 知识图谱
- bid_review.html - 招标评审
- report_manager.html - 报告管理
- test.html - 测试页
- css_test.html - CSS测试页
- sections/audit.html - 审计部分

### 版本一致性检查结果
⚠️ 存在多个主页模板 (index.html, optimized_index.html, complete_index.html, main_index.html)
⚠️ 需要确认哪个是最新版本并统一使用

## 2. API端点统计

**总API端点数**: 200+

### 主要功能模块与API映射

#### 认证模块 (10个端点)
- /api/v1/auth/login
- /api/v1/auth/register
- /api/v1/auth/logout
- /api/v1/auth/refresh
- /api/v1/auth/me
- /api/v1/auth/change-password
- /api/v1/auth/mfa/* (5个MFA端点)

#### AI分析模块 (15+端点)
- /ai/analyze, /ai/summary, /ai/keywords
- /ai/risk_score, /ai/sentiment_analysis
- /ai/entity_extraction, /ai/similarity
- /api/v1/ai/analyze, /api/v1/ai/chat
- /auditwen/* (审计文API)

#### 知识库模块 (10+端点)
- /api/v1/knowledge/*
- /knowledge-graph
- /hybrid/search
- /search, /search/cases, /search/regulations

#### 审计分析模块 (10+端点)
- /audit/analyze, /audit/match-rules
- /api/v1/audit/*
- /api/v1/enhanced-audit/*

#### 文档处理模块 (10+端点)
- /document/parse, /document/parse/batch
- /api/v1/document/*
- /generate-document, /generate-report

#### 银行流水模块 (8个端点)
- /bank-flow/analyze, /bank-flow/import
- /bank-flow/visualization, /bank-flow/report

#### 招标评审模块 (10+端点)
- /bid-review, /bid-review/full-review
- /bid-review/collusion-detection

#### 数据采集模块 (8+端点)
- /api/data_collection/*
- /api/v1/data-collection/*

#### 仪表盘模块 (15+端点)
- /api/v1/dashboard/*

#### 深度学习模块 (10+端点)
- /dl/* (模型训练、检测、反馈)

## 3. 用户体验问题清单

待测试和记录...

## 4. AI/LLM集成状态

### 当前配置
- Ollama服务: 运行中 (6个模型)
- 嵌入模型: qwen3-embedding:latest (Ollama)
- CrossEncoder: ms-marco-MiniLM-L-12-v2 (本地)
- LLM提供商: OpenAI, Ollama, DeepSeek, Moonshot, Baidu, Alibaba

### 待优化项
- 知识库与LLM的交互流程
- 向量检索与重排序的协同
- 多模型调度和降级策略
