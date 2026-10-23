"""④ 的判别式探针：跑的是**判据本体**（`startbat_exec_pip_lines`），不是抄一份。

两轮复审各打中一次，所以这一本必须同时钉两侧：
  * 第一轮（`task-8-review.md` I-1）：行首锚放过 `%PY% -m pip install …`；
  * 第二轮（`task-8-review-fix1.md` N-1）：我改成"整行首 token 豁免"之后，
    `echo hi && pip install …` 被当成 echo 豁免掉了（**假绿**），
    而 `@echo` / `@rem` 这种关掉回显的行被判成执行（**假红**）。
⇒ 现在按**命令段**切，并把两侧都做成用例：假绿的形状必须被抓到，假红的形状必须不被抓到。
不碰 start.bat、不碰端口、不碰库。
"""
import re
import sys
from pathlib import Path

REPO = Path(r"D:/工作/audit")
sys.path.insert(0, str(REPO / "tests"))

from test_human_journey_findings import startbat_exec_pip_lines  # noqa: E402

# 第一轮那版（行首锚），此处只作对照物，不是第二份判据
OLD = re.compile(r"^(call\s+)?(pip|python(\.exe)?\s+-m\s+pip)\b", re.IGNORECASE)
# 第二轮那版（整行首 token 豁免），也作对照：它漏掉的正是 `&&` 右边
MID_EXEMPT = re.compile(r"^(REM\b|::|echo\b|set\b)", re.IGNORECASE)


def old_rule(bat: str) -> list[str]:
    return [ln.strip() for ln in bat.splitlines() if OLD.match(ln.strip())]


def mid_rule(bat: str) -> list[str]:
    out = []
    for ln in bat.splitlines():
        s = ln.strip()
        if MID_EXEMPT.match(s):
            continue
        if re.search(r"\bpip\b\s+install\b|-m\s+pip\s+install\b", s, re.IGNORECASE):
            out.append(s)
    return out


MUST_FLAG = [
    ("裸行 pip（BASE 里那条原文）", "        pip install -r requirements.txt"),
    ("变量起头的 -m pip（第一轮绕口）", '    %PY% -m pip install -r "requirements.txt"'),
    ("python -m pip", "python -m pip install -r requirements.txt"),
    ("pip.exe", "pip.exe install -r requirements.txt"),
    ("pip3", "pip3 install -r requirements.txt"),
    ("pip3.13（带小数的写法）", "pip3.13 install -r requirements.txt"),
    ("pip 与 install 之间有参数", "pip --index-url https://mirrors.example install -r requirements.txt"),
    ("echo && pip（第二轮的假绿）", "echo [WARN] 没装依赖 && pip install -r requirements.txt"),
    ("set && pip（第二轮的假绿）", 'set "PIP_ONLY=1" && pip install -r requirements.txt'),
    ("一行式 if …", 'if not exist ".venv" pip install -r requirements.txt'),
    ("for … do pip", "for %%D in (.venv) do python -m pip install -r requirements.txt"),
]

MUST_NOT_FLAG = [
    ("echo 文案里提到", "echo  如需装依赖: pip install -r requirements.txt"),
    ("@echo 关掉的行（第二轮的假红）", "@echo 这里只是文案，提到 pip install 不执行"),
    ("@rem 注释（第二轮的假红）", "@rem pip install -r requirements.txt 已经移走"),
    ("REM 注释", "REM 以前这里是 pip install -r requirements.txt"),
    ("set 赋值", 'set "HINT=pip install -r requirements.txt"'),
    ("for … do echo（不含 pip）", "for %%D in (.venv venv) do echo found %%D"),
]

fails: list[str] = []

print("=== 必须抓到的执行形状 ===")
for label, text in MUST_FLAG:
    got = bool(startbat_exec_pip_lines(text))
    extra = f" | 旧行首版命中 {len(old_rule(text))} | 上一版整行版命中 {len(mid_rule(text))}"
    if not got:
        fails.append(label)
    print(f"  [{'OK ' if got else '不OK'}] {label}{extra}")

print("\n=== 不许误伤的非执行形状 ===")
for label, text in MUST_NOT_FLAG:
    got = startbat_exec_pip_lines(text)
    if got:
        fails.append(label)
    print(f"  [{'OK ' if not got else '不OK'}] {label}{'  ← 误伤：' + str(got)[:60] if got else ''}")

real = (REPO / "start.bat").read_text(encoding="utf-8", errors="replace")
real_new, real_old = startbat_exec_pip_lines(real), old_rule(real)
print(f"\n=== 真文件：新判据 {len(real_new)}、旧行首版 {len(real_old)}（都应为 0）")
if real_new or real_old:
    fails.append("真文件应当两条都绿")

beyond_old = [lbl for lbl, txt in MUST_FLAG if startbat_exec_pip_lines(txt) and not old_rule(txt)]
beyond_mid = [lbl for lbl, txt in MUST_FLAG if startbat_exec_pip_lines(txt) and not mid_rule(txt)]
print(f"\n=== 比第一轮那版多抓到 {len(beyond_old)} 种；比第二轮那版多抓到 {len(beyond_mid)} 种")
print(f"    后者 = {beyond_mid}")
if not beyond_old:
    fails.append("相对第一轮的改动没买到东西")
if not beyond_mid:
    fails.append("相对第二轮（&& 与 @ 那两条）的改动没买到东西")

print("\n判定：", "全部满足" if not fails else f"没满足的项 = {fails}")
rc = 0 if not fails else 1
print(f"wiK_rc={rc}")
sys.exit(rc)
