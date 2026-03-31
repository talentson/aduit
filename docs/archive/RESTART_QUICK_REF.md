# 🔄 项目重启 - 快速参考

## ⚡ 一键重启（推荐）

```bash
restart.bat
```

---

## 📝 快速步骤

### 1. 停止服务
```bash
# 在运行服务的窗口按 Ctrl+C
# 或强制停止
taskkill /F /IM python.exe
```

### 2. 启动服务
```bash
# 方法1: 使用脚本
start.bat

# 方法2: 直接启动
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8080 --reload
```

---

## 🔧 完整重启（如果遇到问题）

```bash
cd c:/Users/talen/Documents/opencode/audit_system

# 1. 停止服务
taskkill /F /IM python.exe

# 2. 清理缓存
rmdir /s /q __pycache__
rmdir /s /q app\__pycache__

# 3. 重新创建虚拟环境（如果需要）
python -m venv .venv --clear

# 4. 安装依赖
.venv\Scripts\python.exe -m pip install -r requirements.txt

# 5. 初始化数据库（可选）
python quick_init.py

# 6. 启动服务
start.bat
```

---

## 🌐 服务地址

| 服务 | URL |
|------|-----|
| 主页 | http://127.0.0.1:8080/ |
| API文档 | http://127.0.0.1:8080/docs |
| 健康检查 | http://127.0.0.1:8080/health |
| 前端测试 | http://127.0.0.1:8080/test |
| CSS测试 | http://127.0.0.1:8080/css-test |

---

## ✅ 启动成功标志

- ✅ 控制台显示 `Application startup complete`
- ✅ 访问 http://127.0.0.1:8080/health 返回正常
- ✅ API文档可以打开
- ✅ 浏览器控制台无错误

---

## 🐛 常见问题

### 端口被占用
```bash
# 查找并停止占用8080端口的进程
netstat -ano | findstr :8080
taskkill /PID <PID> /F
```

### 虚拟环境问题
```bash
# 删除并重建
rmdir /s /q .venv
python -m venv .venv --clear
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 数据库错误
```bash
# 删除并重新初始化
del audit_system.db
python quick_init.py
```

---

## 📚 详细文档

完整指南请查看：`PROJECT_RESTART_GUIDE.md`
