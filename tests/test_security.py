"""Tests for Security - Batch 9 (Round 90)."""
from __future__ import annotations

import pytest

from app.security import (
    DEFAULT_HEADERS,
    MaskingEngine,
    PIICategory,
    PIIDetector,
    PIIMatch,
    SecretScanner,
    SecretType,
    SecurityHeaders,
    mask_dict,
    mask_pii,
    mask_string,
    sanitize_filename,
    sanitize_html,
    sanitize_path,
    sanitize_sql_identifier,
    scan_text,
)


# ─── Masking ───
class TestMasking:
    def test_phone(self):
        m = mask_string("13800138000", "phone")
        assert "****" in m
        assert m.startswith("138")
        assert m.endswith("8000")

    def test_id_card(self):
        m = mask_string("110101199001011234", "id_card")
        assert m.startswith("110101")
        assert m.endswith("1234")
        assert "********" in m

    def test_bank_card(self):
        m = mask_string("6222021234567890123", "bank_card")
        assert m.startswith("6222")
        assert m.endswith("0123")
        assert "*" in m

    def test_email(self):
        m = mask_string("alice@example.com", "email")
        assert m.startswith("a")
        assert "@example.com" in m

    def test_name(self):
        m = mask_string("张三", "name")
        assert m == "张*"
        m = mask_string("欧阳修", "name")
        assert m.startswith("欧")
        assert "*" in m

    def test_default(self):
        m = mask_string("abcdefghij", "default")
        assert "*" in m
        assert m.startswith("abc")
        assert m.endswith("hij")

    def test_mask_pii_auto(self):
        assert mask_pii("13800138000") == "138****8000"
        assert "@" in mask_pii("alice@example.com")
        # 短字符串不变
        assert mask_pii("") == ""

    def test_mask_dict_sensitive_keys(self):
        d = {
            "username": "alice",
            "password": "secret123",
            "api_key": "AKIAIOSFODNN7EXAMPLE",
            "nested": {"token": "abc", "name": "bob"},
        }
        masked = mask_dict(d)
        assert masked["username"] == "alice"
        assert "secret" not in str(masked["password"])
        assert "AKIA" not in str(masked["api_key"])
        assert "abc" not in str(masked["nested"]["token"])
        assert masked["nested"]["name"] == "bob"

    def test_engine_custom(self):
        eng = MaskingEngine(keep_prefix=2, keep_suffix=2, mask_char="#")
        m = eng.mask("abcdefghij", "default")
        assert m.startswith("ab")
        assert m.endswith("ij")
        assert "#" in m


# ─── PII Detection ───
class TestPII:
    def test_detect_phone(self):
        det = PIIDetector()
        matches = det.detect("电话是13800138000,请联系")
        assert any(m.category == PIICategory.PHONE for m in matches)

    def test_detect_id_card(self):
        det = PIIDetector()
        matches = det.detect("身份证 110101199001011234")
        assert any(m.category == PIICategory.ID_CARD for m in matches)

    def test_detect_email(self):
        det = PIIDetector()
        matches = det.detect("联系: alice@example.com")
        assert any(m.category == PIICategory.EMAIL for m in matches)

    def test_detect_ip(self):
        det = PIIDetector()
        matches = det.detect("服务器 192.168.1.100 出现异常")
        assert any(m.category == PIICategory.IP for m in matches)

    def test_detect_mask(self):
        det = PIIDetector()
        masked, matches = det.detect_and_mask("电话 13800138000,邮箱 alice@test.com")
        assert "13800138000" not in masked
        assert "alice@test.com" not in masked
        assert len(matches) == 2

    def test_filter_categories(self):
        det = PIIDetector(categories={PIICategory.EMAIL})
        matches = det.detect("电话 13800138000,邮箱 a@b.com")
        assert len(matches) == 1
        assert matches[0].category == PIICategory.EMAIL


# ─── Headers ───
class TestHeaders:
    def test_default(self):
        h = SecurityHeaders()
        d = h.to_dict()
        assert "X-Content-Type-Options" in d
        assert "X-Frame-Options" in d
        assert d["X-Frame-Options"] == "DENY"

    def test_apply(self):
        h = SecurityHeaders()
        merged = h.apply({"Content-Type": "application/json"})
        assert "Content-Type" in merged
        assert "X-Frame-Options" in merged

    def test_default_global(self):
        d = DEFAULT_HEADERS.to_dict()
        assert "X-Frame-Options" in d


# ─── Secrets ───
class TestSecrets:
    def test_aws_key(self):
        s = SecretScanner()
        matches = s.scan("AKIAIOSFODNN7EXAMPLE")
        assert any(m.type == SecretType.AWS_ACCESS_KEY for m in matches)

    def test_github_token(self):
        s = SecretScanner()
        tok = "ghp_" + "a" * 36
        matches = s.scan(f"token: {tok}")
        assert any(m.type == SecretType.GITHUB_TOKEN for m in matches)

    def test_jwt(self):
        s = SecretScanner()
        jwt = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4ifQ.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
        matches = s.scan(f"bearer {jwt}")
        assert any(m.type == SecretType.JWT for m in matches)

    def test_password_assignment(self):
        s = SecretScanner()
        matches = s.scan('password = "mysecret123"')
        assert any(m.type == SecretType.PASSWORD_ASSIGN for m in matches)

    def test_private_key(self):
        s = SecretScanner()
        matches = s.scan("-----BEGIN RSA PRIVATE KEY-----")
        assert any(m.type == SecretType.PRIVATE_KEY for m in matches)

    def test_clean(self):
        s = SecretScanner()
        assert s.is_clean("普通的文本")
        assert s.is_clean("no secrets here")

    def test_scan_text_helper(self):
        assert scan_text("hello") == []

    def test_severity_filter(self):
        s = SecretScanner(min_severity="high")
        # JWT 是 medium,应该被过滤
        jwt = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.test"
        matches = s.scan(f"bearer {jwt}")
        assert not any(m.type == SecretType.JWT for m in matches)


# ─── Sanitizer ───
class TestSanitizer:
    def test_html_script(self):
        text = "hello<script>alert(1)</script>world"
        result = sanitize_html(text)
        assert "<script" not in result
        assert "alert" not in result
        assert "hello" in result
        assert "world" in result

    def test_html_event_handler(self):
        text = '<a href="#" onclick="bad()">click</a>'
        result = sanitize_html(text)
        assert "onclick" not in result
        assert "click" in result

    def test_html_iframe(self):
        text = '<iframe src="evil"></iframe>ok'
        result = sanitize_html(text)
        assert "iframe" not in result
        assert "ok" in result

    def test_sql_identifier_valid(self):
        assert sanitize_sql_identifier("users") == "users"
        assert sanitize_sql_identifier("_internal_data") == "_internal_data"
        assert sanitize_sql_identifier("table123") == "table123"

    def test_sql_identifier_invalid(self):
        with pytest.raises(ValueError):
            sanitize_sql_identifier("123abc")
        with pytest.raises(ValueError):
            sanitize_sql_identifier("drop table")
        with pytest.raises(ValueError):
            sanitize_sql_identifier("")
        with pytest.raises(ValueError):
            sanitize_sql_identifier("users; drop")

    def test_path_traversal(self):
        with pytest.raises(ValueError):
            sanitize_path("../etc/passwd")
        with pytest.raises(ValueError):
            sanitize_path("foo/../../bar")

    def test_path_safe(self):
        assert sanitize_path("subdir/file.txt") == "subdir/file.txt"

    def test_path_with_base(self):
        with pytest.raises(ValueError):
            sanitize_path("../escape", base="/tmp/safe")

    def test_filename_basic(self):
        assert sanitize_filename("hello.txt") == "hello.txt"

    def test_filename_unsafe(self):
        name = sanitize_filename("../../../etc/passwd")
        assert "/" not in name
        assert ".." not in name

    def test_filename_windows(self):
        name = sanitize_filename("a/b\\c:d*e?f\"g<h>i|j.txt")
        assert "/" not in name
        assert "\\" not in name
        assert ":" not in name
        assert "*" not in name

    def test_filename_reserved(self):
        name = sanitize_filename("CON.txt")
        # 不应该是 "CON.txt"
        assert name != "CON.txt"
        assert name.startswith("_")

    def test_filename_empty(self):
        assert sanitize_filename("") == "unnamed"
        assert sanitize_filename("...") == "unnamed"


# ─── Imports ───
class TestImports:
    def test_all(self):
        from app.security import (
            DEFAULT_HEADERS,
            MaskingEngine,
            PIICategory,
            PIIDetector,
            SecretMatch,
            SecretScanner,
            SecretType,
            SecurityHeaders,
            mask_dict,
            mask_pii,
            mask_string,
            sanitize_filename,
            sanitize_html,
            sanitize_path,
            sanitize_sql_identifier,
            scan_text,
        )
        assert all([
            MaskingEngine, mask_string, mask_dict, mask_pii,
            PIIDetector, PIICategory, PIIMatch,
            SecurityHeaders, DEFAULT_HEADERS,
            SecretScanner, SecretType, SecretMatch, scan_text,
            sanitize_html, sanitize_sql_identifier, sanitize_path, sanitize_filename,
        ])
