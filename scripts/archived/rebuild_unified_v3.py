#!/usr/bin/env python3
"""
统一FAISS索引重建 - 支持断点续传
法规27613 + 案例1042 = 28655
每500条保存checkpoint，崩溃后自动从上次位置继续
"""
import sys, os, json, time, sqlite3
sys.stdout.reconfigure(encoding='utf-8')

PROJECT_ROOT = r"E:\audit"
INDEX_DIR = os.path.join(PROJECT_ROOT, "data", "vector_index")
DB_PATH = os.path.join(PROJECT_ROOT, "audit_system.db")
CKPT_FILE = os.path.join(INDEX_DIR, "ckpt.npy")
CKPT_META = os.path.join(INDEX_DIR, "ckpt_meta.json")

import faiss
import numpy as np
import requests

api_url = "http://localhost:11434/api/embeddings"
model = "nomic-embed-text:latest"
dim = 768

def get_embedding(text, retries=2):
    for r in range(retries):
        try:
            resp = requests.post(api_url, json={"model": model, "prompt": text[:2000]}, timeout=120)
            if resp.status_code == 200:
                emb = resp.json()["embedding"]
                if len(emb) == dim:
                    return emb
        except Exception as e:
            if r == 0:
                time.sleep(2)
    return None

# ===== Step 1: 准备文本列表 =====
conn = sqlite3.connect(DB_PATH)
regs = conn.execute('''
    SELECT id, title, content FROM regulations
    WHERE content IS NOT NULL AND content != ""
    ORDER BY id
''').fetchall()
cases = conn.execute('''
    SELECT id, case_name, problem_desc, violation_type
    FROM cases
    WHERE LENGTH(problem_desc) >= 200
    ORDER BY id
''').fetchall()
conn.close()

all_data = []
for rid, title, content in regs:
    all_data.append((f"reg_{rid}", f"{title}: {content}".strip()[:1500]))
for cid, name, desc, vtype in cases:
    all_data.append((f"case_{cid}", f"[{vtype}] {name}. {desc}"[:1500]))

total = len(all_data)
n_reg = len(regs)
n_case = len(cases)
print(f"总文档: {total} ({n_reg}法规 + {n_case}案例)")

# ===== Step 2: 检查checkpoint =====
start_idx = 0
vectors_list = []
id_list = []

if os.path.exists(CKPT_FILE) and os.path.exists(CKPT_META):
    with open(CKPT_META, 'r', encoding='utf-8') as f:
        ckpt = json.load(f)
    ckpt_vectors = np.load(CKPT_FILE)
    start_idx = ckpt["done"]
    vectors_list = [ckpt_vectors]
    id_list = ckpt["ids"]
    print(f"发现checkpoint: 从第 {start_idx}/{total} 条继续")

# ===== Step 3: 生成embedding =====
SAVE_EVERY = 500
failed = 0

for i in range(start_idx, total):
    doc_id, text = all_data[i]
    emb = get_embedding(text)
    if emb:
        vectors_list.append(np.array(emb, dtype=np.float32).reshape(1, dim))
    else:
        vectors_list.append(np.zeros((1, dim), dtype=np.float32))
        failed += 1
    id_list.append(doc_id)

    if (i + 1) % SAVE_EVERY == 0 or i == total - 1:
        all_vecs = np.vstack(vectors_list)
        np.save(CKPT_FILE, all_vecs)
        with open(CKPT_META, 'w', encoding='utf-8') as f:
            json.dump({"done": i + 1, "ids": id_list}, f, ensure_ascii=False)
        elapsed = (i + 1 - start_idx) if start_idx == 0 else (i + 1 - start_idx)
        print(f"  {i+1}/{total} (fail:{failed})", flush=True)

print(f"\nEmbedding完成: {total}条, 失败: {failed}")

# ===== Step 4: 构建并保存FAISS索引 =====
print("合并vectors...")
all_vecs = np.vstack(vectors_list)
print(f"  shape: {all_vecs.shape}")

print("构建IndexFlatIP...")
index = faiss.IndexFlatIP(dim)
index.add(all_vecs)
print(f"  FAISS: {index.ntotal} 条")

# 清理旧文件，保存新索引
os.makedirs(INDEX_DIR, exist_ok=True)
faiss.write_index(index, os.path.join(INDEX_DIR, "faiss.index"))

with open(os.path.join(INDEX_DIR, "id_map.json"), 'w', encoding='utf-8') as f:
    json.dump({"ids": id_list}, f, ensure_ascii=False)

meta = {
    "embedding_model": model, "vector_dim": dim,
    "index_type": "IndexFlatIP",
    "total_documents": index.ntotal,
    "regulations": n_reg, "cases": n_case,
    "failed": failed,
    "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    "unified_index": True
}
with open(os.path.join(INDEX_DIR, "metadata.json"), 'w', encoding='utf-8') as f:
    json.dump(meta, f, ensure_ascii=False, indent=2)

# 清理checkpoint
for f in [CKPT_FILE, CKPT_META]:
    if os.path.exists(f):
        os.remove(f)

print(f"\n=== DONE ===")
print(f"法规: {n_reg} | 案例: {n_case} | 失败: {failed}")
print(f"总量: {index.ntotal} 条 (768维, IndexFlatIP)")
