"""R162: 从知识库 + 案例库构建 SFT 数据集。"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


async def main() -> int:
    from sqlalchemy import select

    from app.core.config import get_settings
    from app.core.sft_builder import SFTDatasetBuilder
    from app.infrastructure.database import Database
    from app.infrastructure.models import KnowledgeItem

    print("=" * 70)
    print("R162: 构建 SFT 微调数据集")
    print("=" * 70)

    settings = get_settings()
    db = Database(settings)
    await db.init()
    builder = SFTDatasetBuilder()

    # 1. 从知识库
    async with db.session() as session:
        rows = (await session.execute(select(KnowledgeItem))).scalars().all()
        items = [
            {
                "id": r.id, "title": r.title,
                "content": r.content or "",
                "category": r.category or "",
            }
            for r in rows
            if r.title and r.content
        ]
    print(f"\n[1/5] 知识库: {len(items)} 条")
    t0 = time.perf_counter()
    n1 = builder.add_from_knowledge(items)
    print(f"  生成 {n1} 条 ({(time.perf_counter()-t0)*1000:.0f}ms)")

    # 2. 案例库(从 knowledge_base/cases)
    cases_file = ROOT / "knowledge_base" / "cases" / "cases.json"
    cases: list[dict] = []
    if cases_file.exists():
        raw = json.loads(cases_file.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            cases = list(raw.values())
        else:
            cases = raw
    print(f"\n[2/5] 案例库: {len(cases)} 条")
    t0 = time.perf_counter()
    n2 = builder.add_from_cases(cases)
    print(f"  生成 {n2} 条 ({(time.perf_counter()-t0)*1000:.0f}ms)")

    # 3. 法规解读(从知识库的"法律法规"分类)
    laws = [it for it in items if "法规" in (it.get("category") or "")]
    print(f"\n[3/5] 法规解读: {len(laws)} 条")
    t0 = time.perf_counter()
    n3 = builder.add_regulation_interpretation(laws)
    print(f"  生成 {n3} 条 ({(time.perf_counter()-t0)*1000:.0f}ms)")

    # 4. 风险识别(从内置场景)
    scenarios = [
        {
            "name": "工程价款结算审计",
            "description": "审查工程合同执行、工程款支付、变更签证等",
            "risks": [
                "工程量虚报",
                "综合单价偏高",
                "变更签证不规范",
                "材料以次充好",
                "农民工工资拖欠",
            ],
        },
        {
            "name": "政府采购审计",
            "description": "审查采购方式、程序、价格、合同等",
            "risks": [
                "化整为零规避招标",
                "倾向性招标",
                "高价采购",
                "采购程序不合规",
                "合同条款不严密",
            ],
        },
        {
            "name": "财务收支审计",
            "description": "审查收入、支出、账户、票据等",
            "risks": [
                "小金库",
                "白条入账",
                "公款私存",
                "虚假发票",
                "账外账",
            ],
        },
    ]
    print(f"\n[4/5] 风险识别: {len(scenarios)} 场景")
    t0 = time.perf_counter()
    n4 = builder.add_risk_identification(scenarios)
    print(f"  生成 {n4} 条 ({(time.perf_counter()-t0)*1000:.0f}ms)")

    # 5. 数据增强
    print(f"\n[5/5] 数据增强")
    t0 = time.perf_counter()
    n5 = builder.augment_with_paraphrase(ratio=0.2)
    print(f"  增强 {n5} 条 ({(time.perf_counter()-t0)*1000:.0f}ms)")

    # 6. 去重 + 过滤
    removed_dup = builder.deduplicate()
    removed_len = builder.filter_by_length(min_out=15, max_out=3000)
    print(f"\n[6/6] 去重: -{removed_dup} | 长度过滤: -{removed_len}")

    builder.shuffle()

    # 统计
    stats = builder.stats()
    print("\n" + "=" * 70)
    print("数据集统计:")
    print(f"  总条数: {stats['count']}")
    print(f"  输出平均长度: {stats['avg_output_chars']} 字符")
    print(f"  类型分布: {stats['type_distribution']}")
    print("=" * 70)

    # 导出
    out_dir = ROOT / "data" / "sft"
    out_dir.mkdir(parents=True, exist_ok=True)
    p1 = out_dir / "audit_sft.jsonl"
    p2 = out_dir / "audit_sft_chat.jsonl"
    p3 = out_dir / "audit_sft_alpaca.jsonl"
    n = builder.export_jsonl(p1)
    builder.export_chat_jsonl(p2)
    builder.export_alpaca(p3)
    print(f"\n已导出:")
    print(f"  {p1} ({n} 条)")
    print(f"  {p2}")
    print(f"  {p3}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
