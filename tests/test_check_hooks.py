#!/usr/bin/env python
"""提交门禁"静默不在"这件事的常驻用例（Phase 3 Task 3 修复轮 1 / 评审 R28）。

为什么这三组测试必须存在：N18 收口之后，`scripts/check_hooks.py` 是"门禁到底在不在"的**唯一
探测器**，而它自己一条测试都没有 —— 原先那句"pytest -k 'hook or hygiene' 绿"命中的其实是
Task 2 的 ci_local 用例。于是"守卫集合不许缩小""包装还在做它那唯一的一件事""新克隆没设
`core.hooksPath` 就是没门禁"这三件事，全靠一条没人被迫执行的运维命令。唯一探测器自己没测试，
探测器的结论就仍然是宣称，不是证据。

三组都很便宜：不联网、不装包、只跑几条 git 子进程。

(i) N88(a) 的真实失效形状：新克隆里没人跑 `git config --local core.hooksPath .githooks`，
    门禁**静默不在**。在 `tmp_path` 里 `git init` 一个真库跑 `main()`：这条配置没设必须是
    FAIL / exit 1（**绝不能是 BLOCKED** —— 按 10.4 那会被读成"允许 --no-verify"），
    设了之后这一条必须 PASS。
(ii) 包装丢掉它唯一的工作（R26/R28）：把入库的 `.githooks/pre-commit` 复制一份，删掉注入那几行
    （或把值改回通配符）喂给 `wrapper-bytes` 判据 —— 必须 FAIL；当前那份必须 PASS。
(iii) 守卫集合不许缩小：直接解析 `.pre-commit-config.yaml`，断言提交路径上（非 manual 阶段）
    那批 hook id 一条不少。

另加三条 R23 的焊点：索引忙只能记 SKIP（不授权绕过）、INFO 不占判据计数、超时哨兵不许与
真实退出码撞车。再加 R33(c) 的四条：`没有 .venv 解释器`、`有解释器但 pip 装得起来却没装
pre_commit` 都属**本地可修**（FIXABLE），既不进 `Report.authorizing()`、也绝不产出 exit 3；
评审量出的那个残留形状（没 venv + 索引忙）必须落回 exit 1。只有"连 pip 都跑不动"（装不出来）
才保留在 BLOCKED 那一类。
"""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CHECK_HOOKS = REPO / "scripts" / "check_hooks.py"
WRAPPER = REPO / ".githooks" / "pre-commit"
CONFIG = REPO / ".pre-commit-config.yaml"

# 提交路径上必须存在的守卫（`stages: [manual]` 的不在此列 —— ruff-format 今天还是 manual 阶段）。
# 这是一份**不许缩小**的集合：谁删了一条、或把它挪进 manual 阶段，这条用例就红。
NON_MANUAL_HOOK_IDS = {
    "ruff",
    "end-of-file-fixer",
    "trailing-whitespace",
    "check-yaml",
    "check-json",
    "check-toml",
    "detect-private-key",
    "check-added-large-files",
    "bandit",
}


def _load_check_hooks():
    """按文件路径加载被测脚本（`scripts/` 不是包，也没有 __init__.py）。"""
    spec = importlib.util.spec_from_file_location("check_hooks_under_test", CHECK_HOOKS)
    assert spec is not None and spec.loader is not None, f"加载不到 {CHECK_HOOKS}"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _git(cwd: Path, *args: str) -> str:
    """跑 git：只给**这一个临时目录**注入 safe.directory 覆盖（与钩子同口径，见 R26）。

    绝不写全局/系统 git 配置 —— 哪怕报错文案里那么建议。临时库的属主就是当前用户，
    这份覆盖在多数机器上是多余的，但在"这台机器 /tmp 也在 dubious ownership 名单里"的
    环境下它是唯一能让用例跑起来的办法。
    """
    env = os.environ.copy()
    env.update(
        {
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "safe.directory",
            "GIT_CONFIG_VALUE_0": str(cwd),
        }
    )
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert proc.returncode == 0, f"git {' '.join(args)} -> exit {proc.returncode}: {(proc.stdout + proc.stderr).strip()}"
    return (proc.stdout + proc.stderr).strip()


def _init_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    return repo


def _row_for(output: str, check: str) -> str:
    """从 main() 打出来的那行里取 verdict（`PASS  core.hooksPath  …`）。

    词形允许括号：R33(c) 新增的 `FIXABLE(local)` 带括号，原来的 `(\\w+)` 读不到它，
    会给出"输出里没有这一条"这种**误导诊断**（评审 Minor）。
    """
    m = re.search(rf"^([\w()]+)\s+{re.escape(check)}\b", output, re.M)
    assert m, f"输出里没有 {check} 这一条：\n{output}"
    return m.group(1)


# ─── (i) N88(a)：新克隆没设 core.hooksPath = 门禁静默不在，必须是红，不能是"可绕过" ───


def test_hooks_path_unset_is_fail_not_an_authorizing_blocked(tmp_path, monkeypatch, capsys) -> None:
    mod = _load_check_hooks()
    repo = _init_repo(tmp_path)
    monkeypatch.chdir(repo)

    code = mod.main([str(CHECK_HOOKS)])
    out = capsys.readouterr().out

    assert _row_for(out, "core.hooksPath") == mod.FAIL
    assert code == mod.EXIT_FAIL, "门禁没装必须是红（去修），不能是 exit 3（那等于批准 --no-verify）"
    assert "GATE BROKEN" in out
    assert "不要用 --no-verify" in out


def test_hooks_path_set_flips_that_check_to_pass(tmp_path, monkeypatch, capsys) -> None:
    mod = _load_check_hooks()
    repo = _init_repo(tmp_path)
    monkeypatch.chdir(repo)

    before = mod.main([str(CHECK_HOOKS)])
    assert _row_for(capsys.readouterr().out, "core.hooksPath") == mod.FAIL

    _git(repo, "config", "--local", "core.hooksPath", ".githooks")
    after = mod.main([str(CHECK_HOOKS)])
    out = capsys.readouterr().out
    assert _row_for(out, "core.hooksPath") == mod.PASS
    # 整轮还是 exit 1：这个玩具库里没有包装文件、没有 .venv，别的判据正确地红着 ——
    # 本用例钉的是**那一条**从 FAIL 翻成 PASS，不许拿"整体还红"把它读成没修好。
    assert before == after == mod.EXIT_FAIL


def test_wrong_hooks_path_is_also_a_fail(tmp_path, monkeypatch) -> None:
    """值写成一别的目录（比如 `pre-commit install` 生成的 .git/hooks）= 入库的包装没被用上。"""
    mod = _load_check_hooks()
    repo = _init_repo(tmp_path)
    _git(repo, "config", "--local", "core.hooksPath", ".git/hooks")
    rep = mod.Report()
    mod._check_hooks_path(rep, repo)
    assert [v for v, _, _ in rep.rows] == [mod.FAIL]
    assert rep.exit_code() == mod.EXIT_FAIL
    assert rep.authorizing() == []


# ─── R23：索引忙是预期噪声，绝不进入"可授权绕过"的那一类 ───


def test_busy_index_is_skip_not_an_authorizing_blocked(tmp_path, monkeypatch) -> None:
    mod = _load_check_hooks()
    repo = _init_repo(tmp_path)
    (repo / "in-flight.py").write_text("print(1)\n", encoding="utf-8")
    _git(repo, "add", "in-flight.py")  # 任何人提交之前都是这个形状：索引非空
    monkeypatch.chdir(repo)

    rep = mod.Report()
    mod._check_live_fire(rep, repo)

    assert [v for v, _, _ in rep.rows] == [mod.SKIP]
    assert rep.authorizing() == [], "索引忙一旦记成 BLOCKED，正常路径就能给自己签发 --no-verify 的许可"
    assert rep.exit_code() == mod.EXIT_ALL_PASS
    assert "不授权" in rep.rows[0][2]


# ─── R33(c)：解释器/模块"没装"是**本地可修**，不是"这台机器不可用" ───


def test_missing_interpreter_is_fixable_not_an_authorizing_blocked(tmp_path) -> None:
    """没有 .venv 的那个位置：包装 fail-closed 拦死每次提交，但这是两条命令能补的缺。"""
    mod = _load_check_hooks()
    repo = _init_repo(tmp_path)  # 这个玩具库里当然没有 .venv
    rep = mod.Report()
    assert mod._find_interpreter(rep, repo) is None

    assert [v for v, _, _ in rep.rows] == [mod.FIXABLE], "解释器缺失一旦被记回 BLOCKED，绕过许可证就回来了"
    assert rep.authorizing() == [], "FIXABLE 永远不许出现在授权集合里"
    assert rep.exit_code() == mod.EXIT_FAIL, "本地可修按 FAIL 那一档退出（去修），绝不是 exit 3（批准绕过）"
    detail = rep.rows[0][2]
    assert "python -m venv" in detail, "运维要在同一行看到出路"
    assert "不授权" in detail and "--no-verify" in detail


def test_venv_less_and_busy_index_never_authorizes_a_bypass(tmp_path, monkeypatch) -> None:
    """评审量出的那条残留：`门禁装着但没 venv` + `索引忙` 曾经是 BLOCKED + SKIP → exit 3 → 授权绕过。

    现在同一形状必须既没有 BLOCKED、也没有 exit 3：索引忙是 SKIP，没 venv 是 FIXABLE，
    两者都不是 `--no-verify` 的理由。
    """
    mod = _load_check_hooks()
    repo = _init_repo(tmp_path)
    (repo / "in-flight.py").write_text("print(1)\n", encoding="utf-8")
    _git(repo, "add", "in-flight.py")
    monkeypatch.chdir(repo)

    rep = mod.Report()
    mod._find_interpreter(rep, repo)  # 没有 .venv
    mod._check_live_fire(rep, repo)  # 索引忙

    verdicts = [v for v, _, _ in rep.rows]
    assert verdicts == [mod.FIXABLE, mod.SKIP], f"这一形状里不许再出现 BLOCKED：{verdicts}"
    assert rep.authorizing() == []
    assert rep.exit_code() == mod.EXIT_FAIL
    assert rep.exit_code() != mod.EXIT_BLOCKED, "exit 3 就是绕过许可证 —— 这一条是 R33(c) 的核心"


def _canned_module_run(missing_module: bool):  # type: ignore[no-untyped-def]
    """把 `_run` 换成罐头结果：pre_commit 探针对所有解释器都回"模块不存在"。"""

    def fake_run(argv, cwd, env, timeout=300):  # type: ignore[no-untyped-def]
        if "pre_commit" in " ".join(argv):
            return subprocess.CompletedProcess(
                list(argv),
                1 if missing_module else 0,
                "",
                "No module named 'pre_commit'" if missing_module else "",
            )
        return subprocess.CompletedProcess(list(argv), 0, "", "")

    return fake_run


def test_absent_pre_commit_module_with_working_pip_is_fixable(tmp_path, monkeypatch) -> None:
    """pip 用得上、只是没装 pre_commit ⇒ 本地可修（不授权），不是 BLOCKED。"""
    mod = _load_check_hooks()
    repo = _init_repo(tmp_path)
    monkeypatch.setattr(mod, "_run", _canned_module_run(missing_module=True))
    monkeypatch.setattr(mod, "_pip_usable", lambda root, interpreter: True)

    rep = mod.Report()
    mod._check_pre_commit_module(rep, repo, ".venv/Scripts/python.exe")

    assert [v for v, _, _ in rep.rows] == [mod.FIXABLE]
    assert rep.authorizing() == []
    assert rep.exit_code() == mod.EXIT_FAIL
    assert "pip install" in rep.rows[0][2], "同一行要给出装的方法"


def test_uninstallable_pre_commit_module_is_still_authorizing(tmp_path, monkeypatch) -> None:
    """连 `python -m pip` 都跑不起来 = 这台机器/这个环境装不出来，才是 R33(c) 保留的 BLOCKED。"""
    mod = _load_check_hooks()
    repo = _init_repo(tmp_path)
    monkeypatch.setattr(mod, "_run", _canned_module_run(missing_module=True))
    monkeypatch.setattr(mod, "_pip_usable", lambda root, interpreter: False)

    rep = mod.Report()
    mod._check_pre_commit_module(rep, repo, ".venv/Scripts/python.exe")

    assert [v for v, _, _ in rep.rows] == [mod.BLOCKED]
    assert rep.authorizing(), "授权集合只剩：没有 git / 没有 sh / 模块装不出来 / 超时"
    assert rep.exit_code() == mod.EXIT_BLOCKED


def test_fixable_never_prints_a_green_or_authorizing_verdict(tmp_path, monkeypatch, capsys) -> None:
    """结论行：FIXABLE 既不能读成 GATE ACTIVE，也不能读成 GATE BLOCKED（那两句是许可证）。"""
    mod = _load_check_hooks()
    repo = _init_repo(tmp_path)
    _git(repo, "config", "--local", "core.hooksPath", ".githooks")
    monkeypatch.chdir(repo)

    code = mod.main([str(CHECK_HOOKS)])
    out = capsys.readouterr().out

    assert code == mod.EXIT_FAIL
    assert "GATE ACTIVE" not in out, "这个位置根本没有可跑的门禁，不许报绿灯"
    assert "GATE BLOCKED" not in out, "GATE BLOCKED 那句话就是 --no-verify 的许可证"
    assert "FIXABLE=1" in out
    assert "python -m venv" in out, "运维要在结论里看到自己两条命令能修好的出路"
    assert "不授权 --no-verify" in out


def test_info_verdict_occupies_no_pass_slot(tmp_path, monkeypatch) -> None:
    mod = _load_check_hooks()
    repo = _init_repo(tmp_path)
    monkeypatch.chdir(repo)

    rep = mod.Report()
    mod._check_ownership_hazard(rep, repo)

    assert [v for v, _, _ in rep.rows] == [mod.INFO], "ownership-hazard 两个分支都只是陈述，不占判据计数"
    assert rep.verdicts(mod.PASS) == []
    assert rep.exit_code() == mod.EXIT_ALL_PASS


def test_timeout_sentinel_does_not_collide_with_a_real_exit_code() -> None:
    mod = _load_check_hooks()
    assert not 0 <= mod.EXIT_TIMEOUT <= 255, "子进程退出码落在 0..255，哨兵不能是其中之一"
    assert mod.EXIT_TIMEOUT < -64, "被信号打死时 Python 给的是 -信号号（信号号 <= 64），也不能撞上"
    assert mod.EXIT_TIMEOUT != 124, "124 是 GNU timeout 的码：钩子自己回 124 时不许被洗成「没跑到结论」"


# ─── (ii) 包装丢掉它唯一的那件事 —— wrapper-bytes 必须红 ───


def _run_wrapper_bytes(mod, root: Path, text: str) -> tuple[str, str]:
    (root / ".githooks").mkdir(parents=True, exist_ok=True)
    (root / ".githooks" / "pre-commit").write_text(text, encoding="utf-8", newline="\n")
    rep = mod.Report()
    mod._check_wrapper_bytes(rep, root)
    return rep.rows[0][0], rep.rows[0][2]


def test_wrapper_without_the_injection_lines_fails(tmp_path) -> None:
    mod = _load_check_hooks()
    root = tmp_path / "w"
    real = WRAPPER.read_text(encoding="utf-8")
    gutted = "\n".join(
        line for line in real.split("\n") if "GIT_CONFIG_" not in line and "export GIT_CONFIG" not in line
    )
    assert gutted != real, "删行没删掉任何东西：这条用例就什么都没测"

    verdict, detail = _run_wrapper_bytes(mod, root, gutted)
    assert verdict == mod.FAIL, "包装丢了它唯一的工作，自证脚本必须红"
    for needle in ("GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_0=safe.directory", 'GIT_CONFIG_VALUE_0="$PWD"'):
        assert needle in detail


def test_wrapper_with_a_wildcard_value_fails(tmp_path) -> None:
    """R26：把值改回通配符（给整棵子进程树关掉属主保护）也算红 —— needle 钉的是 scoped 的那一句。"""
    mod = _load_check_hooks()
    root = tmp_path / "w"
    wildcard = WRAPPER.read_text(encoding="utf-8").replace('GIT_CONFIG_VALUE_0="$PWD"', "GIT_CONFIG_VALUE_0='*'")
    verdict, detail = _run_wrapper_bytes(mod, root, wildcard)
    assert verdict == mod.FAIL
    assert 'GIT_CONFIG_VALUE_0="$PWD"' in detail


def test_checked_in_wrapper_passes(tmp_path) -> None:
    """同一套判据对仓库里那份真的包装必须放行，否则上面两条红是"判据写坏了"而不是"包装坏了"。"""
    mod = _load_check_hooks()
    root = tmp_path / "w"
    verdict, detail = _run_wrapper_bytes(mod, root, WRAPPER.read_text(encoding="utf-8"))
    assert verdict == mod.PASS, detail


# ─── (iii) 守卫集合不许缩小：以前这只由一条没人被迫执行的运维命令守着 ───


def _hook_stages(text: str) -> dict[str, bool]:
    """解析出 `{hook id: 是否只在 manual 阶段}`。手写小解析器：本文件只用标准库 + pytest。"""
    manual: dict[str, bool] = {}
    current: str | None = None
    for line in text.splitlines():
        m = re.match(r"^\s*-\s+id:\s*([A-Za-z0-9_.-]+)\s*$", line)
        if m:
            current = m.group(1)
            manual.setdefault(current, False)
            continue
        if current is not None and re.match(r"^\s*stages:\s*\[.*\bmanual\b.*\]\s*$", line):
            manual[current] = True
    return manual


def _non_manual_hook_ids(text: str) -> set[str]:
    """提交路径上会跑的 hook id（跳过 manual 阶段的）。"""
    return {hook_id for hook_id, is_manual in _hook_stages(text).items() if not is_manual}


def _all_hook_ids(text: str) -> set[str]:
    return set(_hook_stages(text))


def test_guard_set_on_the_commit_path_has_not_shrunk() -> None:
    present = _non_manual_hook_ids(CONFIG.read_text(encoding="utf-8"))
    missing = NON_MANUAL_HOOK_IDS - present
    assert not missing, f"守卫被删掉或挪进 manual 阶段：{sorted(missing)}（N88 的禁令：守卫集合不许缩小）"
    # ruff-format 留在 manual 阶段是**有裁定的**（基线未建立）；它哪天被挪进提交路径就是
    # 一次没经过批准的行为变化，这条断言把它抓住。
    assert "ruff-format" not in present, "ruff-format 进了提交路径 = 未经裁定的行为变化"
    all_ids = _all_hook_ids(CONFIG.read_text(encoding="utf-8"))
    assert "ruff-format" in all_ids, f"配置里的 id 解析不出来（解析器与文件脱节了）：{sorted(all_ids)}"


def test_the_self_check_still_names_the_wrapper_it_checks() -> None:
    """自证脚本与包装必须指向同一个文件 —— 两边路径写岔过一次，检测就变成空转。"""
    mod = _load_check_hooks()
    assert Path(str(mod.WRAPPER_REL)) == Path(".githooks/pre-commit")
    assert (REPO / mod.WRAPPER_REL).is_file()
    assert tuple(mod.INTERPRETERS) == (".venv/Scripts/python.exe", ".venv/bin/python", "venv/bin/python")
    # 包装里的候选顺序必须与脚本那份同序（两处不同序就是双标）
    order = re.findall(r"for cand in ([^;]+);", WRAPPER.read_text(encoding="utf-8"))
    assert order and tuple(order[0].split()) == mod.INTERPRETERS


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit("请用 pytest 跑：pytest tests/test_check_hooks.py -q")


# ─── 退出码排序与结论的可测性（评审 R33(c) 的残留：FIXABLE 盖住授权类 BLOCKED）───


def test_row_reader_can_find_a_fixable_row() -> None:
    """`FIXABLE(local)` 带括号 —— 行读取器必须认得它，否则下次钉 FIXABLE 行的人会拿到假诊断。"""
    mod = _load_check_hooks()
    assert _row_for(f"{mod.FIXABLE}  interpreter  缺 venv\n", "interpreter") == mod.FIXABLE


def test_machine_absence_outranks_local_fixability_in_exit_code() -> None:
    """一次运行里同时有"这台机器缺东西"和"这个位置没建 venv"时，退出码必须认前者（3）。

    排序反过来的话，`--no-verify` 的许可证会被一件本地琐事吞掉 —— 而 §10.4 明写那张清单
    不许往任一方向改。
    """
    mod = _load_check_hooks()
    rep = mod.Report()
    rep.add(mod.FIXABLE, "interpreter", "这个位置没有 venv：python -m venv .venv")
    rep.add(mod.BLOCKED, "shell", "这台机器没有 sh/bash（机器缺失类）")
    assert rep.exit_code() == mod.EXIT_BLOCKED
    assert [c for c, _ in rep.authorizing()] == ["shell"]


def test_conclusion_still_names_the_license_when_exit_code_is_taken_by_fail(capsys) -> None:
    """FAIL 优先占退出码时，结论**不许**把授权类 BLOCKED 藏起来（一次运行不能自相矛盾）。"""
    mod = _load_check_hooks()
    rep = mod.Report()
    rep.add(mod.FAIL, "wrapper-bytes", "包装文件坏了")
    rep.add(mod.BLOCKED, "shell", "这台机器没有 sh/bash")
    mod._print_conclusion(rep, mod.EXIT_FAIL)
    out = capsys.readouterr().out
    assert "GATE BROKEN" in out
    assert "授权类 BLOCKED" in out and "shell" in out
    assert "控制器裁定" in out, "这种混合态要交上来裁，不能让脚本替运维决定"


def test_fixable_only_conclusion_denies_the_license(capsys) -> None:
    """只有 FIXABLE 时：念"这个位置跑不起来 + 两条命令的出路"，并且明说不授权。"""
    mod = _load_check_hooks()
    rep = mod.Report()
    rep.add(mod.FIXABLE, "interpreter", "这个位置没有 venv：python -m venv .venv")
    mod._print_conclusion(rep, mod.EXIT_FAIL)
    out = capsys.readouterr().out
    assert "GATE NOT RUNNABLE HERE" in out
    assert "不授权 --no-verify" in out
    assert "授权类 BLOCKED" not in out
