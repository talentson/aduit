from typing import Any, Dict

from app.services.document.base import DocumentGenerator


class DecisionsOpinionsMixin(DocumentGenerator):
    """Document generation mixin: decision and opinion-type documents."""

    def generate_audit_decision(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计决定书")

        if "document_number" in data:
            self.add_paragraph(f"文号：{data['document_number']}", indent=False)

        self.add_paragraph(f"{data.get('audit_object', '被审计单位')}：")

        self.add_paragraph(
            f"根据《中华人民共和国审计法》的规定，我单位对你单位进行了审计，现作出如下审计决定："
        )

        self.add_heading("一、审计发现的问题", level=2)
        issues = data.get("issues", [])
        for i, issue in enumerate(issues, 1):
            self.add_paragraph(f"{i}. {issue.get('description', '无')}")

        self.add_heading("二、审计处理决定", level=2)
        decisions = data.get("decisions", [])
        for i, decision in enumerate(decisions, 1):
            self.add_paragraph(f"{i}. {decision}")

        self.add_heading("三、执行要求", level=2)
        self.add_paragraph("1. 你单位应当自收到本决定之日起30日内执行完毕，并将执行结果书面报告我单位。")
        self.add_paragraph("2. 如对本决定不服，可以在收到本决定之日起60日内，向本级人民政府或者上一级审计机关申请复议。")

        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计单位')}", indent=False)
        self.add_paragraph(
            f"{data.get('date', '')}", indent=False
        )

        self.add_footer()
        return self.save(output_path)

    def generate_audit_transfer(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计移送处理书")

        if "document_number" in data:
            self.add_paragraph(f"文号：{data['document_number']}", indent=False)

        self.add_paragraph(f"{data.get('transfer_to', '移送单位')}：")

        self.add_paragraph(
            f"根据《中华人民共和国审计法》的规定，我单位在对{data.get('audit_object', '被审计单位')}进行审计时，发现以下问题需要移送你单位处理："
        )

        self.add_heading("一、移送事项", level=2)
        transfer_items = data.get("transfer_items", [])
        for i, item in enumerate(transfer_items, 1):
            self.add_heading(f"{i}. {item.get('title', '事项')}", level=3)
            self.add_paragraph(f"问题描述：{item.get('description', '无')}")
            self.add_paragraph(f"相关证据：{item.get('evidence', '无')}")

        self.add_heading("二、移送依据", level=2)
        self.add_paragraph(data.get("transfer_basis", "根据相关法律法规的规定"))

        self.add_heading("三、附件", level=2)
        attachments = data.get("attachments", [])
        for i, attachment in enumerate(attachments, 1):
            self.add_paragraph(f"{i}. {attachment}")

        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计单位')}", indent=False)
        self.add_paragraph(
            f"{data.get('date', '')}", indent=False
        )

        self.add_footer()
        return self.save(output_path)

    def generate_punishment_decision(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计处罚决定书")

        if "document_number" in data:
            self.add_paragraph(f"*审**罚〔20**〕**号", indent=False)

        self.add_paragraph(f"{data.get('unit_name', '_______________')}：")

        self.add_paragraph(
            f"根据《中华人民共和国审计法》第**条的规定，我署（厅、局、办）对你单位****进行了审计。现查明你单位存在以下违法（违规）行为："
        )

        self.add_heading("违法（违规）事实", level=2)
        self.add_paragraph("1．************************************。")
        self.add_paragraph("2．************************************。")

        self.add_heading("处罚依据及决定", level=2)
        self.add_paragraph(
            "根据《中华人民共和国审计法》第**条的规定，我署（厅、局、办）决定对你单位作出如下处罚："
        )
        self.add_paragraph("1．************************************。")
        self.add_paragraph("2．************************************。")

        self.add_heading("执行期限", level=2)
        self.add_paragraph(
            "你单位应当自收到本决定之日起**日内将罚款缴入****（指定银行账户），并将缴款凭证复印件送交我署（厅、局、办）。"
        )

        self.add_heading("权利告知", level=2)
        self.add_paragraph(
            "如对本决定不服，可以在收到本决定之日起60日内，向******申请行政复议；或者在本决定送达之日起6个月内，向******提起行政诉讼。逾期不申请复议或不提起诉讼又不履行本决定的，我署（厅、局、办）将依法申请人民法院强制执行。"
        )

        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计机关署名及印章')}", indent=False)
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_report_opinion_request(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计报告征求意见书")

        if "document_number" in data:
            self.add_paragraph(f"*审**意〔20**〕**号", indent=False)

        self.add_paragraph(f"{data.get('unit_name', '_______________')}：")

        self.add_paragraph(
            f"根据《中华人民共和国审计法》第**条的规定，我署（厅、局、办）派出审计组，自****年**月**日至****年**月**日，对你单位****进行了审计。现将审计组的审计报告（征求意见稿）印送你单位征求意见。请在{data.get('deadline', '****年**月**日')}前将书面意见反馈审计组，逾期未反馈的视为无异议。"
        )

        self.add_paragraph("")
        self.add_paragraph("附件：审计报告（征求意见稿）")
        self.add_paragraph("")

        self.add_footer()
        return self.save(output_path)

    def generate_economic_opinion_request(self, data: Dict[str, Any], output_path: str):
        self.add_title("经济责任审计报告（意见）征求意见书")

        if "committee_office" in data:
            self.add_paragraph(data["committee_office"], indent=False)

        if "document_number" in data:
            self.add_paragraph(f"*审（委）办经责意〔20**〕**号", indent=False)

        self.add_paragraph(
            f"{data.get('leader_name', '_______________')}同志并{data.get('unit_name', '_______________')}："
        )

        self.add_paragraph(
            f"根据《中华人民共和国审计法》第五十八条和中共中央办公厅、国务院办公厅《党政主要领导干部和国有企事业单位主要领导人员经济责任审计规定》，我办（局）派出审计组，对你同志任职期间经济责任履行情况进行了审计。现将审计组的经济责任审计报告（征求意见稿）印送你们征求意见。请在{data.get('deadline', '****年**月**日')}前将书面意见反馈审计组，逾期未反馈的视为无异议。"
        )

        self.add_paragraph("")
        self.add_paragraph("附件：经济责任审计报告（征求意见稿）")
        self.add_paragraph("")
        self.add_paragraph(f"（**审计委员会办公室署名及印章）", indent=False)
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)
