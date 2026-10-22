#!/usr/bin/env python3
"""Task 8 WI-2 的变异驱动：`.env.example` 那三条 F-9 家族判据各配一颗牙。

姿势同本仓既有口径：读字节 → 打变异（**整行**锚点必须唯一）→ 跑判据 → 写回原字节 → 比 md5。
按整行而不是按子串：`WORKERS=4` 是 `# WORKERS=1` 的一部分形状、`DEFAULT_ADMIN_PASSWORD=`
又同时出现在生效行与注释行里，按子串替换会打出"改了别处"的假变异
（R-H47 那条反斜杠警告是同一族病：变异没落在你以为的位置上，红/绿都不算证据）。
"""
from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

REPO = Path(r"D:/工作/audit")
ENV = REPO / ".env.example"
OUT = REPO / ".superpowers" / "tmp" / "t8"

BOOT = "test_f9_env_example_boots_a_settings_when_copied_verbatim"
WORKERS = "test_f9_env_example_does_not_advertise_a_rejected_workers_value"
CRED = "test_f9_env_example_never_carries_an_active_credential_line"
SELECT = "f9_env_example"

SECRET_OLD = "SECRET_KEY=CHANGE_ME_generate_with__python_-c__import_secrets_print_secrets_token_urlsafe_43"
SECRET_NEW = "SECRET_KEY=MUTATION-NOT-A-REAL-KEY-0123456789abcdefGHIJKLMNOP"

MUTATIONS = [
    ("MUT-7 WORKERS 取消注释并写成 4（C 段点名的那条变异）", "# WORKERS=1", "WORKERS=4", {WORKERS}),
    ("MUT-8 ENV 改回 production（本 WI 修复的反向）", "ENV=development", "ENV=production", {BOOT}),
    ("MUT-9 摘掉 # DEFAULT_ADMIN_PASSWORD= 那行注释态模板", "# DEFAULT_ADMIN_PASSWORD=", None, {CRED}),
    ("MUT-10 把口令写成**生效行**（最省事的\"让 bootability 变绿\"修法）",
     "# DEFAULT_ADMIN_PASSWORD=", "DEFAULT_ADMIN_PASSWORD=Auditor-Looks-Real-2026", {CRED}),
    ("MUT-11 SECRET_KEY 换成一个\"能用\"的强值（凭证面的另一半）", SECRET_OLD, SECRET_NEW, {CRED}),
    ("MUT-12 摘掉 # EMBEDDING_PROVIDER=hash 那行注释态模板", "# EMBEDDING_PROVIDER=hash", None, {CRED}),
]


def apply_line_mutation(text: str, anchor: str, new_line: str | None) -> tuple[str | None, int]:
    lines = text.split("\n")
    idxs = [i for i, ln in enumerate(lines) if ln.strip() == anchor.strip()]
    if len(idxs) != 1:
        return None, len(idxs)
    if new_line is None:
        del lines[idxs[0]]
    else:
        lines[idxs[0]] = new_line
    return "\n".join(lines), 1


def run_suite(tag: str) -> set[str]:
    out = OUT / f"mut_{tag}.txt"
    proc = subprocess.run(
        [str(REPO / ".venv" / "Scripts" / "python.exe"), "-X", "utf8", "-m", "pytest",
         "tests/test_human_journey_findings.py", "-q", "-p", "no:cacheprovider", "-k", SELECT],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    out.write_text(f"$ pytest -k {SELECT}\nexit_code={proc.returncode}\n\n{proc.stdout}\n{proc.stderr}",
                   encoding="utf-8", newline="\n")
    return {line.split("::", 1)[1].split(" ")[0] for line in proc.stdout.splitlines()
            if line.startswith("FAILED ")}


def main() -> int:
    original = ENV.read_bytes()
    text = original.decode("utf-8")
    rc_all = 0
    rows: list[str] = []
    for index, (name, anchor, new_line, expected) in enumerate(MUTATIONS, start=7):
        mutated, hits = apply_line_mutation(text, anchor, new_line)
        if mutated is None:
            rows.append(f"{name}: 整行锚点命中 {hits} 次（要求恰好 1 次）⇒ 未验证")
            rc_all = 1
            continue
        if mutated == text:
            rows.append(f"{name}: 替换没有改变任何字节（**空变异**）⇒ 未验证")
            rc_all = 1
            continue
        ENV.write_bytes(mutated.encode("utf-8"))
        try:
            failed = run_suite(str(index))
        finally:
            ENV.write_bytes(original)
        restored = hashlib.md5(ENV.read_bytes()).hexdigest() == hashlib.md5(original).hexdigest()
        ok = expected <= failed and restored
        if not ok:
            rc_all = 1
        rows.append(
            f"{name}\n  期望红: {sorted(expected)}\n  实测红({len(failed)}): {sorted(failed)}\n"
            f"  还原: {'md5 一致' if restored else '!!! md5 不一致 !!!'}\n"
            f"  判定: {'RED-AS-EXPECTED' if ok else 'NOT-RED'}")
    summary = "\n".join(rows)
    (OUT / "mut_wi2_summary.txt").write_text(summary, encoding="utf-8", newline="\n")
    print(summary)
    print(f"\ndriver_exit={rc_all}")
    return rc_all


if __name__ == "__main__":
    raise SystemExit(main())
