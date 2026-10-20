"""从"资源收集"目录批量导入审计资料到数据库知识库。

扫描 资源收集/ 下所有 .md 文件,按文件名+内容关键词自动分类,
直接写入数据库并构建向量索引。支持增量导入(跳过已存在标题)。

用法:
    python scripts/import_local_resources.py              # 全量扫描导入
    python scripts/import_local_resources.py --dry-run    # 预览不写入
    python scripts/import_local_resources.py --limit 100  # 只导入前100个
    python scripts/import_local_resources.py --reset      # 清空后重新导入
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import logging
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).parent.parent))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("import_resources")

RES_DIR = Path("资源收集")

CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "regulation": [
        "法", "条例", "规定", "办法", "准则", "规则", "细则", "规范",
        "法律", "法规", "规章", "制度", "标准", "通知", "意见", "决定",
        "规程", "司法解释", "批复",
    ],
    "method": [
        "方法", "指南", "手册", "经验", "技巧", "流程", "步骤", "方案",
        "实务", "操作", "指引", "秘籍", "经验分享", "怎样", "如何",
        "培训", "教材", "试题", "参考答案", "目录", "前言",
    ],
    "case": [
        "案例", "实例", "纠纷", "判例", "示例", "索赔",
        "审计信息要点", "大型工程", "报告", "汇总报告",
    ],
    "issue": [
        "问题", "违规", "违纪", "定性", "处罚", "误区", "风险",
        "处理", "常见", "漏洞", "漏算", "签证",
    ],
}

DIR_CATEGORY_HINTS: dict[str, str] = {
    "审计法规": "regulation",
    "建筑法规": "regulation",
    "公路法规": "regulation",
    "水利水电法规": "regulation",
    "工程造价法规": "regulation",
    "固定资产审计资料": "regulation",
    "招投标规定": "regulation",
    "民生法规": "regulation",
    "涉农资金法规": "regulation",
    "审计公文": "method",
    "北大法宝": "method",
    "南审培训": "method",
    "造价员": "method",
    "图集": "method",
    "导入资料_2026": "general",
    "新建文件夹": "general",
    "doc": "general",
    "docx": "general",
    "pdf": "general",
}


def classify_file(file_path: Path, content: str) -> str:
    """根据文件路径(目录名)、文件名、内容关键词分类。"""
    name = file_path.stem
    parts = [p.lower() for p in file_path.parts]

    for part in parts:
        for hint_dir, cat in DIR_CATEGORY_HINTS.items():
            if hint_dir.lower() in part:
                if cat != "general":
                    return cat

    name_lower = name.lower()
    text_head = (name + content[:800]).lower()

    scores = {"regulation": 0, "method": 0, "case": 0, "issue": 0, "general": 0}
    for cat, keywords in CATEGORY_KEYWORDS.items():
        for kw in keywords:
            if kw in name_lower:
                scores[cat] += 4
            if kw in text_head:
                scores[cat] += 1

    if re.search(r"第[一二三四五六七八九十百]+[条章节编]", content[:1000]):
        scores["regulation"] += 5
    if "罚款" in content[:500] or "处罚" in content[:500] or "处分" in content[:500]:
        scores["regulation"] += 2
    if re.search(r"^\d+[\.\)、]", content[:1000], re.MULTILINE):
        scores["method"] += 1

    best = max(scores, key=scores.get)
    return best if scores[best] > 2 else "general"


def extract_title(content: str, filename: str) -> str:
    """从markdown内容第一行#标题提取,否则用文件名。"""
    for line in content.split("\n")[:15]:
        s = line.strip()
        if s.startswith("#"):
            title = s.lstrip("#").strip()
            if 2 <= len(title) <= 200:
                return title
    stem = Path(filename).stem
    stem = re.sub(r"[_-]+", " ", stem).strip()
    return stem or filename


def clean_content(text: str, max_len: int = 8000) -> str:
    """清理markdown格式,保留纯文本。"""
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
    """判断内容是否是有价值的审计文档（过滤转换失败/垃圾占位符/页眉页脚文件）。"""
    bad_markers = [
        "转换失败",
        "此文件无法自动解析",
        "Package not found",
        "docx转换未得到文本",
        "该文件为扫描图片",
        "文件是空的",
    ]
    for m in bad_markers:
        if m in text:
            return False
    cleaned = re.sub(r"\s+", "", text)
    if len(cleaned) < 200:
        return False
    chinese = len(re.findall(r"[\u4e00-\u9fff]", text))
    if chinese < 100:
        return False
    no_header = re.sub(r"第\s*\d+\s*页", "", text)
    no_header = re.sub(r"(封面页|版权页|前言页|目录页|书名页)", "", no_header)
    no_header = re.sub(r"\s+", "", no_header)
    if len(no_header) < 150:
        return False
    first_200 = text[:400]
    if len(re.findall(r"第\s*\d+\s*页", first_200)) >= 2:
        body = text[400:]
        if len(re.findall(r"[\u4e00-\u9fff]", body)) < 80:
            return False
    bad_titles = ["封面", "附表", "附件一", "情况表", "名单"]
    title_line = ""
    for line in text.split("\n")[:20]:
        s = line.strip().lstrip("#").strip()
        if len(s) >= 4 and not re.match(r"^第\s*\d+\s*页", s):
            title_line = s
            break
    if title_line:
        bad_title_count = sum(1 for bt in bad_titles if bt in title_line)
        if bad_title_count >= 2 and chinese < 200:
            return False
    return True


def scan_md_files(res_dir: Path, min_chars: int = 80) -> list[tuple[Path, str]]:
    """扫描所有符合条件的markdown文件,返回(路径, 内容)列表。"""
    files: list[tuple[Path, str]] = []
    skipped_short = 0
    skipped_err = 0
    skipped_bad = 0
    for md_file in res_dir.rglob("*.md"):
        if any(part.startswith(".") for part in md_file.parts):
            continue
        if ".sync" in md_file.name or "conflict" in md_file.name.lower():
            continue
        if md_file.name in ("README.md",):
            continue
        try:
            content = md_file.read_text(encoding="utf-8", errors="ignore")
            if len(content.strip()) < min_chars:
                skipped_short += 1
                continue
            if not is_valid_content(content):
                skipped_bad += 1
                continue
            files.append((md_file, content))
        except Exception as e:
            skipped_err += 1
            logger.debug("跳过无法读取的文件 %s: %s", md_file, e)
    logger.info("扫描完成: 有效文件=%d, 过短跳过=%d, 无效内容=%d, 读取失败=%d",
                len(files), skipped_short, skipped_bad, skipped_err)
    return files


CATEGORY_NAMES = {
    "regulation": "审计法规",
    "method": "审计方法",
    "case": "审计案例",
    "issue": "审计问题",
    "general": "通用知识",
}


async def do_import(
    dry_run: bool = False,
    limit: int | None = None,
    reset: bool = False,
) -> None:
    from sqlalchemy import delete, func, select

    from app.core.config import get_settings
    from app.core.container import init_container
    from app.infrastructure.database import get_session_context
    from app.infrastructure.models import KnowledgeItem
    from app.services.knowledge_service import KnowledgeService

    settings = get_settings()
    container = init_container(settings)
    ks = container.knowledge_service()

    try:
        vs = container.vector_store()
        if hasattr(vs, "initialize"):
            await vs.initialize()
            logger.info("向量库初始化完成")
    except Exception as e:
        logger.warning("向量库初始化失败(将继续导入): %s", e)

    if not RES_DIR.exists():
        logger.error("资源目录不存在: %s", RES_DIR.resolve())
        sys.exit(1)

    files = scan_md_files(RES_DIR)
    if limit is not None:
        files = files[:limit]
        logger.info("限制导入数量: %d", limit)

    async with get_session_context() as session:
        existing_count = (await session.execute(select(func.count(KnowledgeItem.id)))).scalar_one()
        logger.info("数据库现有知识条目: %d", existing_count)

        existing_hashes: set[str] = set()
        if not reset:
            rows = (await session.execute(
                select(KnowledgeItem.content)
            )).scalars().all()
            for content in rows:
                if content:
                    core = re.sub(r"【来源:[^】]+】\n?", "", content[:500]).strip()
                    h = hashlib.md5(core.encode("utf-8")).hexdigest()[:16]
                    existing_hashes.add(h)
            logger.info("已有内容指纹(去重检查): %d", len(existing_hashes))
        else:
            logger.warning("RESET模式: 将清空知识库所有条目!")
            await session.execute(delete(KnowledgeItem))
            await session.commit()
            existing_hashes = set()

    if dry_run:
        cat_counts: dict[str, int] = {}
        samples: dict[str, list[str]] = {}
        for fpath, content in files:
            title = extract_title(content, fpath.name)
            cleaned = clean_content(content)
            core = re.sub(r"【来源:[^】]+】\n?", "", cleaned[:500]).strip()
            h = hashlib.md5(core.encode("utf-8")).hexdigest()[:16]
            if h in existing_hashes:
                continue
            cat = classify_file(fpath, content)
            cat_counts[cat] = cat_counts.get(cat, 0) + 1
            samples.setdefault(cat, []).append(f"  - [{cat}] {title[:60]}  ({fpath.relative_to(RES_DIR)})")
        print("\n" + "=" * 60)
        print("DRY RUN 预览(不写入数据库)")
        print("=" * 60)
        print(f"\n总有效文件: {len(files)}")
        print(f"已在库中(跳过): {sum(1 for f,c in files if hashlib.md5(re.sub(r'【来源:[^】]+】\\n?', '', clean_content(c)[:500]).strip().encode('utf-8')).hexdigest()[:16] in existing_hashes)}")
        print(f"将新增: {sum(cat_counts.values())}")
        print("\n分类统计:")
        for cat in ["regulation", "method", "case", "issue", "general"]:
            print(f"  {CATEGORY_NAMES[cat]}({cat}): {cat_counts.get(cat, 0)}")
        print("\n各类别示例:")
        for cat, items in samples.items():
            print(f"\n[{CATEGORY_NAMES[cat]}]")
            for line in items[:3]:
                print(line)
        return

    logger.info("开始导入...")
    stats = {
        "created": 0, "skipped_dup": 0, "errors": 0,
        "by_category": dict.fromkeys(CATEGORY_NAMES, 0),
    }

    async with get_session_context() as session:
        for idx, (fpath, content) in enumerate(files, 1):
            try:
                title = extract_title(content, fpath.name)
                cleaned = clean_content(content)
                if len(cleaned) < 50:
                    stats["skipped_dup"] += 1
                    continue

                core = re.sub(r"【来源:[^】]+】\n?", "", cleaned[:500]).strip()
                h = hashlib.md5(core.encode("utf-8")).hexdigest()[:16]
                if h in existing_hashes:
                    stats["skipped_dup"] += 1
                    continue

                cat = classify_file(fpath, content)

                rel = str(fpath.relative_to(RES_DIR))
                prefixed_content = f"【来源:{rel}】\n{cleaned}"

                await ks.create_item(
                    session,
                    title=title[:500],
                    content=prefixed_content,
                    category=cat,
                )
                existing_hashes.add(h)
                stats["created"] += 1
                stats["by_category"][cat] = stats["by_category"].get(cat, 0) + 1

                if idx % 200 == 0:
                    await session.commit()
                    logger.info("进度: %d/%d created=%d errors=%d",
                                idx, len(files), stats["created"], stats["errors"])

            except Exception as e:
                stats["errors"] += 1
                logger.debug("导入失败 %s: %s", fpath.name, str(e)[:100])
                if stats["errors"] <= 3:
                    logger.warning("前3个错误示例: %s -> %s", fpath.name, e)

        await session.commit()
        logger.info("数据写入完成,开始同步向量索引...")

    try:
        vec_counts = await ks.sync_all_vectors()
        stats["vectors"] = vec_counts["written"]
        stats["vector_counts"] = vec_counts
        if vec_counts["mismatch"]:
            logger.error("向量索引核对不上: %s", vec_counts)
    except Exception as e:
        logger.warning("向量索引同步失败(可稍后手动/reindex): %s", e)
        # N67(c)：同步失败时向量条数是"未知"，不是 -1。-1 已被 sync_all_vectors 四个数的
        # collection_count=-1（"读不出来"）占用，往计数位写 -1 会让同一个 -1 说两件事。
        stats["vector_sync_failed"] = True

    try:
        from sqlalchemy import select

        from app.core.graph_builder import GraphBuilder
        from app.core.knowledge_graph import get_global_graph
        from app.infrastructure.models import KnowledgeItem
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
            stats_graph = gb.build_from_knowledge_base(items)
            g.save("./data/knowledge_graph.json")
            stats["graph_entities"] = stats_graph.get("entities_added", 0)
            stats["graph_relations"] = stats_graph.get("relations_added", 0)
    except Exception as e:
        logger.warning("知识图谱构建失败(可手动触发): %s", e)

    print("\n" + "=" * 60)
    print("导入结果")
    print("=" * 60)
    print(f"  总扫描文件:   {len(files)}")
    print(f"  新增条目:     {stats['created']}")
    print(f"  跳过重复:     {stats['skipped_dup']}")
    print(f"  错误失败:     {stats['errors']}")
    print("\n分类明细:")
    for cat, cn in CATEGORY_NAMES.items():
        print(f"  {cn}: {stats['by_category'].get(cat, 0)}")
    if stats.get("vector_sync_failed"):
        print("\n向量索引条目: 同步失败，未知（不计为 0；可用 /knowledge/reindex 补）")
    elif stats.get("vectors") is not None:
        print(f"\n向量索引条目: {stats['vectors']}")
    if "graph_entities" in stats:
        print(f"图谱实体: {stats['graph_entities']}, 关系: {stats['graph_relations']}")
    print("\n✅ 导入完成! 可在前端知识库问答面板验证查询效果。")


def main():
    parser = argparse.ArgumentParser(description="批量导入本地审计资源到知识库")
    parser.add_argument("--dry-run", action="store_true", help="预览模式,不写入数据库")
    parser.add_argument("--limit", type=int, default=None, help="限制导入文件数量(测试用)")
    parser.add_argument("--reset", action="store_true", help="清空知识库后重新导入")
    args = parser.parse_args()

    asyncio.run(do_import(dry_run=args.dry_run, limit=args.limit, reset=args.reset))


if __name__ == "__main__":
    main()
