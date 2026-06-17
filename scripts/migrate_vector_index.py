import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.rag.vector_store import UnifiedVectorStore
from app.services.rag.config import rag_config


async def migrate_from_json(old_index_dir: str, new_persist_path: str):
    print(f"Migrating from JSON index: {old_index_dir}")
    print(f"Target persist path: {new_persist_path}")

    old_meta_path = Path(old_index_dir) / "metadata.json"
    if not old_meta_path.exists():
        for f in Path(old_index_dir).glob("*.json"):
            old_meta_path = f
            break

    if not old_meta_path.exists():
        print("No JSON metadata file found. Nothing to migrate.")
        return 0

    with open(old_meta_path, "r", encoding="utf-8") as f:
        old_data = json.load(f)

    documents = old_data if isinstance(old_data, list) else old_data.get("documents", old_data.get("items", []))

    if not documents:
        print("No documents found in old index.")
        return 0

    print(f"Found {len(documents)} documents to migrate.")

    new_store = UnifiedVectorStore(
        dimension=rag_config.VECTOR_DIMENSION,
        persist_path=new_persist_path,
    )

    from app.services.rag.embedding import EmbeddingManager
    embedding_mgr = EmbeddingManager.get_instance()

    migrated = 0
    failed = 0

    for i, doc in enumerate(documents):
        doc_id = doc.get("doc_id", doc.get("id", f"migrated_{i}"))
        text = doc.get("text", doc.get("content", ""))
        metadata = doc.get("metadata", {})

        if not text:
            print(f"  Skipping {doc_id}: no text content")
            failed += 1
            continue

        try:
            vector = embedding_mgr.embed_query(text)
            new_store.add(doc_id, vector, {"text": text, **metadata})
            migrated += 1
            if (migrated + failed) % 50 == 0:
                print(f"  Progress: {migrated + failed}/{len(documents)} ({migrated} migrated, {failed} failed)")
        except Exception as e:
            print(f"  Failed to migrate {doc_id}: {e}")
            failed += 1

    new_store.save()
    print(f"\nMigration complete: {migrated} migrated, {failed} failed out of {len(documents)}")
    return migrated


async def main():
    old_index_dir = os.environ.get("OLD_INDEX_DIR", "data/knowledge_index")
    new_persist_path = os.environ.get("NEW_INDEX_PATH", rag_config.PERSIST_PATH)

    if not Path(old_index_dir).exists():
        print(f"Old index directory not found: {old_index_dir}")
        print("Set OLD_INDEX_DIR environment variable to the old index path.")
        print("Usage: OLD_INDEX_DIR=./data/old_index python scripts/migrate_vector_index.py")
        return

    count = await migrate_from_json(old_index_dir, new_persist_path)
    print(f"\nTotal documents migrated: {count}")


if __name__ == "__main__":
    asyncio.run(main())
