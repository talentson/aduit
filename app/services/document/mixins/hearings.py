from typing import Any, Dict

from app.services.document.base import DocumentGenerator


class HearingMixin(DocumentGenerator):
    """Document generation mixin: hearing-related documents."""

    def generate_hearing_notice(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计听证告知书")

        if "document_number" in data:
            self.add_paragraph(f"*审**听告〔20**〕**号", indent=False)

        self.add_paragraph(f"{data.get('unit_name', '_______________')}（或者***同志）：")

        self.add_paragraph(
            f"我署（厅、局、办）拟对{data.get('reason', '你单位（或者你）存在的违法行为')}作出审计处罚决定。根据《中华人民共和国行政处罚法》第六十三条规定，你（单位）有要求听证的权利。现将拟作出的审计处罚决定事项告知如下："
        )

        self.add_heading("拟作出的审计处罚决定", level=2)
        self.add_paragraph("1．************************************。")
        self.add_paragraph("2．************************************。")

        self.add_heading("听证告知", level=2)
        self.add_paragraph(
            f"根据《中华人民共和国行政处罚法》第六十四条规定，你（单位）可以在收到本告知书之日起5个工作日内，向我署（厅、局、办）提出书面听证申请。逾期不提出的，视为放弃听证权利。"
        )

        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计机关署名及印章')}", indent=False)
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_hearing_letter(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计听证会通知书")

        if "document_number" in data:
            self.add_paragraph(f"*审**听通〔20**〕**号", indent=False)

        self.add_paragraph(f"{data.get('party_name', '_______________')}：")

        self.add_paragraph(
            f"我署（厅、局、办）定于{data.get('hearing_date', '****年**月**日**时')}在{data.get('hearing_location', '_______________')}举行审计听证会。现将有关事宜通知如下："
        )

        self.add_heading("一、听证会内容", level=2)
        self.add_paragraph("关于***（案件名称）的审计听证会")

        self.add_heading("二、听证主持人", level=2)
        self.add_paragraph(f"***（姓名），工作单位及职务：***")

        self.add_heading("三、书记员", level=2)
        self.add_paragraph(f"***（姓名），工作单位及职务：***")

        self.add_heading("四、注意事项", level=2)
        self.add_paragraph("1．请准时出席听证会。")
        self.add_paragraph("2．如你（单位）委托代理人出席听证会，需提供委托代理书。")
        self.add_paragraph("3．请携带本人身份证件及有关证据材料。")
        self.add_paragraph("4．你有申请听证主持人、书记员回避的权利。")

        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计机关署名及印章')}", indent=False)
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)
