import datetime
from typing import Any, Dict

from app.services.document.base import DocumentGenerator


class NotificationMixin(DocumentGenerator):
    """Document generation mixin: notification-type documents."""

    def generate_audit_notification(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计通知书")

        if "document_number" in data:
            self.add_paragraph(f"文号：{data['document_number']}", indent=False)

        self.add_paragraph(f"{data.get('audit_object', '被审计单位')}：")

        self.add_paragraph(
            f"根据《中华人民共和国审计法》规定，我单位决定对你单位进行审计。现将有关事项通知如下："
        )

        self.add_heading("一、审计范围和内容", level=2)
        self.add_paragraph(f"审计范围：{data.get('audit_scope', '未知')}")
        self.add_paragraph(f"审计内容：{data.get('audit_content', '未知')}")

        self.add_heading("二、审计时间", level=2)
        self.add_paragraph(
            f"自{data.get('start_date', '未知')}起，预计需要{data.get('duration', '未知')}个工作日。"
        )

        self.add_heading("三、审计组成员", level=2)
        team_members = data.get("team_members", [])
        for i, member in enumerate(team_members, 1):
            self.add_paragraph(f"{i}. {member}")

        self.add_heading("四、要求", level=2)
        self.add_paragraph("1. 请提供相关资料和必要的工作条件。")
        self.add_paragraph("2. 请及时提供真实、完整的财务会计资料。")
        self.add_paragraph("3. 请安排相关人员配合审计工作。")

        # 落款
        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计单位')}", indent=False)
        self.add_paragraph(
            f"{data.get('date', datetime.datetime.now().strftime('%Y年%m月%d日'))}", indent=False
        )

        self.add_footer()
        return self.save(output_path)

    def generate_economic_responsibility_notification(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计通知书")

        if "committee_office" in data:
            self.add_paragraph(data["committee_office"], indent=False)

        if "document_number" in data:
            self.add_paragraph(f"*审（委）办经责通〔20**〕**号", indent=False)

        leader_position = data.get("leader_position", "被审计领导干部所在单位及职务")
        leader_name = data.get("leader_name", "同志")
        self.add_heading(f"关于开展（{leader_position}）\n{leader_name}经济责任审计的通知", level=2)

        self.add_paragraph(
            f"{data.get('leader_name', '同志')}并{data.get('unit_name', '被审计领导干部所在单位')}："
        )

        self.add_paragraph(
            "根据《中华人民共和国审计法》第五十八条和中共中央办公厅、国务院办公厅《党政主要领导干部和国有企事业单位主要领导人员经济责任审计规定》，经***审计委员会批准，***审计委员会办公室、***（审计机关全称）派出审计组，自20**年**月**日起，对***同志开展经济责任审计，重大事项将追溯到相关年度或延伸审计有关单位。请予以配合，并提供有关资料（包括电子数据资料）和必要的工作条件。***同志及***（被审计领导干部所在单位）应当对所提供资料的及时性、真实性和完整性负责，并作出书面承诺。"
        )

        self.add_heading("审计组", level=2)
        self.add_paragraph(
            "审计组由***（审计项目实施单位）人员组成，审计组组长由***担任，副组长由***担任，成员包括***（现场负责人）、***（主审）、***、***、*** 。"
        )

        self.add_heading("附件", level=2)
        self.add_paragraph("*********")

        self.add_paragraph("")
        self.add_paragraph(
            f"（**审计委员会办公室署名及印章）  （审计机关署名及印章）", indent=False
        )
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_natural_resources_notification(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计通知书")

        if "committee_office" in data:
            self.add_paragraph(data["committee_office"], indent=False)

        if "document_number" in data:
            self.add_paragraph(f"*审（委）办资环通〔20**〕**号", indent=False)

        leader_position = data.get("leader_position", "被审计领导干部所在单位及职务")
        leader_name = data.get("leader_name", "同志")
        self.add_heading(
            f"关于开展（{leader_position}）\n{leader_name}自然资源资产离任（任中）审计的通知",
            level=2,
        )

        self.add_paragraph(
            f"{data.get('leader_name', '同志')}并{data.get('unit_name', '被审计领导干部所在单位')}："
        )

        self.add_paragraph(
            "根据《中华人民共和国审计法》第五十八条和中共中央办公厅、国务院办公厅《领导干部自然资源资产离任审计规定（试行）》，经***审计委员会批准，***审计委员会办公室、***（审计机关全称）派出审计组，自20**年**月**日起，对***同志开展自然资源资产离任（任中）审计，重大事项将追溯到相关年度或延伸审计有关单位。请予以配合，并提供有关资料（包括电子数据资料）和必要的工作条件。***同志及***（被审计领导干部所在单位）应当对所提供资料的及时性、真实性和完整性负责，并作出书面承诺。"
        )

        self.add_heading("审计组", level=2)
        self.add_paragraph(
            "审计组由***（审计项目实施单位）人员组成，审计组组长由***担任，副组长由***担任，成员包括***（现场负责人）、***（主审）、***、***、*** 。"
        )

        self.add_heading("附件", level=2)
        self.add_paragraph("*********")

        self.add_paragraph("")
        self.add_paragraph(
            f"（**审计委员会办公室署名及印章）  （审计机关署名及印章）", indent=False
        )
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_special_survey_notification(self, data: Dict[str, Any], output_path: str):
        self.add_title("专项审计调查通知书")

        if "document_number" in data:
            self.add_paragraph(f"*审**调〔20**〕**号", indent=False)

        self.add_paragraph(f"{data.get('audit_unit', '审计机关全称')}")

        project_name = data.get("project_name", "项目名称")
        self.add_heading(f"关于对{project_name}进行\n专项审计调查的通知", level=2)

        self.add_paragraph(f"{data.get('unit_name', '主送单位')}：")

        self.add_paragraph(
            "根据《中华人民共和国审计法》第二十九条的规定，我署（厅、局、办）派出专项审计调查组，自20**年**月**日起，对你单位***进行专项审计调查，必要时将追溯到相关年度或者延伸调查有关单位。请予以配合，并提供有关资料（包括电子数据资料）和必要的工作条件。你单位负责人应当对本单位提供资料的及时性、真实性和完整性负责，并作出书面承诺。"
        )

        self.add_heading("专项审计调查组", level=2)
        self.add_paragraph(
            "专项审计调查组由***（审计项目实施单位）人员组成，组长由***担任，副组长由***担任，成员包括***（现场负责人）、***（主审）、***、***、*** 。"
        )

        self.add_heading("附件", level=2)
        self.add_paragraph("*********")

        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计机关署名及印章')}", indent=False)
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_account_query_notice(self, data: Dict[str, Any], output_path: str):
        self.add_title("协助查询单位账户通知书")

        if "document_number" in data:
            self.add_paragraph(f"*审*查〔****〕*号", indent=False)

        self.add_paragraph(f"签发人：", indent=False)
        self.add_paragraph("")
        self.add_paragraph("_______________：")

        self.add_paragraph(
            "我署（厅、局、办）在对***（被审计单位）进行审计过程中，发现***（单位）在你***设有***账户。现根据《中华人民共和国审计法》第三十七条的规定，由我署（厅、局、办）（或者委托****）对该账户进行查询，请予协助、配合，并提供有关资料。"
        )

        self.add_heading("账户信息", level=2)
        info_table = [
            ["账户名称", data.get("account_name", "_______________")],
            ["开户金融机构名称", data.get("bank_name", "_______________")],
            ["账号", data.get("account_number", "_______________")],
            ["查询内容", data.get("query_content", "_______________")],
            ["查询人", data.get("query_person", "_______________")],
        ]
        self.add_table(info_table, ["项目", "内容"])

        self.add_paragraph("")
        self.add_paragraph(
            "执行查询任务时，应当由两名以上审计人员参加，并同时出示协助查询通知书、审计人员的工作证件和审计通知书复印件。三件缺一，此件无效。"
        )

        self.add_paragraph(
            "以上协助查询事项，请你单位及有关工作人员依法严格保密。否则，将依法提请相关部门追究法律责任。"
        )

        self.add_paragraph("")
        self.add_paragraph("金融机构盖章或者主管人员签名确认：", indent=False)
        self.add_paragraph("                                     *年*月*日", indent=False)

        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计机关署名及印章')}", indent=False)
        self.add_paragraph(f"{data.get('date', '*年*月*日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_deposit_query_notice(self, data: Dict[str, Any], output_path: str):
        self.add_title("协助查询单位、个人存款通知书")

        if "document_number" in data:
            self.add_paragraph(f"*审*查〔****〕*号", indent=False)

        self.add_paragraph(f"签发人：", indent=False)
        self.add_paragraph("")
        self.add_paragraph("_______________：")

        self.add_paragraph(
            "我署（厅、局、办）在对***（被审计单位）进行审计过程中，根据相关证据，认定***（单位）违反国家规定将公款转入***（单位、个人）账户。现根据《中华人民共和国审计法》第三十七条的规定，由我署（厅、局、办）（或者委托****）对与审计事项相关的存款进行查询，请予协助、配合，并提供有关资料。"
        )

        self.add_heading("账户信息", level=2)
        info_table = [
            ["账户名称或者存款人姓名", data.get("account_name", "_______________")],
            ["开户金融机构名称", data.get("bank_name", "_______________")],
            ["账号或者存款人身份证件号码", data.get("account_number", "_______________")],
            ["查询内容", data.get("query_content", "_______________")],
            ["查询人", data.get("query_person", "_______________")],
        ]
        self.add_table(info_table, ["项目", "内容"])

        self.add_paragraph("")
        self.add_paragraph(
            "执行查询任务时，应当由两名以上审计人员参加，并同时出示协助查询通知书、审计人员的工作证件和审计通知书复印件。三件缺一，此件无效。"
        )

        self.add_paragraph(
            "以上协助查询事项，请你单位及有关工作人员依法严格保密。否则，将依法提请相关部门追究法律责任。"
        )

        self.add_paragraph("")
        self.add_paragraph("金融机构盖章或者主管人员签名确认：", indent=False)
        self.add_paragraph("                                     *年*月*日", indent=False)

        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计机关署名及印章')}", indent=False)
        self.add_paragraph(f"{data.get('date', '*年*月*日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_seal_notice(self, data: Dict[str, Any], output_path: str):
        self.add_title("封存通知书")

        if "document_number" in data:
            self.add_paragraph(f"*审*封〔****〕*号", indent=False)

        self.add_paragraph(f"签发人：", indent=False)
        self.add_paragraph("")
        self.add_paragraph("_______________：")

        self.add_paragraph(
            f"根据《中华人民共和国审计法》第三十八条的规定，我署（厅、局、办）决定自{data.get('start_date', '20**年**月**日')}至{data.get('end_date', '20**年**月**日')}，对你单位的***（详见封存清单）予以封存。"
        )

        self.add_paragraph("")
        self.add_paragraph(
            "本通知自送达之日起生效。如果对本通知不服，可以在本通知送达之日起60日内，向******申请行政复议；或者在本通知送达之日起6个月内，向******提起行政诉讼。"
        )

        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计机关署名及印章')}", indent=False)
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)
