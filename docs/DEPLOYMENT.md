# 审计系统部署指南 (R139)

## 部署架构 (Docker / Compose / K8s)

```
┌──────────┐     ┌──────────┐     ┌──────────┐
│ Browser  │ ──→ │  Nginx   │ ──→ │   API    │
└──────────┘     │(可选)    │     │ (FastAPI)│
                 └──────────┘     └────┬─────┘
                                      │
                    ┌─────────────────┼─────────────────┐
                    ↓                 ↓                 ↓
              ┌──────────┐     ┌──────────┐     ┌──────────┐
              │Postgres  │     │  Redis   │     │ Chroma   │
              │(主数据)  │     │ (缓存)   │     │ (向量)   │
              └──────────┘     └──────────┘     └──────────┘
```

## 快速开始 (开发)

```bash
# 1. 克隆代码
git clone <repo> && cd audit-system

# 2. 配置环境
cp .env.example .env
# 编辑 .env 设置 SECRET_KEY 等关键变量

# 3. 启动服务
docker-compose up -d

# 4. 验证
curl http://localhost:8000/api/_health_ping
# 应返回: {"status":"ok"}

# 5. 默认登录
# 用户名: admin
# 密码: Audit@2026! (启动日志会显示)
```

## 生产部署

### 1. 准备

```bash
# 创建部署目录
mkdir -p /opt/audit-system
cd /opt/audit-system

# 复制 docker-compose.yml 和 .env
cp /path/to/docker-compose.yml .
cp /path/to/.env .

# 生成强密钥
python -c "import secrets; print('SECRET_KEY=' + secrets.token_urlsafe(43))" >> .env
```

### 2. 启动(完整栈)

```bash
# 启动 API + Redis + Postgres + Nginx
docker-compose --profile postgres --profile nginx up -d

# 查看状态
docker-compose ps
docker-compose logs -f api
```

### 3. 数据迁移

```bash
# 初始化数据库
docker-compose exec api python -m app.scripts.bootstrap

# 导入知识库
docker-compose exec api python scripts/import_seed_knowledge.py
```

### 4. 反向代理 (Nginx)

部署目录 `deploy/nginx.conf`:

```nginx
events { worker_connections 4096; }
http {
  upstream api { server api:8000; }
  server {
    listen 80;
    server_name audit.example.com;
    client_max_body_size 100M;

    location / {
      proxy_pass http://api;
      proxy_set_header Host $host;
      proxy_set_header X-Real-IP $remote_addr;
      proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
      proxy_set_header X-Forwarded-Proto $scheme;
    }
  }
}
```

## 扩缩容

> ⚠️ **先读这一段：用 SQLite 作为数据库时，本系统今天只能跑单进程。**
> `app/main.py` 的 console 入口硬编码 `workers=1  # 单 worker 避免 SQLite 锁`，
> 而 `audit_events` 防篡改哈希链的正确性就建立在这个单写者假设上
> （`app/services/chain_audit.py`：`prev_hash` 按"`seq-1` 那一行"定位，
> 进程内的写锁 `_write_lock()` **按事件循环分桶、跨进程无效**）。
> 多进程写同一条链会分配出交错不了的 seq 与 `prev_hash=""`，把链**永久写坏且不可恢复**
> （这笔账记在 `docs/KNOWN_GAPS.md` **N46**，与它同源的还有 N47(a) 的残余局限）。
>
> 因此下面这些"多副本/多 worker"的写法**在 SQLite 部署上不适用**，
> 本节只在使用 PostgreSQL 时才成立。多 worker 的前置条件（两者都要满足）：
>
> 1. 数据库换成 PostgreSQL（`DATABASE_URL=postgresql+asyncpg://…`）；
> 2. 链的写入侧改成数据库级串行化（`pg_advisory_lock` 或 `SELECT … FOR UPDATE`
>    锁住前驱行，见 N46 —— 本仓库 `alembic/env.py:79` 已有 advisory lock 的先例）。
>
> 在那之前，`docker-entrypoint.sh` 虽然按 `--workers "${WORKERS:-1}"` 读环境变量，
> **不要设置 `WORKERS`**（默认 1 是当前唯一被测试过的取值），也不要上多副本。
> 需要更多吞吐时，先把上面两笔账还掉，再回来调这里。

### 水平扩展（仅 PostgreSQL，且 N46 已解决）

```yaml
# docker-compose.yml 中
services:
  api:
    deploy:
      replicas: 4
    # 或
  api:
    command: ["python", "-m", "uvicorn", "app.main:app", "--workers", "4"]
```

### 垂直扩展

SQLite 部署下**不要**这样做（本节以前写的 `WORKERS=8 docker-compose up -d` 与链的
单写者前提直接冲突，属于文档错误，2026-10-19 撤掉）：

```bash
# ✗ 错误示范：SQLite + 多 worker = 审计链可被写坏（N46），不要执行
# WORKERS=8 docker-compose up -d
```

单进程内的容量调整（加 CPU/内存、加大连接池与 `busy_timeout`）不需要改 `WORKERS`。
真要横向扩展，按本节开头的前置条件走 PostgreSQL + advisory lock，并补一次
`python scripts/verify_audit_chain.py` 作为上线校验。

## 备份与恢复

```bash
# 备份
docker-compose exec postgres pg_dump -U audit audit | gzip > backup_$(date +%Y%m%d).sql.gz
tar czf chroma_$(date +%Y%m%d).tgz /var/lib/docker/volumes/audit-system_audit_chroma

# 恢复
gunzip -c backup_*.sql.gz | docker-compose exec -T postgres psql -U audit audit
```

## 监控

```bash
# Prometheus 指标
curl http://localhost:8000/api/v1/system/metrics

# 健康检查
curl http://localhost:8000/api/v1/health/detailed

# 关键指标
- audit_api_requests_total
- audit_api_request_duration_ms
- audit_db_slow_queries_total
- audit_cache_hits_total / audit_cache_misses_total
```

## 故障排查

详见 `docs/OPERATIONS.md`。
