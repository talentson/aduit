r"""干净检出判据：同一份提交，在一棵**没有开发库**的树里跑出来的是什么（D6 / 2026-10-25）。

为什么需要常驻的一条：2026-10-25 之前，"工作树全绿"和"干净检出跑不绿"两件事同时为真，
而前者是所有人报数用的口径 —— 差别只在"这台机器此刻有没有那个被 md5 钉住的 `data/audit.db`"。
这件事靠某人某晚心血来潮建一棵 worktree 才发现，下次就会忘。本脚本把那个动作变成判据。

判据是六件事，缺任何一件都不算绿：

1. **名单外的红 ⇒ exit 1**。已知红的集合显式写在 `scripts/fresh_checkout_known_reds.json`，
   每条必须带 `reason`；出现名单外的失败/错误，或名单里的某条**变绿了**（⇒ 有人偷偷放宽了
   用例，那比红更糟），都判红。
2. **名单本身不许变长**：条目数超过 `MAX_KNOWN_REDS` 直接 exit 1 —— "把新红登记进去"
   是最省事的消音方式，这条把它变成需要改脚本常量、因此需要一次评审的动作。
3. **造库陷阱必须一声不响**：干净树里 `data/audit.db` 开局不存在，所以 conftest 会在
   **模块 import 时**就武装它（复审反例 E：晚到会话 fixture 才武装，会被收集期的造库当成基线）。
   输出里出现「抓到」⇒ 还有用例把真实路径当靶；出现「收尾时该文件存在而没有任何点名」⇒
   它出现在最后一条用例之后；两句都没有 ⇒ 陷阱压根没武装，这棵树不是我以为的那棵树。
   三种都 exit 1。
4. **不许拿跳过消音**：`max_skipped` 管基数，`skip_locations` 管**身份**
   （哪个文件哪一行跳了几条）。两者都要对上：多跳、少跳、"换成别家 3 条"都 exit 1。
   这条是 2026-10-25 自己挣来的：HUSH 那三条在干净树上红过之后被改成"可见的未验证"，
   而"把红改成 skip"如果没人看着，就是下一个假绿入口；复审又指出**只数基数**
   连"换了谁跳"都看不见。
5. **这趟真的跑了那批用例**：`collected N items` 必须等于登记的 `expected_selected`，
   且 `执行 + 排除 == 收集`。复审反例 G：一次 `-k`/`-m`/addopts 失误让 1838 条里只跑 18 条，
   前四条全部满意地打"绿"。**这是本轮最贵的一条** —— 没有它，"判据有牙"这句话
   在"用例集缩水"这个方向上是橡皮图章。
6. **副作用要逐文件登记**：跑前对整棵树做一次路径快照，跑完再做一次，差集里每一项都必须在
   `known_side_effects` 前缀名单里，否则 exit 1。复审 E 条量到干净检出跑一趟会长出
   `data/.secret_key`、`data/.startup_report`、`data/chroma/` 这类"不提交但会留下"的东西，
   而 `git status` 不带 `--ignored` 永远看不见它们；用 `--ignored` 粗看又会被 git 把整个
   被忽略目录折成一行（`!! data/`）—— 所以这条改成**前后快照逐文件比**，登记了前缀也不瞎。

退出码：0 = 六件都成立；1 = 判据红（含名单本身不合法：无理由 / 条目数超上限 / 缺必填字段）；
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
TRIPWIRE_LATE = "已武装，但收尾时该文件存在而没有任何点名"
SUMMARY_RE = re.compile(r"(\d+) (passed|failed|errors?|skipped|deselected|xfailed|xpassed)")
COLLECTED_RE = re.compile(r"collected (\d+) items")
XDIST_COLLECTED_RE = re.compile(r"^\s*(?:\d+ workers? )?\[(\d+) items\]", re.MULTILINE)
SHORT_RE = re.compile(r"^ERROR\s+(\S+)|^FAILED\s+(\S+)", re.M)
SKIPPED_RE = re.compile(r"^SKIPPED \[(\d+)\] ([^\s]+\.py:[0-9]+): ")


def run(argv: list[str], cwd: Path | None = None, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, cwd=str(cwd) if cwd else None, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT_S)


IPV6_NO_PROXY_FORMS = ("[::1]", "::1")


def sanitized_no_proxy(value: str | None) -> str:
    """只删掉 httpx 解析不了的 IPv6 写法，其余豁免条目照原样带走。

    实测（N109）：`NO_PROXY` 含 `[::1]` 或裸 `::1` 时，httpx 0.28 在**任何**真发 HTTP 的请求上
    抛 `InvalidURL: Invalid port: ':1]'` —— 那串 `:1]` 是 `[::1]` 的子串，跟被请求的 URL 无关，
    所以拿报错文字去找 URL 拼接一定找错文件。判据跑的那棵树里，HUSH 生命周期一族就是真发 HTTP。

    为什么不整串替换成 `localhost,127.0.0.1`：那是替使用者重设网络策略。这里只摘掉两种
    httpx 读不动的形态，域名与网段豁免一律保留；摘了什么都印出来，不静默改。
    """
    if not value:
        return "localhost,127.0.0.1"
    kept = [p.strip() for p in value.split(",") if p.strip() and p.strip() not in IPV6_NO_PROXY_FORMS]
    for must in ("localhost", "127.0.0.1"):     # 回环必须豁免：判据与用例全打在 127.0.0.1 上
        if must not in kept:
            kept.append(must)
    return ",".join(kept)


def git_env() -> dict[str, str]:
    """给被 spawn 的 git/pytest 注入 safe.directory 与可复现的代理豁免。

    这台机器上 `git -C D:/工作/audit` 不带 safe.directory 会死在 "dubious ownership"；
    全局配置不许动，所以只给子进程注入（见 AGENTS/CLAUDE 里那条硬规则）。
    `NO_PROXY` 的处理见 `sanitized_no_proxy` —— 不归一，这趟"绿"就只在代理形状恰好对的机器上成立。
    """
    env = dict(os.environ)
    noproxy = sanitized_no_proxy(env.get("NO_PROXY") or env.get("no_proxy"))
    env.update(
        {
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "safe.directory",
            "GIT_CONFIG_VALUE_0": REPO.as_posix(),
            "PYTHONIOENCODING": "utf-8",
            "NO_PROXY": noproxy,
            "no_proxy": noproxy,
        }
    )
    return env


def pytest_temproot_for(dest: Path, sha: str) -> Path:
    """那趟套件的 basetemp 该落在哪儿 —— 纯函数，好单独证伪。

    为什么不是系统临时目录：第 10 趟（HEAD 36072bd）在 `%TEMP%` 被清扫器中途啃掉之后
    报了 122 条名单外红，两类根错误都是 `FileNotFoundError`
    （`Temp\\pytest-of-admin\\pytest-1435` 与判据自建的 worktree 本身），
    读起来像"整库回归"，实际上一条代码都没变。
    为什么不是 worktree **里面**：`tree_snapshot` 是按"这棵树新增了哪些文件"来判副作用的，
    basetemp 放在里面就会每次自己造出名单外副作用。
    ⇒ 放在 worktree 的**旁边**：`--worktree` 指到仓外时，basetemp 跟着出去，
    判据不再依赖系统临时目录活多久。
    """
    return dest.parent / f"pytest_root_{sha[:12]}"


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


def load_registry() -> dict[str, object]:
    """读名单。缺字段 ⇒ BLOCKED（这份名单还没被任何人量过），字段不合法/名单想消音 ⇒ 判据红。

    D6 复审 R1 之后多了三项，每项都对应一个**当时真实存在的静默通过**：
      * `expected_selected` —— 复审反例 G：`-k`/`-m` 一次失误让 1838 条里只跑 18 条，
        判据照样打"绿"。现在要求 `collected N items` 的 N 与登记值**相等**，
        并要求 `passed+failed+error+skipped == N - deselected`。
      * `skip_locations` —— 复审 D 条：`max_skipped` 只管基数不管**身份**，
        把"真形状"那 3 条换成别家 3 条跳过，基数不变、读数照样绿。
        现在比的是"哪个文件:行跳了几条"这张表（两边都查：多跳/少跳/换人跳都红）。
      * `known_side_effects` —— 复审 E 条：干净检出跑完会长出 `data/.secret_key`、
        `data/chroma/` 这类 gitignore 掉的东西，`git status --porcelain` 永远看不见。
        现在跑完用 `--ignored` 复查一次，名单外的新增 ⇒ 红。
    """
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
    selected = raw.get("expected_selected")
    if not isinstance(selected, int) or isinstance(selected, bool) or selected <= 0:
        raise RuntimeError(
            f"{KNOWN_REDS_FILE.name} 里必须有正整数 expected_selected —— "
            "不登记『这趟应该跑多少条』，一次 -k/-m 失误就能让 18 条冒充 1838 条（复审反例 G）"
        )
    skips = raw.get("skip_locations")
    if not isinstance(skips, dict):
        raise RuntimeError(f"{KNOWN_REDS_FILE.name} 里必须有对象形的 skip_locations（跳过要看身份，不看基数）")
    effects = raw.get("known_side_effects")
    if not isinstance(effects, list):
        raise RuntimeError(f"{KNOWN_REDS_FILE.name} 里必须有数组形的 known_side_effects（跑完新增的东西白名单）")

    reds: dict[str, str] = {}
    for key, value in entries.items():
        if not str(value).strip():
            raise ValueError(f"名单里 {key} 没有 reason —— 每条已知红都必须说清为什么算已知")
        reds[key] = str(value)
    if len(reds) > MAX_KNOWN_REDS:
        raise ValueError(f"名单有 {len(reds)} 条，超过上限 {MAX_KNOWN_REDS}：登记新红不是消音的手段")

    return {
        "known_reds": reds,
        "max_skipped": int(fence),
        "expected_selected": int(selected),
        "skip_locations": {str(k): int(v) for k, v in skips.items()},
        "known_side_effects": [str(x) for x in effects],
    }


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
            # 归一分隔符：pytest 在这台机器上打的是 `tests\test_x.py::t`，名单里的名字是正斜杠 ——
            # 不归一每条已知红都会读成"名单外"，判据换个 OS 就反向。
            # （由 tests/test_fresh_checkout_criterion.py 的解析器用例抓到，2026-10-25。）
            nodeid = (match.group(1) or match.group(2)).split(" - ")[0].replace("\\", "/")
            nodeids.append(nodeid)
    return sorted(set(nodeids))


def parse_collected(text: str) -> int:
    """收集数只有两种真实形状：串行的 `collected N items`，并行的 `[N items]`。

    并行那条也必须有：否则 `-n 4` 跑完一整趟，判据却读不到数量而报 BLOCKED；
    那会把“跑了但没读成”误当成“没跑”。两种形状都只提供 N，别的结论仍由红名单判。
    """
    matches = COLLECTED_RE.findall(text)
    if not matches:
        matches = XDIST_COLLECTED_RE.findall(text)
    if not matches:
        raise RuntimeError("输出里没有 `collected N items` 或 `[N items]` —— 读不到这趟到底收集了多少条，不许算绿")
    return int(matches[0])


def parse_skip_locations(text: str) -> dict[str, int]:
    """`SKIPPED [n] 文件:行: 理由` 归成一张表 —— 跳过要看**身份**，不能只看基数。"""
    out: dict[str, int] = {}
    for line in text.splitlines():
        match = SKIPPED_RE.match(line.strip())
        if match:
            loc = match.group(2).replace("\\", "/")
            out[loc] = out.get(loc, 0) + int(match.group(1))
    return out


def tree_snapshot(dest: Path) -> set[str]:
    """整棵树的相对路径集合（正斜杠）。跑前取一次、跑完再取一次，差集就是"这趟长出来的东西"。

    复审 E 条原本只能用 `git status --ignored` 粗看，而 git 会把整个被忽略目录折成一行
    （`!! data/`）—— 那样"登记了 data 这个前缀"之后，`data/` 里长出什么都不再可见。
    前后快照是**逐文件**的，代价一次 walk，换来的是"新增了什么"这个问题的真答案。
    """
    found: set[str] = set()
    for root, dirs, files in os.walk(dest):
        dirs[:] = [d for d in dirs if d not in {".git", "__pycache__", "node_modules", ".venv", ".pytest_cache"}]
        for name in files:
            rel = Path(root, name).relative_to(dest).as_posix()
            found.add(rel)
    return found


def judge(
    reg: dict[str, object],
    counts: dict[str, int],
    collected: int,
    failing: list[str],
    skip_map: dict[str, int],
    new_paths: list[str],
    text: str,
) -> list[str]:
    """六条判据的**决策**，抽成纯函数：这样"判据有没有牙"可以用毫秒级用例逐条试，
    而不必每次都拿一趟 24 分钟的全量去撞它。返回红项清单（空 = 绿）。
    """
    known = reg["known_reds"]
    registered_skips = reg["skip_locations"]
    max_skipped = int(reg["max_skipped"])
    expected_selected = int(reg["expected_selected"])
    observed_skips = counts.get("skipped", 0)
    executed = sum(counts.get(k, 0) for k in ("passed", "failed", "error", "skipped"))
    red: list[str] = []

    if collected != expected_selected:
        red.append(f"收集数 {collected} ≠ 登记的 {expected_selected} —— 用例集缩了或名单过期了")
    if counts.get("deselected", 0) + executed != collected:
        red.append(f"{executed} 执行 + {counts.get('deselected', 0)} 排除 ≠ {collected} 收集")

    unexpected = sorted(set(failing) - set(known))
    revived = sorted(set(known) - set(failing))
    if unexpected:
        red.append(f"{len(unexpected)} 条名单外的失败/错误：" + "、".join(unexpected))
    if revived:
        red.append(
            f"{len(revived)} 条登记过的已知红**变绿了**（放宽用例的典型形状）："
            + "、".join(f"{n} ← 名单写的是 {known[n]}" for n in revived)
        )

    if observed_skips > max_skipped:
        red.append(
            f"跳过从上限 {max_skipped} 涨到 {observed_skips} —— 把红改成 pytest.skip 是最省力的消音"
        )
    extra = {k: v for k, v in skip_map.items() if registered_skips.get(k, 0) != v}
    vanished = {k: v for k, v in registered_skips.items() if skip_map.get(k, 0) != v}
    if extra or vanished:
        red.append(
            "跳过的**身份**与登记不符（多跳/少跳/换人跳都算）："
            + "；".join(
                [f"观测 {k} × {v}（登记 {registered_skips.get(k, 0)}）" for k, v in sorted(extra.items())]
                + [f"登记 {k} × {v}（观测 {skip_map.get(k, 0)}）" for k, v in sorted(vanished.items())]
            )
        )
    if sum(registered_skips.values()) != observed_skips:
        red.append(
            f"登记的跳过总数 {sum(registered_skips.values())} 与汇总行 {observed_skips} 不等 —— "
            "有一类跳过没被点名（`-rA` 里读不到的那种）"
        )

    prefixes = [str(x) for x in reg["known_side_effects"]]
    unlisted = [p for p in new_paths if not any(p.startswith(pref) for pref in prefixes)]
    if unlisted:
        red.append("跑完那棵树长出了名单外的东西（逐文件快照，不看 git 的目录折叠）：" + "、".join(unlisted))

    if TRIPWIRE_CAUGHT in text:
        red.append("造库陷阱响了 —— 还有用例在干净检出里把真实路径当靶："
                   + "；".join(ln.strip() for ln in text.splitlines() if TRIPWIRE_CAUGHT in ln))
    elif TRIPWIRE_LATE in text:
        red.append("陷阱武装过、文件出现了、但没抓到名字（出现在最后一条用例之后）")
    elif TRIPWIRE_QUIET not in text:
        red.append(
            f"输出里既没有「{TRIPWIRE_CAUGHT}」也没有「{TRIPWIRE_QUIET}」—— "
            "陷阱没武装 ⇒ 这棵树不是我以为的那棵树，读数不可信"
        )
    return red


def main() -> int:
    parser = argparse.ArgumentParser(description="同一份提交在干净检出里跑不绿的那些条，必须逐条对上名单")
    parser.add_argument("--worktree", default="", help="worktree 落点（默认系统临时目录下的新目录）")
    parser.add_argument("--keep", action="store_true", help="跑完不删 worktree（默认删）")
    parser.add_argument("--python", default=sys.executable, help="套件用哪个解释器（默认本脚本自己那个）")
    parser.add_argument("--out", default="", help="把干净树那趟套件的合并输出另存一份（读数的原件）")
    args = parser.parse_args()

    try:
        reg = load_registry()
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
    temproot: Path | None = None
    temproot_created = False
    print(f"提交: {sha}")
    print(f"检出: {dest}")
    print(
        f"名单: {len(reg['known_reds'])} 条已知红，跳过上限 {reg['max_skipped']}，"
        f"应收集 {reg['expected_selected']} 条，登记跳过点 {len(reg['skip_locations'])} 处"
    )
    new_paths: list[str] = []
    try:
        try:
            make_worktree(dest, sha)
            assert_really_clean(dest)
            resolved_app = assert_imports_resolve_here(dest, args.python)
        except RuntimeError as exc:
            print(f"BLOCKED：{exc}")
            return 2
        print(f"app 解析到: {resolved_app}")

        # 2026-10-25 我自己上过的一次当：判据的 worktree 是从 **HEAD** 建的，
        # 而我以为在测"我刚改好的东西" —— 那些改动还在工作树里没提交，于是它如实读出了
        # 旧行为（`collected 1856` vs 预测 1857、12 项副作用）。红得完全正确，错在我。
        # 所以这句话要在每次运行开头就打印，不靠运行的人记得这件事。
        dirty = run(["git", "status", "--porcelain", "--", "app", "tests", "scripts"], cwd=REPO, env=git_env())
        dirty_paths = [ln[3:] for ln in (dirty.stdout or "").splitlines() if ln.strip()]
        if dirty_paths:
            print(
                f"⚠️ 工作树有 {len(dirty_paths)} 个 app/tests/scripts 下的文件**未提交** —— "
                f"本趟测的是 {sha[:12]}，它们不在范围内；先提交再跑，否则读的是旧行为："
                + "、".join(dirty_paths[:6])
                + ("…" if len(dirty_paths) > 6 else "")
            )

        dev_db = dest / "data" / "audit.db"
        if dev_db.exists():
            # 今天不可达（worktree 由本脚本自己建，gitignore 的东西不会出现在检出里）。
            # 复审说得对：这行与上面那句 assert_really_clean 都是**防御性**的，不是牙；
            # 真正有牙的是跑完之后那次逐文件快照比对。留着的理由：一旦允许复用目录，它们就是前提。
            print("BLOCKED：这棵检出里居然有 data/audit.db —— 造库陷阱的前提没了，读数没有意义")
            return 2

        env = git_env()
        env.pop("DATABASE_URL", None)  # 干净机器上不该有；有就该让 conftest 去钉
        raw_noproxy = os.environ.get("NO_PROXY") or os.environ.get("no_proxy") or ""
        if raw_noproxy != env["NO_PROXY"]:
            # 改了什么必须印出来：判据绿的时候用的是哪一串豁免，别人要能复算得出来。
            print(f"代理豁免已归一：NO_PROXY {raw_noproxy!r} → {env['NO_PROXY']!r}"
                  f"（IPv6 那两种写法 httpx 读不动，见 KNOWN_GAPS N109）")
        temproot = pytest_temproot_for(dest, sha)
        try:
            temproot.mkdir(parents=True, exist_ok=True)
            env["PYTEST_DEBUG_TEMPROOT"] = str(temproot)
            temproot_created = True
            print(f"basetemp 落点: {temproot}")
        except OSError as exc:
            # 建不出来就退回系统默认，但要说出来：这一趟从此暴露在"临时目录被清扫"这个
            # 已知会造出上百条假红的风险里，读数不能当成代码结论。
            print(f"警告：basetemp 没能钉到 {temproot}（{type(exc).__name__}: {exc}）—— 退回系统临时目录")
        before = tree_snapshot(dest)  # 探针跑完之后再取：__pycache__ 已经在里面了
        try:
            proc = run([args.python, "-X", "utf8", *SUITE_CMD], cwd=dest, env=env)
        except subprocess.TimeoutExpired:
            print(f"BLOCKED：套件超过 {TIMEOUT_S}s 没跑完")
            return 2
        new_paths = sorted(tree_snapshot(dest) - before)
    finally:
        if not args.keep and created_here and dest.exists():
            run(["git", "worktree", "remove", "--force", str(dest)], cwd=REPO, env=git_env())
            shutil.rmtree(dest, ignore_errors=True)
            run(["git", "worktree", "prune"], cwd=REPO, env=git_env())
        if not args.keep and temproot_created and temproot is not None:
            # basetemp 是本脚本自己建的，所以回收它不看 `--worktree` 是谁的路径；
            # 反过来那棵检出树只在"本脚本建的"时候才归我们删（不是就留在原地）。
            shutil.rmtree(temproot, ignore_errors=True)

    text = (proc.stdout or "") + "\n" + (proc.stderr or "")
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8", newline="\n")
        print(f"原始输出: {args.out}")
    counts = parse_counts(text)
    failing = parse_failing(text)
    collected = parse_collected(text)
    observed_skip_map = parse_skip_locations(text)
    print(f"读数: {counts}  collected={collected}  pytest rc={proc.returncode}")
    print(f"跑完之后那棵树新增（逐文件快照，含 gitignore 的）: {new_paths or '（无）'}")

    red = judge(reg, counts, collected, failing, observed_skip_map, new_paths, text)
    for item in red:
        print(f"判据红：{item}")
    if red:
        return 1
    print(
        f"绿：collected {collected} = 登记值，红 {len(failing)} 条全在名单内，"
        f"跳过 {counts.get('skipped', 0)} 条**逐点**与名单一致且 ≤ 上限 {reg['max_skipped']}，"
        f"副作用 {len(new_paths)} 项全在名单内，造库陷阱已武装且全程未触发"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
