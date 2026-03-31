# 审计工作平台

专业审计文档分析、问题识别与报告生成系统。

## 系统架构

```
audit_system/
├── app/                      # 核心系统代码
│   ├── api/                  # API接口模块
│   ├── audit/                # 审计核心模块
│   ├── auth/                 # 认证模块
│   ├── core/                 # 核心功能模块
│   ├── data/                 # 数据文件
│   ├── database/             # 数据库模块
│   ├── deep_learning/        # 深度学习模块
│   ├── services/             # 服务模块
│   ├── static/               # 静态文件
│   ├── templates/            # 前端模板
│   └── utils/                # 工具函数
├── scripts/                  # 脚本目录
├── tests/                    # 测试文件
├── 审计取证/                  # 审计文档数据
├── 审计法规/                  # 审计法规文档
├── 审计模板/                  # 审计文书模板
├── launcher.py               # 统一启动器
├── start.bat                 # Windows启动脚本
├── start.sh                  # Linux/Mac启动脚本
├── init_database.py          # 数据库初始化
└── requirements.txt          # Python依赖
```

## 核心功能

### 1. 文档分析
- 支持多种文档格式（Word、Excel、PDF等）
- 自动识别审计问题
- 问题分类和严重程度评估

### 2. 问题管理
- 问题列表管理
- 问题状态跟踪
- 问题详情查看

### 3. 报告生成
- 自动生成审计报告
- 支持多种报告类型
- 报告导出功能

### 4. 法规查询
- 审计法规检索
- 法规匹配推荐
- 法规库管理

### 5. 本地大模型
- 支持 Ollama 本地部署
- 默认使用 Qwen 3 8B 模型
- 审计专用 Prompt 模板

## 快速开始

### 方式一：一键启动（推荐）

**Windows:**
```bash
双击运行 start.bat
```

**Linux/Mac:**
```bash
chmod +x start.sh
./start.sh
```

### 方式二：手动启动

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 初始化数据库
python init_database.py

# 3. 启动服务
python launcher.py
```

### 方式三：Docker部署

```bash
# 构建并启动
docker-compose up -d

# 查看日志
docker-compose logs -f
```

## 环境要求

- **Python**: 3.12+
- **操作系统**: Windows 10/11, Linux, macOS
- **内存**: 建议 8GB+（使用本地模型时建议 16GB+）
- **磁盘**: 至少 20GB 可用空间

## 配置说明

1. 复制环境配置模板：
```bash
cp .env.example .env
```

2. 修改 `.env` 文件中的配置：
```ini
# 服务端口
PORT=8080

# 数据库
DATABASE_URL=sqlite+aiosqlite:///./audit_system.db

# JWT密钥（必须修改！）
SECRET_KEY=your-secret-key

# Ollama配置
OLLAMA_HOST=http://localhost:11434
OLLAMA_MODEL=qwen3:8b
```

## Ollama 本地模型

### 安装 Ollama

**Windows:**
下载安装包：https://ollama.com/download

**Linux:**
```bash
curl -fsSL https://ollama.com/install.sh | sh
```

**Mac:**
```bash
brew install ollama
```

### 拉取模型

```bash
# 拉取 Qwen 3 8B 模型
ollama pull qwen3:8b

# 查看已安装模型
ollama list
```

### 运行脚本

```bash
python scripts/setup_ollama.py
```

## API接口

### 认证接口
- `POST /auth/login` - 用户登录
- `POST /auth/register` - 用户注册
- `POST /auth/logout` - 用户登出

### 系统接口
- `GET /health` - 健康检查
- `GET /docs` - API文档
- `GET /monitoring` - 系统监控

## 技术栈

- **后端**: FastAPI, SQLAlchemy, Pydantic
- **前端**: HTML, CSS, JavaScript
- **数据库**: SQLite / PostgreSQL
- **大模型**: Ollama + Qwen 3 8B
- **深度学习**: PyTorch, Transformers

## 项目特点

- **专业简洁**: 去除"AI味"，符合审计行业特点
- **一键启动**: 自动环境检查和依赖安装
- **本地优先**: 支持本地大模型，数据安全可控
- **安全增强**: 密码强度检测，密钥自动管理

## 文档

- [API文档](API文档.md)
- [部署指南](DEPLOYMENT_GUIDE.md)
- [更新日志](CHANGELOG.md)
- [架构分析](ARCHITECTURE_ANALYSIS.md)

## 许可证

MIT License

## 联系方式

- **技术支持**: support@auditsystem.com
- **问题反馈**: https://github.com/audit-system/audit-system/issues
