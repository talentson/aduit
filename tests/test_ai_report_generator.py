"""
报告生成模块单元测试
测试审计报告生成功能
"""

import pytest
from app.ai.report_generator import (
    AuditReportGenerator, WorkpaperOrganizer,
    ReportTemplate, AuditReport, AuditReportSection
)


class TestAuditReportGenerator:
    """测试AuditReportGenerator类"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.generator = AuditReportGenerator(use_llm=False)

    def test_generate_economic_responsibility_report(self):
        """测试生成经济责任审计报告"""
        workpaper = {
            "project_name": "2023年度领导干部经济责任审计",
            "audit_target": "某局局长张某",
            "audit_period": "2020年1月至2023年6月",
            "findings": [
                {
                    "description": "套取工作经费",
                    "severity": "重大",
                    "category": "财务问题"
                }
            ]
        }
        report = self.generator.generate(workpaper, "economic_responsibility")

        assert report.report_type == "economic_responsibility"
        assert report.title == "领导干部经济责任审计报告"
        assert len(report.sections) > 0

    def test_generate_financial_report(self):
        """测试生成财务审计报告"""
        workpaper = {
            "project_name": "2023年度财务收支审计",
            "audit_target": "某公司",
            "audit_period": "2023年1-12月",
            "findings": []
        }
        report = self.generator.generate(workpaper, "financial")

        assert report.report_type == "financial"
        assert len(report.sections) > 0

    def test_generate_project_report(self):
        """测试生成项目审计报告"""
        workpaper = {
            "project_name": "某建设项目审计",
            "audit_target": "某建设单位",
            "audit_period": "2022-2023年",
            "findings": []
        }
        report = self.generator.generate(workpaper, "project")

        assert report.report_type == "project"

    def test_generate_special_report(self):
        """测试生成专项审计报告"""
        workpaper = {
            "project_name": "某专项审计调查",
            "audit_target": "某单位",
            "audit_period": "2023年",
            "findings": []
        }
        report = self.generator.generate(workpaper, "special")

        assert report.report_type == "special"

    def test_findings_count(self):
        """测试问题统计"""
        workpaper = {
            "project_name": "测试项目",
            "audit_target": "测试对象",
            "audit_period": "2023年",
            "findings": [
                {"severity": "重大"},
                {"severity": "重大"},
                {"severity": "重要"},
                {"severity": "一般"}
            ]
        }
        report = self.generator.generate(workpaper)

        assert report.findings_count["重大"] == 2
        assert report.findings_count["重要"] == 1
        assert report.findings_count["一般"] == 1
        assert report.findings_count["合计"] == 4

    def test_report_to_markdown(self):
        """测试报告转Markdown"""
        workpaper = {
            "project_name": "测试项目",
            "audit_target": "测试对象",
            "audit_period": "2023年",
            "findings": []
        }
        report = self.generator.generate(workpaper)
        md = report.to_markdown()

        assert "#" in md
        assert "测试项目" in md
        assert "测试对象" in md

    def test_report_to_dict(self):
        """测试报告转字典"""
        workpaper = {
            "project_name": "测试项目",
            "audit_target": "测试对象",
            "audit_period": "2023年",
            "findings": []
        }
        report = self.generator.generate(workpaper)
        d = report.to_dict()

        assert "report_type" in d
        assert "title" in d
        assert "sections" in d


class TestWorkpaperOrganizer:
    """测试WorkpaperOrganizer类"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.organizer = WorkpaperOrganizer()

    def test_organize_by_issue(self):
        """测试按问题类型整理"""
        entries = [
            {"category": "财务问题", "description": "问题1"},
            {"category": "合规问题", "description": "问题2"},
            {"category": "财务问题", "description": "问题3"}
        ]
        organized = self.organizer.organize_by_issue(entries)

        assert "财务问题" in organized
        assert "合规问题" in organized
        assert len(organized["财务问题"]) == 2
        assert len(organized["合规问题"]) == 1

    def test_organize_by_org(self):
        """测试按单位整理"""
        entries = [
            {"involved_org": "某公司", "description": "问题1"},
            {"involved_org": "某单位", "description": "问题2"}
        ]
        organized = self.organizer.organize_by_org(entries)

        assert "某公司" in organized
        assert "某单位" in organized

    def test_merge_workpapers(self):
        """测试合并工作底稿"""
        workpapers = [
            {
                "project_name": "项目A",
                "audit_target": "单位A",
                "audit_period": "2023年",
                "findings": [{"description": "问题1", "severity": "一般"}]
            },
            {
                "project_name": "项目A",
                "audit_target": "单位A",
                "audit_period": "2023年",
                "findings": [{"description": "问题2", "severity": "重要"}]
            }
        ]
        generator = AuditReportGenerator(use_llm=False)
        merged = generator.merge_workpapers(workpapers)

        assert merged["project_name"] == "项目A"
        assert len(merged["findings"]) == 2


class TestReportTemplate:
    """测试ReportTemplate类"""

    def test_get_economic_responsibility_template(self):
        """测试获取经济责任报告模板"""
        template = ReportTemplate.get_template("economic_responsibility")

        assert template["name"] == "领导干部经济责任审计报告"
        assert len(template["sections"]) > 0

    def test_get_financial_template(self):
        """测试获取财务报告模板"""
        template = ReportTemplate.get_template("financial")

        assert template["name"] == "财务收支审计报告"

    def test_get_project_template(self):
        """测试获取项目报告模板"""
        template = ReportTemplate.get_template("project")

        assert template["name"] == "建设项目审计报告"

    def test_get_special_template(self):
        """测试获取专项报告模板"""
        template = ReportTemplate.get_template("special")

        assert template["name"] == "专项审计调查报告"

    def test_get_default_template(self):
        """测试获取默认模板"""
        template = ReportTemplate.get_template("unknown")

        assert template["name"] == "领导干部经济责任审计报告"