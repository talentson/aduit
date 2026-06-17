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

### 水平扩展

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

```bash
# 提升 worker 数(每核 2-4 个)
WORKERS=8 docker-compose up -d
```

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
