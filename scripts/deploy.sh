#!/bin/bash
# Audit System Production Deployment Script
# Usage: ./scripts/deploy.sh [staging|production]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
DEPLOY_ENV="${1:-production}"
VERSION="${2:-latest}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
log_success() { echo -e "${GREEN}[SUCCESS]${NC} $1"; }
log_warning() { echo -e "${YELLOW}[WARNING]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

cd "$PROJECT_ROOT"

# =============================================================================
# Pre-deployment Checks
# =============================================================================
pre_deployment_checks() {
    log_info "Running pre-deployment checks..."

    # Check environment file
    if [ ! -f ".env.production" ]; then
        log_error ".env.production not found!"
        log_info "Please copy .env.production.template to .env.production and fill in values"
        exit 1
    fi

    # Validate required environment variables
    source .env.production
    REQUIRED_VARS=("SECURITY_SECRET_KEY" "DB_URL" "REDIS_URL" "REDIS_PASSWORD")
    for var in "${REQUIRED_VARS[@]}"; do
        if [ -z "${!var:-}" ]; then
            log_error "Required environment variable $var is not set"
            exit 1
        fi
    done

    # Check SECURITY_SECRET_KEY strength
    if [ ${#SECURITY_SECRET_KEY} -lt 32 ]; then
        log_error "SECURITY_SECRET_KEY must be at least 32 characters"
        exit 1
    fi

    log_success "Pre-deployment checks passed"
}

# =============================================================================
# Security Scan
# =============================================================================
run_security_scan() {
    log_info "Running security scan..."

    if [ -f "scripts/security_scanner.py" ]; then
        python scripts/security_scanner.py
        if [ $? -ne 0 ]; then
            log_error "Security scan found issues"
            read -p "Continue anyway? (y/N) " -n 1 -r
            echo
            if [[ ! $REPLY =~ ^[Yy]$ ]]; then
                exit 1
            fi
        fi
    else
        log_warning "Security scanner not found, skipping"
    fi

    log_success "Security scan completed"
}

# =============================================================================
# Database Migration
# =============================================================================
run_migrations() {
    log_info "Running database migrations..."

    docker compose -f docker-compose.prod.yml exec -T api python -m alembic upgrade head
    log_success "Database migrations completed"
}

# =============================================================================
# Pull Latest Images
# =============================================================================
pull_images() {
    log_info "Pulling latest images..."

    docker compose -f docker-compose.prod.yml pull
    log_success "Images updated"
}

# =============================================================================
# Deploy Services
# =============================================================================
deploy_services() {
    log_info "Deploying services ($DEPLOY_ENV)..."

    docker compose -f docker-compose.prod.yml up -d
    log_success "Services deployed"
}

# =============================================================================
# Health Check
# =============================================================================
health_check() {
    log_info "Running health checks..."

    local max_attempts=30
    local attempt=1

    while [ $attempt -le $max_attempts ]; do
        echo -n "Attempt $attempt/$max_attempts: "

        if curl -sf http://localhost:8000/api/v1/health > /dev/null 2>&1; then
            log_success "API is healthy"
            return 0
        fi

        echo "Waiting..."
        sleep 2
        attempt=$((attempt + 1))
    done

    log_error "Health check failed after $max_attempts attempts"
    return 1
}

# =============================================================================
# Load Testing
# =============================================================================
run_load_test() {
    log_info "Running load test..."

    if [ -f "tests/load/locustfile.py" ]; then
        locust -f tests/load/locustfile.py \
            --host=http://localhost:8000 \
            --users=100 \
            --spawn-rate=10 \
            --run-time=5m \
            --headless \
            --html=reports/load-test-report.html

        log_success "Load test completed. Report: reports/load-test-report.html"
    else
        log_warning "Load test script not found, skipping"
    fi
}

# =============================================================================
# Cleanup
# =============================================================================
cleanup() {
    log_info "Cleaning up old images..."

    docker image prune -f
    log_success "Cleanup completed"
}

# =============================================================================
# Rollback
# =============================================================================
rollback() {
    log_error "Rolling back to previous version..."

    docker compose -f docker-compose.prod.yml down
    docker compose -f docker-compose.prod.yml -f docker-compose.prod.yml.backup up -d

    log_success "Rollback completed"
}

# =============================================================================
# Main Deployment Flow
# =============================================================================
main() {
    log_info "=========================================="
    log_info "Audit System Deployment Script"
    log_info "Environment: $DEPLOY_ENV"
    log_info "Version: $VERSION"
    log_info "=========================================="
    echo

    # Create reports directory
    mkdir -p reports

    # Backup current docker-compose
    if [ -f "docker-compose.prod.yml" ]; then
        cp docker-compose.prod.yml docker-compose.prod.yml.backup
    fi

    # Execute deployment steps
    pre_deployment_checks
    run_security_scan
    pull_images
    run_migrations
    deploy_services
    health_check

    # Optional: Run load test in staging
    if [ "$DEPLOY_ENV" == "staging" ]; then
        read -p "Run load test? (y/N) " -n 1 -r
        echo
        if [[ $REPLY =~ ^[Yy]$ ]]; then
            run_load_test
        fi
    fi

    cleanup

    log_success "=========================================="
    log_success "Deployment completed successfully!"
    log_success "=========================================="
    echo
    log_info "Services:"
    echo "  - API:       http://localhost:8000"
    echo "  - Swagger:   http://localhost:8000/docs"
    echo "  - Prometheus: http://localhost:9090"
    echo "  - Grafana:   http://localhost:3001"
}

# Handle script arguments
case "${1:-}" in
    deploy)
        main
        ;;
    rollback)
        rollback
        ;;
    health)
        health_check
        ;;
    migrate)
        run_migrations
        ;;
    test)
        run_security_scan
        run_load_test
        ;;
    *)
        echo "Usage: $0 {deploy|rollback|health|migrate|test}"
        echo ""
        echo "Commands:"
        echo "  deploy   - Full deployment (default)"
        echo "  rollback - Rollback to previous version"
        echo "  health   - Run health check"
        echo "  migrate  - Run database migrations"
        echo "  test     - Run security scan and load test"
        exit 1
        ;;
esac
