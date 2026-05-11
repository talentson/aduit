import asyncio
from app.core.logger import logger
import os
from abc import ABC, abstractmethod
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional

import numpy as np

from app.services.model_manager import model_manager

# logger migrated to app.core.logger
class RerankModel(ABC):
    @abstractmethod
    async def rerank(
        self, query: str, documents: List[str], top_k: int = 5
    ) -> List[Dict[str, Any]]:
        pass


class CrossEncoderRerankModel(RerankModel):
    def __init__(self, model_name: str = "cross-encoder"):
        self.model_name = model_name
        self._available = False
        self._cross_encoder_model = None
        self._check_model_available()

    def _check_model_available(self):
        """检查模型是否可用"""
        try:
            if not model_manager.is_model_available(self.model_name):
                logger.warning(f"Rerank模型管理器报告模型不可用，将使用关键词匹配降级方案")
                return

            model_path = model_manager.config.get("local_models", {}).get(self.model_name)

            if not model_path:
                logger.warning(f"Rerank模型路径未配置，将使用关键词匹配降级方案")
                return

            if not os.path.exists(model_path):
                logger.warning(f"Rerank模型路径不存在: {model_path}，将使用关键词匹配降级方案")
                return

            if not self._has_valid_model_files(model_path):
                logger.warning(f"Rerank模型目录不完整: {model_path}，将使用关键词匹配降级方案")
                return

            from sentence_transformers import CrossEncoder
            self._cross_encoder_model = CrossEncoder(model_path)
            self._available = True
            logger.info(f"Rerank模型已就绪: {self.model_name}")

        except ImportError as e:
            logger.warning(f"Rerank模型依赖缺失: {e}，将使用关键词匹配降级方案")
        except Exception as e:
            logger.warning(f"Rerank模型加载失败: {e}，将使用关键词匹配降级方案")

    def _has_valid_model_files(self, model_path: str) -> bool:
        """检查模型文件是否有效"""
        required_patterns = ["pytorch_model.bin", "model.safetensors", "tf_model.h5", "model.ckpt", "flax_model.msgpack"]
        try:
            if not os.path.isdir(model_path):
                return False
            files = os.listdir(model_path)
            return any(
                any(pattern in f for f in files)
                for pattern in required_patterns
            )
        except Exception:
            return False

    def is_available(self) -> bool:
        """检查模型是否可用"""
        return self._available

    async def rerank(
        self, query: str, documents: List[str], top_k: int = 5
    ) -> List[Dict[str, Any]]:
        if not self._available:
            logger.debug("使用关键词匹配降级方案进行重排序")
            return self._keyword_rerank(query, documents, top_k)

        try:
            pairs = [[query, doc] for doc in documents]
            scores = self._cross_encoder_model.predict(pairs, show_progress_bar=False)

            if scores is not None:
                results = []
                for doc, score in zip(documents, scores):
                    results.append({"document": doc, "score": float(score)})

                results.sort(key=lambda x: x["score"], reverse=True)
                logger.debug(f"Rerank完成，使用模型: {self.model_name}")
                return results[:top_k]
            else:
                logger.warning("Rerank模型预测返回None，使用降级方案")
                return self._keyword_rerank(query, documents, top_k)
        except Exception as e:
            logger.warning(f"Rerank失败: {e}，使用关键词匹配降级方案")
            return self._keyword_rerank(query, documents, top_k)

    def _keyword_rerank(
        self, query: str, documents: List[str], top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """基于关键词匹配的重排序"""
        query_keywords = set(query.lower().split())
        results = []

        for doc in documents:
            doc_keywords = set(doc.lower().split())
            common_keywords = query_keywords.intersection(doc_keywords)
            score = len(common_keywords) / (len(query_keywords) + 1e-10)
            results.append({"document": doc, "score": score})

        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]


class OpenAIRerankModel(RerankModel):
    def __init__(self, api_key: str, model: str = "gpt-3.5-turbo"):
        import openai

        self.client = openai.OpenAI(api_key=api_key)
        self.model = model

    async def rerank(
        self, query: str, documents: List[str], top_k: int = 5
    ) -> List[Dict[str, Any]]:
        prompt = f"""请根据与查询的相关性对以下文档进行排序，返回相关性得分（0-1之间）：

查询：{query}

文档：
"""

        for i, doc in enumerate(documents):
            prompt += f"{i+1}. {doc}\n"

        prompt += "\n请返回每个文档的编号和相关性得分，格式为：编号: 得分"

        response = await self.client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": "你是一个文档重排序助手，根据查询与文档的相关性进行评分。",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0,
        )

        content = response.choices[0].message.content
        results = []

        for line in content.split("\n"):
            if ":" in line:
                try:
                    idx_str, score_str = line.split(":", 1)
                    idx = int(idx_str.strip()) - 1
                    score = float(score_str.strip())
                    if 0 <= idx < len(documents):
                        results.append({"document": documents[idx], "score": score})
                except (ValueError, IndexError):
                    continue

        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]


class RerankModelRegistry:
    def __init__(self):
        self.models = {}

    def register(self, model_name: str, model: RerankModel):
        self.models[model_name] = model

    def get(self, model_name: str) -> Optional[RerankModel]:
        return self.models.get(model_name)


class RerankService:
    def __init__(self):
        self.registry = RerankModelRegistry()
        self._initialize_default_models()

    def _initialize_default_models(self):
        try:
            cross_encoder_model = CrossEncoderRerankModel()
            self.registry.register("cross-encoder", cross_encoder_model)
            logger.info("RerankService初始化完成")
        except Exception as e:
            logger.error(f"RerankService初始化失败: {e}")

    def register_model(self, model_name: str, model: RerankModel):
        self.registry.register(model_name, model)

    async def rerank(
        self, model_name: str, query: str, documents: List[str], top_k: int = 5
    ) -> List[Dict[str, Any]]:
        model = self.registry.get(model_name)
        if not model:
            raise ValueError(f"Model {model_name} not found")

        return await model.rerank(query, documents, top_k)


class RerankPipeline:
    def __init__(self, rerank_service: RerankService, model_name: str = "cross-encoder"):
        self.rerank_service = rerank_service
        self.model_name = model_name

    async def process(
        self, query: str, documents: List[str], top_k: int = 5
    ) -> List[Dict[str, Any]]:
        return await self.rerank_service.rerank(self.model_name, query, documents, top_k)


class RerankManager:
    def __init__(self):
        self.rerank_service = RerankService()
        self.pipelines = {}

    def create_pipeline(
        self, pipeline_name: str, model_name: str = "cross-encoder"
    ) -> RerankPipeline:
        pipeline = RerankPipeline(self.rerank_service, model_name)
        self.pipelines[pipeline_name] = pipeline
        return pipeline

    def get_pipeline(self, pipeline_name: str) -> Optional[RerankPipeline]:
        return self.pipelines.get(pipeline_name)

    async def rerank(
        self, pipeline_name: str, query: str, documents: List[str], top_k: int = 5
    ) -> List[Dict[str, Any]]:
        pipeline = self.get_pipeline(pipeline_name)
        if not pipeline:
            raise ValueError(f"Pipeline {pipeline_name} not found")

        return await pipeline.process(query, documents, top_k)


rerank_manager = RerankManager()
