import datetime
from typing import Dict, List, Any, Optional

from app.core.logger import logger
from app.services.document_generator import AuditDocumentGenerator
from app.services.audit_forensics_manager import audit_forensics_manager
from app.services.unified_audit_analyzer import unified_analyzer


class AuditWorkingPaperGenerator:
    """审计工作底稿生成服务"""

    def __init__(self):
        self.document_generator = AuditDocumentGenerator()

    def generate_from_forensics(self, forensics_id: str, template: str = "standard") -> str:
        """从审计取证单生成工作底稿"""
        try:
            # 获取审计取证单
            forensics = audit_forensics_manager.get_forensics(forensics_id)
            if not forensics:
                raise ValueError("审计取证单不存在")

            # 构建工作底稿数据
            working_paper_data = self._build_working_paper_data(forensics)

            # 根据模板生成工作底稿
            output_path = f"working_paper_{forensics.forensics_number}.docx"
            if template == "standard":
                self._generate_standard_working_paper(working_paper_data, output_path)
            elif template == "detailed":
                self._generate_detailed_working_paper(working_paper_data, output_path)
            else:
                self._generate_standard_working_paper(working_paper_data, output_path)

            logger.info(f"从审计取证单生成工作底稿成功: {output_path}")
            return output_path
        except Exception as e:
            logger.error(f"从审计取证单生成工作底稿失败: {str(e)}")
            raise

    def generate_custom_working_paper(self, data: Dict[str, Any], output_path: str) -> str:
        """生成自定义工作底稿"""
        try:
            self._generate_standard_working_paper(data, output_path)
            logger.info(f"生成自定义工作底稿成功: {output_path}")
            return output_path
        except Exception as e:
            logger.error(f"生成自定义工作底稿失败: {str(e)}")
            raise

    def _build_working_paper_data(self, forensics: Any) -> Dict[str, Any]:
        """构建工作底稿数据"""
        # 分析取证单内容
        analysis_result = unified_analyzer.analyze(
            parsed_data={"documents": [{
                "text": f"项目: {forensics.project_name}\n目标: {forensics.audit_target}\n事项: {forensics.matters}\n" + 
                       "\n".join([f"证据: {item.description} - {item.content[:200]}" for item in forensics.evidence_items]) +
                       "\n".join([f"法规: {prov.regulation_name} 第{prov.article_number}条" for prov in forensics.legal_provisions])
            }]},
            project_name=forensics.project_name,
            audit_target=forensics.audit_target,
            audit_period=forensics.audit_period
        )

        # 提取审计发现
        findings = []
        for issue in analysis_result.get("issues", []):
            findings.append({
                "title": issue.category,
                "description": issue.description,
                "evidence": [e["matched_text"] for e in issue.evidence],
                "regulations": issue.regulations,
                "suggestion": issue.suggestion
            })

        # 构建工作底稿数据
        return {
            "project_name": forensics.project_name,
            "audit_object": forensics.audit_target,
            "audit_item": forensics.matters,
            "audit_time": forensics.forensics_date.strftime("%Y年%m月%d日"),
            "audit_period": forensics.audit_period,
            "auditor": forensics.auditor_signature or "未知",
            "reviewer": "",
            "review_time": "",
            "audit_process": self._generate_audit_process(forensics),
            "findings": [f["description"] for f in findings],
            "detailed_findings": findings,
            "conclusion": self._generate_conclusion(analysis_result),
            "attachments": [item.source_file for item in forensics.evidence_items],
            "forensics_number": forensics.forensics_number,
            "evidence_items": [{
                "description": item.description,
                "content": item.content,
                "source": item.source_file
            } for item in forensics.evidence_items],
            "legal_provisions": [{
                "regulation_name": prov.regulation_name,
                "article_number": prov.article_number,
                "application_reason": prov.application_reason
            } for prov in forensics.legal_provisions]
        }

    def _generate_audit_process(self, forensics: Any) -> str:
        """生成审计过程描述"""
        process = f"1. 收集审计证据：通过对{forensics.audit_target}的相关资料进行审查，收集了{len(forensics.evidence_items)}项审计证据。\n"
        process += f"2. 分析审计证据：对收集的证据进行系统分析，识别潜在的审计问题。\n"
        process += f"3. 形成审计结论：根据分析结果，形成相应的审计结论。\n"
        process += f"4. 生成审计取证单：基于分析结果，生成了审计取证单（编号：{forensics.forensics_number}）。\n"
        process += "5. 编制审计工作底稿：根据审计取证单和分析结果，编制本工作底稿。"
        return process

    def _generate_conclusion(self, analysis_result: Dict[str, Any]) -> str:
        """生成审计结论"""
        issues = analysis_result.get("issues", [])
        if not issues:
            return "未发现明显的审计问题。"

        conclusion = f"本次审计共发现{len(issues)}个问题，其中：\n"
        severity_count = {}
        for issue in issues:
            severity = issue.severity
            severity_count[severity] = severity_count.get(severity, 0) + 1

        for severity, count in severity_count.items():
            conclusion += f"{severity}问题{count}个；\n"

        conclusion += "\n建议被审计单位针对上述问题进行整改，并加强内部控制。"
        return conclusion

    def _generate_standard_working_paper(self, data: Dict[str, Any], output_path: str):
        """生成标准审计工作底稿"""
        self.document_generator.add_title("审计工作底稿")

        # 基本信息
        info_table = [
            ["审计项目", data.get("project_name", "未知")],
            ["被审计单位", data.get("audit_object", "未知")],
            ["审计事项", data.get("audit_item", "未知")],
            ["审计期间", data.get("audit_period", "未知")],
            ["审计人员", data.get("auditor", "未知")],
            ["审计时间", data.get("audit_time", datetime.datetime.now().strftime("%Y年%m月%d日"))],
            ["复核人员", data.get("reviewer", "")],
            ["复核时间", data.get("review_time", "")],
            ["取证单编号", data.get("forensics_number", "")]
        ]
        self.document_generator.add_table(info_table, ["项目", "内容"])

        self.document_generator.add_heading("一、审计过程", level=2)
        self.document_generator.add_paragraph(data.get("audit_process", "无"))

        self.document_generator.add_heading("二、审计发现", level=2)
        detailed_findings = data.get("detailed_findings", [])
        if detailed_findings:
            for i, finding in enumerate(detailed_findings, 1):
                self.document_generator.add_heading(f"{i}. {finding.get('title', '问题')}", level=3)
                self.document_generator.add_paragraph(f"问题描述：{finding.get('description', '无')}")
                if finding.get('evidence'):
                    self.document_generator.add_paragraph("相关证据：")
                    for j, evidence in enumerate(finding['evidence'], 1):
                        self.document_generator.add_paragraph(f"{j}. {evidence}")
                if finding.get('regulations'):
                    self.document_generator.add_paragraph("相关法规：")
                    for regulation in finding['regulations']:
                        self.document_generator.add_paragraph(f"- {regulation}")
                if finding.get('suggestion'):
                    self.document_generator.add_paragraph(f"整改建议：{finding['suggestion']}")
        else:
            findings = data.get("findings", [])
            for i, finding in enumerate(findings, 1):
                self.document_generator.add_paragraph(f"{i}. {finding}")

        self.document_generator.add_heading("三、审计证据", level=2)
        evidence_items = data.get("evidence_items", [])
        if evidence_items:
            for i, item in enumerate(evidence_items, 1):
                self.document_generator.add_heading(f"{i}. {item.get('description', '证据')}", level=3)
                self.document_generator.add_paragraph(f"内容：{item.get('content', '无')}")
                self.document_generator.add_paragraph(f"来源：{item.get('source', '未知')}")
        else:
            self.document_generator.add_paragraph("无")

        self.document_generator.add_heading("四、法规定性", level=2)
        legal_provisions = data.get("legal_provisions", [])
        if legal_provisions:
            for i, provision in enumerate(legal_provisions, 1):
                self.document_generator.add_paragraph(f"{i}. {provision.get('application_reason', '无')}")
        else:
            self.document_generator.add_paragraph("无")

        self.document_generator.add_heading("五、审计结论", level=2)
        self.document_generator.add_paragraph(data.get("conclusion", "无"))

        self.document_generator.add_heading("六、附件", level=2)
        attachments = data.get("attachments", [])
        if attachments:
            for i, attachment in enumerate(attachments, 1):
                self.document_generator.add_paragraph(f"{i}. {attachment}")
        else:
            self.document_generator.add_paragraph("无")

        # 签字部分
        self.document_generator.add_paragraph("")
        self.document_generator.add_paragraph("审计人员（签字）：____________________", indent=False)
        self.document_generator.add_paragraph("日期：____________________", indent=False)
        self.document_generator.add_paragraph("")
        self.document_generator.add_paragraph("复核人员（签字）：____________________", indent=False)
        self.document_generator.add_paragraph("日期：____________________", indent=False)

        self.document_generator.add_footer()
        self.document_generator.save(output_path)

    def _generate_detailed_working_paper(self, data: Dict[str, Any], output_path: str):
        """生成详细审计工作底稿"""
        self.document_generator.add_title("审计工作底稿（详细版）")

        # 基本信息
        info_table = [
            ["审计项目", data.get("project_name", "未知")],
            ["被审计单位", data.get("audit_object", "未知")],
            ["审计事项", data.get("audit_item", "未知")],
            ["审计期间", data.get("audit_period", "未知")],
            ["审计人员", data.get("auditor", "未知")],
            ["审计时间", data.get("audit_time", datetime.datetime.now().strftime("%Y年%m月%d日"))],
            ["复核人员", data.get("reviewer", "")],
            ["复核时间", data.get("review_time", "")],
            ["取证单编号", data.get("forensics_number", "")],
            ["审计方法", "资料审查、数据分析、现场核实"]
        ]
        self.document_generator.add_table(info_table, ["项目", "内容"])

        self.document_generator.add_heading("一、审计目标", level=2)
        self.document_generator.add_paragraph(f"对{data.get('audit_object', '被审计单位')}的{data.get('audit_item', '审计事项')}进行审计，验证其合规性和真实性。")

        self.document_generator.add_heading("二、审计范围", level=2)
        self.document_generator.add_paragraph(f"时间范围：{data.get('audit_period', '未知')}")
        self.document_generator.add_paragraph(f"空间范围：{data.get('audit_object', '被审计单位')}本级及相关下属单位")

        self.document_generator.add_heading("三、审计过程", level=2)
        self.document_generator.add_paragraph(data.get("audit_process", "无"))

        self.document_generator.add_heading("四、审计发现", level=2)
        detailed_findings = data.get("detailed_findings", [])
        if detailed_findings:
            for i, finding in enumerate(detailed_findings, 1):
                self.document_generator.add_heading(f"{i}. {finding.get('title', '问题')}", level=3)
                self.document_generator.add_paragraph(f"问题描述：{finding.get('description', '无')}")
                if finding.get('evidence'):
                    self.document_generator.add_heading(f"{i}.1 相关证据", level=4)
                    for j, evidence in enumerate(finding['evidence'], 1):
                        self.document_generator.add_paragraph(f"{j}. {evidence}")
                if finding.get('regulations'):
                    self.document_generator.add_heading(f"{i}.2 相关法规", level=4)
                    for regulation in finding['regulations']:
                        self.document_generator.add_paragraph(f"- {regulation}")
                if finding.get('suggestion'):
                    self.document_generator.add_heading(f"{i}.3 整改建议", level=4)
                    self.document_generator.add_paragraph(finding['suggestion'])
        else:
            findings = data.get("findings", [])
            for i, finding in enumerate(findings, 1):
                self.document_generator.add_paragraph(f"{i}. {finding}")

        self.document_generator.add_heading("五、审计证据详情", level=2)
        evidence_items = data.get("evidence_items", [])
        if evidence_items:
            for i, item in enumerate(evidence_items, 1):
                self.document_generator.add_heading(f"{i}. {item.get('description', '证据')}", level=3)
                self.document_generator.add_paragraph(f"内容摘要：{item.get('content', '无')[:200]}...")
                self.document_generator.add_paragraph(f"来源文件：{item.get('source', '未知')}")
                self.document_generator.add_paragraph(f"证据类型：{self._get_evidence_type(item.get('description', ''))}")
        else:
            self.document_generator.add_paragraph("无")

        self.document_generator.add_heading("六、法规定性分析", level=2)
        legal_provisions = data.get("legal_provisions", [])
        if legal_provisions:
            for i, provision in enumerate(legal_provisions, 1):
                self.document_generator.add_heading(f"{i}. {provision.get('regulation_name', '法规')}", level=3)
                self.document_generator.add_paragraph(f"条款：第{provision.get('article_number', '未知')}条")
                self.document_generator.add_paragraph(f"适用理由：{provision.get('application_reason', '无')}")
        else:
            self.document_generator.add_paragraph("无")

        self.document_generator.add_heading("七、审计结论", level=2)
        self.document_generator.add_paragraph(data.get("conclusion", "无"))

        self.document_generator.add_heading("八、整改要求", level=2)
        self.document_generator.add_paragraph("1. 针对审计发现的问题，制定切实可行的整改方案。")
        self.document_generator.add_paragraph("2. 在规定时间内完成整改，并提交整改报告。")
        self.document_generator.add_paragraph("3. 建立健全内部控制制度，防止类似问题再次发生。")

        self.document_generator.add_heading("九、附件", level=2)
        attachments = data.get("attachments", [])
        if attachments:
            for i, attachment in enumerate(attachments, 1):
                self.document_generator.add_paragraph(f"{i}. {attachment}")
        else:
            self.document_generator.add_paragraph("无")

        # 签字部分
        self.document_generator.add_paragraph("")
        self.document_generator.add_paragraph("审计人员（签字）：____________________", indent=False)
        self.document_generator.add_paragraph("日期：____________________", indent=False)
        self.document_generator.add_paragraph("")
        self.document_generator.add_paragraph("复核人员（签字）：____________________", indent=False)
        self.document_generator.add_paragraph("日期：____________________", indent=False)
        self.document_generator.add_paragraph("")
        self.document_generator.add_paragraph("部门负责人（签字）：____________________", indent=False)
        self.document_generator.add_paragraph("日期：____________________", indent=False)

        self.document_generator.add_footer()
        self.document_generator.save(output_path)

    def _get_evidence_type(self, description: str) -> str:
        """根据证据描述判断证据类型"""
        if "财务" in description:
            return "财务证据"
        elif "合同" in description:
            return "合同证据"
        elif "交易" in description:
            return "交易证据"
        elif "事件" in description:
            return "事件证据"
        else:
            return "其他证据"

    def get_working_paper_templates(self) -> List[Dict[str, str]]:
        """获取工作底稿模板列表"""
        return [
            {"id": "standard", "name": "标准工作底稿", "description": "适用于一般审计项目的标准工作底稿"},
            {"id": "detailed", "name": "详细工作底稿", "description": "适用于复杂审计项目的详细工作底稿"}
        ]


# 全局实例
audit_working_paper_generator = AuditWorkingPaperGenerator()
