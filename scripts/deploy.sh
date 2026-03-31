#!/bin/bash
# 审计系统自动化部署脚本
# 支持开发环境、测试环境和生产环境部署

set -e

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# 配置
PROJECT_NAME="audit-system"
VERSION=$(python -c "import sys; sys.path.insert(0, '.'); from app.core.version import VERSION; print(VERSION)")
DEPLOY_ENV=${1:-dev}
COMPOSE_FILE="docker-compose.yml"

# 打印信息
print_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[OK]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# 显示帮助
show_help() {
    cat << EOF
审计系统部署脚本

用法: ./deploy.sh [环境] [选项]

环境:
    dev     开发环境 (默认)
    test    测试环境
    prod    生产环境

选项:
    -h, --help      显示帮助
    -b, --build     强制重新构建镜像
    -l, --logs      部署后显示日志
    -c, --clean     清理旧数据和镜像

示例:
    ./deploy.sh dev           # 部署开发环境
    ./deploy.sh prod -b       # 生产环境并重新构建
    ./deploy.sh test -c       # 清理并部署测试环境
EOF
}

# 检查依赖
check_dependencies() {
    print_info "检查依赖..."

    if ! command -v docker &> /dev/null; then
        print_error "Docker 未安装"
        exit 1
    fi

    if ! command -v docker-compose &> /dev/null; then
        print_error "Docker Compose 未安装"
        exit 1
    fi

    print_success "依赖检查通过"
}

# 选择环境配置
select_environment() {
    case $DEPLOY_ENV in
        dev)
            COMPOSE_FILE="docker-compose.yml"
            print_info "部署环境: 开发环境"
            ;;
        test)
            COMPOSE_FILE="docker-compose.yml"
            print_info "部署环境: 测试环境"
            ;;
        prod)
            COMPOSE_FILE="docker-compose.prod.yml"
            print_info "部署环境: 生产环境"
            ;;
        *)
            print_error "未知环境: $DEPLOY_ENV"
            show_help
            exit 1
            ;;
    esac
}

# 清理旧数据
cleanup() {
    print_warning "清理旧数据和镜像..."
    docker-compose -f $COMPOSE_FILE down -v --remove-orphans
    docker system prune -f
    print_success "清理完成"
}

# 构建镜像
build_images() {
    print_info "构建Docker镜像..."
    docker-compose -f $COMPOSE_FILE build --no-cache
    print_success "镜像构建完成"
}

# 部署服务
deploy_services() {
    print_info "部署服务..."

    # 创建必要目录
    mkdir -p data logs uploads
    mkdir -p monitoring/grafana/dashboards
    mkdir -p monitoring/grafana/datasources

    # 启动服务
    if [ "$DEPLOY_ENV" = "prod" ]; then
        docker-compose -f $COMPOSE_FILE up -d
    else
        docker-compose -f $COMPOSE_FILE up -d
    fi

    print_success "服务部署完成"
}

# 等待服务就绪
wait_for_services() {
    print_info "等待服务就绪..."

    local max_attempts=30
    local attempt=1

    while [ $attempt -le $max_attempts ]; do
        if curl -s http://localhost:8080/health > /dev/null; then
            print_success "服务已就绪"
            return 0
        fi
        echo -n "."
        sleep 2
        attempt=$((attempt + 1))
    done

    print_error "服务启动超时"
    return 1
}

# 显示服务状态
show_status() {
    print_info "服务状态:"
    docker-compose -f $COMPOSE_FILE ps

    print_info "\n访问地址:"
    echo "  - 应用: http://localhost:8080"
    echo "  - API文档: http://localhost:8080/docs"

    if [ "$DEPLOY_ENV" = "prod" ]; then
        echo "  - Grafana: http://localhost:3000 (admin/admin)"
        echo "  - Prometheus: http://localhost:9090"
    fi
}

# 显示日志
show_logs() {
    print_info "显示服务日志..."
    docker-compose -f $COMPOSE_FILE logs -f
}

# 主函数
main() {
    echo "========================================"
    echo "  审计系统部署脚本 v${VERSION}"
    echo "========================================"
    echo ""

    # 解析参数
    BUILD_FLAG=false
    LOGS_FLAG=false
    CLEAN_FLAG=false

    for arg in "$@"; do
        case $arg in
            -h|--help)
                show_help
                exit 0
                ;;
            -b|--build)
                BUILD_FLAG=true
                ;;
            -l|--logs)
                LOGS_FLAG=true
                ;;
            -c|--clean)
                CLEAN_FLAG=true
                ;;
        esac
    done

    # 执行部署流程
    check_dependencies
    select_environment

    if [ "$CLEAN_FLAG" = true ]; then
        cleanup
    fi

    if [ "$BUILD_FLAG" = true ]; then
        build_images
    fi

    deploy_services

    if wait_for_services; then
        show_status

        if [ "$LOGS_FLAG" = true ]; then
            show_logs
        fi
    else
        print_error "部署失败，请检查日志"
        docker-compose -f $COMPOSE_FILE logs
        exit 1
    fi
}

# 执行主函数
main "$@"
