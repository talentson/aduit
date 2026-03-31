"""
依赖注入容器
实现简单的DI容器，支持服务注册和解析
"""

import inspect
from typing import Dict, Type, TypeVar, Callable, Any, Optional
from functools import wraps

T = TypeVar('T')


class ServiceLifetime:
    """服务生命周期"""
    SINGLETON = "singleton"
    SCOPED = "scoped"
    TRANSIENT = "transient"


class ServiceDescriptor:
    """服务描述符"""
    
    def __init__(
        self,
        interface: Type,
        implementation: Optional[Type] = None,
        factory: Optional[Callable] = None,
        instance: Optional[Any] = None,
        lifetime: str = ServiceLifetime.TRANSIENT
    ):
        self.interface = interface
        self.implementation = implementation
        self.factory = factory
        self.instance = instance
        self.lifetime = lifetime


class DIContainer:
    """依赖注入容器"""
    
    def __init__(self):
        self._services: Dict[Type, ServiceDescriptor] = {}
        self._singletons: Dict[Type, Any] = {}
        self._scoped_instances: Dict[int, Dict[Type, Any]] = {}
    
    def register(
        self,
        interface: Type[T],
        implementation: Optional[Type] = None,
        factory: Optional[Callable[..., T]] = None,
        instance: Optional[T] = None,
        lifetime: str = ServiceLifetime.TRANSIENT
    ) -> None:
        """
        注册服务
        
        Args:
            interface: 服务接口
            implementation: 实现类
            factory: 工厂函数
            instance: 单例实例
            lifetime: 生命周期
        """
        descriptor = ServiceDescriptor(
            interface=interface,
            implementation=implementation,
            factory=factory,
            instance=instance,
            lifetime=lifetime
        )
        self._services[interface] = descriptor
        
        # 如果是单例且提供了实例，直接缓存
        if lifetime == ServiceLifetime.SINGLETON and instance is not None:
            self._singletons[interface] = instance
    
    def register_instance(self, interface: Type[T], instance: T) -> None:
        """注册单例实例"""
        self.register(interface, instance=instance, lifetime=ServiceLifetime.SINGLETON)
    
    def register_factory(
        self,
        interface: Type[T],
        factory: Callable[..., T],
        lifetime: str = ServiceLifetime.TRANSIENT
    ) -> None:
        """注册工厂函数"""
        self.register(interface, factory=factory, lifetime=lifetime)
    
    def resolve(self, interface: Type[T], scope_id: Optional[int] = None) -> T:
        """
        解析服务
        
        Args:
            interface: 服务接口
            scope_id: 作用域ID（用于scoped生命周期）
        
        Returns:
            服务实例
        """
        if interface not in self._services:
            raise KeyError(f"Service {interface} not registered")
        
        descriptor = self._services[interface]
        
        # 单例生命周期
        if descriptor.lifetime == ServiceLifetime.SINGLETON:
            if interface not in self._singletons:
                self._singletons[interface] = self._create_instance(descriptor)
            return self._singletons[interface]
        
        # 作用域生命周期
        if descriptor.lifetime == ServiceLifetime.SCOPED:
            if scope_id is None:
                raise ValueError("Scope ID required for scoped service")
            if scope_id not in self._scoped_instances:
                self._scoped_instances[scope_id] = {}
            if interface not in self._scoped_instances[scope_id]:
                self._scoped_instances[scope_id][interface] = self._create_instance(descriptor)
            return self._scoped_instances[scope_id][interface]
        
        # 瞬态生命周期
        return self._create_instance(descriptor)
    
    def _create_instance(self, descriptor: ServiceDescriptor) -> Any:
        """创建服务实例"""
        # 如果提供了工厂函数，使用工厂函数
        if descriptor.factory:
            return self._inject_dependencies(descriptor.factory)
        
        # 如果提供了实例，直接返回
        if descriptor.instance:
            return descriptor.instance
        
        # 否则创建实现类实例
        implementation = descriptor.implementation or descriptor.interface
        return self._inject_dependencies(implementation)
    
    def _inject_dependencies(self, callable_obj: Callable) -> Any:
        """注入依赖"""
        signature = inspect.signature(callable_obj)
        params = signature.parameters
        
        kwargs = {}
        for name, param in params.items():
            if param.annotation != inspect.Parameter.empty:
                # 尝试从容器解析依赖
                try:
                    kwargs[name] = self.resolve(param.annotation)
                except KeyError:
                    # 如果依赖未注册，检查是否有默认值
                    if param.default != inspect.Parameter.empty:
                        kwargs[name] = param.default
                    else:
                        raise
            elif param.default != inspect.Parameter.empty:
                kwargs[name] = param.default
        
        return callable_obj(**kwargs)
    
    def create_scope(self, scope_id: int) -> None:
        """创建作用域"""
        self._scoped_instances[scope_id] = {}
    
    def dispose_scope(self, scope_id: int) -> None:
        """销毁作用域"""
        if scope_id in self._scoped_instances:
            del self._scoped_instances[scope_id]
    
    def clear(self) -> None:
        """清空容器"""
        self._services.clear()
        self._singletons.clear()
        self._scoped_instances.clear()


# 全局容器实例
_container: Optional[DIContainer] = None


def get_container() -> DIContainer:
    """获取全局容器实例"""
    global _container
    if _container is None:
        _container = DIContainer()
    return _container


def reset_container() -> None:
    """重置容器（主要用于测试）"""
    global _container
    _container = DIContainer()


def inject(func: Callable) -> Callable:
    """
    依赖注入装饰器
    自动为函数注入依赖参数
    """
    @wraps(func)
    def wrapper(*args, **kwargs):
        container = get_container()
        signature = inspect.signature(func)
        params = signature.parameters
        
        for name, param in params.items():
            if name not in kwargs and param.annotation != inspect.Parameter.empty:
                try:
                    kwargs[name] = container.resolve(param.annotation)
                except KeyError:
                    pass
        
        return func(*args, **kwargs)
    
    return wrapper
