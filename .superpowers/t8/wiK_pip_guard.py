"""④ 的判别式探针：跑的是**判据本体**（`startbat_exec_pip_lines`），不是抄一份。

复审 M-A 说旧写法（正则钉行首）对 `%PY% -m pip install …` 视而不见，我核过 `start.bat:64`
确实自己就 `set "PY=%VENV_DIR%\Scripts\python.exe"` —— 那个绕口不是假想敌，是下一个写脚本的人
最自然的写法。所以这里同时量三件事：
  (1) 新判据把各种"真会执行"的形状都抓到；
  (2) 新判据**不误伤**注释/文案/赋值（否则它会红在一次无害的 echo 上，被人关掉）；
  (3) 旧判据在 (1) 的那一个形状上是绿的 —— 这才是"这次改动买了什么"的证据，
      旧正则在这里只当**对照物**用，不是第二份判据。
不碰 start.bat、不碰端口、不碰库。
"""
import re
import sys
from pathlib import Path

REPO = Path(r"D:/工作/audit")
sys.path.insert(0, str(REPO / "tests"))

from test_human_journey_findings import startbat_exec_pip_lines  # noqa: E402

# 旧写法（复审 M-A 绕得过的那一版），此处只作对照
OLD = re.compile(r"^(call\s+)?(pip|python(\.exe)?\s+-m\s+pip)\b", re.IGNORECASE)


def old_rule(bat: str) -> list[str]:
    return [ln.strip() for ln in bat.splitlines() if OLD.match(ln.strip())]


CASES = [
    ("裸行 pip（BASE 里那条原文）", "        pip install -r requirements.txt", True),
    ("变量起头的 -m pip（M-A 的绕口）", '    %PY% -m pip install -r "requirements.txt"', True),
    ("一行式 if … pip install", 'if "%VENV_DIR%"=="" pip install -r requirements.txt', True),
    ("for 循环里执行", 'for %%D in (.venv) do python -m pip install -r requirements.txt', True),
    ("echo 文案里提到（不许误伤）", "echo  如需装依赖: pip install -r requirements.txt", False),
    ("REM 注释里提到（不许误伤）", "REM 以前这里是 pip install -r requirements.txt", False),
    ("set 赋值里提到（不许误伤）", 'set "HINT=pip install -r requirements.txt"', False),
]

print("=== 逐个形状量新判据（并把旧判据并排列出来）===")
fails = []
for label, text, should_flag in CASES:
    new_hits = startbat_exec_pip_lines(text)
    old_hits = old_rule(text)
    ok = bool(new_hits) == should_flag
    if not ok:
        fails.append(label)
    print(f"  [{'OK ' if ok else '不OK'}] {label}")
    print(f"        新判据命中 {len(new_hits)} | 旧判据命中 {len(old_hits)}"
          f" | 期望命中={should_flag}")

real = (REPO / "start.bat").read_text(encoding="utf-8", errors="replace")
real_new, real_old = startbat_exec_pip_lines(real), old_rule(real)
print(f"\n=== 真文件（今天提交的那版）：新判据命中 {len(real_new)}，旧判据命中 {len(real_old)}（都应为 0）")
if real_new or real_old:
    fails.append("真文件应当两条都绿")

print("\n=== 新判据相对旧判据多抓到的（就是这次买的东西）===")
extra = [lbl for lbl, txt, want in CASES if want and startbat_exec_pip_lines(txt) and not old_rule(txt)]
print(f"  {extra}")
if not extra:
    fails.append("没有任何形状是新判据抓到而旧判据漏掉的 ⇒ 这次改动没买到东西")

print("\n判定：", "全部满足" if not fails else f"没满足的项 = {fails}")
rc = 0 if not fails else 1
print(f"wiK_rc={rc}")
sys.exit(rc)
