"""
性能监控服务
实现数据处理性能监控机制
"""

import time
import psutil
import json
from pathlib import Path
from typing import Dict, Any, List

from app.core.logger import logger
from app.core.metrics import Metrics, MetricDefinition, METRIC_DEFINITIONS


class PerformanceMonitor:
    """
    性能监控服务
    负责采集和存储性能指标
    """

    def __init__(self):
        """
        初始化性能监控服务
        """
        self.metrics_store = {}
        self.metrics_file = Path("app/data/performance_metrics.json")
        self._load_metrics()

    def record_metric(self, metric_name: str, value: float, labels: Dict[str, Any] = None):
        """
        记录指标

        Args:
            metric_name: 指标名称
            value: 指标值
            labels: 标签字典
        """
        try:
            # 初始化指标存储
            if metric_name not in self.metrics_store:
                self.metrics_store[metric_name] = {
                    "values": [],
                    "labels": labels or {},
                    "last_updated": time.time()
                }

            # 添加指标值
            self.metrics_store[metric_name]["values"].append({
                "timestamp": time.time(),
                "value": value
            })

            # 限制存储的指标数量（只保留最近1000个）
            if len(self.metrics_store[metric_name]["values"]) > 1000:
                self.metrics_store[metric_name]["values"] = self.metrics_store[metric_name]["values"][-1000:]

            # 更新最后更新时间
            self.metrics_store[metric_name]["last_updated"] = time.time()

            # 保存到文件
            self._save_metrics()

        except Exception as e:
            logger.error(f"记录指标失败: {str(e)}")

    def get_metric(self, metric_name: str, time_range: int = 3600) -> Dict[str, Any]:
        """
        获取指标

        Args:
            metric_name: 指标名称
            time_range: 时间范围（秒）

        Returns:
            Dict[str, Any]: 指标数据
        """
        try:
            if metric_name not in self.metrics_store:
                return {"error": "Metric not found"}

            # 过滤时间范围内的指标
            now = time.time()
            filtered_values = [
                v for v in self.metrics_store[metric_name]["values"]
                if now - v["timestamp"] <= time_range
            ]

            return {
                "name": metric_name,
                "values": filtered_values,
                "labels": self.metrics_store[metric_name]["labels"],
                "last_updated": self.metrics_store[metric_name]["last_updated"]
            }

        except Exception as e:
            logger.error(f"获取指标失败: {str(e)}")
            return {"error": str(e)}

    def get_all_metrics(self) -> Dict[str, Any]:
        """
        获取所有指标

        Returns:
            Dict[str, Any]: 所有指标数据
        """
        return self.metrics_store

    def collect_system_metrics(self):
        """
        收集系统指标
        """
        try:
            # 收集内存使用
            memory = psutil.virtual_memory()
            memory_usage_mb = memory.used / (1024 * 1024)
            self.record_metric(
                Metrics.SYSTEM_MEMORY_USAGE.value,
                memory_usage_mb
            )

            # 收集CPU使用
            cpu_usage = psutil.cpu_percent(interval=1)
            self.record_metric(
                Metrics.SYSTEM_CPU_USAGE.value,
                cpu_usage
            )

        except Exception as e:
            logger.error(f"收集系统指标失败: {str(e)}")

    def collect_vector_store_metrics(self, store):
        """
        收集向量库指标

        Args:
            store: 向量存储实例
        """
        try:
            # 收集向量数量
            count = store.count()
            self.record_metric(
                Metrics.VECTOR_STORE_COUNT.value,
                count
            )

        except Exception as e:
            logger.error(f"收集向量库指标失败: {str(e)}")

    def collect_knowledge_base_metrics(self, knowledge_base):
        """
        收集知识库指标

        Args:
            knowledge_base: 知识库实例
        """
        try:
            # 收集知识库大小
            if hasattr(knowledge_base, 'get_statistics'):
                stats = knowledge_base.get_statistics()
                total_documents = stats.get('total_documents', 0)
                self.record_metric(
                    Metrics.KNOWLEDGE_BASE_SIZE.value,
                    total_documents
                )

        except Exception as e:
            logger.error(f"收集知识库指标失败: {str(e)}")

    def get_performance_report(self, time_range: int = 3600) -> Dict[str, Any]:
        """
        获取性能报告

        Args:
            time_range: 时间范围（秒）

        Returns:
            Dict[str, Any]: 性能报告
        """
        report = {
            "time_range": time_range,
            "timestamp": time.time(),
            "metrics": {}
        }

        for metric_def in METRIC_DEFINITIONS:
            metric_data = self.get_metric(metric_def.name, time_range)
            if "error" not in metric_data:
                report["metrics"][metric_def.name] = {
                    "description": metric_def.description,
                    "type": metric_def.metric_type.value,
                    "data": metric_data
                }

        return report

    def _save_metrics(self):
        """
        保存指标到文件
        """
        try:
            # 确保目录存在
            self.metrics_file.parent.mkdir(parents=True, exist_ok=True)

            # 保存到文件
            with open(self.metrics_file, "w", encoding="utf-8") as f:
                json.dump(self.metrics_store, f, indent=2, ensure_ascii=False)

        except Exception as e:
            logger.error(f"保存指标失败: {str(e)}")

    def _load_metrics(self):
        """
        从文件加载指标
        """
        try:
            if self.metrics_file.exists():
                with open(self.metrics_file, "r", encoding="utf-8") as f:
                    self.metrics_store = json.load(f)
                logger.info("指标数据加载成功")
            else:
                logger.info("指标文件不存在，使用空存储")
        except Exception as e:
            logger.error(f"加载指标失败: {str(e)}")
            self.metrics_store = {}

    def clear_metrics(self):
        """
        清除所有指标
        """
        self.metrics_store = {}
        self._save_metrics()
        logger.info("指标已清除")


# 全局性能监控实例
_performance_monitor = None


def get_performance_monitor() -> PerformanceMonitor:
    """
    获取性能监控实例

    Returns:
        PerformanceMonitor: 性能监控实例
    """
    global _performance_monitor
    if _performance_monitor is None:
        _performance_monitor = PerformanceMonitor()
    return _performance_monitor