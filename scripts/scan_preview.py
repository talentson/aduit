"""纯扫描预览：不加载DB/模型，只统计所有磁盘上的审计文档。"""
import hashlib
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path(__file__).parent.parent))

SCAN_ROOTS = [
    Path(r"E:\audit\资源收集"),
    Path(r"E:\电子书库"),
    Path(r"E:\小二工作区"),
    Path(r"E:\审计报告"),
    Path(r"E:\个人知识库"),
    Path(r"C:\Users\talen\Desktop"),
    Path(r"C:\Users\talen\Documents\audit_system"),
    Path(r"C:\Users\talen\Downloads\AuditWen-main"),
]
SKIP_DIRS = {"node_modules","__pycache__",".git",".venv","venv","env","$RECYCLE.BIN",
             "System Volume Information",".idea",".vscode",".pytest_cache",".mypy_cache",
             ".ruff_cache","dist","build",".trae",".arts",".sisyphus",".codeartsdoer",
             ".lingma","chroma","faiss_index","vector_db","rerank_db","logs","backups",
             "uploads","output","outputs","temp","test_data","test_reports",
             "e2e_test_screenshots","migrations","alembic",".github",".devcontainer",
             ".planning","worktrees",".worktrees",".claude"}
EXTS = {".md", ".txt", ".pdf", ".docx"}

DIR_HINTS = ("审计","audit","法规","造价","工程","财务","会计","招投","内审","案例",
             "底稿","取证","报告","PPP","投资","预算","决算","ebook","电子书",
             "工作区","知识库","资源","培训","项目","Desktop","Documents")

def is_skip_dir(d: str) -> bool:
    if d.startswith("."):
        return True
    return d in SKIP_DIRS

def quick_content_check(path: Path, ext: str) -> tuple[bool, str]:
    """快速读取前2KB判断是否是有效审计文档。返回 (is_valid, sample)"""
    try:
        if ext in (".md", ".txt"):
            for enc in ("utf-8", "gbk", "gb18030"):
                try:
                    with open(path, encoding=enc, errors="ignore") as f:
                        sample = f.read(3000)
                    break
                except Exception:
                    sample = ""
            if not sample:
                return False, ""
            chinese = len(re.findall(r"[\u4e00-\u9fff]", sample))
            if chinese < 30:
                return False, sample
            bad = ("转换失败","此文件无法自动解析","Package not found","文件是空的")
            if any(b in sample for b in bad):
                return False, sample
            return True, sample
        elif ext == ".docx":
            try:
                from docx import Document
                doc = Document(str(path))
                parts = [p.text for p in doc.paragraphs[:30] if p.text.strip()]
                sample = "\n".join(parts)[:1500]
            except Exception:
                return False, ""
            chinese = len(re.findall(r"[\u4e00-\u9fff]", sample))
            return chinese >= 30, sample
        elif ext == ".pdf":
            text = ""
            try:
                import pdfplumber
                with pdfplumber.open(str(path)) as pdf:
                    for page in pdf.pages[:5]:
                        t = page.extract_text() or ""
                        text += t
                        if len(text) > 1500:
                            break
            except Exception:
                pass
            if not text:
                try:
                    import fitz
                    doc = fitz.open(str(path))
                    for page in doc[:5]:
                        text += page.get_text()
                        if len(text) > 1500:
                            break
                    doc.close()
                except Exception:
                    pass
            chinese = len(re.findall(r"[\u4e00-\u9fff]", text))
            return chinese >= 50, text[:1500]
    except Exception:
        return False, ""
    return False, ""

def classify(name: str, path_str: str, sample: str) -> str:
    text = (name + " " + sample[:800]).lower()
    scores = {"regulation":0,"method":0,"case":0,"issue":0,"general":0}
    KW = {
        "regulation": ["法","条例","规定","办法","准则","规则","细则","规范","法规","规章","制度","标准","通知","规程","司法解释"],
        "method": ["方法","指南","手册","流程","方案","实务","操作","培训","教材","试题","思路","要点","指引"],
        "case": ["案例","实例","审计报告","整改情况","预算执行","财政收支","ppp项目","工程审计","绩效审计","经责审计","经济责任"],
        "issue": ["问题","违规","违纪","定性","处罚","风险","漏洞","整改","问题清单","常见问题","取证单"],
    }
    for cat, kws in KW.items():
        for kw in kws:
            if kw in text:
                scores[cat] += 2 if kw in name.lower() else 1
    if re.search(r"第[一二三四五六七八九十百]+[条章节编]", sample[:1000]):
        scores["regulation"] += 4
    if any(w in sample[:500] for w in ("罚款","处罚","处分","责令")):
        scores["regulation"] += 2
    if any(w in path_str.lower() for w in ("审计报告",)):
        scores["case"] += 5
    if "取证" in path_str:
        scores["issue"] += 4
    best = max(scores, key=scores.get)
    return best if scores[best] > 1 else "general"

all_valid = []
per_root = defaultdict(lambda: defaultdict(int))
per_root_valid = defaultdict(int)
per_cat = defaultdict(int)
errors = 0

for root in SCAN_ROOTS:
    if not root.exists():
        print(f"[SKIP] 不存在: {root}")
        continue
    print(f"\n扫描: {root}")
    count = 0
    for dirpath, dirnames, filenames in os.walk(root):
        depth = len(Path(dirpath).relative_to(root).parts)
        if depth > 8:
            dirnames[:] = []
            continue
        dirnames[:] = [d for d in dirnames if not is_skip_dir(d)]
        for fn in filenames:
            ext = Path(fn).suffix.lower()
            if ext not in EXTS:
                continue
            count += 1
            p = Path(dirpath) / fn
            per_root[str(root)][ext] += 1
            ok, sample = quick_content_check(p, ext)
            if ok:
                cat = classify(p.stem, str(p), sample)
                all_valid.append((p, ext, cat, sample[:200]))
                per_root_valid[str(root)] += 1
                per_cat[cat] += 1
            if count % 500 == 0:
                print(f"  ...已扫描{count}, 有效{len(all_valid)}")

print("\n" + "="*70)
print("全磁盘扫描结果汇总")
print("="*70)
for root in SCAN_ROOTS:
    rs = str(root)
    if rs in per_root:
        total = sum(per_root[rs].values())
        print(f"\n{rs}")
        print(f"  扫描文件: {total}, 有效审计文档: {per_root_valid[rs]}")
        for ext in (".md",".txt",".pdf",".docx"):
            if per_root[rs].get(ext,0)>0:
                print(f"    {ext}: {per_root[rs][ext]}")

print(f"\n{'='*70}")
print(f"总有效审计文档: {len(all_valid)}")
print("分类统计:")
for cat in ("regulation","method","case","issue","general"):
    cn = {"regulation":"审计法规","method":"审计方法","case":"审计案例","issue":"审计问题","general":"通用知识"}[cat]
    print(f"  {cn}: {per_cat[cat]}")

print("\n各类样例（前5个）:")
by_cat = defaultdict(list)
for p, ext, cat, _sample in all_valid:
    by_cat[cat].append((p, ext))
for cat in ("regulation","method","case","issue","general"):
    cn = {"regulation":"审计法规","method":"审计方法","case":"审计案例","issue":"审计问题","general":"通用知识"}[cat]
    print(f"\n[{cn}]")
    for p, ext in by_cat[cat][:5]:
        print(f"  [{ext[1:]}] {p}")
