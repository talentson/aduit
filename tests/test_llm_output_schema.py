"""LLM 输出的结构契约 + 截断可见化（计划 Phase 1 Task 2，承接 Task 1 / N16）。

这些用例守的是两件事：
1. 模型返回的 JSON 必须先过 schema 才允许变成审计结论。此前 ai_service 只做
   json.loads + .get()，字段缺失、severity 拼错、issues 不是列表都会照单全收；
2. 只喂了前 _MAX_LLM_CHARS 个字的长文档，必须在结果里显式标记 truncated，
   否则"读了一半"的结论会被审计员当成覆盖全文的结论。
"""
from __future__ import annotations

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
