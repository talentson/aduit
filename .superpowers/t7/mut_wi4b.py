"""Task 7 修复轮 WI-C：第 5 步那两条断言补上「能走到它们、且真会红」的变异（评审 I-2）。

旧账（`mut_M7_playwright.log:26`）：M7 的红点在 `稍后再填` 那一步（旧 :80，本轮盘上 :101），
第 5 步的 `toHaveCount(1)` 与 `共 N 条 +1` **一条变异都没吃过**，报告 §WI-4 却把 M7 记成
"第 5 步那两条断言真的靠产品落库"。这里补两条能走到第 5 步再红的产品侧变异：

  M7c  创建侧把项目名改掉 → 创建照成功、编辑器照弹、`稍后再填` 点得到 → 红在 toHaveCount(1)。
  M7d  列表侧把总数写死 → 那一行仍找得到（名字对）→ 红在 `+1` 那一条。

**brief 指定的两条形状各自都被实测否证了**（详见 task-7-report-fix1.md 第 0.2 / 0.3 节）：
  · M7c 用 `"z" + body.name`：`filter({ hasText: name })` 是**子串**匹配，前缀之后原名仍是子串
    ⇒ 那一行照样命中 ⇒ 空变异。所以"照 brief 那一版"也跑一遍并留日志（`mut_M7c_aswritten_*`），
    真判据换成 `body.name[::-1]`（原名不再是那一行的子串）。
  · M7d 用 `total=total - 1`：常数偏移对"两次读数之差"透明（起点读 N-1、终点读 N，
    断言 N==(N-1)+1 照绿）⇒ 空变异。所以照评审 I-2 自己给的形状做（"总数断言读一个写死数"），
    `total=total,` → `total=1,`，同样两版都留日志。
  · `        total=total,` 在 app/api/audit.py 里命中 2 次（:428 项目表 / :670 证据表），
    单行锚点会被唯一性检查挡下 ⇒ 用三行锚点（items/total/page），实测命中 1 次，不绕过检查。

顺带收 Minor l：`稍后再填` 那一步给了显式 `{ timeout: 15_000 }`，并用 M7 重跑（`mut_M7_replay_*`）
量出耗时确实从 180s 掉下来。`test.setTimeout(180_000)` 本身一字未动。
"""

import hashlib
import re
import subprocess
import time
from pathlib import Path

ROOT = Path(r"D:/工作/audit")
FE = ROOT / "frontend"
SPEC = FE / "e2e" / "tests" / "audit-journey.spec.ts"
API = ROOT / "app" / "api" / "audit.py"
OUT = ROOT / ".superpowers" / "tmp" / "t7"

NAME_OLD = '        session, body.name, body.description, to_uuid_str(user["id"])'
NAME_ASWRITTEN = '        session, "z" + body.name, body.description, to_uuid_str(user["id"])'
NAME_FIXED = '        session, body.name[::-1], body.description, to_uuid_str(user["id"])'
TOTAL_OLD = "        items=items,\n        total=total,\n        page=page,"
TOTAL_ASWRITTEN = "        items=items,\n        total=total - 1,\n        page=page,"
TOTAL_FIXED = "        items=items,\n        total=1,\n        page=page,"
CANCEL_OLD = "await modal.getByRole('button', { name: /确\\s*定/ }).click()"
CANCEL_NEW = "await modal.getByRole('button', { name: /取\\s*消/ }).click()"
# Minor l 的 A/B：本轮加的显式 15s（TIMEOUT_WITH）与 22d91d1 的裸 click（TIMEOUT_BARE）
TIMEOUT_WITH = "await page.getByRole('button', { name: /稍后再填/ }).click({ timeout: 15_000 })"
TIMEOUT_BARE = "await page.getByRole('button', { name: /稍后再填/ }).click()"


def netstat_rows() -> list[str]:
    proc = subprocess.run(["netstat", "-ano"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    return [ln.strip() for ln in proc.stdout.splitlines() if ":8000 " in ln and "LISTENING" in ln]


def run_playwright(label: str) -> tuple[int, dict]:
    started = time.time()
    proc = subprocess.run(
        ["npx.cmd", "playwright", "test", "e2e/tests/audit-journey.spec.ts", "--reporter=line"],
        cwd=str(FE), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900
    )
    wall = time.time() - started
    rows = netstat_rows()
    body = proc.stdout + "\n---STDERR---\n" + proc.stderr
    body += "\n---PORT-HYGIENE---\n$ netstat -ano | grep '127.0.0.1:8000' | grep LISTENING\n"
    body += ("\n".join(rows) if rows else "（空 = :8000 已无人监听）") + "\n"
    body += f"---WALL---\n本趟 npx playwright test 的实际墙钟 = {wall:.1f}s\n"
    (OUT / f"{label}_playwright.log").write_text(body, encoding="utf-8", newline="\n")
    facts = {
        "rc": proc.returncode,
        "wall": f"{wall:.1f}s",
        "verdict": " / ".join(re.findall(r"\s(\d+ (?:passed|failed))\b", body)) or "（没读到 passed/failed 行）",
        "fail_at": " | ".join(sorted({f"spec.ts:{m[0]}:{m[1]}" for m in
                                      re.findall(r"audit-journey\.spec\.ts:(\d+):(\d+)", body)})) or "—",
        "timeout_fired": " | ".join(sorted({re.sub(r"\s+", " ", m) for m in
                                            re.findall(r"(?:Timeout|Test timeout of \d+ ms?)\s*\d*ms? ?exceeded[^\n]*", body)})) or "—",
        "netstat": rows or ["（空）"],
    }
    return proc.returncode, facts


def mutate(path: Path, pairs: list[tuple[str, str]], label: str) -> tuple[int, dict]:
    original = path.read_bytes()
    before = hashlib.md5(original).hexdigest()
    text = original.decode("utf-8")
    # **换行符口径**：`app/api/audit.py` 在这台机器上是 CRLF（1399 行），
    # 多行锚点若按 \n 去匹配就命中 0 次（第一遍真的撞上了，跑到 M7d 就 AssertionError 停下）。
    # 单行锚点不受影响，所以 NAME/CANCEL 那两条第一遍就是好的。
    nl = "\r\n" if "\r\n" in text else "\n"
    for idx, (old, new) in enumerate(pairs):
        old = old.replace("\n", nl)
        new = new.replace("\n", nl)
        assert text.count(old) == 1, f"{label}#{idx} 锚点命中 {text.count(old)} 次：{old[:40]!r}"
        text = text.replace(old, new, 1)
    path.write_bytes(text.encode("utf-8"))
    try:
        rc, facts = run_playwright(label)
    finally:
        path.write_bytes(original)
        after = hashlib.md5(path.read_bytes()).hexdigest()
        assert after == before, f"{label} 还原失败（{before[:12]}… -> {after[:12]}…）"
        facts["restore"] = f"{before[:12]}… OK"
    return rc, facts


def report(label: str, rc: int, facts: dict, expect: str) -> bool:
    want_fail = expect == "failed"
    ok = (rc != 0) if want_fail else (rc == 0)
    mark = "红" if want_fail else "绿"
    print(f"[{label}] rc={rc} 期望={mark} -> {'符合' if ok else '不符'}")
    print(f"    判定行 : {facts['verdict']}")
    print(f"    失败点 : {facts['fail_at']}   墙钟: {facts['wall']}")
    print(f"    超时   : {facts['timeout_fired'][:160]}")
    print(f"    还原   : {facts.get('restore', '（没变异）')}")
    print(f"    netstat: {facts['netstat'][0][:78]}")
    return ok


def main(argv: list[str]) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    print(f"起跑前 netstat :8000 = {netstat_rows() or '（空）'}")
    jobs = [
        # Minor l 的 A/B：撤掉显式 15s（回到 22d91d1 的形状）必须烧满 180s；带上就 15s 见红
        ("mut_M7l_180s", "Minor l A 面：无显式超时 + 点取消（22d91d1 的形状）", SPEC,
         [(TIMEOUT_WITH, TIMEOUT_BARE), (CANCEL_OLD, CANCEL_NEW)], "failed"),
        ("mut_M7_replay", "Minor l B 面：显式 15s + 点取消（本轮形状）", SPEC,
         [(CANCEL_OLD, CANCEL_NEW)], "failed"),
        ("mut_M7c_aswritten", 'M7c 照 brief 原文（"z" + name，前缀）', API,
         [(NAME_OLD, NAME_ASWRITTEN)], "passed"),
        ("mut_M7c", "M7c 实现版（body.name[::-1]）", API, [(NAME_OLD, NAME_FIXED)], "failed"),
        ("mut_M7d_aswritten", "M7d 照 brief 原文（total - 1，常数偏移）", API,
         [(TOTAL_OLD, TOTAL_ASWRITTEN)], "passed"),
        ("mut_M7d", "M7d 实现版（total=1 写死数）", API, [(TOTAL_OLD, TOTAL_FIXED)], "failed"),
        ("wiC_clean", "干净跑", None, None, "passed"),
    ]
    wanted = [a for a in argv if not a.startswith("-")] or [j[0] for j in jobs]
    outcomes = []
    for label, desc, path, pairs, expect in jobs:
        if label not in wanted:
            print(f"[跳过] {desc}（不在本次参数里）")
            continue
        if path is None:
            rc, f = run_playwright(label)
        else:
            rc, f = mutate(path, pairs, label)
        outcomes.append(report(desc, rc, f, expect))
    if not outcomes:
        print("一个作业都没跑（参数全不匹配）—— 这不是绿，是 BLOCKED")
        return 2
    print("判定：", f"本次跑的 {len(outcomes)} 条全部符合预期" if all(outcomes) else "有不符合预期的，见上面 不符 那几行")
    return 0 if all(outcomes) else 1


if __name__ == "__main__":
    import sys

    raise SystemExit(main(sys.argv[1:]))
