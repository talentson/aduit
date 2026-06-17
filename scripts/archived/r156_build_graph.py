"""R156: 从知识库数据库构建知识图谱。"""
from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


async def main() -> int:
    from sqlalchemy import select

    from app.core.config import get_settings
    from app.core.graph_builder import GraphBuilder
    from app.core.knowledge_graph import get_global_graph
    from app.infrastructure.database import Database
    from app.infrastructure.models import KnowledgeItem

    print("=" * 70)
    print("R156: 从知识库构建知识图谱")
    print("=" * 70)

    settings = get_settings()
    db = Database(settings)
    await db.init()
    graph = get_global_graph()
    graph.clear()
    builder = GraphBuilder(graph)

    async with db.session() as session:
        rows = (await session.execute(select(KnowledgeItem))).scalars().all()
        print(f"知识库文档数: {len(rows)}")
        items = [
            {
                "id": f"kb-{r.id}",
                "title": r.title,
                "content": r.content or "",
                "category": r.category or "",
            }
            for r in rows
        ]
    t0 = time.perf_counter()
    stats = builder.build_from_knowledge_base(items)
    elapsed = (time.perf_counter() - t0) * 1000

    print(f"\n构建耗时: {elapsed:.0f}ms")
    print(f"文档处理: {stats['documents']}")
    print(f"实体新增: {stats['entities_added']}")
    print(f"关系新增: {stats['relations_added']}")
    print(f"法规引用: {stats['laws_referenced']}")
    print(f"\n图谱统计: {graph.stats()}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
