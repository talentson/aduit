"""
模型健康检查器
负责检查AI服务(Ollama、向量索引、Rerank模型)的可用性

v5.0.0 新增模块
"""

import os
import httpx
from app.core.logger import logger
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List

# logger migrated to app.core.logger
@dataclass
class HealthStatus:
    """健康状态"""
    service_name: str
    healthy: bool
    message: str
    last_check: str


class ModelHealthChecker:
    """
    模型健康检查器
    
    设计原则:
    1. 启动时检查所有AI服务
    2. 提供清晰的状态报告
    3. 支持前端状态展示
    4. 定期重新检查
    """
    
    def __init__(self):
        self.ollama_host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
        self.vector_db_path = os.getenv("VECTOR_DB_PATH", "vector_db/chroma")
    
    async def check_all(self) -> Dict[str, HealthStatus]:
        """
        检查所有AI服务
        
        Returns:
            Dict[str, HealthStatus]: 各服务的健康状态
        """
        results = {}
        
        # 检查Ollama服务
        results['ollama'] = await self._check_ollama()
        
        # 检查向量索引
        results['vector_index'] = await self._check_vector_index()
        
        # 检查Rerank模型
        results['rerank_model'] = await self._check_rerank()
        
        return results
    
    async def _check_ollama(self) -> HealthStatus:
        """
        检查Ollama服务可用性
        
        Returns:
            HealthStatus: Ollama服务健康状态
        """
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(f"{self.ollama_host}/api/tags")
                
                if response.status_code == 200:
                    models = response.json().get('models', [])
                    model_names = [m.get('name', 'unknown') for m in models]
                    return HealthStatus(
                        service_name="ollama",
                        healthy=True,
                        message=f"Ollama运行正常,已加载{len(models)}个模型: {', '.join(model_names[:3])}",
                        last_check=datetime.now().isoformat()
                    )
                else:
                    return HealthStatus(
                        service_name="ollama",
                        healthy=False,
                        message=f"Ollama响应异常: HTTP {response.status_code}",
                        last_check=datetime.now().isoformat()
                    )
        except httpx.ConnectError:
            return HealthStatus(
                service_name="ollama",
                healthy=False,
                message="Ollama服务未启动,请执行: ollama serve",
                last_check=datetime.now().isoformat()
            )
        except httpx.TimeoutException:
            return HealthStatus(
                service_name="ollama",
                healthy=False,
                message="Ollama服务响应超时",
                last_check=datetime.now().isoformat()
            )
        except Exception as e:
            return HealthStatus(
                service_name="ollama",
                healthy=False,
                message=f"Ollama检查失败: {str(e)}",
                last_check=datetime.now().isoformat()
            )
    
    async def _check_vector_index(self) -> HealthStatus:
        """
        检查向量索引状态
        
        Returns:
            HealthStatus: 向量索引健康状态
        """
        try:
            # 检查向量数据库目录是否存在
            from pathlib import Path
            vector_db_path = Path(self.vector_db_path)
            
            if not vector_db_path.exists():
                return HealthStatus(
                    service_name="vector_index",
                    healthy=False,
                    message=f"向量数据库目录不存在: {self.vector_db_path}",
                    last_check=datetime.now().isoformat()
                )
            
            # 尝试加载向量索引(如果使用ChromaDB)
            try:
                import chromadb
                client = chromadb.PersistentClient(path=str(vector_db_path))
                collections = client.list_collections()
                
                if collections:
                    # 获取第一个集合的向量数量
                    collection = collections[0]
                    count = collection.count()
                    return HealthStatus(
                        service_name="vector_index",
                        healthy=True,
                        message=f"向量索引正常,包含{count}条向量",
                        last_check=datetime.now().isoformat()
                    )
                else:
                    return HealthStatus(
                        service_name="vector_index",
                        healthy=True,
                        message="向量索引已初始化,暂无数据",
                        last_check=datetime.now().isoformat()
                    )
            except ImportError:
                # ChromaDB未安装,检查旧的FAISS索引
                index_file = vector_db_path / "knowledge_vectors.index"
                if index_file.exists():
                    return HealthStatus(
                        service_name="vector_index",
                        healthy=True,
                        message="FAISS向量索引文件存在",
                        last_check=datetime.now().isoformat()
                    )
                else:
                    return HealthStatus(
                        service_name="vector_index",
                        healthy=False,
                        message="向量索引文件不存在",
                        last_check=datetime.now().isoformat()
                    )
        except Exception as e:
            return HealthStatus(
                service_name="vector_index",
                healthy=False,
                message=f"向量索引检查失败: {str(e)}",
                last_check=datetime.now().isoformat()
            )
    
    async def _check_rerank(self) -> HealthStatus:
        """
        检查Rerank模型状态

        Returns:
            HealthStatus: Rerank模型健康状态
        """
        try:
            from app.services.rerank_model import rerank_manager

            if rerank_manager and hasattr(rerank_manager, 'rerank_service'):
                pipeline = rerank_manager.get_pipeline("default")
                if pipeline and hasattr(pipeline, 'model_name'):
                    model_name = pipeline.model_name
                    rerank_model = rerank_manager.rerank_service.registry.get(model_name)
                    if rerank_model and hasattr(rerank_model, 'is_available'):
                        if rerank_model.is_available():
                            return HealthStatus(
                                service_name="rerank_model",
                                healthy=True,
                                message="Rerank模型已加载",
                                last_check=datetime.now().isoformat()
                            )

            return HealthStatus(
                service_name="rerank_model",
                healthy=True,
                message="Rerank模型使用关键词匹配降级方案(正常)",
                last_check=datetime.now().isoformat()
            )
        except Exception as e:
            return HealthStatus(
                service_name="rerank_model",
                healthy=True,
                message=f"Rerank模型检查异常，使用降级方案: {str(e)}",
                last_check=datetime.now().isoformat()
            )
    
    def get_readable_report(self) -> str:
        """
        生成用户友好的状态报告

        Returns:
            str: 格式化的状态报告
        """
        import asyncio
        try:
            # 尝试获取当前事件循环
            loop = asyncio.get_running_loop()
            # 如果已经在运行的事件循环中，使用 run_in_executor
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as pool:
                future = pool.submit(asyncio.run, self.check_all())
                results = future.result(timeout=10)
        except RuntimeError:
            # 如果没有运行的事件循环，直接使用 asyncio.run
            results = asyncio.run(self.check_all())
        except Exception as e:
            logger.error(f"健康检查执行失败: {e}")
            return f"健康检查执行失败: {str(e)}"
        
        healthy = [k for k, v in results.items() if v.healthy]
        unhealthy = [k for k, v in results.items() if not v.healthy]
        
        report_lines = [
            "=" * 60,
            "AI服务健康检查报告",
            "=" * 60
        ]
        
        for service, status in results.items():
            icon = "✅" if status.healthy else "❌"
            report_lines.append(f"{icon} {service}: {status.message}")
        
        report_lines.append("=" * 60)
        
        if not unhealthy:
            report_lines.append("✅ 所有AI服务运行正常")
        else:
            report_lines.append(f"⚠️  以下服务不可用: {', '.join(unhealthy)}")
        
        return "\n".join(report_lines)


# 全局健康检查器实例
health_checker = ModelHealthChecker()


async def check_model_health() -> Dict[str, HealthStatus]:
    """
    便捷函数:检查模型健康状态

    Returns:
        Dict[str, HealthStatus]: 各服务的健康状态
    """
    return await health_checker.check_all()


async def get_health_report_async() -> str:
    """
    异步便捷函数:获取健康报告

    Returns:
        str: 格式化的健康报告
    """
    results = await health_checker.check_all()

    healthy = [k for k, v in results.items() if v.healthy]
    unhealthy = [k for k, v in results.items() if not v.healthy]

    report_lines = [
        "=" * 60,
        "AI服务健康检查报告",
        "=" * 60
    ]

    for service, status in results.items():
        icon = "✅" if status.healthy else "❌"
        report_lines.append(f"{icon} {service}: {status.message}")

    report_lines.append("=" * 60)

    if not unhealthy:
        report_lines.append("✅ 所有AI服务运行正常")
    else:
        report_lines.append(f"⚠️  以下服务不可用: {', '.join(unhealthy)}")

    return "\n".join(report_lines)


def get_health_report() -> str:
    """
    便捷函数:获取健康报告(同步版本)

    Returns:
        str: 格式化的健康报告
    """
    import asyncio
    try:
        loop = asyncio.get_running_loop()
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as pool:
            future = pool.submit(asyncio.run, get_health_report_async())
            return future.result(timeout=10)
    except RuntimeError:
        return asyncio.run(get_health_report_async())
    except Exception as e:
        logger.error(f"健康检查执行失败: {e}")
        return f"健康检查执行失败: {str(e)}"
