import os
from pathlib import Path

DEPRECATED_FILES = [
    "app/services/rag_system.py",
    "app/utils/vector.py",
    "app/utils/vector_db.py",
    "app/utils/vector/search.py",
    "app/utils/vector/store.py",
    "app/knowledge/base.py",
    "app/knowledge/search_engine.py",
    "app/knowledge_backup/base.py",
    "app/utils/rerank.py",
    "app/utils/search_utils.py",
    "app/utils/search.py",
    "app/utils/vector_utils.py",
    "app/ai/service.py",
    "app/ai/enhanced_service.py",
    "app/ai/optimized_service.py",
    "app/ai/self_learning.py",
    "app/ai/enhanced_ai_learning.py",
    "app/ai/swarm.py",
    "app/ai/behavior_simulator.py",
    "app/ai/human_ai_collaboration.py",
    "app/ai/scene_analyzer.py",
    "app/ai/model_optimization.py",
    "app/ai/model_comparator.py",
    "app/ai/active_learning.py",
    "app/ai/self_evolution.py",
    "app/infrastructure/knowledge_base/hybrid_search.py",
    "app/infrastructure/knowledge_base/reranker.py",
    "app/infrastructure/knowledge_base/vector_store.py",
    "app/core/config.py",
    "app/core/vector_config.py",
]

DEPRECATED_DIRS = [
    "app/knowledge_backup",
]


def main():
    project_root = Path(__file__).parent.parent
    existing = []
    missing = []

    for rel_path in DEPRECATED_FILES:
        full_path = project_root / rel_path
        if full_path.exists():
            size = full_path.stat().st_size
            existing.append((rel_path, size))
        else:
            missing.append(rel_path)

    for rel_dir in DEPRECATED_DIRS:
        full_dir = project_root / rel_dir
        if full_dir.exists():
            file_count = sum(1 for _ in full_dir.rglob("*") if _.is_file())
            existing.append((rel_dir + "/", file_count))
        else:
            missing.append(rel_dir + "/")

    print(f"=== Deprecated Files Report ===")
    print(f"Project root: {project_root}")
    print(f"")
    print(f"Files/dirs found: {len(existing)}")
    print(f"Files/dirs missing (already removed?): {len(missing)}")
    print()

    print("--- Files to delete ---")
    total_size = 0
    for path, size in existing:
        if isinstance(size, int) and not path.endswith("/"):
            print(f"  {path} ({size} bytes)")
            total_size += size
        else:
            print(f"  {path} ({size} files)")
    print(f"\nTotal size to remove: {total_size:,} bytes")

    if missing:
        print("\n--- Already removed ---")
        for path in missing:
            print(f"  {path}")

    manifest_path = project_root / "scripts" / "deletion_manifest.txt"
    with open(manifest_path, "w", encoding="utf-8") as f:
        for path, _ in existing:
            f.write(path + "\n")
    print(f"\nManifest written to: {manifest_path}")


if __name__ == "__main__":
    main()
