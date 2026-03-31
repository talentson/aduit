"""
审计任务队列服务模块
基于Celery实现异步任务处理，支持任务状态管理和进度推送
"""

import json
import time
import uuid
from enum import Enum
from typing import Any, Callable, Dict, List, Optional
from dataclasses import dataclass, field, asdict
from datetime import datetime

from celery import Celery, Task, signals
from celery.result import AsyncResult
from celery.states import state

from app.core.logger import logger


# Celery配置
class CeleryConfig:
    """Celery配置类"""
    
    # Broker配置
    broker_url = "redis://localhost:6379/0"
    result_backend = "redis://localhost:6379/1"
    
    # 任务序列化
    task_serializer = "json"
    result_serializer = "json"
    accept_content = ["json"]
    
    # 时区
    timezone = "Asia/Shanghai"
    enable_utc = True
    
    # 任务配置
    task_track_started = True
    task_time_limit = 3600  # 1小时
    task_soft_time_limit = 3000  # 50分钟
    task_acks_late = True
    task_reject_on_worker_lost = True
    
    # Worker配置
    worker_prefetch_multiplier = 1
    worker_max_tasks_per_child = 100
    
    # 结果配置
    result_expires = 86400  # 24小时
    result_extended = True
    
    # 任务路由
    task_routes = {
        "app.services.audit_tasks.parse_document": {"queue": "document_parsing"},
        "app.services.audit_tasks.analyze_document": {"queue": "ai_analysis"},
        "app.services.audit_tasks.generate_report": {"queue": "report_generation"},
    }


# 创建Celery应用
celery_app = Celery("audit_system")
celery_app.config_from_object(CeleryConfig)


class TaskStatus(Enum):
    """任务状态"""
    PENDING = "PENDING"
    STARTED = "STARTED"
    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    RETRY = "RETRY"
    REVOKED = "REVOKED"
    PROGRESS = "PROGRESS"  # 自定义：进行中


class TaskPriority(Enum):
    """任务优先级"""
    LOW = 5
    NORMAL = 3
    HIGH = 1


@dataclass
class TaskInfo:
    """任务信息"""
    task_id: str
    task_name: str
    status: str
    progress: float = 0.0
    message: str = ""
    result: Any = None
    error: str = ""
    created_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    
    def to_dict(self) -> Dict:
        """转换为字典"""
        return {
            "task_id": self.task_id,
            "task_name": self.task_name,
            "status": self.status,
            "progress": self.progress,
            "message": self.message,
            "result": self.result,
            "error": self.error,
            "created_at": datetime.fromtimestamp(self.created_at).isoformat(),
            "started_at": datetime.fromtimestamp(self.started_at).isoformat() if self.started_at else None,
            "completed_at": datetime.fromtimestamp(self.completed_at).isoformat() if self.completed_at else None,
        }


class TaskRegistry:
    """任务注册表"""
    
    def __init__(self):
        self._tasks: Dict[str, TaskInfo] = {}
        self._lock = __import__('threading').RLock()
    
    def register(self, task_id: str, task_name: str) -> TaskInfo:
        """注册新任务"""
        with self._lock:
            task_info = TaskInfo(
                task_id=task_id,
                task_name=task_name,
                status=TaskStatus.PENDING.value
            )
            self._tasks[task_id] = task_info
            return task_info
    
    def update(self, task_id: str, **kwargs):
        """更新任务状态"""
        with self._lock:
            if task_id in self._tasks:
                task = self._tasks[task_id]
                for key, value in kwargs.items():
                    if hasattr(task, key):
                        setattr(task, key, value)
    
    def get(self, task_id: str) -> Optional[TaskInfo]:
        """获取任务信息"""
        with self._lock:
            return self._tasks.get(task_id)
    
    def list(self, status: str = None) -> List[TaskInfo]:
        """列出任务"""
        with self._lock:
            if status:
                return [t for t in self._tasks.values() if t.status == status]
            return list(self._tasks.values())
    
    def remove(self, task_id: str):
        """移除任务"""
        with self._lock:
            if task_id in self._tasks:
                del self._tasks[task_id]


# 全局任务注册表
task_registry = TaskRegistry()


# ==================== Celery任务定义 ====================

@celery_app.task(
    bind=True,
    base=Task,
    name="app.services.audit_tasks.parse_document",
    max_retries=3,
    default_retry_delay=60
)
def parse_document_task(
    self,
    file_paths: List[str],
    project_id: str,
    enable_ocr: bool = True
):
    """
    文档解析任务
    
    Args:
        file_paths: 文件路径列表
        project_id: 项目ID
        enable_ocr: 是否启用OCR
    
    Returns:
        解析结果
    """
    task_id = self.request.id
    task_registry.update(task_id, status=TaskStatus.STARTED.value, started_at=time.time())
    
    try:
        from app.services.document_parser import create_parser
        
        logger.info(f"开始解析文档: {file_paths}")
        
        parser = create_parser(enable_ocr=enable_ocr)
        
        total_files = len(file_paths)
        results = []
        
        for i, file_path in enumerate(file_paths):
            # 更新进度
            progress = (i + 1) / total_files * 100
            self.update_state(
                state="PROGRESS",
                meta={
                    "status": TaskStatus.PROGRESS.value,
                    "progress": progress,
                    "message": f"正在解析: {file_path}"
                }
            )
            task_registry.update(
                task_id,
                progress=progress,
                message=f"正在解析: {file_path}"
            )
            
            # 解析文档
            result = parser.parse(file_path)
            results.append(result)
        
        # 汇总结果
        all_documents = []
        all_tables = []
        
        for result in results:
            if "error" not in result:
                all_documents.append(result)
                if "tables" in result:
                    all_tables.extend(result["tables"])
        
        final_result = {
            "success": True,
            "documents": all_documents,
            "tables": all_tables,
            "total_files": total_files,
            "parsed_files": len(all_documents)
        }
        
        task_registry.update(
            task_id,
            status=TaskStatus.SUCCESS.value,
            progress=100,
            result=final_result,
            completed_at=time.time()
        )
        
        return final_result
        
    except Exception as e:
        logger.error(f"文档解析失败: {e}")
        
        # 重试
        try:
            raise self.retry(exc=e)
        except self.MaxRetriesExceededError:
            error_result = {
                "success": False,
                "error": str(e)
            }
            task_registry.update(
                task_id,
                status=TaskStatus.FAILURE.value,
                error=str(e),
                completed_at=time.time()
            )
            return error_result


@celery_app.task(
    bind=True,
    base=Task,
    name="app.services.audit_tasks.analyze_document",
    max_retries=3,
    default_retry_delay=120
)
def analyze_document_task(
    self,
    parsed_data: Dict,
    project_name: str,
    audit_target: str,
    audit_period: str,
    audit_type: str = "general"
):
    """
    文档分析任务
    
    Args:
        parsed_data: 解析后的数据
        project_name: 项目名称
        audit_target: 审计对象
        audit_period: 审计期间
        audit_type: 审计类型
    
    Returns:
        分析结果
    """
    task_id = self.request.id
    task_registry.update(task_id, status=TaskStatus.STARTED.value, started_at=time.time())
    
    try:
        from app.services.enhanced_audit_ai_assistant import enhanced_audit_ai_assistant
        
        logger.info(f"开始分析文档: {project_name}")
        
        # 提取关键信息
        self.update_state(
            state="PROGRESS",
            meta={
                "status": TaskStatus.PROGRESS.value,
                "progress": 10,
                "message": "提取关键信息..."
            }
        )
        task_registry.update(task_id, progress=10, message="提取关键信息")
        
        extracted_info = enhanced_audit_ai_assistant._extract_key_info(parsed_data)
        
        # 匹配规则
        self.update_state(
            state="PROGRESS",
            meta={
                "status": TaskStatus.PROGRESS.value,
                "progress": 30,
                "message": "匹配审计规则..."
            }
        )
        task_registry.update(task_id, progress=30, message="匹配审计规则")
        
        matched_rules = enhanced_audit_ai_assistant._match_rules(extracted_info)
        
        # AI分析
        self.update_state(
            state="PROGRESS",
            meta={
                "status": TaskStatus.PROGRESS.value,
                "progress": 50,
                "message": "AI深度分析..."
            }
        )
        task_registry.update(task_id, progress=50, message="AI深度分析")
        
        audit_issues = enhanced_audit_ai_assistant._ai_analyze_issues(
            extracted_info, matched_rules, project_name, audit_target, audit_period, audit_type
        )
        
        # 丰富法依据
        self.update_state(
            state="PROGRESS",
            meta={
                "status": TaskStatus.PROGRESS.value,
                "progress": 80,
                "message": "生成法依据..."
            }
        )
        task_registry.update(task_id, progress=80, message="生成法依据")
        
        enriched_issues = enhanced_audit_ai_assistant._enrich_issues_with_legal_basis(audit_issues)
        
        # 生成建议
        self.update_state(
            state="PROGRESS",
            meta={
                "status": TaskStatus.PROGRESS.value,
                "progress": 90,
                "message": "生成审计建议..."
            }
        )
        task_registry.update(task_id, progress=90, message="生成审计建议")
        
        suggestions = enhanced_audit_ai_assistant._generate_suggestions(enriched_issues)
        
        final_result = {
            "success": True,
            "issues": enriched_issues,
            "suggestions": suggestions,
            "matched_rules_count": len(matched_rules)
        }
        
        task_registry.update(
            task_id,
            status=TaskStatus.SUCCESS.value,
            progress=100,
            result=final_result,
            completed_at=time.time()
        )
        
        return final_result
        
    except Exception as e:
        logger.error(f"文档分析失败: {e}")
        
        try:
            raise self.retry(exc=e)
        except self.MaxRetriesExceededError:
            error_result = {
                "success": False,
                "error": str(e)
            }
            task_registry.update(
                task_id,
                status=TaskStatus.FAILURE.value,
                error=str(e),
                completed_at=time.time()
            )
            return error_result


@celery_app.task(
    bind=True,
    base=Task,
    name="app.services.audit_tasks.generate_report",
    max_retries=2,
    default_retry_delay=60
)
def generate_report_task(
    self,
    analysis_result: Dict,
    project_name: str,
    audit_target: str,
    audit_period: str,
    report_type: str = "征求意见稿"
):
    """
    报告生成任务
    
    Args:
        analysis_result: 分析结果
        project_name: 项目名称
        audit_target: 审计对象
        audit_period: 审计期间
        report_type: 报告类型
    
    Returns:
        生成的报告
    """
    task_id = self.request.id
    task_registry.update(task_id, status=TaskStatus.STARTED.value, started_at=time.time())
    
    try:
        from app.services.document_generator import AuditDocumentGenerator
        
        logger.info(f"生成审计报告: {report_type}")
        
        self.update_state(
            state="PROGRESS",
            meta={
                "status": TaskStatus.PROGRESS.value,
                "progress": 50,
                "message": "生成报告中..."
            }
        )
        
        generator = AuditDocumentGenerator()
        
        report_data = {
            "title": f"{project_name}审计报告",
            "subtitle": report_type,
            "project_name": project_name,
            "audit_object": audit_target,
            "audit_period": audit_period,
            "issues": analysis_result.get("issues", []),
            "suggestions": analysis_result.get("suggestions", [])
        }
        
        # 生成报告
        output_path = f"./output/{project_name}_{report_type}_{int(time.time())}.docx"
        import os
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        
        generator.generate_audit_report(report_data, output_path)
        
        final_result = {
            "success": True,
            "report_path": output_path,
            "report_type": report_type
        }
        
        task_registry.update(
            task_id,
            status=TaskStatus.SUCCESS.value,
            progress=100,
            result=final_result,
            completed_at=time.time()
        )
        
        return final_result
        
    except Exception as e:
        logger.error(f"报告生成失败: {e}")
        
        try:
            raise self.retry(exc=e)
        except self.MaxRetriesExceededError:
            error_result = {
                "success": False,
                "error": str(e)
            }
            task_registry.update(
                task_id,
                status=TaskStatus.FAILURE.value,
                error=str(e),
                completed_at=time.time()
            )
            return error_result


# ==================== 任务管理API ====================

class TaskManager:
    """任务管理器"""
    
    @staticmethod
    def submit_parse_task(
        file_paths: List[str],
        project_id: str,
        enable_ocr: bool = True,
        priority: TaskPriority = TaskPriority.NORMAL
    ) -> str:
        """提交文档解析任务"""
        task = parse_document_task.apply_async(
            args=[file_paths, project_id, enable_ocr],
            priority=priority.value
        )
        
        task_registry.register(task.id, "parse_document")
        
        return task.id
    
    @staticmethod
    def submit_analyze_task(
        parsed_data: Dict,
        project_name: str,
        audit_target: str,
        audit_period: str,
        audit_type: str = "general",
        priority: TaskPriority = TaskPriority.NORMAL
    ) -> str:
        """提交分析任务"""
        task = analyze_document_task.apply_async(
            args=[parsed_data, project_name, audit_target, audit_period, audit_type],
            priority=priority.value
        )
        
        task_registry.register(task.id, "analyze_document")
        
        return task.id
    
    @staticmethod
    def submit_generate_report_task(
        analysis_result: Dict,
        project_name: str,
        audit_target: str,
        audit_period: str,
        report_type: str = "征求意见稿",
        priority: TaskPriority = TaskPriority.NORMAL
    ) -> str:
        """提交报告生成任务"""
        task = generate_report_task.apply_async(
            args=[analysis_result, project_name, audit_target, audit_period, report_type],
            priority=priority.value
        )
        
        task_registry.register(task.id, "generate_report")
        
        return task.id
    
    @staticmethod
    def get_task_status(task_id: str) -> Dict:
        """获取任务状态"""
        # 从注册表获取
        task_info = task_registry.get(task_id)
        
        if task_info:
            return task_info.to_dict()
        
        # 从Celery获取
        result = AsyncResult(task_id)
        
        return {
            "task_id": task_id,
            "status": result.status,
            "result": result.result if result.ready() else None,
            "error": str(result.info) if result.failed() else None
        }
    
    @staticmethod
    def cancel_task(task_id: str) -> bool:
        """取消任务"""
        result = AsyncResult(task_id)
        result.revoke(terminate=True)
        task_registry.update(task_id, status=TaskStatus.REVOKED.value)
        return True
    
    @staticmethod
    def list_tasks(status: str = None) -> List[Dict]:
        """列出任务"""
        tasks = task_registry.list(status)
        return [t.to_dict() for t in tasks]


# 便捷函数
submit_parse_task = TaskManager.submit_parse_task
submit_analyze_task = TaskManager.submit_analyze_task
submit_generate_report_task = TaskManager.submit_generate_report_task
get_task_status = TaskManager.get_task_status
cancel_task = TaskManager.cancel_task
list_tasks = TaskManager.list_tasks
