#!/usr/bin/env python3
"""
重建统一向量索引 - FAISS 768维 (nomic-embed-text)
包含：法规库 + 案例库，带增量保存
"""
import sys, os, json, time, sqlite3, shutil
sys.stdout.reconfigure(encoding='utf-8')

PROJECT_ROOT = r"E:\audit"
INDEX_DIR = os.path.join(PROJECT_ROOT, "data", "vector_index")
DB_PATH = os.path.join(PROJECT_ROOT, "audit_system.db")
BACKUP_DIR = os.path.join(PROJECT_ROOT, "data", "vector_index_backup")

import faiss
import numpy as np
import requests

print("=" * 60)
print("重建统一向量索引 - FAISS 768维")
print("=" * 60, flush=True)

# 模型配置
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

# 连接数据库
conn = sqlite3.connect(DB_PATH)

# 获取法规数据
regs = conn.execute('''
    SELECT id, title, content, category FROM regulations
    WHERE content IS NOT NULL AND content != ''
    ORDER BY id
''').fetchall()
print(f"法规表: {len(regs)} 条", flush=True)

# 获取案例数据
cases = conn.execute('''
    SELECT id, case_id, case_name, problem_desc, violation_type,
           handling_result, related_regulation
    FROM cases
    WHERE violation_type != '审计取证'
    ORDER BY id
''').fetchall()
print(f"案例表: {len(cases)} 条", flush=True)
conn.close()

# 合并数据
all_texts = []
all_ids = []
all_metas = []

for reg in regs:
    rid, title, content, cat = reg
    text = f"{title}: {content}".strip()[:1500]
    all_texts.append(text)
    all_ids.append(f"reg_{rid}")
    all_metas.append({"type": "regulation", "title": title[:200], "category": cat})

for case in cases:
    cid, case_id, case_name, problem_desc, vtype, handling, regs_text = case
    text = f"【{vtype}】{case_name}。{problem_desc}"
    if regs_text:
        text += f" 关联法规：{regs_text}"
    text = text.strip()[:1500]
    all_texts.append(text)
    all_ids.append(f"case_{cid}")
    all_metas.append({"type": "case", "violation_type": vtype})

total = len(all_texts)
print(f"\n总计: {total} 条待索引", flush=True)

# 创建索引目录
os.makedirs(INDEX_DIR, exist_ok=True)
os.makedirs(BACKUP_DIR, exist_ok=True)

# 初始化FAISS索引
index = faiss.IndexFlatIP(dim)
index = faiss.IndexIDMap(index)

vectors = []
batch_size = 50
save_interval = 500  # 每500条保存一次

print(f"\n生成embedding...", flush=True)

for batch_start in range(0, total, batch_size):
    batch_end = min(batch_start + batch_size, total)
    
    for i in range(batch_start, batch_end):
        text = all_texts[i]
        emb = get_embedding(text)
        if emb:
            vectors.append(emb)
        else:
            print(f"  失败: {all_ids[i]}", flush=True)
            vectors.append([0.0] * dim)
    
    # 定期保存
    if len(vectors) >= save_interval or batch_end >= total:
        vectors_np = np.array(vectors, dtype=np.float32)
        start_id = index.ntotal
        faiss_ids = np.arange(start_id, start_id + len(vectors_np), dtype=np.int64)
        
        try:
            index.add_with_ids(vectors_np, faiss_ids)
        except Exception as ex:
            print(f"  添加失败: {ex}", flush=True)
            continue
        
        # 保存索引
        faiss.write_index(index, os.path.join(INDEX_DIR, "faiss.index"))
        
        # 更新ID映射
        idmap = {
            "ids": all_ids[:index.ntotal],
            "texts": [t[:500] for t in all_texts[:index.ntotal]]
        }
        with open(os.path.join(INDEX_DIR, "id_map.json"), 'w', encoding='utf-8') as f:
            json.dump(idmap, f, ensure_ascii=False, indent=2)
        
        # 更新元数据
        meta = {
            "embedding_model": model,
            "vector_dim": dim,
            "index_type": "IndexFlatIP",
            "total_documents": index.ntotal,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "unified_index": True
        }
        with open(os.path.join(INDEX_DIR, "metadata.json"), 'w', encoding='utf-8') as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        
        vectors = []  # 清空临时缓冲
    
    print(f"  进度: {batch_end}/{total} (索引:{index.ntotal})", flush=True)

print(f"\n✅ 索引重建完成！")
print(f"   总量: {index.ntotal} 条", flush=True)

# 保存报告
report = {
    "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
    "model": model,
    "dimension": dim,
    "total": index.ntotal,
    "regulations": len(regs),
    "cases": len(cases)
}
report_dir = os.path.join(PROJECT_ROOT, "audit_data", "case_expansion")
os.makedirs(report_dir, exist_ok=True)
report_file = os.path.join(report_dir, f"unified_index_{time.strftime('%Y%m%d_%H%M%S')}.json")
with open(report_file, 'w', encoding='utf-8') as f:
    json.dump(report, f, ensure_ascii=False, indent=2)
print(f"报告: {report_file}", flush=True)
