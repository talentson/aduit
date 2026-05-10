from typing import Any, Dict

from app.services.document.base import DocumentGenerator


class ListsRecordsMixin(DocumentGenerator):
    """Document generation mixin: list and record-type documents."""

    def generate_task_list(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计任务清单")

        self.add_paragraph(f"项目名称：{data.get('project_name', '_______________')}")
        self.add_paragraph(f"审计组：{data.get('audit_team', '_______________')}")

        self.add_paragraph("")
        self.add_paragraph(
            "说明：审计人员应当对相关审计事项的完成情况进行确认，对未按要求完成的审计事项作出书面说明。"
        )

        headers = ["序号", "审计事项", "完成情况", "未完成原因", "备注"]
        task_data = [["1", "", "", "", ""], ["2", "", "", "", ""], ["3", "", "", "", ""]]
        self.add_table(task_data, headers)

        self.add_paragraph("")
        self.add_paragraph(f"审计组组长（签字）：", indent=False)
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_external_investigation_log(self, data: Dict[str, Any], output_path: str):
        self.add_title("外部调查台账")

        self.add_paragraph(f"项目名称：{data.get('project_name', '_______________')}")
        self.add_paragraph(f"审计组：{data.get('audit_team', '_______________')}")

        self.add_paragraph("")

        headers = ["序号", "调查事项", "调查对象", "调查时间", "调查方式", "调查结果", "备注"]
        log_data = [
            ["1", "", "", "", "", "", ""],
            ["2", "", "", "", "", "", ""],
            ["3", "", "", "", "", "", ""],
        ]
        self.add_table(log_data, headers)

        self.add_paragraph("")
        self.add_paragraph(f"审计组组长（签字）：", indent=False)
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_issue_list(self, data: Dict[str, Any], output_path: str):
        self.add_title("未在审计报告中反映的问题清单")

        self.add_paragraph(f"项目名称：{data.get('project_name', '_______________')}")
        self.add_paragraph(f"审计组：{data.get('audit_team', '_______________')}")

        self.add_paragraph("")

        headers = ["序号", "问题描述", "涉及金额", "定性依据", "未反映原因", "备注"]
        issue_data = [
            ["1", "", "", "", "", ""],
            ["2", "", "", "", "", ""],
            ["3", "", "", "", "", ""],
        ]
        self.add_table(issue_data, headers)

        self.add_footer()
        return self.save(output_path)

    def generate_audit_issue_list(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计发现问题情况表")

        self.add_paragraph(f"被审计单位：{data.get('audit_object', '_______________')}")
        self.add_paragraph(f"审计项目：{data.get('project_name', '_______________')}")
        self.add_paragraph(f"审计期间：{data.get('audit_period', '_______________')}")

        self.add_paragraph("")

        issues = data.get("issues", [])

        if not issues:
            self.add_paragraph("本次审计未发现需要整改的问题。")
            self.add_footer()
            return self.save(output_path)

        self.add_heading(f"共发现 {len(issues)} 个问题", level=2)

        for idx, issue in enumerate(issues, 1):
            self.add_heading(f"问题{idx}：{issue.get('title', '')}", level=3)

            info_items = [
                ["问题类别", issue.get("category", "")],
                ["严重程度", issue.get("severity", "")],
                ["涉及金额", f"{issue.get('amount', '')} 万元" if issue.get("amount") else ""],
            ]
            self.add_table(info_items, ["项目", "内容"])

            self.add_paragraph(f"问题描述：{issue.get('description', '')}")

            if issue.get("evidence"):
                self.add_paragraph(f"审计证据：{issue.get('evidence', '')}")

            if issue.get("regulation"):
                self.add_paragraph(f"定性依据：{issue.get('regulation', '')}")

            rect_type = issue.get("rectification_type", "")
            if not rect_type:
                severity = issue.get("severity", "")
                if severity == "重大":
                    rect_type = "立行立改"
                elif severity == "重要":
                    rect_type = "分阶段整改"
                else:
                    rect_type = "持续整改"

            self.add_paragraph(f"整改类型：{rect_type}")
            self.add_paragraph(f"整改要求：{issue.get('suggestion', '')}")
            self.add_paragraph(f"整改时限：{issue.get('deadline', '')}")

            if issue.get("responsibility"):
                self.add_paragraph(f"责任界定：{issue.get('responsibility', '')}")

            self.add_paragraph("")

        summary = data.get("summary", "")
        if summary:
            self.add_heading("问题汇总", level=2)
            self.add_paragraph(summary)

        self.add_footer()
        return self.save(output_path)

    def generate_economic_issue_list(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计发现问题情况表（经济责任审计）")

        self.add_paragraph(f"被审计单位：{data.get('audit_object', '_______________')}")
        self.add_paragraph(f"被审计领导干部：{data.get('leader_name', '_______________')}")
        self.add_paragraph(f"审计项目：{data.get('project_name', '_______________')}")
        self.add_paragraph(f"审计期间：{data.get('audit_period', '_______________')}")

        self.add_paragraph("")

        issues = data.get("issues", [])

        if not issues:
            self.add_paragraph("本次审计未发现需要整改的问题。")
            self.add_footer()
            return self.save(output_path)

        self.add_heading(f"共发现 {len(issues)} 个问题", level=2)

        for idx, issue in enumerate(issues, 1):
            self.add_heading(f"问题{idx}：{issue.get('title', '')}", level=3)

            info_items = [
                ["问题类别", issue.get("category", "")],
                ["严重程度", issue.get("severity", "")],
                ["涉及金额", f"{issue.get('amount', '')} 万元" if issue.get("amount") else ""],
            ]
            self.add_table(info_items, ["项目", "内容"])

            self.add_paragraph(f"问题描述：{issue.get('description', '')}")

            if issue.get("regulation"):
                self.add_paragraph(f"定性依据：{issue.get('regulation', '')}")

            if issue.get("responsibility"):
                self.add_paragraph(f"责任界定：{issue.get('responsibility', '')}")

            rect_type = issue.get("rectification_type", "")
            if not rect_type:
                severity = issue.get("severity", "")
                if severity == "重大":
                    rect_type = "立行立改"
                elif severity == "重要":
                    rect_type = "分阶段整改"
                else:
                    rect_type = "持续整改"

            self.add_paragraph(f"整改类型：{rect_type}")
            self.add_paragraph(f"整改要求：{issue.get('suggestion', '')}")
            self.add_paragraph(f"整改时限：{issue.get('deadline', '')}")

            self.add_paragraph("")

        self.add_footer()
        return self.save(output_path)

    def generate_commitment_letter(self, data: Dict[str, Any], output_path: str):
        self.add_title("被审计单位承诺书")

        self.add_paragraph(
            f"根据《中华人民共和国审计法》第三十四条和《中华人民共和国审计法实施条例》第二十八条的规定，在审计期间，我单位愿意给予积极配合，按照审计组的要求，及时提供审计所需财务、会计资料以及与财政收支、财务收支有关的业务、管理等资料，包括电子数据和有关文档，并保证提供资料的及时性、真实性和完整性。"
        )

        self.add_paragraph("")
        self.add_paragraph("")
        self.add_paragraph("单位负责人（签字）：", indent=False)
        self.add_paragraph("")
        self.add_paragraph("单位（盖章）：", indent=False)
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_hearing_record(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计听证笔录")

        self.add_heading("案由", level=2)
        self.add_paragraph(f"{data.get('case_reason', '_______________')}")

        self.add_heading("听证时间", level=2)
        self.add_paragraph(f"{data.get('hearing_date', '****年**月**日')}")

        self.add_heading("听证地点", level=2)
        self.add_paragraph(f"{data.get('hearing_location', '_______________')}")

        self.add_heading("听证主持人", level=2)
        self.add_paragraph(
            f"{data.get('host_name', '_______________')}，工作单位及职务：{data.get('host_unit', '_______________')}"
        )

        self.add_heading("书记员", level=2)
        self.add_paragraph(
            f"{data.get('clerk_name', '_______________')}，工作单位及职务：{data.get('clerk_unit', '_______________')}"
        )

        self.add_heading("当事人", level=2)
        self.add_paragraph(
            f"{data.get('party_name', '_______________')}，工作单位及职务：{data.get('party_unit', '_______________')}"
        )

        self.add_heading("本案审计人员", level=2)
        self.add_paragraph(
            f"{data.get('auditor_name', '_______________')}，工作单位及职务：{data.get('auditor_unit', '_______________')}"
        )

        self.add_heading("听证记录", level=2)
        self.add_paragraph("（听证过程记录）")

        self.add_paragraph("")
        self.add_paragraph("当事人签名：***（以上笔录我看过，和我说的相符。）")

        self.add_footer()
        return self.save(output_path)

    def generate_interview_record(self, data: Dict[str, Any], output_path: str):
        self.add_title("调查谈话笔录")

        self.add_paragraph(f"{data.get('audit_unit', '审计机关全称')}")

        self.add_heading("谈话地点", level=2)
        self.add_paragraph(f"{data.get('interview_location', '_______________')}")

        self.add_heading("谈话时间", level=2)
        self.add_paragraph(f"{data.get('interview_time', '_______________')}")

        info_table = [
            ["谈 话 人（签名）", ""],
            ["记 录 人（签名）", ""],
            ["被谈话人（签名）", ""],
            ["身份证号", ""],
            ["性别", ""],
            ["政治面貌", ""],
            ["文化程度", ""],
            ["民族", ""],
            ["联系方式", ""],
            ["工作单位", ""],
            ["职务", ""],
        ]
        self.add_table(info_table, ["项目", "内容"])

        self.add_paragraph("")
        self.add_paragraph(
            f"根据《中华人民共和国审计法》第三十七条相关规定，现就****事项向你进行调查核实，请支持和配合审计机关工作，真实完整反映有关情况，并提供有关证明材料。故意隐瞒或者提供虚假情况和资料的，需依法承担相应法律责任。"
        )

        self.add_paragraph("")
        self.add_paragraph("问：")
        self.add_paragraph("")
        self.add_paragraph("答：")
        self.add_paragraph("")
        self.add_paragraph("……")

        self.add_paragraph("")
        self.add_paragraph("被谈话人签名：***（以上笔录我看过，和我说的相符。）")

        self.add_footer()
        return self.save(output_path)

    def generate_delivery_receipt(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计文书送达回证")

        self.add_paragraph(f"（{data.get('committee_office', '****审计委员会办公室')}）")
        self.add_paragraph(f"{data.get('audit_unit', '****审计机关全称')}")

        self.add_heading("送达文书名称和文号", level=2)
        self.add_paragraph(f"{data.get('document_name', '_______________')}")

        self.add_heading("送达机关", level=2)
        self.add_paragraph(f"{data.get('sending_unit', '_______________')}（盖章）")

        self.add_heading("送件人及送件时间", level=2)
        self.add_paragraph("（签名） ****年 **月 **日")

        self.add_heading("送达方式", level=2)
        self.add_paragraph(f"{data.get('delivery_method', '_______________')}")

        self.add_heading("受送达机关或者个人", level=2)
        self.add_paragraph("（签章） ****年 **月 **日")

        self.add_heading("收件人及收件时间", level=2)
        self.add_paragraph("（签名） ****年 **月 **日")

        self.add_heading("备注", level=2)
        self.add_paragraph(
            "直接送达或者委托送达的，请将本送达回证填写后交还送件人；邮寄送达的，请将本送达回证寄交***（写明送达机关名称），地址：***，邮编：***。"
        )

        self.add_footer()
        return self.save(output_path)
