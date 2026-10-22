"""Task 7 WI-4 变异 M9 + 最终干净真跑（一次性，不入仓）。"""
import hashlib
import subprocess
from pathlib import Path

ROOT = Path(r"D:/工作/audit")
FE = ROOT / "frontend"
SPEC = FE / "e2e" / "tests" / "audit-journey.spec.ts"
OUT = ROOT / ".superpowers" / "tmp" / "t7"
SHOT = FE / "e2e" / "artifacts" / "audit-journey-projects.png"


def run(label: str):
    proc = subprocess.run(
        ["npx.cmd", "playwright", "test", "e2e/tests/audit-journey.spec.ts", "--reporter=line"],
        cwd=str(FE), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    (OUT / f"{label}_playwright.log").write_text(proc.stdout + "\n---STDERR---\n" + proc.stderr,
                                                 encoding="utf-8", newline="\n")
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    return proc.returncode, " || ".join(lines[-4:])


original = SPEC.read_bytes()
before = hashlib.md5(original).hexdigest()
text = original.decode("utf-8")
old = "await expect(page.getByPlaceholder('用户名')).toHaveValue(user)"
assert text.count(old) == 1, text.count(old)
SPEC.write_bytes(text.replace(old, "await expect(page.getByLabel('用户名')).toHaveValue(user)", 1)
                 .encode("utf-8"))
try:
    rc, tail = run("mut_M9")
    print(f"M9 用户名改用 getByLabel（子串命中「记住用户名」的 checkbox）-> rc={rc}\n    {tail}")
finally:
    SPEC.write_bytes(original)
    assert hashlib.md5(SPEC.read_bytes()).hexdigest() == before, "还原失败"
    print(f"M9 还原 md5={before} OK")

rc2, tail2 = run("final_journey")
print(f"最终干净真跑 -> rc={rc2}\n    {tail2}")
if SHOT.exists():
    print("截图:", SHOT, "size=", SHOT.stat().st_size, "md5=", hashlib.md5(SHOT.read_bytes()).hexdigest())
exit(0 if rc != 0 and rc2 == 0 else 1)
