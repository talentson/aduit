from typing import Dict, Any, Optional, List, Callable
import time


class ServiceRegistry:
    """服务注册表"""

    def __init__(self):
        self.services: Dict[str, Dict[str, Any]] = {}
        self.health_checks: Dict[str, Callable] = {}
        self.dependencies: Dict[str, List[str]] = {}
        self.service_versions: Dict[str, Dict[str, Any]] = {}  # 多版本支持

    def register_service(self, name: str, service: Any, version: str = "1.0", metadata: Optional[Dict[str, Any]] = None, 
                       health_check: Optional[Callable] = None, dependencies: Optional[List[str]] = None) -> None:
        """注册服务"""
        # 存储服务信息
        service_info = {
            "service": service,
            "version": version,
            "status": "active",
            "metadata": metadata or {},
            "registered_at": time.time(),
            "last_health_check": None,
            "health_status": "unknown"
        }
        
        # 支持多版本
        if name not in self.service_versions:
            self.service_versions[name] = {}
        self.service_versions[name][version] = service_info
        
        # 保持向后兼容，使用最新版本作为默认服务
        self.services[name] = service_info
        
        # 注册健康检查
        if health_check:
            self.health_checks[name] = health_check
        
        # 注册依赖
        if dependencies:
            self.dependencies[name] = dependencies

    def get_service(self, name: str, version: Optional[str] = None) -> Any:
        """获取服务"""
        if version:
            if name not in self.service_versions or version not in self.service_versions[name]:
                raise ValueError(f"Service {name} version {version} not found")
            return self.service_versions[name][version]["service"]
        else:
            if name not in self.services:
                raise ValueError(f"Service {name} not found")
            return self.services[name]["service"]

    def list_services(self) -> Dict[str, Dict[str, Any]]:
        """列出所有服务"""
        result = {}
        for name, versions in self.service_versions.items():
            for version, info in versions.items():
                service_key = f"{name}:{version}"
                result[service_key] = {
                    "name": name,
                    "version": info["version"],
                    "status": info["status"],
                    "health_status": info.get("health_status", "unknown"),
                    "metadata": info["metadata"],
                    "registered_at": info["registered_at"],
                    "last_health_check": info.get("last_health_check"),
                    "dependencies": self.dependencies.get(name, [])
                }
        return result

    def update_service_status(self, name: str, status: str, version: Optional[str] = None) -> None:
        """更新服务状态"""
        if version:
            if name in self.service_versions and version in self.service_versions[name]:
                self.service_versions[name][version]["status"] = status
        else:
            if name in self.services:
                self.services[name]["status"] = status
                # 更新所有版本的状态
                if name in self.service_versions:
                    for v_info in self.service_versions[name].values():
                        v_info["status"] = status

    def remove_service(self, name: str, version: Optional[str] = None) -> None:
        """移除服务"""
        if version:
            if name in self.service_versions and version in self.service_versions[name]:
                del self.service_versions[name][version]
                # 如果是最后一个版本，移除整个服务
                if not self.service_versions[name]:
                    del self.service_versions[name]
                    if name in self.services:
                        del self.services[name]
                    if name in self.health_checks:
                        del self.health_checks[name]
                    if name in self.dependencies:
                        del self.dependencies[name]
        else:
            if name in self.services:
                del self.services[name]
            if name in self.service_versions:
                del self.service_versions[name]
            if name in self.health_checks:
                del self.health_checks[name]
            if name in self.dependencies:
                del self.dependencies[name]

    def get_service_status(self, name: str, version: Optional[str] = None) -> str:
        """获取服务状态"""
        if version:
            if name in self.service_versions and version in self.service_versions[name]:
                return self.service_versions[name][version]["status"]
        else:
            if name in self.services:
                return self.services[name]["status"]
        raise ValueError(f"Service {name} not found")

    def check_service_health(self, name: str, version: Optional[str] = None) -> Dict[str, Any]:
        """检查服务健康状态"""
        if version:
            if name not in self.service_versions or version not in self.service_versions[name]:
                raise ValueError(f"Service {name} version {version} not found")
            service_info = self.service_versions[name][version]
        else:
            if name not in self.services:
                raise ValueError(f"Service {name} not found")
            service_info = self.services[name]
        
        health_status = "unknown"
        health_details = {}
        
        if name in self.health_checks:
            try:
                health_result = self.health_checks[name]()
                health_status = "healthy" if health_result.get("healthy", False) else "unhealthy"
                health_details = health_result.get("details", {})
            except Exception as e:
                health_status = "error"
                health_details = {"error": str(e)}
        
        # 更新健康状态
        service_info["health_status"] = health_status
        service_info["last_health_check"] = time.time()
        service_info["health_details"] = health_details
        
        return {
            "status": service_info["status"],
            "health_status": health_status,
            "last_health_check": service_info["last_health_check"],
            "health_details": health_details
        }

    def check_all_services_health(self) -> Dict[str, Dict[str, Any]]:
        """检查所有服务的健康状态"""
        results = {}
        for name in self.services:
            results[name] = self.check_service_health(name)
        return results

    def get_service_dependencies(self, name: str) -> List[str]:
        """获取服务依赖"""
        return self.dependencies.get(name, [])

    def get_dependent_services(self, name: str) -> List[str]:
        """获取依赖指定服务的所有服务"""
        dependent_services = []
        for service_name, deps in self.dependencies.items():
            if name in deps:
                dependent_services.append(service_name)
        return dependent_services


# 全局服务注册表实例
service_registry = ServiceRegistry()
