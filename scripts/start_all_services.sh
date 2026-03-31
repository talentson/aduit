#!/bin/bash
# ==============================================================================
# 审计工作平台 v4.0.0 - 完整服务启动脚本
# ==============================================================================
# 功能：
#   1. 环境检查（Python版本、依赖包）
#   2. 配置文件检查和初始化
#   3. 数据库初始化
#   4. 服务依赖检查（Redis、Ollama）
#   5. 健康检查
#   6. 服务启动
#   7. 日志监控
#
# 使用方法：
#   bash start_all_services.sh              # 启动所有服务
#   bash start_all_services.sh --dev         # 开发模式启动
#   bash start_all_services.sh --prod       # 生产模式启动
#   bash start_all_services.sh --check      # 仅检查环境
#   bash start_all_services.sh --help        # 显示帮助
# ==============================================================================

set -e  # 遇到错误立即退出
set -u  # 使用未定义变量时报错

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color
BOLD='\033[1m'

# 配置
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="${SCRIPT_DIR}"
VENV_DIR="${PROJECT_ROOT}/venv"
LOG_DIR="${PROJECT_ROOT}/logs"
PID_FILE="${PROJECT_ROOT}/.service.pid"
MODE="production"

# 解析命令行参数
while [[ $# -gt 0 ]]; do
    case $1 in
        --dev)
            MODE="development"
            shift
            ;;
        --prod)
            MODE="production"
            shift
            ;;
        --check)
            CHECK_ONLY=true
            shift
            ;;
        --help|-h)
            show_help
            exit 0
            ;;
        *)
            echo -e "${RED}未知选项: $1${NC}"
            show_help
            exit 1
            ;;
    esac
done

# ==============================================================================
# 辅助函数
# ==============================================================================

show_help() {
    cat << EOF
${BOLD}审计工作平台 - 完整服务启动脚本${NC}

${BOLD}用法:${NC}
    bash start_all_services.sh [选项]

${BOLD}选项:${NC}
    --dev        开发模式启动（启用调试，详细日志）
    --prod       生产模式启动（禁用调试，性能优化）
    --check      仅检查环境，不启动服务
    --help, -h   显示此帮助信息

${BOLD}示例:${NC}
    bash start_all_services.sh              # 默认生产模式启动
    bash start_all_services.sh --dev         # 开发模式启动
    bash start_all_services.sh --check      # 检查环境

${BOLD}环境要求:${NC}
    - Python 3.12+
    - Redis (可选，用于缓存)
    - Ollama (可选，用于本地LLM)

EOF
}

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

log_header() {
    echo ""
    echo -e "${BOLD}${CYAN}$1${NC}"
    echo -e "${CYAN}$(printf '=%.0s' {1..60})${NC}"
}

# ==============================================================================
# 环境检查函数
# ==============================================================================

check_python_version() {
    log_info "检查Python版本..."
    
    if ! command -v python3 &> /dev/null; then
        log_error "Python 3 未安装"
        return 1
    fi
    
    PYTHON_VERSION=$(python3 --version | awk '{print $2}')
    PYTHON_MAJOR=$(echo $PYTHON_VERSION | cut -d. -f1)
    PYTHON_MINOR=$(echo $PYTHON_VERSION | cut -d. -f2)
    
    if [[ $PYTHON_MAJOR -eq 3 && $PYTHON_MINOR -ge 12 ]]; then
        log_success "Python 版本: $PYTHON_VERSION"
        return 0
    else
        log_error "Python 版本不满足要求: $PYTHON_VERSION (需要 3.12+)"
        return 1
    fi
}

check_virtualenv() {
    log_info "检查Python虚拟环境..."
    
    if [[ ! -d "${VENV_DIR}" ]]; then
        log_warning "虚拟环境不存在，正在创建..."
        python3 -m venv "${VENV_DIR}"
        log_success "虚拟环境创建成功"
    else
        log_success "虚拟环境已存在"
    fi
    
    # 激活虚拟环境
    source "${VENV_DIR}/bin/activate"
    
    # 升级pip
    pip install --upgrade pip > /dev/null 2>&1
    log_success "虚拟环境已激活"
}

check_dependencies() {
    log_info "检查Python依赖..."
    
    if [[ ! -f "${PROJECT_ROOT}/requirements.txt" ]]; then
        log_error "requirements.txt 文件不存在"
        return 1
    fi
    
    # 安装依赖
    pip install -r "${PROJECT_ROOT}/requirements.txt" > /dev/null 2>&1
    
    if [[ $? -eq 0 ]]; then
        log_success "所有依赖已安装"
        return 0
    else
        log_error "依赖安装失败"
        return 1
    fi
}

check_env_file() {
    log_info "检查环境配置文件..."
    
    ENV_FILE="${PROJECT_ROOT}/.env"
    ENV_EXAMPLE="${PROJECT_ROOT}/.env.example"
    
    if [[ ! -f "${ENV_FILE}" ]]; then
        if [[ -f "${ENV_EXAMPLE}" ]]; then
            log_warning ".env 文件不存在，从模板创建..."
            cp "${ENV_EXAMPLE}" "${ENV_FILE}"
            log_success ".env 文件已创建"
            
            # 生成安全密钥
            log_info "生成安全密钥..."
            SECRET_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
            AES_KEY=$(python3 -c "import base64, os; print(base64.b64encode(os.urandom(32)).decode())")
            FERNET_KEY=$(python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
            
            # 更新.env文件
            sed -i "s/^SECRET_KEY=.*/SECRET_KEY=${SECRET_KEY}/" "${ENV_FILE}"
            sed -i "s/^AES_ENCRYPTION_KEY=.*/AES_ENCRYPTION_KEY=${AES_KEY}/" "${ENV_FILE}"
            sed -i "s/^FERNET_KEY=.*/FERNET_KEY=${FERNET_KEY}/" "${ENV_FILE}"
            
            log_success "安全密钥已生成"
        else
            log_error ".env.example 文件不存在"
            return 1
        fi
    else
        log_success ".env 配置文件已存在"
    fi
    
    # 检查关键配置
    source "${ENV_FILE}"
    
    if [[ "${SECRET_KEY}" == "your-super-secret-key-change-in-production" ]]; then
        log_warning "警告: 使用默认的SECRET_KEY，生产环境请修改！"
    fi
    
    return 0
}

check_redis() {
    log_info "检查Redis服务..."
    
    if command -v redis-cli &> /dev/null; then
        if redis-cli ping &> /dev/null; then
            log_success "Redis服务运行正常"
            return 0
        else
            log_warning "Redis服务未运行（可选，用于缓存）"
            return 0
        fi
    else
        log_warning "Redis未安装（可选，用于缓存）"
        return 0
    fi
}

check_ollama() {
    log_info "检查Ollama服务..."
    
    if command -v ollama &> /dev/null; then
        if curl -s http://localhost:11434/api/tags &> /dev/null; then
            log_success "Ollama服务运行正常"
            
            # 检查模型
            source "${PROJECT_ROOT}/.env"
            if [[ -n "${OLLAMA_MODEL}" ]]; then
                log_info "检查模型: ${OLLAMA_MODEL}"
                if ollama list | grep -q "${OLLAMA_MODEL}"; then
                    log_success "模型 ${OLLAMA_MODEL} 已安装"
                else
                    log_warning "模型 ${OLLAMA_MODEL} 未安装"
                    if [[ "${OLLAMA_AUTO_PULL}" == "true" ]]; then
                        log_info "正在拉取模型 ${OLLAMA_MODEL}..."
                        ollama pull "${OLLAMA_MODEL}"
                        if [[ $? -eq 0 ]]; then
                            log_success "模型拉取成功"
                        else
                            log_warning "模型拉取失败，将使用备用方案"
                        fi
                    fi
                fi
            fi
            return 0
        else
            log_warning "Ollama服务未运行（可选，用于本地LLM）"
            return 0
        fi
    else
        log_warning "Ollama未安装（可选，用于本地LLM）"
        return 0
    fi
}

check_port_availability() {
    local port=$1
    if lsof -Pi :${port} -sTCP:LISTEN -t >/dev/null 2>&1 ; then
        return 1  # 端口被占用
    else
        return 0  # 端口可用
    fi
}

check_directories() {
    log_info "检查并创建必要目录..."
    
    DIRS=(
        "logs"
        "uploads"
        "data"
        "models"
        "app/data/evolution/training_data"
        "test_reports"
    )
    
    for dir in "${DIRS[@]}"; do
        DIR_PATH="${PROJECT_ROOT}/${dir}"
        if [[ ! -d "${DIR_PATH}" ]]; then
            mkdir -p "${DIR_PATH}"
            log_success "创建目录: ${dir}"
        fi
    done
    
    return 0
}

# ==============================================================================
# 数据库初始化函数
# ==============================================================================

initialize_database() {
    log_info "初始化数据库..."
    
    source "${PROJECT_ROOT}/.env"
    
    # 运行数据库初始化脚本
    if [[ -f "${PROJECT_ROOT}/init_database.py" ]]; then
        python3 "${PROJECT_ROOT}/init_database.py" > /dev/null 2>&1
        
        if [[ $? -eq 0 ]]; then
            log_success "数据库初始化成功"
            return 0
        else
            log_error "数据库初始化失败"
            return 1
        fi
    else
        log_warning "init_database.py 不存在，跳过数据库初始化"
        return 0
    fi
}

# ==============================================================================
# 健康检查函数
# ==============================================================================

health_check() {
    local port=$1
    local max_attempts=30
    local attempt=1
    
    log_info "等待服务启动..."
    
    while [[ $attempt -le $max_attempts ]]; do
        if curl -s http://localhost:${port}/health > /dev/null 2>&1; then
            log_success "服务启动成功！"
            return 0
        fi
        
        echo -n "."
        sleep 2
        ((attempt++))
    done
    
    echo ""
    log_error "服务启动超时"
    return 1
}

# ==============================================================================
# 服务启动函数
# ==============================================================================

start_service() {
    log_header "启动审计工作平台服务"
    
    source "${PROJECT_ROOT}/.env"
    PORT=${PORT:-8080}
    
    # 检查端口
    if ! check_port_availability ${PORT}; then
        log_error "端口 ${PORT} 已被占用"
        log_info "请检查并关闭占用该端口的进程，或修改 .env 中的 PORT 配置"
        return 1
    fi
    
    log_info "服务端口: ${PORT}"
    log_info "运行模式: ${MODE}"
    
    # 设置环境变量
    export PYTHONPATH="${PROJECT_ROOT}"
    export PYTHONDONTWRITEBYTECODE=1
    export PYTHONUNBUFFERED=1
    
    if [[ "${MODE}" == "development" ]]; then
        export DEBUG_MODE=true
        export LOG_LEVEL=DEBUG
    else
        export DEBUG_MODE=false
        export LOG_LEVEL=INFO
    fi
    
    # 启动服务
    log_info "正在启动服务..."
    
    # 使用nohup在后台启动服务
    nohup python3 "${PROJECT_ROOT}/app/main.py" > "${LOG_DIR}/service.log" 2>&1 &
    SERVICE_PID=$!
    
    # 保存PID
    echo ${SERVICE_PID} > "${PID_FILE}"
    
    log_success "服务已启动 (PID: ${SERVICE_PID})"
    log_info "日志文件: ${LOG_DIR}/service.log"
    
    # 健康检查
    if health_check ${PORT}; then
        log_success "========================================"
        log_success "服务已就绪！"
        log_success "========================================"
        log_info "访问地址: http://localhost:${PORT}"
        log_info "API文档: http://localhost:${PORT}/docs"
        log_info "健康检查: http://localhost:${PORT}/health"
        
        # 尝试打开浏览器
        if command -v xdg-open &> /dev/null; then
            xdg-open "http://localhost:${PORT}" &> /dev/null &
        elif command -v open &> /dev/null; then
            open "http://localhost:${PORT}" &> /dev/null &
        fi
        
        return 0
    else
        log_error "服务启动失败，请检查日志: ${LOG_DIR}/service.log"
        stop_service
        return 1
    fi
}

stop_service() {
    if [[ -f "${PID_FILE}" ]]; then
        PID=$(cat "${PID_FILE}")
        if ps -p ${PID} > /dev/null 2>&1; then
            log_info "正在停止服务 (PID: ${PID})..."
            kill ${PID}
            rm "${PID_FILE}"
            log_success "服务已停止"
        else
            log_warning "服务进程不存在"
            rm "${PID_FILE}"
        fi
    else
        log_warning "未找到服务PID文件"
    fi
}

# ==============================================================================
# 主函数
# ==============================================================================

main() {
    log_header "审计工作平台 v4.0.0 - 服务启动检查"
    
    # 环境检查
    log_header "第1步: 环境检查"
    
    if ! check_python_version; then
        exit 1
    fi
    
    check_virtualenv
    if ! check_dependencies; then
        exit 1
    fi
    
    if ! check_env_file; then
        exit 1
    fi
    
    check_directories
    check_redis
    check_ollama
    
    # 如果只是检查环境，到此结束
    if [[ "${CHECK_ONLY}" == "true" ]]; then
        log_header "环境检查完成"
        log_success "所有检查通过，环境已就绪！"
        exit 0
    fi
    
    # 数据库初始化
    log_header "第2步: 数据库初始化"
    if ! initialize_database; then
        exit 1
    fi
    
    # 启动服务
    log_header "第3步: 启动服务"
    
    # 检查是否已有服务运行
    if [[ -f "${PID_FILE}" ]]; then
        log_warning "检测到已有服务在运行"
        read -p "是否停止现有服务并重新启动？(y/n) " -n 1 -r
        echo
        if [[ $REPLY =~ ^[Yy]$ ]]; then
            stop_service
        else
            log_info "取消启动"
            exit 0
        fi
    fi
    
    if start_service; then
        log_info ""
        log_info "按 Ctrl+C 停止服务"
        log_info "或运行: bash stop_service.sh"
        
        # 监控日志
        tail -f "${LOG_DIR}/service.log"
    else
        exit 1
    fi
}

# 信号处理
trap stop_service SIGINT SIGTERM

# 运行主函数
main "$@"
