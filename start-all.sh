#!/usr/bin/env bash
# ============================================================
#   Audit System - 一键启动脚本 (Linux/macOS)
#   功能: 检测依赖 -> 启动服务 -> 健康等待 -> 打开浏览器
#   用法: ./start-all.sh [--no-browser] [--skip-deps] [--port <port>]
#   端口来源: --port 参数 > PORT env > .env (PORT=) > 默认 8000
# ============================================================

set -euo pipefail

RED='\033[91m'
GREEN='\033[92m'
YELLOW='\033[93m'
BLUE='\033[94m'
CYAN='\033[96m'
BOLD='\033[1m'
RESET='\033[0m'

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ─── 端口解析 ───
parse_port() {
    local p="${1:-}"
    if [ -n "$p" ] && [[ "$p" =~ ^[0-9]+$ ]]; then
        echo "$p"
        return
    fi
    if [ -n "${PORT:-}" ] && [[ "${PORT}" =~ ^[0-9]+$ ]]; then
        echo "${PORT}"
        return
    fi
    if [ -f "${PROJECT_ROOT}/.env" ]; then
        local env_p
        env_p=$(grep -E "^[[:space:]]*PORT[[:space:]]*=" "${PROJECT_ROOT}/.env" 2>/dev/null | head -1 | sed -E 's/.*=[[:space:]]*([0-9]+).*/\1/')
        if [ -n "$env_p" ]; then
            echo "$env_p"
            return
        fi
    fi
    echo "8000"
}

SKIP_BROWSER=false
SKIP_DEPS=false
CLI_PORT=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --no-browser) SKIP_BROWSER=true; shift ;;
        --skip-deps) SKIP_DEPS=true; shift ;;
        --port) CLI_PORT="${2:-}"; shift 2 ;;
        --port=*) CLI_PORT="${1#*=}"; shift ;;
        --help|-h)
            echo "用法: $0 [--no-browser] [--skip-deps] [--port <port>]"
            echo "  端口来源: --port > \$PORT > .env (PORT=) > 默认 8000"
            exit 0
            ;;
        *) echo -e "${RED}未知参数: $1${RESET}"; exit 1 ;;
    esac
done

BACKEND_PORT="$(parse_port "$CLI_PORT")"
FRONTEND_PORT=5173
REDIS_PORT=6379
PG_PORT=5432
OLLAMA_PORT=11434
HEALTH_URL="http://localhost:${BACKEND_PORT}/api/v1/health/"
DOCS_URL="http://localhost:${BACKEND_PORT}/api/docs"
REDOC_URL="http://localhost:${BACKEND_PORT}/api/redoc"

echo -e "${BOLD}$(printf '=%.0s' {1..60})${RESET}"
echo -e "${BOLD}  Audit System v7.0 - 一键启动 (Linux/macOS)${RESET}"
echo -e "${BOLD}  项目路径: ${PROJECT_ROOT}${RESET}"
echo -e "${BOLD}  后端端口: ${BACKEND_PORT}${RESET}"
echo -e "${BOLD}$(printf '=%.0s' {1..60})${RESET}"
echo ""

cd "$PROJECT_ROOT"

# 创建必要目录
mkdir -p logs

echo -e "${BLUE}[1/8] 端口冲突检测...${RESET}"
CONFLICTS=0
declare -A PORT_MAP=(
    [$BACKEND_PORT]="Backend API"
    [$FRONTEND_PORT]="Frontend Dev"
    [$REDIS_PORT]="Redis"
    [$PG_PORT]="PostgreSQL"
    [$OLLAMA_PORT]="Ollama"
)
for port in "${!PORT_MAP[@]}"; do
    if command -v ss &>/dev/null; then
        if ss -tlnp 2>/dev/null | grep -q ":${port} "; then
            echo -e "  ${RED}[!] :${port} (${PORT_MAP[$port]}) 已被占用${RESET}"
            CONFLICTS=$((CONFLICTS+1))
        fi
    elif command -v netstat &>/dev/null; then
        if netstat -tlnp 2>/dev/null | grep -q ":${port} "; then
            echo -e "  ${RED}[!] :${port} (${PORT_MAP[$port]}) 已被占用${RESET}"
            CONFLICTS=$((CONFLICTS+1))
        fi
    fi
done
if [ "$CONFLICTS" -eq 0 ]; then
    echo -e "  ${GREEN}[OK] 所有关键端口空闲${RESET}"
fi
echo ""

echo -e "${BLUE}[2/8] Python环境检查...${RESET}"
if ! command -v python3 &>/dev/null; then
    echo -e "  ${RED}[FAIL] python3 未安装${RESET}"
    exit 1
fi
PYTHON_VERSION=$(python3 --version 2>&1 || echo "unknown")
echo -e "  ${GREEN}[OK] ${PYTHON_VERSION}${RESET}"

if [ ! -d ".venv" ]; then
    echo -e "  ${YELLOW}[!] 虚拟环境不存在,正在创建...${RESET}"
    python3 -m venv .venv
    echo -e "  ${GREEN}[OK] 虚拟环境创建成功${RESET}"
fi

source .venv/bin/activate 2>/dev/null || true
echo ""

if [ "$SKIP_DEPS" != true ]; then
    echo -e "${BLUE}[3/8] 安装Python依赖...${RESET}"
    if python -c "import fastapi, uvicorn" 2>/dev/null; then
        echo -e "  ${GREEN}[OK] 依赖已就绪${RESET}"
    else
        pip install -q -r requirements.txt 2>/dev/null && \
            echo -e "  ${GREEN}[OK] 依赖安装完成${RESET}" || \
            echo -e "  ${YELLOW}[WARN] 依赖安装可能有警告${RESET}"
    fi
    echo ""
fi

echo -e "${BLUE}[4/8] Node.js/Frontend检查...${RESET}"
if [ -d "frontend" ] && [ -f "frontend/package.json" ]; then
    if command -v node &>/dev/null; then
        NODE_VERSION=$(node --version 2>/dev/null || echo "unknown")
        echo -e "  ${GREEN}[OK] Node.js: ${NODE_VERSION}${RESET}"
        if [ ! -d "frontend/node_modules" ]; then
            echo -e "  ${YELLOW}[!] 正在安装前端依赖...${RESET}"
            (cd frontend && npm install --silent 2>/dev/null) &
            NPM_PID=$!
        fi
    else
        echo -e "  ${YELLOW}[WARN] Node.js 未安装,前端无法启动${RESET}"
    fi
else
    echo -e "  ${YELLOW}[WARN] frontend 目录不存在,跳过前端检查${RESET}"
fi
echo ""

echo -e "${BLUE}[5/8] 外部依赖服务检测...${RESET}"
PG_READY=false
if command -v pg_isready &>/dev/null; then
    if pg_isready -h localhost -p "$PG_PORT" >/dev/null 2>&1; then
        PG_READY=true
        echo -e "  ${GREEN}[OK] PostgreSQL 运行中 (:${PG_PORT})${RESET}"
    else
        echo -e "  ${YELLOW}[!] PostgreSQL 未运行 (:${PG_PORT}) - 将使用 SQLite${RESET}"
    fi
else
    echo -e "  ${YELLOW}[!] pg_isready 不可用 - 将使用 SQLite${RESET}"
fi

REDIS_READY=false
if command -v redis-cli &>/dev/null; then
    if redis-cli -h localhost -p "$REDIS_PORT" ping 2>/dev/null | grep -q PONG; then
        REDIS_READY=true
        echo -e "  ${GREEN}[OK] Redis 运行中 (:${REDIS_PORT})${RESET}"
    else
        echo -e "  ${YELLOW}[!] Redis 未运行 (:${REDIS_PORT}) - 将使用内存缓存${RESET}"
    fi
else
    echo -e "  ${YELLOW}[!] redis-cli 不可用 - 将使用内存缓存${RESET}"
fi

OLLAMA_READY=false
if curl -s --max-time 3 "http://localhost:${OLLAMA_PORT}/api/tags" >/dev/null 2>&1; then
    OLLAMA_READY=true
    MODEL_COUNT=$(curl -s "http://localhost:${OLLAMA_PORT}/api/tags" 2>/dev/null | python3 -c "import sys,json; d=json.load(sys.stdin); print(len(d.get('models',[])))" 2>/dev/null || echo "?")
    echo -e "  ${GREEN}[OK] Ollama 运行中 (${MODEL_COUNT}个模型)${RESET}"
else
    echo -e "  ${YELLOW}[!] Ollama 未运行 (:${OLLAMA_PORT}), LLM功能将不可用,启用规则引擎降级${RESET}"
fi
echo ""

echo -e "${BLUE}[6/8] 启动后端服务...${RESET}"
echo -e "  启动 uvicorn on :${BACKEND_PORT} ..."

# 启动 uvicorn 后台
nohup python3 -m uvicorn app.main:app --host 0.0.0.0 --port "$BACKEND_PORT" > logs/backend.out.log 2> logs/backend.err.log &
BACKEND_PID=$!
echo "$BACKEND_PID" > .service.pid
echo -e "  ${GREEN}[OK] 后端已启动 (PID: ${BACKEND_PID})${RESET}"
echo -e "  日志: logs/backend.out.log, logs/backend.err.log"
echo ""

echo -e "${BLUE}[7/8] 等待健康检查...${RESET}"
MAX_WAIT=30
HEALTHY=false
for i in $(seq 1 "$MAX_WAIT"); do
    printf "\r    等待中... (%d/%ds)" "$i" "$MAX_WAIT"
    if curl -sf --max-time 2 "$HEALTH_URL" >/dev/null 2>&1; then
        HEALTHY=true
        echo ""
        echo -e "  ${GREEN}[OK] 后端健康检查通过!${RESET}"
        break
    fi
    sleep 1
done
if [ "$HEALTHY" != true ]; then
    echo ""
    echo -e "  ${YELLOW}[WARN] 健康检查超时,后端可能仍在启动中${RESET}"
    echo -e "       手动访问: ${DOCS_URL}${RESET}"
    echo -e "       查看日志: tail -f logs/backend.err.log${RESET}"
fi
echo ""

echo -e "${BOLD}$(printf '-%.0s' {1..50})${RESET}"
echo -e "  ${GREEN}启动完成!${RESET}"
echo -e "${BOLD}$(printf '-%.0s' {1..50})${RESET}"
echo -e "  API文档:   ${DOCS_URL}"
echo -e "  ReDoc:     ${REDOC_URL}"
echo -e "  健康检查:  ${HEALTH_URL}"
echo -e "  登录口令:  见 DEFAULT_ADMIN_PASSWORD 或 data/.generated_admin_password"
echo -e "${BOLD}$(printf '-%.0s' {1..50})${RESET}"
echo ""

if [ "$SKIP_BROWSER" != true ] && [ "$HEALTHY" == true ]; then
    echo -e "  正在打开浏览器...${RESET}"
    if command -v xdg-open &>/dev/null; then
        xdg-open "$DOCS_URL" 2>/dev/null &
    elif command -v open &>/dev/null; then
        open "$DOCS_URL" 2>/dev/null &
    fi
fi

echo -e "  ${CYAN}按 Ctrl+C 停止后端服务${RESET}"
echo ""

cleanup() {
    echo ""
    echo -e "${YELLOW}正在停止后端服务 (PID: ${BACKEND_PID:-unknown})...${RESET}"
    [ -n "${BACKEND_PID:-}" ] && kill "$BACKEND_PID" 2>/dev/null || true
    wait "${BACKEND_PID:-0}" 2>/dev/null || true
    if [ -n "${NPM_PID:-}" ]; then
        kill "$NPM_PID" 2>/dev/null || true
    fi
    rm -f .service.pid
    echo -e "${GREEN}服务已停止${RESET}"
    exit 0
}
trap cleanup SIGINT SIGTERM

wait
