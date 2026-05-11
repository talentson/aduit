"""
行为模拟与流程执行模块
该模块实现了审计系统的用户行为模拟、流程执行和优化建议功能
"""

import json
from app.core.logger import logger
import random
from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional, Callable

# logger migrated to app.core.logger
@dataclass
class ProcessStep:
    """流程步骤"""
    step_id: str
    name: str
    description: str
    duration: float  # 预计执行时间
    dependencies: List[str] = field(default_factory=list)  # 依赖的步骤
    success_rate: float = 0.95  # 成功执行的概率
    next_steps: List[str] = field(default_factory=list)  # 下一步骤


@dataclass
class ProcessFlow:
    """流程流"""
    flow_id: str
    name: str
    description: str
    steps: Dict[str, ProcessStep] = field(default_factory=dict)
    start_step: str = ""
    end_steps: List[str] = field(default_factory=list)


@dataclass
class SimulationResult:
    """模拟结果"""
    simulation_id: str
    user_id: str
    scene_id: str
    flow_id: str
    success: bool
    total_duration: float
    executed_steps: List[Dict[str, Any]]
    errors: List[str]
    recommendations: List[str]


class BehaviorSimulator:
    """行为模拟器"""
    
    def __init__(self):
        self.process_flows = self._load_process_flows()
    
    def _load_process_flows(self) -> Dict[str, ProcessFlow]:
        """加载预定义的流程流"""
        flows = {
            "audit_evidence_collection": ProcessFlow(
                flow_id="audit_evidence_collection",
                name="审计证据收集流程",
                description="收集审计证据的完整流程",
                steps={
                    "start": ProcessStep(
                        step_id="start",
                        name="开始",
                        description="开始审计证据收集流程",
                        duration=0.1,
                        next_steps=["identify_sources"]
                    ),
                    "identify_sources": ProcessStep(
                        step_id="identify_sources",
                        name="识别证据来源",
                        description="识别潜在的审计证据来源",
                        duration=1.0,
                        dependencies=["start"],
                        next_steps=["collect_documents"]
                    ),
                    "collect_documents": ProcessStep(
                        step_id="collect_documents",
                        name="收集文档",
                        description="收集相关文档资料",
                        duration=2.0,
                        dependencies=["identify_sources"],
                        next_steps=["verify_evidence"]
                    ),
                    "verify_evidence": ProcessStep(
                        step_id="verify_evidence",
                        name="验证证据",
                        description="验证证据的真实性和完整性",
                        duration=1.5,
                        dependencies=["collect_documents"],
                        next_steps=["analyze_evidence"]
                    ),
                    "analyze_evidence": ProcessStep(
                        step_id="analyze_evidence",
                        name="分析证据",
                        description="分析证据内容，识别审计问题",
                        duration=3.0,
                        dependencies=["verify_evidence"],
                        next_steps=["document_findings"]
                    ),
                    "document_findings": ProcessStep(
                        step_id="document_findings",
                        name="记录发现",
                        description="记录审计发现的问题",
                        duration=1.5,
                        dependencies=["analyze_evidence"],
                        next_steps=["end"]
                    ),
                    "end": ProcessStep(
                        step_id="end",
                        name="结束",
                        description="结束审计证据收集流程",
                        duration=0.1,
                        dependencies=["document_findings"]
                    )
                },
                start_step="start",
                end_steps=["end"]
            ),
            "audit_report_generation": ProcessFlow(
                flow_id="audit_report_generation",
                name="审计报告生成流程",
                description="生成审计报告的完整流程",
                steps={
                    "start": ProcessStep(
                        step_id="start",
                        name="开始",
                        description="开始审计报告生成流程",
                        duration=0.1,
                        next_steps=["gather_findings"]
                    ),
                    "gather_findings": ProcessStep(
                        step_id="gather_findings",
                        name="收集发现",
                        description="收集审计过程中的发现",
                        duration=1.5,
                        dependencies=["start"],
                        next_steps=["structure_report"]
                    ),
                    "structure_report": ProcessStep(
                        step_id="structure_report",
                        name="构建报告结构",
                        description="构建审计报告的结构",
                        duration=1.0,
                        dependencies=["gather_findings"],
                        next_steps=["write_executive_summary"]
                    ),
                    "write_executive_summary": ProcessStep(
                        step_id="write_executive_summary",
                        name="撰写执行摘要",
                        description="撰写审计报告的执行摘要",
                        duration=2.0,
                        dependencies=["structure_report"],
                        next_steps=["write_findings"]
                    ),
                    "write_findings": ProcessStep(
                        step_id="write_findings",
                        name="撰写发现部分",
                        description="撰写审计发现的详细内容",
                        duration=3.0,
                        dependencies=["write_executive_summary"],
                        next_steps=["write_recommendations"]
                    ),
                    "write_recommendations": ProcessStep(
                        step_id="write_recommendations",
                        name="撰写建议部分",
                        description="撰写审计建议",
                        duration=2.0,
                        dependencies=["write_findings"],
                        next_steps=["review_report"]
                    ),
                    "review_report": ProcessStep(
                        step_id="review_report",
                        name="审核报告",
                        description="审核审计报告的内容",
                        duration=1.5,
                        dependencies=["write_recommendations"],
                        next_steps=["finalize_report"]
                    ),
                    "finalize_report": ProcessStep(
                        step_id="finalize_report",
                        name="定稿报告",
                        description="最终确定审计报告",
                        duration=1.0,
                        dependencies=["review_report"],
                        next_steps=["end"]
                    ),
                    "end": ProcessStep(
                        step_id="end",
                        name="结束",
                        description="结束审计报告生成流程",
                        duration=0.1,
                        dependencies=["finalize_report"]
                    )
                },
                start_step="start",
                end_steps=["end"]
            )
        }
        return flows
    
    def simulate_process_execution(self, user_id: str, scene_id: str, flow_id: str, user_profile: Dict[str, Any]) -> SimulationResult:
        """模拟流程执行"""
        if flow_id not in self.process_flows:
            return SimulationResult(
                simulation_id=self._generate_simulation_id(),
                user_id=user_id,
                scene_id=scene_id,
                flow_id=flow_id,
                success=False,
                total_duration=0,
                executed_steps=[],
                errors=["流程不存在"],
                recommendations=[]
            )
        
        flow = self.process_flows[flow_id]
        executed_steps = []
        errors = []
        current_step_id = flow.start_step
        total_duration = 0
        
        # 模拟流程执行
        while current_step_id:
            step = flow.steps.get(current_step_id)
            if not step:
                errors.append(f"步骤 {current_step_id} 不存在")
                break
            
            # 模拟执行步骤
            execution_result = self._execute_step(step, user_profile)
            executed_steps.append(execution_result)
            total_duration += execution_result["actual_duration"]
            
            if not execution_result["success"]:
                errors.append(f"步骤 {step.name} 执行失败")
                break
            
            # 确定下一步骤
            if not step.next_steps:
                current_step_id = None
            else:
                # 随机选择一个下一步骤（如果有多个）
                current_step_id = random.choice(step.next_steps)
        
        # 生成建议
        recommendations = self._generate_process_recommendations(executed_steps, user_profile)
        
        # 检查是否成功完成流程
        success = len(errors) == 0 and current_step_id is None
        
        return SimulationResult(
            simulation_id=self._generate_simulation_id(),
            user_id=user_id,
            scene_id=scene_id,
            flow_id=flow_id,
            success=success,
            total_duration=total_duration,
            executed_steps=executed_steps,
            errors=errors,
            recommendations=recommendations
        )
    
    def _execute_step(self, step: ProcessStep, user_profile: Dict[str, Any]) -> Dict[str, Any]:
        """执行单个步骤"""
        # 根据用户画像调整执行时间
        time_adjustment = self._calculate_time_adjustment(user_profile)
        actual_duration = step.duration * time_adjustment
        
        # 模拟执行成功/失败
        success = random.random() < step.success_rate
        
        # 模拟执行结果
        result = {
            "step_id": step.step_id,
            "step_name": step.name,
            "description": step.description,
            "expected_duration": step.duration,
            "actual_duration": actual_duration,
            "success": success,
            "timestamp": f"step_{step.step_id}_time"
        }
        
        if not success:
            result["error"] = f"执行 {step.name} 时发生错误"
        
        return result
    
    def _calculate_time_adjustment(self, user_profile: Dict[str, Any]) -> float:
        """计算时间调整因子"""
        # 基于用户经验水平调整
        experience_factor = {
            "初级": 1.2,
            "中级": 1.0,
            "高级": 0.8
        }.get(user_profile.get("experience_level", "中级"), 1.0)
        
        # 基于用户工作风格调整
        style_factor = {
            "详细型": 1.1,
            "快速型": 0.9,
            "综合型": 1.0
        }.get(user_profile.get("preferred_working_style", "综合型"), 1.0)
        
        # 基于用户技能水平调整
        skill_factor = 1.0
        if "skill_levels" in user_profile:
            avg_skill = sum(user_profile["skill_levels"].values()) / len(user_profile["skill_levels"]) if user_profile["skill_levels"] else 3
            skill_factor = 1.2 - (avg_skill - 1) * 0.05  # 技能越高，执行时间越短
        
        return experience_factor * style_factor * skill_factor
    
    def _generate_simulation_id(self) -> str:
        """生成模拟ID"""
        import uuid
        return f"sim_{uuid.uuid4().hex[:8]}"
    
    def _generate_process_recommendations(self, executed_steps: List[Dict[str, Any]], user_profile: Dict[str, Any]) -> List[str]:
        """生成流程改进建议"""
        recommendations = []
        
        # 分析执行时间
        for step in executed_steps:
            if step["actual_duration"] > step["expected_duration"] * 1.5:
                recommendations.append(f"{step['step_name']} 执行时间过长，建议优化操作流程")
            elif step["actual_duration"] < step["expected_duration"] * 0.5:
                recommendations.append(f"{step['step_name']} 执行时间过短，建议确保质量")
        
        # 分析执行成功率
        failed_steps = [step for step in executed_steps if not step.get("success", True)]
        if failed_steps:
            recommendations.append(f"有 {len(failed_steps)} 个步骤执行失败，建议加强相关技能培训")
        
        # 基于用户技能水平提供建议
        if "skill_levels" in user_profile:
            low_skills = [skill for skill, level in user_profile["skill_levels"].items() if level < 3]
            for skill in low_skills:
                recommendations.append(f"建议提升 {skill} 技能水平")
        
        return recommendations
    
    def optimize_process_flow(self, flow_id: str, user_profile: Dict[str, Any]) -> Dict[str, Any]:
        """优化流程流"""
        if flow_id not in self.process_flows:
            return {"error": "流程不存在"}
        
        flow = self.process_flows[flow_id]
        optimized_steps = {}
        
        # 分析并优化每个步骤
        for step_id, step in flow.steps.items():
            # 基于用户画像调整步骤持续时间
            time_adjustment = self._calculate_time_adjustment(user_profile)
            optimized_duration = step.duration * time_adjustment
            
            # 基于用户技能水平调整成功概率
            skill_factor = 1.0
            if "skill_levels" in user_profile:
                avg_skill = sum(user_profile["skill_levels"].values()) / len(user_profile["skill_levels"]) if user_profile["skill_levels"] else 3
                skill_factor = 0.8 + (avg_skill - 1) * 0.05  # 技能越高，成功概率越高
            
            optimized_success_rate = min(0.99, step.success_rate * skill_factor)
            
            optimized_steps[step_id] = {
                "step_id": step.step_id,
                "name": step.name,
                "description": step.description,
                "original_duration": step.duration,
                "optimized_duration": optimized_duration,
                "original_success_rate": step.success_rate,
                "optimized_success_rate": optimized_success_rate,
                "dependencies": step.dependencies,
                "next_steps": step.next_steps
            }
        
        # 生成优化建议
        recommendations = self._generate_flow_optimization_recommendations(flow, user_profile)
        
        return {
            "flow_id": flow.flow_id,
            "flow_name": flow.name,
            "optimized_steps": optimized_steps,
            "recommendations": recommendations
        }
    
    def _generate_flow_optimization_recommendations(self, flow: ProcessFlow, user_profile: Dict[str, Any]) -> List[str]:
        """生成流程优化建议"""
        recommendations = []
        
        # 基于用户经验水平提供建议
        experience = user_profile.get("experience_level", "中级")
        if experience == "初级":
            recommendations.append("建议提供详细的操作指南和模板")
        elif experience == "高级":
            recommendations.append("建议提供更多的自动化工具和批量处理功能")
        
        # 基于用户工作风格提供建议
        style = user_profile.get("preferred_working_style", "综合型")
        if style == "详细型":
            recommendations.append("建议提供更多的详细信息和检查点")
        elif style == "快速型":
            recommendations.append("建议提供更多的快捷操作和批量处理功能")
        
        # 基于用户技能水平提供建议
        if "skill_levels" in user_profile:
            low_skills = [skill for skill, level in user_profile["skill_levels"].items() if level < 3]
            if low_skills:
                recommendations.append(f"建议针对 {', '.join(low_skills)} 提供培训和支持")
        
        return recommendations
    
    def get_process_flow(self, flow_id: str) -> Optional[ProcessFlow]:
        """获取流程流"""
        return self.process_flows.get(flow_id)
    
    def get_all_process_flows(self) -> List[ProcessFlow]:
        """获取所有流程流"""
        return list(self.process_flows.values())
    
    def add_process_flow(self, flow: ProcessFlow):
        """添加流程流"""
        self.process_flows[flow.flow_id] = flow
        logger.info(f"添加流程流: {flow.flow_id}")
    
    def remove_process_flow(self, flow_id: str):
        """删除流程流"""
        if flow_id in self.process_flows:
            del self.process_flows[flow_id]
            logger.info(f"删除流程流: {flow_id}")
    
    def save_process_flows(self, output_path: str):
        """保存流程流"""
        try:
            flows_data = {}
            for flow_id, flow in self.process_flows.items():
                flows_data[flow_id] = {
                    "flow_id": flow.flow_id,
                    "name": flow.name,
                    "description": flow.description,
                    "steps": {},
                    "start_step": flow.start_step,
                    "end_steps": flow.end_steps
                }
                for step_id, step in flow.steps.items():
                    flows_data[flow_id]["steps"][step_id] = {
                        "step_id": step.step_id,
                        "name": step.name,
                        "description": step.description,
                        "duration": step.duration,
                        "dependencies": step.dependencies,
                        "success_rate": step.success_rate,
                        "next_steps": step.next_steps
                    }
            
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(flows_data, f, ensure_ascii=False, indent=2)
            
            logger.info(f"保存流程流到 {output_path}")
        except Exception as e:
            logger.error(f"保存流程流失败: {e}")
    
    def load_process_flows(self, input_path: str):
        """加载流程流"""
        try:
            with open(input_path, "r", encoding="utf-8") as f:
                flows_data = json.load(f)
            
            for flow_id, data in flows_data.items():
                steps = {}
                for step_id, step_data in data["steps"].items():
                    step = ProcessStep(
                        step_id=step_data["step_id"],
                        name=step_data["name"],
                        description=step_data["description"],
                        duration=step_data["duration"],
                        dependencies=step_data.get("dependencies", []),
                        success_rate=step_data.get("success_rate", 0.95),
                        next_steps=step_data.get("next_steps", [])
                    )
                    steps[step_id] = step
                
                flow = ProcessFlow(
                    flow_id=data["flow_id"],
                    name=data["name"],
                    description=data["description"],
                    steps=steps,
                    start_step=data.get("start_step", ""),
                    end_steps=data.get("end_steps", [])
                )
                self.process_flows[flow_id] = flow
            
            logger.info(f"从 {input_path} 加载流程流")
        except Exception as e:
            logger.error(f"加载流程流失败: {e}")


# 全局行为模拟器实例
behavior_simulator = BehaviorSimulator()