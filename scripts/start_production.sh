#!/bin/bash
# Audit System Production Startup Script
# Usage:
#   ./start_production.sh          - Start in production mode
#   ./start_production.sh --dev    - Start in development mode
#   ./start_production.sh --init   - Initialize database and create admin user only

set -e

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_ROOT"

# Load environment variables
if [ -f .env ]; then
    echo "Loading .env configuration..."
    export $(grep -v '^#' .env | xargs)
fi

# Default to production mode
MODE=${MODE:-production}

# Parse command line arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --dev|--development)
            MODE="development"
            shift
            ;;
        --init)
            MODE="init"
            shift
            ;;
        --help)
            echo "Usage: $0 [--dev|--development|--init|--help]"
            echo "  --dev/--development  Start in development mode (auto-reload)"
            echo "  --init               Initialize database only"
            echo "  --help               Show this help message"
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            exit 1
            ;;
    esac
done

echo "=========================================="
echo "  Audit System v$(python -c "from app.core.version import VERSION; print(VERSION)" 2>/dev/null || echo "unknown")"
echo "  Mode: $MODE"
echo "=========================================="

# Create required directories
mkdir -p logs uploads outputs data

case $MODE in
    development)
        echo "Starting in DEVELOPMENT mode..."
        export DEBUG_MODE=true
        export ENV=development
        python -m uvicorn app.main:app \
            --host 0.0.0.0 \
            --port ${PORT:-4080} \
            --reload \
            --log-level debug
        ;;
    
    init)
        echo "Initializing database..."
        python -c "
from app.database.auto_init import auto_init_database
from app.database.default_user import create_default_admin
result = auto_init_database()
print(f'Database: {result}')
if result['status'] == 'success':
    user_result = create_default_admin()
    print(f'Admin user: {user_result}')
"
        echo "Initialization complete!"
        ;;
    
    production)
        echo "Starting in PRODUCTION mode..."
        export DEBUG_MODE=false
        
        # Security checks
        if [ -z "$SECURITY_SECRET_KEY" ] || [ "$SECURITY_SECRET_KEY" = "dev_secret_key_change_in_production" ]; then
            echo "ERROR: SECURITY_SECRET_KEY is not set or uses default value!"
            echo "Generate a secure key: python -c 'import secrets; print(secrets.token_urlsafe(32))'"
            exit 1
        fi
        
        if [ "$ENV" = "production" ] && [[ "$DATABASE_URL" == sqlite* ]]; then
            echo "ERROR: SQLite is not allowed in production mode!"
            echo "Set DATABASE_URL to PostgreSQL: postgresql+asyncpg://user:pass@host:5432/dbname"
            exit 1
        fi
        
        # Start with gunicorn for production (if available)
        if command -v gunicorn &> /dev/null; then
            echo "Using gunicorn with uvicorn workers..."
            gunicorn app.main:app \
                --workers ${GUNICORN_WORKERS:-4} \
                --worker-class uvicorn.workers.UvicornWorker \
                --bind 0.0.0.0:${PORT:-4080} \
                --timeout 120 \
                --access-logfile logs/access.log \
                --error-logfile logs/error.log
        else
            echo "Using uvicorn (install gunicorn for production)..."
            python -m uvicorn app.main:app \
                --host 0.0.0.0 \
                --port ${PORT:-4080} \
                --workers 1 \
                --log-level info \
                --access-log
        fi
        ;;
esac
