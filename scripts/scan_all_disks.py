"""扫描所有磁盘上的审计相关文档。"""
import os
import sys
from collections import defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

SCAN_ROOTS = [
    Path(r"E:\audit\资源收集"),
    Path(r"E:\电子书库"),
    Path(r"E:\小二工作区"),
    Path(r"E:\txt"),
    Path(r"E:\审计报告"),
    Path(r"E:\个人知识库"),
    Path(r"C:\Users\talen\Documents"),
    Path(r"C:\Users\talen\Desktop"),
    Path(r"C:\Users\talen\Downloads"),
]

AUDIT_KEYWORDS = ["审计", "audit", "造价", "工程", "财务", "会计", "法规", "招投", "合同",
                  "内部审计", "国家审计", "社会审计", "审计署", "内审", "财金", "固定资产",
                  "投资", "预算", "决算", "结算", "签证", "变更", "索赔", "监理", "施工",
                  "建设项目", "基建", "竣工", "概算", "预算", "定额", "清单", "招投标",
                  "违规", "违纪", "定性", "处罚", "整改", "案例", "底稿", "取证", "证据"]

def is_probably_audit(path: Path, name: str) -> bool:
    name_lower = name.lower()
    p = str(path).lower()
    for kw in AUDIT_KEYWORDS:
        if kw.lower() in name_lower or kw.lower() in p:
            return True
    return False

def count_files(root: Path, exts=None, max_depth=6):
    if exts is None:
        exts = {".md", ".pdf", ".doc", ".docx", ".txt", ".wps", ".rtf"}
    stats = defaultdict(int)
    samples = defaultdict(list)
    if not root.exists():
        return stats, samples
    root_depth = len(root.parts)
    for dirpath, dirnames, filenames in os.walk(root):
        cur_depth = len(Path(dirpath).parts) - root_depth
        if cur_depth > max_depth:
            dirnames[:] = []
            continue
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in ("node_modules", "__pycache__", ".git", "$RECYCLE.BIN", "System Volume Information")]
        for fn in filenames:
            ext = Path(fn).suffix.lower()
            if ext in exts:
                stats[ext] += 1
                stats["__total__"] += 1
                if len(samples[ext]) < 5 and is_probably_audit(Path(dirpath), fn):
                    samples[ext].append(str(Path(dirpath) / fn))
    return stats, samples

total_all = defaultdict(int)
for root in SCAN_ROOTS:
    print(f"\n{'='*60}")
    print(f"扫描: {root}")
    try:
        stats, samples = count_files(root)
        if stats["__total__"] == 0:
            print("  (空目录或无法访问)")
            continue
        print(f"  总文档数: {stats['__total__']}")
        for ext in [".md", ".pdf", ".doc", ".docx", ".txt", ".wps", ".rtf"]:
            if stats.get(ext, 0) > 0:
                print(f"    {ext}: {stats[ext]}")
        print("  审计相关样例:")
        for _ext, paths in samples.items():
            for p in paths[:2]:
                print(f"    - {p}")
        for k, v in stats.items():
            if k != "__total__":
                total_all[k] += v
        total_all["__total__"] += stats["__total__"]
    except Exception as e:
        print(f"  扫描出错: {e}")

print(f"\n{'='*60}")
print("所有扫描路径汇总:")
print(f"  总文档数: {total_all['__total__']}")
for ext in [".md", ".pdf", ".doc", ".docx", ".txt", ".wps", ".rtf"]:
    if total_all.get(ext, 0) > 0:
        print(f"    {ext}: {total_all[ext]}")
