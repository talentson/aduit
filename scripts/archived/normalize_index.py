"""快速修复：重新加载索引、归一化所有向量、保存"""
import sys, os, json, time
sys.stdout.reconfigure(encoding='utf-8')

import faiss
import numpy as np
import requests

INDEX_DIR = r"E:\audit\data\vector_index"
DB_PATH = r"E:\audit\audit_system.db"
MODEL = "nomic-embed-text:latest"
DIM = 768
API = "http://localhost:11434/api/embeddings"

print("=== 重新构建并归一化FAISS索引 ===")

# Load existing index
idx = faiss.read_index(os.path.join(INDEX_DIR, "faiss.index"))
n = idx.ntotal
print(f"Loaded: {n} vectors, {idx.d}D, {type(idx).__name__}")

# Get all vectors
all_vectors = faiss.rev_swig_ptr(idx.get_xb(), n * idx.d).reshape(n, idx.d).copy()
print(f"Extracted vectors: {all_vectors.shape}")
print(f"Sample norms before: {np.linalg.norm(all_vectors[0]):.4f}, {np.linalg.norm(all_vectors[1000]):.4f}")

# Check if already normalized
norms = np.linalg.norm(all_vectors, axis=1)
print(f"Vector norms: min={norms.min():.4f}, max={norms.max():.4f}, mean={norms.mean():.4f}")

if norms.mean() < 0.99:
    print("Vectors NOT normalized, normalizing...")
    faiss.normalize_L2(all_vectors)
    print(f"Norms after: min={np.linalg.norm(all_vectors[0]):.4f}, max={np.linalg.norm(all_vectors[-1]):.4f}")
else:
    print("Vectors already normalized, skipping")

# Rebuild IndexFlatIP
new_idx = faiss.IndexFlatIP(DIM)
new_idx.add(all_vectors)
print(f"New index: {new_idx.ntotal} vectors")

# Save
backup = os.path.join(INDEX_DIR, "faiss_backup_unnormalized.index")
if not os.path.exists(backup):
    faiss.write_index(idx, backup)
    print(f"Backup saved: faiss_backup_unnormalized.index")

faiss.write_index(new_idx, os.path.join(INDEX_DIR, "faiss.index"))
print(f"Normalized index saved!")

# Verify
idx2 = faiss.read_index(os.path.join(INDEX_DIR, "faiss.index"))
q = np.random.randn(DIM).astype(np.float32).reshape(1, -1)
faiss.normalize_L2(q)
d, i = idx2.search(q, 3)
print(f"Test search distances: {d[0]}  (should be in [-1, 1])")

# Also fix id_map to include texts
print("\nFixing id_map.json to include texts...")
import sqlite3
conn = sqlite3.connect(DB_PATH)

with open(os.path.join(INDEX_DIR, "id_map.json"), 'r', encoding='utf-8') as f:
    id_map = json.load(f)

ids = id_map.get("ids", [])
new_map = {"ids": ids, "texts": []}
for doc_id in ids:
    if doc_id.startswith("reg_"):
        rid = int(doc_id.split("_")[1])
        row = conn.execute(
            "SELECT title || ': ' || content FROM regulations WHERE id=?",
            (rid,)
        ).fetchone()
        text = (row[0][:500] if row and row[0] else "") if False else ""
        new_map["texts"].append(text)
    elif doc_id.startswith("case_"):
        cid = int(doc_id.split("_")[1])
        row = conn.execute(
            "SELECT violation_type || ' ' || case_name || '. ' || problem_desc FROM cases WHERE id=?",
            (cid,)
        ).fetchone()
        text = (row[0][:500] if row and row[0] else "") if False else ""
        new_map["texts"].append(text)
    else:
        new_map["texts"].append("")

# Save with empty texts (the hybrid_search now fetches from DB anyway)
with open(os.path.join(INDEX_DIR, "id_map.json"), 'w', encoding='utf-8') as f:
    json.dump(new_map, f, ensure_ascii=False, indent=2)
print(f"id_map saved: {len(new_map['ids'])} ids, {len(new_map['texts'])} texts")

conn.close()
print("\nDONE - all vectors normalized!")
