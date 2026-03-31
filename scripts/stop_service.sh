#!/bin/bash
# ==============================================================================
# 审计工作平台 v4.0.0 - 停止服务脚本
# ==============================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="${SCRIPT_DIR}"
PID_FILE="${PROJECT_ROOT}/.service.pid"

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

log_info() {
    echo -e "${BLUE}ℹ${NC} $1"
}

log_success() {
    echo -e "${GREEN}✓${NC} $1"
}

log_warning() {
    echo -e "${YELLOW}⚠${NC} $1"
}

log_error() {
    echo -e "${RED}✗${NC} $1"
}

echo ""
echo "=========================================="
echo "  停止审计工作平台服务"
echo "=========================================="
echo ""

if [[ ! -f "${PID_FILE}" ]]; then
    log_warning "未找到服务PID文件"
    log_info "服务可能未运行"
    exit 0
fi

PID=$(cat "${PID_FILE}")

if ps -p ${PID} > /dev/null 2>&1; then
    log_info "正在停止服务 (PID: ${PID})..."
    
    # 尝试优雅停止
    kill ${PID}
    
    # 等待进程结束
    for i in {1..10}; do
        if ! ps -p ${PID} > /dev/null 2>&1; then
            log_success "服务已停止"
            rm "${PID_FILE}"
            exit 0
        fi
        sleep 1
        echo -n "."
    done
    
    # 如果还没停止，强制终止
    echo ""
    log_warning "服务未响应，强制终止..."
    kill -9 ${PID}
    rm "${PID_FILE}"
    log_success "服务已强制停止"
else
    log_warning "服务进程不存在"
    rm "${PID_FILE}"
fi

echo ""
log_success "服务已完全停止"
