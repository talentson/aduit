"""Task 7 WI-4 变异台账（Playwright 侧，一次性，不入仓）。

M7：把"点确定"改成"点取消"（= 项目根本没建）→ 列表那两条断言必须红。
M8：:8000 被**别人**（本脚本自己起的监听）占住 → globalSetup 必须响亮 throw 且带 PID，
     绝不起服务、绝不顺延（R-H25 的 Playwright 那一半"不静默"）。
每条都按 md5 核对还原。
"""
import hashlib
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r"D:/工作/audit")
FE = ROOT / "frontend"
SPEC = FE / "e2e" / "tests" / "audit-journey.spec.ts"
OUT = ROOT / ".superpowers" / "tmp" / "t7"


def run_playwright(name: str, env_extra=None):
    env = dict(**(env_extra or {}))
    proc = subprocess.run(
        ["npx.cmd", "playwright", "test", "e2e/tests/audit-journey.spec.ts", "--reporter=line"],
        cwd=str(FE), capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=600, env={**subprocess.os.environ, **env} if env else None,
    )
    (OUT / name).write_text(proc.stdout + "\n---STDERR---\n" + proc.stderr, encoding="utf-8", newline="\n")
    tail = [ln for ln in (proc.stdout + proc.stderr).splitlines() if ln.strip()][-6:]
    return proc.returncode, " || ".join(tail)


def mutate(path: Path, old: str, new: str, log: str):
    original = path.read_bytes()
    before = hashlib.md5(original).hexdigest()
    text = original.decode("utf-8")
    assert text.count(old) == 1, f"锚点命中 {text.count(old)} 次：{old[:40]}"
    path.write_bytes(text.replace(old, new, 1).encode("utf-8"))
    try:
        return run_playwright(log), before
    finally:
        path.write_bytes(original)
        assert hashlib.md5(path.read_bytes()).hexdigest() == before, "还原失败！"


def main() -> int:
    # ── M7：根本没建项目，列表断言必须红 ──
    (rc, tail), _ = mutate(
        SPEC,
        "await modal.getByRole('button', { name: /确\\s*定/ }).click()",
        "await modal.getByRole('button', { name: /取\\s*消/ }).click()",
        "mut_M7_playwright.log",
    )
    print(f"M7 点『取消』而不是『确定』（项目没建）-> rc={rc}\n    {tail}\n")

    # ── M7b：登录定位器换成注定抓空的 getByLabel（证明定位器是被量出来的，不是猜的）──
    (rc2, tail2), _ = mutate(
        SPEC,
        "await expect(page.getByPlaceholder('用户名')).toBeVisible()",
        "await expect(page.getByLabel('用户名')).toBeVisible()",
        "mut_M7b_playwright.log",
    )
    print(f"M7b 登录框改用 getByLabel（真 DOM 里没有 label）-> rc={rc2}\n    {tail2}\n")

    # ── M8：端口被占，globalSetup 必须响亮拒绝 ──
    listener = socket.socket()
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 0)
    listener.bind(("127.0.0.1", 8000))
    listener.listen(1)
    try:
        rc3, tail3 = run_playwright("mut_M8_playwright.log")
        print(f"M8 :8000 被别人占用 -> rc={rc3}\n    {tail3}\n")
        assert rc3 != 0, "端口被占却整跑绿 = 假门禁（R-H25 要防的那件事）"
    finally:
        listener.close()
        time.sleep(0.5)
    after = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace").stdout
    print("M8 之后 netstat :8000 行 =",
          [ln.strip() for ln in after.splitlines() if ":8000 " in ln] or "（空）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
