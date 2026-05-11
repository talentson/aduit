"""
Optimized Bootstrap System
Replaces sequential blocking startup with fast, modular, lazy-loading architecture
"""

import os
import time
from typing import Any, Dict

from app.core.logger import logger
from app.core.settings import settings


def initialize_system_optimized() -> Dict[str, Any]:
    """
    Optimized system initialization:
    1. Critical path - minimal synchronous startup
    2. High priority - parallel loading
    3. Background - lazy/deferred loading
    4. Services - non-blocking checks with fallback
    """
    overall_start = time.time()
    results = {
        "status": "success",
        "phases": {},
        "total_time": 0,
    }

    logger.info("=" * 60)
    logger.info("OPTIMIZED SYSTEM STARTUP (Lazy Loading Enabled)")
    logger.info("=" * 60)

    # Phase 1: Critical - Only absolute essentials (synchronous)
    logger.info("Phase 1: Critical initialization...")
    phase1_start = time.time()
    try:
        from app.core.startup_optimizer import startup_optimizer, LoadPriority

        # Ensure directories
        settings_dirs = []
        try:
            from app.core.settings import settings
            settings_dirs = [settings.DATA_DIR, settings.UPLOAD_DIR, settings.OUTPUT_DIR, settings.LOG_DIR]
            settings.ensure_directories()
        except Exception as e:
            logger.warning(f"Settings/directories issue: {e}")

        for d in settings_dirs:
            try:
                d.mkdir(exist_ok=True, parents=True)
            except Exception as exc:
                logger.warning(f"[core.optimized_bootstrap] Unhandled Exception: {exc}", exc_info=True)
                pass

        # Register critical services (lazy proxies)
        startup_optimizer.register_lazy(
            "rule_engine",
            lambda: _create_lazy_rule_engine(),
            category="engine",
        )

        startup_optimizer.register_lazy(
            "ai_service",
            lambda: _create_lazy_ai_service(),
            category="service",
        )

        # Register high priority modules
        startup_optimizer.register_module(
            "service_registry",
            load_func=_register_services_fast,
            priority=LoadPriority.HIGH,
            required=False,
            category="registry",
        )

        # Register background modules
        startup_optimizer.register_module(
            "external_services",
            load_func=_check_services_non_blocking,
            priority=LoadPriority.MEDIUM,
            required=False,
            category="services",
        )

        startup_optimizer.register_module(
            "database_init",
            load_func=_init_database_background,
            priority=LoadPriority.LOW,
            required=False,
            category="database",
        )

        startup_optimizer.start_time = time.time()

        # Load critical (should be very fast)
        critical_results = startup_optimizer.load_critical()
        results["phases"]["critical"] = critical_results

        # Load high priority in parallel
        high_results = startup_optimizer.load_high_parallel()
        results["phases"]["high_priority"] = high_results

        # Start background loading
        background_modules = startup_optimizer.start_background_loading()
        results["phases"]["background_modules"] = background_modules

    except Exception as e:
        logger.error(f"Phase 1 critical failed: {e}")
        results["status"] = "degraded"
        results["phases"]["critical_error"] = str(e)

    phase1_time = time.time() - phase1_start
    results["phases"]["phase1_time"] = phase1_time
    logger.info(f"Phase 1 completed in {phase1_time:.3f}s")

    # Phase 2: Start background model warmup (non-blocking)
    if settings.PRELOAD_MODELS_ON_STARTUP:
        try:
            _start_model_warmup_background()
            results["phases"]["model_warmup"] = "started_background"
        except Exception as e:
            logger.debug(f"Model warmup background start failed: {e}")

    total_time = time.time() - overall_start
    results["total_time"] = total_time
    results["optimized"] = True

    logger.info("=" * 60)
    logger.info(f"OPTIMIZED STARTUP COMPLETED in {total_time:.3f}s")
    logger.info(f"  - Rules: lazy loaded (on first use)")
    logger.info(f"  - AI models: lazy loaded (on first use)")
    logger.info(f"  - External services: non-blocking checks")
    logger.info(f"  - Database: background initialization")
    logger.info("=" * 60)

    return results


def _create_lazy_rule_engine():
    """Create lazy rule engine proxy"""
    from app.services.optimized_rule_engine import optimized_rule_engine
    return optimized_rule_engine


def _create_lazy_ai_service():
    """Create lazy AI service proxy"""
    from app.ai.optimized_service import lazy_ai_service
    return lazy_ai_service


def _register_services_fast():
    """Fast service registration without heavy initialization"""
    try:
        from app.core.container import container
        from app.core.registry import service_registry

        # Register lightweight service stubs
        services_to_register = [
            ("llm_service", "LLM Service", "Lazy loaded on first use"),
            ("audit_rules", "Audit Rules Database", "Lazy loaded on first use"),
            ("vector_service", "Vector Search Service", "Lazy loaded on first use"),
            ("knowledge_base", "Knowledge Base Service", "Lazy loaded on first use"),
            ("access_controller", "Access Controller", "Lazy loaded on first use"),
            ("ai_service", "AI Service", "Lazy loaded on first use"),
        ]

        for service_name, description, status_detail in services_to_register:
            try:
                service_registry.register_service(
                    service_name,
                    None,
                    "1.0",
                    {
                        "description": description,
                        "status": "ready",
                        "detail": status_detail,
                    },
                )
            except Exception as e:
                logger.debug(f"Registry skip {service_name}: {e}")

        # Register DI container (fast, no heavy instantiation)
        try:
            from app.services.interfaces.llm_service import ILLMService
            from app.services.interfaces.knowledge_base import IKnowledgeBase
            from app.services.interfaces.access_controller import IAccessController
            from app.services.interfaces.database_connection import IDatabaseConnection
            from app.services.llm import MockLLMService
            from app.services.knowledge_base import AuditKnowledgeBase
            from app.services.access_controller import AccessController
            from app.services.database_connection import DatabaseConnectionService

            def create_access_controller(db_connection: IDatabaseConnection):
                return AccessController(db_connection)

            container.register_factory(IDatabaseConnection, DatabaseConnectionService, lifetime="singleton")
            container.register_with_hooks(
                IAccessController,
                create_access_controller,
                lifetime="singleton"
            )
            container.register_factory(ILLMService, MockLLMService, lifetime="singleton")
            container.register_factory(IKnowledgeBase, AuditKnowledgeBase, lifetime="singleton")

            logger.info("DI container registered (lazy)")
        except Exception as e:
            logger.debug(f"DI container registration skipped: {e}")

    except Exception as e:
        logger.warning(f"Fast service registration failed: {e}")


def _check_services_non_blocking():
    """Check external services without blocking"""
    try:
        from app.core.optimized_service_manager import check_and_start_services_optimized
        result = check_and_start_services_optimized()
        return result
    except Exception as e:
        logger.warning(f"Service check failed (non-critical): {e}")
        return {"error": str(e)}


def _init_database_background():
    """Initialize database in background"""
    try:
        from app.database.auto_init import auto_init_database
        from app.database.default_user import create_default_admin

        db_result = auto_init_database()
        if db_result.get("status") == "success":
            create_default_admin()
            logger.info("Database initialized (background)")
        return db_result
    except Exception as e:
        logger.debug(f"Background database init skipped: {e}")
        return {"error": str(e)}


def _start_model_warmup_background():
    """Start model warmup in background thread"""
    import threading
    import asyncio

    def _warmup():
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            from app.services.model_health_checker import get_health_report_async
            report = loop.run_until_complete(get_health_report_async())
            logger.info(f"Model warmup completed: {report}")
        except Exception as e:
            logger.debug(f"Model warmup failed: {e}")
        finally:
            loop.close()

    thread = threading.Thread(target=_warmup, daemon=True)
    thread.start()
    logger.info("Model warmup started in background")


def get_monitoring_data() -> Dict[str, Any]:
    """Get monitoring data (service registry + startup status)"""
    data = {}
    try:
        from app.core.registry import service_registry
        data["registry_services"] = service_registry.list_services()
    except Exception as e:
        data["registry_error"] = str(e)
    try:
        from app.core.startup_optimizer import startup_optimizer
        data["startup"] = startup_optimizer.get_performance_report()
    except Exception as exc:
        logger.warning(f"[core.optimized_bootstrap] Unhandled Exception: {exc}", exc_info=True)
        pass
    return data


def get_startup_performance_report() -> Dict[str, Any]:
    """Get comprehensive startup performance report"""
    try:
        from app.core.startup_optimizer import startup_optimizer
        return startup_optimizer.get_performance_report()
    except Exception as e:
        return {"error": str(e)}


def shutdown_system_optimized():
    """Optimized system shutdown"""
    try:
        from app.core.startup_optimizer import startup_optimizer
        startup_optimizer.shutdown()
    except Exception as e:
        logger.debug(f"Optimizer shutdown skipped: {e}")

    try:
        from app.core.health import system_health_monitor
        system_health_monitor.stop()
    except Exception as e:
        logger.debug(f"Health monitor stop skipped: {e}")

    try:
        from app.services.system_monitor import system_monitor
        if system_monitor:
            system_monitor.stop()
    except Exception as e:
        logger.debug(f"System monitor stop skipped: {e}")

    try:
        from app.ai.enhanced_ai_learning import enhanced_ai_learning
from app.core.logger import logger
# logger migrated to app.core.logger
        if enhanced_ai_learning:
            enhanced_ai_learning.stop()
    except Exception as e:
        logger.debug(f"AI learning stop skipped: {e}")

    logger.info("Optimized system shutdown completed")
