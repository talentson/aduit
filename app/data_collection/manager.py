import concurrent.futures
from app.core.logger import logger
import os
import queue
import threading
import time
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

# 配置日志
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
# logger migrated to app.core.logger
class DataCollectionTask:
    """数据采集任务类"""

    def __init__(
        self,
        task_id: str,
        source_type: str,
        config: Dict[str, Any],
        priority: int = 0,
        callback: Optional[Callable] = None,
    ):
        self.task_id = task_id
        self.source_type = source_type
        self.config = config
        self.priority = priority
        self.callback = callback
        self.status = "pending"
        self.start_time = None
        self.end_time = None
        self.result = None
        self.error = None
        self.retry_count = 0

    def start(self):
        self.status = "running"
        self.start_time = datetime.now()

    def complete(self, result: Any):
        self.status = "completed"
        self.end_time = datetime.now()
        self.result = result

    def fail(self, error: str):
        self.status = "failed"
        self.end_time = datetime.now()
        self.error = error

    def retry(self):
        self.retry_count += 1
        self.status = "pending"

    def get_duration(self) -> Optional[float]:
        if self.start_time and self.end_time:
            return (self.end_time - self.start_time).total_seconds()
        return None


class DataCollectionManager:
    """数据采集管理器"""

    def __init__(self, max_workers: int = 8, max_retries: int = 3):
        self.tasks = {}
        self.task_queue = queue.PriorityQueue()
        self.executor = concurrent.futures.ThreadPoolExecutor(max_workers=max_workers)
        self.max_retries = max_retries
        self.lock = threading.Lock()
        self.running = False
        self.worker_thread = None
        self.task_history = {}
        self.stats = {
            "total_tasks": 0,
            "completed_tasks": 0,
            "failed_tasks": 0,
            "success_rate": 0.0
        }

    def start(self):
        """启动管理器"""
        if not self.running:
            self.running = True
            self.worker_thread = threading.Thread(target=self._process_queue)
            self.worker_thread.daemon = True
            self.worker_thread.start()
            logger.info("数据采集管理器已启动")

    def stop(self):
        """停止管理器"""
        self.running = False
        if self.worker_thread:
            self.worker_thread.join(timeout=5)
        self.executor.shutdown(wait=False)
        logger.info("数据采集管理器已停止")

    def add_task(self, task: DataCollectionTask) -> str:
        """添加采集任务"""
        with self.lock:
            self.tasks[task.task_id] = task
            # 优先级队列：(-priority, timestamp, task_id)，优先级越高越先执行
            self.task_queue.put((-task.priority, time.time(), task.task_id))
            self.stats["total_tasks"] += 1
            logger.info(
                f"添加任务: {task.task_id}, 类型: {task.source_type}, 优先级: {task.priority}"
            )
        return task.task_id

    def get_task_status(self, task_id: str) -> Optional[Dict[str, Any]]:
        """获取任务状态"""
        with self.lock:
            task = self.tasks.get(task_id)
            if not task:
                return None
            return {
                "task_id": task.task_id,
                "source_type": task.source_type,
                "status": task.status,
                "priority": task.priority,
                "start_time": task.start_time.isoformat() if task.start_time else None,
                "end_time": task.end_time.isoformat() if task.end_time else None,
                "duration": task.get_duration(),
                "retry_count": task.retry_count,
                "error": task.error,
            }

    def cancel_task(self, task_id: str) -> bool:
        """取消任务"""
        with self.lock:
            task = self.tasks.get(task_id)
            if not task:
                return False
            if task.status == "running":
                # 正在运行的任务无法取消
                return False
            task.status = "cancelled"
            logger.info(f"取消任务: {task_id}")
            return True

    def get_pending_tasks(self) -> List[str]:
        """获取待处理任务列表"""
        with self.lock:
            return [task_id for task_id, task in self.tasks.items() if task.status == "pending"]

    def get_running_tasks(self) -> List[str]:
        """获取正在运行的任务列表"""
        with self.lock:
            return [task_id for task_id, task in self.tasks.items() if task.status == "running"]

    def get_completed_tasks(self) -> List[str]:
        """获取已完成的任务列表"""
        with self.lock:
            return [task_id for task_id, task in self.tasks.items() if task.status == "completed"]

    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        with self.lock:
            if self.stats["total_tasks"] > 0:
                self.stats["success_rate"] = (
                    self.stats["completed_tasks"] / self.stats["total_tasks"] * 100
                )
            return self.stats.copy()

    def _process_queue(self):
        """处理任务队列"""
        while self.running:
            try:
                # 阻塞等待任务，超时1秒
                priority, timestamp, task_id = self.task_queue.get(timeout=1)

                with self.lock:
                    task = self.tasks.get(task_id)
                    if not task or task.status != "pending":
                        continue

                # 执行任务
                self._execute_task(task)

            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"处理任务队列时出错: {str(e)}")

    def _execute_task(self, task: DataCollectionTask):
        """执行单个任务"""
        try:
            task.start()
            logger.info(f"开始执行任务: {task.task_id}")

            # 执行任务并设置超时
            future = self.executor.submit(self._collect_data, task.source_type, task.config)
            try:
                # 设置任务超时时间（根据数据源类型调整）
                timeout = self._get_task_timeout(task.source_type)
                result = future.result(timeout=timeout)
            except concurrent.futures.TimeoutError:
                raise Exception(f"任务执行超时，超过{timeout}秒")

            task.complete(result)
            logger.info(f"任务完成: {task.task_id}, 耗时: {task.get_duration():.2f}秒")

            # 执行数据分类和标记
            try:
                from app.data_collection.utils.classifier import DataClassifier
                classifier = DataClassifier()
                classification_result = classifier.classify(result, task.source_type)
                if classification_result.get("success"):
                    result["classification"] = classification_result
                    logger.info(f"数据分类完成: {task.task_id}, 分类: {[c['category'] for c in classification_result.get('categories', [])]}")
            except Exception as e:
                logger.warning(f"数据分类失败: {str(e)}")

            # 执行数据质量评估
            try:
                from app.data_collection.quality.evaluator import DataQualityEvaluator
                evaluator = DataQualityEvaluator()
                quality_result = evaluator.evaluate(result, task.source_type)
                if quality_result.get("success"):
                    result["quality_evaluation"] = quality_result
                    logger.info(f"数据质量评估完成: {task.task_id}, 总体得分: {quality_result.get('overall_score', 0)}")
            except Exception as e:
                logger.warning(f"数据质量评估失败: {str(e)}")

            # 执行回调
            if task.callback:
                try:
                    task.callback(task.task_id, result)
                except Exception as e:
                    logger.error(f"执行回调时出错: {str(e)}")

            # 更新统计信息
            with self.lock:
                self.stats["completed_tasks"] += 1
                self.task_history[task.task_id] = task

        except Exception as e:
            error_msg = str(e)
            task.fail(error_msg)
            logger.error(f"任务失败: {task.task_id}, 错误: {error_msg}")

            # 更新统计信息
            with self.lock:
                self.stats["failed_tasks"] += 1

            # 重试机制
            if task.retry_count < self.max_retries:
                task.retry()
                with self.lock:
                    # 指数退避重试
                    retry_delay = 2 ** task.retry_count
                    logger.info(f"任务将在{retry_delay}秒后重试: {task.task_id}, 重试次数: {task.retry_count}")
                    # 使用线程延迟重试，避免阻塞主队列
                    threading.Timer(retry_delay, self._requeue_task, args=[task]).start()

    def _requeue_task(self, task: DataCollectionTask):
        """重新入队任务"""
        with self.lock:
            if task.status == "pending":
                self.task_queue.put((-task.priority, time.time(), task.task_id))
                logger.info(f"任务已重新入队: {task.task_id}")

    def _get_task_timeout(self, source_type: str) -> int:
        """根据数据源类型获取任务超时时间"""
        timeout_map = {
            "erp": 300,      # 5分钟
            "web": 120,      # 2分钟
            "iot": 180,      # 3分钟
            "document": 600,  # 10分钟
            "audit_official": 180,  # 3分钟
            "database": 300,   # 5分钟
            "social_media": 240  # 4分钟
        }
        return timeout_map.get(source_type, 180)  # 默认3分钟

    def _collect_data(self, source_type: str, config: Dict[str, Any]) -> Any:
        """根据源类型执行数据采集"""
        # 动态导入对应的采集器
        try:
            if source_type == "erp":
                from app.data_collection.sources.erp import ERPDataCollector
                collector = ERPDataCollector()
                return collector.collect(config)
            elif source_type == "web":
                from app.data_collection.sources.web import WebDataCollector
                collector = WebDataCollector()
                return collector.collect(config)
            elif source_type == "iot":
                from app.data_collection.sources.iot import IoTDataCollector
                collector = IoTDataCollector()
                return collector.collect(config)
            elif source_type == "document":
                from app.data_collection.sources.document import DocumentDataCollector
                collector = DocumentDataCollector()
                return collector.collect(config)
            elif source_type == "audit_official":
                from app.data_collection.sources.audit_official import AuditOfficialCollector
                collector = AuditOfficialCollector()
                # AuditOfficialCollector没有collect方法，使用collect_audit_office_data
                return collector.collect_audit_office_data()
            elif source_type == "database":
                from app.data_collection.sources.database import DatabaseDataCollector
                collector = DatabaseDataCollector()
                return collector.collect(config)
            elif source_type == "social_media":
                from app.data_collection.sources.social_media import SocialMediaCollector
                collector = SocialMediaCollector()
                platform = config.get("platform", "wechat")
                if platform == "wechat":
                    return collector.collect_wechat_data()
                else:
                    return collector.collect_other_platforms()
            else:
                raise ValueError(f"不支持的数据源类型: {source_type}")
        except Exception as e:
            logger.error(f"创建采集器时出错: {str(e)}")
            raise


class DataSourceManager:
    """数据源管理器"""

    def __init__(self):
        self.sources = {}
        self.configs = {}

    def register_source(self, source_id: str, source_type: str, config: Dict[str, Any]):
        """注册数据源"""
        self.sources[source_id] = source_type
        self.configs[source_id] = config
        logger.info(f"注册数据源: {source_id}, 类型: {source_type}")

    def get_source_config(self, source_id: str) -> Optional[Dict[str, Any]]:
        """获取数据源配置"""
        return self.configs.get(source_id)

    def get_source_type(self, source_id: str) -> Optional[str]:
        """获取数据源类型"""
        return self.sources.get(source_id)

    def list_sources(self) -> List[Dict[str, Any]]:
        """列出所有数据源"""
        return [
            {
                "source_id": source_id,
                "source_type": source_type,
                "config": self.configs.get(source_id, {}),
            }
            for source_id, source_type in self.sources.items()
        ]

    def update_source(self, source_id: str, config: Dict[str, Any]):
        """更新数据源配置"""
        if source_id in self.sources:
            self.configs[source_id] = config
            logger.info(f"更新数据源: {source_id}")
        else:
            raise ValueError(f"数据源不存在: {source_id}")

    def remove_source(self, source_id: str):
        """移除数据源"""
        if source_id in self.sources:
            del self.sources[source_id]
            del self.configs[source_id]
            logger.info(f"移除数据源: {source_id}")
        else:
            raise ValueError(f"数据源不存在: {source_id}")


# 全局实例
collection_manager = DataCollectionManager()
source_manager = DataSourceManager()


def init_data_collection():
    """初始化数据采集系统"""
    collection_manager.start()
    logger.info("数据采集系统初始化完成")


def shutdown_data_collection():
    """关闭数据采集系统"""
    collection_manager.stop()
    logger.info("数据采集系统已关闭")
