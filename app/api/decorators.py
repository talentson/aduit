"""
API装饰器模块
提供统一的API注册装饰器，简化API端点注册流程
"""

from typing import Any, Callable, Dict, List, Optional, TypeVar, Union
from functools import wraps
from fastapi import APIRouter, Depends, HTTPException
from fastapi.routing import APIRoute

T = TypeVar('T', bound=Callable[..., Any])


class APIRegistrar:
    """API注册器类"""
    
    def __init__(self):
        self.routes: List[Dict[str, Any]] = []
        self.routers: Dict[str, APIRouter] = {}
    
    def register_route(
        self,
        path: str,
        methods: List[str] = None,
        tags: List[str] = None,
        summary: str = None,
        description: str = None,
        response_model: Any = None,
        dependencies: List[Depends] = None,
        router_name: str = "default"
    ) -> Callable[[T], T]:
        """注册API路由的装饰器
        
        Args:
            path: API路径
            methods: HTTP方法列表，默认["GET"]
            tags: 标签列表
            summary: 摘要
            description: 描述
            response_model: 响应模型
            dependencies: 依赖项列表
            router_name: 路由器名称
        """
        if methods is None:
            methods = ["GET"]
        
        def decorator(func: T) -> T:
            # 确保路由器存在
            if router_name not in self.routers:
                self.routers[router_name] = APIRouter()
            
            # 注册路由
            router = self.routers[router_name]
            route = router.api_route(
                path=path,
                methods=methods,
                tags=tags,
                summary=summary or func.__doc__,
                description=description,
                response_model=response_model,
                dependencies=dependencies
            )
            
            # 保存路由信息
            self.routes.append({
                "path": path,
                "methods": methods,
                "tags": tags,
                "func": func,
                "router_name": router_name
            })
            
            return route(func)
        
        return decorator
    
    def get_router(self, router_name: str = "default") -> APIRouter:
        """获取指定名称的路由器
        
        Args:
            router_name: 路由器名称
            
        Returns:
            APIRouter实例
        """
        if router_name not in self.routers:
            self.routers[router_name] = APIRouter()
        return self.routers[router_name]
    
    def get_all_routers(self) -> Dict[str, APIRouter]:
        """获取所有路由器
        
        Returns:
            路由器字典
        """
        return self.routers


# 创建全局注册器实例
api_registrar = APIRegistrar()


# 便捷装饰器
def api_route(
    path: str,
    methods: List[str] = None,
    tags: List[str] = None,
    summary: str = None,
    description: str = None,
    response_model: Any = None,
    dependencies: List[Depends] = None,
    router_name: str = "default"
) -> Callable[[T], T]:
    """便捷API路由装饰器
    
    Args:
        path: API路径
        methods: HTTP方法列表，默认["GET"]
        tags: 标签列表
        summary: 摘要
        description: 描述
        response_model: 响应模型
        dependencies: 依赖项列表
        router_name: 路由器名称
    """
    return api_registrar.register_route(
        path=path,
        methods=methods,
        tags=tags,
        summary=summary,
        description=description,
        response_model=response_model,
        dependencies=dependencies,
        router_name=router_name
    )


def get_api_router(router_name: str = "default") -> APIRouter:
    """获取API路由器
    
    Args:
        router_name: 路由器名称
        
    Returns:
        APIRouter实例
    """
    return api_registrar.get_router(router_name)


def get_all_api_routers() -> Dict[str, APIRouter]:
    """获取所有API路由器
    
    Returns:
        路由器字典
    """
    return api_registrar.get_all_routers()