"""Tests for LLM enhancement modules - Batch 3 (Round 30)."""
from __future__ import annotations

import asyncio
import pytest

from app.core.exceptions import LLMConnectionError
from app.infrastructure.llm.cache import LLMCache
from app.infrastructure.llm.circuit import (
    CircuitBreaker,
    CircuitConfig,
    CircuitState,
)
from app.infrastructure.llm.mock import MockProvider, _analyze_audit_text
from app.infrastructure.llm.prompts import (
    AUDIT_DOCUMENT_ANALYZER,
    REGULATION_MATCHER,
    TEMPLATES,
    get_template,
    list_templates,
    register_template,
)
from app.infrastructure.llm.retry import RetryConfig, compute_delay, retry_async
from app.infrastructure.llm.router import LLMRouter
from app.infrastructure.llm.types import (
    ChatRequest,
    EmbeddingResponse,
    LLMResponse,
    Message,
    Usage,
)
from app.infrastructure.llm.usage import (
    PRICING_USD_PER_1K,
    UsageTracker,
    get_usage_tracker,
    reset_usage_tracker,
)


# ─── Types ───
class TestMessage:
    def test_system_user_assistant(self):
        assert Message.system("a").role == "system"
        assert Message.user("a").role == "user"
        assert Message.assistant("a").role == "assistant"

    def test_to_dict_minimal(self):
        m = Message(role="user", content="hi")
        d = m.to_dict()
        assert d == {"role": "user", "content": "hi"}

    def test_to_dict_with_name(self):
        m = Message(role="tool", content="x", name="fn", tool_call_id="1")
        d = m.to_dict()
        assert d["name"] == "fn"
        assert d["tool_call_id"] == "1"


class TestUsage:
    def test_add(self):
        u1 = Usage(prompt_tokens=10, completion_tokens=20, total_tokens=30)
        u2 = Usage(prompt_tokens=5, completion_tokens=10, total_tokens=15)
        u = u1 + u2
        assert u.prompt_tokens == 15
        assert u.total_tokens == 45


class TestLLMResponse:
    def test_to_dict(self):
        r = LLMResponse(content="hi", model="gpt-4", provider="openai")
        d = r.to_dict()
        assert d["content"] == "hi"
        assert d["model"] == "gpt-4"
        assert d["cached"] is False


class TestEmbeddingResponse:
    def test_dimension_auto(self):
        e = EmbeddingResponse(vector=[0.1, 0.2, 0.3])
        assert e.dimension == 3


# ─── Circuit Breaker ───
class TestCircuitBreaker:
    @pytest.mark.asyncio
    async def test_closed_allows_requests(self):
        cb = CircuitBreaker("test", CircuitConfig(failure_threshold=2))
        assert cb.allow_request() is True
        assert cb.stats.state == CircuitState.CLOSED

    @pytest.mark.asyncio
    async def test_opens_after_threshold(self):
        cb = CircuitBreaker("test", CircuitConfig(failure_threshold=2, timeout_seconds=0.5))
        await cb.record_failure()
        assert cb.stats.state == CircuitState.CLOSED
        await cb.record_failure()
        assert cb.stats.state == CircuitState.OPEN
        assert cb.allow_request() is False

    @pytest.mark.asyncio
    async def test_half_open_after_timeout(self):
        cb = CircuitBreaker("test", CircuitConfig(failure_threshold=1, timeout_seconds=0.1))
        await cb.record_failure()
        assert cb.stats.state == CircuitState.OPEN
        await asyncio.sleep(0.15)
        assert cb.allow_request() is True

    @pytest.mark.asyncio
    async def test_call_success(self):
        cb = CircuitBreaker("test")

        async def ok():
            return 42

        result = await cb.call(ok)
        assert result == 42
        assert cb.stats.total_calls == 1

    @pytest.mark.asyncio
    async def test_call_failure(self):
        cb = CircuitBreaker("test", CircuitConfig(failure_threshold=10))

        async def fail():
            raise ValueError("nope")

        with pytest.raises(ValueError):
            await cb.call(fail)
        assert cb.stats.total_failures == 1


# ─── Retry ───
class TestRetry:
    def test_compute_delay_grows(self):
        cfg = RetryConfig(initial_delay=1.0, exponential_base=2.0, jitter=0.0)
        d0 = compute_delay(0, cfg)
        d1 = compute_delay(1, cfg)
        d2 = compute_delay(2, cfg)
        assert d0 == 1.0
        assert d1 == 2.0
        assert d2 == 4.0

    def test_compute_delay_caps(self):
        cfg = RetryConfig(initial_delay=1.0, exponential_base=2.0, max_delay=5.0, jitter=0.0)
        d10 = compute_delay(10, cfg)
        assert d10 == 5.0

    @pytest.mark.asyncio
    async def test_retry_async_success(self):
        calls = {"n": 0}

        async def flaky():
            calls["n"] += 1
            if calls["n"] < 2:
                raise ValueError("transient")
            return "ok"

        result = await retry_async(flaky, config=RetryConfig(max_retries=3, initial_delay=0.01))
        assert result == "ok"
        assert calls["n"] == 2

    @pytest.mark.asyncio
    async def test_retry_async_exhausted(self):
        async def always_fail():
            raise ValueError("never")

        with pytest.raises(ValueError):
            await retry_async(always_fail, config=RetryConfig(max_retries=2, initial_delay=0.01))


# ─── Cache ───
class TestLLMCache:
    def test_miss_then_hit(self):
        c = LLMCache(max_size=10, default_ttl=60.0)
        msgs = [{"role": "user", "content": "hi"}]
        r = LLMResponse(content="hello", model="gpt-4")
        assert c.get(msgs, 0.1, "gpt-4") is None
        c.set(msgs, 0.1, "gpt-4", r)
        cached = c.get(msgs, 0.1, "gpt-4")
        assert cached is not None
        assert cached.cached is True
        assert cached.content == "hello"
        assert c.stats.hits == 1
        assert c.stats.misses == 1

    def test_ttl_expiry(self):
        c = LLMCache(max_size=10, default_ttl=0.05)
        msgs = [{"role": "user", "content": "x"}]
        c.set(msgs, 0.1, "gpt-4", LLMResponse(content="y"), ttl=0.05)
        import time
        time.sleep(0.1)
        assert c.get(msgs, 0.1, "gpt-4") is None

    def test_lru_eviction(self):
        c = LLMCache(max_size=2, default_ttl=60.0)
        for i in range(3):
            c.set([{"role": "user", "content": str(i)}], 0.1, "gpt-4", LLMResponse(content=str(i)))
        assert c.stats.evictions == 1
        assert len(c._store) == 2

    def test_disabled_cache(self):
        c = LLMCache(enabled=False)
        msgs = [{"role": "user", "content": "x"}]
        c.set(msgs, 0.1, "gpt-4", LLMResponse(content="y"))
        assert c.get(msgs, 0.1, "gpt-4") is None


# ─── Prompts ───
class TestPrompts:
    def test_audit_document_analyzer_renders(self):
        system, user = AUDIT_DOCUMENT_ANALYZER.render(document_text="abc")
        assert "审计专家" in system
        assert "abc" in user
        assert "化整为零" in user

    def test_get_template(self):
        t = get_template("regulation_matcher")
        assert t is REGULATION_MATCHER

    def test_get_template_unknown(self):
        with pytest.raises(KeyError):
            get_template("nope")

    def test_register_template(self):
        from app.infrastructure.llm.prompts import PromptTemplate
        t = PromptTemplate(name="custom", version="1.0", system="x", user_template="{q}")
        register_template(t, overwrite=True)
        assert "custom" in TEMPLATES

    def test_list_templates(self):
        lst = list_templates()
        assert len(lst) >= 4
        assert all("name" in t for t in lst)


# ─── Mock Provider ───
class TestMockProvider:
    @pytest.mark.asyncio
    async def test_chat_basic(self):
        p = MockProvider()
        out = await p.chat([{"role": "user", "content": "hi"}])
        assert "hi" in out or "已处理" in out

    @pytest.mark.asyncio
    async def test_chat_audit_text(self):
        p = MockProvider()
        out = await p.chat([{"role": "user", "content": "审计材料:化整为零规避招标"}])
        assert "化整为零规避招标" in out

    @pytest.mark.asyncio
    async def test_chat_regulation(self):
        p = MockProvider()
        out = await p.chat([{"role": "user", "content": "请告诉我相关法规"}])
        assert "regulations" in out

    @pytest.mark.asyncio
    async def test_stream(self):
        p = MockProvider()
        chunks = []
        async for c in p.chat_stream([{"role": "user", "content": "审计分析"}]):
            chunks.append(c)
        assert len(chunks) > 0
        assert "".join(chunks)  # non-empty

    @pytest.mark.asyncio
    async def test_embed(self):
        p = MockProvider()
        vec = await p.embed("hello")
        assert len(vec) == 384

    @pytest.mark.asyncio
    async def test_error_rate(self):
        p = MockProvider(error_rate=1.0)
        with pytest.raises(Exception):
            await p.chat([{"role": "user", "content": "x"}])

    def test_analyze_audit_text_helper(self):
        out = _analyze_audit_text("白条入账200万元")
        assert "白条入账" in out
        out2 = _analyze_audit_text("无明显问题")
        assert "未识别" in out2


# ─── Router ───
class TestLLMRouter:
    @pytest.mark.asyncio
    async def test_register_and_chat(self):
        r = LLMRouter()
        p1 = MockProvider(name="p1", default_response="from-p1")
        r.register("p1", p1, priority=0)
        out = await r.chat([{"role": "user", "content": "hi"}])
        assert out == "from-p1"

    @pytest.mark.asyncio
    async def test_fallback_chain(self):
        r = LLMRouter()
        p1 = MockProvider(name="p1", error_rate=1.0)
        p2 = MockProvider(name="p2", default_response="from-p2")
        r.register("p1", p1, priority=0)
        r.register("p2", p2, priority=10)
        out = await r.chat([{"role": "user", "content": "hi"}])
        assert out == "from-p2"

    @pytest.mark.asyncio
    async def test_all_fail_raises(self):
        r = LLMRouter()
        r.register("p1", MockProvider(error_rate=1.0))
        r.register("p2", MockProvider(error_rate=1.0))
        with pytest.raises(LLMConnectionError):
            await r.chat([{"role": "user", "content": "x"}])

    @pytest.mark.asyncio
    async def test_disable(self):
        r = LLMRouter()
        r.register("p1", MockProvider(name="p1", default_response="a"))
        r.disable("p1")
        with pytest.raises(LLMConnectionError):
            await r.chat([{"role": "user", "content": "x"}])

    def test_list_providers(self):
        r = LLMRouter()
        r.register("p1", MockProvider())
        r.register("p2", MockProvider())
        lst = r.list_providers()
        assert len(lst) == 2
        assert lst[0]["name"] == "p1"  # priority 0

    def test_snapshot(self):
        r = LLMRouter()
        r.register("p1", MockProvider())
        s = r.snapshot()
        assert "providers" in s


# ─── Usage Tracker ───
class TestUsageTracker:
    def setup_method(self):
        reset_usage_tracker()

    def teardown_method(self):
        reset_usage_tracker()

    def test_record(self):
        t = get_usage_tracker()
        t.record("openai", "gpt-4", prompt_tokens=100, completion_tokens=50, duration_ms=200)
        snap = t.snapshot()
        assert snap["global"]["total_tokens"] == 150
        assert snap["global"]["call_count"] == 1
        assert "openai/gpt-4" in snap["by_model"]

    def test_cost_estimation(self):
        t = get_usage_tracker()
        cost = t.estimate_cost_usd("gpt-4", prompt_tokens=1000, completion_tokens=500)
        # gpt-4: 0.03/1K input + 0.06/1K output = 0.03 + 0.03 = 0.06
        assert abs(cost - 0.06) < 0.001

    def test_cost_unknown_model(self):
        t = get_usage_tracker()
        assert t.estimate_cost_usd("unknown-model", 1000, 500) == 0.0

    def test_reset(self):
        t = get_usage_tracker()
        t.record("openai", "gpt-4", 10, 20, 0)
        t.reset()
        snap = t.snapshot()
        assert snap["global"]["call_count"] == 0


# ─── Imports sanity ───
class TestImports:
    def test_all_imports(self):
        from app.infrastructure.llm import (
            Message,
            LLMResponse,
            Usage,
            ChatRequest,
            CircuitBreaker,
            CircuitConfig,
            CircuitState,
            RetryConfig,
            retry_async,
            LLMCache,
            UsageTracker,
            get_usage_tracker,
            MockProvider,
            LLMRouter,
            AUDIT_DOCUMENT_ANALYZER,
            REGULATION_MATCHER,
            get_template,
        )
        assert all([
            Message, LLMResponse, Usage, ChatRequest,
            CircuitBreaker, CircuitConfig, CircuitState,
            RetryConfig, retry_async, LLMCache,
            UsageTracker, get_usage_tracker, MockProvider,
            LLMRouter, AUDIT_DOCUMENT_ANALYZER, REGULATION_MATCHER, get_template,
        ])
