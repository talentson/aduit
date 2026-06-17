# DEPRECATED: 已归档,使用方案:已被 app/services/knowledge/incremental.py 替代
# 生成于: 2026-06-05T14:40:06.755368

#!/usr/bin/env python3
"""
统一向量索引 - 使用FAISS 768维（nomic-embed-text）
将案例embedding追加到现有FAISS索引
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
print("统一向量索引 → FAISS 768维 (nomic-embed-text)")
print("=" * 60)

# 加载现有FAISS索引
index_file = os.path.join(INDEX_DIR, "faiss.index")
idmap_file = os.path.join(INDEX_DIR, "id_map.json")
meta_file = os.path.join(INDEX_DIR, "metadata.json")

index = faiss.read_index(index_file)
print(f"\nFAISS索引: {index.ntotal} 条向量, 维度={index.d}")

with open(meta_file, 'r', encoding='utf-8') as f:
    meta = json.load(f)
print(f"模型: {meta.get('embedding_model')}, 创建: {meta.get('created_at')}")

# 加载ID映射
with open(idmap_file, 'r', encoding='utf-8') as f:
    idmap = json.load(f)
existing_ids = set(idmap.get("ids", []))
print(f"已索引ID: {len(existing_ids)} 条")

# 连接SQLite获取案例
conn = sqlite3.connect(DB_PATH)
cases = conn.execute('''
    SELECT id, case_id, case_name, problem_desc, violation_type, 
           handling_result, related_regulation, source, category
    FROM cases
    WHERE violation_type != '审计取证'
    ORDER BY id
''').fetchall()
print(f"\nCases表: {len(cases)} 条")
conn.close()

# 过滤新增案例
new_cases = [c for c in cases if f"case_{c[0]}" not in existing_ids]
print(f"新增案例: {len(new_cases)} 条")

if not new_cases:
    print("\n无新增案例！")
    sys.exit(0)

# 使用Ollama nomic-embed-text生成768维embedding
api_url = "http://localhost:11434/api/embeddings"
model = "nomic-embed-text:latest"

print(f"\n生成embedding (模型: {model})...")

vectors = []
new_ids = []
new_texts = []

batch_size = 20
for batch_start in range(0, len(new_cases), batch_size):
    batch = new_cases[batch_start:batch_start+batch_size]
    
    for case in batch:
        db_id, case_id, case_name, problem_desc, vtype, handling, regs, src, cat = case
        
        text = f"【{vtype}】{case_name}。{problem_desc}"
        if regs:
            text += f" 关联法规：{regs}"
        text = text.strip()[:2000]
        
        doc_id = f"case_{db_id}"
        
        try:
            resp = requests.post(api_url, json={"model": model, "prompt": text}, timeout=30)
            if resp.status_code == 200:
                emb = resp.json()["embedding"]
                if len(emb) == 768:
                    vectors.append(emb)
                    new_ids.append(doc_id)
                    new_texts.append(text[:500])
                else:
                    print(f"  维度错误 case_{db_id}: {len(emb)}")
            else:
                print(f"  HTTP {resp.status_code}: case_{db_id}")
        except Exception as ex:
            print(f"  错误 case_{db_id}: {ex}")
    
    print(f"  进度: {min(batch_start+batch_size, len(new_cases))}/{len(new_cases)}", flush=True)

if not vectors:
    print("\n无有效向量生成！")
    sys.exit(1)

print(f"\n生成向量: {len(vectors)} 条")

# 转换为numpy数组
vectors_np = np.array(vectors, dtype=np.float32)

# 追加到FAISS索引
next_id = index.ntotal
new_faiss_ids = np.arange(next_id, next_id + len(vectors_np), dtype=np.int64)
index.add_with_ids(vectors_np, new_faiss_ids)

print(f"FAISS索引更新: {index.ntotal} 条")

# 更新ID映射
idmap["ids"].extend(new_ids)
idmap["texts"].extend(new_texts)

# 保存
faiss.write_index(index, index_file)
with open(idmap_file, 'w', encoding='utf-8') as f:
    json.dump(idmap, f, ensure_ascii=False, indent=2)

# 更新metadata
meta["total_documents"] = index.ntotal
meta["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
meta["last_case_sync"] = time.strftime("%Y-%m-%dT%H:%M:%S")
with open(meta_file, 'w', encoding='utf-8') as f:
    json.dump(meta, f, ensure_ascii=False, indent=2)

print(f"\n✅ 同步完成！")
print(f"   新增: {len(vectors)} 条")
print(f"   总量: {index.ntotal} 条")

# 保存报告
report = {
    "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
    "model": model,
    "dimension": 768,
    "added": len(vectors),
    "total": index.ntotal,
    "new_case_ids": new_ids[:10]
}
report_dir = os.path.join(PROJECT_ROOT, "audit_data", "case_expansion")
os.makedirs(report_dir, exist_ok=True)
report_file = os.path.join(report_dir, f"faiss_sync_{time.strftime('%Y%m%d_%H%M%S')}.json")
with open(report_file, 'w', encoding='utf-8') as f:
    json.dump(report, f, ensure_ascii=False, indent=2)
print(f"报告: {report_file}")
