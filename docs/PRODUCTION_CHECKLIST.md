# 生产部署检查清单 (R140)

## 部署前

### 配置
- [ ] `SECRET_KEY` 已生成强随机(>= 32 字节)
- [ ] `DATABASE_URL` 指向生产数据库(推荐 Postgres)
- [ ] `LLM_PROVIDER` + **`DEEPSEEK_API_KEY`** 已配置（注意变量名：本项过去写作
      `OPENAI_API_KEY`，而代码读的是 `settings.deepseek_api_key`
      （`app/infrastructure/llm/manager.py:449,480`），照旧文档填的那个名字没人读）
- [ ] `DEEPSEEK_API_KEY` 是真实值：去空白后非空且长度 > 10。不满足时后端**拒绝启动**
      并点名该变量与 `LLM_PROVIDER`（Phase 1 完成定义 #5）。这是刻意的：空 key 过去
      照常起服务、每次调用失败后静默退回 mock，canned 文本冒充 AI 审计结论（N16/N37）
- [ ] **没有**把开发机的 `.env` 或 `.env.example` 原样搬到生产（N37）：示例里的
      `SECRET_KEY` 是公开占位值，且示例可能带 `LLM_AUTO_FALLBACK_TO_MOCK=true`，
      那会重新打开静默降级。生产密钥用 Docker secrets / K8s secrets 注入
- [ ] `CORS_ORIGINS` 限制为生产域名
- [ ] `RATE_LIMIT_REQUESTS` 根据业务调整
- [ ] `LOAD_TEST_BYPASS=0`
- [ ] `DEBUG=false`
- [ ] `LOG_DISABLE_EMOJI=true`

### 安全
- [ ] 默认 admin 口令已改为强口令（出厂值**不在本清单贴出**：形状参考 `tests/conftest.py` 里
      `DEFAULT_ADMIN_PASSWORD` 的 `setdefault` 那一行。这一项验收问的是「改过了没有」，
      可量的判据是 `data/.generated_admin_password` 与库里 admin 哈希一致、且能登录
      —— 见 `docs/OPERATIONS.md` §6.1b）
- [ ] 防火墙:仅 80/443 对外,8000 仅内网
- [ ] HTTPS 证书已配置(Let's Encrypt / 企业 CA)
- [ ] 数据库连接使用 SSL
- [ ] 敏感环境变量使用 Docker secrets / K8s secrets
- [ ] 审计留痕已落库并可校验：`audit_events` 表带 HMAC 哈希链（Phase 1 Task 4）。
      部署后跑一次 `python scripts/verify_audit_chain.py`，退出码 0 = 链连续完整；
      **空表退出码 3**（"没有可验证的轨迹"不等于"合规"），只有刻意的新装环境才用
      `--allow-empty`。注意 `logs/audit.log.jsonl` 默认**不再写**（镜像开关
      `AUDIT_LOG_JSONL_MIRROR`，默认 false）：若有 ELK/采集脚本在读那个文件，
      它现在断流了（KNOWN_GAPS.md N47/ADR-0003 待补 superseded 说明）
- [ ] `alembic upgrade head` 已执行（生产禁用 `create_all`），`alembic check` 退出码 0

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
