# 审计系统访问指南

## 🎉 服务已成功启动！

服务当前运行在 `http://127.0.0.1:8080`

---

## 📌 快速访问链接

| 功能 | URL | 说明 |
|------|-----|------|
| **主应用** | http://127.0.0.1:8080 | 前端界面（如果存在） |
| **API文档** | http://127.0.0.1:8080/docs | Swagger UI 交互式API文档 |
| **ReDoc文档** | http://127.0.0.1:8080/redoc | ReDoc 格式API文档 |
| **OpenAPI Schema** | http://127.0.0.1:8080/openapi.json | OpenAPI JSON规范 |

---

## 🔑 默认登录凭据

### 管理员账户
- **用户名**: `admin`
- **密码**: 需要通过数据库初始化脚本设置

> ⚠️ **安全提示**: 如果未设置密码，请运行数据库初始化：
> ```bash
> python init_database.py
> ```

---

## 📚 主要API端点

### 认证相关
- `POST /auth/register` - 用户注册
- `POST /auth/login` - 用户登录
- `POST /auth/token/refresh` - 刷新令牌

### 审计项目
- `GET /api/projects` - 获取项目列表
- `POST /api/projects` - 创建项目
- `GET /api/projects/{id}` - 获取项目详情
- `PUT /api/projects/{id}` - 更新项目
- `DELETE /api/projects/{id}` - 删除项目

### 文档管理
- `GET /api/documents` - 获取文档列表
- `POST /api/documents/upload` - 上传文档
- `GET /api/documents/{id}` - 获取文档详情

### AI助手
- `POST /api/ai/chat` - AI对话
- `POST /api/ai/suggest` - AI建议

### 银行流水
- `POST /api/bank-flow/upload` - 上传银行流水
- `GET /api/bank-flow/analyze` - 分析银行流水

---

## 🔧 服务管理

### 停止服务
在运行服务的终端窗口按 `Ctrl+C`

### 重新启动服务
```bash
# Windows
start.bat

# 或者
python -m uvicorn app.main:app --host 127.0.0.1 --port 8080 --reload
```

### 查看日志
日志会实时输出到控制台，同时也会保存到 `logs/` 目录（如果配置）

---

## 📊 健康检查

### 基础健康检查
```bash
curl http://127.0.0.1:8080/health
```

### 详细健康检查
```bash
curl http://127.0.0.1:8080/health?detailed=true
```

### 准备状态
```bash
curl http://127.0.0.1:8080/ready
```

---

## 🐛 故障排查

### 问题1: 端口被占用
```bash
# Windows (查找占用端口的进程)
netstat -ano | findstr :8080

# 杀死进程（替换PID）
taskkill /PID <PID> /F
```

### 问题2: 数据库错误
```bash
# 重新初始化数据库
python init_database.py

# 或者删除数据库文件让它重新创建
del audit_system.db
```

### 问题3: 依赖缺失
```bash
# 重新安装依赖
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

---

## 📖 开发模式

当前服务以 `--reload` 模式运行，这意味着：
- 代码修改会自动重新加载
- 无需手动重启服务
- 适合开发和调试

生产环境建议使用：
```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port 8080 --workers 4
```

---

## 🚀 生产部署

### 使用Docker
```bash
docker-compose up -d
```

### 使用Systemd (Linux)
创建服务文件 `/etc/systemd/system/audit-system.service`

```ini
[Unit]
Description=Audit System
After=network.target

[Service]
Type=simple
User=audit
WorkingDirectory=/opt/audit-system
ExecStart=/opt/audit-system/.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8080
Restart=always

[Install]
WantedBy=multi-user.target
```

---

## 📞 获取帮助

- 查看API文档: http://127.0.0.1:8080/docs
- 查看完整文档: `docs/` 目录
- 查看部署指南: `DEPLOYMENT_GUIDE.md`

---

**服务状态**: ✅ 运行中
**启动时间**: 2026-03-09
**端口**: 8080
**主机**: 127.0.0.1

祝您使用愉快！🎉
