"""
场景分析与用户画像模块
该模块实现了审计系统的场景定义、用户画像构建和行为模拟功能
"""

import json
from app.core.logger import logger
from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional

# logger migrated to app.core.logger
@dataclass
class UserProfile:
    """用户画像"""
    user_id: str
    role: str  # 审计人员、被审计单位、管理员等
    experience_level: str  # 初级、中级、高级
    preferred_working_style: str  # 详细型、快速型、综合型
    common_tasks: List[str] = field(default_factory=list)
    skill_levels: Dict[str, int] = field(default_factory=dict)  # 技能水平评分
    usage_patterns: Dict[str, Any] = field(default_factory=dict)  # 使用模式


@dataclass
class AuditScene:
    """审计场景"""
    scene_id: str
    scene_name: str
    description: str
    user_roles: List[str] = field(default_factory=list)
    typical_tasks: List[str] = field(default_factory=list)
    required_skills: List[str] = field(default_factory=list)
    workflow: List[Dict[str, Any]] = field(default_factory=list)
    expected_outcomes: List[str] = field(default_factory=list)


class SceneAnalyzer:
    """场景分析器"""
    
    def __init__(self):
        self.scenes = self._load_scenes()
        self.user_profiles = {}
    
    def _load_scenes(self) -> Dict[str, AuditScene]:
        """加载预定义的审计场景"""
        scenes = {
            "financial_audit": AuditScene(
                scene_id="financial_audit",
                scene_name="财务审计",
                description="对被审计单位的财务收支情况进行审计",
                user_roles=["审计人员", "财务人员"],
                typical_tasks=[
                    "收集财务资料",
                    "分析财务数据",
                    "识别财务问题",
                    "生成审计取证单",
                    "编制审计工作底稿",
                    "生成审计报告"
                ],
                required_skills=["财务分析", "法规知识", "数据处理"],
                workflow=[
                    {"step": 1, "action": "收集财务资料", "duration": 2},
                    {"step": 2, "action": "分析财务数据", "duration": 3},
                    {"step": 3, "action": "识别财务问题", "duration": 2},
                    {"step": 4, "action": "生成审计取证单", "duration": 1},
                    {"step": 5, "action": "编制审计工作底稿", "duration": 2},
                    {"step": 6, "action": "生成审计报告", "duration": 2}
                ],
                expected_outcomes=[
                    "发现财务违规问题",
                    "提出整改建议",
                    "生成审计报告"
                ]
            ),
            "compliance_audit": AuditScene(
                scene_id="compliance_audit",
                scene_name="合规审计",
                description="对被审计单位的合规性进行审计",
                user_roles=["审计人员", "合规官"],
                typical_tasks=[
                    "收集合规资料",
                    "分析合规风险",
                    "识别合规问题",
                    "生成审计取证单",
                    "编制审计工作底稿",
                    "生成审计报告"
                ],
                required_skills=["法规知识", "风险评估", "合规管理"],
                workflow=[
                    {"step": 1, "action": "收集合规资料", "duration": 1},
                    {"step": 2, "action": "分析合规风险", "duration": 3},
                    {"step": 3, "action": "识别合规问题", "duration": 2},
                    {"step": 4, "action": "生成审计取证单", "duration": 1},
                    {"step": 5, "action": "编制审计工作底稿", "duration": 2},
                    {"step": 6, "action": "生成审计报告", "duration": 2}
                ],
                expected_outcomes=[
                    "发现合规问题",
                    "提出合规建议",
                    "生成合规审计报告"
                ]
            ),
            "operational_audit": AuditScene(
                scene_id="operational_audit",
                scene_name="运营审计",
                description="对被审计单位的运营情况进行审计",
                user_roles=["审计人员", "运营经理"],
                typical_tasks=[
                    "收集运营资料",
                    "分析运营流程",
                    "识别运营问题",
                    "生成审计取证单",
                    "编制审计工作底稿",
                    "生成审计报告"
                ],
                required_skills=["运营管理", "流程分析", "效率评估"],
                workflow=[
                    {"step": 1, "action": "收集运营资料", "duration": 2},
                    {"step": 2, "action": "分析运营流程", "duration": 3},
                    {"step": 3, "action": "识别运营问题", "duration": 2},
                    {"step": 4, "action": "生成审计取证单", "duration": 1},
                    {"step": 5, "action": "编制审计工作底稿", "duration": 2},
                    {"step": 6, "action": "生成审计报告", "duration": 2}
                ],
                expected_outcomes=[
                    "发现运营问题",
                    "提出改进建议",
                    "生成运营审计报告"
                ]
            )
        }
        return scenes
    
    def create_user_profile(self, user_id: str, role: str, experience_level: str) -> UserProfile:
        """创建用户画像"""
        profile = UserProfile(
            user_id=user_id,
            role=role,
            experience_level=experience_level,
            preferred_working_style=self._infer_working_style(role, experience_level),
            common_tasks=self._get_common_tasks(role),
            skill_levels=self._initialize_skill_levels(role),
            usage_patterns={}
        )
        self.user_profiles[user_id] = profile
        logger.info(f"创建用户画像: {user_id}, 角色: {role}, 经验水平: {experience_level}")
        return profile
    
    def _infer_working_style(self, role: str, experience_level: str) -> str:
        """推断用户工作风格"""
        if experience_level == "初级":
            return "详细型"
        elif experience_level == "高级":
            return "综合型"
        else:
            return "快速型"
    
    def _get_common_tasks(self, role: str) -> List[str]:
        """获取角色常见任务"""
        tasks_map = {
            "审计人员": ["收集资料", "分析数据", "识别问题", "生成取证单", "编制工作底稿", "生成报告"],
            "被审计单位": ["提供资料", "配合审计", "整改问题"],
            "管理员": ["系统配置", "用户管理", "权限设置"]
        }
        return tasks_map.get(role, [])
    
    def _initialize_skill_levels(self, role: str) -> Dict[str, int]:
        """初始化技能水平"""
        skills_map = {
            "审计人员": {
                "财务分析": 3,
                "法规知识": 3,
                "数据处理": 3,
                "报告撰写": 3
            },
            "被审计单位": {
                "资料准备": 3,
                "问题整改": 3
            },
            "管理员": {
                "系统配置": 3,
                "用户管理": 3,
                "权限设置": 3
            }
        }
        return skills_map.get(role, {})
    
    def update_user_profile(self, user_id: str, usage_data: Dict[str, Any]):
        """根据使用数据更新用户画像"""
        if user_id not in self.user_profiles:
            logger.warning(f"用户画像不存在: {user_id}")
            return
        
        profile = self.user_profiles[user_id]
        
        # 更新使用模式
        if "tasks_completed" in usage_data:
            for task in usage_data["tasks_completed"]:
                if task not in profile.common_tasks:
                    profile.common_tasks.append(task)
        
        # 更新技能水平
        if "skill_usage" in usage_data:
            for skill, usage_count in usage_data["skill_usage"].items():
                current_level = profile.skill_levels.get(skill, 0)
                # 根据使用次数调整技能水平
                new_level = min(5, current_level + usage_count // 10)
                profile.skill_levels[skill] = new_level
        
        # 更新使用模式
        if "session_duration" in usage_data:
            profile.usage_patterns["average_session_duration"] = usage_data["session_duration"]
        
        logger.info(f"更新用户画像: {user_id}")
    
    def get_scene_by_id(self, scene_id: str) -> Optional[AuditScene]:
        """根据场景ID获取场景"""
        return self.scenes.get(scene_id)
    
    def get_scenes_by_role(self, role: str) -> List[AuditScene]:
        """根据角色获取适用场景"""
        return [scene for scene in self.scenes.values() if role in scene.user_roles]
    
    def analyze_scene_complexity(self, scene_id: str) -> int:
        """分析场景复杂度"""
        scene = self.get_scene_by_id(scene_id)
        if not scene:
            return 0
        
        # 基于任务数量、技能要求和工作流程长度计算复杂度
        task_complexity = len(scene.typical_tasks)
        skill_complexity = len(scene.required_skills)
        workflow_complexity = len(scene.workflow)
        
        total_complexity = task_complexity + skill_complexity + workflow_complexity
        return min(10, total_complexity)
    
    def generate_scene_recommendations(self, user_id: str) -> List[Dict[str, Any]]:
        """生成场景推荐"""
        if user_id not in self.user_profiles:
            return []
        
        profile = self.user_profiles[user_id]
        recommendations = []
        
        # 获取用户角色适用的场景
        applicable_scenes = self.get_scenes_by_role(profile.role)
        
        for scene in applicable_scenes:
            # 计算场景与用户的匹配度
            match_score = self._calculate_match_score(profile, scene)
            
            recommendations.append({
                "scene_id": scene.scene_id,
                "scene_name": scene.scene_name,
                "match_score": match_score,
                "complexity": self.analyze_scene_complexity(scene.scene_id),
                "recommended": match_score > 0.5
            })
        
        # 按匹配度排序
        recommendations.sort(key=lambda x: x["match_score"], reverse=True)
        return recommendations
    
    def _calculate_match_score(self, profile: UserProfile, scene: AuditScene) -> float:
        """计算用户与场景的匹配度"""
        # 基于技能匹配度计算
        skill_match = 0
        if scene.required_skills:
            matching_skills = set(profile.skill_levels.keys()) & set(scene.required_skills)
            skill_match = len(matching_skills) / len(scene.required_skills)
        
        # 基于任务匹配度计算
        task_match = 0
        if scene.typical_tasks:
            matching_tasks = set(profile.common_tasks) & set(scene.typical_tasks)
            task_match = len(matching_tasks) / len(scene.typical_tasks)
        
        # 基于经验水平调整
        experience_factor = {
            "初级": 0.8,
            "中级": 1.0,
            "高级": 1.2
        }.get(profile.experience_level, 1.0)
        
        # 综合计算匹配度
        total_match = (skill_match * 0.6 + task_match * 0.4) * experience_factor
        return min(1.0, total_match)
    
    def simulate_user_behavior(self, user_id: str, scene_id: str) -> Dict[str, Any]:
        """模拟用户在场景中的行为"""
        if user_id not in self.user_profiles:
            return {"error": "用户画像不存在"}
        
        scene = self.get_scene_by_id(scene_id)
        if not scene:
            return {"error": "场景不存在"}
        
        profile = self.user_profiles[user_id]
        
        # 模拟用户行为轨迹
        behavior_trace = []
        total_time = 0
        
        for step in scene.workflow:
            # 根据用户工作风格调整执行时间
            time_adjustment = {
                "详细型": 1.2,
                "快速型": 0.8,
                "综合型": 1.0
            }.get(profile.preferred_working_style, 1.0)
            
            execution_time = step["duration"] * time_adjustment
            total_time += execution_time
            
            behavior_trace.append({
                "step": step["step"],
                "action": step["action"],
                "expected_duration": step["duration"],
                "actual_duration": execution_time,
                "completion_status": "completed",
                "timestamp": f"step_{step['step']}_time"
            })
        
        # 生成行为分析
        analysis = {
            "user_id": user_id,
            "scene_id": scene_id,
            "total_execution_time": total_time,
            "average_step_time": total_time / len(scene.workflow) if scene.workflow else 0,
            "behavior_trace": behavior_trace,
            "recommendations": self._generate_behavior_recommendations(profile, scene, behavior_trace)
        }
        
        logger.info(f"模拟用户行为: {user_id} 在场景 {scene_id}")
        return analysis
    
    def _generate_behavior_recommendations(self, profile: UserProfile, scene: AuditScene, behavior_trace: List[Dict[str, Any]]) -> List[str]:
        """生成行为改进建议"""
        recommendations = []
        
        # 分析执行时间
        for trace in behavior_trace:
            if trace["actual_duration"] > trace["expected_duration"] * 1.5:
                recommendations.append(f"{trace['action']} 执行时间过长，建议优化操作流程")
            elif trace["actual_duration"] < trace["expected_duration"] * 0.5:
                recommendations.append(f"{trace['action']} 执行时间过短，建议确保质量")
        
        # 基于用户技能水平提供建议
        for skill in scene.required_skills:
            if skill in profile.skill_levels and profile.skill_levels[skill] < 3:
                recommendations.append(f"建议提升 {skill} 技能水平")
        
        return recommendations
    
    def save_user_profiles(self, output_path: str):
        """保存用户画像"""
        try:
            profiles_data = {}
            for user_id, profile in self.user_profiles.items():
                profiles_data[user_id] = {
                    "role": profile.role,
                    "experience_level": profile.experience_level,
                    "preferred_working_style": profile.preferred_working_style,
                    "common_tasks": profile.common_tasks,
                    "skill_levels": profile.skill_levels,
                    "usage_patterns": profile.usage_patterns
                }
            
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(profiles_data, f, ensure_ascii=False, indent=2)
            
            logger.info(f"保存用户画像到 {output_path}")
        except Exception as e:
            logger.error(f"保存用户画像失败: {e}")
    
    def load_user_profiles(self, input_path: str):
        """加载用户画像"""
        try:
            with open(input_path, "r", encoding="utf-8") as f:
                profiles_data = json.load(f)
            
            for user_id, data in profiles_data.items():
                profile = UserProfile(
                    user_id=user_id,
                    role=data["role"],
                    experience_level=data["experience_level"],
                    preferred_working_style=data.get("preferred_working_style", "综合型"),
                    common_tasks=data.get("common_tasks", []),
                    skill_levels=data.get("skill_levels", {}),
                    usage_patterns=data.get("usage_patterns", {})
                )
                self.user_profiles[user_id] = profile
            
            logger.info(f"从 {input_path} 加载用户画像")
        except Exception as e:
            logger.error(f"加载用户画像失败: {e}")


# 全局场景分析器实例
scene_analyzer = SceneAnalyzer()