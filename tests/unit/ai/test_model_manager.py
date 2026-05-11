"""
测试ModelManager - 验证ML模型单例管理
"""
import pytest
from app.ai.model_manager import ModelManager


class TestModelManager:
    """测试ModelManager单例和模型管理"""

    def setup_method(self):
        """每个测试前重置单例"""
        ModelManager.reset()

    def test_singleton_pattern(self):
        """验证ModelManager是单例"""
        instance1 = ModelManager.get_instance()
        instance2 = ModelManager.get_instance()
        assert instance1 is instance2

    def test_register_and_get_model(self):
        """验证模型注册和获取"""
        manager = ModelManager.get_instance()
        manager.register_loader("test_model", lambda: {"type": "test"})
        model = manager.get_model("test_model")
        assert model == {"type": "test"}

    def test_model_loaded_only_once(self):
        """验证模型只加载一次"""
        call_count = 0
        def loader():
            nonlocal call_count
            call_count += 1
            return {"loaded": True}
        
        manager = ModelManager.get_instance()
        manager.register_loader("counted_model", loader)
        
        # 多次获取
        manager.get_model("counted_model")
        manager.get_model("counted_model")
        manager.get_model("counted_model")
        
        assert call_count == 1  # 只加载一次

    def test_is_loaded(self):
        """验证模型加载状态检查"""
        manager = ModelManager.get_instance()
        manager.register_loader("status_model", lambda: "model_data")
        assert manager.is_loaded("status_model") is False
        manager.get_model("status_model")
        assert manager.is_loaded("status_model") is True

    def test_unload_model(self):
        """验证模型卸载"""
        manager = ModelManager.get_instance()
        manager.register_loader("unload_model", lambda: "data")
        manager.get_model("unload_model")
        assert manager.is_loaded("unload_model") is True
        manager.unload_model("unload_model")
        assert manager.is_loaded("unload_model") is False

    def test_unregistered_model_raises_error(self):
        """验证获取未注册模型抛出错误"""
        manager = ModelManager.get_instance()
        with pytest.raises(ValueError, match="未注册的模型"):
            manager.get_model("nonexistent_model")
