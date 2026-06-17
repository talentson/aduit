"""R36 创建工作底稿相关表(work_papers, work_paper_evidence_links)。

幂等: 只在表不存在时创建。
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


async def main():
    from sqlalchemy import text
    from app.core.container import get_container
    container = get_container()
    db = container.database()
    await db.init()

    url = container.settings().database_url
    print(f"DB: {url}")

    target_tables = ["work_papers", "work_paper_evidence_links", "reports", "report_templates"]
    async with db.session() as s:
        if url.startswith("sqlite"):
            from app.infrastructure.models import Base
            for tname in target_tables:
                row = (await s.execute(
                    text(f"SELECT name FROM sqlite_master WHERE type='table' AND name='{tname}'")
                )).first()
                if row:
                    print(f"{tname} 表已存在,跳过")
                else:
                    if tname in Base.metadata.tables:
                        async with container.database()._engine.begin() as conn:
                            await conn.run_sync(Base.metadata.create_all, tables=[Base.metadata.tables[tname]])
                        print(f"✅ {tname} 表已创建")
        else:
            from app.infrastructure.models import Base
            async with container.database()._engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            print("✅ 所有表已 checkfirst 创建")


if __name__ == "__main__":
    asyncio.run(main())
