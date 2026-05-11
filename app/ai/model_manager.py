"""
ML模型管理器
提供模型单例管理，确保每个模型生命周期内仅加载一次
"""

from app.core.logger import logger
from typing import Any, Dict, Optional, Callable

# logger migrated to app.core.logger
class ModelManager:
    """ML模型单例管理器，管理所有ML模型的生命周期"""

    _instance: Optional['ModelManager'] = None
    _models: Dict[str, Any] = {}
    _loaded: Dict[str, bool] = {}
    _loaders: Dict[str, Callable[[], Any]] = {}

    def __init__(self):
        self._models = {}
        self._loaded = {}
        self._loaders = {}

    @classmethod
    def get_instance(cls) -> 'ModelManager':
        """获取ModelManager单例"""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def register_loader(self, model_name: str, loader: Callable[[], Any]) -> None:
        """注册模型加载函数"""
        self._loaders[model_name] = loader
        logger.info(f"已注册模型加载器: {model_name}")

    def get_model(self, model_name: str) -> Any:
        """获取模型实例，首次获取时自动加载"""
        if model_name not in self._models:
            if model_name in self._loaders:
                try:
                    logger.info(f"正在加载模型: {model_name}")
                    self._models[model_name] = self._loaders[model_name]()
                    self._loaded[model_name] = True
                    logger.info(f"模型加载成功: {model_name}")
                except Exception as e:
                    logger.error(f"模型加载失败: {model_name}, 错误: {e}")
                    raise
            else:
                raise ValueError(f"未注册的模型: {model_name}，请先调用register_loader注册")
        return self._models[model_name]

    def is_loaded(self, model_name: str) -> bool:
        """检查模型是否已加载"""
        return self._loaded.get(model_name, False)

    def unload_model(self, model_name: str) -> None:
        """卸载模型，释放资源"""
        if model_name in self._models:
            del self._models[model_name]
            self._loaded[model_name] = False
            logger.info(f"已卸载模型: {model_name}")

    def get_status(self) -> Dict[str, bool]:
        """获取所有模型的加载状态"""
        return dict(self._loaded)

    @classmethod
    def reset(cls) -> None:
        """重置单例（仅用于测试）"""
        if cls._instance is not None:
            cls._instance._models.clear()
            cls._instance._loaded.clear()
            cls._instance._loaders.clear()
        cls._instance = None


# 模块级便捷函数
def get_model_manager() -> ModelManager:
    """获取ModelManager单例"""
    return ModelManager.get_instance()
