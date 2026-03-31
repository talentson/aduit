# 🚀 审计工作平台 - 部署快速参考

## 一键启动

### 本地环境

```bash
# Linux/macOS
bash scripts/start_all_services.sh

# Windows
scripts\start_all_services.bat
```

### Docker环境

```bash
# 基础部署
docker-compose -f docker-compose.full.yml up -d

# 包含所有服务
docker-compose -f docker-compose.full.yml --profile with-ollama --profile with-monitoring up -d
```

### Kubernetes环境

```bash
# 部署所有资源
kubectl apply -f kubernetes/full-deployment.yaml

# 查看状态
kubectl get pods -n audit-system
```

---

## 环境检查

```bash
# 运行环境检查
python scripts/check_environment.py

# 仅检查环境，不启动服务
bash scripts/start_all_services.sh --check
```

---

## 服务管理

### 启动服务

```bash
# 开发模式
bash scripts/start_all_services.sh --dev

# 生产模式
bash scripts/start_all_services.sh --prod
```

### 停止服务

```bash
# Linux/macOS
bash scripts/stop_service.sh

# Windows
scripts\stop_service.bat

# Docker
docker-compose -f docker-compose.full.yml down

# Kubernetes
kubectl delete -f kubernetes/full-deployment.yaml
```

### 查看日志

```bash
# 本地环境
tail -f logs/service.log

# Docker
docker logs -f audit-platform

# Kubernetes
kubectl logs -f deployment/audit-api -n audit-system
```

---

## 健康检查

```bash
# 基础健康检查
curl http://localhost:8080/health

# 详细健康检查
curl http://localhost:8080/health?detailed=true

# 准备状态
curl http://localhost:8080/ready

# 存活状态
curl http://localhost:8080/live
```

---

## 访问地址

| 服务 | 地址 |
|------|------|
| **主应用** | http://localhost:8080 |
| **API文档** | http://localhost:8080/docs |
| **健康检查** | http://localhost:8080/health |
| **Prometheus** | http://localhost:9090 |
| **Grafana** | http://localhost:3000 |
| **Ollama** | http://localhost:11434 |

---

## 常用命令

### Docker

```bash
# 查看容器状态
docker ps -a

# 查看日志
docker logs -f <container_name>

# 进入容器
docker exec -it <container_name> /bin/bash

# 重启服务
docker-compose -f docker-compose.full.yml restart

# 重新构建
docker-compose -f docker-compose.full.yml up -d --build
```

### Kubernetes

```bash
# 查看Pod状态
kubectl get pods -n audit-system

# 查看服务
kubectl get services -n audit-system

# 查看Ingress
kubectl get ingress -n audit-system

# 查看事件
kubectl get events -n audit-system

# 端口转发
kubectl port-forward service/audit-api-service 8080:80 -n audit-system

# 扩缩容
kubectl scale deployment audit-api --replicas=5 -n audit-system

# 重启Deployment
kubectl rollout restart deployment/audit-api -n audit-system

# 查看资源使用
kubectl top pods -n audit-system
```

---

## 故障排查

### 端口被占用

```bash
# Linux/macOS
lsof -i :8080
kill -9 <PID>

# Windows
netstat -ano | findstr :8080
taskkill /PID <PID> /F
```

### 数据库连接失败

```bash
# Docker
docker-compose -f docker-compose.full.yml restart postgres

# Kubernetes
kubectl delete pod -l app=postgres -n audit-system
```

### Redis连接失败

```bash
# Docker
docker-compose -f docker-compose.full.yml restart redis

# Kubernetes
kubectl delete pod -l app=redis -n audit-system
```

### 查看详细日志

```bash
# 错误日志
grep ERROR logs/service.log

# 最近100行
tail -n 100 logs/service.log

# 实时跟踪
tail -f logs/service.log
```

---

## 数据库操作

### 备份

```bash
# PostgreSQL备份
docker exec postgres pg_dump -U audit_user audit_system > backup_$(date +%Y%m%d).sql

# 恢复
docker exec -i postgres psql -U audit_user audit_system < backup_20240309.sql
```

### SQLite备份

```bash
# 备份
cp audit_system.db backup_$(date +%Y%m%d).db

# 恢复
cp backup_20240309.db audit_system.db
```

---

## 配置文件

### 环境变量

```bash
# 复制模板
cp .env.example .env

# 编辑配置
nano .env
# 或
vim .env
```

### 关键配置

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `PORT` | 服务端口 | 8080 |
| `SECRET_KEY` | JWT密钥 | (必须修改) |
| `DATABASE_URL` | 数据库连接 | sqlite+aiosqlite:///./audit_system.db |
| `REDIS_HOST` | Redis主机 | localhost |
| `OLLAMA_HOST` | Ollama地址 | http://localhost:11434 |

---

## 监控指标

### Prometheus指标

```bash
# 查看所有指标
curl http://localhost:8080/metrics

# 查看请求数
curl http://localhost:8080/metrics | grep http_requests_total

# 查看响应时间
curl http://localhost:8080/metrics | grep http_request_duration_seconds
```

### Grafana仪表板

默认地址: http://localhost:3000
默认用户名: admin
默认密码: admin

---

## 更新升级

### 更新代码

```bash
# 拉取最新代码
git pull origin main

# 更新依赖
pip install -r requirements.txt

# 重启服务
bash scripts/stop_service.sh
bash scripts/start_all_services.sh
```

### Docker更新

```bash
# 拉取新镜像
docker pull your-registry.com/audit-platform:latest

# 重新部署
docker-compose -f docker-compose.full.yml up -d

# 清理旧镜像
docker image prune -a
```

### Kubernetes更新

```bash
# 更新镜像
kubectl set image deployment/audit-api \
  audit-api=your-registry.com/audit-platform:latest \
  -n audit-system

# 查看更新状态
kubectl rollout status deployment/audit-api -n audit-system
```

---

## 测试验证

### 运行测试

```bash
# 运行所有测试
python tests/run_comprehensive_tests.py

# 快速测试
python tests/run_comprehensive_tests.py --quick

# 特定模块
pytest tests/test_comprehensive.py::TestAuthenticationModule -v
```

### API测试

```bash
# 健康检查
curl http://localhost:8080/health

# 登录测试
curl -X POST http://localhost:8080/auth/login \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=admin&password=adminpassword"

# 获取用户信息
curl http://localhost:8080/auth/me \
  -H "Authorization: Bearer <token>"
```

---

## 性能优化

### 调整Worker数量

```bash
# 修改.env
MAX_WORKERS=4

# 或命令行
uvicorn app.main:app --workers 4 --host 0.0.0.0 --port 8080
```

### 启用Redis缓存

```bash
# 修改.env
REDIS_USE=true
REDIS_HOST=localhost
REDIS_PORT=6379
```

### 数据库连接池

```bash
# 修改.env
DB_POOL_SIZE=20
DB_MAX_OVERFLOW=10
```

---

## 安全建议

### 生产环境必做

1. ✅ 修改所有默认密钥
   - SECRET_KEY
   - POSTGRES_PASSWORD
   - REDIS_PASSWORD
   - AES_ENCRYPTION_KEY
   - FERNET_KEY

2. ✅ 启用HTTPS
   - 配置SSL证书
   - 修改ENABLE_HTTPS=true

3. ✅ 限制CORS
   - 配置CORS_ORIGINS
   - 仅允许信任的域名

4. ✅ 启用防火墙
   - 仅开放必要端口
   - 限制访问来源

5. ✅ 定期备份
   - 数据库备份
   - 配置文件备份
   - 日志备份

---

## 文档索引

| 文档 | 说明 |
|------|------|
| `docs/DEPLOYMENT_GUIDE.md` | 完整部署指南 |
| `docs/TESTING_GUIDE.md` | 测试指南 |
| `docs/PHASE1_IMPLEMENTATION_GUIDE.md` | Phase 1优化指南 |
| `tests/README.md` | 测试套件文档 |
| `API文档.md` | API接口文档 |
| `环境配置与启动指南.md` | 环境配置说明 |

---

## 支持与帮助

- 📧 邮件: support@audit-platform.com
- 📝 文档: docs/
- 🐛 问题反馈: GitHub Issues
- 💬 社区: [Discord/Gitter链接]

---

**快速参考版本**: 1.0.0  
**最后更新**: 2026-03-09
