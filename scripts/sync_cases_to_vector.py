#!/usr/bin/env python3
"""
增量同步新增案例到ChromaDB向量库
追加1620条案例的embedding到ChromaDB
"""
import sys, os, json, sqlite3, time
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "audit_system.db"
CHROMA_DIR = PROJECT_ROOT / "vector_db" / "chroma"

def main():
    print("=" * 60)
    print("增量同步案例 → ChromaDB向量库")
    print("=" * 60)
    
    import chromadb
    from chromadb.config import Settings
    
    # 初始化ChromaDB客户端
    client = chromadb.PersistentClient(
        path=str(CHROMA_DIR),
        settings=Settings(anonymized_telemetry=False)
    )
    
    # 获取或创建集合
    coll_name = "audit_cases"
    try:
        coll = client.get_or_create_collection(
            name=coll_name,
            metadata={"description": "审计案例向量库"}
        )
    except Exception as e:
        print(f"获取集合失败: {e}")
        return
    
    existing_count = coll.count()
    print(f"\nChromaDB集合: {coll_name}")
    print(f"当前向量数: {existing_count}")
    
    conn = sqlite3.connect(str(DB_PATH))
    
    # 获取所有案例（排除取证模板类）
    cases = conn.execute('''
        SELECT id, case_id, case_name, problem_desc, violation_type, 
               handling_result, related_regulation, source, category
        FROM cases
        WHERE violation_type != '审计取证'
        ORDER BY id
    ''').fetchall()
    
    print(f"Cases表总量: {len(cases)} 条")
    
    # 检查已索引的案例
    # ChromaDB的ID格式: "case_{db_id}"
    indexed_ids = set()
    if existing_count > 0:
        existing = coll.get(limit=existing_count)
        for vid in existing.get("ids", []):
            if vid.startswith("case_"):
                indexed_ids.add(vid)
    
    print(f"已索引案例: {len(indexed_ids)} 条")
    
    # 过滤新增
    new_cases = [c for c in cases if f"case_{c[0]}" not in indexed_ids]
    print(f"新增案例: {len(new_cases)} 条")
    
    if not new_cases:
        print("\n没有新增案例需要索引！")
        conn.close()
        return
    
    # 生成embedding
    print("\n正在生成embedding（使用qwen3-embedding Ollama）...")
    
    import requests
    import numpy as np
    
    api_url = "http://localhost:11434/api/embeddings"
    model = "qwen3-embedding:latest"
    
    vectors = []
    metadatas = []
    doc_ids = []
    
    for i, case in enumerate(new_cases):
        case_id_db, case_id_str, case_name, problem_desc, vtype, handling, regs, src, cat = case
        
        # 构造文本
        text = f"【{vtype}】{case_name}。{problem_desc}".strip()
        if regs:
            text += f" 关联法规：{regs}"
        
        doc_id = f"case_{case_id_db}"
        
        # 生成embedding
        try:
            resp = requests.post(
                api_url,
                json={"model": model, "prompt": text[:2000]},
                timeout=30
            )
            if resp.status_code == 200:
                emb = resp.json()["embedding"]
            else:
                print(f"  Embedding失败 case_{case_id_db}: HTTP {resp.status_code}")
                emb = [0.0] * 4096
        except Exception as ex:
            print(f"  Embedding失败 case_{case_id_db}: {ex}")
            emb = [0.0] * 4096
        
        vectors.append(emb)
        metadatas.append({
            "text": text[:1000],
            "case_id": case_id_str or f"case_{case_id_db}",
            "case_name": case_name or "",
            "violation_type": vtype or "",
            "handling_result": handling or "",
            "related_regulation": regs or "",
            "source": src or "",
            "category": cat or "",
            "db_id": str(case_id_db),
            "indexed_at": time.strftime("%Y-%m-%d %H:%M:%S")
        })
        doc_ids.append(doc_id)
        
        if (i + 1) % 20 == 0:
            print(f"  进度: {i+1}/{len(new_cases)}...")
    
    print(f"生成完成: {len(vectors)} 条向量")
    
    # 批量追加到ChromaDB
    print("\n追加到ChromaDB...")
    batch_size = 100
    added = 0
    
    for batch_start in range(0, len(vectors), batch_size):
        batch_end = min(batch_start + batch_size, len(vectors))
        
        try:
            coll.add(
                embeddings=vectors[batch_start:batch_end],
                documents=[m["text"] for m in metadatas[batch_start:batch_end]],
                metadatas=metadatas[batch_start:batch_end],
                ids=doc_ids[batch_start:batch_end]
            )
            added += batch_end - batch_start
            print(f"  追加: {batch_end}/{len(vectors)}...")
        except Exception as e:
            print(f"  批量追加失败: {e}")
    
    final_count = coll.count()
    
    print(f"\n✅ 同步完成！")
    print(f"   新增: {added} 条")
    print(f"   ChromaDB总量: {final_count} 条")
    
    # 保存同步报告
    report = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "collection": coll_name,
        "added": added,
        "total_before": existing_count,
        "total_after": final_count,
        "new_case_ids": [doc_ids[i] for i in range(min(5, len(doc_ids)))]
    }
    
    report_path = PROJECT_ROOT / "audit_data" / "case_expansion" / f"vector_sync_{time.strftime('%Y%m%d_%H%M%S')}.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with open(report_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"报告: {report_path}")
    
    conn.close()

if __name__ == "__main__":
    main()
