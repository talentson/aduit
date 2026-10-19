"""仅重建向量索引和知识图谱（不清空数据库）。

Phase 2 Task 4：打印的是**四个真值 + 一致性核对**，不一致就非零退出。
以前这里只 `logger.info("向量索引同步完成: %d 条", vec_count)`，而那个数字是
"打算写几条"，索引里一条没有也照样报 3524 —— 运维据此认为重建成功了。
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.config import get_settings
from app.core.container import init_container
from app.core.logging import setup_logging, get_logger
from app.infrastructure.database import get_session_context
from sqlalchemy import select
from app.infrastructure.models import KnowledgeItem

setup_logging(level="INFO")
logger = get_logger("reindex")


def exit_code(counts: dict[str, int], verify: dict[str, int]) -> int:
    """核对不过就非零退出 —— 与 `/knowledge/reindex` 的 503 同一条判据。

    判据不是 `if not mismatch`：**`mismatch == 0` 且 `collection_count >= 0`，
    且核对的分项（缺/多/抽样落空）也都是 0**。
    `collection_count == -1` 是"条数读不出来"（索引坏），不是"索引空"（0），
    只看 `mismatch` 会让一个读不出条数的索引拿到 exit 0；只信 `mismatch` 这一个字段、
    不信它的分项，则是把上游算错的可能原样放过去 —— 这是退出码，宁可多判一层。
    """
    watch = ("mismatch", "missing", "extra", "sample_missing")
    if any(int(verify.get(key, 0)) > 0 for key in watch):
        return 1
    if int(counts.get("mismatch", 0)) > 0:
        return 1
    if int(counts.get("collection_count", -1)) < 0 or int(
        verify.get("collection_count", -1)
    ) < 0:
        return 1
    return 0


def _print_counts(counts: dict[str, int], verify: dict[str, int]) -> None:
    logger.info(
        "向量索引重建: 打算写 %d 条 / 存储收下 %d 条 / collection 实际 %d 条 / 对不上 %d 条",
        counts["requested"],
        counts["written"],
        counts["collection_count"],
        counts["mismatch"],
    )
    logger.info(
        "一致性核对: DB %d 条 / 索引 %d 条 / 缺 %d / 多 %d / 抽样 %d 条落空 %d 条 → 不一致 %d 条",
        verify["db_count"],
        verify["collection_count"],
        verify["missing"],
        verify["extra"],
        verify["sampled"],
        verify["sample_missing"],
        verify["mismatch"],
    )


async def main() -> int:
    settings = get_settings()
    container = init_container(settings)

    vs = container.vector_store()
    await vs.initialize()
    logger.info("向量库初始化完成, available=%s", vs.is_available())

    ks = container.knowledge_service()

    counts = await ks.sync_all_vectors()
    verify = await ks.verify_vector_consistency()
    _print_counts(counts, verify)

    from app.core.knowledge_graph import get_global_graph
    from app.core.graph_builder import GraphBuilder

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
        stats = gb.build_from_knowledge_base(items)
        g.save("./data/knowledge_graph.json")
        logger.info(
            "图谱构建完成: entities=%d, relations=%d",
            stats.get("entities_added", len(getattr(g, "entities", {}))),
            stats.get("relations_added", len(getattr(g, "relations", {}))),
        )

    async with get_session_context() as session:
        total = (await session.execute(select(KnowledgeItem))).scalars().all()
        logger.info("知识库总条目: %d", len(total))
        cats = {}
        for ki in total:
            cats[ki.category] = cats.get(ki.category, 0) + 1
        for c, n in sorted(cats.items(), key=lambda x: -x[1]):
            logger.info("  %s: %d", c, n)

    code = exit_code(counts, verify)
    if code:
        logger.error(
            "重建未通过核对（mismatch=%d/%d, collection_count=%d/%d）：退出码 %d，"
            "这次不能当成「重建完成」。",
            counts["mismatch"],
            verify["mismatch"],
            counts["collection_count"],
            verify["collection_count"],
            code,
        )
    return code


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
