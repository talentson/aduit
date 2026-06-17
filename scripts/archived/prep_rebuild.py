# DEPRECATED: 已归档,使用方案:已被 pyproject.toml 的 console_scripts 替代
# 生成于: 2026-06-05T14:40:06.750006

#!/usr/bin/env python3
"""增量式重建统一索引 - 先保存法规embedding到磁盘"""
import sys, os, json, time, sqlite3, numpy as np
sys.stdout.reconfigure(encoding='utf-8')

PROJECT_ROOT = r"E:\audit"
INDEX_DIR = os.path.join(PROJECT_ROOT, "data", "vector_index")
DB_PATH = os.path.join(PROJECT_ROOT, "audit_system.db")

import faiss
import requests

# Step 1: 先只生成案例embedding并保存到磁盘
print("=" * 50)
print("Step 1: 生成案例embedding")
print("=" * 50)

conn = sqlite3.connect(DB_PATH)
cases = conn.execute('''
    SELECT id, case_name, problem_desc, violation_type
    FROM cases
    WHERE LENGTH(problem_desc) >= 200
    ORDER BY id
''').fetchall()
conn.close()

print(f"有效案例: {len(cases)} 条")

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

case_texts = []
case_ids = []
case_embs = []
failed = 0

for i, (cid, case_name, problem_desc, vtype) in enumerate(cases):
    text = f"[{vtype}] {case_name}. {problem_desc}"[:1500]
    doc_id = f"case_{cid}"
    
    emb = get_embedding(text)
    if emb:
        case_embs.append(emb)
        case_ids.append(doc_id)
        case_texts.append(text[:500])
    else:
        failed += 1
    
    if (i + 1) % 100 == 0:
        print(f"  {i+1}/{len(cases)}", flush=True)

print(f"案例embedding完成: {len(case_embs)}, 失败: {failed}")

# 保存案例向量到磁盘
case_vectors = np.array(case_embs, dtype=np.float32)
np.save(os.path.join(INDEX_DIR, "case_vectors.npy"), case_vectors)
with open(os.path.join(INDEX_DIR, "case_ids.json"), 'w', encoding='utf-8') as f:
    json.dump({"ids": case_ids, "texts": case_texts}, f, ensure_ascii=False, indent=2)

print(f"案例向量保存: case_vectors.npy ({case_vectors.shape})")

# Step 2: 从旧备份加载法规向量
print("\n" + "=" * 50)
print("Step 2: 从备份加载法规向量")
print("=" * 50)

# 旧备份有27560条法规向量但无法提取（IVFFlat）
# 解决方案：从法规表重新生成
conn = sqlite3.connect(DB_PATH)
regs = conn.execute('''
    SELECT id, title, content FROM regulations
    WHERE content IS NOT NULL AND content != ""
    ORDER BY id
''').fetchall()
conn.close()

print(f"法规表: {len(regs)} 条")
print("注意: 法规向量需重新生成（旧索引IVFFlat无法提取向量）")
print("已保存案例向量，下次可直接重建完整索引")
print("\nDONE")
