r"""干净检出判据：同一份提交，在一棵**没有开发库**的树里跑出来的是什么（D6 / 2026-10-25）。

为什么需要常驻的一条：2026-10-25 之前，"工作树全绿"和"干净检出跑不绿"两件事同时为真，
而前者是所有人报数用的口径 —— 差别只在"这台机器此刻有没有那个被 md5 钉住的 `data/audit.db`"。
这件事靠某人某晚心血来潮建一棵 worktree 才发现，下次就会忘。本脚本把那个动作变成判据。

判据是四件事，缺任何一件都不算绿：

1. **名单外的红 ⇒ exit 1**。已知红的集合显式写在 `scripts/fresh_checkout_known_reds.json`，
   每条必须带 `reason`；出现名单外的失败/错误，或名单里的某条**变绿了**（⇒ 有人偷偷放宽了
   用例，那比红更糟），都判红。
2. **名单本身不许变长**：条目数超过 `MAX_KNOWN_REDS` 直接 exit 1 —— "把新红登记进去"
   是最省事的消音方式，这条把它变成需要改脚本常量、因此需要一次评审的动作。
3. **造库陷阱必须一声不响**：干净树里 `data/audit.db` 开局不存在，所以 conftest 会武装它。
   输出里出现「抓到」⇒ 还有用例把真实路径当靶，exit 1（并原样印出被点名的用例）。
   输出里既没「抓到」也没「已武装，本趟未触发」⇒ 陷阱压根没武装，那这棵树不是我以为的
   那棵树，读数不可信 ⇒ 也 exit 1。
4. **不许拿跳过消音**：`max_skipped` 是名单文件里显式登记的跳过上限，观测值超过它就 exit 1。
   这条是 2026-10-25 自己挣来的：HUSH 那三条在干净树上红过之后被改成"可见的未验证"，
   而"把红改成 skip"如果没人看着，就是下一个假绿入口。

退出码：0 = 三件都成立；1 = 判据红（含名单本身不合法：无理由 / 条目数超上限）；
2 = 没能真正执行（缺 git / 建不出 worktree / 超时 / 那棵树不干净 / 那棵树里已经有开发库）
—— 与 `scripts/ci_local.py` 同一口径，BLOCKED 永远不等于通过。

用法（仓库根，用仓库那个 venv）：
    .venv/Scripts/python.exe -X utf8 scripts/prove_fresh_checkout_tests.py
    .venv/Scripts/python.exe -X utf8 scripts/prove_fresh_checkout_tests.py --worktree D:/tmp/cwt
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
KNOWN_REDS_FILE = REPO / "scripts" / "fresh_checkout_known_reds.json"
MAX_KNOWN_REDS = 4
SUITE_CMD = ["-m", "pytest", "tests/", "-m", "not slow", "-q", "--no-header", "-rA"]
TIMEOUT_S = 3600
TRIPWIRE_CAUGHT = "[N71 造库陷阱] 抓到"
TRIPWIRE_QUIET = "已武装，本趟未触发"
SUMMARY_RE = re.compile(r"(\d+) (passed|failed|errors?|skipped|deselected|xfailed|xpassed)")
SHORT_RE = re.compile(r"^ERROR\s+(\S+)|^FAILED\s+(\S+)", re.M)


def run(argv: list[str], cwd: Path | None = None, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, cwd=str(cwd) if cwd else None, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT_S)


def git_env() -> dict[str, str]:
    """给被 spawn 的 git 注入 safe.directory —— 仓库在非 ASCII 盘、属另一个 SID。

    这台机器上 `git -C D:/工作/audit` 不带这个参数会死在 "dubious ownership"；
    全局配置不许动，所以只给子进程注入（见 AGENTS/CLAUDE 里那条硬规则）。
    """
    env = dict(os.environ)
    env.update(
        {
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "safe.directory",
            "GIT_CONFIG_VALUE_0": REPO.as_posix(),
            "PYTHONIOENCODING": "utf-8",
        }
    )
    return env


def head_sha() -> str:
    proc = run(["git", "rev-parse", "HEAD"], cwd=REPO, env=git_env())
    if proc.returncode != 0:
        raise RuntimeError(f"git rev-parse HEAD 失败（rc={proc.returncode}）：{proc.stderr.strip()[:300]}")
    return proc.stdout.strip()


def make_worktree(dest: Path, sha: str) -> None:
    if dest.exists():
        raise RuntimeError(f"worktree 目标已存在，拒绝复用一棵我不了解的树：{dest}")
    proc = run(["git", "worktree", "add", "--detach", str(dest), sha], cwd=REPO, env=git_env())
    if proc.returncode != 0:
        raise RuntimeError(f"git worktree add 失败（rc={proc.returncode}）：{(proc.stderr or proc.stdout).strip()[:400]}")


def assert_really_clean(dest: Path) -> None:
    """这棵树必须真的等于那份提交 —— 否则测的就不是"干净检出"。"""
    proc = run(["git", "status", "--porcelain"], cwd=dest, env=git_env())
    if proc.returncode != 0:
        raise RuntimeError(f"git status 失败（rc={proc.returncode}）：{proc.stderr.strip()[:300]}")
    tracked = [line for line in proc.stdout.splitlines() if line.strip()]
    if tracked:
        raise RuntimeError(f"worktree 里有被跟踪文件的改动，这不是一棵干净检出：{tracked[:10]}")


def assert_imports_resolve_here(dest: Path, python: str) -> str:
    """`import app` 必须解析到**这棵树**，不然测的是仓库里那棵带的代码（editable 安装的
    路径钩子正是这种"看着是干净树、跑的却是别处代码"的形状）。返回实际解析到的文件。"""
    code = "import app, pathlib; print(pathlib.Path(app.__file__).resolve().as_posix())"
    proc = run([python, "-X", "utf8", "-c", code], cwd=dest, env=git_env())
    if proc.returncode != 0:
        raise RuntimeError(f"在 worktree 里 import app 失败（rc={proc.returncode}）：{(proc.stderr or proc.stdout).strip()[:300]}")
    resolved = proc.stdout.strip().splitlines()[-1].replace("\\", "/")
    here = dest.resolve().as_posix().replace("\\", "/")
    if not resolved.startswith(here):
        raise RuntimeError(f"app 解析到了别处：{resolved} 不在 {here} 之下 —— 这趟读数量的不是这棵树")
    return resolved


def load_known_reds() -> tuple[dict[str, str], int]:
    if not KNOWN_REDS_FILE.exists():
        raise RuntimeError(f"缺 {KNOWN_REDS_FILE}：名单必须由人显式登记（文件不存在 ≠ 名单为空）")
    try:
        raw = json.loads(KNOWN_REDS_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        # JSONDecodeError 是 ValueError 的子类 —— 不重新包装的话主函数会把它读成"判据红"，
        # 而一个坏文件根本没跑过任何测试，它只能是 BLOCKED。
        raise RuntimeError(f"{KNOWN_REDS_FILE.name} 不是合法 JSON：{exc}") from exc
    if not isinstance(raw, dict):
        raise RuntimeError(f"{KNOWN_REDS_FILE.name} 顶层必须是对象（拿到的是 {type(raw).__name__}）")
    entries = raw.get("known_reds")
    if not isinstance(entries, dict):
        raise RuntimeError(f"{KNOWN_REDS_FILE.name} 里必须有一个对象形的 known_reds（拿到的是 {type(entries).__name__}）")
    fence = raw.get("max_skipped")
    if not isinstance(fence, int) or isinstance(fence, bool) or fence < 0:
        raise RuntimeError(
            f"{KNOWN_REDS_FILE.name} 里必须有非负整数 max_skipped —— "
            "跳过集合不设上限，就等于给『把红改成跳过』留了一扇没人看的门"
        )
    out: dict[str, str] = {}
    for key, value in entries.items():
        if not str(value).strip():
            raise ValueError(f"名单里 {key} 没有 reason —— 每条已知红都必须说清为什么算已知")
        out[key] = str(value)
    if len(out) > MAX_KNOWN_REDS:
        raise ValueError(f"名单有 {len(out)} 条，超过上限 {MAX_KNOWN_REDS}：登记新红不是消音的手段")
    return out, fence


def parse_counts(text: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    lines = [line for line in text.splitlines() if SUMMARY_RE.search(line)]
    if not lines:
        raise RuntimeError("输出里没有 pytest 的汇总行 —— 这次运行根本没跑到结论，不算读数")
    for match in SUMMARY_RE.finditer(lines[-1]):
        counts[match.group(2).rstrip("s")] = int(match.group(1))
    return counts


def parse_failing(text: str) -> list[str]:
    marker = "short test summary info"
    tail = text[text.index(marker) :] if marker in text else text
    nodeids: list[str] = []
    for line in tail.splitlines():
        match = SHORT_RE.match(line.strip())
        if match:
            nodeid = (match.group(1) or match.group(2)).split(" - ")[0]
            nodeids.append(nodeid)
    return sorted(set(nodeids))


def main() -> int:
    parser = argparse.ArgumentParser(description="同一份提交在干净检出里跑不绿的那些条，必须逐条对上名单")
    parser.add_argument("--worktree", default="", help="worktree 落点（默认系统临时目录下的新目录）")
    parser.add_argument("--keep", action="store_true", help="跑完不删 worktree（默认删）")
    parser.add_argument("--python", default=sys.executable, help="套件用哪个解释器（默认本脚本自己那个）")
    parser.add_argument("--out", default="", help="把干净树那趟套件的合并输出另存一份（读数的原件）")
    args = parser.parse_args()

    try:
        known, max_skipped = load_known_reds()
    except ValueError as exc:
        # 名单本身不合法（无理由 / 变长）是**判据红**，不是"没跑成"：它正是有人想消音的形状。
        print(f"判据红：{exc}")
        return 1
    except RuntimeError as exc:
        print(f"BLOCKED：{exc}")
        return 2

    try:
        sha = head_sha()
        # 不能直接用 tempfile.mkdtemp()：它**会把目录建出来**，而 `make_worktree` 对
        # "已存在的目标"一律拒绝（那是"我不了解这棵树"的防线，不是可以绕过的实现细节）。
        # 2026-10-25 第一次真跑就红在这上面：默认路径 100% BLOCKED。
        dest = (
            Path(args.worktree)
            if args.worktree
            else Path(tempfile.gettempdir()) / f"audit_fresh_checkout_{sha[:12]}_{os.getpid()}"
        )
    except RuntimeError as exc:
        print(f"BLOCKED：{exc}")
        return 2

    created_here = not args.worktree
    print(f"提交: {sha}")
    print(f"检出: {dest}")
    print(f"名单: {len(known)} 条已知红，跳过上限 {max_skipped}")
    try:
        try:
            make_worktree(dest, sha)
            assert_really_clean(dest)
            resolved_app = assert_imports_resolve_here(dest, args.python)
        except RuntimeError as exc:
            print(f"BLOCKED：{exc}")
            return 2
        print(f"app 解析到: {resolved_app}")

        dev_db = dest / "data" / "audit.db"
        if dev_db.exists():
            print("BLOCKED：这棵检出里居然有 data/audit.db —— 造库陷阱的前提没了，读数没有意义")
            return 2

        env = git_env()
        env.pop("DATABASE_URL", None)  # 干净机器上不该有；有就该让 conftest 去钉
        try:
            proc = run([args.python, "-X", "utf8", *SUITE_CMD], cwd=dest, env=env)
        except subprocess.TimeoutExpired:
            print(f"BLOCKED：套件超过 {TIMEOUT_S}s 没跑完")
            return 2
    finally:
        if not args.keep and created_here and dest.exists():
            run(["git", "worktree", "remove", "--force", str(dest)], cwd=REPO, env=git_env())
            shutil.rmtree(dest, ignore_errors=True)
            run(["git", "worktree", "prune"], cwd=REPO, env=git_env())

    text = (proc.stdout or "") + "\n" + (proc.stderr or "")
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8", newline="\n")
        print(f"原始输出: {args.out}")
    counts = parse_counts(text)
    failing = parse_failing(text)
    print(f"读数: {counts}  pytest rc={proc.returncode}")

    verdict = 0
    unexpected = sorted(set(failing) - set(known))
    revived = sorted(set(known) - set(failing))
    if unexpected:
        verdict = 1
        print(f"判据红：{len(unexpected)} 条名单外的失败/错误")
        for nodeid in unexpected:
            print(f"  新增  {nodeid}")
    if revived:
        verdict = 1
        print(f"判据红：{len(revived)} 条登记过的已知红**变绿了**（放宽用例的典型形状）")
        for nodeid in revived:
            print(f"  转绿  {nodeid}  ← 名单写的是：{known[nodeid]}")
    observed_skips = counts.get("skipped", 0)
    if observed_skips > max_skipped:
        verdict = 1
        print(
            f"判据红：跳过从上限 {max_skipped} 涨到 {observed_skips} —— "
            "把红改成 pytest.skip 是最省力的消音，所以跳过集合必须有上限，且上限要人来抬"
        )
    if TRIPWIRE_CAUGHT in text:
        verdict = 1
        print("判据红：造库陷阱响了 —— 还有用例在干净检出里把真实路径当靶")
        for line in text.splitlines():
            if TRIPWIRE_CAUGHT in line:
                print(f"  {line.strip()}")
    elif TRIPWIRE_QUIET not in text:
        verdict = 1
        print(f"判据红：输出里既没有「{TRIPWIRE_CAUGHT}」也没有「{TRIPWIRE_QUIET}」——"
              "陷阱没武装 ⇒ 这棵树不是我以为的那棵树，读数不可信")

    if verdict == 0:
        print(
            f"绿：观测红 {len(failing)} 条且全在名单内，跳过 {observed_skips} ≤ 上限 {max_skipped}，"
            "造库陷阱已武装且全程未触发"
        )
    return verdict


if __name__ == "__main__":
    raise SystemExit(main())
