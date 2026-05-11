"""
管道阶段基础接口
定义所有管道阶段的标准接口和数据结构
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum
from app.core.logger import logger
# logger migrated to app.core.logger
class StageStatus(Enum):
    """阶段执行状态"""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class StageInput:
    """
    阶段输入数据

    Attributes:
        data: 输入数据（可以是文件列表、文本、结构化数据等）
        metadata: 元数据（包含执行ID、配置、来源信息等）
    """
    data: Any
    metadata: Dict[str, Any] = field(default_factory=dict)

    def validate(self) -> bool:
        """
        验证输入数据是否有效

        Returns:
            bool: 输入数据是否有效
        """
        return self.data is not None

    def get_metadata(self, key: str, default: Any = None) -> Any:
        """
        获取元数据值

        Args:
            key: 元数据键
            default: 默认值

        Returns:
            Any: 元数据值
        """
        return self.metadata.get(key, default)

    def set_metadata(self, key: str, value: Any) -> None:
        """
        设置元数据值

        Args:
            key: 元数据键
            value: 元数据值
        """
        self.metadata[key] = value


@dataclass
class StageOutput:
    """
    阶段输出数据

    Attributes:
        data: 输出数据
        metadata: 元数据
        success: 是否成功
        error_message: 错误信息
        statistics: 统计信息
    """
    data: Any
    metadata: Dict[str, Any] = field(default_factory=dict)
    success: bool = True
    error_message: Optional[str] = None
    statistics: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def success_output(cls, data: Any, metadata: Optional[Dict[str, Any]] = None,
                      statistics: Optional[Dict[str, Any]] = None) -> 'StageOutput':
        """
        创建成功的输出

        Args:
            data: 输出数据
            metadata: 元数据
            statistics: 统计信息

        Returns:
            StageOutput: 输出对象
        """
        return cls(
            data=data,
            metadata=metadata or {},
            success=True,
            statistics=statistics or {}
        )

    @classmethod
    def failure_output(cls, error_message: str, data: Any = None,
                      metadata: Optional[Dict[str, Any]] = None) -> 'StageOutput':
        """
        创建失败的输出

        Args:
            error_message: 错误信息
            data: 输出数据（可选）
            metadata: 元数据

        Returns:
            StageOutput: 输出对象
        """
        return cls(
            data=data,
            metadata=metadata or {},
            success=False,
            error_message=error_message
        )


# 进度回调函数类型
ProgressCallback = Callable[[float], None]


class PipelineStage(ABC):
    """
    管道阶段抽象基类

    所有具体的处理阶段都需要继承此类并实现process方法
    """

    def __init__(self, name: str, config: Optional[Dict[str, Any]] = None):
        """
        初始化阶段

        Args:
            name: 阶段名称
            config: 阶段配置
        """
        self.name = name
        self.config = config or {}
        self.status = StageStatus.PENDING
        self.progress = 0.0
        self._rollback_data: Optional[Any] = None

        logger.info(f"Initialized stage: {name}")

    @abstractmethod
    def process(self, input_data: StageInput,
                progress_callback: Optional[ProgressCallback] = None) -> StageOutput:
        """
        处理阶段逻辑（子类必须实现）

        Args:
            input_data: 输入数据
            progress_callback: 进度回调函数，用于报告处理进度（0.0-1.0）

        Returns:
            StageOutput: 输出数据
        """
        pass

    def validate_input(self, input_data: StageInput) -> bool:
        """
        验证输入数据

        Args:
            input_data: 输入数据

        Returns:
            bool: 是否有效
        """
        # 基本验证：数据不为空
        if not input_data.validate():
            logger.error(f"Invalid input for stage {self.name}: data is None")
            return False

        # 子类可以重写此方法添加特定验证逻辑
        return True

    def get_name(self) -> str:
        """
        获取阶段名称

        Returns:
            str: 阶段名称
        """
        return self.name

    def get_status(self) -> StageStatus:
        """
        获取阶段状态

        Returns:
            StageStatus: 阶段状态
        """
        return self.status

    def update_progress(self, progress: float, callback: Optional[ProgressCallback] = None) -> None:
        """
        更新进度

        Args:
            progress: 进度值（0.0-1.0）
            callback: 进度回调函数
        """
        self.progress = max(0.0, min(1.0, progress))
        if callback:
            callback(self.progress)

    def prepare_rollback(self, data: Any) -> None:
        """
        准备回滚数据

        Args:
            data: 需要保存用于回滚的数据
        """
        self._rollback_data = data
        logger.debug(f"Prepared rollback data for stage: {self.name}")

    def rollback(self) -> bool:
        """
        回滚阶段操作

        Returns:
            bool: 是否成功回滚
        """
        # 基类提供默认实现，子类可以重写
        logger.info(f"Rolling back stage: {self.name}")

        # 重置状态
        self.status = StageStatus.PENDING
        self.progress = 0.0

        # 清理回滚数据
        self._rollback_data = None

        return True

    def get_config(self, key: str, default: Any = None) -> Any:
        """
        获取配置值

        Args:
            key: 配置键
            default: 默认值

        Returns:
            Any: 配置值
        """
        return self.config.get(key, default)

    def set_config(self, key: str, value: Any) -> None:
        """
        设置配置值

        Args:
            key: 配置键
            value: 配置值
        """
        self.config[key] = value

    def __str__(self) -> str:
        """字符串表示"""
        return f"PipelineStage(name={self.name}, status={self.status.value}, progress={self.progress:.2f})"

    def __repr__(self) -> str:
        """详细字符串表示"""
        return self.__str__()


class StageDependency:
    """
    阶段依赖关系管理

    用于定义阶段之间的依赖关系和执行顺序
    """

    def __init__(self):
        """初始化依赖管理器"""
        self.dependencies: Dict[str, List[str]] = {}

    def add_dependency(self, stage_name: str, depends_on: str) -> None:
        """
        添加阶段依赖

        Args:
            stage_name: 阶段名称
            depends_on: 依赖的阶段名称
        """
        if stage_name not in self.dependencies:
            self.dependencies[stage_name] = []

        if depends_on not in self.dependencies[stage_name]:
            self.dependencies[stage_name].append(depends_on)

        logger.debug(f"Added dependency: {stage_name} depends on {depends_on}")

    def get_dependencies(self, stage_name: str) -> List[str]:
        """
        获取阶段的所有依赖

        Args:
            stage_name: 阶段名称

        Returns:
            List[str]: 依赖的阶段名称列表
        """
        return self.dependencies.get(stage_name, [])

    def check_dependencies(self, stage_name: str, completed_stages: List[str]) -> bool:
        """
        检查阶段的所有依赖是否已完成

        Args:
            stage_name: 阶段名称
            completed_stages: 已完成的阶段列表

        Returns:
            bool: 所有依赖是否已完成
        """
        deps = self.get_dependencies(stage_name)
        return all(dep in completed_stages for dep in deps)

    def get_execution_order(self, stage_names: List[str]) -> List[str]:
        """
        获取阶段的执行顺序（拓扑排序）

        Args:
            stage_names: 所有阶段名称

        Returns:
            List[str]: 排序后的阶段名称列表
        """
        # 简单实现：按依赖关系排序
        # 实际实现可能需要更复杂的拓扑排序算法
        ordered = []
        remaining = list(stage_names)

        while remaining:
            # 找到没有未完成依赖的阶段
            for stage in remaining[:]:
                if self.check_dependencies(stage, ordered):
                    ordered.append(stage)
                    remaining.remove(stage)
                    break
            else:
                # 存在循环依赖
                logger.warning("Circular dependency detected")
                ordered.extend(remaining)
                break

        return ordered
