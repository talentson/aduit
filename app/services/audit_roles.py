from typing import List, Dict, Optional
from datetime import datetime
import uuid

class AuditRole:
    """审计角色基类"""
    
    def __init__(self, name: str, role_type: str, responsibilities: List[str]):
        self.id = str(uuid.uuid4())[:8]
        self.name = name
        self.role_type = role_type
        self.responsibilities = responsibilities
        self.created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    def get_info(self) -> Dict:
        return {
            "id": self.id,
            "name": self.name,
            "role_type": self.role_type,
            "responsibilities": self.responsibilities,
            "created_at": self.created_at
        }
    
    def assign_task(self, task: str) -> Dict:
        """分配任务"""
        return {
            "role": self.role_type,
            "task": task,
            "assigned_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
    
    def complete_task(self, task_id: str, result: str) -> Dict:
        """完成任务"""
        return {
            "task_id": task_id,
            "result": result,
            "completed_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }


class AuditTeamLeader(AuditRole):
    """审计组长"""
    
    def __init__(self, name: str = "审计组长"):
        responsibilities = [
            "主持审计项目全面工作",
            "审定审计实施方案",
            "审核审计工作底稿和审计报告",
            "协调解决审计中的重大问题",
            "把控审计质量和进度",
            "对外沟通协调工作",
            "审核决定重大审计事项"
        ]
        super().__init__(name, "team_leader", responsibilities)
        self.approval_tasks = []
        self.review_items = []
    
    def review_implementation_plan(self, plan: Dict) -> Dict:
        """审核实施方案"""
        review_result = {
            "plan_name": plan.get("name", ""),
            "review_status": "待审核",
            "issues": [],
            "suggestions": []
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
            "comments": []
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
            "assigned_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }


class AuditMainAuditor(AuditRole):
    """审计主审"""
    
    def __init__(self, name: str = "审计主审"):
        responsibilities = [
            "制定审计实施方案",
            "组织协调审计工作",
            "审核审计证据和工作底稿",
            "起草审计报告",
            "跟踪审计整改落实",
            "管理审计档案",
            "向组长汇报工作进展"
        ]
        super().__init__(name, "main_auditor", responsibilities)
        self.assigned_tasks = []
        self.evidence_reviews = []
    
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
                    "内部控制执行情况"
                ],
                "audit_methods": [
                    "数据分析法",
                    "抽样审计法",
                    "访谈调查法",
                    "函证核对法"
                ],
                "personnel_assignment": [],
                "time_schedule": [],
                "risk_assessment": "中等风险"
            }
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
            "conclusion": ""
        }
        
        if not evidence.get("content"):
            review["issues"].append("证据内容不完整")
        
        if not evidence.get("source"):
            review["issues"].append("缺少证据来源")
        
        if not evidence.get("timestamp"):
            review["issues"].append("缺少取证时间")
        
        review["quality_assessment"] = "合格" if not review["issues"] else "需补充"
        review["review_status"] = "已完成"
        review["conclusion"] = "证据充分，可以作为审计依据" if not review["issues"] else "需要补充证据"
        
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
            "required_materials": [
                "会计账簿",
                "会计报表",
                "相关合同",
                "内部控制制度"
            ],
            "created_by": self.role_type,
            "created_at": datetime.now().strftime("%Y-%m-%d")
        }
        
        return notification
    
    def draft_report_section(self, section_type: str, data: Dict) -> Dict:
        """起草报告章节"""
        templates = {
            "basic_info": f"根据《中华人民共和国审计法》的规定，{data.get('authority', 'XX审计局')}对{data.get('target', '')}进行了审计。审计期间为{data.get('period', '')}。",
            "evaluation": f"总体来看，{data.get('target', '')}能够认真贯彻执行党和国家方针政策，财务管理较为规范，...",
            "issues": self._format_issues(data.get("issues", [])),
            "suggestions": "建议进一步完善内部控制制度，加强财务管理，严格执行财经法规。"
        }
        
        return {
            "section_type": section_type,
            "content": templates.get(section_type, ""),
            "drafted_by": self.role_type,
            "drafted_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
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
    
    def __init__(self, name: str, role_subtype: str = "auditor"):
        responsibilities = [
            "按照分工完成审计工作",
            "收集整理审计证据",
            "编制审计工作底稿",
            "记录审计日记",
            "发现并报告审计线索",
            "执行审计方案要求"
        ]
        super().__init__(name, role_subtype, responsibilities)
        self.completed_tasks = []
        self.working_papers = []
    
    def collect_evidence(self, issue_id: str, evidence_type: str, content: str, source: str) -> Dict:
        """收集审计证据"""
        evidence = {
            "id": f"EV-{uuid.uuid4().hex[:8]}",
            "issue_id": issue_id,
            "evidence_type": evidence_type,
            "content": content,
            "source": source,
            "collector": self.name,
            "collected_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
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
            "status": "待审核"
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
            "completed_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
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
            "status": "待处理"
        }


class AIAuditAssistant:
    """AI审计助手 - 整合所有角色功能"""
    
    def __init__(self):
        self.team_leader = AuditTeamLeader()
        self.main_auditor = AuditMainAuditor()
        self.members = []
        self.conversation_history = []
    
    def add_member(self, name: str, role_type: str = "auditor") -> AuditMember:
        """添加审计成员"""
        member = AuditMember(name, role_type)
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
            "total_members": len(self.members) + 2
        }
    
    def process_user_request(self, request: str, user_role: str = "guest") -> Dict:
        """处理用户请求"""
        self.conversation_history.append({
            "role": user_role,
            "content": request,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        })
        
        response = {
            "response": "",
            "action": "",
            "data": {}
        }
        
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
        
        else:
            response["response"] = "您好！我是AI审计助手，可以协助您完成以下工作：\n" \
                "1. 制定审计实施方案/工作方案\n" \
                "2. 生成审计通知书\n" \
                "3. 起草审计报告\n" \
                "4. 审核审计证据\n" \
                "5. 分配审计任务\n" \
                "6. 搜索审计知识库\n" \
                "请告诉我您需要什么帮助？"
        
        self.conversation_history.append({
            "role": "assistant",
            "content": response["response"],
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        })
        
        return response
    
    def get_conversation_history(self, limit: int = 10) -> List[Dict]:
        """获取对话历史"""
        return self.conversation_history[-limit:]
    
    def clear_conversation(self):
        """清空对话历史"""
        self.conversation_history = []
