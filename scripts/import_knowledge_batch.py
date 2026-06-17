import sys
import os
import json
import argparse
import asyncio
import logging
import hashlib
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.config import Settings
from app.infrastructure.llm.manager import LLMManager
from app.infrastructure.vector.store import ChromaVectorStore
from app.services.ai_service import AIService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

try:
    from tqdm import tqdm as _tqdm

    def make_progress(total, desc):
        return _tqdm(total=total, desc=desc, unit="条")

except ImportError:
    make_progress = None  # type: ignore


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="批量导入知识到向量数据库 (ChromaDB)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="试运行模式，不实际导入数据",
    )
    parser.add_argument(
        "--dir",
        type=str,
        default=None,
        help="自定义知识库根目录路径（默认为脚本所在项目的根目录）",
    )
    parser.add_argument(
        "--category",
        type=str,
        default=None,
        choices=["regulations", "cases", "methods"],
        help="按类别过滤，仅导入指定类别的 JSON 知识",
    )
    return parser.parse_args()


def _read_file_content(file_path: Path) -> str | None:
    encodings = ["utf-8", "gbk", "gb2312", "utf-16"]
    for enc in encodings:
        try:
            with open(file_path, "r", encoding=enc) as fh:
                return fh.read()
        except (UnicodeDecodeError, UnicodeError):
            continue
    return None


def _stable_id(prefix: str, seed: str) -> str:
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:16]
    return f"{prefix}_{digest}"


def _make_content_parts_regulation(entry: dict) -> tuple[str, list[str], dict]:
    title = entry.get("regulation_name", "")
    metadata = {
        "regulation_id": entry.get("regulation_id", ""),
        "regulation_type": entry.get("regulation_type", ""),
        "promulgation_authority": entry.get("promulgation_authority", ""),
        "promulgation_date": entry.get("promulgation_date", ""),
        "effective_date": entry.get("effective_date", ""),
        "status": entry.get("status", ""),
    }
    parts = []
    parts.append(f"法规名称: {title}")
    if metadata["regulation_type"]:
        parts.append(f"法规类型: {metadata['regulation_type']}")
    if metadata["promulgation_authority"]:
        parts.append(f"发布机构: {metadata['promulgation_authority']}")
    if metadata["promulgation_date"]:
        parts.append(f"发布日期: {metadata['promulgation_date']}")
    if metadata["effective_date"]:
        parts.append(f"生效日期: {metadata['effective_date']}")
    if metadata["status"]:
        parts.append(f"状态: {metadata['status']}")
    for article in entry.get("articles", []):
        num = article.get("number", "")
        text = article.get("content", "")
        if num and text:
            parts.append(f"第{num}条: {text}")
        elif text:
            parts.append(text)
    return title, parts, metadata


def _make_content_parts_case(entry: dict) -> tuple[str, list[str], dict]:
    title = entry.get("case_name", "")
    metadata = {
        "case_id": entry.get("case_id", ""),
        "case_type": entry.get("case_type", ""),
        "audit_target": entry.get("audit_target", ""),
        "audit_period": entry.get("audit_period", ""),
    }
    parts = []
    parts.append(f"案例名称: {title}")
    if metadata["case_type"]:
        parts.append(f"案例类型: {metadata['case_type']}")
    if metadata["audit_target"]:
        parts.append(f"审计对象: {metadata['audit_target']}")
    if metadata["audit_period"]:
        parts.append(f"审计期间: {metadata['audit_period']}")
    for issue in entry.get("issues", []):
        desc = issue.get("description", "")
        sev = issue.get("severity", "")
        if desc and sev:
            parts.append(f"发现的问题: {desc} (严重程度: {sev})")
        elif desc:
            parts.append(f"发现的问题: {desc}")
    if entry.get("methods"):
        parts.append(f"审计方法: {', '.join(entry['methods'])}")
    if entry.get("regulations"):
        parts.append(f"涉及法规: {', '.join(entry['regulations'])}")
    if entry.get("lessons"):
        parts.append(f"经验教训: {entry['lessons']}")
    return title, parts, metadata


def _make_content_parts_method(entry: dict) -> tuple[str, list[str], dict]:
    title = entry.get("method_name", "")
    metadata = {
        "method_id": entry.get("method_id", ""),
        "method_type": entry.get("method_type", ""),
    }
    parts = []
    parts.append(f"审计方法: {title}")
    if metadata["method_type"]:
        parts.append(f"方法类型: {metadata['method_type']}")
    if entry.get("description"):
        parts.append(f"描述: {entry['description']}")
    if entry.get("steps"):
        steps = "; ".join(entry["steps"])
        parts.append(f"实施步骤: {steps}")
    if entry.get("applicable_scenarios"):
        scenarios = "; ".join(entry["applicable_scenarios"])
        parts.append(f"适用场景: {scenarios}")
    if entry.get("advantages"):
        parts.append(f"优势: {entry['advantages']}")
    if entry.get("limitations"):
        parts.append(f"局限性: {entry['limitations']}")
    return title, parts, metadata


CONTENT_BUILDERS = {
    "regulations": _make_content_parts_regulation,
    "cases": _make_content_parts_case,
    "methods": _make_content_parts_method,
}


def extract_json_entries(file_path: Path, category: str) -> list[dict]:
    raw = _read_file_content(file_path)
    if raw is None:
        logger.error(f"无法读取文件 {file_path}")
        return []

    data = json.loads(raw)
    builder = CONTENT_BUILDERS.get(category)
    if builder is None:
        logger.warning(f"未知类别 {category}，跳过 {file_path}")
        return []

    entries: list[dict] = []
    for key, item in data.items():
        title, parts, metadata = builder(item)
        if not title or not parts:
            logger.debug(f"跳过空条目 {key}")
            continue
        entries.append({
            "id": key,
            "title": title,
            "content": "\n".join(parts),
            "category": category,
            "metadata": metadata,
        })
    return entries


def extract_text_entries(root_dir: Path) -> list[dict]:
    entries: list[dict] = []
    for file_path in root_dir.rglob("*"):
        if not file_path.is_file():
            continue
        if file_path.suffix.lower() not in (".md", ".txt"):
            continue
        content = _read_file_content(file_path)
        if not content or not content.strip():
            continue

        rel_path = file_path.relative_to(root_dir)
        parent = rel_path.parts[0] if len(rel_path.parts) > 1 else "other"
        category = f"资源收集/{parent}"

        entry_id = _stable_id("TEXT", str(rel_path))
        entries.append({
            "id": entry_id,
            "title": str(rel_path.as_posix()),
            "content": content,
            "category": category,
            "metadata": {"source_file": str(rel_path.as_posix())},
        })
    return entries


async def load_existing_keys(vector_store: ChromaVectorStore) -> set[tuple[str, str]]:
    vector_store._ensure_initialized()
    try:
        result = vector_store._collection.get(include=["metadatas"])
    except Exception as exc:
        logger.warning(f"无法获取已存在条目列表: {exc}")
        return set()

    existing: set[tuple[str, str]] = set()
    for m in (result.get("metadatas") or []):
        if not m:
            continue
        title = m.get("title", "")
        cat = m.get("category", "")
        if title and cat:
            existing.add((title, cat))
    return existing


async def run_import(args: argparse.Namespace) -> None:
    if args.dry_run:
        logger.info("*** DRY RUN 模式 — 不会实际写入数据 ***")

    base_dir = Path(args.dir) if args.dir else Path(__file__).resolve().parent.parent
    os.chdir(str(base_dir))

    settings = Settings()
    llm_manager = LLMManager(settings)
    vector_store = ChromaVectorStore(
        settings.chroma_persist_dir, llm_manager,
        bm25_rebuild_interval=settings.perf.bm25_rebuild_interval_seconds
        if settings.perf.bm25_lazy_rebuild_enabled else 0,
    )
    ai_service = AIService(llm=llm_manager, vector_store=vector_store)

    existing = await load_existing_keys(vector_store)
    logger.info(f"向量库中已有 {len(existing)} 条记录")

    all_entries: list[dict] = []

    kb_dir = base_dir / "knowledge_base"
    json_map = [
        ("regulations/regulations.json", "regulations"),
        ("cases/cases.json", "cases"),
        ("methods/methods.json", "methods"),
    ]
    for rel, cat in json_map:
        if args.category and args.category != cat:
            continue
        fp = kb_dir / rel
        if fp.exists():
            entries = extract_json_entries(fp, cat)
            all_entries.extend(entries)
            logger.info(f"从 {rel} 提取 {len(entries)} 条 {cat}")

    ziyuan_dir = base_dir / "资源收集"
    if ziyuan_dir.exists() and (args.category is None):
        entries = extract_text_entries(ziyuan_dir)
        all_entries.extend(entries)
        logger.info(f"从 资源收集/ 提取 {len(entries)} 条文本条目")

    to_import: list[dict] = []
    skipped = 0
    for e in all_entries:
        if (e["title"], e["category"]) in existing:
            skipped += 1
        else:
            to_import.append(e)

    total = len(all_entries)
    logger.info(f"总计发现: {total}  跳过(已存在): {skipped}  待导入: {len(to_import)}")

    if not to_import:
        logger.info("没有新条目需要导入")
        vector_store.close()
        return

    if args.dry_run:
        logger.info("DRY RUN — 将导入以下条目（预览前10条）:")
        for i, entry in enumerate(to_import[:10]):
            logger.info(f"  [{entry['category']}] {entry['title']}")
        if len(to_import) > 10:
            logger.info(f"  ... 还有 {len(to_import) - 10} 条")
        vector_store.close()
        return

    imported = 0
    failed = 0
    batch_size = 10

    progress = make_progress(len(to_import), "导入进度") if make_progress else None

    for i in range(0, len(to_import), batch_size):
        batch = to_import[i:i + batch_size]
        try:
            items = [
                {
                    "id": entry["id"],
                    "content": entry["content"],
                    "category": entry["category"],
                    "metadata": {"title": entry["title"], **entry["metadata"]},
                }
                for entry in batch
            ]
            await vector_store.index(items)
            imported += len(batch)
            if progress:
                progress.update(len(batch))
            else:
                logger.info(f"已导入 {imported}/{len(to_import)}")
        except Exception as exc:
            for entry in batch:
                logger.error(f"导入失败 [{entry['category']}] {entry['title']}: {exc}")
            failed += len(batch)

    if progress:
        progress.close()

    vector_store.close()

    logger.info("=" * 50)
    logger.info("导入完成 - 汇总报告")
    logger.info(f"  总计发现:  {total}")
    logger.info(f"  成功导入:  {imported}")
    logger.info(f"  跳过已存在: {skipped}")
    logger.info(f"  导入失败:  {failed}")
    logger.info("=" * 50)


def main() -> None:
    args = parse_args()
    asyncio.run(run_import(args))


if __name__ == "__main__":
    main()