"""
技能融合系统 - 技能管理器
统一管理所有技能的注册、查询和执行
"""

import asyncio
from app.core.logger import logger
from typing import Dict, Any, Optional, List
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

from app.skills.base import (
    BaseSkill,
    SkillInput,
    SkillOutput,
    SkillError,
    SkillNotFoundError,
    SkillExecutionError,
    SkillTimeoutError,
    SkillStatus
)

# logger migrated to app.core.logger
class SkillManager:
    """技能管理器，统一管理所有技能"""
    
    def __init__(self, max_workers: int = 10):
        """
        初始化技能管理器
        
        Args:
            max_workers: 最大工作线程数
        """
        self.skills: Dict[str, BaseSkill] = {}
        self.skill_registry: Dict[str, Dict] = {}
        self.active_executions = {}
        self.executor = ThreadPoolExecutor(max_workers=max_workers)
        self.metrics_history = []
        
        logger.info(f"技能管理器初始化完成，最大工作线程数: {max_workers}")
    
    def register_skill(self, skill: BaseSkill) -> bool:
        """
        注册技能
        
        Args:
            skill: 技能实例
            
        Returns:
            是否注册成功
        """
        try:
            metadata = skill.skill_metadata
            skill_id = metadata["skill_id"]
            
            if skill_id in self.skills:
                logger.warning(f"技能 {skill_id} 已存在，将覆盖")
            
            self.skills[skill_id] = skill
            self.skill_registry[skill_id] = metadata
            
            logger.info(f"成功注册技能: {skill_id} - {metadata['name']}")
            return True
            
        except Exception as e:
            logger.error(f"注册技能失败: {e}")
            return False
    
    def unregister_skill(self, skill_id: str) -> bool:
        """
        注销技能
        
        Args:
            skill_id: 技能ID
            
        Returns:
            是否注销成功
        """
        if skill_id not in self.skills:
            logger.warning(f"技能 {skill_id} 不存在")
            return False
        
        # 检查是否有活跃执行
        if skill_id in self.active_executions:
            logger.warning(f"技能 {skill_id} 有活跃执行任务，无法注销")
            return False
        
        del self.skills[skill_id]
        del self.skill_registry[skill_id]
        
        logger.info(f"成功注销技能: {skill_id}")
        return True
    
    def get_skill(self, skill_id: str) -> Optional[BaseSkill]:
        """
        获取技能实例
        
        Args:
            skill_id: 技能ID
            
        Returns:
            技能实例，不存在则返回None
        """
        return self.skills.get(skill_id)
    
    def list_skills(
        self,
        category: Optional[str] = None,
        priority: Optional[str] = None,
        status: Optional[str] = None
    ) -> List[Dict]:
        """
        列出技能
        
        Args:
            category: 技能类别（可选）
            priority: 优先级（可选）
            status: 状态（可选）
            
        Returns:
            技能列表
        """
        skills = []
        
        for skill_id, metadata in self.skill_registry.items():
            if category and metadata.get("category") != category:
                continue
            if priority and metadata.get("priority") != priority:
                continue
            
            # 添加运行时指标
            skill = self.skills.get(skill_id)
            if skill:
                skill_metrics = skill.get_metrics()
                metadata["metrics"] = skill_metrics
                metadata["status"] = skill_metrics["status"]
            
            if status and metadata.get("status") != status:
                continue
            
            skills.append(metadata)
        
        return skills
    
    def get_skill_metadata(self, skill_id: str) -> Optional[Dict]:
        """
        获取技能元数据
        
        Args:
            skill_id: 技能ID
            
        Returns:
            技能元数据，不存在则返回None
        """
        metadata = self.skill_registry.get(skill_id)
        if metadata:
            skill = self.skills.get(skill_id)
            if skill:
                metadata["metrics"] = skill.get_metrics()
        
        return metadata
    
    async def execute_skill(
        self,
        skill_id: str,
        input_data: Dict[str, Any],
        context: Optional[Dict] = None,
        timeout: Optional[int] = None,
        use_thread: bool = False
    ) -> Dict[str, Any]:
        """
        执行技能
        
        Args:
            skill_id: 技能ID
            input_data: 输入数据
            context: 执行上下文
            timeout: 超时时间（秒）
            use_thread: 是否使用线程池执行
            
        Returns:
            执行结果字典
            
        Raises:
            SkillNotFoundError: 技能不存在
            SkillExecutionError: 技能执行失败
            SkillTimeoutError: 技能执行超时
        """
        skill = self.get_skill(skill_id)
        if not skill:
            raise SkillNotFoundError(f"技能 {skill_id} 不存在")
        
        execution_id = f"{skill_id}_{datetime.now().timestamp()}"
        start_time = datetime.now()
        
        try:
            # 验证输入
            if not skill.validate_input(input_data):
                raise ValueError(f"输入数据验证失败")
            
            # 执行前钩子
            processed_input = skill.pre_execute(input_data, context)
            
            # 执行技能
            skill.status = SkillStatus.RUNNING
            skill.execution_count += 1
            
            if use_thread:
                # 使用线程池执行
                result = await self._execute_in_thread(skill, processed_input, context, timeout)
            else:
                # 直接执行
                result = await self._execute_with_timeout(
                    skill.execute,
                    processed_input,
                    context,
                    timeout
                )
            
            # 执行后钩子
            processed_output = skill.post_execute(result, context)
            
            # 计算执行时间
            execution_time = (datetime.now() - start_time).total_seconds()
            
            # 更新指标
            skill.status = SkillStatus.COMPLETED
            skill.success_count += 1
            skill.last_error = None
            
            # 记录执行历史
            execution_record = {
                "execution_id": execution_id,
                "skill_id": skill_id,
                "start_time": start_time.isoformat(),
                "end_time": datetime.now().isoformat(),
                "execution_time": execution_time,
                "success": True,
                "input_data": input_data,
                "output_data": processed_output
            }
            self.metrics_history.append(execution_record)
            
            return {
                "success": True,
                "execution_id": execution_id,
                "skill_id": skill_id,
                "result": processed_output,
                "execution_time": execution_time,
                "timestamp": datetime.now().isoformat()
            }
            
        except asyncio.TimeoutError:
            skill.status = SkillStatus.TIMEOUT
            skill.failure_count += 1
            skill.last_error = "Execution timeout"
            
            raise SkillTimeoutError(f"技能 {skill_id} 执行超时")
            
        except SkillError as e:
            skill.status = SkillStatus.FAILED
            skill.failure_count += 1
            skill.last_error = str(e)
            
            logger.error(f"技能执行失败: {skill_id}, 错误: {e}")
            raise
            
        except Exception as e:
            skill.status = SkillStatus.FAILED
            skill.failure_count += 1
            skill.last_error = str(e)
            
            logger.error(f"技能执行失败: {skill_id}, 错误: {e}")
            raise SkillExecutionError(f"技能执行失败: {e}")
    
    async def _execute_in_thread(
        self,
        skill: BaseSkill,
        input_data: Dict[str, Any],
        context: Optional[Dict],
        timeout: Optional[int]
    ) -> Dict[str, Any]:
        """
        在线程池中执行技能
        
        Args:
            skill: 技能实例
            input_data: 输入数据
            context: 执行上下文
            timeout: 超时时间
            
        Returns:
            执行结果
        """
        loop = asyncio.get_event_loop()
        
        if timeout:
            result = await asyncio.wait_for(
                loop.run_in_executor(
                    self.executor,
                    skill.execute,
                    input_data,
                    context
                ),
                timeout=timeout
            )
        else:
            result = await loop.run_in_executor(
                self.executor,
                skill.execute,
                input_data,
                context
            )
        
        return result
    
    async def _execute_with_timeout(
        self,
        func,
        *args,
        timeout: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        带超时的执行
        
        Args:
            func: 执行函数
            *args: 函数参数
            timeout: 超时时间
            
        Returns:
            执行结果
        """
        if timeout is None:
            return await func(*args)
        
        return await asyncio.wait_for(func(*args), timeout=timeout)
    
    async def execute_skills_batch(
        self,
        skill_requests: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        批量执行技能
        
        Args:
            skill_requests: 技能请求列表，每个请求包含：
                - skill_id: 技能ID
                - input_data: 输入数据
                - context: 执行上下文（可选）
                - timeout: 超时时间（可选）
                
        Returns:
            执行结果列表
        """
        tasks = []
        
        for request in skill_requests:
            task = self.execute_skill(
                skill_id=request["skill_id"],
                input_data=request["input_data"],
                context=request.get("context"),
                timeout=request.get("timeout")
            )
            tasks.append(task)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 处理结果
        processed_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                processed_results.append({
                    "success": False,
                    "skill_id": skill_requests[i]["skill_id"],
                    "error": str(result),
                    "timestamp": datetime.now().isoformat()
                })
            else:
                processed_results.append(result)
        
        return processed_results
    
    def get_global_metrics(self) -> Dict[str, Any]:
        """
        获取全局指标
        
        Returns:
            全局指标字典
        """
        total_executions = sum(s.execution_count for s in self.skills.values())
        total_successes = sum(s.success_count for s in self.skills.values())
        total_failures = sum(s.failure_count for s in self.skills.values())
        
        return {
            "total_skills": len(self.skills),
            "total_executions": total_executions,
            "total_successes": total_successes,
            "total_failures": total_failures,
            "global_success_rate": round(total_successes / max(total_executions, 1), 4),
            "active_executions": len(self.active_executions),
            "skill_categories": self._count_by_category(),
            "skill_priorities": self._count_by_priority()
        }
    
    def _count_by_category(self) -> Dict[str, int]:
        """按类别统计技能数量"""
        counts = {}
        for metadata in self.skill_registry.values():
            category = metadata.get("category", "Unknown")
            counts[category] = counts.get(category, 0) + 1
        return counts
    
    def _count_by_priority(self) -> Dict[str, int]:
        """按优先级统计技能数量"""
        counts = {}
        for metadata in self.skill_registry.values():
            priority = metadata.get("priority", "P2")
            counts[priority] = counts.get(priority, 0) + 1
        return counts
    
    def get_execution_history(
        self,
        skill_id: Optional[str] = None,
        limit: int = 100
    ) -> List[Dict]:
        """
        获取执行历史
        
        Args:
            skill_id: 技能ID（可选，不指定则返回所有）
            limit: 返回数量限制
            
        Returns:
            执行历史列表
        """
        history = self.metrics_history
        
        if skill_id:
            history = [h for h in history if h["skill_id"] == skill_id]
        
        # 按时间倒序排序
        history = sorted(history, key=lambda x: x["start_time"], reverse=True)
        
        return history[:limit]
    
    def reset_all_metrics(self):
        """重置所有技能指标"""
        for skill in self.skills.values():
            skill.reset_metrics()
        
        self.metrics_history = []
        logger.info("已重置所有技能指标")
    
    def shutdown(self):
        """关闭技能管理器"""
        self.executor.shutdown(wait=True)
        logger.info("技能管理器已关闭")
