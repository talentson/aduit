# ADR-006: 选择 PostgreSQL 作为主数据库

**Status**: Accepted  
**Date**: 2026-06-23  
**Authors**: 审计系统架构组

## Context

需要选择一个关系型数据库作为审计平台的主数据库。开发阶段使用 SQLite（WAL 模式）已满足需求（参见 ADR-003），但生产环境需要更强的并发能力、更丰富的数据类型和更好的扩展性。候选数据库包括 MySQL、PostgreSQL、SQL Server 等。

## Decision

选择 **PostgreSQL** 作为生产环境主数据库，主要理由：

- **功能丰富**：支持 JSON/JSONB、数组、范围类型、全文搜索等高级数据类型
- **性能优异**：查询优化器成熟，支持多种索引类型（B-tree、Hash、GiST、GIN 等）
- **扩展性强**：支持表分区、逻辑复制、流复制，易于水平/垂直扩展
- **开源免费**：BSD 许可证，无商业使用限制
- **标准兼容**：严格遵循 SQL 标准，迁移成本低

## Consequences

### Positive

- 适合复杂查询场景，审计数据分析和报表生成效率高
- JSONB 类型可灵活存储非结构化审计元数据
- 全文搜索能力减少对 Elasticsearch 的依赖
- 与 SQLAlchemy ORM 良好集成

### Negative

- 运维成本较高，需要专业的 DBA 或运维支持
- 相比 SQLite，部署和配置更复杂
- 部分简单场景可能存在过度设计

## Migration

开发环境继续使用 SQLite（WAL 模式），生产环境通过 SQLAlchemy 抽象层切换至 PostgreSQL，业务代码无需修改。

## References

- PostgreSQL 官方文档: https://www.postgresql.org/docs/
- ADR-003: SQLite WAL 模式 + JSONL 审计日志
- 数据库配置: `app/core/database.py`