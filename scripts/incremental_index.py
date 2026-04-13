"""
Incremental Vector Index Build
Continue from where we left off - index all remaining regulations
"""

import os, sys, json, sqlite3, time
import numpy as np
import requests as http_requests
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(str(PROJECT_ROOT))

EMBED_MODEL = "qwen3-embedding:latest"
OLLAMA_URL = "http://localhost:11434/api/embed"
DB_PATH = str(PROJECT_ROOT / "audit_system.db")
VECTOR_DIR = str(PROJECT_ROOT / "data" / "vector_index")
BATCH_SIZE = 5


def batch_embed(texts):
    r = http_requests.post(OLLAMA_URL, json={"model": EMBED_MODEL, "input": texts}, timeout=120)
    if r.status_code == 200:
        return r.json().get("embeddings", [])
    raise Exception(f"Embed failed: {r.status_code}")


def main():
    t0 = time.time()
    print("=" * 50)
    print("Incremental Vector Index Build")
    print("=" * 50)

    # Load existing IDs
    id_map_file = os.path.join(VECTOR_DIR, "id_map.json")
    with open(id_map_file, 'r', encoding='utf-8') as f:
        existing = json.load(f)
    existing_ids = set(existing.get('ids', []))
    print(f"\nExisting vectors: {len(existing_ids)}")

    # Load all regulations
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, title, content FROM regulations WHERE content IS NOT NULL AND content != ''")
    all_regs = c.fetchall()
    conn.close()

    # Filter new ones
    new_docs = []
    for r in all_regs:
        doc_id = f"reg_{r[0]}"
        if doc_id not in existing_ids:
            new_docs.append({"id": doc_id, "text": f"{r[1]}\n{r[2]}"[:600]})

    print(f"New regulations to index: {len(new_docs)}")

    if not new_docs:
        print("Nothing to do!")
        return

    # Limit for this run
    MAX_NEW = 5000
    if len(new_docs) > MAX_NEW:
        print(f"Limiting to {MAX_NEW} for this run")
        new_docs = new_docs[:MAX_NEW]

    # Generate embeddings
    print(f"\nGenerating embeddings...")
    new_embs = []
    new_ids = []
    new_texts = []

    for i in range(0, len(new_docs), BATCH_SIZE):
        batch = new_docs[i:i+BATCH_SIZE]
        texts = [d["text"] for d in batch]
        try:
            embs = batch_embed(texts)
            for j, d in enumerate(batch):
                new_embs.append(embs[j])
                new_ids.append(d["id"])
                new_texts.append(d["text"])
            n = len(new_embs)
            if n % 10 == 0 or n == len(new_docs):
                elapsed = time.time() - t0
                speed = n / elapsed if elapsed > 0 else 0
                eta = (len(new_docs) - n) / speed if speed > 0 else 0
                print(f"  {n}/{len(new_docs)} ({elapsed:.0f}s, {speed:.1f}/s, ETA {eta:.0f}s)")
                sys.stdout.flush()
        except Exception as e:
            print(f"  Error at {i}: {e}")

    if not new_embs:
        print("No embeddings generated!")
        return

    # Load existing index
    import faiss
    index_file = os.path.join(VECTOR_DIR, "faiss.index")
    index = faiss.read_index(index_file)
    print(f"\nCurrent index size: {index.ntotal}")

    # Add new vectors
    new_np = np.array(new_embs, dtype=np.float32)
    faiss.normalize_L2(new_np)
    
    # For IVF index, we need to handle differently
    if hasattr(index, 'add'):
        index.add(new_np)
    
    print(f"New index size: {index.ntotal}")

    # Save updated index
    faiss.write_index(index, index_file)

    # Update id_map
    all_ids = existing.get('ids', []) + new_ids
    all_texts = existing.get('texts', []) + new_texts
    with open(id_map_file, 'w', encoding='utf-8') as f:
        json.dump({"ids": all_ids, "texts": all_texts}, f)

    # Update metadata
    meta_file = os.path.join(VECTOR_DIR, "metadata.json")
    with open(meta_file, 'r') as f:
        meta = json.load(f)
    meta['total_documents'] = len(all_ids)
    meta['updated_at'] = datetime.now().isoformat()
    with open(meta_file, 'w') as f:
        json.dump(meta, f, indent=2)

    elapsed = time.time() - t0
    print(f"\n{'=' * 50}")
    print(f"Added {len(new_ids)} vectors in {elapsed:.0f}s")
    print(f"Total: {len(all_ids)} vectors")
    print(f"{'=' * 50}")


if __name__ == "__main__":
    main()
