"""R25 验收:测试 list-cursor 端点是否正常返回。"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


async def main():
    from app.core.container import get_container
    from app.services.knowledge_service import KnowledgeService

    container = get_container()
    db = container.database()
    await db.init()
    repo = container.knowledge_repository()
    svc = KnowledgeService(repo=repo)

    async with db.session() as session:
        result = await svc.list_items_cursor(session, limit=5)
        print(f"Total: {result.get('total')}")
        print(f"Has more: {result.get('has_more')}")
        print(f"Next cursor: {result.get('next_cursor')}")
        print(f"Items count: {len(result.get('items', []))}")
        for it in result.get("items", [])[:3]:
            print(f"  - id={it.get('id', '')[:8]} title={it.get('title', '')[:30]!r} content_len={len(it.get('content', ''))}")

        # 测试 dict → response 转换
        from app.api.knowledge import _to_response, _to_export_item
        from app.api.schemas import KnowledgeItemResponse, KnowledgeExportItem

        sample = result["items"][0] if result["items"] else {}
        try:
            r = _to_response(sample)
            print(f"\n_to_response(dict) OK: id={r.id[:8]} title={r.title[:30]!r} content_len={len(r.content)}")
        except Exception as e:
            print(f"\n_to_response(dict) FAIL: {e}")
            return False

        try:
            e = _to_export_item(sample)
            print(f"_to_export_item(dict) OK: id={e.id[:8]} title={e.title[:30]!r}")
        except Exception as e:
            print(f"_to_export_item(dict) FAIL: {e}")
            return False

        return True


if __name__ == "__main__":
    ok = asyncio.run(main())
    sys.exit(0 if ok else 1)
