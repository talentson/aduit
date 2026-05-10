import datetime
from typing import Any, Dict

from app.services.document.base import DocumentGenerator


class ReportMixin(DocumentGenerator):
    """Document generation mixin: report-type documents."""

    def generate_audit_report(self, report_data: Dict[str, Any], output_path: str):
        """生成符合《国家审计准则》的审计报告"""
        self.add_title(report_data.get("title", "审计报告"))

        if "subtitle" in report_data:
            self.add_subtitle(report_data["subtitle"])

        # 审计概况
        self.add_heading("一、审计概况", level=2)
        self.add_paragraph(f"审计时间：{report_data.get('audit_time', '未知')}")
        self.add_paragraph(f"审计对象：{report_data.get('audit_object', '未知')}")
        self.add_paragraph(f"审计范围：{report_data.get('audit_scope', '未知')}")
        self.add_paragraph(f"审计依据：《中华人民共和国审计法》及其实施条例、《国家审计准则》")

        # 审计发现
        self.add_heading("二、审计发现的主要问题", level=2)
        issues = report_data.get("issues", [])

        if not issues:
            self.add_paragraph("经审计，未发现重大违规问题。")
        else:
            for i, issue in enumerate(issues, 1):
                issue_name = issue.get("name", issue.get("title", "问题"))
                self.add_heading(f"{i}. {issue_name}", level=3)
                self.add_paragraph(f"问题描述：{issue.get('description', '无')}")
                self.add_paragraph(f"严重程度：{issue.get('severity', '一般')}")
                if issue.get('amount'):
                    self.add_paragraph(f"涉及金额：{issue.get('amount')}")
                if issue.get('category'):
                    self.add_paragraph(f"问题类别：{issue.get('category')}")

                if issue.get('regulation_basis'):
                    self.add_heading(f"{i}.1 定性依据", level=4)
                    for j, basis in enumerate(issue['regulation_basis'], 1):
                        self.add_paragraph(f"{j}. {basis}")

                if issue.get('handling_basis'):
                    self.add_heading(f"{i}.2 处理建议", level=4)
                    for j, handling in enumerate(issue['handling_basis'], 1):
                        self.add_paragraph(f"{j}. {handling}")

                if issue.get('legal_analysis'):
                    self.add_heading(f"{i}.3 法分析", level=4)
                    self.add_paragraph(issue['legal_analysis'])

        # 审计评价
        self.add_heading("三、审计评价", level=2)
        self.add_paragraph(report_data.get("conclusion", "无"))

        # 审计建议
        self.add_heading("四、审计建议", level=2)
        suggestions = report_data.get("suggestions", [])
        if suggestions:
            for i, suggestion in enumerate(suggestions, 1):
                self.add_paragraph(f"{i}. {suggestion}")
        else:
            self.add_paragraph("建议被审计单位进一步加强内部控制，完善财务管理制度，确保各项经济活动合法合规。")

        # 被审计单位意见
        self.add_heading("五、被审计单位意见", level=2)
        self.add_paragraph("（待被审计单位反馈）")

        # 审计组信息
        self.add_heading("六、审计组信息", level=2)
        self.add_paragraph("审计组长：____________________")
        self.add_paragraph("日期：____________________")
        self.add_paragraph("主审：____________________")
        self.add_paragraph("日期：____________________")

        self.add_footer()
        return self.save(output_path)

    def generate_audit_summary_report(self, data: Dict[str, Any], output_path: str):
        """生成审计摘要报告"""
        self.add_title("审计摘要报告")

        if "subtitle" in data:
            self.add_subtitle(data["subtitle"])

        self.add_heading("一、项目基本信息", level=2)
        self.add_paragraph(f"项目名称：{data.get('project_name', '未知')}")
        self.add_paragraph(f"审计对象：{data.get('audit_object', '未知')}")
        self.add_paragraph(f"审计期间：{data.get('audit_period', '未知')}")
        self.add_paragraph(f"审计时间：{data.get('audit_time', '未知')}")

        self.add_heading("二、审计发现概述", level=2)
        issues = data.get("issues", [])
        self.add_paragraph(
            f"共发现 {len(issues)} 个问题，其中重大问题 {sum(1 for i in issues if i.get('severity') == '重大')} 个，重要问题 {sum(1 for i in issues if i.get('severity') == '重要')} 个，一般问题 {sum(1 for i in issues if i.get('severity') == '一般')} 个。"
        )

        if issues:
            self.add_heading("三、主要问题", level=2)
            for i, issue in enumerate(issues[:5], 1):
                self.add_heading(f"{i}. {issue.get('title', '问题')}", level=3)
                self.add_paragraph(f"问题描述：{issue.get('description', '无')}")
                self.add_paragraph(f"严重程度：{issue.get('severity', '无')}")

        self.add_heading("四、审计建议", level=2)
        suggestions = data.get("suggestions", [])
        for i, suggestion in enumerate(suggestions, 1):
            self.add_paragraph(f"{i}. {suggestion}")

        self.add_footer()
        return self.save(output_path)

    def generate_audit整改方案(self, data: Dict[str, Any], output_path: str):
        """生成审计整改方案"""
        self.add_title("审计整改方案")

        if "subtitle" in data:
            self.add_subtitle(data["subtitle"])

        self.add_heading("一、整改目标", level=2)
        self.add_paragraph(data.get("整改目标", "无"))

        self.add_heading("二、整改任务", level=2)
        issues = data.get("issues", [])
        for i, issue in enumerate(issues, 1):
            self.add_heading(f"{i}. {issue.get('title', '问题')}", level=3)
            self.add_paragraph(f"问题描述：{issue.get('description', '无')}")
            self.add_paragraph(f"整改措施：{issue.get('rectification', '无')}")
            self.add_paragraph(f"责任部门：{issue.get('department', '无')}")
            self.add_paragraph(f"整改期限：{issue.get('deadline', '无')}")

        self.add_heading("三、整改保障措施", level=2)
        measures = data.get("保障措施", [])
        for i, measure in enumerate(measures, 1):
            self.add_paragraph(f"{i}. {measure}")

        self.add_footer()
        return self.save(output_path)

    def generate_economic_responsibility_report(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计报告")

        if "committee_office" in data:
            self.add_paragraph(data["committee_office"], indent=False)

        if "document_number" in data:
            self.add_paragraph(f"*审（委）办经责报〔20**〕**号", indent=False)

        info_table = [
            ["被审计单位", data.get("audit_unit_name", "_______________")],
            ["被审计领导干部（人员）", data.get("leader_name", "_______________")],
            ["审计项目", data.get("project_name", "_______________")],
        ]
        self.add_table(info_table, ["项目", "内容"])

        self.add_paragraph(
            "根据《中华人民共和国审计法》第五十八条和中共中央办公厅、国务院办公厅《党政主要领导干部和国有企事业单位主要领导人员经济责任审计规定》，经***审计委员会批准，***审计委员会办公室、***（审计机关全称）派出审计组于****年**月至**月，对***同志担任***（被审计单位）***（职务）期间经济责任履行情况进行了审计，重点审计了***（被审计单位）本级（总部/总行）、****等**个***（所辖地区或所属部门、下级单位或企业等），对重要事项进行了必要的延伸和追溯。***同志和***（被审计单位）对其提供资料的及时性、真实性、完整性负责，并对此作出书面承诺。***审计委员会办公室、***（审计机关全称）的责任是依法独立实施审计并出具审计报告。"
        )

        self.add_heading("一、被审计单位基本情况", level=2)
        self.add_paragraph(
            "*******************************************************************************************************"
        )

        self.add_heading("二、履行经济责任所做的主要工作和总体评价", level=2)
        self.add_paragraph(
            "***同志自****年**月以来担任***（职务），负责***工作，具体分管****工作。***同志任职期间，在履行经济责任方面主要做了以下工作："
        )
        self.add_paragraph("（一）********************************。")
        self.add_paragraph("（二）********************************。")
        self.add_paragraph("（三）********************************。")

        self.add_paragraph(
            "从审计情况看，***同志任职期间，******，******，******，较好地履行了经济责任。在本次审计范围内，未发现***同志本人在公共资金、国有资产和国有资源管理分配使用中存在违反廉洁从政（业）规定的问题。本次审计也发现，***同志在履行经济责任中存在一些不足和问题，需进一步改进。"
        )

        self.add_heading("三、审计发现的主要问题和责任认定", level=2)

        self.add_heading("（一）贯彻执行党和国家重大经济方针政策和决策部署方面。", level=3)
        self.add_paragraph(
            "***同志任职期间，****（被审计单位）********。审计发现，在***、***等方面存在***个政策执行不够到位的问题。具体如下："
        )
        self.add_paragraph("1．************************************。")
        self.add_paragraph("2．************************************。")
        self.add_paragraph("3．************************************。")

        self.add_heading("（二）***********************方面。", level=3)
        self.add_paragraph("************************************。")

        self.add_heading("（三）***********************方面。", level=3)
        self.add_paragraph("************************************。")

        self.add_heading("（四）***********************方面。", level=3)
        self.add_paragraph("************************************。")

        self.add_heading("（五）落实党风廉政建设责任和遵守廉洁从政（业）规定方面。", level=3)
        self.add_paragraph("************************************。")

        self.add_heading("（六）以往审计发现问题的整改方面。", level=3)
        self.add_paragraph("************************************。")

        self.add_heading("四、审计建议", level=2)
        self.add_paragraph("（一）************************************。")
        self.add_paragraph("（二）************************************。")
        self.add_paragraph("（三）************************************。")

        self.add_paragraph(
            "本次审计发现问题的具体情况、整改要求，详见《审计发现问题情况表》（附件）。****（被审计单位）和***同志应组织有关单位，切实抓好审计发现问题的整改，建章立制、堵塞漏洞。请在收到本报告之日起**日内将整改结果、整改工作安排及相关材料函告****审计委员会办公室、***（审计机关全称）。"
        )

        self.add_paragraph("")
        self.add_paragraph(
            "***同志如果对本报告有异议，可以自收到本报告之日起30日内，向****审计委员会办公室申诉。"
        )

        self.add_paragraph("")
        self.add_paragraph("附件：审计发现问题情况表")
        self.add_paragraph("")
        self.add_paragraph(f"（**审计委员会办公室署名及印章）  （审计机关署名及印章）")
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_economic_responsibility_result_report(
        self, data: Dict[str, Any], output_path: str
    ):
        self.add_title("经济责任审计结果报告")

        if "committee_office" in data:
            self.add_paragraph(data["committee_office"], indent=False)

        if "document_number" in data:
            self.add_paragraph(f"*审（委）办经责结报〔20**〕**号", indent=False)

        info_table = [
            ["被审计单位", data.get("audit_unit_name", "_______________")],
            ["被审计领导干部（人员）", data.get("leader_name", "_______________")],
            ["审计项目", data.get("project_name", "_______________")],
        ]
        self.add_table(info_table, ["项目", "内容"])

        self.add_paragraph(
            "经****审计委员会批准，****审计委员会办公室、****（审计机关全称）派出审计组，自****年**月至**月对***同志****年**月至****年**月任****（被审计单位）****（职务）期间经济责任履行情况进行了审计。***同志任职期间负责***工作，具体分管****工作。现将审计结果报告如下："
        )

        self.add_heading("一、履行经济责任所做的主要工作和总体评价", level=2)
        self.add_paragraph("***同志任职期间，主要做了以下工作：")
        self.add_paragraph("（一）********************************。")
        self.add_paragraph("（二）********************************。")
        self.add_paragraph("（三）********************************。")

        self.add_paragraph(
            "从审计情况看，***同志任职期间，******，******，******，较好地履行了经济责任。在本次审计范围内，未发现***同志本人在公共资金、国有资产和国有资源管理分配使用中存在违反廉洁从政（业）规定的问题。本次审计也发现，***同志在履行经济责任中存在一些不足和问题，需进一步改进。"
        )

        self.add_heading("二、审计发现的主要问题和责任认定", level=2)

        self.add_heading("（一）贯彻执行党和国家重大经济方针政策和决策部署方面。", level=3)
        self.add_paragraph("1．****************************************。")
        self.add_paragraph("2．****************************************。")
        self.add_paragraph("3．****************************************。")

        self.add_paragraph("上述*至*项问题，***同志对任期内问题负有**责任。")

        self.add_heading("（二）***********************方面。", level=3)
        self.add_paragraph("***********************************。")

        self.add_heading("（三）***********************方面。", level=3)
        self.add_paragraph("************************************。")

        self.add_heading("（四）***********************方面。", level=3)
        self.add_paragraph("************************************。")

        self.add_heading("（五）落实党风廉政建设责任和遵守廉洁从政（业）规定方面。", level=3)
        self.add_paragraph("************************************。")

        self.add_heading("（六）以往审计发现问题的整改方面。", level=3)
        self.add_paragraph("***********************************。")

        self.add_paragraph("")
        self.add_paragraph(f"（**审计委员会办公室署名及印章）  （审计机关署名及印章）")
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_natural_resources_opinion(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计意见")

        if "committee_office" in data:
            self.add_paragraph(data["committee_office"], indent=False)

        if "document_number" in data:
            self.add_paragraph(f"*审（委）办资环意〔20**〕**号", indent=False)

        info_table = [
            ["被审计单位", data.get("audit_unit_name", "_______________")],
            ["被审计领导干部", data.get("leader_name", "_______________")],
            ["审计项目", data.get("project_name", "_______________")],
        ]
        self.add_table(info_table, ["项目", "内容"])

        self.add_paragraph(
            "根据《中华人民共和国审计法》第五十八条和中共中央办公厅、国务院办公厅《领导干部自然资源资产离任审计规定（试行）》《关于建立健全领导干部自然资源资产离任审计评价指标体系的意见》，经****审计委员会批准，****审计委员会办公室、****（审计机关全称）派出审计组于****年**月至**月，对***同志担任****（被审计单位）****（职务）期间自然资源资产管理和生态环境保护责任履行情况进行了审计，重点审计了土地、森林、水、矿产等自然资源和大气、水、土壤等生态环境保护有关事项，重点抽查了**、**等**个单位（地区），对重要事项进行了必要的延伸和追溯。***同志和****（被审计单位）对其提供资料的及时性、真实性和完整性负责，并作出书面承诺。****审计委员会办公室、****（审计机关全称）的责任是依法独立实施审计并出具审计意见。"
        )

        self.add_heading("一、基本情况", level=2)
        self.add_paragraph(
            "*******************************************************************************************************"
        )

        self.add_heading("二、审计评价", level=2)
        self.add_paragraph("审计结果表明，***********************************")

        self.add_heading("三、审计发现的主要问题和整改要求", level=2)
        self.add_heading("（一）*************************。", level=3)
        self.add_paragraph("1．************************************。")
        self.add_paragraph("2．************************************。")

        self.add_heading("（二）*************************。", level=3)
        self.add_paragraph("************************************。")

        self.add_heading("四、审计建议", level=2)
        self.add_paragraph(
            "*************************************************************************************************。"
        )

        self.add_paragraph("")
        self.add_paragraph(f"（**审计委员会办公室署名及印章）  （审计机关署名及印章）")
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_special_survey_report(self, data: Dict[str, Any], output_path: str):
        self.add_title("专项审计调查报告")

        if "document_number" in data:
            self.add_paragraph(f"*审**报〔20**〕**号", indent=False)

        info_table = [
            ["被调查单位", data.get("unit_name", "_______________")],
            ["审计项目", data.get("project_name", "_______________")],
            ["调查范围", data.get("survey_scope", "_______________")],
        ]
        self.add_table(info_table, ["项目", "内容"])

        self.add_paragraph(
            "根据《中华人民共和国审计法》第**条的规定，****（审计机关全称或者规范简称）派出审计组，自****年**月**日至****年**月**日，对****（被调查单位全称或者规范简称）****（调查范围）进行了专项审计调查。****（被调查单位）对其提供的财务会计资料以及其他相关资料的及时性、真实性和完整性负责，并作出书面承诺。****（审计机关全称或者规范简称）的责任是依法独立实施审计并出具审计调查报告。"
        )

        self.add_heading("一、被调查单位基本情况", level=2)
        self.add_paragraph(
            "***********************************************************************************************。"
        )

        self.add_heading("二、审计评价意见", level=2)
        self.add_paragraph("审计结果表明，***********************************")

        self.add_heading("三、审计发现的主要问题和整改要求", level=2)
        self.add_heading("（一）*************************。", level=3)
        self.add_paragraph("1．************************************。")
        self.add_paragraph("2．************************************。")

        self.add_heading("四、审计建议", level=2)
        self.add_paragraph(
            "*************************************************************************************************。"
        )

        self.add_paragraph("本报告有关内容，****（审计机关全称或规范简称）将依法向社会公告。")

        self.add_paragraph("")
        self.add_paragraph("附件：*********")
        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计机关署名及印章')}", indent=False)
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)
