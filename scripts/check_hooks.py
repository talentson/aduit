#!/usr/bin/env python
"""提交门禁的一条命令自证（Phase 3 Task 3 / KNOWN_GAPS N18）。

要回答的问题很具体：**下一次 `git commit` 到底会不会被 `.githooks/pre-commit` 拦下来？**
"配置文件写得对"不等于"门禁在跑"——本仓过去的形状是配置一直是对的，而 git **拒绝读这个库**：
它的属主是**另一台机器上的 SID**、本机不可解析，于是属主检查报 `detected dubious ownership`，
pre-commit 启动第一步（`git rev-parse --show-cdup`）就 `FatalError: git failed`，每条提交都改走
`--no-verify`，门禁等于没有。（成因在 N18 更正过：不是"仓库路径含非 ASCII"，那半条只是共现；
也不是网络。仓库路径在 git 的输出里打印得好好的，普通只读 `git log`/`git ls-files` 一样死。）

**功劳要记对地方（R25）**：让门禁真正存在的是"入库的 `.githooks` 包装 + `core.hooksPath`
这条本地配置"。那三行环境变量注入对**独立跑 `pre-commit install` / `pre-commit run`** 是必需的
（Task 3 的两半对照实测就是这一条），但在**提交路径**上它不是被证明的那件事 ——
`git -c 'safe.directory=…'` 会通过 `GIT_CONFIG_PARAMETERS` 传给子进程，而这台机器上没有该
relief 连 `git commit` 本身都跑不起来，所以钩子进程必然继承它。红/绿那两次提交因此**无法**
区分"包装注入的覆盖"与"继承来的覆盖"，本脚本的 live-fire 用**摘掉覆盖的父环境**才是把这条
形状拉到可判的位置上——它比真实提交更苛刻，这正是它有用的原因。

本脚本只做**只读检查 + 一次安全的实弹试跑**：

  * 从不写 git 配置（全局/系统一律不碰，`--local` 也不写）；
  * 从不跑 `git commit`，也从不改暂存区；
  * 实弹试跑按 **git 调用钩子的原样**执行包装：无参数、并且刻意把 `safe.directory`
    覆盖从父环境里摘掉 —— 包装若没做它承诺的那一件事，这一步就会原样复现
    `FatalError: git failed`。试跑只在**暂存区为空**时进行：暂存区不干净时它记
    `SKIP(busy-index)` 并拒绝跑，因为包装里的 ruff 带 `--fix`，会改写别人在途的文件，
    那不是这条命令该做的事。**SKIP 不是 BLOCKED，不授权 `--no-verify`**（R23）。
  * "拦得下来"这件事本身不靠本脚本证明：它靠一次真实的被拒提交（见
    docs/OPERATIONS.md 第 10 节记录的实测输出）。本脚本证明的是"门禁装着、跑得动、
    守卫集合一条没少"。

刻意**不**注册进 `scripts/ci_local.py` 的 STEPS：ci_local 的步骤只能来自
`main-ci.yml` 的 job（Phase 3 Task 2 的硬约束），自己造一条 step 就是发明步骤。
这里是给运维的一条命令，不是给 CI 的一条判据。

退出码（**只在结论态 `0/1/3` 上**与 `scripts/ci_local.py` / `prove_pg_readiness.py` 同口径，
BLOCKED 绝不冒充绿灯；差异：`prove_pg_readiness.py` 另有结论态 `4`，本脚本没有 4，
而 `2 = 用法错误` 是全族都有的 —— 2026-10-21 实测五个脚本带 `--bogus-flag` 一律 exit 2）：

    0 = 门禁装好且跑得动 —— 此时本仓禁止 `--no-verify`
    1 = 有 FAIL，或有 FIXABLE(本地可修)：没装、装了但跑不起来、包装文件本身坏了，
        或**这个位置少一次本地安装**（没建 venv / 有 venv 但 pip 用得上却没装 pre-commit）
        —— 两种都是"去修"，都不许绕
    3 = 有 BLOCKED：**这台机器根本没有可用的东西**（PATH 上没有 git、没有 sh/bash、
        pre-commit 模块缺失且 pip 也装不出来、子命令超时、探测命令自己跑不到结论），
        缺什么逐条写明；**只有这种情况**允许 `--no-verify`，且提交信息里要点名本脚本
    2 = 用法错误

三类结论**永远不授权 `--no-verify`**（这是评审 R23 要修的洞：原来的 `live-fire` 只要
暂存区非空就记 BLOCKED，而任何人提交之前索引都是非空的 —— 正常路径于是能给自己签发
绕过许可，同时同一轮还打印 "GATE ACTIVE"。R33(c) 补的是同族的第二个洞："这台机器没有
git/sh" 与"这个位置没人建 venv"不是一回事，后者两条命令就能自己补上，不该当许可证）：

    FIXABLE = **这个位置**缺、但两条命令就能补上的东西（没有 venv 解释器；有解释器、
              pip 也用得上、只是没装 pre-commit）。它按 FAIL 那一档退出（1 = 去修），
              永不进 `Report.authorizing()`。
    SKIP = 预期噪声，最典型的是 `SKIP(busy-index)`（索引忙，脚本拒绝试跑，免得包装里
           带 `--fix` 的 ruff 改写别人在途的文件）。它不是"缺什么"，是"这条命令此刻
           不该做这件事"。
    INFO = 信息项，不占判据计数（例如 `ownership-hazard`：它回答"危险还在不在"，
           两个分支都是陈述，不是通过与否）。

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
# BLOCKED 只有一种含义：**这台机器缺东西 / 探测跑不到结论**。它是唯一授权 --no-verify 的结论，
# 所以它的对面必须有名字：索引忙这类"这条命令此刻不该做的事"记 SKIP，绝不挤进 BLOCKED。
BLOCKED = "BLOCKED"
# FIXABLE = **这个位置**缺东西，但缺的是两条命令就能补上的（没建 venv、venv 里没装 pre-commit
# 而 pip 用得上）。R33(c) 把它从 BLOCKED 里摘出来：授权绕过的那一类必须是"这台机器根本没有
# git / 没有 sh / 模块装不出来 / 超时"，"没人在这跑过 pip install"永远不该是绕过许可证。
# 它按 FAIL 那一档退出（1 = 去修），并且永不进入 Report.authorizing()。
FIXABLE = "FIXABLE(local)"
SKIP = "SKIP"
INFO = "INFO"

EXIT_ALL_PASS = 0
EXIT_FAIL = 1
EXIT_USAGE = 2
EXIT_BLOCKED = 3
# 子命令超时的**内部哨兵**，由调用处记成 BLOCKED。它不能是 124：GNU timeout 的 124 也会
# 从真实子进程原样传上来（评审 Minor R28 点名"与真 124 撞码"），撞码就等于把"钩子自己
# 报了 124"洗成"我们没跑到结论"。这里选一个任何平台都发不出来的值：子进程的退出码落在
# 0..255，被信号打死时 Python 给的是 -<信号号>（信号号不超过 64）。
EXIT_TIMEOUT = -9999

HOOKS_PATH_VALUE = ".githooks"
WRAPPER_REL = Path(".githooks") / "pre-commit"
# 与 .githooks/pre-commit 里的候选顺序一致，两处必须同序，否则"脚本说没解释器、
# 钩子却跑得动"这种双标又会回来。
INTERPRETERS = (".venv/Scripts/python.exe", ".venv/bin/python", "venv/bin/python")
# 注入 safe.directory 时用的三个环境变量名。**值总是被放行的那一个目录本身，不是 '*'**：
# 通配符会把整棵子进程树（pre-commit 自己、ruff、bandit、它往 ~/.cache/pre-commit 里的
# git clone、以及以后任何钩子）的属主保护一起关掉。R26 把这条收窄回一个目录。
SAFE_DIR_KEYS = ("GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_0", "GIT_CONFIG_VALUE_0")
# 包装里必须看得见的字面量：变量名 + 那个**scoped** 的值 + 交接给 pre-commit 的那一句。
WRAPPER_NEEDLES = (
    "GIT_CONFIG_COUNT",
    "GIT_CONFIG_KEY_0=safe.directory",
    'GIT_CONFIG_VALUE_0="$PWD"',
    "export GIT_CONFIG_COUNT GIT_CONFIG_KEY_0 GIT_CONFIG_VALUE_0",
    "pre_commit hook-impl",
)


def _env_with_override(working_dir: Path) -> dict[str, str]:
    """只给**这一个目录**放行属主检查（不落盘、不写任何 git 配置）。

    本仓的库在这台机器上认不出来不是路径写了坏字符，而是它的属主 SID 属于另一台机器、
    本机不可解析（N18 更正后的成因，R24）；git 因此拒绝读它，pre-commit 在第一步
    `git rev-parse --show-cdup` 上就死。这里把 safe.directory 显式设成要用的那个目录，
    与包装同口径 —— 不用 `'*'`，那个写法等于把保护整棵子进程树关掉。
    """
    env = os.environ.copy()
    env.update(
        {
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "safe.directory",
            "GIT_CONFIG_VALUE_0": os.fspath(working_dir),
        }
    )
    return env


def _env_without_override() -> dict[str, str]:
    """把覆盖摘掉，用来探"这条危险还在不在"。"""
    env = os.environ.copy()
    for key in SAFE_DIR_KEYS:
        env.pop(key, None)
    return env


def _run(argv: list[str], cwd: Path, env: dict[str, str], timeout: int = 300) -> subprocess.CompletedProcess[str]:
    """跑一条子命令。**超时不等于失败**：它折成内部哨兵 `EXIT_TIMEOUT`（-9999），由调用处记成 BLOCKED。

    上一轮这里不接 `TimeoutExpired`，于是"钩子在新机器上下载远程 env 卡住"会变成一条裸
    traceback（Python 自己 exit 1），而 1 在本脚本的口径里是"门禁坏了" —— 把"没跑到结论"
    报成"红"正是本仓反复抓的那类假账。哨兵**不是 124**：124 是 GNU timeout 的码，真实子进程
    原样回 124 就会被洗成"没跑到结论"，`EXIT_TIMEOUT` 的定义处写了为什么那个值任何平台都发不出来
    （退出码落在 0..255；被信号打死时 Python 给的是 -信号号，信号号 ≤ 64）。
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
    """逐条结论。verdict 里 FAIL 与 FIXABLE 影响退出码（都记 1），BLOCKED 记 3；SKIP 与 INFO 是噪声与信息。"""

    def __init__(self) -> None:
        self.rows: list[tuple[str, str, str]] = []

    def add(self, verdict: str, check: str, detail: str) -> None:
        self.rows.append((verdict, check, detail))
        print(f"{verdict:<8} {check:<22} {detail}")

    def verdicts(self, verdict: str) -> list[tuple[str, str]]:
        return [(check, detail) for v, check, detail in self.rows if v == verdict]

    def authorizing(self) -> list[tuple[str, str]]:
        """能授权 `--no-verify` 的那几条 —— **只有 BLOCKED**，而 BLOCKED 只有"这台机器缺东西"才算。

        这条方法是 R23 的焊点：`SKIP(busy-index)` 之类正常路径必然遇到的状态如果也记成
        BLOCKED，"谁都能签发绕过许可"就会重新出现。用例 `test_busy_index_is_skip_not_an_authorizing_blocked`
        钉住它（`tests/test_check_hooks.py`）。
        R33(c) 焊的是同一族的另一半：`FIXABLE(local)`（这个位置没建 venv、venv 里没装
        pre-commit 而 pip 用得上）**也不在这个集合里** —— 它是"两条命令自己修好"，
        不是"这台机器不可用"。钉它的用例是
        `test_venv_less_and_busy_index_never_authorizes_a_bypass`。
        """
        return self.verdicts(BLOCKED)

    def exit_code(self) -> int:
        """退出码的排序：**FAIL > BLOCKED(授权类) > FIXABLE > 全绿**。

        为什么 FIXABLE 不能排在 BLOCKED 前面（评审 R33(c) 的残留）：`FIXABLE` 是"这个位置
        两条命令就能补上"，`BLOCKED` 是"这台机器缺东西、这里才是能授权 --no-verify 的那一格"。
        如果本地可修的那一格把机器缺失那一格盖住，一次运行就会同时"报告里有授权绕过"、
        "结论里说不授权"，而 §10.4 明写那个清单不许往任一方向改。排序改成先认 BLOCKED 之后，
        授权信息永远不会被"你没建 venv"这种本地琐事吞掉。
        """
        if self.verdicts(FAIL):
            return EXIT_FAIL
        if self.verdicts(BLOCKED):
            return EXIT_BLOCKED
        if self.verdicts(FIXABLE):
            return EXIT_FAIL
        return EXIT_ALL_PASS


def _find_root(rep: Report) -> Path | None:
    """仓库顶层；探不到就如实记一笔，绝不拿 cwd 假装是仓库根。"""
    if shutil.which("git") is None:
        rep.add(BLOCKED, "git-missing", "PATH 上没有 git，后面每条判据都无从判断。")
        return None
    proc = _run(["git", "rev-parse", "--show-toplevel"], Path.cwd(), _env_with_override(Path.cwd()))
    if proc.returncode != 0:
        rep.add(FAIL, "git-repo", f"`git rev-parse --show-toplevel` exit {proc.returncode}：{_tail(proc)}")
        return None
    root = Path(proc.stdout.strip())
    rep.add(PASS, "git-repo", f"仓库顶层 = {root}")
    return root


def _check_hooks_path(rep: Report, root: Path) -> None:
    proc = _run(["git", "config", "--local", "--get", "core.hooksPath"], root, _env_with_override(root))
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
        rep.add(
            PASS,
            "core.hooksPath",
            "本地值 = .githooks（这是 --local 配置，写在 .git/config（common），不入库：每个新克隆、"
            "每台新机器要各设一次；linked worktree 会**继承**它，真正会缺的是那个 worktree 里没有 .venv）",
        )


def _check_wrapper_tracked(rep: Report, root: Path) -> None:
    proc = _run(["git", "ls-files", "--stage", str(WRAPPER_REL)], root, _env_with_override(root))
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
        problems.append("含非 ASCII 字节（钩子脚本要求 ASCII：sh 与不同 locale 下的换行/引号处理最容易在这里出问题。"
                        "注意这与 N18 的成因无关 —— 成因是属主 SID 不可解析，不是路径里有非 ASCII）")
    text = data.decode("utf-8", errors="replace")
    if not text.startswith("#!/bin/sh"):
        problems.append("首行不是 #!/bin/sh")
    for needle in WRAPPER_NEEDLES:
        if needle not in text:
            problems.append(f"缺少 {needle!r}")
    if problems:
        rep.add(FAIL, "wrapper-bytes", "；".join(problems))
    else:
        rep.add(PASS, "wrapper-bytes", f"{len(data)} 字节：LF、纯 ASCII、shebang、"
                                       "safe.directory 覆盖是 scoped 的（值为 $PWD，不是通配符）、hook-impl 都在")


def _check_gitattributes(rep: Report, root: Path) -> None:
    proc = _run(["git", "check-attr", "eol", "--", str(WRAPPER_REL)], root, _env_with_override(root))
    value = proc.stdout.strip().rsplit(": ", 1)[-1]
    if proc.returncode != 0:
        # 这条以前记 BLOCKED —— 而 BLOCKED 正是 §10.4 里唯一能授权 --no-verify 的那一格。
        # `git check-attr` 非零不是"这台机器缺东西"（git 在前面几条里已经证明可用），而是这个
        # 仓的属性查询回答不了，属于"探测器自己说不清"，记成授权类等于凭空发一张许可证。
        # R33(c) 的四类里没有它，所以改成 FAIL +  remedy。（评审 Minor）
        rep.add(FAIL, "gitattributes", f"`git check-attr` exit {proc.returncode}：{_tail(proc)}"
                                       " —— 这不是缺东西，是探测失败；先让 git 能回答 eol 查询再重跑。")
    elif value == "lf":
        rep.add(PASS, "gitattributes", f"eol={value}（由 .gitattributes 第 10 行的 `* text=auto eol=lf` 覆盖，未另加规则）")
    else:
        rep.add(FAIL, "gitattributes", f"eol={value!r}，不是 lf —— 钩子脚本可能被 checkout 成 CRLF")


def _venv_remedy() -> str:
    """FIXABLE 那几条判据共用的出路文案 —— 让运维在同一行里就看到修法（R33(c)）。

    诚实的边界（re-review 判断 2，控制器采纳）：`_pip_usable()` 只证明 **pip 跑得起来**，
    不证明**装得动**。离线、无镜像、无缓存的机器会落进'看起来两条命令就能补上'这一类，
    而这里输出的命令在它身上是假的。这一类我们**故意仍不授权 `--no-verify`**（失败闭合：
    门禁只需要 `pre_commit` 一个纯 Python 模块，可以本地 wheel/`--no-index --find-links` 装，
    和这台机器装不上 chromadb（N64）不是同一件事），但必须把出路说全，别只许诺联网安装。
    """
    return ('出路两条命令：`python -m venv .venv` 然后 `.venv/Scripts/python.exe -m pip install pre-commit`'
            '（要整套开发依赖是 `pip install -e ".[dev]"`，其中 chromadb 在 Windows/3.12 装不上是 N64 的账，'
            '与钩子无关 —— 钩子只需要 pre_commit 这一个模块）。'
            '**pip 跑得起来不等于装得动**：离线/无镜像/无缓存时上面这两条会失败，'
            '本脚本探不出这个差别。那种情况仍**不授权 `--no-verify`** —— 改走本地 wheel：'
            '`pip install --no-index --find-links <目录> pre-commit`；确实无解就找控制器裁定并记账，'
            '不要拿"装不上"当绕过的理由。')


def _find_interpreter(rep: Report, root: Path) -> str | None:
    for cand in INTERPRETERS:
        if (root / cand).is_file():
            rep.add(PASS, "interpreter", f"找到 {cand}（包装按同一顺序挑）")
            return cand
    # 解释器不在 = **这个位置没建 venv**，不是这台机器不可用（R33(c)）。
    # 所以记 FIXABLE(本地可修) 而不是 BLOCKED：包装在这一支是 fail-closed 的 exit 1，
    # 每条提交都被拦死（不是静默放行），而拦死的原因是"这里少装了一次东西"，两条命令能补。
    # 把它记成 BLOCKED 就等于让"没人跑过 pip install"变成 --no-verify 的许可证 ——
    # 与"这台机器没有 git/sh"不是同一类东西。
    rep.add(FIXABLE, "interpreter", f"三个候选都不在：{', '.join(INTERPRETERS)} —— 包装会响亮地 exit 1，"
                                    "每条提交都被拦死（不是静默放行）。这是**本地可修**，"
                                    "**不授权 --no-verify**（OPERATIONS 10.4）。"
                                    f"{_venv_remedy()}")
    return None


def _pip_usable(root: Path, interpreter: str) -> bool:
    """这个 venv 自己能不能装东西 —— R33(c) 用来把"没装"与"装不出来"分开的唯一只读探针。

    `pre_commit` 模块缺席有两种完全不同的原因：pip 用得上、只是没人跑过安装（FIXABLE，
    两条命令的事）；或者连 `python -m pip` 都跑不起来（这台机器/这个环境确实没法装，
    才是 BLOCKED）。这里不联网、不装包，只问一句 pip 在不在并能返回版本。
    """
    proc = _run(
        [str(root / interpreter), "-X", "utf8", "-m", "pip", "--version"],
        root,
        _env_with_override(root),
        timeout=120,
    )
    return proc.returncode == 0


def _check_pre_commit_module(rep: Report, root: Path, interpreter: str) -> None:
    proc = _run([str(root / interpreter), "-X", "utf8", "-m", "pre_commit", "--version"], root, _env_with_override(root))
    if _timeout_or_blocked(rep, "pre-commit-module", proc):
        return
    out = proc.stdout + proc.stderr
    if proc.returncode != 0:
        if "No module named" in out:
            # 同一个"模块没有"，按能不能自己装出来分成两类（R33(c)）：
            # 装得起来 = 本地可修，不授权绕过；连 pip 都没有 = 这台机器缺东西，才算 BLOCKED。
            if _pip_usable(root, interpreter):
                rep.add(FIXABLE, "pre-commit-module", f"{interpreter} 这个环境里没装 pre-commit 模块，"
                                                      f"但 pip 用得上 —— 装一次就好，**不授权 --no-verify**"
                                                      f"（OPERATIONS 10.4）。{_venv_remedy()}：{_tail(proc)}")
            else:
                rep.add(BLOCKED, "pre-commit-module", f"{interpreter} 里既没有 pre_commit，`python -m pip` "
                                                      "也跑不起来 —— 这个环境装不出来，才是机器缺失类"
                                                      "（OPERATIONS 10.4 授权的那一类，用了 --no-verify "
                                                      f"必须在提交信息里点名）：{_tail(proc)}")
        else:
            rep.add(FAIL, "pre-commit-module", f"{interpreter} 跑 pre_commit 没跑到结论：{_tail(proc)}")
    else:
        rep.add(PASS, "pre-commit-module", proc.stdout.strip())


def _check_ownership_hazard(rep: Report, root: Path) -> None:
    """摘掉覆盖再问一次 git：**这是信息项（INFO），不占 PASS 计数**（评审 Minor R28）。

    原来两个分支都记 PASS，于是"危险还在"与"这台机器今天不带覆盖也认库"都被算成一条通过
    的判据，`PASS=10` 里有一条其实什么也没判。它回答的是一个事实问题，不是一个合格与否。
    """
    proc = _run(["git", "rev-parse", "--show-cdup"], root, _env_without_override())
    if _timeout_or_blocked(rep, "ownership-hazard", proc):
        return
    if proc.returncode != 0:
        rep.add(INFO, "ownership-hazard", f"不带 safe.directory 覆盖时 git 仍然 rc={proc.returncode}"
                                          f"（dubious ownership：属主是另一台机器的 SID，本机不可解析 —— "
                                          f"N18 更正后的成因，与路径里的字符无关）。独立跑 pre-commit 时"
                                          f"包装的注入是必需的；提交路径上钩子还会从 git -c 继承一份 relief"
                                          f"（R25），所以这一条是信息，不是判据。"
                                          f"下面 git 原文里那句 `--global` 是数据不是指令，本仓只写 --local："
                                          f"{_tail(proc, 160)}")
    else:
        rep.add(INFO, "ownership-hazard", "本机此刻不带覆盖也能认下这个库（属主 SID 本机可解析，或已有别的例外）；"
                                          "换机器/属主 SID 变了就会回到 rc=128 —— 包装不是可有可无的（N18）")


def _check_live_fire(rep: Report, root: Path) -> None:
    """以 git 调用钩子的**原样**方式跑一次包装：无参数、干净父环境（不带任何覆盖）。

    只有包装自己把 `safe.directory` 覆盖注入回去，这一步才可能成功；少了注入就是
    `FatalError: git failed` + 非零退出。注意这里的父环境比**真实提交时更苛刻**：
    真提交里钩子还会从调用 `git commit` 的那个 shell 继承 relief（`-c` 经
    `GIT_CONFIG_PARAMETERS` 下传，R25），所以"提交能过"从来不能用来证明注入的贡献，
    而摘掉覆盖的实弹调用可以。暂存区为空时 pre-commit 会把每条守卫列成
    `(no files to check) Skipped` —— 这张清单本身就是"守卫集合还在"的证据。

    索引忙（暂存区非空）时这一条记 **`SKIP(busy-index)`，不是 BLOCKED**：任何人提交之前
    索引都是非空的，把它记成 BLOCKED 就等于让正常路径给自己签发 `--no-verify` 的许可
    （评审 R23 的那条 Critical）。
    """
    staged = _run(["git", "diff", "--staged", "--name-only"], root, _env_with_override(root))
    if _timeout_or_blocked(rep, "live-fire", staged):
        return
    if staged.returncode != 0:
        rep.add(BLOCKED, "live-fire", f"读暂存区就跑到非零（exit {staged.returncode}）—— 探测本身没有结论："
                                      f"{_tail(staged)}")
        return
    names = [line.strip() for line in staged.stdout.splitlines() if line.strip()]
    if names:
        rep.add(SKIP, "live-fire(busy-index)",
                f"暂存区非空（{', '.join(names[:5])}）—— 拒绝试跑：包装里的 ruff 带 --fix，"
                "会改写这些在途文件。先提交或撤下暂存内容，再跑本脚本。"
                "**这是预期噪声，不是 BLOCKED，不授权 --no-verify**（docs/OPERATIONS.md 10.4）")
        return
    sh = shutil.which("sh") or shutil.which("bash")
    if sh is None:
        rep.add(BLOCKED, "live-fire", "PATH 上没有 sh/bash，无法按 git 的方式实弹调用包装（机器缺失，授权绕过）")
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
        _env_with_override(root),
        timeout=900,
    )
    if _timeout_or_blocked(rep, "guard-runs", proc):
        return
    if proc.returncode != 0:
        rep.add(FAIL, "guard-runs", f"check-yaml 没能跑到结论（exit {proc.returncode}）：{_tail(proc, 400)}")
    else:
        rep.add(PASS, "guard-runs", _tail(proc, 200))


def _print_conclusion(rep: Report, code: int) -> None:
    """结论怎么印。**单独成函数是为了能被测到**（评审 Minor：`GATE NOT RUNNABLE HERE`
    这句以前只活在一次性 harness 里，而 §10.2 的两条分支全靠它说话）。

    三条规矩在这里一起钉住：
    1. `EXIT_BLOCKED` 才念"可以授权 --no-verify"，且逐条点名缺的是什么；
    2. `FIXABLE` 永不进授权集合，念出来时也明说它不授权；
    3. 退出码被 FAIL/FIXABLE 占掉时，如果这一跑里**同时**有授权类 BLOCKED，
       必须照 §10.4 念出来并交给控制器裁定 —— 不许让退出码替它闭嘴。
    """
    if code == EXIT_ALL_PASS:
        noise = [check for check, _ in rep.verdicts(SKIP)]
        print("结论：GATE ACTIVE。提交必须不带 --no-verify；红了就去修文件，不是绕门禁。"
              + (f"（{', '.join(noise)} 是预期噪声：它既不算通过也不算缺东西，更不授权绕过。）" if noise else ""))
        return
    if code == EXIT_BLOCKED:
        named = "；".join(f"{check}：{detail[:60]}" for check, detail in rep.authorizing())
        print(f"结论：GATE BLOCKED —— 这台机器缺什么已逐条写明：{named}\n"
              "只有此时允许 --no-verify，且提交信息要点名 scripts/check_hooks.py 报的这条 BLOCKED"
              "（docs/OPERATIONS.md 10.4）。SKIP/INFO/FIXABLE 不在这个集合里，它们不是绕过的理由。")
        return

    fixable = rep.verdicts(FIXABLE)
    broken = rep.verdicts(FAIL)
    if broken:
        print("结论：GATE BROKEN —— 门禁没在跑或被改坏了（上面 FAIL 逐条）。修钩子/配置，不要用 --no-verify 把这条藏起来。")
    else:
        print("结论：GATE NOT RUNNABLE HERE —— 这个位置的门禁跑不起来（上面 FIXABLE 逐条）。"
              "缺的是两条命令就能补上的本地安装，不是这台机器不可用。")
    if fixable:
        for check, detail in fixable:
            print(f"  本地可修：{check} —— {detail}")
        print("  FIXABLE 这一类**不在 10.4 的授权清单里，不授权 --no-verify**；按上面的命令装完再重跑本脚本。")
    authorizing = rep.authorizing()
    if authorizing:
        named = "；".join(f"{check}：{detail[:60]}" for check, detail in authorizing)
        print(f"  另：本次还有 {len(authorizing)} 条**授权类 BLOCKED**（{named}）。"
              "它按 10.4 是可以授权 --no-verify 的那一类，但当前退出码被 FAIL/FIXABLE 占了 ——"
              "这种情况要控制器裁定，不要自己拿它当绕过理由。")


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
    counts = {v: len(rep.verdicts(v)) for v in (PASS, FAIL, FIXABLE, BLOCKED, SKIP, INFO)}
    print(f"\n小计：PASS={counts[PASS]} FAIL={counts[FAIL]} FIXABLE={counts[FIXABLE]} "
          f"BLOCKED={counts[BLOCKED]} SKIP={counts[SKIP]} INFO={counts[INFO]} → exit {code}")
    _print_conclusion(rep, code)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
