"""
Knowledge Base Import & Vectorization Pipeline
一键导入知识文档 -> 向量化 -> 加入检索库
"""

import os, sys, json, sqlite3, time, hashlib
import numpy as np
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(str(PROJECT_ROOT))

EMBED_MODEL = "qwen3-embedding:latest"
OLLAMA_URL = "http://localhost:11434/api/embeddings"
DB_PATH = str(PROJECT_ROOT / "audit_system.db")
VECTOR_DIR = str(PROJECT_ROOT / "data" / "vector_index")


class KnowledgePipeline:
    """知识库导入流水线"""

    def __init__(self):
        self.supported_ext = ['.txt', '.md', '.json', '.csv']
        self.batch_size = 5

    def scan_folder(self, folder: str) -> List[Dict]:
        """扫描文件夹"""
        docs = []
        folder = Path(folder)
        if not folder.exists():
            return docs

        for ext in self.supported_ext:
            for fp in folder.rglob(f'*{ext}'):
                try:
                    content = fp.read_text(encoding='utf-8', errors='replace')
                    docs.append({
                        'id': f"doc_{hashlib.md5(str(fp).encode()).hexdigest()[:12]}",
                        'title': fp.stem,
                        'content': content[:2000],
                        'source': str(fp),
                        'type': 'document'
                    })
                except Exception as e:
                    print(f"  Skip {fp.name}: {e}")
        return docs

    def import_to_db(self, docs: List[Dict], category: str = 'imported') -> int:
        """导入到数据库"""
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        count = 0

        for doc in docs:
            try:
                c.execute('''
                    INSERT OR REPLACE INTO knowledge_items 
                    (knowledge_id, title, content, category, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (doc['id'], doc['title'], doc['content'][:4000], category,
                      datetime.now().isoformat(), datetime.now().isoformat()))
                count += 1
            except Exception as e:
                print(f"  DB error: {e}")

        conn.commit()
        conn.close()
        return count

    def vectorize(self, docs: List[Dict]) -> int:
        """向量化并添加到索引"""
        import faiss
        import requests

        # Load existing
        index_file = os.path.join(VECTOR_DIR, 'faiss.index')
        id_map_file = os.path.join(VECTOR_DIR, 'id_map.json')

        index = faiss.read_index(index_file)
        with open(id_map_file, 'r', encoding='utf-8') as f:
            id_map = json.load(f)

        existing_ids = set(id_map.get('ids', []))
        new_docs = [d for d in docs if d['id'] not in existing_ids]

        if not new_docs:
            print("  No new docs to vectorize")
            return 0

        print(f"  Vectorizing {len(new_docs)} docs...")
        new_embs = []
        new_ids = []
        new_texts = []

        for i, doc in enumerate(new_docs):
            try:
                r = requests.post(OLLAMA_URL, 
                    json={'model': EMBED_MODEL, 'prompt': doc['content'][:500]}, 
                    timeout=30)
                if r.status_code == 200:
                    new_embs.append(r.json()['embedding'])
                    new_ids.append(doc['id'])
                    new_texts.append(doc['content'][:300])
                    if len(new_embs) % 10 == 0:
                        print(f"    {len(new_embs)}/{len(new_docs)}")
            except Exception as e:
                print(f"    Error: {e}")

        if new_embs:
            new_np = np.array(new_embs, dtype=np.float32)
            faiss.normalize_L2(new_np)
            index.add(new_np)

            faiss.write_index(index, index_file)
            id_map['ids'].extend(new_ids)
            id_map['texts'].extend(new_texts)
            with open(id_map_file, 'w', encoding='utf-8') as f:
                json.dump(id_map, f)

        return len(new_embs)

    def import_folder(self, folder: str, category: str = 'imported') -> Dict:
        """完整导入流程"""
        t0 = time.time()
        print(f"\n{'=' * 50}")
        print(f"Import: {folder}")
        print(f"{'=' * 50}")

        # Scan
        print("\n[1] Scanning...")
        docs = self.scan_folder(folder)
        print(f"  Found: {len(docs)} documents")

        if not docs:
            return {'status': 'empty', 'docs': 0}

        # Import to DB
        print("\n[2] Importing to DB...")
        db_count = self.import_to_db(docs, category)
        print(f"  Imported: {db_count}")

        # Vectorize
        print("\n[3] Vectorizing...")
        vec_count = self.vectorize(docs)
        print(f"  Vectorized: {vec_count}")

        elapsed = time.time() - t0
        print(f"\n{'=' * 50}")
        print(f"Done in {elapsed:.1f}s")
        print(f"{'=' * 50}")

        return {'status': 'success', 'docs': db_count, 'vectors': vec_count}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('folder', help='Folder to import')
    parser.add_argument('--category', default='imported', help='Category tag')
    args = parser.parse_args()

    pipeline = KnowledgePipeline()
    result = pipeline.import_folder(args.folder, args.category)
    print(f"\nResult: {result}")
