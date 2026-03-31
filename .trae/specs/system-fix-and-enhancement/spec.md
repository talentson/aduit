# 系统问题修复与功能完善 - 产品需求文档

## Why
根据用户视角功能测试结果，审计系统存在2个P0紧急问题和12个P1重要问题，导致约46.9%的功能不可用或存在严重缺陷。这些问题严重影响系统的落地应用和用户体验，必须立即修复。同时，部分关键功能（如知识图谱、数据导出）尚未实现，需要在后续阶段完成开发。

## What Changes

### 紧急修复（P0 - 24小时内）
- 修复 AI分析接口 POST /api/v1/ai/analyze 返回500错误
- 实现 AI服务连接优雅降级机制
- 恢复所有AI相关接口的可用性

### 重要修复（P1 - 7天内）
- 修复项目列表/详情接口500错误（数据库查询问题）
- 实现知识图谱完整API端点集合
- 实现仪表盘问题列表与导出接口
- 实现知识库文档上传接口

### 功能完善（第二阶段 - 1个月）
- 完善前端知识图谱可视化
- 优化数据导出功能（支持大数据量）
- 增强全系统错误处理机制
- 优化用户体验和系统性能

## Impact
- **Affected specs**: 影响所有依赖AI服务、知识图谱、仪表盘的功能模块
- **Affected code**:
  - `app/api/v1/endpoints/ai_endpoints.py` - AI接口修复
  - `app/api/v1/endpoints/audit_projects.py` - 项目接口修复
  - `app/api/v1/endpoints/knowledge_graph.py` - 知识图谱API新增
  - `app/api/v1/endpoints/dashboard.py` - 仪表盘接口修复
  - `app/api/v1/endpoints/knowledge_base.py` - 知识库接口修复

## 紧急修复任务（P0）

### Requirement: AI分析接口500错误修复
系统 **必须** 在AI分析接口发生LLM服务错误时，返回友好的错误信息而不是500状态码。

#### Scenario: LLM服务正常
- **WHEN** 用户调用 POST /api/v1/ai/analyze 且LLM服务可用
- **THEN** 返回分析结果，响应时间<3秒

#### Scenario: LLM服务连接失败
- **WHEN** 用户调用 POST /api/v1/ai/analyze 但LLM服务不可用
- **THEN** 返回200状态码和降级响应，包含错误说明和替代建议
- **AND** 记录详细错误日志（请求参数、错误堆栈、服务状态）

#### Scenario: LLM服务超时
- **WHEN** 用户调用 POST /api/v1/ai/analyze 且LLM服务响应超时
- **THEN** 返回200状态码和超时提示，响应时间不超过10秒

### Requirement: AI服务接口404修复
系统 **必须** 提供所有AI相关接口的正确路由定义。

#### Scenario: 检查所有AI接口路由
- **WHEN** 系统启动时
- **THEN** 所有配置的AI接口路由（/ai/analyze, /ai/chat, /ai/suggestions, /ai/models）都应正确注册
- **AND** 不存在的功能接口应返回404而非500

## 重要修复任务（P1）

### Requirement: 项目列表/详情接口500错误修复
系统 **必须** 修复项目列表和详情接口的数据库查询问题。

#### Scenario: 项目列表查询
- **WHEN** 用户调用 GET /api/v1/audit/projects
- **THEN** 返回项目列表，响应时间<200ms
- **AND** 如果数据库错误，返回友好错误信息而非500

#### Scenario: 项目详情查询
- **WHEN** 用户调用 GET /api/v1/audit/projects/{id}
- **THEN** 返回项目详情，响应时间<200ms
- **AND** 如果项目不存在，返回404

### Requirement: 知识图谱API完整实现
系统 **必须** 提供完整的知识图谱RESTful API端点。

#### Scenario: 获取图谱数据
- **WHEN** 用户调用 GET /api/v1/graph
- **THEN** 返回图谱节点和边的完整数据

#### Scenario: 获取节点详情
- **WHEN** 用户调用 GET /api/v1/graph/nodes/{id}
- **THEN** 返回节点详细信息及关联关系

#### Scenario: 创建图谱节点
- **WHEN** 用户调用 POST /api/v1/graph/nodes
- **THEN** 创建新节点并返回节点ID

#### Scenario: 更新图谱节点
- **WHEN** 用户调用 PUT /api/v1/graph/nodes/{id}
- **THEN** 更新节点信息并返回成功响应

#### Scenario: 删除图谱节点
- **WHEN** 用户调用 DELETE /api/v1/graph/nodes/{id}
- **THEN** 删除节点及其关联边

#### Scenario: 图谱搜索
- **WHEN** 用户调用 GET /api/v1/graph/search?q=关键词
- **THEN** 返回匹配的节点列表

#### Scenario: 图谱统计
- **WHEN** 用户调用 GET /api/v1/graph/stats
- **THEN** 返回节点数量、边数量等统计信息

### Requirement: 仪表盘问题列表与导出接口
系统 **必须** 提供仪表盘问题列表查询和数据导出功能。

#### Scenario: 问题列表查询
- **WHEN** 用户调用 GET /api/v1/dashboard/issues
- **THEN** 返回分页的问题列表，支持筛选条件

#### Scenario: 数据导出
- **WHEN** 用户调用 POST /api/v1/dashboard/export
- **THEN** 返回导出的文件（CSV/Excel格式）

#### Scenario: 导出进度查询
- **WHEN** 用户调用 GET /api/v1/dashboard/export/{task_id}/status
- **THEN** 返回导出任务进度

### Requirement: 知识库文档上传接口
系统 **必须** 提供文档上传功能。

#### Scenario: 文档上传
- **WHEN** 用户调用 POST /api/v1/knowledge/upload 上传文件
- **THEN** 文件保存成功，返回文档ID和元数据
- **AND** 支持格式：PDF、DOCX、TXT（最大200MB）

#### Scenario: 上传进度
- **WHEN** 文件上传中
- **THEN** 返回上传进度百分比

#### Scenario: 上传失败
- **WHEN** 文件格式不支持或大小超限
- **THEN** 返回友好错误提示

## 功能完善任务（第二阶段）

### Requirement: 前端知识图谱可视化
系统 **应该** 提供交互式知识图谱前端界面。

### Requirement: 大数据量导出优化
系统 **应该** 支持10万+记录的异步导出。

### Requirement: 全系统错误处理优化
系统 **应该** 提供统一的错误处理和友好提示。

### Requirement: 用户体验优化
系统 **应该** 改善加载状态、操作反馈和引导提示。

## 非功能需求

### NFR-Performance: 性能要求
- AI分析接口响应时间 < 3秒（正常），< 10秒（超时）
- 项目列表/详情响应时间 < 200ms
- 知识图谱接口响应时间 < 500ms
- 导出接口支持10万+记录

### NFR-Reliability: 可靠性要求
- AI服务降级成功率 > 99%
- 数据库查询错误友好提示率 100%
- API错误日志完整性 > 99%

### NFR-Maintainability: 可维护性要求
- 所有新增接口必须有文档
- 所有修复必须有测试用例
- 错误日志包含足够调试信息

## 约束
- 不修改系统核心业务逻辑
- 不改变现有正常功能的行为
- 保持API接口向后兼容
- 修复不影响已有数据的完整性

## 假设
- Ollama服务可通过localhost:11434访问
- 数据库为SQLite，文件位于项目目录
- 前端静态文件由后端/static路径提供

## 验收标准

### AC-P0-1: AI分析接口修复
- POST /api/v1/ai/analyze 返回200状态码
- LLM服务异常时返回友好降级响应
- 错误日志包含完整上下文

### AC-P0-2: AI接口可用性
- 所有AI相关接口路由正确注册
- 404接口已修复或已实现

### AC-P1-1: 项目接口修复
- GET /api/v1/audit/projects 返回200
- GET /api/v1/audit/projects/{id} 返回200或404

### AC-P1-2: 知识图谱API
- 6个图谱接口全部实现并通过测试

### AC-P1-3: 仪表盘接口
- 问题列表接口返回分页数据
- 导出接口支持CSV/Excel格式

### AC-P1-4: 知识库上传
- 文件上传成功并返回文档ID
- 格式和大小验证生效

## 交付物
1. 问题修复报告（含问题描述、分析、解决方案、测试结果）
2. API文档（新增和修改接口的详细说明）
3. 系统架构调整说明
4. 测试计划和测试用例
5. 部署指南
6. 后续优化建议
