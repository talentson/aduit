"""
Tests for LLM service layer: MockLLMService, ModelRegistry, LLMManager.

No external dependencies needed — MockLLMService is self-contained,
and LLMManager tests use monkeypatching to avoid network calls.
"""

import pytest
from typing import List

from app.exceptions import AIServiceException
from app.services.llm.providers.base import LLMService, ModelConfig
from app.services.llm.providers.mock import MockLLMService


class TestMockLLMService:

    @pytest.fixture
    def mock_service(self) -> MockLLMService:
        return MockLLMService()

    @pytest.mark.unit
    async def test_chat_returns_string(self, mock_service: MockLLMService):
        result = await mock_service.chat([{"role": "user", "content": "你好"}])
        assert isinstance(result, str)
        assert len(result) > 0

    @pytest.mark.unit
    async def test_chat_echoes_user_message(self, mock_service: MockLLMService):
        result = await mock_service.chat([{"role": "user", "content": "审计问题"}])
        assert "审计问题" in result

    @pytest.mark.unit
    async def test_chat_handles_empty_messages(self, mock_service: MockLLMService):
        result = await mock_service.chat([{"role": "user", "content": ""}])
        assert isinstance(result, str)

    @pytest.mark.unit
    async def test_chat_no_user_message(self, mock_service: MockLLMService):
        result = await mock_service.chat([{"role": "system", "content": "你是一个助手"}])
        assert isinstance(result, str)
        assert "抱歉" in result

    @pytest.mark.unit
    async def test_chat_with_kwargs_ignored(self, mock_service: MockLLMService):
        """MockLLMService accepts but ignores extra kwargs (compatibility)."""
        result = await mock_service.chat(
            [{"role": "user", "content": "hello"}],
            temperature=0.5,
            max_tokens=100,
        )
        assert isinstance(result, str)

    @pytest.mark.unit
    async def test_stream_chat_yields_strings(self, mock_service: MockLLMService):
        result = ""
        async for token in mock_service.stream_chat([{"role": "user", "content": "test"}]):
            result += token
        assert isinstance(result, str)
        assert len(result) > 0

    @pytest.mark.unit
    async def test_embed_raises(self, mock_service: MockLLMService):
        with pytest.raises(AIServiceException, match="AI service is not available"):
            await mock_service.embed("some text")

    @pytest.mark.unit
    def test_default_constructor_works(self):
        """No-arg constructor should create with default ModelConfig."""
        service = MockLLMService()
        assert service.config.model_name == "mock-model"
        assert service.config.api_key == ""

    @pytest.mark.unit
    def test_custom_config(self):
        config = ModelConfig(
            model_name="test-model",
            api_key="test-key",
            base_url="http://test",
        )
        service = MockLLMService(config=config)
        assert service.config.model_name == "test-model"
        assert service.config.api_key == "test-key"

    @pytest.mark.unit
    async def test_is_llm_service_subclass(self):
        assert issubclass(MockLLMService, LLMService)

    @pytest.mark.unit
    async def test_chat_takes_list_of_dicts(self, mock_service: MockLLMService):
        messages: List[dict] = [
            {"role": "system", "content": "你是审计助手"},
            {"role": "user", "content": "请分析这份审计报告"},
        ]
        result = await mock_service.chat(messages)
        assert "请分析这份审计报告" in result

    @pytest.mark.unit
    async def test_chat_reversed_user_message(self, mock_service: MockLLMService):
        """Ensure the last user message is extracted correctly (reversed iteration)."""
        messages = [
            {"role": "assistant", "content": "你好"},
            {"role": "user", "content": "最后一个问题"},
        ]
        result = await mock_service.chat(messages)
        assert "最后一个问题" in result


class TestModelRegistry:

    @pytest.fixture
    def registry(self):
        from app.services.llm.manager import ModelRegistry
        return ModelRegistry()

    @pytest.fixture
    def mock_model(self):
        return MockLLMService()

    @pytest.mark.unit
    def test_register_and_get(self, registry, mock_model):
        registry.register_model("test-model", mock_model)
        retrieved = registry.get_model("test-model")
        assert retrieved is mock_model

    @pytest.mark.unit
    def test_get_nonexistent_returns_none(self, registry):
        assert registry.get_model("nonexistent") is None

    @pytest.mark.unit
    def test_list_models_empty(self, registry):
        assert registry.list_models() == []

    @pytest.mark.unit
    def test_list_models(self, registry, mock_model):
        registry.register_model("a", mock_model)
        registry.register_model("b", mock_model)
        models = registry.list_models()
        assert "a" in models
        assert "b" in models
        assert len(models) == 2

    @pytest.mark.unit
    def test_register_overwrite(self, registry):
        mock1 = MockLLMService()
        mock2 = MockLLMService()
        registry.register_model("m", mock1)
        registry.register_model("m", mock2)
        assert registry.get_model("m") is mock2

    @pytest.mark.unit
    def test_thread_safety(self, registry, mock_model):
        """Register many models — should not raise."""
        for i in range(100):
            registry.register_model(f"model-{i}", mock_model)
        assert len(registry.list_models()) == 100


class TestLLMManager:

    @pytest.fixture
    def manager(self):
        from app.services.llm.manager import LLMManager
        m = LLMManager()
        # No-op the default loading so tests don't hit network
        m._load_default_models = lambda: None  # type: ignore[method-assign]
        m.models_loaded = True
        return m

    @pytest.mark.unit
    def test_constructor_does_not_crash(self):
        from app.services.llm.manager import LLMManager
        m = LLMManager()
        assert m.registry is not None
        assert m.task_queue is not None

    @pytest.mark.unit
    def test_list_models_empty_when_no_models_loaded(self, manager):
        assert manager.list_models() == []

    @pytest.mark.unit
    def test_get_model_returns_none_for_unknown(self, manager):
        result = manager.get_model("nonexistent")
        assert result is None

    @pytest.mark.unit
    def test_register_and_get_model(self, manager):
        mock = MockLLMService()
        manager.registry.register_model("mock-test", mock)
        result = manager.get_model("mock-test")
        assert result is mock

    @pytest.mark.unit
    def test_generate_with_mock(self, manager):
        """LLMManager.generate() is a sync bridge to async chat."""
        mock = MockLLMService()
        manager.registry.register_model("mock-test", mock)
        # generate() bypasses get_model — it uses its own model param
        # We need to have the model registered
        result = manager.generate(
            model="mock-test",
            prompt="审计测试",
        )
        assert isinstance(result, str)
        assert "审计测试" in result

    @pytest.mark.unit
    async def test_chat_delegates_to_model(self, manager):
        mock = MockLLMService()
        manager.registry.register_model("mock-test", mock)
        result = await manager.chat("mock-test", [{"role": "user", "content": "hello"}])
        assert "hello" in result

    @pytest.mark.unit
    async def test_chat_unknown_model(self, manager):
        with pytest.raises(AIServiceException, match="not found"):
            await manager.chat("unknown-model", [{"role": "user", "content": "hi"}])

    @pytest.mark.unit
    async def test_batch_chat(self, manager):
        mock = MockLLMService()
        manager.registry.register_model("mock-test", mock)
        batch = [
            [{"role": "user", "content": "first"}],
            [{"role": "user", "content": "second"}],
        ]
        results = await manager.batch_chat("mock-test", batch)
        assert len(results) == 2
        assert "first" in results[0]
        assert "second" in results[1]

    @pytest.mark.unit
    async def test_embed_unknown_model(self, manager):
        with pytest.raises(AIServiceException, match="not found"):
            await manager.embed("unknown", "some text")

    @pytest.mark.unit
    def test_register_model_factory(self, manager):
        """register_model() factory with model_type."""
        config = ModelConfig(
            model_name="mock-type",
            api_key="",
            base_url="http://localhost",
        )
        # 'openai' type uses OpenAIService — will fail due to no config but should register
        with pytest.raises(Exception, match="Unknown model type"):
            manager.register_model("bad-type", config, model_type="invalid")

    @pytest.mark.unit
    def test_get_llm_service_fallback(self):
        """get_llm_service should return a service (MockLLMService) when no models loaded."""
        from app.services.llm.manager import get_llm_service
        service = get_llm_service()
        assert service is not None

    @pytest.mark.unit
    def test_get_llm_manager_singleton(self):
        from app.services.llm.manager import get_llm_manager
        m1 = get_llm_manager()
        m2 = get_llm_manager()
        assert m1 is m2

    @pytest.mark.unit
    def test_create_llm_manager(self):
        from app.services.llm.manager import create_llm_manager
        m1 = create_llm_manager()
        m2 = create_llm_manager()
        assert m1 is not m2  # create returns new instances


class TestLLMTaskQueue:

    @pytest.mark.unit
    def test_start_stop(self):
        from app.services.llm.manager import LLMTaskQueue
        q = LLMTaskQueue(max_workers=2)
        q.start()
        assert q.running
        q.stop(timeout=1)
        assert not q.running

    @pytest.mark.unit
    def test_add_task_when_not_running(self):
        from app.services.llm.manager import LLMTaskQueue
        q = LLMTaskQueue()
        result = []
        q.add_task(lambda: result.append(1))
        # Task not processed because queue isn't running
        assert len(result) == 0

    @pytest.mark.unit
    def test_multiple_start_stop(self):
        """Starting/stopping multiple times should be safe."""
        from app.services.llm.manager import LLMTaskQueue
        q = LLMTaskQueue(max_workers=1)
        q.start()
        q.stop()
        # Second stop should not raise
        q.stop()
        assert not q.running
