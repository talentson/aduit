#!/bin/bash
set -e

# 端口优先级: $PORT 环境变量 > 默认 8000
export PORT="${PORT:-8000}"
echo "Starting application on port ${PORT}..."

# 数据库迁移
# 不再写成 `alembic upgrade head || echo "Migration skipped"`：那会在迁移真的
# 失败时（连不上库、DDL 报错、版本链断裂）照常把服务拉起来，让"带着空 schema
# 或落后 schema 运行"成为静默常态。set -e 已生效，迁移失败即启动失败。
# 多副本/多容器并发执行由 alembic/env.py 的 PostgreSQL advisory lock 串行化。
echo "Running database migrations..."
alembic upgrade head

# 数据目录
mkdir -p /app/data /app/data/chroma /app/output /app/logs

# If a command was provided (e.g. celery worker/beat from compose/k8s),
# honor it; otherwise fall back to the default uvicorn server.
if [ "$#" -gt 0 ]; then
  echo "Executing provided command: $*"
  exec "$@"
fi

echo "Starting uvicorn on 0.0.0.0:${PORT}..."

# 代理信任配置 (P1-5 相关):
#   默认不启用 --proxy-headers。此时 request.client.host 是直连方(容器网络里是
#   nginx 容器 IP)，意味着所有用户共享同一个 IP → 按 IP 计数的限流退化为全局限流，
#   审计日志也拿不到真实客户端 IP。
#   启用后必须用 FORWARDED_ALLOW_IPS 显式声明可信代理。
#   ⚠️ 切勿设为 `*`：那样任何客户端都能伪造 X-Forwarded-For，
#      直接绕过暴力破解锁定(auth.py:116 _client_ip)与限流中间件。
#   容器内常用取值: docker bridge 网段，或直接写 nginx 的服务名网段。
UVICORN_PROXY_ARGS=()
if [ -n "${FORWARDED_ALLOW_IPS:-}" ]; then
  echo "Trusting X-Forwarded-For from: ${FORWARDED_ALLOW_IPS}"
  UVICORN_PROXY_ARGS+=(--proxy-headers "--forwarded-allow-ips=${FORWARDED_ALLOW_IPS}")
else
  echo "FORWARDED_ALLOW_IPS not set - client IP will be the direct peer (nginx)."
  echo "Set it to your trusted proxy subnet if you need real client IPs."
fi

# WORKERS 默认 1: main.py:481 明确说明 SQLite 不支持多 worker(写锁)。
# 确认 DATABASE_URL 已切到 postgresql+asyncpg:// 后才建议调高。
exec python -m uvicorn app.main:app \
  --host 0.0.0.0 --port "${PORT}" \
  --workers "${WORKERS:-1}" \
  ${UVICORN_PROXY_ARGS[@]+"${UVICORN_PROXY_ARGS[@]}"}
