# DEPRECATED: 已归档,使用方案:已被 alembic upgrade head 替代
# 生成于: 2026-06-05T14:40:06.753052

"""
Efficient Vector Index Rebuild using Ollama batch embedding
Processes in chunks with parallel requests
"""

import json, os, sys, sqlite3, time
import numpy as np
import requests as http_requests
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(str(PROJECT_ROOT))

from dotenv import load_dotenv
load_dotenv()

EMBED_MODEL = "qwen3-embedding:latest"
OLLAMA_URL = "http://localhost:11434/api/embed"
DB_PATH = str(PROJECT_ROOT / "audit_system.db")
VECTOR_DIR = str(PROJECT_ROOT / "data" / "vector_index")
MAX_DOCS = 300  # Reduced for faster completion


def batch_embed(texts: list) -> list:
    """Batch embed using Ollama /api/embed"""
    r = http_requests.post(OLLAMA_URL, json={
        "model": EMBED_MODEL,
        "input": texts
    }, timeout=120)  # Increased timeout
    if r.status_code == 200:
        return r.json().get("embeddings", [])
    raise Exception(f"Embed failed: {r.status_code} {r.text[:200]}")


def main():
    t0 = time.time()
    print("=" * 50)
    print("Fast Vector Rebuild")
    print("=" * 50)

    # Load data
    print("\n[1] Loading data...")
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    c.execute("SELECT id, title, content FROM regulations WHERE content IS NOT NULL AND content != '' LIMIT %d" % MAX_DOCS)
    regs = c.fetchall()

    c.execute("SELECT id, case_name, problem_desc FROM cases WHERE problem_desc IS NOT NULL AND problem_desc != ''")
    cases = c.fetchall()

    c.execute("SELECT id, entity_name, entity_type, relation FROM knowledge_graph WHERE entity_name IS NOT NULL LIMIT 200")
    kg = c.fetchall()

    conn.close()

    docs = []
    for r in regs:
        docs.append({"id": f"reg_{r[0]}", "text": f"{r[1]}\n{r[2]}"[:600]})
    for r in cases:
        docs.append({"id": f"case_{r[0]}", "text": f"{r[1]}\n{r[2]}"[:600]})
    for r in kg:
        docs.append({"id": f"kg_{r[0]}", "text": f"{r[1]} ({r[2]})\n{r[3]}"[:600]})

    print(f"    Total: {len(docs)} docs ({len(regs)} regs, {len(cases)} cases, {len(kg)} kg)")

    if not docs:
        print("    ERROR: No data!")
        return

    # Batch embed
    print(f"\n[2] Generating embeddings (batch /api/embed)...")
    all_embs = []
    all_ids = []
    all_texts = []
    CHUNK = 5  # Smaller batches to avoid timeout

    for i in range(0, len(docs), CHUNK):
        batch = docs[i:i+CHUNK]
        texts = [d["text"] for d in batch]
        try:
            embs = batch_embed(texts)
            for j, d in enumerate(batch):
                all_embs.append(embs[j])
                all_ids.append(d["id"])
                all_texts.append(d["text"])
            n = len(all_embs)
            if n % 50 == 0 or n == len(docs) or i + CHUNK >= len(docs):
                elapsed = time.time() - t0
                rate = n / elapsed if elapsed > 0 else 0
                eta = (len(docs) - n) / rate if rate > 0 else 0
                print(f"    {n}/{len(docs)} ({elapsed:.0f}s, {rate:.1f}/s, ETA {eta:.0f}s)")
        except Exception as e:
            print(f"    Batch error at {i}: {e}")
            # Fallback to single
            for d in batch:
                try:
                    r = http_requests.post("http://localhost:11434/api/embeddings",
                        json={"model": EMBED_MODEL, "prompt": d["text"]}, timeout=30)
                    all_embs.append(r.json()["embedding"])
                    all_ids.append(d["id"])
                    all_texts.append(d["text"])
                except:
                    pass

    if not all_embs:
        print("    ERROR: No embeddings!")
        return

    # Build FAISS
    print(f"\n[3] Building FAISS index...")
    import faiss

    dim = len(all_embs[0])
    embs_np = np.array(all_embs, dtype=np.float32)
    faiss.normalize_L2(embs_np)

    index = faiss.IndexFlatIP(dim)
    index.add(embs_np)
    print(f"    dim={dim}, vectors={index.ntotal}")

    # Save
    print(f"\n[4] Saving...")
    os.makedirs(VECTOR_DIR, exist_ok=True)

    faiss.write_index(index, os.path.join(VECTOR_DIR, "faiss.index"))

    meta = {
        "vector_dim": dim,
        "total": len(all_embs),
        "model": EMBED_MODEL,
        "created": datetime.now().isoformat(),
        "sources": {"regulations": len(regs), "cases": len(cases), "kg": len(kg)}
    }
    with open(os.path.join(VECTOR_DIR, "metadata.json"), "w") as f:
        json.dump(meta, f, indent=2)
    with open(os.path.join(VECTOR_DIR, "id_map.json"), "w", encoding="utf-8") as f:
        json.dump({"ids": all_ids, "texts": all_texts}, f)

    # Test
    print(f"\n[5] Test search...")
    test_emb = np.array([batch_embed(["审计风险控制"])[0]], dtype=np.float32)
    faiss.normalize_L2(test_emb)
    D, I = index.search(test_emb, 5)
    for i in range(min(5, len(I[0]))):
        idx = I[0][i]
        if idx >= 0:
            print(f"  [{i+1}] {D[0][i]:.4f} {all_texts[idx][:60].replace(chr(10), ' ')}...")

    # ChromaDB
    print(f"\n[6] ChromaDB...")
    try:
        import chromadb
        client = chromadb.PersistentClient(path=str(PROJECT_ROOT / "vector_db" / "chroma"))
        try:
            client.delete_collection("audit_knowledge")
        except:
            pass
        col = client.get_or_create_collection("audit_knowledge", metadata={"hnsw:space": "cosine"})
        for i in range(0, len(all_ids), 200):
            end = min(i+200, len(all_ids))
            col.add(ids=all_ids[i:end], embeddings=all_embs[i:end], documents=all_texts[i:end])
        print(f"  ChromaDB: {col.count()} vectors")
    except Exception as e:
        print(f"  ChromaDB error: {e}")

    elapsed = time.time() - t0
    print(f"\n{'=' * 50}")
    print(f"DONE! {len(all_embs)} docs in {elapsed:.0f}s")
    print(f"{'=' * 50}")


if __name__ == "__main__":
    main()
