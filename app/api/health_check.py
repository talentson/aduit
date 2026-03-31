"""
健康检查API
提供系统健康状态监控和组件状态检查
"""

from fastapi import APIRouter, Depends, HTTPException
from typing import Dict, Any, List
import asyncio
from datetime import datetime

from app.core.logger import logger
from app.core.container import container
from app.services.unified_knowledge_base import UnifiedKnowledgeBase
from app.services.vector_index import FAISSVectorIndex
from app.services.cache_manager import RedisCacheManager
from app.database import get_db

router = APIRouter(prefix="/health", tags=["health"])


class SystemHealthMonitor:
    """系统健康监控器"""
    
    def __init__(self):
        self.last_check = None
        self.error_count = 0
        self.health_status = {}
        
    async def check_database(self) -> Dict[str, Any]:
        """检查数据库健康状态"""
        try:
            start_time = datetime.now()
            db = await get_db_connection()
            
            # 测试简单查询
            result = await db.fetchval("SELECT 1")
            
            latency = (datetime.now() - start_time).total_seconds() * 1000
            
            if result == 1:
                return {
                    "status": "healthy",
                    "latency_ms": round(latency, 2),
                    "message": "数据库连接正常"
                }
            else:
                return {
                    "status": "unhealthy",
                    "latency_ms": round(latency, 2),
                    "message": "数据库查询返回异常"
                }
                
        except Exception as e:
            logger.error(f"数据库健康检查失败: {e}")
            return {
                "status": "unhealthy",
                "latency_ms": None,
                "message": f"数据库连接失败: {str(e)[:100]}"
            }
    
    async def check_knowledge_base(self) -> Dict[str, Any]:
        """检查知识库健康状态"""
        try:
            # 获取知识库实例
            kb = container.get(UnifiedKnowledgeBase)
            
            if not kb:
                return {
                    "status": "unhealthy",
                    "message": "知识库服务未初始化"
                }
            
            # 获取知识库状态
            status = await kb.get_status()
            
            if status.get("degraded_mode", False):
                return {
                    "status": "degraded",
                    "message": status.get("degraded_reason", "未知原因"),
                    "details": status
                }
            else:
                return {
                    "status": "healthy",
                    "message": "知识库服务正常",
                    "details": status
                }
                
        except Exception as e:
            logger.error(f"知识库健康检查失败: {e}")
            return {
                "status": "unhealthy",
                "message": f"知识库检查失败: {str(e)[:100]}"
            }
    
    async def check_vector_index(self) -> Dict[str, Any]:
        """检查向量索引健康状态"""
        try:
            # 获取向量索引实例
            vector_index = container.get(FAISSVectorIndex)
            
            if not vector_index:
                return {
                    "status": "unhealthy",
                    "message": "向量索引服务未初始化"
                }
            
            # 检查索引是否加载
            if not vector_index.index:
                return {
                    "status": "unhealthy",
                    "message": "向量索引未加载"
                }
            
            # 检查索引大小
            index_size = vector_index.index.ntotal if vector_index.index else 0
            
            # 执行简单搜索测试
            start_time = datetime.now()
            try:
                test_results = await vector_index.search("测试", 1, 0.0)
                latency = (datetime.now() - start_time).total_seconds() * 1000
                
                if test_results is not None:
                    return {
                        "status": "healthy",
                        "latency_ms": round(latency, 2),
                        "index_size": index_size,
                        "message": f"向量索引正常，包含 {index_size} 个向量"
                    }
                else:
                    return {
                        "status": "unhealthy",
                        "latency_ms": round(latency, 2),
                        "index_size": index_size,
                        "message": "向量搜索返回空结果"
                    }
            except Exception as e:
                return {
                    "status": "unhealthy",
                    "latency_ms": None,
                    "index_size": index_size,
                    "message": f"向量搜索测试失败: {str(e)[:100]}"
                }
                
        except Exception as e:
            logger.error(f"向量索引健康检查失败: {e}")
            return {
                "status": "unhealthy",
                "message": f"向量索引检查失败: {str(e)[:100]}"
            }
    
    async def check_cache(self) -> Dict[str, Any]:
        """检查缓存健康状态"""
        try:
            # 获取缓存实例
            cache = container.get(RedisCacheManager)
            
            if not cache:
                return {
                    "status": "unhealthy",
                    "message": "缓存服务未初始化"
                }
            
            # 测试缓存连接
            test_key = "health_check_cache"
            test_value = "ok"
            
            start_time = datetime.now()
            await cache.set(test_key, test_value, ex=5)
            
            cached_value = await cache.get(test_key)
            latency = (datetime.now() - start_time).total_seconds() * 1000
            
            if cached_value == test_value:
                return {
                    "status": "healthy",
                    "latency_ms": round(latency, 2),
                    "message": "缓存连接正常"
                }
            else:
                return {
                    "status": "unhealthy",
                    "latency_ms": round(latency, 2),
                    "message": f"缓存数据不一致: 期望={test_value}, 实际={cached_value}"
                }
                
        except Exception as e:
            logger.error(f"缓存健康检查失败: {e}")
            return {
                "status": "unhealthy",
                "message": f"缓存连接失败: {str(e)[:100]}"
            }
    
    async def check_ai_services(self) -> Dict[str, Any]:
        """检查AI服务健康状态"""
        try:
            from app.services.llm_service import LLMService
            
            llm_service = container.get(LLMService)
            
            if not llm_service:
                return {
                    "status": "unhealthy",
                    "message": "LLM服务未初始化"
                }
            
            # 检查可用模型
            available_models = llm_service.get_available_models()
            
            if available_models:
                return {
                    "status": "healthy",
                    "available_models": len(available_models),
                    "message": f"AI服务正常，{len(available_models)} 个模型可用"
                }
            else:
                return {
                    "status": "unhealthy",
                    "available_models": 0,
                    "message": "没有可用的AI模型"
                }
                
        except Exception as e:
            logger.error(f"AI服务健康检查失败: {e}")
            return {
                "status": "unhealthy",
                "message": f"AI服务检查失败: {str(e)[:100]}"
            }
    
    async def check_system_resources(self) -> Dict[str, Any]:
        """检查系统资源使用情况"""
        try:
            import psutil
            import os
            
            # CPU使用率
            cpu_percent = psutil.cpu_percent(interval=0.1)
            
            # 内存使用情况
            memory = psutil.virtual_memory()
            
            # 磁盘使用情况
            disk = psutil.disk_usage('.')
            
            # 进程信息
            process = psutil.Process(os.getpid())
            process_memory = process.memory_info().rss / 1024 / 1024  # MB
            
            # 判断状态
            status = "healthy"
            if cpu_percent > 80:
                status = "warning"
            if memory.percent > 85:
                status = "warning"
            if disk.percent > 90:
                status = "warning"
            
            return {
                "status": status,
                "cpu_percent": round(cpu_percent, 1),
                "memory_percent": round(memory.percent, 1),
                "memory_used_mb": round(memory.used / 1024 / 1024, 1),
                "memory_total_mb": round(memory.total / 1024 / 1024, 1),
                "disk_percent": round(disk.percent, 1),
                "disk_free_gb": round(disk.free / 1024 / 1024 / 1024, 2),
                "process_memory_mb": round(process_memory, 1),
                "message": f"CPU: {cpu_percent}%, 内存: {memory.percent}%, 磁盘: {disk.percent}%"
            }
            
        except Exception as e:
            logger.error(f"系统资源检查失败: {e}")
            return {
                "status": "unhealthy",
                "message": f"资源检查失败: {str(e)[:100]}"
            }
    
    async def check_all_components(self) -> Dict[str, Any]:
        """检查所有组件"""
        checks = [
            ("database", self.check_database),
            ("knowledge_base", self.check_knowledge_base),
            ("vector_index", self.check_vector_index),
            ("cache", self.check_cache),
            ("ai_services", self.check_ai_services),
            ("system_resources", self.check_system_resources)
        ]
        
        results = {}
        overall_healthy = True
        
        # 并行执行检查
        tasks = []
        for name, check_func in checks:
            tasks.append((name, check_func()))
        
        for name, task in tasks:
            try:
                result = await task
                results[name] = result
                
                # 更新总体状态
                if result["status"] != "healthy":
                    overall_healthy = False
            except Exception as e:
                results[name] = {
                    "status": "unhealthy",
                    "message": f"检查异常: {str(e)[:100]}"
                }
                overall_healthy = False
        
        self.last_check = datetime.now()
        
        # 统计结果
        component_stats = {}
        for name, result in results.items():
            status = result.get("status", "unknown")
            component_stats[status] = component_stats.get(status, 0) + 1
        
        return {
            "timestamp": self.last_check.isoformat(),
            "overall_status": "healthy" if overall_healthy else "unhealthy",
            "component_stats": component_stats,
            "components": results
        }


# 全局健康监控器
health_monitor = SystemHealthMonitor()


@router.get("")
async def health_check():
    """健康检查端点"""
    try:
        result = await health_monitor.check_all_components()
        
        # 根据总体状态设置HTTP状态码
        if result["overall_status"] == "healthy":
            return result
        else:
            # 返回503服务不可用
            raise HTTPException(
                status_code=503,
                detail={
                    "message": "系统服务异常",
                    "details": result
                }
            )
            
    except Exception as e:
        logger.error(f"健康检查失败: {e}")
        raise HTTPException(
            status_code=500,
            detail={
                "message": "健康检查服务异常",
                "error": str(e)[:200]
            }
        )


@router.get("/database")
async def health_check_database():
    """数据库健康检查"""
    result = await health_monitor.check_database()
    return result


@router.get("/knowledge-base")
async def health_check_knowledge_base():
    """知识库健康检查"""
    result = await health_monitor.check_knowledge_base()
    return result


@router.get("/vector-index")
async def health_check_vector_index():
    """向量索引健康检查"""
    result = await health_monitor.check_vector_index()
    return result


@router.get("/cache")
async def health_check_cache():
    """缓存健康检查"""
    result = await health_monitor.check_cache()
    return result


@router.get("/ai-services")
async def health_check_ai_services():
    """AI服务健康检查"""
    result = await health_monitor.check_ai_services()
    return result


@router.get("/resources")
async def health_check_resources():
    """系统资源检查"""
    result = await health_monitor.check_system_resources()
    return result


@router.get("/summary")
async def health_summary():
    """健康状态摘要"""
    result = await health_monitor.check_all_components()
    
    # 创建摘要信息
    summary = {
        "timestamp": result["timestamp"],
        "overall_status": result["overall_status"],
        "healthy_components": 0,
        "unhealthy_components": 0,
        "warning_components": 0,
        "critical_issues": []
    }
    
    for name, component in result["components"].items():
        status = component.get("status", "unknown")
        if status == "healthy":
            summary["healthy_components"] += 1
        elif status == "unhealthy":
            summary["unhealthy_components"] += 1
            # 收集关键问题
            message = component.get("message", "未知问题")
            summary["critical_issues"].append({
                "component": name,
                "message": message
            })
        elif status == "warning":
            summary["warning_components"] += 1
    
    return summary


@router.get("/metrics")
async def health_metrics():
    """健康指标数据"""
    result = await health_monitor.check_all_components()
    
    metrics = {
        "timestamp": result["timestamp"],
        "overall_status": 1 if result["overall_status"] == "healthy" else 0,
        "components": {}
    }
    
    for name, component in result["components"].items():
        status = component.get("status", "unknown")
        metrics["components"][name] = {
            "status": 1 if status == "healthy" else 0,
            "latency_ms": component.get("latency_ms"),
            "message": component.get("message", "")
        }
    
    return metrics


@router.post("/repair/{component}")
async def repair_component(component: str):
    """尝试修复指定组件"""
    repair_functions = {
        "cache": _repair_cache,
        "vector_index": _repair_vector_index,
        "knowledge_base": _repair_knowledge_base
    }
    
    if component not in repair_functions:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的组件: {component}"
        )
    
    try:
        repair_func = repair_functions[component]
        result = await repair_func()
        
        return {
            "component": component,
            "success": result.get("success", False),
            "message": result.get("message", ""),
            "details": result.get("details", {})
        }
        
    except Exception as e:
        logger.error(f"组件修复失败: {component} - {e}")
        raise HTTPException(
            status_code=500,
            detail={
                "component": component,
                "success": False,
                "message": f"修复失败: {str(e)[:200]}"
            }
        )


async def _repair_cache() -> Dict[str, Any]:
    """修复缓存"""
    try:
        # 获取缓存实例
        cache = container.get(RedisCacheManager)
        
        if not cache:
            return {
                "success": False,
                "message": "缓存服务未初始化"
            }
        
        # 尝试重新连接
        await cache.reconnect()
        
        # 测试连接
        test_key = "repair_test"
        test_value = "ok"
        
        await cache.set(test_key, test_value, ex=5)
        cached_value = await cache.get(test_key)
        
        if cached_value == test_value:
            return {
                "success": True,
                "message": "缓存修复成功",
                "details": {
                    "reconnected": True,
                    "test_passed": True
                }
            }
        else:
            return {
                "success": False,
                "message": "缓存测试失败",
                "details": {
                    "reconnected": True,
                    "test_passed": False,
                    "cached_value": cached_value
                }
            }
            
    except Exception as e:
        return {
            "success": False,
            "message": f"缓存修复失败: {str(e)[:100]}",
            "details": {"error": str(e)}
        }


async def _repair_vector_index() -> Dict[str, Any]:
    """修复向量索引"""
    try:
        # 获取向量索引实例
        vector_index = container.get(FAISSVectorIndex)
        
        if not vector_index:
            return {
                "success": False,
                "message": "向量索引服务未初始化"
            }
        
        # 检查是否需要重建
        if vector_index.index is None:
            # 尝试重新加载
            await vector_index.initialize()
            
            return {
                "success": vector_index.index is not None,
                "message": "向量索引重新加载" + ("成功" if vector_index.index else "失败"),
                "details": {
                    "index_loaded": vector_index.index is not None,
                    "index_size": vector_index.index.ntotal if vector_index.index else 0
                }
            }
        else:
            return {
                "success": True,
                "message": "向量索引已加载，无需修复",
                "details": {
                    "index_size": vector_index.index.ntotal
                }
            }
            
    except Exception as e:
        return {
            "success": False,
            "message": f"向量索引修复失败: {str(e)[:100]}",
            "details": {"error": str(e)}
        }


async def _repair_knowledge_base() -> Dict[str, Any]:
    """修复知识库"""
    try:
        # 获取知识库实例
        kb = container.get(UnifiedKnowledgeBase)
        
        if not kb:
            return {
                "success": False,
                "message": "知识库服务未初始化"
            }
        
        # 尝试重新初始化
        success = await kb.initialize()
        
        # 获取状态
        status = await kb.get_status()
        
        return {
            "success": success,
            "message": "知识库" + ("重新初始化成功" if success else "重新初始化失败"),
            "details": status
        }
        
    except Exception as e:
        return {
            "success": False,
            "message": f"知识库修复失败: {str(e)[:100]}",
            "details": {"error": str(e)}
        }