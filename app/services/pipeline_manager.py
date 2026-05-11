"""
流程管理服务
实现数据处理流程的全自动化
"""

import time
from typing import Dict, Any, List, Callable, Optional

from app.core.logger import logger
from app.core.service_registry import registry, register_factory


class PipelineManager:
    """
    流程管理服务
    负责协调数据处理的各个阶段
    """

    def __init__(self):
        """
        初始化流程管理服务
        """
        self.performance_monitor = get_performance_monitor()
        self.pipelines = {}
        logger.info("PipelineManager initialized")

    def create_pipeline(self, name: str, stages: List[Dict[str, Any]], config: Dict[str, Any] = None):
        """
        创建数据处理管道

        Args:
            name: 管道名称
            stages: 处理阶段列表，每个阶段包含type和config
            config: 管道配置

        Returns:
            Dict[str, Any]: 创建结果
        """
        try:
            # 验证阶段
            valid_stage_types = ["entity_extractor", "regulation_extractor", "text_cleaner", "table_cleaner", "metadata_extractor", "dedup", "classify", "import", "index", "export"]
            for stage in stages:
                stage_type = stage.get("type")
                if stage_type not in valid_stage_types:
                    return {"success": False, "error": f"无效的阶段类型: {stage_type}"}

            # 创建管道
            self.pipelines[name] = {
                "stages": stages,
                "config": config or {},
                "created_at": time.time()
            }

            logger.info(f"创建管道成功: {name}, 阶段数量: {len(stages)}")
            return {"success": True, "message": f"管道 {name} 创建成功"}

        except Exception as e:
            logger.error(f"创建管道失败: {str(e)}")
            return {"success": False, "error": str(e)}

    def run_pipeline(self, name: str, data: Any, progress_callback: Optional[Callable] = None) -> Dict[str, Any]:
        """
        运行数据处理管道

        Args:
            name: 管道名称
            data: 输入数据
            progress_callback: 进度回调函数

        Returns:
            Dict[str, Any]: 处理结果
        """
        try:
            if name not in self.pipelines:
                return {"success": False, "error": f"管道不存在: {name}"}

            pipeline = self.pipelines[name]
            stages = pipeline["stages"]
            config = pipeline["config"]

            start_time = time.time()
            current_input = StageInput(data=data)
            results = {}

            # 执行各个阶段
            for i, stage_config in enumerate(stages):
                stage_start = time.time()
                stage_type = stage_config.get("type")
                stage_specific_config = stage_config.get("config", {})
                
                # 计算阶段进度权重
                stage_weight = 1.0 / len(stages)
                
                # 定义阶段进度回调
                def stage_progress_callback(stage_progress: float):
                    if progress_callback:
                        overall_progress = (i * stage_weight) + (stage_progress * stage_weight)
                        progress_callback(overall_progress)

                # 创建并执行阶段
                stage = self._create_stage(stage_type, stage_specific_config)
                if stage:
                    result = stage.process(current_input, stage_progress_callback)
                    
                    if not result.success:
                        logger.error(f"阶段 {stage_type} 失败: {result.error_message}")
                        return {"success": False, "error": result.error_message}
                    
                    current_input = StageInput(data=result.data, metadata=result.metadata)
                else:
                    error_msg = f"无法创建阶段: {stage_type}"
                    logger.error(error_msg)
                    return {"success": False, "error": error_msg}

                stage_duration = (time.time() - stage_start) * 1000  # 转换为毫秒
                results[stage_type] = {
                    "duration": stage_duration,
                    "output_type": type(current_input.data).__name__
                }

                # 记录性能指标
                self.performance_monitor.record_metric(
                    f"data.{stage_type}_time",
                    stage_duration
                )

                logger.info(f"阶段 {stage_type} 完成，耗时 {stage_duration:.2f}ms")

            total_duration = (time.time() - start_time) * 1000
            results["total_duration"] = total_duration

            logger.info(f"管道 {name} 执行完成，总耗时 {total_duration:.2f}ms")

            return {
                "success": True,
                "results": results,
                "output": current_input.data,
                "duration": total_duration,
                "metadata": current_input.metadata
            }

        except Exception as e:
            logger.error(f"运行管道失败: {str(e)}")
            return {"success": False, "error": str(e)}

    def _create_stage(self, stage_type: str, config: Dict[str, Any]) -> Optional[Any]:
        """
        创建阶段实例

        Args:
            stage_type: 阶段类型
            config: 阶段配置

        Returns:
            Optional[Any]: 阶段实例
        """
        stage_map = {
            "entity_extractor": EntityExtractorStage,
            "regulation_extractor": RegulationExtractorStage,
            "text_cleaner": TextCleanerStage,
            "table_cleaner": TableCleanerStage,
            "metadata_extractor": MetadataExtractorStage,
            "dedup": DedupStage,
            "classify": ClassifyStage,
            "import": ImportStage,
            "index": IndexStage,
            "export": ExportStage
        }
        
        stage_class = stage_map.get(stage_type)
        if stage_class:
            try:
                return stage_class(config=config)
            except Exception as e:
                logger.error(f"创建阶段 {stage_type} 失败: {str(e)}")
                return None
        else:
            logger.error(f"未知的阶段类型: {stage_type}")
            return None

    def get_pipeline(self, name: str) -> Dict[str, Any]:
        """
        获取管道信息

        Args:
            name: 管道名称

        Returns:
            Dict[str, Any]: 管道信息
        """
        if name in self.pipelines:
            return {
                "success": True,
                "pipeline": self.pipelines[name]
            }
        else:
            return {
                "success": False,
                "error": f"管道不存在: {name}"
            }

    def list_pipelines(self) -> Dict[str, Any]:
        """
        列出所有管道

        Returns:
            Dict[str, Any]: 管道列表
        """
        return {
            "success": True,
            "pipelines": list(self.pipelines.keys()),
            "details": self.pipelines
        }

    def delete_pipeline(self, name: str) -> Dict[str, Any]:
        """
        删除管道

        Args:
            name: 管道名称

        Returns:
            Dict[str, Any]: 删除结果
        """
        if name in self.pipelines:
            del self.pipelines[name]
            logger.info(f"删除管道成功: {name}")
            return {
                "success": True,
                "message": f"管道 {name} 删除成功"
            }
        else:
            return {
                "success": False,
                "error": f"管道不存在: {name}"
            }

    def create_default_pipeline(self) -> Dict[str, Any]:
        """
        创建默认管道

        Returns:
            Dict[str, Any]: 创建结果
        """
        default_stages = [
            {"type": "import", "config": {"enable_ocr": True}},
            {"type": "text_cleaner", "config": {}},
            {"type": "metadata_extractor", "config": {}},
            {"type": "entity_extractor", "config": {"use_llm": False}},
            {"type": "dedup", "config": {"enable_exact_dedup": True, "enable_semantic_dedup": True}},
            {"type": "classify", "config": {"use_rule_classifier": True, "use_embedding_classifier": False}},
            {"type": "index", "config": {"enable_vector_index": True, "enable_fulltext_index": True}}
        ]

        return self.create_pipeline(
            name="default",
            stages=default_stages,
            config={}
        )


def _create_pipeline_manager() -> PipelineManager:
    """工厂函数：创建 PipelineManager 实例"""
    manager = PipelineManager()
    manager.create_default_pipeline()
    return manager


# 注册工厂函数（延迟初始化）
register_factory("pipeline_manager", _create_pipeline_manager)


def get_pipeline_manager() -> PipelineManager:
    """
    获取流程管理服务实例
    
    Returns:
        PipelineManager: 流程管理服务实例
    """
    return registry.resolve("pipeline_manager")
