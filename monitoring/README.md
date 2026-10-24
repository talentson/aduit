# 审计系统监控部署指南

本目录包含审计系统的性能监控基础设施，基于 Prometheus 和 Grafana 构建。

## 架构概述

```
┌─────────────────┐      ┌─────────────────┐      ┌─────────────────┐
│   审计系统 API  │─────>│   Prometheus    │─────>│     Grafana     │
│   (port 8000)   │      │   (port 9090)   │      │   (port 3000)   │
│   /metrics      │      │   指标存储      │      │   可视化仪表板  │
└─────────────────┘      └─────────────────┘      └─────────────────┘
```

## 组件说明

### 1. Prometheus 指标收集

**位置**: `app/observability/prometheus_metrics.py`

**收集的指标**:

- **HTTP 请求指标**
  - `http_requests_total` - HTTP 请求总数 (Counter)
  - `http_request_duration_seconds` - HTTP 请求延迟 (Histogram)

- **数据库指标**
  - `db_query_duration_seconds` - 数据库查询延迟 (Histogram)
  - `db_connection_errors_total` - 数据库连接错误总数 (Counter)
  - `db_pool_size` - 数据库连接池大小 (Gauge)
  - `db_pool_checked_out` - 已借出的连接数 (Gauge)

- **缓存指标**
  - `cache_hits_total` - 缓存命中总数 (Counter)
  - `cache_misses_total` - 缓存未命中总数 (Counter)
  - `cache_hit_rate` - 缓存命中率 (Gauge)

- **业务指标**
  - `audit_projects_created_total` - 审计项目创建总数 (Counter)
  - `knowledge_items_searched_total` - 知识库搜索总数 (Counter)
  - `reports_generated_total` - 报告生成总数 (Counter)

- **LLM 指标**
  - `llm_request_total` - LLM 请求总数 (Counter)
  - `llm_request_duration_seconds` - LLM 请求延迟 (Histogram)

- **系统指标**
  - `process_start_time_seconds` - 进程启动时间 (Gauge)

**集成方式**:

- `PerformanceMiddleware` 自动记录所有 HTTP 请求指标
- 业务代码可调用辅助函数记录特定指标：
  ```python
  from app.observability.prometheus_metrics import (
      record_http_request,
      record_db_query,
      record_cache_hit,
      record_cache_miss,
      record_llm_request,
  )
  ```

### 2. Grafana 仪表板

**位置**: `monitoring/grafana/dashboards/audit-system.json`

**包含的面板**:

1. **HTTP 请求概览**
   - HTTP 请求率 (按状态码分组)
   - HTTP 请求延迟 (P50/P90/P99)
   - 5xx 错误率 (仪表盘)
   - 当前 QPS (统计)
   - P95 延迟 (统计)

2. **数据库性能**
   - 数据库查询 QPS
   - 数据库查询延迟 (P50/P95)

3. **缓存性能**
   - 缓存命中率 (仪表盘)
   - 缓存命中/未命中趋势

4. **业务指标**
   - 业务操作速率 (项目创建、知识库搜索、报告生成)

5. **LLM 性能**
   - LLM 调用率 (按提供商和状态)
   - LLM 调用延迟 (P50/P95)

6. **系统资源**
   - CPU 使用率
   - 内存使用率

### 3. 告警规则

**位置**: `monitoring/alert_rules.yml`

**告警组**:

- `audit_infrastructure` - 基础设施告警
  - ServiceDown - 服务宕机
  - HighErrorRate - 高错误率
  - HighMemoryUsage - 高内存使用
  - HighDiskUsage - 高磁盘使用
  - HighCPUUsage - 高 CPU 使用

- `audit_database` - 数据库告警
  - DatabaseConnectionPoolHighUsage - 连接池使用率高
  - DatabaseConnectionPoolExhausted - 连接池耗尽
  - DatabaseSlowQueryRate - 慢查询率
  - DatabaseConnectionErrors - 连接错误

- `audit_api_performance` - API 性能告警
  - APIResponseTimeP95High - P95 响应时间高
  - APIResponseTimeP99Critical - P99 响应时间严重
  - APIHighErrorRate - API 高错误率

- `audit_cache` - 缓存告警
  - CacheHitRateLow - 缓存命中率低
  - CacheHitRateCritical - 缓存命中率严重低

- `audit_business` - 业务告警
  - HighAnalysisFailureRate - 分析失败率高
  - KnowledgeSearchLatencyHigh - 知识库搜索延迟高

## 部署步骤

### 前置条件

1. 确保审计系统主服务已启动：
   ```bash
   docker-compose up -d api
   ```

2. 确保 Docker 网络 `audit_audit-net` 已创建：
   ```bash
   docker network create audit_audit-net
   ```

### 启动监控服务

```bash
cd monitoring
docker-compose up -d
```

### 验证服务状态

1. **检查 Prometheus**:
   ```bash
   curl http://localhost:9090/-/healthy
   ```
   应返回 `Prometheus Server is Healthy.`

2. **检查 Grafana**:
   ```bash
   curl http://localhost:3000/api/health
   ```
   应返回 `{"commit":"...","database":"ok","version":"10.4.0"}`

3. **检查指标抓取**:
   - 访问 http://localhost:9090/targets
   - 确认 `audit-backend` 任务状态为 `UP`

### 访问 Grafana

1. 打开浏览器访问: http://localhost:3000
2. 使用管理员账户登录:
   - 用户名: `admin`
   - 口令: 由 `GRAFANA_ADMIN_PASSWORD` 环境变量给出（compose 里不再写死；本手册不贴值）
3. 首次登录会要求修改密码
4. 仪表板已自动加载，位于首页

### 查看仪表板

1. 点击左侧菜单 "Dashboards" -> "Browse"
2. 选择 "审计系统性能监控" 仪表板
3. 或直接访问: http://localhost:3000/d/audit-system-performance

## 配置说明

### Prometheus 配置

**文件**: `monitoring/prometheus/prometheus.yml`

```yaml
scrape_configs:
  - job_name: 'audit-backend'
    metrics_path: '/metrics'
    scrape_interval: 10s
    static_configs:
      - targets: ['api:8000']
```

- 抓取间隔: 10 秒
- 指标路径: `/metrics`
- 目标: 审计系统 API 服务

### Grafana 配置

**数据源**: `monitoring/grafana/provisioning/datasources/prometheus.yml`
- 自动配置 Prometheus 数据源
- URL: `http://prometheus:9090`

**仪表板**: `monitoring/grafana/provisioning/dashboards.yml`
- 自动加载 `/var/lib/grafana/dashboards` 目录下的仪表板
- 更新间隔: 10 秒

### 数据保留

- Prometheus: 30 天 (`--storage.tsdb.retention.time=30d`)
- Grafana: 持久化存储 (`grafana_data` volume)

## 常用操作

### 重启监控服务

```bash
cd monitoring
docker-compose restart
```

### 停止监控服务

```bash
cd monitoring
docker-compose down
```

### 清除监控数据

```bash
cd monitoring
docker-compose down -v
docker-compose up -d
```

### 查看 Prometheus 日志

```bash
docker logs audit-prometheus
```

### 查看 Grafana 日志

```bash
docker logs audit-grafana
```

### 手动触发配置重载

```bash
curl -X POST http://localhost:9090/-/reload
```

## 故障排查

### 问题 1: Prometheus 无法抓取指标

**症状**: http://localhost:9090/targets 显示 `audit-backend` 状态为 `DOWN`

**排查步骤**:

1. 检查审计系统是否运行:
   ```bash
   docker ps | grep audit-api
   ```

2. 检查指标端点是否可访问:
   ```bash
   curl http://localhost:8000/metrics
   ```

3. 检查网络连通性:
   ```bash
   docker exec audit-prometheus wget http://api:8000/metrics
   ```

4. 检查 Prometheus 日志:
   ```bash
   docker logs audit-prometheus | grep error
   ```

### 问题 2: Grafana 无法显示数据

**症状**: 仪表板显示 "No data"

**排查步骤**:

1. 检查 Prometheus 是否有数据:
   ```bash
   curl 'http://localhost:9090/api/v1/query?query=up'
   ```

2. 检查 Grafana 数据源配置:
   - 访问 http://localhost:3000/connections/datasources
   - 点击 "Test & Save" 按钮

3. 检查仪表板时间范围:
   - 确保时间范围不是空的 (默认: 最近 1 小时)

### 问题 3: 告警未触发

**症状**: 满足告警条件但未收到通知

**排查步骤**:

1. 检查告警规则是否加载:
   ```bash
   curl http://localhost:9090/api/v1/rules
   ```

2. 检查 Alertmanager 配置 (如果已配置)

3. 查看 Prometheus 告警页面:
   - 访问 http://localhost:9090/alerts

## 自定义仪表板

### 添加新面板

1. 在 Grafana 中打开仪表板
2. 点击 "Add panel" 按钮
3. 选择可视化类型 (Graph, Stat, Gauge 等)
4. 编写 PromQL 查询
5. 配置面板选项
6. 点击 "Apply" 保存

### 常用 PromQL 查询

```promql
# HTTP 请求率
sum(rate(http_requests_total[5m]))

# HTTP 错误率
sum(rate(http_requests_total{status=~"5.."}[5m])) / sum(rate(http_requests_total[5m]))

# P95 延迟
histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket[5m])) by (le))

# 缓存命中率
cache_hit_rate

# 数据库 QPS
sum(rate(db_query_duration_seconds_count[5m]))

# LLM 调用失败率
sum(rate(llm_request_total{status="error"}[5m])) / sum(rate(llm_request_total[5m]))
```

## 性能优化建议

### Prometheus

1. **调整抓取间隔**: 如果指标变化不频繁，可将 `scrape_interval` 增加到 30s
2. **配置数据保留**: 根据磁盘空间调整 `--storage.tsdb.retention.time`
3. **使用 Recording Rules**: 对复杂查询创建录制规则，提高查询性能

### Grafana

1. **调整刷新间隔**: 默认 10s，可根据需要调整为 30s 或 1m
2. **使用变量**: 创建模板变量，方便切换不同实例/环境
3. **优化查询**: 避免在仪表板中使用过于复杂的 PromQL 查询

## 安全建议

1. **修改默认密码**: 首次登录后立即修改 Grafana 管理员密码
2. **网络隔离**: 监控服务仅在内网访问，不暴露到公网
3. **启用认证**: 生产环境建议启用 Grafana 的 LDAP/OAuth 认证
4. **定期备份**: 定期备份 Grafana 数据 (`grafana_data` volume)

## 扩展阅读

- [Prometheus 文档](https://prometheus.io/docs/)
- [Grafana 文档](https://grafana.com/docs/)
- [PromQL 教程](https://prometheus.io/docs/prometheus/latest/querying/basics/)
- [审计系统可观测性设计](../docs/OBSERVABILITY.md)

## 技术支持

如有问题，请联系:
- 技术支持团队
- 查看项目文档: `../docs/`
