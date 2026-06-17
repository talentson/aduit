"""R16-R25: 知识库批量导入脚本(50+ 文档)。

使用新的 service + repository 架构:
  - KnowledgeRepository.create(): 落库
  - KnowledgeService: 业务编排(分词、统计缓存失效等)

使用方式:
  python scripts/import_seed_knowledge.py                # 默认导入
  python scripts/import_seed_knowledge.py --skip-existing  # 跳过已存在 title
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

KNOWLEDGE_BASE_DIR = PROJECT_ROOT / "knowledge_base"


def format_regulation(item: dict) -> tuple[str, str]:
    """格式化法规为 title / content。"""
    title = item.get("regulation_name") or item.get("regulation_id", "")
    articles = item.get("articles", [])
    parts = [
        f"【{item.get('regulation_type', '规范')}】{title}",
        f"发布机关:{item.get('promulgation_authority', '')}",
        f"发布日期:{item.get('promulgation_date', '')}",
        f"生效日期:{item.get('effective_date', '')}",
    ]
    for art in articles:
        parts.append(f"{art.get('number', '')}: {art.get('content', '')}")
    if item.get("tags"):
        parts.append(f"标签: {', '.join(item['tags'])}")
    return title, "\n".join(parts)


def format_case(item: dict) -> tuple[str, str]:
    """格式化案例为 title / content。"""
    title = item.get("case_name") or item.get("case_id", "")
    parts = [
        f"【{item.get('case_type', '审计案例')}】{title}",
        f"被审计单位:{item.get('audit_target', '')}",
        f"审计期间:{item.get('audit_period', '')}",
        "",
        "主要问题:",
    ]
    for i, issue in enumerate(item.get("issues", []), 1):
        parts.append(f"  {i}. [{issue.get('severity', '一般')}] {issue.get('description', '')}")
    parts.append("")
    parts.append(f"采用的审计方法: {', '.join(item.get('methods', []))}")
    parts.append(f"涉及法规: {', '.join(item.get('regulations', []))}")
    if item.get("lessons"):
        parts.append(f"经验教训: {item['lessons']}")
    if item.get("tags"):
        parts.append(f"标签: {', '.join(item['tags'])}")
    return title, "\n".join(parts)


def format_method(item: dict) -> tuple[str, str]:
    """格式化审计方法为 title / content。"""
    title = item.get("method_name") or item.get("method_id", "")
    parts = [
        f"【{item.get('method_type', '审计方法')}】{title}",
        f"简介: {item.get('description', '')}",
        "",
        "实施步骤:",
    ]
    for i, step in enumerate(item.get("steps", []), 1):
        parts.append(f"  {i}. {step}")
    if item.get("applicable_scenarios"):
        parts.append(f"适用场景: {', '.join(item['applicable_scenarios'])}")
    if item.get("advantages"):
        parts.append(f"优点: {item['advantages']}")
    if item.get("limitations"):
        parts.append(f"局限性: {item['limitations']}")
    if item.get("tags"):
        parts.append(f"标签: {', '.join(item['tags'])}")
    return title, "\n".join(parts)


def format_issue(item: dict) -> tuple[str, str]:
    """格式化审计问题为 title / content。"""
    title = item.get("issue_name") or item.get("issue_id", "")
    parts = [
        f"【{item.get('issue_type', '审计问题')}】{title}",
        f"问题描述: {item.get('description', '')}",
        f"发现方法: {item.get('detection_method', '')}",
        f"影响: {item.get('impact', '')}",
        f"严重程度: {item.get('severity', '一般')}",
        f"审计建议: {item.get('recommendation', '')}",
    ]
    if item.get("related_regulations"):
        parts.append(f"相关法规: {', '.join(item['related_regulations'])}")
    if item.get("tags"):
        parts.append(f"标签: {', '.join(item['tags'])}")
    return title, "\n".join(parts)


FILE_MAPPING = {
    "regulations/regulations.json": ("法规", format_regulation),
    "cases/cases.json": ("案例", format_case),
    "methods/methods.json": ("方法", format_method),
    "issues/issues.json": ("问题", format_issue),
}


def load_seed_files() -> list[dict]:
    """加载所有 seed JSON 文件,返回待导入的文档列表。"""
    docs = []
    for rel_path, (cat_zh, formatter) in FILE_MAPPING.items():
        filepath = KNOWLEDGE_BASE_DIR / rel_path
        if not filepath.exists():
            print(f"  [skip] {rel_path} 不存在")
            continue
        data = json.loads(filepath.read_text(encoding="utf-8"))
        print(f"  [load] {rel_path}: {len(data)} 条")
        for key, item in data.items():
            try:
                title, content = formatter(item)
                docs.append({
                    "title": title,
                    "content": content,
                    "category": cat_zh,
                    "source_key": key,
                })
            except Exception as e:
                print(f"  [skip] {key} 格式化失败: {e}")
    return docs


async def import_docs(skip_existing: bool = False) -> dict:
    """通过 service + repo 导入文档。"""
    from sqlalchemy import select
    from app.core.container import get_container
    from app.core.config import get_settings
    from app.infrastructure.models import KnowledgeItem

    settings = get_settings()
    container = get_container()
    db = container.database()
    await db.init()

    docs = load_seed_files()
    print(f"\n总共待导入 {len(docs)} 条文档\n")

    created = skipped = failed = 0
    started = time.time()

    async with db.session() as session:
        for doc in docs:
            try:
                # 查重
                if skip_existing:
                    existing = (await session.execute(
                        select(KnowledgeItem.id).where(KnowledgeItem.title == doc["title"]).limit(1)
                    )).scalar_one_or_none()
                    if existing:
                        skipped += 1
                        continue

                # 走 repo 创建
                repo = container.knowledge_repository()
                await repo.create(session, doc["title"], doc["content"], doc["category"])
                created += 1
            except Exception as e:
                print(f"  [fail] {doc['title'][:30]}: {e}")
                failed += 1

        await session.commit()

    elapsed = time.time() - started
    return {
        "total": len(docs),
        "created": created,
        "skipped": skipped,
        "failed": failed,
        "elapsed_sec": round(elapsed, 2),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-existing", action="store_true", help="跳过已存在的 title")
    args = parser.parse_args()

    print("=" * 60)
    print("R16-R25 知识库批量导入")
    print("=" * 60)

    result = asyncio.run(import_docs(skip_existing=args.skip_existing))

    print(f"\n导入完成: {result}")
    print(f"  total={result['total']}, created={result['created']}, "
          f"skipped={result['skipped']}, failed={result['failed']}, "
          f"elapsed={result['elapsed_sec']}s")

    if result["failed"] > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
