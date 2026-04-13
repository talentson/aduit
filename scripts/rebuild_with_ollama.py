"""
使用 Ollama Embedding 重建向量索引
将法规库数据灌入向量数据库
"""

import asyncio
import json
import os
import sys
import sqlite3
import numpy as np
import requests
from pathlib import Path
from datetime import datetime

# Add project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(str(PROJECT_ROOT))

from dotenv import load_dotenv
load_dotenv()

EMBEDDING_MODEL = "qwen3-embedding:latest"
EMBEDDING_URL = "http://localhost:11434/api/embeddings"
DB_PATH = str(PROJECT_ROOT / "audit_system.db")
VECTOR_DIR = str(PROJECT_ROOT / "data" / "vector_index")
BATCH_SIZE = 20


def get_embedding(text: str) -> list:
    """Get embedding from Ollama"""
    r = requests.post(EMBEDDING_URL, json={
        "model": EMBEDDING_MODEL,
        "prompt": text
    }, timeout=30)
    if r.status_code == 200:
        return r.json()["embedding"]
    else:
        raise Exception(f"Embedding failed: {r.status_code}")


def main():
    print("=" * 60)
    print("Vector Index Rebuild - Using Ollama Embedding")
    print("=" * 60)

    # 1. Load data from SQLite
    print("\n[1] Loading data from database...")
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    # Get all regulations
    c.execute("SELECT id, title, content FROM regulations WHERE content IS NOT NULL AND content != '' LIMIT 5000")
    regulations = c.fetchall()
    print(f"    Regulations: {len(regulations)}")

    # Get knowledge items
    c.execute("SELECT id, title, content FROM knowledge_items WHERE content IS NOT NULL AND content != ''")
    knowledge = c.fetchall()
    print(f"    Knowledge items: {len(knowledge)}")

    # Get cases - use correct column name 'problem_desc'
    c.execute("SELECT id, case_name, problem_desc FROM cases WHERE problem_desc IS NOT NULL AND problem_desc != ''")
    cases = c.fetchall()
    print(f"    Cases: {len(cases)}")

    # Get knowledge graph - use correct columns
    c.execute("SELECT id, entity_name, entity_type, relation FROM knowledge_graph WHERE entity_name IS NOT NULL AND entity_name != '' LIMIT 5000")
    kg = c.fetchall()
    print(f"    Knowledge graph: {len(kg)}")

    conn.close()

    # 2. Prepare documents
    print("\n[2] Preparing documents...")
    documents = []
    
    for row in regulations:
        doc_id, title, content = row
        text = f"{title}\n{content}"[:800]
        documents.append({"id": f"reg_{doc_id}", "text": text, "source": "regulation"})
    
    for row in knowledge:
        doc_id, title, content = row
        text = f"{title}\n{content}"[:800]
        documents.append({"id": f"ki_{doc_id}", "text": text, "source": "knowledge"})
    
    for row in cases:
        doc_id, name, problem_desc = row
        text = f"{name}\n{problem_desc}"[:800]
        documents.append({"id": f"case_{doc_id}", "text": text, "source": "case"})
    
    for row in kg:
        doc_id, name, etype, relation = row
        text = f"{name} ({etype})\n{relation}"[:800]
        documents.append({"id": f"kg_{doc_id}", "text": text, "source": "knowledge_graph"})

    print(f"    Total documents: {len(documents)}")
    
    if not documents:
        print("    ERROR: No documents to index!")
        return

    # 3. Generate embeddings in batches
    print(f"\n[3] Generating embeddings (batch_size={BATCH_SIZE})...")
    
    all_embeddings = []
    all_ids = []
    all_texts = []
    
    total = len(documents)
    for i in range(0, total, BATCH_SIZE):
        batch = documents[i:i+BATCH_SIZE]
        batch_texts = [d["text"] for d in batch]
        
        for j, doc in enumerate(batch):
            try:
                emb = get_embedding(doc["text"])
                all_embeddings.append(emb)
                all_ids.append(doc["id"])
                all_texts.append(doc["text"])
                
                count = len(all_embeddings)
                if count % 50 == 0 or count == total:
                    dim = len(emb)
                    print(f"    Progress: {count}/{total} (dim={dim})")
            except Exception as e:
                print(f"    SKIP {doc['id']}: {e}")

    if not all_embeddings:
        print("    ERROR: No embeddings generated!")
        return

    # 4. Build FAISS index
    print(f"\n[4] Building FAISS index...")
    
    import faiss
    dim = len(all_embeddings[0])
    print(f"    Dimension: {dim}")
    print(f"    Vectors: {len(all_embeddings)}")

    embeddings_np = np.array(all_embeddings, dtype=np.float32)
    # Normalize for cosine similarity (use Inner Product)
    faiss.normalize_L2(embeddings_np)

    if len(all_embeddings) > 100:
        nlist = min(100, len(all_embeddings) // 10)
        quantizer = faiss.IndexFlatIP(dim)
        index = faiss.IndexIVFFlat(quantizer, dim, nlist, faiss.METRIC_INNER_PRODUCT)
        index.train(embeddings_np)
        index.add(embeddings_np)
        index_type = "IVFFlat"
    else:
        index = faiss.IndexFlatIP(dim)
        index.add(embeddings_np)
        index_type = "FlatIP"

    print(f"    Index type: {index_type}")
    print(f"    Index size: {index.ntotal}")

    # 5. Save index
    print(f"\n[5] Saving index...")
    os.makedirs(VECTOR_DIR, exist_ok=True)
    
    index_file = os.path.join(VECTOR_DIR, "faiss.index")
    faiss.write_index(index, index_file)
    print(f"    Saved: {index_file}")

    # Save metadata
    meta_file = os.path.join(VECTOR_DIR, "metadata.json")
    with open(meta_file, "w", encoding="utf-8") as f:
        json.dump({
            "vector_dim": dim,
            "total_documents": len(all_embeddings),
            "embedding_model": EMBEDDING_MODEL,
            "index_type": index_type,
            "created_at": datetime.now().isoformat(),
            "sources": {
                "regulations": sum(1 for d in documents[:len(all_embeddings)] if d["source"] == "regulation"),
                "knowledge": sum(1 for d in documents[:len(all_embeddings)] if d["source"] == "knowledge"),
                "cases": sum(1 for d in documents[:len(all_embeddings)] if d["source"] == "case"),
                "knowledge_graph": sum(1 for d in documents[:len(all_embeddings)] if d["source"] == "knowledge_graph"),
            }
        }, f, indent=2)
    
    # Save ID mapping
    id_file = os.path.join(VECTOR_DIR, "id_map.json")
    with open(id_file, "w", encoding="utf-8") as f:
        json.dump({
            "ids": all_ids,
            "texts": all_texts
        }, f)

    # 6. Test search
    print(f"\n[6] Testing search...")
    test_emb = np.array([get_embedding("审计风险控制")], dtype=np.float32)
    faiss.normalize_L2(test_emb)
    
    if index_type == "IVFFlat":
        distances, indices = index.search(test_emb, 5)
    else:
        distances, indices = index.search(test_emb, 5)
    
    print(f"    Query: '审计风险控制'")
    for i in range(min(5, len(indices[0]))):
        idx = indices[0][i]
        if idx >= 0 and idx < len(all_ids):
            score = distances[0][i]
            text_preview = all_texts[idx][:80].replace('\n', ' ')
            print(f"    [{i+1}] score={score:.4f} id={all_ids[idx]}: {text_preview}...")

    # 7. Update ChromaDB too
    print(f"\n[7] Updating ChromaDB...")
    try:
        import chromadb
        chroma_client = chromadb.PersistentClient(path=str(PROJECT_ROOT / "vector_db" / "chroma"))
        
        # Delete old collection if exists
        try:
            chroma_client.delete_collection("audit_knowledge")
        except:
            pass
        
        collection = chroma_client.get_or_create_collection(
            name="audit_knowledge",
            metadata={"hnsw:space": "cosine"}
        )
        
        # Add in batches
        for i in range(0, len(all_ids), 100):
            batch_ids = all_ids[i:i+100]
            batch_embs = [all_embeddings[j] for j in range(i, min(i+100, len(all_ids)))]
            batch_docs = [all_texts[j] for j in range(i, min(i+100, len(all_texts)))]
            
            collection.add(
                ids=batch_ids,
                embeddings=batch_embs,
                documents=batch_docs
            )
        
        count = collection.count()
        print(f"    ChromaDB count: {count}")
    except ImportError:
        print("    ChromaDB not installed, skipping")
    except Exception as e:
        print(f"    ChromaDB error: {e}")

    print(f"\n{'=' * 60}")
    print(f"DONE! Indexed {len(all_embeddings)} documents (dim={dim})")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
