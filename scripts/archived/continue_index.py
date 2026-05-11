#!/usr/bin/env python3
"""
继续索引重建 - 从断点继续
"""
import sys, os, json, time, sqlite3
sys.stdout.reconfigure(encoding='utf-8')

PROJECT_ROOT = r"E:\audit"
INDEX_DIR = os.path.join(PROJECT_ROOT, "data", "vector_index")
DB_PATH = os.path.join(PROJECT_ROOT, "audit_system.db")

import faiss
import numpy as np
import requests

print("=" * 60)
print("继续索引重建 - FAISS 768维")
print("=" * 60, flush=True)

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

# 加载现有索引
index_file = os.path.join(INDEX_DIR, "faiss.index")
idmap_file = os.path.join(INDEX_DIR, "id_map.json")
meta_file = os.path.join(INDEX_DIR, "metadata.json")

index = faiss.read_index(index_file)
print(f"现有索引: {index.ntotal} 条", flush=True)

with open(idmap_file, 'r', encoding='utf-8') as f:
    idmap = json.load(f)
existing_ids = set(idmap.get("ids", []))
existing_texts = idmap.get("texts", [])

# 获取案例数据
conn = sqlite3.connect(DB_PATH)
cases = conn.execute('''
    SELECT id, case_id, case_name, problem_desc, violation_type,
           handling_result, related_regulation
    FROM cases
    WHERE violation_type != '审计取证'
    ORDER BY id
''').fetchall()
print(f"案例表: {len(cases)} 条", flush=True)
conn.close()

# 过滤未索引的案例
new_cases = [c for c in cases if f"case_{c[0]}" not in existing_ids]
print(f"新增案例: {len(new_cases)} 条", flush=True)

if not new_cases:
    print("\n无新增案例！")
    sys.exit(0)

# 生成embedding并添加
print("\n生成embedding...", flush=True)

batch_size = 50
added = 0

for batch_start in range(0, len(new_cases), batch_size):
    batch = new_cases[batch_start:batch_start+batch_size]
    
    vectors = []
    batch_ids = []
    batch_texts = []
    
    for case in batch:
        cid, case_id, case_name, problem_desc, vtype, handling, regs = case
        
        text = f"【{vtype}】{case_name}。{problem_desc}"
        if regs:
            text += f" 关联法规：{regs}"
        text = text.strip()[:1500]
        
        doc_id = f"case_{cid}"
        
        emb = get_embedding(text)
        if emb:
            vectors.append(emb)
            batch_ids.append(doc_id)
            batch_texts.append(text[:500])
        else:
            print(f"  失败: {doc_id}", flush=True)
    
    if vectors:
        vectors_np = np.array(vectors, dtype=np.float32)
        start_id = index.ntotal
        faiss_ids = np.arange(start_id, start_id + len(vectors_np), dtype=np.int64)
        
        try:
            index.add_with_ids(vectors_np, faiss_ids)
            
            # 更新ID映射
            idmap["ids"].extend(batch_ids)
            existing_texts.extend(batch_texts)
            idmap["texts"] = existing_texts
            
            # 保存
            faiss.write_index(index, index_file)
            with open(idmap_file, 'w', encoding='utf-8') as f:
                json.dump(idmap, f, ensure_ascii=False, indent=2)
            
            added += len(vectors)
        except Exception as ex:
            print(f"  添加失败: {ex}", flush=True)
    
    print(f"  进度: {batch_start+len(batch)}/{len(new_cases)} (总:{index.ntotal})", flush=True)

# 更新元数据
with open(meta_file, 'r', encoding='utf-8') as f:
    meta = json.load(f)
meta["total_documents"] = index.ntotal
meta["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
meta["cases_added"] = added
with open(meta_file, 'w', encoding='utf-8') as f:
    json.dump(meta, f, ensure_ascii=False, indent=2)

print(f"\n✅ 完成！新增: {added}, 总量: {index.ntotal}", flush=True)
