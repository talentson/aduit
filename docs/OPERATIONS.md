# 运维操作手册 (R138)

## 1. 启动与停止

### 本地开发

```bash
# 启动
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

# 或使用脚本
python scripts/quick_start.py
```

### Docker

```bash
# 启动
docker-compose up -d

# 查看日志
docker-compose logs -f api

# 停止
docker-compose down

# 重启
docker-compose restart api
```

## 2. 健康检查

| 端点 | 用途 |
| --- | --- |
| `GET /api/_health_ping` | 轻量探针(无依赖) |
| `GET /api/v1/health/live` | 存活探针 |
| `GET /api/v1/health/ready` | 就绪探针(综合检查) |
| `GET /api/v1/health/detailed` | 详细健康(含依赖) |
| `GET /api/v1/system/metrics` | Prometheus 指标 |

## 3. 日志

### 查看实时日志

```bash
# Docker
docker-compose logs -f --tail=100 api

# 本地
tail -f logs/audit.log
```

### 日志结构

```json
{
  "timestamp": "2026-06-08T13:14:56.123Z",
  "level": "INFO",
  "logger": "audit.api",
  "message": "...",
  "request_id": "uuid",
  "user_id": "uuid",
  "duration_ms": 45.2
}
```

## 4. 常见问题(故障排查)

### Q1: 启动报 SECRET_KEY 错误

**解决:** 设置 `SECRET_KEY` 环境变量,或留空让系统自动生成并持久化到 `data/.secret_key`。

### Q2: 数据库表不存在

**解决:** 运行 `python -m app.scripts.bootstrap` 或重启服务(自动建表)。

### Q3: 端口被占用

服务会自动 +1 尝试(最多 10 次)。若仍冲突:
```bash
lsof -i :8000  # 查看占用
kill -9 <pid>  # 释放
```

### Q4: Chroma 损坏

```bash
# 自动修复(开发模式)
python scripts/rebuild_vector_index.py

# 手动清理
rm -rf data/chroma/*
python scripts/import_seed_knowledge.py
```

### Q5: 限流太严

- 调整 `RATE_LIMIT_REQUESTS`(默认 60/分钟)
- 加白名单:在 `app/middleware/__init__.py` 中扩展

### Q6: 慢请求

- 查看 `audit_api_request_duration_ms` 指标
- `SLOW_REQUEST_THRESHOLD_MS=1000` 触发慢请求日志
- 检查 DB 慢查询: `audit_db_slow_queries_total`

## 5. 性能调优

### 5.1 数据库

- SQLite: 适合小规模(< 1000 并发)
- Postgres: 调大连接池 `pool_size=20, max_overflow=40`

### 5.2 缓存

- 启用 Redis:`REDIS_URL=redis://...`
- 调整 TTL:`CACHE_TTL_SECONDS=600`

### 5.3 Worker 数

- 经验值:`workers = 2 * CPU_cores + 1`
- 监控:CPU < 70% + QPS 满足即可

## 6. 安全

### 6.1 密钥轮换

```bash
# 1. 生成新密钥
python -c "import secrets; print(secrets.token_urlsafe(43))"

# 2. 更新环境变量并重启
# 3. 旧 JWT 全部失效,用户需重新登录
```

### 6.2 审计日志

- 留痕落在数据库表 `audit_events`，每行带 HMAC-SHA256 链（`prev_hash` 指向
  `seq-1` 的 hash），密钥来自 `SECRET_KEY`；空密钥直接拒绝构造（Phase 1 Task 4）。
- 离线校验：`python scripts/verify_audit_chain.py`
  - 退出码 `0` = 链连续且逐行 HMAC 对得上
  - 退出码 `1` = 有行被改过/删过，输出点名断裂的 `seq`（含 `seq` 空洞 = 尾部被删后重写）
  - 退出码 `3` = 表是空的。**没有轨迹不等于合规**；确认是全新部署才用 `--allow-empty`
  - 全部行 HMAC 失败而链号连续时，输出提示"可能是密钥轮换"（`reason=suspected_key_change`），
    但这只是推断：逐行改写全部内容也会是这个形状（KNOWN_GAPS.md N49）
- ⚠️ 本段过去写作"自动哈希链校验(R116 已验证)"：那条指的是 `app/security/audit.py`
  里的实现，而它的 `AuditLogger.default()` 用 `secret=""`、`verify_hash_chain`
  在全仓 0 调用点 —— 等于从未生效（KNOWN_GAPS.md N45）。上面这条才是现在真的在跑的路径。
- `logs/audit.log.jsonl` 自 Phase 1 Task 4 起默认**停写**（`AUDIT_LOG_JSONL_MIRROR=false`）。
  需要文件镜像临时打开；依赖该文件的采集/ELK 管道需要改读库表。
  打开后覆盖的事件集合与内部写路径无关（批 2b G7）：`flush()` 与 `log_in_transaction()`
  （登录/MFA 走后者）都写同一份镜像，且都**在碰数据库之前**写 —— 这份文件的用途正是
  "库不可用时还剩什么"。代价如实说：镜像记的是"尝试记录的全集"，因此里面可能出现最终
  没落库的行（留痕在调用方事务的 SAVEPOINT 里，请求回滚它就一起没了）；两个方向都不要
  被读成"链"。权威记录始终是 `audit_events`。
- 导出:`GET /api/v1/audit/export`；查询：`GET /api/v1/audit-events`、
  `POST /api/v1/audit-events/verify`（均需 `Resource.SYSTEM` 权限，即 admin/superadmin）

## 7. 灾难恢复

### RPO / RTO

| 场景 | RPO | RTO |
| --- | --- | --- |
| 单实例 | 0(本地持久化) | < 1min(重启) |
| Postgres | 5min(WAL 归档) | 30min(冷备恢复) |

### 流程

1. 启动备用实例
2. 恢复数据库(从备份)
3. 启动 API
4. 验证健康检查
5. 切流量
