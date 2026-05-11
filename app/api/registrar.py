"""
API注册器模块
负责API端点的注册、管理和动态发现
"""

import importlib
import inspect
import os
from typing import Any, Dict, List, Optional, Set
from fastapi import APIRouter
from app.api.decorators import api_registrar
from app.core.logger import logger



class APIRegistrationManager:
    """API注册管理类"""
    
    def __init__(self):
        self.registered_modules: Set[str] = set()
        self.api_versions: Dict[str, APIRouter] = {}
        self.route_conflicts: List[Dict[str, Any]] = []
    
    def register_module(self, module_path: str) -> bool:
        """注册模块中的API端点
        
        Args:
            module_path: 模块路径
            
        Returns:
            是否注册成功
        """
        try:
            # 避免重复注册
            if module_path in self.registered_modules:
                return False
            
            # 导入模块
            module = importlib.import_module(module_path)
            self.registered_modules.add(module_path)
            
            return True
        except Exception as e:
            logger.error(f"注册模块失败 {module_path}: {e}")
            return False
    
    def discover_modules(self, directory: str, package: str) -> List[str]:
        """动态发现模块
        
        Args:
            directory: 目录路径
            package: 包名
            
        Returns:
            发现的模块列表
        """
        discovered_modules = []
        
        for root, dirs, files in os.walk(directory):
            # 跳过__pycache__目录
            if "__pycache__" in root:
                continue
            
            for file in files:
                if file.endswith(".py") and file != "__init__.py":
                    # 构建模块路径
                    relative_path = os.path.relpath(os.path.join(root, file), directory)
                    module_name = relative_path.replace(os.sep, ".").rstrip(".py")
                    module_path = f"{package}.{module_name}"
                    discovered_modules.append(module_path)
        
        return discovered_modules
    
    def register_versioned_api(self, version: str, router: APIRouter) -> None:
        """注册版本化API
        
        Args:
            version: API版本
            router: 路由器实例
        """
        self.api_versions[version] = router
    
    def get_versioned_router(self, version: str) -> Optional[APIRouter]:
        """获取版本化路由器
        
        Args:
            version: API版本
            
        Returns:
            路由器实例或None
        """
        return self.api_versions.get(version)
    
    def check_route_conflicts(self) -> List[Dict[str, Any]]:
        """检查路由冲突
        
        Returns:
            冲突列表
        """
        route_map: Dict[str, List[Dict[str, Any]]] = {}
        conflicts = []
        
        # 收集所有路由
        for router_name, router in api_registrar.get_all_routers().items():
            for route in router.routes:
                if hasattr(route, "path") and hasattr(route, "methods"):
                    key = f"{route.path}:{sorted(route.methods)}"
                    if key not in route_map:
                        route_map[key] = []
                    route_map[key].append({
                        "path": route.path,
                        "methods": route.methods,
                        "router": router_name
                    })
        
        # 检查冲突
        for key, routes in route_map.items():
            if len(routes) > 1:
                conflicts.append({
                    "path": routes[0]["path"],
                    "methods": routes[0]["methods"],
                    "routers": [r["router"] for r in routes]
                })
        
        self.route_conflicts = conflicts
        return conflicts
    
    def generate_api_documentation(self) -> Dict[str, Any]:
        """生成API文档
        
        Returns:
            API文档数据
        """
        docs = {
            "endpoints": [],
            "versions": list(self.api_versions.keys()),
            "conflicts": self.route_conflicts
        }
        
        # 收集端点信息
        for router_name, router in api_registrar.get_all_routers().items():
            for route in router.routes:
                if hasattr(route, "path") and hasattr(route, "methods"):
                    docs["endpoints"].append({
                        "path": route.path,
                        "methods": route.methods,
                        "tags": getattr(route, "tags", []),
                        "summary": getattr(route, "summary", ""),
                        "description": getattr(route, "description", ""),
                        "router": router_name
                    })
        
        return docs


# 创建全局注册管理器实例
api_registration_manager = APIRegistrationManager()