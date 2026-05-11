# 审计系统 v3.1.0 部署指南

## 目录

1. [系统要求](#1-系统要求)
2. [快速开始](#2-快速开始)
3. [详细安装步骤](#3-详细安装步骤)
4. [配置说明](#4-配置说明)
5. [启动与停止](#5-启动与停止)
6. [常见问题](#6-常见问题)
7. [生产环境部署](#7-生产环境部署)

---

## 1. 系统要求

### 1.1 硬件要求

| 项目 | 最低要求 | 推荐配置 |
|------|----------|----------|
| CPU | 4核心 | 8核心及以上 |
| 内存 | 8GB | 16GB及以上 |
| 磁盘空间 | 20GB | 50GB及以上（含模型文件） |
| 网络 | 需要网络连接（安装依赖） | - |

### 1.2 软件要求

| 软件 | 版本要求 | 说明 |
|------|----------|------|
| Python | **3.12.x（必须）** | 不支持其他版本 |
| Tesseract OCR | 5.0+ | OCR功能必需 |
| Git | 最新版 | 版本控制（可选） |

### 1.3 支持的操作系统

- **Windows**: Windows 10/11 (64位)
- **Linux**: Ubuntu 20.04+, CentOS 8+, Debian 11+
- **macOS**: macOS 12+ (Intel/Apple Silicon)

---

## 2. 快速开始

### 2.1 Windows用户

1. **安装Python 3.12**
   - 下载: https://www.python.org/downloads/release/python-3120/
   - 选择 "Windows installer (64-bit)"
   - 安装时勾选 "Add Python to PATH"

2. **运行启动脚本**
   ```batch
   双击运行 "启动系统.bat"
   ```

3. **访问系统**
   - 服务地址: http://127.0.0.1:8002
   - API文档: http://127.0.0.1:8002/docs

### 2.2 Linux/macOS用户

```bash
# 1. 克隆项目
git clone <项目地址>
cd audit_system

# 2. 安装依赖
pip install -r requirements.txt

# 3. 初始化数据库
python init_database.py

# 4. 启动服务
python start_server.py
```

---

## 3. 详细安装步骤

### 3.1 Python 3.12 安装

#### Windows

1. 访问 Python 官网下载页面
2. 下载 Python 3.12.x Windows installer (64-bit)
3. 运行安装程序，**务必勾选以下选项**:
   - ✅ Add Python 3.12 to PATH
   - ✅ Install pip
4. 验证安装:
   ```batch
   python --version
   # 输出: Python 3.12.x
   ```

#### Linux (Ubuntu/Debian)

```bash
# 添加 deadsnakes PPA
sudo add-apt-repository ppa:deadsnakes/ppa
sudo apt update

# 安装 Python 3.12
sudo apt install python3.12 python3.12-venv python3.12-dev

# 验证
python3.12 --version
```

#### macOS

```bash
# 使用 Homebrew
brew install python@3.12

# 验证
python3.12 --version
```

### 3.2 Tesseract OCR 安装

#### Windows

1. 下载 Tesseract: https://github.com/UB-Mannheim/tesseract/wiki
2. 安装到默认路径: `C:\Program Files\Tesseract-OCR`
3. 添加到系统 PATH 环境变量

#### Linux

```bash
sudo apt install tesseract-ocr tesseract-ocr-chi-sim
```

#### macOS

```bash
brew install tesseract tesseract-lang
```

### 3.3 项目环境配置

```bash
# 进入项目目录
cd audit_system

# 安装依赖
pip install -r requirements.txt

# 初始化数据库
python init_database.py
```

---

## 4. 配置说明

### 4.1 环境变量配置

创建 `.env` 文件（可选）:

```env
# 服务配置
HOST=127.0.0.1
PORT=8002
DEBUG=false

# AI模型配置
DEEPSEEK_API_KEY=your_api_key
OPENAI_API_KEY=your_api_key

# OCR配置
TESSERACT_PATH=C:\Program Files\Tesseract-OCR\tesseract.exe

# Hugging Face 镜像源
HF_ENDPOINT=https://hf-mirror.com
```

### 4.2 配置文件结构

```
audit_system/
├── .env                    # 环境变量配置
├── .venv/                  # 虚拟环境目录（可选）
├── requirements.txt        # 依赖清单
├── pyproject.toml          # 项目配置
└── app/
    ├── core/
    │   ├── config.py       # 核心配置
    │   └── logger.py       # 日志配置
    └── data/
        └── audit_rules.json # 审计规则数据
```

---

## 5. 启动与停止

### 5.1 启动服务

#### Windows

**推荐启动方式**:
```batch
# 方式1: 双击启动脚本
启动系统.bat

# 方式2: 命令行启动
python start_server.py

# 方式3: 直接运行主程序
python app/main.py
```

#### Linux/macOS

```bash
# 方式1: 使用启动脚本
python start_server.py

# 方式2: 直接运行主程序
python app/main.py
```

### 5.2 停止服务

- 按 `Ctrl + C` 停止服务

### 5.3 后台运行（Linux/macOS）

```bash
# 使用 nohup
nohup python app/main.py &

# 使用 systemd（推荐生产环境）
# 创建 /etc/systemd/system/audit-system.service
```

---

## 6. 常见问题

### 6.1 Python版本问题

**问题**: 提示 Python 版本不匹配

**解决方案**:
1. 确认安装的是 Python 3.12.x
2. 检查 PATH 环境变量
3. 使用 `py -3.12` (Windows) 或 `python3.12` (Linux/macOS) 指定版本

### 6.2 依赖安装失败

**问题**: pip install 失败

**解决方案**:
```bash
# 使用国内镜像
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 或配置 pip.ini/pip.conf
[global]
index-url = https://pypi.tuna.tsinghua.edu.cn/simple
```

### 6.3 OCR功能不可用

**问题**: 提示 Tesseract 未安装

**解决方案**:
1. 安装 Tesseract OCR
2. 配置环境变量
3. 重启服务

### 6.4 端口被占用

**问题**: 8002 端口被占用

**解决方案**:
```bash
# Windows - 查找并结束占用进程
netstat -ano | findstr :8002
taskkill /PID <进程ID> /F

# Linux/macOS
lsof -i :8002
kill -9 <PID>
```

---

## 7. 生产环境部署

### 7.1 使用 Gunicorn + Uvicorn

```bash
# 安装 Gunicorn
pip install gunicorn

# 启动（多进程）
gunicorn app.main:app -w 4 -k uvicorn.workers.UvicornWorker -b 0.0.0.0:8002
```

### 7.2 使用 Docker

```bash
# 构建镜像
docker build -t audit-system:3.1.0 .

# 运行容器
docker run -d -p 8002:8002 --name audit-system audit-system:3.1.0
```

### 7.3 使用 Docker Compose

```bash
# 启动服务
docker-compose up -d

# 停止服务
docker-compose down
```

### 7.4 使用 Nginx 反向代理

```nginx
server {
    listen 80;
    server_name audit.example.com;

    location / {
        proxy_pass http://127.0.0.1:8002;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        
        # 文件上传大小限制
        client_max_body_size 1G;
    }
}
```

### 7.5 安全建议

1. **启用 HTTPS**: 使用 Let's Encrypt 或自签名证书
2. **配置防火墙**: 仅开放必要端口
3. **定期备份**: 备份配置文件和数据
4. **日志监控**: 配置日志轮转和监控告警
5. **访问控制**: 使用系统内置的身份认证机制

---

## 附录

### A. 命令速查表

| 命令 | 说明 |
|------|------|
| `pip install -r requirements.txt` | 安装依赖 |
| `python init_database.py` | 初始化数据库 |
| `python start_server.py` | 启动服务 |
| `python app/main.py` | 直接运行主程序 |
| `启动系统.bat` | Windows一键启动 |

### B. 目录结构

```
audit_system/
├── app/                    # 应用主目录
│   ├── api/               # API路由
│   ├── audit/             # 审计核心模块
│   ├── auth/              # 认证模块
│   ├── core/              # 核心模块
│   ├── data/              # 数据文件
│   ├── database/          # 数据库模块
│   ├── deep_learning/     # 深度学习模块
│   ├── services/          # 业务服务
│   ├── static/            # 静态文件
│   ├── templates/         # 前端模板
│   └── utils/             # 工具函数
├── 审计取证/                  # 审计文档数据
├── tests/                 # 测试文件
├── start_server.py        # 启动脚本
├── init_database.py       # 数据库初始化
├── requirements.txt       # 依赖清单
├── Dockerfile             # Docker配置
├── docker-compose.yml     # Docker编排
└── pyproject.toml         # 项目配置
```

### C. 技术支持

- **文档**: https://audit-system.readthedocs.io
- **问题反馈**: https://github.com/audit-system/audit-system/issues
- **邮箱**: support@auditsystem.com
