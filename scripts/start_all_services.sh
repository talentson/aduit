#!/bin/bash
# ==============================================================================
# 审计工作平台 - 服务启动脚本 (兼容 v4 入口,委托 start-all.sh)
# ==============================================================================
# 此脚本为兼容历史入口的薄壳。
# 实际启动逻辑统一在 ./start-all.sh 中。
#
# 用法:
#   bash scripts/start_all_services.sh              # 默认启动
#   bash scripts/start_all_services.sh --dev         # 开发模式
#   bash scripts/start_all_services.sh --check      # 仅检查环境
# ==============================================================================

set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

# 参数透传
EXTRA_ARGS=("$@")

# --check 模式: 委托给 start-all.sh (会输出检查信息)
# --dev 模式: 透传
# 其他: 透传

if [[ "${EXTRA_ARGS[*]:-}" == *"--help"* ]] || [[ "${EXTRA_ARGS[*]:-}" == *"-h"* ]]; then
    cat << EOF
审计工作平台 - 服务启动脚本 (兼容入口)

该脚本已统一委托到 ./start-all.sh

用法:
    bash scripts/start_all_services.sh [任何 start-all.sh 支持的参数]
    bash ./start-all.sh [--no-browser] [--skip-deps] [--port <port>]

端口来源: --port > \$PORT > .env (PORT=) > 默认 8000
EOF
    exit 0
fi

echo "[start_all_services.sh] 该脚本为兼容入口,实际启动逻辑已统一到 ./start-all.sh"
echo "[start_all_services.sh] 转发参数: ${EXTRA_ARGS[*]:-无}"
echo ""

exec "${PROJECT_ROOT}/start-all.sh" "${EXTRA_ARGS[@]}"
