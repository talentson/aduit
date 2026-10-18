"""LLM 输出的结构契约 + 截断可见化（计划 Phase 1 Task 2，承接 Task 1 / N16）。

这些用例守的是两件事：
1. 模型返回的 JSON 必须先过 schema 才允许变成审计结论。此前 ai_service 只做
   json.loads + .get()，字段缺失、severity 拼错、issues 不是列表都会照单全收；
2. 只喂了前 _MAX_LLM_CHARS 个字的长文档，必须在结果里显式标记 truncated，
   否则"读了一半"的结论会被审计员当成覆盖全文的结论。
"""
from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from app.services.ai_service import AIService
from app.services.schemas_ai import AIAnalysisPayload


def test_rejects_non_object_json() -> None:
    with pytest.raises(ValidationError):
        AIAnalysisPayload.model_validate_json("[1, 2, 3]")


def test_rejects_unknown_severity() -> None:
    with pytest.raises(ValidationError):
        AIAnalysisPayload.model_validate_json(
            '{"issues": [{"issue": "x", "severity": "catastrophic"}]}'
        )


def test_accepts_minimal_and_normalizes_case() -> None:
    p = AIAnalysisPayload.model_validate_json(
        '{"issues": [{"issue": "白条入账", "severity": "HIGH"}], "summary": "s"}'
    )
    assert p.issues[0].severity == "high"
    assert p.risk_level == "medium"  # 缺省值


def test_rejects_issues_that_is_not_a_list() -> None:
    """模型把 issues 写成一句话（"见下文"）时不得静默通过。"""
    with pytest.raises(ValidationError):
        AIAnalysisPayload.model_validate_json('{"issues": "见下文", "summary": "s"}')


def test_rejects_issue_item_that_is_not_an_object() -> None:
    with pytest.raises(ValidationError):
        AIAnalysisPayload.model_validate_json('{"issues": ["白条入账"]}')


def test_rejects_issue_shorter_than_min_length() -> None:
    """issue 只有 1 个字（低于 min_length=2）不是一条可审计的结论。"""
    with pytest.raises(ValidationError):
        AIAnalysisPayload.model_validate_json('{"issues": [{"issue": "票"}]}')


def test_rejects_non_finite_amount() -> None:
    """Infinity/NaN/1e400 会在 JSONResponse(allow_nan=False) 序列化时抛错
    导致接口 500，必须在契约层就整次拒绝。"""
    for literal in ("Infinity", "-Infinity", "NaN", "1e400"):
        payload = (
            '{"issues": [{"issue": "虚开发票", "severity": "high", "amount": '
            + literal
            + "}]}"
        )
        with pytest.raises(ValidationError):
            AIAnalysisPayload.model_validate_json(payload)


def test_rejects_bool_amount() -> None:
    """宽松模式会把 true/false 折成 1.0/0.0，等于凭空造出一个金额；
    布尔不是金额，必须拒绝而不是折算。"""
    with pytest.raises(ValidationError):
        AIAnalysisPayload.model_validate_json(
            '{"issues": [{"issue": "虚开发票", "amount": true}]}'
        )
    with pytest.raises(ValidationError):
        AIAnalysisPayload.model_validate_json(
            '{"issues": [{"issue": "虚开发票", "amount": false}]}'
        )


def test_normalizes_whitespace_padded_enums() -> None:
    """" HIGH " / " Low " 这类带首尾空白的枚举值先 strip 再归一化。"""
    p = AIAnalysisPayload.model_validate_json(
        '{"issues": [{"issue": "白条入账", "severity": " HIGH "}],'
        ' "risk_level": " Low "}'
    )
    assert p.issues[0].severity == "high"
    assert p.risk_level == "low"


def test_minimal_issue_dumps_without_optional_keys() -> None:
    """缺省的可选字段必须在 dict 里整体缺席（而不是落成 ""/None）：消费方用
    .get(key, "未分类") 取兜底标签，键存在但为空会击穿兜底。"""
    p = AIAnalysisPayload.model_validate_json('{"issues": [{"issue": "白条入账"}]}')
    assert [i.model_dump(exclude_none=True) for i in p.issues] == [
        {"issue": "白条入账", "severity": "medium"}
    ]


class _FakeLLM:
    """替 LLMManager 回答一次，返回一段固定的"模型输出"。"""

    def __init__(self, content: str, provider_name: str = "deepseek") -> None:
        self.provider_name = provider_name
        # Task 1 的真实来源字段：契约违规时上层仍然要如实报出 provider
        self.last_provider = provider_name
        self._content = content

    async def chat(self, messages, **kwargs):
        return self._content


async def test_contract_violating_llm_output_never_becomes_summary() -> None:
    """severity 非法 → 整次模型输出作废，退回规则引擎，原文不得进 summary。"""
    bad = (
        '{"issues": [{"issue": "虚开发票", "severity": "catastrophic"}],'
        ' "summary": "整体风险可控，无需整改", "risk_level": "low"}'
    )
    result = await AIService(llm=_FakeLLM(bad)).analyze_document(
        "本期发生大额现金支付，超过使用限额。"
    )
    assert result["source"] == "rule_engine"
    assert "整体风险可控" not in result["summary"], "未经校验的模型文本不得充当审计结论"
    assert result["risk_level"] != "low", "模型自报的 low 不得覆盖规则引擎判断"
    assert result["provenance"]["llm_provider"] == "deepseek"


async def test_contract_compliant_llm_output_is_normalized() -> None:
    good = (
        '{"issues": [{"issue": "虚开发票", "severity": "HIGH", "amount": 12.5}],'
        ' "summary": "发现 1 项高风险问题", "risk_level": "HIGH"}'
    )
    result = await AIService(llm=_FakeLLM(good)).analyze_document(
        "本期收到一张发票，品名为办公用品。"
    )
    assert result["source"] in {"llm", "hybrid"}
    assert result["summary"] == "发现 1 项高风险问题"
    assert {i["severity"] for i in result["issues"]} == {"high"}
    assert result["risk_level"] == "high"
    assert result["truncated"] is False
    assert result["provenance"]["truncated"] is False


async def test_plain_prose_llm_reply_never_becomes_summary() -> None:
    """模型不返回 JSON、只回一句散文：必须退回规则引擎，散文不得进 summary
    （Task 2 删掉的旧分支正是把原文塞进 summary 的泄漏点）。"""
    prose = "整体风险可控，无需整改"
    result = await AIService(llm=_FakeLLM(prose)).analyze_document(
        "本期发生大额现金支付，超过使用限额。"
    )
    assert result["source"] == "rule_engine"
    assert prose not in result["summary"]


async def test_llm_with_no_issues_adopts_neither_prose_nor_risk_level() -> None:
    """F1 不变式：source=rule_engine 时 issues/summary/risk_level 必须全部出自
    规则引擎——模型成功但 issues 为空，其散文与自报风险等级都不得被采纳。"""
    empty = '{"issues": [], "summary": "整体风险可控，无需整改", "risk_level": "high"}'
    result = await AIService(llm=_FakeLLM(empty)).analyze_document(
        "本期正常办公采购流程完整。"
    )
    assert result["source"] == "rule_engine"
    assert "整体风险可控" not in result["summary"]
    # 规则引擎对该文本零发现：risk_level 应是规则引擎口径的 low，
    # 而不是模型自报的 high（修复前正是 high）。
    assert result["total_issues"] == 0
    assert result["risk_level"] == "low"


async def test_non_finite_amount_output_falls_back_and_response_serialises() -> None:
    """F2 端到端：模型返回 amount=Infinity → 整次作废退回规则引擎；结果必须
    能被 JSONResponse 的序列化口径（allow_nan=False）接受，否则
    POST /api/v1/analysis/analyze 直接 500。"""
    bad = (
        '{"issues": [{"issue": "虚开发票", "severity": "high", "amount": Infinity}],'
        ' "summary": "整体风险可控", "risk_level": "high"}'
    )
    result = await AIService(llm=_FakeLLM(bad)).analyze_document(
        "本期收到一张发票，品名为办公用品。"
    )
    assert result["source"] == "rule_engine"
    assert "整体风险可控" not in result["summary"]
    json.dumps(result, ensure_ascii=False, allow_nan=False)  # 不得抛 ValueError


async def test_llm_issue_missing_optional_fields_keeps_keys_absent() -> None:
    """F6：模型没给 category/description 等可选字段时，issue dict 里这些键
    必须缺席——报告生成用 .get("category", "未分类")，键存在但为空会渲染出
    空白分类。"""
    good = (
        '{"issues": [{"issue": "虚开发票", "severity": "high"}],'
        ' "summary": "发现 1 项高风险问题", "risk_level": "high"}'
    )
    result = await AIService(llm=_FakeLLM(good)).analyze_document(
        "本期收到一张发票，品名为办公用品。"
    )
    assert result["source"] in {"llm", "hybrid"}
    llm_item = next(i for i in result["issues"] if i.get("issue") == "虚开发票")
    for key in ("amount", "regulation_basis", "category", "description"):
        assert key not in llm_item


def test_ai_analysis_marks_truncation(client, auth_headers) -> None:
    """长文档必须标记 truncated，否则审计员会以为结论覆盖全文。"""
    long_text = "白条入账" + ("填充" * 6000)
    r = client.post(
        "/api/v1/analysis/analyze",
        json={"document_text": long_text},
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text[:200]
    data = r.json()["data"]
    assert data["provenance"]["truncated"] is True
    assert data["truncated"] is True
    assert data["source"] in {"rule_engine", "llm", "hybrid"}
