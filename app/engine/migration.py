import json
import time
from pathlib import Path
from typing import Any, Dict

from app.core.logger import logger
from app.engine.config import EngineConfig
from app.engine.knowledge_store import KnowledgeStore
from app.engine.knowledge_search import KnowledgeSearch


def migrate_json_to_sqlite(
    store: KnowledgeStore,
    search: KnowledgeSearch,
    config: EngineConfig,
    index_path: Path = None,
    graph_path: Path = None,
) -> Dict[str, Any]:
    if index_path is None:
        index_path = Path("app/data/knowledge_index.json")
    if graph_path is None:
        graph_path = Path("app/data/knowledge_graph_import.json")

    start_time = time.time()
    source_entries = 0
    migrated_count = 0
    skipped_count = 0
    results_detail = []

    store.initialize()

    if index_path.exists():
        try:
            with open(index_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            logger.error(f"读取 knowledge_index.json 失败: {e}")
            data = {}

        for reg in data.get("audit_regulations", []):
            source_entries += 1
            entry = {
                "id": reg.get("id", ""),
                "title": reg.get("name", ""),
                "content": reg.get("content", "")[:config.MAX_CONTENT_LENGTH],
                "category": "法规条文",
                "subcategory": reg.get("category", ""),
                "keywords": reg.get("key_points", []),
                "tags": reg.get("key_points", []),
                "metadata": {
                    "version": reg.get("version", ""),
                    "type": "法规条文",
                    "related_issues": reg.get("related_issues", []),
                },
            }
            result_id = store.add_entry(entry)
            if result_id:
                migrated_count += 1
                results_detail.append({"source_id": reg.get("id"), "new_id": result_id,
                                       "title": reg.get("name", ""), "status": "migrated"})
            else:
                skipped_count += 1
                results_detail.append({"source_id": reg.get("id"),
                                       "title": reg.get("name", ""), "status": "skipped"})

        for issue in data.get("audit_issues", []):
            source_entries += 1
            entry = {
                "id": issue.get("id", ""),
                "title": issue.get("category", ""),
                "content": issue.get("description", "")[:config.MAX_CONTENT_LENGTH],
                "category": "审计问题",
                "keywords": issue.get("keywords", []),
                "tags": issue.get("keywords", []),
                "metadata": {
                    "severity": issue.get("severity", "重要"),
                    "type": "审计问题",
                    "regulations": issue.get("regulations", []),
                    "suggestion": issue.get("suggestion", ""),
                },
            }
            result_id = store.add_entry(entry)
            if result_id:
                migrated_count += 1
                results_detail.append({"source_id": issue.get("id"), "new_id": result_id,
                                       "title": issue.get("category", ""), "status": "migrated"})
            else:
                skipped_count += 1
                results_detail.append({"source_id": issue.get("id"),
                                       "title": issue.get("category", ""), "status": "skipped"})

        for case in data.get("audit_cases", []):
            source_entries += 1
            entry = {
                "id": case.get("id", ""),
                "title": case.get("title", ""),
                "content": case.get("summary", "")[:config.MAX_CONTENT_LENGTH],
                "category": "审计案例",
                "keywords": case.get("key_facts", []),
                "tags": [case.get("category", ""), case.get("case_type", "")],
                "metadata": {
                    "type": "审计案例",
                    "legal_basis": case.get("legal_basis", []),
                    "handling_result": case.get("handling_result", ""),
                },
            }
            result_id = store.add_entry(entry)
            if result_id:
                migrated_count += 1
                results_detail.append({"source_id": case.get("id"), "new_id": result_id,
                                       "title": case.get("title", ""), "status": "migrated"})
            else:
                skipped_count += 1
                results_detail.append({"source_id": case.get("id"),
                                       "title": case.get("title", ""), "status": "skipped"})

    if graph_path.exists():
        try:
            with open(graph_path, "r", encoding="utf-8") as f:
                graph_data = json.load(f)
        except Exception as e:
            logger.error(f"读取 knowledge_graph_import.json 失败: {e}")
            graph_data = {"nodes": [], "links": []}

        for node in graph_data.get("nodes", []):
            source_entries += 1
            node_type = node.get("type", "")
            category_map = {"regulation": "法规条文", "issue": "审计问题",
                            "case": "审计案例", "industry": "行业知识"}
            category = category_map.get(node_type, "通用")

            entry = {
                "id": node.get("id", ""),
                "title": node.get("name", ""),
                "content": json.dumps(node.get("properties", {}), ensure_ascii=False),
                "category": category,
                "tags": node.get("labels", []),
                "metadata": node.get("properties", {}),
            }
            result_id = store.add_entry(entry)
            if result_id:
                migrated_count += 1
                results_detail.append({"source_id": node.get("id"), "new_id": result_id,
                                       "title": node.get("name", ""), "status": "migrated_graph"})
            else:
                skipped_count += 1
                results_detail.append({"source_id": node.get("id"),
                                       "title": node.get("name", ""), "status": "skipped_graph"})

        for link in graph_data.get("links", []):
            store.add_relation(
                source_id=link.get("source", ""),
                target_id=link.get("target", ""),
                relation_type=link.get("type", "references"),
                strength=link.get("strength", 1.0),
            )

    elapsed = time.time() - start_time

    try:
        search.rebuild_index()
    except Exception as e:
        logger.error(f"索引重建失败: {e}")

    report = {
        "source_entries": source_entries,
        "migrated_count": migrated_count,
        "skipped_count": skipped_count,
        "elapsed_seconds": round(elapsed, 2),
        "details": results_detail,
    }

    logger.info(
        f"迁移完成: {source_entries} 条源数据 -> {migrated_count} 条迁移, "
        f"{skipped_count} 条跳过, 耗时 {elapsed:.2f}s"
    )
    return report


def verify_migration(store: KnowledgeStore, index_path: Path = None) -> Dict[str, Any]:
    if index_path is None:
        index_path = Path("app/data/knowledge_index.json")

    stats = store.get_category_stats()
    db_categories = stats.get("categories", {})

    source_categories = {}
    if index_path.exists():
        with open(index_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        source_categories["法规条文"] = len(data.get("audit_regulations", []))
        source_categories["审计问题"] = len(data.get("audit_issues", []))
        source_categories["审计案例"] = len(data.get("audit_cases", []))

    consistency = {}
    for cat in set(list(source_categories.keys()) + list(db_categories.keys())):
        src = source_categories.get(cat, 0)
        db = db_categories.get(cat, 0)
        consistency[cat] = {"source": src, "database": db, "match": src <= db}

    return {
        "total_in_db": stats.get("total_documents", 0),
        "category_consistency": consistency,
        "all_consistent": all(c["match"] for c in consistency.values()),
    }


if __name__ == "__main__":
    from app.engine.config import engine_config
    store = KnowledgeStore(engine_config.SQLITE_DB_PATH)
    search = KnowledgeSearch(store, engine_config)
    report = migrate_json_to_sqlite(store, search, engine_config)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    verification = verify_migration(store)
    print(json.dumps(verification, ensure_ascii=False, indent=2))
