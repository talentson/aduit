from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from sentence_transformers import CrossEncoder
import numpy as np
import asyncio
from concurrent.futures import ThreadPoolExecutor

class RerankModel(ABC):
    @abstractmethod
    async def rerank(self, query: str, documents: List[str], top_k: int = 5) -> List[Dict[str, Any]]:
        pass

class CrossEncoderRerankModel(RerankModel):
    def __init__(self, model_name: str = "cross-encoder/ms-marco-MiniLM-L-12-v2"):
        self.model_name = model_name
        try:
            self.model = CrossEncoder(model_name)
        except Exception as e:
            print(f"Warning: Failed to load CrossEncoder model: {e}")
            self.model = None
    
    def _mock_rerank(self, query: str, documents: List[str], top_k: int = 5) -> List[Dict[str, Any]]:
        results = []
        for doc in documents:
            results.append({
                "document": doc,
                "score": 1.0
            })
        return results[:top_k]
    
    async def rerank(self, query: str, documents: List[str], top_k: int = 5) -> List[Dict[str, Any]]:
        if self.model is None:
            return self._mock_rerank(query, documents, top_k)
        
        pairs = [[query, doc] for doc in documents]
        
        loop = asyncio.get_event_loop()
        scores = await loop.run_in_executor(
            None, 
            self.model.predict, 
            pairs
        )
        
        results = []
        for doc, score in zip(documents, scores):
            results.append({
                "document": doc,
                "score": float(score)
            })
        
        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]

class OpenAIRerankModel(RerankModel):
    def __init__(self, api_key: str, model: str = "gpt-3.5-turbo"):
        import openai
        self.client = openai.OpenAI(api_key=api_key)
        self.model = model
    
    async def rerank(self, query: str, documents: List[str], top_k: int = 5) -> List[Dict[str, Any]]:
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
                {"role": "system", "content": "你是一个文档重排序助手，根据查询与文档的相关性进行评分。"},
                {"role": "user", "content": prompt}
            ],
            temperature=0
        )
        
        content = response.choices[0].message.content
        results = []
        
        for line in content.split('\n'):
            if ':' in line:
                try:
                    idx_str, score_str = line.split(':', 1)
                    idx = int(idx_str.strip()) - 1
                    score = float(score_str.strip())
                    if 0 <= idx < len(documents):
                        results.append({
                            "document": documents[idx],
                            "score": score
                        })
                except:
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
        except Exception as e:
            print(f"Failed to initialize CrossEncoder model: {e}")
    
    def register_model(self, model_name: str, model: RerankModel):
        self.registry.register(model_name, model)
    
    async def rerank(self, model_name: str, query: str, documents: List[str], top_k: int = 5) -> List[Dict[str, Any]]:
        model = self.registry.get(model_name)
        if not model:
            raise ValueError(f"Model {model_name} not found")
        
        return await model.rerank(query, documents, top_k)

class RerankPipeline:
    def __init__(self, rerank_service: RerankService, model_name: str = "cross-encoder"):
        self.rerank_service = rerank_service
        self.model_name = model_name
    
    async def process(self, query: str, documents: List[str], top_k: int = 5) -> List[Dict[str, Any]]:
        return await self.rerank_service.rerank(self.model_name, query, documents, top_k)

class RerankManager:
    def __init__(self):
        self.rerank_service = RerankService()
        self.pipelines = {}
    
    def create_pipeline(self, pipeline_name: str, model_name: str = "cross-encoder") -> RerankPipeline:
        pipeline = RerankPipeline(self.rerank_service, model_name)
        self.pipelines[pipeline_name] = pipeline
        return pipeline
    
    def get_pipeline(self, pipeline_name: str) -> Optional[RerankPipeline]:
        return self.pipelines.get(pipeline_name)
    
    async def rerank(self, pipeline_name: str, query: str, documents: List[str], top_k: int = 5) -> List[Dict[str, Any]]:
        pipeline = self.get_pipeline(pipeline_name)
        if not pipeline:
            raise ValueError(f"Pipeline {pipeline_name} not found")
        
        return await pipeline.process(query, documents, top_k)

rerank_manager = RerankManager()
