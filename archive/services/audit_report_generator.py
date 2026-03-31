import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.core.logger import logger
from app.services.audit_evidence_extractor import audit_evidence_extractor
from app.services.audit_rules_database import audit_rules_database as rules_db
from app.services.llm_service import llm_manager


class AuditReportGenerator:
    """审计报告生成器 - 一键生成审计报告"""

    def __init__(self):
        self.evidence_extractor = audit_evidence_extractor

    def generate_report(
        self,
        file_paths: List[str],
        project_name: str,
        audit_target: str,
        audit_period: str,
        report_type: str = "征求意见稿",
        issues: Optional[List[Dict]] = None,
    ) -> Dict[str, Any]:
        """生成审计报告"""

        logger.info(f"生成审计报告: {project_name}, 类型: {report_type}")

        evidence_data = self.evidence_extractor.extract_evidence(
            file_paths, project_name, audit_target, audit_period
        )

        report = {
            "report_info": {
                "project_name": project_name,
                "audit_target": audit_target,
                "audit_period": audit_period,
                "report_type": report_type,
                "generate_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            },
            "content": "",
            "sections": [],
            "issues_found": [],
            "suggestions": [],
        }

        issues_text = ""
        if issues:
            for i, issue in enumerate(issues[:10], 1):
                issues_text += f"""
{i}. {issue.get('name', '问题')}
   严重程度: {issue.get('severity', '一般')}
   问题描述: {issue.get('description', '')}
   定性依据: {issue.get('regulation_basis', [''])[0][:100] if issue.get('regulation_basis') else '暂无'}
   处理建议: {issue.get('handling_basis', [''])[0][:100] if issue.get('handling_basis') else '暂无'}
"""

        prompt = f"""请生成审计报告（{report_type}）。

## 项目信息
- 审计项目：{project_name}
- 被审计单位：{audit_target}
- 审计期间：{audit_period}
- 报告类型：{report_type}

## 审计证据摘要
{evidence_data.get('evidence_summary', '')}

## 发现的审计问题（共{len(issues) if issues else 0}个）
{issues_text if issues_text else '未发现重大问题'}

## 财务数据
{json.dumps(evidence_data.get('financial_data', [])[:10], ensure_ascii=False, indent=2)}

## 交易记录
{json.dumps(evidence_data.get('transactions', [])[:10], ensure_ascii=False, indent=2)}

请生成完整的审计报告，包括以下部分：
1. 审计报告标题
2. 审计背景
3. 审计依据
4. 审计范围和方法
5. 审计发现的主要问题（逐项详细说明）
6. 审计评价
7. 审计建议
8. 被审计单位意见

输出JSON格式：
{{
    "title": "报告标题",
    "sections": [
        {{"title": "章节标题", "content": "章节内容", "level": 1}}
    ],
    "full_content": "完整报告文本"
}}
"""

        try:
            result = llm_manager.generate(
                model="ollama", prompt=prompt, temperature=0.3, max_tokens=4000
            )

            report_data = self._parse_report_result(result)
            report.update(report_data)

        except Exception as e:
            logger.error(f"生成报告失败: {str(e)}")
            report.update(
                self._generate_report_fallback(
                    project_name, audit_target, audit_period, issues, evidence_data
                )
            )

        if issues:
            report["issues_found"] = issues[:10]

        return report

    def _parse_report_result(self, result: str) -> Dict:
        """解析报告生成结果"""
        try:
            import re

            json_match = re.search(r"\{[\s\S]*\}", result)
            if json_match:
                return json.loads(json_match.group())
        except (json.JSONDecodeError, KeyError):
            pass

        return {"full_content": result}

    def _generate_report_fallback(
        self,
        project_name: str,
        audit_target: str,
        audit_period: str,
        issues: Optional[List[Dict]],
        evidence_data: Dict,
    ) -> Dict:
        """生成备用报告"""

        sections = [
            {
                "title": "一、审计背景",
                "content": f"根据年度审计计划安排，审计机关于{audit_period}对{audit_target}进行了审计。",
                "level": 1,
            },
            {
                "title": "二、审计依据",
                "content": "本次审计依据《中华人民共和国审计法》及其实施条例相关规定进行。",
                "level": 1,
            },
            {
                "title": "三、审计范围和方法",
                "content": f"审计范围包括{project_name}的相关财务收支活动。审计方法包括检查、观察、函证、分析性复核等。",
                "level": 1,
            },
        ]

        if issues:
            issues_content = "\n\n".join(
                [
                    f"（{i}）{issue.get('name', '问题')}\n    问题描述：{issue.get('description', '')}\n    严重程度：{issue.get('severity', '一般')}"
                    for i, issue in enumerate(issues[:5], 1)
                ]
            )
            sections.append(
                {"title": "四、审计发现的主要问题", "content": issues_content, "level": 1}
            )
        else:
            sections.append(
                {
                    "title": "四、审计发现的主要问题",
                    "content": "经审计，未发现重大违规问题。",
                    "level": 1,
                }
            )

        sections.extend(
            [
                {
                    "title": "五、审计评价",
                    "content": f"总体来看，{audit_target}能够按照相关法律法规和财务制度进行管理，但存在一些问题需要纠正。",
                    "level": 1,
                },
                {
                    "title": "六、审计建议",
                    "content": "建议被审计单位进一步加强内部控制，完善财务管理制度，确保各项经济活动合法合规。",
                    "level": 1,
                },
                {"title": "七、被审计单位意见", "content": "（待被审计单位反馈）", "level": 1},
            ]
        )

        full_content = f"""
{project_name}
审计报告（征求意见稿）

{"="*50}

{sections[0]['title']}
{sections[0]['content']}

{sections[1]['title']}
{sections[1]['content']}

{sections[2]['title']}
{sections[2]['content']}

{sections[3]['title']}
{sections[3]['content']}

{sections[4]['title']}
{sections[4]['content']}

{sections[5]['title']}
{sections[5]['content']}

{sections[6]['title']}
{sections[6]['content']}

审计组长：                    日期：

主  审：                    日期：
"""

        return {"sections": sections, "full_content": full_content}

    def generate_report_by_template(
        self,
        project_name: str,
        audit_target: str,
        audit_period: str,
        report_template: str,
        evidence_data: Optional[Dict] = None,
        issues: Optional[List[Dict]] = None,
    ) -> str:
        """根据模板生成报告"""

        templates = {
            "财政预算执行审计报告": self._get_budget_execution_template,
            "经济责任审计报告": self._get_economic_responsibility_template,
            "专项资金审计报告": self._get_special_fund_template,
            "国有企业审计报告": self._get_state_enterprise_template,
        }

        template_func = templates.get(report_template, self._get_default_template)
        return template_func(project_name, audit_target, audit_period, evidence_data, issues)

    def _get_budget_execution_template(
        self,
        project_name: str,
        audit_target: str,
        audit_period: str,
        evidence_data: Optional[Dict],
        issues: Optional[List[Dict]],
    ) -> str:
        """财政预算执行审计报告模板"""
        return f"""
{project_name}
审计报告

一、审计背景
根据年度审计计划，审计机关于{audit_period}对{audit_target}2023年度预算执行情况进行了审计。

二、审计依据
《中华人民共和国审计法》《中华人民共和国预算法》

三、审计范围
本次审计涵盖{audit_target}的全部预算收支。

四、审计发现
（详细见审计发现的问题）

五、审计评价
{audit_target}在预算执行方面总体规范。

六、审计建议
1. 加强预算管理
2. 严格执行预算
"""

    def _get_economic_responsibility_template(
        self,
        project_name: str,
        audit_target: str,
        audit_period: str,
        evidence_data: Optional[Dict],
        issues: Optional[List[Dict]],
    ) -> str:
        """经济责任审计报告模板"""
        return f"""
{project_name}
经济责任审计报告

一、审计背景
按照干部管理权限，审计机关于{audit_period}对{audit_target}进行了经济责任审计。

二、被审计领导干部基本情况
（待填写）

三、审计评价
（待填写）

四、审计发现的主要问题
（详细见审计发现问题）

五、审计建议
（待填写）
"""

    def _get_special_fund_template(
        self,
        project_name: str,
        audit_target: str,
        audit_period: str,
        evidence_data: Optional[Dict],
        issues: Optional[List[Dict]],
    ) -> str:
        """专项资金审计报告模板"""
        return f"""
{project_name}
专项资金审计报告

一、审计背景
（项目背景）

二、审计范围
重点审计资金使用的合规性和效益性。

三、审计发现
（详细见审计发现问题）

四、审计建议
（待填写）
"""

    def _get_state_enterprise_template(
        self,
        project_name: str,
        audit_target: str,
        audit_period: str,
        evidence_data: Optional[Dict],
        issues: Optional[List[Dict]],
    ) -> str:
        """国有企业审计报告模板"""
        return f"""
{project_name}
国有企业审计报告

一、审计背景
（企业背景）

二、审计范围
财务收支、内控管理、重要事项等。

三、审计发现
（详细见审计发现问题）

四、审计建议
（待填写）
"""

    def _get_default_template(
        self,
        project_name: str,
        audit_target: str,
        audit_period: str,
        evidence_data: Optional[Dict],
        issues: Optional[List[Dict]],
    ) -> str:
        """默认报告模板"""
        return f"""
{project_name}
审计报告

审计项目：{project_name}
被审计单位：{audit_target}
审计期间：{audit_period}

（审计报告内容待生成）
"""


audit_report_generator = AuditReportGenerator()
