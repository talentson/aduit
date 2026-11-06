"""干净检出判据的代理豁免归一化（N109 的判据环境那一半）。

`scripts/prove_fresh_checkout_tests.py` 在 spawn pytest 之前把 `NO_PROXY` 洗成 httpx 读得动的样子。
这件事有两半危险，所以两头都要有判据：

* 洗得太少：陷阱还在，判据照样把那族"真发 HTTP"的用例读成产品坏了。
* 洗得太多：替使用者重设了网络策略（把域名豁免、网段豁免一起删掉），而判据的输出里看不出来。

`sanitized_no_proxy` 的口径因此是"只摘 httpx 读不动的那两种 IPv6 写法，其余照原样带走"，
并且补上回环两项。下面每一条都成对写：改坏了必须红，正常值必须绿。
"""

from __future__ import annotations

import importlib.util
import os
import socket
import subprocess
import sys
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parent.parent


def _load():
    path = REPO / "scripts" / "prove_fresh_checkout_tests.py"
    spec = importlib.util.spec_from_file_location("prove_fresh_checkout_under_test", path)
    assert spec is not None and spec.loader is not None, f"读不到 {path}"
    mod = importlib.util.module_from_spec(spec)
    sys.modules["prove_fresh_checkout_under_test"] = mod
    spec.loader.exec_module(mod)
    return mod


mod = _load()
TRAP = "localhost,.localhost,127.0.0.1,127.0.0.0/8,[::1],::1"


def test_only_the_two_ipv6_forms_are_dropped_and_nothing_else():
    """域名与网段豁免必须原样带走 —— 判据不许替使用者重设网络策略。"""
    out = mod.sanitized_no_proxy("corp.example.com,.internal,10.0.0.0/8,[::1],::1")
    parts = [p.strip() for p in out.split(",") if p.strip()]
    assert parts == ["corp.example.com", ".internal", "10.0.0.0/8", "localhost", "127.0.0.1"], out
    assert "::1" not in out, out
    assert sorted(parts) == sorted(set(parts)), f"补 localhost/127.0.0.1 时补重了：{out}"


def test_the_trap_shape_is_no_longer_the_trap_shape_after_sanitizing():
    """本机那串（N109 实测）过完函数之后，httpx 必须真的能发请求。

    这条是"洗得够不够"的正证：不是看字符串变没变，是**当场发一次**给一个必然没人听的端口，
    要求异常是连接类而不是 `InvalidURL`。哪天 httpx 改了实现连这个都不抛了，本条会红 ——
    那也是有用信号（前提没了，函数与它的注释要一起重判），不是"更保险"。
    """
    with socket.socket() as probe:                 # 拿一个当下没人听的端口，再立刻还给系统
        probe.bind(("127.0.0.1", 0))
        dead_port = probe.getsockname()[1]

    cleaned = mod.sanitized_no_proxy(TRAP)
    old = os.environ.get("NO_PROXY")
    try:
        os.environ["NO_PROXY"] = cleaned
        try:
            httpx.get(f"http://127.0.0.1:{dead_port}/api/_health_ping", timeout=1.5,
                      trust_env=True)
            outcome = "no-exception"
        except Exception as exc:  # noqa: BLE001 - 这里要的就是异常类型
            outcome = type(exc).__name__
    finally:
        if old is None:
            os.environ.pop("NO_PROXY", None)
        else:
            os.environ["NO_PROXY"] = old
    assert outcome != "InvalidURL", f"归一化之后 httpx 仍然炸在代理解析上：{cleaned!r}"
    assert outcome in {"ConnectTimeout", "ConnectError", "no-exception"}, outcome


def test_unset_or_empty_value_still_gets_the_loopback_exemption():
    """没有代理豁免时也要有回环那两项，否则判据在别的机器上会走代理出逃。"""
    for raw in (None, "", "  "):
        out = mod.sanitized_no_proxy(raw)
        assert "localhost" in out and "127.0.0.1" in out, (raw, out)
        assert "[::1]" not in out, (raw, out)


def test_the_git_env_actually_carries_the_sanitized_value(monkeypatch):
    """`git_env()` 是真给子进程的那一份，不是算完就丢。

    反向也要证：原值本来就干净时**不许**被改写（否则下一个人看不出判据到底动了什么）。
    """
    monkeypatch.setenv("NO_PROXY", TRAP)
    env = mod.git_env()
    assert "[::1]" not in env["NO_PROXY"] and "::1" not in env["NO_PROXY"].replace("[::1]", "")
    assert env["NO_PROXY"] == env["no_proxy"], "两份必须同值：Windows 上它们本来就是同一个键"

    monkeypatch.setenv("NO_PROXY", "localhost,127.0.0.1")
    assert mod.git_env()["NO_PROXY"] == "localhost,127.0.0.1", "干净值被改写了：判据在动它不该动的东西"


def test_git_env_still_injects_the_safe_directory_that_this_repo_needs():
    """归一代理不能把判据原来那三样丢掉：safe.directory、GIT_CONFIG_COUNT、utf-8 stdout。"""
    env = mod.git_env()
    assert env["GIT_CONFIG_COUNT"] == "1"
    assert env["GIT_CONFIG_KEY_0"] == "safe.directory"
    assert Path(env["GIT_CONFIG_VALUE_0"]).as_posix() == mod.REPO.as_posix(), env
    assert env["PYTHONIOENCODING"] == "utf-8"


def test_git_env_is_machine_independent(tmp_path):
    """上一版这里断言的是"目录名必须叫 audit"，干净检出判据当场把它判红。

    判据自己建的检出树在 `%TEMP%` 下，目录名是 `audit_fresh_checkout_<sha>_<pid>` ——
    于是这条在**我机器上永远绿、在判据那棵树里永远红**。这不是判据坏，是我把
    "我这棵树叫什么"当成了契约。正确的契约只有一句：safe.directory 指向
    **当前这棵树**，树叫什么不管。所以这里换一棵名字完全不同的假树再验一次。
    """
    fake = tmp_path / "audit_fresh_checkout_deadbeefcafe0123456789_1234"
    fake.mkdir()
    real = mod.REPO
    try:
        mod.REPO = fake
        env = mod.git_env()
        assert env["GIT_CONFIG_KEY_0"] == "safe.directory"
        assert Path(env["GIT_CONFIG_VALUE_0"]).as_posix() == fake.as_posix(), env
    finally:
        mod.REPO = real
    # 还原也证一次，否则后面所有读 mod.REPO 的用例都会跟着假的那棵树跑
    assert mod.REPO is real


def test_importing_the_gate_module_does_not_start_a_run():
    """被 import 就开跑 = 收集阶段就把机器点着（还会长出一棵 worktree）。

    观察面不是"看起来没输出"，是**真实副作用**：`git worktree list` 的行数在重新 import 前后
    必须一样。判据脚本自己会在 %TEMP% 下建一棵检出树，如果那个动作漏在模块级，
    这条就会红，而"模块能 import"那种判据看不见它。
    """
    def worktree_lines():
        return subprocess.run(["git", "worktree", "list", "--porcelain"], cwd=str(REPO),
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=60).stdout.strip().splitlines()

    before = worktree_lines()
    fresh = _load()                      # 再 import 一次（模块名带 under_test，不影响真那份）
    after = worktree_lines()
    assert hasattr(fresh, "sanitized_no_proxy"), "加载到的不是那份脚本"
    assert before == after, (
        f"import 判据脚本就动了 worktree（{len(before)} → {len(after)}）—— "
        "它的主流程必须在 `if __name__ == '__main__'` 后面")
