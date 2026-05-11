#!/usr/bin/env python3
"""快速重建FAISS索引 - 仅案例部分"""
import sys, os, json, time, sqlite3
sys.stdout.reconfigure(encoding='utf-8')

PROJECT_ROOT = r"E:\audit"
INDEX_DIR = os.path.join(PROJECT_ROOT, "data", "vector_index")
DB_PATH = os.path.join(PROJECT_ROOT, "audit_system.db")

import faiss
import numpy as np
import requests

print("=" * 50)
print("快速重建案例索引")
print("=" * 50)

api_url = "http://localhost:11434/api/embeddings"
model = "nomic-embed-text:latest"
dim = 768

def get_embedding(text):
    try:
        resp = requests.post(api_url, json={"model": model, "prompt": text[:2000]}, timeout=60)
        if resp.status_code == 200:
            emb = resp.json()["embedding"]
            if len(emb) == dim:
                return emb
    except:
        pass
    return None

# 获取案例数据
conn = sqlite3.connect(DB_PATH)
cases = conn.execute('''
    SELECT id, case_id, case_name, problem_desc, violation_type
    FROM cases
    WHERE LENGTH(problem_desc) >= 200
    ORDER BY id
''').fetchall()
conn.close()

print(f"有效案例: {len(cases)} 条")

# 构建文本
all_texts = []
all_ids = []
for case in cases:
    cid, case_id, case_name, problem_desc, vtype = case
    text = f"【{vtype}】{case_name}。{problem_desc}"[:1500]
    all_texts.append(text)
    all_ids.append(f"case_{cid}")

total = len(all_texts)
print(f"总文档: {total} 条")

# 生成embedding
print(f"\n生成embedding...")
vectors = []
for i in range(0, total, 50):
    for j in range(i, min(i + 50, total)):
        emb = get_embedding(all_texts[j])
        if emb:
            vectors.append(emb)
        else:
            vectors.append([0.0] * dim)
    print(f"  {min(i + 50, total)}/{total}", flush=True)

vectors_np = np.array(vectors, dtype=np.float32)
print(f"向量矩阵: {vectors_np.shape}")

# 构建索引
index = faiss.IndexFlatIP(dim)
index = faiss.IndexIDMap(index)
faiss_ids = np.arange(0, total, dtype=np.int64)
index.add_with_ids(vectors_np, faiss_ids)
print(f"FAISS索引: {index.ntotal} 条")

# 保存
faiss.write_index(index, os.path.join(INDEX_DIR, "faiss.index"))
idmap = {"ids": all_ids, "texts": [t[:500] for t in all_texts]}
with open(os.path.join(INDEX_DIR, "id_map.json"), 'w', encoding='utf-8') as f:
    json.dump(idmap, f, ensure_ascii=False, indent=2)
meta = {
    "embedding_model": model, "vector_dim": dim,
    "index_type": "IndexFlatIP", "total_documents": total,
    "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    "unified_index": True, "note": "仅案例索引"
}
with open(os.path.join(INDEX_DIR, "metadata.json"), 'w', encoding='utf-8') as f:
    json.dump(meta, f, ensure_ascii=False, indent=2)

print(f"\n✅ 案例索引重建完成: {total} 条向量")
