import asyncio
import hashlib
import os
import re
import sys

sys.path.insert(0, '.')
from pathlib import Path


async def import_remaining():
    from docx import Document
    from sqlalchemy import select

    from app.core.config import get_settings
    from app.core.container import init_container
    from app.infrastructure.database import get_session_context
    from app.infrastructure.models import KnowledgeItem

    settings = get_settings()
    container = init_container(settings)
    ks = container.knowledge_service()
    try:
        vs = container.vector_store()
        if hasattr(vs, "initialize"):
            await vs.initialize()
    except Exception as e:
        print(f"向量库初始化跳过: {e}")

    root = Path(r'D:\新建文件夹')
    targets = []
    for fn in os.listdir(root):
        p = root / fn
        if p.is_file() and p.suffix.lower() == '.docx':
            doc_test = Document(str(p))
            first_para = next((par.text.strip() for par in doc_test.paragraphs if par.text.strip()), '')
            title = first_para if 4 <= len(first_para) <= 100 else p.stem
            tags = ["审计要情"]
            if "黑手" in fn or "无形黑手" in first_para:
                tags.extend(["政府投资", "工程腐败", "徐月霞"])
            elif "塌方" in fn or "集体式" in first_para:
                tags.extend(["集体腐败", "润泉公司", "水利资金"])
            targets.append((p, title, "case", "D新建文件夹/审计要情", tags))

    async with get_session_context() as session:
        existing_hashes = set()
        rows = (await session.execute(select(KnowledgeItem.content))).scalars().all()
        for c in rows:
            if c:
                core = re.sub(r"【来源:[^】]+】\n?", "", c[:500]).strip()
                existing_hashes.add(hashlib.md5(core.encode("utf-8")).hexdigest()[:16])

        created = 0
        for fpath, title, cat, src, tags in targets:
            doc = Document(str(fpath))
            parts = []
            for para in doc.paragraphs:
                if para.text.strip():
                    parts.append(para.text.strip())
            for table in doc.tables:
                for row in table.rows:
                    cells = [c.text.strip() for c in row.cells if c.text.strip()]
                    if cells:
                        parts.append(" | ".join(cells))
            text = "\n".join(parts)
            cleaned = re.sub(r"[ \t]+", " ", text)
            cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
            core = cleaned[:500].strip()
            h = hashlib.md5(core.encode("utf-8")).hexdigest()[:16]
            if h in existing_hashes:
                print(f"去重跳过: {title[:40]}")
                continue
            tag_str = " ".join(tags)
            content = f"【来源:{src}】\n标签: {tag_str}\n\n{cleaned}"
            await ks.create_item(session, title=title[:500], content=content, category=cat)
            existing_hashes.add(h)
            created += 1
            print(f"已导入: {title[:60]}")
        await session.commit()

    print(f"\n补充导入完成，新增 {created} 条")
    try:
        vec_counts = await ks.sync_all_vectors()
        print(f"向量索引同步: {vec_counts}")
        if vec_counts["mismatch"] or vec_counts["collection_count"] < 0:
            print("!! 核对不上的条数不为 0 或 collection 条数读不出来：索引没建完")
    except Exception as e:
        print(f"向量同步失败: {e}")

asyncio.run(import_remaining())
