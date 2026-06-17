#!/bin/bash
set -e

# 端口优先级: $PORT 环境变量 > 默认 8000
export PORT="${PORT:-8000}"
echo "Starting application on port ${PORT}..."

# 数据库迁移
echo "Running database migrations..."
alembic upgrade head || echo "Migration skipped (no DB or already up-to-date)"

# 数据目录
mkdir -p /app/data /app/data/chroma /app/output /app/logs

echo "Starting uvicorn on 0.0.0.0:${PORT}..."
exec python -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT}"