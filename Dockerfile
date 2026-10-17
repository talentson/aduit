# 审计系统 Dockerfile (后端镜像)
#
# 多阶段构建: 依赖缓存 + 运行时最小化
#
# P0 修复说明 (2026-10-16):
#   1. 原 line 73 `COPY ... alembic ./alembic 2>/dev/null || true` 是非法语法。
#      COPY 指令由 Dockerfile 解析器处理(非 shell)，`2>/dev/null` 与 `||` 会被
#      当成构建上下文字节 → `docker build` 必然失败。已改为合法 COPY。
#   2. 原 Dockerfile 用一份手写的、未 pin 版本的 pip 列表，且完全不 COPY
#      requirements.txt，导致 python-docx / pandas / PyMuPDF / numpy / openpyxl /
#      python-pptx / pdfplumber / pypdf / defusedxml / celery / bs4 全部缺失。
#      而 app/ 中有 19 个文件 import docx、10 个 import pandas、5 个 import fitz
#      —— 文档解析(本系统核心能力)一调用即 ImportError。
#      现统一以 requirements.txt 为依赖单一事实来源。
#   3. 补齐运行期必需但此前未 COPY 的 alembic.ini / knowledge_base/ / assets/。
#      knowledge_base/ 内含 4 个种子 JSON(regulations/cases/methods/issues)，
#      缺失会导致知识库启动为空。
#   4. --workers 原为硬编码 2，与 app/main.py:481 `workers=1  # 单 worker 避免
#      SQLite 锁` 直接冲突，且默认 DATABASE_URL 是 SQLite → 写锁竞争/文件损坏。
#      现改为 WORKERS 环境变量，默认 1。
#   5. --forwarded-allow-ips 原为 `*`，信任任意代理的 X-Forwarded-For，
#      可伪造客户端 IP，进而绕过按 IP 计数的限流与暴力破解锁定(依赖
#      auth.py:116 _client_ip)。现改为 FORWARDED_ALLOW_IPS 环境变量，默认仅本机。
#
# 与 Dockerfile.prod 的分工:
#   Dockerfile      — 后端单体镜像(不含前端)，用于本地/compose/CI
#   Dockerfile.prod — 后端 + 前端多阶段，用于生产 compose(前端构建产物落到 static/dist)

# 必须声明在首个 FROM 之前，FROM 里的 ${VAR} 才能取到值（默认值语法虽可用，
# 但不声明会让 BuildKit 发出 UndefinedVar 警告并使基线不确定）。
# 与 .python-version / pyproject requires-python 保持一致。
ARG PYTHON_VERSION=3.12

# ---------- Stage 1: 依赖构建 ----------
FROM python:${PYTHON_VERSION:-3.12}-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# 构建期系统依赖(仅编译 wheel 需要，运行期不需要)
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        gcc \
        g++ \
        libffi-dev \
        libssl-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

# 先只拷依赖清单以利用 Docker 层缓存
COPY requirements.txt ./

RUN pip install --prefix=/install --no-cache-dir -r requirements.txt

# ---------- Stage 2: 运行期 ----------
FROM python:${PYTHON_VERSION:-3.12}-slim AS runtime

# 单 worker 是 SQLite 的硬性要求(见上方说明 4)。
# 切到 PostgreSQL 后可调高，但需同时确认 DATABASE_URL 已是 postgresql+asyncpg://。
ARG WORKERS=1
ARG FORWARDED_ALLOW_IPS=127.0.0.1

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    APP_HOME=/app \
    PORT=8000 \
    WORKERS=${WORKERS} \
    FORWARDED_ALLOW_IPS=${FORWARDED_ALLOW_IPS}

# 运行期系统依赖
RUN apt-get update && apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-chi-sim \
        libpq5 \
        curl \
        dumb-init \
    && rm -rf /var/lib/apt/lists/*

# 非 root 运行
RUN groupadd -r audit && useradd -r -g audit -d /app -s /sbin/nologin audit

WORKDIR $APP_HOME

COPY --from=builder /install /usr/local

# 应用代码与运行期数据文件
COPY --chown=audit:audit app        ./app
COPY --chown=audit:audit scripts    ./scripts
COPY --chown=audit:audit alembic     ./alembic
COPY --chown=audit:audit alembic.ini ./alembic.ini
COPY --chown=audit:audit requirements.txt ./requirements.txt
# 知识库种子数据(4 个 JSON)——缺失会导致知识库为空
COPY --chown=audit:audit knowledge_base ./knowledge_base
# 静态资源
COPY --chown=audit:audit assets      ./assets
COPY --chown=audit:audit static      ./static

# 数据目录(config.py 会在运行时自动创建，这里预建以保证 audit 用户可写)
RUN mkdir -p /app/data/chroma /app/output /app/outputs /app/uploads /app/logs \
    && chown -R audit:audit /app

USER audit

EXPOSE 8000

# 使用 main.py 中最外层的轻量探针: 不依赖 DB / LLM / 向量库，任何依赖挂掉时
# 它仍能返回 200，避免依赖抖动引发容器被杀。
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD curl -fsS http://127.0.0.1:${PORT}/api/_health_ping || exit 1

ENTRYPOINT ["dumb-init", "--"]
CMD ["sh", "-c", "python -m uvicorn app.main:app \
     --host 0.0.0.0 --port ${PORT} \
     --workers ${WORKERS} \
     --proxy-headers \
     --forwarded-allow-ips \"${FORWARDED_ALLOW_IPS}\" \
     --access-log \
     --log-level info"]
