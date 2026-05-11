from fastapi import FastAPI
from backend.health.health_router import router as health_router
from backend.bootstrap import bootstrap

def create_app() -> FastAPI:
    # Bootstrap configuration and logging at app startup
    try:
        bootstrap()
    except Exception:
        pass
    app = FastAPI(title="Audit System API")
    # Health endpoints expose status information about core subsystems
    app.include_router(health_router)
    return app

app = create_app()
