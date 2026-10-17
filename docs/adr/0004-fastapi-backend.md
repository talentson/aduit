# ADR-004: 选择 FastAPI 作为后端框架

**Status**: Accepted  
**Date**: 2026-06-23  
**Authors**: 审计系统架构组

## Context

需要选择一个现代 Python Web 框架来构建审计平台后端服务。候选框架包括 Django、Flask、FastAPI 等。核心考量因素包括异步支持能力、API 文档自动生成、类型安全、开发效率以及社区生态。

## Decision

选择 **FastAPI** 作为后端框架，主要理由：

- **异步支持**：基于 ASGI，原生支持 `async/await`，适合高并发 I/O 密集型场景
- **自动文档**：内置 Swagger UI 和 ReDoc，自动生成 API 文档，减少维护成本
- **类型安全**：基于 Pydantic 和 Python 类型提示，请求/响应数据自动校验
- **现代化**：采用最新的 Python 特性（3.7+），代码简洁优雅
- **社区活跃**：Star 数持续增长，生态丰富，第三方中间件支持完善

## Consequences

### Positive

- 开发效率高，自动校验减少大量样板代码
- 类型提示带来更好的 IDE 支持和代码可维护性
- 性能接近 Node.js/Go 水平（基于 Starlette）
- 与现有依赖注入容器（`app/core/container.py`）良好集成

### Negative

- 学习曲线较陡，团队成员需熟悉异步编程和类型提示
- 相比 Django，ORM、Admin 等内置功能较少，需依赖第三方库
- 生态成熟度不及 Flask/Django，部分场景缺乏现成方案

## References

- FastAPI 官方文档: https://fastapi.tiangolo.com/
- 项目后端入口: `app/main.py`
- 依赖注入集成: `app/api/deps.py`