# 项目重启完整操作指南

> **项目类型**: Python FastAPI  
> **运行端口**: 8080  
> **虚拟环境**: .venv  
> **最后更新**: 2026-03-09

---

## 📋 目录

1. [快速重启（推荐）](#快速重启推荐)
2. [完整重启流程](#完整重启流程)
3. [故障排查](#故障排查)
4. [环境配置说明](#环境配置说明)
5. [数据库管理](#数据库管理)

---

## 🚀 快速重启（推荐）

### 方法1: 使用启动脚本

```bash
start.bat
```

### 方法2: 使用虚拟环境

```bash
cd c:/Users/talen/Documents/opencode/audit_system
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8080 --reload
```

---

## 🔧 完整重启流程

### 步骤1: 停止当前服务

#### Windows PowerShell/CMD

```bash
# 方法1: 按Ctrl+C（在运行服务的终端窗口）
# 如果无法停止，使用以下方法

# 查找占用8080端口的进程
netstat -ano | findstr :8080

# 根据PID停止进程（将<PID>替换为实际进程ID）
taskkill /PID <PID> /F

# 或强制停止所有Python进程（谨慎使用）
taskkill /IM python.exe /F
```

#### 验证端口已释放

```bash
netstat -ano | findstr :8080
# 应该无输出，表示端口已释放
```

---

### 步骤2: 清理缓存和临时文件

```bash
cd c:/Users/talen/Documents/opencode/audit_system

# 清理Python缓存
python -m pip cache purge

# 清理项目缓存文件
rmdir /s /q __pycache__ 2>nul
rmdir /s /q app\__pycache__ 2>nul
rmdir /s /q .pytest_cache 2>nul

# 清理日志文件（可选）
rmdir /s /q logs\*.log 2>nul

# 清理临时文件
del /f /q *.pyc 2>nul
del /f /q app\*.pyc 2>nul

echo [清理完成]
```

---

### 步骤3: 验证虚拟环境

```bash
cd c:/Users/talen/Documents/opencode/audit_system

# 检查虚拟环境是否存在
if exist .venv\Scripts\activate.bat (
    echo [成功] 虚拟环境存在
) else (
    echo [警告] 虚拟环境不存在，需要重新创建
)

# 验证Python版本
.venv\Scripts\python.exe --version
# 应输出: Python 3.12.0 或更高版本
```

---

### 步骤4: 更新依赖（可选）

#### 检查依赖完整性

```bash
cd c:/Users/talen/Documents/opencode/audit_system

# 检查关键依赖
.venv\Scripts\python.exe -c "import fastapi; print('FastAPI:', fastapi.__version__)"
.venv\Scripts\python.exe -c "import uvicorn; print('Uvicorn:', uvicorn.__version__)"
.venv\Scripts\python.exe -c "import sqlalchemy; print('SQLAlchemy:', sqlalchemy.__version__)"
```

#### 重新安装依赖（如果需要）

```bash
cd c:/Users/talen/Documents/opencode/audit_system

# 升级pip
.venv\Scripts\python.exe -m pip install --upgrade pip

# 重新安装所有依赖
.venv\Scripts\python.exe -m pip install -r requirements.txt --force-reinstall

# 验证安装
.venv\Scripts\python.exe -m pip list | findstr fastapi uvicorn sqlalchemy
```

---

### 步骤5: 检查环境配置

```bash
cd c:/Users/talen/Documents/opencode/audit_system

# 检查.env文件是否存在
if exist .env (
    echo [成功] .env文件存在
    type .env
) else (
    echo [警告] .env文件不存在，使用默认配置
)
```

**环境变量配置（如果需要修改）**：

创建或编辑 `.env` 文件：
```env
# 服务器配置
HOST=127.0.0.1
PORT=8080
DEBUG=True

# 数据库配置
DATABASE_URL=sqlite:///./audit_system.db

# API密钥（可选）
SECRET_KEY=your-secret-key-here
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
```

---

### 步骤6: 数据库初始化（可选）

```bash
cd c:/Users/talen/Documents/opencode/audit_system

# 快速初始化（创建管理员账户和示例数据）
.venv\Scripts\python.exe quick_init.py

# 或完整初始化
.venv\Scripts\python.exe init_database.py
```

**默认登录凭据**：
- 用户名: `admin`
- 密码: `admin123`

> ⚠️ **安全提示**: 登录后请立即修改密码！

---

### 步骤7: 启动服务

#### 方法1: 使用启动脚本（推荐）

```bash
cd c:/Users/talen/Documents/opencode/audit_system
start.bat
```

#### 方法2: 使用虚拟环境直接启动

```bash
cd c:/Users/talen/Documents/opencode/audit_system
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8080 --reload
```

#### 方法3: 生产模式启动（无重载）

```bash
.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8080 --workers 4
```

---

### 步骤8: 验证服务启动

#### 检查控制台输出

**预期输出**：
```
INFO:     Uvicorn running on http://127.0.0.1:8080 (Press CTRL+C to quit)
INFO:     Started reloader process [xxxx] using WatchFiles
INFO:     Started server process [xxxx]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
INFO:     静态文件挂载成功: c:\Users\talen\Documents\opencode\audit_system\app\static
```

#### 验证服务响应

在浏览器或使用curl访问：

```bash
# 健康检查
curl http://127.0.0.1:8080/health

# 访问主页
curl http://127.0.0.1:8080/

# API文档
# 浏览器打开: http://127.0.0.1:8080/docs
```

**预期响应**（健康检查）：
```json
{
  "status": "healthy",
  "timestamp": "2026-03-09T...",
  "version": "1.0.0"
}
```

---

## 🔍 故障排查

### 问题1: 端口8080已被占用

**症状**：
```
Error: [Errno 48] Address already in use
```

**解决方案**：
```bash
# 查找占用端口的进程
netstat -ano | findstr :8080

# 停止进程（将<PID>替换为实际ID）
taskkill /PID <PID> /F

# 如果端口一直被占用，更换端口
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8081 --reload
```

---

### 问题2: 虚拟环境不存在或损坏

**症状**：
```
无法找到 .venv\Scripts\python.exe
```

**解决方案**：
```bash
cd c:/Users/talen/Documents/opencode/audit_system

# 删除旧的虚拟环境
rmdir /s /q .venv

# 创建新的虚拟环境
python -m venv .venv --clear

# 激活虚拟环境
.venv\Scripts\activate

# 升级pip
python -m pip install --upgrade pip

# 安装依赖
python -m pip install -r requirements.txt
```

---

### 问题3: 依赖包导入错误

**症状**：
```
ModuleNotFoundError: No module named 'fastapi'
```

**解决方案**：
```bash
cd c:/Users/talen/Documents/opencode/audit_system

# 重新安装依赖
.venv\Scripts\python.exe -m pip install -r requirements.txt

# 验证安装
.venv\Scripts\python.exe -c "import fastapi; print(fastapi.__version__)"
```

---

### 问题4: 数据库错误

**症状**：
```
OperationalError: no such table: users
```

**解决方案**：
```bash
cd c:/Users/talen/Documents/opencode/audit_system

# 删除旧数据库
del audit_system.db

# 重新初始化
.venv\Scripts\python.exe quick_init.py
```

---

### 问题5: 静态文件无法加载

**症状**：
- 页面无样式
- 控制台显示404错误

**解决方案**：
```bash
# 访问测试页面验证
http://127.0.0.1:8080/test

# 检查浏览器控制台
# 查看Network标签页，确认静态文件状态码为200

# 如果仍有问题，检查app/main.py中的静态文件挂载配置
```

---

### 问题6: 中文显示乱码

**症状**：
- 页面中文显示为乱码

**解决方案**：
```bash
# 1. 检查HTML编码声明
# 确认包含: <meta charset="UTF-8">

# 2. 检查浏览器编码
# 右键 -> 编码 -> UTF-8

# 3. 清除浏览器缓存
# Ctrl + Shift + R
```

---

## 📝 环境配置说明

### Python版本要求
- **最低版本**: Python 3.12.0
- **推荐版本**: Python 3.12.x

### 核心依赖
```txt
fastapi>=0.115.0,<0.116.0
uvicorn[standard]>=0.29.0,<0.31.0
sqlalchemy[asyncio]>=2.0.0,<3.0.0
pydantic>=2.8.2,<3.0.0
```

### 数据库配置
- **开发环境**: SQLite（默认）
- **生产环境**: 推荐PostgreSQL

### 静态文件路径
- **位置**: `app/static/`
- **挂载点**: `/static/`
- **CSS文件**: `app/static/css/`
- **JS文件**: `app/static/js/`

---

## 💾 数据库管理

### 初始化数据库

```bash
# 快速初始化（推荐）
python quick_init.py

# 完整初始化
python init_database.py
```

### 删除数据库

```bash
cd c:/Users/talen/Documents/opencode/audit_system
del audit_system.db
del audit_system.db-journal
```

### 数据库备份（SQLite）

```bash
# 复制数据库文件
copy audit_system.db audit_system_backup_%date:~0,4%%date:~5,2%%date:~8,2%.db
```

---

## 🌐 服务访问地址

| 服务 | URL |
|------|-----|
| **主页** | http://127.0.0.1:8080/ |
| **API文档** | http://127.0.0.1:8080/docs |
| **ReDoc文档** | http://127.0.0.1:8080/redoc |
| **健康检查** | http://127.0.0.1:8080/health |
| **CSS测试页** | http://127.0.0.1:8080/css-test |
| **前端测试页** | http://127.0.0.1:8080/test |

---

## 📊 启动检查清单

使用此清单确保服务正常启动：

- [ ] 已停止旧的服务进程
- [ ] 端口8080已释放
- [ ] 清理了缓存和临时文件
- [ ] 虚拟环境存在且正常
- [ ] Python版本 >= 3.12.0
- [ ] 核心依赖已安装
- [ ] .env配置文件正确
- [ ] 数据库已初始化（如需要）
- [ ] 服务启动无错误
- [ ] 控制台显示"Application startup complete"
- [ ] 健康检查返回正常
- [ ] 主页可以访问
- [ ] 静态文件加载正常
- [ ] API文档可以访问

---

## 📚 相关文档

- **启动成功总结**: `STARTUP_SUCCESS.md`
- **服务访问指南**: `SERVICE_ACCESS_GUIDE.md`
- **前端问题诊断**: `FRONTEND_DIAGNOSIS.md`
- **CSS修复指南**: `CSS_FIX_GUIDE.md`
- **部署指南**: `DEPLOYMENT_GUIDE.md`

---

## 🎯 快速参考命令

```bash
# 完整重启流程（一键执行）
cd c:/Users/talen/Documents/opencode/audit_system
taskkill /F /IM python.exe 2>nul & python -m venv .venv --clear & .venv\Scripts\python.exe -m pip install -r requirements.txt --quiet & .venv\Scripts\python.exe quick_init.py & start.bat

# 仅重启服务（快速）
cd c:/Users/talen/Documents/opencode/audit_system
taskkill /F /IM python.exe 2>nul & start.bat

# 检查服务状态
curl http://127.0.0.1:8080/health

# 查看日志
type logs\app.log 2>nul
```

---

## ✅ 成功标准

服务成功启动的标准：

- ✅ 控制台显示"Application startup complete"
- ✅ 健康检查返回200状态码
- ✅ 主页可以正常访问
- ✅ 静态文件加载正常（状态码200）
- ✅ API文档可以访问
- ✅ 浏览器控制台无JavaScript错误
- ✅ 中文内容显示正常，无乱码

---

**文档版本**: 1.0.0  
**最后更新**: 2026-03-09  
**维护者**: AI Assistant
