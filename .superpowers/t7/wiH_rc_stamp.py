"""Task 7 修复轮 2 WI-H 的另一半：把报告引用的 tsc 读数落成**带 rc 的工件**。

复审那一轮的口径（N-4 / Minor k）：harness 全部 print、不 tee，`pw_rc=0` / `tsc_rc=2` / `journey_rc=1`
在任何日志里都没有那一行 —— 上一轮我自己也犯过同一个病（`wiE_tsc_after_fix.txt` 是 0 字节 + rc 只在散文里）。
本脚本固定的姿势就是 brief 那一条：**先捕获再读，绝不 `cmd | tail; echo $?`**（那取的是 tail 的状态）：

    cmd > f 2>&1 ; echo "rc=$?" >> f

四个读数（三条是命令行形状的对照，一条是"改回即复现"的红）：

  1. `--module esnext --moduleResolution bundler`（= 收尾门禁那一条，今天的形状）⇒ rc=0、无输出；
  2. 只把 `moduleResolution` 换成 `nodenext` ⇒ rc=2，但只有 TS5110 一行（"module 也得是 NodeNext"）；
  3. `--module nodenext --moduleResolution nodenext` ⇒ rc=2，5 行 TS2835（缺 .js 后缀的 ESM 相对导入）；
  4. 类型红证：把 `frontend/e2e/global-setup.ts` 的 `ChildProcessByStdio<Writable, null, null>`
     改回 `ChildProcessWithoutNullStreams`（`WI-E` 修的就是那一处声明），用 1 那条命令 ⇒ 必须 rc≠0，
     报错行点名 `global-setup.ts`。⇒ 这才叫"改回即复现"，不是只交一份 0 字节的绿。
     读字节 → 改 → 跑 → 写回 → 比 md5（本仓的变异姿势）。

命令与文件都不动产品：`tsc --noEmit` 不落任何字节，变异只在这一本脚本的 try/finally 里。
"""

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:/工作/audit")
FE = ROOT / "frontend"
GS = FE / "e2e" / "global-setup.ts"
OUT = ROOT / ".superpowers" / "tmp" / "t7fix2"

FILES = ["e2e/hush-port.ts", "e2e/global-setup.ts", "e2e/global-teardown.ts",
         "e2e/playwright.config.ts", "e2e/tests/audit-journey.spec.ts"]

# 两处声明（interface 的字段与函数里的局部变量）—— WI-E 那一提交改的就是这两行
TYPE_OLD = "ChildProcessByStdio<Writable, null, null>"
TYPE_NEW = "ChildProcessWithoutNullStreams"


def tsc(artifact: str, module: str, module_resolution: str) -> tuple[int, str]:
    cmd = ["npx.cmd", "tsc", "--noEmit", "--target", "es2022", "--module", module,
           "--moduleResolution", module_resolution, "--strict", "--skipLibCheck", *FILES]
    res = subprocess.run(cmd, cwd=str(FE), capture_output=True)
    body = "$ cd frontend && " + " ".join(cmd[1:]) + "\n"
    body += (res.stdout or b"").decode("utf-8", errors="replace")
    body += (res.stderr or b"").decode("utf-8", errors="replace")
    # rc 写进**同一件工件**，且来自这次调用本身
    body += f"rc={res.returncode}\n"
    (OUT / artifact).write_text(body, encoding="utf-8", newline="\n")
    print(f"[{artifact}] rc={res.returncode}（{len(body.splitlines())} 行）")
    for ln in body.splitlines()[1:]:
        if ln.strip():
            print("    " + ln.strip()[:150])
    return res.returncode, body


def last_nonempty_line(path: Path) -> str:
    """读一份工件的**最后一行非空内容**——判"这遍有没有把 rc 落到末尾"就看那一行。"""
    lines = path.read_text(encoding="utf-8").rstrip().splitlines()
    return lines[-1] if lines else ""


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    print("[0] 四遍 tsc --noEmit（不落字节），rc 逐条写进各自工件的最后一行")

    rc_b, body_b = tsc("wiH_tsc_bundler.txt", "esnext", "bundler")
    rc_n1, body_n1 = tsc("wiH_tsc_nodenext_only.txt", "esnext", "nodenext")
    rc_n2, body_n2 = tsc("wiH_tsc_nodenext_pair.txt", "nodenext", "nodenext")

    original = GS.read_bytes()
    before_md5 = hashlib.md5(original).hexdigest()
    text = original.decode("utf-8")
    hits = text.count(TYPE_OLD)
    assert hits == 2, f"{TYPE_OLD} 命中 {hits} 次（预期 2：interface 字段 + 局部变量），这一遍不动靶"
    GS.write_bytes(text.replace(TYPE_OLD, TYPE_NEW).encode("utf-8"))
    try:
        rc_red, body_red = tsc("wiH_tsc_beforered.txt", "esnext", "bundler")
    finally:
        GS.write_bytes(original)
        after_md5 = hashlib.md5(GS.read_bytes()).hexdigest()
        print(f"[还原] global-setup.ts md5 {before_md5} -> {after_md5} {'OK' if after_md5 == before_md5 else '不OK'}")
    restored = hashlib.md5(GS.read_bytes()).hexdigest() == before_md5

    # 还原之后再量一遍绿的，证明红不是"忘了还原"蒙出来的
    rc_after, _ = tsc("wiH_tsc_after_restore.txt", "esnext", "bundler")

    verdict = {
        "门禁那条命令今天 rc=0": rc_b == 0,
        "只换 moduleResolution 的那遍 rc≠0 且只有 TS5110（brief 说的'换 flag 就不是同一把尺'）":
            rc_n1 != 0 and "TS5110" in body_n1,
        "module+moduleResolution 都 nodenext 的那遍 rc≠0 且是 TS2835 一族": rc_n2 != 0 and "TS2835" in body_n2,
        "类型变异那遍必须红（改回即复现）": rc_red != 0 and "global-setup.ts" in body_red,
        "变异的两处锚点都还原（md5 一致）": restored,
        "还原后重跑同一命令回到 rc=0": rc_after == 0,
        # 「每份工件都以 rc= 结尾」原来只核了四份，而这一遍总共写**五**份
        # （`wiH_tsc_after_restore.txt` 被漏在外面 ⇒ 那一份就算没有 rc 也照样报绿）。
        # 这条原来写的是 `.rstrip().startswith("rc=")` —— 而每份工件的**第一行是命令回显**
        # （`$ cd frontend && tsc …`），`rc=` 在**最后一行**。⇒ 那条断言从来就不可能为真，
        # 只是它从没被执行过（实现者写完就撞上轮次上限，我这一遍是第一次跑）。
        # 判"以 rc= 结尾"要看最后一行，别看第一行。
        "五份工件每份都以 rc= 结尾（看最后一行）": all(
            last_nonempty_line(OUT / f).startswith("rc=")
            for f in ("wiH_tsc_bundler.txt", "wiH_tsc_nodenext_only.txt",
                      "wiH_tsc_nodenext_pair.txt", "wiH_tsc_beforered.txt",
                      "wiH_tsc_after_restore.txt")
        ),
    }
    for k, v in verdict.items():
        print(f"  [{'OK ' if v else '不OK'}] {k}")
    return 0 if all(verdict.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
