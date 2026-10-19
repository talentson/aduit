"""知识库启动自动初始化。

职责:
  - 检查DB是否为空,为空则从 knowledge_base/*.json 导入种子数据
  - 构建向量索引(调用KnowledgeService.sync_all_vectors)
  - 构建知识图谱(调用GraphBuilder)
  - 返回初始化统计信息
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any

from app.core.knowledge_graph import get_global_graph
from app.infrastructure.database import get_session_context
from app.infrastructure.models import KnowledgeItem

logger = logging.getLogger(__name__)

KB_DIR = Path("./knowledge_base")


class KnowledgeInitializer:
    """知识库启动初始化器。"""

    def __init__(self, knowledge_service=None):
        self._ks = knowledge_service
        self._initialized = False
        self._stats: dict[str, Any] = {}

    @property
    def is_initialized(self) -> bool:
        return self._initialized

    @property
    def stats(self) -> dict[str, Any]:
        return self._stats

    @staticmethod
    def _completion_log(stats: dict[str, Any]) -> tuple[int, str]:
        """这一行**说什么、按什么级别说**（修复轮 1 / F-3）。

        旧实现不看 `errors` 无条件 `logger.info("知识库初始化完成: … %d个向量")`，
        于是"向量一个没建"与"全建完了"在这一层长成一个样子。
        `app/main.py:110-111` 那层虽然会补一句 errors，但"完成"这两个字已经打出去了。

        判据顺序是刻意的：先看有没有失败项，再看四个数核对得过不过，
        最后才看"这一轮压根没东西可建"（`requested == 0` 与 N66/N15 第①步闭环：
        0 条不许被读成播种已验收）。
        """
        errors = list(stats.get("errors") or [])
        counts = stats.get("vector_counts") or {}
        body = (
            f"{stats.get('seed_loaded', 0)}条数据, {stats.get('vectors_built', 0)}个向量, "
            f"{stats.get('graph_entities', 0)}实体/{stats.get('graph_relations', 0)}关系, "
            f"语义嵌入={stats.get('semantic_embedding', False)}, "
            f"耗时{stats.get('took_ms', 0)}ms"
        )
        if errors:
            return logging.ERROR, (
                "知识库初始化未完成: " + body + "；失败项: " + "; ".join(errors)
            )
        if not counts:
            return logging.WARNING, (
                "知识库初始化没有向量核对的证据: " + body
                + "；向量这一轮没被核对过（knowledge_service 未接线或同步没跑），"
                "别把它读成索引已就绪"
            )
        mismatch = int(counts.get("mismatch", 0))
        collection_count = int(counts.get("collection_count", -1))
        if mismatch > 0 or collection_count < 0:
            return logging.ERROR, (
                "知识库初始化未通过向量核对: " + body + f"；四个数={counts} "
                "（-1 = 条数读不出来 = 索引坏，不是空）—— 这一轮不能当成完成"
            )
        if int(counts.get("requested", 0)) == 0:
            return logging.WARNING, (
                "知识库初始化没东西可建: 库里 0 条，这一轮没建立任何向量索引（"
                + body + "）；这不等于播种已完成，见 KNOWN_GAPS N15 换机清单第①步"
            )
        return logging.INFO, f"知识库初始化完成: {body}"

    async def initialize(self) -> dict[str, Any]:
        """执行初始化,返回统计信息。"""
        if self._initialized:
            return self._stats

        t0 = time.time()
        stats: dict[str, Any] = {
            "seed_loaded": 0,
            "vectors_built": 0,
            "graph_entities": 0,
            "graph_relations": 0,
            "semantic_embedding": False,
            "errors": [],
        }

        try:
            async with get_session_context() as session:
                from sqlalchemy import func, select
                count = (await session.execute(select(func.count(KnowledgeItem.id)))).scalar_one()

                if count == 0:
                    logger.info("知识库为空,开始导入种子数据...")
                    loaded = await self._load_seed_data(session)
                    stats["seed_loaded"] = loaded
                    await session.commit()
                    logger.info("种子数据导入完成: %d 条", loaded)
                else:
                    logger.info("知识库已有 %d 条数据,跳过种子导入", count)
                    stats["seed_loaded"] = count
        except Exception as e:
            logger.error("种子数据导入失败: %s", e, exc_info=True)
            stats["errors"].append(f"seed_import: {e}")

        if self._ks:
            try:
                counts = await self._ks.sync_all_vectors()
                # Task 4：`vectors_built` 保持"真实写入条数"（int，既有日志按 %d 读它），
                # 四个数整体留在 `vector_counts` 里；核对不上必须进 errors，
                # 不许在启动日志里长成"重建完成"。
                stats["vectors_built"] = counts["written"]
                stats["vector_counts"] = counts
                if counts["mismatch"] > 0 or counts["collection_count"] < 0:
                    stats["errors"].append(f"vector_mismatch: {counts}")
                stats["semantic_embedding"] = getattr(self._ks, "_is_semantic", False)
            except Exception as e:
                logger.warning("向量索引构建失败: %s", e)
                stats["errors"].append(f"vector_build: {e}")

        try:
            g = get_global_graph()
            async with get_session_context() as session:
                from app.core.graph_builder import GraphBuilder
                items_result = await session.execute(select(KnowledgeItem))
                orm_items = list(items_result.scalars().all())
                items = []
                for it in orm_items:
                    items.append({
                        "id": str(getattr(it, "id", "")),
                        "title": getattr(it, "title", "") or "",
                        "content": getattr(it, "content", "") or "",
                        "category": getattr(it, "category", "") or "",
                    })
                builder = GraphBuilder(g)
                builder.build_from_knowledge_base(items)
                graph_stats = g.stats()
                stats["graph_entities"] = graph_stats.get("entities", 0)
                stats["graph_relations"] = graph_stats.get("relations", 0)
        except Exception as e:
            logger.warning("知识图谱构建失败: %s", e)
            stats["errors"].append(f"graph_build: {e}")

        stats["took_ms"] = int((time.time() - t0) * 1000)
        self._stats = stats
        self._initialized = True
        # F-3：级别与文案都按 errors / 四个数分支，这一层不再无条件说"完成"。
        level, message = self._completion_log(stats)
        logger.log(level, "%s", message)
        return stats

    async def _load_seed_data(self, session) -> int:
        """从knowledge_base目录加载种子数据。"""
        total = 0
        items_to_insert: list[dict] = []

        kb_path = Path("./knowledge_base")
        if not kb_path.exists():
            logger.warning("knowledge_base 目录不存在: %s", kb_path.resolve())
            return 0

        for data_type, filename, category, converter in [
            ("regulations", "regulations/regulations.json", "法规", self._convert_regulation),
            ("methods", "methods/methods.json", "审计方法", self._convert_method),
            ("issues", "issues/issues.json", "问题", self._convert_issue),
            ("cases", "cases/cases.json", "案例", self._convert_case),
        ]:
            filepath = kb_path / filename
            if not filepath.exists():
                logger.info("种子文件不存在,跳过: %s", filepath)
                continue
            try:
                with open(filepath, encoding="utf-8") as f:
                    data = json.load(f)
                count = 0
                if isinstance(data, dict):
                    for _key, item in data.items():
                        title, content = converter(item)
                        if title and content:
                            items_to_insert.append({
                                "title": title,
                                "content": content,
                                "category": category,
                            })
                            count += 1
                elif isinstance(data, list):
                    for item in data:
                        title, content = converter(item)
                        if title and content:
                            items_to_insert.append({
                                "title": title,
                                "content": content,
                                "category": category,
                            })
                            count += 1
                logger.info("  加载 %s: %d 条", data_type, count)
                total += count
            except Exception as e:
                logger.error("加载 %s 失败: %s", filename, e, exc_info=True)

        if items_to_insert:
            from app.infrastructure.repositories.repository import KnowledgeRepository
            repo = KnowledgeRepository()
            batch_size = 100
            for i in range(0, len(items_to_insert), batch_size):
                batch = items_to_insert[i:i + batch_size]
                await repo.bulk_create(session, batch)
                await session.flush()

        return total

    def _convert_regulation(self, item: dict) -> tuple[str, str]:
        """转换法规条目。"""
        name = item.get("regulation_name", "")
        parts = [
            f"法规名称: {name}",
            f"类型: {item.get('regulation_type', '')}",
            f"发布机关: {item.get('promulgation_authority', '')}",
            f"发布日期: {item.get('promulgation_date', '')}",
            f"生效日期: {item.get('effective_date', '')}",
        ]
        articles = item.get("articles", [])
        for art in articles:
            num = art.get("number", "")
            content = art.get("content", "")
            if num and content:
                parts.append(f"{num}: {content}")
        return name, "\n".join(parts)

    def _convert_method(self, item: dict) -> tuple[str, str]:
        """转换方法条目。"""
        name = item.get("method_name", "")
        parts = [
            f"方法名称: {name}",
            f"类型: {item.get('method_type', '')}",
            f"描述: {item.get('description', '')}",
        ]
        steps = item.get("steps", [])
        if steps:
            parts.append("步骤:")
            for i, step in enumerate(steps, 1):
                parts.append(f"  {i}. {step}")
        scenarios = item.get("applicable_scenarios", [])
        if scenarios:
            parts.append(f"适用场景: {', '.join(scenarios)}")
        if item.get("advantages"):
            parts.append(f"优势: {item['advantages']}")
        if item.get("limitations"):
            parts.append(f"局限: {item['limitations']}")
        return name, "\n".join(parts)

    def _convert_issue(self, item: dict) -> tuple[str, str]:
        """转换问题条目。"""
        name = item.get("issue_name", "")
        parts = [
            f"问题名称: {name}",
            f"类型: {item.get('issue_type', '')}",
            f"描述: {item.get('description', '')}",
            f"发现方法: {item.get('detection_method', '')}",
            f"影响: {item.get('impact', '')}",
            f"建议: {item.get('recommendation', '')}",
        ]
        regs = item.get("related_regulations", [])
        if regs:
            parts.append(f"相关法规: {', '.join(regs)}")
        if item.get("severity"):
            parts.append(f"严重程度: {item['severity']}")
        tags = item.get("tags", [])
        if tags:
            parts.append(f"标签: {', '.join(tags)}")
        return name, "\n".join(parts)

    def _convert_case(self, item: dict) -> tuple[str, str]:
        """转换案例条目。"""
        name = item.get("case_name", "")
        parts = [
            f"案例名称: {name}",
            f"类型: {item.get('case_type', '')}",
            f"审计对象: {item.get('audit_target', '')}",
            f"审计期间: {item.get('audit_period', '')}",
        ]
        issues = item.get("issues", [])
        if issues:
            parts.append("发现问题:")
            for iss in issues:
                desc = iss.get("description", "")
                sev = iss.get("severity", "")
                parts.append(f"  - [{sev}] {desc}")
        methods = item.get("methods", [])
        if methods:
            parts.append(f"使用方法: {', '.join(methods)}")
        regs = item.get("regulations", [])
        if regs:
            parts.append(f"适用法规: {', '.join(regs)}")
        if item.get("lessons"):
            parts.append(f"经验教训: {item['lessons']}")
        return name, "\n".join(parts)


_global_initializer: KnowledgeInitializer | None = None


def get_global_initializer(knowledge_service=None) -> KnowledgeInitializer:
    """获取全局KnowledgeInitializer单例。"""
    global _global_initializer
    if _global_initializer is None:
        _global_initializer = KnowledgeInitializer(knowledge_service)
    elif knowledge_service is not None and _global_initializer._ks is None:
        _global_initializer._ks = knowledge_service
    return _global_initializer


def reset_global_initializer() -> None:
    """重置全局初始器(测试用)。"""
    global _global_initializer
    _global_initializer = None
