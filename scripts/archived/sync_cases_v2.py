# DEPRECATED: 已归档,使用方案:已被 scripts/import_knowledge_batch.py 替代
# 生成于: 2026-06-05T14:40:06.754363

import sys, os, sqlite3, json, time, requests
sys.stdout.reconfigure(encoding='utf-8')

print("=" * 60, flush=True)
print("同步案例 → ChromaDB", flush=True)
print("=" * 60, flush=True)

import chromadb
from chromadb.config import Settings

PROJECT_ROOT = r"E:\audit"
CHROMA_DIR = os.path.join(PROJECT_ROOT, "vector_db", "chroma")
DB_PATH = os.path.join(PROJECT_ROOT, "audit_system.db")

print(f"\n连接ChromaDB: {CHROMA_DIR}", flush=True)
client = chromadb.PersistentClient(path=CHROMA_DIR, settings=Settings(anonymized_telemetry=False))
coll = client.get_or_create_collection("audit_cases")
print(f"当前向量数: {coll.count()}", flush=True)

print(f"\n连接SQLite: {DB_PATH}", flush=True)
conn = sqlite3.connect(DB_PATH)
cases = conn.execute('''
    SELECT id, case_id, case_name, problem_desc, violation_type, 
           handling_result, related_regulation, source, category
    FROM cases WHERE violation_type != '审计取证' ORDER BY id
''').fetchall()
print(f"Cases表: {len(cases)} 条", flush=True)
conn.close()

# 过滤新增
indexed_ids = set()
if coll.count() > 0:
    existing = coll.get(limit=coll.count())
    indexed_ids = set(existing.get("ids", []))
print(f"已索引: {len(indexed_ids)} 条", flush=True)

new_cases = [c for c in cases if f"case_{c[0]}" not in indexed_ids]
print(f"新增: {len(new_cases)} 条\n", flush=True)

if not new_cases:
    print("无新增案例！", flush=True)
    sys.exit(0)

# 批量处理
api_url = "http://localhost:11434/api/embeddings"
model = "qwen3-embedding:latest"
added = 0

for i, case in enumerate(new_cases):
    db_id, case_id, case_name, problem_desc, vtype, handling, regs, src, cat = case
    
    text = f"【{vtype}】{case_name}。{problem_desc}"
    if regs:
        text += f" 关联法规：{regs}"
    text = text.strip()[:2000]
    
    doc_id = f"case_{db_id}"
    
    try:
        resp = requests.post(api_url, json={"model": model, "prompt": text}, timeout=30)
        if resp.status_code != 200:
            print(f"  HTTP {resp.status_code}: case_{db_id}", flush=True)
            continue
        emb = resp.json()["embedding"]
    except Exception as ex:
        print(f"  Error case_{db_id}: {ex}", flush=True)
        continue
    
    meta = {
        "text": text[:1000],
        "case_id": case_id or f"case_{db_id}",
        "case_name": (case_name or "")[:200],
        "violation_type": vtype or "",
        "handling_result": handling or "",
        "related_regulation": regs or "",
        "source": src or "",
        "category": cat or "",
        "db_id": str(db_id)
    }
    
    try:
        coll.add(embeddings=[emb], documents=[meta["text"]], metadatas=[meta], ids=[doc_id])
        added += 1
    except Exception as ex:
        print(f"  Add失败 case_{db_id}: {ex}", flush=True)
    
    if (i + 1) % 20 == 0:
        print(f"  进度: {i+1}/{len(new_cases)}", flush=True)

print(f"\n✅ 完成！新增: {added}, 总量: {coll.count()}", flush=True)
