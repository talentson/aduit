from typing import Any, Dict, Callable, Type, List, Optional, Union, Set
import inspect
import asyncio
from contextlib import asynccontextmanager
from functools import wraps
import logging


class Container:
    """依赖注入容器 - 支持自动解析、生命周期管理、作用域隔离和自动注册"""

    def __init__(self):
        self.services: Dict[type, Any] = {}
        self.factories: Dict[type, Callable] = {}
        self.singletons: Dict[type, Any] = {}
        self.lifetimes: Dict[type, str] = {}
        self.tags: Dict[str, List[type]] = {}
        self._initializers: Dict[type, Callable] = {}
        self._disposers: Dict[type, Callable] = {}
        # 自动注册相关
        self._auto_register_types: Set[type] = set()
        self._logger = logging.getLogger(__name__)

    def register(
        self,
        interface: type,
        implementation: Any,
        lifetime: str = "transient",
        tags: Optional[List[str]] = None,
    ) -> None:
        """注册服务实例"""
        self.services[interface] = implementation
        self.lifetimes[interface] = lifetime
        if tags:
            for tag in tags:
                if tag not in self.tags:
                    self.tags[tag] = []
                self.tags[tag].append(interface)

    def register_factory(
        self,
        interface: type,
        factory: Callable,
        lifetime: str = "transient",
        tags: Optional[List[str]] = None,
    ) -> None:
        """注册服务工厂"""
        self.factories[interface] = factory
        self.lifetimes[interface] = lifetime
        if tags:
            for tag in tags:
                if tag not in self.tags:
                    self.tags[tag] = []
                self.tags[tag].append(interface)

    def register_singleton(
        self, interface: type, instance: Any, tags: Optional[List[str]] = None
    ) -> None:
        """注册单例服务"""
        self.singletons[interface] = instance
        self.lifetimes[interface] = "singleton"
        if tags:
            for tag in tags:
                if tag not in self.tags:
                    self.tags[tag] = []
                self.tags[tag].append(interface)

    def register_with_hooks(
        self,
        interface: type,
        factory: Callable,
        initializer: Optional[Callable] = None,
        disposer: Optional[Callable] = None,
        lifetime: str = "singleton",
        tags: Optional[List[str]] = None,
    ) -> None:
        """注册服务并支持初始化和销毁钩子"""
        self.factories[interface] = factory
        self.lifetimes[interface] = lifetime
        if tags:
            for tag in tags:
                if tag not in self.tags:
                    self.tags[tag] = []
                self.tags[tag].append(interface)
        if initializer:
            self._initializers[interface] = initializer
        if disposer:
            self._disposers[interface] = disposer

    def dispose(self, interface: type) -> None:
        """销毁服务并调用清理钩子"""
        if interface in self._disposers:
            try:
                self._disposers[interface]()
            except Exception:
                pass
        if interface in self.singletons:
            del self.singletons[interface]
        if interface in self.services:
            del self.services[interface]
        # Remove from auto-register tracking
        self._auto_register_types.discard(interface)

    def dispose_all(self) -> None:
        for interface in list(self._disposers.keys()):
            self.dispose(interface)
        self.services.clear()
        self.factories.clear()
        self.singletons.clear()
        self._auto_register_types.clear()

    def register_auto(self, interface: type, implementation: Any = None, lifetime: str = "singleton", tags: Optional[List[str]] = None) -> None:
        """注册服务用于自动装配"""
        if implementation is None:
            implementation = interface
            
        self.register_factory(interface, implementation, lifetime=lifetime, tags=tags)
        self._auto_register_types.add(interface)
        self._logger.debug(f"Registered auto-wired service: {interface.__name__}")

    def is_auto_registered(self, interface: type) -> bool:
        """检查接口是否已注册为自动装配"""
        return interface in self._auto_register_types

    def resolve(self, interface: type) -> Any:
        """解析服务"""
        # 首先检查单例
        if interface in self.singletons:
            return self.singletons[interface]

        # 然后检查已注册的服务
        if interface in self.services:
            return self.services[interface]

        # 最后检查工厂
        if interface in self.factories:
            factory = self.factories[interface]
            # 自动解析工厂依赖
            instance = self._resolve_with_dependencies(factory)

            # 根据生命周期缓存实例
            lifetime = self.lifetimes.get(interface, "transient")
            if lifetime == "singleton":
                self.singletons[interface] = instance
            elif lifetime == "scoped":
                self.services[interface] = instance

            return instance

        # 如果是自动注册类型但尚未注册，尝试自动注册
        if self.is_auto_registered(interface):
            try:
                # 尝试从injectable装饰器获取信息
                if hasattr(interface, '_injectable'):
                    lifetime = getattr(interface, '_injectable_lifetime', 'singleton')
                    tags = getattr(interface, '_injectable_tags', [])
                    self.register_factory(interface, interface, lifetime=lifetime, tags=tags)
                    # 递归解析
                    return self.resolve(interface)
            except Exception as e:
                self._logger.warning(f"Failed to auto-register {interface.__name__}: {e}")

        raise ValueError(f"Service {interface} not registered")

    @asynccontextmanager
    async def scoped(self):
        """创建异步作用域容器"""
        scoped_container = Container()
        scoped_container.singletons = self.singletons.copy()
        scoped_container.factories = self.factories.copy()
        scoped_container.lifetimes = self.lifetimes.copy()
        try:
            yield scoped_container
        finally:
            scoped_container.clear_scope()

    def resolve(self, interface: type) -> Any:
        """解析服务"""
        # 首先检查单例
        if interface in self.singletons:
            return self.singletons[interface]

        # 然后检查已注册的服务
        if interface in self.services:
            return self.services[interface]

        # 最后检查工厂
        if interface in self.factories:
            factory = self.factories[interface]
            # 自动解析工厂依赖
            instance = self._resolve_with_dependencies(factory)

            # 根据生命周期缓存实例
            lifetime = self.lifetimes.get(interface, "transient")
            if lifetime == "singleton":
                self.singletons[interface] = instance
            elif lifetime == "scoped":
                self.services[interface] = instance

            return instance

        raise ValueError(f"Service {interface} not registered")

    def _resolve_with_dependencies(self, factory: Callable) -> Any:
        """自动解析工厂依赖"""
        sig = inspect.signature(factory)
        kwargs = {}

        for param_name, param in sig.parameters.items():
            if param.annotation != inspect.Parameter.empty:
                try:
                    # 尝试解析依赖
                    kwargs[param_name] = self.resolve(param.annotation)
                except ValueError:
                    # 如果依赖未注册，使用默认值
                    if param.default != inspect.Parameter.empty:
                        kwargs[param_name] = param.default
                    else:
                        raise

        return factory(**kwargs)

    def has(self, interface: type) -> bool:
        """检查服务是否已注册"""
        return (
            interface in self.services
            or interface in self.factories
            or interface in self.singletons
        )

    def get_by_tag(self, tag: str) -> List[Any]:
        """根据标签获取服务"""
        if tag not in self.tags:
            return []

        services = []
        for interface in self.tags[tag]:
            services.append(self.resolve(interface))

        return services

    def clear(self) -> None:
        """清除所有服务"""
        self.services.clear()
        self.factories.clear()
        # 保留单例

    def clear_scope(self) -> None:
        """清除作用域服务"""
        to_remove = []
        for interface, lifetime in self.lifetimes.items():
            if lifetime == "scoped" and interface in self.services:
                to_remove.append(interface)

        for interface in to_remove:
            del self.services[interface]


# 全局容器实例
container = Container()


def injectable(lifetime: str = "singleton", tags: Optional[List[str]] = None, auto_register: bool = True):
    """服务注册装饰器

    Args:
        lifetime: 服务生命周期 (singleton, transient, scoped)
        tags: 服务标签列表
        auto_register: 是否自动注册到容器，设置为False时仅标记为可注入但不自动注册
    """

    def decorator(cls):
        # 标记类为可注入
        cls._injectable = True
        cls._injectable_lifetime = lifetime
        cls._injectable_tags = tags or []
        
        # 如果启用自动注册，则注册到容器
        if auto_register:
            container.register_factory(cls, cls, lifetime=lifetime, tags=tags)
        return cls

    return decorator


def inject(interface: type):
    """依赖注入装饰器"""

    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            if interface not in kwargs:
                kwargs[interface.__name__.lower()] = container.resolve(interface)
            return func(*args, **kwargs)

        return wrapper

    return decorator
