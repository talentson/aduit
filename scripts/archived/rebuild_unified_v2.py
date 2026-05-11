#!/usr/bin/env python3
"""重建统一FAISS索引 - 法规 + 有效案例"""
import sys, os, json, time, sqlite3, shutil
sys.stdout.reconfigure(encoding='utf-8')

PROJECT_ROOT = r"E:\audit"
INDEX_DIR = os.path.join(PROJECT_ROOT, "data", "vector_index")
DB_PATH = os.path.join(PROJECT_ROOT, "audit_system.db")

import faiss
import numpy as np
import requests

print("=" * 55)
print("重建统一FAISS索引 (法规 + 有效案例)")
print("=" * 55)

# 备份旧索引
backup_dir = os.path.join(PROJECT_ROOT, "data", "vector_index_backup")
os.makedirs(backup_dir, exist_ok=True)
ts = time.strftime("%Y%m%d_%H%M%S")
backup_path = os.path.join(backup_dir, f"index_{ts}")
if os.path.exists(os.path.join(INDEX_DIR, "faiss.index")):
    shutil.copytree(INDEX_DIR, backup_path)
    print(f"备份旧索引: {backup_path}")

# 清理旧索引
for f in os.listdir(INDEX_DIR):
    p = os.path.join(INDEX_DIR, f)
    if os.path.isfile(p):
        os.remove(p)

api_url = "http://localhost:11434/api/embeddings"
model = "nomic-embed-text:latest"
dim = 768

def get_embedding(text, retries=2):
    for _ in range(retries):
        try:
            resp = requests.post(api_url, json={"model": model, "prompt": text[:2000]}, timeout=60)
            if resp.status_code == 200:
                emb = resp.json()["embedding"]
                if len(emb) == dim:
                    return emb
        except:
            pass
    return None

# 加载法规数据（从旧索引的id_map获取文本）
idmap_file = os.path.join(backup_path, "id_map.json") if os.path.exists(backup_path) else None
if idmap_file and os.path.exists(idmap_file):
    with open(idmap_file, 'r', encoding='utf-8') as f:
        old_idmap = json.load(f)
    old_texts = old_idmap.get("texts", [])
    old_ids = old_idmap.get("ids", [])
    old_ids_set = {i for i in old_ids if i.startswith("reg_")}
    print(f"从旧索引加载: {len(old_ids_set)} 条法规文本")
    reg_texts = old_texts[:len([i for i in old_ids if i.startswith("reg_")])]
    # More precise: collect reg texts in order
    reg_texts_ordered = []
    for oid in old_ids:
        if oid.startswith("reg_"):
            idx = old_ids.index(oid)
            reg_texts_ordered.append(old_texts[idx] if idx < len(old_texts) else old_idmap.get("texts", [""])[idx])
    reg_texts = reg_texts_ordered
else:
    reg_texts = []
    old_ids_set = set()
    print("旧索引文本不可用，从法规表重建")

# 从法规表获取数据
conn = sqlite3.connect(DB_PATH)
regs = conn.execute('''
    SELECT id, title, content FROM regulations
    WHERE content IS NOT NULL AND content != ""
    ORDER BY id
''').fetchall()
print(f"法规表: {len(regs)} 条")

# 从案例表获取有效案例
cases = conn.execute('''
    SELECT id, case_name, problem_desc, violation_type
    FROM cases
    WHERE LENGTH(problem_desc) >= 200
    ORDER BY id
''').fetchall()
conn.close()
print(f"有效案例: {len(cases)} 条")

# 合并数据
all_texts = []
all_ids = []

# 添加法规 (优先使用旧索引的文本)
if len(reg_texts) >= len(regs) * 0.9:  # 旧文本质量够用
    for i, (rid, title, content) in enumerate(regs):
        if i < len(reg_texts) and reg_texts[i]:
            text = reg_texts[i]
        else:
            text = f"{title}: {content}".strip()[:1500]
        all_texts.append(text)
        all_ids.append(f"reg_{rid}")
    print(f"法规文本: 使用{len(reg_texts)}条旧文本 + {len(regs)-len(reg_texts)}条新文本")
else:
    for rid, title, content in regs:
        text = f"{title}: {content}".strip()[:1500]
        all_texts.append(text)
        all_ids.append(f"reg_{rid}")
    print(f"法规文本: 全部重新生成{len(regs)}条")

# 添加案例
for cid, case_name, problem_desc, vtype in cases:
    text = f"【{vtype}】{case_name}。{problem_desc}"[:1500]
    all_texts.append(text)
    all_ids.append(f"case_{cid}")

total = len(all_texts)
print(f"\n总计: {total} 条文档 ({len(regs)}法规 + {len(cases)}案例)")

# 批量生成embedding
print(f"\n生成embedding...")
vectors = []
failed = 0
save_interval = 500

for i in range(0, total, save_interval):
    batch_end = min(i + save_interval, total)
    for j in range(i, batch_end):
        emb = get_embedding(all_texts[j])
        if emb:
            vectors.append(emb)
        else:
            vectors.append([0.0] * dim)
            failed += 1
    print(f"  {batch_end}/{total} (失败:{failed})", flush=True)

vectors_np = np.array(vectors, dtype=np.float32)
print(f"\n向量矩阵: {vectors_np.shape}")

# 构建索引
print("构建FAISS索引...")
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
    "regulations": len(regs), "cases": len(cases),
    "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    "unified_index": True, "embedding_failed": failed
}
with open(os.path.join(INDEX_DIR, "metadata.json"), 'w', encoding='utf-8') as f:
    json.dump(meta, f, ensure_ascii=False, indent=2)

print(f"\n✅ 统一索引重建完成!")
print(f"   法规: {len(regs)} 条")
print(f"   案例: {len(cases)} 条")
print(f"   总量: {total} 条")
print(f"   失败: {failed} 条")
