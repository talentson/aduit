"""D:\\新建文件夹 审计文档增量导入脚本

将D:\\新建文件夹内的审计相关文档（移送处理书、审计要情、EPC审计情况等）
增量导入知识库，支持.doc/.docx格式，内容指纹去重。
用法:
    python scripts/import_d_new_folder.py
    python scripts/import_d_new_folder.py --dry-run
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import logging
import os
import re
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).parent.parent))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("import_d_new")

SCAN_ROOT = Path(r"D:\新建文件夹")

SKIP_DIRS = {
    "node_modules", "__pycache__", ".git", ".venv", "venv", "env",
    "$RECYCLE.BIN", "System Volume Information", ".idea", ".vscode",
}

SUPPORTED_EXTS = {".doc", ".docx"}

D_FOLDER_CATEGORY_HINTS: dict[str, tuple[str, str, list[str]]] = {
    "移送": ("case", "移送处理书", ["移送处理书", "移送", "违纪", "违法", "线索"]),
}

D_FILENAME_HINTS: list[tuple[str, str, list[str]]] = [
    ("EPC", "case", ["EPC", "建设项目", "工程审计", "浮梁"]),
    ("黑手", "case", ["政府投资", "审计要情", "无形黑手", "工程腐败"]),
    ("塌方", "case", ["集体式塌方", "审计要情", "窝案", "串案"]),
    ("情况", "case", ["重要审计情况", "审计专报", "审计要情"]),
]


def extract_docx_text(path: Path) -> str:
    try:
        from docx import Document
        doc = Document(str(path))
        parts = []
        for para in doc.paragraphs:
            if para.text.strip():
                parts.append(para.text.strip())
        for table in doc.tables:
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells if c.text.strip()]
                if cells:
                    parts.append(" | ".join(cells))
        return "\n".join(parts)
    except Exception as e:
        logger.debug("docx解析失败 %s: %s", path.name, e)
        return ""


def extract_doc_text(path: Path) -> str:
    text = ""
    try:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        word = win32com.client.Dispatch("Word.Application")
        word.Visible = False
        word.DisplayAlerts = 0
        try:
            doc = word.Documents.Open(str(path.absolute()), ReadOnly=True)
            text = doc.Content.Text
            doc.Close(False)
        finally:
            word.Quit()
        pythoncom.CoUninitialize()
    except Exception as e:
        logger.debug("Word COM解析失败 %s: %s", path.name, e)
    if not text.strip():
        try:
            import docx2txt
            text = docx2txt.process(str(path)) or ""
        except Exception:
            pass
    if not text.strip():
        try:
            import textract
            raw = textract.process(str(path))
            text = raw.decode("utf-8", errors="ignore") if raw else ""
        except Exception:
            pass
    return text


def extract_file_text(path: Path) -> tuple[str, str]:
    ext = path.suffix.lower()
    try:
        if ext == ".docx":
            return ext, extract_docx_text(path)
        elif ext == ".doc":
            return ext, extract_doc_text(path)
    except Exception as e:
        logger.debug("读取失败 %s: %s", path, e)
    return ext, ""


def clean_content(text: str, max_len: int = 10000) -> str:
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"\*(.+?)\*", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"^\s*\|.+\|\s*$", "", text, flags=re.MULTILINE)
    text = re.sub(r"^[-=]{3,}$", "", text, flags=re.MULTILINE)
    text = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\r\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = text.strip()
    if len(text) > max_len:
        text = text[:max_len].rsplit("\n", 1)[0] + "\n...(内容过长已截断)"
    return text


def is_valid_content(text: str) -> bool:
    bad_markers = [
        "转换失败", "此文件无法自动解析", "Package not found",
        "docx转换未得到文本", "该文件为扫描图片", "文件是空的",
        "扫描件无法提取", "需要OCR",
    ]
    for m in bad_markers:
        if m in text:
            return False
    cleaned = re.sub(r"\s+", "", text)
    if len(cleaned) < 150:
        return False
    chinese = len(re.findall(r"[\u4e00-\u9fff]", text))
    if chinese < 80:
        return False
    if chinese / max(len(cleaned), 1) < 0.3:
        if chinese < 300:
            return False
    return True


def classify_d_file(file_path: Path, content: str) -> tuple[str, str, list[str]]:
    parts = list(file_path.parts)
    name = file_path.stem
    for dir_name, (cat, _src, tags) in D_FOLDER_CATEGORY_HINTS.items():
        if dir_name in parts:
            all_tags = list(tags)
            for kw in ["徐月霞", "闵敏", "润泉", "浮梁", "交通局", "于江", "公款私存", "分包"]:
                if kw in name or kw in content[:500]:
                    all_tags.append(kw)
            return cat, f"D新建文件夹/{dir_name}", all_tags
    for keyword, (cat, src, tags) in D_FILENAME_HINTS:
        if keyword in name:
            all_tags = list(tags)
            for kw in ["EPC", "浮梁", "政府投资", "窝案"]:
                if kw in name or kw in content[:500]:
                    all_tags.append(kw)
            return cat, f"D新建文件夹/{src}", all_tags
    if any(kw in name for kw in ["移送", "处理书"]):
        return "case", "D新建文件夹/移送处理书", ["移送处理书"]
    if any(kw in name for kw in ["要情", "情况"]):
        return "case", "D新建文件夹/审计要情", ["审计要情", "重要审计情况"]
    return "case", "D新建文件夹", ["审计文档"]


def extract_title(content: str, filename: str) -> str:
    for line in content.split("\n")[:20]:
        s = line.strip().lstrip("#").strip()
        if 4 <= len(s) <= 200 and not re.match(r"^(第\s*\d+\s*页|\d+\s*$|cid:)", s):
            return s
    stem = Path(filename).stem
    stem = re.sub(r"[_-]+", " ", stem).strip()
    stem = re.sub(r"^\d+[()（、.]", "", stem)
    return stem[:200] or filename


def scan_d_folder(root: Path) -> list[tuple[Path, str, str, str, str, list[str]]]:
    results: list[tuple[Path, str, str, str, str, list[str]]] = []
    stats = {"scanned": 0, "skipped_dir": 0, "skipped_ext": 0, "skipped_short": 0,
             "skipped_bad": 0, "errors": 0, "extracted": {}}
    if not root.exists():
        logger.error("目录不存在: %s", root)
        return results
    logger.info("扫描目录: %s", root)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for fn in filenames:
            stats["scanned"] += 1
            p = Path(dirpath) / fn
            ext = p.suffix.lower()
            fn.lower()
            if fn.startswith("~$"):
                continue
            if ext not in SUPPORTED_EXTS:
                stats["skipped_ext"] += 1
                continue
            try:
                fmt, text = extract_file_text(p)
                stats["extracted"][fmt] = stats["extracted"].get(fmt, 0) + 1
                if len(text.strip()) < 100:
                    stats["skipped_short"] += 1
                    logger.warning("文本过短跳过: %s", fn)
                    continue
                if not is_valid_content(text):
                    stats["skipped_bad"] += 1
                    logger.warning("内容无效跳过: %s", fn)
                    continue
                cleaned = clean_content(text)
                cat, src, tags = classify_d_file(p, cleaned)
                title = extract_title(cleaned, fn)
                results.append((p, fmt, title, cat, src, tags, cleaned))
            except Exception as e:
                stats["errors"] += 1
                logger.debug("读取失败 %s: %s", p, e)
    logger.info("扫描汇总: 共扫描=%d, 有效=%d, 跳过扩展名=%d, 过短=%d, 无效=%d, 错误=%d",
                stats["scanned"], len(results), stats["skipped_ext"],
                stats["skipped_short"], stats["skipped_bad"], stats["errors"])
    logger.info("格式统计: %s", stats["extracted"])
    return results


CATEGORY_NAMES = {
    "regulation": "审计法规",
    "method": "审计方法",
    "case": "审计案例",
    "issue": "审计问题",
    "general": "通用知识",
}


async def do_import(dry_run: bool = False, limit: int | None = None):
    from sqlalchemy import func, select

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
        logger.warning("向量库初始化失败: %s", e)

    files = scan_d_folder(SCAN_ROOT)
    if limit:
        files = files[:limit]

    async with get_session_context() as session:
        existing_count = (await session.execute(select(func.count(KnowledgeItem.id)))).scalar_one()
        logger.info("数据库现有知识条目: %d", existing_count)
        existing_hashes: set[str] = set()
        rows = (await session.execute(select(KnowledgeItem.content))).scalars().all()
        for c in rows:
            if c:
                core = re.sub(r"【来源:[^】]+】\n?", "", c[:500]).strip()
                existing_hashes.add(hashlib.md5(core.encode("utf-8")).hexdigest()[:16])
        logger.info("已有内容指纹: %d", len(existing_hashes))

    prepared = []
    for _fpath, _fmt, title, cat, src, tags, cleaned in files:
        core = re.sub(r"【来源:[^】]+】\n?", "", cleaned[:500]).strip()
        h = hashlib.md5(core.encode("utf-8")).hexdigest()[:16]
        if h in existing_hashes:
            logger.info("去重跳过: %s", title[:50])
            continue
        tag_str = " ".join(tags) if tags else ""
        prefixed_content = f"【来源:{src}】\n标签: {tag_str}\n\n{cleaned}" if tag_str else f"【来源:{src}】\n{cleaned}"
        prepared.append((h, title, cat, src, prefixed_content))

    if dry_run:
        cat_counts: dict[str, int] = {}
        print("\n" + "=" * 70)
        print("DRY RUN 预览（不写入数据库）")
        print("=" * 70)
        print(f"\n扫描文件总数: {len(files)}")
        print(f"已在库中(去重跳过): {len(files) - len(prepared)}")
        print(f"将新增条目: {len(prepared)}")
        print("\n待导入文件列表:")
        for _h, title, cat, src, _content in prepared:
            cat_counts[cat] = cat_counts.get(cat, 0) + 1
            print(f"  - [{CATEGORY_NAMES.get(cat, cat)}] {title[:60]}  ({src})")
        print("\n分类统计:")
        for cat in CATEGORY_NAMES:
            print(f"  {CATEGORY_NAMES[cat]}: {cat_counts.get(cat, 0)}")
        return

    logger.info("待导入 %d 条, 开始写入...", len(prepared))
    stats = {"created": 0, "errors": 0, "by_category": dict.fromkeys(CATEGORY_NAMES, 0)}
    async with get_session_context() as session:
        for i, (h, title, cat, _src, content) in enumerate(prepared, 1):
            try:
                await ks.create_item(session, title=title[:500], content=content, category=cat)
                existing_hashes.add(h)
                stats["created"] += 1
                stats["by_category"][cat] = stats["by_category"].get(cat, 0) + 1
                if i % 10 == 0:
                    await session.commit()
                    logger.info("写入进度: %d/%d, created=%d", i, len(prepared), stats["created"])
            except Exception as e:
                stats["errors"] += 1
                logger.warning("写入失败 %s: %s", title[:30], e)
        await session.commit()

    logger.info("数据写入完成, 开始同步向量索引...")
    try:
        vec_counts = await ks.sync_all_vectors()
        stats["vectors"] = vec_counts["written"]
        stats["vector_counts"] = vec_counts
        if vec_counts["mismatch"]:
            logger.error("向量索引核对不上: %s", vec_counts)
    except Exception as e:
        logger.warning("向量同步失败: %s", e)
        # N67(c)：同步失败时向量条数是"未知"，不是 -1。-1 已被 sync_all_vectors 四个数的
        # collection_count=-1（"读不出来"）占用，往计数位写 -1 会让同一个 -1 说两件事。
        stats["vector_sync_failed"] = True

    logger.info("开始构建知识图谱...")
    try:
        from app.core.graph_builder import GraphBuilder
        from app.core.knowledge_graph import get_global_graph
        g = get_global_graph()
        gb = GraphBuilder(g)
        async with get_session_context() as session:
            rows = (await session.execute(
                select(KnowledgeItem.id, KnowledgeItem.title, KnowledgeItem.content, KnowledgeItem.category)
            )).all()
            items = [{"id": str(kid), "title": t, "content": c or "", "category": cat or "general"}
                     for kid, t, c, cat in rows]
            gs = gb.build_from_knowledge_base(items)
            g.save("./data/knowledge_graph.json")
            stats["graph_entities"] = gs.get("entities_added", 0)
            stats["graph_relations"] = gs.get("relations_added", 0)
    except Exception as e:
        logger.warning("图谱构建失败: %s", e)

    print("\n" + "=" * 60)
    print("D:\\新建文件夹 导入完成")
    print("=" * 60)
    print(f"  有效文件总数:   {len(files)}")
    print(f"  新增条目:       {stats['created']}")
    print(f"  写入错误:       {stats['errors']}")
    print("\n分类明细:")
    for cat, cn in CATEGORY_NAMES.items():
        cnt = stats['by_category'].get(cat, 0)
        if cnt > 0:
            print(f"  {cn}: {cnt}")
    if stats.get("vector_sync_failed"):
        print("\n向量索引条目: 同步失败，未知（不计为 0；可用 /knowledge/reindex 补）")
    elif stats.get("vectors") is not None:
        print(f"\n向量索引条目: {stats['vectors']}")
    if "graph_entities" in stats:
        print(f"图谱实体: {stats['graph_entities']}, 关系: {stats['graph_relations']}")


def main():
    parser = argparse.ArgumentParser(description="D:\\新建文件夹 审计文档增量导入")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    asyncio.run(do_import(dry_run=args.dry_run, limit=args.limit))


if __name__ == "__main__":
    main()
