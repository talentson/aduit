"""仅重建向量索引和知识图谱（不清空数据库）。"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.config import get_settings
from app.core.container import init_container
from app.core.logging import setup_logging, get_logger
from app.infrastructure.database import get_session_context
from sqlalchemy import select
from app.infrastructure.models import KnowledgeItem

setup_logging(level="INFO")
logger = get_logger("reindex")


async def main():
    settings = get_settings()
    container = init_container(settings)

    vs = container.vector_store()
    await vs.initialize()
    logger.info("向量库初始化完成, available=%s", vs.is_available())

    ks = container.knowledge_service()

    vec_count = await ks.sync_all_vectors()
    logger.info("向量索引同步完成: %d 条", vec_count)

    from app.core.knowledge_graph import get_global_graph
    from app.core.graph_builder import GraphBuilder

    g = get_global_graph()
    gb = GraphBuilder(g)
    async with get_session_context() as session:
        rows = (await session.execute(
            select(KnowledgeItem.id, KnowledgeItem.title, KnowledgeItem.content, KnowledgeItem.category)
        )).all()
        items = [
            {"id": str(ki_id), "title": t, "content": c or "", "category": cat or "general"}
            for ki_id, t, c, cat in rows
        ]
        stats = gb.build_from_knowledge_base(items)
        g.save("./data/knowledge_graph.json")
        logger.info(
            "图谱构建完成: entities=%d, relations=%d",
            stats.get("entities_added", len(getattr(g, "entities", {}))),
            stats.get("relations_added", len(getattr(g, "relations", {}))),
        )

    async with get_session_context() as session:
        total = (await session.execute(select(KnowledgeItem))).scalars().all()
        logger.info("知识库总条目: %d", len(total))
        cats = {}
        for ki in total:
            cats[ki.category] = cats.get(ki.category, 0) + 1
        for c, n in sorted(cats.items(), key=lambda x: -x[1]):
            logger.info("  %s: %d", c, n)


if __name__ == "__main__":
    asyncio.run(main())
