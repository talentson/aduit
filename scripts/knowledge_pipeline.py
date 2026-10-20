"""
Knowledge Base Import & Vectorization Pipeline
一键导入知识文档 -> 向量化 -> 加入检索库
"""

import hashlib
import json
import os
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(str(PROJECT_ROOT))

EMBED_MODEL = "qwen3-embedding:latest"
OLLAMA_URL = "http://localhost:11434/api/embeddings"
DB_PATH = str(PROJECT_ROOT / "audit_system.db")
VECTOR_DIR = str(PROJECT_ROOT / "data" / "vector_index")
KNOWLEDGE_BASE_DIR = PROJECT_ROOT / "knowledge_base"


class KnowledgePipeline:
    """知识库导入流水线"""

    def __init__(self):
        self.supported_ext = ['.txt', '.md', '.json', '.csv']
        self.batch_size = 5

    def scan_folder(self, folder: str) -> list[dict]:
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

    def import_to_db(self, docs: list[dict], category: str = 'imported') -> int:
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

    def vectorize(self, docs: list[dict]) -> int:
        """向量化并添加到索引"""
        import faiss
        import requests

        # Load existing
        index_file = os.path.join(VECTOR_DIR, 'faiss.index')
        id_map_file = os.path.join(VECTOR_DIR, 'id_map.json')

        index = faiss.read_index(index_file)
        with open(id_map_file, encoding='utf-8') as f:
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

        for _i, doc in enumerate(new_docs):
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

    def import_folder(self, folder: str, category: str = 'imported') -> dict:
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

    def _format_case_content(self, case: dict) -> str:
        parts = [
            f"案例名称：{case.get('case_name', '')}",
            f"案例类型：{case.get('case_type', '')}",
            f"审计对象：{case.get('audit_target', '')}",
            f"审计期间：{case.get('audit_period', '')}",
        ]
        issues = case.get('issues', [])
        if issues:
            parts.append("发现问题：")
            for issue in issues:
                parts.append(f"  - {issue.get('description', '')}（严重程度：{issue.get('severity', '')}）")
        methods = case.get('methods', [])
        if methods:
            parts.append(f"审计方法：{'、'.join(methods)}")
        regulations = case.get('regulations', [])
        if regulations:
            parts.append(f"涉及法规：{'、'.join(regulations)}")
        lessons = case.get('lessons', '')
        if lessons:
            parts.append(f"经验教训：{lessons}")
        tags = case.get('tags', [])
        if tags:
            parts.append(f"标签：{'、'.join(tags)}")
        return '\n'.join(parts)

    def _format_regulation_content(self, regulation: dict) -> str:
        parts = [
            f"法规名称：{regulation.get('regulation_name', '')}",
            f"法规类型：{regulation.get('regulation_type', '')}",
            f"发布机构：{regulation.get('promulgation_authority', '')}",
            f"发布日期：{regulation.get('promulgation_date', '')}",
            f"生效日期：{regulation.get('effective_date', '')}",
            f"状态：{regulation.get('status', '')}",
        ]
        articles = regulation.get('articles', [])
        if articles:
            parts.append("相关条款：")
            for article in articles:
                parts.append(f"  {article.get('number', '')} {article.get('content', '')}")
        tags = regulation.get('tags', [])
        if tags:
            parts.append(f"标签：{'、'.join(tags)}")
        return '\n'.join(parts)

    def _format_method_content(self, method: dict) -> str:
        parts = [
            f"方法名称：{method.get('method_name', '')}",
            f"方法类型：{method.get('method_type', '')}",
            f"描述：{method.get('description', '')}",
        ]
        steps = method.get('steps', [])
        if steps:
            parts.append("实施步骤：")
            for i, step in enumerate(steps, 1):
                parts.append(f"  {i}. {step}")
        scenarios = method.get('applicable_scenarios', [])
        if scenarios:
            parts.append(f"适用场景：{'、'.join(scenarios)}")
        advantages = method.get('advantages', '')
        if advantages:
            parts.append(f"优势：{advantages}")
        limitations = method.get('limitations', '')
        if limitations:
            parts.append(f"局限性：{limitations}")
        tags = method.get('tags', [])
        if tags:
            parts.append(f"标签：{'、'.join(tags)}")
        return '\n'.join(parts)

    def load_seed_data(self) -> list[dict]:
        docs = []

        json_files = {
            KNOWLEDGE_BASE_DIR / "cases" / "cases.json": ("case", self._format_case_content),
            KNOWLEDGE_BASE_DIR / "regulations" / "regulations.json": ("regulation", self._format_regulation_content),
            KNOWLEDGE_BASE_DIR / "methods" / "methods.json": ("method", self._format_method_content),
        }

        for filepath, (category, formatter) in json_files.items():
            if not filepath.exists():
                print(f"  Seed file not found: {filepath}")
                continue

            try:
                data = json.loads(filepath.read_text(encoding='utf-8'))
                print(f"  Loading {filepath.name}: {len(data)} entries")

                for key, item in data.items():
                    content = formatter(item)
                    doc_id = item.get('case_id') or item.get('regulation_id') or item.get('method_id') or key
                    title = item.get('case_name') or item.get('regulation_name') or item.get('method_name') or key
                    docs.append({
                        'id': doc_id,
                        'title': title,
                        'content': content,
                        'source': str(filepath),
                        'type': category,
                    })
            except Exception as e:
                print(f"  Error loading {filepath.name}: {e}")

        return docs

    def import_seed(self) -> dict:
        t0 = time.time()
        print(f"\n{'=' * 50}")
        print("Import Seed Data from knowledge_base/")
        print(f"{'=' * 50}")

        print("\n[1] Loading seed JSON files...")
        docs = self.load_seed_data()
        print(f"  Total seed documents: {len(docs)}")

        if not docs:
            return {'status': 'empty', 'docs': 0}

        print("\n[2] Importing to DB...")
        db_count = 0
        for doc in docs:
            cat = f"seed_{doc['type']}"
            count = self.import_to_db([doc], cat)
            db_count += count
        print(f"  Imported: {db_count}")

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
    parser.add_argument('folder', nargs='?', help='Folder to import')
    parser.add_argument('--category', default='imported', help='Category tag')
    parser.add_argument('--seed', action='store_true', help='Import seed data from knowledge_base/ JSON files')
    args = parser.parse_args()

    pipeline = KnowledgePipeline()

    if args.seed:
        result = pipeline.import_seed()
    elif args.folder:
        result = pipeline.import_folder(args.folder, args.category)
    else:
        parser.print_help()
        sys.exit(1)

    print(f"\nResult: {result}")
