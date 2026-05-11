import sys, os, sqlite3, json, time, requests
sys.stdout.reconfigure(encoding='utf-8')

import chromadb
from chromadb.config import Settings

PROJECT_ROOT = r"E:\audit"
CHROMA_DIR = os.path.join(PROJECT_ROOT, "vector_db", "chroma")
DB_PATH = os.path.join(PROJECT_ROOT, "audit_system.db")

print("=" * 60)
print("同步案例 → ChromaDB")
print("=" * 60)

# 连接ChromaDB
client = chromadb.PersistentClient(path=CHROMA_DIR, settings=Settings(anonymized_telemetry=False))
coll = client.get_or_create_collection("audit_cases", metadata={"description": "审计案例向量库"})
print(f"\nChromaDB audit_cases: {coll.count()} 条向量")

# 连接SQLite
conn = sqlite3.connect(DB_PATH)
cases = conn.execute('''
    SELECT id, case_id, case_name, problem_desc, violation_type, 
           handling_result, related_regulation, source, category
    FROM cases
    WHERE violation_type != '审计取证'
    ORDER BY id
''').fetchall()
print(f"SQLite cases: {len(cases)} 条")
conn.close()

# 获取已索引ID
indexed_ids = set()
if coll.count() > 0:
    existing = coll.get(limit=coll.count())
    indexed_ids = set(existing.get("ids", []))
print(f"已索引: {len(indexed_ids)} 条")

# 过滤新增
new_cases = [c for c in cases if f"case_{c[0]}" not in indexed_ids]
print(f"新增: {len(new_cases)} 条")

if not new_cases:
    print("\n没有新增案例！")
    sys.exit(0)

# 批量生成embedding并添加
print("\n生成embedding并同步...")
api_url = "http://localhost:11434/api/embeddings"
model = "qwen3-embedding:latest"

batch_size = 50
added = 0

for batch_start in range(0, len(new_cases), batch_size):
    batch = new_cases[batch_start:batch_start+batch_size]
    
    vectors = []
    metas = []
    ids = []
    
    for case in batch:
        db_id, case_id, case_name, problem_desc, vtype, handling, regs, src, cat = case
        
        text = f"【{vtype}】{case_name}。{problem_desc}"
        if regs:
            text += f" 关联法规：{regs}"
        text = text.strip()[:2000]
        
        doc_id = f"case_{db_id}"
        
        # 生成embedding
        try:
            resp = requests.post(api_url, json={"model": model, "prompt": text}, timeout=30)
            if resp.status_code == 200:
                emb = resp.json()["embedding"]
            else:
                print(f"  HTTP {resp.status_code} for case_{db_id}")
                continue
        except Exception as ex:
            print(f"  Error for case_{db_id}: {ex}")
            continue
        
        vectors.append(emb)
        metas.append({
            "text": text[:1000],
            "case_id": case_id or f"case_{db_id}",
            "case_name": (case_name or "")[:200],
            "violation_type": vtype or "",
            "handling_result": handling or "",
            "related_regulation": regs or "",
            "source": src or "",
            "category": cat or "",
            "db_id": str(db_id)
        })
        ids.append(doc_id)
    
    if vectors:
        try:
            coll.add(embeddings=vectors, documents=[m["text"] for m in metas], metadatas=metas, ids=ids)
            added += len(vectors)
            print(f"  进度: {batch_start+len(batch)}/{len(new_cases)}, 本次+{len(vectors)}")
        except Exception as ex:
            print(f"  批量添加失败: {ex}")

print(f"\n✅ 完成！新增: {added} 条, 总量: {coll.count()} 条")

# 保存报告
report = {
    "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
    "added": added,
    "total": coll.count(),
    "model": model,
    "dimension": 4096
}
report_path = os.path.join(PROJECT_ROOT, "audit_data", "case_expansion", f"chroma_sync_{time.strftime('%Y%m%d_%H%M%S')}.json")
os.makedirs(os.path.dirname(report_path), exist_ok=True)
with open(report_path, 'w', encoding='utf-8') as f:
    json.dump(report, f, ensure_ascii=False, indent=2)
print(f"报告: {report_path}")
