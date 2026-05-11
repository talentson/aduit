"""
Tests for LLM providers: Ollama, OpenAI, DeepSeek, Moonshot, Baidu, AuditWen.

All HTTP calls are mocked — no external dependencies needed.
"""

import json
import tenacity
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.exceptions import AIServiceException
from app.services.llm.providers.base import ModelConfig
from app.services.llm.providers.ollama import OllamaService
from app.services.llm.providers.openai import OpenAIService
from app.services.llm.providers.deepseek import DeepSeekService
from app.services.llm.providers.moonshot import MoonshotService
from app.services.llm.providers.baidu import BaiduService


BASE_CONFIG = ModelConfig(
    model_name="test-model",
    api_key="test-key",
    base_url="http://localhost:11434",
    max_tokens=4096,
    temperature=0.7,
    timeout=30,
)


def make_mock_response(status_code=200, json_data=None):
    """Create a mock httpx.Response with async json() method."""
    mock_resp = MagicMock()
    mock_resp.status_code = status_code
    mock_resp.text = json.dumps(json_data) if json_data else ""
    mock_resp.json = MagicMock(return_value=json_data or {})
    return mock_resp


def make_async_mock_client(response=None):
    """Create a mock async httpx.AsyncClient."""
    client = AsyncMock()
    client.post = AsyncMock(return_value=response or make_mock_response())
    return client


class _AsyncStreamCM:
    """Async context manager for mocking httpx.AsyncClient.stream().

    Python's async with protocol uses type(obj).__aenter__, not instance
    attributes, so MagicMock-based mocks silently fail. This class
    provides class-level __aenter__/__aexit__ that work correctly.
    """

    def __init__(self, response):
        self._response = response

    async def __aenter__(self):
        return self._response

    async def __aexit__(self, *exc):
        pass


def make_stream_cm(response):
    """Create a properly working async context manager mock for _client.stream()."""
    return MagicMock(return_value=_AsyncStreamCM(response))


# ── Ollama ──


class TestOllamaService:
    @pytest.fixture
    def service(self):
        s = OllamaService(BASE_CONFIG)
        s._client = make_async_mock_client(make_mock_response(
            200, {"message": {"content": "审计分析结果"}}
        ))
        return s

    @pytest.mark.asyncio
    async def test_chat_returns_content(self, service):
        result = await service.chat([{"role": "user", "content": "分析这个合同"}])
        assert result == "审计分析结果"

    @pytest.mark.asyncio
    async def test_chat_truncates_long_output(self, service):
        # Make response much longer than max_output_tokens*4
        service._client.post = AsyncMock(return_value=make_mock_response(
            200, {"message": {"content": "x" * 20000}}
        ))
        result = await service.chat([{"role": "user", "content": "hi"}])
        assert len(result) <= service.max_output_tokens * 4 + 3  # +3 for "..."

    @pytest.mark.asyncio
    async def test_chat_raises_on_http_error(self, service):
        service._client.post = AsyncMock(return_value=make_mock_response(500, {"error": "fail"}))
        with pytest.raises(tenacity.RetryError) as exc_info:
            await service.chat([{"role": "user", "content": "hi"}])
        assert "Ollama API error" in str(exc_info.value.last_attempt.exception())

    @pytest.mark.asyncio
    async def test_embed_returns_list(self, service):
        service._client.post = AsyncMock(return_value=make_mock_response(
            200, {"embedding": [0.1, 0.2, 0.3]}
        ))
        result = await service.embed("some text")
        assert isinstance(result, list)
        assert all(isinstance(x, float) for x in result)

    @pytest.mark.asyncio
    async def test_embed_raises_on_invalid_format(self, service):
        service._client.post = AsyncMock(return_value=make_mock_response(
            200, {"embedding": "not-a-list"}
        ))
        with pytest.raises(tenacity.RetryError) as exc_info:
            await service.embed("text")
        assert "Invalid embedding" in str(exc_info.value.last_attempt.exception())

    @pytest.mark.asyncio
    async def test_stream_chat_yields_content(self, service):
        lines = [
            json.dumps({"message": {"content": "审计"}}),
            json.dumps({"message": {"content": "结果"}}),
            "",
        ]

        async def mock_aiter_lines():
            for line in lines:
                yield line

        mock_stream_resp = make_mock_response(200)
        mock_stream_resp.aiter_lines = mock_aiter_lines
        service._client.stream = make_stream_cm(mock_stream_resp)

        result = ""
        async for token in service.stream_chat([{"role": "user", "content": "hi"}]):
            result += token
        assert result == "审计结果"

    @pytest.mark.asyncio
    async def test_chat_truncates_large_input(self, service):
        long_msg = {"role": "user", "content": "x" * 200000}
        service._client.post = AsyncMock(return_value=make_mock_response(
            200, {"message": {"content": "ok"}}
        ))
        result = await service.chat([long_msg])
        assert result == "ok"


# ── OpenAI ──


class TestOpenAIService:
    @pytest.fixture
    def service(self):
        s = OpenAIService(BASE_CONFIG)
        s._client = make_async_mock_client(make_mock_response(
            200, {"choices": [{"message": {"content": "OpenAI响应"}}]}
        ))
        return s

    @pytest.mark.asyncio
    async def test_chat_returns_content(self, service):
        result = await service.chat([{"role": "user", "content": "你好"}])
        assert result == "OpenAI响应"

    @pytest.mark.asyncio
    async def test_chat_raises_on_error(self, service):
        service._client.post = AsyncMock(return_value=make_mock_response(401, {"error": "unauth"}))
        with pytest.raises(tenacity.RetryError) as exc_info:
            await service.chat([{"role": "user", "content": "hi"}])
        assert "OpenAI API error" in str(exc_info.value.last_attempt.exception())

    @pytest.mark.asyncio
    async def test_embed_returns_list(self, service):
        service._client.post = AsyncMock(return_value=make_mock_response(
            200, {"data": [{"embedding": [0.5, 0.6]}]}
        ))
        result = await service.embed("text")
        assert result == [0.5, 0.6]

    @pytest.mark.asyncio
    async def test_stream_chat_yields_content(self, service):
        lines = [
            "data: " + json.dumps({"choices": [{"delta": {"content": "你好"}}]}),
            "data: " + json.dumps({"choices": [{"delta": {"content": "世界"}}]}),
            "data: [DONE]",
        ]

        async def mock_aiter_lines():
            for line in lines:
                yield line

        mock_stream_resp = make_mock_response(200)
        mock_stream_resp.aiter_lines = mock_aiter_lines
        service._client.stream = make_stream_cm(mock_stream_resp)

        result = ""
        async for token in service.stream_chat([{"role": "user", "content": "hi"}]):
            result += token
        assert result == "你好世界"


# ── DeepSeek ──


class TestDeepSeekService:
    @pytest.fixture
    def service(self):
        s = DeepSeekService(BASE_CONFIG)
        s._client = make_async_mock_client(make_mock_response(
            200, {"choices": [{"message": {"content": "DeepSeek响应"}}]}
        ))
        return s

    @pytest.mark.asyncio
    async def test_chat_returns_content(self, service):
        result = await service.chat([{"role": "user", "content": "hi"}])
        assert result == "DeepSeek响应"

    @pytest.mark.asyncio
    async def test_chat_raises_on_error(self, service):
        service._client.post = AsyncMock(return_value=make_mock_response(503, {}))
        with pytest.raises(tenacity.RetryError) as exc_info:
            await service.chat([{"role": "user", "content": "hi"}])
        assert "DeepSeek API error" in str(exc_info.value.last_attempt.exception())

    @pytest.mark.asyncio
    async def test_embed_returns_list(self, service):
        service._client.post = AsyncMock(return_value=make_mock_response(
            200, {"data": [{"embedding": [0.1, 0.2, 0.3]}]}
        ))
        result = await service.embed("text")
        assert result == [0.1, 0.2, 0.3]

    @pytest.mark.asyncio
    async def test_stream_chat_yields_content(self, service):
        lines = [
            "data: " + json.dumps({"choices": [{"delta": {"content": "A"}}]}),
            "data: " + json.dumps({"choices": [{"delta": {"content": "B"}}]}),
            "data: [DONE]",
        ]

        async def mock_aiter_lines():
            for line in lines:
                yield line

        mock_stream_resp = make_mock_response(200)
        mock_stream_resp.aiter_lines = mock_aiter_lines
        service._client.stream = make_stream_cm(mock_stream_resp)

        result = ""
        async for token in service.stream_chat([{"role": "user", "content": "hi"}]):
            result += token
        assert result == "AB"


# ── Moonshot ──


class TestMoonshotService:
    @pytest.fixture
    def service(self):
        s = MoonshotService(BASE_CONFIG)
        s._client = make_async_mock_client(make_mock_response(
            200, {"choices": [{"message": {"content": "Moonshot响应"}}]}
        ))
        return s

    @pytest.mark.asyncio
    async def test_chat_returns_content(self, service):
        result = await service.chat([{"role": "user", "content": "hi"}])
        assert result == "Moonshot响应"

    @pytest.mark.asyncio
    async def test_chat_raises_on_error(self, service):
        service._client.post = AsyncMock(return_value=make_mock_response(429, {}))
        with pytest.raises(tenacity.RetryError) as exc_info:
            await service.chat([{"role": "user", "content": "hi"}])
        assert "Moonshot API error" in str(exc_info.value.last_attempt.exception())

    @pytest.mark.asyncio
    async def test_embed_returns_list(self, service):
        service._client.post = AsyncMock(return_value=make_mock_response(
            200, {"data": [{"embedding": [0.9, 0.8]}]}
        ))
        result = await service.embed("text")
        assert result == [0.9, 0.8]

    @pytest.mark.asyncio
    async def test_stream_chat_yields_content(self, service):
        lines = [
            "data: " + json.dumps({"choices": [{"delta": {"content": "月之"}}]}),
            "data: " + json.dumps({"choices": [{"delta": {"content": "暗面"}}]}),
            "data: [DONE]",
        ]

        async def mock_aiter_lines():
            for line in lines:
                yield line

        mock_stream_resp = make_mock_response(200)
        mock_stream_resp.aiter_lines = mock_aiter_lines
        service._client.stream = make_stream_cm(mock_stream_resp)

        result = ""
        async for token in service.stream_chat([{"role": "user", "content": "hi"}]):
            result += token
        assert result == "月之暗面"


# ── Baidu ──


class TestBaiduService:
    @pytest.fixture
    def service(self):
        s = BaiduService(BASE_CONFIG)
        mock_resp = make_mock_response(200, {"result": "百度响应"})
        s._client = make_async_mock_client(mock_resp)
        s.access_token = "test-token"
        return s

    @pytest.mark.asyncio
    async def test_chat_returns_content(self, service):
        result = await service.chat([{"role": "user", "content": "hi"}])
        assert result == "百度响应"

    @pytest.mark.asyncio
    async def test_chat_raises_on_missing_result(self, service):
        service._client.post = AsyncMock(return_value=make_mock_response(
            200, {"error_code": 100, "error_msg": "fail"}
        ))
        with pytest.raises(tenacity.RetryError) as exc_info:
            await service.chat([{"role": "user", "content": "hi"}])
        assert "error_code" in str(exc_info.value.last_attempt.exception())

    @pytest.mark.asyncio
    async def test_embed_returns_list(self, service):
        service._client.post = AsyncMock(return_value=make_mock_response(
            200, {"data": [{"embedding": [0.3, 0.4]}]}
        ))
        result = await service.embed("text")
        assert result == [0.3, 0.4]

    @pytest.mark.asyncio
    async def test_embed_raises_on_missing_data(self, service):
        service._client.post = AsyncMock(return_value=make_mock_response(
            200, {"error_msg": "fail"}
        ))
        with pytest.raises(tenacity.RetryError) as exc_info:
            await service.embed("text")
        assert "error_msg" in str(exc_info.value.last_attempt.exception())

    @pytest.mark.asyncio
    async def test_token_refresh(self, service):
        service.access_token = None
        service._client.post = AsyncMock(return_value=make_mock_response(
            200, {"access_token": "new-token"}
        ))
        await service._refresh_token()
        assert service.access_token == "new-token"

    @pytest.mark.asyncio
    async def test_token_refresh_failure_logged(self, service):
        service.access_token = None
        service._client.post = AsyncMock(return_value=make_mock_response(500, {}))
        # Should not raise, just log and leave token as None
        await service._refresh_token()
        assert service.access_token is None


# ── AuditWen ──


class TestAuditWenService:
    """Tests for AuditWenService (Ollama-backed path, model_loaded=False)"""

    @pytest.fixture
    def service(self):
        from app.services.llm.providers.auditwen import AuditWenService

        # Use an Ollama-style model name so load_model() is a no-op
        cfg = ModelConfig(
            model_name="qwen2.5:8b",
            api_key="test-key",
            base_url="http://localhost:11434",
            max_tokens=4096,
            temperature=0.7,
            timeout=30,
        )
        s = AuditWenService(cfg)
        s._client = make_async_mock_client(make_mock_response(
            200, {"message": {"content": "审计分析结果"}}
        ))
        s.model_loaded = False
        return s

    @pytest.mark.asyncio
    async def test_chat_returns_content(self, service):
        result = await service.chat([{"role": "user", "content": "分析合同"}])
        assert result == "审计分析结果"

    @pytest.mark.asyncio
    async def test_chat_truncates_long_output(self, service):
        long_content = "x" * 20000
        service._client.post = AsyncMock(return_value=make_mock_response(
            200, {"message": {"content": long_content}}
        ))
        result = await service.chat([{"role": "user", "content": "hi"}])
        assert len(result) <= service.max_output_tokens * 4 + 3

    @pytest.mark.asyncio
    async def test_chat_raises_on_http_error(self, service):
        """chat() has no @retry — AIServiceException propagates directly"""
        service._client.post = AsyncMock(return_value=make_mock_response(
            500, {"error": "fail"}
        ))
        with pytest.raises(AIServiceException, match="AuditWen服务暂时不可用"):
            await service.chat([{"role": "user", "content": "hi"}])

    @pytest.mark.asyncio
    async def test_chat_truncates_large_input(self, service):
        long_msg = {"role": "user", "content": "x" * 200000}
        service._client.post = AsyncMock(return_value=make_mock_response(
            200, {"message": {"content": "ok"}}
        ))
        result = await service.chat([long_msg])
        assert result == "ok"

    @pytest.mark.asyncio
    async def test_embed_returns_list(self, service):
        service._client.post = AsyncMock(return_value=make_mock_response(
            200, {"embedding": [0.1, 0.2, 0.3]}
        ))
        result = await service.embed("some text")
        assert isinstance(result, list)
        assert all(isinstance(x, float) for x in result)

    @pytest.mark.asyncio
    async def test_embed_raises_on_invalid_format(self, service):
        service._client.post = AsyncMock(return_value=make_mock_response(
            200, {"embedding": "not-a-list"}
        ))
        with pytest.raises(tenacity.RetryError) as exc_info:
            await service.embed("text")
        assert "Invalid embedding" in str(exc_info.value.last_attempt.exception())

    @pytest.mark.asyncio
    async def test_embed_raises_on_http_error(self, service):
        service._client.post = AsyncMock(return_value=make_mock_response(500, {}))
        with pytest.raises(tenacity.RetryError) as exc_info:
            await service.embed("text")
        assert "AuditWen API error" in str(exc_info.value.last_attempt.exception())

    @pytest.mark.asyncio
    async def test_stream_chat_yields_content(self, service):
        lines = [
            json.dumps({"message": {"content": "审计"}}),
            json.dumps({"message": {"content": "结果"}}),
            "",
        ]

        async def mock_aiter_lines():
            for line in lines:
                yield line

        mock_stream_resp = MagicMock()
        mock_stream_resp.status_code = 200
        mock_stream_resp.aiter_lines = mock_aiter_lines
        service._client.stream = make_stream_cm(mock_stream_resp)

        result = ""
        async for token in service.stream_chat([{"role": "user", "content": "hi"}]):
            result += token
        assert result == "审计结果"

    @pytest.mark.asyncio
    async def test_stream_chat_raises_on_http_error(self, service):
        """@retry on async generators doesn't intercept body exceptions"""
        mock_stream_resp = MagicMock()
        mock_stream_resp.status_code = 500
        mock_stream_resp.aread = AsyncMock(return_value=b"error")
        service._client.stream = make_stream_cm(mock_stream_resp)

        with pytest.raises(AIServiceException, match="AuditWen API error"):
            async for token in service.stream_chat([{"role": "user", "content": "hi"}]):
                pass
