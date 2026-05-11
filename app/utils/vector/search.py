"""统一向量搜索接口"""
from typing import Optional
from app.core.logger import logger
from .store import vector_store


async def search_knowledge(
    query: str,
    top_k: int = 5,
    min_score: float = 0.3,
) -> list[dict]:
    """
    知识库向量搜索

    Args:
        query: 搜索查询
        top_k: 返回结果数量
        min_score: 最低相似度阈值

    Returns:
        搜索结果列表
    """
    query_vector = await _embed_query(query)
    if query_vector is None:
        return []

    results = await vector_store.search(query_vector, top_k=top_k)
    return [r for r in results if r["score"] >= min_score]


async def _embed_query(query: str) -> Optional[list[float]]:
    """将文本转换为向量"""
    try:
        import httpx
        from app.core.settings import settings

        embed_model = getattr(settings, "OLLAMA_EMBED_MODEL", "nomic-embed-text")
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{settings.OLLAMA_BASE_URL}/api/embeddings",
                json={"model": embed_model, "prompt": query},
            )
            if response.status_code == 200:
                return response.json().get("embedding")
            logger.error(f"嵌入请求失败，状态码: {response.status_code}, 响应: {response.text[:200]}")
    except Exception as e:
        logger.error(f"嵌入查询文本失败: {e}")

    return None
