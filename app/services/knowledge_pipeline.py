"""
知识管道核心框架
实现知识处理的七阶段流程：导入→清洗→提取→分类→去重→索引→导出
"""

import uuid
from datetime import datetime
from typing import List, Dict, Any, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum
from app.core.logger import logger
# logger migrated to app.core.logger
class PipelineStatus(Enum):
    """管道执行状态"""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    ROLLBACK = "rollback"


class StageStatus(Enum):
    """阶段执行状态"""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class StageInput:
    """阶段输入数据"""
    data: Any  # 输入数据
    metadata: Dict[str, Any] = field(default_factory=dict)  # 元数据

    def validate(self) -> bool:
        """验证输入数据"""
        return self.data is not None


@dataclass
class StageOutput:
    """阶段输出数据"""
    data: Any  # 输出数据
    metadata: Dict[str, Any] = field(default_factory=dict)  # 元数据
    success: bool = True  # 是否成功
    error_message: Optional[str] = None  # 错误信息
    statistics: Dict[str, Any] = field(default_factory=dict)  # 统计信息


@dataclass
class ProgressInfo:
    """进度信息"""
    current_stage: str
    total_stages: int
    current_progress: float  # 当前阶段进度 0-1
    overall_progress: float  # 总体进度 0-1
    status: StageStatus
    message: str = ""


@dataclass
class PipelineResult:
    """管道执行结果"""
    execution_id: str
    status: PipelineStatus
    start_time: datetime
    end_time: Optional[datetime] = None
    stage_results: Dict[str, StageOutput] = field(default_factory=dict)
    total_items: int = 0
    error_message: Optional[str] = None
    statistics: Dict[str, Any] = field(default_factory=dict)


class PipelineStage:
    """管道阶段基类"""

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

    def process(self, input_data: StageInput, progress_callback: Optional[Callable[[float], None]] = None) -> StageOutput:
        """
        处理阶段逻辑（子类实现）

        Args:
            input_data: 输入数据
            progress_callback: 进度回调函数

        Returns:
            StageOutput: 输出数据
        """
        raise NotImplementedError("Subclasses must implement process method")

    def validate_input(self, input_data: StageInput) -> bool:
        """
        验证输入数据

        Args:
            input_data: 输入数据

        Returns:
            bool: 是否有效
        """
        return input_data.validate()

    def get_name(self) -> str:
        """获取阶段名称"""
        return self.name

    def update_progress(self, progress: float, callback: Optional[Callable[[float], None]] = None):
        """
        更新进度

        Args:
            progress: 进度值 0-1
            callback: 进度回调函数
        """
        self.progress = max(0.0, min(1.0, progress))
        if callback:
            callback(self.progress)


class KnowledgePipeline:
    """知识管道编排器"""

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        初始化知识管道

        Args:
            config: 管道配置
        """
        self.config = config or {}
        self.stages: List[PipelineStage] = []
        self.execution_id: Optional[str] = None
        self.status = PipelineStatus.PENDING
        self.start_time: Optional[datetime] = None
        self.end_time: Optional[datetime] = None
        self.stage_results: Dict[str, StageOutput] = {}
        self.progress_callback: Optional[Callable[[ProgressInfo], None]] = None

        # 默认配置
        self.enable_rollback = self.config.get('enable_rollback', True)
        self.continue_on_error = self.config.get('continue_on_error', False)

    def add_stage(self, stage: PipelineStage) -> 'KnowledgePipeline':
        """
        添加处理阶段

        Args:
            stage: 处理阶段

        Returns:
            KnowledgePipeline: 管道实例（支持链式调用）
        """
        self.stages.append(stage)
        logger.info(f"Added stage: {stage.get_name()}")
        return self

    def remove_stage(self, stage_name: str) -> bool:
        """
        移除处理阶段

        Args:
            stage_name: 阶段名称

        Returns:
            bool: 是否成功移除
        """
        for i, stage in enumerate(self.stages):
            if stage.get_name() == stage_name:
                self.stages.pop(i)
                logger.info(f"Removed stage: {stage_name}")
                return True
        return False

    def set_progress_callback(self, callback: Callable[[ProgressInfo], None]) -> 'KnowledgePipeline':
        """
        设置进度回调函数

        Args:
            callback: 进度回调函数

        Returns:
            KnowledgePipeline: 管道实例
        """
        self.progress_callback = callback
        return self

    def run_pipeline(self, input_files: List[str], config: Optional[Dict[str, Any]] = None) -> PipelineResult:
        """
        运行知识管道

        Args:
            input_files: 输入文件列表
            config: 运行配置

        Returns:
            PipelineResult: 执行结果
        """
        # 初始化执行
        self.execution_id = str(uuid.uuid4())
        self.status = PipelineStatus.RUNNING
        self.start_time = datetime.now()
        self.stage_results = {}

        logger.info(f"Starting pipeline execution: {self.execution_id}")
        logger.info(f"Input files: {len(input_files)} files")

        # 合并配置
        run_config = {**self.config, **(config or {})}

        # 准备初始输入
        current_input = StageInput(
            data=input_files,
            metadata={'execution_id': self.execution_id, 'config': run_config}
        )

        # 执行各阶段
        for i, stage in enumerate(self.stages):
            stage_name = stage.get_name()

            try:
                logger.info(f"Executing stage {i+1}/{len(self.stages)}: {stage_name}")

                # 更新进度
                self._update_progress(stage, 0.0)

                # 验证输入
                if not stage.validate_input(current_input):
                    raise ValueError(f"Invalid input for stage: {stage_name}")

                # 执行阶段
                stage.status = StageStatus.RUNNING
                output = stage.process(
                    current_input,
                    progress_callback=lambda p: self._update_progress(stage, p)
                )

                # 检查执行结果
                if not output.success:
                    raise RuntimeError(f"Stage {stage_name} failed: {output.error_message}")

                # 保存结果
                self.stage_results[stage_name] = output
                stage.status = StageStatus.SUCCESS

                # 准备下一阶段输入
                current_input = StageInput(
                    data=output.data,
                    metadata={**output.metadata, 'previous_stage': stage_name}
                )

                logger.info(f"Stage {stage_name} completed successfully")

            except Exception as e:
                logger.error(f"Stage {stage_name} failed: {str(e)}")
                stage.status = StageStatus.FAILED

                # 记录失败结果
                self.stage_results[stage_name] = StageOutput(
                    data=None,
                    success=False,
                    error_message=str(e)
                )

                # 处理错误
                if not self.continue_on_error:
                    self.status = PipelineStatus.FAILED
                    self.end_time = datetime.now()

                    # 尝试回滚
                    if self.enable_rollback:
                        self._rollback_pipeline(i)

                    return PipelineResult(
                        execution_id=self.execution_id,
                        status=self.status,
                        start_time=self.start_time,
                        end_time=self.end_time,
                        stage_results=self.stage_results,
                        error_message=f"Pipeline failed at stage {stage_name}: {str(e)}"
                    )

        # 执行成功
        self.status = PipelineStatus.SUCCESS
        self.end_time = datetime.now()

        # 统计结果
        total_items = len(current_input.data) if isinstance(current_input.data, list) else 1

        logger.info(f"Pipeline execution completed: {self.execution_id}")

        return PipelineResult(
            execution_id=self.execution_id,
            status=self.status,
            start_time=self.start_time,
            end_time=self.end_time,
            stage_results=self.stage_results,
            total_items=total_items,
            statistics=self._calculate_statistics()
        )

    def execute_stage(self, stage_name: str, input_data: StageInput) -> StageOutput:
        """
        单独执行某个阶段

        Args:
            stage_name: 阶段名称
            input_data: 输入数据

        Returns:
            StageOutput: 输出数据
        """
        for stage in self.stages:
            if stage.get_name() == stage_name:
                logger.info(f"Executing single stage: {stage_name}")
                return stage.process(input_data)

        raise ValueError(f"Stage not found: {stage_name}")

    def rollback_stage(self, stage_name: str) -> bool:
        """
        回滚某个阶段

        Args:
            stage_name: 阶段名称

        Returns:
            bool: 是否成功回滚
        """
        logger.info(f"Rolling back stage: {stage_name}")

        # 查找阶段
        stage_index = -1
        for i, stage in enumerate(self.stages):
            if stage.get_name() == stage_name:
                stage_index = i
                break

        if stage_index == -1:
            logger.error(f"Stage not found: {stage_name}")
            return False

        # 执行回滚
        return self._rollback_pipeline(stage_index)

    def get_progress(self) -> ProgressInfo:
        """
        获取当前进度

        Returns:
            ProgressInfo: 进度信息
        """
        # 找到当前执行的阶段
        current_stage = ""
        current_progress = 0.0
        current_status = StageStatus.PENDING

        for i, stage in enumerate(self.stages):
            if stage.status == StageStatus.RUNNING:
                current_stage = stage.get_name()
                current_progress = stage.progress
                current_status = StageStatus.RUNNING
                break
            elif stage.status == StageStatus.PENDING:
                current_stage = stage.get_name()
                current_progress = 0.0
                current_status = StageStatus.PENDING
                break

        # 计算总体进度
        completed_stages = sum(1 for s in self.stages if s.status == StageStatus.SUCCESS)
        overall_progress = (completed_stages + current_progress) / len(self.stages) if self.stages else 0.0

        return ProgressInfo(
            current_stage=current_stage,
            total_stages=len(self.stages),
            current_progress=current_progress,
            overall_progress=overall_progress,
            status=current_status,
            message=f"Processing stage: {current_stage}"
        )

    def _update_progress(self, stage: PipelineStage, progress: float):
        """
        更新进度并触发回调

        Args:
            stage: 当前阶段
            progress: 阶段进度
        """
        if self.progress_callback:
            progress_info = self.get_progress()
            progress_info.current_progress = progress
            self.progress_callback(progress_info)

    def _rollback_pipeline(self, failed_stage_index: int) -> bool:
        """
        回滚管道到指定阶段

        Args:
            failed_stage_index: 失败阶段的索引

        Returns:
            bool: 是否成功回滚
        """
        logger.info(f"Starting rollback from stage index {failed_stage_index}")

        # 从失败阶段开始向前回滚
        for i in range(failed_stage_index, -1, -1):
            stage = self.stages[i]
            stage_name = stage.get_name()

            try:
                # 检查是否有回滚方法
                if hasattr(stage, 'rollback') and callable(getattr(stage, 'rollback')):
                    logger.info(f"Rolling back stage: {stage_name}")
                    stage.rollback()
                    stage.status = StageStatus.PENDING
                else:
                    logger.warning(f"Stage {stage_name} does not support rollback")

            except Exception as e:
                logger.error(f"Failed to rollback stage {stage_name}: {str(e)}")
                return False

        logger.info("Rollback completed successfully")
        return True

    def _calculate_statistics(self) -> Dict[str, Any]:
        """
        计算执行统计信息

        Returns:
            Dict[str, Any]: 统计信息
        """
        statistics = {
            'total_stages': len(self.stages),
            'completed_stages': sum(1 for s in self.stages if s.status == StageStatus.SUCCESS),
            'failed_stages': sum(1 for s in self.stages if s.status == StageStatus.FAILED),
            'execution_time': (self.end_time - self.start_time).total_seconds() if self.end_time else 0,
            'stage_statistics': {}
        }

        # 收集各阶段统计信息
        for stage_name, output in self.stage_results.items():
            if output.statistics:
                statistics['stage_statistics'][stage_name] = output.statistics

        return statistics

    def get_stage_names(self) -> List[str]:
        """
        获取所有阶段名称

        Returns:
            List[str]: 阶段名称列表
        """
        return [stage.get_name() for stage in self.stages]

    def get_stage_status(self, stage_name: str) -> Optional[StageStatus]:
        """
        获取指定阶段的状态

        Args:
            stage_name: 阶段名称

        Returns:
            Optional[StageStatus]: 阶段状态
        """
        for stage in self.stages:
            if stage.get_name() == stage_name:
                return stage.status
        return None
