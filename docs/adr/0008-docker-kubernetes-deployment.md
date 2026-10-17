# ADR-008: 使用 Docker + Kubernetes 进行容器化部署

**Status**: Accepted  
**Date**: 2026-06-23  
**Authors**: 审计系统架构组

## Context

需要实现标准化部署流程，确保开发、测试、生产环境一致性，并支持弹性扩展。候选方案包括传统虚拟机部署、Docker Compose、Docker + Kubernetes 等。

## Decision

采用 **Docker 容器化 + Kubernetes 编排** 的部署方案，主要理由：

- **环境一致性**：容器封装应用及其依赖，消除"在我机器上能跑"的问题
- **易于扩展**：Kubernetes 支持自动扩缩容、滚动更新、健康检查
- **便于管理**：统一的声明式配置，服务发现、负载均衡内置支持
- **生态完善**：Helm、Prometheus、Grafana 等工具与 Kubernetes 深度集成

## Consequences

### Positive

- 部署标准化，CI/CD 流水线可一键部署到任意环境
- 资源利用率高，容器比虚拟机更轻量
- 故障自愈能力强，Pod 异常自动重启
- 便于微服务拆分和独立部署（如未来需要）

### Negative

- 学习成本较高，团队需掌握 Docker、Kubernetes、Helm 等工具
- 本地开发调试复杂度增加，需要 minikube 或 kind 环境
- 小规模部署时运维开销可能大于收益

## Migration

- 开发环境：Docker Compose 本地运行（参见 `docker-compose.yml`）
- 测试环境：Kubernetes 集群 + Helm Chart 部署
- 生产环境：Kubernetes 集群 + Ingress + TLS + 监控

## References

- Docker 官方文档: https://docs.docker.com/
- Kubernetes 官方文档: https://kubernetes.io/docs/
- 部署配置: `deploy/`、`docker-compose.yml`
- ADR-006: 选择 PostgreSQL 作为主数据库