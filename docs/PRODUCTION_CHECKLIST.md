# 生产部署检查清单 (R140)

## 部署前

### 配置
- [ ] `SECRET_KEY` 已生成强随机(>= 32 字节)
- [ ] `DATABASE_URL` 指向生产数据库(推荐 Postgres)
- [ ] `LLM_PROVIDER` + `OPENAI_API_KEY` 已配置
- [ ] `CORS_ORIGINS` 限制为生产域名
- [ ] `RATE_LIMIT_REQUESTS` 根据业务调整
- [ ] `LOAD_TEST_BYPASS=0`
- [ ] `DEBUG=false`
- [ ] `LOG_DISABLE_EMOJI=true`

### 安全
- [ ] 默认 admin 密码已修改(`Audit@2026!` → 新强密码)
- [ ] 防火墙:仅 80/443 对外,8000 仅内网
- [ ] HTTPS 证书已配置(Let's Encrypt / 企业 CA)
- [ ] 数据库连接使用 SSL
- [ ] 敏感环境变量使用 Docker secrets / K8s secrets
- [ ] 审计日志已开启

### 基础设施
- [ ] 数据库已迁移/初始化
- [ ] Chroma 目录已建(空或预热)
- [ ] 备份脚本已配置
- [ ] 监控告警已配置(Prometheus + AlertManager)
- [ ] 日志聚合已配置(Loki / ELK)

## 部署中

### 启动顺序
1. 启动数据库
2. 启动 Redis
3. 启动 API(等 healthcheck 通过)
4. 启动 Nginx
5. 验证端到端

### 验证脚本

```bash
# 健康检查
curl -fsS https://audit.example.com/api/_health_ping

# 登录测试
curl -X POST https://audit.example.com/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"<new-password>"}'

# 关键 API
curl -H "Authorization: Bearer <token>" \
  https://audit.example.com/api/v1/health/detailed
```

## 部署后

### 性能验证
- [ ] 跑 `python scripts/test_r57_perf_baseline.py`
- [ ] 跑 `python scripts/test_r121_130_perf_bottleneck.py`
- [ ] QPS / P99 满足业务需求

### 安全验证
- [ ] 跑 `python scripts/test_r91_100_security_hardening.py`
- [ ] 跑 `python scripts/test_r111_120_anti_scraping_masking.py`

### 功能验证
- [ ] 跑 `python scripts/test_r26_35_e2e.py`
- [ ] 跑 `python scripts/test_r36_45_e2e.py`
- [ ] 跑 `python scripts/test_r71_90_monitoring_capacity.py`

### 监控接入
- [ ] Prometheus 抓取 `/api/v1/system/metrics`
- [ ] Grafana 仪表盘已导入
- [ ] 告警规则:
  - 服务 down
  - P99 > 1s
  - 错误率 > 1%
  - 磁盘使用 > 80%
  - 慢查询 > 10/分钟

## 7 天观察

- [ ] 日均 QPS / 峰值
- [ ] P50/P90/P99 趋势
- [ ] 错误率(4xx/5xx)
- [ ] 内存/CPU 增长
- [ ] 数据库连接数
- [ ] LLM 调用成本

## 关键 Runbook

| 场景 | 操作 |
| --- | --- |
| 服务 down | `docker-compose restart api` |
| 端口冲突 | 端口 +1(已自动);手动改 .env |
| 数据库锁死 | `docker-compose restart postgres` |
| Chroma 损坏 | 备份 → 重建 → 重导 |
| 密钥泄露 | 立即轮换 SECRET_KEY(全员重登) |
| 慢请求暴增 | 检查 DB 慢查询 + LLM 限流 |
| 内存泄漏 | 重启 + tracemalloc 抓取 |

详见 `docs/OPERATIONS.md`。
