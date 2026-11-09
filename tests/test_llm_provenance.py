"""LLM 结论来源必须真实（docs/KNOWN_GAPS.md N16、计划 Phase 1 Task 1）。

这些用例守的是三件事：
1. MockProvider 的正则命中不得自称 "llm"；
2. LLMManager 要能回答"这次到底是谁服务的"，降级到 mock 必须可见；
3. 生产环境不允许静默降级到 mock（宁可启动失败）。
"""
from __future__ import annotations

import json

import pytest

from app.core.config import Settings
from app.infrastructure.llm.manager import LLMManager
from app.infrastructure.llm.mock import _analyze_audit_text

_SECRET = "xK7v9Q3mP2nL8sR4tY6wZ1aB5cD0eF2gH4iJ6kM8nP0qS"


def test_mock_issues_are_not_labelled_as_llm() -> None:
    payload = json.loads(_analyze_audit_text("该项目存在化整为零、拆分标段行为"))
    issues = payload["issues"]
    assert issues, "前提：正则应命中，否则本用例无意义"
    assert all(i["source"] == "mock" for i in issues), issues
    assert all(i["source"] != "llm" for i in issues), "mock 结果不得自称 LLM"


def test_manager_exposes_last_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    """成功后 last_provider = 实际 provider 名。"""
    mgr = LLMManager(Settings(env="development", debug=True, secret_key=_SECRET))

    class OkProvider:
        provider_name = "ollama"

        async def chat(self, messages, **kwargs):
            return '{"issues": []}'

    mgr._primary = OkProvider()
    assert mgr.last_provider == "none"

    import asyncio

    asyncio.run(mgr._chat_with_fallback("chat", [{"role": "user", "content": "hi"}]))
    assert mgr.last_provider == "ollama"
    assert mgr.provenance() == {"llm_provider": "ollama", "used_mock": False}


def test_manager_marks_mock_after_auth_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    """认证错误降到 mock 时，last_provider 必须是 mock，而不是 openai。"""
    mgr = LLMManager(Settings(env="development", debug=True, secret_key=_SECRET))

    class BoomProvider:
        provider_name = "openai"

        async def chat(self, messages, **kwargs):
            raise RuntimeError("401 unauthorized")

    class FakeMock:
        provider_name = "mock"

        async def chat(self, messages, **kwargs):
            return '{"issues": []}'

    import asyncio

    mgr._primary = BoomProvider()
    monkeypatch.setattr(LLMManager, "_is_auth_error", staticmethod(lambda exc: True))
    monkeypatch.setattr(LLMManager, "_should_fallback_to_mock_on_auth_error", lambda self: True)
    import app.infrastructure.llm.mock as mock_mod

    monkeypatch.setattr(mock_mod, "MockProvider", FakeMock)
    asyncio.run(mgr._chat_with_fallback("chat", [{"role": "user", "content": "hi"}]))
    assert mgr.last_provider == "mock"
    assert mgr.provenance()["used_mock"] is True


def test_production_disables_silent_mock_fallback() -> None:
    # `_env_file=None`：仓库根目录的 .env 显式写了 LLM_AUTO_FALLBACK_TO_MOCK=true，
    # 不隔离 dotenv 的话这里测的是"本机配置"而不是"生产默认规则"。
    # R7 之后生产 + openai + 无 key 会在构造时就被拒绝（完成定义 #5），
    # 所以这条用例给一个 key —— 它守的是"不许静默降 mock"，不是 key 校验本身。
    s = Settings(
        _env_file=None,
        env="production",
        debug=False,
        secret_key=_SECRET,
        default_admin_password="ChangeMe!ProdPassw0rd123",
        cors_origins=["https://audit.example.gov.cn"],
        llm_provider="openai",
        deepseek_api_key="sk-production-placeholder-key-0123456789",
    )
    assert s.llm_auto_fallback_to_mock is False, "生产环境不得自动降到 mock"


def test_production_rejects_explicit_mock_fallback() -> None:
    """N37：生产环境显式打开 mock 降级必须拒绝启动。

    开发 `.env` 里带着 `LLM_AUTO_FALLBACK_TO_MOCK=true`，原样带到生产时
    默认值逻辑不会覆盖它；运行期一次 401 就可能把审计结论换成 canned 文本。
    """
    with pytest.raises(ValueError, match="LLM_AUTO_FALLBACK_TO_MOCK"):
        Settings(
            _env_file=None,
            env="production",
            debug=False,
            secret_key=_SECRET,
            default_admin_password="ChangeMe!ProdPassw0rd123",
            cors_origins=["https://audit.example.gov.cn"],
            llm_provider="openai",
            deepseek_api_key="sk-production-placeholder-key-0123456789",
            llm_auto_fallback_to_mock=True,
        )


def test_production_rejects_openai_without_key() -> None:
    """R7 / 完成定义 #5：无 key 的生产配置起不来（不再"活着但输出 canned 文本"）。

    与上一条配对：那条例免了 key，这条把 key 撤掉，必须炸。
    """
    with pytest.raises(ValueError, match="DEEPSEEK_API_KEY"):
        Settings(
            _env_file=None,
            env="production",
            debug=False,
            secret_key=_SECRET,
            default_admin_password="ChangeMe!ProdPassw0rd123",
            cors_origins=["https://audit.example.gov.cn"],
            llm_provider="openai",
            deepseek_api_key="",
        )


def test_dev_keeps_mock_fallback() -> None:
    s = Settings(_env_file=None, env="development", debug=True, secret_key=_SECRET)
    assert s.llm_auto_fallback_to_mock is True


def test_explicit_setting_wins_over_env_default() -> None:
    s = Settings(
        _env_file=None,
        env="development",
        debug=True,
        secret_key=_SECRET,
        llm_auto_fallback_to_mock=False,
    )
    assert s.llm_auto_fallback_to_mock is False


# ══════════════════════════════════════════════════════════════════
# 批 2 G3（终审 §(A) N18 / KNOWN_GAPS N40）：技能通道是 N16 那条规矩的
# **第二条路**。旧形状：`json.loads` + `.get()`（非 JSON 时把模型散文
# 直接当成 llm_summary）、`llm_used=True` 只看"manager 存在"、
# `source:"llm"` 于是成了 mock 输出的标签、两处硬编码 [:8000] 截断不标记。
# ══════════════════════════════════════════════════════════════════

_GOOD_PAYLOAD = (
    '{"issues": [{"issue": "模型识别出的围标串标", "severity": "high"}],'
    ' "summary": "模型总结：存在串标风险", "risk_level": "high"}'
)


class _FakeManager:
    """假 LLMManager：只回答"这次是谁服务的"与"返回什么文本"。

    `last_provider` 在 chat 之后才被读，所以这里在 chat 里赋值 ——
    与真实 manager(:153/:182/:196) 的时机一致。
    """

    def __init__(self, reply: str, provider: str) -> None:
        self.reply = reply
        self.provider = provider
        self.last_provider = "none"

    async def chat(self, messages, **kwargs):  # noqa: ANN001, ANN002
        self.last_provider = self.provider
        return self.reply


class _BoomManager:
    provider_name = "openai"
    last_provider = "none"

    async def chat(self, messages, **kwargs):  # noqa: ANN001, ANN002
        self.last_provider = "none"
        raise RuntimeError("provider 挂了")


class _FakeContainer:
    def __init__(self, ai_service) -> None:
        self._ai = ai_service

    def ai_service(self):
        return self._ai


def _run_analysis(reply: str, provider: str, text: str) -> dict:
    import asyncio

    from app.services.ai_service import AIService
    from app.skills.audit_skills import DocumentAnalysisSkill
    from app.skills.base import SkillContext

    ai = AIService(llm=_FakeManager(reply, provider))
    ctx = SkillContext(query="分析这份文档", documents=[{"content": text}], container=_FakeContainer(ai))
    result = asyncio.run(DocumentAnalysisSkill().execute(ctx))
    assert result.success, result.error
    return result.data


def test_skill_channel_never_labels_mock_output_as_llm() -> None:
    """mock 服务出来的结论必须标 rule_engine/mock，一个 llm 字样都不许出现。"""
    data = _run_analysis(
        _GOOD_PAYLOAD, "mock",
        "该项目存在化整为零规避招标，另有超概算情形，涉及金额 300万元",
    )
    assert data["llm_provider"] == "mock"
    assert data["provenance"]["used_mock"] is True
    assert data["source"] == "rule_engine", f"mock 服务却标成 {data['source']!r}：这就是 N18"
    assert "模型总结" not in data["summary"], "mock 的 summary 不许借道进入结论字段"
    assert all(i.get("issue") != "模型识别出的围标串标" for i in data["issues"])


def test_skill_channel_labels_a_real_llm_and_its_summary() -> None:
    """另一半：真 provider 服务且契约过了，才允许 llm/hybrid 并采纳模型 summary。"""
    data = _run_analysis(_GOOD_PAYLOAD, "deepseek", "该项目存在化整为零规避招标")
    assert data["source"] == "hybrid", "规则也命中了，必须如实写 hybrid"
    assert "模型总结" in data["summary"]
    assert any(i.get("issue") == "模型识别出的围标串标" for i in data["issues"])

    only_llm = _run_analysis(_GOOD_PAYLOAD, "deepseek", "这份材料写的是日常办公用品领用记录")
    assert only_llm["source"] == "llm", f"规则没命中、模型命中时应为 llm：{only_llm['source']!r}"


def test_skill_channel_discards_contract_violating_prose() -> None:
    """非 JSON 的模型回答：旧写法会把它 strip 之后当 llm_summary 印出去。"""
    data = _run_analysis("模型觉得这份材料没什么问题，建议人工看看。", "deepseek", "白条入账")
    assert data["source"] == "rule_engine"
    assert "模型觉得" not in data["summary"], "原始散文不得借 summary 变成审计结论（N40）"
    assert "模型觉得" not in str(data["issues"])


def test_skill_channel_marks_the_truncation_and_actually_cuts() -> None:
    """截断必须**又切又标**：前半段之外的规则命中不许出现，而 truncated 要为真。"""
    from app.services.ai_service import _MAX_LLM_CHARS

    head = "超概算" + "A" * (_MAX_LLM_CHARS - 3)
    text = head + "该项目存在化整为零规避招标"
    data = _run_analysis(_GOOD_PAYLOAD, "none", text)
    assert data["truncated"] is True
    assert data["max_llm_chars"] == _MAX_LLM_CHARS
    assert data["provenance"]["truncated"] is True
    assert not any("化整为零" in str(i.get("issue", "")) for i in data["issues"]), (
        "截断之外的模式被读到了，说明 [:8000] 的字面量还留在某处"
    )

    short = _run_analysis(_GOOD_PAYLOAD, "none", "白条入账")
    assert short["truncated"] is False


def test_skill_chat_fallback_source_is_truthful() -> None:
    """`ai_service.py:821` 那一行：标签过去挂在"self.llm 存在"上，不是挂在服务方上。"""
    import asyncio

    from app.services.ai_service import AIService

    served = AIService(llm=_FakeManager("回答正文", "mock"))
    out = asyncio.run(served.skill_chat("什么是化整为零"))
    assert out["source"] == "mock", out["source"]
    assert out["provenance"] == {"llm_provider": "mock", "used_mock": True}

    real = AIService(llm=_FakeManager("回答正文", "deepseek"))
    assert asyncio.run(real.skill_chat("什么是化整为零"))["source"] == "llm"

    broken = AIService(llm=_BoomManager())
    fallen = asyncio.run(broken.skill_chat("什么是化整为零"))
    assert fallen["source"] == "fallback", fallen
    assert "AI 服务暂未配置或不可用" in fallen["response"] or fallen["response"], "降级文本要可读，不许空转"

    none_llm = AIService(llm=None)
    assert asyncio.run(none_llm.skill_chat("什么是化整为零"))["source"] == "fallback"
