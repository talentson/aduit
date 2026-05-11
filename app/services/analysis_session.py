"""
审计分析会话状态管理模块
提供状态机模式、断点续传、会话持久化等能力
"""

import json
import uuid
import time
from app.core.logger import logger
from enum import Enum
from typing import Any, Dict, List, Optional, Callable
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path

# logger migrated to app.core.logger
class AnalysisStep(Enum):
    """分析流程步骤"""
    PARSING = "parsing"           # 文档解析中
    EXTRACTING = "extracting"     # 信息提取中
    MATCHING = "matching"         # 规则匹配中
    ANALYZING = "analyzing"       # AI分析中
    ENRICHING = "enriching"       # 法依据丰富中
    GENERATING = "generating"      # 建议生成中
    COMPLETED = "completed"        # 完成
    FAILED = "failed"              # 失败


class StepStatus(Enum):
    """步骤状态"""
    PENDING = "pending"           # 等待中
    IN_PROGRESS = "in_progress"  # 进行中
    COMPLETED = "completed"       # 已完成
    FAILED = "failed"             # 失败
    SKIPPED = "skipped"           # 已跳过


@dataclass
class StepResult:
    """步骤结果"""
    step: AnalysisStep
    status: StepStatus
    start_time: Optional[float] = None
    end_time: Optional[float] = None
    data: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    retry_count: int = 0
    
    @property
    def duration(self) -> Optional[float]:
        """步骤执行耗时（秒）"""
        if self.start_time and self.end_time:
            return self.end_time - self.start_time
        return None
    
    @property
    def is_completed(self) -> bool:
        return self.status == StepStatus.COMPLETED
    
    @property
    def is_failed(self) -> bool:
        return self.status == StepStatus.FAILED


@dataclass
class AnalysisSession:
    """分析会话"""
    session_id: str
    project_id: str
    project_name: str
    audit_target: str
    audit_period: str
    audit_type: str
    file_paths: List[str]
    
    # 状态信息
    current_step: AnalysisStep = AnalysisStep.PARSING
    step_results: Dict[str, StepResult] = field(default_factory=dict)
    overall_status: StepStatus = StepStatus.PENDING
    
    # 时间信息
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    completed_at: Optional[float] = None
    
    # 元数据
    total_files: int = 0
    processed_files: int = 0
    total_issues: int = 0
    progress_percentage: float = 0.0
    
    # 最终结果
    final_result: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    
    def __post_init__(self):
        """初始化后处理"""
        if not self.session_id:
            self.session_id = str(uuid.uuid4())
        
        # 初始化步骤结果
        for step in AnalysisStep:
            if step not in self.step_results:
                self.step_results[step.value] = StepResult(
                    step=step,
                    status=StepStatus.PENDING
                )
    
    @classmethod
    def create(
        cls,
        project_id: str,
        project_name: str,
        audit_target: str,
        audit_period: str,
        audit_type: str,
        file_paths: List[str]
    ) -> "AnalysisSession":
        """创建新会话"""
        session = cls(
            session_id=str(uuid.uuid4()),
            project_id=project_id,
            project_name=project_name,
            audit_target=audit_target,
            audit_period=audit_period,
            audit_type=audit_type,
            file_paths=file_paths,
            total_files=len(file_paths)
        )
        # 初始步骤
        session.step_results[AnalysisStep.PARSING.value] = StepResult(
            step=AnalysisStep.PARSING,
            status=StepStatus.IN_PROGRESS,
            start_time=time.time()
        )
        session.current_step = AnalysisStep.PARSING
        session.overall_status = StepStatus.IN_PROGRESS
        return session
    
    def start_step(self, step: AnalysisStep):
        """开始新步骤"""
        self.current_step = step
        self.step_results[step.value] = StepResult(
            step=step,
            status=StepStatus.IN_PROGRESS,
            start_time=time.time()
        )
        self.updated_at = time.time()
        logger.info(f"Session {self.session_id}: Started step {step.value}")
    
    def complete_step(self, step: AnalysisStep, data: Dict[str, Any] = None):
        """完成步骤"""
        if step.value in self.step_results:
            result = self.step_results[step.value]
            result.status = StepStatus.COMPLETED
            result.end_time = time.time()
            if data:
                result.data.update(data)
        
        # 更新进度
        self._update_progress()
        self.updated_at = time.time()
        logger.info(f"Session {self.session_id}: Completed step {step.value}")
    
    def fail_step(self, step: AnalysisStep, error: str):
        """步骤失败"""
        if step.value in self.step_results:
            result = self.step_results[step.value]
            result.status = StepStatus.FAILED
            result.end_time = time.time()
            result.error = error
        
        self.overall_status = StepStatus.FAILED
        self.error_message = error
        self.updated_at = time.time()
        logger.error(f"Session {self.session_id}: Failed at step {step.value}: {error}")
    
    def skip_step(self, step: AnalysisStep):
        """跳过步骤"""
        if step.value in self.step_results:
            result = self.step_results[step.value]
            result.status = StepStatus.SKIPPED
            result.end_time = time.time()
        self.updated_at = time.time()
    
    def can_resume(self) -> bool:
        """检查是否可以恢复"""
        if self.overall_status == StepStatus.COMPLETED:
            return False
        if self.overall_status == StepStatus.FAILED:
            # 检查是否是可恢复的错误
            return self.current_step != AnalysisStep.COMPLETED
        return True
    
    def get_next_step(self) -> Optional[AnalysisStep]:
        """获取下一步"""
        step_order = [
            AnalysisStep.PARSING,
            AnalysisStep.EXTRACTING,
            AnalysisStep.MATCHING,
            AnalysisStep.ANALYZING,
            AnalysisStep.ENRICHING,
            AnalysisStep.GENERATING,
        ]
        
        for step in step_order:
            result = self.step_results.get(step.value)
            if result and result.status in [StepStatus.PENDING, StepStatus.FAILED]:
                return step
        
        return AnalysisStep.COMPLETED
    
    def get_resume_point(self) -> AnalysisStep:
        """获取恢复点"""
        # 从当前失败步骤或最后完成的步骤恢复
        for step in reversed(AnalysisStep):
            result = self.step_results.get(step.value)
            if result and result.status == StepStatus.COMPLETED:
                # 返回下一个需要处理的步骤
                step_order = list(AnalysisStep)
                idx = step_order.index(step)
                if idx + 1 < len(step_order):
                    return step_order[idx + 1]
        
        return AnalysisStep.PARSING
    
    def _update_progress(self):
        """更新进度"""
        completed_steps = sum(
            1 for r in self.step_results.values()
            if r.status == StepStatus.COMPLETED
        )
        total_steps = len(AnalysisStep) - 1  # 排除COMPLETED
        self.progress_percentage = (completed_steps / total_steps) * 100
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "session_id": self.session_id,
            "project_id": self.project_id,
            "project_name": self.project_name,
            "audit_target": self.audit_target,
            "audit_period": self.audit_period,
            "audit_type": self.audit_type,
            "current_step": self.current_step.value,
            "overall_status": self.overall_status.value,
            "progress_percentage": self.progress_percentage,
            "step_results": {
                k: {
                    "step": v.step.value,
                    "status": v.status.value,
                    "duration": v.duration,
                    "data_keys": list(v.data.keys()),
                    "error": v.error,
                    "retry_count": v.retry_count
                }
                for k, v in self.step_results.items()
            },
            "created_at": datetime.fromtimestamp(self.created_at).isoformat(),
            "updated_at": datetime.fromtimestamp(self.updated_at).isoformat(),
            "completed_at": datetime.fromtimestamp(self.completed_at).isoformat() if self.completed_at else None,
            "total_files": self.total_files,
            "processed_files": self.processed_files,
            "total_issues": self.total_issues,
            "error_message": self.error_message
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AnalysisSession":
        """从字典创建"""
        session = cls(
            session_id=data.get("session_id", str(uuid.uuid4())),
            project_id=data.get("project_id", ""),
            project_name=data.get("project_name", ""),
            audit_target=data.get("audit_target", ""),
            audit_period=data.get("audit_period", ""),
            audit_type=data.get("audit_type", "general"),
            file_paths=data.get("file_paths", [])
        )
        session.current_step = AnalysisStep(data.get("current_step", "parsing"))
        session.overall_status = StepStatus(data.get("overall_status", "pending"))
        session.total_files = data.get("total_files", len(session.file_paths))
        session.processed_files = data.get("processed_files", 0)
        session.total_issues = data.get("total_issues", 0)
        session.progress_percentage = data.get("progress_percentage", 0.0)
        
        # 恢复步骤结果
        for k, v in data.get("step_results", {}).items():
            session.step_results[k] = StepResult(
                step=AnalysisStep(v.get("step", k)),
                status=StepStatus(v.get("status", "pending")),
                data=v.get("data", {}),
                error=v.get("error"),
                retry_count=v.get("retry_count", 0)
            )
        
        return session


class SessionStateMachine:
    """会话状态机"""
    
    # 状态转换规则
    TRANSITIONS = {
        StepStatus.PENDING: [StepStatus.IN_PROGRESS, StepStatus.SKIPPED],
        StepStatus.IN_PROGRESS: [StepStatus.COMPLETED, StepStatus.FAILED],
        StepStatus.COMPLETED: [StepStatus.PENDING],  # 可重试
        StepStatus.FAILED: [StepStatus.IN_PROGRESS],  # 可重试
        StepStatus.SKIPPED: [],  # 不可更改
    }
    
    def __init__(self, session: AnalysisSession):
        self.session = session
    
    def can_transition(self, from_status: StepStatus, to_status: StepStatus) -> bool:
        """检查状态转换是否合法"""
        return to_status in self.TRANSITIONS.get(from_status, [])
    
    def transition(self, step: AnalysisStep, to_status: StepStatus, error: str = None):
        """执行状态转换"""
        current_status = self.session.step_results.get(step.value, StepResult(step, StepStatus.PENDING))
        
        if not self.can_transition(current_status.status, to_status):
            raise InvalidStateTransitionError(
                f"Cannot transition from {current_status.status.value} to {to_status.value}"
            )
        
        if to_status == StepStatus.COMPLETED:
            self.session.complete_step(step)
        elif to_status == StepStatus.FAILED:
            self.session.fail_step(step, error or "Unknown error")
        elif to_status == StepStatus.IN_PROGRESS:
            self.session.start_step(step)
        elif to_status == StepStatus.SKIPPED:
            self.session.skip_step(step)
    
    def retry_step(self, step: AnalysisStep):
        """重试步骤"""
        result = self.session.step_results.get(step.value)
        if result:
            result.retry_count += 1
            self.session.start_step(step)


class InvalidStateTransitionError(Exception):
    """非法状态转换异常"""
    pass


class SessionPersistence:
    """会话持久化"""
    
    def __init__(self, storage_path: str = None):
        if storage_path is None:
            from app.core.config import settings
            storage_path = settings.DATA_DIR / "sessions"
        
        self.storage_path = Path(storage_path)
        self.storage_path.mkdir(parents=True, exist_ok=True)
    
    def save(self, session: AnalysisSession):
        """保存会话"""
        file_path = self.storage_path / f"{session.session_id}.json"
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump({
                "session_id": session.session_id,
                "project_id": session.project_id,
                "project_name": session.project_name,
                "audit_target": session.audit_target,
                "audit_period": session.audit_period,
                "audit_type": session.audit_type,
                "file_paths": session.file_paths,
                "current_step": session.current_step.value,
                "overall_status": session.overall_status.value,
                "step_results": {
                    k: {
                        "step": v.step.value,
                        "status": v.status.value,
                        "start_time": v.start_time,
                        "end_time": v.end_time,
                        "data": v.data,
                        "error": v.error,
                        "retry_count": v.retry_count
                    }
                    for k, v in session.step_results.items()
                },
                "created_at": session.created_at,
                "updated_at": session.updated_at,
                "completed_at": session.completed_at,
                "total_files": session.total_files,
                "processed_files": session.processed_files,
                "total_issues": session.total_issues,
                "progress_percentage": session.progress_percentage,
                "final_result": session.final_result,
                "error_message": session.error_message
            }, f, ensure_ascii=False, indent=2)
        
        logger.info(f"Session {session.session_id} saved to {file_path}")
    
    def load(self, session_id: str) -> Optional[AnalysisSession]:
        """加载会话"""
        file_path = self.storage_path / f"{session_id}.json"
        if not file_path.exists():
            return None
        
        with open(file_path, encoding="utf-8") as f:
            data = json.load(f)
        
        return AnalysisSession.from_dict(data)
    
    def delete(self, session_id: str):
        """删除会话"""
        file_path = self.storage_path / f"{session_id}.json"
        if file_path.exists():
            file_path.unlink()
            logger.info(f"Session {session_id} deleted")
    
    def list_sessions(self, project_id: str = None) -> List[AnalysisSession]:
        """列出所有会话"""
        sessions = []
        for file_path in self.storage_path.glob("*.json"):
            try:
                with open(file_path, encoding="utf-8") as f:
                    data = json.load(f)
                
                if project_id is None or data.get("project_id") == project_id:
                    sessions.append(AnalysisSession.from_dict(data))
            except Exception as e:
                logger.error(f"Failed to load session from {file_path}: {e}")
        
        return sorted(sessions, key=lambda s: s.updated_at, reverse=True)
    
    def cleanup_old_sessions(self, max_age_days: int = 7):
        """清理旧会话"""
        from datetime import timedelta
        cutoff_time = time.time() - (max_age_days * 24 * 3600)
        
        for file_path in self.storage_path.glob("*.json"):
            try:
                if file_path.stat().st_mtime < cutoff_time:
                    file_path.unlink()
                    logger.info(f"Cleaned up old session: {file_path.name}")
            except Exception as e:
                logger.error(f"Failed to cleanup {file_path}: {e}")


# 全局实例
session_persistence = SessionPersistence()
