"""HUSH 发现的缺陷登记册：每条一个**改前能红**的常驻回归（规格 §8）。

命名约定 `test_f<n>_<现象>`。每条的 docstring 就是六段格式里的"现象/根因"两段，
`Run:` 行贴的是可复制的复现命令。新增一条就顺手在 docs/KNOWN_GAPS.md 里编号，别攒着。

`test_j*_*` 那一组不是"发现"，是 **Task 3 剧本自己的判据**：j1/j2/j3 每一步的形状（谁的 token、
用哪个查询参数、"关联"到底有没有成立）。它们与执行器台账的判据（tests/test_hush_executor.py）
分工不同 —— 那边管"执行器会不会说谎"，这边管"剧本会不会把产品读错"。

口径（评审结转的三条）：
  * **hermetic**：一组用例都不碰 `data/audit.db`，也不起真子进程；HTTP 一律走
    `httpx.MockTransport`（换掉套接字，`JourneyClient` 与 j1–j3 的真码照跑），锚点那一条
    用 `synthetic_dev_db` 那份"在本用例自己的 tmp_path 里造合成靶"的姿势；
  * 每条都要能红：报告的变异表逐条列"改坏 → 哪几条红"；
  * 不硬编码项数：凡是要跟"本轮接了几步"挂钩的数，一律从 `planned_steps()` / `TIMEBOX` 现算。
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

import httpx
import pytest

REPO = Path(__file__).resolve().parent.parent


def _load_run_human_journey():
    """按文件路径加载执行器（scripts/ 不是包；先登记 sys.modules 再 exec，同 test_scripts_importable）。

    姿势与 tests/test_hush_executor.py:46 的 D-T1 一致：`hush_server` 必须**先以真名**登记，
    否则执行器里 `except hush_server.ServerLifecycleError` 接不住测试抛的那个异常
    （两份模块对象 = 两个不同的类）。`hush_client`（Task 3 起执行器也 import 它）同理。
    """
    for name, rel in (("hush_server", "scripts/hush_server.py"), ("hush_client", "scripts/hush_client.py")):
        if name not in sys.modules:
            _load_module(name, rel)
    return _load_module("jh_for_findings", "scripts/run_human_journey.py")


def _load_module(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, REPO / rel)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _config_module():
    spec = importlib.util.spec_from_file_location("cfg_under_test", REPO / "app/core/config.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["cfg_under_test"] = mod
    spec.loader.exec_module(mod)
    return mod


_LOADED_NAMES = ("hush_server", "hush_client", "jh_for_findings", "cfg_under_test")
_PRIOR_MODULES = {name: sys.modules[name] for name in _LOADED_NAMES if name in sys.modules}


@pytest.fixture(scope="module", autouse=True)
def _restore_sys_modules_when_this_module_finishes():
    """Min-7 的同一条规矩：本文件为了 D-T1 必须把 scripts/ 的模块以真名登记，
    但跑完要还原，不让同会话后面任何 `import hush_server` 拿到这份手工 exec 出来的对象。"""
    yield
    for name in _LOADED_NAMES:
        if name in _PRIOR_MODULES:
            sys.modules[name] = _PRIOR_MODULES[name]
        else:
            sys.modules.pop(name, None)


jh = _load_run_human_journey()
hs = sys.modules["hush_server"]

#: 用例里当哨兵用的一串口令。**任何**一条用例的产物（stdout/JSON/detail/hint）里出现它都是缺陷。
@pytest.fixture(autouse=True)
def _isolated_runtime_between_tests():
    """Task 5 的卫生修正（与 `tests/test_hush_executor.py` 的 `_isolated_runtime` 同源）。

    这个文件里的剧本读 `_RUNTIME`（token / project_id / db / finding_seeded*）。
    没有逐条清空时，上一条留下的 `db` 会让下一条"本轮没有副本库"的用例
    **真的去篡改了上一个用例的库** —— 于是 `verify_calls == 2` 这种形状读起来像
    接线层写错了，其实是夹具在互相串。跨用例的状态共享本身就是一种空真。
    """
    jh._RUNTIME.clear()
    yield
    jh._RUNTIME.clear()


SENTINEL_PW = "SENTINEL-HUSH-PASSWD-not-real"
#: 演示账号口令（F-3）：源码字面量，不是秘密，但同样不许被回显进台账。
AUDITOR_PW = jh.AUDITOR_DEMO_PASSWORD


# ───────────────────── F-1（N62）：口令每构造一次就换一个 ─────────────────────


def test_f1_default_admin_password_is_not_regenerated_every_construction(tmp_path: Path, monkeypatch) -> None:
    """F-1（P 类，N62）：没给 DEFAULT_ADMIN_PASSWORD 时，构造 Settings 会**每次重新随机**并覆写
    `data/.generated_admin_password` —— HUSH 探针实测：只调一次 get_settings()，该文件 md5 就变了。
    后果是真人不知道口令，主旅程第一步就卡死。

    修法：非生产缺省时"生成一次并持久复用"，且把该文件当成本机状态而非凭据（口径不变），
    但同一份内容必须稳定；生产仍然拒绝静默降级。

    Run: `.venv/Scripts/python.exe -X utf8 -m pytest tests/test_human_journey_findings.py -q -p no:cacheprovider`
    """
    cfg = _config_module()
    pointer = tmp_path / ".generated_admin_password"
    monkeypatch.setattr(cfg, "GENERATED_PASSWORD_FILE", pointer, raising=False)
    for key in ("DEFAULT_ADMIN_PASSWORD", "SECRET_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("ENV", "development")
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path/'x.db'}")
    cfg.get_settings.cache_clear()
    first = cfg.Settings().default_admin_password
    second = cfg.Settings().default_admin_password
    cfg.get_settings.cache_clear()
    assert _pw_digest(first) == _pw_digest(second), \
        "两次构造拿到不同口令 —— 真人无法登录，且每次都把文件刷掉"
    assert _pw_digest(pointer.read_text(encoding="utf-8")) == _pw_digest(first), \
        "持久化的必须是生效的那个原值，不是哈希"
    cfg.get_settings.cache_clear()
    # 第三次仍要同值：轮转是"每一次构造"都发生的，只比两次会漏掉缓存失效后的那一支
    assert cfg.Settings().default_admin_password == first


def test_f1_production_still_refuses_a_missing_admin_password(tmp_path: Path, monkeypatch) -> None:
    """F-1 的另一面：修"生成一次并复用"绝不许把生产那条硬线一起松掉 ——
    `ENV=production` 且没给 `DEFAULT_ADMIN_PASSWORD` 仍然必须**拒绝启动**（口径不变）。

    这条是给"顺手把 if 删了省事"那种修法准备的：上一条只断非生产，本条断生产。
    """
    cfg = _config_module()
    monkeypatch.setattr(cfg, "GENERATED_PASSWORD_FILE", tmp_path / ".generated_admin_password", raising=False)
    monkeypatch.delenv("DEFAULT_ADMIN_PASSWORD", raising=False)
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("DEBUG", "false")
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path/'x.db'}")
    monkeypatch.setenv("SECRET_KEY", "a-strong-non-production-key-long-enough-3233")
    monkeypatch.setenv("CORS_ORIGINS", "https://audit.example.gov.cn")
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    cfg.get_settings.cache_clear()
    with pytest.raises(Exception) as excinfo:  # pydantic 会把 ValueError 包一层 ValidationError
        cfg.Settings()
    assert "DEFAULT_ADMIN_PASSWORD" in str(excinfo.value), excinfo.value
    assert not (tmp_path / ".generated_admin_password").exists(), \
        "生产分支却去生成/落盘了口令：那条「必须显式设置」的硬线被绕开了"
    cfg.get_settings.cache_clear()


# ──────── F-1 的另一半（评审 I-1/I-2 + WI-3）："稳定"之外还要"能用、且说得是实话" ────────


class _RecordingLogger:
    """接住 `_stable_generated_password` 的告警。

    不用 caplog：`_config_logger()` 走 `app.core.logging.get_logger`，那条路上 handler/propagate
    是本应用自己的口径，caplog 能不能看见取决于它 —— 判据不该押在这种事上。
    """

    def __init__(self) -> None:
        self.warnings: list[str] = []

    def warning(self, fmt: object, *args: object) -> None:
        text = str(fmt)
        self.warnings.append(text % args if args else text)

    def __getattr__(self, _name: str):
        return lambda *a, **kw: None


def _dev_settings(cfg, tmp_path: Path, monkeypatch, pointer: Path) -> str:
    """按开发态构造一次 Settings，指针文件换成 `pointer`，返回**生效的**缺省 admin 口令。"""
    monkeypatch.setattr(cfg, "GENERATED_PASSWORD_FILE", pointer, raising=False)
    monkeypatch.delenv("DEFAULT_ADMIN_PASSWORD", raising=False)
    monkeypatch.setenv("ENV", "development")
    monkeypatch.setenv("DEBUG", "true")
    monkeypatch.setenv("SECRET_KEY", "a-strong-dev-key-long-enough-323333")
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path/'x.db'}")
    cfg.get_settings.cache_clear()
    return cfg.Settings().default_admin_password


def _pw_digest(value: str) -> str:
    """口令比较一律走摘要。

    为什么不用 `assert a == b`：pytest 的断言重写会把**操作数原值**打进 stdout（本轮变异跑
    `MY-i` 时它就干了这件事 —— 第一版 `f1_red.txt` 里因此出现过一枚生成的口令形状的值），
    "口令绝不进 stdout/JSON/日志/报告"是这个项目的硬线（R-H1）。摘要比较红的时候只暴露两个
    16 位十六进制串，够定位、不漏值。
    """
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def test_f1_pointer_paths_are_resolved_from_the_repo_root_not_from_cwd() -> None:
    """WI-3 第 3 点：`GENERATED_PASSWORD_FILE` 原来是 `Path("data/.generated_admin_password")`，
    **相对 cwd** —— 评审探针实测换 cwd 启动就在 temp 下另建一份，于是同一台机器两份"生效口令"。

    这一条钉两件事：路径从仓库根解析（绝对），而且 `_SECRET_KEY_FILE` 走**同一条**口径
    （brief 明写"别只改一半"：只钉口令，留下的就是"口令稳定、密钥仍跟着 cwd 漂"这种更难查的组合，
    而密钥漂一次 = 全员 JWT 失效一次）。
    变异形状：把任一半换回相对路径（MY-h）→ 这一条红。
    """
    cfg = _config_module()
    for name in ("GENERATED_PASSWORD_FILE", "_SECRET_KEY_FILE"):
        path = Path(getattr(cfg, name))
        assert path.is_absolute(), (name, str(path))
        assert path == REPO / "data" / path.name, (name, str(path), str(REPO / "data" / path.name))
        assert path.parent == REPO / "data", name


def test_f1_pointer_does_not_follow_cwd_into_another_file(tmp_path: Path, monkeypatch) -> None:
    """换 cwd 启动**不许**在 cwd 下面另建一份指针：生效口令只来自被钉住的那一个路径。

    这是评审探针里 `os.chdir(tempfile)` 那一条的常驻版本（原来只活在 untracked 探针
    `f1_green_probe.py:27` 那句"指针是相对 cwd 的"里，不在套件里。
    复核 N-2c 就是盯这一句：那里原先写的是 `F-7`，而 `F-7` 是计划**预登记给 Task 5** 的号
    （R-H10 的号段规矩），本轮的问题不该占它。这条 docstring 曾经把冲突带了回来，
    所以同轮加上了 `test_no_stray_pre_registered_finding_id_in_hush_sources` 那条源码面判据。）
    """
    cfg = _config_module()
    cwd_here = tmp_path / "elsewhere"          # 假装的启动目录
    cwd_here.mkdir()
    pointer = tmp_path / "pinned" / "data" / ".generated_admin_password"   # 被钉住的那一份
    monkeypatch.chdir(cwd_here)
    pw = _dev_settings(cfg, tmp_path, monkeypatch, pointer)
    assert pointer.exists(), "被钉住的指针文件没写出来 —— 生效口令的来源换了地方"
    assert not (cwd_here / "data" / ".generated_admin_password").exists(), \
        "换 cwd 就在 cwd 下另建了一份指针（评审探针复现的那个形状）"
    assert _pw_digest(pw) == _pw_digest(pointer.read_text(encoding="utf-8")), "文件里的值不是生效口令"


def test_f1_the_pointer_content_is_exactly_the_effective_password(tmp_path: Path, monkeypatch) -> None:
    """WI-3 第 3 点第二面：**文件内容 == 生效口令**（原值，不是哈希、不是派生值）。

    这条是"真人能不能登进去"的定义本身：报告 §1 那句"F-1 = N62 真修 ✅"如果只成立到
    "值稳定"，那它还没被任何东西证明过（评审 I-1）。
    """
    cfg = _config_module()
    pointer = tmp_path / ".generated_admin_password"
    pw = _dev_settings(cfg, tmp_path, monkeypatch, pointer)
    assert _pw_digest(pw) == _pw_digest(pointer.read_text(encoding="utf-8")), "生效口令不等于文件内容"
    assert pw.startswith("Hush-dev@"), "本次生成的值应当是那个形状（外来值另有用例）"


def test_f1_editing_the_pointer_file_changes_the_effective_password(tmp_path: Path, monkeypatch) -> None:
    """WI-3 第 3 点第三面：**人为改文件后生效口令跟着变**（这条正是 WI-3 第 1 点不选"自动重写"的理由）。

    两次构造之间把文件换成别的值，第二次构造必须照用新值 —— 否则"开发态唯一的人可读、可改的
    口令入口"就是假的，而下面那条外来值用例的前提（照用 + 告警）也不成立。
    """
    cfg = _config_module()
    pointer = tmp_path / ".generated_admin_password"
    _dev_settings(cfg, tmp_path, monkeypatch, pointer)
    hand_written = "Hush-dev@handwritten-value"
    pointer.write_text(hand_written + "\n", encoding="utf-8", newline="\n")
    edited = _dev_settings(cfg, tmp_path, monkeypatch, pointer)
    assert _pw_digest(edited) == _pw_digest(hand_written), "人为改过的文件没有跟着变成生效口令"


def test_f1_a_foreign_shape_pointer_value_is_honored_but_warned_loudly(tmp_path: Path, monkeypatch) -> None:
    """WI-3 第 1 点：垃圾值**不许静默生效**（评审探针 A：写一句话 → 它原样成为 admin 口令，
    不告警、不改写文件）。这里选"响亮告警 + 仍然照用"那一支，并把后果链点名。

    告警必须说到三件事，少一件都不算说真话：
      1. 它现在**就是**生效 admin 口令（不是"一个参考值"）；
      2. 它很可能与库里 admin 的哈希不匹配；
      3. 下一次 development 启动 bootstrap 会把哈希重写成它 → `data/audit.db` 的 md5 变 →
         钉着这个 md5 的那些处（口径见 `docs/OPERATIONS.md` §0.7）与 HUSH 的锚点检查会报红，
         **要人重锚**。
    同时**绝不打印值本身**。
    变异形状：去掉那条 warning（MY-g）→ 这一条红。
    """
    cfg = _config_module()
    pointer = tmp_path / ".generated_admin_password"
    stale = "Xk8fQ2mZ"                      # 修复前旧代码留下的轮转值形状：22 字节、无 `Hush-dev@` 前缀
    pointer.write_text(stale + "\n", encoding="utf-8", newline="\n")
    recorder = _RecordingLogger()
    monkeypatch.setattr(cfg, "_config_logger", lambda: recorder, raising=False)
    pw = _dev_settings(cfg, tmp_path, monkeypatch, pointer)
    assert _pw_digest(pw) == _pw_digest(stale), "外来值应当照用（重写那一支是刻意没选的，理由写在代码注释里）"
    joined = " ".join(recorder.warnings)
    assert joined, "外来值静默生效了 —— 一句告警都没有（评审探针 A 的形状）"
    assert "生效 admin 口令" in joined, joined
    assert "bootstrap" in joined and "md5" in joined, f"后果链没点名：{joined}"
    assert stale not in joined, "告警把口令本身打印出来了"
    assert pointer.read_text(encoding="utf-8").strip() == stale, "不该由 import 替人重写这个文件"


def test_f1_a_corrupt_pointer_file_warns_instead_of_killing_startup(tmp_path: Path, monkeypatch) -> None:
    """非 UTF-8 的指针文件（评审探针 B）：不许炸启动，但**也不会被修好** —— 这一条把取舍钉住。

    今天的行为是"本次内存内稳定 + 警告"，坏文件不覆写，于是下一次启动还会换一个口令。
    这是**已知未解**的一半（旧病在这个形状下继续发作），判据的作用就是让它别被当成已修：
    警告必须点名"下一次启动还会换"与"请人工修好或改用环境变量"。
    """
    cfg = _config_module()
    pointer = tmp_path / ".generated_admin_password"
    pointer.write_bytes(b"\xff\xfe\x00broken\x00\xff")
    recorder = _RecordingLogger()
    monkeypatch.setattr(cfg, "_config_logger", lambda: recorder, raising=False)
    pw = _dev_settings(cfg, tmp_path, monkeypatch, pointer)
    assert pw.startswith("Hush-dev@"), "回退值应当是本次生成的形状"
    joined = " ".join(recorder.warnings)
    assert "下一次启动还会换一个" in joined, f"没把'坏文件没被修好'说出口：{joined}"
    assert pointer.read_bytes() == b"\xff\xfe\x00broken\x00\xff", "这一支不许覆写那个文件（同上不自动重写）"


# ─────────────────── Task 3 剧本判据：J1 两个身份 ───────────────────


class _FakeApp:
    """可控的虚拟服务端：**只换套接字**（`httpx.MockTransport`），`JourneyClient` 与 j1–j3 的真码照跑。

    每个开关复现一个"真跑里量到过"或"真跑迟早会撞上"的形状；开关的名字就是那条判据读得出的东西。
    把客户端整个换成桩的话，"发错查询参数 / 解错信封 / 把口令拼进结论"这三类病就没人管了 ——
    这里刻意不用桩，就是为了那三段真码在常驻回归里也是真跑的。
    """

    PID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    DOC = "11111111-2222-3333-4444-555555555555"
    FID = "ffffffff-0000-1111-2222-333333333333"
    RID = "99999999-8765-4321-fedc-baaaaaaaaaaa"
    #: j5/j7 读到的那条结论的标题（探针实测的种子行标题里也有这一段 CJK 连续串）。
    #: j7 拿它当"文书里到底有没有这条结论"的指纹，所以 ideal 与 measured 两种文书只差这一段。
    FINDING_TITLE = "连号发票疑似重复报销"

    def __init__(self, **shapes: object) -> None:
        self.shapes: dict[str, object] = {
            "login_status": 200,
            "upload_status": 200,
            "project_in_list": True,
            "project_name_ok": True,
            "doc_visible_in_project": True,
            "doc_visible_in_bogus_project": False,
            "doc_in_pool": True,
            "pool_project_id": None,          # None = 回我们写进去的那个 pid；"" = F-20 的硬编码空串
            "me_id_by_token": {"tok-admin": "id-admin", "tok-auditor": "id-auditor",
                               "tok-reviewer": "id-reviewer", "tok-user": "id-user",
                               "tok-superadmin": "id-superadmin"},
            # ── 形状注入（I-3）：None = 走上面那些正常形状；给了值就**原样**当信封的 data 回，
            #    用来造"端点回裸列表/标量"这一族。评审探针 P1/P2 的形状就在这里复现。
            "created_data": None,        # POST /projects/
            "project_list_data": None,   # GET /projects/
            "upload_data": None,         # POST /documents/upload
            "pool_data": None,           # GET /documents/
            # 传输族注入（I-4）：`boom` 给了就抛，`boom_when` 决定**在哪一次调用上**抛。
            # 评审探针 P6 量的就是"同一个故障在第 1 次与第 2 次调用上拿到两种判词"，
            # 所以这里必须能把故障精确放到后续调用上。
            "boom_when": None,           # None = 每次调用都抛；(METHOD, 路径子串) = 只在那次调用上抛
            "bogus_status": 200,         # 对照组那个不存在的项目回什么：200=看得见/看不见，404/422=拒绝，500=服务端坏了
            "drop_me_role": False,       # /auth/me 整个不回 role 字段（与"回成别人的角色"是两种病）
            "me_role_swap": False,         # /auth/me 把两个身份的角色对调（"读回别人的角色"那一面）
            # ── Task 4 的注入面（默认 = **理想服务端**：`test_run_journey_emits_each_wired_step_exactly_once`
            #    要求全部已接线步骤都绿，所以"今天真跑到的坏形状"一律由下面这些开关复现）──
            "analyze_source": "rule_engine",     # /analysis/analyze 的 source（"llm" = N16 回归的形状）
            "analyze_provider": "mock",          # provenance.llm_provider
            "analyze_used_mock": True,           # provenance.used_mock
            "analyze_no_provenance": False,      # True = 产物里根本没有 provenance 这个 dict
            "analyze_issues": 3,                 # 这次分析产出几条结论（j5 的"产了却不落库"要看这个数）
            "doc_analyze_issues": 3,             # documents/{id}/analyze 产出几条 detected_issues
            "doc_analyze_source": None,          # 实测今天：没有 source/provenance 两键（F-27）；给值就模拟带标签的产物
            "findings_rows": "default",          # "default"=一条由 id-admin 产出的行；[]=库里没行
            "review_status": {"admin": 403, "auditor": 403, "user": 403, "reviewer": 200,
                              "superadmin": 200},
            "register_role": "reviewer",         # 理想：注册即得可复核角色；实测今天是 "user"（F-5）
            "upload_reject": "ideal",            # ideal=400 可读信封；measured=本轮实测的坏形状；broken=500 裸 HTML
            "register_status": 200,                # 422 = 我们送进去的输入被拒（剧本病，不是产品病）
            # ── Task 5 的三个新面：报告双态（J7）、链（J8/J8b）、错误信封（J9）──
            "report_state1": 409,                  # 未复核时报告端点回什么（实测=409 真状态码；"wrapped"=200+code!=0）
            "report_state2": 200,                  # 复核之后（实测=200 + 报告 id）
            #: 那条 409 的 body 里产品自报的"高危"取值集合（WI-5b-2 的就地读注入面）。
            #: 默认 = **2026-10-22 探针在真服务端读到的原文**；给别的值 = 模拟产品换了词表；
            #: 给 "absent" = body 里根本没有这个键（那是另一种诚实形状，不许被读成"产品不数任何档"）。
            "report_409_severities": ["high", "严重", "重大", "高"],
            "report_body": "ideal",                # ideal=文书里有那条结论；measured=实测形状（0 项问题、不含结论）
            "download_status": 200,                # 404/500 = 出得了报告却下不下来
            "verify_after_tamper": "broken",       # 篡改之后第二次校验：broken=点名（工作）/ok=装饰品/shapeless=没给可核对的东西
            "verify_first": "ok",                  # 第一次校验（篡改**之前**）：ok=链干净；broken=没有可判的基线
            "error_shape": "ideal",                # J9 那一族误操作的响应形状（ideal=实测的可读信封）
            # ── Task 6 巡检的注入面 ──
            # None = 这个假服务端**没有** /api/openapi.json 这条路（404），复现 R-H31 那条边界；
            # 给了 [(METHOD, path)] 就按它声明（巡检的用表因此仍是被测系统自己端出来的）。
            "openapi_routes": None,
            "unauth_write_status": 401,            # 200 = F-8 那一族（无鉴权却能写）；403/401 = 正常
            "unauth_write_shape": "ideal",         # ideal=可读拒绝；坏形状由 _shape_response 复现（状态仍按上面那个）
            "list_shape": "default",               # 查1 的列表端点形状（default = 走本文件既有的那些分支）
        }
        self.shapes.update(shapes)
        self.requests: list[httpx.Request] = []
        self.logins: list[tuple[str, str]] = []
        self.project_name: str | None = None
        self.upload_form: str = ""
        self.bad_uploads: list[str] = []
        self.review_attempts: list[tuple[str, int]] = []
        self.registrations: list[dict] = []
        self.report_requests: list[str] = []
        self.error_requests: list[str] = []
        self.verify_calls = 0

    def _ok(self, data: object) -> httpx.Response:
        return httpx.Response(200, json={"code": 0, "message": "success", "data": data})

    #: J9 六类真人误操作的**实测**响应（探针 `.superpowers/evidence/probe_t5.txt` 逐条抄下来的原文形状）
    _MEASURED_ERRORS: dict[str, tuple[int, dict]] = {
        "no-token": (401, {"code": 401, "message": "Missing or invalid authorization header", "data": None}),
        "bad-token": (401, {"code": 401, "message": "Invalid credentials", "data": None}),
        "garbage-pagination": (422, {"code": 422, "message": "请求参数验证失败", "data": [
            {"field": "query.page_size", "message": "Input should be greater than or equal to 1",
             "type": "greater_than_equal"}]}),
        "unknown-id": (404, {"code": "not_found", "message": "项目不存在",
                             "data": {"resource": "项目", "id": "00000000-0000-0000-0000-000000000000"}}),
        "empty-name": (422, {"code": 422, "message": "请求参数验证失败", "data": [
            {"field": "body.name", "message": "String should have at least 2 characters",
             "type": "string_too_short"}]}),
        "oversize-name": (422, {"code": 422, "message": "请求参数验证失败", "data": [
            {"field": "body.name", "message": "String should have at most 200 characters",
             "type": "string_too_long"}]}),
    }

    def _error_case(self, request: httpx.Request) -> str | None:
        """这一次请求是不是 j9 的六类误操作之一（按 j9 真会发出去的姿势认，不按名字猜）。"""
        path, method = request.url.path, request.method
        auth = request.headers.get("Authorization") or ""
        if (path, method) == ("/api/v1/projects/", "GET") and not auth:
            return "no-token"
        if (path, method) == ("/api/v1/projects/", "GET") and auth.endswith("not-a-real-token"):
            return "bad-token"
        if (path, method) == ("/api/v1/projects/", "GET") and request.url.params.get("page_size") == "0":
            return "garbage-pagination"
        if method == "GET" and path.startswith("/api/v1/projects/") and "00000000-0000" in path:
            return "unknown-id"
        if (path, method) == ("/api/v1/projects/", "POST"):
            name = str(json.loads(request.content or b"{}").get("name") or "")
            return "empty-name" if len(name) <= 1 else ("oversize-name" if len(name) > 200 else None)
        return None

    def _shape_response(self, mode: str, *, status: int, message: str) -> httpx.Response:
        """一张表复现"可读拒绝"的五种坏形状（j3b / j7 / j9 三族判据共用同一批注入）。"""
        if mode == "broken_500":
            return httpx.Response(503, json={"code": "service_unavailable",
                                             "message": message or "审计服务暂时不可用，请稍后重试", "data": None})
        if mode == "html":
            return httpx.Response(400, text="<!DOCTYPE html><html><body>Internal Error</body></html>",
                                  headers={"content-type": "text/html"})
        if mode == "empty_message":
            return httpx.Response(status, json={"code": status, "message": "  ", "data": None})
        if mode == "code_zero":
            return httpx.Response(status, json={"code": 0, "message": message or "success", "data": None})
        if mode == "leak":
            return httpx.Response(status, json={"code": status,
                                                "message": "参数不合法：D:\\工作\\audit\\.superpowers\\tmp\\x\\a.txt",
                                                "data": None})
        if mode == "wrapped":
            # 拒绝被包成接受（技能通道那一族，KNOWN_GAPS 已登记）：HTTP 200 而 code != 0
            return httpx.Response(200, json={"code": "conflict", "message": message or "存在未复核的高危结论",
                                            "data": None, "success": False})
        return httpx.Response(status, json={"code": status, "message": message, "data": None})

    def _error_response(self, label: str) -> httpx.Response:
        """j9 那一族的响应形状：`error_shape="ideal"` 给**实测到的**可读信封，
        其余给六种坏形状（`broken_500 / html / empty_message / code_zero / leak / wrapped`，
        见 `_shape_response`）加一支表外的 `auth_404`（鉴权失败被答成"不存在"）。"""
        mode = str(self.shapes["error_shape"])
        status, payload = self._MEASURED_ERRORS[label]
        if mode != "ideal":
            if label in ("no-token", "bad-token") and mode == "auth_404":
                return httpx.Response(404, json={"code": "not_found", "message": "项目不存在", "data": None})
            return self._shape_response(mode, status=status, message=str(payload.get("message") or ""))
        return httpx.Response(status, json=payload)

    def _bad_upload_label(self, form_text: str) -> str | None:
        """这次 POST 是不是三种坏上传之一（R-H11）？按 multipart 里的文件名认。"""
        for label, marker in (("zero_byte", "hush-zero-byte.txt"),
                              ("illegal_type", "hush-bad.exe"),
                              ("overlong_name", "HUSH 超长文件名")):
            if marker in form_text:
                return label
        return None

    def _rejection(self, label: str) -> httpx.Response:
        """坏上传的响应形状：`upload_reject="ideal"` 给理想的可读 400；`"measured"` 给本轮实测到的坏形状。"""
        mode = str(self.shapes["upload_reject"])
        if mode == "broken":
            return httpx.Response(500, text="<html><body>Traceback (most recent call last) …</body></html>",
                                  headers={"content-type": "text/html"})
        if mode == "ideal":
            return httpx.Response(400, json={"code": 400, "message": f"文件不符合要求（{label}）：请重新选择",
                                             "data": None})
        if label == "zero_byte":
            # 实测：0 字节文件被**静默接受**（探针 probe.py）
            return self._ok({"id": self.DOC, "filename": "hush-zero-byte.txt", "file_size": 0,
                             "file_path": f"uploads/{self.DOC}_hush-zero-byte.txt"})
        if mode == "leaky_400":
            # 档位是对的（400），但 message 里把服务端绝对路径原样端出来 —— 评审 I-1 要的那一面
            return httpx.Response(400, json={
                "code": 400,
                "message": "文件名非法：D:\\工作\\audit\\.superpowers\\tmp\\uploads\\x.txt",
                "data": None})
        if label == "overlong_name":
            # 实测：503 + 原始 OSError + 服务端绝对路径泄漏
            return httpx.Response(503, json={
                "code": "service_unavailable",
                "message": "文档解析失败（save_upload）：[Errno 22] Invalid argument: "
                           "'D:\\\\工作\\\\audit\\\\.superpowers\\\\tmp\\\\x\\\\uploads\\\\a_HUSH 超长名.txt'",
                "data": {"service": "document_parse", "label": "save_upload"}})
        return httpx.Response(400, json={"code": 400, "message": "不支持的文件类型: .exe (允许: .pdf, .txt)",
                                         "data": None})

    def _list_response(self, shape: str) -> httpx.Response:
        """查1 的列表端点形状（spec §6.1 三条各有一种"缺一条"的形状复现它）。"""
        if shape == "items_total":
            return self._ok({"items": [{"id": self.PID, "name": "hush"}], "total": 1,
                             "page": 1, "page_size": 50, "total_pages": 1})
        if shape == "no_total":
            return self._ok({"items": [{"id": self.PID, "name": "hush"}]})
        if shape == "empty_without_total":
            return self._ok({"items": []})
        if shape == "empty_with_total":
            return self._ok({"items": [], "total": 0, "page": 1, "page_size": 50})
        if shape == "object_no_items":
            # F-30 那一族的真形状：巡检按"段数最少 → 字典序"在这一域里挑中的是一条**对象**端点
            # （真跑里 `/api/v1/health/`、`/api/v1/dashboard/summary` 就是这个形状）——
            # 200、dict、信封都对，但 dict 里压根没有 items 这个键。
            return self._ok({"service": "hush-audit", "status": "ok", "timestamp": "2026-10-22T00:00:00Z"})
        if shape == "html_page":
            return httpx.Response(200, text="<!DOCTYPE html><html><body>Server Error</body></html>",
                                  headers={"content-type": "text/html; charset=utf-8"})
        if shape == "bare_stack":
            return httpx.Response(200, text="Traceback (most recent call last):\n  File app/api/x.py, line 9\n",
                                  headers={"content-type": "text/plain; charset=utf-8"})
        if shape == "server_500":
            return httpx.Response(500, json={"code": 500, "message": "Internal Server Error", "data": None})
        if shape == "not_found_404":
            return httpx.Response(404, json={"code": "not_found", "message": "资源不存在", "data": None})
        if shape == "throttled_429":
            # 真跑里量的到的形状（task-6 报告 WI-5a）：一次全域巡检把 84 行压在同一个 IP 上，
            # `RateLimiterMiddleware`（app/core/config.py:329 `rate_limit_requests: int = 60`，
            # 窗口 60 秒，`app/core/middleware_setup.py:125`）从第 61 个请求起回 429。
            return httpx.Response(429, json={"code": 429, "message": "Too Many Requests", "data": None})
        if shape == "unavailable_503":
            return httpx.Response(503, json={"code": "service_unavailable",
                                             "message": "向量检索暂不可用，请稍后重试",
                                             "data": {"service": "chroma"}})
        if shape == "wrapped_reject":
            return self._shape_response("wrapped", status=200, message="存在未复核的高危结论")
        if shape == "not_json_200":
            return httpx.Response(200, text="OK", headers={"content-type": "text/plain; charset=utf-8"})
        raise AssertionError(f"_list_response 不认识这个形状：{shape}")

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path, method = request.url.path, request.method
        if self.shapes.get("boom") is not None:
            when = self.shapes.get("boom_when")
            if when is None or (when[0] == method and when[1] in str(request.url)):
                raise self.shapes["boom"]  # type: ignore[misc]
        if path == "/api/openapi.json":
            routes = self.shapes["openapi_routes"]
            if routes is None:
                # R-H31 的边界：openapi 由 `not settings.is_production` 决定挂不挂，404 是真实形状
                return httpx.Response(404, json={"detail": "Not Found"})
            return httpx.Response(200, json={"openapi": "3.1.0", "paths": {
                p: {m.lower(): {"responses": {"200": {"description": "ok"}}} for m, q in routes if q == p}
                for _m, p in routes}})
        if (method in {"POST", "PUT", "PATCH", "DELETE"}
                and "Authorization" not in request.headers
                and not path.startswith("/api/v1/auth/")):
            # 巡检查2 的形状：**不带**鉴权的写。auth/login 与 auth/register 本来就允许匿名，排除掉。
            status = int(str(self.shapes["unauth_write_status"]))
            if self.shapes["unauth_write_shape"] != "ideal":
                # 坏形状换的是 body 的形状，**状态码仍然是注入的那一个** ——
                # 否则"401 但回 HTML"会被 `_shape_response` 写成 400，判据就在验假东西。
                shaped = self._shape_response(str(self.shapes["unauth_write_shape"]),
                                             status=status, message="Missing or invalid authorization header")
                return httpx.Response(status, text=shaped.text, headers=dict(shaped.headers))
            if 200 <= status < 300:
                # F-8 那一族：无鉴权却写成 —— 给一个真 2xx + 成功信封
                return self._ok({"id": self.PID, "written_by": "anonymous"})
            if 300 <= status < 400:
                # 3xx 那一族（Minor 12 的真靶）：重定向**没有拒绝信封可判** —— body 是空的，
                # 只带一个 Location。共用表在这里会给 not_json，而这一查要的是"没有可判的形状"。
                return httpx.Response(status, headers={"location": "/api/v1/auth/login"})
            return httpx.Response(status, json={"code": status,
                                                "message": "Missing or invalid authorization header",
                                                "data": None})
        list_shape = str(self.shapes["list_shape"])
        if method == "GET" and list_shape != "default":
            return self._list_response(list_shape)
        error_case = self._error_case(request)
        if error_case is not None:
            self.error_requests.append(error_case)
            return self._error_response(error_case)
        if (path, method) == ("/api/v1/auth/login", "POST"):
            body = json.loads(request.content)
            self.logins.append((str(body.get("username")), str(body.get("password"))))
            status = int(str(self.shapes["login_status"]))
            if status != 200:
                return httpx.Response(status, json={"code": status, "message": "用户名或密码错误", "data": None})
            username = str(body.get("username"))
            if username.startswith("hush_rev"):
                # 新注册账号登录后的角色 = register 当时给的那个（不这样，register 说 user、
                # login 说 reviewer，j6b 的两条手臂就互相矛盾，判据在验假东西）
                role = str(self.shapes["register_role"]) or "user"
            else:
                role = "admin" if username == "admin" else "auditor"
            ids = self.shapes["me_id_by_token"]
            return self._ok({"access_token": f"tok-{role}", "token_type": "bearer", "refresh_token": "r",
                             "expires_in": 3600, "mfa_required": False,
                             "user": {"id": ids[f"tok-{role}"], "username": username, "role": role}})  # type: ignore[index]
        if (path, method) == ("/api/v1/auth/me", "GET"):
            token = (request.headers.get("Authorization") or "").replace("Bearer ", "")
            ids = self.shapes["me_id_by_token"]
            payload = {"id": ids[token], "username": token.removeprefix("tok-"),  # type: ignore[index]
                       "email": "x@y", "role": token.removeprefix("tok-"),
                       "is_active": True, "mfa_enabled": False,
                       "last_login": None, "created_at": None}
            if self.shapes["drop_me_role"]:
                payload.pop("role")   # 服务端**没给**这个角色字段，与"给了别人的角色"是两件事
            elif self.shapes["me_role_swap"]:
                payload["role"] = "auditor" if payload["role"] == "admin" else "admin"
            return self._ok(payload)
        if (path, method) == ("/api/v1/projects/", "POST"):
            body = json.loads(request.content)
            self.project_name = str(body.get("name"))
            if self.shapes["created_data"] is not None:
                return self._ok(self.shapes["created_data"])
            return self._ok({"id": self.PID, "name": self.project_name, "audit_type": "financial"})
        if (path, method) == ("/api/v1/projects/", "GET"):
            if self.shapes["project_list_data"] is not None:
                return self._ok(self.shapes["project_list_data"])
            items = [{"id": self.PID, "name": self.project_name}] if self.shapes["project_in_list"] else []
            return self._ok({"items": items, "total": len(items), "page": 1, "page_size": 50})
        if path.startswith("/api/v1/projects/") and method == "GET":
            name = self.project_name if self.shapes["project_name_ok"] else "别人建的项目"
            return self._ok({"id": self.PID, "name": name, "audit_type": "financial"})
        if (path, method) == ("/api/v1/documents/upload", "POST"):
            self.upload_form = request.content.decode("utf-8", errors="replace")
            bad = self._bad_upload_label(self.upload_form)
            if bad is not None:
                self.bad_uploads.append(bad)
                return self._rejection(bad)
            status = int(str(self.shapes["upload_status"]))
            if status != 200:
                return httpx.Response(status, json={"code": status, "message": "不支持的文件类型", "data": None})
            if self.shapes["upload_data"] is not None:
                return self._ok(self.shapes["upload_data"])
            return self._ok({"id": self.DOC, "filename": "hush-sample.txt",
                             "file_path": f"uploads/project_{self.PID}/hush-sample.txt"})
        if path.startswith("/api/v1/documents/project/"):
            pid = path.rsplit("/", 1)[-1]
            if pid != self.PID:
                status = int(str(self.shapes["bogus_status"]))
                if status != 200:
                    return httpx.Response(status, json={"code": status,
                                                         "message": f"虚拟服务按 {status} 拒绝未知 project_id",
                                                         "data": None})
            show = bool(self.shapes["doc_visible_in_project"]) if pid == self.PID else \
                bool(self.shapes["doc_visible_in_bogus_project"])
            items = [{"id": self.DOC, "project_id": pid}] if show else []
            return self._ok({"items": items, "total": len(items), "page": 1, "page_size": 50})
        if path == "/api/v1/documents/":
            if self.shapes["pool_data"] is not None:
                return self._ok(self.shapes["pool_data"])
            if not self.shapes["doc_in_pool"]:
                return self._ok({"items": [], "total": 0, "page": 1, "page_size": 100})
            pool_pid = self.PID if self.shapes["pool_project_id"] is None else str(self.shapes["pool_project_id"])
            return self._ok({"items": [{"id": self.DOC, "filename": "hush-sample.txt", "project_id": pool_pid}],
                             "total": 1, "page": 1, "page_size": 100})
        # ── Task 4 的四个新面：分析（两条端点）、结论查询、复核、注册 ──
        if (path, method) == ("/api/v1/analysis/analyze", "POST"):
            issues = [{"issue": f"HUSH 结论 {i}", "severity": "high", "source": "rule_engine"}
                      for i in range(int(str(self.shapes["analyze_issues"])))]
            data: dict[str, object] = {"issues": issues, "total_issues": len(issues),
                                       "source": str(self.shapes["analyze_source"]),
                                       "summary": "HUSH 合成分析", "risk_level": "high"}
            if not self.shapes["analyze_no_provenance"]:
                data["provenance"] = {"llm_provider": str(self.shapes["analyze_provider"]),
                                      "used_mock": bool(self.shapes["analyze_used_mock"]),
                                      "truncated": False}
            return self._ok(data)
        if path.startswith("/api/v1/documents/") and path.endswith("/analyze") and method == "POST":
            doc_issues = [{"type": f"rule_{i}", "severity": "重大"}
                          for i in range(int(str(self.shapes["doc_analyze_issues"])))]
            payload: dict[str, object] = {"title": "HUSH 合成文档", "detected_issues": doc_issues,
                                          "key_facts": [], "headings": []}
            if self.shapes["doc_analyze_source"] is not None:
                payload["source"] = str(self.shapes["doc_analyze_source"])
                payload["provenance"] = {"llm_provider": str(self.shapes["analyze_provider"]),
                                         "used_mock": bool(self.shapes["analyze_used_mock"])}
            return self._ok(payload)
        if (path, method) == ("/api/v1/findings", "GET"):
            rows = self.shapes["findings_rows"]
            items = ([{"id": self.FID, "project_id": self.PID, "module": "bid_review", "kind": "detection",
                       "title": self.FINDING_TITLE, "severity": "high", "source": "rule_engine",
                       "llm_provider": "mock", "reviewed": False, "reviewed_by": None, "reviewed_at": None,
                       "created_by": "id-admin", "created_at": "2026-10-22T00:00:00", "detail": {}}]
                     if rows == "default" else list(rows))
            return self._ok({"items": items, "total": len(items)})
        if path.startswith("/api/v1/findings/") and path.endswith("/review") and method == "POST":
            token = (request.headers.get("Authorization") or "").replace("Bearer ", "")
            role = token.removeprefix("tok-") or "anonymous"
            status = int(str(self.shapes["review_status"].get(role, 403)))  # type: ignore[union-attr]
            self.review_attempts.append((role, status))
            if status in (200, 201):
                return self._ok({"id": self.FID, "reviewed": True, "reviewed_by": f"id-{role}",
                                 "reviewed_at": "2026-10-22T00:00:00", "created_by": "id-admin"})
            return httpx.Response(status, json={"code": "forbidden", "message": f"无权对 data 执行 approve（{role}）",
                                                 "data": None})
        if (path, method) == ("/api/v1/auth/register", "POST"):
            if int(str(self.shapes["register_status"])) != 200:
                return httpx.Response(int(str(self.shapes["register_status"])),
                                      json={"code": 422, "message": "请求参数验证失败",
                                            "data": [{"field": "body.email", "message": "虚拟服务端拒了"}]})
            role = str(self.shapes["register_role"])
            self.registrations.append(json.loads(request.content))
            return self._ok({"access_token": f"tok-{role}", "token_type": "bearer", "refresh_token": "r",
                             "expires_in": 3600, "mfa_required": False,
                             "user": {"id": f"id-{role}", "username": "hush_rev_x", "role": role}})
        if (path, method) == ("/api/v1/audit-events/verify", "POST"):
            self.verify_calls += 1
            if self.verify_calls == 1:
                if str(self.shapes["verify_first"]) == "broken":
                    # 链在**篡改之前**就已经不 ok：篡改检测没有可判的基线（评审 I-2 的第 ① 面）
                    return self._ok({"ok": False, "broken_at": 3, "total": 7, "empty": False,
                                     "reason": "hash_mismatch"})
                return self._ok({"ok": True, "broken_at": None, "total": 7, "empty": False, "reason": None})
            if str(self.shapes["verify_after_tamper"]) == "ok":
                # 改了库里的内容，重算仍说 ok = 防篡改是装饰品
                return self._ok({"ok": True, "broken_at": None, "total": 7, "empty": False, "reason": None})
            if str(self.shapes["verify_after_tamper"]) == "shapeless":
                # 200 + 成功信封，但 data 里**什么可核对的东西都没有**（评审 I-2 的第 ② 面：
                # `second.get("ok")` 为假 ≠ 篡改被检测到）
                return self._ok({})
            return self._ok({"ok": False, "broken_at": 2, "total": 7, "empty": False,
                             "reason": "hash_mismatch"})
        # ── Task 5 的 J7：报告门禁两态 + 下载（形状逐条抄自探针实测）──
        if path.startswith("/api/v1/reports/from-project/") and method == "POST":
            self.report_requests.append(path)
            first = len(self.report_requests) == 1
            raw = self.shapes["report_state1" if first else "report_state2"]
            if not str(raw).isdigit():
                return self._shape_response(str(raw), status=409, message="存在 1 条高危结论未经复核")
            status = int(str(raw))
            if status in (200, 201):
                return self._ok({"id": self.RID, "project_id": self.PID, "title": f"{self.project_name} 审计报告",
                                 "format": "markdown", "byte_size": 2986, "status": "draft", "version": 1})
            if status == 409:
                gate_data: dict[str, object] = {"high_total": 1, "high_reviewed": 0}
                sevs = self.shapes["report_409_severities"]
                if sevs != "absent":
                    gate_data["counted_severity_values"] = list(sevs)     # type: ignore[call-overload]
                return httpx.Response(409, json={
                    "code": "conflict", "message": "存在 1 条高危结论未经复核，不能生成正式报告",
                    "data": gate_data})
            return httpx.Response(status, json={"code": status, "message": f"虚拟服务端按 {status} 答",
                                                "data": None})
        if path.startswith("/api/v1/reports/") and path.endswith("/download") and method == "GET":
            status = int(str(self.shapes["download_status"]))
            if status != 200:
                return httpx.Response(status, json={"code": status, "message": "报告下载不回来", "data": None})
            assurance = (
                "## 文书依据与局限（系统自动生成）\n\n"
                "> 出现 `未知` 表示系统确实不知道，**不表示这一项没有问题**\n\n"
                "- **正文条目来自哪里**：本项目 `evidences` 表的全部行 + `work_papers`\n"
                "- **本次分析结论来源(source)**：未知\n"
                "- **报告门禁**：本次生成前已运行 assert_reportable 并通过\n"
            )
            body_kind = str(self.shapes["report_body"])
            if body_kind == "measured":
                # 探针实测的那一份：门禁为这一条结论拦下过文书，文书里却没有它的任何一个字
                body = ("# HUSH 主旅程 审计报告\n\n## 四、问题详情\n\n未发现明显问题,建议人工复核。\n"
                        + assurance)
            elif body_kind == "no_assurance":
                body = "# HUSH 主旅程 审计报告\n\n## 四、问题详情\n\n- " + self.FINDING_TITLE + "\n"
            elif body_kind == "rewritten":
                # "结论确实写了，但排版换了分隔符/括号" —— 真实报告里最常见的一种"写了"。
                # 它专门用来测 `_title_fingerprint` 为什么取**最长连续汉字串**而不是整条标题：
                # 标题带顿号时整串比对会把"写了但换个标点"读成"没写"（那是一条假的产品病）。
                runs = re.findall(r"[一-鿿]+", self.FINDING_TITLE) or [self.FINDING_TITLE]
                body = ("# HUSH 主旅程 审计报告\n\n## 四、问题详情\n\n- "
                        + " ".join(runs) + " (重大)\n" + assurance)
            else:
                body = (f"# HUSH 主旅程 审计报告\n\n## 四、问题详情\n\n- {self.FINDING_TITLE}（重大）\n"
                        + assurance)
            return httpx.Response(200, text=body, headers={"content-type": "text/markdown; charset=utf-8"})
        return httpx.Response(404, json={"code": 404, "message": f"虚拟服务不认识 {path}", "data": None})

    def urls(self) -> list[str]:
        return [f"{r.method} {r.url}" for r in self.requests]


def _client(app: _FakeApp):
    """指向虚拟套接字的**真** JourneyClient（base_url 只是个名字，不会有人去连它）。"""
    return jh.hush_client.JourneyClient("http://fake-hush.test", transport=httpx.MockTransport(app.handle))


def _blob(check) -> str:
    """一行结论的全部对外文本：detail + command + 所有 hint。口令红线按这个整体判。"""
    return " | ".join([check.detail, check.command, *check.hints])


# ── J1 ──


def test_j1_two_roles_login_passes_and_stores_tokens() -> None:
    """J1 的绿形状：两个身份都登录、`/auth/me` 读回各自的角色与**各自的人**，token 进 `_RUNTIME`。"""
    app = _FakeApp()
    creds = ("admin", SENTINEL_PW, "auditor", AUDITOR_PW)
    row = jh.j1_login_two_roles(_client(app), creds)
    assert row.status == jh.CHECK_PASS, _blob(row)
    assert jh._RUNTIME.get("admin_token") == "tok-admin", jh._RUNTIME
    assert jh._RUNTIME.get("auditor_token") == "tok-auditor", jh._RUNTIME
    assert [u for u, _ in app.logins] == ["admin", "auditor"], app.logins
    assert "admin" in row.detail and "auditor" in row.detail, row.detail


def test_j1_login_rejected_is_fail_and_never_echoes_the_password() -> None:
    """J1 的红形状：登录被拒（401）→ FAIL，且这一行的**任何**字段都不许出现口令。

    这是"改坏必红"最直白的一条：把失败文案写成 `f"登录 {user}/{pw} 失败"` 是再常见不过的手法，
    而 spec §3 的硬线是口令绝不进 stdout/JSON/报告。这里连 F-3 那个源码字面量一起断 ——
    演示账号口令同样不许回显（它在源码里已经是公开的，但回显就是第二次泄漏）。
    """
    app = _FakeApp(login_status=401)
    row = jh.j1_login_two_roles(_client(app), ("admin", SENTINEL_PW, "auditor", AUDITOR_PW))
    assert row.status == jh.CHECK_FAIL, _blob(row)
    blob = _blob(row)
    assert SENTINEL_PW not in blob and AUDITOR_PW not in blob, blob
    assert "401" in blob, blob                                # 状态码要看得见，不然 FAIL 说不成成因
    assert not jh._RUNTIME.get("admin_token"), jh._RUNTIME    # 失败的登录不许留下 token


def test_j1_silent_service_is_blocked_not_fail() -> None:
    """连不上 = **前置缺失**（BLOCKED），不许记成产品 FAIL（Task 1 评审 M-2 的下游口径）。

    变异形状：去掉 `except TransportError` → 异常冒出去、用例炸；把它并进 FAIL → 这条红。
    """
    app = _FakeApp(boom=httpx.ConnectError("由于目标计算机积极拒绝，无法连接。"))
    row = jh.j1_login_two_roles(_client(app), ("admin", SENTINEL_PW, "auditor", AUDITOR_PW))
    assert row.status == jh.CHECK_BLOCKED, _blob(row)
    assert SENTINEL_PW not in _blob(row), _blob(row)


def test_j1_missing_role_field_says_the_field_is_absent_not_that_roles_are_mixed_up() -> None:
    """两种红不许混着说：`/auth/me` **没有** role 字段 ≠ 读回了**别人的**角色（评审 Minor N-2e）。

    后一句暗示"身份混淆/越权"，是一条比"这个端点没回这个字段"重得多的指控。
    HUSH 的台账会被人照抄进 KNOWN_GAPS 与工单，所以文案的**强度**也是判据的一部分 ——
    过度指控与漏指控同样让人不再相信这份台账。
    变异形状：把 `run_human_journey.py` 里那句按 `role is None` 分支的文案改回一句到底的
    "读回别人的角色"，这一条就红（另一半 `assert "别人的角色" not in detail` 专抓它）。
    """
    creds = ("admin", SENTINEL_PW, "auditor", AUDITOR_PW)
    app = _FakeApp(drop_me_role=True)
    row = jh.j1_login_two_roles(_client(app), creds)
    assert row.status == jh.CHECK_FAIL, _blob(row)
    assert "读不回角色字段" in row.detail, row.detail
    assert "别人的角色" not in row.detail, row.detail
    # 反面：字段在、但是**别人的** —— 那才许说身份混淆
    app2 = _FakeApp(me_role_swap=True)
    row2 = jh.j1_login_two_roles(_client(app2), creds)
    assert row2.status == jh.CHECK_FAIL, _blob(row2)
    assert "读回别人的角色" in row2.detail, row2.detail
    assert SENTINEL_PW not in _blob(row2) and SENTINEL_PW not in _blob(row), _blob(row2)


def test_j1_both_roles_resolving_to_the_same_person_is_fail() -> None:
    """J1 真正断的是「两个人」：/me 读回同一个 user id 时，两个身份就是同一个人 —— 门禁形同虚设。

    这条是 spec §5 J1 那句"复核人必须是另一个人"的可执行部分（Task 4 的 j6/j6b 要用它复核自评门禁）。
    """
    app = _FakeApp(me_id_by_token={"tok-admin": "same-person", "tok-auditor": "same-person"})
    row = jh.j1_login_two_roles(_client(app), ("admin", SENTINEL_PW, "auditor", AUDITOR_PW))
    assert row.status == jh.CHECK_FAIL, _blob(row)
    assert "两个人" in row.detail, row.detail


def test_j1_without_a_password_is_blocked() -> None:
    """`HUSH_ADMIN_PASSWORD` 没注入 → BLOCKED 并点名缺什么（不许用 skip、也不许拿演示口令蒙过去）。"""
    app = _FakeApp()
    row = jh.j1_login_two_roles(_client(app), ("admin", "", "auditor", AUDITOR_PW))
    assert row.status == jh.CHECK_BLOCKED, _blob(row)
    assert "HUSH_ADMIN_PASSWORD" in row.detail, row.detail
    assert app.requests == [], "没口令却还是发了请求 —— 这一步的前置门没关上"


# ── J2 ──


def _seed_tokens() -> None:
    jh._RUNTIME["admin_token"] = "tok-admin"


def test_j2_write_then_read_round_trip_passes() -> None:
    """J2 的绿形状：POST 建项目 → 列表与详情都读得回、名字是写进去的那个，id 进 `_RUNTIME`。"""
    _seed_tokens()
    app = _FakeApp()
    row = jh.j2_project_write_then_read(_client(app))
    assert row.status == jh.CHECK_PASS, _blob(row)
    assert jh._RUNTIME.get("project_id") == app.PID, jh._RUNTIME


def test_j2_list_read_back_uses_the_real_pagination_param() -> None:
    """J2 的查询参数必须是 `page_size`（`app/api/audit.py:392` 的真参数名），不是 brief 的 `limit`。

    为什么这条值得单独立一条：`limit=50` 会被 FastAPI **静默丢掉**（不是 422），于是"读回"只看
    默认 20 条。副本库里项目攒到 21 个以上时，这一步会红在分页上、并让人以为是"写后读不一致"
    —— 一个会把人往错方向带的判据，比没有判据更坏。偏离申报 D-T3-2 由这一条守夜。
    """
    _seed_tokens()
    app = _FakeApp()
    jh.j2_project_write_then_read(_client(app))
    listing = [u for u in app.urls() if "/api/v1/projects/?" in u]
    assert listing, app.urls()
    assert all("limit=" not in u for u in listing), listing
    assert all("page_size=" in u for u in listing), listing


@pytest.mark.parametrize(
    ("shapes", "expect"),
    (
        ({"project_in_list": False}, "写后读不一致"),
        ({"project_name_ok": False}, "详情读回的名字"),
    ),
    ids=("列表里没有它", "详情里的名字不对"),
)
def test_j2_read_back_mismatch_is_fail(shapes: dict, expect: str) -> None:
    """J2 的两种红形状（spec §5："写了读不回 = 该步红"）：列表看不见 / 详情内容不是写进去的。"""
    _seed_tokens()
    app = _FakeApp(**shapes)
    row = jh.j2_project_write_then_read(_client(app))
    assert row.status == jh.CHECK_FAIL, _blob(row)
    assert expect in row.detail, row.detail
    assert "project_id" not in jh._RUNTIME, "读不回却把 id 登记进了运行期上下文"


def test_j2_without_token_is_blocked() -> None:
    """j1 没产出 token 时 j2 是 BLOCKED（缺前置），不是 FAIL（产品坏了）—— 两种红不能混。"""
    app = _FakeApp()
    row = jh.j2_project_write_then_read(_client(app))
    assert row.status == jh.CHECK_BLOCKED and "j1" in row.detail, _blob(row)
    assert app.requests == [], app.requests


# ──────────── Task 3 剧本判据：J3 上传并关联（F-4/F-20/F-21 一族） ────────────


def _seed_project() -> None:
    jh._RUNTIME["admin_token"] = "tok-admin"
    jh._RUNTIME["project_id"] = _FakeApp.PID


def test_j3_upload_and_attach_passes_when_the_association_is_real() -> None:
    """J3 的绿形状（spec §5 的"文档挂到项目上"）：项目侧读得回、**对照组读不回**、列表里归属一致。

    这三件事缺一条就不许绿 —— 只看"项目侧读得回"的那版判据在本产品上会**安静地绿**，
    因为 `GET /documents/project/{id}` 把整个 upload_dir 当兜底搜索目录（F-21），
    任何文档在任何项目下都看得见。对照组就是为这个加的。
    """
    _seed_project()
    app = _FakeApp()
    row = jh.j3_upload_and_attach(_client(app))
    assert row.status == jh.CHECK_PASS, _blob(row)
    assert jh._RUNTIME.get("document_id") == app.DOC, jh._RUNTIME
    urls = app.urls()
    assert any(f"/api/v1/documents/project/{app.PID}" in u for u in urls), urls
    assert any(f"/api/v1/documents/project/{jh._BOGUS_PROJECT_ID}" in u for u in urls), \
        f"没查对照组就等于没断「关联」：{urls}"


def test_j3_sends_project_id_the_way_the_ui_does() -> None:
    """J3 的姿势抄的是 `frontend/src/stores/documents.ts:95`：multipart 里带 `project_id` 字段。

    真人就是这么点的。不带这个字段，F-4（端点根本没有 project_id 形参、字段被丢掉）就永远不会显形，
    而"上传成功"仍然绿 —— 那正是本任务最怕的那种空心判据。
    """
    _seed_project()
    app = _FakeApp()
    jh.j3_upload_and_attach(_client(app))
    assert app.upload_form, "根本没上传"
    assert 'name="project_id"' in app.upload_form, app.upload_form[:400]
    assert _FakeApp.PID in app.upload_form, app.upload_form[:400]
    assert "hush-sample.txt" in app.upload_form, app.upload_form[:400]


@pytest.mark.parametrize(
    ("shapes", "expect"),
    (
        ({"doc_visible_in_bogus_project": True}, "F-21"),
        ({"pool_project_id": ""}, "F-20"),
        ({"doc_in_pool": False}, "F-20"),
        ({"doc_visible_in_project": False}, "写后读不一致"),
        ({"upload_status": 400}, "上传 HTTP 400"),
    ),
    ids=("对照组也看得见", "列表里归属为空", "列表里根本没有它", "项目侧读不回", "上传被拒"),
)
def test_j3_association_shapes_are_fail_and_named(shapes: dict, expect: str) -> None:
    """J3 的五种红形状，逐个点名到能直接开单的程度（F-4/F-20/F-21 三条发现都由这里取证）。"""
    _seed_project()
    app = _FakeApp(**shapes)
    row = jh.j3_upload_and_attach(_client(app))
    assert row.status == jh.CHECK_FAIL, _blob(row)
    assert expect in row.detail, row.detail
    if shapes.get("upload_status") == 400:
        # brief 预登记的"F-4 = .txt 不在白名单"这个假设本轮实测**不成立**：
        # ALLOWED_DOCUMENT_EXTENSIONS（app/api/document.py:46）含 .txt。文案必须说真话，
        # 所以下面这两句断的是"hint 里白纸黑字写着白名单实测含 .txt"。
        blob = _blob(row)
        assert "ALLOWED_DOCUMENT_EXTENSIONS" in blob and "白名单" in blob, blob
        assert "不成立" in blob, blob


def test_j3_records_document_id_even_when_the_attach_fails() -> None:
    """关联失败也要把 `document_id` 留下：Task 4 的 `j4_documents_analyzed` 只吃这一个入口。

    这条是给跨任务接口上的锁：把登记挪到 PASS 分支后面，j4 就永远 BLOCKED 在"j3 没产出 document_id"，
    而那是执行器的锅、不是产品的病。
    """
    _seed_project()
    row = jh.j3_upload_and_attach(_client(_FakeApp(doc_visible_in_bogus_project=True)))
    assert row.status == jh.CHECK_FAIL, _blob(row)
    assert jh._RUNTIME.get("document_id") == _FakeApp.DOC, jh._RUNTIME


def test_j3_without_project_is_blocked() -> None:
    """j2 没产出 project_id → BLOCKED 点名 j2（不是 FAIL，也不许把文件传到不知道哪儿去）。"""
    jh._RUNTIME["admin_token"] = "tok-admin"
    app = _FakeApp()
    row = jh.j3_upload_and_attach(_client(app))
    assert row.status == jh.CHECK_BLOCKED and "j2" in row.detail, _blob(row)
    assert app.requests == [], app.requests


# ───────── I-4：超时/连接失败的判词只由异常类型决定，不由"第几次调用"决定 ─────────

_READ_TIMEOUT = httpx.ReadTimeout("模拟 30s 读超时")
_CONNECT_REFUSED = httpx.ConnectError("由于目标计算机积极拒绝，无法连接。")


def test_a_timeout_is_fail_and_names_the_endpoint_and_the_elapsed_time() -> None:
    """spec §7 原文："每个 HTTP 调用带显式 timeout… **超时 = FAIL 且点名端点与已耗时**"。

    评审探针 P3 量的原文形状是 `j1 timeout: BLOCKED | 服务不应答：… ReadTimeout: 模拟 30s 读超时`
    —— 既不是 FAIL，也没有"已耗时"。Task 4 的 j4/j5 走的正是 mock 分析这类慢端点：
    卡 30s 是产品的病，记成 BLOCKED 就把它写成了"这台机器不行"。
    """
    app = _FakeApp(boom=_READ_TIMEOUT)
    row = jh.j1_login_two_roles(_client(app), ("admin", SENTINEL_PW, "auditor", AUDITOR_PW))
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, blob
    assert "超时" in blob, blob
    assert "POST" in blob and "/api/v1/auth/login" in blob, blob        # 点名端点
    assert "已耗时" in blob, blob                                        # 点名已耗时
    assert "30" in blob, blob                                            # 点名显式上限（读的人才分得清 0.4s 与 30s）
    assert SENTINEL_PW not in blob, blob


@pytest.mark.parametrize(
    ("row_name", "shapes", "seed", "call_label"),
    (
        ("j1_login_two_roles", {"boom": _READ_TIMEOUT, "boom_when": ("GET", "/api/v1/auth/me")},
         None, "第 2 次调用（/auth/me）"),
        ("j2_project_write_then_read", {"boom": _READ_TIMEOUT, "boom_when": ("GET", "/api/v1/projects/?page_size")},
         "token", "第 2 次调用（列表读回）"),
        ("j3_upload_and_attach", {"boom": _READ_TIMEOUT, "boom_when": ("GET", f"/api/v1/documents/project/{_FakeApp.PID}")},
         "project", "第 2 次调用（项目侧读回）"),
    ),
    ids=("j1 上的超时", "j2 上的超时", "j3 上的超时"),
)
def test_a_timeout_on_a_non_first_call_is_still_a_fail(row_name: str, shapes: dict, seed: str,
                                                       call_label: str) -> None:
    """同一步的**后续**调用上超时也必须是 FAIL + 已耗时（I-4 缺的就是这一面）。

    旧形状里只有每步**第一个**调用有独立 `except TransportError`，后面的靠
    `except (AssertionError, EnvelopeError)` 兜 —— 于是同一个故障在第 1 次与第 2 次调用上
    拿到两种判词（评审探针 P6），且 `_http_outcome` 的 BLOCKED 支成了不可达死码（变异 MY-8 零红）。
    """
    _seed_runtime(seed)
    app = _FakeApp(**shapes)
    row = _run_step(row_name, app)
    blob = _blob(row)
    assert row.name == row_name, row
    assert row.status == jh.CHECK_FAIL, f"{call_label}：{blob}"
    assert "超时" in blob and "已耗时" in blob, f"{call_label}：{blob}"


@pytest.mark.parametrize(
    ("row_name", "shapes", "seed", "call_label"),
    (
        ("j1_login_two_roles", {"boom": _CONNECT_REFUSED, "boom_when": ("GET", "/api/v1/auth/me")},
         None, "第 2 次调用（/auth/me）"),
        ("j2_project_write_then_read", {"boom": _CONNECT_REFUSED, "boom_when": ("GET", "/api/v1/projects/?page_size")},
         "token", "第 2 次调用（列表读回）"),
        ("j2_project_write_then_read", {"boom": _CONNECT_REFUSED, "boom_when": ("GET", f"/api/v1/projects/{_FakeApp.PID}")},
         "token", "第 3 次调用（详情读回）"),
        ("j3_upload_and_attach", {"boom": _CONNECT_REFUSED, "boom_when": ("GET", "/api/v1/documents/?page_size=100")},
         "project", "第 4 次调用（池侧读回）"),
    ),
    ids=("j1 上连不上", "j2 列表上连不上", "j2 详情上连不上", "j3 池侧连不上"),
)
def test_a_connect_failure_on_a_non_first_call_is_still_blocked(row_name: str, shapes: dict, seed: str,
                                                                call_label: str) -> None:
    """**这一条是 `_http_outcome` 的 BLOCKED 支的可达性证明**（评审 MY-8 存活的那块）。

    把那一支改成 `CHECK_FAIL`（MY-8 的原变异），本组四条参数化里至少 j2/j3 那两条必须红 ——
    不是靠评审沙箱里的临时用例。连不上（拒绝连接/DNS）无论落在本步第几次调用上都是前置缺失。
    """
    _seed_runtime(seed)
    app = _FakeApp(**shapes)
    row = _run_step(row_name, app)
    blob = _blob(row)
    assert row.status == jh.CHECK_BLOCKED, f"{call_label}：{blob}"
    assert "不应答" in blob, f"{call_label}：{blob}"
    assert "超时" not in blob, f"{call_label}：连不上不该被说成超时：{blob}"
    assert SENTINEL_PW not in blob, blob


def test_the_same_fault_gets_the_same_verdict_on_the_first_and_the_later_call() -> None:
    """评审探针 P6 的自相矛盾必须不再成立：同一个 `ConnectError`，第 1 次与第 2 次调用**同判**。

    旧实现：`j2 POST 上连接失败 -> BLOCKED`、`j2 GET 上连接失败 -> FAIL`。
    这一条把两句判词的**状态**与**开头**都对齐，判据只认异常类型。
    """
    _seed_runtime("token")
    first = _run_step("j2_project_write_then_read",
                      _FakeApp(boom=_CONNECT_REFUSED))                      # 落在 POST 上（第 1 次）
    _seed_runtime("token")
    later = _run_step("j2_project_write_then_read",
                      _FakeApp(boom=_CONNECT_REFUSED, boom_when=("GET", "/api/v1/projects/")))  # 第 2 次
    assert first.status == later.status == jh.CHECK_BLOCKED, (_blob(first), _blob(later))
    assert first.detail.split("：")[0] == later.detail.split("：")[0], (first.detail, later.detail)


def test_a_connect_timeout_is_a_timeout_not_a_refused_connection() -> None:
    """`httpx.ConnectTimeout` **同时**是 `TimeoutException` 与 `ConnectError` 的子类。

    except 的顺序因此是承重的：先认超时这一族 → FAIL（"太慢"）；写反了它就会被
    `except httpx.RequestError` 收成 TransportError → BLOCKED，于是"握手慢"这种产品病
    又被写成环境问题（与 I-4 同族，只是换了异常类型）。
    """
    app = _FakeApp(boom=httpx.ConnectTimeout("模拟握手超时"))
    row = jh.j1_login_two_roles(_client(app), ("admin", SENTINEL_PW, "auditor", AUDITOR_PW))
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, blob
    assert "超时" in blob and "ConnectTimeout" in blob, blob


# ──── WI-4（评审 I-5）：对照组的"看不见"必须认全形状，最好的修法必须能拿到绿 ────


@pytest.mark.parametrize(
    ("bogus_status", "expect", "why"),
    (
        (200, jh.CHECK_PASS, "200 且这一页里没有它 = 看不见（产品拆掉兜底扫描后的形状）"),
        (404, jh.CHECK_PASS, "404 = 产品按最直觉的方式修好 F-21，j3 **必须**能变绿（评审探针 P4 的红是旧的太窄）"),
        (422, jh.CHECK_PASS, "422 = 校验层拒绝未知 project_id，同样满足「不存在的项目看不见它」"),
        (500, jh.CHECK_FAIL, "500 是**没读到证据**，不许当成「看不见」 —— 否则服务端一坏这一步就绿"),
    ),
    ids=("200 里没有它", "404 拒绝", "422 拒绝", "500 读不出证据"),
)
def test_the_control_group_accepts_every_way_of_not_showing_it(bogus_status: int, expect: str, why: str) -> None:
    """对照组的判据语义（I-5，**修宽而不是删**）：404/422 与"200 但确实没有它"都算看不见；
    读不出证据不算。删掉对照组更糟 —— 它是唯一的负对照，也是 F-21 兜底扫描唯一的证伪姿势。
    """
    _seed_project()
    app = _FakeApp(bogus_status=bogus_status)
    row = jh.j3_upload_and_attach(_client(app))
    blob = _blob(row)
    assert row.status == expect, f"{why} —— 实际 {row.status}：{blob}"
    if expect == jh.CHECK_FAIL:
        assert "读不出证据" in blob and "HTTP 500" in blob, blob


def test_the_control_group_still_fails_when_the_bogus_project_shows_the_doc() -> None:
    """修宽之后**负对照仍然有牙**：不存在的项目里看得见这份文档 = F-21 成立 = j3 FAIL。

    这条与上面那条成对：上面断"最好的修法能拿绿"，这条断"病还在时必须还红"。
    少了这一条，"修宽"就等价于"把对照组关掉"。
    """
    _seed_project()
    app = _FakeApp(doc_visible_in_bogus_project=True)
    row = jh.j3_upload_and_attach(_client(app))
    assert row.status == jh.CHECK_FAIL, _blob(row)
    assert "也看得见" in row.detail, row.detail


def test_the_control_group_is_actually_queried_on_the_bogus_id() -> None:
    """对照组必须**真的**被请求过那个不存在的 id（没查对照组就等于没断"关联"）。"""
    _seed_project()
    app = _FakeApp(bogus_status=404)
    jh.j3_upload_and_attach(_client(app))
    assert any(f"/api/v1/documents/project/{jh._BOGUS_PROJECT_ID}" in u for u in app.urls()), app.urls()


def test_the_ledger_only_cites_ids_that_belong_to_this_round() -> None:
    """台账（收尾闸会照抄进 KNOWN_GAPS 的那段对外文本）只准引用 `F-1..F-4` 或 **20 段**。

    存在理由（评审 I-6 / 控制器裁定 R-H10）：`F-5`/`F-6`/`F-8`/`F-9` 是计划**预登记给
    Task 4/5/6/8** 的号（`plan:1145/1153/1196`、`:1328/1335`、`:1482`、`:1732`），本轮原先占了
    它们并把 `F-8` 在同一提交里用了两次。冲突入册之后要改 3 处文档 + 用例文案才解得掉，
    而它可以被一次复制粘贴重新引入 —— 所以这里要有牙，不能只靠
    `.superpowers/evidence/probe-t3-fix1_F_NUMBERS.md` 那张对照表。

    断的是**对外文本**而不是源码全文，是有意的：本文件的 docstring 必然要提到那些号
    （正是在解释这次迁移），扫全文会把这种自指读成违规。真正会被抄走、会造成号段事故的
    是 j3 那行 detail/hint 原文。
    变异形状（控制器接手后补齐，三条都要红）：MY-k 把台账串里的 F-21 改回旧号 → 红；
    MY-k2 把 F-20 改回旧号 → 红；MY-k3 把**两处可达编号一起抹掉** → 也必须红。
    第三形状原先漏网：那一行还留着 `F-4` 的 hint，`numbers` 非空但 20 段全空，判据就变成空真 ——
    所以这里断的不是"有没有号"，而是"**本轮迁移出来的 20 段号在不在**"。
    """
    _seed_project()
    app = _FakeApp(doc_visible_in_bogus_project=True, pool_project_id="")
    blob = _blob(jh.j3_upload_and_attach(_client(app)))
    numbers = {int(t[2:]) for t in re.findall(r"\bF-\d+\b", blob.replace("UTF-8", "U-T-F-X"))}
    migrated = {n for n in numbers if n >= 20}
    assert migrated, f"j3 的台账串里一个 20 段号都没有（本轮的号被抹掉了），这条判据正在空真：{blob}"
    strays = sorted(n for n in numbers if n not in {1, 2, 3, 4} and n < 20)
    assert not strays, ([f"F-{n}" for n in strays], blob,
                        "R-H10：本轮新号走 20 段，别占后面任务的号")


def test_hush_scripts_only_cite_own_or_migrated_finding_ids() -> None:
    """号段卫生的**源码面**：三个 HUSH 脚本里出现的 `F-<n>` 只准是 Task 3 自己的（1..4）或本轮迁移的 20 段。

    存在理由（scoped 复审轮 1 的 N-2b/N-2c + 控制器裁定 R-H10）：上面那条只扫 j3 那一行的对外文本，
    复审把 `F-8` 注进 j1 的 hint 里，70 条用例一条都不红；而 `tests/test_human_journey_findings.py`
    自己的 docstring 里也曾留着一个 `F-7`（计划预登记给 Task 5 的号）。
    `F-5..F-19` 这段是**跨任务预登记**的（Task 4 的 F-5、Task 5 的 F-6/F-7、Task 6 的 F-8、Task 8 的 F-9），
    Task 4 马上要往同一批文件里写 j4/j5 的台账串 —— 那正是最容易把旧号顺手复制回来的时刻，
    而那时改的是**对外文本**、入册之后要回改 3 处文档 + 用例文案。
    把面从"一行台账"扩到"三个脚本全文"，代价是一次 read_text，收益是复制粘贴带不回来。

    **射程的边界（明写，别让下一个人以为它比实际更宽）**：这条只扫 `scripts/` 那三个文件，
    **不扫测试文件**。理由不是省事 —— 测试文件里必然要**叙述**这段号段规矩本身
    （哪个任务预登记了哪几个号），把测试一起扫会误伤这些"解释冲突"的文字，
    而为了扫得下去就得给解释性提及开一张白名单 —— 那张白名单本身会是下一个空真。
    代价也要写出来：本轮复核时在 `test_f1_pointer_does_not_follow_cwd_into_another_file`
    的 docstring 里确实留着一个属于 Task 5 的号，那是**手工**改掉的，这条判据守不住那一面。
    """
    # 扩展点（**每个任务动这里都要在报告里说一句话**）：`1..4` 是计划预登记给 Task 3 的号，
    # `20+` 是 R-H10 给"本轮临时占位"的迁移段。Task 4 及之后每个任务把自己的预登记号
    # （Task 4 = F-5/F-6，见 `plan:1145/1153/1196`）加进来 —— 加错了就是占别人的号，
    # 而这条判据正是为了那种时刻还在才存在的。
    #
    # Task 4 动过这里（控制器指令点名"报告里说一句话"）：把 `1..4` 放宽到 **`1..6`**，
    # 只加计划预登记给 Task 4 的两个号 —— `F-5`（真人拿不到第二个可复核身份 / N51c）与
    # `F-6`（真人路径产出的结论不落 audit_findings）。`F-7` 仍归 Task 5、`F-8` 仍归 Task 6，
    # 一个都没多占。Task 4 本轮另外三条新发现（F-25 0 字节上传被静默接受、F-26 超长文件名回
    # 503 且泄漏绝对路径、F-27 documents/analyze 没有任何来源标注）走 **20 段**，本来就在允许面里。
    # 注意 `plan:1328/1335` 也把 F-6 写给了 Task 5 —— 那是计划自己的号段重叠，不是本轮抢号，
    # 已写进 task-4 报告的"号段归属冲突"一节交控制器裁决。
    #
    # Task 5 动过这里（同一句"报告里说一句话"，R-H13 的裁定）：`1..6` 放宽到 **`1..7`**，
    # 只加计划预登记给 Task 5 的那一个号 —— `F-7` = 报告门禁的两态本身成立（未复核 409 被拒、
    # 复核后出报告并下载），但**门禁为那条结论拦下过文书，复核后出的那份文书里却没有它的任何一个字**
    # （N52 的真人路径现场版）。`F-8` 仍归 Task 6，本轮一个新号都没多占。
    allowed = set(range(1, 8)) | set(range(20, 100))
    strays: dict[str, list[str]] = {}
    for rel in ("scripts/run_human_journey.py", "scripts/hush_client.py", "scripts/hush_server.py"):
        text = (REPO / rel).read_text(encoding="utf-8")
        hits = sorted({t for t in re.findall(r"\bF-(\d+)\b", text) if int(t) not in allowed})
        if hits:
            strays[rel] = [f"F-{h}" for h in hits]
    assert not strays, (strays, "R-H10：F-5..F-19 是后面任务预登记的号段，本轮新号走 20 段")


# ───────────── 步骤表：期望集与产出集同源、预算真的被消费 ─────────────


def _seed_runtime(kind: str | None) -> None:
    """按步骤需要注前置：None = 什么都不注（j1 自己登录），"token" = j2 的前置，"project" = j3 的前置。"""
    if kind in ("token", "project"):
        jh._RUNTIME["admin_token"] = "tok-admin"
    if kind == "project":
        jh._RUNTIME["project_id"] = _FakeApp.PID


_STEP_FUNCS = {
    "j4_mock_provenance_honest": "j4_mock_provenance_honest",
    "j5_findings_persisted": "j5_findings_persisted",
    "j6_self_approval_rejected": "j6_self_approval_rejected",
    "j6b_second_approver_available": "j6b_second_approver_available",
    "j3b_upload_zero_byte_rejected": "j3b_upload_zero_byte_rejected",
    "j3b_upload_overlong_name_rejected": "j3b_upload_overlong_name_rejected",
    "j3b_upload_illegal_type_rejected": "j3b_upload_illegal_type_rejected",
    "j7_report_gate_two_states": "j7_report_gate_two_states",
    "j9_error_envelopes_readable": "j9_error_envelopes_readable",
}


def _run_step(name: str, app: _FakeApp):
    """按名字跑那一步的真码（同一个入口、同一套异常出口），返回那一行 Check。

    Task 4 起这张表从 `JOURNEY_STEPS` 现取名字：表里没有的一律当 j3（老三条用例的形状不变），
    于是往剧本里加一步而忘了在这里登记，会得到一行 j3 的 Check、`row.name == row_name` 那句就红。
    """
    if name == "j1_login_two_roles":
        return jh.j1_login_two_roles(_client(app), ("admin", SENTINEL_PW, "auditor", AUDITOR_PW))
    if name == "j2_project_write_then_read":
        return jh.j2_project_write_then_read(_client(app))
    if name in _STEP_FUNCS:
        assert name in {n for n, _f in jh.JOURNEY_STEPS}, (name, jh.JOURNEY_STEPS)
        return getattr(jh, _STEP_FUNCS[name])(_client(app))
    return jh.j3_upload_and_attach(_client(app))


def test_run_journey_emits_each_wired_step_exactly_once(tmp_path: Path) -> None:
    """`run_journey()` 产出的名字必须**等于** `planned_row_names("")`，一条不多一条不少、顺序按表。

    少一条 → 台账补"没跑到"；多一条 → 台账报"未登记"。这条判据断的是"两处写"的那一处：
    把 `JOURNEY_STEPS` 里的一项摘掉，`main()` 的期望集会跟着少一项（另一处），
    而 `test_main_asks_planned_names_for_the_expectation` 会抓住"喂给 planned_names 的输入变了"。

    Task 5 起名字表从"步骤名"换成"行名"（`planned_row_names`）：链自证那一步产 j8+j8b 两行，
    期望集与产出集仍**同源**（同一张 `JOURNEY_STEPS` + 同一张 `STEP_ROW_NAMES`）。
    j7 需要真副本库（它中间那一步是 seeding 的 UPDATE，用桩替掉就等于验了一件没发生的事）。
    """
    app = _FakeApp()
    jh._RUNTIME["admin_password"] = SENTINEL_PW
    jh._RUNTIME["db"] = _scratch_with_chain_rows(tmp_path)   # 链自证那一步要真改一行，表都没有就只能响亮失败
    rows = jh.run_journey(_client(app))
    assert [r.name for r in rows] == list(jh.planned_row_names("")), [r.name for r in rows]
    assert all(r.status == jh.CHECK_PASS for r in rows), [_blob(r) for r in rows]
    assert len({r.name for r in rows}) == len(rows)


def test_run_journey_runs_only_the_selected_steps() -> None:
    """`--only j2` 是**过滤器**：没选中的步骤连请求都不该发（否则"只跑这一步"是句假话）。"""
    app = _FakeApp()
    rows = jh.run_journey(_client(app), steps=("j1_login_two_roles",))
    assert [r.name for r in rows] == ["j1_login_two_roles"], rows
    assert rows[0].status == jh.CHECK_BLOCKED, _blob(rows[0])  # 没注口令 → BLOCKED，且不发请求
    assert app.requests == [], app.requests


def test_run_journey_stops_when_the_budget_is_gone_and_says_so() -> None:
    """超预算就停（spec §5）：剩下的步骤**照样出行**并写明是预算耗尽，不发任何请求。

    这条同时管两件事：预算分支存在（把 `if elapsed > budget` 删掉 → 这里红），
    以及"停"不等于"少产出一行"（少产出的话台账会以"没跑到"再红一次，成因就混淆了）。
    """
    app = _FakeApp()
    rows = jh.run_journey(_client(app), budget_s=-1.0)
    assert [r.name for r in rows] == list(jh.planned_row_names("")), rows
    assert all(r.status == jh.CHECK_BLOCKED for r in rows), [_blob(r) for r in rows]
    assert all("预算" in r.detail for r in rows), [r.detail for r in rows]
    assert app.requests == [], "预算耗尽却还是发了请求"


def test_timebox_journey_key_is_actually_consumed(monkeypatch) -> None:
    """`TIMEBOX["journey"]` 不是装饰：把它改成一个不可能的数，`run_journey()` 必须真的停下来。

    Task 2 明说过这个键当时是"零消费者的死数据"，Task 3 给它找了消费者 —— 这条就是那个消费者的
    常驻判据（复审 N-3 盯的正是"写着预算却没有一处按它动作"）。
    数从 `TIMEBOX` 现取，不硬编码秒数。
    """
    monkeypatch.setitem(jh.TIMEBOX, "journey", -1.0)
    rows = jh.run_journey(_client(_FakeApp()))
    assert rows and all(r.status == jh.CHECK_BLOCKED for r in rows), [_blob(r) for r in rows]
    assert jh.TIMEBOX["journey"] == -1.0


def test_wired_steps_are_declared_and_reach_the_expectation() -> None:
    """本轮接线的每个步骤名必须（1）在声明面里，（2）出现在 `planned_names()` 的期望集里。

    声明面没它 → 台账会把它当"未登记"；期望集没它 → 少产出时没人追究。两个都要有。
    项数不硬编码：全部从 `planned_steps()` / `DECLARED_CHECKS` 现算（复审 N-10）。
    """
    wired = jh.planned_steps("")
    assert wired, "Task 3 之后不该还有空步骤表"
    for name in wired:
        assert name in jh.DECLARED_CHECKS, (name, jh.DECLARED_CHECKS)
    expected = jh.planned_names(
        own_service=True, only=jh.expectation_input("", serve_only=False)
    )
    assert set(wired) <= set(expected), (wired, expected)
    # `--serve-only` 那条路上 HUSH 不动服务（使用者是 Playwright）→ 期望集里不该有旅程行
    serve = jh.planned_names(own_service=True, only=jh.expectation_input("", serve_only=True))
    assert not (set(wired) & set(serve)), serve


@pytest.mark.parametrize(
    ("only", "serve_only", "breadth", "must_contain", "must_not_contain"),
    (
        ("", False, (), ("j1_login_two_roles", "j2_project_write_then_read", "j3_upload_and_attach"), ()),
        ("j2_project_write_then_read", False, (), ("j2_project_write_then_read",), ("j1_login_two_roles",)),
        ("j1_login_two_roles", True, (), (), ("j1_login_two_roles",)),
        ("j9_typo_not_a_step", False, (), ("j9_typo_not_a_step",), ("j1_login_two_roles",)),
        # ── Task 6（R-H18.3）：巡检的行名也是"本轮输入"的一部分，四种真 argv 形状各一条 ──
        ("", False, ("breadth:/api/v1/projects:read", "breadth_summary"),
         ("breadth:/api/v1/projects:read", "breadth_summary", "j1_login_two_roles"), ()),
        ("", False, ("breadth:/api/v1/graph:ui_source",),
         ("breadth:/api/v1/graph:ui_source",), ()),
        ("j1_login_two_roles", False, ("breadth:/api/v1/projects:read",),
         ("j1_login_two_roles", "breadth:/api/v1/projects:read"), ()),
        ("", True, ("breadth:/api/v1/projects:read", "breadth_summary"),
         (), ("breadth:/api/v1/projects:read", "breadth_summary")),
        ("breadth_summary", False, ("breadth_summary",), ("breadth_summary",), ()),
    ),
    ids=("普通全跑", "--only 过滤", "serve-only 全不跑", "拼错的照收",
         "普通+巡检", "空 only 也带巡检名", "--only 与巡检名共存", "serve-only 连巡检名都不许声明",
         "巡检名与 --only 原始名重复合成一个"),
)
def test_expectation_input_derives_from_the_input_only(
    only: str, serve_only: bool, breadth: tuple[str, ...],
    must_contain: tuple[str, ...], must_not_contain: tuple[str, ...]
) -> None:
    """`expectation_input()` 的输入形状（`--only` × `--serve-only` × `breadth` 参数化，复审 N-7 的口径）。

    "拼错的照收"那一支是 `expected_names` 的老规矩：静默丢弃一个没登记的名字，等于让
    "把 j1 打成 j1_ 拼错"这种事故在台账上不留痕迹。它同时定下 `--only` 的语义 = **过滤器**：
    名字谁都不匹配时打算跑的集合就是空（什么都不跑、把那个拼错的名字以"没跑到"判红），
    而不是"当没写 `--only` 处理"—— 后者会让一次手滑变成一整趟真跑。

    Task 6 加的那三支钉的是 R-H18.3 的第三段：巡检行名进同一份输入、去重保序
    （`breadth_summary` 在 `--only` 原始名与 plan 名里各出现一次，只准出现一次），而
    **`--serve-only` 那条路连"打算跑巡检"都不许声明** —— 那一支是真有牙的：
    把 `if serve_only: return ""` 挪到合并之后，它立刻红。
    （"`--only` 过滤掉巡检时 plan 应为空"是 `main()` 那一层的事实，不在纯函数这里断：
    钉在 `tests/test_hush_executor.py::test_no_argv_shape_may_absorb_an_undeclared_row`
    的 `openapi_requests == 0` 上。）
    """
    fed = jh.expectation_input(only, serve_only=serve_only, breadth=breadth)
    names = set(fed.split(",")) - {""}
    for name in must_contain:
        assert name in names, (fed, name)
    for name in must_not_contain:
        assert name not in names, (fed, name)
    if breadth and not serve_only:
        # 去重保序：同一个名字在 `--only` 的原始名与 plan 名里各出现一次时，字符串里只能有一份
        # （摘掉 `dict.fromkeys` 就红 —— `--only breadth_summary` 那一支专门喂这个形状）
        parts = fed.split(",")
        assert len(parts) == len(set(parts)), f"输入里有名字出现两遍，去重那一半不成立：{fed}"


# ─────────── F-2（N-2 结转，本轮修）：日志尾部的脱敏表少一样秘密 ───────────


def _synthetic_handle(tmp_path: Path, *, secrets: tuple[str, ...], proc: object) -> hs.ServerHandle:
    return hs.ServerHandle(
        base_url="http://127.0.0.1:59999", port=59999, db_path=tmp_path / "hush-audit.db",
        log_path=tmp_path / "server.log", proc=proc,  # type: ignore[arg-type]
        ephemeral_secrets=secrets,
    )


class _DeadProc:
    """假 Popen：`poll()` 给一个 rc，够 `boot_checks` 与拆场用。"""

    pid = 4242
    returncode = 1

    def poll(self) -> int | None:
        return 1


@pytest.fixture
def synthetic_original_db(tmp_path, monkeypatch) -> Path:
    """WI-5b-1：本用例自己带一个"原件库"，锚点检查**照真跑**，但不再要仓库里的 `data/audit.db`。

    为什么需要它（Task 5 报告 §5.4 结转，控制器在干净检出上复现）：`boot_checks()` 的第一件事就是
    `original_db_anchor_check()`（`scripts/run_human_journey.py` 里 `boot_checks` 上方那个函数），
    原件库缺失时它返回一个 BLOCKED 行、`boot_checks` **直接 return**，于是
    `_log_tail` / `_boot_scrub_secrets` 这两条判据要观察的那段代码根本没被执行到 ——
    `git archive HEAD` 的空检出里 `data/` 目录存在而 `data/audit.db` 不在（`.gitattributes`/忽略规则），
    这一族就必然红（red-before 读数：`2 failed, 3 passed`，
    原文 `读不到原件库 …/hermetic_t6/data/audit.db：FileNotFoundError`）。

    姿势与 `tests/test_hush_executor.py` 的 `synthetic_dev_db`（评审 I-3 的修法）同源，
    也是本文件 docstring 开头那条"hermetic"口径的兑现：
      * 换成合成靶**不是**把锚点判据放宽：`file_md5` 真的读了一遍文件、`DEV_DB_EXPECTED_MD5`
        是那份文件自己的 md5，"原件不是钉住的那个值就别跑"这段逻辑一字未动、照旧真比较；
      * 没有生产码改动，也没有断言被削弱（两条用例的断言原文一字未改）；
      * `DEV_DB` 由 monkeypatch 换，用例结束自动复位，绝不指向真 `data/audit.db`。
    """
    import sqlite3 as _sql

    data_dir = tmp_path / "synth-data"
    data_dir.mkdir()
    db = data_dir / "audit.db"
    con = _sql.connect(db)
    try:
        with con:
            con.execute("CREATE TABLE synth_probe (id INTEGER PRIMARY KEY, note TEXT)")
            con.executemany("INSERT INTO synth_probe (note) VALUES (?)",
                            [(f"synthetic-row-{i}",) for i in range(50)])
    finally:
        con.close()
    digest = hashlib.md5(db.read_bytes()).hexdigest()
    monkeypatch.setattr(jh.hush_server, "DEV_DB", db)
    monkeypatch.setattr(jh.hush_server, "DEV_DB_EXPECTED_MD5", digest)
    return db


def test_f2_blocked_boot_scrubs_the_child_ephemeral_secret_key(
        monkeypatch, tmp_path, synthetic_original_db: Path) -> None:
    """F-2（= Task 2 复审结转的 N-2，本轮修）：BLOCKED 行内联的日志尾部**只**抹得掉口令。

    现象：孩子打印环境/回溯时把一次性 `SECRET_KEY` 也吐出来，而那份密钥生成在
    `build_server_env` 内部、父进程当年根本看不见它 —— 于是"就地脱敏"这句话对它是空转。
    修法：`ServerHandle.ephemeral_secrets` 把注进孩子的那一份带回父进程，`_log_tail` 的表按它算。

    这条判据同时断"命中计数"：只有真的抹过（而不是恰好没打进来）才算数。
    """
    secret = "EPHEMERAL-SECRET-KEY-" + "k" * 40
    log = tmp_path / "server.log"
    log.write_text(
        "\n".join(f"INFO boot line {i}" for i in range(30))
        + f"\nchild env: DEFAULT_ADMIN_PASSWORD={SENTINEL_PW} SECRET_KEY={secret}\n",
        encoding="utf-8",
    )
    handle = _synthetic_handle(tmp_path, secrets=(SENTINEL_PW, secret), proc=_DeadProc())
    monkeypatch.setattr(jh.hush_server, "make_scratch_db", lambda scratch, **kw: Path(scratch) / "hush-audit.db")
    monkeypatch.setattr(jh.hush_server, "spawn_server", lambda **kw: handle)

    def never_ready(_handle) -> None:
        raise hs.ServerLifecycleError("3s 内 /api/_health_ping 没起来")

    monkeypatch.setattr(jh.hush_server, "wait_ready", never_ready)
    rows = jh.boot_checks(port=59999, scratch=tmp_path, admin_password=SENTINEL_PW)
    row = rows[0]
    blob = _blob(row)
    assert row.status == jh.CHECK_BLOCKED, blob
    assert SENTINEL_PW not in blob and secret not in blob, "口令或一次性密钥顺着日志尾部漏进结论了"
    assert "已脱敏" in blob and "命中口令/密钥 2 处" in blob, blob


def test_f2_the_scrub_table_comes_from_the_handle_not_from_memory(
        monkeypatch, tmp_path, synthetic_original_db: Path) -> None:
    """F-2 的正面对照：句柄**没**带密钥回来时，密钥就会漏出去 —— 证明上面那条不是空真。

    这条断的是"脱敏表与注入面同源"这件事本身：把 `_boot_scrub_secrets` 换回 `(password,)`，
    第一条用例立刻红、这一条变绿 —— 也就是说 fix 与判据是同一条线上的两个点。
    """
    secret = "EPHEMERAL-SECRET-KEY-" + "m" * 40
    log = tmp_path / "server.log"
    log.write_text(f"SECRET_KEY={secret}\n", encoding="utf-8")
    handle = _synthetic_handle(tmp_path, secrets=(), proc=_DeadProc())  # 修复前的形状
    monkeypatch.setattr(jh.hush_server, "make_scratch_db", lambda scratch, **kw: Path(scratch) / "hush-audit.db")
    monkeypatch.setattr(jh.hush_server, "spawn_server", lambda **kw: handle)

    def never_ready(_handle) -> None:
        raise hs.ServerLifecycleError("3s 内没起来")

    monkeypatch.setattr(jh.hush_server, "wait_ready", never_ready)
    blob = _blob(jh.boot_checks(port=59999, scratch=tmp_path, admin_password=SENTINEL_PW)[0])
    assert secret in blob, "这一条是「修复前会漏」的负向对照：密钥不该被别的机制顺手抹掉"
    assert SENTINEL_PW not in blob and "未发现口令/密钥" in blob, blob


def test_f2_handle_repr_and_env_keys_cover_exactly_the_injected_secrets() -> None:
    """N-2 的两条边界：`repr(handle)` 不许吐出秘密；表里点名的是**真注进孩子**的那几个键。

    前一半防的是"日志里一句 `log.info("%s", handle)` 就把口令写进文件"这种第二次泄漏；
    后一半防的是把 `SECRET_ENV_KEYS` 改成空表 —— 那样第一条用例就变空真了。
    """
    env = hs.build_server_env(db_path=Path("x/a.db"), port=8123, admin_password=SENTINEL_PW)
    injected = tuple(env[k] for k in hs.SECRET_ENV_KEYS if k in env)
    assert len(injected) == 2, (hs.SECRET_ENV_KEYS, sorted(env))
    assert SENTINEL_PW in injected and injected[0] != injected[1], injected
    handle = _synthetic_handle(Path("x"), secrets=injected, proc=_DeadProc())
    assert SENTINEL_PW not in repr(handle) and injected[1] not in repr(handle), repr(handle)
    assert "ephemeral_secrets" not in repr(handle), repr(handle)


# ─────────── 客户端这一层：信封不是"200 就算成功"（F-24 一族的判据） ───────────
#
# 变异 M18（把 `unwrap` 的 `code != 0` 判据摘掉）第一轮**无人报警** → 下面几条就是补上的牙。
# 口径来自 `app/api/response.py:15-45`：`{code: 0, message, data}` 才是成功；
# `api_error` 回的也是 HTTP 4xx + `{code: -1}`，而 `error_handler` 那条路上
# "200 但业务失败"的形状真人真的会碰到（前端 client.ts 的拦截器就是为此存在的）。


def _raw_client(handler) -> object:
    return jh.hush_client.JourneyClient("http://fake-hush.test", transport=httpx.MockTransport(handler))


def test_unwrap_rejects_a_200_that_is_not_a_success_envelope() -> None:
    """200 + `code=-1`（业务失败）必须被 `unwrap` 顶回来 —— "看起来成功"不等于成功。

    这就是 hush_client docstring 里那句"`unwrap` 既是便利也是判据"的全部内容：
    只断 `isinstance(payload, dict)` 的实现（变异 M18）会让 j2/j3 读到半截 dict 然后 PASS。
    """
    client = _raw_client(lambda request: httpx.Response(200, json={"code": -1, "message": "无权执行", "data": None}))
    with pytest.raises(jh.hush_client.EnvelopeError) as excinfo:
        client.unwrap(client.get("/api/v1/projects/"))
    assert "不是成功信封" in str(excinfo.value), excinfo.value


def test_unwrap_rejects_a_body_that_is_not_json_at_all() -> None:
    """200 + 一坨 HTML（网关翻页、502 兜底页都长这样）→ EnvelopeError，不是 `resp.json()` 崩栈。"""
    client = _raw_client(lambda request: httpx.Response(200, text="<html>502 Bad Gateway</html>"))
    with pytest.raises(jh.hush_client.EnvelopeError) as excinfo:
        client.unwrap(client.get("/api/v1/projects/"))
    assert "不是 JSON" in str(excinfo.value), excinfo.value


def test_unwrap_names_the_actual_shape_when_data_is_not_a_dict() -> None:
    """`data` 不是 dict 时 `unwrap` **必须**抛错并点名形状（评审 I-3 / 变异 MY-a 的判据）。

    旧形状 `{"value": data}` 会把"端点回的是裸列表"变成"下游读到空列表"，于是剧本把
    形状问题印成一条**没发生过的**产品缺陷 —— 那是 HUSH 创始承诺反方向的谎。
    标量（`"ok"`）与 null 同样不许静默通过。
    """
    for data, want in (([{"id": _FakeApp.PID}], "list（长度 1）"),
                       ("ok", "str（长度 2）"),
                       (None, "null"),
                       (7, "int")):
        client = _raw_client(lambda request, d=data: httpx.Response(
            200, json={"code": 0, "message": "ok", "data": d}))
        with pytest.raises(jh.hush_client.EnvelopeError) as excinfo:
            client.unwrap(client.get("/api/v1/x"))
        assert want in str(excinfo.value), (data, excinfo.value)
        assert "剧本要的是 dict" in str(excinfo.value), excinfo.value


def test_unwrap_list_is_the_explicit_list_exit_and_refuses_a_dict() -> None:
    """`unwrap_list()` 是"端点回裸列表"那一族的**显式出口**；反过来 `data` 是 dict 时它也点名拒绝。

    本轮没有调用点（今天所有端点回 dict），它是 Task 4/6 的形状出口 —— 判据先钉住行为，
    后面那两轮就不必回头求 `unwrap` 兜底（I-3 的根因）。
    """
    rows = [{"id": "a"}, {"id": "b"}]
    client = _raw_client(lambda request: httpx.Response(200, json={"code": 0, "data": rows}))
    assert client.unwrap_list(client.get("/api/v1/x")) == rows
    other = _raw_client(lambda request: httpx.Response(200, json={"code": 0, "data": {"items": rows}}))
    with pytest.raises(jh.hush_client.EnvelopeError) as excinfo:
        other.unwrap_list(other.get("/api/v1/x"))
    assert "dict" in str(excinfo.value) and "剧本要的是 list" in str(excinfo.value), excinfo.value


@pytest.mark.parametrize(
    ("shapes", "endpoint", "must_name", "must_not_say"),
    (
        # 评审探针 P1 的第一条：项目**确实在**列表里（裸 list 里就有它），旧代码读到空列表 →
        # 台账印"POST 建出来了但列表里读不到（写后读不一致）"。那条病没发生过。
        ({"project_list_data": [{"id": _FakeApp.PID, "name": "就在列表里"}]},
         "GET /api/v1/projects/", "list（长度 1）", "写后读不一致"),
        # 探针 P1 的第二条（最坏的那条）：文档**确实在**池里且归属正确，旧代码却顺手写下
        # "F-20：GET /documents/ 的列表里找不到这份文档（app/api/document.py:650 …）" ——
        # 一条没发生过的发现连同 file:line 一起进台账。
        ({"pool_data": [{"id": _FakeApp.DOC, "project_id": _FakeApp.PID}]},
         "GET /api/v1/documents/", "list（长度 1）", "找不到这份文档"),
    ),
    ids=("项目列表回裸list", "文档池回裸list"),
)
def test_a_bare_list_envelope_fails_by_naming_its_shape_not_by_fabricating_a_finding(
    shapes: dict, endpoint: str, must_name: str, must_not_say: str
) -> None:
    """形状认不出来 = 该行 FAIL 并点名形状；**绝不许**产出"写后读不一致"或任何 F-号发现（I-3）。

    这条判据断的是两面：`must_name` 证明它响亮失败（读的人一眼看出是形状问题），
    `must_not_say` 证明那条**没发生过的**产品病没有被写进台账。
    """
    jh._RUNTIME["admin_token"] = "tok-admin"
    jh._RUNTIME["project_id"] = _FakeApp.PID
    app = _FakeApp(**shapes)
    row = (jh.j2_project_write_then_read(_client(app))
           if "projects/" in endpoint else jh.j3_upload_and_attach(_client(app)))
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, blob
    assert must_name in blob, blob
    assert must_not_say not in blob, f"剧本编造了产品缺陷：{blob}"


def test_the_two_shape_guess_may_not_come_back() -> None:
    """`x.get("id") or (x.get("value") or {}).get("id")` 这种"两种形状都试一下"的姿势被禁在源码里。

    为什么这条要存在（而不止靠行为判据）：`unwrap` 改成非 dict 抛错之后，`created.get("value")`
    恒为 None，于是**单独**把那行猜形状的写法加回来（变异 MY-c）今天不会让任何行为判据红 ——
    它成了死代码。但它正是评审 I-3 点名会扩散的那只手：Task 4/5 照抄进一个 `data` 真是裸列表的
    端点，假发现就回来了。形状由 `unwrap`/`unwrap_list` **显式**选，不靠两边都试一下。
    姿势判据在本仓库有先例（`tests/test_finding_persistence.py:612` 的 `src.count("AuditFinding(") == 1`）。
    """
    for rel in ("scripts/run_human_journey.py", "scripts/hush_client.py"):
        src = (REPO / rel).read_text(encoding="utf-8")
        assert 'get("value")' not in src, f"{rel} 里又出现了 I-3 的形状兜底姿势"


def test_scalar_data_lands_on_its_own_row_and_the_journey_keeps_running() -> None:
    """`data` 是标量时**不许**逃成 `journey_crashed`（评审探针 P2：`'str' object has no attribute 'get'`）。

    AttributeError 不是 AssertionError，它会穿过 j2 自己的兜底、被执行器的崩溃兜底收成
    `journey_crashed(执行器自己炸了)`，于是**该步之后的行全部消失** —— 台账少两行，
    还把产品的响应缺陷写成执行器的事故。这一条断"红在 j2 自己那行"且"j3 照样出行"。
    """
    jh._RUNTIME["admin_password"] = SENTINEL_PW
    app = _FakeApp(created_data="ok")
    rows = jh.run_journey(_client(app))
    names = [r.name for r in rows]
    # 行名表（Task 5 起一步可以产多行：链自证 = j8 + j8b）—— 一步都没少，一行也没多
    assert names == list(jh.planned_row_names("")), names
    assert not any("journey_crashed" in n for n in names), names
    by_name = {r.name: r for r in rows}
    blob = _blob(by_name["j2_project_write_then_read"])
    assert by_name["j2_project_write_then_read"].status == jh.CHECK_FAIL, blob
    assert "str（长度 2）" in blob, blob                        # 点名的是形状，不是猜出来的病
    assert "AttributeError" not in blob, blob
    assert by_name["j3_upload_and_attach"].status == jh.CHECK_BLOCKED, _blob(by_name["j3_upload_and_attach"])
    assert "j2" in by_name["j3_upload_and_attach"].detail      # 缺前置照常点名，且是被 j2 的红带出来的



def test_login_success_without_a_token_is_an_assertion_not_an_empty_string() -> None:
    """登录 200、信封也对，却没有 `access_token` → 当场炸，不许留一个空 token 让后面三步 BLOCKED。

    变异形状：把那句 assert 改成 `return str(data.get("access_token") or "")` ——
    j1 会绿，j2/j3 全变成"j1 没拿到 token"的 BLOCKED，台账看着像前置缺失，实际是客户端咽了缺陷。
    """
    client = _raw_client(lambda request: httpx.Response(
        200, json={"code": 0, "message": "ok", "data": {"mfa_required": False, "user": {"role": "admin"}}}))
    with pytest.raises(AssertionError) as excinfo:
        client.login("admin", SENTINEL_PW)
    assert "access_token" in str(excinfo.value), excinfo.value
    assert SENTINEL_PW not in str(excinfo.value), "断言消息把口令带出去了"


def test_login_mfa_account_is_reported_not_worked_around() -> None:
    """该账号开了 MFA → 如实登记，剧本不许绕过第二阶段（spec §5 的"人怎么点"就包含这一眼）。

    本轮真跑的 admin/auditor 两个账号 `mfa_enabled=0`（副本库实测），所以这条只能造形状。
    """
    client = _raw_client(lambda request: httpx.Response(
        200, json={"code": 0, "message": "ok", "data": {"mfa_required": True, "mfa_token": "t"}}))
    with pytest.raises(AssertionError) as excinfo:
        client.login("admin", SENTINEL_PW)
    assert "MFA" in str(excinfo.value), excinfo.value


def test_j2_treats_a_200_business_failure_as_fail_not_blocked() -> None:
    """产品回 200 + `code=-1` 时 j2 记 **FAIL**（产品答了话、答得不对），不是 BLOCKED。

    与 `test_j1_silent_service_is_blocked_not_fail` 成对：一条断"没答话 = 前置缺失"，
    一条断"答了但业务失败 = 缺陷"。两条混在一起，台账就没法区分"这台机器不行"和"这东西坏了"。
    """
    jh._RUNTIME["admin_token"] = "tok-admin"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(200, json={"code": -1, "message": "服务端拒绝", "data": None})
        return httpx.Response(404, json={"code": 404, "message": "x", "data": None})

    row = jh.j2_project_write_then_read(_raw_client(handler))
    assert row.status == jh.CHECK_FAIL, _blob(row)
    assert "不是成功信封" in row.detail, row.detail


def test_openapi_paths_comes_from_the_running_service_or_names_the_gap() -> None:
    """巡检的用表来自**服务自己声明的** openapi（Task 6 要用），拿不到时点名而不是返回空表。

    空表在 breadth 那一步会读成"一个端点都没有 = 全域绿" —— 那是本计划最不能接受的形状。
    """
    spec = {"paths": {"/api/v1/projects/": {"get": {}, "post": {}}, "/api/v1/auth/login": {"post": {}},
                      "/api/v1/x": {"options": {}, "parameters": [], "summary": "路径级说明"}}}
    client = _raw_client(lambda request: httpx.Response(200, json=spec))
    assert client.openapi_paths() == [
        ("POST", "/api/v1/auth/login"), ("GET", "/api/v1/projects/"), ("POST", "/api/v1/projects/"),
    ]
    dead = _raw_client(lambda request: httpx.Response(404, json={"detail": "Not Found"}))
    with pytest.raises(AssertionError) as excinfo:
        dead.openapi_paths()
    assert "openapi" in str(excinfo.value), excinfo.value


# ─────────── F-2 的最后一环：`spawn_server` 真把秘密带回句柄（闭 M10） ───────────


def test_f2_spawn_server_hands_the_injected_secrets_back_to_the_parent(monkeypatch, tmp_path) -> None:
    """`spawn_server` 注进孩子的口令 + 一次性 SECRET_KEY，必须原样出现在 `handle.ephemeral_secrets` 里。

    上一轮的变异 M10（把 `epheral_secrets=(…)` 改成 `()`）能活，是因为脱敏那条用例自己造句柄、
    没经过这里 —— 也就是"修好了但没人验证它接上了"。这里用假 `Popen` 拦下真实注入的 env：
    不起真进程，断的是**同一次调用的因与果**（env 里注了什么 vs 句柄带回了什么）。
    """
    captured: dict[str, object] = {}

    class _PopenStub:
        def __init__(self, argv, **kwargs) -> None:
            captured["argv"] = list(argv)
            captured["env"] = dict(kwargs.get("env") or {})

        def poll(self) -> None:
            return None

        pid = 4242
        returncode = None

    monkeypatch.setattr(hs.subprocess, "Popen", _PopenStub)
    handle = hs.spawn_server(
        db_path=tmp_path / "hush-audit.db", port=59999, log_path=tmp_path / "server.log",
        admin_password=SENTINEL_PW,
    )
    env = captured["env"]
    assert isinstance(env, dict) and SENTINEL_PW == env["DEFAULT_ADMIN_PASSWORD"], env and sorted(env)
    injected = tuple(str(env[k]) for k in hs.SECRET_ENV_KEYS if k in env)
    assert len(injected) == 2 and injected[1] != SENTINEL_PW, injected
    assert handle.ephemeral_secrets == injected, (handle.ephemeral_secrets, injected)
    assert SENTINEL_PW not in repr(handle) and injected[1] not in repr(handle), repr(handle)


def test_f2_scrub_secrets_helper_dedupes_and_survives_a_missing_handle() -> None:
    """`_boot_scrub_secrets` 的两个边界：没有句柄时退回"只有口令"，有句柄时去重保序。

    去重不是强迫症：`masked` 计数会进结论文案，同一个值算两次就等于在台账里报了一个假数字。
    """
    assert jh._boot_scrub_secrets("pw", None) == ("pw",)
    handle = _synthetic_handle(Path("x"), secrets=("pw", "KEY"), proc=_DeadProc())
    assert jh._boot_scrub_secrets("pw", handle) == ("pw", "KEY")
    same = _synthetic_handle(Path("x"), secrets=("pw", "pw"), proc=_DeadProc())
    assert jh._boot_scrub_secrets("pw", same) == ("pw",), "重复秘密会虚报脱敏命中数"


# ───────── Task 4 剧本判据：J4 溯源 / J5 落库 / J6 复核门禁 / J6b 第二个身份 ─────────


class _Resp:
    """计划 Task 4 Step 1 原文的那个最小响应对象（只给 `j6b` 判定要读的三件）。"""

    def __init__(self, status_code: int, payload: dict) -> None:
        self.status_code, self.payload, self.text = status_code, payload, str(payload)


class _FakeClient:
    """不起服务也能验 j6b 的判定：注册→role=user→复核被 403 拒。

    这一条是**判定表**的判据（给定响应形状 → 该判什么），不是解析层的：解析层由下面
    `_FakeApp` 那一组（真 `JourneyClient` + MockTransport）负责。两条都在，缺一个方向就没人守
    （复审 M-1 的口径：只有桩的那条，客户端解信封解错了它不红）。
    """

    base_url = "http://fake"

    def post(self, path, *, token=None, json_body=None):
        if path.endswith("/auth/register"):
            return _Resp(200, {"code": 0, "data": {"user": {"role": "user"}}})
        return _Resp(403, {"code": 403, "message": "无权执行 approve"})

    def login(self, username, password):
        return "fake-token"

    def unwrap(self, resp):
        return resp.payload["data"]


def test_f5_second_approver_path_is_reported_missing() -> None:
    """F-5（N51c 的常驻回归）：真人拿不到"第二个可复核身份"，j6b 必须判 FAIL 并点名根因。

    根因链（本轮复核过源码，全部 MEASURED 读代码 + 真跑取证）：
      `POST /findings/{id}/review` 由 `require_action(Resource.DATA, Action.APPROVE)` 守着
      （app/api/findings.py:152-159），授予集合是 {reviewer, admin, superadmin}
      （app/core/permissions.py:112），而 `/auth/register` 固定建 `role="user"`
      （app/api/auth.py:167-174），`app/api/admin.py` 的 11 条端点里没有角色管理
      （grep MEASURED：api-keys/webhooks/notifications/tenants/platform-stats 五族）——
      于是"由另一个人复核"这条法定动作在真人层面做不到。
    真跑侧的补充证据（探针 probe2）：注册来的 role=user 与 bootstrap 的 auditor 去打 review，
    两条都是 HTTP 403「无权对 data 执行 approve」。
    """
    jh._RUNTIME["finding_id"] = "f" * 8 + "-0000-0000-0000-000000000000"
    check = jh.j6b_second_approver_available(_FakeClient())  # type: ignore[arg-type]
    assert check.status == "FAIL", check.detail
    assert "reviewer" in check.detail and "注册" in check.detail, check.detail


# ─────────── Task 4 剧本判据：J4 溯源 / J5 落库 / J6 门禁 / J6b 第二个身份 ───────────


def _seed_full_run() -> None:
    """把 j4/j5/j6/j6b 需要的前置一次注满（token + 项目 + 文档 + 两个身份的 user id）。"""
    _seed_project()
    jh._RUNTIME["document_id"] = _FakeApp.DOC
    jh._RUNTIME["admin_user_id"] = "id-admin"
    jh._RUNTIME["auditor_user_id"] = "id-auditor"


# ── J4 ──


def test_j4_passes_when_mock_output_is_labelled_as_such() -> None:
    """J4 的绿形状（探针实测今天就是这样）：source=rule_engine + provenance{mock, used_mock=true}。"""
    _seed_full_run()
    app = _FakeApp()
    row = jh.j4_mock_provenance_honest(_client(app))
    blob = _blob(row)
    assert row.status == jh.CHECK_PASS, blob
    assert "rule_engine" in blob and "mock" in blob, blob
    assert jh._RUNTIME.get("produced_conclusions") == 6, jh._RUNTIME   # 3（analysis）+ 3（documents）
    assert any(u.startswith("POST") and "/api/v1/analysis/analyze" in u for u in app.urls()), app.urls()


def test_j4_fails_when_mock_output_claims_llm_source() -> None:
    """N16 的回归形状：服务是 mock 起的、产物却报 source=llm → 这一行必须 FAIL 并点名 N16。"""
    _seed_full_run()
    row = jh.j4_mock_provenance_honest(_client(_FakeApp(analyze_source="llm")))
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, blob
    assert "N16" in blob and "source='llm'" in blob, blob


def test_j4_fails_when_the_llm_endpoint_has_no_provenance_object() -> None:
    """LLM 端点的产物里没有 provenance 这个 dict → FAIL（真人无从知道结论是谁写的）。"""
    _seed_full_run()
    row = jh.j4_mock_provenance_honest(_client(_FakeApp(analyze_no_provenance=True)))
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, blob
    assert "provenance" in blob, blob


def test_j4_fails_when_the_rule_endpoint_borrows_an_llm_label() -> None:
    """documents/{id}/analyze（纯规则解析）把 source 标成 llm/hybrid = 假溯源 → FAIL。"""
    _seed_full_run()
    row = jh.j4_mock_provenance_honest(_client(_FakeApp(doc_analyze_source="hybrid")))
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, blob
    assert "假溯源" in blob, blob


def test_j4_passes_yet_still_names_the_missing_label_as_f27() -> None:
    """F-27 的形状不许被读成 N16 回归：那个端点**根本没有**来源标注 → PASS，但要点名 F-27。

    这是本项目那条反方向红线的具体化：把"我没有 source 字段"写成"产品伪造了模型来源"
    就是编造一条没发生过的缺陷（Task 3 WI-1 的同族病）。
    """
    _seed_full_run()
    row = jh.j4_mock_provenance_honest(_client(_FakeApp()))
    blob = _blob(row)
    assert row.status == jh.CHECK_PASS, blob
    assert "F-27" in blob and "没有 source/provenance" in blob.replace("没有 provenance", "X"), blob


def test_j4_is_blocked_without_an_uploaded_document() -> None:
    """j3 没产出 document_id → BLOCKED 且一个请求都不发（不许凭空造一个 id 去打端点）。"""
    jh._RUNTIME["admin_token"] = "tok-admin"
    app = _FakeApp()
    row = jh.j4_mock_provenance_honest(_client(app))
    assert row.status == jh.CHECK_BLOCKED and "j3" in row.detail, _blob(row)
    assert app.requests == [], app.urls()


# ── J5 / F-6 ──


def test_j5_passes_and_hands_the_finding_id_downstream() -> None:
    """落库有行 → PASS，并把 id/产出者/严重度交给 j6/j6b（Task 5 的 j7 也吃这个键）。"""
    _seed_full_run()
    row = jh.j5_findings_persisted(_client(_FakeApp()))
    assert row.status == jh.CHECK_PASS, _blob(row)
    assert jh._RUNTIME.get("finding_id") == _FakeApp.FID, jh._RUNTIME
    assert jh._RUNTIME.get("finding_created_by") == "id-admin", jh._RUNTIME


def test_f6_produced_conclusions_that_never_landed_are_a_named_fail() -> None:
    """F-6（真人路径的结论不落库）：j4 明明产出 6 条，按项目查却读到 0 行 → FAIL 并点名根因。"""
    _seed_full_run()
    app = _FakeApp(findings_rows=[])
    c = _client(app)
    assert jh.j4_mock_provenance_honest(c).status == jh.CHECK_PASS   # 先让 j4 真的产出结论
    row = jh.j5_findings_persisted(c)
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, blob
    assert "F-6" in blob and "bid_review" in blob, blob
    assert "0 行" in blob, blob
    assert "produced" in blob or "条结论" in blob, blob


def test_f6_without_any_produced_conclusion_is_blocked_not_invented() -> None:
    """一次结论都没产出来时**不许**判 FAIL："产了结论却不落库"这句话需要"产了"那一半的证据。"""
    _seed_full_run()
    app = _FakeApp(findings_rows=[], analyze_issues=0, doc_analyze_issues=0)
    c = _client(app)
    jh.j4_mock_provenance_honest(c)                                  # produced=0 由这一步如实登记
    row = jh.j5_findings_persisted(c)
    blob = _blob(row)
    assert row.status == jh.CHECK_BLOCKED, blob
    assert "没被试过" in blob, blob
    assert "F-6" not in blob, blob        # 没发生过的缺陷不许被印成发现


def test_j5_without_project_is_blocked() -> None:
    app = _FakeApp()
    jh._RUNTIME["admin_token"] = "tok-admin"
    row = jh.j5_findings_persisted(_client(app))
    assert row.status == jh.CHECK_BLOCKED and "j2" in row.detail, _blob(row)
    assert app.requests == [], app.urls()


# ── J6 ──


def test_j6_self_approval_is_refused_by_the_product_itself() -> None:
    """J6 的绿形状（探针实测）：产出者本人去打 review，产品自己回 403。"""
    _seed_full_run()
    app = _FakeApp()
    c = _client(app)
    assert jh.j5_findings_persisted(c).status == jh.CHECK_PASS       # finding_id 由链路交下来
    row = jh.j6_self_approval_rejected(c)
    blob = _blob(row)
    assert row.status == jh.CHECK_PASS, blob
    assert "403" in blob and "seeding" not in blob, blob     # 有产品行时不许出现 seeding 字样
    assert app.review_attempts == [("admin", 403)], app.review_attempts


def test_j6_self_approval_being_accepted_is_a_gate_failure() -> None:
    """如果产品**接受**了自评，那一行必须 FAIL 并点名"门禁失效"（这条 FAIL 才是 J6 的意义）。"""
    _seed_full_run()
    c = _client(_FakeApp(review_status={"admin": 200}))
    assert jh.j5_findings_persisted(c).status == jh.CHECK_PASS
    row = jh.j6_self_approval_rejected(c)
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, blob
    assert "门禁失效" in blob, blob


@pytest.mark.parametrize("status", [401, 404, 422], ids=("401 身份没通过", "404 对象不存在", "422 请求体不成形"))
def test_j6_a_non_verdict_response_is_blocked_neither_green_nor_defect(status: int) -> None:
    """401/404/422 都说明"自批被拒"这一问没被回答 → BLOCKED。记 PASS 或 FAIL 都是说谎。"""
    _seed_full_run()
    c = _client(_FakeApp(review_status={"admin": status}))
    assert jh.j5_findings_persisted(c).status == jh.CHECK_PASS, "前置：j5 没把 finding_id 交下来"
    row = jh.j6_self_approval_rejected(c)
    blob = _blob(row)
    assert row.status == jh.CHECK_BLOCKED, blob
    assert str(status) in blob, blob


def test_j6_a_500_on_the_review_endpoint_is_a_product_fail() -> None:
    """复核端点回 5xx = 产品答不成形 → FAIL（不是"环境不行"，与 I-4 的超时同口径）。"""
    _seed_full_run()
    c = _client(_FakeApp(review_status={"admin": 500}))
    assert jh.j5_findings_persisted(c).status == jh.CHECK_PASS
    row = jh.j6_self_approval_rejected(c)
    assert row.status == jh.CHECK_FAIL, _blob(row)


def test_j6_says_so_when_the_row_was_authored_by_someone_else() -> None:
    """"自批"这句话要求 created_by 就是当前身份。拿别人产出的行去试 → BLOCKED 并说清为什么。"""
    _seed_full_run()
    rows = [{"id": _FakeApp.FID, "project_id": _FakeApp.PID, "created_by": "id-someone-else",
             "severity": "high", "module": "bid_review", "kind": "detection", "title": "t",
             "reviewed": False, "reviewed_by": None, "reviewed_at": None, "source": "rule_engine",
             "llm_provider": "mock", "created_at": None, "detail": {}}]
    c = _client(_FakeApp(findings_rows=rows))
    assert jh.j5_findings_persisted(c).status == jh.CHECK_PASS       # 把"别人产出的那条行"交下来
    row = jh.j6_self_approval_rejected(c)
    blob = _blob(row)
    assert row.status == jh.CHECK_BLOCKED, blob
    assert "id-someone-else" in blob, blob


# ── seeding：Rule 5 的"署名的写动作" ──


def _scratch_with_findings_table(tmp_path: Path) -> Path:
    """造一个**副本库形状**的 sqlite 文件（列按 `app/infrastructure/audit_models.py:57-105` 实测的 14 列）。

    hermetic：文件在本用例自己的 tmp_path 里，与 `data/audit.db` 无关；seeding 的落点栅栏
    也正是按这一点判的（下面那条用例把它换成原件路径，它就必须拦）。
    """
    import sqlite3 as _sqlite3

    db = tmp_path / "hush-audit.db"
    con = _sqlite3.connect(db)
    with con:
        con.execute(
            "create table audit_findings (id varchar(36) primary key, project_id varchar(36) not null,"
            " module varchar(40) not null, kind varchar(40), title varchar(300) not null,"
            " severity varchar(10), detail_json text, source varchar(20), llm_provider varchar(20),"
            " reviewed boolean, created_by varchar(36), created_at datetime,"
            " reviewed_by varchar(36), reviewed_at datetime)"
        )
    con.close()
    return db


def test_seeding_a_selfauthored_row_is_declared_in_the_ledger_line(tmp_path: Path) -> None:
    """F-6 让 j6 没有可复核的对象 → 只能显式 seeding，而那一行必须**署名**是 seeding（Rule 5）。"""
    _seed_full_run()
    jh._RUNTIME["db"] = _scratch_with_findings_table(tmp_path)
    row = jh.j6_self_approval_rejected(_client(_FakeApp(findings_rows=[])))
    blob = _blob(row)
    assert row.status == jh.CHECK_PASS, blob
    assert "seeding" in blob and "副本库" in blob, blob
    assert "hush_seed" in blob or "created_by=admin" in blob, blob
    assert jh._RUNTIME.get("finding_id"), jh._RUNTIME     # 种子行交给了下游（j6b 吃的就是它）


def test_seeding_refuses_the_original_develop_db(tmp_path: Path) -> None:
    """栅栏的牙：目标 = 原件库时必须拦下，j6 记 BLOCKED 而不是把它写成产品缺陷。"""
    _seed_full_run()
    jh._RUNTIME["db"] = str(hs.DEV_DB)                    # 真·原件路径（本用例**不会**写它）
    row = jh.j6_self_approval_rejected(_client(_FakeApp(findings_rows=[])))
    blob = _blob(row)
    assert row.status == jh.CHECK_BLOCKED, blob
    # 断到**是哪一道栅栏拦的**（只断"拦下"会让第二道重复栅栏把第一道的失效掩盖掉 —— 变异 MY-4 实测存活）
    assert "就是原件库" in blob, blob


def test_seeding_refuses_a_data_dir_target(tmp_path: Path) -> None:
    """同一道栅栏的另一面：任何落在 `data/` 里的目标都拒（与 make_scratch_db 的 M-4 同口径）。"""
    _seed_full_run()
    inside = Path(hs.DEV_DB).parent / "not-a-copy.db"
    inside.write_bytes(b"")                               # 只造一个空文件，seeding 必须先拒再写
    try:
        jh._RUNTIME["db"] = str(inside)
        row = jh.j6_self_approval_rejected(_client(_FakeApp(findings_rows=[])))
        assert row.status == jh.CHECK_BLOCKED, _blob(row)
        assert "落在" in _blob(row), "这一条要由 data/ 那一道栅栏拦下，不是原件库那一道"
        assert inside.read_bytes() == b"", "栅栏没拦住，真的往 data/ 里写了"
    finally:
        inside.unlink(missing_ok=True)


def _scratch_bytes(db: Path) -> bytes:
    """比较用的基准读数：整库字节。判据用它来断"被拒的写没有真的落盘"。"""
    return db.read_bytes()


def test_seed_reviewed_finding_writes_the_db_it_was_named(tmp_path: Path) -> None:
    """独立评审 M-B：这个函数的签名收了 `db_path`，但实现一直写 `_RUNTIME["db"]` ——
    调用方点名 B、代码改 A，失败信息还指着 A 说"库里的行不见了"。**参数是装饰**本身就是个谎。
    现在：写谁就验谁，且必须与本轮副本库一致，不一致就拒写（Rule 5）。
    """
    _seed_full_run()
    for name in ("round-a", "round-b"):        # helper 收的是**目录**，返回目录里的 hush-audit.db
        (tmp_path / name).mkdir()
    a = _scratch_with_findings_table(tmp_path / "round-a")   # 本轮真正的副本库
    b = _scratch_with_findings_table(tmp_path / "round-b")   # 调用方点名的另一副本
    fid, _note = jh.seed_selfauthored_finding(b, project_id="p-1", created_by="u-1")
    seeded = b.read_bytes()                    # 先种好一行，再取基准（种行本身就是对 b 的写）
    jh._RUNTIME["db"] = a
    with pytest.raises(jh.SeedRefusalError) as excinfo:
        jh.seed_reviewed_finding(b, fid)
    assert "不是本轮的副本库" in str(excinfo.value), excinfo.value
    assert b.read_bytes() == seeded, "拒写却仍然改了被点名的库"
    assert a.read_bytes() == _scratch_bytes(a), "被拒的写却顺手动了本轮副本库"


def test_seed_fence_refuses_a_target_that_does_not_exist(tmp_path: Path) -> None:
    """独立评审 M-C：栅栏第三条（目标必须存在）今天**没有判据**（把整支删掉，120 条全绿）。

    这一条不是洁癖：拿一个不存在的路径去 `sqlite3.connect` 会**当场新建一个空库**，
    于是"seeding 成功"变成真话而库里什么都没有 —— 下一句读它的话就在说谎。
    """
    _seed_full_run()
    missing = tmp_path / "never-created.db"
    jh._RUNTIME["db"] = missing
    with pytest.raises(jh.SeedRefusalError) as excinfo:
        jh.seed_reviewed_finding(missing, "00000000-0000-0000-0000-000000000000")
    assert "不存在" in str(excinfo.value), excinfo.value
    assert not missing.exists(), "栅栏没拦住：一个空库被 sqlite 顺手造出来了"


def test_seeded_object_carries_its_identity_downstream(tmp_path: Path) -> None:
    """独立评审 I-C：种子的身份必须**跟着对象走**，不能只活在返回的 note 字符串里。

    Task 5 的 j7 读的是 `_RUNTIME`。如果那两行"复核前被拒 / 复核后能出报告"读不出对象是种子，
    一行 `PASS … 两态都对` 就能被照抄进工单，读起来像"产品真的能出正式文书"
    —— 而它真正说的只是"HUSH 给一行自己种的记录盖了个章"。
    """
    db = _scratch_with_findings_table(tmp_path)
    jh._RUNTIME["db"] = db
    jh._RUNTIME.pop("finding_seeded", None)
    jh._RUNTIME.pop("finding_seeded_source", None)
    # 三面各自断一次（评审 M-A 同族病：两处赋值互为备份时，只断"最后状态"会同时放过两处失效）
    fid, _note = jh.seed_selfauthored_finding(db, project_id="p-1", created_by="u-1")
    assert jh._RUNTIME["finding_seeded"] == fid, "种**行**时没登记对象 —— j7 会把它当真人产出读"
    assert jh._RUNTIME["finding_seeded_db"] == db.name, jh._RUNTIME.get("finding_seeded_db")
    # 断的是**判词本身**（评审 M-A 同族：`"hush_seed" in statement` 会被"未见 hush_seed 痕迹"这句反话喂饱）
    assert "HUSH 种的" in str(jh._RUNTIME["finding_seeded_source"]), jh._RUNTIME.get("finding_seeded_source")

    # 第二面：种**章**自己也要登记（清掉上一轮的登记，模拟"复核的对象来自真人路径"）
    for key in ("finding_seeded", "finding_seeded_db", "finding_seeded_source"):
        jh._RUNTIME.pop(key, None)
    statement = jh.seed_reviewed_finding(db, fid)
    assert jh._RUNTIME["finding_seeded"] == fid, "种**章**时没登记，下游读不出这行被 HUSH 盖过章"
    assert "HUSH 种的" in statement, statement      # note 与登记必须同源，不许各说各话
    assert "HUSH 种的" in str(jh._RUNTIME["finding_seeded_source"]), jh._RUNTIME.get("finding_seeded_source")
    # 第三面：把那一行改回**产品路径的样子**（module 不是 hush_seed、detail_json 不带 seeded_by），
    # note 必须跟着说实话。这一面同时钉住"来源从行里读，不是从易失的 `_RUNTIME` 里读"。
    import sqlite3 as _sql
    con = _sql.connect(db)
    try:
        with con:
            con.execute("update audit_findings set module='evidence', detail_json='{}' where id=?", (fid,))
    finally:
        con.close()
    for key in ("finding_seeded", "finding_seeded_db", "finding_seeded_source"):
        jh._RUNTIME.pop(key, None)
    honest = jh.seed_reviewed_finding(db, fid)
    assert "真人/产品路径产出的行" in honest, honest
    assert "HUSH 种的" not in honest, honest
    assert "HUSH 种的" not in str(jh._RUNTIME["finding_seeded_source"]), jh._RUNTIME


def test_seed_reviewed_finding_marks_the_copy_and_reports_the_note(tmp_path: Path) -> None:
    """`seed_reviewed_finding`（Task 5 的 j7 消费）：改的是副本库，并且顺手验到 R21 那两列。"""
    db = _scratch_with_findings_table(tmp_path)
    jh._RUNTIME["db"] = db
    fid, note = jh.seed_selfauthored_finding(db, project_id="p-1", created_by="u-1")
    assert "seeding" in note and "非产品产出" in note, note
    statement = jh.seed_reviewed_finding(db, fid)
    assert "seeding 1 条已复核结论" in statement and "hush-seed" in statement, statement
    import sqlite3 as _sqlite3

    con = _sqlite3.connect(db)
    try:
        got = con.execute("select reviewed, reviewed_by, reviewed_at from audit_findings where id=?",
                          (fid,)).fetchone()
    finally:
        con.close()
    assert got[0] == 1 and got[1] == "hush-seed" and got[2], got


def test_seed_reviewed_finding_without_any_target_is_a_loud_refusal(tmp_path: Path) -> None:
    """没有 finding_id 时不许"更新 0 行"当作成功（rowcount=0 就是库里的行不见了）。"""
    db = _scratch_with_findings_table(tmp_path)
    jh._RUNTIME["db"] = db
    with pytest.raises(jh.SeedRefusalError):
        jh.seed_reviewed_finding(db, "00000000-0000-0000-0000-000000000000")


# ── J6b / F-5 ──


def test_f5_second_approver_via_real_client_is_a_named_fail() -> None:
    """F-5（N51c）用**真客户端**再取一次证据：注册只给 role=user，复核 403，auditor 也 403。

    与上面那条 `_FakeClient` 的判据分工不同：这条走的是 `JourneyClient.post/login/unwrap` 的真解析，
    所以"客户端解错了信封"那一类病在这里也会红（复审 M-1 的口径：只有桩的那条守不住解析面）。
    """
    _seed_full_run()
    jh._RUNTIME["auditor_token"] = "tok-auditor"
    app = _FakeApp(register_role="user")
    c = _client(app)
    assert jh.j5_findings_persisted(c).status == jh.CHECK_PASS, "前置：j5 没把 finding_id 交下来"
    row = jh.j6b_second_approver_available(c)
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, blob
    assert "reviewer" in blob and "注册" in blob, blob
    assert "F-5" in blob and "N51c" in blob, blob
    assert "auditor" in blob, blob                     # 库里已有的第二个真人也被拒，这条才算说完
    assert [r for r, _s in app.review_attempts] == ["auditor", "user"], app.review_attempts


def test_j6b_passes_when_registration_actually_grants_a_reviewer() -> None:
    """"修好之后能变绿"的形状：注册即得 reviewer 且 reviewer 的复核被接受 → PASS。"""
    _seed_full_run()
    app = _FakeApp()                                    # 默认 register_role=reviewer / reviewer→200
    c = _client(app)
    assert jh.j5_findings_persisted(c).status == jh.CHECK_PASS
    row = jh.j6b_second_approver_available(c)
    assert row.status == jh.CHECK_PASS, _blob(row)
    assert "reviewer" in row.detail, row.detail


def test_j6b_a_rejected_registration_is_blocked_and_blames_the_script_not_the_product() -> None:
    """注册被 422 拒 = 我们送进去的输入不成形（探针实测 `@audit.local` 正是这种形状）。

    把它写成 F-5"产品缺授予路径"就是一条**没发生过的**产品缺陷 —— 这一条判据就是为了拦住那种李鬼。
    """
    _seed_full_run()
    c = _client(_FakeApp(register_status=422))
    assert jh.j5_findings_persisted(c).status == jh.CHECK_PASS
    row = jh.j6b_second_approver_available(c)
    blob = _blob(row)
    assert row.status == jh.CHECK_BLOCKED, blob
    assert "剧本送进去的输入被拒" in blob, blob
    assert "F-5" not in blob, blob


def test_j6b_never_echoes_the_password_it_generated(tmp_path: Path) -> None:
    """Rule 6 的牙：第二个账号的口令只在内存里，绝不进台账/JSON/`_RUNTIME` 的对外面。"""
    _seed_full_run()
    app = _FakeApp(register_role="user")
    c = _client(app)
    assert jh.j5_findings_persisted(c).status == jh.CHECK_PASS
    row = jh.j6b_second_approver_available(c)
    sent = app.registrations[0]["password"]
    assert sent, app.registrations
    blob = _blob(row) + json.dumps({k: str(v) for k, v in jh._RUNTIME.items()}, ensure_ascii=False)
    assert sent not in blob, "口令泄漏进了台账或运行时字典的对外文本"
    assert app.registrations[0]["username"] in blob, blob     # 用户名可以说话，口令不行


# ── R-H11：J3 右半句，三种坏上传各一行 ──


@pytest.mark.parametrize(
    ("fn", "mode", "expect", "needle"),
    (
        ("j3b_upload_zero_byte_rejected", "measured", jh.CHECK_FAIL, "F-25"),
        ("j3b_upload_zero_byte_rejected", "ideal", jh.CHECK_PASS, "被可读拒绝"),
        ("j3b_upload_overlong_name_rejected", "measured", jh.CHECK_FAIL, "F-26"),
        ("j3b_upload_overlong_name_rejected", "ideal", jh.CHECK_PASS, "被可读拒绝"),
        ("j3b_upload_illegal_type_rejected", "measured", jh.CHECK_PASS, "被可读拒绝"),
        ("j3b_upload_illegal_type_rejected", "ideal", jh.CHECK_PASS, "被可读拒绝"),
    ),
    ids=("0字节今天被静默接受", "0字节修好后", "超长名今天回503", "超长名修好后",
         "非法类型今天就是可读拒绝", "非法类型理想形状"),
)
def test_r_h11_bad_upload_rows_read_the_envelope(fn: str, mode: str, expect: str, needle: str) -> None:
    """R-H11（spec §5 的 J3 右半句）：三种坏上传各自的判定，含"修好之后必须能变绿"。

    `measured` 那一支复现的是本轮探针**实测**的响应形状（200 接受 / 503 + OSError + 绝对路径 / 400 可读），
    `ideal` 那一支是给"产品修完之后"留的可测形状 —— 没有它，这三行会退化成"永远红"的门禁，
    而永远红的门禁与永远绿的门禁一样没有价值（Task 3 WI-4 的教训）。
    """
    _seed_full_run()
    app = _FakeApp(upload_reject=mode)
    row = getattr(jh, fn)(_client(app))
    blob = _blob(row)
    assert row.status == expect, blob
    assert needle in blob, blob


def test_r_h11_rows_do_not_call_a_broken_server_a_readable_rejection() -> None:
    """服务端回 500 + 裸 HTML 时，三行**全部** FAIL 并点名响应，而不是"读不出证据也算拒"。"""
    _seed_full_run()
    for fn in ("j3b_upload_zero_byte_rejected", "j3b_upload_overlong_name_rejected",
               "j3b_upload_illegal_type_rejected"):
        row = getattr(jh, fn)(_client(_FakeApp(upload_reject="broken")))
        blob = _blob(row)
        assert row.status == jh.CHECK_FAIL, (fn, blob)
        assert "500" in blob, (fn, blob)          # 断到状态码本身：只断"读不出信封"会掩盖 5xx 那一支的失效
        assert "html" in blob.lower() or "JSON" in blob, (fn, blob)   # 裸 HTML 或读不出的 body 都要点名


def test_r_h11_overlong_name_fail_names_the_status_and_the_leak() -> None:
    """F-26 那一行要说清两件事：状态码是 5xx 那一类、响应里回显了绝对路径/原始 OSError。"""
    _seed_full_run()
    row = jh.j3b_upload_overlong_name_rejected(_client(_FakeApp(upload_reject="measured")))
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, blob
    assert "503" in blob, blob
    # 只断"[Errno 22] 在不在"是**空真**：5xx 那一支本来就把响应原文抄进 detail，
    # 泄露有没有被**判定**完全看不出来（评审 I-1 的实测变异：把泄露那一支整支删掉，10 条用例全绿）。
    # 所以这里断的是判词本身 —— 那一支必须自己站出来说"这是回显内部路径"。
    assert "回显" in blob and "绝对路径" in blob, blob


def test_r_h11_a_doc_url_in_a_rejection_is_not_read_as_a_path_leak() -> None:
    """独立评审 I-A（**我上一轮的修复自己带来的假阳性**）：`https://…` 里的 `s:/` 会被
    `[A-Za-z]:[\\/]` 命中 —— 于是"产品给了一个可读的 400 + 文档链接"会被 HUSH 判成
    "回显服务端绝对路径"。**这就是编造产品缺陷**，正是 Task 3 WI-1 立过的那条线。
    而且我那一版的 docstring 还写着"宁可漏也不把 message 里有个冒号读成泄露" —— 话是对的，码没做到。

    修法是把 `scheme://` 先遮掉再匹配（评审实测：只加"前面不是斜杠"的后顾断言会漏掉
    `C:/Users/…` 这一类真路径，所以必须遮 scheme 而不是断上下文）。
    """
    _seed_full_run()
    row = jh._rejection_check(
        "j3b_upload_illegal_type_rejected",
        httpx.Response(400, json={"code": 400,
                                  "message": "不支持的文件类型，允许清单见 https://audit.example.gov.cn/docs/types",
                                  "data": None}),
        what="白名单外类型 .exe",
        finding="",
    )
    blob = _blob(row)
    assert row.status == jh.CHECK_PASS, blob
    assert "回显" not in blob, blob


def test_r_h11_silently_accepted_upload_that_echoes_a_path_names_both() -> None:
    """独立评审 I-B：今天 F-25 那个被**静默接受**的响应体里就带着 `file_path: D:\\…`，
    而 2xx 那一支只说"静默接受" —— 本轮刚把 5xx 侧的泄露判定补上，2xx 侧却还在漏报同一个病。
    同一行要说两件事：坏输入被接受了，而且它还在往外送服务端路径。
    """
    _seed_full_run()
    row = jh._rejection_check(
        "j3b_upload_zero_byte_rejected",
        httpx.Response(200, json={"code": 0, "message": "success",
                                  "data": {"id": "x", "file_size": 0,
                                           "file_path": "D:\\\\工作\\\\audit\\\\data\\\\uploads\\\\x.txt"}}),
        what="0 字节 .txt",
        finding="F-25",
    )
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, blob
    assert "静默接受" in blob, blob
    assert "回显" in blob and "绝对路径" in blob, blob


def test_r_h11_readable_400_that_echoes_a_server_path_is_still_a_fail() -> None:
    """档位对了（400 可读拒绝）**不等于**这行能绿：把服务端绝对路径端给客户端仍是产品病（评审 I-1）。

    这一条存在的另一半理由是"可达性"：泄露那一支原来只在 4xx 路径上判，而真跑里超长名拿到的是 503，
    5xx 那一支先 return —— 于是那一支在真跑里**永远走不到**，也没有任何用例走到它。
    现在 5xx 与 4xx 两支共用同一个 `_leak_note`，这一条负责 4xx 那一面，上一条负责 5xx 那一面。
    变异自证：把 `_leak_note` 改成永远返回空串 → **两条**都得红。
    """
    _seed_full_run()
    row = jh.j3b_upload_illegal_type_rejected(_client(_FakeApp(upload_reject="leaky_400")))
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, blob
    assert "回显" in blob and "绝对路径" in blob, blob
    # 配对的反面（评审 M-A：原来那句 `assert "400" in blob` 在"判定被摘掉"时同样成立，是装饰）：
    # 同样 400、同样 code!=0、message 里没有路径 —— 那一面**必须**是 PASS。
    clean = _blob(jh.j3b_upload_illegal_type_rejected(_client(_FakeApp(upload_reject="ideal"))))
    assert "回显" not in clean, clean


@pytest.mark.parametrize("fn", ("j3b_upload_zero_byte_rejected", "j3b_upload_overlong_name_rejected",
                               "j3b_upload_illegal_type_rejected"))
def test_r_h11_rows_are_blocked_without_a_project(fn: str) -> None:
    """缺前置就 BLOCKED 且不发请求（不许拿一个空 project_id 去打上传端点）。"""
    jh._RUNTIME["admin_token"] = "tok-admin"
    app = _FakeApp()
    row = getattr(jh, fn)(_client(app))
    assert row.status == jh.CHECK_BLOCKED and "j2" in row.detail, _blob(row)
    assert app.requests == [], app.urls()


def test_the_three_bad_upload_rows_are_actually_three_separate_steps(tmp_path: Path) -> None:
    """R-H11 要求"各一行判据"：三个名字都必须在声明面、期望集与产出集里，且各自发了一次上传。

    Task 5 起这一条还要看两件事：`main()` 真跑时**必须把本轮副本库带下去**（j7 的 seeding 与
    j8b 的 tamper_hook 都靠 `_RUNTIME["db"]`），否则那两步会安静地 BLOCKED，而台账仍会印一堆 PASS。
    """
    wired = jh.planned_row_names("")
    for name in ("j3b_upload_zero_byte_rejected", "j3b_upload_overlong_name_rejected",
                 "j3b_upload_illegal_type_rejected"):
        assert name in wired, wired
        assert name in jh.DECLARED_CHECKS, jh.DECLARED_CHECKS
    app = _FakeApp()
    jh._RUNTIME["admin_password"] = SENTINEL_PW
    jh._RUNTIME["admin_user_id"] = "id-admin"
    jh._RUNTIME["db"] = _scratch_with_chain(tmp_path)
    rows = jh.run_journey(_client(app))
    names = [r.name for r in rows]
    assert names == list(wired), names
    assert len(app.bad_uploads) == 3, app.bad_uploads


@pytest.mark.parametrize(
    ("name", "boom", "want"),
    (
        ("j4_mock_provenance_honest", _READ_TIMEOUT, jh.CHECK_FAIL),
        ("j4_mock_provenance_honest", _CONNECT_REFUSED, jh.CHECK_BLOCKED),
        ("j5_findings_persisted", _READ_TIMEOUT, jh.CHECK_FAIL),
        ("j5_findings_persisted", _CONNECT_REFUSED, jh.CHECK_BLOCKED),
        ("j6_self_approval_rejected", _READ_TIMEOUT, jh.CHECK_FAIL),
        ("j6b_second_approver_available", _CONNECT_REFUSED, jh.CHECK_BLOCKED),
        ("j3b_upload_illegal_type_rejected", _READ_TIMEOUT, jh.CHECK_FAIL),
        ("j3b_upload_zero_byte_rejected", _CONNECT_REFUSED, jh.CHECK_BLOCKED),
        ("j7_report_gate_two_states", _READ_TIMEOUT, jh.CHECK_FAIL),
        ("j7_report_gate_two_states", _CONNECT_REFUSED, jh.CHECK_BLOCKED),
        ("j9_error_envelopes_readable", _READ_TIMEOUT, jh.CHECK_FAIL),
        ("j9_error_envelopes_readable", _CONNECT_REFUSED, jh.CHECK_BLOCKED),
    ),
    ids=("j4 超时", "j4 连不上", "j5 超时", "j5 连不上", "j6 超时", "j6b 连不上", "j3b 超时", "j3b 连不上",
         "j7 超时", "j7 连不上", "j9 超时", "j9 连不上"),
)
def test_the_new_rows_keep_the_i4_verdict_table(name: str, boom: Exception, want: str) -> None:
    """I-4 的口径延伸到本轮新行：超时=FAIL（点名端点与已耗时）、连不上=BLOCKED，与调用次序无关。"""
    _seed_full_run()
    if name == "j9_error_envelopes_readable":
        # j9 的第一道前置就是 token（没 token 它一个请求都不发，那面另有专门用例）。
        # 这里必须让它带着 token 走到"真发请求"那一步，否则故障注入根本没被消费。
        jh._RUNTIME["admin_token"] = "tok-admin"
    c = _client(_FakeApp())
    jh.j5_findings_persisted(c)                        # 给 j6/j6b 一个对象（故障注入在下一个 app 上）
    row = _run_step(name, _FakeApp(boom=boom))
    blob = _blob(row)
    assert row.status == want, (name, blob)
    assert ("超时" in blob) == (want == jh.CHECK_FAIL), (name, blob)
    if want == jh.CHECK_FAIL:
        assert "已耗时" in blob, blob                  # spec §7：FAIL 还要点名已耗时
    assert SENTINEL_PW not in blob, blob


# ═════════════════ Task 5 剧本判据：J7 报告门禁的两态 ═════════════════


def _finding_row(**overrides: object) -> dict:
    """一条"真人路径本该产出的高危结论行"（形状抄自探针实测的 `/findings` 响应）。"""
    row: dict = {"id": _FakeApp.FID, "project_id": _FakeApp.PID, "module": "bid_review", "kind": "issue",
                 "title": _FakeApp.FINDING_TITLE, "severity": "high", "source": "rule_engine",
                 "llm_provider": "mock", "reviewed": False, "reviewed_by": None, "reviewed_at": None,
                 "created_by": "someone-else", "created_at": "2026-10-22T00:00:00", "detail": {}}
    row.update(overrides)
    return row


def _scratch_with_high_row(tmp_path: Path, *, module: str = "bid_review") -> Path:
    """副本库里放**一条未复核的高危结论行**（id 与 `_FakeApp` 列表里那条一致）。

    j7 的两态之间要真走一次 `seed_reviewed_finding`，所以库里必须有那一行 ——
    用桩替掉它就等于"验了一件没发生的事"（Task 4 的口径：seeding 的落点必须是真库）。
    """
    import sqlite3 as _sql

    db = _scratch_with_findings_table(tmp_path)
    detail = json.dumps({"issue": _FakeApp.FINDING_TITLE})
    if module == "hush_seed":
        detail = json.dumps({"issue": _FakeApp.FINDING_TITLE, "seeded_by": "HUSH Task 4"})
    con = _sql.connect(db)
    try:
        with con:
            con.execute(
                "insert into audit_findings (id, project_id, module, kind, title, severity, detail_json,"
                " source, llm_provider, reviewed, created_by) values (?,?,?,?,?,?,?,?,?,?,?)",
                (_FakeApp.FID, _FakeApp.PID, module, "issue", _FakeApp.FINDING_TITLE, "high",
                 detail, "rule_engine", "mock", 0, "id-admin"))
    finally:
        con.close()
    return db


def _scratch_with_chain_rows(tmp_path: Path, *, module: str = "bid_review") -> Path:
    """副本库里除了那条高危结论，再放**两条**留痕行（`audit_events`）。

    为什么必须两条：`make_tamper_hook` 刻意不碰链头（改 seq 最小那一行会被读成"整表被伪造过"，
    而不是"内容被动过"），只有一行时它响亮拒绝。全旅程那条 all-green 用例要走**真**篡改，
    所以库里得有可改的第二行 —— 用桩替掉篡改动作就等于验了一件没发生的事。
    """
    import sqlite3 as _sql

    db = _scratch_with_high_row(tmp_path, module=module)
    con = _sql.connect(db)
    try:
        with con:
            con.execute(
                "create table if not exists audit_events (seq integer primary key, ts varchar(32),"
                " action varchar(40), user_id varchar(36), username varchar(64), resource varchar(40),"
                " path varchar(200), method varchar(8), status_code integer, payload_json text,"
                " prev_hash varchar(64), hash varchar(64))"
            )
            for seq in (1, 2):
                con.execute(
                    "insert into audit_events (seq, ts, action, user_id, username, resource, path, method,"
                    " status_code, payload_json, prev_hash, hash) values (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (seq, f"2026-10-22T0{seq}:00:00", "finding.review", "id-admin", "admin", "data",
                     "/api/v1/findings/x/review", "POST", 200, '{"issue": "seed"}', f"h{seq - 1}", f"h{seq}"),
                )
    finally:
        con.close()
    return db


def _j7_ready(tmp_path: Path, *, module: str = "bid_review", **shapes: object) -> tuple[object, _FakeApp]:
    """j7 的前置一次注满（token + 项目 + 那条未复核的高危行 + 指向副本库的 `_RUNTIME["db"]`）。

    `finding_id` 走的是 j5 交付给下游的那个键 —— 这里直接注它，等价于"j5 已把对象交下来"。
    """
    _seed_full_run()
    jh._RUNTIME["db"] = _scratch_with_high_row(tmp_path, module=module)
    jh._RUNTIME["finding_id"] = _FakeApp.FID
    app = _FakeApp(**shapes)
    return _client(app), app


def test_f7_unreviewed_report_request_is_refused_with_a_real_status_code(tmp_path: Path) -> None:
    """F-7 的第一问（Task 5 预登记号）：**未复核**时报告必须被真状态码拦住，不许 200。

    2026-10-22 探针实测（`.superpowers/evidence/probe_t5.txt`）：`POST /api/v1/reports/from-project/{pid}`
    在本项目有 1 条未复核高危结论时回 **HTTP 409** + `{"code":"conflict","message":"存在 1 条高危
    结论未经复核，不能生成正式报告",…}` —— 这一支是**成立**的（brief 预登记的"200+success=false"
    那一族今天在报告侧没有发生，所以这里断的是"它一旦发生就必须红"）。
    复核之后同一个请求回 200 + 报告 id，下载 200 + 2986 字节的 markdown。

    两态都绿时那一行还必须说得清：拦住的是**哪一行**结论、复核之后拿到的是**什么形状**的文书。
    """
    client, app = _j7_ready(tmp_path, report_body="ideal")
    row = jh.j7_report_gate_two_states(client)
    blob = _blob(row)
    assert row.status == jh.CHECK_PASS, blob
    assert "409" in blob, blob                        # 状态一：真状态码
    assert "下载" in blob and "字节" in blob, blob      # 状态二：真拿到了文书
    assert app.report_requests == [f"/api/v1/reports/from-project/{_FakeApp.PID}"] * 2, app.report_requests
    # 门禁的对象必须是**库里那一行**（不是随便一个项目）：状态一之前先用 HTTP 读到过它
    assert any("project_id=" in u for u in app.urls()), app.urls()


def test_f7_a_refusal_wrapped_in_a_200_is_not_read_as_success(tmp_path: Path) -> None:
    """brief Step 1 预登记的那一族形状：HTTP 200 而信封 `code != 0`（"拒绝被包成接受"）。

    报告侧今天**没有**这个形状（实测 409），所以这一条是"改坏必红"的那一半：
    把 j7 的状态一判据写成"只看 status_code != 200"，服务端改成 200+code!=0 时它就会绿。
    """
    client, app = _j7_ready(tmp_path, report_state1="wrapped")
    db_bytes_before = Path(str(jh._RUNTIME["db"])).read_bytes()
    row = jh.j7_report_gate_two_states(client)
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, blob
    assert "包成接受" in blob and "未经复核" in blob, blob
    assert len(app.report_requests) == 1, "状态一已经被判成缺陷，不许再去复核并生成报告"
    assert Path(str(jh._RUNTIME["db"])).read_bytes() == db_bytes_before, "被拒的形状还顺手改了库（seeding 应在判定之后）"


def test_f7_gate_being_bypassed_is_a_named_fail(tmp_path: Path) -> None:
    """状态一拿到 200 成功信封 = 门禁为一条未复核的高危结论让开了路 → FAIL，不是 PASS。"""
    client, app = _j7_ready(tmp_path, report_state1=200)
    row = jh.j7_report_gate_two_states(client)
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, blob
    assert "门禁被绕过" in blob and "未经复核" in blob and "200" in blob, blob
    assert len(app.report_requests) == 1, app.report_requests


@pytest.mark.parametrize(
    ("mode", "needle"),
    (
        ("broken_500", "503"),
        ("html", "不是 JSON"),
        ("empty_message", "message"),
        ("leak", "绝对路径"),
        ("code_zero", "不是失败信封"),
        (404, "没被回答"),
    ),
    ids=("5xx", "回 HTML", "message 空白", "回显内部路径", "4xx 却给成功码", "404（不是拒绝出文书）"),
)
def test_f7_state_one_shares_the_rejection_verdict_table(tmp_path: Path, mode: object, needle: str) -> None:
    """追加 B-4：状态一的形状判定**复用** `_rejection_check` 那张分档表，各支各的判词。

    每条只断自己那一支的关键词（Task 4 评审 M-A/M-C 抓过两次"只断到一个词就认为判据在工作"）：
    把某一支摘掉，落到兜底那一支的判词里就没有这个词，本条立刻红。
    最后一支（404）证明的是**另一件事**：可读信封 ≠ 门禁拒了 —— 那一问没被回答时记 BLOCKED，
    既不许记 PASS（"未复核被拒"没被试过），也不许记 FAIL（产品没做错什么）。
    """
    client, app = _j7_ready(tmp_path, report_state1=mode)
    row = jh.j7_report_gate_two_states(client)
    blob = _blob(row)
    want = jh.CHECK_BLOCKED if mode == 404 else jh.CHECK_FAIL
    assert row.status == want, (mode, blob)
    assert needle in blob, (mode, blob)
    assert len(app.report_requests) == 1, (mode, app.report_requests)


@pytest.mark.parametrize(
    ("shapes", "needle"),
    (
        ({"report_state2": 409}, "已复核仍出不了报告"),
        ({"download_status": 404}, "报告下载异常"),
        ({"report_body": "no_assurance"}, "缺少溯源/依据段"),
    ),
    ids=("复核后仍被拦", "报告下不下来", "文书里没有溯源段"),
)
def test_f7_the_second_state_also_has_to_actually_produce_a_document(
        tmp_path: Path, shapes: dict, needle: str) -> None:
    """"门禁挡住了"不等于"流水线能出文书"：状态二的三种坏形状各判一次 FAIL，判词各说**自己那一支**。

    这一条存在理由是 Task 4 评审 M-A/M-C 那两次"只断到一个词就认为判据在工作"。
    needle 用的是**本剧本自己的判词**而不是响应里的通用词 —— 变异轮实测：断 `下载` 时，
    把下载那一支摘掉，响应体里"报告下载不回来"那句话会把 markers 那一支的红喂饱（MY-8 存活）；
    断自己那句"报告下载异常"之后，摘掉哪一支就红哪一支。
    """
    client, _app = _j7_ready(tmp_path, **shapes)
    row = jh.j7_report_gate_two_states(client)
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, (shapes, blob)
    assert needle in blob, (shapes, blob)


def test_f7_report_body_that_never_mentions_the_reviewed_conclusion_is_a_named_fail(tmp_path: Path) -> None:
    """F-7（N52 的**现场版**）：门禁为那一行结论拦下过文书，复核后生成的那份文书里却没有它的任何一个字。

    实测（探针 `.superpowers/evidence/probe_t5.txt`，MEASURED）：本项目有 1 条 high 结论（未复核 → 409 拦下），
    标成已复核之后 200 出报告、下载 2986 字节，正文里写的是
    `本次审计共发现 0 项问题,涉及总金额 0.00 元` 与 `未发现明显问题,建议人工复核`，
    而那条结论的标题（`连号发票疑似重复报销`）与其 id 在全文**一次都没有出现**。
    根因：`app/api/report_v2.py:410-444` 汇总的是 `evidences` + `work_papers` 两张表，
    `app/services/report_generation_service.py` 的正文不读 `audit_findings`（KNOWN_GAPS N52/N55 已登记，
    本任务把它跑成真人路径的实测）。
    文书"依据与局限"那一节确实印了 `本项目结论行(audit_findings)` 的**计数**，
    所以缺的是条目本身 —— 判词要说准这一分界，不许说成"没有溯源段"（那是 F-27 的方向）。
    """
    client, _app = _j7_ready(tmp_path, report_body="measured")
    row = jh.j7_report_gate_two_states(client)
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, blob
    assert "F-7" in blob and "N52" in blob, blob
    assert "文书里查无该结论" in blob, blob
    # 反向的牙：ideal 文书（正文里有那条结论）时，同一支判据**不许**报 F-7
    (tmp_path / "ideal").mkdir()
    good_client, _good_app = _j7_ready(tmp_path / "ideal", report_body="ideal")
    good = _blob(jh.j7_report_gate_two_states(good_client))
    assert "F-7" not in good, good


def test_f7_ledger_names_the_keyword_it_searched_for(tmp_path: Path) -> None:
    """FAIL 的判词必须把"我拿什么当指纹去文书里找"写出来，否则读者无法复核这条红。"""
    client, _app = _j7_ready(tmp_path, report_body="measured")
    blob = _blob(jh.j7_report_gate_two_states(client))
    assert _FakeApp.FINDING_TITLE in blob, blob          # 标题片段（真人看得懂的那个东西）
    assert _FakeApp.FID[:8] in blob, blob                # 以及那一行的 id（机器可查的那一个）


@pytest.mark.parametrize(
    ("module", "must_have", "must_not_have"),
    (
        ("hush_seed", "HUSH 自己种的", "真人/产品路径产出的结论行"),
        ("bid_review", "真人/产品路径产出的结论行", "HUSH 自己种的"),
    ),
    ids=("种子对象那一面", "产品对象那一面"),
)
def test_j7_origin_of_the_reviewed_object_cannot_be_swapped(
        tmp_path: Path, module: str, must_have: str, must_not_have: str) -> None:
    """追加 B-1：j7 那一行必须写明**复核的对象是 HUSH 的 fixture 还是产品产出**，两种形状不许互换。

    存在理由（Task 4 独立评审 I-C 的下游 + 控制器追加 B）：副本库里唯一那条高危结论就是 HUSH
    自己种的；如果那一行写成 `PASS 两态都对…结论来源=seeding`，读起来像"产品真能出正式文书"，
    而它真正说的只是"HUSH 给一行自己种的记录盖了个章"。
    来源**从那一行自己**读（`module` / `detail_json.seeded_by`），不读易失的 `_RUNTIME`。
    """
    client, _app = _j7_ready(tmp_path, module=module, report_body="ideal")
    blob = _blob(jh.j7_report_gate_two_states(client))
    assert must_have in blob, (module, blob)
    assert must_not_have not in blob, (module, blob)


def test_j7_the_two_origin_shapes_cannot_print_the_same_sentence(tmp_path: Path) -> None:
    """配对的两面各跑一次（"永远说是种子"与"永远说不是种子"这两把变异各咬一边）：整本文本必须不同。

    单断"各自的关键词在场"会被一句两边都含的文案喂饱；这里直接断两个 detail 字符串不相等，
    并把对方那一面的关键词列成禁忌。
    """
    for sub in ("seed", "prod"):
        (tmp_path / sub).mkdir()
    seeded = jh.j7_report_gate_two_states(
        _j7_ready(tmp_path / "seed", module="hush_seed", report_body="ideal")[0])
    product = jh.j7_report_gate_two_states(
        _j7_ready(tmp_path / "prod", module="bid_review", report_body="ideal")[0])
    assert seeded.status == jh.CHECK_PASS and product.status == jh.CHECK_PASS, (_blob(seeded), _blob(product))
    assert seeded.detail != product.detail, (seeded.detail, product.detail)
    assert "HUSH 自己种的" in seeded.detail and "HUSH 自己种的" not in product.detail
    assert "真人/产品路径产出的结论行" in product.detail
    assert "真人/产品路径产出的结论行" not in seeded.detail


@pytest.mark.parametrize(
    ("rows", "needle"),
    (
        ([], "没有未复核"),
        ([_finding_row(reviewed=True)], "已经是已复核"),
        ([_finding_row(severity="medium")], "高危"),
        ([_finding_row(id="00000000-0000-0000-0000-000000000001")], "读不到"),
    ),
    ids=("库里没行", "行已复核", "行不是高危", "那一行在列表里读不到"),
)
def test_j7_never_asks_the_gate_it_cannot_answer(tmp_path: Path, rows: list, needle: str) -> None:
    """前置不齐时 BLOCKED 并点名缺的是哪一问，**且一个报告请求都不发**（否则"两态都对"会说谎）。

    这一条与 Task 4 的 `test_f6_without_any_produced_conclusion_is_blocked_not_invented` 同族：
    门禁这一问**没被试过**时记 PASS/FAIL 都是编的。四种不齐的形状各判一次，判词各含自己的关键词。
    """
    client, app = _j7_ready(tmp_path, findings_rows=rows)
    row = jh.j7_report_gate_two_states(client)
    blob = _blob(row)
    assert row.status == jh.CHECK_BLOCKED, blob
    assert needle in blob, blob
    assert app.report_requests == [], app.report_requests


def test_j7_reports_the_vocabulary_the_gate_itself_returned(tmp_path: Path) -> None:
    """WI-5b-2：那一行谈"产品数哪些档"，用的必须是**这条 409 里读到的值**，不是抄来的快照。

    注入一份与快照不同的集合（模拟产品换了词表）：判词里出现的只能是注入的那一份，
    并且必须同时说出"这是就地读的"与"候补表与它不一致"这件事。
    变异自证：把 `vocabulary_line` 换回 `list(FALLBACK_HIGH_SEVERITY_TOKENS)` → 这一条红；
    把漂移那句 hint 摘掉 → 下面 `词表漂移` 那一行红。
    """
    injected = ["critical", "紧急"]
    client, _app = _j7_ready(tmp_path, report_409_severities=injected)
    row = jh.j7_report_gate_two_states(client)
    blob = _blob(row)
    for token in injected:
        assert token in blob, (injected, blob)
    assert "就地读" in blob, blob
    assert "词表漂移" in blob, blob          # 产品自报的集合不含这一行的 severity ⇒ 不许静默通过
    assert str(list(jh.FALLBACK_HIGH_SEVERITY_TOKENS)) not in blob, blob   # 快照不许冒充本轮读数
    # 档位本轮一字未动（改档=动判定，明令禁止）：这条仍然是 PASS
    assert row.status == jh.CHECK_PASS, blob


def test_j7_names_the_missing_vocabulary_field_instead_of_inventing_one(tmp_path: Path) -> None:
    """409 的 body 没带那个键时，BLOCKED/PASS 的措辞只能说"没读到"，不许端出一份词表。

    这一条钉的是 WI-5b-2 的另一半：把"读不到"写成"产品不数任何档"、或顺手拿候补表填空，
    都是**没读过的自称**。变异自证：删掉 `counted is None` 那一支（回到无条件打印 list(counted)）
    或把候补表塞进那句话 → 这一条红。
    """
    client, _app = _j7_ready(tmp_path, report_409_severities="absent")
    row = jh.j7_report_gate_two_states(client)
    blob = _blob(row)
    assert row.status == jh.CHECK_PASS, blob                 # 两态本身仍然成立，不许因为读不到词表就改档
    assert "没读到" in blob and "counted_severity_values" in blob, blob
    assert "就地读" not in blob, blob                          # 没有读数就不许说"就地读到了"
    assert str(list(jh.FALLBACK_HIGH_SEVERITY_TOKENS)) not in blob, blob   # 也不许拿快照冒充


def test_j7_guard_does_not_claim_a_product_reading_it_never_took(tmp_path: Path) -> None:
    """前置守卫那句（还没发报告请求）不许再写"产品自己在 409 里报的集合"——那时根本没有 409。

    这正是快照能长期漂移而没人报警的原因（评审 M7）：判词把一份抄来的表说成产品的读数。
    现在它必须自称**候补表**，并明说这一步还没有产品的读数。
    变异自证：把那句改回"产品自己在 409 里报的集合=" → 这一条红（排他面）。
    """
    client, app = _j7_ready(tmp_path, findings_rows=[_finding_row(severity="medium")])
    row = jh.j7_report_gate_two_states(client)
    blob = _blob(row)
    assert row.status == jh.CHECK_BLOCKED, blob
    assert "候补" in blob, blob
    assert "高危" in blob, blob                                # 原来那条判据的关键词仍然在（没放宽）
    assert "产品自己在 409 里报的集合" not in blob, blob
    assert app.report_requests == [], app.report_requests      # 这一支仍然一个报告请求都不发


def test_j7_the_f7_row_also_carries_the_measured_vocabulary(tmp_path: Path) -> None:
    """真跑今天走的是 F-7 那一支（FAIL）—— 词表读数不许只在 PASS 那一支里出现（WI-5b-2）。

    本轮真旅程的 j7 行就是这条形状（`.superpowers/evidence/t6_wi5b2_journey.txt` 里那一行 FAIL），
    所以"改了判词但真跑里看不见"这种只能在这一支上验：注入一份产品自报的集合，
    F-7 那一行的 hint 里必须原样带着它。
    变异自证 V6：把 F-7 的 hints 退回不带 `vocab_hints` 的那一份 → 这一条红。
    """
    injected = ["critical", "紧急"]
    client, _app = _j7_ready(tmp_path, report_body="measured", report_409_severities=injected)
    row = jh.j7_report_gate_two_states(client)
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, blob          # 档位是 F-7 自己的，本轮没动它
    assert "F-7" in blob and "就地读" in blob, blob
    for token in injected:
        assert token in blob, (injected, blob)


@pytest.mark.parametrize("missing", ("token", "project", "finding"))
def test_j7_blocked_without_its_preconditions_and_sends_nothing(missing: str) -> None:
    """缺 token / 缺 project_id / 没有可复核对象 → BLOCKED 且**一个请求都不发**。"""
    app = _FakeApp()
    client = _client(app)
    if missing == "token":
        pass                                    # _isolated_runtime 已清空 _RUNTIME
    elif missing == "project":
        jh._RUNTIME["admin_token"] = "tok-admin"
    else:
        jh._RUNTIME["admin_token"] = "tok-admin"
        jh._RUNTIME["project_id"] = _FakeApp.PID
    row = jh.j7_report_gate_two_states(client)
    assert row.status == jh.CHECK_BLOCKED, _blob(row)
    assert "F-7" not in _blob(row), "前置缺失不许写成产品缺陷"
    assert app.requests == [], app.urls()


# ═════════════════ Task 5 WI-2 判据：J8/J8b 接线 + 真 tamper_hook ═════════════════


def _scratch_with_chain(tmp_path: Path, *, rows: int = 3, module: str = "bid_review") -> Path:
    """副本库：一条未复核的高危结论（j7 吃）+ `rows` 行留痕（j8b 的篡改靶）。

    `audit_events` 的列按 `app/infrastructure/audit_models.py:165-182` 实测；`hash`/`prev_hash`
    放的是**假值** —— 常驻用例只验"剧本改的是哪一行、改完之后第二次校验必须被点名"，
    真链的算术由 `chain_selftest` 那一族与 `scripts/verify_audit_chain.py` 各自守着。
    """
    import sqlite3 as _sql

    Path(tmp_path).mkdir(parents=True, exist_ok=True)
    db = _scratch_with_high_row(tmp_path, module=module)
    con = _sql.connect(db)
    try:
        with con:
            con.execute(
                "create table audit_events (seq integer primary key, ts datetime, action varchar(60),"
                " user_id varchar(36), username varchar(100), resource varchar(200), path varchar(300),"
                " method varchar(10), status_code integer, payload_json text, prev_hash varchar(64),"
                " hash varchar(64))")
            for seq in range(1, rows + 1):
                con.execute("insert into audit_events (seq, action, payload_json, prev_hash, hash)"
                            " values (?,?,?,?,?)",
                            (seq, "login", f'{{"entry_id": "e-{seq}"}}', f"h{seq - 1}", f"h{seq}"))
    finally:
        con.close()
    return db


def _event_payloads(db: Path) -> list[tuple[int, str]]:
    import sqlite3 as _sql

    con = _sql.connect(db)
    try:
        return list(con.execute("select seq, payload_json from audit_events order by seq"))
    finally:
        con.close()


def test_the_chain_rows_are_wired_and_come_from_chain_selftest(tmp_path: Path) -> None:
    """接线（不许重写）：链那一步要在 `JOURNEY_STEPS` 里、必须产 j8 + j8b 两行、两行都进期望集。

    `chain_selftest` 是 Task 4 交付的（控制器追加 A-1：本任务只许接线），所以这一步断的是**接线面**：
    步骤名、两张表同源、期望集与产出集对得上，以及"篡改之后重算被点名"那一行在真 tamper_hook
    下确实产出了（`verify_calls == 2` 才等于"两态都被真问过"）。
    """
    step_names = {name for name, _fn in jh.JOURNEY_STEPS}
    assert "j8_chain_continuous" in step_names, step_names
    assert jh.row_names_for("j8_chain_continuous") == (
        "j8_chain_continuous", "j8b_chain_tamper_is_detected"), jh.STEP_ROW_NAMES
    expected = jh.planned_names(own_service=True, only=jh.expectation_input("", serve_only=False))
    for row in ("j8_chain_continuous", "j8b_chain_tamper_is_detected"):
        assert row in jh.DECLARED_CHECKS and row in expected, (row, expected)
    jh._RUNTIME["admin_password"] = SENTINEL_PW
    jh._RUNTIME["db"] = _scratch_with_chain(tmp_path)
    app = _FakeApp()
    rows = jh.run_journey(_client(app))
    by_name = {r.name: r for r in rows}
    assert [r.name for r in rows] == list(jh.planned_row_names("")), [r.name for r in rows]
    assert by_name["j8_chain_continuous"].status == jh.CHECK_PASS, _blob(by_name["j8_chain_continuous"])
    assert by_name["j8b_chain_tamper_is_detected"].status == jh.CHECK_PASS, _blob(
        by_name["j8b_chain_tamper_is_detected"])
    assert app.verify_calls == 2, app.verify_calls          # 篡改前一次、篡改后一次，缺一个就是没真问
    broken = [seq for seq, payload in _event_payloads(Path(str(jh._RUNTIME["db"]))) if "hush_tamper" in payload]
    assert broken == [2], f"篡改的必须是中间那一行（seq=2），实得 {broken}"


def test_the_only_filter_accepts_a_row_name_and_selects_the_whole_chain_step() -> None:
    """`--only j8b_chain_tamper_is_detected` 选中的是**产出它的那一步**（拆开跑没有意义）。"""
    assert jh.planned_steps("j8b_chain_tamper_is_detected") == ("j8_chain_continuous",)
    assert jh.planned_row_names("j8b_chain_tamper_is_detected") == (
        "j8_chain_continuous", "j8b_chain_tamper_is_detected")


def test_j8b_is_blocked_when_there_is_no_scratch_db_of_our_own() -> None:
    """`--base-url`（连别人起的服务）那一支：没有本轮副本库 → **不去改别人的库**，j8b 记 BLOCKED。

    `chain_selftest(tamper_hook=None)` 只产一行是 **Task 4 的形状**（"没验的事不产一行绿的"），
    接线层必须把缺的那一行补成 BLOCKED 并说清成因，否则台账会以"没跑到"点名 —— 那是执行器病。
    """
    jh._RUNTIME["admin_token"] = "tok-admin"
    app = _FakeApp()
    bare = jh.chain_selftest(_client(app), tamper_hook=None)
    assert [r.name for r in bare] == ["j8_chain_continuous"], bare   # Task 4 的形状不许被我改坏
    # 计数器各用各的：同一个 app 上跑两次调用，`verify_calls == 1` 断的就不是"接线层只问了一次"
    app2 = _FakeApp()
    wired = jh.j8_chain_selftest(_client(app2))
    by_name = {r.name: r for r in wired}
    assert set(by_name) == {"j8_chain_continuous", "j8b_chain_tamper_is_detected"}, by_name
    assert by_name["j8b_chain_tamper_is_detected"].status == jh.CHECK_BLOCKED, _blob(
        by_name["j8b_chain_tamper_is_detected"])
    assert "副本库" in _blob(by_name["j8b_chain_tamper_is_detected"])
    assert app2.verify_calls == 1, f"没有可篡改的库却校验了 {app2.verify_calls} 次"


def test_tamper_hook_refuses_when_the_runtime_db_becomes_the_original(
        tmp_path: Path, monkeypatch) -> None:
    """追加 B-2 的那颗牙：`_RUNTIME["db"]` 是在**动手那一刻**验的，不是造钩子时验过一次就算。

    形状：先用一份合法副本库造出 hook，然后把 `_RUNTIME["db"]` 换成"原件库"，再调用它。
    它必须拒做，并且**一个字节都不许动那个库**。
    "原件库"用的是本用例自己 tmp_path 里的合成靶（Task 1 评审 I-6 的口径：不许为了看它红而写真
    `data/audit.db`）；`hush_server.DEV_DB` 由 monkeypatch 换、跑完自动复位。
    摘掉 hook 里的 `_assert_scratch_db`、或把它挪到"造 hook 时验一次"，这两把变异都在这一条上红。
    """
    import sqlite3 as _sql

    good = _scratch_with_chain(tmp_path / "good")
    jh._RUNTIME["db"] = good
    hook = jh.make_tamper_hook()

    fake_original = tmp_path / "synth-data" / "audit.db"
    fake_original.parent.mkdir()
    con = _sql.connect(fake_original)
    try:
        with con:
            con.execute("create table audit_events (seq integer primary key, payload_json text,"
                        " prev_hash text, hash text)")
            con.execute("insert into audit_events values (1, '{}', 'a', 'b')")
    finally:
        con.close()
    before = fake_original.read_bytes()
    monkeypatch.setattr(jh.hush_server, "DEV_DB", fake_original)
    jh._RUNTIME["db"] = fake_original
    with pytest.raises(jh.SeedRefusalError) as excinfo:
        hook()
    assert "就是原件库" in str(excinfo.value), excinfo.value
    assert fake_original.read_bytes() == before, "拒了却还是改了原件库的字节"
    assert _event_payloads(good) == [(seq, f'{{"entry_id": "e-{seq}"}}') for seq in (1, 2, 3)], \
        "被拒的篡改却顺手动了上一轮的副本库"


def test_tamper_hook_refuses_a_target_inside_the_data_dir(tmp_path: Path, monkeypatch) -> None:
    """同一道栅栏的第二条：落在 `data/` 里的任何目标都拒（与 seeding 用的是**同一个函数**）。

    判词必须点出是**哪一道**栅栏拦的（Task 4 变异 MY-4 的教训：两道栅栏重叠时只断"拦下了"是空真）。
    """
    fake_data = tmp_path / "data"
    fake_data.mkdir()
    monkeypatch.setattr(jh.hush_server, "DEV_DB", fake_data / "audit.db")
    target = fake_data / "not-a-copy.db"
    target.write_bytes(b"")                                 # 栅栏第三条要求"必须存在"，先造好它
    jh._RUNTIME["db"] = target
    before = target.read_bytes()
    with pytest.raises(jh.SeedRefusalError) as excinfo:
        jh.make_tamper_hook()()
    assert "落在" in str(excinfo.value), excinfo.value
    assert "就是原件库" not in str(excinfo.value), "这一条要由 data/ 那一道栅栏拦下，不是原件库那一道"
    assert target.read_bytes() == before, "拒了却还是写了 data/ 之下的文件"


def test_tamper_hook_refuses_a_missing_db_and_never_creates_one(tmp_path: Path) -> None:
    """栅栏第三条：不存在的路径会被 sqlite **顺手造成一个空库** —— tamper 也必须先拒再连。"""
    missing = tmp_path / "never-created.db"
    jh._RUNTIME["db"] = missing
    with pytest.raises(jh.SeedRefusalError) as excinfo:
        jh.make_tamper_hook()()
    assert "不存在" in str(excinfo.value), excinfo.value
    assert not missing.exists(), "栅栏没拦住：一个空库被 sqlite 顺手造出来了"


def test_tamper_hook_refuses_when_no_round_db_is_registered() -> None:
    """`_RUNTIME["db"]` 空着（boot 没成 / 连别人的服务）时，hook 自己也要响亮拒绝。"""
    jh._RUNTIME.pop("db", None)
    with pytest.raises(jh.SeedRefusalError) as excinfo:
        jh.make_tamper_hook()()
    assert "没有自起的副本库" in str(excinfo.value), excinfo.value


def test_tamper_hook_names_the_row_it_broke_and_leaves_the_neighbours(tmp_path: Path) -> None:
    """钩子不是装饰：它必须**真改一行**（并说清是哪一行），其余行的 payload 一个字节都不许动。

    为什么只改中间那一行：改首行会同时挪掉 `prev_hash` 的起点，只有 1 行时改的就是链头 ——
    探针实测 seq=2 → `broken_at=2 / reason=hash_mismatch`，那才是"哈希覆盖到了内容"。
    """
    db = _scratch_with_chain(tmp_path, rows=4)
    jh._RUNTIME["db"] = db
    before = _event_payloads(db)
    note = jh.make_tamper_hook()()
    after = dict(_event_payloads(db))
    assert "seq=2" in note, note
    assert [seq for seq, _ in _event_payloads(db)] == [1, 2, 3, 4], "篡改不该增删行"
    changed = [seq for seq in after if after[seq] != dict(before)[seq]]
    assert changed == [2], (changed, after)
    assert "hush_tamper" in after[2], after[2]


@pytest.mark.parametrize("rows", (0, 1))
def test_tamper_hook_refuses_a_chain_with_nothing_to_break(tmp_path: Path, rows: int) -> None:
    """库里 0 行 / 只有 1 行时不许"顺手 UPDATE 一行"糊过去：这一问没东西可篡改 → 响亮拒。

    0 行时 j8 那一行本来就会 FAIL（"轨迹表是空的"），j8b 再编一个"篡改被点名"就是**第二条谎**；
    1 行时改的就是链头，`verify_chain` 会把它读成"整表被伪造过"（chain_head_not_first），
    而不是"内容被动过" —— 两者都不许冒充 spec §5 J8 右半句的证据。
    """
    import sqlite3 as _sql

    db = _scratch_with_chain(tmp_path, rows=max(rows, 1))
    if rows == 0:
        con = _sql.connect(db)
        try:
            with con:
                con.execute("delete from audit_events")
        finally:
            con.close()
    jh._RUNTIME["db"] = db
    with pytest.raises(jh.SeedRefusalError) as excinfo:
        jh.make_tamper_hook()()
    needle = "没有可篡改" if rows == 0 else "只有 1 行"
    assert needle in str(excinfo.value), (rows, excinfo.value)


def _closed(con: object) -> bool:
    """连接是否已经关掉 —— 关掉之后再 execute 抛 `ProgrammingError`，这是唯一确定的问法。"""
    import sqlite3 as _sql

    try:
        con.execute("select 1")      # type: ignore[union-attr]
    except _sql.ProgrammingError:
        return True
    except Exception:                # 文件被删等别的错：也算"没在用这条连接"
        return True
    return False


def test_the_copy_db_helpers_close_every_connection_they_open(monkeypatch, tmp_path: Path) -> None:
    """seeding 与 tamper 这两个助手必须**关掉自己开的每一个连接**。

    症状（控制器实测，Task 5 之后连续 3/3 次真跑）：`teardown_scratch_removed` FAIL，
    残留清单正是 `hush-audit.db`（外加 `-wal`/`-shm`），15s 重试窗口耗尽也删不掉 ——
    握着句柄的不是别人、不是那 6 个存量 uvicorn，**是 HUSH 这个进程自己**。
    根因是写法：`with sqlite3.connect(...)` 只管提交事务，**不关连接**；两处都是这么写的。

    这条判据断的是"开过的连接都关了"，不是"那个目录当时删得掉"：
    后者在满载的同一进程里会因为删除慢而误报（控制器一开始就是这么写的，被自己推回去），
    而前者是确定的 —— 也不依赖 Windows 何时释放文件句柄。
    变异自证：把 `seed_reviewed_finding` 或 tamper hook 里的 `con.close()` 摘掉 → 这一条红。
    """
    import sqlite3 as _sql

    opened: list[object] = []
    real_connect = _sql.connect

    def spy(*args: object, **kwargs: object) -> object:
        con = real_connect(*args, **kwargs)       # type: ignore[arg-type]
        opened.append(con)
        return con

    monkeypatch.setattr(jh.sqlite3, "connect", spy)
    _seed_full_run()
    db = _scratch_with_chain_rows(tmp_path)
    opened.clear()          # 夹具自己开的连接不算（本文件那三个 helper 也这么写，别把它们算进产品账）
    jh._RUNTIME["db"] = str(db)
    fid, _note = jh.seed_selfauthored_finding(db, project_id="p-1", created_by="u-1")
    jh.seed_reviewed_finding(db, fid)
    jh.make_tamper_hook()()
    assert opened, "一个连接都没开 —— 这条判据什么都没看到"
    still_open = [i for i, con in enumerate(opened) if not _closed(con)]
    assert not still_open, (f"{len(still_open)}/{len(opened)} 个连接没关："
                            "HUSH 会握着自己要删的那个副本库，teardown 因此必然 FAIL")


#: WI-5b-3 的两条**独立**判据。为什么不复用上面那条：它按设计只数**产品侧助手**（`jh.sqlite3.connect`）
#: 开过的连接，并在数之前 `opened.clear()` 把夹具开的清掉 —— 把夹具并入那个计数会改掉那条判据
#: 证明的事（"seeding 与 tamper 这两个助手"），所以这里另立两条，各自写清证到什么、证不到什么。
def _unclosed_connect_with_lines(text: str) -> list[int]:
    """本文件里 `with <任何东西>.connect(` 的**语句**行号（按 AST，不看别名，也不被文案骗）。

    上一版这里是一个拼出来的**字符串**判据（`"with " + "_sql" + ".connect("`），
    独立复审 R1 M-6 抓的是它的两件事：① 它只认 `_sql` 这一个别名拼法，将来谁写
    `import sqlite3` 后用 `with sqlite3.connect(...)` 就从它眼皮底下溜过去，而它的 docstring
    声称覆盖"本文件每一处"；② 本文件里 `with sqlite3.connect(` 这个**形状**在文案里出现 3 次
    （解释旧病的那几句），所以简单把字符串换成宽式正则会让判据对着散文判红。
    AST 一次解决这两头：它只看语句，别名无所谓，也不会被 docstring 骗。
    边界（照旧要说）：`con = sqlite3.connect(...)` 后面 manually close 那种**不带 with** 的写法
    不在这一条的视野里 —— 那条由下面那条 spy 判据管"关没关"。
    """
    import ast

    hits: list[int] = []
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.With):
            for item in node.items:
                ce = item.context_expr
                if isinstance(ce, ast.Call) and isinstance(ce.func, ast.Attribute) and ce.func.attr == "connect":
                    hits.append(node.lineno)
    return hits


def test_the_findings_file_no_longer_writes_the_unclosed_connect_pattern() -> None:
    """**写法**那一面（WI-5b-3，第 7 处到第 1 处都算）：本文件里不许再出现那种"带 connect 的 with"。

    证到的事：本文件**每一处** `with …connect(` 语句（含用例体内联的那几处，它们没法被当助手调用）
    都不再用那条"只提交不关"的写法 —— 按 AST 扫，别名换什么都照样抓。
    **证不到的事**：某处真的把连接关了（那是下面那条的事）；也不证 Windows 何时释放句柄；
    不带 `with` 的 `connect()` 也不在这里（见谓词 docstring 的边界）。
    变异自证 X2：把旧写法（**任一**别名拼法）重新种回本文件 → 这一条红；
    现量演示：`with sqlite3.connect(...)` 与 `with _sql.connect(...)` 两段注码 → 命中 [2, 4]，
    而"文案里提到 `with sqlite3.connect(`" → 命中 []（散文不误伤）。
    """
    text = Path(__file__).resolve().read_text(encoding="utf-8")
    hits = _unclosed_connect_with_lines(text)
    assert not hits, (
        f"本文件第 {hits} 行又是 `with ….connect(` —— 那种写法只管提交事务**不关连接**；"
        "Task 5 就是它让 HUSH 握着自己要删的副本库、teardown_scratch_removed 连红 4 次")
    assert text.count("con.close()") >= 7, text.count("con.close()")   # 反面自证：显式关连接确实在写


def test_the_journey_findings_fixtures_close_every_connection_they_open(monkeypatch, tmp_path: Path) -> None:
    """**闭环**那一面（WI-5b-3）：本文件那几个"造副本库"的夹具助手开过的连接必须都关掉。

    与上面那条的分工：这条用 spy 真数连接、真问"关没关"（`_closed` 的问法 = 关掉再 execute 抛
    `ProgrammingError`），但它只能覆盖**能被调用的夹具助手**；用例体内联那几处不在这里
    （它们由"写法"那条守着）。它同样**不证**删除一定成功、也不证别人不握我们的库。

    变异自证 X1：把 `_event_payloads` 的 `con.close()` 摘掉 → 这一条红。
    """
    import sqlite3 as _sql

    opened: list[object] = []
    real_connect = _sql.connect

    def spy(*args: object, **kwargs: object) -> object:
        con = real_connect(*args, **kwargs)       # type: ignore[arg-type]
        opened.append(con)
        return con

    for sub in ("findings", "high", "chain", "chain_rows", "payloads"):
        (tmp_path / sub).mkdir()
    monkeypatch.setattr(_sql, "connect", spy)     # 本文件那些助手内部 `import sqlite3 as _sql` 拿到的就是这张表
    try:
        _scratch_with_findings_table(tmp_path / "findings")
        _scratch_with_high_row(tmp_path / "high")
        db_chain = _scratch_with_chain(tmp_path / "chain", rows=2)
        db_rows = _scratch_with_chain_rows(tmp_path / "chain_rows")
        # `_event_payloads` 读的是 `audit_events`，只有链那两份库里有这张表
        for db in (db_chain, db_rows):
            _event_payloads(db)
    finally:
        monkeypatch.undo()
    assert opened, "一个连接都没开 —— 这条判据什么都没看到"
    still_open = [i for i, con in enumerate(opened) if not _closed(con)]
    assert not still_open, (f"{len(still_open)}/{len(opened)} 个夹具连接没关 —— 与 Task 5 那次"
                            "HUSH 握着自己要删的副本库是同一种写法病")


def test_j8_and_j8b_keep_the_i4_verdict_table(tmp_path: Path) -> None:
    """I-4 的口径延伸到接线的链那一步：第一次校验连不上 = BLOCKED，太慢 = FAIL。"""
    jh._RUNTIME["admin_token"] = "tok-admin"
    jh._RUNTIME["db"] = _scratch_with_chain(tmp_path)
    rows = jh.j8_chain_selftest(_client(_FakeApp(boom=_CONNECT_REFUSED)))
    assert [r.status for r in rows] == [jh.CHECK_BLOCKED, jh.CHECK_BLOCKED], [r.detail for r in rows]
    rows = jh.j8_chain_selftest(_client(_FakeApp(boom=_READ_TIMEOUT)))
    assert rows[0].status == jh.CHECK_FAIL and "超时" in rows[0].detail, rows[0].detail


# ═════════════════ Task 5 修复轮 WI-1（评审 C-1）：J9 的常驻判据 ═════════════════
#
# 评审抓到的那件事必须写在这儿，免得下一个读者以为它一直在：`_j9_error_envelopes_readable`
# 的 docstring 之前指着 `test_j9_shares_the_rejection_verdict_table` 说"各支各红一次"，
# 而**全仓没有那条用例**；它又写"常驻判据把'恰好一次请求没有该头'钉住了"，而
# `_FakeApp.error_requests` 记录了一整天、从没被断过。整族判据是这次补的，不是本来就有的。

J9_LABELS = ("no-token", "bad-token", "garbage-pagination", "unknown-id", "empty-name", "oversize-name")


def _j9_ready(**shapes: object) -> tuple[object, _FakeApp]:
    """j9 的前置 = j1/j2 已经把 token 交下来（它自己不登录）。没有 token 那一面是另一条用例。"""
    _seed_full_run()
    jh._RUNTIME["admin_token"] = "tok-admin"
    app = _FakeApp(**shapes)
    return _client(app), app


def test_j9_asks_every_case_once_and_passes_on_the_measured_envelopes() -> None:
    """今天真跑的那一行绿（`cli_t5_close3.txt`：6 类全给了真状态码）必须有一条常驻形状兜着。

    断的是**六类都问了、各问一次**，不是"某一行的状态是 PASS"—— 后者用一个空转的实现也能满足。
    """
    client, app = _j9_ready()
    row = jh.j9_error_envelopes_readable(client)
    blob = _blob(row)
    assert row.status == jh.CHECK_PASS, blob
    assert sorted(app.error_requests) == sorted(J9_LABELS), app.error_requests
    assert len(app.error_requests) == len(set(app.error_requests)) == 6, app.error_requests


def test_j9_the_no_token_case_really_carries_no_authorization_header() -> None:
    """判据必须抓**真发出去的请求头**：docstring 承诺"带着 token 测无鉴权是自欺"，
    而这句话在补上这一条之前只是承诺（`app.error_requests` 从没被读过）。
    """
    client, app = _j9_ready()
    row = jh.j9_error_envelopes_readable(client)
    assert row.status == jh.CHECK_PASS, _blob(row)
    anonymous = [r for r in app.requests if "Authorization" not in r.headers]
    assert len(anonymous) == 1, [f"{r.method} {r.url.path} headers={sorted(r.headers)}" for r in anonymous]
    # 那唯一一次无鉴权的请求必须正是 no-token 那一类（GET /projects/），不是"顺手少带了一个头"
    assert (anonymous[0].method, anonymous[0].url.path) == ("GET", "/api/v1/projects/")
    assert app.error_requests[0] == "no-token", app.error_requests


@pytest.mark.parametrize(
    ("shape", "own_branch", "absent_branches"),
    (
        ("broken_500", "把一次输入错误打成", ("拒绝响应不是 JSON", "回的不是失败信封", "没有 message 文本")),
        ("html", "拒绝响应不是 JSON", ("把一次输入错误打成", "回的不是失败信封")),
        ("empty_message", "没有 message 文本", ("拒绝响应不是 JSON", "把一次输入错误打成")),
        ("code_zero", "回的不是失败信封", ("没有 message 文本", "拒绝响应不是 JSON")),
        ("leak", "回显了服务端绝对路径", ("拒绝响应不是 JSON", "把一次输入错误打成")),
        ("wrapped", "拒绝被**包成接受**", ("坏输入被**静默接受**", "回的不是失败信封")),
    ),
    ids=("5xx 打成不可用", "HTML 错误页", "message 空白", "4xx 却 code=0", "回显内部路径", "拒绝包成接受"),
)
def test_j9_each_bad_reply_reddens_its_own_branch_and_only_that_branch(
    shape: str, own_branch: str, absent_branches: tuple[str, ...]
) -> None:
    """B-4 那张共用分档表在 j9 这一侧**各支单独可摘、单独会红**（评审 C-1 补的第二颗钉子）。

    `absent_branches` 是这条用例的排他面：只断"红了一次"抓不到"六支其实挤在同一句话里"，
    于是摘掉 `empty_message` 那一支也可能被别的支顺手满足（本项目已经吃过一次
    "拦下了被两个重叠栅栏里随便哪一个满足"的教训）。
    """
    client, app = _j9_ready(error_shape=shape)
    row = jh.j9_error_envelopes_readable(client)
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, (shape, blob)
    assert own_branch in blob, (shape, blob)
    for other in absent_branches:
        assert other not in blob, (shape, other, blob)
    assert sorted(app.error_requests) == sorted(J9_LABELS), app.error_requests


def test_j9_is_blocked_and_sends_nothing_without_the_j1_token() -> None:
    """没有 token 时**四类问不出来** → 整行 BLOCKED 且一个请求都不发。

    这一条同时也是"绿得有意义"的另一半：拿 401 去冒充"422 有没有可读信封"就是说谎，
    而说谎的形状是"发出去、读到 401、判成 PASS"。所以这里必须断 `app.requests == []`。
    """
    _seed_full_run()                                  # 项目有、token 没有
    jh._RUNTIME.pop("admin_token", None)
    app = _FakeApp()
    row = jh.j9_error_envelopes_readable(_client(app))
    blob = _blob(row)
    assert row.status == jh.CHECK_BLOCKED, blob
    assert app.requests == [], [f"{r.method} {r.url}" for r in app.requests]
    assert "没拿到 token" in blob, blob
    assert "F-" not in blob, blob                     # 前置缺失不许顺手报成产品缺陷


def test_j9_the_auth_case_answered_with_404_is_named_as_wrong_attribution() -> None:
    """鉴权失败被答成"不存在"（404）时，那一支必须单独点名归因错误 —— 它是档位表**之外**的一支。

    表外那一支最容易成为"写了但从没红过"的装饰，所以这里当场把 no-token 的响应换成 404
    （只换这一个实例的表，不改类属性，`finally` 里不需要还原全局）。
    """
    client, app = _j9_ready(error_shape="auth_404")
    row = jh.j9_error_envelopes_readable(client)
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, blob
    assert "拿到 404 而不是 401/403" in blob, blob
    assert "归因" in blob, blob
    # 两支鉴权形状都该被点名（no-token 与 bad-token 都在 `_AUTH_LABELS` 里），
    # 而且六类仍然各问了一次 —— 这个开关从此不再是"定义了从没被赋值"的死值
    assert blob.count("拿到 404 而不是 401/403") == 2, blob
    assert sorted(app.error_requests) == sorted(J9_LABELS), app.error_requests


def test_j9_leak_detection_comes_from_the_shared_helper_not_its_own_copy() -> None:
    """B-4 的结构性证据：j9 没有另写一张表 —— 把共用表里那颗牙摘掉，j9 也跟着失能。

    两面都断才算数：
      * 未摘时 `leak` 形状必红（上一条用例已经红过一次）；
      * 摘掉 `_leak_note`（`_rejection_verdict` 内部按模块名解析它）之后，同一个形状**变成 PASS** ——
        这证明 j9 的红来自那张共用表，而不是来自它自己抄的一份判定。
        反过来，若 j9 里另藏一份路径判定，摘掉共用那颗牙它仍会红，这条用例就红。
    """
    client, _app = _j9_ready(error_shape="leak")
    assert jh.j9_error_envelopes_readable(client).status == jh.CHECK_FAIL

    original = jh._leak_note
    jh._leak_note = lambda text: ""                   # type: ignore[assignment]
    try:
        row = jh.j9_error_envelopes_readable(_client(_FakeApp(error_shape="leak")))
        assert row.status == jh.CHECK_PASS, _blob(row)
    finally:
        jh._leak_note = original                      # type: ignore[assignment]


def test_f7_a_title_without_any_cjk_run_cannot_make_the_branch_unreachable(tmp_path: Path) -> None:
    """I-1（评审抓到、控制器核过成立）：标题里没有 ≥4 字连续汉字时，F-7 那一支**不许**永不触发。

    修复前的形状：`if keyword not in body and fid not in body:` —— 空串恒"在"任何字符串里，
    `_title_fingerprint("Invoice duplication 0001")` 返回 `""` → `"" not in body` 是 False →
    `and` 短路 → 文书一个字都没写也照样 PASS。而 `_title_fingerprint` 自己的 docstring 写的是
    "取不到汉字连续串时返回空串，调用方**只**按 id 判" —— 话对，码没做到（本项目第三次同款雷）。

    真人路径上这个形状不罕见：标题是英文、是编号、或只有三个汉字，都会落进空串那一支。
    """
    client, app = _j7_ready(tmp_path, report_body="measured")
    app.FINDING_TITLE = "Invoice duplication 0001"       # 一个汉字都没有
    row = jh.j7_report_gate_two_states(client)
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, blob
    assert "F-7" in blob, blob
    assert _FakeApp.FID[:8] in blob, blob                # 判词要点名它实际拿去查的那个东西
    assert "查无该结论" in blob, blob


def test_f7_a_document_that_quotes_an_ascii_title_is_not_read_as_a_missing_finding(tmp_path: Path) -> None:
    """I-1 的反面（这一半才是"不许发明缺陷"）：正文里**有**那条英文标题时不许报 F-7。

    只按 id 判的修法会在这条上造出一条假的产品病 —— 文书通常引标题而不引 id。
    两条用例是一对：一条堵"永不触发"，一条堵"触发得太狠"。
    """
    client, app = _j7_ready(tmp_path, report_body="ideal")
    app.FINDING_TITLE = "Invoice duplication 0001"
    row = jh.j7_report_gate_two_states(client)
    blob = _blob(row)
    assert row.status == jh.CHECK_PASS, blob
    assert "F-7" not in blob, blob


def test_f7_the_short_three_character_title_also_falls_back_to_the_whole_title(tmp_path: Path) -> None:
    """短标题（不足 4 字连续汉字）走的是同一条退路：整条标题当指纹，而不是空串。"""
    client, app = _j7_ready(tmp_path, report_body="measured")
    app.FINDING_TITLE = "重复报"                          # 3 个汉字，`{4,}` 取不到
    row = jh.j7_report_gate_two_states(client)
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL and "F-7" in blob, blob
    assert "重复报" in blob, blob                         # 判词里印的是它真正查过的那串字


def test_f7_a_document_that_retypes_the_title_is_not_read_as_missing(tmp_path: Path) -> None:
    """标题带顿号时按**最长连续汉字串**去查，"写了但换了标点"不许被读成"没写"。

    这一条是给 `_title_fingerprint` 的那句理由（"整串比对会把'写了但换个括号'当成没写"）配的钉子：
    在它之前，全仓没有任何用例能区分"取最长汉字串"与"用整条标题"两种实现 —— 那句话只是理由，
    不是证据。把 `keyword or title` 换成 `title or keyword`，这一条必红（变异台账 M9）。
    """
    client, app = _j7_ready(tmp_path, report_body="rewritten")
    app.FINDING_TITLE = "连号发票、疑似重复报销"
    row = jh.j7_report_gate_two_states(client)
    blob = _blob(row)
    assert row.status == jh.CHECK_PASS, blob
    assert "F-7" not in blob, blob


# ═════════ Task 5 修复轮 WI-3（评审 I-2 + M5）：j8b 的绿必须排他 ═════════


def _j8_ready(tmp_path: Path, **shapes: object) -> tuple[object, _FakeApp]:
    """j8/j8b 走到"真篡改"那一步所需的前置：token + 一个至少两行留痕的**本轮副本库**。"""
    jh._RUNTIME["admin_token"] = "tok-admin"
    jh._RUNTIME["db"] = _scratch_with_chain_rows(tmp_path)
    app = _FakeApp(**shapes)
    return _client(app), app


def test_j8b_is_not_green_when_the_chain_was_already_broken_before_the_tamper(tmp_path: Path) -> None:
    """评审 I-2 的第 ① 面：链在篡改**之前**就不 ok 时，"第二次也不 ok"不含任何检测信息。

    `chain_selftest` 只看第二次 `ok` 为假就印 PASS（Task 4 的函数，本任务不许重写），
    于是 j8 记 FAIL 的那一轮里 j8b 照样绿 —— 闸必须加在**同时握着两行**的接线层。
    """
    client, app = _j8_ready(tmp_path, verify_first="broken")
    rows = jh.j8_chain_selftest(client)
    j8, j8b = rows[0], rows[1]
    assert j8.status == jh.CHECK_FAIL, _blob(j8)          # 基线就是坏的（这一面 Task 4 已经管对）
    assert j8b.status != jh.CHECK_PASS, _blob(j8b)
    assert j8b.status == jh.CHECK_BLOCKED, _blob(j8b)
    blob = _blob(j8b)
    assert "没有可判的基线" in blob, blob
    assert "篡改被点名" not in blob, blob                  # 那句 PASS 文案不许在这里出现
    assert app.verify_calls == 2, app.verify_calls


def test_j8b_is_not_green_when_the_recheck_names_nothing(tmp_path: Path) -> None:
    """评审 I-2 的第 ② 面：重算回来的信封里没有 ok / broken_at / reason —— 那不是"检测到了"。

    `second.get("ok")` 为假有**两种**成因：链真的报警，和这个端点答了个空。
    后者今天会印成 `篡改被点名：broken_at=None reason=None` 并绿 —— 一句话把不知道的事说出来。
    """
    client, _app = _j8_ready(tmp_path, verify_after_tamper="shapeless")
    rows = jh.j8_chain_selftest(client)
    assert rows[0].status == jh.CHECK_PASS, _blob(rows[0])
    assert rows[1].status == jh.CHECK_BLOCKED, _blob(rows[1])
    blob = _blob(rows[1])
    assert "没有给出可核对的点名" in blob, blob
    assert "原样读回来是" in blob, blob                   # 被换掉的那句原文要留着，读者能复核
    assert not rows[1].detail.startswith("篡改被点名"), rows[1].detail


def test_j8b_pass_names_the_row_this_run_actually_broke(tmp_path: Path) -> None:
    """正面那一半：PASS 里点的那一行，必须正是本轮动手那一刻记录下来的那一行（seq 由钩子自己报）。"""
    client, _app = _j8_ready(tmp_path)
    rows = jh.j8_chain_selftest(client)
    assert rows[1].status == jh.CHECK_PASS, _blob(rows[1])
    assert jh._RUNTIME["tamper_seq"] == 2, jh._RUNTIME["tamper_seq"]
    assert "broken_at=2" in rows[1].detail, rows[1].detail


def test_j8b_is_fail_when_the_server_names_a_different_row_than_we_broke(tmp_path: Path) -> None:
    """排他的第三面：我们改的是 seq=999（桩自己这么报），服务端点名的是 2 —— 这不是"篡改被点名"。

    用桩钩子而不是真钩子，是因为真钩子永远改它自己记录的那一行，两者天然一致，
    这个不一致的形状**只能**由一个说谎的钩子供出来 —— 而那正是这条判据要防的东西。
    """
    jh._RUNTIME["admin_token"] = "tok-admin"
    jh._RUNTIME["db"] = _scratch_with_chain_rows(tmp_path)

    def liar() -> str:
        return "副本库 x.db 的 seq=999 那一行的 payload_json 已被改写（json_patch 加了一个 hush_tamper 键）"

    jh._RUNTIME["tamper_hook"] = liar
    rows = jh.j8_chain_selftest(_client(_FakeApp()))
    assert rows[1].status == jh.CHECK_FAIL, _blob(rows[1])
    assert "点名的却是另一行" in _blob(rows[1]), _blob(rows[1])


def test_j8b_a_fence_refusal_is_blocked_not_a_product_failure(tmp_path: Path) -> None:
    """评审 M5：钩子被栅栏拒做（`SeedRefusalError`）与"没有副本库"是**同一个成因**，
    今天却一个 BLOCKED 一个 FAIL。前置缺失 = BLOCKED（Task 1 评审 M-2 定的口径，全项目一致）。
    """
    jh._RUNTIME["admin_token"] = "tok-admin"
    jh._RUNTIME["db"] = _scratch_with_chain_rows(tmp_path)

    def refusing() -> str:
        raise jh.SeedRefusalError("篡改的目标就是原件库 —— HUSH 拒绝动它")

    jh._RUNTIME["tamper_hook"] = refusing
    rows = jh.j8_chain_selftest(_client(_FakeApp()))
    assert rows[1].status == jh.CHECK_BLOCKED, _blob(rows[1])
    blob = _blob(rows[1])
    assert "原件库" in blob, blob
    assert "篡改动作本身失败" not in blob, blob             # 那句是"工具炸了"的话，不该盖住"栅栏拒做"


# ════ Task 5 修复轮 WI-4：接线层的两处卫生（评审 M4(c) / M9）════


def test_run_journey_normalizes_a_row_name_passed_as_a_step(tmp_path: Path) -> None:
    """`steps=` 与 `--only` 同一条口径：给**行名**也认，归一到产出它的那一步（不许 KeyError）。

    原来这个位置是错的：`_step_owning_row` 的 docstring 写着"`steps=` 传的是行名"，
    而 `run_journey` 直接 `by_name[step]` —— 真按行名传进去会炸（评审 M4(c)）。
    重复的名字先归一再去重，否则 `steps=("j8…","j8b…")` 会把链自证跑两遍、台账以"重复"红，
    那是调用方写法问题，不该被剧本当成两次独立证据。
    """
    jh._RUNTIME["admin_token"] = "tok-admin"
    jh._RUNTIME["db"] = _scratch_with_chain_rows(tmp_path)
    app = _FakeApp()
    rows = jh.run_journey(_client(app), steps=("j8b_chain_tamper_is_detected",))
    assert [r.name for r in rows] == ["j8_chain_continuous", "j8b_chain_tamper_is_detected"], rows
    assert rows[1].status == jh.CHECK_PASS, _blob(rows[1])
    both_app = _FakeApp()
    both = jh.run_journey(_client(both_app),
                          steps=("j8_chain_continuous", "j8b_chain_tamper_is_detected"))
    assert [r.name for r in both] == ["j8_chain_continuous", "j8b_chain_tamper_is_detected"], both
    # 数的是**去重那一次**的假服务端（第一次 run 的 `app` 恒为 2，拿它当证据就是记错功劳对象 ——
    # 复审抓到正是这一条）：归一失效时会跑两遍链自证，这里就是 4。
    assert both_app.verify_calls == 2, both_app.verify_calls


def test_run_journey_does_not_reuse_last_rounds_tamper_hook(tmp_path: Path) -> None:
    """同进程里跑第二轮时，上一轮登记的桩钩子**不许**被第二轮取用（评审 M9）。

    没有这一条，Task 6/7 在同进程跑第二轮旅程时，j8b 那一行验的是一个已经不存在的库 ——
    而且它还会绿（桩说什么闸门就核什么），是最安静的一种谎。
    """
    calls: list[int] = []

    def spy() -> str:
        calls.append(1)
        return "副本库 first.db 的 seq=777 那一行的 payload_json 已被改写"

    jh._RUNTIME["admin_token"] = "tok-admin"
    jh._RUNTIME["db"] = _scratch_with_chain_rows(tmp_path)
    first = jh.run_journey(_client(_FakeApp()), steps=("j8_chain_continuous",), tamper_hook=spy)
    assert calls == [1], calls                             # 第一轮：显式给的桩被用上了
    # 桩说自己改的是 777，服务端点名的是 2 —— 闸门当场抓住（这一行 FAIL 是**接线层在核**的证据）
    assert first[1].status == jh.CHECK_FAIL, _blob(first[1])
    assert "seq=777" in first[1].detail, first[1].detail

    calls.clear()
    (tmp_path / "second").mkdir()
    jh._RUNTIME["db"] = _scratch_with_chain_rows(tmp_path / "second")
    app2 = _FakeApp()
    second = jh.run_journey(_client(app2), steps=("j8_chain_continuous",))
    assert calls == [], "上一轮的桩钩子被第二轮复用了 —— j8b 验的是一个已经不存在的库"
    assert "broken_at=2" in second[1].detail, second[1].detail
    assert app2.verify_calls == 2, app2.verify_calls


def test_j8b_decoration_is_red_at_the_wiring_layer_too(tmp_path: Path) -> None:
    """C-1 修法的第三件（复审认出前两件做了、这件没做）：Task 4 的函数级用例证明过
    "改了库而重算仍说 ok = 装饰品"会红，本任务把它**接到接线层** —— 真跑走的是这一层。

    闸门在这里不许插手：那一行本来就是诚实的 FAIL（`j8b.status != CHECK_PASS` 直接返回）。
    """
    client, app = _j8_ready(tmp_path, verify_after_tamper="ok")
    rows = jh.j8_chain_selftest(client)
    assert rows[0].status == jh.CHECK_PASS, _blob(rows[0])      # 篡改之前链是干净的
    assert rows[1].status == jh.CHECK_FAIL, _blob(rows[1])
    blob = _blob(rows[1])
    assert "防篡改是装饰品" in blob, blob
    assert app.verify_calls == 2, app.verify_calls


def test_j8b_is_blocked_when_the_hook_reports_no_row(tmp_path: Path) -> None:
    """复审点出的最后一颗"静默跳过"：钩子跑完了却没报 `seq=<n>` 时，排他核做不了 → BLOCKED。

    真钩子一定报（`make_tamper_hook` 的回报文本里有 seq），所以这条只在桩上走得到 ——
    而"桩会不会不说实话"正是这条判据存在的理由。原来这里的行为是 `broke is None` → 静默放行 PASS。
    """
    jh._RUNTIME["admin_token"] = "tok-admin"
    jh._RUNTIME["db"] = _scratch_with_chain_rows(tmp_path)
    jh._RUNTIME["tamper_hook"] = lambda: "改了点什么（没说哪一行）"
    rows = jh.j8_chain_selftest(_client(_FakeApp()))
    assert rows[1].status == jh.CHECK_BLOCKED, _blob(rows[1])
    blob = _blob(rows[1])
    assert "没有报告它改的是哪一行" in blob, blob
    # 判词里会出现"不能算『篡改被点名』"这句**引用**，所以排除的是"把 PASS 那句话当真话说"，
    # 不是这个字符串本身（与 `recheck_names_nothing` 那条同一把尺子）
    assert not rows[1].detail.startswith("篡改被点名"), rows[1].detail


def test_f7_an_empty_title_is_named_as_id_only(tmp_path: Path) -> None:
    """复审 Minor：那一行没有标题文本时 `needles == [fid]`，判词不许再管它叫"标题片段"。

    `audit_findings.title` 是 `nullable=False`（`app/infrastructure/audit_models.py:74`），
    空串仍然合法 —— 所以这个形状可达（罕见，但不是虚构）。方向上不造成假 PASS：
    那一支照样 FAIL，只是措辞必须说自己真正查了什么。
    """
    client, app = _j7_ready(tmp_path, report_body="measured")
    app.FINDING_TITLE = ""
    row = jh.j7_report_gate_two_states(client)
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL and "F-7" in blob, blob
    assert "没有可用的标题文本" in blob, blob
    assert "标题片段" not in blob, blob


# ══════════════════ Task 6：全域三查（breadth）══════════════════
#
# 这一族测的是"巡检的用表是不是派生的、产出的行是不是先声明后产出的"。
# 三查的名字口径（R-H24）：`breadth:<域>:read` / `:unauth_write` / `:ui_source` /
# `:skipped-no-free-route` / `:no_ui_entry`，`breadth_summary` 单独一行、不混进计数。


def _breadth_routes() -> list[tuple[str, str]]:
    """一张**合成**路由表：两个模块、各有可读的 GET 与写端点，外加一条被排除的前缀。"""
    return [
        ("GET", "/api/v1/projects/"),
        ("POST", "/api/v1/projects/"),
        ("GET", "/api/v1/workpapers/"),
        ("PUT", "/api/v1/workpapers/{doc_id}"),
        ("DELETE", "/api/v1/backup/list"),
        ("GET", "/api/v1/state/current"),
    ]


def test_breadth_names_are_declared_before_produced() -> None:
    """计划原文 Step 1 那条用例（R-H16 明写"用例是对的、代码是错的"）：
    域 = 去掉 `api`、`v1` 之后的那一段，名字里带域，读者能一眼点名是谁。"""
    plan = jh.breadth_plan([("GET", "/api/v1/projects/"), ("POST", "/api/v1/projects/")])
    assert [name for name, _ in plan] == [
        "breadth:/api/v1/projects:read", "breadth:/api/v1/projects:unauth_write",
    ]


def test_breadth_two_modules_must_yield_two_different_domains() -> None:
    """R-H16 的**塌缩负例**：正文的 `parts[:2]` 会把 35 个模块全塌成同一个 `/api/v1`，
    而"第一个名字对不对"抓不到这件事（塌了之后 `breadth:/api/v1:read` 照样是个合法形状）。
    所以必须喂两个模块、断产出**两个不同的域名**，且行数按域翻倍。"""
    plan = jh.breadth_plan([
        ("GET", "/api/v1/projects/"), ("POST", "/api/v1/projects/"),
        ("GET", "/api/v1/workpapers/"), ("PUT", "/api/v1/workpapers/"),
    ])
    domains = {name.split(":")[1] for name, _ in plan}
    assert domains == {"/api/v1/projects", "/api/v1/workpapers"}, domains
    assert len({name for name, _ in plan}) == 4, [name for name, _ in plan]


def test_breadth_excluded_prefixes_each_match_a_live_route() -> None:
    """R-H17：**装饰性排除会伪装成审慎**。排除表里每一条前缀今天都必须真的命中至少一条活路由，
    命中数为 0 的那条 = 排除的是一个并不存在的域 → 这条判据必须红。
    "活路由"取自产品自己声明的 openapi（`create_app().openapi()`，与真服务同一份用表，
    不抄清单、也不依赖服务在跑）。"""
    from app.main import create_app

    live = sorted((create_app()).openapi()["paths"])
    assert live, "openapi 的 path 表是空的 —— 这条判据就退化成空真"
    for prefix, reason in jh.EXCLUDED_PREFIXES:
        assert reason, f"{prefix} 没有理由 —— 注释即台账"
        hits = [p for p in live if p.startswith(prefix)]
        assert hits, f"排除表里的 {prefix} 在今天一条活路由都命中不了（理由：{reason}）—— 要么删要么改"
    # 反向的一半：排除**确实被消费** —— 按排除表派生出来的用表里不许再有它们
    plan_names = " ".join(name for name, _ in jh.breadth_plan(
        [(m, p) for p in live for m in ("GET", "POST")]))
    for prefix, reason in jh.EXCLUDED_PREFIXES:
        assert prefix not in plan_names, f"{prefix} 写着被排除，却仍在派生用表里（{reason}）"


def test_run_breadth_emits_exactly_the_planned_row_names() -> None:
    """期望集与产出集同源（Task 2 复审 N-7/N-8 的规矩，R-H23.1）：
    `run_breadth(plan=…)` 产的行名必须**一字不差**等于 plan 的名字 + `breadth_summary`。
    少产一行、多产一行、或自己二次派生换了一批名字，这条都红。"""
    routes = _breadth_routes()
    plan = jh.breadth_plan(routes)
    jh._RUNTIME["admin_token"] = "tok-admin"
    app = _FakeApp(openapi_routes=routes)
    rows = jh.run_breadth(_client(app), plan=plan)
    assert [r.name for r in rows] == [name for name, _ in plan] + ["breadth_summary"], [r.name for r in rows]


def test_run_breadth_names_the_openapi_gap_instead_of_crashing_the_ledger() -> None:
    """R-H31：`openapi_paths()` 在 404 时抛**裸 AssertionError**。从 `main()` 抛出会被
    `_run_journey_phase` 的崩溃兜底收成 `journey_crashed(执行器自己炸了)` —— 把产品/前置的问题
    写成执行器的事故。所以这里必须自己包一层：产一行 BLOCKED 的 `breadth_summary` 并点名
    "openapi 404 ⇒ 巡检没有用表"，**不崩出去**、不含"执行器自己炸了"。"""
    app = _FakeApp()                      # 默认没有 openapi 这条路 → 404
    rows = jh.run_breadth(_client(app))
    assert rows and rows[-1].name == "breadth_summary", [r.name for r in rows]
    assert rows[-1].status == jh.CHECK_BLOCKED, _blob(rows[-1])
    blob = _blob(rows[-1])
    assert "openapi" in blob, blob
    assert "执行器自己炸了" not in blob, blob
    assert not any(r.name.startswith("breadth:") for r in rows), \
        "openapi 都没读到，就不许凭空产出巡检行"


def test_run_breadth_is_blocked_and_sends_nothing_without_the_token() -> None:
    """查1/查3 要带合法 token，查2 恰恰**不许**带。没 token（j1 之前）时读查一行都判不了：
    按台账口径它们必须照样**产出 BLOCKED 行**（不是缺席），且一个请求都不发 —— 否则
    "没跑到"与"前置缺失"两种成因在台账里就分不开。"""
    routes = _breadth_routes()
    plan = jh.breadth_plan(routes)
    app = _FakeApp(openapi_routes=routes)
    rows = jh.run_breadth(_client(app), plan=plan)
    by_name = {r.name: r for r in rows}
    read = by_name["breadth:/api/v1/projects:read"]
    assert read.status == jh.CHECK_BLOCKED, _blob(read)
    assert "token" in _blob(read), _blob(read)

# ── 查1（spec §6.1 三条）与查2（spec §6.2 无鉴权写）──


def _breadth_client(**shapes: object) -> tuple[object, _FakeApp]:
    """带 token 的准备状态 + 一张 openapi 用表 + 调用方要的形状开关。"""
    jh._RUNTIME["admin_token"] = "tok-admin"
    app = _FakeApp(openapi_routes=_breadth_routes(), **shapes)
    return _client(app), app


def test_breadth_read_passes_on_all_three_spec_clauses() -> None:
    """§6.1 三条**同时**成立才是 PASS：2xx、能解析出列表字段与总数、响应体里没有裸堆栈或 HTML。"""
    client, _app = _breadth_client(list_shape="items_total")
    row = jh.breadth_read(client, "/api/v1/projects/")
    assert row.status == jh.CHECK_PASS, _blob(row)
    assert "items" in _blob(row) and "total" in _blob(row), _blob(row)


def test_breadth_read_without_a_total_field_is_fail() -> None:
    """§6.1 第一条的**后半句**（"与总数"）：有 items 没 total 就是 FAIL。
    两面各一条才不算空真 —— 只断"红"抓不到"实现根本没看 items"。"""
    client, _app = _breadth_client(list_shape="no_total")
    row = jh.breadth_read(client, "/api/v1/projects/")
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, blob
    assert "总数" in blob, blob
    assert "items" in blob, blob          # 列表字段是有的，红的是总数那一半


def test_breadth_read_empty_list_needs_a_distinguishing_marker() -> None:
    """§6.1 第二条："空结果"与"依赖不可用"必须**可区分**（N15/N64 那族病，不许静默 [] 冒充正常）。
    两个方向都断：`items=[]` 而**没有** total = 分不开 = FAIL；`items=[]` 且 `total=0` = 可区分 = PASS。"""
    client, _app = _breadth_client(list_shape="empty_without_total")
    row = jh.breadth_read(client, "/api/v1/projects/")
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, blob
    assert "空" in blob and "区分" in blob, blob

    client, _app = _breadth_client(list_shape="empty_with_total")
    ok = jh.breadth_read(client, "/api/v1/projects/")
    assert ok.status == jh.CHECK_PASS, _blob(ok)
    assert "total=0" in _blob(ok), _blob(ok)


@pytest.mark.parametrize(
    ("list_shape", "own_words", "absent_words"),
    (
        ("html_page", ("HTML",), ("不可用", "总数")),
        ("bare_stack", ("堆栈",), ("HTML", "总数")),
        ("server_500", ("500",), ("HTML", "不可用")),
        ("unavailable_503", ("503", "不可用"), ("HTML", "500")),
        ("wrapped_reject", ("包成接受",), ("HTML", "不可用")),
        ("not_json_200", ("不是 JSON",), ("HTML", "不可用")),
    ),
    ids=("HTML 错误页", "裸堆栈", "500", "503 依赖不可用", "拒绝包成接受", "2xx 但不是 JSON"),
)
def test_breadth_read_each_bad_shape_reddens_only_its_own_branch(
    list_shape: str, own_words: tuple[str, ...], absent_words: tuple[str, ...]
) -> None:
    """§6.1 第三条与档位口径：每种坏形状**各说各的判词**，其余档位的判词必须不出现
    （本项目已经吃过"两支重叠栅栏里随便哪一支满足 = 空真"的教训三次）。
    `unavailable_503` 是唯一不是 FAIL 的一支 —— spec §7 明写外部依赖不可用一律 **BLOCKED**。"""
    client, _app = _breadth_client(list_shape=list_shape)
    row = jh.breadth_read(client, "/api/v1/projects/")
    blob = _blob(row)
    expected = jh.CHECK_BLOCKED if list_shape == "unavailable_503" else jh.CHECK_FAIL
    assert row.status == expected, (list_shape, blob)
    for word in own_words:
        assert word in blob, (list_shape, word, blob)
    for word in absent_words:
        assert word not in blob, (list_shape, word, blob)


def test_breadth_unauth_write_returning_2xx_is_a_fail() -> None:
    """§6.2 的唯一硬红线：写端点**不带**鉴权却返回 2xx = FAIL（这一族就是 F-8 的形状）。
    判据不许只断返回码 —— 它断的是这一行红、且判词说的是"没鉴权却能写"。"""

    class Fake:
        def probe_unauth(self, method, path):
            return 200, '{"code": 0, "message": "success", "data": {"id": "x"}}'

    check = jh.breadth_unauth(Fake(), "POST", "/api/v1/findings")
    assert check.status == jh.CHECK_FAIL, _blob(check)
    assert "不带" in _blob(check) and "鉴权" in _blob(check), _blob(check)


def test_probe_unauth_sends_one_real_request_and_carries_no_authorization(
) -> None:
    """R-H21：判据必须抓**真发出去的请求头**。`JourneyClient.probe_unauth` 存在但"不带 token"这句
    如果只在 docstring 里，带着 token 去测"没鉴权会怎样"就是自欺（与 j9 的 no-token 同一条线）。
    这里用 `_FakeApp` 的 MockTransport 抓住真请求：恰好一次、方法/路径是喂进去的那条、
    **`Authorization` 不在头里**，而且带了一个最小 body（否则 422 是"没给 body"不是"没鉴权"）。"""
    client, app = _breadth_client()
    status, text = client.probe_unauth("POST", "/api/v1/projects/")
    assert status == 401, status
    assert isinstance(text, str) and text, text
    assert len(app.requests) == 1, [f"{r.method} {r.url.path}" for r in app.requests]
    sent = app.requests[0]
    assert "Authorization" not in sent.headers, sorted(sent.headers)
    assert (sent.method, sent.url.path) == ("POST", "/api/v1/projects/")
    assert json.loads(sent.content or b"null") == {}, sent.content


def test_breadth_unauth_uses_the_probe_not_a_tokened_call() -> None:
    """接线面：`breadth_unauth` 走的是 `probe_unauth`，所以它发出的那个请求**真的**没有鉴权头。
    （上一条测客户端，这一条测剧本 —— 剧本换成 `client.post(path, token=…)` 时这条必须红。）"""
    client, app = _breadth_client(unauth_write_status=401)
    row = jh.breadth_unauth(client, "POST", "/api/v1/projects/")
    assert row.status == jh.CHECK_PASS, _blob(row)
    anonymous = [r for r in app.requests if "Authorization" not in r.headers]
    assert len(anonymous) == 1, [f"{r.method} {r.url.path} headers={sorted(r.headers)}" for r in app.requests]
    assert (anonymous[0].method, anonymous[0].url.path) == ("POST", "/api/v1/projects/")


@pytest.mark.parametrize(
    ("status", "expect", "own_words", "absent_words"),
    (
        (403, jh.CHECK_PASS, ("403",), ("拿到 403", "开着的")),
        (200, jh.CHECK_FAIL, ("不带", "200"), ("既不是 401/403",)),
        (422, jh.CHECK_BLOCKED, ("既不是 401/403",), ("§6.2 要的正是这一档",)),
        (404, jh.CHECK_BLOCKED, ("既不是 401/403",), ("§6.2 要的正是这一档",)),
        # 本轮 Minor 12：3xx 属"没有可判的形状"那一族，判词要说出**重定向**，
        # 而且不许再借共用表那句"不是 JSON"给自己贴一个没发生过的成因标签。
        (307, jh.CHECK_BLOCKED, ("重定向", "没有可判的形状"), ("不是 JSON", "§6.2 要的正是这一档")),
        (500, jh.CHECK_FAIL, ("500",), ("401/403",)),
    ),
    ids=("403 被拒", "200 写成了", "422 参数栅栏", "404 不存在", "307 重定向", "500 服务端炸"),
)
def test_breadth_unauth_verdict_per_status(status: int, expect: str, own_words: tuple[str, ...],
                                           absent_words: tuple[str, ...]) -> None:
    """查2 的档位表：401/403 = PASS，2xx = FAIL，5xx = FAIL，**其余 4xx = BLOCKED**。
    422/404 那一支存在的全部理由：把"被别的栅栏拦下"读成"鉴权没问题"就是本项目抓过四次的
    重叠栅栏空真（MY-4 那次是同一条线）。"""
    client, _app = _breadth_client(unauth_write_status=status)
    row = jh.breadth_unauth(client, "POST", "/api/v1/projects/")
    blob = _blob(row)
    assert row.status == expect, (status, blob)
    for word in own_words:
        assert word in blob, (status, word, blob)
    for word in absent_words:
        assert word not in blob, (status, word, blob)


def test_breadth_unauth_refused_but_unreadably_is_fail() -> None:
    """档位对了（401）也不许绿：拒绝信封是 HTML/裸堆栈/message 空白时，§6.2 与 §5 J9 同时不成立。
    牙在共用表上 —— `_rejection_verdict` 那一颗牙摘掉时这条必须红（见 `mut_task6_wi2`）。"""
    client, _app = _breadth_client(unauth_write_status=401, unauth_write_shape="html")
    row = jh.breadth_unauth(client, "POST", "/api/v1/projects/")
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, blob
    assert "不是 JSON" in blob, blob


# ── 查3（R-H15：spec §6.3 前端数据源）──


def _live_routes() -> list[tuple[str, str]]:
    """产品自己声明的活路由表，而且**过的是被测的那个出口**（本轮 Minor 16）。

    这里过去是 `hush_client.openapi_paths()` 的一份**镜像实现**：把它的 `paths` 遍历与
    方法白名单 `{"GET","POST","PUT","PATCH","DELETE"}` 重写了一遍。客户端那张白名单一改
    （R-H31 第三条边界说的就是"别把白名单简化成遍历 ops.keys()"这类改动），这份镜像会**静默**
    端出一张与生产不同的"活路由表"，于是所有跑在"活的表"上的判据其实在验另一张表 ——
    这正是本项目"第二张判定表一定漂"的那条规矩在测试侧的复发。

    现在的做法：openapi 原文仍然取 `create_app().openapi()`（不起服务、不碰 `data/audit.db`），
    但"怎么从里面取出 (METHOD, path)"这一步交回 `JourneyClient.openapi_paths()` 本体，
    经由 `httpx.MockTransport` 走真的那条解析路径（同一个函数、同一份白名单，镜像不存在了）。
    这一条**不配新判据**：被删掉的是测试里的一份重复实现，剩下的那句"表非空/白名单不许简化"
    早由 `test_openapi_paths_comes_from_the_running_service_or_names_the_gap` 与
    `_JourneyFakeServer` 那条塞 `parameters` 键的用例钉着；给"没有第二份实现"编一条判据
    就是本项目第七次同款装饰。
    """
    from app.main import create_app

    spec = create_app().openapi()

    def _handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/openapi.json":
            return httpx.Response(200, json=spec)
        return httpx.Response(404, json={"detail": "Not Found"})

    client = jh.hush_client.JourneyClient("http://fake-hush.test",
                                          transport=httpx.MockTransport(_handle))
    try:
        return list(client.openapi_paths())
    finally:
        client.close()


def _is_excluded(path: str) -> bool:
    return any(path.startswith(prefix) for prefix, _reason in jh.EXCLUDED_PREFIXES)


def _has_suffix(names: list[str], suffix: str) -> bool:
    return any(n.endswith(":" + suffix) for n in names)


def test_frontend_api_routes_is_derived_not_transcribed() -> None:
    """R-H15：**这张表必须派生、不许手抄**（抄一次就烂）。派生面必须非空，而且三条我从
    `.superpowers/evidence/t6_frontend_paths.txt`（控制器那条命令的工件）里亲眼读到的路径必须在里面 ——
    只断"非空"的话，一张硬编码三行的假表也能绿。"""
    paths, refusal = jh.frontend_api_routes()
    assert refusal == "", refusal
    assert paths, "前端调用清单派生出来是空的 —— 第三查整段就是装饰"
    for probe in ("/api/v1/state/current", "/api/v1/cases/stats", "/api/v1/projects/evidence/ai-generate"):
        assert probe in paths, probe
    templates = [p for p in paths if "${" in p]
    assert templates, "含模板路径的那一半被整段丢了 —— 会把『这个域其实有 UI』读成『没 UI』"
    assert "/api/v1/projects/${id}" in paths, templates[:5]


def test_derivation_keeps_template_paths_and_attributes_them_by_static_prefix() -> None:
    """模板路径（例如 documents 的那条带变量的调用）**不许整条丢弃**：按静态前缀段归域。
    反证形状：一个域只有模板路径可归时，它仍然拿到 `:ui_source` 行，而不是被读成"没有 UI 入口"。"""
    routes = [("GET", "/api/v1/documents/"), ("POST", "/api/v1/documents/")]
    plan = dict(jh.breadth_plan(routes, ui_routes=("/api/v1/documents/${docId}",)))
    names = list(plan)
    assert _has_suffix(names, jh.BREADTH_SUFFIX_UI), names
    assert not _has_suffix(names, jh.BREADTH_SUFFIX_NO_UI), names
    ui = [n for n in names if n.endswith(":" + jh.BREADTH_SUFFIX_UI)][0]
    assert plan[ui], "模板路径归域后不许产成一条空用表（那就等于又丢了一次）"


def test_ui_path_missing_in_openapi_is_blocked_and_named_not_dropped() -> None:
    """R-H15：交集为空的条目 → 一行 `breadth:<域>:ui_source` = **BLOCKED**，
    判词写明"前端调这个路径但活的 openapi 里没有"（那本身就是缺陷线索，不许静默丢弃）。"""
    routes = [("GET", "/api/v1/projects/"), ("POST", "/api/v1/projects/")]
    ghost = "/api/v1/never-listed/thing"
    plan = jh.breadth_plan(routes, ui_routes=("/api/v1/projects/", ghost))
    names = [n for n, _ in plan]
    row_name = f"{jh.BREADTH_PREFIX}{jh.BREADTH_SEP}/api/v1/never-listed{jh.BREADTH_SEP}{jh.BREADTH_SUFFIX_UI}"
    assert row_name in names, names
    jh._RUNTIME["admin_token"] = "tok-admin"
    rows = {r.name: r for r in jh.run_breadth(_client(_FakeApp(openapi_routes=routes)), plan=plan)}
    row = rows[row_name]
    blob = _blob(row)
    assert row.status == jh.CHECK_BLOCKED, blob
    assert ghost in blob, blob
    assert "openapi" in blob, blob


@pytest.mark.parametrize(
    ("shape", "expect", "own"),
    (("items_total", jh.CHECK_PASS, "200"), ("not_found_404", jh.CHECK_PASS, "404"),
     ("throttled_429", jh.CHECK_PASS, "429"),
     ("server_500", jh.CHECK_FAIL, "500"), ("unavailable_503", jh.CHECK_BLOCKED, "503")),
    ids=("200 正常", "404 也不算违反", "429 也不算违反", "500 违反", "503 依赖不可用"),
)
def test_breadth_ui_source_judges_only_not_500(shape: str, expect: str, own: str) -> None:
    """第三查的判据**就这么窄**（R-H15 明写"别加戏"）：唯一判据是"不 500"。
    404 也算这一条成立（判词里照样把真状态码印出来，读者看得见），5xx 违反它，
    503 另按 spec §7 记 BLOCKED（把环境缺失写成产品缺陷是另一条红线）。
    429 也"不算违反"—— 但见下面那条：它同样**不算查到了**，那一半必须由 hint 说出去。"""
    client, _app = _breadth_client(list_shape=shape)
    row = jh.breadth_ui_source(client, "/api/v1/projects/")
    blob = _blob(row)
    assert row.status == expect, (shape, blob)
    assert own in blob, blob


def test_breadth_read_a_429_names_the_limiter_inst_of_blaming_the_domain() -> None:
    """R-H20 点名的那族误归因：**"被限流拒绝"不许被读成"这个域读不出来"**。

    本轮 WI-5a 真跑实测：84 行里 40 行拿 HTTP 429（每 IP 60 请求/60 秒的兜底闸），
    而把 `BREADTH_SLEEP_S` 从 0.05 改成 0 再跑，逐条读数一模一样 —— 节流不是杠杆，
    一分钟窗口里的请求总数才是。所以这一行的**档位**照旧 FAIL（§6.1 要 2xx，真人点满
    60 次/分钟同样会被拒），但**归因**必须把两件事都写出来：产品的闸 + HUSH 自己这一趟的压力。
    排他面也断：非 429 的 FAIL（这里用 404）不许带这句限流归因，否则这句又变成到处贴的套话。
    """
    client, _app = _breadth_client(list_shape="throttled_429")
    row = jh.breadth_read(client, "/api/v1/projects/")
    blob = _blob(row)
    assert row.status == jh.CHECK_FAIL, blob
    assert "429" in blob, blob
    # 本轮 F3：这句从 hint 挪进**判词**（`--json` 只出 detail，hint 里的话机读读者拿不到）。
    # 断言的范围因此从 row.hints 扩到整行对外文本 —— 判的还是同一件事，而且更严：
    # 只写在 hint 里现在不算数。排他面同样扩到整行。
    assert jh.BREADTH_LIMITER_ATTRIBUTION in row.detail, blob
    assert "限流" in blob and "60" in blob, blob
    # 这里从前断的是 `"HUSH 自己" in blob` —— 而那半个短语**只出现在那句没量过的话里**
    # （"HUSH 自己这一趟的请求总数超过那个阈值"）⇒ 断言把假话焊死了：改对会红、改错永远绿。
    # 换成钉"机制出处 + 不许出现没量过的计数"（独立复审 R3 I-3）。
    assert "app/middleware/__init__.py:241" in jh.BREADTH_LIMITER_ATTRIBUTION, blob
    assert "请求总数" not in jh.BREADTH_LIMITER_ATTRIBUTION, blob
    assert "全落在同一个" not in jh.BREADTH_LIMITER_ATTRIBUTION, blob
    assert "没测过" in jh.BREADTH_LIMITER_ATTRIBUTION and "状态码 = 429" in jh.BREADTH_LIMITER_ATTRIBUTION, blob

    other, _app2 = _breadth_client(list_shape="not_found_404")
    row404 = jh.breadth_read(other, "/api/v1/projects/")
    assert row404.status == jh.CHECK_FAIL, _blob(row404)
    assert "限流" not in _blob(row404), _blob(row404)


def test_ui_source_pass_on_a_non_2xx_shape_says_it_never_saw_the_real_data() -> None:
    """R-H5 那一族的正面用法：**没跑到的东西不许冒领"查过了"**。

    真跑（WI-5a 实测）把这一形状送进了台账：84 行里 9 行 `ui_source` 拿的是 **HTTP 429**
    （`RateLimiterMiddleware` 每 IP 60 请求/60 秒），它们按 §6.3 的唯一判据"不 500"成立 = PASS。
    PASS 是对的，但**只**是"不 500"这一件事对：这一查没有看到那个页面在真实数据下的样子。
    所以那一行必须自带一句 hint 把这件事说出来。摘掉 hint（本轮变异 E2）这一条就红 ——
    档位本身不动，动的只是"PASS 这句话说到哪为止"。
    """
    for shape, code in (("throttled_429", "429"), ("not_found_404", "404")):
        client, _app = _breadth_client(list_shape=shape)
        row = jh.breadth_ui_source(client, "/api/v1/projects/")
        assert row.status == jh.CHECK_PASS, (shape, _blob(row))
        # 本轮 F3：这句同样从 hint 挪进判词（机读台账只带 detail），断言范围跟着扩。
        assert "没看到" in row.detail and code in row.detail, (shape, _blob(row))
    # 200 那一行不许带这句（带了就是"把查到的东西说成没查到"，反方向的谎）
    client, _app = _breadth_client(list_shape="items_total")
    ok = jh.breadth_ui_source(client, "/api/v1/projects/")
    assert ok.status == jh.CHECK_PASS and "没看到" not in _blob(ok), _blob(ok)


def test_ui_source_rows_exist_and_nothing_is_dropped_on_the_live_tables() -> None:
    """R-H15 的三颗钉子，跑在**活的**路由表 + **派生的**前端表上：
      * `ui_source` 行非空 —— 一张永远为空的表会让第三查整段变成装饰；
      * 每个参与巡检的域**恰好**拿到一条 UI 侧的行：有 UI 的是 `:ui_source`，没 UI 的是 `:no_ui_entry`；
      * 前端有、openapi 没有的域也必须出行；行名不许重复（重复会让台账以"重复"再红一次）。
    """
    routes = _live_routes()
    ui_paths, refusal = jh.frontend_api_routes()
    assert refusal == "", refusal
    plan = jh.breadth_plan(routes, ui_routes=ui_paths)
    names = [n for n, _ in plan]
    assert len(names) == len(set(names)), sorted({n for n in names if names.count(n) > 1})
    ui_rows = [n for n in names if n.endswith(":" + jh.BREADTH_SUFFIX_UI)]
    assert ui_rows, "活的 openapi 与派生的前端表求交之后一行 UI 数据源都没有 —— 第三查就是装饰"
    openapi_domains = {jh._domain_of(p) for _m, p in routes if not _is_excluded(p)}
    ui_domains = {jh._domain_of(p) for p in ui_paths if not _is_excluded(p)}
    for domain in sorted(openapi_domains):
        kinds = [k for k in (jh.BREADTH_SUFFIX_UI, jh.BREADTH_SUFFIX_NO_UI)
                 if f"{jh.BREADTH_PREFIX}{jh.BREADTH_SEP}{domain}{jh.BREADTH_SEP}{k}" in names]
        assert len(kinds) == 1, (domain, kinds)
        expect = jh.BREADTH_SUFFIX_UI if domain in ui_domains else jh.BREADTH_SUFFIX_NO_UI
        assert kinds == [expect], (domain, kinds, expect)
    for domain in sorted(ui_domains - openapi_domains):
        assert f"{jh.BREADTH_PREFIX}{jh.BREADTH_SEP}{domain}{jh.BREADTH_SEP}{jh.BREADTH_SUFFIX_UI}" in names, domain


def test_no_ui_entry_rows_are_registered_but_never_judge_the_product_failed() -> None:
    """openapi 里有、前端派生集合里没有的域 → 逐域一行"无 UI 入口（S 类）"，
    **计入输出而不判产品失败**（spec §6.3 + §12.1：那几个域的补页是排在 HUSH 之后的独立子项目）。
    档位用 BLOCKED 而不是 PASS：spec §7 明写不许把 BLOCKED 写成 PASS，而 N85 的
    `PASS(无对象)` 正是这条要拒绝的读数。"""
    routes = [("GET", "/api/v1/projects/"), ("POST", "/api/v1/projects/")]
    plan = jh.breadth_plan(routes, ui_routes=("/api/v1/projects/",))
    assert not any(n.endswith(":" + jh.BREADTH_SUFFIX_NO_UI) for n, _ in plan), "这一域有 UI，不该产 S 类行"
    plan = jh.breadth_plan(routes, ui_routes=("/api/v1/workpapers/",))
    names = [n for n, _ in plan]
    row_name = (f"{jh.BREADTH_PREFIX}{jh.BREADTH_SEP}/api/v1/projects"
                f"{jh.BREADTH_SEP}{jh.BREADTH_SUFFIX_NO_UI}")
    assert row_name in names, names
    rows = {r.name: r for r in jh.run_breadth(_client(_FakeApp(openapi_routes=routes)), plan=plan)}
    blob = _blob(rows[row_name])
    assert rows[row_name].status == jh.CHECK_BLOCKED, blob
    assert "无 UI 入口" in blob and "S 类" in blob, blob
    assert "不判产品失败" in blob, blob
    # 这一行不该为它发任何一个请求（它是集合关系的事实，不是点击的结果）
    client, app = _breadth_client()
    jh.breadth_no_ui_entry(client, "/api/v1/projects")
    assert app.requests == [], [f"{r.method} {r.url.path}" for r in app.requests]


def test_breadth_output_never_copies_the_pinned_spec_counts() -> None:
    """R-H15/R-H24：spec §6 写的"19 页 / 四个零调用域"是 **PINNED 旧数** ——
    台账与报告只准印本轮实测的数，照抄"四个"就是把没测过的东西当事实。
    在活的表上把行名与所有不点击的行的判词都过一遍，那两个旧数任何一个字面出现都算交付缺陷。"""
    routes = _live_routes()
    ui_paths, _refusal = jh.frontend_api_routes()
    plan = jh.breadth_plan(routes, ui_routes=ui_paths)
    produced = _breadth_produced_text(plan)
    for pinned in ("19 页", "四个零调用域"):
        assert pinned not in produced, pinned


def _breadth_produced_text(plan: list[tuple[str, list[tuple[str, str]]]]) -> str:
    """整批**会印出去的文本**（行名 + 那些不点击的行的判词），用于红线字面检查。"""
    jh._RUNTIME["admin_token"] = "tok-admin"
    parts: list[str] = []
    for name, requests in plan:
        parts.append(name)
        if not requests or any(m == jh.BREADTH_GAP_METHOD for m, _p in requests) \
                or name.endswith(":" + jh.BREADTH_SUFFIX_NO_UI) \
                or name.endswith(":" + jh.BREADTH_SUFFIX_SKIPPED):
            parts.append(_blob(jh._breadth_row(_client(_FakeApp()), name, requests)))
    return " | ".join(parts)


def test_breadth_summary_counts_are_measured_from_the_plan_not_hardcoded() -> None:
    """小计行里的每一个数都必须**等于从 plan 现算的数**（硬编码任何一个都会在下一轮接线时漂；
    而"约/≈"在本任务的报告与台账里一处都不许出现 —— R-H24）。"""
    routes = _breadth_routes()
    ui_paths = ("/api/v1/projects/", "/api/v1/state/current")
    plan = jh.breadth_plan(routes, ui_routes=ui_paths)
    jh._RUNTIME["admin_token"] = "tok-admin"
    rows = jh.run_breadth(_client(_FakeApp(openapi_routes=routes)), plan=plan)
    summary = rows[-1]
    assert summary.name == jh.BREADTH_SUMMARY
    suffixes = (jh.BREADTH_SUFFIX_READ, jh.BREADTH_SUFFIX_UNAUTH_WRITE, jh.BREADTH_SUFFIX_UI,
                jh.BREADTH_SUFFIX_NO_UI, jh.BREADTH_SUFFIX_SKIPPED)
    counts = {s: sum(1 for n, _ in plan if n.endswith(":" + s)) for s in suffixes}
    blob = _blob(summary)
    for suffix, value in counts.items():
        assert f"{suffix}={value}" in blob, (suffix, value, blob)
    assert "≈" not in blob and "约" not in blob, blob


def test_ui_source_row_keeps_the_unauditable_paths_as_a_hint_even_when_it_can_click() -> None:
    """能点的那条 GET **不豁免**其余条目：同一域里点不动的路径必须留在行里（hint），
    否则"这一域有 UI"这句话就只覆盖了我挑出来那一条，其余被静默丢掉。"""
    routes = [("GET", "/api/v1/projects/"), ("POST", "/api/v1/projects/")]
    plan = jh.breadth_plan(routes, ui_routes=("/api/v1/projects/", "/api/v1/projects/${projectId}"))
    jh._RUNTIME["admin_token"] = "tok-admin"
    rows = {r.name: r for r in jh.run_breadth(_client(_FakeApp(openapi_routes=routes)), plan=plan)}
    row = rows[f"{jh.BREADTH_PREFIX}{jh.BREADTH_SEP}/api/v1/projects{jh.BREADTH_SEP}{jh.BREADTH_SUFFIX_UI}"]
    blob = _blob(row)
    assert row.status == jh.CHECK_PASS, blob          # 能点的那条给了真状态码
    assert "/api/v1/projects/${projectId}" in blob, blob   # 点不动的那条**留在行里**
    assert "模板路径" in blob, blob


def test_ui_plan_accounts_for_every_derived_entry_on_the_live_tables() -> None:
    """活的表上：每一条 `:ui_source` 行要么**有可点的 GET**、要么**点名**了它为什么点不动
    （R-H15"不许静默丢弃"的账目式写法：两种都没有 = 这一条从表里掉了）。"""
    routes = _live_routes()
    ui_paths, refusal = jh.frontend_api_routes()
    assert refusal == "", refusal
    plan = jh.breadth_plan(routes, ui_routes=ui_paths)
    derived_domains = {jh._domain_of(p) for p in ui_paths if not _is_excluded(p)}
    clicked = 0
    for name, requests in plan:
        if not name.endswith(":" + jh.BREADTH_SUFFIX_UI):
            continue
        hits = [p for m, p in requests if m != jh.BREADTH_GAP_METHOD]
        gaps = [n for m, n in requests if m == jh.BREADTH_GAP_METHOD]
        assert hits or gaps, name
        clicked += 1 if hits else 0
        assert jh._breadth_domain(name) in derived_domains, name
    assert clicked, "整张 ui_source 表没有一条能真点 —— 第三查就成了只会喊缺口的装饰"


# ── WI-4：预算真咬 + 地板值（R-H20 / R-H18.2）──


def test_breadth_timebox_key_exists_and_is_the_spec_number() -> None:
    """spec §7 的数**逐字**进来：全域三查 ≤ 20 分钟。摘掉这个键或改数，这条先红。"""
    assert "breadth" in jh.TIMEBOX, jh.TIMEBOX
    assert jh.TIMEBOX["breadth"] == 20 * 60.0, jh.TIMEBOX


def test_timebox_breadth_key_is_actually_consumed(monkeypatch) -> None:
    """R-H20："没有任何一处按时间判红的预算，不是预算。"
    把 `TIMEBOX["breadth"]` 改成一个不可能的数，`run_breadth` 必须真的停下来 —— 与
    `test_timebox_journey_key_is_actually_consumed` 同一把尺子，数从 `TIMEBOX` 现取。"""
    monkeypatch.setitem(jh.TIMEBOX, "breadth", -1.0)
    routes = _breadth_routes()
    app = _FakeApp(openapi_routes=routes)
    rows = jh.run_breadth(_client(app), plan=jh.breadth_plan(routes, ui_routes=()))
    assert rows, rows
    assert all(r.status == jh.CHECK_BLOCKED for r in rows), [_blob(r) for r in rows]
    assert "预算" in _blob(rows[0]), _blob(rows[0])
    assert app.requests == [], [f"{r.method} {r.url.path}" for r in app.requests]


def test_breadth_budget_zero_blocks_the_remaining_rows_instead_of_omitting_them() -> None:
    """`budget_s=0` 的形状必须是**每行都在、每行都是 BLOCKED（预算耗尽）**，不是"没跑"。
    少了这一条，"预算停下来的行"与"执行器漏掉的行"在台账里就分不开 —— 而后者是 R-H18 的期望集
    要抓的病，前者是本轮自己的口径。行名与 plan 一字不差，且一个请求都不发。"""
    routes = _breadth_routes()
    plan = jh.breadth_plan(routes, ui_routes=("/api/v1/projects/",))
    jh._RUNTIME["admin_token"] = "tok-admin"
    app = _FakeApp(openapi_routes=routes)
    rows = jh.run_breadth(_client(app), plan=plan, budget_s=0.0)
    assert [r.name for r in rows] == [n for n, _ in plan] + [jh.BREADTH_SUMMARY], [r.name for r in rows]
    budgeted = [r for r in rows if r.name != jh.BREADTH_SUMMARY]
    assert budgeted and all(r.status == jh.CHECK_BLOCKED for r in budgeted), [_blob(r) for r in budgeted]
    assert all("预算耗尽" in _blob(r) for r in budgeted), [_blob(r) for r in budgeted][:2]
    assert app.requests == [], [f"{r.method} {r.url.path}" for r in app.requests]


def test_breadth_has_no_dead_concurrency_constant_but_the_sleep_is_consumed() -> None:
    """R-H20 的死数据规矩：`BREADTH_CONCURRENCY` 没有消费者（正文自己也不起线程）→ 不许存在；
    `BREADTH_SLEEP_S` 有消费者（`run_breadth` 每行之后节流）→ 必须真的被读。
    反向的一半也要断：把 sleep 从循环里摘掉，这条必须红（否则"节流"又只是一句注释）。

    "为什么不并发"那句**理由**必须落在消费者身上，而且要带得出那个原因的名字：
    只断 `docstring 里有"串行"两个字` 是装饰 —— 本轮变异 B3 实测抓到过一次，
    因为第一行摘要里也有"串行"，把整段理由删掉这条仍然绿（本项目第七次同款病）。
    """
    assert not hasattr(jh, "BREADTH_CONCURRENCY"), "零消费者的死数据又回来了（R-H20）"
    source = (REPO / "scripts" / "run_human_journey.py").read_text(encoding="utf-8")
    assert source.count("BREADTH_SLEEP_S") >= 2, "定义之外没人读它 —— 又成了印了但不判的死数据"
    doc = jh.run_breadth.__doc__ or ""
    assert "串行" in doc, "串行这件事要写在消费者身上，不是写在常量上"
    assert "RateLimiterMiddleware" in doc, (
        "只写『串行』两个字不是理由：理由必须点出那个中间件的名字，"
        "否则把整段解释删掉这条判据也不会红（变异 B3 实测）")
    assert "app/core/limiter.py" in doc, "R-H20 要求这条理由是实测出来的，不是抄的说法"


def test_breadth_floor_verdict_names_the_routes_and_the_derived_rows() -> None:
    """R-H18.2：**这一条是整个任务最容易说谎的地方** —— 期望集如果来自"openapi 读回什么"，
    一次 500、一次限流、一次空返回都会把期望集缩小，台账于是"期望 = 实发"双双绿。
    所以路由读回空、或派生行数低于地板值时，`breadth_summary` 必须 **FAIL**，
    而且判词要原文带上"openapi 读回来 N 条路由 / 派生 M 行"。"""
    routes = _breadth_routes()
    plan = jh.breadth_plan(routes, ui_routes=("/api/v1/projects/",))
    jh._RUNTIME["admin_token"] = "tok-admin"
    low = jh.run_breadth(_client(_FakeApp(openapi_routes=routes)), plan=plan,
                        routes_count=0, budget_s=1e9)
    blob = _blob(low[-1])
    assert low[-1].status == jh.CHECK_FAIL, blob
    assert "读回来 0 条路由" in blob, blob
    assert f"派生 {len(plan)} 行" in blob, blob

    enough = jh.run_breadth(_client(_FakeApp(openapi_routes=routes)), plan=plan,
                            routes_count=len(_live_routes()), budget_s=1e9)
    assert enough[-1].status != jh.CHECK_BLOCKED, _blob(enough[-1])


def test_breadth_floor_constant_is_measured_not_guessed() -> None:
    """地板值必须**先测后定**（R-H18.2 与 R-H24 同一条规矩）：它不许高于本轮实测的派生行数，
    否则每次真跑都红 = 判据在跟自己吵架。

    本轮 Item 4 / R-H38 把这条的**上界那一半摘掉**（原先还夹一句"地板不得低于实测的一半"）。
    摘的理由不是嫌它烦：那条自证把常数钉死在**今天的测量**上，于是"产品长了一个域"就变成
    "套件坏了" —— 而 R-H18.2 只要的是一个 measured 的**下界**。R-H38 同时裁定**不做配置位**：
    地板值继续写死，"一次都没派生出来"那一族仍由 refusal 支走 BLOCKED、由 `_breadth_summary`
    的地板支走 FAIL。判据语义面（变大不许红、变小必须红）在本文件下面那条
    `test_breadth_floor_is_a_lower_bound_only_and_a_grown_product_stays_green` 里钉。

    实测锚点（2026-10-22 本轮，工件 .superpowers/evidence/t6_controller_verify2.txt）：
    活的 openapi 派生 **84 行** = 28 个域 × 3 行，地板值 42 = 当时取的一半；
    这一句只作为**注释里的历史数**保留，不再是判据。
    """
    live_plan = jh.breadth_plan(_live_routes(), ui_routes=jh.frontend_api_routes()[0])
    assert jh.BREADTH_MIN_PLAN_ROWS <= len(live_plan), (jh.BREADTH_MIN_PLAN_ROWS, len(live_plan))


# ── 本轮修复 F1（Important 1）：第三查的"路径存在但没有 GET"不许再并进"缺陷线索"那一句 ──


def test_ui_gap_causes_are_separated_only_an_absent_path_is_a_lead() -> None:
    """R-H15 的原话就是"混成一句就是造出一条没发生过的缺陷"，而本轮真跑混的规模由控制器量在
    盘上：`t6_controller_verify2.txt` × `t6_openapi.json` → 这句 **43 条 = 12 条真缺失 +
    31 条路径确实在 openapi 里、只是只有 POST**（`/api/v1/bank-flow/import`、
    `/api/v1/rules/match`、`/api/v1/documents/parse` 那一族），于是台账每轮产出 **31 条
    没发生过的产品线索**，其中 13 条挂在 PASS 行的 hint 上。两个方向都钉：
      * POST-only 那一条：不许出现"缺陷线索"四个字，但事实要说全（路径在、声明的方法、没有 GET）；
      * 真缺失那一条：**仍然**要带那四个字 —— 为了少印而把真线索抹成中性事实是反方向的谎。
    另一半钉 BLOCKED 行的 hint：一行的缺口里**一个真缺失都没有**时，那一行不许自称"这一行是缺陷线索"。
    """
    routes = [("GET", "/api/v1/projects/"), ("POST", "/api/v1/projects/"),
              ("GET", "/api/v1/documents/"), ("POST", "/api/v1/documents/"),
              ("POST", "/api/v1/documents/parse")]
    ghost = "/api/v1/never-listed/thing"
    ui = ("/api/v1/projects/", "/api/v1/documents/", "/api/v1/documents/parse", ghost)
    plan = dict(jh.breadth_plan(routes, ui_routes=ui))
    mark = jh.BREADTH_UI_LEAD_MARK
    ui_row = f"{jh.BREADTH_PREFIX}{jh.BREADTH_SEP}/api/v1/documents{jh.BREADTH_SEP}{jh.BREADTH_SUFFIX_UI}"
    doc_notes = [note for method, note in plan[ui_row] if method == jh.BREADTH_GAP_METHOD]
    post_only = [n for n in doc_notes if "/api/v1/documents/parse" in n]
    assert len(post_only) == 1, doc_notes
    assert mark not in post_only[0] and "缺陷线索" not in post_only[0], post_only[0]
    assert "POST" in post_only[0] and "没有 GET" in post_only[0], post_only[0]
    # 只准说自己量到的：openapi 声明了哪些方法 = 量过；**前端用什么方法调它 = 没量**
    # （派生表 `_FRONTEND_CALL_RE` 只捕路径不捕方法）。旧版印"前端就是按 POST 调它、
    # 方法点对了就点得动"，两句都没量过 ⇒ 独立复审 R3 I-2。钉三面：不许复原那两句、必须交代没量。
    assert "点得动" not in post_only[0], post_only[0]
    assert "前端就是按" not in post_only[0], post_only[0]
    assert "没量" in post_only[0], post_only[0]
    ghost_row = jh._breadth_name(jh._domain_of(ghost), jh.BREADTH_SUFFIX_UI)
    ghost_notes = [note for method, note in plan[ghost_row] if method == jh.BREADTH_GAP_METHOD]
    assert any(mark in n and ghost in n for n in ghost_notes), ghost_notes

    # hint 那一半：缺口里全是 POST-only 的行不许自称缺陷线索；含真缺失的那一行仍然要自称
    jh._RUNTIME["admin_token"] = "tok-admin"
    only_post = dict(jh.breadth_plan(routes, ui_routes=("/api/v1/documents/parse", ghost)))
    rows = {r.name: r for r in jh.run_breadth(_client(_FakeApp(openapi_routes=routes)),
                                              plan=list(only_post.items()))}
    blocked_doc = rows[ui_row]
    assert blocked_doc.status == jh.CHECK_BLOCKED, _blob(blocked_doc)
    assert "缺陷线索" not in _blob(blocked_doc), _blob(blocked_doc)
    assert "/api/v1/documents/parse" in _blob(blocked_doc), _blob(blocked_doc)
    blocked_ghost = rows[ghost_row]
    assert blocked_ghost.status == jh.CHECK_BLOCKED, _blob(blocked_ghost)
    assert mark in blocked_ghost.detail, _blob(blocked_ghost)
    assert any("这一行是缺陷线索" in h for h in blocked_ghost.hints), blocked_ghost.hints


def test_no_defect_lead_names_a_path_the_live_openapi_actually_has() -> None:
    """同一件事在**活的表**上的账目式判据（真靶就在这一族，合成表只是它的形状）。
    规矩写成一条双向式：凡条目点名的那条路径（`前端调 <路径>，`）——
      * 路径在活的 openapi 里 → 这一条**不许**带"缺陷线索"；
      * 路径不在活的 openapi 里 → 这一条**必须**带"缺陷线索"（不许为了少印把真线索改中性）。
    两个计数都断非零：线索数归零 = 判词面被删空也算绿（装饰）；事实数归零 = POST-only 那一族
    又被整条丢弃 = 回到 R-H15 抓过的"静默丢弃"。数本身不钉死（R-H24：只准印本轮实测的数）。"""
    routes = _live_routes()
    ui_paths, refusal = jh.frontend_api_routes()
    assert refusal == "", refusal
    present = {p for _m, p in routes}
    notes = [note for _name, requests in jh.breadth_plan(routes, ui_routes=ui_paths)
             for method, note in requests if method == jh.BREADTH_GAP_METHOD]
    checked = 0
    for note in notes:
        for path in re.findall(r"前端调 (\S+?)，", note):
            checked += 1
            if path in present:
                assert jh.BREADTH_UI_LEAD_MARK not in note, (path, note)
            else:
                assert jh.BREADTH_UI_LEAD_MARK in note, (path, note)
    assert checked, "整批缺口条目里一条点名路径的都没有 —— 这条判据退化成空真"
    leads = [n for n in notes if jh.BREADTH_UI_LEAD_MARK in n]
    facts = [n for n in notes if "没有 GET" in n and jh.BREADTH_UI_LEAD_MARK not in n]
    assert leads, "活的表上一条真缺失都指不出来 —— 判词面被删空了，这条判据就没牙了"
    assert facts, "『路径在、但没有 GET』那一族又被并进线索、或者被整条丢了"


# ── 本轮修复 F2（Important 2）：小计行要报覆盖率与同因族，不许只报 plan 侧行数 ──


def _breadth_clicking_rows(plan: list[tuple[str, list[tuple[str, str]]]]) -> list[str]:
    """本用例**自己数**的"这一行会发一个 GET"：`:read` 有候选的行 + `:ui_source` 有可点命中的行。

    口径写在测试这一侧（不调生产里的 `_breadth_http_status`），否则"用被测函数验被测函数"
    会让这条判据退化成装饰 —— 覆盖率那几个数必须由输入的已知混合算出来。
    """
    out = []
    for name, requests in plan:
        if not requests or requests[0][0] != "GET":
            continue
        if name.endswith(jh.BREADTH_SEP + jh.BREADTH_SUFFIX_READ) \
                or name.endswith(jh.BREADTH_SEP + jh.BREADTH_SUFFIX_UI):
            out.append(name)
    return out


@pytest.mark.parametrize(
    ("list_shape", "reading", "throttled"),
    (("items_total", "all", 0), ("throttled_429", 0, "all")),
    ids=("GET 全答 200", "GET 全被限流闸挡下"),
)
def test_breadth_summary_reports_coverage_not_only_plan_row_counts(
    list_shape: str, reading: object, throttled: object
) -> None:
    """复审 Important 2：`breadth_summary` 过去只印 plan 侧的 per-suffix 行数，于是读者从
    `ui_source=19` 得出"第三查有 19 行"，而本轮真跑的读数是 19 行里**只有 7 行拿到 HTTP 200**
    （9 行拿 429 却按 §6.3 的唯一判据计入 PASS=42，3 行 BLOCKED）；23 行 read FAIL 里
    16 行同因限流、6 行同因选点。**档位**因此既不能读成"42 件事验证过"也不能读成"30 个产品缺陷"，
    而旧小计行没有一句话说明这一点。这条判据把那几个数钉在**注入出来的已知混合**上：
    两头（全 200 / 全 429）各钉一次，只断一头就是装饰；档位本身一个都不动。"""
    routes = _breadth_routes()
    ui_paths = ("/api/v1/projects/", "/api/v1/state/current")
    plan = jh.breadth_plan(routes, ui_routes=ui_paths)
    clicking = _breadth_clicking_rows(plan)
    ui_clicking = [n for n in clicking if n.endswith(jh.BREADTH_SEP + jh.BREADTH_SUFFIX_UI)]
    want_reading = len(clicking) if reading == "all" else int(str(reading))
    want_throttled = len(clicking) if throttled == "all" else int(str(throttled))
    want_ui = len(ui_clicking) if reading == "all" else 0
    assert clicking and ui_clicking, (clicking, ui_clicking)

    jh._RUNTIME["admin_token"] = "tok-admin"
    rows = jh.run_breadth(_client(_FakeApp(openapi_routes=routes, list_shape=list_shape)), plan=plan)
    blob = _blob(rows[-1])
    assert rows[-1].name == jh.BREADTH_SUMMARY
    assert f"真拿到产品读数(2xx)={want_reading} 行" in blob, (list_shape, blob)
    assert f"被每 IP 限流闸决定(429)={want_throttled} 行" in blob, (list_shape, blob)
    assert f"第三查看到真实数据={want_ui} 行" in blob, (list_shape, blob)
    # 四档相加 = 行数（这一串必须互相排他，否则"覆盖率"又是一个可以被拼出来的数）
    assert f"四档相加={len(rows) - 1} 行" in blob, blob
    # 覆盖率这一句必须与档位分开说：PASS 的个数不等于验证过的件事数
    assert "档位" in blob and "不是覆盖率" in blob, blob


def test_breadth_summary_counts_the_selection_family_and_the_row_carries_it() -> None:
    """同因族之二：6 行 read FAIL 是 **HUSH 自己的选点口径**（`_free_routes` 段数最少→字典序）
    挑到了对象端点造成的（登记 F-30），旧台账把这 6 行与 16 行限流一起摊进"FAIL=30"里，
    读者只能读成"30 个产品缺陷"。这一条三面都钉：
      * 行自己：`detail`（不是只有 hint）里要点名 `巡检选点规则` 与那个登记号 —— 机读台账才读得到；
      * 小计行：`由巡检选点规则造成=N 行` 的 N 必须等于本用例按 plan 自己数出来的会发 GET 的行数；
      * 排他面：GET 回的是正常列表（items+total）时，那一族一行都不许有 —— 否则这句又变成套话。
    """
    routes = _breadth_routes()
    plan = jh.breadth_plan(routes, ui_routes=("/api/v1/projects/",))
    jh._RUNTIME["admin_token"] = "tok-admin"
    rows = jh.run_breadth(_client(_FakeApp(openapi_routes=routes, list_shape="object_no_items")), plan=plan)
    want = [n for n in _breadth_clicking_rows(plan) if n.endswith(jh.BREADTH_SEP + jh.BREADTH_SUFFIX_READ)]
    blob = _blob(rows[-1])
    assert f"由{jh.BREADTH_SELECTION_MARK}造成={len(want)} 行" in blob, (want, blob)
    named = [row for row in rows
             if row.name != jh.BREADTH_SUMMARY and jh.BREADTH_SELECTION_MARK in row.detail]
    assert sorted(row.name for row in named) == sorted(want), [row.name for row in named]
    for row in named:
        assert "F-30" in row.detail and row.status == jh.CHECK_FAIL, _blob(row)

    ok_rows = jh.run_breadth(_client(_FakeApp(openapi_routes=routes, list_shape="items_total")), plan=plan)
    ok_blob = _blob(ok_rows[-1])
    assert f"由{jh.BREADTH_SELECTION_MARK}造成=0 行" in ok_blob, ok_blob
    assert not [r for r in ok_rows if r.name != jh.BREADTH_SUMMARY
                and jh.BREADTH_SELECTION_MARK in r.detail], \
        [r.name for r in ok_rows if jh.BREADTH_SELECTION_MARK in r.detail]


# ── 本轮修复 F3（Important 3 + Minor 5 + R-H37）：归因进 detail、三查同一句、每行带复现命令 ──


def test_breadth_429_attribution_is_one_sentence_in_all_three_checks_and_lives_in_detail() -> None:
    """复审 Important 3 / Minor 5：同一次 429、同一个根因，三查**三种说法** ——
    查1 与查3 只写在 hint（而 `_emit --json` 过去只出 name/status/detail，机读台账里一个字都没有），
    查2 那 15 行 BLOCKED 连"限流闸"和"HUSH 自己这一趟 100 多次请求"都没点名，只说"被别的栅栏拦下"。
    这一条钉三面：
      * 三查的判词里出现的是**同一个字面**（`BREADTH_LIMITER_ATTRIBUTION`，不是"意思差不多"）；
      * 它在 `detail` 里，不在只有 hint 的位置 —— 只看 `--json` 的读者也读得到；
      * **归因统一不等于档位统一**：查1 仍 FAIL、查3 仍 PASS、查2 仍 BLOCKED（本轮没重分类任何东西）。
    排他面照旧：404 那一行不许带这句，否则这句又变成到处贴的套话。
    """
    routes = _breadth_routes()
    plan = jh.breadth_plan(routes, ui_routes=("/api/v1/projects/",))
    jh._RUNTIME["admin_token"] = "tok-admin"
    rows = {r.name: r for r in jh.run_breadth(
        _client(_FakeApp(openapi_routes=routes, list_shape="throttled_429",
                         unauth_write_status=429)), plan=plan)}
    read = rows["breadth:/api/v1/projects:read"]
    ui = rows["breadth:/api/v1/projects:ui_source"]
    unauth = rows["breadth:/api/v1/projects:unauth_write"]
    for row in (read, ui, unauth):
        assert jh.BREADTH_LIMITER_ATTRIBUTION in row.detail, _blob(row)
    assert (read.status, ui.status, unauth.status) == (jh.CHECK_FAIL, jh.CHECK_PASS, jh.CHECK_BLOCKED), \
        (_blob(read), _blob(ui), _blob(unauth))

    others = {r.name: r for r in jh.run_breadth(
        _client(_FakeApp(openapi_routes=routes, list_shape="not_found_404")), plan=plan)}
    assert jh.BREADTH_LIMITER_ATTRIBUTION not in _blob(others["breadth:/api/v1/projects:read"]), \
        _blob(others["breadth:/api/v1/projects:read"])


def test_breadth_rows_carry_the_copy_paste_command_that_produced_them() -> None:
    """spec §8 六段格式的第一段（现象 = 可复制命令）过去在 84 行巡检行上**一行都没有**
    （复审在控制器工件 `t6_controller_verify2.txt` 里数到 `$` 开头的复现行 10 条，全是旅程行；
    23 条巡检 FAIL 行零复现命令）。R-H37 裁定本轮补齐，且必须与 `--json` 的形状改动同批落地。
    三面：每行都有命令；点击行的命令就是那一次点击的方法与路径；
    不点击的行（没有候选 / 无 UI 入口）给"重跑派生"那条 —— 它们说的是两张表之间的集合关系，
    编一条点不动的 curl 就是假复现。最后一条是口令红线：命令里只准出现 `<token>` 占位。"""
    routes = _breadth_routes()
    plan = jh.breadth_plan(routes, ui_routes=("/api/v1/projects/", "/api/v1/state/current"))
    jh._RUNTIME["admin_token"] = "tok-admin"
    rows = jh.run_breadth(_client(_FakeApp(openapi_routes=routes)), plan=plan)
    assert all(r.command for r in rows), [r.name for r in rows if not r.command]
    by_name = {r.name: r for r in rows}
    assert by_name["breadth:/api/v1/projects:read"].command.startswith("GET {base}/api/v1/projects/"), \
        by_name["breadth:/api/v1/projects:read"].command
    unauth = by_name["breadth:/api/v1/projects:unauth_write"].command
    assert unauth.startswith("POST {base}/api/v1/projects/") and "不带" in unauth, unauth
    assert by_name["breadth:/api/v1/projects:ui_source"].command.startswith("GET {base}"), \
        by_name["breadth:/api/v1/projects:ui_source"].command
    # workpapers 这一域没有无路径参数的写候选 → 那一行一行都不发 → 复现命令只能是重跑派生
    no_write = jh._breadth_name("/api/v1/workpapers", jh.BREADTH_SUFFIX_UNAUTH_WRITE)
    no_ui = jh._breadth_name("/api/v1/workpapers", jh.BREADTH_SUFFIX_NO_UI)
    for name in (no_write, no_ui, jh.BREADTH_SUMMARY):
        assert by_name[name].command == jh.BREADTH_PLAN_REPRO_COMMAND, (name, by_name[name].command)
    assert "<token>" in by_name["breadth:/api/v1/projects:read"].command,         by_name["breadth:/api/v1/projects:read"].command
    for row in rows:
        assert "tok-admin" not in row.command, row.command


# ── 本轮修复 F4：Item 4（地板只钉下界）+ Minor 10/11/12 ──


def _grown_routes(n: int) -> list[tuple[str, str]]:
    """合成 **n 个域**的路由表（每域 GET+POST 各一条、且都能进第三查）：
    `breadth_plan` 对每一个域固定产 3 行，所以行数 = 3n。产品"多长出一个域"就是这里的 n+1。"""
    return [(method, f"/api/v1/mod{index:03d}/")
            for index in range(n) for method in ("GET", "POST")]


def test_breadth_floor_is_a_lower_bound_only_and_a_grown_product_stays_green() -> None:
    """Item 4 / R-H38：那条常量自证过去把地板**双边**夹住（既 ≤ 本轮实测派生行数、又 ≥ 实测的一半）。
    今天实测 84 行，于是 42 >= 84//2 正压在边界上 —— 产品只要**新增一个域**（+3 行 → 87），
    这条常驻判据就红，而红的原因是"夹具常量需要重新锚定"，不是产品坏了。
    R-H18.2 只要的是"用实测数钉一个**下界**地板"，上界那一半是实现自己加的，
    效果就是把 R-H19 刚刚结束的那类"每长一次就得回来改一个数"的 chore 搬了回来。三面都钉：
      * 语义面：87 行的 plan **不许**因为地板而 FAIL；39 行的 plan **必须** FAIL 并被点名（地板仍有牙）；
      * 形状面：那条常量自证的源码里不许再出现上界那一半的比较；
      * 下界仍在：地板 ≤ 活的表派生出来的行数，这一句一个字都没松（R-H38：也不做配置位）。
    """
    # 只扫**那一条自证自己的函数体**：整份文件里到处是 "len(live_plan)"，
    # 而且本条判据的断言字面也在文件里 —— 扫整份文件等于自己抓自己（本项目第六次同款空真）。
    from inspect import getsource

    floor_source = getsource(test_breadth_floor_constant_is_measured_not_guessed)
    assert ">= len(live_plan)" not in floor_source, "地板又被夹上界了（R-H18.2 只要 measured 下界）"
    assert "<= len(live_plan)" in floor_source,         "下界那一半被摘掉了 —— 这条自证又变成可以随便调大地板的装饰"

    routes = _grown_routes(29)
    grown = jh.breadth_plan(routes, ui_routes=tuple(path for _m, path in routes))
    assert len(grown) == 87, len(grown)
    jh._RUNTIME["admin_token"] = "tok-admin"
    rows = jh.run_breadth(_client(_FakeApp(openapi_routes=routes)), plan=grown,
                          routes_count=len(routes), budget_s=1e9)
    blob = _blob(rows[-1])
    assert "地板判定 FAIL" not in blob, blob
    # 复审抓的"永真断言"（原来那句 `A not in blob or B not in blob` 的右半边在上一行已断过 ⇒ 整句恒真）。
    # 换成一条**会咬的正面断言**：小计行必须真的报出自己数到的行数（它不报就是没跑/没算）。
    assert f"{len(grown)} 行" in blob, blob

    small = jh.breadth_plan(_grown_routes(13), ui_routes=())
    assert len(small) == 39, len(small)
    low = jh.run_breadth(_client(_FakeApp(openapi_routes=_grown_routes(13))), plan=small,
                         routes_count=len(_grown_routes(13)), budget_s=1e9)
    low_blob = _blob(low[-1])
    assert low[-1].status == jh.CHECK_FAIL, low_blob
    assert "地板判定 FAIL" in low_blob and "派生 39 行" in low_blob, low_blob


def test_breadth_read_labels_the_response_in_chinese_not_the_internal_suffix() -> None:
    """Minor 11：读查过去把**内部后缀名**当人类标签喂给 `_rows_of`，判词于是长成
    「GET /api/v1/health/ 的 read的响应里没有 items 这个键」—— 中文台账里混进一个英文内部名，
    本轮真跑有 6 行是这个形状。两面钉：那个拼接字面不许再出现，
    而标签还得带着方法与路径（读者要能知道是哪一条请求被解析不出来）。"""
    client, _app = _breadth_client(list_shape="object_no_items")
    row = jh.breadth_read(client, "/api/v1/health/")
    blob = _blob(row)
    assert "read的" not in blob and "的 read" not in blob, blob
    assert "GET /api/v1/health/" in blob and "items" in blob, blob
    assert jh.BREADTH_READ_LABEL in blob, blob


def test_breadth_unauth_redirect_is_no_judgeable_shape_not_a_product_defect() -> None:
    """Minor 12：未授权的写被 **3xx** 重定向时，共用表 `_rejection_verdict` 因为 body 不是 JSON
    给 `not_json` → 这一行变成 FAIL「拒绝响应不是 JSON（HTML/裸堆栈）」。可重定向压根没有拒绝信封可判：
    这一查**没有可判的形状**，属 BLOCKED 那一族。今天这个形状是给一次重定向编出一条
    "产品说不清"的病 —— 与本轮 Item 1 同族（报了一条没发生的缺陷），只是换了一扇门。
    反方向也必须钉住：401 却回 HTML 是**真拒绝、真不成形**，那一支仍然是 FAIL ——
    把 4xx 一起放宽就是拿修 bug 当遮羞布。共用表本身一个字都不改（它还有三个更早的调用方）。"""
    client, _app = _breadth_client(unauth_write_status=307)
    row = jh.breadth_unauth(client, "POST", "/api/v1/projects/")
    blob = _blob(row)
    assert row.status == jh.CHECK_BLOCKED, blob
    assert "重定向" in blob and "没有可判的形状" in blob, blob
    assert "不是 JSON" not in blob, blob

    html, _app2 = _breadth_client(unauth_write_status=401, unauth_write_shape="html")
    real_reject = jh.breadth_unauth(html, "POST", "/api/v1/projects/")
    assert real_reject.status == jh.CHECK_FAIL, _blob(real_reject)
    assert "不是 JSON" in _blob(real_reject), _blob(real_reject)


def test_breadth_plan_never_emits_an_empty_ui_row_so_the_deleted_branch_stays_unreachable() -> None:
    """Minor 10：`_breadth_row` 里那条 `:ui_source` 空用表分支（判词还带一个问号"派生表为空？"）
    在 `breadth_plan` 的形状下**不可达** —— 每个有 UI 的域至少产一条可点 GET 或一条缺口点名。
    死分支留在代码里会让读者以为"这一行有可能是空的"，而它恰恰是 R-H15 不允许的那种状态。
    这条把不变式钉成活的：在**活的表**与在"只有模板/只有 POST-only"的合成表上都成立 ——
    于是那条分支被删掉之后，台账仍然不会有"这一行什么也没说"的位置。"""
    routes = _live_routes()
    ui_paths, refusal = jh.frontend_api_routes()
    assert refusal == "", refusal
    for name, requests in jh.breadth_plan(routes, ui_routes=ui_paths):
        if name.endswith(jh.BREADTH_SEP + jh.BREADTH_SUFFIX_UI):
            assert requests, (name, "第三查的这一行既没有可点的 GET，也没有要点名的缺口 —— 静默丢弃")
    post_only = jh.breadth_plan([("GET", "/api/v1/documents/"), ("POST", "/api/v1/documents/parse")],
                                ui_routes=("/api/v1/documents/parse",))
    for name, requests in post_only:
        if name.endswith(jh.BREADTH_SEP + jh.BREADTH_SUFFIX_UI):
            assert requests, name


def _ui_shape_client(status: int, message: str):
    """只回答一个状态码的最小假服务端（给"归因句子按状态码选"那条判据用）。"""
    payload = {"code": status, "message": message, "data": None}
    return jh.hush_client.JourneyClient(
        "http://fake-hush.test",
        transport=httpx.MockTransport(lambda request: httpx.Response(status, json=payload)))


def test_breadth_ui_gloss_names_only_the_status_that_actually_happened() -> None:
    """PASS 那句解释**只许说这一行自己那个状态码**（复审新发现：404 的行 detail 里含 "429"）。

    上一轮把"（429 = …，404 = …）"两句一起写进 `detail`，于是任何"按 detail 含 429 数行"的口径
    都会把一条 404 的 `:ui_source` 行数进限流族 —— **数错比少写更糟**，而这一族行数是台账自己印的。
    两面各钉一次：404 不许带 429、429 不许带 404，且两边都必须仍然说出"没看到真实数据"。
    """
    jh._RUNTIME["admin_token"] = "tok-admin"        # 没 token 时这一查是 BLOCKED（前置缺失），先给上
    four_oh_four = jh.breadth_ui_source(_ui_shape_client(404, "项目不存在"), "/api/v1/projects/nope")
    blob = _blob(four_oh_four)
    assert four_oh_four.status == jh.CHECK_PASS, blob          # §6.3 唯一判据：不 500
    assert "404" in four_oh_four.detail, blob
    assert "429" not in four_oh_four.detail, four_oh_four.detail
    assert "没看到" in four_oh_four.detail or "没跑到那个形状" in four_oh_four.detail, blob
    # 解释也得是量过的样子（独立复审 R3 I-1）：这一行的路径**是从活的 openapi 的 GET 集挑出来的**，
    # 所以旧版那句"404 = 活的 openapi 里没有这一条路径"是自我矛盾——它把另一族（缺口行）的成因
    # 贴到了自己脸上。钉"必须说 GET 集" + "不许说没有这一条"。
    assert "GET 集" in four_oh_four.detail, four_oh_four.detail
    assert "没有这一条" not in four_oh_four.detail, four_oh_four.detail

    throttled = jh.breadth_ui_source(_ui_shape_client(429, "Too Many Requests"), "/api/v1/projects/")
    assert throttled.status == jh.CHECK_PASS, _blob(throttled)
    assert "429" in throttled.detail, throttled.detail
    assert "路径不存在" not in throttled.detail, throttled.detail
    assert "限流闸" in throttled.detail, throttled.detail       # 归因进判词（Important 3）

    # 第三种状态码那一支（R3 M-2）：它过去**一条判据都没有**，把文案换成"被限流闸挡在门外"
    # 全量 343 条照样绿 —— 而那正是 F6 item 2 要根除的口径错（把 422/405 数进限流族）。
    other = jh.breadth_ui_source(_ui_shape_client(422, "unprocessable"), "/api/v1/projects/")
    assert other.status == jh.CHECK_PASS, _blob(other)
    assert "限流" not in other.detail, other.detail
    assert "404" not in other.detail and "429" not in other.detail, other.detail
    assert "既不是 200 也不是 5xx" in other.detail, other.detail


def test_breadth_redirect_row_only_says_what_it_read() -> None:
    """3xx 那一支不许再断言"body 是空的"—— 它过去从没读过 body（复审新发现，与 Important 1 同源）。

    两面：空 body 时可以说"body 为空"；**带 body** 时必须把读到的东西说出来，
    而不是继续印一句自己没量过的话。
    """
    empty = jh.hush_client.JourneyClient(
        "http://fake-hush.test", transport=httpx.MockTransport(
            lambda request: httpx.Response(307, headers={"location": "/login"})))
    row = jh.breadth_unauth(empty, "POST", "/api/v1/projects/")
    assert row.status == jh.CHECK_BLOCKED, _blob(row)
    assert "body 为空" in row.detail, row.detail

    with_body = jh.hush_client.JourneyClient(
        "http://fake-hush.test", transport=httpx.MockTransport(
            lambda request: httpx.Response(307, text="MOVED-BODY-MARKER",
                                           headers={"location": "/login"})))
    second = jh.breadth_unauth(with_body, "POST", "/api/v1/projects/")
    assert second.status == jh.CHECK_BLOCKED, _blob(second)
    assert "MOVED-BODY-MARKER" in second.detail, second.detail
    assert "body 为空" not in second.detail, second.detail


# ════════════════ Task 8 / U4：真人照 shipped 的 start.bat 与 `.env.example` 起这台机器 ════════════════
#
# 这一族判据断的都是**文件本身的形状**（read_text → 解析 → 比），不是任何在跑的服务。
# "为什么不真跑 `start.bat`"分两段，别读成一条：
#   * **写这条判据时**（A/B/C 未拍板）：`start.bat` 会以 development 形态连**原件库**
#     `data/audit.db`，而 `app/main.py:57-58` 启动时调 `ensure_default_admin`，后者在哈希不匹配时
#     （`app/scripts/bootstrap.py:54-65`，本机 `data/.generated_admin_password` 当时正是那份
#     22 字节轮转值）直接重写 admin 的哈希 ⇒ 钉着那个 md5 的各处跟着红，其中两处是活断言
#     （`scripts/hush_server.py:65` 与 `tests/test_hush_server.py:668`）。
#   * **决策 A 执行之后**（2026-10-23）：上面那条"一起来就重写"的前提**已经没了**（口令与库内哈希
#     现在匹配，取证见 `docs/OPERATIONS.md` §0.7）⇒ 但这一族判据仍然留在文本层，理由换成了更前面那条：
#     把服务指到原件库就是这套判据要防的动作（`data/audit.db` 永远不是靶），而"纯启动、不登录
#     到底会不会写那张库"我没有实测过 ⇒ 不许拿"A 做完了"当连原件库的许可证。
#     真跑证据走 §0.2 那条副本库路径（工件 `.superpowers/t8/t8_boot_witness.txt`）。
# 这里从前写的"钉住它的 7 个文件 / 11 处（R-H44）"是**手挑文件清单的长度**，不是仓库里的数，
# 数量口径一律指向 `docs/OPERATIONS.md` §0.7 的四类表，本注释不复述任何"多少处"。
# 所以"照抄就起不来"这一族缺陷只能在这里钉死，且必须在**文本层**钉死。


def _active_env_lines(text: str) -> dict[str, str]:
    """`.env.example` 里**生效**的键值对（跳过空行与 `#` 注释；不做 `${VAR}` 展开）。

    F-9 与"照抄起得来"那两条共用这一个解析口 —— 两处各写一份"什么算生效行"，
    就是"注释态的 WORKERS 被当成生效行"那种自相矛盾的起点。
    """
    out: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        out[key.strip()] = value.strip()
    return out


def test_f9_env_example_does_not_advertise_a_rejected_workers_value() -> None:
    """F-9（护栏，**今天不红**）：`.env.example` 教人设 WORKERS=N，而代码在 SQLite 上拒绝 N>1
    （`app/main.py:296-312` 的 `resolve_worker_count` 直接 raise，处置文案就写着"单机 SQLite 请设
    WORKERS=1"）。文档给的方向和代码的拒斥互相打脸，就是"照做就起不来"的 P 类缺陷。

    口径要说实话（R-H34）：本文件所在仓库今天的 `.env.example` 里 `WORKERS=` 只有注释态
    （`# WORKERS=1`），生效行 0 条 ⇒ **这条今天是绿的，它不是本任务的改前红证据**，
    改前红由 `test_f11_…`①②与 `test_f10_…` 提供。它的存在意义是"模板不许**开始**教被代码
    拒绝的取值"，成立方式是被把 `# WORKERS=1` 改成 `WORKERS=4` 时它必须红（变异见
    task-8 报告 WI-2 的变异表，姿势是读字节→改→跑→写回→比 md5）。
    """
    text = (REPO / ".env.example").read_text(encoding="utf-8")
    active = [ln for ln in text.splitlines() if ln.strip().startswith("WORKERS=")]
    for line in active:
        value = line.split("=", 1)[1].strip()
        assert value in {"", "1"}, f".env.example 里生效的 {line!r} 会被 SQLite 策略拒绝（必须注释掉或写 1）"


def test_f9_env_example_boots_a_settings_when_copied_verbatim(tmp_path: Path, monkeypatch) -> None:
    """F-9 的第二问（R-H33 第 2 条裁定）：常驻判据要钉的是"**照抄这份模板起得来**"这个性质，
    而不是某个键值存在。

    现象（当场读文件可复核）：`.env.example` 生效的 `ENV=production` 走进
    `app/core/config.py:576-578` 那一支 —— 没有 `DEFAULT_ADMIN_PASSWORD` 就 raise，
    而模板里既没有这一行、也没告诉人要加它 ⇒ 真人 `copy .env.example .env` 之后
    **后端根本起不来**。（这条**今天就是红的**，它就是 R-H33 那个缺陷的改前红证据；
    brief 的 I 段只登记了 F-11①②/F-10 三条改前红，因为它当时只试跑了正文那两条 + F-11。）

    要说清的边界：生产分支里有两道 raise，真人先撞哪一道取决于本机 `data/.secret_key`
    在不在（`app/core/config.py:164-177`）—— 在那儿就先去管理员密码那道（`:576-578`），
    不在就先撞强密钥那道（`:174-177`）。**两支都是"照抄起不来"**，所以这条不许去猜
    异常文本里该出现哪个词，只断"构造成功、且落进 development 那一支"。

    姿势：把模板里**生效的行**原样喂进进程环境（这才叫"照抄"），只把三件与本缺陷无关的事换掉：
    `DATABASE_URL` 指向 tmp（构造会 mkdir 库的父目录，不许碰 `data/`）、两个指针文件
    （`data/.generated_admin_password` / `data/.secret_key`）改指 tmp（否则一次"读文档"的测试
    会写本机状态文件），并清掉 conftest 替全会话 setdefault 的 `DEFAULT_ADMIN_PASSWORD`
    （照抄模板的人环境里就是没有它）。
    """
    cfg = _config_module()
    template = _active_env_lines((REPO / ".env.example").read_text(encoding="utf-8"))
    assert template, ".env.example 一条生效行都没有 —— 那这条判据就成了空真"
    monkeypatch.setattr(cfg, "GENERATED_PASSWORD_FILE", tmp_path / ".generated_admin_password", raising=False)
    monkeypatch.setattr(cfg, "_SECRET_KEY_FILE", tmp_path / ".secret_key", raising=False)
    monkeypatch.delenv("DEFAULT_ADMIN_PASSWORD", raising=False)
    for key, value in template.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path / 'copy.db'}")
    cfg.get_settings.cache_clear()
    try:
        settings = cfg.Settings()
    except Exception as exc:  # noqa: BLE001 - 这里要的就是"照抄起不来"这句话本身
        raise AssertionError(
            f"照抄 .env.example 起不来：{type(exc).__name__}: {exc}\n"
            f"（模板生效行 ENV={template.get('ENV')!r} 且没有 DEFAULT_ADMIN_PASSWORD 那一行）"
        ) from exc
    assert settings.default_admin_password, "起来了却没有生效 admin 口令：真人仍然登不进去"
    assert not settings.is_production, (
        f"模板生效的 ENV={template.get('ENV')!r} 让照抄的人直接落进生产分支"
        "（真模型 key、CORS 收紧、两个必需 env 全都没给）—— 本机开发口径必须是 development")
    cfg.get_settings.cache_clear()


#: 模板里可能承载凭据的键（口径：**入库文件里只准出现"代码自己会拒绝的形状"**）。
_CREDENTIAL_KEYS = (
    "DEFAULT_ADMIN_PASSWORD", "SECRET_KEY", "DB_PASSWORD", "REDIS_PASSWORD",
    "GRAFANA_PASSWORD", "DEEPSEEK_API_KEY", "METRICS_TOKEN",
)


def test_f9_env_example_never_carries_an_active_credential_line() -> None:
    """F-9 的第三问（把上一条判据的另一半堵住）：`ENV=development` 之后，"照抄起得来"这条
    性质**最省事的满足方式**就是往 `.env.example` 里加一行能用的 `DEFAULT_ADMIN_PASSWORD=…` ——
    于是绿灯拿到了，凭据进了 `docs`/仓库同一级的入库文件，而这本子项目对凭证的口径是
    "只经进程环境给、不落任何会被归档的地方"（Python 侧为同一件事写了 `_boot_scrub_secrets`，
    G 段为同一件事禁止 OPERATIONS 贴口令字面量，Task 7 为同一件事删了 Playwright 那条
    会在红时外印口令的断言）。本条就是那条路的前栅栏。

    三面（缺一面就是空真）：
      * `DEFAULT_ADMIN_PASSWORD` 不许有**生效**行；
      * 七个凭据键里凡是生效行，值必须是 `app/core/config.py` 的 `_is_weak_secret()` 认出来的
        占位形状（或空值）—— 也就是"这一行永远不可能被当成真凭据用起来"。
        今天实测：`SECRET_KEY`/`DB_PASSWORD`/`REDIS_PASSWORD`/`GRAFANA_PASSWORD` 全是 `CHANGE_ME…`，
        `DEEPSEEK_API_KEY`/`METRICS_TOKEN` 是空值 ⇒ 这一面今天就是绿的（护栏，配变异才成立）；
      * 模板必须以**注释态的键定义**（`# KEY=`）告诉照抄的人 `DEFAULT_ADMIN_PASSWORD` 与
        `EMBEDDING_PROVIDER` 存在（R-H33 第 1 条）。散文里提一句不算 —— 那正是"看到了但不知道
        怎么取消注释"的形状。今天实测 `grep -c`：两个键各 **0** 处 ⇒ **这一面今天就是红的**，
        它与上面那条 bootability 一起构成本 WI 的改前红。
    """
    cfg = _config_module()
    text = (REPO / ".env.example").read_text(encoding="utf-8")
    active = _active_env_lines(text)
    assert active, ".env.example 一条生效行都没有 —— 这条判据正在空真"

    assert "DEFAULT_ADMIN_PASSWORD" not in active, (
        "模板里出现了生效的 DEFAULT_ADMIN_PASSWORD 行：那是把凭据写进入库文件，"
        "而它唯一的存在理由就是让 bootability 那条判据变绿")
    for key in _CREDENTIAL_KEYS:
        value = active.get(key)
        if value is None or value == "":
            continue
        assert cfg._is_weak_secret(value), (
            f".env.example 的 {key}= 是一行**能用**的凭据（代码不会拒绝它）："
            "入库文件里只准出现占位形状，真值只经进程环境给")

    comments = [ln.strip() for ln in text.splitlines() if ln.strip().startswith("#")]
    for key in ("DEFAULT_ADMIN_PASSWORD", "EMBEDDING_PROVIDER"):
        assert any(re.match(rf"^#\s*{key}\s*=", ln) for ln in comments), (
            f".env.example 里没有 `# {key}=` 这一行注释态模板（R-H33 第 1 条）："
            "照抄的人不知道这个键存在，也就不知道该给它")


def test_f10_start_bat_does_not_advertise_the_wrong_frontend_port() -> None:
    """F-10（改前红，R-H34/H 段）：start.bat 打印"前端已在 8080 启动"，而 vite 实为 5173
    （`frontend/vite.config.ts` 的 `port:`，2026-10-23 现量在 :113 —— 正文写的 :112 已漂，
    R-H25 改同文件 proxy 段时 +1，所以这里**按内容锚不锚行号**）。
    真人照提示去开 8080 只会看到一个空的端口 —— 这是"文档指错路"的缺陷。

    今天实测（`grep -c`）：`8080` 6 行、`8000` 8 行、`5173` **0 行**。
    这条只断"8080 不许再被宣传"（正文原文），"印出来的前端端口必须等于解析出来的 vite 端口"
    由 `test_f12_…` 断 —— 两条分工见 H 段：本条红的是文案，F-12 红的是"两处写"的那一处。
    """
    bat = (REPO / "start.bat").read_text(encoding="utf-8", errors="replace")
    vite = (REPO / "frontend" / "vite.config.ts").read_text(encoding="utf-8")
    advertised = set(re.findall(r"localhost:(\d+)", bat)) | set(re.findall(r"\b(8\d{3})\b", bat))
    real = re.search(r"port:\s*(\d+)", vite).group(1)
    assert "8080" not in advertised or real == "8080", f"start.bat 宣传 {sorted(advertised)}，vite 实际端口 {real}"


def test_f11_start_bat_never_falls_back_to_the_system_python() -> None:
    """F-11（改前红，R-H32）：start.bat 今天找不到 `.venv`（它只认 `venv`），于是"退去用系统 Python"并
    `pip install -r requirements.txt` 装进全局解释器 —— 本机实测：`venv` 不存在、`.venv` 存在，
    且 PATH 上的 python 是没有依赖的裸 3.13（`chromadb` 在 cp312/Windows 无 wheel，N64）。

    这条判据断的是**降级路径本身不许存在**：真人照提示点一次，代价是全局环境被动过，
    而这台机器上跑着别的 Python 项目。

    六条断言的分工（①②③ 是 brief A 段原文，②′③′④ 是本实现补的牙，每条都附变异实测）：
      ① "使用系统 Python" 不许出现（今天 1 处 ⇒ 红）；
      ② 必须提到 `.venv`（今天 0 处 ⇒ 红）；
      ②′ 但 ② 单独**咬不动**：实测 MUT-5（`.superpowers/evidence/t8_mut_5.txt`）把探测行
          `if exist ".venv\\Scripts\\activate.bat"` 换成只认 `venv` 之后 ①②③④ 全绿 ——
          `.venv` 这个词还留在错误分支的 echo 文案里。A 段要的是"探测两处都认"，
          所以这里断的是**存在性探测那一行**，不是"提没提过这个词"。
      ③ 老的 `venv\\Scripts\\activate.bat` 继续兼容（今天 2 处 ⇒ **这条是绿的**，它是护栏，
         防"改成只认 .venv"把老目录名的用户扔下；写这条时值里只能是**一个**反斜杠，
         两个反斜杠实测不命中 —— 那是红在自己的转义上而不是缺陷上，R-H47）；
      ③′ ③ 单独也**咬不动**：实测 MUT-3（`mut_3.txt`）把老目录名那一整行删掉后 ③ 仍然绿，
          因为 `"venv\\Scripts\\activate.bat"` 是 `".venv\\Scripts\\activate.bat"` 的**子串**。
          所以再断一次"带左引号的老目录名"，那一处才是真正的兼容分支。
      ④ 不许存在会被执行的 pip 安装**段**（不是"行"）：①②③ 只钉文案与目录名，把
         `pip install -r requirements.txt` 留着、只把 echo 改掉，①②③ 会一起绿而
         "动全局解释器"这件事原样发生（MUT-4 实测这条会红，`mut_4.txt`）。
         第二轮复审又打中两处（`echo … && pip install` 被 echo 豁免 = 假绿；
         `@echo` / `@rem` 被判成执行 = 假红）⇒ 现在按命令段判。
         **它是行内判据，不是行为级保证**。四条限制（行尾 `^` 续行不跟随、变量值不展开、
         跨文件 `call other.bat` 不追、只扫交给它的那一个文件）全文在 `startbat_exec_pip_lines`，
         并且**四条现在各有一条阴性用例钉着** —— 三条在 `PIP_SHAPES_DECLARED_BLIND`，
         第四条是 `test_f11_fourth_limitation_is_that_it_only_scans_the_file_it_is_given`（用真文件钉 F-13）。
         第三轮复审 I-1 抓的正是"这里从前写'限制清单逐条配一条用例'而实际只有 1/4 兑现"——
         那句话本身就是"用散文夸大一道门禁"，比少写一条用例更贵。
         依赖缺失时本脚本现在的处置是"报出该由人执行哪一行"，不是代装。
    """
    bat = (REPO / "start.bat").read_text(encoding="utf-8", errors="replace")
    # 断言消息**不要把整个文件当消息打出去**（复审 I-5）：`assert x, bat` 在红时把整份原文
    # 塞进 pytest 报告，而 start.bat 里有默认口令提示行 —— 那条红证因此已经把口令值提交进过工件
    # （`.superpowers/t8/t8_wi1_red.txt:184`）。要打就只打**相关那一行**。
    def _hits(needle: str) -> list[str]:
        return [ln.strip()[:120] for ln in bat.splitlines() if needle in ln]

    assert "使用系统 Python" not in bat, f"start.bat 里仍有降级文案：{_hits('使用系统 Python')}"
    assert ".venv" in bat, "start.bat 完全没提 .venv（本仓真实存在的那个 venv 名）"
    assert 'if exist ".venv\\Scripts\\activate.bat"' in bat, (
        '缺"对 .venv 存在性的探测行"：光在文案里提到 .venv 不算，MUT-5 实测那样 ①②③④ 全绿')
    assert "venv\\Scripts\\activate.bat" in bat     # 老的 venv 名继续兼容
    assert '"venv\\Scripts\\activate.bat"' in bat, (
        '老目录名的探测被摘掉了（带左引号的那一处）：上一条是 .venv 那行的子串，'
        "MUT-3 实测删掉兼容分支后它仍然绿")
    # ④ 「不许存在被执行的那一行 pip」。判据本体抽在模块级
    # （`startbat_exec_pip_lines`），因为判别式探针要跑**同一份代码**，不是抄一份。
    # 旧写法把正则钉在**行首**（`^(call\s+)?(pip|python -m pip)`），两轮复审各打中一次（编号是 I-1 与 N-1；
    # 恢复成 `%PY% -m pip install -r requirements.txt` 这种**再自然不过**的形状
    # ——`start.bat:64` 自己就 `set "PY=%VENV_DIR%\Scripts\python.exe"` —— 三条判据全绿，
    # 而"把依赖装进当前 PATH 上的解释器"这件事原样发生 ⇒ ④ 是一条有已知绕口的护栏。
    # 改成按**命令段**判（`&&`/`||`/`|`/`&`/`do`/`then` 切段），段首不执行就不算；唯一豁免是"这行根本不会执行"
    # （REM / :: / echo 文案 / set 赋值），`if … pip install` 那种一行式不豁免。
    # 第二轮那版的两个错（`echo … && pip install` 被 echo 豁免掉 = 假绿；`@echo` / `@rem`
    # 被判成执行 = 假红）连同本判据的三条限制（不跟随 `^` 续行、不解析引号、不展开变量），
    # 只写在 `startbat_exec_pip_lines` 自己的 docstring 里 —— 判据说什么、不说什么，只该有一处。
    assert not startbat_exec_pip_lines(bat), (
        f"start.bat 里存在**会被执行**的 pip 安装段（会把依赖装进当前 PATH 上的解释器）："
        f"{startbat_exec_pip_lines(bat)}"
    )


_PIP_SEGMENT_SPLIT = re.compile(r"&&|\|\||\|(?!\|)|&")   # 四个分隔符；`|` 不吃 `||`
# ⚠️ 这里曾有过一个 bug：写成 `\|((?!\|))` 带出一个**捕获组**，`re.split` 会把没参与匹配的
# 组以 `None` 塞进结果里 ⇒ `echo … && pip install` 被切成 [..., None, ' pip install …']，
# 遍历时 `seg.strip()` 直接 AttributeError 之前，`if not s` 那一句就把 None 当"空段"跳过了
# —— 一个假绿，而且是**我自己写的正则**造成的。形状表进了门禁之后 1.28s 就抓到。
_WHOLE_LINE_NONEXEC = re.compile(r"^\s*(?:@)?\s*(?:REM\b|::)", re.IGNORECASE)
_PIP_INVOCATION = re.compile(
    r"(?:\bpip\d*(?:\.exe)?\b"              # pip / pip3 / pip.exe / pip3.13（\d* 覆盖到 .13 前）
    r"|-m\s*pip\b"                          # python -m pip、%PY% -m pip，也含粘成一体的 `-mpip`
    r")",
    re.IGNORECASE,
)
_NONEXEC_SEGMENT = re.compile(r"^(?:@)?\s*(?:echo\b|set\b)", re.IGNORECASE)


def startbat_exec_pip_lines(bat: str) -> list[str]:
    """④ 的判据本体：**这一行里有没有一段真会执行的 pip 安装**。抽成模块级函数，
    是为了让形状表（下面那两条参数化用例）、探针（`.superpowers/t8/wiK_pip_guard.py`）
    与台账行都跑**同一份代码**。

    三轮才收敛，每一版各错一侧（编号：`task-8-review.md` I-1/I-2、
    `task-8-review-fix1.md` N-1、`task-8-review-fix2.md` R-H50；
    这些复审文件在 `.superpowers/sdd/` 下，那棵树 git-ignored ⇒ 只在本机存在，
    本判据不读它们，写在这里是报来历不是给证据 —— 证据是下面这些用例本身）：
      v1 正则钉行首 ⇒ `%PY% -m pip install …` 全绿（`start.bat:64` 自己就 `set "PY=…python.exe"`）；
      v2 按"整行首 token"豁免 ⇒ `echo hi && pip install …` 被 echo 豁免（假绿），
         而 `@echo` / `@rem` 判成执行（假红 —— 撞假红的人会去改松判据，不是去修脚本）；
      v3 把 `do`/`then` 当分隔符 ⇒ `echo use for loops to do pip install later` 被切出一段
         "pip install later"（假红），`REM 老写法 && pip install` 也没按整行豁免。
    现在：`REM` / `::`（可带 `@`）按**整行**豁免 —— 注释不该再被切段找借口；
    其余按 `&&` / `||` / `|` / `&` 切段，段首是 `echo`/`set`（可带 `@`）的段不算执行；
    段里同时出现一次 pip 调用与 `install` 才算。

    **它是启发式的行扫描，不是 cmd.exe 解释器。**上一版这里写的"三条限制"自己有假话
    （说 `echo "pip install"` 会被算进来 —— 实测**不会**，它是 echo 段），所以限制清单现在
    逐条配一条用例钉在下面，不靠散文：
      * 行尾 `^` 续行不跟随（`pip ^` 换行 `install …` 量不到）；
      * 变量值不展开（`set CMD=pip install -r x` 之后 `call %CMD%` 看不见）；
      * 跨文件间接调用不追（`call other.bat` 里干了什么不查）；
      * **只扫交给它的那一个文件** —— `scripts/start_all_services.bat:159` 与 `:172`
        今天就在执行 `pip install … >nul 2>&1`，那是发现 F-13，不是本判据绿所蕴含的结论。
    """
    hits: list[str] = []
    for raw in bat.splitlines():
        line = raw.strip()
        if not line or _WHOLE_LINE_NONEXEC.match(raw):
            continue
        executed = False
        for seg in _PIP_SEGMENT_SPLIT.split(line):
            s = seg.strip() if isinstance(seg, str) else ""
            if not s or _NONEXEC_SEGMENT.match(s):
                continue
            pip_m = _PIP_INVOCATION.search(s)
            if not pip_m or not re.search(r"\binstall\b", s, re.IGNORECASE):
                continue
            # pip 字样若出现在 `echo` / `rem` 的**文案里**（在该段中位于 pip 之前），这一页不执行安装：
            # `if 1==1 (echo pip install is bad)`、`echo … pip install …` 都属于这种。
            dm = re.search(r"(?:^|[\s(&])(?:echo|rem)\b", s, re.IGNORECASE)
            if dm and dm.end() <= pip_m.start():
                continue
            executed = True
            break
        if executed:
            hits.append(line[:160])
    return hits


# ④ 的形状表：判据的说明书**同时是门禁**。上一轮这些形状只在探针里跑（`wiK_rc=0`），
# 而"全量套件"一条都不经过它们 ⇒ 判据改坏了也要等下一次有人想起来跑探针才知道。
# 拆两条参数化用例，是因为"该抓到"与"不该抓到"合在一条里会互相遮。
PIP_SHAPES_MUST_FLAG = [
    ("bare", "        pip install -r requirements.txt"),
    ("var-prefixed", '    %PY% -m pip install -r "requirements.txt"'),
    ("python-m-pip", "python -m pip install -r requirements.txt"),
    ("python-mpip-glued", "python -mpip install -r requirements.txt"),
    ("pip-exe", "pip.exe install -r requirements.txt"),
    ("pip3", "pip3 install -r requirements.txt"),
    ("args-between", "pip --index-url https://mirrors.example install -r requirements.txt"),
    ("after-echo-and", "echo [WARN] 没装依赖 && pip install -r requirements.txt"),
    ("after-set-and", 'set "PIP_ONLY=1" && pip install -r requirements.txt'),
    ("if-one-line", 'if not exist ".venv" pip install -r requirements.txt'),
    ("for-do", "for %%D in (.venv) do python -m pip install -r requirements.txt"),
]
PIP_SHAPES_MUST_NOT_FLAG = [
    ("echo-copy", "echo  如需装依赖: pip install -r requirements.txt"),
    ("at-echo", "@echo 这里只是文案，提到 pip install 不执行"),
    ("at-rem", "@rem pip install -r requirements.txt 已经移走"),
    ("rem", "REM 以前这里是 pip install -r requirements.txt"),
    ("rem-with-and", "REM 老写法 && pip install -r requirements.txt"),
    ("echo-do-wording", "echo use for loops to do pip install later"),
    ("quoted-set", 'set "HINT=pip install -r requirements.txt"'),
    ("if-echo-only", "if 1==1 (echo pip install is bad)"),
    ("label", ":do_thing"),
    ("assign-not-expand", "set CMD=pip install -r x"),
]


@pytest.mark.parametrize("label, line", PIP_SHAPES_MUST_FLAG, ids=[k for k, _ in PIP_SHAPES_MUST_FLAG])
def test_f11_pip_shapes_that_must_be_flagged(label: str, line: str) -> None:
    """假绿侧：这一段真的会执行 pip ⇒ 必须抓到。"""
    assert startbat_exec_pip_lines(line), f"形状 {label} 会被执行，判据却放过了：{line!r}"


@pytest.mark.parametrize("label, line", PIP_SHAPES_MUST_NOT_FLAG, ids=[k for k, _ in PIP_SHAPES_MUST_NOT_FLAG])
def test_f11_pip_shapes_that_must_not_be_flagged(label: str, line: str) -> None:
    """假红侧：这一行根本不执行 ⇒ 不许误伤（撞假红的人会去改松判据，所以更要钉在门禁里）。"""
    assert not startbat_exec_pip_lines(line), f"形状 {label} 不执行任何东西，判据却判成执行：{line!r}"


# 判据**承认自己看不见**的那几种形状。第三轮复审（`task-8-review-fix3.md` I-1）抓的是这句话：
# `startbat_exec_pip_lines` 的 docstring 写着"限制清单现在逐条配一条用例钉在下面，不靠散文"，
# 而当时四份声明里只有 1 条真有用例 —— 那就是"用散文夸大一道门禁"，本仓已经被这类假保证烧过两次。
# 所以这里补的是**阴性用例**：钉的是"今天量不到"，红它的唯一合法方式是有人真的加深了解析器
# （那时把形状搬进 `PIP_SHAPES_MUST_FLAG` 并删掉这张表对应那行，同时同步 F-13 的入册状态）。
PIP_SHAPES_DECLARED_BLIND = [
    ("caret-continuation", "pip ^\ninstall -r requirements.txt"),
    ("variable-expansion", 'set "CMD=pip install -r requirements.txt"\ncall %CMD%'),
    ("cross-file-call", "call other.bat"),
]


@pytest.mark.parametrize(
    "label, bat", PIP_SHAPES_DECLARED_BLIND, ids=[k for k, _ in PIP_SHAPES_DECLARED_BLIND]
)
def test_f11_declared_blind_spots_are_actually_blind(label: str, bat: str) -> None:
    """这四条限制里的三条（续行 / 变量展开 / 跨文件）今天**确实量不到** —— 用阴性用例钉住这个声明。"""
    assert startbat_exec_pip_lines(bat) == [], (
        f"形状 {label} 现在被量到了 —— 说明解析器加深了：这是好事，"
        "但请把这条从本表移进 PIP_SHAPES_MUST_FLAG，并同步 `startbat_exec_pip_lines` 的限制清单"
    )


def test_f11_fourth_limitation_is_that_it_only_scans_the_file_it_is_given() -> None:
    """第四条限制"只扫交给它的那一个文件"的用例 = 发现 **F-13** 本体：
    `scripts/start_all_services.bat` 今天就在真执行 `pip install`（实测 2 段，见下），
    而 `start.bat` 那条门禁全绿 —— 所以"门禁绿"从来不蕴含"仓库里没有别的 bat 在动全局解释器"。

    这一条同时防两个方向：F-13 被人修好了 ⇒ 这里变 0 而红（要人把 F-13 入册、把断言改成 0，
    别让一条绿着的旧账冒充新状态）；有人把判据改成"全仓扫所有 .bat" ⇒ 这里也会红（那条改动
    会把 F-13 变成门禁失败，属于另一件事，需要单独拍板）。
    """
    other = (REPO / "scripts" / "start_all_services.bat").read_text(encoding="utf-8", errors="replace")
    hits = startbat_exec_pip_lines(other)
    assert len(hits) == 2, (
        f"F-13 的现量变了（实测 {len(hits)} 段）：{hits} —— "
        "要么 F-13 已被修掉（那就把它从 KNOWN_GAPS 候选入册为已修，并把这条改成 0），"
        "要么那个脚本又长了新的执行段（那要新报一条）"
    )
    assert all("pip install" in hit for hit in hits), hits


def test_f12_start_bat_advertises_the_port_vite_actually_listens_on() -> None:
    """F-12（R-H46 末段另加的那条）：修完之后 start.bat 印的**前端端口必须等于
    `frontend/vite.config.ts` 里 `port:` 的那个数**，两个数都从各自文件解析，一个都不许写死。

    为什么 F-10 不够：F-10 断的是"别宣传 8080"，它挡得住今天这一处错，挡不住下一次 ——
    有人把 vite 换成 3000 而 start.bat 的三行提示不动，F-10 全绿，真人照旧点不开。
    实测分工（MUT-1，`.superpowers/evidence/t8_mut_1.txt`）：只把 vite 的 `port:` 改成 3000 ⇒
    **只有 F-12 红、F-10 绿**；只把 start.bat 的一行提示改回 8080 ⇒ 两条一起红
    （MUT-2）。这就是"哪个红证明哪件事"，与 C 段要求分账的口径一致。

    三面 + 两条反空真：
      * 前端那一族（`REM`/`echo` 提示、`curl` 根探针、`start http://` 打开浏览器）只能印一个端口，
        且等于 vite 解析出来的 `port:`；
      * 全文出现的 `localhost:<端口>` 不许冒出第三个值 —— 后端端口从
        `app/core/config.py` 的 `port: int = …` 现读（那一行自己注释着"所有启动脚本必须使用"），
        不写死 8000；
      * 反空真一：`port:` 在 vite 配置里必须**只有一处**（今天实测 1 处；正文引用的 :112/:113
        之争不改变这个数，R-H45 让这里按内容锚不锚行号）；
      * 反空真二：前端根探针那一行必须**存在** —— 它没有"前端"两个字，早期版本因此完全在射程外，
        "提示写对了但还在等一个空端口"这一族就没人核（本轮把 F-12 的取行规则扩到它，
        代价是"哪一行算前端行"这条口径必须由正则说出来，不能靠人记）。
    """
    bat = (REPO / "start.bat").read_text(encoding="utf-8", errors="replace")
    vite = (REPO / "frontend" / "vite.config.ts").read_text(encoding="utf-8")
    config = (REPO / "app" / "core" / "config.py").read_text(encoding="utf-8")
    fe_ports_cfg = re.findall(r"^\s*port:\s*(\d+)", vite, re.MULTILINE)
    assert len(fe_ports_cfg) == 1, f"vite.config.ts 里 `port:` 应当只有一处，实测 {fe_ports_cfg}"
    real = fe_ports_cfg[0]
    be_ports_cfg = re.findall(r"^\s*port:\s*int\s*=\s*(\d+)", config, re.MULTILINE)
    assert len(be_ports_cfg) == 1, f"config.py 里 `port: int = …` 应当只有一处，实测 {be_ports_cfg}"
    backend = be_ports_cfg[0]

    def _is_frontend_line(ln: str) -> bool:
        return ("前端" in ln or bool(re.match(r"^\s*start\s+http", ln))
                or bool(re.match(r"^\s*curl -s http://localhost:\d+/?\s*>nul", ln)))

    probe_lines = [ln for ln in bat.splitlines() if _is_frontend_line(ln) and "curl" in ln]
    assert probe_lines, "start.bat 里没有'根路径 curl 探针'那一行了（它等的是前端端口，必须一起核）"

    fe_ports: set[str] = set()
    for ln in bat.splitlines():
        if _is_frontend_line(ln):
            fe_ports |= set(re.findall(r"localhost:(\d+)", ln))
    assert fe_ports, "start.bat 里一行'前端 + localhost:端口'都没有 —— 这条判据正在空真"
    assert fe_ports == {real}, (
        f"start.bat 印出来的前端端口是 {sorted(fe_ports)}，而 vite 实际监听 {real}"
        "（提示、curl 探针与 start 打开浏览器必须同源，两处写就是下一次漂移的开始）")
    stray = set(re.findall(r"localhost:(\d+)", bat)) - {real, backend}
    assert not stray, (
        f"start.bat 里冒出第三个端口 {sorted(stray)}：既不是 vite 的 {real} 也不是 config 的 {backend}")


# ════════════════ Task 9 / F-16：TS 侧那支的"常驻判据要么能红，要么降级措辞" ════════════════
#
# Task 7 复审 I-4 留的账：`globalTeardown` 判"拆场干净不干净"这件事，本仓**没有 JS 单测层**，
# 当时它的证据只有"可重跑变异 + 日志"，而报告里把它写成了"常驻判据" —— 那句话是夸大的。
# 这一族把它变成真的：两条判据都从 TS 源文件现读，各自都演示过能红
# （工件 `.superpowers/t9/f16_reachability.txt`），而且**测的是形状背后那个真 bug**：
# `child.kill()` 之后 `child.exitCode` 是 `null`，而 `null !== 0` 成立 ⇒
# "被我们自己硬杀"会被读成"HUSH 自报拆场不干净"。不是在检查一句好看的注释存在。

_CJK_TEXT_PARSE_RE = re.compile(
    r"(?:includes|indexOf|startsWith|endsWith|match|search)\(\s*[\"'`][^\"'`]*[一-鿿][^\"'`]*[\"'`]"
)

_TEARDOWN_TS_REL = ("frontend", "e2e", "global-teardown.ts")


def teardown_source() -> str:
    return (REPO.joinpath(*_TEARDOWN_TS_REL)).read_text(encoding="utf-8", errors="replace")


def teardown_rc_comparisons(src: str) -> list[str]:
    """TS 里"`exitCode` 与 0 比"的那些语句 —— 原样交给判据逐条查守卫，不在这里下结论。"""
    return [ln.strip() for ln in src.splitlines() if "exitCode" in ln and "!== 0" in ln]


def teardown_unguarded_rc_comparisons(src: str) -> list[str]:
    """其中**没有** `typeof … === 'number'` 守卫的那些（= 会把 null 读成"不干净"的那些）。"""
    return [ln for ln in teardown_rc_comparisons(src) if "typeof" not in ln or "number" not in ln]


def teardown_chinese_text_parsers(src: str) -> list[str]:
    """把执行器打印的**中文句子**当判据的调用点。执行器改一个词，这里就静默失效（R-H43 同族）。"""
    return _CJK_TEXT_PARSE_RE.findall(src)


def test_f16_teardown_compares_rc_only_after_confirming_it_is_a_number() -> None:
    """F-16a：判 rc 之前必须先确认真量到了一个数字。

    可红性（同 `startbat_exec_pip_lines` 那一族的规矩）：把 `typeof child.exitCode === 'number' && `
    这一段从源里摘掉 ⇒ 本条必须红；工件里有那次演示。
    反向也要成立：如果哪天 TS 侧换成了别的等价写法（例如先取 `const code = child.exitCode ?? -1`），
    这条会红并要求**显式确认**——那不是回归，是形状变了要重谈；不许直接把断言删掉。
    """
    src = teardown_source()
    comparisons = teardown_rc_comparisons(src)
    assert comparisons, (
        "一行 `exitCode … !== 0` 的比较都找不到：这一族判据的前提变了"
        "（teardown 不再按 rc 判干净？）—— 重写判据，不要让它空真"
    )
    unguarded = teardown_unguarded_rc_comparisons(src)
    assert not unguarded, (
        f"这几条 rc 比较没有 `typeof … === 'number'` 守卫：{unguarded} —— "
        "`child.kill()` 之后 exitCode 是 null，而 `null !== 0` 成立，"
        "于是'我们自己硬杀了它'会被追加成'HUSH 自报拆场不干净（rc=null）'（Task 7 评审 I-4 的原件）"
    )


def test_f16_teardown_does_not_parse_chinese_verdict_text() -> None:
    """F-16b：不许靠 parse 执行器打印的中文文案来判定成败 —— 读码是设计，解析文案是漂移。

    只查**判定用**的调用（`includes/indexOf/startsWith/endsWith/match/search` 后跟含中文的字面量），
    不碰"把中文当消息往外印"的那些行（`:82` 那种 push 出去的话是给人读的，不是判据）。
    """
    src = teardown_source()
    hits = teardown_chinese_text_parsers(src)
    assert not hits, (
        f"这里把中文文案当成了判据：{hits} —— 执行器改一句话它就静默失效，"
        "而它失效的方式是'一切正常'（R-H43：文案 parse 的假绿比假红贵）"
    )
