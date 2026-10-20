"""从本地所有磁盘批量导入审计资源到知识库。

支持多根目录扫描，多种格式（md/txt/pdf/doc/docx/wps），内容指纹去重。
用法:
    python scripts/import_all_audit_docs.py
    python scripts/import_all_audit_docs.py --dry-run
    python scripts/import_all_audit_docs.py --reset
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
logger = logging.getLogger("import_all")

SCAN_ROOTS = [
    Path(r"E:\audit\资源收集"),
    Path(r"E:\电子书库"),
    Path(r"E:\小二工作区"),
    Path(r"E:\审计报告"),
    Path(r"E:\个人知识库"),
    Path(r"C:\Users\talen\Desktop"),
    Path(r"C:\Users\talen\Documents\audit_system"),
    Path(r"C:\Users\talen\Downloads\AuditWen-main"),
    Path(r"D:\新建文件夹"),
]

SKIP_DIRS = {
    "node_modules", "__pycache__", ".git", ".venv", "venv", "env",
    "$RECYCLE.BIN", "System Volume Information", ".idea", ".vscode",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", "dist", "build",
    ".trae", ".arts", ".sisyphus", ".codeartsdoer", ".lingma",
    "chroma", "faiss_index", "vector_db", "rerank_db", "logs",
    "backups", "uploads", "output", "outputs", "temp", "test_data",
    "test_reports", "e2e_test_screenshots", "migrations", "alembic",
    "audit_data.egg-info", ".github", ".devcontainer", ".planning",
    "worktrees", ".worktrees",
}

SUPPORTED_EXTS = {".md", ".txt", ".pdf", ".docx", ".doc"}
AUDIT_DIR_HINTS = ("审计", "audit", "法规", "造价", "工程", "财务", "会计", "招投",
                   "内审", "案例", "底稿", "取证", "报告", "PPP", "投资", "预算", "决算",
                   "ebook", "电子书", "工作区", "知识库", "资源", "培训", "项目")

CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "regulation": [
        "法", "条例", "规定", "办法", "准则", "规则", "细则", "规范",
        "法律", "法规", "规章", "制度", "标准", "通知", "意见", "决定",
        "规程", "司法解释", "批复", "指引",
    ],
    "method": [
        "方法", "指南", "手册", "经验", "技巧", "流程", "步骤", "方案",
        "实务", "操作", "培训", "教材", "试题", "参考答案",
        "思路", "要点", "风险控制", "实施方案", "工作方案",
    ],
    "case": [
        "案例", "实例", "纠纷", "判例", "示例", "审计信息要点", "汇总报告",
        "审计报告", "整改情况报告", "预算执行", "财政收支", "工程审计",
        "PPP项目", "绩效审计", "经责审计", "经济责任",
    ],
    "issue": [
        "问题", "违规", "违纪", "定性", "处罚", "误区", "风险",
        "处理", "常见", "漏洞", "漏算", "签证", "整改", "问题清单",
        "常见问题", "违纪问题",
    ],
}

DIR_CATEGORY_HINTS: dict[str, str] = {
    "审计法规": "regulation", "建筑法规": "regulation", "公路法规": "regulation",
    "水利水电法规": "regulation", "工程造价法规": "regulation", "固定资产审计资料": "regulation",
    "招投标规定": "regulation", "民生法规": "regulation", "涉农资金法规": "regulation",
    "节能减排": "regulation", "乡村振兴": "regulation",
    "审计公文": "method", "北大法宝": "method", "南审培训": "method",
    "造价员": "method", "培训课件": "method", "景德镇培训": "method",
    "审计报告": "case", "报告": "case", "审计案例": "case",
    "审计取证": "issue", "问题清单": "issue", "违纪": "issue",
}


def is_probably_audit_content(path: Path, content_sample: str = "") -> bool:
    p = str(path).lower()
    name = path.stem.lower()
    text = (p + " " + name + " " + content_sample[:200].lower())
    for kw in ("审计", "audit", "造价", "工程", "财务", "会计", "法规", "招投", "内审",
               "底稿", "取证", "预算", "决算", "结算", "合同", "监理", "施工", "ppp",
               "财政", "投资", "基建", "竣工", "定额", "清单", "违规", "违纪", "整改",
               "报告", "案例", "方法", "指南", "手册", "条例", "规定", "办法", "准则",
               "ebook", "电子书", "知识库", "资源收集", "工作区"):
        if kw in text:
            return True
    return False


def extract_pdf_text(path: Path) -> str:
    text = ""
    try:
        import pdfplumber
        with pdfplumber.open(str(path)) as pdf:
            parts = []
            for page in pdf.pages[:60]:
                t = page.extract_text() or ""
                if t.strip():
                    parts.append(t)
            text = "\n".join(parts)
    except Exception:
        pass
    if not text.strip():
        try:
            import fitz
            doc = fitz.open(str(path))
            text = "\n".join(page.get_text() for page in doc[:60])
            doc.close()
        except Exception:
            pass
    return text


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
    except Exception:
        pass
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


def extract_wps_text(path: Path) -> str:
    return extract_doc_text(path)


def extract_file_text(path: Path) -> tuple[str, str]:
    """返回 (format_label, text_content)"""
    ext = path.suffix.lower()
    try:
        if ext in (".md", ".txt", ".rtf"):
            for enc in ("utf-8", "gbk", "gb18030", "utf-16"):
                try:
                    return ext, path.read_text(encoding=enc, errors="ignore")
                except (UnicodeDecodeError, LookupError):
                    continue
            return ext, ""
        elif ext == ".pdf":
            return ext, extract_pdf_text(path)
        elif ext == ".docx":
            return ext, extract_docx_text(path)
        elif ext in (".doc", ".wps"):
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
    no_header = re.sub(r"第\s*\d+\s*页", "", text)
    no_header = re.sub(r"(cid:\d+)", "", no_header)
    no_header = re.sub(r"\s+", "", no_header)
    if len(no_header) < 100:
        return False
    if len(re.findall(r"[\u4e00-\u9fff]", text)) / max(len(cleaned), 1) < 0.3:
        if chinese < 300:
            return False
    return True


def classify_file(file_path: Path, content: str) -> str:
    name = file_path.stem
    parts = [p.lower() for p in file_path.parts]
    for part in parts:
        for hint_dir, cat in DIR_CATEGORY_HINTS.items():
            if hint_dir.lower() in part:
                return cat
    name_lower = name.lower()
    text_head = (name + content[:1200]).lower()
    scores = {"regulation": 0, "method": 0, "case": 0, "issue": 0, "general": 0}
    for cat, keywords in CATEGORY_KEYWORDS.items():
        for kw in keywords:
            if kw in name_lower:
                scores[cat] += 5
            if kw in text_head:
                scores[cat] += 1
    if re.search(r"第[一二三四五六七八九十百]+[条章节编]", content[:1500]):
        scores["regulation"] += 5
    if any(w in content[:800] for w in ("罚款", "处罚", "处分", "责令", "予以")):
        scores["regulation"] += 2
    if re.search(r"^\d+[\.\)、]", content[:1500], re.MULTILINE):
        scores["method"] += 1
    if any(w in text_head for w in ("整改情况", "预算执行审计", "审计查出", "审计结果")):
        scores["case"] += 4
    best = max(scores, key=scores.get)
    return best if scores[best] > 2 else "general"


def extract_title(content: str, filename: str) -> str:
    for line in content.split("\n")[:20]:
        s = line.strip().lstrip("#").strip()
        if 4 <= len(s) <= 200 and not re.match(r"^(第\s*\d+\s*页|\d+\s*$|cid:)", s):
            return s
    stem = Path(filename).stem
    stem = re.sub(r"[_-]+", " ", stem).strip()
    return stem[:200] or filename


def find_audit_root(root: Path) -> Path:
    """如果根目录下存在审计相关子目录，返回子目录；否则返回原根目录。"""
    if not root.exists():
        return root
    try:
        entries = list(root.iterdir())
    except (PermissionError, OSError):
        return root
    sub_dirs = [e for e in entries if e.is_dir() and not e.name.startswith(".")]
    audit_subs = [d for d in sub_dirs if any(h in d.name for h in AUDIT_DIR_HINTS)]
    if audit_subs:
        return root
    return root


def scan_all_files(roots: list[Path]) -> list[tuple[Path, str, str]]:
    """返回 (path, format, content) 列表。"""
    results: list[tuple[Path, str, str]] = []
    stats = {"scanned": 0, "skipped_dir": 0, "skipped_ext": 0, "skipped_short": 0,
             "skipped_bad": 0, "errors": 0, "skipped_name": 0, "extracted": {}}
    BAD_NAME_PARTS = ("readme", ".sync-conflict", "conflict-", "~$", "新建文件夹", "_files")
    for root in roots:
        root = find_audit_root(root)
        if not root.exists():
            logger.warning("跳过不存在的目录: %s", root)
            continue
        logger.info("扫描目录: %s", root)
        root_parts_len = len(root.parts)
        for dirpath, dirnames, filenames in os.walk(root):
            cur_depth = len(Path(dirpath).parts) - root_parts_len
            if cur_depth > 8:
                dirnames[:] = []
                continue
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
            for fn in filenames:
                stats["scanned"] += 1
                p = Path(dirpath) / fn
                ext = p.suffix.lower()
                fn_lower = fn.lower()
                if any(bad in fn_lower for bad in BAD_NAME_PARTS):
                    stats["skipped_name"] += 1
                    continue
                if ext not in SUPPORTED_EXTS:
                    stats["skipped_ext"] += 1
                    continue
                try:
                    fmt, text = extract_file_text(p)
                    stats["extracted"][fmt] = stats["extracted"].get(fmt, 0) + 1
                    if len(text.strip()) < 100:
                        stats["skipped_short"] += 1
                        continue
                    if not is_valid_content(text):
                        stats["skipped_bad"] += 1
                        continue
                    results.append((p, fmt, text))
                except Exception as e:
                    stats["errors"] += 1
                    logger.debug("读取失败 %s: %s", p, e)
                if stats["scanned"] % 1000 == 0:
                    logger.info("进度: 已扫描 %d 文件, 有效 %d", stats["scanned"], len(results))
    logger.info("扫描汇总: 共扫描=%d, 有效=%d, 跳过扩展名=%d, 文件名无效=%d, 过短=%d, 无效=%d, 错误=%d",
                stats["scanned"], len(results), stats["skipped_ext"], stats["skipped_name"],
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


def make_source_label(path: Path) -> str:
    for root in SCAN_ROOTS:
        try:
            rel = path.relative_to(root)
            root_label = root.name or root.drive
            return f"{root_label}/{rel}"
        except ValueError:
            continue
    return str(path)


async def do_import(dry_run: bool = False, limit: int | None = None, reset: bool = False):
    from sqlalchemy import delete, func, select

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

    files = scan_all_files(SCAN_ROOTS)
    if limit:
        files = files[:limit]

    async with get_session_context() as session:
        existing_count = (await session.execute(select(func.count(KnowledgeItem.id)))).scalar_one()
        logger.info("数据库现有知识条目: %d", existing_count)
        existing_hashes: set[str] = set()
        if reset:
            logger.warning("RESET模式: 清空知识库!")
            await session.execute(delete(KnowledgeItem))
            await session.commit()
        else:
            rows = (await session.execute(select(KnowledgeItem.content))).scalars().all()
            for c in rows:
                if c:
                    core = re.sub(r"【来源:[^】]+】\n?", "", c[:500]).strip()
                    existing_hashes.add(hashlib.md5(core.encode("utf-8")).hexdigest()[:16])
            logger.info("已有内容指纹: %d", len(existing_hashes))

    prepared = []
    for fpath, _fmt, content in files:
        cleaned = clean_content(content)
        core = re.sub(r"【来源:[^】]+】\n?", "", cleaned[:500]).strip()
        h = hashlib.md5(core.encode("utf-8")).hexdigest()[:16]
        if h in existing_hashes:
            continue
        title = extract_title(cleaned, fpath.name)
        cat = classify_file(fpath, cleaned)
        src = make_source_label(fpath)
        prepared.append((h, title, cat, src, cleaned))

    if dry_run:
        cat_counts: dict[str, int] = {}
        samples: dict[str, list[str]] = {}
        for _h, title, cat, src, _cleaned in prepared:
            cat_counts[cat] = cat_counts.get(cat, 0) + 1
            samples.setdefault(cat, []).append(f"  - [{CATEGORY_NAMES[cat]}] {title[:55]}  ({src[:60]})")
        print("\n" + "=" * 70)
        print("DRY RUN 预览（不写入数据库）")
        print("=" * 70)
        print(f"\n扫描文件总数: {len(files)}")
        print(f"已在库中(去重跳过): {len(files) - len(prepared)}")
        print(f"将新增条目: {len(prepared)}")
        print("\n分类统计:")
        for cat in ["regulation", "method", "case", "issue", "general"]:
            print(f"  {CATEGORY_NAMES[cat]}: {cat_counts.get(cat, 0)}")
        print("\n各类别样例:")
        for cat in ["regulation", "method", "case", "issue", "general"]:
            if samples.get(cat):
                print(f"\n[{CATEGORY_NAMES[cat]}]")
                for s in samples[cat][:3]:
                    print(s)
        return

    logger.info("待导入 %d 条, 开始写入...", len(prepared))
    stats = {"created": 0, "errors": 0, "by_category": dict.fromkeys(CATEGORY_NAMES, 0)}
    BATCH = 100
    async with get_session_context() as session:
        for i, (h, title, cat, src, cleaned) in enumerate(prepared, 1):
            try:
                prefixed_content = f"【来源:{src}】\n{cleaned}"
                await ks.create_item(session, title=title[:500], content=prefixed_content, category=cat)
                existing_hashes.add(h)
                stats["created"] += 1
                stats["by_category"][cat] = stats["by_category"].get(cat, 0) + 1
                if i % BATCH == 0:
                    await session.commit()
                    logger.info("写入进度: %d/%d, created=%d", i, len(prepared), stats["created"])
            except Exception as e:
                stats["errors"] += 1
                if stats["errors"] <= 5:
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
    print("✅ 导入完成")
    print("=" * 60)
    print(f"  有效文件总数:   {len(files)}")
    print(f"  新增条目:       {stats['created']}")
    print(f"  写入错误:       {stats['errors']}")
    print("\n分类明细:")
    for cat, cn in CATEGORY_NAMES.items():
        print(f"  {cn}: {stats['by_category'].get(cat, 0)}")
    if stats.get("vector_sync_failed"):
        print("\n向量索引条目: 同步失败，未知（不计为 0；可用 /knowledge/reindex 补）")
    elif stats.get("vectors") is not None:
        print(f"\n向量索引条目: {stats['vectors']}")
    if "graph_entities" in stats:
        print(f"图谱实体: {stats['graph_entities']}, 关系: {stats['graph_relations']}")


def main():
    parser = argparse.ArgumentParser(description="从本地全磁盘批量导入审计资源")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()
    asyncio.run(do_import(dry_run=args.dry_run, limit=args.limit, reset=args.reset))


if __name__ == "__main__":
    main()
