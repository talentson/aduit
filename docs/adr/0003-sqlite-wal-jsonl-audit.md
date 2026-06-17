# ADR-003: SQLite WAL 模式 + JSONL 审计日志

**Status**: Accepted  
**Date**: 2026-06-13

## Context

默认 SQLite 模式下,写操作会阻塞所有读操作,高并发场景下延迟显著上升。审计日志若直接写入数据库,在数据库满时又会引发级联问题。

## Decision

1. **SQLite WAL 模式** (R34): 启用 `PRAGMA journal_mode=WAL`,允许读不阻塞写。
2. **审计日志** (R61-R67): 写入 `logs/audit.log.jsonl` 文件,与业务数据库解耦。
3. 关键 PRAGMA:
   - `synchronous=NORMAL`(数据耐久性略降,性能提升)
   - `busy_timeout=30000`(30s 锁等待)
   - `mmap_size=256MB`(内存映射读取)
   - `temp_store=MEMORY`(临时表入内存)

## Consequences

- 单机并发读性能提升 3-5 倍
- 审计日志可被 `grep` / `jq` / `ELK` 直接消费
- 数据库崩溃时可能丢失最后 1s 的事务(可接受)

## Production

生产环境建议改用 PostgreSQL,WAL 模式不再需要。
