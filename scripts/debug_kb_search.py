"""R26 debug: 测试知识库搜索以验证 workbench 的 knowledge_refs。"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


async def main():
    from app.core.container import get_container
    container = get_container()
    db = container.database()
    await db.init()
    repo = container.knowledge_repository()
    from app.services.knowledge_service import KnowledgeService
    kb_svc = KnowledgeService(repo=repo)

    test_queries = ["超概算", "未公开招标", "化整为零", "白条入账", "往来款长期挂账"]
    cats = ["法规", "审计案例", "方法"]

    for q in test_queries:
        print(f"\n查询: {q}")
        for cat in cats:
            results = await kb_svc.search(query=q, top_k=3, category=cat, mode="hybrid", session=None)
            print(f"  [{cat}] {len(results)} 条")
            for r in results[:2]:
                title = (r.get("metadata") or {}).get("title", "")[:30]
                print(f"    - {title}")


if __name__ == "__main__":
    asyncio.run(main())
