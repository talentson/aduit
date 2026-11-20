# 审计工作平台 (Audit System v7.1.0)

专业审计文档分析、问题识别、知识库管理与报告生成系统。基于 FastAPI + SQLAlchemy + Chroma 构建,支持本地大模型与云端 LLM 协同。

## ✨ 核心能力

| 能力 | 描述 |
| --- | --- |
| 📑 文档分析 | Word/Excel/PDF/图片 OCR,自动识别审计问题 |
| 🔍 知识库 | 法规/案例/方法/问题四类,关键词+向量混合检索 |
| 🤖 AI 对话 | LLM 集成(OpenAI/Ollama),含 fallback 与降级 |
| 📊 报告生成 | 模板化报告(工作底稿/正式报告),多格式导出 |
| 🔐 安全合规 | JWT + bcrypt + MFA(TOTP) + 审计日志 + PII 脱敏 |
| 📈 可观测性 | Prometheus 指标 + 结构化日志 + 健康检查 |
| 🛡️ 高可用 | 限流/熔断/重试/幂等/防爬/数据脱敏 |
| 🚀 性能 | 见下方「性能基准」实测说明 |

> ⚠️ **能力现状说明（诚实披露）**：上表描述的是设计意图，其中几项与当前代码存在
> 已知差距，正在修复中，详见 [KNOWN_GAPS.md](docs/KNOWN_GAPS.md)。

## 🚀 快速开始 (Quick Start)

### 方式一:Docker (推荐)

```bash
# 1. 克隆
git clone <repo> && cd audit-system

# 2. 配置
cp .env.example .env
SECRET_KEY=$(python -c "import secrets; print(secrets.token_urlsafe(43))")
echo "SECRET_KEY=$SECRET_KEY" >> .env

# 3. 启动
docker-compose up -d

# 4. 验证
curl http://localhost:8000/api/_health_ping
# 应返回: {"status":"ok"}

# 5. 登录
# 用户名: admin
# 密码: 见下方"默认凭据"一节 —— 未配置 DEFAULT_ADMIN_PASSWORD 时是随机生成并
#       写入 data/.generated_admin_password 的值，不是某个固定口令。
```

### 方式二:本地 Python

```bash
# 1. 安装 Python 3.12+
# 2. 安装依赖
pip install -e .

# 3. 启动
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 或使用脚本
python scripts/quick_start.py
```

## 📂 目录结构

```
audit-system/
├── app/
│   ├── api/              # 路由层(薄路由 + 委托)
│   ├── core/             # 核心工具(config, middleware, security...)
│   ├── infrastructure/   # 数据库、ORM、Repository
│   ├── security/         # 审计日志、PII、脱敏
│   ├── services/         # 业务服务层
│   └── main.py           # 应用入口
├── scripts/              # 运维/测试/导入脚本
├── tests/                # 自动化测试
├── docs/                 # 详细文档
│   ├── ARCHITECTURE.md
│   ├── DEPLOYMENT.md
│   ├── OPERATIONS.md
│   └── PRODUCTION_CHECKLIST.md
├── .github/workflows/    # CI 配置
├── Dockerfile            # 容器构建
└── docker-compose.yml    # 容器编排
```

## 🧪 测试

```bash
pytest tests/ -v                    # 全部（登记收集 2700 项，collection 约 3s）
pytest tests/ -m "not slow"         # 跳过慢速
pytest tests/ -m smoke              # 冒烟
pytest tests/ -m integration        # 集成
pytest tests/ --cov=app             # 覆盖率（pyproject 设 fail_under=80）
```

> ⚠️ 本节原标题为"测试 (150 轮回归)"，并列出了 `scripts/test_r26_35_e2e.py` 等
> 9 个脚本。**这些脚本在仓库里不存在**，也没有任何 CI job 引用它们；
> 同理，CLAUDE.md 旧稿的同类命令也无效。真实可运行的是上面这套 marker 选择，
> 详见 [KNOWN_GAPS.md](docs/KNOWN_GAPS.md) 的"实测校正"小节。

## 📖 关键文档

- [ARCHITECTURE.md](docs/ARCHITECTURE.md) - 架构总览
- [DEPLOYMENT.md](docs/DEPLOYMENT.md) - 部署指南
- [OPERATIONS.md](docs/OPERATIONS.md) - 运维手册
- [PRODUCTION_CHECKLIST.md](docs/PRODUCTION_CHECKLIST.md) - 上线清单

## 🌐 API 文档

启动后访问:

- Swagger UI: <http://localhost:8000/api/docs>
- ReDoc: <http://localhost:8000/api/redoc>
- OpenAPI JSON: <http://localhost:8000/api/openapi.json>

## 🔑 默认凭据

管理员账号由 `app/scripts/bootstrap.py` 在启动时自动创建。密码来源取决于配置：

| 场景 | 密码 |
| --- | --- |
| 已设置 `DEFAULT_ADMIN_PASSWORD` | 使用该值 |
| 未设置（开发/测试环境） | **随机生成**，写入 `data/.generated_admin_password`，同时打印警告日志 |
| 未设置（`ENV=production`） | **拒绝启动**，必须显式设置 |

⚠️ 因此**管理员**不存在"某个写死在全仓的默认密码"这种全局固定凭据。若你的 `.env` 里把
`DEFAULT_ADMIN_PASSWORD` 设成了某个具体值，那是你自己配置的；项目本身不再内置它。
（这句只覆盖 `admin`。`app/scripts/bootstrap.py` 仍会在 **development/test** 里建一个演示
`auditor` 账号，它的口令今天还是源码里的一处字面量 —— D4 已如实登记，见
`.superpowers/d4/D4_report.md`；它只在 `env` 是 development/test **或 `debug=True`** 时才创建
—— 也就是说"生产环境但开着 debug"这台机也会拿到这个演示账号，这条口径本身要记住。）
（本 README 从前在这里贴过那个出厂值 —— 文档不该印凭据值，同一条口径见 `docs/DEPLOYMENT.md`
 的「默认登录」一节；需要那个形状的人读 `tests/conftest.py` 里 setdefault 的那一行即可。）

本地开发获取密码：

```bash
# 首次启动后读取自动生成的密码
cat data/.generated_admin_password
```

生产环境必须显式配置强密码（`app/core/config.py` 在 `is_production` 时强制校验）：

```bash
DEFAULT_ADMIN_PASSWORD=<强密码>   # 满足大小写+数字+特殊字符，>=8 位
```

## 📊 性能基准

下表是历史实测数据（本地 Windows + SQLite），**采集于架构调整之前**。

| 端点 | QPS | P50 | P99 |
| --- | --- | --- | --- |
| `/api/_health_ping` | 230+ | < 5ms | < 50ms |
| `/api/v1/knowledge/regulations` | 280+ | 70ms | 100ms |
| `/api/v1/knowledge/list-cursor` | 200+ | 80ms | 180ms |

> ⚠️ **这些数字不能代表文档处理路径的当前表现。**
> `app/services/document_service.py` 的 `extract_text()` / `analyze_document()`
> 虽声明为 `async`，内部全部同步执行（pdfplumber / PyMuPDF / python-docx /
> openpyxl 解析，含 OCR 降级），未走 `asyncio.to_thread`。由于
> `app/main.py` 为兼容 SQLite 强制单 worker（`workers=1`），一次大文档解析会
> 阻塞整个事件循环，连带 `/api/_health_ping`、`/readyz` 一起超时。
>
> 上述端点均为纯读接口，不经过该路径，因此不受影响；但**不要据此推断文档分析
> 接口的延迟**。修复计划见 `docs/KNOWN_GAPS.md`。

## 🛠️ 技术栈

- **后端**: FastAPI 0.115+, SQLAlchemy 2.0+ async, Pydantic 2.8+
- **数据库**: SQLite (默认) / PostgreSQL
- **向量库**: ChromaDB
- **缓存**: Redis (可选,内置内存缓存)
- **LLM**: OpenAI 兼容 (DeepSeek/OpenAI) / Ollama / Mock
- **认证**: JWT + bcrypt
- **监控**: Prometheus (text format)
- **部署**: Docker + Docker Compose + GitHub Actions

## 🤖 Ollama 本地模型(可选)

```bash
# 安装: https://ollama.com/download
# 拉取模型
ollama pull qwen2.5:3b

# 配置 .env
LLM_PROVIDER=ollama
CHAT_MODEL=qwen2.5:3b
```

## 📜 许可证

MIT
