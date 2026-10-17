"""扩充知识库数据并重建知识图谱。

从 knowledge_base/ 目录的 JSON 文件加载扩充后的法规、案例、方法、问题数据，
清空旧知识库条目后重新导入，并重建知识图谱。
"""
import asyncio
import json
import sys
import uuid
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.config import Settings
from app.core.logging import setup_logging, get_logger
from app.infrastructure.database import Database
from app.infrastructure.models import KnowledgeItem
from app.core.knowledge_graph import KnowledgeGraph
from app.core import graph_builder as _gb_module
from app.core.graph_builder import GraphBuilder
from sqlalchemy import delete, select


setup_logging(level="INFO")
logger = get_logger("seed_knowledge")

KB_DIR = Path("knowledge_base")


def _now():
    return datetime.utcnow()


def _uuid():
    return str(uuid.uuid4())


def load_regulations() -> list[dict]:
    path = KB_DIR / "regulations" / "regulations.json"
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = []
    for reg_id, reg in raw.items():
        articles_text = "\n".join(
            f"{a['number']}: {a['content']}" for a in reg.get("articles", [])
        )
        content = (
            f"【法规名称】{reg['regulation_name']}\n"
            f"【法规类型】{reg['regulation_type']}\n"
            f"【发布机关】{reg['promulgation_authority']}\n"
            f"【发布日期】{reg['promulgation_date']}\n"
            f"【生效日期】{reg['effective_date']}\n"
            f"【关键条款】\n{articles_text}"
        )
        tags = "、".join(reg.get("tags", []))
        items.append({
            "id": _uuid(),
            "title": reg["regulation_name"],
            "content": content,
            "category": "regulation",
            "tags": tags,
            "source_id": reg_id,
        })
    logger.info("加载法规: %d 条", len(items))
    return items


def load_cases() -> list[dict]:
    path = KB_DIR / "cases" / "cases.json"
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = []
    for case_id, case in raw.items():
        issues_lines = []
        for i in case.get("issues", []):
            sev = i.get("severity", "一般")
            desc = i.get("description", i.get("content", ""))
            issues_lines.append(f"- [{sev}] {desc}")
        issues_text = "\n".join(issues_lines)
        methods = "、".join(case.get("methods", []))
        regs = "、".join(case.get("regulations", []))
        ctype = case.get("case_type", "审计案例")
        ctarget = case.get("audit_target", "")
        cperiod = case.get("audit_period", "")
        clessons = case.get("lessons", "")
        content = (
            f"【案例名称】{case['case_name']}\n"
            f"【案例类型】{ctype}\n"
            f"【审计对象】{ctarget}\n"
            f"【审计期间】{cperiod}\n"
            f"【发现问题】\n{issues_text}\n"
            f"【审计方法】{methods}\n"
            f"【依据法规】{regs}\n"
            f"【经验教训】{clessons}"
        )
        tags = "、".join(case.get("tags", []))
        items.append({
            "id": _uuid(),
            "title": case["case_name"],
            "content": content,
            "category": "case",
            "tags": tags,
            "source_id": case_id,
        })
    logger.info("加载案例: %d 条", len(items))
    return items


def load_methods() -> list[dict]:
    path = KB_DIR / "methods" / "methods.json"
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = []
    for m_id, m in raw.items():
        steps_val = m.get("steps", [])
        if isinstance(steps_val, list):
            steps_text = "\n".join(f"{i+1}. {s}" for i, s in enumerate(steps_val))
        elif isinstance(steps_val, str):
            steps_text = steps_val
        else:
            steps_text = ""
        scenarios_list = m.get("applicable_scenarios", [])
        if not scenarios_list:
            ascope = m.get("applicable_scope", "")
            scenarios = ascope if isinstance(ascope, str) else "、".join(ascope)
        else:
            scenarios = "、".join(scenarios_list) if isinstance(scenarios_list, list) else str(scenarios_list)
        mtype = m.get("method_type", "审计方法")
        mdesc = m.get("description", "")
        content = (
            f"【方法名称】{m['method_name']}\n"
            f"【方法类型】{mtype}\n"
            f"【方法描述】{mdesc}\n"
            f"【操作步骤】\n{steps_text}\n"
            f"【适用场景】{scenarios}\n"
            f"【优点】{m.get('advantages', '')}\n"
            f"【局限性】{m.get('limitations', '')}"
        )
        tags = "、".join(m.get("tags", []))
        items.append({
            "id": _uuid(),
            "title": m["method_name"],
            "content": content,
            "category": "method",
            "tags": tags,
            "source_id": m_id,
        })
    logger.info("加载方法: %d 条", len(items))
    return items


def load_issues() -> list[dict]:
    path = KB_DIR / "issues" / "issues.json"
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = []
    for i_id, issue in raw.items():
        regs = "、".join(issue.get("related_regulations", []))
        itype = issue.get("issue_type") or issue.get("issue_category", "违规问题")
        idesc = issue.get("description", "")
        imethod = issue.get("detection_method", "")
        iimpact = issue.get("impact", issue.get("typical_scenario", ""))
        irec = issue.get("recommendation", issue.get("penalty_basis", ""))
        isev = issue.get("severity", "一般")
        content = (
            f"【问题名称】{issue['issue_name']}\n"
            f"【问题类型】{itype}\n"
            f"【问题描述】{idesc}\n"
            f"【识别方法】{imethod}\n"
            f"【影响分析】{iimpact}\n"
            f"【整改建议】{irec}\n"
            f"【相关法规】{regs}\n"
            f"【严重程度】{isev}"
        )
        tags = "、".join(issue.get("tags", []))
        items.append({
            "id": _uuid(),
            "title": issue["issue_name"],
            "content": content,
            "category": "issue",
            "tags": tags,
            "source_id": i_id,
        })
    logger.info("加载问题: %d 条", len(items))
    return items


async def main():
    settings = Settings()
    db = Database(settings)
    await db.init()
    try:
        async with db.transaction() as session:
            deleted = await session.execute(delete(KnowledgeItem))
            logger.info("清空旧知识库条目: %d 条", deleted.rowcount)

        all_items = []
        all_items.extend(load_regulations())
        all_items.extend(load_cases())
        all_items.extend(load_methods())
        all_items.extend(load_issues())

        async with db.transaction() as session:
            for it in all_items:
                ki = KnowledgeItem(
                    id=it["id"],
                    title=it["title"],
                    content=it["content"],
                    category=it["category"],
                    created_at=_now(),
                    updated_at=_now(),
                )
                session.add(ki)
            logger.info("已写入知识库: %d 条", len(all_items))

        async with db.session() as session:
            result = await session.execute(select(KnowledgeItem))
            db_items = result.scalars().all()
            items_for_graph = [
                {"id": str(ki.id), "title": ki.title, "content": ki.content, "category": ki.category}
                for ki in db_items
            ]
            logger.info("从DB读取用于图谱构建: %d 条", len(items_for_graph))

        gb = GraphBuilder()
        stats = gb.build_from_knowledge_base(items_for_graph)
        new_graph = gb.graph

        data_dir = Path("data")
        data_dir.mkdir(exist_ok=True)
        new_graph.save(str(data_dir / "knowledge_graph.json"))
        logger.info(
            "知识图谱构建完成: entities=%d, relations=%d (已持久化)",
            stats["entities_added"],
            stats["relations_added"],
        )
        logger.info("图谱统计: %s", {k: v for k, v in new_graph.stats().items()})
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
