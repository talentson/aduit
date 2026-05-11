#!/usr/bin/env python3
"""从备份恢复索引 - 转换为可增量索引后添加案例"""
import sys, os, json, time, sqlite3, shutil
sys.stdout.reconfigure(encoding='utf-8')

PROJECT_ROOT = r"E:\audit"
INDEX_DIR = os.path.join(PROJECT_ROOT, "data", "vector_index")

import faiss
import numpy as np
import requests

BACKUP = r"E:\audit\data\vector_index_backup\index_20260413_071615"

print("=" * 50)
print("恢复并转换索引")
print("=" * 50)

# 1. 加载旧索引
old_index = faiss.read_index(os.path.join(BACKUP, "faiss.index"))
print(f"旧索引: {old_index.ntotal} 条, 类型: {type(old_index).__name__}")
print(f"  维度: {old_index.d}")

# 2. 提取所有向量
print("提取向量...")
d = old_index.d
n = old_index.ntotal
vecs = faiss.rev_swig_ptr(
    faiss.cast_integer_to_float_ptr(old_index.get_xb()),
    n * d
)
all_vectors = np.array(vecs).reshape(n, d).copy()
print(f"提取完成: {all_vectors.shape}")

# 3. 重建为IndexFlatIP + IndexIDMap
print("重建索引...")
new_index = faiss.IndexFlatIP(d)
new_index.add(all_vectors)
print(f"FlatIP索引: {new_index.ntotal} 条")

# 4. 加载旧id_map
with open(os.path.join(BACKUP, "id_map.json"), 'r', encoding='utf-8') as f:
    old_idmap = json.load(f)

existing_ids = set(old_idmap["ids"])
print(f"已有ID: {len(existing_ids)}")

# 5. 清理目标目录
for f in os.listdir(INDEX_DIR):
    os.remove(os.path.join(INDEX_DIR, f))

# 6. 添加新案例
conn = sqlite3.connect(r"E:\audit\audit_system.db")
cases = conn.execute('''
    SELECT id, case_name, problem_desc, violation_type
    FROM cases
    WHERE LENGTH(problem_desc) >= 200
    ORDER BY id
''').fetchall()
conn.close()

new_cases = [c for c in cases if f"case_{c[0]}" not in existing_ids]
print(f"需要新增案例: {len(new_cases)} 条")

api_url = "http://localhost:11434/api/embeddings"
model = "nomic-embed-text:latest"

def get_embedding(text):
    try:
        resp = requests.post(api_url, json={"model": model, "prompt": text[:2000]}, timeout=60)
        if resp.status_code == 200:
            emb = resp.json()["embedding"]
            if len(emb) == d:
                return emb
    except:
        pass
    return None

if new_cases:
    print(f"\n生成embedding...")
    new_vectors = []
    new_ids = []
    new_texts = []
    failed = 0
    
    for i, case in enumerate(new_cases):
        cid, case_name, problem_desc, vtype = case
        text = f"【{vtype}】{case_name}。{problem_desc}"[:1500]
        doc_id = f"case_{cid}"
        
        emb = get_embedding(text)
        if emb:
            new_vectors.append(emb)
            new_ids.append(doc_id)
            new_texts.append(text[:500])
        else:
            failed += 1
        
        if (i + 1) % 100 == 0:
            print(f"  {i+1}/{len(new_cases)}", flush=True)
    
    # 合并向量
    new_v_np = np.array(new_vectors, dtype=np.float32)
    all_combined = np.vstack([all_vectors, new_v_np])
    
    # 重建索引
    print(f"重建统一索引...")
    new_index = faiss.IndexFlatIP(d)
    new_index.add(all_combined)
    print(f"统一索引: {new_index.ntotal} 条")
    
    # 更新id_map
    old_idmap["ids"].extend(new_ids)
    old_idmap["texts"].extend(new_texts)
    
    print(f"新增案例: {len(new_vectors)}, 失败: {failed}")

# 7. 保存
faiss.write_index(new_index, os.path.join(INDEX_DIR, "faiss.index"))
with open(os.path.join(INDEX_DIR, "id_map.json"), 'w', encoding='utf-8') as f:
    json.dump(old_idmap, f, ensure_ascii=False, indent=2)

case_count = len([i for i in old_idmap["ids"] if i.startswith("case_")])
reg_count = len([i for i in old_idmap["ids"] if i.startswith("reg_")])

meta = {
    "embedding_model": model, "vector_dim": d,
    "index_type": "IndexFlatIP", "total_documents": new_index.ntotal,
    "regulations": reg_count, "cases": case_count,
    "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    "unified_index": True
}
with open(os.path.join(INDEX_DIR, "metadata.json"), 'w', encoding='utf-8') as f:
    json.dump(meta, f, ensure_ascii=False, indent=2)

print(f"\n✅ 统一索引完成!")
print(f"   法规: {reg_count} 条")
print(f"   案例: {case_count} 条")
print(f"   总量: {new_index.ntotal} 条")
