# ADR-001: 服务层依赖注入 (Container Pattern)

**Status**: Accepted  
**Date**: 2026-06-13  
**Authors**: 审计系统架构组

## Context

项目早期直接在各 API 端点中 `from app.services.xxx import Service; svc = Service()` 实例化服务,导致:

- 服务无法被替换(mock / 测试)
- 难以共享单例状态(LLM Manager / Vector Store)
- 全局配置散落,启动顺序耦合

## Decision

引入 `app/core/container.py` 作为依赖注入容器:

- 所有服务在容器中通过工厂方法提供
- 容器使用懒加载:首次访问才创建实例
- 容器提供 `has(name)` / `get(name)` 统一接口

## Consequences

### Positive

- 单元测试可直接替换为 mock
- 服务生命周期统一管理
- 启动配置集中(便于部署)

### Negative

- 新增服务必须先在容器注册(开发摩擦)
- 间接调用,代码栈不直观

## References

- 容器实现: `app/core/container.py`
- 依赖注入模式: `app/api/deps.py` (FastAPI `Depends` 集成)
