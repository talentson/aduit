"""
System Bootstrap Management Module
Responsible for system initialization, resource loading, service startup, and monitoring
"""

from app.core.logger import logger
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from app.core.config import config
from app.core.logger import logger
from app.core.container import container
from app.core.registry import service_registry
from app.core.event_bus import event_bus

# 设置 HuggingFace SSL 验证（必须在其他模块导入之前）
os.environ.setdefault("HF_HUB_DISABLE_SSL_VERIFICATION", os.environ.get("HF_HUB_DISABLE_SSL_VERIFICATION", "true"))
os.environ.setdefault("HF_ENDPOINT", os.environ.get("HF_ENDPOINT", "https://hf-mirror.com"))


class BootstrapManager:
    """Bootstrap Manager"""

    def __init__(self):
        self.start_time = 0.0
        self.end_time = 0.0
        self.services = {}
        self.resources = {}
        self.init_tasks = []
        self.shutdown_tasks = []
        self.monitoring_data = {}

    def register_service(
        self, name: str, init_func: Callable, shutdown_func: Optional[Callable] = None
    ):
        """Register service"""
        self.services[name] = {
            "init": init_func,
            "shutdown": shutdown_func,
            "status": "inactive",
        }

    def register_resource(
        self, name: str, load_func: Callable, unload_func: Optional[Callable] = None
    ):
        """Register resource"""
        self.resources[name] = {
            "load": load_func,
            "unload": unload_func,
            "status": "unloaded",
        }

    def register_init_task(self, task: Callable):
        """Register initialization task"""
        self.init_tasks.append(task)

    def register_shutdown_task(self, task: Callable):
        """Register shutdown task"""
        self.shutdown_tasks.append(task)

    def start(self) -> Dict[str, Any]:
        """Start system"""
        self.start_time = time.time()
        self.monitoring_data = {
            "start_time": self.start_time,
            "services": {},
            "resources": {},
            "tasks": {},
        }

        try:
            self._execute_init_tasks()
            self._load_resources()
            self._init_services()
            self._register_services_with_registry()

            self.end_time = time.time()
            startup_time = self.end_time - self.start_time

            logger.info(f"System startup completed, duration: {startup_time:.2f}s")

            return {
                "status": "success",
                "startup_time": startup_time,
                "services": {
                    name: info["status"] for name, info in self.services.items()
                },
                "resources": {
                    name: info["status"] for name, info in self.resources.items()
                },
            }

        except Exception as e:
            logger.error(f"System startup failed: {e}")
            return {"status": "failed", "error": str(e)}

    def shutdown(self) -> Dict[str, Any]:
        """Shutdown system"""
        try:
            self._shutdown_services()
            self._unload_resources()
            self._execute_shutdown_tasks()

            logger.info("System shutdown completed")

            return {"status": "success"}

        except Exception as e:
            logger.error(f"System shutdown failed: {e}")
            return {"status": "failed", "error": str(e)}

    def _execute_init_tasks(self):
        """Execute initialization tasks"""
        for i, task in enumerate(self.init_tasks):
            task_name = f"init_task_{i + 1}"
            start_time = time.time()
            try:
                task()
                duration = time.time() - start_time
                self.monitoring_data["tasks"][task_name] = {
                    "status": "success",
                    "duration": duration,
                }
                logger.info(
                    f"Init task {task_name} completed, duration: {duration:.2f}s"
                )
            except Exception as e:
                duration = time.time() - start_time
                self.monitoring_data["tasks"][task_name] = {
                    "status": "failed",
                    "duration": duration,
                    "error": str(e),
                }
                logger.error(f"Init task {task_name} failed: {e}")

    def _load_resources(self):
        """Load resources"""
        for name, resource in self.resources.items():
            start_time = time.time()
            try:
                resource["load"]()
                resource["status"] = "loaded"
                duration = time.time() - start_time
                self.monitoring_data["resources"][name] = {
                    "status": "loaded",
                    "duration": duration,
                }
                logger.info(f"Resource {name} loaded, duration: {duration:.2f}s")
            except Exception as e:
                resource["status"] = "failed"
                duration = time.time() - start_time
                self.monitoring_data["resources"][name] = {
                    "status": "failed",
                    "duration": duration,
                    "error": str(e),
                }
                logger.error(f"Resource {name} loading failed: {e}")

    def _init_services(self):
        """Initialize services"""
        for name, service in self.services.items():
            start_time = time.time()
            try:
                service["init"]()
                service["status"] = "active"
                duration = time.time() - start_time
                self.monitoring_data["services"][name] = {
                    "status": "active",
                    "duration": duration,
                }
                logger.info(f"Service {name} initialized, duration: {duration:.2f}s")
            except Exception as e:
                service["status"] = "failed"
                duration = time.time() - start_time
                self.monitoring_data["services"][name] = {
                    "status": "failed",
                    "duration": duration,
                    "error": str(e),
                }
                logger.error(f"Service {name} initialization failed: {e}")

    def _register_services_with_registry(self):
        """Register services to service registry and DI container"""
        services_to_register = [
            ("llm_service", "LLM Service", "Model will be loaded on first use"),
            (
                "audit_rules",
                "Audit Rules Database",
                "Rules will be loaded on first use",
            ),
            (
                "vector_service",
                "Vector Search Service",
                "Service will be loaded on first use",
            ),
            (
                "knowledge_base",
                "Knowledge Base Service",
                "Service will be loaded on first use",
            ),
            (
                "access_controller",
                "Access Controller",
                "Handles authentication and authorization",
            ),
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
                logger.warning(f"{description} registration to registry failed: {e}")

        # Register services with DI container for auto-wiring
        try:
            from app.services.interfaces.llm_service import ILLMService
            from app.services.interfaces.knowledge_base import IKnowledgeBase
            from app.services.interfaces.access_controller import IAccessController
            from app.services.interfaces.database_connection import IDatabaseConnection
            from app.services.llm_service import MockLLMService
            from app.services.knowledge_base import AuditKnowledgeBase
            from app.services.access_controller import AccessController
            from app.services.database_connection import DatabaseConnectionService
            import asyncpg
            import os
            
            # Register implementations with interfaces for auto-wiring
            # For AccessController, we inject the database connection service
            def create_access_controller(db_connection: IDatabaseConnection):
                return AccessController(db_connection)
            
            # Register database connection service
            container.register_factory(IDatabaseConnection, DatabaseConnectionService, lifetime="singleton")
            
            # Register AccessController with dependency injection
            container.register_with_hooks(
                IAccessController,
                create_access_controller,
                lifetime="singleton"
            )
            
            # Register MockLLMService for ILLMService (to avoid instantiating abstract class)
            container.register_factory(ILLMService, MockLLMService, lifetime="singleton")
            container.register_factory(IKnowledgeBase, AuditKnowledgeBase, lifetime="singleton")
            
            logger.info("Registered core services with DI container for auto-wiring")
        except Exception as e:
            logger.warning(f"Failed to register services with DI container: {e}")

    def _shutdown_services(self):
        """Shutdown services"""
        for name, service in self.services.items():
            if service["status"] == "active" and service["shutdown"]:
                try:
                    service["shutdown"]()
                    service["status"] = "inactive"
                    logger.info(f"Service {name} shutdown completed")
                except Exception as e:
                    logger.error(f"Service {name} shutdown failed: {e}")

    def _unload_resources(self):
        """Unload resources"""
        for name, resource in self.resources.items():
            if resource["status"] == "loaded" and resource["unload"]:
                try:
                    resource["unload"]()
                    resource["status"] = "unloaded"
                    logger.info(f"Resource {name} unloaded")
                except Exception as e:
                    logger.error(f"Resource {name} unloading failed: {e}")

    def _execute_shutdown_tasks(self):
        """Execute shutdown tasks"""
        for i, task in enumerate(self.shutdown_tasks):
            task_name = f"shutdown_task_{i + 1}"
            try:
                task()
                logger.info(f"Shutdown task {task_name} completed")
            except Exception as e:
                logger.error(f"Shutdown task {task_name} failed: {e}")

    def get_monitoring_data(self) -> Dict[str, Any]:
        """Get monitoring data"""
        registry_services = service_registry.list_services()
        self.monitoring_data["registry_services"] = registry_services
        return self.monitoring_data


class ResourceLoader:
    """Resource Loader"""

    def __init__(self):
        self.loaded_resources = set()

    def load_model(self, model_path: str) -> bool:
        """Load model"""
        try:
            logger.info(f"Loading model: {model_path}")
            self.loaded_resources.add(f"model:{model_path}")
            return True
        except Exception as e:
            logger.error(f"Model loading failed: {e}")
            return False

    def load_config(self, config_path: str) -> bool:
        """Load config"""
        try:
            logger.info(f"Loading config: {config_path}")
            self.loaded_resources.add(f"config:{config_path}")
            return True
        except Exception as e:
            logger.error(f"Config loading failed: {e}")
            return False

    def load_database(self, db_path: str) -> bool:
        """Load database"""
        try:
            logger.info(f"Loading database: {db_path}")
            self.loaded_resources.add(f"db:{db_path}")
            return True
        except Exception as e:
            logger.error(f"Database loading failed: {e}")
            return False

    def unload_resource(self, resource_id: str) -> bool:
        """Unload resource"""
        try:
            if resource_id in self.loaded_resources:
                self.loaded_resources.remove(resource_id)
                logger.info(f"Unloading resource: {resource_id}")
                return True
            return False
        except Exception as e:
            logger.error(f"Resource unloading failed: {e}")
            return False

    def get_loaded_resources(self) -> set:
        """Get loaded resources"""
        return self.loaded_resources


# Global bootstrap manager instance
bootstrap_manager = BootstrapManager()

# Global resource loader instance
resource_loader = ResourceLoader()


# Initialization function
def initialize_system():
    """Initialize system"""
    bootstrap_manager.register_init_task(
        lambda: logger.info("Initializing system environment")
    )

    # v5.0.0: Secret key security check
    try:
        from app.core.secret_manager import SecretManager

        def check_secrets():
            """Check and fix secret key configuration"""
            secret_manager = SecretManager()
            warnings = secret_manager.validate_and_fix()
            if warnings:
                logger.warning("=" * 60)
                logger.warning(f"发现 {len(warnings)} 个安全问题:")
                for warning in warnings:
                    logger.warning(f"  - {warning}")
                if any("自动生成" in w for w in warnings):
                    logger.warning("检测到自动生成的密钥，建议重启应用以应用新密钥")
                logger.warning("=" * 60)

        bootstrap_manager.register_init_task(check_secrets)
        logger.info("Secret key security check registered")
    except Exception as e:
        logger.warning(f"Secret key security check registration skipped: {e}")

    # v5.0.0: Model health check (optional, may block startup)
    # Default: skip startup model check, use lazy loading
    if os.environ.get("MODEL_HEALTH_CHECK_ON_STARTUP", "false").lower() == "true":
        try:
            from app.services.model_health_checker import get_health_report_async

            def check_model_health():
                """Check AI model health status"""
                import asyncio

                try:
                    loop = asyncio.get_running_loop()
                    import concurrent.futures

                    with concurrent.futures.ThreadPoolExecutor() as pool:
                        future = pool.submit(asyncio.run, get_health_report_async())
                        report = future.result(timeout=10)
                        logger.info(f"Model health status: {report}")
                except RuntimeError:
                    report = asyncio.run(get_health_report_async())
                    logger.info(f"Model health status: {report}")
                except Exception as e:
                    logger.warning(f"Model health check exception: {e}")

            bootstrap_manager.register_init_task(check_model_health)
            logger.info("Model health check registered")
        except Exception as e:
            logger.warning(f"Model health check registration skipped: {e}")
    else:
        logger.info("Model health check skipped (default lazy loading mode)")

    # Create required directory structure
    required_dirs = [config.UPLOAD_DIR, config.OUTPUT_DIR, config.LOG_DIR]
    for directory in required_dirs:
        bootstrap_manager.register_init_task(lambda d=directory: d.mkdir(exist_ok=True))

    # Database will be initialized on demand, skip startup initialization
    logger.info("Database will be initialized on demand")

    # Register service configuration (register only, no actual loading)
    try:
        from app.core.service_config import register_services

        bootstrap_manager.register_init_task(register_services)
        logger.info("Service configuration registered")
    except Exception as e:
        logger.warning(f"Service configuration registration skipped: {e}")

    # Check and start external services (Ollama, Redis, etc.)
    try:
        from app.core.service_manager import check_and_start_services

        bootstrap_manager.register_init_task(check_and_start_services)
        logger.info("External service management registered")
    except Exception as e:
        logger.warning(f"External service management registration skipped: {e}")

    # Add background model preload task (non-blocking)
    if os.environ.get("PRELOAD_MODELS_ON_STARTUP", "false").lower() == "true":

        def preload_models_background():
            """Background preload AI models"""
            import threading
            import asyncio

            def _preload():
                try:
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
                    from app.services.model_health_checker import (
                        get_health_report_async,
                    )

                    report = loop.run_until_complete(get_health_report_async())
                    logger.info(f"Background model warmup completed: {report}")
                except Exception as e:
                    logger.warning(f"Background model warmup failed: {e}")
                finally:
                    loop.close()

            thread = threading.Thread(target=_preload, daemon=True)
            thread.start()
            logger.info("Background model warmup thread started")

        bootstrap_manager.register_init_task(preload_models_background)

    # Start system
    return bootstrap_manager.start()


# Shutdown function
def shutdown_system():
    """Shutdown system"""
    return bootstrap_manager.shutdown()


# Get monitoring data
def get_monitoring_data():
    """Get monitoring data"""
    return bootstrap_manager.get_monitoring_data()
