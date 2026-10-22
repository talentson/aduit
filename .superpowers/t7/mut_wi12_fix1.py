"""Task 7 WI-1/WI-2 变异台账 · 修复轮 1 重跑本（全量，不带 ONLY）。

与旧件 `.superpowers/tmp/t7/mut_wi12.py` 的差别只有三处，都是评审 I-5 要的那件事：

1. **M6 的锚点扩到结构性唯一**。旧锚点
   `errors="replace", timeout=20,\\n        )\\n    except (...):\\n        return None`
   靠"今天只命中一次"成立 —— 汇总那一遍（`mutation_ledger.log`）它就是**命中 2 次**，
   于是 M6 既没跑也没有还原校验，报告却写着"六条，全部见红 / 六条还原 md5 逐条一致"。
   现在锚点从 `["netstat", "-ano"]` 那一段起（整个 hush_server.py 里这个字面量**只有一处**，
   所以唯一性由结构保证，不由上下文巧合保证）。
2. **锚点歧义不再静默跳过**：旧脚本 hits != 1 时 `continue` 并把这一格记成 ANCHOR，
   末了 `return 0` —— 一本没跑全的台账照样"成功"。现在歧义 = 当场红（退出码非 0）。
3. 锚点按**被变异文件自己的换行符**装配（`app/api/audit.py` 是 CRLF 那一课的另一半：
   多行锚点在 CRLF 文件里按 \\n 匹配就是 0 次命中）。

命令：`.venv/Scripts/python.exe -X utf8 .superpowers/t7/mut_wi12_fix1.py`
期望：六格都是 `-> rc=1 ::` + `[还原] -> OK`，退出码 0。
"""

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:/工作/audit")
OUT = ROOT / ".superpowers" / "tmp" / "t7"
JH = "scripts/run_human_journey.py"
HS = "scripts/hush_server.py"

NETSTAT_ARGV = '            ["netstat", "-ano"], capture_output=True, text=True,'
M6_OLD = NETSTAT_ARGV + """
            encoding="utf-8", errors="replace", timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return None"""
M6_NEW = NETSTAT_ARGV + """
            encoding="utf-8", errors="replace", timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return []"""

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
    ("M6 端口量不到时当成『没人监听』（None 折成 []）", HS, M6_OLD, M6_NEW,
     "tests/test_hush_server.py::test_port_listener_pids_separates_free_from_unmeasurable"),
]

ONLY = sys.argv[1] if len(sys.argv) > 1 else ""
MUTATIONS = [m for m in MUTATIONS if not ONLY or m[0].startswith(ONLY)]


def md5(b: bytes) -> str:
    return hashlib.md5(b).hexdigest()


def fit(text: str, anchor: str) -> str:
    """按被装配文件自己的换行符装锚点（CRLF 文件里 \\n 锚点必然 0 命中）。"""
    return anchor.replace("\n", "\r\n" if "\r\n" in text else "\n")


def main() -> int:
    rows = []
    ambiguous = 0
    for label, rel, old, new, target in MUTATIONS:
        path = ROOT / rel
        original = path.read_bytes()
        before = md5(original)
        text = original.decode("utf-8")
        old_f, new_f = fit(text, old), fit(text, new)
        hits = text.count(old_f)
        if hits != 1:
            ambiguous += 1
            rows.append((label, f"锚点歧义：命中 {hits} 次 —— 这一格**没跑**", before, "ANCHOR"))
            continue
        path.write_bytes(text.replace(old_f, new_f, 1).encode("utf-8"))
        try:
            proc = subprocess.run(
                [str(ROOT / ".venv" / "Scripts" / "python.exe"), "-X", "utf8", "-m", "pytest",
                 target, "-q", "-p", "no:cacheprovider", "--no-header", "-x"],
                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
            tail = [ln for ln in proc.stdout.splitlines() if "passed" in ln or "failed" in ln or "error" in ln.lower()]
            verdict = (proc.stdout.splitlines() or [""])[-1] if not tail else " / ".join(tail[-2:])
            rows.append((label, f"rc={proc.returncode} :: {verdict}", before, "RUN"))
            (OUT / f"mut_{label.split()[0]}_fix1.log").write_text(
                proc.stdout + "\n---STDERR---\n" + proc.stderr, encoding="utf-8", newline="\n")
            # 变异必须真的见红：rc=0 的那一格等于"这条改坏了却没判据发现"，与没跑同罪
            if proc.returncode == 0:
                ambiguous += 1
        finally:
            path.write_bytes(original)
            after = md5(path.read_bytes())
            rows.append((label + " [还原]", "OK" if after == before else f"漂移！{after}", before, "RESTORE"))
    for label, verdict, _, kind in rows:
        if kind != "RESTORE":
            print(f"{label}\n    -> {verdict}")
        else:
            print(f"    {label} -> {verdict}")
    ran = [r for r in rows if r[3] == "RUN"]
    restored = [r for r in rows if r[3] == "RESTORE" and r[1] == "OK"]
    print(f"\n汇总：{len(MUTATIONS)} 格计划 / RUN={len(ran)} / 还原 OK={len(restored)} / "
          f"歧义或没见红={ambiguous}")
    if ambiguous or len(ran) != len(MUTATIONS) or len(restored) != len(MUTATIONS):
        print("判定：台账不完整 —— 有一格没跑（或跑了没红），这本不能当'六条全部见红'引用（评审 I-5）。")
        return 1
    print("判定：六格都是 RUN + 还原 OK，可以当台账引用。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
