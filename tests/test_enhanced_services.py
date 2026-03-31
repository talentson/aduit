"""
增强服务单元测试
测试文档解析器、审计规则、模板引擎等
"""

import pytest
import tempfile
import os
from pathlib import Path


class TestEnhancedDocumentParser:
    """测试增强文档解析器"""

    def test_init_parser(self):
        from app.services.enhanced_document_parser import EnhancedDocumentParser

        parser = EnhancedDocumentParser(enable_ocr=False)
        assert parser is not None
        assert ".pdf" in parser.SUPPORTED_FORMATS

    def test_parse_text_file(self, tmp_path):
        from app.services.enhanced_document_parser import EnhancedDocumentParser

        parser = EnhancedDocumentParser(enable_ocr=False)

        test_file = tmp_path / "test.txt"
        test_file.write_text("这是测试内容\n第二行", encoding="utf-8")

        result = parser.parse(str(test_file))

        assert result.format == "text"
        assert "测试内容" in result.content
        assert len(result.chunks) > 0

    def test_parse_markdown_file(self, tmp_path):
        from app.services.enhanced_document_parser import EnhancedDocumentParser

        parser = EnhancedDocumentParser(enable_ocr=False)

        test_file = tmp_path / "test.md"
        test_file.write_text("# 标题\n\n正文内容", encoding="utf-8")

        result = parser.parse(str(test_file))

        assert result.format == "markdown"
        assert result.title == "标题"
        assert "正文内容" in result.content

    def test_parse_unsupported_format(self, tmp_path):
        from app.services.enhanced_document_parser import EnhancedDocumentParser

        parser = EnhancedDocumentParser(enable_ocr=False)

        test_file = tmp_path / "test.xyz"
        test_file.write_text("content")

        result = parser.parse(str(test_file))

        assert result.error is not None
        assert "不支持" in result.error

    def test_chunk_text(self):
        from app.services.enhanced_document_parser import EnhancedDocumentParser

        parser = EnhancedDocumentParser(enable_ocr=False)

        text = "短文本"
        chunks = parser._chunk_text(text, chunk_size=100)
        assert len(chunks) == 1

        long_text = "长" * 1000
        chunks = parser._chunk_text(long_text, chunk_size=100)
        assert len(chunks) > 1


class TestHybridSearchEngine:
    """测试混合检索引擎"""

    def test_init_engine(self):
        from app.services.hybrid_search_engine import HybridSearchEngine

        engine = HybridSearchEngine()
        assert engine is not None
        assert engine.vector_weight == 0.6
        assert engine.keyword_weight == 0.4

    def test_index_documents(self):
        from app.services.hybrid_search_engine import HybridSearchEngine

        engine = HybridSearchEngine()

        docs = [
            {
                "id": "1",
                "title": "审计报告",
                "content": "这是审计报告内容",
                "category": "report",
            },
            {
                "id": "2",
                "title": "财务分析",
                "content": "财务数据分析",
                "category": "finance",
            },
        ]

        engine.index_documents(docs)

        stats = engine.get_stats()
        assert stats["total_documents"] == 2

    def test_keyword_search(self):
        from app.services.hybrid_search_engine import HybridSearchEngine

        engine = HybridSearchEngine()

        docs = [
            {
                "id": "1",
                "title": "审计报告",
                "content": "这是审计报告内容",
                "category": "report",
            },
            {
                "id": "2",
                "title": "财务分析",
                "content": "财务数据分析",
                "category": "finance",
            },
        ]

        engine.index_documents(docs)

        results = engine.search("审计", top_k=5)
        assert len(results) > 0

    def test_search_with_category_filter(self):
        from app.services.hybrid_search_engine import HybridSearchEngine

        engine = HybridSearchEngine()

        docs = [
            {
                "id": "1",
                "title": "审计报告",
                "content": "审计内容",
                "category": "report",
            },
            {
                "id": "2",
                "title": "审计分析",
                "content": "分析内容",
                "category": "analysis",
            },
        ]

        engine.index_documents(docs)

        results = engine.search("审计", top_k=5, category="report")
        assert all(r.category == "report" for r in results)


class TestEnhancedAuditRules:
    """测试增强审计规则"""

    def test_init_manager(self):
        from app.services.enhanced_audit_rules import EnhancedAuditRulesManager

        manager = EnhancedAuditRulesManager(rules_dir="nonexistent")
        assert manager is not None
        assert len(manager.rules) > 0

    def test_get_all_categories(self):
        from app.services.enhanced_audit_rules import EnhancedAuditRulesManager

        manager = EnhancedAuditRulesManager(rules_dir="nonexistent")
        categories = manager.get_all_categories()

        assert "procurement" in categories
        assert "budget" in categories

    def test_match_rules(self):
        from app.services.enhanced_audit_rules import EnhancedAuditRulesManager

        manager = EnhancedAuditRulesManager(rules_dir="nonexistent")

        results = manager.match_rules("发现未招标直接委托的情况")
        assert len(results) > 0
        assert results[0].rule.id == "R001"

    def test_get_rules_by_category(self):
        from app.services.enhanced_audit_rules import EnhancedAuditRulesManager

        manager = EnhancedAuditRulesManager(rules_dir="nonexistent")

        rules = manager.get_rules_by_category("procurement")
        assert len(rules) > 0
        assert all(r.category == "procurement" for r in rules)

    def test_get_stats(self):
        from app.services.enhanced_audit_rules import EnhancedAuditRulesManager

        manager = EnhancedAuditRulesManager(rules_dir="nonexistent")
        stats = manager.get_stats()

        assert stats["total_rules"] > 0
        assert stats["active_rules"] > 0


class TestTemplateEngine:
    """测试模板引擎"""

    def test_init_engine(self):
        from app.services.template_engine import TemplateEngine

        engine = TemplateEngine(templates_dir="nonexistent")
        assert engine is not None
        assert len(engine.templates) > 0

    def test_render_template(self):
        from app.services.template_engine import TemplateEngine

        engine = TemplateEngine(templates_dir="nonexistent")

        result = engine.render(
            template_id="TPL001",
            variables={
                "project_name": "测试项目",
                "audit_target": "测试单位",
                "audit_period": "2024年",
                "report_date": "2024-03-01",
                "audit_basis": "审计依据",
                "target基本情况": "单位基本情况",
                "suggestions": "审计建议",
                "auditor组长": "张三",
                "auditor成员": "李四",
            },
        )

        assert result["success"] is True
        assert "测试项目" in result["content"]

    def test_render_missing_required_var(self):
        from app.services.template_engine import TemplateEngine

        engine = TemplateEngine(templates_dir="nonexistent")

        result = engine.render(
            template_id="TPL001",
            variables={"project_name": "测试项目"},
        )

        assert result["success"] is False
        assert "缺少" in result["error"]

    def test_get_templates_by_type(self):
        from app.services.template_engine import TemplateEngine

        engine = TemplateEngine(templates_dir="nonexistent")

        templates = engine.get_templates_by_type("audit_report")
        assert len(templates) > 0


class TestIntelligentContentGenerator:
    """测试智能内容生成器"""

    def test_generate_issue_description(self):
        from app.services.intelligent_content_generator import (
            intelligent_content_generator,
        )

        result = intelligent_content_generator.generate_issue_description(
            rule_name="未招标直接委托",
            evidence="发现某项目未经招标直接委托实施",
            amount=100000,
            severity="重大",
        )

        assert "未招标直接委托" in result["description"]
        assert "100,000" in result["description"]
        assert result["severity"] == "重大"

    def test_generate_report_section(self):
        from app.services.intelligent_content_generator import (
            intelligent_content_generator,
        )

        issues = [
            {
                "name": "问题1",
                "description": "描述1",
                "severity": "重大",
                "category": "采购",
                "regulation_basis": ["法规1"],
                "handling_suggestion": "建议1",
            }
        ]

        content = intelligent_content_generator.generate_audit_report_section(
            issues=issues,
            section_type="issues",
        )

        assert "问题1" in content
        assert "重大" in content

    def test_generate_issue_table(self):
        from app.services.intelligent_content_generator import (
            intelligent_content_generator,
        )

        issues = [
            {
                "name": "问题1",
                "category": "采购",
                "severity": "重大",
                "amount": 100000,
                "regulation_basis": ["法规1"],
            }
        ]

        table = intelligent_content_generator.generate_issue_table(issues)

        assert "问题1" in table
        assert "100,000" in table


class TestDocumentExporter:
    """测试文档导出器"""

    def test_init_exporter(self, tmp_path):
        from app.services.document_exporter import DocumentExporter

        exporter = DocumentExporter(output_dir=str(tmp_path))
        assert exporter is not None

    def test_export_txt(self, tmp_path):
        from app.services.document_exporter import DocumentExporter

        exporter = DocumentExporter(output_dir=str(tmp_path))

        result = exporter.export(
            content="测试内容",
            title="测试文档",
            format="txt",
        )

        assert result["success"] is True
        assert result["format"] == "txt"
        assert os.path.exists(result["path"])

    def test_export_html(self, tmp_path):
        from app.services.document_exporter import DocumentExporter

        exporter = DocumentExporter(output_dir=str(tmp_path))

        result = exporter.export(
            content="# 标题\n\n正文内容",
            title="测试文档",
            format="html",
        )

        assert result["success"] is True
        assert result["format"] == "html"

    def test_export_unsupported_format(self, tmp_path):
        from app.services.document_exporter import DocumentExporter

        exporter = DocumentExporter(output_dir=str(tmp_path))

        result = exporter.export(
            content="内容",
            title="测试",
            format="xyz",
        )

        assert result["success"] is False
        assert "不支持" in result["error"]
