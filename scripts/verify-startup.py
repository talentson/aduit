#!/usr/bin/env python3
"""Startup verification script for Audit System."""

import sys
import asyncio
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

def check_config():
    """Check configuration loading."""
    print("[1/6] Checking configuration...", end=" ")
    try:
        from app.core.config import Settings
        settings = Settings()
        assert settings.host == "0.0.0.0"
        assert settings.port == 8000
        print("PASS")
        return settings
    except Exception as e:
        print(f"FAIL: {e}")
        return None

async def check_database(settings):
    """Check database connection."""
    print("[2/6] Checking database...", end=" ")
    try:
        from app.infrastructure.database import Database
        db = Database(settings)
        await db.init()
        health = await db.health()
        await db.close()
        if health["status"] == "connected":
            print("PASS")
            return True
        else:
            print(f"FAIL: {health}")
            return False
    except Exception as e:
        print(f"FAIL: {e}")
        return False

def check_app_creation():
    """Check application creation."""
    print("[3/6] Checking application...", end=" ")
    try:
        from app.core.container import reset_container
        reset_container()
        from app.main import create_app
        app = create_app()
        routes = [r.path for r in app.routes if hasattr(r, "path")]
        assert "/api/v1/health/live" in routes
        assert "/api/v1/auth/login" in routes
        assert "/api/v1/auth/me" in routes
        assert "/api/v1/projects/" in routes
        assert "/api/v1/knowledge/items" in routes
        print(f"PASS ({len(routes)} routes)")
        return app
    except Exception as e:
        print(f"FAIL: {e}")
        return None

def check_llm_config(settings):
    """Check LLM configuration."""
    print("[4/6] Checking LLM configuration...", end=" ")
    try:
        from app.infrastructure.llm.manager import LLMManager
        manager = LLMManager(settings)
        provider = manager.primary
        assert provider is not None
        print(f"PASS (provider: {provider.provider_name}, model: {provider.model_name})")
        return True
    except Exception as e:
        print(f"WARN: {e}")
        return False

async def check_vector_store(settings):
    """Check vector store initialization."""
    print("[5/6] Checking vector store...", end=" ")
    try:
        from app.infrastructure.vector.store import ChromaVectorStore
        store = ChromaVectorStore(settings.chroma_persist_dir)
        await store.initialize()
        print("PASS")
        return True
    except Exception as e:
        print(f"WARN: {e}")
        return False

def check_celery():
    """Check Celery module."""
    print("[6/6] Checking Celery module...", end=" ")
    try:
        from app.tasks import app as celery_app
        assert celery_app is not None
        print("PASS")
        return True
    except Exception as e:
        print(f"FAIL: {e}")
        return False

async def main():
    print("=" * 50)
    print("Audit System Startup Verification")
    print("=" * 50)
    
    settings = check_config()
    if not settings:
        print("\nConfiguration check failed. Aborting.")
        sys.exit(1)
    
    results = []
    results.append(await check_database(settings))
    results.append(check_app_creation() is not None)
    results.append(check_llm_config(settings))
    results.append(await check_vector_store(settings))
    results.append(check_celery())
    
    print("\n" + "=" * 50)
    passed = sum(1 for r in results if r)
    total = len(results)
    if passed == total:
        print(f"ALL CHECKS PASSED ({passed}/{total})")
        sys.exit(0)
    else:
        print(f"SOME CHECKS FAILED ({passed}/{total})")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())