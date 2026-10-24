"""把 `_approve_cas` 的谓词退回"只按 id 无条件写"，看新用例红不红。

红 ⇒ 这四条真的在守并发不变量；不红 ⇒ 它们是自我循环，我就没有权利说"修好了"。
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:/工作/audit")
TARGET = "app/api/findings.py"

NEW = """            # MUTATION: 去掉比较-交换的谓词，退回「无条件覆盖」
"""

# 2026-10-24 第二轮：谓词多了"空串也可补齐"一支（门禁改成两位凭据之后必须跟着改，
# 否则 `reviewed=1 / reviewed_by=''` 永久拦死且没人能修）。
# 旧写法是把整段 `or_(…)` 逐字钉在这里当锚 —— 那**两次**都过期了：一次是加空串那支，
# 一次是那一支前面插了四行注释。锚点失配时工具会拒绝动手（这是对的），但拒绝动手
# 不是证据。现在改成按结构取块：从 `_approve_cas` 里的 `or_(` 起到与之配平的那个 `),`，
# 取到几行就替换几行 —— 注释加多少都不影响，而谓词一旦被拆开或改形状，取到的块
# 就不再等于"整条 or_"，下面的守卫会拒绝。
START = "            or_(\n"


def extract_predicate(text: str) -> tuple[str, int, int]:
    """返回 (整块原文, 起始偏移, 结束偏移)。找不到或形状不对就抛。"""
    fn = text.index("async def _approve_cas(")
    body_start = text.index('"""\n', fn) + 4  # 跳过 docstring
    i = text.index(START, body_start)
    # 已经站在 `or_(` 的左括号**之后**，所以那个括号本身要算进深度：从 1 起数，
    # 配平回到 0 才是 `or_` 自己闭合的地方。（写 0 的话第一个内层 `)` 就"配平"了，
    # 取到的块只有两行，替换出来是语法错 —— 而语法错只会让整趟 0 collected，
    # 那证明不了任何事。）
    depth = 1
    j = i + len("            or_(")
    while True:
        ch = text[j]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                break
        j += 1
    end = text.index("\n", j + 1) + 1
    block = text[i:end]
    if "AuditFinding.reviewed.is_(False)" not in block:
        raise AssertionError(f"取到的块里没有'未批过'那一支，形状已变，拒绝按此退化：\n{block}")
    return block, i, end


def run() -> str:
    p = subprocess.run(
        [str(ROOT / ".venv/Scripts/python.exe"), "-X", "utf8", "-m", "pytest",
         "tests/test_review_concurrency.py", "-q", "--no-header", "--tb=line",
         "-p", "no:cacheprovider"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
    )
    out = (p.stdout + p.stderr).splitlines()
    # 三个词都要收：失败可能报成 error（夹具炸）而不是 failed —— 只 grep failed 会把
    # "整趟没跑起来"读成"没有红"（本机踩过的坑）。
    return "\n".join([l for l in out if l.startswith("FAILED") or l.startswith("ERROR")
                      or any(w in l for w in ("passed", "failed", "error"))])[:900]


def main() -> int:
    fp = ROOT / TARGET
    before = fp.read_bytes()
    md5_before = hashlib.md5(before).hexdigest()
    text = before.decode("utf-8")
    try:
        old, i, end = extract_predicate(text)
    except (AssertionError, ValueError) as exc:
        print(f"结构锚点取块失败 —— 拒绝动手：{exc}")
        return 2
    print(f"[取块] {old.count(chr(10))} 行，谓词形状如下（去掉它将退回无条件覆盖）：")
    print("".join(f"    {ln}\n" for ln in old.rstrip().splitlines()))
    fp.write_text(text[:i] + NEW + text[end:], encoding="utf-8", newline="\n")
    try:
        print("去掉 CAS 谓词之后：")
        print(run())
    finally:
        fp.write_bytes(before)
        ok = hashlib.md5(fp.read_bytes()).hexdigest() == md5_before
        print(f"还原比 md5: {md5_before[:12]} -> {'一致' if ok else '**不一致，立刻查**'}")
    print("还原之后：")
    print(run())
    return 0


if __name__ == "__main__":
    sys.exit(main())
