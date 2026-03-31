import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional


class AuditRole:
    """审计角色基类"""

    def __init__(self, name: str, role_type: str, responsibilities: List[str], **kwargs):
        self.id = str(uuid.uuid4())[:8]
        self.name = name
        self.role_type = role_type
        self.responsibilities = responsibilities
        self.created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        # 支持额外的角色属性
        self.attributes = kwargs.get("attributes", {})
        self.skills = kwargs.get("skills", [])
        self.permissions = kwargs.get("permissions", [])

    def get_info(self) -> Dict:
        return {
            "id": self.id,
            "name": self.name,
            "role_type": self.role_type,
            "responsibilities": self.responsibilities,
            "skills": self.skills,
            "permissions": self.permissions,
            "attributes": self.attributes,
            "created_at": self.created_at,
        }

    def assign_task(
        self, task: str, priority: str = "medium", deadline: Optional[str] = None
    ) -> Dict:
        """分配任务"""
        return {
            "role": self.role_type,
            "task": task,
            "priority": priority,
            "deadline": deadline,
            "assigned_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }

    def complete_task(self, task_id: str, result: str, status: str = "completed") -> Dict:
        """完成任务"""
        return {
            "task_id": task_id,
            "result": result,
            "status": status,
            "completed_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }

    def update_responsibilities(self, new_responsibilities: List[str]) -> Dict:
        """更新职责"""
        self.responsibilities = new_responsibilities
        return {
            "status": "success",
            "message": "职责已更新",
            "responsibilities": self.responsibilities,
        }

    def add_skill(self, skill: str) -> Dict:
        """添加技能"""
        if skill not in self.skills:
            self.skills.append(skill)
        return {"status": "success", "message": "技能已添加", "skills": self.skills}

    def remove_skill(self, skill: str) -> Dict:
        """移除技能"""
        if skill in self.skills:
            self.skills.remove(skill)
        return {"status": "success", "message": "技能已移除", "skills": self.skills}


class AuditTeamLeader(AuditRole):
    """审计组长"""

    def __init__(self, name: str = "审计组长", **kwargs):
        responsibilities = [
            "主持审计项目全面工作",
            "审定审计实施方案",
            "审核审计工作底稿和审计报告",
            "协调解决审计中的重大问题",
            "把控审计质量和进度",
            "对外沟通协调工作",
            "审核决定重大审计事项",
        ]
        skills = kwargs.get("skills", ["项目管理", "风险评估", "团队协调", "决策分析"])
        permissions = kwargs.get(
            "permissions", ["approve_report", "review_plan", "assign_work", "manage_team"]
        )
        attributes = kwargs.get("attributes", {"level": "senior", "experience": "5+ years"})

        super().__init__(
            name,
            "team_leader",
            responsibilities,
            skills=skills,
            permissions=permissions,
            attributes=attributes,
        )
        self.approval_tasks = []
        self.review_items = []
        self.projects = []

    def review_implementation_plan(self, plan: Dict) -> Dict:
        """审核实施方案"""
        review_result = {
            "plan_name": plan.get("name", ""),
            "review_status": "待审核",
            "issues": [],
            "suggestions": [],
        }

        required_sections = ["审计目标", "审计范围", "审计内容", "审计方法", "人员分工", "时间安排"]
        for section in required_sections:
            if section not in plan.get("content", {}):
                review_result["issues"].append(f"缺少{section}")

        if not plan.get("content", {}).get("risk_assessment"):
            review_result["suggestions"].append("建议增加风险评估内容")

        review_result["review_status"] = "已完成" if not review_result["issues"] else "需修改"
        self.review_items.append(review_result)

        return review_result

    def approve_report(self, report: Dict) -> Dict:
        """审批审计报告"""
        approval = {
            "report_name": report.get("project_name", ""),
            "approval_status": "待审批",
            "decision": "",
            "comments": [],
        }

        if report.get("issues_count", 0) == 0:
            approval["comments"].append("注意：未发现审计问题")

        if report.get("major_issues_count", 0) > 0:
            approval["comments"].append("重大问题需要专题研究")

        approval["approval_status"] = "同意发布"
        approval["decision"] = "经审核，同意出具审计报告"
        self.approval_tasks.append(approval)

        return approval

    def assign_work(self, member_role: str, task: str, deadline: str) -> Dict:
        """分配工作"""
        return {
            "from_role": self.role_type,
            "to_role": member_role,
            "task": task,
            "deadline": deadline,
            "assigned_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }


class AuditMainAuditor(AuditRole):
    """审计主审"""

    def __init__(self, name: str = "审计主审", **kwargs):
        responsibilities = [
            "制定审计实施方案",
            "组织协调审计工作",
            "审核审计证据和工作底稿",
            "起草审计报告",
            "跟踪审计整改落实",
            "管理审计档案",
            "向组长汇报工作进展",
        ]
        skills = kwargs.get("skills", ["方案制定", "证据审核", "报告起草", "项目协调"])
        permissions = kwargs.get(
            "permissions", ["create_plan", "review_evidence", "draft_report", "manage_archive"]
        )
        attributes = kwargs.get("attributes", {"level": "senior", "experience": "3+ years"})

        super().__init__(
            name,
            "main_auditor",
            responsibilities,
            skills=skills,
            permissions=permissions,
            attributes=attributes,
        )
        self.assigned_tasks = []
        self.evidence_reviews = []
        self.projects = []

    def create_implementation_plan(self, project_info: Dict) -> Dict:
        """制定实施方案"""
        plan = {
            "plan_id": f"PLAN-{uuid.uuid4().hex[:8]}",
            "project_name": project_info.get("name", ""),
            "audit_target": project_info.get("target", ""),
            "audit_period": project_info.get("period", ""),
            "created_by": self.role_type,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "content": {
                "audit_objectives": "真实、合法、效益",
                "audit_scope": project_info.get("scope", ""),
                "audit_contents": [
                    "财政财务收支情况",
                    "预算执行情况",
                    "资产管理情况",
                    "内部控制执行情况",
                ],
                "audit_methods": ["数据分析法", "抽样审计法", "访谈调查法", "函证核对法"],
                "personnel_assignment": [],
                "time_schedule": [],
                "risk_assessment": "中等风险",
            },
        }

        self.assigned_tasks.append(plan)
        return plan

    def review_evidence(self, evidence: Dict) -> Dict:
        """审核审计证据"""
        review = {
            "evidence_id": evidence.get("id", ""),
            "review_status": "待审核",
            "quality_assessment": "",
            "issues": [],
            "conclusion": "",
        }

        if not evidence.get("content"):
            review["issues"].append("证据内容不完整")

        if not evidence.get("source"):
            review["issues"].append("缺少证据来源")

        if not evidence.get("timestamp"):
            review["issues"].append("缺少取证时间")

        review["quality_assessment"] = "合格" if not review["issues"] else "需补充"
        review["review_status"] = "已完成"
        review["conclusion"] = (
            "证据充分，可以作为审计依据" if not review["issues"] else "需要补充证据"
        )

        self.evidence_reviews.append(review)
        return review

    def create_notification(self, project_info: Dict) -> Dict:
        """创建审计通知书"""
        notification = {
            "doc_id": f"审通〔{datetime.now().year}〕{uuid.uuid4().hex[:6].upper()}",
            "project_name": project_info.get("name", ""),
            "audit_target": project_info.get("target", ""),
            "audit_authority": project_info.get("authority", "XX审计局"),
            "audit_period": project_info.get("period", ""),
            "audit_content": project_info.get("content", []),
            "required_materials": ["会计账簿", "会计报表", "相关合同", "内部控制制度"],
            "created_by": self.role_type,
            "created_at": datetime.now().strftime("%Y-%m-%d"),
        }

        return notification

    def draft_report_section(self, section_type: str, data: Dict) -> Dict:
        """起草报告章节"""
        templates = {
            "basic_info": f"根据《中华人民共和国审计法》的规定，{data.get('authority', 'XX审计局')}对{data.get('target', '')}进行了审计。审计期间为{data.get('period', '')}。",
            "evaluation": f"总体来看，{data.get('target', '')}能够认真贯彻执行党和国家方针政策，财务管理较为规范，...",
            "issues": self._format_issues(data.get("issues", [])),
            "suggestions": "建议进一步完善内部控制制度，加强财务管理，严格执行财经法规。",
        }

        return {
            "section_type": section_type,
            "content": templates.get(section_type, ""),
            "drafted_by": self.role_type,
            "drafted_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }

    def _format_issues(self, issues: List[Dict]) -> str:
        """格式化问题内容"""
        if not issues:
            return "本次审计未发现重大问题。"

        content = []
        for idx, issue in enumerate(issues, 1):
            content.append(f"问题{idx}：{issue.get('category', '')}")
            content.append(f"（一）基本情况：{issue.get('description', '')}")
            content.append(f"（二）定性依据：{issue.get('regulations', [])}")
            content.append(f"（三）审计建议：{issue.get('suggestion', '')}")
            content.append("")

        return "\n".join(content)


class AuditMember(AuditRole):
    """审计成员"""

    def __init__(self, name: str, role_subtype: str = "auditor", **kwargs):
        responsibilities = [
            "按照分工完成审计工作",
            "收集整理审计证据",
            "编制审计工作底稿",
            "记录审计日记",
            "发现并报告审计线索",
            "执行审计方案要求",
        ]
        skills = kwargs.get("skills", ["证据收集", "底稿编制", "数据分析"])
        permissions = kwargs.get(
            "permissions", ["collect_evidence", "create_working_paper", "report_suspicion"]
        )
        attributes = kwargs.get("attributes", {"level": "junior", "experience": "1+ years"})

        super().__init__(
            name,
            role_subtype,
            responsibilities,
            skills=skills,
            permissions=permissions,
            attributes=attributes,
        )
        self.completed_tasks = []
        self.working_papers = []
        self.assigned_projects = []

    def collect_evidence(
        self, issue_id: str, evidence_type: str, content: str, source: str
    ) -> Dict:
        """收集审计证据"""
        evidence = {
            "id": f"EV-{uuid.uuid4().hex[:8]}",
            "issue_id": issue_id,
            "evidence_type": evidence_type,
            "content": content,
            "source": source,
            "collector": self.name,
            "collected_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }

        return evidence

    def create_working_paper(self, issue_id: str, title: str, content: Dict) -> Dict:
        """编制审计工作底稿"""
        paper = {
            "paper_id": f"WP-{uuid.uuid4().hex[:8]}",
            "issue_id": issue_id,
            "title": title,
            "content": content,
            "author": self.name,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "status": "待审核",
        }

        self.working_papers.append(paper)
        return paper

    def complete_task_record(self, task: str, result: str, time_spent: int) -> Dict:
        """完成任务记录"""
        record = {
            "task": task,
            "result": result,
            "time_spent": f"{time_spent}小时",
            "completed_by": self.name,
            "completed_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }

        self.completed_tasks.append(record)
        return record

    def report_suspicion(self, suspicion: Dict) -> Dict:
        """报告审计疑点"""
        return {
            "suspicion_id": f"SP-{uuid.uuid4().hex[:8]}",
            "description": suspicion.get("description", ""),
            "evidence": suspicion.get("evidence", ""),
            "suspected_violation": suspicion.get("violation_type", ""),
            "reported_by": self.name,
            "reported_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "status": "待处理",
        }


class AIAuditAssistant:
    """AI审计助手 - 整合所有角色功能"""

    def __init__(self):
        self.team_leader = AuditTeamLeader()
        self.main_auditor = AuditMainAuditor()
        self.members = []
        self.conversation_history = []
        self.projects = []
        self.tasks = []

    def add_member(self, name: str, role_type: str = "auditor", **kwargs) -> AuditMember:
        """添加审计成员"""
        member = AuditMember(name, role_type, **kwargs)
        self.members.append(member)
        return member

    def remove_member(self, member_id: str) -> bool:
        """移除审计成员"""
        for i, m in enumerate(self.members):
            if m.id == member_id:
                self.members.pop(i)
                return True
        return False

    def get_team_structure(self) -> Dict:
        """获取团队结构"""
        return {
            "team_leader": self.team_leader.get_info(),
            "main_auditor": self.main_auditor.get_info(),
            "members": [m.get_info() for m in self.members],
            "total_members": len(self.members) + 2,
        }

    def create_project(self, project_info: Dict) -> Dict:
        """创建审计项目"""
        project = {
            "id": f"PROJ-{uuid.uuid4().hex[:8]}",
            "name": project_info.get("name", ""),
            "target": project_info.get("target", ""),
            "period": project_info.get("period", ""),
            "status": "planning",
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "team_leader": self.team_leader.id,
            "main_auditor": self.main_auditor.id,
            "members": [m.id for m in self.members],
            "tasks": [],
        }
        self.projects.append(project)
        self.team_leader.projects.append(project["id"])
        self.main_auditor.projects.append(project["id"])
        for member in self.members:
            member.assigned_projects.append(project["id"])
        return project

    def assign_task(self, task_info: Dict) -> Dict:
        """智能分配任务"""
        task = {
            "id": f"TASK-{uuid.uuid4().hex[:8]}",
            "title": task_info.get("title", ""),
            "description": task_info.get("description", ""),
            "priority": task_info.get("priority", "medium"),
            "deadline": task_info.get("deadline", None),
            "status": "pending",
            "assigned_to": None,
            "assigned_by": task_info.get("assigned_by", "system"),
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "project_id": task_info.get("project_id", None),
        }

        # 智能任务分配
        candidates = []
        task_type = task_info.get("type", "general")

        if task_type == "plan":
            candidates = [self.main_auditor]
        elif task_type == "review":
            candidates = [self.team_leader]
        elif task_type == "evidence":
            candidates = self.members
        else:
            candidates = [self.main_auditor] + self.members

        if candidates:
            # 基于技能匹配和当前工作量分配
            best_candidate = self._find_best_candidate(candidates, task)
            task["assigned_to"] = best_candidate.id

            # 记录任务
            self.tasks.append(task)
            if task["project_id"]:
                for project in self.projects:
                    if project["id"] == task["project_id"]:
                        project["tasks"].append(task["id"])
                        break

        return task

    def _find_best_candidate(self, candidates: List[AuditRole], task: Dict) -> AuditRole:
        """找到最佳任务候选人"""
        # 基于技能匹配和工作量计算分数
        best_score = -1
        best_candidate = candidates[0]

        for candidate in candidates:
            # 技能匹配分数
            skill_score = sum(
                1 for skill in candidate.skills if skill in task.get("required_skills", [])
            )
            # 工作量分数（基于已分配任务数的倒数）
            workload_score = 1.0 / (
                len(
                    [
                        t
                        for t in self.tasks
                        if t["assigned_to"] == candidate.id
                        and t["status"] in ["pending", "in_progress"]
                    ]
                )
                + 1
            )
            # 综合分数
            total_score = skill_score * 0.7 + workload_score * 0.3

            if total_score > best_score:
                best_score = total_score
                best_candidate = candidate

        return best_candidate

    def update_task_status(self, task_id: str, status: str) -> Dict:
        """更新任务状态"""
        for task in self.tasks:
            if task["id"] == task_id:
                task["status"] = status
                if status == "completed":
                    task["completed_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                return {"status": "success", "task": task}
        return {"status": "error", "message": "任务不存在"}

    def process_user_request(self, request: str, user_role: str = "guest") -> Dict:
        """处理用户请求"""
        self.conversation_history.append(
            {
                "role": user_role,
                "content": request,
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }
        )

        response = {"response": "", "action": "", "data": {}}

        request_lower = request.lower()

        if "实施方案" in request or "工作方案" in request:
            response["action"] = "create_plan"
            response["response"] = "我可以帮您制定审计实施方案，请提供项目基本信息。"

        elif "通知书" in request:
            response["action"] = "create_notification"
            response["response"] = "我可以帮您生成审计通知书，请提供被审计单位信息。"

        elif "报告" in request:
            response["action"] = "draft_report"
            response["response"] = "我可以帮您起草审计报告，您需要生成哪种类型的报告？"

        elif "审核" in request or "审批" in request:
            if user_role == "team_leader":
                response["action"] = "review_approval"
                response["response"] = "作为审计组长，我可以审批审计报告和实施方案。"
            else:
                response["response"] = "您没有审批权限，请联系审计组长。"

        elif "证据" in request:
            response["action"] = "review_evidence"
            response["response"] = "我可以帮您审核审计证据，请提供证据材料。"

        elif "分配" in request or "任务" in request:
            if user_role in ["team_leader", "main_auditor"]:
                response["action"] = "assign_task"
                response["response"] = "我可以帮您分配审计任务，请指定人员和任务内容。"
            else:
                response["response"] = "您没有任务分配权限。"

        elif "项目" in request and "创建" in request:
            response["action"] = "create_project"
            response["response"] = "我可以帮您创建审计项目，请提供项目基本信息。"

        elif "任务" in request and "状态" in request:
            response["action"] = "update_task_status"
            response["response"] = "我可以帮您更新任务状态，请提供任务ID和新状态。"

        else:
            response["response"] = (
                "您好！我是AI审计助手，可以协助您完成以下工作：\n"
                "1. 制定审计实施方案/工作方案\n"
                "2. 生成审计通知书\n"
                "3. 起草审计报告\n"
                "4. 审核审计证据\n"
                "5. 分配审计任务\n"
                "6. 创建审计项目\n"
                "7. 搜索审计知识库\n"
                "请告诉我您需要什么帮助？"
            )

        self.conversation_history.append(
            {
                "role": "assistant",
                "content": response["response"],
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }
        )

        return response

    def get_conversation_history(self, limit: int = 10) -> List[Dict]:
        """获取对话历史"""
        return self.conversation_history[-limit:]

    def clear_conversation(self):
        """清空对话历史"""
        self.conversation_history = []

    def get_projects(self) -> List[Dict]:
        """获取所有项目"""
        return self.projects

    def get_tasks(self, status: Optional[str] = None) -> List[Dict]:
        """获取任务列表"""
        if status:
            return [task for task in self.tasks if task["status"] == status]
        return self.tasks

    def create_goal(self, goal_info: Dict) -> Dict:
        """创建多维度目标"""
        goal = {
            "id": f"GOAL-{uuid.uuid4().hex[:8]}",
            "name": goal_info.get("name", ""),
            "description": goal_info.get("description", ""),
            "project_id": goal_info.get("project_id", None),
            "dimensions": goal_info.get("dimensions", {}),
            "targets": goal_info.get("targets", {}),
            "current_progress": goal_info.get("current_progress", {}),
            "status": "active",
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "deadline": goal_info.get("deadline", None),
            "responsible": goal_info.get("responsible", None),
        }

        # 初始化进度跟踪
        for dimension, target in goal["targets"].items():
            if dimension not in goal["current_progress"]:
                goal["current_progress"][dimension] = 0

        # 添加到项目（如果指定）
        if goal["project_id"]:
            for project in self.projects:
                if project["id"] == goal["project_id"]:
                    if "goals" not in project:
                        project["goals"] = []
                    project["goals"].append(goal["id"])
                    break

        # 存储目标
        if not hasattr(self, "goals"):
            self.goals = []
        self.goals.append(goal)

        return goal

    def update_goal_progress(self, goal_id: str, progress_updates: Dict) -> Dict:
        """更新目标进度"""
        if not hasattr(self, "goals"):
            return {"status": "error", "message": "目标系统未初始化"}

        for goal in self.goals:
            if goal["id"] == goal_id:
                # 更新进度
                for dimension, progress in progress_updates.items():
                    goal["current_progress"][dimension] = progress

                # 计算总体进度
                total_progress = 0
                dimension_count = len(goal["targets"])
                if dimension_count > 0:
                    for dimension, current in goal["current_progress"].items():
                        target = goal["targets"].get(dimension, 100)
                        if target > 0:
                            total_progress += min(current / target, 1.0)
                    goal["overall_progress"] = total_progress / dimension_count

                # 更新状态
                if goal.get("overall_progress", 0) >= 1.0:
                    goal["status"] = "completed"
                elif goal["status"] == "completed":
                    goal["status"] = "active"

                return {"status": "success", "goal": goal}

        return {"status": "error", "message": "目标不存在"}

    def get_goals(
        self, project_id: Optional[str] = None, status: Optional[str] = None
    ) -> List[Dict]:
        """获取目标列表"""
        if not hasattr(self, "goals"):
            return []

        filtered_goals = self.goals

        if project_id:
            filtered_goals = [goal for goal in filtered_goals if goal["project_id"] == project_id]

        if status:
            filtered_goals = [goal for goal in filtered_goals if goal["status"] == status]

        return filtered_goals

    def generate_goal_report(self, goal_id: str) -> Dict:
        """生成目标进度报告"""
        if not hasattr(self, "goals"):
            return {"status": "error", "message": "目标系统未初始化"}

        for goal in self.goals:
            if goal["id"] == goal_id:
                report = {
                    "goal_id": goal["id"],
                    "goal_name": goal["name"],
                    "description": goal["description"],
                    "status": goal["status"],
                    "overall_progress": goal.get("overall_progress", 0) * 100,
                    "dimensions": [],
                    "deadline": goal["deadline"],
                    "created_at": goal["created_at"],
                    "responsible": goal["responsible"],
                }

                # 生成各维度的进度报告
                for dimension, target in goal["targets"].items():
                    current = goal["current_progress"].get(dimension, 0)
                    progress_percentage = (current / target) * 100 if target > 0 else 0
                    report["dimensions"].append(
                        {
                            "name": dimension,
                            "target": target,
                            "current": current,
                            "progress": progress_percentage,
                        }
                    )

                return report

        return {"status": "error", "message": "目标不存在"}
