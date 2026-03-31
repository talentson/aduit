from typing import Dict, Any, Optional
from app.modules.core.container import container


class ServiceRegistry:
    """服务注册表"""

    def __init__(self):
        self.services: Dict[str, Dict[str, Any]] = {}

    def register_service(self, name: str, service: Any, version: str = "1.0", metadata: Optional[Dict[str, Any]] = None) -> None:
        """注册服务"""
        self.services[name] = {
            "service": service,
            "version": version,
            "status": "active",
            "metadata": metadata or {}
        }
        # 同时注册到容器
        container.register(name, service, singleton=True)

    def get_service(self, name: str, version: Optional[str] = None) -> Any:
        """获取服务"""
        if name not in self.services:
            raise ValueError(f"Service {name} not found")
        
        service_info = self.services[name]
        if version and service_info["version"] != version:
            raise ValueError(f"Service {name} version {version} not found")
        
        return service_info["service"]

    def list_services(self) -> Dict[str, Dict[str, Any]]:
        """列出所有服务"""
        return {name: {
            "version": info["version"],
            "status": info["status"],
            "metadata": info["metadata"]
        } for name, info in self.services.items()}

    def update_service_status(self, name: str, status: str) -> None:
        """更新服务状态"""
        if name in self.services:
            self.services[name]["status"] = status

    def remove_service(self, name: str) -> None:
        """移除服务"""
        if name in self.services:
            del self.services[name]
            # 同时从容器中移除
            if container.has(name):
                container.remove(name)

    def get_service_status(self, name: str) -> str:
        """获取服务状态"""
        if name in self.services:
            return self.services[name]["status"]
        raise ValueError(f"Service {name} not found")


# 全局服务注册表实例
service_registry = ServiceRegistry()
