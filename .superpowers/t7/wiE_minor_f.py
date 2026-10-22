"""Task 7 修复轮 WI-E 的第二半：把 globalTeardown 的 env 回退分支**逼到真的走一遍**。

评审 Minor f 说的是 `global-teardown.ts` 那段回退：以前 `started` 硬写 true、`dir` 可能是空串，
于是"没起过服务"的状态会被拿去判 rc，而空 dir 让第 4 步的 `if (state.dir)` 为假 —— 目录泄漏一路静默，
最后还打印"拆场干净"。这条分支今天不可达（setup/teardown 同进程），但**写了就该写对**。
不可达的分支没法靠"看代码"证明，所以这里用两条变异把它逼成可达并留红证：

  F1  把 `globalThis.__hushE2E ??` 换成 `undefined ??` ⇒ 只能走 env 回退那一支；
  F2  把 `dir: process.env.HUSH_E2E_SCRATCH ?? '',` 换成 `dir: '',` ⇒ dir 是空串。

期望（本轮改完的形状）：started 由 port-file 是否存在派生 ⇒ 判据仍然"认为起过服务"；
dir 为空 ⇒ 第 4 步必须 push 一条"目录泄漏"的问题 ⇒ 整跑 rc≠0，且**不再**打印"拆场干净"。
"""

import hashlib
import subprocess
import time
from pathlib import Path

ROOT = Path(r"D:/工作/audit")
FE = ROOT / "frontend"
TD = FE / "e2e" / "global-teardown.ts"
OUT = ROOT / ".superpowers" / "tmp" / "t7"

F1_OLD = "    globalThis.__hushE2E ??"
F1_NEW = "    (undefined as HushE2EState | undefined) ??"
F2_OLD = "          dir: process.env.HUSH_E2E_SCRATCH ?? '',"
F2_NEW = "          dir: '',"


def netstat_8000() -> list[str]:
    out = subprocess.run(["netstat", "-ano"], capture_output=True).stdout.decode("cp936", errors="replace")
    return [ln.strip() for ln in out.splitlines() if ":8000 " in ln and "LISTENING" in ln]


def main() -> int:
    original = TD.read_bytes()
    before = hashlib.md5(original).hexdigest()
    text = original.decode("utf-8")
    nl = "\r\n" if "\r\n" in text else "\n"
    for old in (F1_OLD, F2_OLD):
        assert text.count(old) == 1, f"锚点命中 {text.count(old)} 次：{old!r}"
    text = text.replace(F1_OLD, F1_NEW, 1).replace(F2_OLD, F2_NEW, 1)
    TD.write_bytes(text.encode("utf-8"))
    print("[F] 两条变异已施加（globalThis 换成 undefined + dir 强制空串）")
    try:
        proc = subprocess.run(
            ["npx.cmd", "playwright", "test", "e2e/tests/audit-journey.spec.ts", "--reporter=line"],
            cwd=str(FE), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600
        )
        body = proc.stdout + "\n---STDERR---\n" + proc.stderr
        rows = netstat_8000()
        body += "\n---PORT-HYGIENE---\n$ netstat :8000 LISTENING = " + str(rows or "（空）") + "\n"
        (OUT / "wiE_minor_f_playwright.log").write_text(body, encoding="utf-8", newline="\n")
        print(f"[F] rc={proc.returncode}")
        for ln in body.splitlines():
            if any(k in ln for k in ("拆场", "scratch", "passed", "failed", "泄漏", "拿不到 child")):
                print("    " + ln.strip()[:170])
        # "拆场干净"这一串也会作为**源码引用行**出现在失败上下文里（`120 |   console.log(...)`），
        # 所以只认"真的被打印出来的那一行"：行首要就是 `[hush] 拆场干净`。
        printed_clean = [ln for ln in body.splitlines() if ln.strip().startswith("[hush] 拆场干净")]
        verdict = {
            "整跑必须 rc≠0（目录泄漏不再静默）": proc.returncode != 0,
            "问题里点名 scratch 目录拿不到": "拿不到 globalSetup 建的 scratch 目录" in body,
            "说了是泄漏而不是装作干净": "不装作拆干净了" in body,
            "没有真的打印过『[hush] 拆场干净』那一行": not printed_clean,
            "测试体自己仍然是绿的（红来自拆场，不来自旅程）": "1 passed" in body,
            "回退分支确实走到了（打印了拿不到 child）": "拿不到 child" in body,
        }
        for k, v in verdict.items():
            print(f"  [{'OK ' if v else '不OK'}] {k}")
        return 0 if all(verdict.values()) and proc.returncode != 0 else 1
    finally:
        TD.write_bytes(original)
        after = hashlib.md5(TD.read_bytes()).hexdigest()
        assert after == before, f"还原失败 {before} -> {after}"
        print(f"[F 还原 md5={before} OK]")
        time.sleep(1.0)
        rows = netstat_8000()
        if rows:
            # 这一遍故意把 setup 与 teardown 的状态链拆断了，stdin 没人关 ⇒ 执行器会一直常驻。
            # 收它按现场量到的 PID（node 退出后它的 stdin 句柄就断了，多半自己就拆；这里只是兜底）。
            pid = rows[0].split()[-1]
            out = subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True)
            print(f"[F 兜底] 还在听 → taskkill /F /PID {pid} -> "
                  f"{out.stdout.decode('cp936', errors='replace').strip()[:100]}")
            time.sleep(1.5)
        print(f"[F] 收尾 netstat :8000 = {netstat_8000() or '（空）'}")


if __name__ == "__main__":
    raise SystemExit(main())
