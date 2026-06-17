#!/usr/bin/env python3
"""Round 15 — 归档清理脚本。

把 scripts/archived/ 下被替代的旧脚本标记为 deprecated,
生成 ARCHIVE_NOTES.md 说明每个脚本的替代者。

仅做软删除(添加 .deprecated 标记),不物理删除文件。
"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
ARCHIVE_DIR = PROJECT_ROOT / "scripts" / "archived"
NOTES_FILE = ARCHIVE_DIR / "ARCHIVE_NOTES.md"

# 已知被替代的脚本及替代方案
REPLACEMENTS: dict[str, str] = {
    "cleanup_final.py": "已被 e2e_smoke_test.py 替代",
    "final_cleanup.py": "已被 e2e_smoke_test.py 替代",
    "final_merge.py": "已被 services/knowledge/ 下的新检索替代",
    "fix_all_flows.py": "已被 app/api/* 的修复 round 替代",
    "fix_flow.py": "已被 app/api/* 的修复 round 替代",
    "fix_flow_all.py": "已被 app/api/* 的修复 round 替代",
    "import_batch3.py": "已被 scripts/import_knowledge_batch.py 替代",
    "import_batch4.py": "已被 scripts/import_knowledge_batch.py 替代",
    "merge_indexes.py": "已被 app/services/knowledge/incremental.py 替代",
    "prep_rebuild.py": "已被 pyproject.toml 的 console_scripts 替代",
    "quick_verify.py": "已被 pytest tests/ 替代",
    "rebuild_fast.py": "已被 alembic upgrade head 替代",
    "sync_cases_v2.py": "已被 scripts/import_knowledge_batch.py 替代",
    "sync_to_faiss.py": "已被 app/services/knowledge/incremental.py 替代",
}


def main() -> int:
    if not ARCHIVE_DIR.exists():
        print(f"❌ {ARCHIVE_DIR} 不存在")
        return 1

    deprecated_count = 0
    lines: list[str] = [
        f"# Archived Scripts - 归档说明",
        f"",
        f"> 生成时间: {datetime.now().isoformat()}",
        f"> 总数: {len(REPLACEMENTS)} 个脚本被标记为 deprecated",
        f"",
        f"## 替代对照表",
        f"",
        f"| 旧脚本 | 替代方案 |",
        f"| --- | --- |",
    ]

    for filename, replacement in REPLACEMENTS.items():
        script = ARCHIVE_DIR / filename
        if not script.exists():
            print(f"[SKIP] 跳过(不存在): {filename}")
            continue

        # 标记为 deprecated
        try:
            current_text = script.read_text(encoding="utf-8")
            if "# DEPRECATED:" not in current_text[:200]:
                new_text = (
                    f'# DEPRECATED: 已归档,使用方案:{replacement}\n'
                    f'# 生成于: {datetime.now().isoformat()}\n\n'
                    + current_text
                )
                script.write_text(new_text, encoding="utf-8")
                deprecated_count += 1
                print(f"  [OK] 标记 deprecated: {filename}")
        except Exception as e:
            print(f"  [FAIL] {filename}: {e}")

        lines.append(f"| `{filename}` | {replacement} |")

    # 写说明文件
    lines.append("")
    lines.append("## 恢复方法")
    lines.append("")
    lines.append("如需恢复某个脚本,删除首行 `# DEPRECATED:` 注释即可。")
    lines.append("")
    lines.append("## 清理方法")
    lines.append("")
    lines.append("确认不再需要后,可执行 `rm scripts/archived/*.deprecated.py` 物理删除。")
    lines.append("")

    NOTES_FILE.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n[OK] 标记 {deprecated_count} 个脚本为 deprecated")
    print(f"[DOC] 说明: {NOTES_FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
