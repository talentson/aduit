"""
系统启动管理模块
负责系统的初始化、资源加载、服务启动和监控
"""

from app.core.logger import logger
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from app.modules.core.config import config
from app.core.logger import logger
from app.modules.core.container import container
from app.modules.core.registry import service_registry
from app.modules.core.event_bus import event_bus


class BootstrapManager:
    """启动管理器"""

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
        """注册服务"""
        self.services[name] = {"init": init_func, "shutdown": shutdown_func, "status": "inactive"}

    def register_resource(
        self, name: str, load_func: Callable, unload_func: Optional[Callable] = None
    ):
        """注册资源"""
        self.resources[name] = {"load": load_func, "unload": unload_func, "status": "unloaded"}

    def register_init_task(self, task: Callable):
        """注册初始化任务"""
        self.init_tasks.append(task)

    def register_shutdown_task(self, task: Callable):
        """注册关闭任务"""
        self.shutdown_tasks.append(task)

    def start(self) -> Dict[str, Any]:
        """启动系统"""
        self.start_time = time.time()
        self.monitoring_data = {
            "start_time": self.start_time,
            "services": {},
            "resources": {},
            "tasks": {},
        }

        try:
            logger.info("开始执行初始化任务...")
            self._execute_init_tasks()
            logger.info("初始化任务执行完成")
            
            logger.info("开始加载资源...")
            self._load_resources()
            logger.info("资源加载完成")
            
            logger.info("开始初始化服务...")
            self._init_services()
            logger.info("服务初始化完成")
            
            logger.info("开始注册服务到注册表...")
            self._register_services_with_registry()
            logger.info("服务注册完成")

            self.end_time = time.time()
            startup_time = self.end_time - self.start_time

            logger.info(f"系统启动完成，耗时: {startup_time:.2f}秒")

            return {
                "status": "success",
                "startup_time": startup_time,
                "services": {name: info["status"] for name, info in self.services.items()},
                "resources": {name: info["status"] for name, info in self.resources.items()},
            }

        except Exception as e:
            logger.error(f"系统启动失败: {e}")
            return {"status": "failed", "error": str(e)}

    def shutdown(self) -> Dict[str, Any]:
        """关闭系统"""
        try:
            self._shutdown_services()
            self._unload_resources()
            self._execute_shutdown_tasks()

            logger.info("系统关闭完成")

            return {"status": "success"}

        except Exception as e:
            logger.error(f"系统关闭失败: {e}")
            return {"status": "failed", "error": str(e)}

    def _execute_init_tasks(self):
        """执行初始化任务"""
        for i, task in enumerate(self.init_tasks):
            task_name = f"init_task_{i+1}"
            start_time = time.time()
            try:
                task()
                duration = time.time() - start_time
                self.monitoring_data["tasks"][task_name] = {
                    "status": "success",
                    "duration": duration,
                }
                logger.info(f"初始化任务 {task_name} 完成，耗时: {duration:.2f}秒")
            except Exception as e:
                duration = time.time() - start_time
                self.monitoring_data["tasks"][task_name] = {
                    "status": "failed",
                    "duration": duration,
                    "error": str(e),
                }
                logger.error(f"初始化任务 {task_name} 失败: {e}")

    def _load_resources(self):
        """加载资源"""
        for name, resource in self.resources.items():
            start_time = time.time()
            try:
                resource["load"]()
                resource["status"] = "loaded"
                duration = time.time() - start_time
                self.monitoring_data["resources"][name] = {"status": "loaded", "duration": duration}
                logger.info(f"资源 {name} 加载完成，耗时: {duration:.2f}秒")
            except Exception as e:
                resource["status"] = "failed"
                duration = time.time() - start_time
                self.monitoring_data["resources"][name] = {
                    "status": "failed",
                    "duration": duration,
                    "error": str(e),
                }
                logger.error(f"资源 {name} 加载失败: {e}")

    def _init_services(self):
        """初始化服务"""
        for name, service in self.services.items():
            start_time = time.time()
            try:
                service["init"]()
                service["status"] = "active"
                duration = time.time() - start_time
                self.monitoring_data["services"][name] = {"status": "active", "duration": duration}
                logger.info(f"服务 {name} 初始化完成，耗时: {duration:.2f}秒")
            except Exception as e:
                service["status"] = "failed"
                duration = time.time() - start_time
                self.monitoring_data["services"][name] = {
                    "status": "failed",
                    "duration": duration,
                    "error": str(e),
                }
                logger.error(f"服务 {name} 初始化失败: {e}")

    def _register_services_with_registry(self):
        """将服务注册到服务注册表"""
        # 注册核心服务到服务注册表
        try:
            from app.modules.services.llm_service import llm_manager
            service_registry.register_service("llm_service", llm_manager, "1.0", {
                "description": "大语言模型服务",
                "models": llm_manager.list_models()
            })
        except Exception as e:
            logger.warning(f"LLM服务注册到注册表失败: {e}")

        try:
            from app.modules.services.audit_rules_database import audit_rules_database
            service_registry.register_service("audit_rules", audit_rules_database, "1.0", {
                "description": "审计规则数据库",
                "rule_count": len(audit_rules_database.get_all_rules())
            })
        except Exception as e:
            logger.warning(f"审计规则服务注册到注册表失败: {e}")

    def _shutdown_services(self):
        """关闭服务"""
        for name, service in self.services.items():
            if service["status"] == "active" and service["shutdown"]:
                try:
                    service["shutdown"]()
                    service["status"] = "inactive"
                    logger.info(f"服务 {name} 关闭完成")
                except Exception as e:
                    logger.error(f"服务 {name} 关闭失败: {e}")

    def _unload_resources(self):
        """卸载资源"""
        for name, resource in self.resources.items():
            if resource["status"] == "loaded" and resource["unload"]:
                try:
                    resource["unload"]()
                    resource["status"] = "unloaded"
                    logger.info(f"资源 {name} 卸载完成")
                except Exception as e:
                    logger.error(f"资源 {name} 卸载失败: {e}")

    def _execute_shutdown_tasks(self):
        """执行关闭任务"""
        for i, task in enumerate(self.shutdown_tasks):
            task_name = f"shutdown_task_{i+1}"
            try:
                task()
                logger.info(f"关闭任务 {task_name} 完成")
            except Exception as e:
                logger.error(f"关闭任务 {task_name} 失败: {e}")

    def get_monitoring_data(self) -> Dict[str, Any]:
        """获取监控数据"""
        # 添加服务注册表中的服务状态
        registry_services = service_registry.list_services()
        self.monitoring_data["registry_services"] = registry_services
        return self.monitoring_data


class ResourceLoader:
    """资源加载器"""

    def __init__(self):
        self.loaded_resources = set()

    def load_model(self, model_path: str) -> bool:
        """加载模型"""
        try:
            logger.info(f"加载模型: {model_path}")
            self.loaded_resources.add(f"model:{model_path}")
            return True
        except Exception as e:
            logger.error(f"加载模型失败: {e}")
            return False

    def load_config(self, config_path: str) -> bool:
        """加载配置"""
        try:
            logger.info(f"加载配置: {config_path}")
            self.loaded_resources.add(f"config:{config_path}")
            return True
        except Exception as e:
            logger.error(f"加载配置失败: {e}")
            return False

    def load_database(self, db_path: str) -> bool:
        """加载数据库"""
        try:
            logger.info(f"加载数据库: {db_path}")
            self.loaded_resources.add(f"db:{db_path}")
            return True
        except Exception as e:
            logger.error(f"加载数据库失败: {e}")
            return False

    def unload_resource(self, resource_id: str) -> bool:
        """卸载资源"""
        try:
            if resource_id in self.loaded_resources:
                self.loaded_resources.remove(resource_id)
                logger.info(f"卸载资源: {resource_id}")
                return True
            return False
        except Exception as e:
            logger.error(f"卸载资源失败: {e}")
            return False

    def get_loaded_resources(self) -> set:
        """获取已加载的资源"""
        return self.loaded_resources


# 全局启动管理器实例
bootstrap_manager = BootstrapManager()

# 全局资源加载器实例
resource_loader = ResourceLoader()


# 初始化函数
def initialize_system():
    """初始化系统"""
    logger.info("开始初始化系统...")
    
    # 注册初始化任务
    logger.info("注册初始化任务...")
    bootstrap_manager.register_init_task(lambda: logger.info("初始化系统环境"))
    bootstrap_manager.register_init_task(lambda: config.UPLOAD_DIR.mkdir(exist_ok=True))
    bootstrap_manager.register_init_task(lambda: config.OUTPUT_DIR.mkdir(exist_ok=True))
    bootstrap_manager.register_init_task(lambda: config.LOG_DIR.mkdir(exist_ok=True))
    
    logger.info("初始化任务注册完成")

    # 注册资源
    logger.info("注册资源...")
    bootstrap_manager.register_resource(
        "vector_db",
        lambda: resource_loader.load_database("vector_db"),
        lambda: resource_loader.unload_resource("db:vector_db"),
    )

    bootstrap_manager.register_resource(
        "rerank_db",
        lambda: resource_loader.load_database("rerank_db"),
        lambda: resource_loader.unload_resource("db:rerank_db"),
    )
    
    logger.info("资源注册完成")

    # 注册服务
    logger.info("注册服务...")
    try:
        from app.modules.services.llm_service import llm_manager
        logger.info("LLM服务模块导入成功")

        bootstrap_manager.register_service(
            "llm_service",
            lambda: logger.info("LLM服务已初始化"),
            lambda: logger.info("LLM服务已关闭"),
        )
        logger.info("LLM服务注册成功")
    except Exception as e:
        logger.warning(f"LLM服务初始化跳过: {e}")

    try:
        from app.modules.services.audit_rules_database import audit_rules_database
        logger.info("审计规则服务模块导入成功")

        bootstrap_manager.register_service(
            "audit_rules", lambda: audit_rules_database._load_rules(), None
        )
        logger.info("审计规则服务注册成功")
    except Exception as e:
        logger.warning(f"审计规则服务初始化跳过: {e}")

    # 数据库将按需初始化，跳过启动时的初始化
    logger.info("数据库将按需初始化")

    # 启动系统
    logger.info("开始启动系统...")
    result = bootstrap_manager.start()
    logger.info(f"系统启动完成，结果: {result}")
    return result


# 关闭函数
def shutdown_system():
    """关闭系统"""
    return bootstrap_manager.shutdown()


# 获取监控数据
def get_monitoring_data():
    """获取监控数据"""
    return bootstrap_manager.get_monitoring_data()
