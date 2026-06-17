# 审计系统 Dockerfile (R131)
# 多阶段构建:依赖缓存 + 运行时最小化

# ============ Stage 1: 依赖构建 ============
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# 安装系统依赖(构建期)
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        gcc \
        g++ \
        libffi-dev \
        libssl-dev \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

# 先 copy 依赖清单(利用 Docker 缓存)
COPY pyproject.toml ./
COPY app ./app
COPY scripts ./scripts

# 安装运行时依赖到 /install
RUN pip install --prefix=/install --no-cache-dir \
    fastapi uvicorn[standard] python-multipart \
    sqlalchemy[asyncio] aiosqlite asyncpg alembic \
    pydantic pydantic-settings email-validator \
    jinja2 markdown \
    requests httpx \
    beautifulsoup4 lxml \
    python-jose[cryptography] bcrypt cryptography \
    slowapi redis aiocache \
    openai chromadb \
    jieba aiofiles tenacity loguru python-dotenv psutil \
    pytesseract Pillow

# ============ Stage 2: 运行时 ============
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_HOME=/app \
    PORT=8000 \
    WORKERS=2

# 安装运行时系统依赖(精简)
RUN apt-get update && apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-chi-sim \
        libpq5 \
        curl \
        dumb-init \
    && rm -rf /var/lib/apt/lists/*

# 创建非 root 用户
RUN groupadd -r audit && useradd -r -g audit audit

WORKDIR $APP_HOME

# 从 builder 复制 Python 依赖
COPY --from=builder /install /usr/local

# 复制应用代码
COPY --chown=audit:audit pyproject.toml ./
COPY --chown=audit:audit app ./app
COPY --chown=audit:audit scripts ./scripts
COPY --chown=audit:audit alembic ./alembic 2>/dev/null || true

# 数据目录
RUN mkdir -p /app/data /app/data/chroma /app/logs \
    && chown -R audit:audit /app

USER audit

EXPOSE 8000

# 健康检查
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:${PORT}/api/_health_ping || exit 1

# 启动应用
ENTRYPOINT ["dumb-init", "--"]
CMD ["python", "-m", "uvicorn", "app.main:app", \
     "--host", "0.0.0.0", "--port", "8000", \
     "--workers", "2", \
     "--proxy-headers", \
     "--forwarded-allow-ips", "*", \
     "--access-log", \
     "--log-level", "info"]
