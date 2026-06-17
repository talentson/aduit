"""R25 验收:检查知识库状态,找出空 title/content。"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select, func

from app.core.container import get_container
from app.infrastructure.models import KnowledgeItem


async def main():
    container = get_container()
    db = container.database()
    await db.init()

    async with db.session() as s:
        total = (await s.execute(select(func.count(KnowledgeItem.id)))).scalar_one()
        print(f"Total: {total}")

        rows = (await s.execute(
            select(KnowledgeItem.category, func.count(KnowledgeItem.id))
            .group_by(KnowledgeItem.category)
        )).all()
        print("By category:")
        for r in rows:
            print(f"  {r[0]}: {r[1]}")

        empties = (await s.execute(
            select(
                KnowledgeItem.id,
                KnowledgeItem.title,
                KnowledgeItem.content,
                KnowledgeItem.category,
            )
            .where(
                (KnowledgeItem.title.is_(None))
                | (KnowledgeItem.content.is_(None))
                | (KnowledgeItem.title == "")
                | (KnowledgeItem.content == "")
            )
        )).all()
        print(f"\nEmpty/None title or content: {len(empties)}")
        for r in empties[:10]:
            print(f"  id={r[0][:8]} title={r[1]!r:.30} cat={r[3]} content_len={len(r[2] or '')}")

        # 检查 None 的情况
        nulls = (await s.execute(
            select(KnowledgeItem.id)
            .where(KnowledgeItem.title.is_(None) | KnowledgeItem.content.is_(None))
        )).all()
        print(f"\nNull fields: {len(nulls)}")


if __name__ == "__main__":
    asyncio.run(main())
