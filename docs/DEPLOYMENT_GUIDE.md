# 🚀 审计工作平台 v4.0.0 - 完整部署指南

## 目录

1. [系统要求](#系统要求)
2. [快速开始](#快速开始)
3. [本地部署](#本地部署)
4. [Docker部署](#docker部署)
5. [Kubernetes部署](#kubernetes部署)
6. [健康检查](#健康检查)
7. [故障排查](#故障排查)
8. [维护指南](#维护指南)

---

## 系统要求

### 最低配置

| 组件 | 最低要求 | 推荐配置 |
|------|---------|---------|
| **操作系统** | Linux/macOS/Windows | Ubuntu 22.04 LTS+ |
| **CPU** | 4核 | 8核+ |
| **内存** | 8GB | 16GB+ |
| **磁盘** | 50GB | 100GB+ SSD |
| **Python** | 3.12+ | 3.12+ |
| **Docker** | 20.10+ | 24.0+ |
| **Kubernetes** | 1.25+ | 1.28+ |

### 软件依赖

#### 必需
- Python 3.12+
- pip 23.0+
- Git 2.30+

#### 可选
- Docker 20.10+
- Docker Compose 2.0+
- Kubernetes 1.25+
- kubectl 1.25+
- PostgreSQL 15+
- Redis 7+
- Nginx 1.24+

---

## 快速开始

### 1. 克隆项目

```bash
git clone https://github.com/your-org/audit-system.git
cd audit-system
```

### 2. 配置环境变量

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑配置文件
# 生产环境必须修改以下密钥：
# - SECRET_KEY
# - POSTGRES_PASSWORD
# - REDIS_PASSWORD
# - AES_ENCRYPTION_KEY
# - FERNET_KEY
```

### 3. 启动服务

#### Linux/macOS
```bash
bash scripts/start_all_services.sh
```

#### Windows
```batch
scripts\start_all_services.bat
```

### 4. 访问服务

- **主应用**: http://localhost:8080
- **API文档**: http://localhost:8080/docs
- **健康检查**: http://localhost:8080/health

---

## 本地部署

### 步骤1: 环境准备

```bash
# 安装Python 3.12+
# Ubuntu/Debian
sudo apt-get update
sudo apt-get install python3.12 python3.12-venv python3-pip

# macOS
brew install python@3.12

# Windows
# 从 https://www.python.org/downloads/ 下载安装

# 创建虚拟环境
python3 -m venv venv

# 激活虚拟环境
# Linux/macOS
source venv/bin/activate

# Windows
venv\Scripts\activate
```

### 步骤2: 安装依赖

```bash
# 升级pip
pip install --upgrade pip

# 安装项目依赖
pip install -r requirements.txt
```

### 步骤3: 配置环境

```bash
# 生成安全密钥
python -c "import secrets; print('SECRET_KEY=' + secrets.token_urlsafe(32))"
python -c "import base64, os; print('AES_ENCRYPTION_KEY=' + base64.b64encode(os.urandom(32)).decode())"
python -c "from cryptography.fernet import Fernet; print('FERNET_KEY=' + Fernet.generate_key().decode())"

# 将生成的密钥添加到 .env 文件
```

### 步骤4: 初始化数据库

```bash
python init_database.py
```

### 步骤5: 启动服务

#### 开发模式
```bash
# Linux/macOS
bash scripts/start_all_services.sh --dev

# Windows
scripts\start_all_services.bat --dev
```

#### 生产模式
```bash
# Linux/macOS
bash scripts/start_all_services.sh --prod

# Windows
scripts\start_all_services.bat --prod
```

### 步骤6: 验证服务

```bash
# 健康检查
curl http://localhost:8080/health

# 预期响应
{
  "status": "healthy",
  "timestamp": "2024-03-09T10:00:00Z",
  "services": {
    "database": "ok",
    "cache": "ok",
    "api": "ok"
  }
}
```

---

## Docker部署

### 方案1: 简化部署（单容器）

```bash
# 构建镜像
docker build -t audit-platform:4.0.0 .

# 运行容器
docker run -d \
  --name audit-platform \
  -p 8080:8080 \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/uploads:/app/uploads \
  -v $(pwd)/logs:/app/logs \
  --env-file .env \
  audit-platform:4.0.0

# 查看日志
docker logs -f audit-platform

# 停止容器
docker stop audit-platform
```

### 方案2: Docker Compose完整部署

```bash
# 启动所有服务
docker-compose -f docker-compose.full.yml up -d

# 查看服务状态
docker-compose -f docker-compose.full.yml ps

# 查看日志
docker-compose -f docker-compose.full.yml logs -f

# 包含Ollama服务
docker-compose -f docker-compose.full.yml --profile with-ollama up -d

# 包含监控服务
docker-compose -f docker-compose.full.yml --profile with-monitoring up -d

# 包含所有服务
docker-compose -f docker-compose.full.yml --profile with-ollama --profile with-monitoring up -d

# 停止服务
docker-compose -f docker-compose.full.yml down

# 停止并删除数据卷
docker-compose -f docker-compose.full.yml down -v
```

### Docker Compose服务说明

| 服务 | 端口 | 说明 |
|------|------|------|
| **audit-api** | 8080 | 主应用API |
| **postgres** | 5432 | PostgreSQL数据库 |
| **redis** | 6379 | Redis缓存 |
| **nginx** | 80, 443 | 反向代理 |
| **ollama** | 11434 | 本地LLM（可选） |
| **prometheus** | 9090 | 监控（可选） |
| **grafana** | 3000 | 可视化（可选） |

---

## Kubernetes部署

### 步骤1: 准备Kubernetes集群

```bash
# 检查集群状态
kubectl cluster-info

# 创建命名空间
kubectl apply -f kubernetes/namespace.yaml

# 或使用完整配置文件中的命名空间
kubectl create namespace audit-system
```

### 步骤2: 构建并推送镜像

```bash
# 构建镜像
docker build -t audit-platform:4.0.0 .

# 标记镜像
docker tag audit-platform:4.0.0 your-registry.com/audit-platform:4.0.0

# 推送到镜像仓库
docker push your-registry.com/audit-platform:4.0.0

# 更新Kubernetes配置中的镜像地址
# kubernetes/full-deployment.yaml中的image字段
```

### 步骤3: 配置密钥

```bash
# 生成安全密钥
SECRET_KEY=$(python -c "import secrets; print(secrets.token_urlsafe(32))")
AES_KEY=$(python -c "import base64, os; print(base64.b64encode(os.urandom(32)).decode())")
FERNET_KEY=$(python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")

# 创建Secret
kubectl create secret generic audit-secrets \
  --from-literal=SECRET_KEY=$SECRET_KEY \
  --from-literal=POSTGRES_PASSWORD=$(openssl rand -base64 32) \
  --from-literal=REDIS_PASSWORD=$(openssl rand -base64 32) \
  --from-literal=AES_ENCRYPTION_KEY=$AES_KEY \
  --from-literal=FERNET_KEY=$FERNET_KEY \
  -n audit-system
```

### 步骤4: 部署应用

```bash
# 部署所有资源
kubectl apply -f kubernetes/full-deployment.yaml

# 查看部署状态
kubectl get pods -n audit-system

# 查看服务
kubectl get services -n audit-system

# 查看Ingress
kubectl get ingress -n audit-system
```

### 步骤5: 验证部署

```bash
# 等待Pod就绪
kubectl wait --for=condition=ready pod -l app=audit-api -n audit-system --timeout=300s

# 检查Pod日志
kubectl logs -f deployment/audit-api -n audit-system

# 端口转发（本地测试）
kubectl port-forward service/audit-api-service 8080:80 -n audit-system

# 健康检查
curl http://localhost:8080/health
```

### 步骤6: 访问服务

```bash
# 通过Ingress访问（需要配置域名）
curl http://audit.yourdomain.com/health

# 通过LoadBalancer访问
EXTERNAL_IP=$(kubectl get service audit-api-service -n audit-system -o jsonpath='{.status.loadBalancer.ingress[0].ip}')
curl http://$EXTERNAL_IP/health

# 通过端口转发
kubectl port-forward service/audit-api-service 8080:80 -n audit-system
curl http://localhost:8080/health
```

### Kubernetes命令参考

```bash
# 查看所有资源
kubectl get all -n audit-system

# 查看Pod日志
kubectl logs -f deployment/audit-api -n audit-system

# 查看特定Pod日志
kubectl logs -f <pod-name> -n audit-system

# 进入Pod
kubectl exec -it <pod-name> -n audit-system -- /bin/bash

# 扩缩容
kubectl scale deployment audit-api --replicas=5 -n audit-system

# 查看事件
kubectl get events -n audit-system --sort-by='.lastTimestamp'

# 查看资源使用
kubectl top pods -n audit-system
kubectl top nodes

# 重启Deployment
kubectl rollout restart deployment/audit-api -n audit-system

# 回滚Deployment
kubectl rollout undo deployment/audit-api -n audit-system

# 查看Rollout历史
kubectl rollout history deployment/audit-api -n audit-system

# 删除所有资源
kubectl delete -f kubernetes/full-deployment.yaml

# 删除命名空间
kubectl delete namespace audit-system
```

---

## 健康检查

### 健康检查端点

```bash
# 基础健康检查
curl http://localhost:8080/health

# 预期响应
{
  "status": "healthy",
  "timestamp": "2024-03-09T10:00:00Z",
  "version": "4.0.0",
  "uptime": 3600,
  "services": {
    "database": "ok",
    "cache": "ok",
    "api": "ok"
  }
}

# 详细健康检查
curl http://localhost:8080/health?detailed=true

# 准备状态检查
curl http://localhost:8080/ready

# 存活状态检查
curl http://localhost:8080/live
```

### 监控指标

```bash
# Prometheus指标
curl http://localhost:8080/metrics

# 系统监控
curl http://localhost:8080/monitoring

# 服务状态
curl http://localhost:8080/api/status
```

### 日志查看

```bash
# 查看应用日志
tail -f logs/service.log

# 查看错误日志
grep ERROR logs/service.log

# 查看最近100行
tail -n 100 logs/service.log

# Docker日志
docker logs -f audit-platform

# Kubernetes日志
kubectl logs -f deployment/audit-api -n audit-system
```

---

## 故障排查

### 常见问题

#### 1. 端口被占用

**问题**: 端口8080已被占用

**解决**:
```bash
# 查找占用端口的进程
# Linux/macOS
lsof -i :8080

# Windows
netstat -ano | findstr :8080

# 停止进程
kill -9 <PID>
# 或修改.env中的PORT配置
```

#### 2. 数据库连接失败

**问题**: 无法连接到PostgreSQL

**检查**:
```bash
# 检查PostgreSQL是否运行
docker ps | grep postgres
# 或
systemctl status postgresql

# 测试连接
psql -h localhost -U audit_user -d audit_system

# 检查配置
grep DATABASE_URL .env
```

**解决**:
```bash
# Docker环境
docker-compose -f docker-compose.full.yml restart postgres

# Kubernetes环境
kubectl delete pod -l app=postgres -n audit-system

# 检查密码配置
kubectl get secret audit-secrets -n audit-system -o yaml
```

#### 3. Redis连接失败

**问题**: 无法连接到Redis

**检查**:
```bash
# 检查Redis是否运行
redis-cli ping

# 检查密码
redis-cli -a your_password ping
```

**解决**:
```bash
# Docker环境
docker-compose -f docker-compose.full.yml restart redis

# Kubernetes环境
kubectl delete pod -l app=redis -n audit-system
```

#### 4. 服务启动超时

**问题**: 服务启动超过60秒未响应

**检查**:
```bash
# 查看启动日志
tail -f logs/service.log

# 检查依赖服务
curl http://localhost:5432
curl http://localhost:6379
```

**解决**:
```bash
# 增加启动超时时间
# 修改app/main.py中的启动配置

# 检查资源限制
# 确保有足够的CPU和内存
```

#### 5. 内存不足

**问题**: Out of Memory错误

**检查**:
```bash
# 查看内存使用
free -h

# 查看进程内存
ps aux --sort=-%mem | head
```

**解决**:
```bash
# 增加系统交换空间
sudo fallocate -l 4G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile

# Docker环境：限制容器内存
docker run -m 4g ...

# Kubernetes环境：调整资源限制
kubectl edit deployment audit-api -n audit-system
```

#### 6. 权限错误

**问题**: Permission denied

**检查**:
```bash
# 检查文件权限
ls -la data/ uploads/ logs/

# 检查用户权限
whoami
```

**解决**:
```bash
# 修正权限
sudo chown -R $USER:$USER data/ uploads/ logs/

# Docker环境：设置正确的用户
# Dockerfile中已设置为appuser
```

### 故障排查步骤

#### 1. 检查服务状态

```bash
# 本地环境
ps aux | grep python

# Docker环境
docker ps -a

# Kubernetes环境
kubectl get pods -n audit-system
```

#### 2. 查看日志

```bash
# 本地环境
tail -f logs/service.log

# Docker环境
docker logs -f <container_name>

# Kubernetes环境
kubectl logs -f <pod_name> -n audit-system
```

#### 3. 检查配置

```bash
# 验证环境变量
cat .env

# 检查配置文件
python -c "from app.core.config import settings; print(settings.dict())"
```

#### 4. 测试连接

```bash
# 测试数据库
psql -h localhost -U audit_user -d audit_system -c "SELECT 1;"

# 测试Redis
redis-cli ping

# 测试API
curl http://localhost:8080/health
```

#### 5. 重启服务

```bash
# 本地环境
bash scripts/stop_service.sh
bash scripts/start_all_services.sh

# Docker环境
docker-compose -f docker-compose.full.yml restart

# Kubernetes环境
kubectl rollout restart deployment/audit-api -n audit-system
```

---

## 维护指南

### 日常维护

#### 1. 日志管理

```bash
# 清理旧日志
find logs/ -name "*.log" -mtime +7 -delete

# 日志轮转配置
# /etc/logrotate.d/audit-system
/var/log/audit-system/*.log {
    daily
    rotate 14
    compress
    delaycompress
    notifempty
    create 0640 appuser appuser
    sharedscripts
    postrotate
        systemctl reload audit-system
    endscript
}
```

#### 2. 数据库备份

```bash
# PostgreSQL备份
docker exec postgres pg_dump -U audit_user audit_system > backup_$(date +%Y%m%d).sql

# 恢复
docker exec -i postgres psql -U audit_user audit_system < backup_20240309.sql

# 定时备份
# 添加到crontab
0 2 * * * /path/to/backup.sh
```

#### 3. 系统更新

```bash
# 更新依赖
pip install --upgrade -r requirements.txt

# 更新代码
git pull origin main

# 重启服务
bash scripts/stop_service.sh
bash scripts/start_all_services.sh
```

#### 4. 性能监控

```bash
# 查看系统资源
htop

# 查看应用性能
curl http://localhost:8080/monitoring

# 查看慢查询
# PostgreSQL
docker exec postgres psql -U audit_user -d audit_system -c "SELECT * FROM pg_stat_statements ORDER BY total_time DESC LIMIT 10;"
```

### 定期任务

#### 每日
- 检查服务健康状态
- 查看错误日志
- 备份数据库

#### 每周
- 清理旧日志
- 检查磁盘空间
- 更新依赖

#### 每月
- 安全更新
- 性能评估
- 容量规划

### 灾难恢复

#### 1. 数据恢复

```bash
# 从备份恢复数据库
psql -U audit_user -d audit_system < backup_20240309.sql

# 恢复上传文件
rsync -avz backup/uploads/ uploads/
```

#### 2. 服务恢复

```bash
# 快速恢复脚本
#!/bin/bash
# restore.sh

# 停止服务
bash scripts/stop_service.sh

# 恢复数据
# ... 恢复逻辑 ...

# 重启服务
bash scripts/start_all_services.sh

# 验证
curl http://localhost:8080/health
```

---

## 附录

### 环境变量完整列表

参见 `.env.example` 文件

### 端口使用

| 端口 | 服务 | 说明 |
|------|------|------|
| 8080 | API服务 | 主应用端口 |
| 5432 | PostgreSQL | 数据库端口 |
| 6379 | Redis | 缓存端口 |
| 80 | Nginx | HTTP端口 |
| 443 | Nginx | HTTPS端口 |
| 11434 | Ollama | LLM服务端口 |
| 9090 | Prometheus | 监控端口 |
| 3000 | Grafana | 可视化端口 |

### 目录结构

```
audit-system/
├── app/                    # 应用代码
├── data/                   # 数据目录
├── uploads/                # 上传文件
├── logs/                   # 日志文件
├── models/                 # 模型文件
├── scripts/                # 启动脚本
│   ├── start_all_services.sh
│   ├── start_all_services.bat
│   ├── stop_service.sh
│   └── stop_service.bat
├── kubernetes/             # Kubernetes配置
├── docker-compose.full.yml # Docker Compose配置
├── Dockerfile              # Docker镜像配置
├── .env                    # 环境变量
├── .env.example            # 环境变量模板
└── init_database.py        # 数据库初始化脚本
```

### 支持与帮助

- 文档: `docs/`
- 问题反馈: GitHub Issues
- 邮件支持: support@audit-platform.com

---

**文档版本**: 1.0.0  
**最后更新**: 2026-03-09  
**维护者**: Audit System Team
