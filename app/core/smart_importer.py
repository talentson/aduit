"""R146: 智能批量导入。

批量导入知识条目时:
- 自动去重(title + content 哈希)
- 自动分类(基于关键词)
- 数据规范化

用法:
    importer = SmartImporter()
    result = importer.process(items, auto_dedup=True, auto_categorize=True)
    print(result.unique_count, [i["category"] for i in result.items])
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

_CATEGORY_KEYWORDS: dict[str, set[str]] = {
    "工程": {"工程", "造价", "施工", "建设", "招标", "结算"},
    "财务": {"财务", "报表", "收支", "资产", "损益", "利润"},
    "审计案例": {"案例", "实例", "某单位", "某公司", "某项目"},
    "审计方法": {"方法", "技巧", "步骤", "流程", "程序"},
    "审计法规": {"办法", "规定", "条例", "准则", "法", "法规"},
    "审计问题": {"问题", "风险", "违规", "缺陷", "异常"},
}


@dataclass
class ImportItem:
    title: str
    content: str
    category: str = "通用"
    hash: str = ""


@dataclass
class ImportResult:
    items: list[ImportItem]
    unique_count: int
    duplicates_removed: int
    categorized: int


def _hash_item(title: str, content: str) -> str:
    raw = f"{title.strip()}|{content.strip()[:200]}"
    return hashlib.md5(raw.encode("utf-8"), usedforsecurity=False).hexdigest()


def _categorize(title: str, content: str) -> str:
    text = title + " " + content[:200]
    scores: dict[str, int] = {}
    for cat, keywords in _CATEGORY_KEYWORDS.items():
        s = sum(1 for kw in keywords if kw in text)
        if s > 0:
            scores[cat] = s
    if not scores:
        return "通用"
    return max(scores, key=scores.get)


class SmartImporter:
    """智能批量导入器。"""

    def process(
        self,
        items: list[dict],
        *,
        auto_dedup: bool = True,
        auto_categorize: bool = True,
    ) -> ImportResult:
        result_items: list[ImportItem] = []
        seen_hashes: set[str] = set()
        duplicates = 0
        categorized = 0

        for raw in items:
            title = raw.get("title", "").strip()
            content = raw.get("content", "").strip()
            if not title or not content:
                continue
            h = _hash_item(title, content)
            if auto_dedup and h in seen_hashes:
                duplicates += 1
                continue
            seen_hashes.add(h)
            category = raw.get("category", "").strip()
            if auto_categorize and not category:
                category = _categorize(title, content)
                categorized += 1
            result_items.append(ImportItem(
                title=title, content=content, category=category or "通用", hash=h,
            ))
        return ImportResult(
            items=result_items,
            unique_count=len(result_items),
            duplicates_removed=duplicates,
            categorized=categorized,
        )


__all__ = ["SmartImporter", "ImportItem", "ImportResult"]
