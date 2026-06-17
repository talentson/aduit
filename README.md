# 审计工作平台 (Audit System v7.0.0)

专业审计文档分析、问题识别、知识库管理与报告生成系统。基于 FastAPI + SQLAlchemy + Chroma 构建,支持本地大模型与云端 LLM 协同。

## ✨ 核心能力

| 能力 | 描述 |
| --- | --- |
| 📑 文档分析 | Word/Excel/PDF/图片 OCR,自动识别审计问题 |
| 🔍 知识库 | 法规/案例/方法/问题四类,关键词+向量混合检索 |
| 🤖 AI 对话 | LLM 集成(OpenAI/Ollama),含 fallback 与降级 |
| 📊 报告生成 | 模板化报告(工作底稿/正式报告),多格式导出 |
| 🔐 安全合规 | JWT + bcrypt + 审计日志 + 哈希链 + PII 脱敏 |
| 📈 可观测性 | Prometheus 指标 + 结构化日志 + 健康检查 |
| 🛡️ 高可用 | 限流/熔断/重试/幂等/防爬/数据脱敏 |
| 🚀 性能 | QPS 200+,P99 < 200ms,内存稳定 |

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
# 密码: Audit@2026! (启动日志会显示;首次登录后请立即修改)
```

### 方式二:本地 Python

```bash
# 1. 安装 Python 3.12+
# 2. 安装依赖
pip install -e .

# 3. 启动
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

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

## 🧪 测试 (150 轮回归)

```bash
python scripts/test_r26_35_e2e.py                   # 业务 E2E
python scripts/test_r36_45_e2e.py                   # 工作底稿
python scripts/test_r57_perf_baseline.py            # 性能基线
python scripts/test_r71_90_monitoring_capacity.py   # 监控容量
python scripts/test_r91_100_security_hardening.py   # 安全加固
python scripts/test_r101_110_resilience.py          # 弹性
python scripts/test_r111_120_anti_scraping_masking.py
python scripts/test_r121_130_perf_bottleneck.py     # 性能压测
python scripts/test_r131_140_deployment.py          # 部署
```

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

| 角色 | 用户名 | 密码 |
| --- | --- | --- |
| 管理员 | `admin` | `Audit@2026!` |

⚠️ **生产环境务必在首次登录后修改默认密码。**

## 📊 性能基准

实测(本地 Windows + SQLite):

| 端点 | QPS | P50 | P99 |
| --- | --- | --- | --- |
| `/api/_health_ping` | 230+ | < 5ms | < 50ms |
| `/api/v1/knowledge/regulations` | 280+ | 70ms | 100ms |
| `/api/v1/knowledge/list-cursor` | 200+ | 80ms | 180ms |

并发 200 / 持续负载 / 错误率 < 0.1%。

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
