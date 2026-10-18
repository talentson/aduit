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
