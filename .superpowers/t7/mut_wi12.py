"""Task 7 WI-1/WI-2 变异台账（旧的那一本；修复轮 2 起**入仓**，判据与断言一字未改）。

原标题写"不入仓"，而 `f705b67` 把新的 `mut_wi12_fix1.py` 落进 `.superpowers/t7/` 的理由是
"清一次 tmp 就把台账能力一起清掉" —— 同一把尺子量下来，旧这本也该在仓里（复审 N-3：那本新的进了、
旧的与 I-1/I-2/I-4 那几本没进）。改的只有这一句标题与下面那两行说明，MUTATIONS 表与判定逻辑没动。
OUT 仍指 tmp/t7：那是**日志落点**，不是证据件入口；挪它会把报告与台账现在指向的位置一起挪走
（结论见 task-7-review-fix1-report.md 的 WI-H 一节）。

形状照 .superpowers/tmp/mut_task6_f6.py：读字节 → 定点改坏 → 跑覆盖用例 → 还原 → 比 md5。
"""
import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:/工作/audit")
OUT = ROOT / ".superpowers" / "tmp" / "t7"
JH = "scripts/run_human_journey.py"
HS = "scripts/hush_server.py"

MUTATIONS = [
    ("M1 摘掉 boot_checks 的占用检查（顺延就能藏过去）", JH,
     "    occupied = port_occupant(port)", "    occupied = \"\"",
     "tests/test_hush_executor.py::test_serve_only_refuses_an_occupied_port_without_writing_the_port_file"),
    ("M2 --port 给了却仍用 pick_free_port（打印 P、绑 Q）", JH,
     "                    port=(args.port if args.port is not None else hush_server.pick_free_port()),",
     "                    port=hush_server.pick_free_port(),",
     "tests/test_hush_executor.py::test_explicit_port_is_the_one_bound_and_the_one_written"),
    ("M3 port-file 写的不是真绑上的 base_url", JH,
     '        port_file.write_text(handle.base_url, encoding="utf-8", newline="\\n")',
     '        port_file.write_text("http://127.0.0.1:0", encoding="utf-8", newline="\\n")',
     "tests/test_hush_executor.py::test_explicit_port_is_the_one_bound_and_the_one_written"),
    ("M4 摘掉后代收割（只拆直接 child）", HS,
     "    if harvest_tree:\n        if tree is None:",
     "    if False:\n        if tree is None:",
     "tests/test_hush_server.py::test_shutdown_reaps_a_real_two_level_tree_and_leaves_the_port_free"),
    ("M5 摘掉拆完的端口复核（残留被吞成绿）", HS,
     "    while True:\n        holders = port_listener_pids(handle.port)",
     "    while False:\n        holders = port_listener_pids(handle.port)",
     "tests/test_hush_server.py::test_shutdown_is_loud_when_only_the_direct_child_was_reaped"),
    ("M6 端口量不到时当成『没人监听』（None 折成 []）", HS,
     'errors="replace", timeout=20,\n        )\n    except (OSError, subprocess.SubprocessError):\n        return None',
     'errors="replace", timeout=20,\n        )\n    except (OSError, subprocess.SubprocessError):\n        return []',
     "tests/test_hush_server.py::test_port_listener_pids_separates_free_from_unmeasurable"),
]

ONLY = sys.argv[1] if len(sys.argv) > 1 else ""
MUTATIONS = [m for m in MUTATIONS if not ONLY or m[0].startswith(ONLY)]


def md5(b: bytes) -> str:
    return hashlib.md5(b).hexdigest()


def main() -> int:
    rows = []
    for label, rel, old, new, target in MUTATIONS:
        path = ROOT / rel
        original = path.read_bytes()
        before = md5(original)
        text = original.decode("utf-8")
        hits = text.count(old)
        if hits != 1:
            rows.append((label, f"跳过：锚点命中 {hits} 次", before, "ANCHOR"))
            continue
        path.write_bytes(text.replace(old, new, 1).encode("utf-8"))
        try:
            proc = subprocess.run(
                [str(ROOT / ".venv" / "Scripts" / "python.exe"), "-X", "utf8", "-m", "pytest",
                 target, "-q", "-p", "no:cacheprovider", "--no-header", "-x"],
                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
            tail = [ln for ln in proc.stdout.splitlines() if "passed" in ln or "failed" in ln or "error" in ln.lower()]
            verdict = (proc.stdout.splitlines() or [""])[-1] if not tail else " / ".join(tail[-2:])
            rows.append((label, f"rc={proc.returncode} :: {verdict}", before, "RUN"))
            (OUT / f"mut_{label.split()[0]}.log").write_text(proc.stdout + "\n---STDERR---\n" + proc.stderr,
                                                            encoding="utf-8", newline="\n")
        finally:
            path.write_bytes(original)
            after = md5(path.read_bytes())
            rows.append((label + " [还原]", "OK" if after == before else f"漂移！{after}", before, "RESTORE"))
    for label, verdict, _, kind in rows:
        if kind != "RESTORE":
            print(f"{label}\n    -> {verdict}")
        else:
            print(f"    {label} -> {verdict}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
