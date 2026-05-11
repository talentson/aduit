"""
服务注册中心
统一管理全局服务实例，替代 global 变量
使用单例模式 + 延迟初始化
"""

from typing import Optional, Dict, Any, Callable
from app.core.logger import logger


class ServiceRegistry:
    """
    服务注册中心
    
    用于管理全局服务实例，避免使用 global 关键字
    支持延迟初始化和依赖注入
    """
    
    _instance: Optional['ServiceRegistry'] = None
    _services: Dict[str, Any] = {}
    _factories: Dict[str, Callable] = {}
    _initialized: Dict[str, bool] = {}
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    @classmethod
    def get_instance(cls) -> 'ServiceRegistry':
        """获取单例实例"""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance
    
    def register(self, name: str, service: Any, override: bool = False) -> None:
        """
        注册服务实例
        
        Args:
            name: 服务名称
            service: 服务实例
            override: 是否覆盖已有服务
        """
        if name in self._services and not override:
            logger.warning(f"Service '{name}' already registered, use override=True to replace")
            return
        
        self._services[name] = service
        self._initialized[name] = True
        logger.debug(f"Service registered: {name}")
    
    def register_factory(self, name: str, factory: Callable) -> None:
        """
        注册工厂函数（延迟初始化）
        
        Args:
            name: 服务名称
            factory: 工厂函数
        """
        self._factories[name] = factory
        self._initialized[name] = False
        logger.debug(f"Factory registered: {name}")
    
    def get(self, name: str) -> Optional[Any]:
        """
        获取服务实例
        
        Args:
            name: 服务名称
            
        Returns:
            服务实例，如果不存在则返回 None
        """
        # 如果已初始化，直接返回
        if name in self._services:
            return self._services[name]
        
        # 如果有工厂函数，延迟初始化
        if name in self._factories and not self._initialized.get(name, False):
            try:
                logger.info(f"Lazy initializing service: {name}")
                service = self._factories[name]()
                self._services[name] = service
                self._initialized[name] = True
                return service
            except Exception as e:
                logger.error(f"Failed to initialize service '{name}': {str(e)}")
                return None
        
        return None
    
    def resolve(self, name: str) -> Any:
        """
        解析服务（必须存在）
        
        Args:
            name: 服务名称
            
        Returns:
            服务实例
            
        Raises:
            KeyError: 服务未注册
        """
        service = self.get(name)
        if service is None:
            raise KeyError(f"Service '{name}' not registered or failed to initialize")
        return service
    
    def has(self, name: str) -> bool:
        """检查服务是否已注册"""
        return name in self._services or name in self._factories
    
    def unregister(self, name: str) -> bool:
        """
        注销服务
        
        Args:
            name: 服务名称
            
        Returns:
            是否成功注销
        """
        if name in self._services:
            del self._services[name]
        if name in self._factories:
            del self._factories[name]
        if name in self._initialized:
            del self._initialized[name]
        logger.debug(f"Service unregistered: {name}")
        return True
    
    def clear(self) -> None:
        """清空所有服务"""
        self._services.clear()
        self._factories.clear()
        self._initialized.clear()
        logger.info("All services cleared")
    
    def list_services(self) -> Dict[str, bool]:
        """列出所有服务及其状态"""
        return dict(self._initialized)


# 全局单例访问点
registry = ServiceRegistry.get_instance()


def get_service(name: str) -> Optional[Any]:
    """便捷函数：获取服务"""
    return registry.get(name)


def require_service(name: str) -> Any:
    """便捷函数：必需的服务（不存在则抛出异常）"""
    return registry.resolve(name)


def register_service(name: str, service: Any, override: bool = False) -> None:
    """便捷函数：注册服务"""
    registry.register(name, service, override)


def register_factory(name: str, factory: Callable) -> None:
    """便捷函数：注册工厂"""
    registry.register_factory(name, factory)
