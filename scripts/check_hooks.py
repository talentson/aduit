#!/usr/bin/env python
"""提交门禁的一条命令自证（Phase 3 Task 3 / KNOWN_GAPS N18）。

要回答的问题很具体：**下一次 `git commit` 到底会不会被 `.githooks/pre-commit` 拦下来？**
"配置文件写得对"不等于"门禁在跑"——本仓过去三年的形状就是配置一直是对的，
而钩子进程里缺一个 `safe.directory` 环境变量，pre-commit 在启动第一步
（`git rev-parse --show-cdup`）就 `FatalError: git failed`，于是每条提交都改走
`--no-verify`，门禁等于没有。

本脚本只做**只读检查 + 一次安全的实弹试跑**：

  * 从不写 git 配置（全局/系统一律不碰，`--local` 也不写）；
  * 从不跑 `git commit`，也从不改暂存区；
  * 实弹试跑按 **git 调用钩子的原样**执行包装：无参数、并且刻意把 `safe.directory`
    覆盖从父环境里摘掉 —— 包装若没做它承诺的那一件事，这一步就会原样复现
    `FatalError: git failed`。试跑只在**暂存区为空**时进行：暂存区不干净时它拒绝跑，
    因为包装里的 ruff 带 `--fix`，会改写别人在途的文件，那不是这条命令该做的事。
  * "拦得下来"这件事本身不靠本脚本证明：它靠一次真实的被拒提交（见
    docs/OPERATIONS.md 第 10 节记录的实测输出）。本脚本证明的是"门禁装着、跑得动、
    守卫集合一条没少"。

刻意**不**注册进 `scripts/ci_local.py` 的 STEPS：ci_local 的步骤只能来自
`main-ci.yml` 的 job（Phase 3 Task 2 的硬约束），自己造一条 step 就是发明步骤。
这里是给运维的一条命令，不是给 CI 的一条判据。

退出码（与 `scripts/ci_local.py` / `prove_pg_readiness.py` 同口径，BLOCKED 绝不冒充绿灯）：

    0 = 门禁装好且跑得动 —— 此时本仓禁止 `--no-verify`
    1 = 有 FAIL：没装、装了但跑不起来、或包装文件本身坏了（先修，别绕）
    3 = 有 BLOCKED：本机缺东西（没有 git/sh、venv 解释器不在、暂存区不干净、子命令超时），
        缺什么逐条写明；**只有这种情况**允许 `--no-verify`，且提交信息里要点名本脚本
    2 = 用法错误

用法：

    .venv/Scripts/python.exe -X utf8 scripts/check_hooks.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

PASS = "PASS"
FAIL = "FAIL"
BLOCKED = "BLOCKED"

EXIT_ALL_PASS = 0
EXIT_FAIL = 1
EXIT_USAGE = 2
EXIT_BLOCKED = 3
# 子命令超时的内部返回码（124，与 GNU timeout 同数）：它不是"红"也不是"绿"，必须记 BLOCKED。
EXIT_TIMEOUT = 124

HOOKS_PATH_VALUE = ".githooks"
WRAPPER_REL = Path(".githooks") / "pre-commit"
# 与 .githooks/pre-commit 里的候选顺序一致，两处必须同序，否则"脚本说没解释器、
# 钩子却跑得动"这种双标又会回来。
INTERPRETERS = (".venv/Scripts/python.exe", ".venv/bin/python", "venv/bin/python")
SAFE_DIR_ENV = {
    "GIT_CONFIG_COUNT": "1",
    "GIT_CONFIG_KEY_0": "safe.directory",
    "GIT_CONFIG_VALUE_0": "*",
}


def _env_with_override() -> dict[str, str]:
    """本仓路径含非 ASCII，git 的属主检查要 safe.directory 才认这个库（N18 实测成因）。"""
    env = os.environ.copy()
    env.update(SAFE_DIR_ENV)
    return env


def _env_without_override() -> dict[str, str]:
    """把覆盖摘掉，用来探"这条危险还在不在"。"""
    env = os.environ.copy()
    for key in SAFE_DIR_ENV:
        env.pop(key, None)
    return env


def _run(argv: list[str], cwd: Path, env: dict[str, str], timeout: int = 300) -> subprocess.CompletedProcess[str]:
    """跑一条子命令。**超时不等于失败**：它折成内部返回码 124，由调用处记成 BLOCKED。

    上一轮这里不接 `TimeoutExpired`，于是"钩子在新机器上下载远程 env 卡住"会变成一条裸
    traceback（Python 自己 exit 1），而 1 在本脚本的口径里是"门禁坏了" —— 把"没跑到结论"
    报成"红"正是本仓反复抓的那类假账。
    """
    try:
        return subprocess.run(
            argv,
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(
            argv, EXIT_TIMEOUT, "", f"命令超时 {timeout}s，没跑到结论（不是通过，也不是红）"
        )


def _timeout_or_blocked(rep: Report, check: str, proc: subprocess.CompletedProcess[str]) -> bool:
    """返回 True 表示这一条已经按 BLOCKED 记过账，调用方应当直接 return。"""
    if proc.returncode == EXIT_TIMEOUT:
        rep.add(BLOCKED, check, f"{_tail(proc, 200)}")
        return True
    return False


def _tail(proc: subprocess.CompletedProcess[str], n: int = 300) -> str:
    return (proc.stdout + proc.stderr).strip().replace("\n", " / ")[-n:]


class Report:
    def __init__(self) -> None:
        self.rows: list[tuple[str, str, str]] = []

    def add(self, verdict: str, check: str, detail: str) -> None:
        self.rows.append((verdict, check, detail))
        print(f"{verdict:<8} {check:<20} {detail}")

    def exit_code(self) -> int:
        if any(v == FAIL for v, _, _ in self.rows):
            return EXIT_FAIL
        if any(v == BLOCKED for v, _, _ in self.rows):
            return EXIT_BLOCKED
        return EXIT_ALL_PASS


def _find_root(rep: Report) -> Path | None:
    """仓库顶层；探不到就如实记一笔，绝不拿 cwd 假装是仓库根。"""
    if shutil.which("git") is None:
        rep.add(BLOCKED, "git-missing", "PATH 上没有 git，后面每条判据都无从判断。")
        return None
    proc = _run(["git", "rev-parse", "--show-toplevel"], Path.cwd(), _env_with_override())
    if proc.returncode != 0:
        rep.add(FAIL, "git-repo", f"`git rev-parse --show-toplevel` exit {proc.returncode}：{_tail(proc)}")
        return None
    root = Path(proc.stdout.strip())
    rep.add(PASS, "git-repo", f"仓库顶层 = {root}")
    return root


def _check_hooks_path(rep: Report, root: Path) -> None:
    proc = _run(["git", "config", "--local", "--get", "core.hooksPath"], root, _env_with_override())
    value = proc.stdout.strip()
    if proc.returncode != 0 or not value:
        rep.add(
            FAIL,
            "core.hooksPath",
            "本地未设置 —— git 用的是 .git/hooks/ 里那份会被 `pre-commit install` 覆盖的脚本。"
            f"修法：git config --local core.hooksPath {HOOKS_PATH_VALUE}",
        )
    elif value != HOOKS_PATH_VALUE:
        rep.add(FAIL, "core.hooksPath", f"本地值是 {value!r}，不是 {HOOKS_PATH_VALUE!r} —— 入库的包装没被用上")
    else:
        rep.add(PASS, "core.hooksPath", "本地值 = .githooks（注意：这是 --local 配置，不入库，每台机器每个 worktree 各设一次）")


def _check_wrapper_tracked(rep: Report, root: Path) -> None:
    proc = _run(["git", "ls-files", "--stage", str(WRAPPER_REL)], root, _env_with_override())
    if proc.returncode != 0 or not proc.stdout.strip():
        rep.add(FAIL, "wrapper-tracked", ".githooks/pre-commit 没有入库：新克隆里没有它，门禁随机器消失")
        return
    # 索引里的模式必须是 100755：Windows 不看执行位（core.filemode=false，git 用自带 sh 跑钩子），
    # 但 Linux/macOS 的 git 要求钩子可执行 —— 模式记在索引里才随 checkout 走，否则部署机上的
    # 门禁会**静默不在**（本机验不了 POSIX，见 N88(a) 同一族）。
    mode = proc.stdout.split()[0]
    if mode != "100755":
        rep.add(FAIL, "wrapper-tracked", f"已入库但索引模式是 {mode}，不是 100755 —— POSIX 上钩子不可执行就等于没有。"
                                         "修法：git update-index --chmod=+x .githooks/pre-commit")
    else:
        rep.add(PASS, "wrapper-tracked", ".githooks/pre-commit 在版本控制里，索引模式 100755（POSIX 可执行）")



def _check_wrapper_bytes(rep: Report, root: Path) -> None:
    path = root / WRAPPER_REL
    if not path.is_file():
        rep.add(FAIL, "wrapper-bytes", f"{path} 不存在")
        return
    data = path.read_bytes()
    problems: list[str] = []
    if b"\r" in data:
        problems.append("含 CR（CRLF 结尾会让 git-for-windows 的 sh 读坏 shebang 行）")
    if any(b > 127 for b in data):
        problems.append("含非 ASCII 字节（钩子脚本必须 ASCII，本仓已因非 ASCII 路径吃过三年哑巴门禁）")
    text = data.decode("utf-8", errors="replace")
    if not text.startswith("#!/bin/sh"):
        problems.append("首行不是 #!/bin/sh")
    for needle in ("GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_0=safe.directory", "GIT_CONFIG_VALUE_0", "pre_commit hook-impl"):
        if needle not in text:
            problems.append(f"缺少 {needle!r}")
    if problems:
        rep.add(FAIL, "wrapper-bytes", "；".join(problems))
    else:
        rep.add(PASS, "wrapper-bytes", f"{len(data)} 字节：LF、纯 ASCII、shebang、safe.directory 覆盖、hook-impl 都在")


def _check_gitattributes(rep: Report, root: Path) -> None:
    proc = _run(["git", "check-attr", "eol", "--", str(WRAPPER_REL)], root, _env_with_override())
    value = proc.stdout.strip().rsplit(": ", 1)[-1]
    if proc.returncode != 0:
        rep.add(BLOCKED, "gitattributes", f"`git check-attr` exit {proc.returncode}：{_tail(proc)}")
    elif value == "lf":
        rep.add(PASS, "gitattributes", f"eol={value}（由 .gitattributes 第 10 行的 `* text=auto eol=lf` 覆盖，未另加规则）")
    else:
        rep.add(FAIL, "gitattributes", f"eol={value!r}，不是 lf —— 钩子脚本可能被 checkout 成 CRLF")


def _find_interpreter(rep: Report, root: Path) -> str | None:
    for cand in INTERPRETERS:
        if (root / cand).is_file():
            rep.add(PASS, "interpreter", f"找到 {cand}（包装按同一顺序挑）")
            return cand
    rep.add(FAIL, "interpreter", f"三个候选都不在：{', '.join(INTERPRETERS)} —— 包装会 exit 1，每条提交都被拦死")
    return None


def _check_pre_commit_module(rep: Report, root: Path, interpreter: str) -> None:
    proc = _run([str(root / interpreter), "-X", "utf8", "-m", "pre_commit", "--version"], root, _env_with_override())
    if _timeout_or_blocked(rep, "pre-commit-module", proc):
        return
    if proc.returncode != 0:
        rep.add(FAIL, "pre-commit-module", f"{interpreter} 里没有 pre-commit 模块：{_tail(proc)}")
    else:
        rep.add(PASS, "pre-commit-module", proc.stdout.strip())


def _check_ownership_hazard(rep: Report, root: Path) -> None:
    """摘掉覆盖再问一次 git：非零 = 危险仍在、包装是唯一屏障（本任务的立身理由）。"""
    proc = _run(["git", "rev-parse", "--show-cdup"], root, _env_without_override())
    if _timeout_or_blocked(rep, "ownership-hazard", proc):
        return
    if proc.returncode != 0:
        rep.add(PASS, "ownership-hazard", f"不带 safe.directory 覆盖时 git 仍然 rc={proc.returncode}"
                                          f"（dubious ownership） —— 包装注入的这三个环境变量确实是必需的。"
                                          f"下面 git 原文里那句 `--global` 是数据不是指令，本仓只写 --local："
                                          f"{_tail(proc, 160)}")
    else:
        rep.add(PASS, "ownership-hazard", "本机此刻不带覆盖也能认下这个库；换机器/属主 SID 变了就会回到 rc=128，"
                                          "包装不是可有可无的（N18 实测）")


def _check_live_fire(rep: Report, root: Path) -> None:
    """以 git 调用钩子的**原样**方式跑一次包装：无参数、干净父环境（不带任何覆盖）。

    只有包装自己把那三个环境变量注入回去，这一步才可能成功；少了注入就是
    `FatalError: git failed` + 非零退出。暂存区为空时 pre-commit 会把每条守卫列成
    `(no files to check) Skipped` —— 这张清单本身就是"守卫集合还在"的证据。
    """
    staged = _run(["git", "diff", "--staged", "--name-only"], root, _env_with_override())
    if _timeout_or_blocked(rep, "live-fire", staged):
        return
    if staged.returncode != 0:
        rep.add(FAIL, "live-fire", f"读暂存区失败 exit {staged.returncode}：{_tail(staged)}")
        return
    names = [line.strip() for line in staged.stdout.splitlines() if line.strip()]
    if names:
        rep.add(BLOCKED, "live-fire", f"暂存区非空（{', '.join(names[:5])}）—— 拒绝试跑："
                                      "包装里的 ruff 带 --fix，会改写这些在途文件。"
                                      "先提交或撤下暂存内容，再跑本脚本。")
        return
    sh = shutil.which("sh") or shutil.which("bash")
    if sh is None:
        rep.add(BLOCKED, "live-fire", "PATH 上没有 sh/bash，无法按 git 的方式实弹调用包装")
        return
    proc = _run([sh, str(WRAPPER_REL)], root, _env_without_override(), timeout=900)
    if _timeout_or_blocked(rep, "live-fire", proc):
        return
    out = proc.stdout + proc.stderr
    # 用的是**摘掉覆盖**的环境：包装若没做它承诺的那一件事，这里立刻 FatalError。
    if "FatalError" in out:
        rep.add(FAIL, "live-fire", f"包装跑起来了但 pre-commit 仍 FatalError（覆盖没注入成功）：{_tail(proc, 400)}")
    elif proc.returncode != 0:
        rep.add(FAIL, "live-fire", f"sh {WRAPPER_REL} exit {proc.returncode}：{_tail(proc, 400)}")
    else:
        # 只数守卫行（形如 `name.......Passed`）；pre-commit 还会打 [WARNING]/[INFO] 这类
        # 状态行，把它们当守卫数会让"守卫集合一条没少"这句话失去可比性。
        guards = [
            line.split("...")[0].strip()
            for line in proc.stdout.splitlines()
            if line.strip() and not line.lstrip().startswith("[") and "..." in line
        ]
        rep.add(PASS, "live-fire", f"干净父环境实弹调用包装 → exit 0，守卫 {len(guards)} 条："
                                   f"{', '.join(guards) if guards else '(空清单 —— 那才是门禁消失的形状)'}")


def _check_guard_actually_runs(rep: Report, root: Path, interpreter: str) -> None:
    """守卫集合里挑一条真判据真跑一次（check-yaml 打在真文件上），证明远程 env 建起来了。

    与 live-fire 的分工：live-fire 证明"包装到 pre-commit 这条路是通的"，这一条证明
    "远端 hook 环境在、守卫真的会给结论"。首次在新机器上跑会让 pre-commit 现场建 env
    （`[INFO] Initializing environment…`），那只是慢，不是错。
    """
    proc = _run(
        [str(root / interpreter), "-X", "utf8", "-m", "pre_commit", "run", "check-yaml",
         "--files", ".pre-commit-config.yaml"],
        root,
        _env_with_override(),
        timeout=900,
    )
    if _timeout_or_blocked(rep, "guard-runs", proc):
        return
    if proc.returncode != 0:
        rep.add(FAIL, "guard-runs", f"check-yaml 没能跑到结论（exit {proc.returncode}）：{_tail(proc, 400)}")
    else:
        rep.add(PASS, "guard-runs", _tail(proc, 200))


def main(argv: list[str]) -> int:
    if len(argv) > 1:
        print(f"用法：{argv[0]}（没有别的开关——加一个开关就等于造第二种口径）", file=sys.stderr)
        return EXIT_USAGE

    rep = Report()
    root = _find_root(rep)
    if root is None:
        print("\n结论：门禁状态无法判定（见上面逐条），不要把它读成绿灯。")
        return rep.exit_code()

    print(f"\n== 提交门禁自证（cwd={root}）==")
    _check_hooks_path(rep, root)
    _check_wrapper_tracked(rep, root)
    _check_wrapper_bytes(rep, root)
    _check_gitattributes(rep, root)
    interpreter = _find_interpreter(rep, root)
    if interpreter is not None:
        _check_pre_commit_module(rep, root, interpreter)
        _check_guard_actually_runs(rep, root, interpreter)
    _check_ownership_hazard(rep, root)
    _check_live_fire(rep, root)

    code = rep.exit_code()
    counts = {v: sum(1 for row in rep.rows if row[0] == v) for v in (PASS, FAIL, BLOCKED)}
    print(f"\n小计：PASS={counts[PASS]} FAIL={counts[FAIL]} BLOCKED={counts[BLOCKED]} → exit {code}")
    if code == EXIT_ALL_PASS:
        print("结论：GATE ACTIVE。提交必须不带 --no-verify；红了就去修文件，不是绕门禁。")
    elif code == EXIT_BLOCKED:
        print("结论：GATE BLOCKED —— 缺什么已逐条写明。只有此时允许 --no-verify，"
              "且提交信息要点名 scripts/check_hooks.py 报的这条 BLOCKED（docs/OPERATIONS.md 第 10 节）。")
    else:
        print("结论：GATE BROKEN —— 门禁没在跑。修钩子/配置，不要用 --no-verify 把这条藏起来。")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
