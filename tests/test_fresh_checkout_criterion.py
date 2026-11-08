r"""D6 判据 `scripts/prove_fresh_checkout_tests.py` 的决策函数自己必须能被钉红（2026-10-25）。

为什么这个文件存在：D6 唯一的"能红且不是作者能改的"判据是那个脚本，而它的判断原来写在
`main()` 里 ⇒ 想证明它有牙，只能每次拿一趟 24 分钟的干净检出全量去撞。独立复审
（`.superpowers/d6/verify/D6_review_R1.md` §5 第 8 条）正打在这里：
"常量我动不了，但判据的**输入**是环境" —— 它不动脚本一个字节，就让它对
`collected 18 / deselected 1822` 的运行打"绿"。

所以决策抽成纯函数 `judge(...)`，本文件用合成输入逐条试六件事：每条都要能红，
而一份完全自洽的输入必须一条都不红（否则判据是噪声机）。`main()` 只剩 IO，不在这里测。

诚实边界：这里证的是**决策逻辑**有牙；解析器认不认得真实输出形状由
`test_parsers_recognize_the_real_output_shapes` 用真形状的行钉（反斜杠路径、`SKIPPED [3]`
分组、`collected N / M deselected / K selected`）。
"""
from __future__ import annotations

import importlib.util
import json
import pathlib

import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def pfct():
    spec = importlib.util.spec_from_file_location(
        "prove_fresh_checkout_tests", REPO / "scripts" / "prove_fresh_checkout_tests.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _reg(**over: object) -> dict:
    base = {
        "known_reds": {"tests/test_x.py::known_red": "干净树上没有真库（可见的未验证）"},
        "max_skipped": 2,
        "expected_selected": 100,
        "skip_locations": {"tests/test_x.py:10": 2},
        "known_side_effects": ["data/.secret_key", "data/chroma/"],
    }
    base.update(over)
    return base


def _judge(pfct, **over: object) -> list[str]:
    kwargs: dict = {
        "reg": _reg(),
        "counts": {"passed": 94, "skipped": 2, "deselected": 2, "failed": 1, "error": 1},
        "collected": 100,
        "failing": ["tests/test_x.py::known_red", "tests/test_y.py::boom"],
        "skip_map": {"tests/test_x.py:10": 2},
        "new_paths": ["data/.secret_key"],
        "text": "[N71 造库陷阱] 已武装，本趟未触发",
    }
    kwargs.update(over)
    return pfct.judge(**kwargs)


def test_a_fully_consistent_run_is_green(pfct) -> None:
    """先钉"不红"这一侧：自洽的输入必须一条都不报，否则判据一辈子红在噪声上。
    （`failing` 也要一起给：默认那份里有一条名单外的红，不给就永远不绿。）"""
    assert _judge(
        pfct,
        failing=["tests/test_x.py::known_red"],
        counts={"passed": 95, "skipped": 2, "deselected": 2, "failed": 1},
    ) == []


def test_teeth_collected_mismatch(pfct) -> None:
    """复审反例 G：只跑 18 条冒充 1838 条 ⇒ 必须红。"""
    assert any("收集数" in line for line in _judge(pfct, collected=18, reg=_reg(expected_selected=1838)))


def test_teeth_executed_plus_deselected_must_equal_collected(pfct) -> None:
    red = _judge(pfct, counts={"passed": 3, "skipped": 1, "deselected": 2})
    assert any("执行" in line and "排除" in line for line in red), red


def test_teeth_unknown_red_and_revived_red(pfct) -> None:
    """名单外红 ⇒ 红；登记过的红转绿 ⇒ 也红（那才是放宽用例的样子）。"""
    assert any("名单外" in line for line in _judge(pfct)), "名单外的失败没被抓到"
    assert any("变绿" in line for line in _judge(pfct, failing=[]))


def test_teeth_skip_ceiling_and_identity(pfct) -> None:
    """基数超上限 ⇒ 红；基数不变但**换人跳** ⇒ 也要红（复审 D′ 条）。"""
    over = _judge(
        pfct,
        counts={"passed": 95, "skipped": 5, "deselected": 0},
        skip_map={"tests/test_x.py:10": 5},
        reg=_reg(max_skipped=4, skip_locations={"tests/test_x.py:10": 5}),
    )
    assert any("上限" in line for line in over), over

    swapped = _judge(pfct, skip_map={"tests/test_z.py:99": 2})
    assert any("身份" in line for line in swapped), swapped


def test_teeth_skip_sum_must_match_the_summary_line(pfct) -> None:
    """登记条数与汇总行不等 ⇒ 红：有一类跳过没被 `-rA` 点名（模块级那种）。"""
    red = _judge(pfct, reg=_reg(skip_locations={"tests/test_x.py:10": 1}))
    assert any("没被点名" in line for line in red), red


def test_teeth_unlisted_side_effect(pfct) -> None:
    """跑完长出名单外的东西 ⇒ 红（逐文件快照，不信 git 的目录折叠）。"""
    red = _judge(pfct, new_paths=["data/.secret_key", "data/audit.db", "logs/app.log"])
    assert any("名单外" in line for line in red), red
    assert "data/audit.db" in "".join(red), "造出来的开发库没被点名 —— 那正是最该看见的一项"


def test_teeth_tripwire_caught_late_and_unarmed(pfct) -> None:
    """陷阱三种不许沉默的读数：抓到 / 出现太晚没抓到名字 / 压根没武装。"""
    assert any("造库陷阱响" in line for line in _judge(
        pfct, text="[N71 造库陷阱] 抓到 1 个点名： tests/a.py::t1"))
    assert any("没抓到名字" in line for line in _judge(
        pfct, text="[N71 造库陷阱] 已武装，但收尾时该文件存在而没有任何点名"))
    assert any("没武装" in line for line in _judge(pfct, text="什么都没打"))


def test_parsers_recognize_the_real_output_shapes(pfct) -> None:
    """解析器用**真实形状**的行喂。反斜杠与换行用 `chr()` 拼：这台机器上把 `\\` 写进
    内联字符串会被转义层吃掉（今晚在同一件事上踩过三次，包括把自己的源文件写坏一次）。"""
    bs, nl = chr(92), chr(10)
    sample = (
        f"collected 1843 items / 8 deselected / 1835 selected{nl}"
        f"SKIPPED [1] tests{bs}test_hush_server.py:513: 拿不到真实形状（未验证，不等于通过）{nl}"
        f"SKIPPED [3] tests{bs}test_chain_concurrency.py:357: 缺 TEST_PG_DATABASE_URL{nl}"
        f"FAILED tests{bs}test_x.py::t_one - AssertionError: x{nl}"
        f"ERROR tests{bs}test_y.py::t_two - RuntimeError: y{nl}"
        f"= 1814 passed, 16 skipped, 8 deselected in 1200.00s (0:20:00) ={nl}"
    )
    assert pfct.parse_collected(sample) == 1843
    assert pfct.parse_collected("2 workers [1843 items]\n") == 1843, (
        "xdist 的收集数形状必须能读；读不到就会把一整趟并行跑成 BLOCKED")
    assert pfct.parse_collected("1 worker [1843 items]\n") == 1843
    assert pfct.parse_counts(sample) == {"passed": 1814, "skipped": 16, "deselected": 8}
    assert pfct.parse_skip_locations(sample) == {
        "tests/test_hush_server.py:513": 1,
        "tests/test_chain_concurrency.py:357": 3,
    }
    assert pfct.parse_failing(sample) == ["tests/test_x.py::t_one", "tests/test_y.py::t_two"]


def test_registry_requires_every_field(pfct, tmp_path, monkeypatch) -> None:
    """缺必填字段 ⇒ BLOCKED（不是"当没这条判据"）；坏 JSON ⇒ BLOCKED 而不是判据红。

    这条自己差点写成危险的样子：原先直接覆写仓库里那份名单再"尽力复原" —— 那正是
    D6 复审打掉造库陷阱删除行为时的同一条理由：**测试仪器没有权力改它检查的对象**，
    写坏了或中途崩了，判据就静默退化成空名单。现在 monkeypatch 模块级常量指向
    tmp_path 的副本，仓库里那份只读不写。
    """
    real = REPO / "scripts" / "fresh_checkout_known_reds.json"
    good = json.loads(real.read_text(encoding="utf-8"))
    required = {"known_reds", "max_skipped", "expected_selected", "skip_locations", "known_side_effects"}
    assert required <= set(good), "仓库里那份名单本身缺字段 —— 判据今天根本跑不起来"
    assert sum(good["skip_locations"].values()) == good["max_skipped"], "跳过身份表与基数上限不闭合"

    target = tmp_path / "registry.json"
    monkeypatch.setattr(pfct, "KNOWN_REDS_FILE", target)

    def _write(payload: dict) -> None:
        target.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8", newline="\n")

    for missing in ("expected_selected", "skip_locations", "known_side_effects", "max_skipped"):
        _write({k: v for k, v in good.items() if k != missing})
        with pytest.raises(RuntimeError) as exc:
            pfct.load_registry()
        assert missing in str(exc.value), str(exc.value)

    target.write_text("{ not json", encoding="utf-8", newline="\n")
    with pytest.raises(RuntimeError, match="不是合法 JSON"):
        pfct.load_registry()

    sneaky = dict(good)
    sneaky["known_reds"] = {"tests/a.py::t": "   "}
    _write(sneaky)
    with pytest.raises(ValueError):
        pfct.load_registry()

    over = dict(good)
    over["known_reds"] = {f"tests/a.py::t{n}": "理由" for n in range(5)}
    _write(over)
    with pytest.raises(ValueError, match="超过上限"):
        pfct.load_registry()

    _write(good)
    assert pfct.load_registry()["expected_selected"] == good["expected_selected"]


def test_the_script_never_mutates_the_repository(pfct) -> None:
    """判据不许动它检查的东西：不许出现 `checkout`/`restore`/`stash`/`clean`
    这类会吃掉并发会话未提交改动的调用；删除只许发生在**自己刚建的那棵树**上，
    且必须与 `created_here` 同条件。"""
    source = (REPO / "scripts" / "prove_fresh_checkout_tests.py").read_text(encoding="utf-8")
    for forbidden in ('"checkout', '"restore', '"stash', '"clean'):
        assert forbidden not in source, f"判据里出现了 {forbidden} —— 它会毁掉别人的未提交工作"
    assert "created_here" in source and '"worktree", "remove"' in source


def test_temproot_sits_beside_the_worktree_not_inside_it(pfct, tmp_path) -> None:
    """basetemp 要是落在检出树**里面**，`tree_snapshot` 每次都会把它读成名单外副作用。"""
    dest = tmp_path / "cwt"
    root = pfct.pytest_temproot_for(dest, "0123456789abcdef0123456789abcdef")
    assert root.parent == dest.parent, (root, dest)
    assert dest not in root.parents, f"basetemp 落在了检出树里：{root}"


def test_temproot_follows_the_worktree_out_of_the_system_temp(pfct) -> None:
    """第 10 趟的 122 条假红就是这么来的：`%TEMP%` 被清扫器中途啃掉，
    pytest 的 basetemp 与判据自建的检出一起没了 —— 读数像整库回归，代码一行没变。
    所以 `--worktree` 指到哪儿，basetemp 就得跟到哪儿，并且对同一个 sha 是确定的。

    这里用的是**假路径**（`Z:/...`）而不是 `tmp_path`：`tmp_path` 本身就住在系统临时目录里，
    拿它当"树外"会把这条断言变成永远测不到东西的摆设。纯路径算术，不落盘。
    """
    import tempfile

    dest = pathlib.Path("Z:/ops/durable_cwt")
    sha = "a" * 40
    first = pfct.pytest_temproot_for(dest, sha)
    assert first == pfct.pytest_temproot_for(dest, sha), "同一份提交应当得到同一个落点"
    assert str(tempfile.gettempdir()).lower() not in str(first).lower(), (
        f"仍然挂在系统临时目录上：{first}"
    )
    assert first.parent == dest.parent, (first, dest)
