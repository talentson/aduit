"""Tests for Report Generator - Batch 5 (Round 50)."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from app.reports.builder import build_report
from app.reports.cache import (
    CacheStats,
    ReportLRUCache,
    get_report_cache,
    reset_report_cache,
)
from app.reports.exporter import (
    SUPPORTED_FORMATS,
    ExportResult,
    export_multi_format,
    export_report,
)
from app.reports.findings import (
    FindingsSummary,
    group_by_category,
    group_by_severity,
    summarize,
)
from app.reports.renderers import (
    render,
    render_html,
    render_json,
    render_markdown,
    render_text,
)
from app.reports.risk import RiskScore, assess
from app.reports.templates import (
    FOLLOW_UP_TEMPLATE,
    INTERNAL_TEMPLATE,
    SPECIAL_TEMPLATE,
    STANDARD_TEMPLATE,
    TEMPLATES,
    TemplateSection,
    get_template,
    list_templates,
    register_template,
)
from app.reports.types import (
    Finding,
    Report,
    ReportSection,
    RiskLevel,
    Severity,
    finding_from_evidence,
)


# ─── Types ───
class TestTypes:
    def test_finding_to_dict(self):
        f = Finding(
            id="1", issue="test", regulation_basis="《审计法》", amount=1000,
            severity=Severity.HIGH,
        )
        d = f.to_dict()
        assert d["id"] == "1"
        assert d["severity"] == "high"
        assert d["amount"] == 1000

    def test_finding_from_evidence(self):
        class E:
            id = "ev-1"
            issue = "白条入账"
            regulation_basis = "《会计法》"
            amount = 600_000
            status = "pending"
            created_at = None
        f = finding_from_evidence(E())
        assert f.severity == Severity.HIGH  # > 500k

    def test_finding_from_evidence_low(self):
        class E:
            id = "1"
            issue = "x"
            regulation_basis = ""
            amount = 0
            status = "pending"
            created_at = None
        f = finding_from_evidence(E())
        assert f.severity == Severity.INFO  # 0 amount → info

    def test_report_findings_by_severity(self):
        r = Report(title="t")
        r.add_finding(Finding(id="1", issue="a", severity=Severity.HIGH))
        r.add_finding(Finding(id="2", issue="b", severity=Severity.HIGH))
        r.add_finding(Finding(id="3", issue="c", severity=Severity.LOW))
        grouped = r.findings_by_severity()
        assert len(grouped["high"]) == 2
        assert len(grouped["low"]) == 1

    def test_section_to_dict(self):
        s = ReportSection(title="t", level=1, content="content")
        s.add_finding(Finding(id="1", issue="x"))
        d = s.to_dict()
        assert d["title"] == "t"
        assert len(d["findings"]) == 1


# ─── Templates ───
class TestTemplates:
    def test_get_standard(self):
        t = get_template("standard")
        assert t.id == "standard"
        assert len(t.sections) >= 5

    def test_unknown_raises(self):
        with pytest.raises(KeyError):
            get_template("nope")

    def test_list_templates(self):
        lst = list_templates()
        assert len(lst) >= 4
        assert all("id" in t for t in lst)

    def test_register(self):
        from app.reports.templates import ReportTemplate
        t = ReportTemplate(id="custom", name="Custom", description="d", sections=[])
        register_template(t, overwrite=True)
        assert "custom" in TEMPLATES

    def test_template_to_dict(self):
        d = STANDARD_TEMPLATE.to_dict()
        assert d["id"] == "standard"
        assert "sections" in d
        assert len(d["sections"]) > 0


# ─── Findings ───
class TestFindings:
    def test_summarize_empty(self):
        s = summarize([])
        assert s.total_count == 0
        assert s.total_amount == 0

    def test_summarize(self):
        findings = [
            Finding(id="1", issue="化整为零招标", amount=200_000, severity=Severity.HIGH),
            Finding(id="2", issue="白条入账", amount=50_000, severity=Severity.MEDIUM),
            Finding(id="3", issue="其他问题", amount=0, severity=Severity.LOW),
        ]
        s = summarize(findings)
        assert s.total_count == 3
        assert s.total_amount == 250_000
        assert "招标投标" in s.by_category  # 化整为零

    def test_group_by_category(self):
        findings = [
            Finding(id="1", issue="化整为零", amount=100, severity=Severity.HIGH),
            Finding(id="2", issue="白条入账", amount=50, severity=Severity.MEDIUM),
        ]
        g = group_by_category(findings)
        assert "招标投标" in g
        assert "财务管理" in g

    def test_group_by_severity(self):
        findings = [
            Finding(id="1", issue="a", amount=10, severity=Severity.HIGH),
            Finding(id="2", issue="b", amount=10, severity=Severity.LOW),
        ]
        g = group_by_severity(findings)
        assert "high" in g
        assert "low" in g
        assert "medium" not in g


# ─── Risk ───
class TestRisk:
    def test_assess_minimal(self):
        s = FindingsSummary(total_count=0, total_amount=0)
        r = assess(s)
        assert r.level == RiskLevel.MINIMAL

    def test_assess_critical(self):
        s = FindingsSummary(
            total_count=20,
            total_amount=5_000_000,
            by_severity={"high": 5, "medium": 10, "low": 5},
            by_category={"a": 5, "b": 5, "c": 5, "d": 5},
        )
        r = assess(s)
        assert r.level in (RiskLevel.CRITICAL, RiskLevel.HIGH)
        assert r.score > 0

    def test_assess_medium(self):
        s = FindingsSummary(
            total_count=7,
            total_amount=200_000,
            by_severity={"high": 1, "medium": 3, "low": 3},
            by_category={"a": 4, "b": 3},
        )
        r = assess(s)
        assert r.level in (RiskLevel.MEDIUM, RiskLevel.HIGH, RiskLevel.LOW)


# ─── Builder ───
class TestBuilder:
    def test_build_basic(self):
        findings = [
            Finding(id="1", issue="化整为零", amount=200_000, severity=Severity.HIGH),
            Finding(id="2", issue="白条入账", amount=50_000, severity=Severity.MEDIUM),
        ]
        r = build_report(
            project_id="p1",
            project_name="测试项目",
            audited_unit="XX单位",
            audit_period="2025-01 至 2025-12",
            findings=findings,
            template_id="standard",
        )
        assert r.title == "测试项目审计报告"
        assert r.risk_level in (RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW)
        assert r.total_amount == 250_000
        assert len(r.findings) == 2
        assert len(r.sections) >= 5
        assert r.summary != ""

    def test_build_with_summary(self):
        findings = [Finding(id="1", issue="x", amount=10)]
        r = build_report(
            project_id="p1", project_name="P", audited_unit="U",
            audit_period="2025", findings=findings,
            template_id="standard", summary="自定义摘要",
        )
        assert r.summary == "自定义摘要"

    def test_build_follow_up(self):
        r = build_report(
            project_id="p1", project_name="P", audited_unit="U",
            audit_period="2025", findings=[],
            template_id="follow_up",
        )
        assert r.audit_type == "跟踪审计报告"

    def test_build_invalid_template(self):
        with pytest.raises(KeyError):
            build_report(
                project_id="p1", project_name="P", audited_unit="U",
                audit_period="2025", findings=[],
                template_id="nope",
            )


# ─── Renderers ───
class TestRenderers:
    def setup_method(self):
        self.findings = [
            Finding(id="1", issue="化整为零", amount=200_000, severity=Severity.HIGH),
            Finding(id="2", issue="白条入账", amount=50_000, severity=Severity.MEDIUM),
        ]
        self.report = build_report(
            project_id="p1", project_name="测试", audited_unit="单位",
            audit_period="2025", findings=self.findings,
        )

    def test_markdown(self):
        md = render_markdown(self.report)
        assert "# 测试审计报告" in md
        assert "化整为零" in md
        assert "200,000" in md

    def test_html(self):
        html = render_html(self.report)
        assert "<!DOCTYPE html>" in html
        assert "&lt;" not in html  # 正常情况下无未转义<
        assert "化整为零" in html

    def test_text(self):
        t = render_text(self.report)
        assert "测试" in t
        assert "化整为零" in t

    def test_json(self):
        j = render_json(self.report)
        d = json.loads(j)
        assert d["project_name"] == "测试"
        assert d["total_amount"] == 250_000

    def test_render_factory(self):
        assert render(self.report, "md") == render(self.report, "markdown")
        assert render(self.report, "html") == render_html(self.report)
        with pytest.raises(ValueError):
            render(self.report, "nope")


# ─── Cache ───
class TestCache:
    def setup_method(self):
        reset_report_cache()

    def teardown_method(self):
        reset_report_cache()

    def test_basic(self):
        c = ReportLRUCache(max_size=2)
        c.set("a", 1)
        c.set("b", 2)
        assert c.get("a") == 1
        assert c.get("b") == 2
        assert c.stats.hits == 2

    def test_lru_eviction(self):
        c = ReportLRUCache(max_size=2)
        c.set("a", 1)
        c.set("b", 2)
        c.get("a")  # 标记 a 为最近
        c.set("c", 3)  # 淘汰 b
        assert c.get("a") == 1
        assert c.get("b") is None
        assert c.stats.evictions == 1

    def test_ttl(self):
        c = ReportLRUCache(max_size=10, default_ttl=0.05)
        c.set("a", 1)
        assert c.get("a") == 1
        import time
        time.sleep(0.1)
        assert c.get("a") is None

    def test_invalidate(self):
        c = ReportLRUCache()
        c.set("a", 1)
        c.set("b", 2)
        assert c.invalidate("a") is True
        assert c.invalidate("a") is False
        assert c.invalidate_prefix("b") == 1

    def test_clear(self):
        c = ReportLRUCache()
        c.set("a", 1)
        c.clear()
        assert c.size() == 0

    def test_global(self):
        cache1 = get_report_cache()
        cache2 = get_report_cache()
        assert cache1 is cache2


# ─── Exporter ───
class TestExporter:
    def setup_method(self):
        self.report = build_report(
            project_id="p1", project_name="测试项目", audited_unit="XX",
            audit_period="2025", findings=[
                Finding(id="1", issue="化整为零", amount=200_000, severity=Severity.HIGH),
            ],
        )

    def test_export_markdown(self, tmp_path):
        r = export_report(self.report, tmp_path, format="markdown")
        assert r.path.exists()
        assert r.path.suffix == ".md"
        assert r.size_bytes > 0
        assert r.sidecar_path is not None
        assert r.sidecar_path.exists()
        content = r.path.read_text(encoding="utf-8")
        assert "测试项目" in content

    def test_export_html(self, tmp_path):
        r = export_report(self.report, tmp_path, format="html")
        assert r.path.suffix == ".html"
        assert "<!DOCTYPE" in r.path.read_text(encoding="utf-8")

    def test_export_json(self, tmp_path):
        r = export_report(self.report, tmp_path, format="json")
        d = json.loads(r.path.read_text(encoding="utf-8"))
        assert d["project_name"] == "测试项目"

    def test_export_no_sidecar(self, tmp_path):
        r = export_report(self.report, tmp_path, format="md", write_sidecar=False)
        assert r.sidecar_path is None

    def test_export_invalid_format(self, tmp_path):
        with pytest.raises(ValueError):
            export_report(self.report, tmp_path, format="xml")

    def test_export_docx(self, tmp_path):
        r = export_report(self.report, tmp_path, format="docx")
        assert r.path.exists()
        assert r.path.suffix == ".docx"
        assert r.size_bytes > 0
        # 如果 python-docx 不可用,会降级为 HTML
        content = r.path.read_bytes()
        # 真正的 docx 是 zip 格式;降级是 HTML 文本
        assert content[:2] in (b"PK", b"<!".lower(), b"<!--")

    def test_export_multi(self, tmp_path):
        results = export_multi_format(self.report, tmp_path)
        assert len(results) == 3
        formats = {r.format for r in results}
        assert formats == {"markdown", "html", "json"}

    def test_safe_filename(self, tmp_path):
        out_dir = tmp_path / "out"
        r = export_report(self.report, out_dir, format="md",
                         filename="测试/项目:a")
        # 文件名应被清理
        assert "/" not in r.path.name
        assert ":" not in r.path.name


# ─── Imports ───
class TestImports:
    def test_all_imports(self):
        from app.reports import (
            Finding, ReportSection, RiskLevel, Severity,
        )
        from app.reports.builder import build_report
        from app.reports.cache import ReportLRUCache, get_report_cache
        from app.reports.exporter import export_report, export_multi_format
        from app.reports.findings import summarize, group_by_severity
        from app.reports.renderers import render, render_markdown
        from app.reports.risk import assess
        from app.reports.templates import (
            get_template, list_templates, STANDARD_TEMPLATE,
        )
        from app.reports.types import Report, finding_from_evidence
        assert all([
            Finding, ReportSection, RiskLevel, Severity, build_report,
            ReportLRUCache, get_report_cache, export_report, export_multi_format,
            summarize, group_by_severity, render, render_markdown, assess,
            get_template, list_templates, STANDARD_TEMPLATE, Report, finding_from_evidence,
        ])
