# 架构决策记录 (ADR) 索引

本目录包含审计系统的架构决策记录（Architecture Decision Records），记录重要的技术选型和架构设计决策，便于团队成员理解和知识共享。

## 什么是 ADR？

架构决策记录（ADR）是一种轻量级文档格式，用于记录项目中重要的架构决策及其背景和后果。每个 ADR 包含：

- **Context（背景）**：决策面临的问题和约束
- **Decision（决策）**：做出的选择
- **Consequences（后果）**：决策带来的正面和负面影响

## ADR 列表

### 现有决策

| 编号 | 标题 | 状态 | 日期 |
|------|------|------|------|
| [ADR-001](0001-container-di.md) | 服务层依赖注入 (Container Pattern) | ✅ Accepted | 2026-06-13 |
| [ADR-002](0002-api-response-wrapper.md) | 统一 API 响应包装 (api_success / api_error) | ✅ Accepted | 2026-06-13 |
| [ADR-003](0003-sqlite-wal-jsonl-audit.md) | SQLite WAL 模式 + JSONL 审计日志 | ✅ Accepted | 2026-06-13 |

### 新增决策

| 编号 | 标题 | 状态 | 日期 |
|------|------|------|------|
| [ADR-004](0004-fastapi-backend.md) | 选择 FastAPI 作为后端框架 | ✅ Accepted | 2026-06-23 |
| [ADR-005](0005-react-typescript-frontend.md) | 选择 React + TypeScript 作为前端技术栈 | ✅ Accepted | 2026-06-23 |
| [ADR-006](0006-postgresql-database.md) | 选择 PostgreSQL 作为主数据库 | ✅ Accepted | 2026-06-23 |
| [ADR-007](0007-layered-architecture.md) | 采用分层架构设计 | ✅ Accepted | 2026-06-23 |
| [ADR-008](0008-docker-kubernetes-deployment.md) | 使用 Docker + Kubernetes 进行容器化部署 | ✅ Accepted | 2026-06-23 |

## 决策概览

### 技术栈选型

- **后端框架**：FastAPI（ADR-004）
  - 异步支持、自动文档、类型安全
  - 开发效率高，学习曲线较陡

- **前端技术栈**：React + TypeScript（ADR-005）
  - 生态丰富、类型安全、组件化
  - 开发体验好，学习成本较高

- **数据库**：PostgreSQL（ADR-006）
  - 功能丰富、性能优异、扩展性强
  - 适合复杂查询，运维成本较高

### 架构设计

- **分层架构**：路由层 → 服务层 → 基础设施层 → 核心工具层（ADR-007）
  - 职责分离、易于测试、便于维护
  - 代码组织清晰，初期开发成本略高

- **依赖注入**：Container Pattern（ADR-001）
  - 服务可替换、生命周期统一管理
  - 新增服务需注册，间接调用

### 部署方案

- **容器化部署**：Docker + Kubernetes（ADR-008）
  - 环境一致性、易于扩展、便于管理
  - 部署标准化，学习成本较高

### 开发规范

- **API 响应格式**：统一包装（ADR-002）
  - 前端 interceptor 统一解包
  - 全链路监控可行

- **审计日志**：SQLite WAL + JSONL（ADR-003）
  - 并发读性能提升 3-5 倍
  - 审计日志可被多种工具消费

## 如何编写 ADR？

创建新的 ADR 时，请遵循以下模板：

```markdown
# ADR-XXX: 标题

**Status**: Proposed | Accepted | Deprecated | Superseded  
**Date**: YYYY-MM-DD  
**Authors**: 作者名称

## Context

描述决策面临的问题和约束条件。

## Decision

描述做出的决策。

## Consequences

### Positive

- 正面影响 1
- 正面影响 2

### Negative

- 负面影响 1
- 负面影响 2

## References

- 相关文档链接
```

## ADR 状态说明

- **Proposed**：提议中，尚未达成共识
- **Accepted**：已接受，团队达成共识
- **Deprecated**：已废弃，不再适用
- **Superseded**：已被新 ADR 取代

## 维护说明

- 新成员应阅读所有 Accepted 状态的 ADR，了解系统架构
- 重大架构变更必须先提出 ADR，经团队讨论后实施
- ADR 一旦 Accepted，不应修改，如需变更应创建新 ADR 并标记旧 ADR 为 Superseded
