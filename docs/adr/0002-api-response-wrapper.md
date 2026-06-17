# ADR-002: 统一 API 响应包装 (api_success / api_error)

**Status**: Accepted  
**Date**: 2026-06-13

## Context

早期 API 端点返回格式不统一,前端需要处理多种返回结构,大量重复 `data.code === 0` 检查代码。

## Decision

统一后端响应格式:

```json
// 成功
{ "code": 0, "message": "ok", "data": { ... }, "meta": { ... } }

// 失败
{ "code": 1001, "message": "参数错误", "data": null }
```

提供 `api_success(data, meta)` / `api_error(code, message, data)` 工具函数。

## Consequences

- 前端 interceptor 可统一解包 `data` 字段
- 全链路 `code` 监控变得可行
- 与 HTTP 状态码职责清晰分离(状态码 = 网络层, code = 业务层)

## Migration

R1-R10 期间逐步将所有 `return {...}` 改为 `return api_success(data={...})`。
