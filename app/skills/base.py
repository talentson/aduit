"""
技能融合系统 - 基础模块
提供技能抽象类、标准接口和基础工具
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from datetime import datetime
from enum import Enum
from app.core.logger import logger
# logger migrated to app.core.logger
class SkillPriority(Enum):
    """技能优先级"""
    P0 = "P0"  # 核心，必须实现
    P1 = "P1"  # 重要，应该实现
    P2 = "P2"  # 扩展，可以后置
    HIGH = "HIGH"  # 高优先级
    MEDIUM = "MEDIUM"  # 中优先级
    LOW = "LOW"  # 低优先级


class SkillCategory(Enum):
    """技能类别"""
    ANALYSIS = "analysis"  # 分析类
    GENERATION = "generation"  # 生成类
    QUERY = "query"  # 查询类
    OCR = "ocr"  # OCR识别类
    COLLECTION = "collection"  # 数据采集类
    PROCESSING = "processing"  # 数据处理类
    VALIDATION = "validation"  # 验证类
    INTEGRATION = "integration"  # 集成类
    DATA_COLLECTION = "data_collection"  # 数据采集类（别名）
    NOTIFICATION = "notification"  # 通知类


class SkillStatus(Enum):
    """技能状态"""
    INITIALIZED = "initialized"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMEOUT = "timeout"
    PAUSED = "paused"


class ExecutionType(Enum):
    """执行类型"""
    SEQUENTIAL = "sequential"  # 顺序执行
    PARALLEL = "parallel"     # 并行执行
    CONDITIONAL = "conditional"  # 条件执行
    PIPELINE = "pipeline"     # 流水线执行


class SkillInput:
    """标准技能输入格式"""
    
    def __init__(
        self,
        task_id: str,
        data: Dict[str, Any],
        metadata: Optional[Dict[str, Any]] = None,
        config: Optional[Dict[str, Any]] = None
    ):
        self.task_id = task_id
        self.data = data
        self.metadata = metadata or {}
        self.config = config or {}
        self.timestamp = datetime.now().isoformat()
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "task_id": self.task_id,
            "data": self.data,
            "metadata": self.metadata,
            "config": self.config,
            "timestamp": self.timestamp
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SkillInput':
        """从字典创建"""
        return cls(
            task_id=data["task_id"],
            data=data["data"],
            metadata=data.get("metadata", {}),
            config=data.get("config", {})
        )


class SkillOutput:
    """标准技能输出格式"""
    
    def __init__(
        self,
        task_id: str,
        success: bool,
        data: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None,
        metrics: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ):
        self.task_id = task_id
        self.success = success
        self.data = data or {}
        self.error = error
        self.metrics = metrics or {}
        self.metadata = metadata or {}
        self.timestamp = datetime.now().isoformat()
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "task_id": self.task_id,
            "success": self.success,
            "data": self.data,
            "error": self.error,
            "metrics": self.metrics,
            "metadata": self.metadata,
            "timestamp": self.timestamp
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SkillOutput':
        """从字典创建"""
        return cls(
            task_id=data["task_id"],
            success=data["success"],
            data=data.get("data", {}),
            error=data.get("error"),
            metrics=data.get("metrics", {}),
            metadata=data.get("metadata", {})
        )


class SkillError(Exception):
    """技能异常基类"""
    pass


class SkillNotFoundError(SkillError):
    """技能未找到异常"""
    pass


class SkillExecutionError(SkillError):
    """技能执行异常"""
    pass


class SkillTimeoutError(SkillError):
    """技能超时异常"""
    pass


class SkillValidationError(SkillError):
    """技能验证异常"""
    pass


class MaxRetryExceededError(SkillError):
    """超过最大重试次数异常"""
    pass


class CircuitBreakerOpenError(SkillError):
    """熔断器开启异常"""
    pass


class BaseSkill(ABC):
    """技能基类，所有技能必须继承此类"""
    
    def __init__(self, config: Dict[str, Any]):
        """
        初始化技能
        
        Args:
            config: 技能配置字典
        """
        self.config = config
        self.skill_id = config.get("skill_id", "")
        self.name = config.get("name", "")
        self.version = config.get("version", "1.0.0")
        self.status = SkillStatus.INITIALIZED
        self.last_error = None
        self.execution_count = 0
        self.success_count = 0
        self.failure_count = 0
        
        logger.info(f"初始化技能: {self.skill_id} - {self.name}")
    
    @property
    @abstractmethod
    def skill_metadata(self) -> Dict[str, Any]:
        """
        返回技能元数据
        
        Returns:
            技能元数据字典，包含：
            - skill_id: 技能ID
            - name: 技能名称
            - category: 技能类别
            - priority: 优先级 (P0/P1/P2)
            - version: 版本
            - description: 描述
            - dependencies: 依赖列表
            - input_schema: 输入Schema
            - output_schema: 输出Schema
            - resource_requirements: 资源需求
            - execution_time: 预期执行时间
            - cost_estimate: 成本估算
        """
        pass
    
    @abstractmethod
    def execute(self, input_data: Dict[str, Any], context: Optional[Dict] = None) -> Dict[str, Any]:
        """
        执行技能核心逻辑
        
        Args:
            input_data: 输入数据
            context: 执行上下文（可选）
            
        Returns:
            执行结果字典，包含：
            - success: 是否成功
            - result: 执行结果
            - metrics: 执行指标
            - execution_time: 执行时间（秒）
            
        Raises:
            SkillExecutionError: 技能执行失败
        """
        pass
    
    @abstractmethod
    def validate_input(self, input_data: Dict[str, Any]) -> bool:
        """
        验证输入数据
        
        Args:
            input_data: 输入数据
            
        Returns:
            验证是否通过
            
        Raises:
            SkillValidationError: 验证失败
        """
        pass
    
    def pre_execute(self, input_data: Dict[str, Any], context: Optional[Dict] = None) -> Dict[str, Any]:
        """
        执行前钩子，可用于数据预处理
        
        Args:
            input_data: 输入数据
            context: 执行上下文
            
        Returns:
            预处理后的输入数据
        """
        return input_data
    
    def post_execute(self, output_data: Dict[str, Any], context: Optional[Dict] = None) -> Dict[str, Any]:
        """
        执行后钩子，可用于结果后处理
        
        Args:
            output_data: 输出数据
            context: 执行上下文
            
        Returns:
            后处理后的输出数据
        """
        return output_data
    
    def get_metrics(self) -> Dict[str, Any]:
        """
        获取技能执行指标
        
        Returns:
            指标字典，包含：
            - skill_id: 技能ID
            - name: 技能名称
            - version: 版本
            - status: 当前状态
            - execution_count: 执行次数
            - success_count: 成功次数
            - failure_count: 失败次数
            - success_rate: 成功率
            - last_error: 最后一次错误
        """
        success_rate = self.success_count / max(self.execution_count, 1)
        return {
            "skill_id": self.skill_id,
            "name": self.name,
            "version": self.version,
            "status": self.status.value,
            "execution_count": self.execution_count,
            "success_count": self.success_count,
            "failure_count": self.failure_count,
            "success_rate": round(success_rate, 4),
            "last_error": self.last_error
        }
    
    def reset_metrics(self):
        """重置执行指标"""
        self.execution_count = 0
        self.success_count = 0
        self.failure_count = 0
        self.last_error = None
        logger.info(f"重置技能指标: {self.skill_id}")
    
    def health_check(self) -> Dict[str, Any]:
        """
        健康检查
        
        Returns:
            健康状态字典
        """
        return {
            "skill_id": self.skill_id,
            "healthy": self.status == SkillStatus.COMPLETED or self.status == SkillStatus.INITIALIZED,
            "status": self.status.value,
            "metrics": self.get_metrics()
        }


class SkillContext:
    """技能执行上下文"""
    
    def __init__(
        self,
        pipeline_id: Optional[str] = None,
        execution_id: Optional[str] = None,
        parent_task_id: Optional[str] = None,
        user_id: Optional[str] = None,
        session_id: Optional[str] = None
    ):
        self.pipeline_id = pipeline_id
        self.execution_id = execution_id
        self.parent_task_id = parent_task_id
        self.user_id = user_id
        self.session_id = session_id
        self.shared_data = {}
        self.created_at = datetime.now().isoformat()
    
    def get(self, key: str, default: Any = None) -> Any:
        """获取共享数据"""
        return self.shared_data.get(key, default)
    
    def set(self, key: str, value: Any):
        """设置共享数据"""
        self.shared_data[key] = value
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "pipeline_id": self.pipeline_id,
            "execution_id": self.execution_id,
            "parent_task_id": self.parent_task_id,
            "user_id": self.user_id,
            "session_id": self.session_id,
            "shared_data": self.shared_data,
            "created_at": self.created_at
        }


class SkillResult:
    """技能执行结果"""
    
    def __init__(
        self,
        success: bool,
        data: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None,
        metrics: Optional[Dict[str, Any]] = None
    ):
        self.success = success
        self.data = data or {}
        self.error = error
        self.metrics = metrics or {}
        self.timestamp = datetime.now().isoformat()
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "success": self.success,
            "data": self.data,
            "error": self.error,
            "metrics": self.metrics,
            "timestamp": self.timestamp
        }
    
    @classmethod
    def success_result(cls, data: Dict[str, Any], metrics: Optional[Dict[str, Any]] = None) -> 'SkillResult':
        """创建成功结果"""
        return cls(success=True, data=data, metrics=metrics)
    
    @classmethod
    def error_result(cls, error: str, metrics: Optional[Dict[str, Any]] = None) -> 'SkillResult':
        """创建错误结果"""
        return cls(success=False, error=error, metrics=metrics)
