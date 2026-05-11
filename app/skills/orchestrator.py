"""
技能融合系统 - 技能编排器
管理技能执行流程，支持顺序、并行、条件、流水线等执行模式
"""

import asyncio
from app.core.logger import logger
from typing import Dict, Any, Optional, List
from datetime import datetime

from app.skills.base import (
    ExecutionType,
    SkillError,
    SkillExecutionError
)
from app.skills.manager import SkillManager

# logger migrated to app.core.logger
class SkillOrchestrator:
    """技能编排器，管理技能执行流程"""
    
    def __init__(self, skill_manager: SkillManager):
        """
        初始化技能编排器
        
        Args:
            skill_manager: 技能管理器实例
        """
        self.skill_manager = skill_manager
        self.pipelines: Dict[str, Dict] = {}
        self.execution_history = []
        
        logger.info("技能编排器初始化完成")
    
    def create_pipeline(
        self,
        pipeline_id: str,
        steps: List[Dict[str, Any]],
        execution_type: ExecutionType = ExecutionType.SEQUENTIAL,
        description: Optional[str] = None,
        metadata: Optional[Dict] = None
    ) -> bool:
        """
        创建执行流水线
        
        Args:
            pipeline_id: 流水线ID
            steps: 步骤列表，每个步骤包含：
                - skill_id: 技能ID
                - input_mapping: 输入映射（将前一步的输出映射到下一步的输入）
                - output_mapping: 输出映射（将输出映射到下一步的输入）
                - condition: 条件表达式（仅条件执行需要）
                - timeout: 超时时间（可选）
            execution_type: 执行类型
            description: 描述
            metadata: 元数据
            
        Returns:
            是否创建成功
        """
        try:
            # 验证所有步骤的技能都存在
            for i, step in enumerate(steps):
                skill_id = step.get("skill_id")
                if not self.skill_manager.get_skill(skill_id):
                    logger.error(f"流水线 {pipeline_id} 的步骤 {i+1} 中，技能 {skill_id} 不存在")
                    return False
            
            self.pipelines[pipeline_id] = {
                "pipeline_id": pipeline_id,
                "steps": steps,
                "execution_type": execution_type.value,
                "description": description or "",
                "metadata": metadata or {},
                "created_at": datetime.now().isoformat()
            }
            
            logger.info(f"成功创建流水线: {pipeline_id} ({execution_type.value})")
            return True
            
        except Exception as e:
            logger.error(f"创建流水线失败: {pipeline_id}, 错误: {e}")
            return False
    
    def get_pipeline(self, pipeline_id: str) -> Optional[Dict]:
        """
        获取流水线配置
        
        Args:
            pipeline_id: 流水线ID
            
        Returns:
            流水线配置，不存在则返回None
        """
        return self.pipelines.get(pipeline_id)
    
    def list_pipelines(self) -> List[Dict]:
        """
        列出所有流水线
        
        Returns:
            流水线列表
        """
        return list(self.pipelines.values())
    
    def delete_pipeline(self, pipeline_id: str) -> bool:
        """
        删除流水线
        
        Args:
            pipeline_id: 流水线ID
            
        Returns:
            是否删除成功
        """
        if pipeline_id in self.pipelines:
            del self.pipelines[pipeline_id]
            logger.info(f"成功删除流水线: {pipeline_id}")
            return True
        return False
    
    async def execute_pipeline(
        self,
        pipeline_id: str,
        initial_input: Dict[str, Any],
        context: Optional[Dict] = None,
        stop_on_error: bool = True
    ) -> Dict[str, Any]:
        """
        执行流水线
        
        Args:
            pipeline_id: 流水线ID
            initial_input: 初始输入数据
            context: 执行上下文
            stop_on_error: 遇到错误是否停止
            
        Returns:
            执行结果字典
        """
        if pipeline_id not in self.pipelines:
            raise ValueError(f"流水线 {pipeline_id} 不存在")
        
        pipeline = self.pipelines[pipeline_id]
        steps = pipeline["steps"]
        execution_type = ExecutionType(pipeline["execution_type"])
        
        execution_record = {
            "pipeline_id": pipeline_id,
            "execution_type": execution_type.value,
            "start_time": datetime.now().isoformat(),
            "steps_results": [],
            "final_result": None,
            "success": False,
            "error": None
        }
        
        try:
            logger.info(f"开始执行流水线: {pipeline_id} ({execution_type.value})")
            
            if execution_type == ExecutionType.SEQUENTIAL:
                result = await self._execute_sequential(
                    steps,
                    initial_input,
                    context,
                    stop_on_error
                )
            elif execution_type == ExecutionType.PARALLEL:
                result = await self._execute_parallel(
                    steps,
                    initial_input,
                    context,
                    stop_on_error
                )
            elif execution_type == ExecutionType.CONDITIONAL:
                result = await self._execute_conditional(
                    steps,
                    initial_input,
                    context,
                    stop_on_error
                )
            elif execution_type == ExecutionType.PIPELINE:
                result = await self._execute_pipeline(
                    steps,
                    initial_input,
                    context,
                    stop_on_error
                )
            else:
                raise ValueError(f"不支持的执行类型: {execution_type}")
            
            execution_record["final_result"] = result
            execution_record["success"] = True
            execution_record["end_time"] = datetime.now().isoformat()
            
            duration = (datetime.fromisoformat(execution_record["end_time"]) - 
                       datetime.fromisoformat(execution_record["start_time"])).total_seconds()
            execution_record["duration"] = duration
            
            logger.info(f"流水线执行成功: {pipeline_id}, 耗时: {duration:.2f}秒")
            
        except Exception as e:
            execution_record["error"] = str(e)
            execution_record["end_time"] = datetime.now().isoformat()
            
            duration = (datetime.fromisoformat(execution_record["end_time"]) - 
                       datetime.fromisoformat(execution_record["start_time"])).total_seconds()
            execution_record["duration"] = duration
            
            logger.error(f"流水线执行失败: {pipeline_id}, 错误: {e}")
            raise
        
        finally:
            self.execution_history.append(execution_record)
        
        return execution_record
    
    async def _execute_sequential(
        self,
        steps: List[Dict],
        input_data: Dict[str, Any],
        context: Optional[Dict],
        stop_on_error: bool
    ) -> Dict[str, Any]:
        """顺序执行"""
        current_input = input_data
        final_output = {}
        errors = []
        
        for i, step in enumerate(steps):
            skill_id = step.get("skill_id")
            input_mapping = step.get("input_mapping", {})
            timeout = step.get("timeout")
            
            logger.info(f"执行步骤 {i+1}/{len(steps)}: {skill_id}")
            
            # 映射输入
            mapped_input = self._map_input(current_input, input_mapping)
            
            try:
                # 执行技能
                result = await self.skill_manager.execute_skill(
                    skill_id,
                    mapped_input,
                    context,
                    timeout=timeout
                )
                
                # 更新输入用于下一步
                if result.get("success"):
                    current_input.update(result.get("result", {}))
                
                final_output[f"step_{i+1}_{skill_id}"] = result
                
            except SkillError as e:
                errors.append({"step": i+1, "skill_id": skill_id, "error": str(e)})
                final_output[f"step_{i+1}_{skill_id}"] = {
                    "success": False,
                    "error": str(e)
                }
                
                if stop_on_error:
                    logger.error(f"步骤 {i+1} 执行失败，停止执行: {e}")
                    raise SkillExecutionError(
                        f"流水线执行在步骤 {i+1} ({skill_id}) 失败: {e}"
                    )
        
        return {
            "steps_output": final_output,
            "final_output": current_input,
            "errors": errors
        }
    
    async def _execute_parallel(
        self,
        steps: List[Dict],
        input_data: Dict[str, Any],
        context: Optional[Dict],
        stop_on_error: bool
    ) -> Dict[str, Any]:
        """并行执行"""
        tasks = []
        task_configs = []
        
        logger.info(f"并行执行 {len(steps)} 个步骤")
        
        # 创建异步任务
        for i, step in enumerate(steps):
            skill_id = step.get("skill_id")
            input_mapping = step.get("input_mapping", {})
            timeout = step.get("timeout")
            
            # 映射输入
            mapped_input = self._map_input(input_data, input_mapping)
            
            # 创建任务
            task = self.skill_manager.execute_skill(
                skill_id,
                mapped_input,
                context,
                timeout=timeout
            )
            
            tasks.append(task)
            task_configs.append({"index": i, "skill_id": skill_id})
        
        # 并行执行
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 整理结果
        final_output = {}
        errors = []
        
        for config, result in zip(task_configs, results):
            skill_id = config["skill_id"]
            step_key = f"step_{config['index']+1}_{skill_id}"
            
            if isinstance(result, Exception):
                errors.append({
                    "step": config["index"]+1,
                    "skill_id": skill_id,
                    "error": str(result)
                })
                final_output[step_key] = {
                    "success": False,
                    "error": str(result)
                }
                
                if stop_on_error:
                    logger.error(f"并行任务 {skill_id} 失败: {result}")
                    raise SkillExecutionError(f"并行执行失败: {result}")
            else:
                final_output[step_key] = result
        
        return {
            "steps_output": final_output,
            "errors": errors
        }
    
    async def _execute_conditional(
        self,
        steps: List[Dict],
        input_data: Dict[str, Any],
        context: Optional[Dict],
        stop_on_error: bool
    ) -> Dict[str, Any]:
        """条件执行"""
        current_input = input_data
        final_output = {}
        errors = []
        
        for i, step in enumerate(steps):
            skill_id = step.get("skill_id")
            condition = step.get("condition")
            input_mapping = step.get("input_mapping", {})
            timeout = step.get("timeout")
            
            # 评估条件
            if condition:
                should_execute = self._evaluate_condition(
                    condition,
                    current_input,
                    context
                )
                
                if not should_execute:
                    logger.info(f"步骤 {i+1} ({skill_id}) 条件不满足，跳过执行")
                    continue
            
            logger.info(f"执行步骤 {i+1}/{len(steps)}: {skill_id} (条件执行)")
            
            # 映射输入
            mapped_input = self._map_input(current_input, input_mapping)
            
            try:
                # 执行技能
                result = await self.skill_manager.execute_skill(
                    skill_id,
                    mapped_input,
                    context,
                    timeout=timeout
                )
                
                # 更新输入
                if result.get("success"):
                    current_input.update(result.get("result", {}))
                
                final_output[skill_id] = result
                
            except SkillError as e:
                errors.append({"step": i+1, "skill_id": skill_id, "error": str(e)})
                final_output[skill_id] = {
                    "success": False,
                    "error": str(e)
                }
                
                if stop_on_error:
                    raise SkillExecutionError(
                        f"条件执行在步骤 {i+1} ({skill_id}) 失败: {e}"
                    )
        
        return {
            "steps_output": final_output,
            "final_output": current_input,
            "errors": errors
        }
    
    async def _execute_pipeline(
        self,
        steps: List[Dict],
        input_data: Dict[str, Any],
        context: Optional[Dict],
        stop_on_error: bool
    ) -> Dict[str, Any]:
        """流水线执行（支持链式数据流转）"""
        current_data = input_data
        final_output = {}
        errors = []
        
        for i, step in enumerate(steps):
            skill_id = step.get("skill_id")
            input_mapping = step.get("input_mapping", {})
            output_mapping = step.get("output_mapping", {})
            timeout = step.get("timeout")
            
            logger.info(f"流水线步骤 {i+1}/{len(steps)}: {skill_id}")
            
            # 映射输入
            mapped_input = self._map_input(current_data, input_mapping)
            
            try:
                # 执行技能
                result = await self.skill_manager.execute_skill(
                    skill_id,
                    mapped_input,
                    context,
                    timeout=timeout
                )
                
                # 映射输出用于下一步
                if result.get("success"):
                    output_data = result.get("result", {})
                    mapped_output = self._map_output(output_data, output_mapping)
                    
                    # 更新当前数据
                    current_data.update(mapped_output)
                
                final_output[f"step_{i+1}_{skill_id}"] = result
                
            except SkillError as e:
                errors.append({"step": i+1, "skill_id": skill_id, "error": str(e)})
                final_output[f"step_{i+1}_{skill_id}"] = {
                    "success": False,
                    "error": str(e)
                }
                
                if stop_on_error:
                    raise SkillExecutionError(
                        f"流水线执行在步骤 {i+1} ({skill_id}) 失败: {e}"
                    )
        
        return {
            "steps_output": final_output,
            "final_output": current_data,
            "errors": errors
        }
    
    def _map_input(self, data: Dict, mapping: Dict) -> Dict:
        """
        映射输入数据
        
        Args:
            data: 原始数据
            mapping: 映射规则 {target_key: source_key}
            
        Returns:
            映射后的数据
        """
        if not mapping:
            return data
        
        mapped = {}
        for target_key, source_key in mapping.items():
            if source_key in data:
                mapped[target_key] = data[source_key]
        
        # 如果映射为空，返回原始数据
        return mapped if mapped else data
    
    def _map_output(self, data: Dict, mapping: Dict) -> Dict:
        """
        映射输出数据
        
        Args:
            data: 原始数据
            mapping: 映射规则 {source_key: target_key}
            
        Returns:
            映射后的数据
        """
        if not mapping:
            return data
        
        mapped = {}
        for source_key, target_key in mapping.items():
            if source_key in data:
                mapped[target_key] = data[source_key]
        
        # 如果映射为空，返回原始数据
        return mapped if mapped else data
    
    def _evaluate_condition(
        self,
        condition: str,
        data: Dict,
        context: Optional[Dict]
    ) -> bool:
        """
        评估条件表达式
        
        Args:
            condition: 条件表达式
            data: 当前数据
            context: 执行上下文
            
        Returns:
            条件是否满足
        """
        try:
            # 构建安全的评估上下文
            eval_context = {
                "data": data,
                "context": context or {},
                "len": len,
                "str": str,
                "int": int,
                "float": float,
                "bool": bool
            }
            
            # 移除危险的内置函数
            safe_builtins = {}
            result = eval(condition, safe_builtins, eval_context)
            
            return bool(result)
            
        except Exception as e:
            logger.error(f"条件评估失败: {condition}, 错误: {e}")
            return False
    
    def get_execution_history(
        self,
        pipeline_id: Optional[str] = None,
        limit: int = 100
    ) -> List[Dict]:
        """
        获取执行历史
        
        Args:
            pipeline_id: 流水线ID（可选）
            limit: 返回数量限制
            
        Returns:
            执行历史列表
        """
        history = self.execution_history
        
        if pipeline_id:
            history = [h for h in history if h["pipeline_id"] == pipeline_id]
        
        # 按时间倒序排序
        history = sorted(history, key=lambda x: x["start_time"], reverse=True)
        
        return history[:limit]
    
    def clear_history(self):
        """清空执行历史"""
        self.execution_history = []
        logger.info("已清空流水线执行历史")
