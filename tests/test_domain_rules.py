"""Tests for Domain Rules - Batch 14 (Round 131-140)."""
from __future__ import annotations

import re

import pytest

from app.services.domain_rules import (
    AuditRule,
    Domain,
    RuleEngine,
    RuleMatch,
    RULES,
    Severity,
    make_rule_from_dict,
)


class TestAuditRule:
    def test_compile(self):
        r = AuditRule(
            code="X-001",
            name="test",
            domain=Domain.ENGINEERING,
            pattern=r"超.{0,3}预算",
            severity=Severity.HIGH,
            regulation="test",
        )
        p = r.compiled()
        assert p.search("项目超预算严重") is not None


class TestRuleEngine:
    def test_rule_count(self):
        eng = RuleEngine()
        assert eng.rule_count == len(RULES) == 28

    def test_by_domain(self):
        eng = RuleEngine()
        eng_rules = eng.by_domain(Domain.ENGINEERING)
        assert all(r.domain == Domain.ENGINEERING for r in eng_rules)
        assert len(eng_rules) > 0

    def test_by_severity(self):
        eng = RuleEngine()
        high_rules = eng.by_severity(Severity.HIGH)
        assert all(r.severity == Severity.HIGH for r in high_rules)
        assert len(high_rules) > 0

    def test_by_code(self):
        eng = RuleEngine()
        r = eng.by_code("ENG-001")
        assert r is not None
        assert r.name == "超概算/超预算"

    def test_match_engineering(self):
        eng = RuleEngine()
        text = "项目存在超概算问题,且有虚报工程量情况"
        matches = eng.match(text)
        codes = {m.rule.code for m in matches}
        assert "ENG-001" in codes
        assert "ENG-003" in codes

    def test_match_procurement(self):
        eng = RuleEngine()
        text = "该项目未公开招标,涉嫌化整为零规避招标"
        matches = eng.match(text)
        codes = {m.rule.code for m in matches}
        assert "PRO-001" in codes
        assert "PRO-002" in codes

    def test_match_financial(self):
        eng = RuleEngine()
        text = "存在账实不符和白条入账问题"
        matches = eng.match(text)
        codes = {m.rule.code for m in matches}
        assert "FIN-002" in codes
        assert "FIN-001" in codes

    def test_match_compliance(self):
        eng = RuleEngine()
        text = "违反八项规定精神,违规使用三公经费"
        matches = eng.match(text)
        codes = {m.rule.code for m in matches}
        assert "CMP-001" in codes
        assert "CMP-002" in codes

    def test_match_returns_excerpt(self):
        eng = RuleEngine()
        text = "项目存在超概算问题" * 5
        matches = eng.match(text, context_chars=10)
        for m in matches:
            assert m.excerpt
            assert m.matched_text in m.excerpt or m.matched_text in text[m.start:m.end]

    def test_match_summary(self):
        eng = RuleEngine()
        text = "超概算、白条入账、违规三公经费"
        s = eng.match_summary(text)
        assert s["total"] >= 3
        assert "by_severity" in s
        assert "by_domain" in s
        assert len(s["matches"]) == s["total"]

    def test_to_dict_structure(self):
        eng = RuleEngine()
        matches = eng.match("超概算问题")
        assert len(matches) > 0
        d = matches[0].to_dict()
        assert d["code"]
        assert d["name"]
        assert d["domain"]
        assert d["severity"]
        assert d["regulation"]
        assert d["remediation"]
        assert d["position"]


class TestMakeRuleFromDict:
    def test_basic(self):
        d = {
            "code": "X-001",
            "name": "测试",
            "domain": "工程审计",
            "pattern": r"超预算",
            "severity": "high",
            "regulation": "测试法",
            "description": "描述",
            "remediation": "建议",
        }
        r = make_rule_from_dict(d)
        assert r.code == "X-001"
        assert r.domain == Domain.ENGINEERING
        assert r.severity == Severity.HIGH


class TestAllRules:
    def test_unique_codes(self):
        codes = [r.code for r in RULES]
        assert len(codes) == len(set(codes)), "规则代码必须唯一"

    def test_all_have_required_fields(self):
        for r in RULES:
            assert r.code
            assert r.name
            assert r.pattern
            assert r.regulation
            assert r.severity in Severity
            assert r.domain in Domain

    def test_patterns_compile(self):
        for r in RULES:
            try:
                re.compile(r.pattern)
            except re.error as e:
                pytest.fail(f"规则 {r.code} 正则编译失败: {e}")
