"""审计技能智能融合Agent - 核心控制器

实现Plan-Execute-Reflect循环，是整个技能系统的中枢大脑。
"""
from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any

from app.core.logging import get_logger
from app.skills.base import SkillContext, SkillResult
from app.skills.execution_context import ExecutionContext, ExecutionTraceEntry
from app.skills.result_merger import ResultMerger
from app.skills.router import SkillRouter

logger = get_logger("audit.skills.agent")


class AuditSkillAgent:
    def __init__(self, skill_manager: Any):
        self.skill_manager = skill_manager
        self.router = SkillRouter(skill_manager)
        self.result_merger = ResultMerger()
        logger.info("AuditSkillAgent初始化完成")

    async def run(
        self,
        query: str,
        context: SkillContext | None = None,
        scene: str = "chat",
        event_type: str = "",
        auto_trigger: bool = True,
        max_depth: int = 5,
        documents: list[dict[str, Any]] | None = None,
        project_id: str | None = None,
        user_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> SkillResult:
        start_time = time.time()

        if context is None:
            context = SkillContext(query=query)

        exec_context = ExecutionContext.from_skill_context(
            context,
            scene=scene,
            event_type=event_type,
            auto_trigger=auto_trigger,
            max_depth=max_depth,
            agent=self,
        )

        if documents:
            exec_context.documents = documents
        if project_id:
            exec_context.project_id = project_id
        if user_id:
            exec_context.user_id = user_id
        if metadata:
            exec_context.metadata.update(metadata)
        exec_context.query = query

        logger.info(f"Agent开始执行: scene={scene}, query='{query[:50]}...'")

        try:
            await self._plan(exec_context)

            iteration = 0
            max_iterations = 12

            while not exec_context.plan.is_complete() and iteration < max_iterations:
                iteration += 1

                if exec_context.is_timed_out():
                    logger.warning("Agent执行总超时，返回当前结果")
                    break

                task = exec_context.plan.get_next_task()
                if not task:
                    logger.info("无更多任务可执行")
                    break

                if exec_context.current_depth() >= exec_context.max_depth:
                    logger.warning(f"达到最大嵌套深度{exec_context.max_depth}，停止")
                    break

                skill_result = await self._execute_task(task, exec_context)

                if skill_result and skill_result.success:
                    exec_context.add_result(skill_result)
                    exec_context.plan.mark_completed(task.task_id, skill_result)

                    sub_skills = skill_result.data.get("requested_sub_skills", [])
                    if sub_skills and exec_context.current_depth() < exec_context.max_depth - 1:
                        logger.info(f"技能{task.skill_id}请求子技能: {sub_skills}")
                        exec_context.plan.add_sub_tasks(sub_skills, task.task_id)

                    if auto_trigger:
                        reflection_skills = await self.router.reflect_and_suggest(
                            exec_context.collected_results, exec_context
                        )
                        for rs in reflection_skills:
                            if rs not in {t.skill_id for t in exec_context.plan.tasks}:
                                exec_context.plan.add_task(
                                    skill_id=rs,
                                    query=query,
                                    reason="反思建议补充",
                                )
                elif skill_result:
                    exec_context.plan.mark_completed(task.task_id, skill_result)
                    logger.warning(f"任务{task.skill_id}执行失败: {skill_result.error}")

            final_result = self.result_merger.merge(exec_context.collected_results, exec_context)
            final_result.duration_ms = int((time.time() - start_time) * 1000)
            final_result.data["execution_trace"] = exec_context.get_execution_trace_dicts()
            final_result.data["skills_used"] = list({
                e.skill_id for e in exec_context.execution_trace if e.success
            })

            logger.info(
                f"Agent执行完成: 耗时{final_result.duration_ms}ms, "
                f"使用{len(final_result.data['skills_used'])}个技能, "
                f"置信度{final_result.confidence:.2f}"
            )

            return final_result

        except Exception as e:
            logger.error(f"Agent执行异常: {e}", exc_info=True)
            duration = int((time.time() - start_time) * 1000)
            return SkillResult.fail(
                f"Agent执行异常: {str(e)}",
                data={
                    "duration_ms": duration,
                    "execution_trace": exec_context.get_execution_trace_dicts(),
                }
            )

    async def _plan(self, context: ExecutionContext) -> None:
        query = context.query or ""
        skills, expert, confidence = await self.router.route(query, context)

        context.expert_perspective = expert

        primary_skill = skills[0] if skills else "audit_chat"
        context.plan.add_task(
            skill_id=primary_skill,
            query=query,
            reason=f"主技能匹配，置信度{confidence:.2f}",
        )

        for skill_id in skills[1:4]:
            if skill_id != primary_skill:
                context.plan.add_task(
                    skill_id=skill_id,
                    query=query,
                    reason="辅助增强技能",
                    depends_on=[context.plan.tasks[0].task_id],
                )

        if expert:
            expert_skill_map = {
                "shixian": "shixian_perspective",
                "yinping": "yinping_perspective",
                "zhengshiqiao": "zhengshiqiao_perspective",
                "chen_yiwei": "chen_yiwei_perspective",
                "advisory_board": "advisory_board",
            }
            expert_skill = expert_skill_map.get(expert)
            if expert_skill and expert_skill in self.skill_manager.skills:
                context.plan.add_task(
                    skill_id=expert_skill,
                    query=query,
                    reason=f"{expert}专家视角",
                    depends_on=[context.plan.tasks[0].task_id],
                )

        logger.info(
            f"规划完成: 主技能={primary_skill}, 辅助技能={skills[1:4]}, "
            f"专家视角={expert}, 总任务数={len(context.plan.tasks)}"
        )

    async def _execute_task(self, task: Any, context: ExecutionContext) -> SkillResult | None:
        skill_id = task.skill_id
        if not self.skill_manager.get_skill(skill_id):
            logger.warning(f"技能{skill_id}不存在，跳过")
            return SkillResult.fail(f"技能{skill_id}不存在")

        if not context.push_call(skill_id):
            logger.warning(f"无法调用技能{skill_id}（深度/循环/次数限制）")
            return SkillResult.fail(f"技能{skill_id}调用受限（深度/循环/次数限制）")

        trace_id = str(uuid.uuid4())[:8]
        trace_entry = ExecutionTraceEntry(
            trace_id=trace_id,
            skill_id=skill_id,
            skill_name=self.skill_manager.get_skill(skill_id).name if self.skill_manager.get_skill(skill_id) else skill_id,
            parent_trace_id=context.execution_trace[-1].trace_id if context.execution_trace else None,
            depth=context.current_depth(),
            input_summary=task.query[:100],
        )
        start_time = time.time()

        try:
            skill_context = self._build_skill_context(task, context)
            result = await asyncio.wait_for(
                self.skill_manager.execute_skill(skill_id, skill_context),
                timeout=context.skill_timeout,
            )

            trace_entry.success = result.success
            trace_entry.confidence = result.confidence
            trace_entry.output_summary = result.response[:200] if result.response else ""
            trace_entry.error = result.error
            trace_entry.completed_at = __import__("datetime").datetime.now().isoformat()
            trace_entry.duration_ms = int((time.time() - start_time) * 1000)
            trace_entry.requested_sub_skills = [
                s.get("skill_id", "") for s in result.data.get("requested_sub_skills", [])
            ]
            context.add_trace(trace_entry)

            if result.success:
                if "issues" in result.data:
                    context.metadata["issues"] = result.data["issues"]
                for k, v in result.data.items():
                    context.set(k, v)

            return result

        except TimeoutError:
            error_msg = f"技能{skill_id}执行超时({context.skill_timeout}秒)"
            logger.error(error_msg)
            trace_entry.success = False
            trace_entry.error = error_msg
            trace_entry.completed_at = __import__("datetime").datetime.now().isoformat()
            trace_entry.duration_ms = context.skill_timeout * 1000
            context.add_trace(trace_entry)
            return SkillResult.fail(error_msg)
        except Exception as e:
            logger.error(f"执行技能{skill_id}异常: {e}", exc_info=True)
            trace_entry.success = False
            trace_entry.error = str(e)
            trace_entry.completed_at = __import__("datetime").datetime.now().isoformat()
            trace_entry.duration_ms = int((time.time() - start_time) * 1000)
            context.add_trace(trace_entry)
            return SkillResult.fail(str(e))
        finally:
            context.pop_call()

    def _build_skill_context(self, task: Any, parent_context: ExecutionContext) -> SkillContext:
        skill_context = SkillContext(
            query=task.query or parent_context.query,
            documents=list(parent_context.documents),
            metadata={
                **parent_context.metadata,
                "agent_task_id": task.task_id,
                "agent_reason": task.reason,
                "auto_triggered": parent_context.auto_trigger,
                "issues": parent_context.get_issues(),
            },
            user_id=parent_context.user_id,
            project_id=parent_context.project_id,
            session_id=parent_context.session_id,
            shared_data=dict(parent_context.shared_data),
            container=parent_context.container,
        )
        return skill_context
