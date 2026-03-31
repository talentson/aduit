import os
import sys

# Get project root directory (parent of app directory)
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Add project root to Python path
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# Switch to project root directory
os.chdir(PROJECT_ROOT)

# Load environment variables from .env file
from dotenv import load_dotenv
load_dotenv()

# Import core modules
from app.core.logger import logger
from app.core.version import VERSION
from app.core.bootstrap import get_monitoring_data, initialize_system

# Import FastAPI modules
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

# Import other modules
from app.core.container import container
from app.core.registry import service_registry
from app.core.event_bus import event_bus
from app.auth.router import router as auth_router
from app.api.gateway import api_gateway
from app.core.security_middleware import SecurityMiddleware
from app.core.rate_limit_middleware import RateLimitMiddleware
from app.core.error_handling import add_error_handling
from app.core.error_handler import ErrorHandlerMiddleware

# Initialize system
logger.info(f"Initializing system v{VERSION}...")
startup_result = initialize_system()
logger.info(f"System startup result: {startup_result}")
logger.info("System initialization completed, preparing to create FastAPI app...")

# Create FastAPI app
app = FastAPI(
    title="Audit AI System",
    description="Deep Learning Based Audit Issue Detection",
    version=VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
)

# Add error handling
add_error_handling(app)

# Add rate limit middleware (should be added before other middlewares)
app.add_middleware(RateLimitMiddleware)

# Add security middleware (enabled for production)
security_enabled = os.getenv("SECURITY_MIDDLEWARE_ENABLED", "true").lower() == "true"
if security_enabled:
    try:
        app.add_middleware(SecurityMiddleware)
        logger.info("Security middleware enabled")
    except Exception as e:
        logger.warning(f"Failed to add security middleware: {e}")
else:
    logger.warning("Security middleware is disabled")

# Add CORS - read CORS configuration from environment variables
cors_origins = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:8080,http://127.0.0.1:8080,http://localhost:4080,http://127.0.0.1:4080",
).split(",")

# Development mode allows all localhost, production mode strictly limits
if os.getenv("DEBUG_MODE", "false").lower() == "true":
    logger.warning("Development mode: CORS allows all localhost origins")
else:
    # Production: remove wildcards, only allow explicitly configured domains
    cors_origins = [
        origin.strip()
        for origin in cors_origins
        if origin.strip() and origin.strip() != "*"
    ]
    logger.info(f"Production mode: CORS allowed origins: {cors_origins}")

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Requested-With"],
    max_age=86400,  # 24 hours
)

# Add enhanced error handling middleware (with fallback strategy)
app.add_middleware(ErrorHandlerMiddleware)
logger.info("Enhanced error handling middleware enabled (with fallback strategy)")

# Static files and templates
# Use absolute path to ensure static files load correctly
static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")
    logger.info(f"Static files mounted: {static_dir}")
else:
    logger.warning(f"Static files directory not found: {static_dir}")

templates_dir = os.path.join(os.path.dirname(__file__), "templates")
templates = Jinja2Templates(directory=templates_dir)
logger.info(f"Templates directory: {templates_dir}")

# Register routers
app.include_router(auth_router)
app.include_router(api_gateway)


@app.get("/")
async def root(request: Request):
    """Main page - unified entry point"""
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/analytics")
async def analytics_dashboard(request: Request):
    return templates.TemplateResponse("analytics_dashboard.html", {"request": request})


@app.get("/css-test")
async def css_test_page(request: Request):
    """CSS test page - for diagnosing CSS loading issues"""
    return templates.TemplateResponse("css_test.html", {"request": request})


@app.get("/test")
async def test_page(request: Request):
    """Frontend test page - verify basic frontend functionality"""
    return templates.TemplateResponse("test.html", {"request": request})


@app.get("/bid-review")
async def bid_review_page(request: Request):
    """Bid review system page"""
    return templates.TemplateResponse("bid_review.html", {"request": request})


@app.get("/knowledge-graph")
async def knowledge_graph_page(request: Request):
    """Knowledge graph visualization page"""
    return templates.TemplateResponse("knowledge_graph.html", {"request": request})


@app.get("/health")
async def health_check():
    """Health check endpoint - fast response version"""
    try:
        from app.core.health import health_checker

        # Use cached fast check
        return health_checker.get_quick_status()
    except Exception as e:
        # Fallback response
        return {
            "status": "healthy",
            "service": "audit-ai-system",
            "startup_status": startup_result.get("status", "unknown"),
            "registered_services": list(service_registry.list_services().keys()),
        }


@app.get("/health/detailed")
async def health_check_detailed():
    """Detailed health check endpoint"""
    try:
        from app.core.health import health_checker

        return health_checker.check_all()
    except Exception as e:
        return {"status": "error", "error": str(e)}


@app.get("/monitoring")
async def get_system_monitoring():
    return get_monitoring_data()


@app.get("/services")
async def get_services():
    """Get all registered services"""
    return service_registry.list_services()


if __name__ == "__main__":
    import uvicorn

    # Check for SSL certificate and key files
    ssl_certfile = os.getenv("SSL_CERTFILE", "cert.pem")
    ssl_keyfile = os.getenv("SSL_KEYFILE", "key.pem")

    # Configure HTTPS options
    ssl_context = None
    if os.path.exists(ssl_certfile) and os.path.exists(ssl_keyfile):
        ssl_context = {"certfile": ssl_certfile, "keyfile": ssl_keyfile}
        print(f"HTTPS enabled, using certificate: {ssl_certfile}")
    else:
        print("SSL certificate not found, using HTTP")

    # Start server
    port = int(os.getenv("PORT", 4080))
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=port,
        reload=False,
        ssl_keyfile=ssl_keyfile if ssl_context else None,
        ssl_certfile=ssl_certfile if ssl_context else None,
    )
