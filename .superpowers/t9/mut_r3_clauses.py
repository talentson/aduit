"""R3 那四条"印了自己没量过的话"——修复之后，**把假话种回去必须红**。

形状照本仓既有变异：读字节 → 改 → 跑 pytest（只跑对应那一条用例）→ 写回 → 比 md5。
全程不碰 git（并发会话同树，`stash/checkout` 是禁忌）。跑法：
    .venv/Scripts/python.exe -X utf8 .superpowers/t9/mut_r3_clauses.py
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TARGET = REPO / "scripts" / "run_human_journey.py"
PY = str(REPO / ".venv" / "Scripts" / "python.exe")

#: (名字, 用例 -k, 现在这段真话, 种回去的假话)
MUTATIONS = [
    (
        "MY-1 404 又去认领『路径不在 openapi』那一族",
        "ui_gloss_names_only_the_status",
        "这一条是从活的 openapi 的 GET 集里挑出来的候选",
        "活的 openapi 里没有这一条路径",
    ),
    (
        "MY-2 缺口行又宣称前端用的方法（派生表根本没留方法）",
        "ui_gap_causes_are_separated",
        "（**前端到底按什么方法调它，本轮没量**：派生表只留路径不留方法，",
        "（前端就是按它调的，方法点对了就点得动，",
    ),
    (
        "MY-3 限流归因又印出没量过的计数",
        "a_429_names_the_limiter",
        "本轮没测过本趟发了多少次请求",
        "HUSH 自己这一趟的请求总数超过那个阈值",
    ),
    (
        "MY-4 崩溃行又说自己让台账红两次",
        "survives_a_crash_while_deriving",
        "台账会因『未登记』红一次",
        "让台账红两次（未登记 + 少产出）",
    ),
    (
        "MY-5 第三种状态码的解释被贴上限流归因（R3 M-2）",
        "ui_gloss_names_only_the_status",
        'f"HTTP {status} = 既不是 200 也不是 5xx 的另一个形状")',
        'f"HTTP {status} = 被限流闸挡在门外")',
    ),
]


def run_case(k: str) -> tuple[int, str]:
    proc = subprocess.run(
        [PY, "-X", "utf8", "-m", "pytest", "tests/test_human_journey_findings.py",
         "tests/test_hush_executor.py", "-k", k, "-q", "-p", "no:cacheprovider", "--no-header"],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900,
    )
    tail = [ln for ln in (proc.stdout + proc.stderr).splitlines() if " passed" in ln or " failed" in ln
            or "error" in ln.lower()]
    return proc.returncode, (tail[-1] if tail else "(没有判定行)")


def main() -> int:
    original = TARGET.read_bytes()
    original_md5 = hashlib.md5(original).hexdigest()
    rc_base, line_base = run_case("ui_gloss or ui_gap_causes or names_the_limiter or survives_a_crash")
    print(f"[基线] 四条用例一起跑 → rc={rc_base}  {line_base}")
    bad = 0
    for name, k, honest, lie in MUTATIONS:
        if honest.encode("utf-8") not in original:
            print(f"[跳过] {name}：靶子不在文件里（文案又变了？先改这本脚本）")
            bad += 1
            continue
        try:
            TARGET.write_bytes(original.replace(honest.encode("utf-8"), lie.encode("utf-8"), 1))
            rc, line = run_case(k)
        finally:
            TARGET.write_bytes(original)
        now_md5 = hashlib.md5(TARGET.read_bytes()).hexdigest()
        verdict = "红（判据确实守着）" if rc != 0 else "绿（**这条判据看不见这个回归**）"
        bad += rc == 0
        print(f"[{name}] rc={rc} → {verdict}  {line}")
        print(f"          还原后 md5 与原件一致 = {now_md5 == original_md5}")
    print(f"判定 = {'全部 ' + str(len(MUTATIONS)) + ' 条都守住了' if bad == 0 else f'{bad} 条没守住（共 {len(MUTATIONS)} 条）'}")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
