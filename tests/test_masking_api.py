"""MT-4 — 数据脱敏和 PII 检测 API 测试。"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


# ─── 认证测试 ───

def test_mask_requires_auth(client):
    """/masking/mask 不带 token 必须 401。"""
    payload = {"data": {"phone": "13812345678"}}
    r = client.post("/api/v1/masking/mask", json=payload)
    assert r.status_code == 401


def test_detect_requires_auth(client):
    """/masking/detect 不带 token 必须 401。"""
    payload = {"data": {"phone": "13812345678"}}
    r = client.post("/api/v1/masking/detect", json=payload)
    assert r.status_code == 401


def test_rules_requires_auth(client):
    """/masking/rules 不带 token 必须 401。"""
    r = client.get("/api/v1/masking/rules")
    assert r.status_code == 401


def test_test_endpoint_requires_auth(client):
    """/masking/test 不带 token 必须 401。"""
    payload = {"sample_data": {"phone": "13812345678"}}
    r = client.post("/api/v1/masking/test", json=payload)
    assert r.status_code == 401


# ─── POST /mask 数据脱敏测试 ───

def test_mask_phone(client, auth_headers):
    """测试手机号脱敏。"""
    payload = {
        "data": {"phone": "13812345678", "name": "张三"},
        "deep": True
    }
    r = client.post("/api/v1/masking/mask", json=payload, headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    assert "masked_data" in data
    assert "fields_masked" in data
    assert "original_type" in data
    # 手机号应该被脱敏
    assert data["masked_data"]["phone"] != "13812345678"
    assert "****" in data["masked_data"]["phone"] or "***" in data["masked_data"]["phone"]


def test_mask_id_card(client, auth_headers):
    """测试身份证号脱敏。"""
    payload = {
        "data": {"id_card": "110101199001011234"},
        "deep": True
    }
    r = client.post("/api/v1/masking/mask", json=payload, headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    # 身份证应该被脱敏
    assert data["masked_data"]["id_card"] != "110101199001011234"


def test_mask_email(client, auth_headers):
    """测试邮箱脱敏。"""
    payload = {
        "data": {"email": "john.doe@example.com"},
        "deep": True
    }
    r = client.post("/api/v1/masking/mask", json=payload, headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    # 邮箱应该被脱敏
    assert data["masked_data"]["email"] != "john.doe@example.com"


def test_mask_nested_structure(client, auth_headers):
    """测试嵌套结构脱敏。"""
    payload = {
        "data": {
            "user": {
                "name": "张三",
                "contact": {
                    "phone": "13812345678",
                    "email": "test@example.com"
                }
            }
        },
        "deep": True
    }
    r = client.post("/api/v1/masking/mask", json=payload, headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    # 嵌套结构应该被递归脱敏
    assert data["masked_data"]["user"]["contact"]["phone"] != "13812345678"


def test_mask_list(client, auth_headers):
    """测试列表数据脱敏。"""
    payload = {
        "data": [
            {"phone": "13812345678"},
            {"phone": "13987654321"}
        ],
        "deep": True
    }
    r = client.post("/api/v1/masking/mask", json=payload, headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    # 列表中的手机号应该被脱敏
    assert data["masked_data"][0]["phone"] != "13812345678"
    assert data["masked_data"][1]["phone"] != "13987654321"


def test_mask_missing_data_field(client, auth_headers):
    """测试缺少 data 字段返回 400。"""
    payload = {"deep": True}
    r = client.post("/api/v1/masking/mask", json=payload, headers=auth_headers)
    assert r.status_code == 400
    body = r.json()
    assert "缺少 data 字段" in body.get("message", "")


def test_mask_string_data(client, auth_headers):
    """测试字符串数据脱敏。"""
    payload = {
        "data": "联系电话：13812345678",
        "deep": True
    }
    r = client.post("/api/v1/masking/mask", json=payload, headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    assert data["original_type"] == "str"


# ─── POST /detect PII 检测测试 ───

def test_detect_phone(client, auth_headers):
    """测试检测手机号。"""
    payload = {
        "data": {"phone": "13812345678"}
    }
    r = client.post("/api/v1/masking/detect", json=payload, headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    assert "total_matches" in data
    assert "matches" in data
    assert "categories_found" in data
    # 应该检测到手机号
    assert data["total_matches"] > 0
    assert any(m["category"] == "phone" for m in data["matches"])


def test_detect_multiple_pii(client, auth_headers):
    """测试检测多种 PII。"""
    payload = {
        "data": {
            "phone": "13812345678",
            "id_card": "110101199001011234",
            "email": "test@example.com"
        }
    }
    r = client.post("/api/v1/masking/detect", json=payload, headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    # 应该检测到多种 PII
    assert data["total_matches"] >= 2
    categories = set(m["category"] for m in data["matches"])
    assert "phone" in categories or "id_card" in categories or "email" in categories


def test_detect_nested_structure(client, auth_headers):
    """测试嵌套结构 PII 检测。"""
    payload = {
        "data": {
            "user": {
                "name": "张三",
                "contact": {
                    "phone": "13812345678",
                    "email": "test@example.com"
                }
            }
        }
    }
    r = client.post("/api/v1/masking/detect", json=payload, headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    # 应该递归检测到 PII
    assert data["total_matches"] > 0


def test_detect_no_pii(client, auth_headers):
    """测试无 PII 数据。"""
    payload = {
        "data": {"name": "测试项目", "description": "普通描述"}
    }
    r = client.post("/api/v1/masking/detect", json=payload, headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    # 可能没有检测到 PII
    assert data["total_matches"] == 0 or len(data["matches"]) == 0


def test_detect_missing_data_field(client, auth_headers):
    """测试缺少 data 字段返回 400。"""
    payload = {}
    r = client.post("/api/v1/masking/detect", json=payload, headers=auth_headers)
    assert r.status_code == 400
    body = r.json()
    assert "缺少 data 字段" in body.get("message", "")


# ─── GET /rules 脱敏规则列表测试 ───

def test_list_rules(client, auth_headers):
    """测试获取脱敏规则列表。"""
    r = client.get("/api/v1/masking/rules", headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    assert "rules" in data
    assert "pii_categories" in data
    assert "secret_keys" in data
    # 规则列表不应为空
    assert len(data["rules"]) > 0
    # 每个规则应有必要字段
    for rule in data["rules"]:
        assert "category" in rule
        assert "description" in rule
        assert "example_input" in rule
        assert "example_output" in rule


def test_rules_contains_phone_rule(client, auth_headers):
    """测试规则列表包含手机号规则。"""
    r = client.get("/api/v1/masking/rules", headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    data = body["data"]
    # 应该包含手机号规则
    phone_rules = [rule for rule in data["rules"] if rule["category"] == "phone"]
    assert len(phone_rules) > 0


def test_rules_pii_categories(client, auth_headers):
    """测试 PII 类别列表。"""
    r = client.get("/api/v1/masking/rules", headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    data = body["data"]
    # PII 类别不应为空
    assert len(data["pii_categories"]) > 0
    # 每个类别应有 value 和 name
    for cat in data["pii_categories"]:
        assert "value" in cat
        assert "name" in cat


# ─── POST /test 脱敏测试端点测试 ───

def test_test_endpoint_basic(client, auth_headers):
    """测试脱敏测试端点基本功能。"""
    payload = {
        "sample_data": {
            "phone": "13812345678",
            "name": "张三"
        }
    }
    r = client.post("/api/v1/masking/test", json=payload, headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    assert "original" in data
    assert "masked" in data
    assert "pii_detected" in data
    assert "summary" in data
    # 原始数据应保持不变
    assert data["original"]["phone"] == "13812345678"
    # 脱敏后数据应该改变
    assert data["masked"]["phone"] != "13812345678"


def test_test_endpoint_with_categories_filter(client, auth_headers):
    """测试带类别过滤的脱敏测试。"""
    payload = {
        "sample_data": {
            "phone": "13812345678",
            "id_card": "110101199001011234"
        },
        "categories": ["phone"]
    }
    r = client.post("/api/v1/masking/test", json=payload, headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    # 应该检测到 PII
    assert len(data["pii_detected"]) > 0


def test_test_endpoint_invalid_category(client, auth_headers):
    """测试无效类别返回 400。"""
    payload = {
        "sample_data": {"phone": "13812345678"},
        "categories": ["invalid_category"]
    }
    r = client.post("/api/v1/masking/test", json=payload, headers=auth_headers)
    assert r.status_code == 400
    body = r.json()
    assert "未知的 PII 类别" in body.get("message", "")


def test_test_endpoint_missing_sample_data(client, auth_headers):
    """测试缺少 sample_data 字段返回 400。"""
    payload = {"categories": ["phone"]}
    r = client.post("/api/v1/masking/test", json=payload, headers=auth_headers)
    assert r.status_code == 400
    body = r.json()
    assert "缺少 sample_data 字段" in body.get("message", "")


def test_test_endpoint_summary(client, auth_headers):
    """测试脱敏测试摘要信息。"""
    payload = {
        "sample_data": {
            "phone": "13812345678",
            "email": "test@example.com"
        }
    }
    r = client.post("/api/v1/masking/test", json=payload, headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    data = body["data"]
    # 摘要应包含检测数量和脱敏数量
    assert "检测到" in data["summary"]
    assert "脱敏了" in data["summary"]


# ─── 边界情况测试 ───

def test_mask_empty_dict(client, auth_headers):
    """测试空字典脱敏。"""
    payload = {"data": {}}
    r = client.post("/api/v1/masking/mask", json=payload, headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    assert data["masked_data"] == {}


def test_mask_empty_list(client, auth_headers):
    """测试空列表脱敏。"""
    payload = {"data": []}
    r = client.post("/api/v1/masking/mask", json=payload, headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    assert data["masked_data"] == []


def test_detect_empty_data(client, auth_headers):
    """测试空数据 PII 检测。"""
    payload = {"data": {}}
    r = client.post("/api/v1/masking/detect", json=payload, headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    assert data["total_matches"] == 0


def test_mask_bank_card(client, auth_headers):
    """测试银行卡号脱敏。"""
    payload = {
        "data": {"bank_card": "6222021234567890123"}
    }
    r = client.post("/api/v1/masking/mask", json=payload, headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    # 银行卡号应该被脱敏
    assert data["masked_data"]["bank_card"] != "6222021234567890123"


def test_mask_password_key(client, auth_headers):
    """测试敏感 key 脱敏。"""
    payload = {
        "data": {"password": "my_secret_password"}
    }
    r = client.post("/api/v1/masking/mask", json=payload, headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    # password 字段应该被脱敏为 [REDACTED]
    assert data["masked_data"]["password"] == "[REDACTED]"
