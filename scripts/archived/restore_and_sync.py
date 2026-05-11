#!/usr/bin/env python3
"""从备份恢复索引并补充新增案例"""
import sys, os, json, time, sqlite3, shutil
sys.stdout.reconfigure(encoding='utf-8')

PROJECT_ROOT = r"E:\audit"
INDEX_DIR = os.path.join(PROJECT_ROOT, "data", "vector_index")

import faiss
import numpy as np
import requests

# 使用最早的完整备份（包含法规）
BACKUP = r"E:\audit\data\vector_index_backup\index_20260413_071615"

print("=" * 50)
print("从备份恢复索引")
print("=" * 50)

# 恢复备份
if os.path.exists(INDEX_DIR):
    for f in os.listdir(INDEX_DIR):
        os.remove(os.path.join(INDEX_DIR, f))

shutil.copy2(os.path.join(BACKUP, "faiss.index"), os.path.join(INDEX_DIR, "faiss.index"))
shutil.copy2(os.path.join(BACKUP, "id_map.json"), os.path.join(INDEX_DIR, "id_map.json"))
shutil.copy2(os.path.join(BACKUP, "metadata.json"), os.path.join(INDEX_DIR, "metadata.json"))

# 加载
index = faiss.read_index(os.path.join(INDEX_DIR, "faiss.index"))
with open(os.path.join(INDEX_DIR, "id_map.json"), 'r', encoding='utf-8') as f:
    idmap = json.load(f)

existing_ids = set(idmap["ids"])
existing_reg_count = len([i for i in existing_ids if i.startswith("reg_")])
existing_case_count = len([i for i in existing_ids if i.startswith("case_")])

print(f"恢复索引: {index.ntotal} 条向量")
print(f"  法规: {existing_reg_count}")
print(f"  案例: {existing_case_count}")

# 检查清理后还有哪些案例需要添加
conn = sqlite3.connect(r"E:\audit\audit_system.db")
cases = conn.execute('''
    SELECT id, case_name, problem_desc, violation_type
    FROM cases
    WHERE LENGTH(problem_desc) >= 200
    ORDER BY id
''').fetchall()
conn.close()

new_cases = []
for case in cases:
    doc_id = f"case_{case[0]}"
    if doc_id not in existing_ids:
        new_cases.append(case)

print(f"\n需要新增案例: {len(new_cases)} 条")

if not new_cases:
    print("无需新增，索引已是最新")
    sys.exit(0)

# 生成embedding并添加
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

print(f"\n生成embedding...")
vectors = []
batch_ids = []
batch_texts = []
added = 0

for i, case in enumerate(new_cases):
    cid, case_name, problem_desc, vtype = case
    text = f"【{vtype}】{case_name}。{problem_desc}"[:1500]
    doc_id = f"case_{cid}"
    
    emb = get_embedding(text)
    if emb:
        vectors.append(emb)
        batch_ids.append(doc_id)
        batch_texts.append(text[:500])
    else:
        print(f"  失败: {doc_id}")
    
    # 每500条添加一次
    if len(vectors) >= 500:
        v_np = np.array(vectors, dtype=np.float32)
        start = index.ntotal
        fids = np.arange(start, start + len(v_np), dtype=np.int64)
        index.add_with_ids(v_np, fids)
        
        idmap["ids"].extend(batch_ids)
        idmap["texts"].extend(batch_texts)
        faiss.write_index(index, os.path.join(INDEX_DIR, "faiss.index"))
        with open(os.path.join(INDEX_DIR, "id_map.json"), 'w', encoding='utf-8') as f:
            json.dump(idmap, f, ensure_ascii=False, indent=2)
        
        added += len(vectors)
        vectors = []
        batch_ids = []
        batch_texts = []
        print(f"  {added}/{len(new_cases)} 已索引: {index.ntotal}", flush=True)

# 保存剩余
if vectors:
    v_np = np.array(vectors, dtype=np.float32)
    start = index.ntotal
    fids = np.arange(start, start + len(v_np), dtype=np.int64)
    index.add_with_ids(v_np, fids)
    idmap["ids"].extend(batch_ids)
    idmap["texts"].extend(batch_texts)
    added += len(vectors)

faiss.write_index(index, os.path.join(INDEX_DIR, "faiss.index"))
with open(os.path.join(INDEX_DIR, "id_map.json"), 'w', encoding='utf-8') as f:
    json.dump(idmap, f, ensure_ascii=False, indent=2)

meta = {
    "embedding_model": model, "vector_dim": dim,
    "index_type": "IndexFlatIP", "total_documents": index.ntotal,
    "regulations": existing_reg_count,
    "cases": existing_case_count + added,
    "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    "unified_index": True
}
with open(os.path.join(INDEX_DIR, "metadata.json"), 'w', encoding='utf-8') as f:
    json.dump(meta, f, ensure_ascii=False, indent=2)

print(f"\n✅ 索引恢复完成!")
print(f"   总量: {index.ntotal} 条向量")
print(f"   新增案例: {added} 条")
