"""Tests for Case Library - Batch 14 (Round 135-138)."""
from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from app.services.case_library import (
    AuditCase,
    CaseLibrary,
    SAMPLE_CASES,
    build_sample_library,
)
from app.services.domain_rules import Domain, Severity


class TestAuditCase:
    def test_to_dict(self):
        c = AuditCase(
            case_id="c1",
            title="t",
            domain=Domain.ENGINEERING,
            severity=Severity.HIGH,
            summary="s",
            description="d",
        )
        d = c.to_dict()
        assert d["case_id"] == "c1"
        assert d["domain"] == "工程审计"
        assert d["severity"] == "high"


class TestCaseLibrary:
    def test_add_and_get(self):
        lib = CaseLibrary()
        c = AuditCase(
            case_id="x",
            title="test",
            domain=Domain.FINANCIAL,
            severity=Severity.HIGH,
            summary="",
            description="",
        )
        cid = lib.add(c)
        assert cid == "x"
        assert lib.get("x") is c

    def test_search_by_text(self):
        lib = build_sample_library()
        results = lib.search("超概算")
        assert len(results) >= 1
        assert any(c.case_id == "case-001" for c in results)

    def test_search_by_domain(self):
        lib = build_sample_library()
        results = lib.search("", domain=Domain.PROCUREMENT)
        assert all(c.domain == Domain.PROCUREMENT for c in results)
        assert any(c.case_id == "case-002" for c in results)

    def test_search_by_severity(self):
        lib = build_sample_library()
        results = lib.search("", severity=Severity.HIGH)
        assert all(c.severity == Severity.HIGH for c in results)

    def test_search_by_tag(self):
        lib = build_sample_library()
        results = lib.search("", tags=["小金库"])
        assert len(results) >= 1
        assert results[0].case_id == "case-003"

    def test_search_by_year(self):
        lib = build_sample_library()
        results = lib.search("", year=2024)
        assert all(c.year == 2024 for c in results)

    def test_search_limit(self):
        lib = build_sample_library()
        results = lib.search("", limit=1)
        assert len(results) == 1

    def test_remove(self):
        lib = build_sample_library()
        assert lib.remove("case-001") is True
        assert lib.get("case-001") is None
        assert lib.remove("nonexistent") is False

    def test_find_similar(self):
        lib = build_sample_library()
        c = lib.get("case-001")
        assert c is not None
        similar = lib.find_similar(c)
        # 同领域同严重度的其他案例
        for s in similar:
            assert s.case_id != "case-001"
            assert s.domain == Domain.ENGINEERING

    def test_statistics(self):
        lib = build_sample_library()
        stats = lib.statistics()
        assert stats["total"] == len(SAMPLE_CASES)
        assert stats["by_domain"]["工程审计"] >= 1
        assert stats["by_severity"]["high"] >= 1

    def test_save_and_load(self):
        lib1 = build_sample_library()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cases.json"
            lib1.save_to_file(path)
            assert path.exists()
            lib2 = CaseLibrary()
            count = lib2.load_from_file(path)
            assert count == lib1.size
            assert lib2.get("case-001") is not None

    def test_search_combined(self):
        lib = build_sample_library()
        results = lib.search("财政", domain=Domain.FINANCIAL, severity=Severity.HIGH)
        assert all(c.domain == Domain.FINANCIAL for c in results)
        assert all(c.severity == Severity.HIGH for c in results)
