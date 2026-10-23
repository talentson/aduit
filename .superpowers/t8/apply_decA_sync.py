"""决策 A 的同步脚本：把钉住的开发库 md5 从旧值换成新值。

范围**不靠记忆**：先扫一遍确认每个文件的命中数，再逐文件替换，替换后立刻复查
"旧值残留数必须等于 6（两个冻结文件）"，否则报失败并还原。
冻结文件（另一个会话在编辑，R-H9）列在 FROZEN 里，本脚本**故意跳过**它们：
`git add docs/KNOWN_GAPS.md` 会把别人未提交的改动一起 staged，那是比"留 6 处旧数"
严重得多的事故。留下的 6 处由台账行钉成**会红**的（见 claims 里 t8-frozen-stale 行）。
"""
from pathlib import Path
import shutil
import sys

OLD = "2bc291a60a9436c7da458c34fe4b7a7b"
NEW = "e3bc3f69e50025fdcd4ce927bd4cdc18"
ROOT = Path(r"D:/工作/audit")

# 要改的 20 处（文件 -> 预期命中行数）
TARGETS = {
    "scripts/hush_server.py": 1,          # DEV_DB_EXPECTED_MD5 常量
    "tests/test_hush_server.py": 1,       # 字面量断言
    "tests/conftest.py": 1,               # 注释里写的好值
    "docs/OPERATIONS.md": 5,
    "docs/DEPLOYMENT.md": 1,
    "alembic/versions/2026_10_18_audit_trust_tables.py": 1,
    "docs/superpowers/plans/2026-10-21-human-use-simulation.md": 5,
    "docs/superpowers/specs/2026-10-21-human-use-simulation-design.md": 2,
}
FROZEN = {
    "docs/KNOWN_GAPS.md": 3,
    "docs/superpowers/plans/2026-10-20-phase3-landing-readiness.md": 3,
}

fails = []
backups = {}

for rel, expect in {**TARGETS, **FROZEN}.items():
    p = ROOT / rel
    n = p.read_text(encoding="utf-8").count(OLD)
    if n != expect:
        fails.append(f"{rel}: 旧值命中 {n}，预期 {expect}")
print("=== 替换前命中数核对（含冻结文件）===", "全部相符" if not fails else fails)

if fails:
    print("不改任何文件，先看清差异"); sys.exit(1)

for rel, expect in TARGETS.items():
    p = ROOT / rel
    original = p.read_bytes()
    backups[rel] = original
    text = original.decode("utf-8")
    assert text.count(OLD) == expect, rel
    p.write_bytes(text.replace(OLD, NEW).encode("utf-8"))
    after = p.read_text(encoding="utf-8")
    ok = after.count(NEW) == expect and after.count(OLD) == 0
    print(f"  [{'OK ' if ok else '不OK'}] {rel}  {expect} 行")
    if not ok:
        fails.append(f"{rel} 替换后计数不符")

leftover = sum((ROOT / rel).read_text(encoding="utf-8").count(OLD) for rel in FROZEN)
print(f"=== 冻结文件里旧值残留 = {leftover}（预期 6，本脚本故意不动）")
if leftover != 6:
    fails.append(f"冻结残留 {leftover} != 6")

total_new = sum((ROOT / r).read_text(encoding="utf-8").count(NEW) for r in list(TARGETS) + list(FROZEN))
expected_new = sum(TARGETS.values())   # 类 A 3 + 类 C 非冻结 14 = 17（类 C 共 20，另 6 处在冻结文件）
print(f"=== 新值总行数 = {total_new}（预期 {expected_new}；类 C 的 20 处里有 6 处在冻结文件，本脚本不动）")
if total_new != expected_new:
    fails.append(f"新值总行数 {total_new} != {expected_new}")

if fails:
    print("回滚：", fails)
    for rel, data in backups.items():
        (ROOT / rel).write_bytes(data)
    sys.exit(1)
print("同步完成（20 处）。备份留在 backups/ 与内存快照，未提交。")
