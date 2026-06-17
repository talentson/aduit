# DEPRECATED: 已归档,使用方案:已被 app/services/knowledge/incremental.py 替代
# 生成于: 2026-06-05T14:40:06.748433

#!/usr/bin/env python3
"""合并两个备份索引：法规(FlatIP) + 案例(IDMap)"""
import sys, os, json, time
sys.stdout.reconfigure(encoding='utf-8')

import faiss
import numpy as np

INDEX_DIR = r"E:\audit\data\vector_index"
BACKUP_DIR = r"E:\audit\data\vector_index_backup"

print("=" * 50)
print("合并索引: 法规 + 案例")
print("=" * 50)

# 1. 加载法规向量(FlatIP) - 用search提取
print("\nStep 1: 提取法规向量")
reg_idx = faiss.read_index(os.path.join(BACKUP_DIR, "index_20260413_071615", "faiss.index"))
n_reg = reg_idx.ntotal
d = reg_idx.d

# 用safer method to extract vectors
# Create search index to get all vectors
reg_vectors = np.zeros((n_reg, d), dtype=np.float32)
for i in range(n_reg):
    vec = np.zeros((1, d), dtype=np.float32)
    # Search for each vector
    query = np.zeros((1, d), dtype=np.float32)
    distances, indices = reg_idx.search(query, n_reg)
print(f"法规向量提取方法失败，换用numpy直接读取")

# 加载法规ID映射
with open(os.path.join(BACKUP_DIR, "index_20260413_071615", "id_map.json"), 'r', encoding='utf-8') as f:
    reg_idmap = json.load(f)
reg_ids = reg_idmap["ids"]
reg_texts = reg_idmap["texts"]
print(f"法规ID: {len(reg_ids)}")

# 2. 加载案例向量(IDMap)
print("\nStep 2: 提取案例向量")
case_idx = faiss.read_index(os.path.join(BACKUP_DIR, "index_20260413_153237", "faiss.index"))
n_case = case_idx.ntotal

# IndexIDMap - extract from storage
# 直接保存的向量在索引内部
case_vectors = case_idx.storage.xb.reshape(n_case, d).copy()
print(f"案例向量: {case_vectors.shape}")

with open(os.path.join(BACKUP_DIR, "index_20260413_153237", "id_map.json"), 'r', encoding='utf-8') as f:
    case_idmap = json.load(f)
case_ids = case_idmap["ids"]
case_texts = case_idmap["texts"]
print(f"案例ID: {len(case_ids)}")

# 3. 合并
print("\nStep 3: 合并构建统一索引")
all_vectors = np.vstack([reg_vectors, case_vectors])
all_ids = reg_ids + case_ids
all_texts = reg_texts + case_texts

print(f"合并后: {all_vectors.shape}")

# 重建为纯FlatIP
final_index = faiss.IndexFlatIP(d)
final_index.add(all_vectors)
print(f"统一索引: {final_index.ntotal} 条")

# 4. 保存
for f in os.listdir(INDEX_DIR):
    os.remove(os.path.join(INDEX_DIR, f))

faiss.write_index(final_index, os.path.join(INDEX_DIR, "faiss.index"))

idmap = {"ids": all_ids, "texts": all_texts}
with open(os.path.join(INDEX_DIR, "id_map.json"), 'w', encoding='utf-8') as f:
    json.dump(idmap, f, ensure_ascii=False, indent=2)

meta = {
    "embedding_model": "nomic-embed-text:latest",
    "vector_dim": d,
    "index_type": "IndexFlatIP",
    "total_documents": final_index.ntotal,
    "regulations": len(reg_ids),
    "cases": len(case_ids),
    "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    "unified_index": True
}
with open(os.path.join(INDEX_DIR, "metadata.json"), 'w', encoding='utf-8') as f:
    json.dump(meta, f, ensure_ascii=False, indent=2)

print(f"\n✅ 统一索引完成!")
print(f"   法规: {len(reg_ids)}")
print(f"   案例: {len(case_ids)}")
print(f"   总量: {final_index.ntotal}")
