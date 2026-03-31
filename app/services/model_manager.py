#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模型管理模块
负责模型的加载、管理和使用，彻底移除Hugging Face依赖
"""

import json
import os
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from app.core.logger import logger


class ModelBase(ABC):
    """模型基类"""

    @abstractmethod
    def load(self):
        """加载模型"""
        pass

    @abstractmethod
    def predict(self, *args, **kwargs):
        """模型预测"""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """检查模型是否可用"""
        pass


class LocalModel(ModelBase):
    """本地模型实现"""

    def __init__(self, model_path: str, model_type: str):
        self.model_path = model_path
        self.model_type = model_type
        self.model = None
        self.load()

    def load(self):
        """加载本地模型"""
        try:
            # 检查模型路径是否存在
            if not os.path.exists(self.model_path):
                logger.error(f"本地模型路径不存在: {self.model_path}")
                return

            # 尝试导入必要的库
            if self.model_type == "sentence-transformer":
                try:
                    from sentence_transformers import SentenceTransformer
                    self.model = SentenceTransformer(self.model_path)
                    logger.info(f"成功加载本地SentenceTransformer模型: {self.model_path}")
                except ImportError:
                    logger.warning("sentence_transformers未安装，无法加载本地模型")
                except Exception as e:
                    logger.error(f"加载SentenceTransformer模型失败: {e}")
            elif self.model_type == "cross-encoder":
                try:
                    from sentence_transformers import CrossEncoder
                    self.model = CrossEncoder(self.model_path)
                    logger.info(f"成功加载本地CrossEncoder模型: {self.model_path}")
                except ImportError:
                    logger.warning("sentence_transformers未安装，无法加载本地模型")
                except Exception as e:
                    logger.error(f"加载CrossEncoder模型失败: {e}")
            else:
                logger.error(f"不支持的模型类型: {self.model_type}")
        except Exception as e:
            logger.error(f"加载本地模型失败: {e}")

    def predict(self, *args, **kwargs):
        """模型预测"""
        if not self.model:
            logger.error("模型未加载，无法进行预测")
            return None

        try:
            return self.model.predict(*args, **kwargs)
        except Exception as e:
            logger.error(f"模型预测失败: {e}")
            return None

    def is_available(self) -> bool:
        """检查模型是否可用"""
        return self.model is not None


class APIBasedModel(ModelBase):
    """基于API的模型实现"""

    def __init__(self, api_config: Dict[str, Any]):
        self.api_config = api_config
        self.client = None
        self.load()

    def load(self):
        """加载API客户端"""
        try:
            api_type = self.api_config.get("type")

            if api_type == "openai":
                import openai

                api_key = self.api_config.get("api_key")
                if api_key:
                    self.client = openai.OpenAI(api_key=api_key)
                    logger.info("成功初始化OpenAI API客户端")
                else:
                    logger.error("OpenAI API密钥未设置")
            elif api_type == "modelscope":
                # ModelScope API集成
                logger.info("ModelScope API客户端初始化")
                # 这里可以添加ModelScope API的初始化代码
            else:
                logger.error(f"不支持的API类型: {api_type}")
        except ImportError as e:
            logger.error(f"导入API客户端失败: {e}")
        except Exception as e:
            logger.error(f"初始化API客户端失败: {e}")

    def predict(self, *args, **kwargs):
        """模型预测"""
        if not self.client:
            logger.error("API客户端未初始化，无法进行预测")
            return None

        try:
            api_type = self.api_config.get("type")

            if api_type == "openai":
                # 处理OpenAI API调用
                prompt = kwargs.get("prompt")
                if prompt:
                    response = self.client.chat.completions.create(
                        model=self.api_config.get("model", "gpt-3.5-turbo"),
                        messages=[
                            {
                                "role": "system",
                                "content": self.api_config.get(
                                    "system_prompt", "You are a helpful assistant."
                                ),
                            },
                            {"role": "user", "content": prompt},
                        ],
                        temperature=self.api_config.get("temperature", 0.7),
                    )
                    return response.choices[0].message.content
                else:
                    logger.error("缺少prompt参数")
                    return None
            elif api_type == "modelscope":
                # 处理ModelScope API调用
                pass
            else:
                logger.error(f"不支持的API类型: {api_type}")
                return None
        except Exception as e:
            logger.error(f"API调用失败: {e}")
            return None

    def is_available(self) -> bool:
        """检查模型是否可用"""
        return self.client is not None


class MockModel(ModelBase):
    """模拟模型实现，用于降级方案"""

    def __init__(self, model_type: str):
        self.model_type = model_type
        self.model = True  # 模拟模型始终可用

    def load(self):
        """加载模拟模型"""
        logger.info(f"✓ 加载模拟{self.model_type}模型")

    def predict(self, *args, **kwargs):
        """模型预测"""
        if self.model_type == "sentence-transformer":
            # 生成模拟向量
            text = args[0] if args else kwargs.get("text", "")
            return self._generate_mock_embedding(text)
        elif self.model_type == "cross-encoder":
            # 生成模拟相关性得分
            pairs = args[0] if args else kwargs.get("pairs", [])
            return [np.random.random() for _ in pairs]
        else:
            return None

    def is_available(self) -> bool:
        """检查模型是否可用"""
        return True

    def _generate_mock_embedding(self, text: str) -> List[float]:
        """生成模拟向量"""
        import hashlib

        hash_value = hashlib.md5(text.encode()).hexdigest()

        # 将哈希值转换为向量
        vector = []
        for i in range(0, len(hash_value), 2):
            if i + 1 < len(hash_value):
                value = int(hash_value[i : i + 2], 16) / 255.0 - 0.5
                vector.append(value)

        # 补齐到768维
        while len(vector) < 768:
            vector.append(0.0)

        return vector[:768]


class ModelManager:
    """模型管理器"""

    def __init__(self):
        self.models = {}
        self.config = self._load_config()
        self._initialize_models()

    def _load_config(self) -> Dict[str, Any]:
        """加载模型配置"""
        config_path = "models/model_config.json"
        if os.path.exists(config_path):
            try:
                with open(config_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.error(f"加载模型配置失败: {e}")

        # 默认配置
        return {
            "local_models": {
                "sentence-transformer": "models/sentence-transformer/paraphrase-multilingual-MiniLM-L12-v2",
                "cross-encoder": "models/cross-encoder/ms-marco-MiniLM-L-12-v2",
            },
            "api_models": {},
            "default_model": "local",
        }

    def _initialize_models(self):
        """初始化模型"""
        has_sentence_transformers = False
        try:
            from sentence_transformers import SentenceTransformer
            has_sentence_transformers = True
        except ImportError:
            pass

        local_models = self.config.get("local_models", {})
        for model_type, model_path in local_models.items():
            if not has_sentence_transformers:
                model = MockModel(model_type)
                logger.info(f"sentence_transformers未安装，使用模拟模型: {model_type}")
            elif not os.path.exists(model_path):
                model = MockModel(model_type)
                logger.info(f"模型路径不存在，使用模拟模型: {model_path}")
            elif not os.path.isdir(model_path):
                model = MockModel(model_type)
                logger.info(f"模型路径是文件而非目录，使用模拟模型: {model_path}")
            else:
                model_files_found = []
                try:
                    model_files_found = os.listdir(model_path)
                except Exception:
                    pass

                required_patterns = ["pytorch_model.bin", "model.safetensors", "tf_model.h5", "model.ckpt", "flax_model.msgpack"]
                has_model_files = False

                if model_files_found:
                    has_model_files = any(
                        any(pattern in f for f in model_files_found)
                        for pattern in required_patterns
                    )

                if not has_model_files:
                    is_huggingface_cache = any(
                        "models--" in f or ".locks" in f or "blobs" in f
                        for f in model_files_found
                    )
                    if is_huggingface_cache:
                        logger.warning(f"检测到不完整的HuggingFace缓存目录: {model_path}，将使用模拟模型")
                    else:
                        logger.info(f"模型文件不存在: {model_path}, 文件列表: {model_files_found[:5]}, 使用模拟模型")
                    model = MockModel(model_type)
                else:
                    model = LocalModel(model_path, model_type)
                    if not model.is_available():
                        logger.warning(f"本地模型加载失败，使用模拟模型: {model_path}")
                        model = MockModel(model_type)
                    else:
                        logger.info(f"成功加载本地模型: {model_type} @ {model_path}")
            self.models[model_type] = model

        # 初始化API模型
        api_models = self.config.get("api_models", {})
        for model_name, api_config in api_models.items():
            model = APIBasedModel(api_config)
            self.models[model_name] = model

    def get_model(self, model_type: str) -> Optional[ModelBase]:
        """获取模型"""
        return self.models.get(model_type)

    def predict(self, model_type: str, *args, **kwargs) -> Any:
        """使用模型进行预测"""
        model = self.get_model(model_type)
        if model and model.is_available():
            return model.predict(*args, **kwargs)
        else:
            logger.warning(f"模型 {model_type} 不可用")
            # 使用模拟模型作为降级方案
            mock_model = MockModel(model_type)
            return mock_model.predict(*args, **kwargs)

    def is_model_available(self, model_type: str) -> bool:
        """检查模型是否可用"""
        model = self.get_model(model_type)
        return model.is_available() if model else False

    def reload_model(self, model_type: str):
        """重新加载模型"""
        if model_type in self.models:
            del self.models[model_type]

            # 重新初始化模型
            local_models = self.config.get("local_models", {})
            if model_type in local_models:
                model = LocalModel(local_models[model_type], model_type)
                if not model.is_available():
                    model = MockModel(model_type)
                self.models[model_type] = model
                logger.info(f"✓ 重新加载模型: {model_type}")
            else:
                logger.error(f"模型类型 {model_type} 不在配置中")

    def list_models(self) -> List[str]:
        """列出所有可用模型"""
        return list(self.models.keys())


# 全局模型管理器实例
model_manager = ModelManager()
