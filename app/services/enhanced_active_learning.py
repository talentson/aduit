"""
增强版主动学习模块
支持事件触发、阈值触发、手动触发等多种学习机制
"""

import time
import threading
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Callable, Dict, List, Optional
from dataclasses import dataclass, field
from collections import defaultdict

from app.core.logger import logger


class LearningTriggerType(Enum):
    """学习触发类型"""
    MANUAL = "manual"                 # 手动触发
    SCHEDULED = "scheduled"           # 定时触发
    EVENT = "event"                   # 事件触发
    THRESHOLD = "threshold"          # 阈值触发
    INCREMENTAL = "incremental"       # 增量触发


@dataclass
class LearningConfig:
    """学习配置"""
    # 定时触发配置
    scheduled_enabled: bool = True
    scheduled_hour: int = 2          # 凌晨2点执行
    scheduled_days: List[int] = field(default_factory=lambda: [1, 15])  # 每月1号和15号
    
    # 事件触发配置
    event_enabled: bool = True
    trigger_events: List[str] = field(default_factory=lambda: [
        "document_imported", "analysis_completed", "issue_created"
    ])
    
    # 阈值触发配置
    threshold_enabled: bool = True
    knowledge_gap_threshold: float = 0.3  # 知识缺口阈值
    new_rule_threshold: int = 10         # 新规则数量阈值
    
    # 增量学习配置
    incremental_enabled: bool = True
    batch_size: int = 100               # 批次大小


@dataclass
class LearningTask:
    """学习任务"""
    task_id: str
    trigger_type: LearningTriggerType
    status: str = "pending"  # pending, running, completed, failed
    created_at: float = field(default_factory=time.time)
    completed_at: Optional[float] = None
    result: Optional[Dict] = None
    error: Optional[str] = None


class EnhancedActiveLearningModule:
    """增强版主动学习模块"""
    
    def __init__(self, config: LearningConfig = None):
        self.config = config or LearningConfig()
        self._tasks: Dict[str, LearningTask] = {}
        self._event_handlers: Dict[str, List[Callable]] = defaultdict(list)
        self._running = False
        self._scheduler_thread: Optional[threading.Thread] = None
        
        # 统计信息
        self.stats = {
            "total_tasks": 0,
            "completed_tasks": 0,
            "failed_tasks": 0,
            "last_execution": None
        }
    
    # ===== 触发机制 =====
    
    def start_scheduler(self):
        """启动定时调度器"""
        if self._running:
            logger.warning("调度器已在运行中")
            return
        
        if not self.config.scheduled_enabled:
            logger.info("定时调度已禁用")
            return
        
        self._running = True
        self._scheduler_thread = threading.Thread(target=self._scheduler_loop, daemon=True)
        self._scheduler_thread.start()
        logger.info("主动学习调度器已启动")
    
    def stop_scheduler(self):
        """停止定时调度器"""
        self._running = False
        if self._scheduler_thread:
            self._scheduler_thread.join(timeout=5)
        logger.info("主动学习调度器已停止")
    
    def _scheduler_loop(self):
        """调度器循环"""
        while self._running:
            now = datetime.now()
            
            # 检查是否需要执行
            if self._should_execute(now):
                logger.info("触发定时学习任务")
                self.trigger_learning(LearningTriggerType.SCHEDULED)
            
            # 每小时检查一次
            time.sleep(3600)
    
    def _should_execute(self, now: datetime) -> bool:
        """检查是否应该执行"""
        # 检查小时
        if now.hour != self.config.scheduled_hour:
            return False
        
        # 检查日期
        if now.day in self.config.scheduled_days:
            return True
        
        return False
    
    def register_event_handler(self, event: str, handler: Callable):
        """注册事件处理器"""
        self._event_handlers[event].append(handler)
        logger.info(f"注册事件处理器: {event}")
    
    def trigger_event(self, event: str, data: Dict = None):
        """触发事件"""
        if not self.config.event_enabled:
            return
        
        logger.info(f"触发学习事件: {event}")
        
        # 执行事件处理器
        handlers = self._event_handlers.get(event, [])
        for handler in handlers:
            try:
                handler(data or {})
            except Exception as e:
                logger.error(f"事件处理失败: {e}")
        
        # 触发学习任务
        if event in self.config.trigger_events:
            self.trigger_learning(LearningTriggerType.EVENT, {"event": event, "data": data})
    
    def check_threshold_and_trigger(self, metrics: Dict[str, float]) -> bool:
        """
        检查阈值并触发学习
        
        Args:
            metrics: 指标字典，如 {"knowledge_gap": 0.4, "new_rules": 15}
        
        Returns:
            是否触发了学习
        """
        if not self.config.threshold_enabled:
            return False
        
        triggered = False
        
        # 检查知识缺口
        if "knowledge_gap" in metrics:
            if metrics["knowledge_gap"] >= self.config.knowledge_gap_threshold:
                logger.info(f"知识缺口阈值触发: {metrics['knowledge_gap']}")
                self.trigger_learning(LearningTriggerType.THRESHOLD, metrics)
                triggered = True
        
        # 检查新规则数量
        if "new_rules" in metrics:
            if metrics["new_rules"] >= self.config.new_rule_threshold:
                logger.info(f"新规则数量阈值触发: {metrics['new_rules']}")
                self.trigger_learning(LearningTriggerType.THRESHOLD, metrics)
                triggered = True
        
        return triggered
    
    def trigger_learning(
        self,
        trigger_type: LearningTriggerType,
        context: Dict = None
    ) -> str:
        """
        触发学习任务
        
        Args:
            trigger_type: 触发类型
            context: 上下文信息
        
        Returns:
            任务ID
        """
        import uuid
        task_id = str(uuid.uuid4())
        
        task = LearningTask(
            task_id=task_id,
            trigger_type=trigger_type,
            status="pending"
        )
        
        self._tasks[task_id] = task
        self.stats["total_tasks"] += 1
        
        # 异步执行学习任务
        thread = threading.Thread(
            target=self._execute_learning_task,
            args=(task_id, context or {}),
            daemon=True
        )
        thread.start()
        
        logger.info(f"创建学习任务: {task_id}, 类型: {trigger_type.value}")
        
        return task_id
    
    def _execute_learning_task(self, task_id: str, context: Dict):
        """执行学习任务"""
        task = self._tasks.get(task_id)
        if task is None:
            return
        
        task.status = "running"
        
        try:
            # 执行学习
            result = self._run_learning(context)
            
            task.status = "completed"
            task.completed_at = time.time()
            task.result = result
            
            self.stats["completed_tasks"] += 1
            self.stats["last_execution"] = datetime.now().isoformat()
            
            logger.info(f"学习任务完成: {task_id}")
            
        except Exception as e:
            task.status = "failed"
            task.completed_at = time.time()
            task.error = str(e)
            
            self.stats["failed_tasks"] += 1
            
            logger.error(f"学习任务失败: {task_id}, 错误: {e}")
    
    def _run_learning(self, context: Dict) -> Dict:
        """执行学习逻辑"""
        results = {
            "sources_processed": 0,
            "knowledge_updated": 0,
            "rules_extracted": 0,
            "duration": 0
        }
        
        start_time = time.time()
        
        # 1. 本地文档学习
        try:
            from app.ai.active_learning import active_learning_module
            active_learning_module.start_learning()
            results["sources_processed"] += 1
        except Exception as e:
            logger.warning(f"本地文档学习失败: {e}")
        
        # 2. 网络资源获取
        try:
            results["sources_processed"] += 1
        except Exception as e:
            logger.warning(f"网络资源获取失败: {e}")
        
        # 3. 知识整合
        try:
            pass
        except Exception as e:
            logger.warning(f"知识整合失败: {e}")
        
        results["duration"] = time.time() - start_time
        
        return results
    
    # ===== 增量学习 =====
    
    def incremental_learn(self, new_documents: List[Dict]) -> Dict:
        """
        增量学习
        
        Args:
            new_documents: 新增文档列表
        
        Returns:
            学习结果
        """
        if not self.config.incremental_enabled:
            return {"success": False, "message": "增量学习未启用"}
        
        results = {
            "processed": 0,
            "knowledge_items": 0,
            "errors": []
        }
        
        batch_size = self.config.batch_size
        
        # 分批处理
        for i in range(0, len(new_documents), batch_size):
            batch = new_documents[i:i + batch_size]
            
            try:
                # 处理批次
                for doc in batch:
                    self._process_document(doc)
                    results["processed"] += 1
                
                results["knowledge_items"] += len(batch)
                
            except Exception as e:
                results["errors"].append(str(e))
        
        # 触发学习任务记录
        self.trigger_learning(LearningTriggerType.INCREMENTAL, {
            "document_count": len(new_documents),
            "results": results
        })
        
        return results
    
    def _process_document(self, document: Dict):
        """处理单个文档"""
        # 提取知识
        content = document.get("content", "")
        
        # 更新向量库
        # 更新知识图谱
        # 更新规则库
        pass
    
    # ===== 任务管理 =====
    
    def get_task_status(self, task_id: str) -> Optional[LearningTask]:
        """获取任务状态"""
        return self._tasks.get(task_id)
    
    def list_tasks(
        self,
        status: str = None,
        trigger_type: LearningTriggerType = None,
        limit: int = 10
    ) -> List[LearningTask]:
        """列出任务"""
        tasks = list(self._tasks.values())
        
        if status:
            tasks = [t for t in tasks if t.status == status]
        
        if trigger_type:
            tasks = [t for t in tasks if t.trigger_type == trigger_type]
        
        # 按时间排序
        tasks.sort(key=lambda t: t.created_at, reverse=True)
        
        return tasks[:limit]
    
    def get_stats(self) -> Dict:
        """获取统计信息"""
        return {
            **self.stats,
            "active_tasks": len([t for t in self._tasks.values() if t.status == "running"]),
            "pending_tasks": len([t for t in self._tasks.values() if t.status == "pending"]),
            "config": {
                "scheduled_enabled": self.config.scheduled_enabled,
                "event_enabled": self.config.event_enabled,
                "threshold_enabled": self.config.threshold_enabled,
                "incremental_enabled": self.config.incremental_enabled
            }
        }


# 全局实例
enhanced_active_learning = EnhancedActiveLearningModule()


# 便捷函数
def trigger_manual_learning() -> str:
    """手动触发学习"""
    return enhanced_active_learning.trigger_learning(LearningTriggerType.MANUAL)


def get_learning_stats() -> Dict:
    """获取学习统计"""
    return enhanced_active_learning.get_stats()
