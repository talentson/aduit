from typing import Any, Dict, Optional


class Container:
    """依赖注入容器"""

    def __init__(self):
        self.services: Dict[str, Any] = {}
        self.singletons: Dict[str, Any] = {}

    def register(self, name: str, service: Any, singleton: bool = False) -> None:
        """注册服务"""
        if singleton:
            self.singletons[name] = service
        else:
            self.services[name] = service

    def get(self, name: str) -> Any:
        """获取服务"""
        if name in self.singletons:
            return self.singletons[name]
        if name in self.services:
            return self.services[name]
        raise ValueError(f"Service {name} not found")

    def has(self, name: str) -> bool:
        """检查服务是否存在"""
        return name in self.services or name in self.singletons

    def remove(self, name: str) -> None:
        """移除服务"""
        if name in self.singletons:
            del self.singletons[name]
        elif name in self.services:
            del self.services[name]

    def list_services(self) -> list:
        """列出所有服务"""
        return list(self.services.keys()) + list(self.singletons.keys())


# 全局容器实例
container = Container()
