import re
import json
from datetime import datetime
from typing import Dict, List, Any, Optional

from app.core.logger import logger


class AuditEfficiencyTools:
    """审计效率工具集"""

    @staticmethod
    def extract_key_information(text: str) -> Dict[str, Any]:
        """提取文本中的关键信息"""
        information = {
            "dates": [],
            "amounts": [],
            "organizations": [],
            "persons": [],
            "contracts": [],
            "projects": []
        }

        # 提取日期
        date_patterns = [
            r"(\d{4})[年\-/](\d{1,2})[月\-/](\d{1,2})[日]?",
            r"(\d{1,2})[月](\d{1,2})[日]?",
            r"(\d{4})年(\d{1,2})月(\d{1,2})日"
        ]
        
        for pattern in date_patterns:
            matches = re.findall(pattern, text)
            for match in matches:
                if len(match) == 3:
                    date_str = f"{match[0]}-{match[1].zfill(2)}-{match[2].zfill(2)}"
                else:
                    current_year = datetime.now().year
                    date_str = f"{current_year}-{match[0].zfill(2)}-{match[1].zfill(2)}"
                information["dates"].append(date_str)

        # 提取金额
        amount_patterns = [
            r"(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*(万元|元|亿)",
            r"(¥|￥)\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)",
            r"人民币\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*(万元|元|亿)?"
        ]
        
        for pattern in amount_patterns:
            matches = re.findall(pattern, text)
            for match in matches:
                if len(match) == 2:
                    if match[0] in ["¥", "￥"]:
                        amount = match[1].replace(",", "")
                        unit = "元"
                    else:
                        amount = match[0].replace(",", "")
                        unit = match[1] if match[1] else "元"
                    information["amounts"].append({"amount": amount, "unit": unit})

        # 提取组织机构
        org_patterns = [
            r"(?:公司|单位|部门|局|厅|委|办|中心|协会|研究院|学院)\s*(?:名称|全称)?[：:]\s*([^，,。；;\n]+)",
            r"(?:公司|单位|部门|局|厅|委|办|中心|协会|研究院|学院)\s*([^，,。；;\n]+)"
        ]
        
        for pattern in org_patterns:
            matches = re.findall(pattern, text)
            information["organizations"].extend(matches)

        # 提取人员信息
        person_patterns = [
            r"(?:姓名|负责人|联系人|经办人)[：:]\s*([^，,。；;\n]+)",
            r"(?:先生|女士|同志)\s*([^，,。；;\n]+)"
        ]
        
        for pattern in person_patterns:
            matches = re.findall(pattern, text)
            information["persons"].extend(matches)

        # 提取合同信息
        contract_patterns = [
            r"合同[编号号][：:]\s*([^，,。；;\n]+)",
            r"合同[名称][：:]\s*([^，,。；;\n]+)"
        ]
        
        for pattern in contract_patterns:
            matches = re.findall(pattern, text)
            information["contracts"].extend(matches)

        # 提取项目信息
        project_patterns = [
            r"项目[名称][：:]\s*([^，,。；;\n]+)",
            r"(?:工程|建设|开发|科研)项目[：:]*\s*([^，,。；;\n]+)"
        ]
        
        for pattern in project_patterns:
            matches = re.findall(pattern, text)
            information["projects"].extend(matches)

        return information

    @staticmethod
    def generate_audit_workplan(audit_target: str, audit_period: str, scope: List[str]) -> str:
        """生成审计工作计划"""
        workplan = f"""
审计工作计划

一、审计项目概况
1. 审计对象：{audit_target}
2. 审计期间：{audit_period}
3. 审计时间：{datetime.now().strftime('%Y年%m月%d日')} 至 {datetime.now().strftime('%Y年%m月%d日')}

二、审计范围
"""

        for i, item in enumerate(scope, 1):
            workplan += f"{i}. {item}\n"

        workplan += f"""

三、审计重点
1. 财务收支真实性、合法性
2. 内部控制制度建立和执行情况
3. 预算执行和资金使用效益
4. 资产管理和使用情况
5. 遵守财经法规情况

四、审计方法
1. 查阅相关文件和资料
2. 审查会计凭证和账簿
3. 抽查有关经济业务
4. 调查了解有关情况
5. 分析性复核

五、审计人员分工
- 审计组长：负责全面工作
- 主审人员：负责具体审计实施
- 辅助人员：协助收集资料和整理证据

六、时间安排
1. 准备阶段：1天
2. 实施阶段：3-5天
3. 报告阶段：2天
4. 整改阶段：根据实际情况确定

七、预期成果
1. 审计报告
2. 问题整改建议
3. 审计工作底稿
4. 审计证据清单
"""

        return workplan

    @staticmethod
    def create_audit_checklist(audit_type: str) -> List[Dict[str, Any]]:
        """创建审计检查清单"""
        checklists = {
            "financial": [
                {"item": "财务报表是否真实完整", "status": "", "remarks": ""},
                {"item": "会计凭证是否合法有效", "status": "", "remarks": ""},
                {"item": "财务收支是否符合规定", "status": "", "remarks": ""},
                {"item": "资产负债是否真实反映", "status": "", "remarks": ""},
                {"item": "利润计算是否准确", "status": "", "remarks": ""},
                {"item": "税金计算是否正确", "status": "", "remarks": ""},
                {"item": "财务制度是否健全", "status": "", "remarks": ""},
                {"item": "财务人员是否持证上岗", "status": "", "remarks": ""}
            ],
            "internal_control": [
                {"item": "内部控制制度是否建立", "status": "", "remarks": ""},
                {"item": "授权审批制度是否执行", "status": "", "remarks": ""},
                {"item": "不相容职务是否分离", "status": "", "remarks": ""},
                {"item": "财产清查制度是否执行", "status": "", "remarks": ""},
                {"item": "内部审计是否开展", "status": "", "remarks": ""},
                {"item": "风险评估是否进行", "status": "", "remarks": ""},
                {"item": "信息系统控制是否有效", "status": "", "remarks": ""},
                {"item": "内部监督是否到位", "status": "", "remarks": ""}
            ],
            "budget": [
                {"item": "预算编制是否科学合理", "status": "", "remarks": ""},
                {"item": "预算调整是否符合规定", "status": "", "remarks": ""},
                {"item": "预算执行是否严格", "status": "", "remarks": ""},
                {"item": "预算支出是否超范围", "status": "", "remarks": ""},
                {"item": "预算收入是否及时入库", "status": "", "remarks": ""},
                {"item": "预算结余是否合理", "status": "", "remarks": ""},
                {"item": "预算绩效是否评价", "status": "", "remarks": ""},
                {"item": "预算公开是否及时完整", "status": "", "remarks": ""}
            ]
        }

        return checklists.get(audit_type, checklists["financial"])

    @staticmethod
    def calculate_audit_progress(completed_tasks: int, total_tasks: int) -> Dict[str, Any]:
        """计算审计进度"""
        if total_tasks == 0:
            return {"progress": 0, "status": "未开始", "remaining": 0}

        progress = round((completed_tasks / total_tasks) * 100, 2)
        remaining = total_tasks - completed_tasks

        if progress == 0:
            status = "未开始"
        elif progress < 50:
            status = "进行中"
        elif progress < 100:
            status = "接近完成"
        else:
            status = "已完成"

        return {
            "progress": progress,
            "status": status,
            "completed": completed_tasks,
            "total": total_tasks,
            "remaining": remaining
        }

    @staticmethod
    def generate_audit_timeline(start_date: str, duration_days: int) -> List[Dict[str, Any]]:
        """生成审计时间线"""
        start = datetime.strptime(start_date, "%Y-%m-%d")
        timeline = []

        phases = [
            {"name": "准备阶段", "days": 1, "description": "制定审计计划，收集资料"},
            {"name": "实施阶段", "days": duration_days - 3, "description": "现场审计，收集证据"},
            {"name": "报告阶段", "days": 2, "description": "撰写审计报告"},
            {"name": "整改阶段", "days": 30, "description": "被审计单位整改"}
        ]

        current_date = start
        for phase in phases:
            end_date = current_date
            for _ in range(phase["days"] - 1):
                end_date = end_date.replace(day=end_date.day + 1)
            
            timeline.append({
                "phase": phase["name"],
                "start_date": current_date.strftime("%Y-%m-%d"),
                "end_date": end_date.strftime("%Y-%m-%d"),
                "duration": phase["days"],
                "description": phase["description"]
            })
            
            current_date = end_date.replace(day=end_date.day + 1)

        return timeline


class AuditDocumentGenerator:
    """审计文档生成器"""

    @staticmethod
    def generate_audit_letter(audit_target: str, audit_period: str, audit_team: List[str]) -> str:
        """生成审计通知书"""
        letter = f"""
审计通知书

{audit_target}：

根据《中华人民共和国审计法》的规定，我单位决定对你单位 {audit_period} 期间的财务收支、内部控制等情况进行审计。现将有关事项通知如下：

一、审计时间
自 {datetime.now().strftime('%Y年%m月%d日')} 开始，预计需要 {5} 个工作日。

二、审计范围
{audit_period} 期间的财务收支、内部控制、预算执行等情况。

三、审计组成员
组长：{audit_team[0] if audit_team else '待指定'}
成员：{', '.join(audit_team[1:]) if len(audit_team) > 1 else '待指定'}

四、需要提供的资料
1. 财务报表、会计凭证、账簿等会计资料
2. 内部控制制度及执行情况
3. 预算编制及执行情况
4. 合同、协议等文件资料
5. 其他相关资料

请你单位予以配合，提供必要的工作条件，并对所提供资料的真实性、完整性负责。

{datetime.now().strftime('%Y年%m月%d日')}
"""

        return letter

    @staticmethod
    def generate_audit_working_paper(issue: Dict[str, Any], evidence: List[str]) -> str:
        """生成审计工作底稿"""
        paper = f"""
审计工作底稿

一、基本信息
1. 审计项目：{issue.get('project_name', '')}
2. 被审计单位：{issue.get('audit_target', '')}
3. 审计期间：{issue.get('audit_period', '')}
4. 审计人员：_____________
5. 审计日期：{datetime.now().strftime('%Y年%m月%d日')}

二、审计发现
1. 问题描述：{issue.get('description', '')}
2. 严重程度：{issue.get('severity', '')}
3. 法规依据：{', '.join(issue.get('regulations', []))}
4. 整改建议：{issue.get('suggestion', '')}

三、审计证据
"""

        for i, ev in enumerate(evidence, 1):
            paper += f"{i}. {ev}\n"

        paper += f"""

四、审计结论
□ 问题属实，需要整改
□ 问题部分属实，需要部分整改
□ 问题不属实，不需要整改

五、复核意见
复核人：_____________
日期：_____________
"""

        return paper

    @staticmethod
    def generate_audit_rectification_plan(issues: List[Dict[str, Any]]) -> str:
        """生成审计整改计划"""
        plan = f"""
审计整改计划

编制日期：{datetime.now().strftime('%Y年%m月%d日')}

一、整改目标
根据审计发现的问题，制定整改计划，确保所有问题得到有效解决。

二、整改任务
"""

        for i, issue in enumerate(issues, 1):
            plan += f"\n{i}. 问题：{issue.get('description', '')}\n"
            plan += f"   严重程度：{issue.get('severity', '')}\n"
            plan += f"   整改措施：{issue.get('suggestion', '')}\n"
            plan += f"   责任部门：_____________\n"
            plan += f"   责任人：_____________\n"
            
            # 根据严重程度确定整改期限
            if issue.get('severity') == '重大':
                deadline = "30日内"
            elif issue.get('severity') == '重要':
                deadline = "60日内"
            else:
                deadline = "90日内"
            
            plan += f"   整改期限：{deadline}\n"

        plan += f"""

三、整改要求
1. 高度重视，加强组织领导
2. 制定具体整改方案
3. 确保整改措施落实到位
4. 及时报送整改情况

四、监督检查
1. 定期检查整改进展情况
2. 对整改不力的部门和人员进行问责
3. 整改完成后进行验收
"""

        return plan


def create_audit_efficiency_tools() -> AuditEfficiencyTools:
    """创建审计效率工具实例"""
    return AuditEfficiencyTools()

def create_audit_document_generator() -> AuditDocumentGenerator:
    """创建审计文档生成器实例"""
    return AuditDocumentGenerator()


audit_efficiency_tools = AuditEfficiencyTools()
audit_document_generator = AuditDocumentGenerator()
