#!/usr/bin/env python
"""HUSH 人工使用模拟器 —— 只走 HTTP 的角色剧本执行器（规格 §4/§7/§9）。

形状沿用 scripts/prove_* 那套被反复验证有效的判据结构：
逐项 PASS/FAIL/BLOCKED + 小计 + 台账自检 + 退出码。退出码 2 是 argparse 的用法错误（全族一致），
不是结论态。**没有 skip**：跑不动就是 BLOCKED 并写明缺什么。

设计上的两条硬线：
  * 不 import app/ 内部 —— 测的是"人看得见的行为"，不是"内部函数还在不在"；
  * 期望项从**输入**派生（本轮模式 + 打算跑哪些步骤），**不许**从已产出的行回填 —— 否则少产出
    一行时台账会自报"完整"（R37/WI2 与终审 C-1 两次都是这个病）。

本文件当前是 Task 3 的形状：`Check`/台账/退出码/CLI/`--serve-only`/`--json`/`--base-url` +
"起服务 → 跑主旅程 J1–J3 → 拆场"这条闭环。`run_breadth()`（全域三查）仍在 Task 6 接线。
J1–J3 的步骤表是 `JOURNEY_STEPS`：**期望集**由 `main()` 把 `planned_steps()` 的结果喂给
`planned_names(only=…)`（从输入派生），**产出集**由 `run_journey()` 逐个调用同一张表 ——
同源、两处各写一次：摘掉任何一处，台账都会在"没跑到/未登记"上点名，而不是安静地少一行。

三条来自 Task 1 评审的下游约束（不是建议，是本文件的判据，见 tests/test_hush_executor.py）：
  * R-H6 `remove_scratch_dir` 不幂等 → 全文件只允许一个调用点，就在 `_teardown_checks()` 里；
  * R-H7 `shutdown()` 只收割它拿到的那个直接子进程（真服务是两层进程、监听套接字在孩子手上，
    今天拆得干净靠 job object 不是靠它）→ `teardown_clean` 只断"那个 child 没了"，
    结论文本里不许出现"进程树"这种它做不到的承诺（树收割是 Task 7/8 的前置）；
  * I-6 `worktree_snapshot` 只看得见 tracked/未跟踪面，gitignored 的写动作一律看不见 →
    "没把仓库弄脏"由**两面**证据各判一次：git 新增行 + 原件库家族指纹漂移（与 conftest 的
    N71 整轮守卫同源）。scratch 一律落 `.superpowers/tmp/`，往仓库 `data/` 写东西会让全量套件变红。

第三条硬线是 Task 2 复审 N-2 的结转（Task 3 落地）：BLOCKED 的 `boot_server` 行内联日志尾部时，
脱敏表**不止**本轮口令 —— `ServerHandle.ephemeral_secrets` 带着 `spawn_server` 注进孩子的
一次性 `SECRET_KEY`，父进程因此看得见它，也就抹得掉它。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hush_client  # noqa: E402  （scripts/ 不是包；与 hush_server 同一姿势）
import hush_server  # noqa: E402  （scripts/ 不是包；与 tests/test_scripts_importable.py 同一姿势）

CHECK_PASS, CHECK_FAIL, CHECK_BLOCKED = "PASS", "FAIL", "BLOCKED"
EXIT_ALL_PASS, EXIT_FAIL, EXIT_BLOCKED = 0, 1, 3
LEDGER_CHECK_NAME = "check_ledger_complete(项数不许变少)"

#: 主旅程步骤名（spec §5）。breadth 是"域 × 三查"，名字在运行时按域生成。
JOURNEY_CHECKS: tuple[str, ...] = (
    "boot_server",
    "j1_login_two_roles",
    "j2_project_write_then_read",
    "j3_upload_and_attach",
    "j4_mock_provenance_honest",
    "j5_findings_persisted",
    "j6_self_approval_rejected",
    "j6b_second_approver_available",
    "j7_report_gate_two_states",
    "j8_chain_continuous",
    "j8b_chain_tamper_is_detected",
    "j9_error_envelopes_readable",
    "breadth_summary",
    "teardown_clean",
    "teardown_no_repo_writes",
)
#: 拆场判据：每次"自己起服务"的运行都必须产出的三行（`--base-url` 连别人的服务时一行都不产，
#: 因而也不进期望集）。`teardown_scratch_removed` 是计划原文在 `_teardown_checks()` 分支里
#: 发出来的名字 —— 把它登记进来，否则它一旦真出现就以"未登记的额外行"让台账红（R-H6 要求它响亮）。
TEARDOWN_CHECKS: tuple[str, ...] = (
    "teardown_clean",
    "teardown_scratch_removed",
    "teardown_no_repo_writes",
)
#: 声明面全集 = 判据的锚。Task 3–6 加步骤必须先加进这里（`test_hush_executor.py` 钉住项数，
#: 摘项与加项都会先在那条判据上显形，而不是静默改变台账口径）。
DECLARED_CHECKS: tuple[str, ...] = tuple(dict.fromkeys(JOURNEY_CHECKS + TEARDOWN_CHECKS))
#: 预算是**显示用**的对照，不是判据：本文件里没有任何一处因超时而判红。看门狗要等 Task 6
#: 的 breadth 与 `main()` 的计时分支一起落地（届时这条也得跟着变成"改坏必红"的判据）。
#: 复审 N-3 就是盯这个：与其留一句"总预算 30 分钟"让人以为是量过的数，不如在文案里写明白没量。
#: Task 3 起 `journey` 有了**第一个消费者**（`run_journey()` 在步骤之间查它，超了就停下把剩下的
#: 步骤记 BLOCKED）；它仍然**不是**看门狗 —— 杀不掉卡死的单步（那件事按计划留给 Task 6），
#: 本文件也没有任何一处"用时超过预算就判红"。`breadth` 仍然是零消费者的死数据。
TIMEBOX = {"total": 30 * 60.0, "journey": 6 * 60.0}
#: `teardown_clean` 的边界提示（R-H7）：结论只覆盖它拿到的那个 child，不覆盖进程树。
R_H7_HINT = (
    "这一行只断 `shutdown()` 拿到的那个直接 child；两层进程与进程树收割的边界见 "
    "scripts/hush_server.py 模块 docstring（R-H7）—— 树收割是 Task 7/8 的前置，不是这里的保证。"
)
#: j3 的**对照组** id：一个刻意不存在的项目。真人永远不会去 GET 这种 id，
#: 但"文档挂到了这个项目上"这句话，只有它在对照组里**读不回**时才成立。
_BOGUS_PROJECT_ID = "hush-nonexistent-project"


#: 运行期上下文（句柄、base_url、口令）。只在本进程内存里活；口令**绝不**进输出/日志/JSON。
_RUNTIME: dict[str, object] = {}

#: BLOCKED 行内联的日志尾部长度的上限（Min-2：scratch 连同 server.log 随后就被拆场删掉，
#: 指路径等于没指）。
LOG_TAIL_LINES = 12
#: 命中口令后写进结论的形状。它本身必须可见 —— 读到这行的人要能看出这里抹过东西。
SECRET_MASK = "***口令已脱敏***"


def _scrub(line: str, secrets: tuple[str, ...]) -> tuple[str, int]:
    """把一行里出现的每一个秘密换成 SECRET_MASK，返回（脱敏后的行, 命中次数）。"""
    hits = 0
    for secret in secrets:
        if secret:
            hits += line.count(secret)
            line = line.replace(secret, SECRET_MASK)
    return line, hits


def _log_tail(path: Path, secrets: tuple[str, ...]) -> tuple[str, int]:
    """取日志尾部**并就地脱敏**（先脱敏再进结论，不是"进完结论再指望没人看见"）。

    读不到/空日志返回空串，由调用方退回"去手跑一遍"那句提示 —— 不许在这里编造尾部。
    多行用 ` ⏎ ` 连成一行：台账的口径是"一项一行"，内嵌换行会把一行结论撑成十行。
    """
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return "", 0
    masked = 0
    tail: list[str] = []
    for line in lines[-LOG_TAIL_LINES:]:
        clean, hits = _scrub(line, secrets)
        masked += hits
        tail.append(clean)
    return " ⏎ ".join(tail), masked


@dataclass
class Check:
    name: str
    status: str = CHECK_BLOCKED
    detail: str = ""
    command: str = ""
    hints: list[str] = field(default_factory=list)


def session_admin_password(explicit: str | None = None) -> str:
    """R-H1/R-H2：口令只有一个来源 —— 调用方传进来的、环境变量 `HUSH_ADMIN_PASSWORD`
    （`--serve-only` 给 Playwright globalSetup 用时由它传），或当场生成后**留在父进程内存里**
    供 j1 登录复用。绝不打印、绝不落文件、绝不进 JSON；子进程那份只活在进程环境里。

    早先的设计是 `boot_checks()` 内部各自 `new_admin_password()`，父进程拿不到 → j1 的凭据
    永远是空 → 整条主旅程永远 BLOCKED。这里把"生成一次"收成一个出口。
    """
    password = explicit or os.environ.get("HUSH_ADMIN_PASSWORD") or hush_server.new_admin_password()
    _RUNTIME["admin_password"] = password
    return password


def admin_password() -> str:
    """j1 登录要用的口令（Task 3 的接法）。没起过服务就是空串，由调用方记 BLOCKED。"""
    return str(_RUNTIME.get("admin_password", ""))


def original_db_anchor_check() -> Check | None:
    """起跑前的"靶子是不是那个靶子"盘点（评审 §12 结转的决策相关那一半）。

    本机今天有 6 个 2026-10-19 的存量 uvicorn（很可能正按 `.env` 连着 `data/audit.db` 原件）。
    HUSH 不 kill 别人的进程，也不把环境问题记成产品缺陷；但如果原件指纹已经不是钉住的那个值，
    本轮**不许**继续 —— 要么换靶、要么重锚，两件事都由人来判，不由执行器顺手放宽判据。
    """
    try:
        anchor = hush_server.file_md5(hush_server.DEV_DB)
    except OSError as exc:
        return Check("boot_server", CHECK_BLOCKED, f"读不到原件库 {hush_server.DEV_DB}：{type(exc).__name__}: {exc}")
    if anchor != hush_server.DEV_DB_EXPECTED_MD5:
        return Check(
            "boot_server", CHECK_BLOCKED,
            f"原件库锚点不符：{hush_server.DEV_DB} 的 md5={anchor}，钉住的是 "
            f"{hush_server.DEV_DB_EXPECTED_MD5} —— HUSH 不换靶、不就地重锚",
            hints=["先查是谁写的（N71 的机制、本机存量 uvicorn），确认内容无损失后由人更新 "
                   "docs/KNOWN_GAPS.md N71 与 hush_server.DEV_DB_EXPECTED_MD5；本轮不放宽这条前置"],
        )
    return None


def _boot_scrub_secrets(password: str, handle: hush_server.ServerHandle | None) -> tuple[str, ...]:
    """N-2：BLOCKED 行的脱敏表 = 本轮口令 **+ 注进孩子的那一次性 `SECRET_KEY`**。

    Task 2 时父进程只知道自己那个口令，孩子的一次性密钥生成在 `build_server_env` 内部、拿不回来，
    于是内联日志尾部对密钥是**裸奔**的。现在 `ServerHandle.ephemeral_secrets` 把它带回来。
    去重 + 保序（`dict.fromkeys`）：同一个值出现两次只该算一次命中，否则 `masked` 会把读者引偏。
    """
    extra: tuple[str, ...] = handle.ephemeral_secrets if handle is not None else ()
    return tuple(dict.fromkeys((password, *extra)))


def boot_checks(*, port: int, scratch: Path, admin_password: str | None = None) -> list[Check]:
    """起服务这一步自己也要进台账：起不来 = BLOCKED（不是 FAIL，不是绿灯）。

    `handle` 在 `Popen` 成功之后就登记进 `_RUNTIME`（不是"就绪之后"）—— 否则
    `wait_ready()` 超时/提前退出这条路径会留下一个没人收的活 uvicorn（Task 1 评审 M-2 的下游形态）。
    """
    anchored = original_db_anchor_check()
    if anchored is not None:
        return [anchored]
    password = session_admin_password(admin_password)
    handle: hush_server.ServerHandle | None = None
    try:
        db = hush_server.make_scratch_db(scratch)
        handle = hush_server.spawn_server(
            db_path=db, port=port, log_path=scratch / "server.log", admin_password=password,
        )
        _RUNTIME["handle"] = handle
        _RUNTIME["db"] = db
        hush_server.wait_ready(handle)
    except hush_server.ServerLifecycleError as exc:
        hints = ["先手跑同样命令看日志；HUSH 不许把环境问题记成产品缺陷"]
        log_path = scratch / "server.log"
        tail, masked = _log_tail(log_path, _boot_scrub_secrets(password, handle))
        if tail:
            hints.insert(
                0,
                f"{log_path.name} 尾部已内联留证（上限 {LOG_TAIL_LINES} 行；scratch 连同日志会被拆场删掉，"
                f"路径留着也读不回来）"
                + (f"，命中口令/密钥 {masked} 处、已脱敏" if masked else "，未发现口令/密钥")
                + f"：{tail}",
            )
        else:
            hints.insert(0, f"{log_path} 读不到或为空 —— 服务可能在打印任何日志之前就死了")
        return [Check("boot_server", CHECK_BLOCKED, f"服务起不来：{exc}".splitlines()[0],
                      command=f"uvicorn app.main:app --port {port}", hints=hints)]
    except Exception as exc:  # 非生命周期异常同样是产品/接线缺陷，但不能崩掉台账
        return [Check("boot_server", CHECK_FAIL, f"起服务时抛了非预期异常 {type(exc).__name__}: {exc}")]
    _RUNTIME["base_url"] = handle.base_url
    return [Check("boot_server", CHECK_PASS, f"{handle.base_url} 就绪，DB 副本={db.name}（原件一个字节没动）")]


def expected_names(journey_ran: set[str], breadth_ran: set[str]) -> tuple[str, ...]:
    """期望集：声明面的顺序 × 本次**输入**里打算跑的名字。**自检行自己不在期望集里**。

    绝不看已经产出的行（那是 `assemble_ledger()` 的反向输入，看一眼就是回填）。
    输入里出现没登记过的名字时照收，不丢弃 —— 丢弃会让"拼错的步骤名"静默消失；
    它没被产出时会以"没跑到"点名，被产出时会以"未登记"点名，两头都会红。
    """
    declared = [name for name in DECLARED_CHECKS if name in journey_ran]
    names = declared + sorted(breadth_ran) + sorted(set(journey_ran) - set(declared))
    return tuple(dict.fromkeys(names))


def planned_names(*, own_service: bool, only: str = "", breadth_ran: set[str] | None = None) -> tuple[str, ...]:
    """期望集在跑之前就定下来：本轮模式（自起服务 ⇒ 拆场三判必产）+ 打算跑哪些步骤。

    Task 3–6 的接法：旅程步骤名放进 `only`/journey 集合、全域三查按域生成的名字放进 `breadth_ran`。
    骨架阶段只放 `boot_server` + 拆场，所以 `--only j1_...` 现在会得到"本轮没跑到"的台账红 ——
    那正是它该有的形状：不假装跑过。
    """
    journey = {"boot_server"}
    journey |= {part.strip() for part in only.split(",") if part.strip()}
    names = expected_names(journey, breadth_ran or set())
    if own_service:
        names = tuple(dict.fromkeys(names + TEARDOWN_CHECKS))
    return names


def assemble_ledger(
    checks: list[Check], expected: tuple[str, ...]
) -> tuple[list[Check], list[str], list[str], list[str]]:
    """期望 vs 实发：没跑到的补合成 BLOCKED 行，重复/未登记留在输出里判红，
    最后**追加自检行本身**（它是台账装配的一部分，不是调用方记得加才加的东西）。
    """
    first: dict[str, Check] = {}
    duplicated: list[str] = []
    for item in checks:
        if item.name in first:
            duplicated.append(item.name)
            continue
        first[item.name] = item
    missing = [name for name in expected if name not in first]
    extra = [name for name in first if name not in expected]
    for name in missing:
        first[name] = Check(name, CHECK_BLOCKED, "本轮没跑到：所在检查组在它之前就被打断",
                            hints=["缺什么看上一组的结论行"])
    ordered = [first[name] for name in expected] + [first[name] for name in first if name not in expected]
    ledger_ok = not missing and not duplicated and not extra
    ordered.append(Check(
        LEDGER_CHECK_NAME,
        CHECK_PASS if ledger_ok else CHECK_FAIL,
        f"期望 {len(expected)} 项（从输入派生）；实发 {len(checks)} 项"
        + (f"；没跑到 {missing}" if missing else "")
        + (f"；重复 {sorted(set(duplicated))}" if duplicated else "")
        + (f"；未登记 {extra}" if extra else ""),
        hints=[] if ledger_ok else ["项数与名字对不上就是执行器自己在说谎，先修执行器再谈产品结论"],
    ))
    return ordered, missing, duplicated, extra


def exit_code(checks: list[Check]) -> int:
    """有 FAIL 就是 1；没有 FAIL 但有 BLOCKED 是 3（不是绿灯）；全 PASS 才是 0。"""
    statuses = [c.status for c in checks]
    if CHECK_FAIL in statuses:
        return EXIT_FAIL
    if CHECK_BLOCKED in statuses:
        return EXIT_BLOCKED
    return EXIT_ALL_PASS


# 下面两个函数是 Task 3–6 的接线点。形参注成 `object` 而不是计划原文的 `"JourneyClient"`：
# 那个类在 Task 3 才出生，而本文件不是包 —— ruff 的 UP037 要求去掉引号、去掉引号后 F821
# 立刻报"未定义名"，两条规则合力让前向引用在这台门禁上无法表达。名字与 arity 一字未改，
# Task 3 落地 JourneyClient 后把注解换上即可（运行期不求值，不影响任何判据）。
# ↓ Task 3 落地：注解已换成 `hush_client.JourneyClient`，`tamper_hook` 仍留给 Task 5 的 j8b。


def _creds(overrides: tuple[str, str, str, str] | None = None) -> tuple[str, str, str, str]:
    """admin 口令取自 `_RUNTIME["admin_password"]`（R-H1：父进程内存，绝不落文件/日志）；
    auditor 是 bootstrap 的演示账号，口令是源码字面量 `Auditor@2026!`
    （`app/scripts/bootstrap.py:101`）—— 这条本身是发现，登记为 **F-3**。

    `overrides` 给常驻回归注入四元组（真实运行时恒为 None）：**任何**分支都不许把口令
    拼进返回值之外的地方，j1 的结论文本也因此只可能含用户名。
    """
    if overrides is not None:
        return overrides
    admin_user = os.environ.get("DEFAULT_ADMIN_USERNAME", "admin")
    return admin_user, str(_RUNTIME.get("admin_password") or ""), "auditor", AUDITOR_DEMO_PASSWORD


def _http_outcome(name: str, exc: BaseException) -> Check:
    """HTTP 层异常 → 语义行的**唯一**出口（评审 I-4：判词只由异常类型决定）。

      * `TransportError`（连不上：拒绝连接/DNS）→ BLOCKED：这是**前置缺失**，不是产品缺陷（Task 1 评审 M-2）；
      * `TimeoutExceeded`（连上了但太慢）→ **FAIL**，按 spec §7 点名端点与**已耗时**；
      * 其它 `AssertionError`（含 `EnvelopeError`：HTTP 200 而 `code != 0`、响应不是 JSON、
        登录没给 token、`data` 形状认不出来）→ FAIL：服务答了话，答的东西不成形，那是产品的病。

    为什么每个 `j*` 自己包一层而不是全靠 `_run_journey_phase` 的崩溃兜底：兜底那行是
    "执行器自己炸了"，它会把**产品**的响应缺陷写成**执行器**的事故，还会顺手停掉后面所有步骤
    （常驻回归 `test_j2_treats_a_200_business_failure_as_fail_not_blocked` 抓的就是这个，
    它是先红后修的：第一版 j2 直接把 `EnvelopeError` 冒了出去）。

    反过来，**步内每一次调用**都必须落到这里：`_rethrow_http_failure()` 负责把内层读回点上的
    `HttpFailure` 原样上抛。评审探针 P6 量到的自相矛盾（同一个 `ConnectError` 在 j2 的 POST 上
    是 BLOCKED、在 j2 的 GET 上是 FAIL）就是"只有第一次调用有独立 except"的形状；
    那种写法也让本函数的 BLOCKED 支变成不可达死码（评审变异 MY-8 十条用例一条都不红）。
    """
    if isinstance(exc, hush_client.TransportError):
        return Check(name, CHECK_BLOCKED, f"服务不应答：{exc}",
                     hints=["连不上（拒绝连接/DNS）是前置缺失，不是产品缺陷；先确认服务真的在跑（boot_server 那一行）"])
    if isinstance(exc, hush_client.TimeoutExceeded):
        return Check(name, CHECK_FAIL, f"服务答得太慢：{exc}",
                     hints=["spec §7：超时 = FAIL 且点名端点与已耗时 —— 卡住的是产品，不是这台机器",
                            "显式上限由 JourneyClient(timeout_s=…) 给；要放宽就改那里，别改这里的判词"])
    return Check(name, CHECK_FAIL, f"响应读不成成功信封：{exc}")


def _rethrow_http_failure(exc: BaseException) -> None:
    """内层"读回"点的唯一姿势：传输族**原样上抛**，其余折成一句成因。

    判据语义：`_http_outcome` 是唯一的分类出口，异常类型是唯一的判据来源。
    这里若自己把 `TransportError`/`TimeoutExceeded` 写成"读不回来 = FAIL"，同一步里
    第一次调用与后续调用就会对同一个故障给出两种判词（评审 I-4 / 探针 P6）。

    变异自证：`_http_outcome` 的 BLOCKED 支改成 FAIL 时，
    `test_a_connect_failure_on_a_non_first_call_is_still_blocked` 必须红（评审 MY-8 今天能存活，
    就是因为后续调用上没人走这条路）。
    """
    if isinstance(exc, hush_client.HTTP_FAILURES):
        raise exc
    return f"{type(exc).__name__}: {exc}"


def _rows_of(data: dict, label: str) -> list[dict]:
    """从"已经是 dict 的信封 data"里取列表行 —— **形状不对就当场点名，不返回空列表**。

    这一条是 I-3 的另一半：`unwrap` 认掉非 dict 之后，列表还可能藏在 `items` 里被人写成字符串/null，
    而"空列表"在 j2/j3 里的语义是"确实读不到这一条"= 产品缺陷。让形状问题返回空列表，
    等于让剧本把"我不认识这个响应"印成"产品写后读不一致"（评审探针 P1 的原始形状）。
    """
    if not isinstance(data, dict):
        raise hush_client.EnvelopeError(f"{label}的 data 是 {hush_client.shape_of(data)}，剧本要的是 dict")
    if "items" not in data:
        # 本轮只认 `items`（app/api/response.py 的分页口径）。缺这个键**不等于"这里没有东西"**：
        # 返回空列表会让 j2/j3 把它判成"写后读不一致"，那是一条没发生过的产品病。
        raise hush_client.EnvelopeError(f"{label}的响应里没有 items 这个键（拿到的键：{sorted(data)[:8]}）")
    rows = data["items"]
    if not isinstance(rows, list):
        raise hush_client.EnvelopeError(f"{label}的 items 是 {hush_client.shape_of(rows)}，剧本要的是 list")
    if any(not isinstance(r, dict) for r in rows):
        bad = next(hush_client.shape_of(r) for r in rows if not isinstance(r, dict))
        raise hush_client.EnvelopeError(f"{label}的 items 里有一行是 {bad}，剧本要的是 dict")
    return rows


def j1_login_two_roles(client: hush_client.JourneyClient,
                        creds: tuple[str, str, str, str] | None = None) -> Check:
    """J1（spec §5）：两个身份都能登录，且 `/auth/me` 读回的角色与登录身份一致。

    "两个角色"必须是**两个人**：admin 与 auditor 是两个不同的 user id，j1 因此也断言 id 不同
    —— 同一份 token 换个人名读回是 F-22 级的病（本轮实测成立，见报告）。
    """
    try:
        return _j1_login_two_roles(client, creds)
    except AssertionError as exc:
        return _http_outcome("j1_login_two_roles", exc)


def _j1_login_two_roles(client: hush_client.JourneyClient,
                        creds: tuple[str, str, str, str] | None) -> Check:
    admin_user, admin_pw, aud_user, aud_pw = _creds(creds)
    if not admin_pw:
        return Check("j1_login_two_roles", CHECK_BLOCKED, "没拿到 admin 口令（HUSH_ADMIN_PASSWORD 未注入）",
                     hints=["HUSH 只经环境变量给口令，绝不写文件"])
    names = {"admin": admin_user, "auditor": aud_user}
    passwords = {admin_user: admin_pw, aud_user: aud_pw}
    tokens: dict[str, str] = {}
    try:
        for label in ("admin", "auditor"):
            tokens[label] = client.login(names[label], passwords[names[label]])
    except AssertionError as exc:
        # 连不上/太慢这两族必须原样上抛给 `_http_outcome`（I-4）：本步**每一次** HTTP 调用
        # 都走同一个分类出口，判词只由异常类型决定，不由"它是第几次调用"决定。
        _rethrow_http_failure(exc)
        # 异常文本来自 hush_client.login()，它的消息里只有 HTTP 状态与响应体，没有口令。
        return Check("j1_login_two_roles", CHECK_FAIL, f"登录失败：{exc}",
                     command=f"POST {client.base_url}/api/v1/auth/login",
                     hints=["口令只从进程环境来（R-H1）。真人今天登不进去的那条根因是 F-1（N62）："
                            "非生产每次构造 Settings 都重新随机并覆写 data/.generated_admin_password"])
    ids: dict[str, str] = {}
    for label, tok in tokens.items():
        try:
            me = client.unwrap(client.get("/api/v1/auth/me", token=tok))
        except AssertionError as exc:
            _rethrow_http_failure(exc)
            return Check("j1_login_two_roles", CHECK_FAIL, f"{label} 的 /me 读不回来：{exc}",
                         command=f"GET {client.base_url}/api/v1/auth/me")
        if me.get("role") != label:
            # 两种红不一样，别混着说：字段**缺失**是"读不回角色"，值**不同**才是"读回别人的角色"。
            # 台账的口径是说出去的话必须能自己站住 —— 后者暗示越权，前者不。
            read_back = "读不回角色字段" if me.get("role") is None else "读回别人的角色（暗示身份混淆）"
            return Check("j1_login_two_roles", CHECK_FAIL,
                         f"{label} 的 /me 角色是 {me.get('role')!r}（登录拿到了 token 却{read_back}）")
        ids[label] = str(me.get("id") or "")
        _RUNTIME[f"{label}_token"] = tok
    if len(set(ids.values())) != 2 or not all(ids.values()):
        return Check("j1_login_two_roles", CHECK_FAIL, f"两个身份的 user id 不是两个人：{ids}")
    return Check("j1_login_two_roles", CHECK_PASS,
                 f"两个身份都登录并读回角色：{admin_user}(admin) / {aud_user}(auditor)，id 分属两人")


def j2_project_write_then_read(client: hush_client.JourneyClient) -> Check:
    """J2（spec §5）：建项目 → 列表与详情都读得回来。写了读不回 = 这一步红。"""
    try:
        return _j2_project_write_then_read(client)
    except AssertionError as exc:
        return _http_outcome("j2_project_write_then_read", exc)


def _j2_project_write_then_read(client: hush_client.JourneyClient) -> Check:
    tok = _RUNTIME.get("admin_token")
    if not tok:
        return Check("j2_project_write_then_read", CHECK_BLOCKED, "j1 没拿到 token")
    name = f"HUSH 主旅程 {time.strftime('%m%d-%H%M%S')}"
    body = {"name": name, "description": "HUSH 自动建的一次性项目，跑完即弃",
            "audit_object": "HUSH 目标单位", "audit_period": "2026-01-01~2026-12-31",
            "auto_scaffold": True}
    # 本步的每一次 HTTP 调用都不带自己的 except：连不上/太慢一律冒到步级唯一出口
    # `_http_outcome`，判词只由异常类型决定（I-4；旧写法只有"第一次调用"有独立分支，
    # 于是同一个 ConnectError 在 POST 上是 BLOCKED、在 GET 上是 FAIL —— 评审探针 P6）。
    resp = client.post("/api/v1/projects/", token=tok, json_body=body)
    if resp.status_code not in (200, 201):
        return Check("j2_project_write_then_read", CHECK_FAIL, f"建项目 HTTP {resp.status_code}: {resp.text[:200]}",
                     command=f"POST {client.base_url}/api/v1/projects/")
    created = client.unwrap(resp)
    pid = created.get("id")
    if not pid:
        return Check("j2_project_write_then_read", CHECK_FAIL, f"建项目返回里没有 id：{sorted(created)[:10]}")
    try:
        # 偏离申报 D-T3-2：brief 写的是 `limit=50`，而 `GET /api/v1/projects/` 的真参数是
        # `page`/`page_size`（app/api/audit.py:390-404）—— 传 limit 会被 FastAPI **静默丢掉**，
        # 于是"读回"只看默认 20 条，副本库一旦攒出更多项目，这一步会红在分页上而不是红在行为上。
        listed = client.unwrap(client.get("/api/v1/projects/", token=tok, page_size=50))
        rows = _rows_of(listed, "项目列表")
    except AssertionError as exc:
        _rethrow_http_failure(exc)
        return Check("j2_project_write_then_read", CHECK_FAIL, f"项目列表读不回来：{exc}",
                     command=f"GET {client.base_url}/api/v1/projects/?page_size=50")
    hit = [r for r in rows if r.get("id") == pid]
    if not hit:
        return Check("j2_project_write_then_read", CHECK_FAIL,
                     f"POST 建出来了但列表里读不到（写后读不一致）：id={pid}",
                     command=f"GET {client.base_url}/api/v1/projects/?page_size=50")
    try:
        detail = client.unwrap(client.get(f"/api/v1/projects/{pid}", token=tok))
    except AssertionError as exc:
        _rethrow_http_failure(exc)
        return Check("j2_project_write_then_read", CHECK_FAIL, f"列表有它但详情读不回来：{exc}",
                     command=f"GET {client.base_url}/api/v1/projects/{pid}")
    if detail.get("name") != name:
        return Check("j2_project_write_then_read", CHECK_FAIL,
                     f"详情读回的名字是 {detail.get('name')!r}，不是写进去的 {name!r}")
    _RUNTIME["project_id"] = pid
    scaffolded = detail.get("audit_type")
    return Check("j2_project_write_then_read", CHECK_PASS,
                 f"建项目并读回（列表+详情一致），id={str(pid)[:8]}…，自动识别类型={scaffolded!r}")


def j3_upload_and_attach(client: hush_client.JourneyClient) -> Check:
    """J3（spec §5）：上传证据文档**并关联到项目**，再从项目侧读回。

    真人怎么点（抄前端，不是抄接口表）：`frontend/src/stores/documents.ts:85-95` 在上传时
    把 `project_id` 塞进 FormData，列表侧再用 `d.project_id === pid` 过滤（同文件 :75）。
    所以这一步断的是**关联**这件事，不是"上传返回 200"：
      1. `POST /documents/upload`（带 project_id 表单字段，与 UI 完全一致）；
      2. `GET /documents/project/{pid}` 里必须看得见这份文档；
      3. **对照组**：`GET /documents/project/<一个不存在的项目 id>` 里必须**看不见**它
         —— 看不见才叫"挂在这个项目上"，看得见就是"所有项目共享同一堆文件"。
         "看不见"认两种形状（评审 I-5：只认后一种会让最好的修法永远拿不到绿）：
         HTTP 404/422（产品直接拒绝未知 project_id），或 HTTP 200 而这一页里确实没有它。
         500 / 不是 JSON / 形状认不出来**不算**看不见 —— 那是没读到证据。
      4. `GET /documents/` 列表里这一条的 `project_id` 必须是我们写进去的那个。
    """
    try:
        return _j3_upload_and_attach(client)
    except AssertionError as exc:
        return _http_outcome("j3_upload_and_attach", exc)


def _j3_upload_and_attach(client: hush_client.JourneyClient) -> Check:
    tok = _RUNTIME.get("admin_token")
    pid = _RUNTIME.get("project_id")
    if not tok:
        return Check("j3_upload_and_attach", CHECK_BLOCKED, "j1 没拿到 token")
    if not pid:
        return Check("j3_upload_and_attach", CHECK_BLOCKED, "j2 没产出 project_id")
    content = ("被审计单位 2026 年差旅费报销明细（HUSH 一次性样本）\n"
               "张某 2026-03-02 火车票 1,200.00 元，事由：暂付工程款\n"
               "李某 2026-04-18 加油发票 3,600.00 元，连号三份\n").encode()
    files = {"file": ("hush-sample.txt", content, "text/plain")}
    # 偏离申报 D-T3-3：brief 的 j3 只上传、不关联，而名字与 spec §5 都写着 "and_attach"。
    # 这里按前端的真实姿势把 project_id 一起发出去 —— 不带它就测不到 F-4/F-20/F-21。
    # 与 j2 同一姿势：本步不给自己留独立 except，传输族一律冒到唯一出口（I-4）。
    resp = client.post("/api/v1/documents/upload", token=tok, files=files,
                       data={"project_id": str(pid)})
    if resp.status_code not in (200, 201):
        return Check("j3_upload_and_attach", CHECK_FAIL, f"上传 HTTP {resp.status_code}: {resp.text[:200]}",
                     command=f"POST {client.base_url}/api/v1/documents/upload (multipart, text/plain)",
                     hints=["扩展名白名单在 app/api/document.py:46 ALLOWED_DOCUMENT_EXTENSIONS；"
                            "实测（本轮）`.txt` **在**白名单里，所以真人第一份 .txt 材料不会因白名单被挡 —— "
                            "brief 预登记的 F-4 假设不成立，已按实测撤回"])
    info = client.unwrap(resp)   # 形状认不出 = EnvelopeError → 步级出口；不猜、不兜底
    doc_id = info.get("id")
    if not doc_id:
        return Check("j3_upload_and_attach", CHECK_FAIL, f"上传响应里没有文档 id：{sorted(info)[:10]}")
    _RUNTIME["document_id"] = doc_id
    file_path = str(info.get("file_path") or "")

    def _control_group_invisible(expected_id: object) -> tuple[bool, str]:
        """对照组（一个**不存在**的项目 id）里这份文档看不见吗？→ (看不见?, 拿不到证据时的成因)。

        判据语义（评审 I-5，本轮**修宽而不是删掉**）：`_BOGUS_PROJECT_ID` 不是真人会发出的请求
        （真人只会 GET 真项目 id），它唯一的角色是**负对照** —— "文档挂到了这个项目上"这句话
        只有在"换一个不存在的项目就看不见它"成立时才成立。它同时也是 F-21 那条兜底扫描
        （`app/api/document.py:1177-1180` 把整个 upload_dir 列为兜底搜索目录）唯一的证伪姿势。

        "看不见"有三种形状，前两种**都必须算**，第三种不算：
          1. HTTP 404 / 422 —— 产品按最直觉的方式修 F-21（未知 project_id 直接拒绝），
             项目侧与池侧全都正确。旧实现把它写成"对照组读不回来"→ j3 永远红，
             于是最好的那种修法拿不到绿（评审探针 P4 的原文），拖着 Task 9 的完成定义，
             最后诱人去放宽判据 —— 那是比假绿更坏的方向。
          2. HTTP 200 且 `items` 里确实没有这一条（含 `items:[]`）—— 兜底扫描被拆掉后的形状。
          3. **不算**：500、不是 JSON、`items` 形状认不出来 —— 那些是"没读到证据"，
             把它当对照通过，等于"服务端一坏我就绿"。
        """
        path = f"/api/v1/documents/project/{_BOGUS_PROJECT_ID}"
        try:
            resp = client.get(path, token=tok)
        except AssertionError as exc:  # 里面必然包含传输族，先按 I-4 上抛再折成因
            _rethrow_http_failure(exc)
            return False, f"{type(exc).__name__}: {exc}"
        if resp.status_code in (404, 422):
            return True, ""            # 产品拒绝未知 project_id = 它看不见这份文档
        try:
            rows = _rows_of(client.unwrap(resp), "对照组文档列表")
        except AssertionError as exc:
            _rethrow_http_failure(exc)
            return False, f"{type(exc).__name__}: {exc}"
        return not any(r.get("id") == expected_id for r in rows), ""

    def _items(path: str) -> tuple[list[dict], str]:
        """(这一页的行, 读不回来时的成因)。空列表 + 空成因 = 真的读到了"这里没有东西"。"""
        try:
            data = client.unwrap(client.get(path, token=tok))
        except AssertionError as exc:
            _rethrow_http_failure(exc)   # 同一个故障在本步任何一次调用上都是同一句判词
            return [], f"{type(exc).__name__}: {exc}"
        try:
            return _rows_of(data, "文档列表"), ""
        except AssertionError as exc:
            return [], f"{type(exc).__name__}: {exc}"

    problems: list[str] = []
    project_items, err = _items(f"/api/v1/documents/project/{pid}")
    if err:
        return Check("j3_upload_and_attach", CHECK_FAIL, f"项目文档列表读不回来：{err}",
                     command=f"GET {client.base_url}/api/v1/documents/project/{pid}")
    if not any(r.get("id") == doc_id for r in project_items):
        problems.append(f"上传成功但 `GET /documents/project/{str(pid)[:8]}…` 里看不见它（写后读不一致）")
    # 对照组：**不存在**的项目 id 也看得见同一份文件 → "关联"没有真的发生
    control_invisible, ctrl_reason = _control_group_invisible(doc_id)
    if ctrl_reason:
        problems.append(f"对照组这次**读不出证据**（成因已点名；不许把「没读到」当成「看不见」）：{ctrl_reason}")
    elif not control_invisible:
        problems.append(f"F-21：同一份文档在**不存在的项目** id（{_BOGUS_PROJECT_ID}）下也看得见 → "
                        "项目隔离是假的（app/api/document.py:1177-1180 把整个 upload_dir 列为兜底搜索目录）")
    # 列表端点里这一条的项目归属 —— 前端正是按这个字段过滤的
    pool_items, pool_err = _items("/api/v1/documents/?page_size=100")
    if pool_err:
        problems.append(f"文档列表读不回来：{pool_err}")
    else:
        mine = [r for r in pool_items if r.get("id") == doc_id]
        if not mine:
            problems.append("F-20：`GET /documents/` 的列表里找不到这份文档"
                            "（app/api/document.py:646 只扫 upload_dir 顶层，落进子目录的文件在列表里不存在）")
        elif str(mine[0].get("project_id") or "") != str(pid):
            problems.append(f"F-20：列表里这一条的 project_id={mine[0].get('project_id')!r}，不是写进去的 {pid!r}"
                            "（app/api/document.py:701 把它硬编码成空串，而 frontend/src/stores/documents.ts:75"
                            " 正是按这个字段过滤 → 真人在项目页刷新就看不见自己刚上传的文件）")
    if problems:
        return Check("j3_upload_and_attach", CHECK_FAIL,
                     f"上传成功 id={str(doc_id)[:8]}…（副本库，跑完即弃），但**关联**这一半不成立："
                     + "；".join(problems),
                     command=f"POST {client.base_url}/api/v1/documents/upload + "
                             f"GET {client.base_url}/api/v1/documents/project/{pid}",
                     hints=["F-4：`POST /documents/upload` 根本没有 project_id 形参"
                            "（app/api/document.py:226-231 只收 file），前端 documents.ts:94 发的表单字段被丢掉，"
                            "文件因此永远进不了 project_{id}/ 目录（而 j2 的 auto_scaffold 已经把该目录建好了）",
                            "修它 = 同时改产品行为（上传归属 + 列表过滤 + 兜底扫描三处），已超本任务预算 → 只登记不修",
                            f"落盘路径实测：{file_path or '(响应里没有 file_path)'}"])
    _RUNTIME["document_project_path"] = file_path
    return Check("j3_upload_and_attach", CHECK_PASS,
                 f"上传并挂到项目上：id={str(doc_id)[:8]}…，项目目录读得回、对照组读不回、"
                 f"列表里 project_id 一致")


#: 演示账号口令是**源码字面量**（F-3 的证据；只在这里出现一次，绝不进任何输出/日志）。
AUDITOR_DEMO_PASSWORD = "Auditor@2026!"


def chain_selftest(client: hush_client.JourneyClient, *, tamper_hook: object = None) -> list[Check]:
    """J8 那一族的**第三条说谎防护**：整链校验第一次的读数 + "篡改之后必须不等价"。

    存在理由（spec §5 的 J8 右半句 / 计划 Task 4 Step 1）：只在校验说 ok 的时候读一次，
    这一行永远绿；而"永远绿的门禁"就是装饰品。所以它必须**自己会被改坏**：
      1. 第一次 `POST /audit-events/verify` → `empty`（整张表没留痕）与 `ok=False` 各判一次 FAIL，
         两者不许混读（`app/api/audit_events.py:145-155` 明写 `empty` 是独立状态）；
      2. 给了 `tamper_hook` 就跑它（真跑时它对**副本库**改一行，绝不碰原件库 —— 那是 Task 5 的接线），
         然后**再验一次**：第二次仍说 ok → FAIL"防篡改是装饰品"；点名了 broken_at/reason → PASS；
      3. `tamper_hook=None` 时**只产 j8 一行**（没验的事不产一行绿的）。

    本轮（Task 4）只落地函数与它的常驻判据，**不接进 `JOURNEY_STEPS`**：计划把 j8/j8b 的
    接线与"真改一行副本库"的 tamper_hook 一起放在 Task 5（`task-5-brief.md` 的 Files 行点名
    `chain_selftest`，并且它的 Interfaces 行写着"Task 4 的测试已依赖其名与返回形状"）。
    两个名字本来就在声明面 `JOURNEY_CHECKS` 里，未接线 → 不进期望集 → 台账一行都不产，
    与本轮之前"没跑到的步不许假装跑过"同一口径。
    """
    token = _RUNTIME.get("admin_token")
    if not token:
        return [Check("j8_chain_continuous", CHECK_BLOCKED, "没有 admin token（j1 没跑成），整链校验发不出去"),
                Check("j8b_chain_tamper_is_detected", CHECK_BLOCKED, "同上：篡改那一半也无从判")]
    try:
        first = client.chain_verify(str(token))
    except AssertionError as exc:
        # 判词仍由异常类型决定（I-4）：连不上 = BLOCKED、太慢 = FAIL、答得不成形状 = FAIL。
        # j8b 这时记 BLOCKED 而不是 FAIL —— 它没被试到，说"装饰品"是没有证据的指控。
        return [_http_outcome("j8_chain_continuous", exc),
                Check("j8b_chain_tamper_is_detected", CHECK_BLOCKED,
                      "第一次整链校验就没跑成，篡改这一半没有证据可判（成因见 j8 那一行）")]
    problems: list[str] = []
    if first.get("empty"):
        problems.append("轨迹表是空的（“没留痕”不等于合规，spec §5 J8）")
    if not first.get("ok"):
        problems.append(f"整链校验第一次就不 ok：broken_at={first.get('broken_at')} reason={first.get('reason')}")
    j8 = Check("j8_chain_continuous", CHECK_FAIL if problems else CHECK_PASS,
               "；".join(problems) if problems else f"链连续：total={first.get('total')}，verify ok")
    if tamper_hook is None:
        return [j8]
    try:
        tamper_hook()  # type: ignore[operator]
    except Exception as exc:  # noqa: BLE001 - 篡改动作自己炸了要落在行里，不许带走整本台账（R-H5）
        return [j8, Check("j8b_chain_tamper_is_detected", CHECK_FAIL,
                          f"篡改动作本身失败：{type(exc).__name__}: {exc}",
                          hints=["这一行红的是**工具**不是产品：先确认改的是副本库、库没被别的会话占着"])]
    try:
        second = client.chain_verify(str(token))
    except AssertionError as exc:
        return [j8, _http_outcome("j8b_chain_tamper_is_detected", exc)]
    if second.get("ok"):
        return [j8, Check("j8b_chain_tamper_is_detected", CHECK_FAIL,
                          "改了库里的内容，整链重算却说 ok —— 防篡改是装饰品",
                          command="UPDATE audit_events SET payload_json=… 之后 POST /api/v1/audit-events/verify",
                          hints=["这条 FAIL 是**产品**的病：哈希链没能在内容变化时报警，spec §5 J8 右半句不成立"])]
    return [j8, Check("j8b_chain_tamper_is_detected", CHECK_PASS,
                      f"篡改被点名：broken_at={second.get('broken_at')} reason={second.get('reason')}",
                      hints=["这一行的 PASS 只等于“改一行会被发现”；它不代替 j8 那一行的连续性结论"])]

#: 本轮（Task 3）**真的接线**的旅程步骤：期望集（`main()` 喂给 `planned_names(only=…)`）
#: 与产出集（`run_journey()` 逐个调用）都从这张表来，但两处各写一次 —— 摘掉任何一处都会
#: 让台账在"没跑到/未登记"上点名（Task 2 复审 N-7/N-8 的口径）。Task 4/5 往这里加 j4…j9。
JOURNEY_STEPS: tuple[tuple[str, Callable[[hush_client.JourneyClient], Check]], ...] = (
    ("j1_login_two_roles", j1_login_two_roles),
    ("j2_project_write_then_read", j2_project_write_then_read),
    ("j3_upload_and_attach", j3_upload_and_attach),
)


def _client_for(base_url: str) -> hush_client.JourneyClient:
    """JourneyClient 的**唯一**创建点。

    常驻回归用 `transport=httpx.MockTransport(...)` 在这里换掉套接字（不是把整个客户端换成桩），
    所以 j1–j3 里"发什么请求、怎么解信封"这段真码在测试里也是真跑的。
    """
    return hush_client.JourneyClient(base_url)


def planned_steps(only: str) -> tuple[str, ...]:
    """本轮输入打算**跑**哪些已接线的步骤（`--only` 是过滤器，不是追加器）。"""
    wanted = {part.strip() for part in only.split(",") if part.strip()}
    if not wanted:
        return tuple(name for name, _ in JOURNEY_STEPS)
    return tuple(name for name, _ in JOURNEY_STEPS if name in wanted)


def expectation_input(only: str, *, serve_only: bool) -> str:
    """把本轮**输入**折成 `planned_names(only=…)` 那一个参数（期望集唯一的喂法）。

    三段都在里面，缺一就说谎：
      * `planned_steps(only)` —— 已接线且被 `--only` 选中的步骤；`--serve-only` 时**整段为空**：
        那条路上使用者是 Playwright，HUSH 只把服务留着、自己一步都不跑，所以连"打算跑"都不许声明；
      * `only` 里写了的**原始**名字 —— 含没登记过的拼写。它们照收（`--serve-only` 时同样不收，
        因为那条路连 `--only` 都不适用），于是"拼错的步骤名"以"没跑到"点名而不是静默消失；
      * 去重保序（`dict.fromkeys`），否则 `--only j1,j1` 会喂出两个 j1。
    """
    if serve_only:
        return ""
    requested = tuple(part.strip() for part in only.split(",") if part.strip())
    return ",".join(dict.fromkeys(planned_steps(only) + requested))


def run_journey(client: hush_client.JourneyClient, *, tamper_hook: object = None,
                steps: tuple[str, ...] | None = None, budget_s: float | None = None) -> list[Check]:
    """按序跑 `steps`（默认 = 全部已接线步骤）；**超预算就停**（spec §5：主旅程 ≤ 6 分钟）。

    这里的"停"是**步骤之间**的闸门：单步里挂死的 HTTP 调用由 `JourneyClient` 的 30s 超时兜着，
    真正的看门狗（能把卡死的那一步杀掉）仍按计划留在 Task 6，本文件没有任何一处按时间判红。
    剩下没跑的步骤**照样产出行**（BLOCKED 并写明预算耗尽），否则台账会以"没跑到"点名 ——
    那是对的，但成因必须有名有姓，不能让人去猜是执行器漏了还是产品坏了。
    `steps`/`budget_s` 两个关键字参数是偏离申报 D-T3-5（brief 原文只有 `tamper_hook`）：
    期望集与产出集要靠**同一个** `planned_steps()` 结果对上，而预算要能在常驻回归里被钉住。
    `tamper_hook` 是 Task 5 的 j8b 接线位，本轮不消费。
    """
    chosen = planned_steps("") if steps is None else tuple(steps)
    by_name = dict(JOURNEY_STEPS)
    out: list[Check] = []
    started = time.monotonic()
    budget = TIMEBOX["journey"] if budget_s is None else budget_s
    for index, name in enumerate(chosen):
        elapsed = time.monotonic() - started
        if elapsed > budget:
            for skipped in chosen[index:]:
                out.append(Check(skipped, CHECK_BLOCKED,
                                 f"主旅程预算 {budget:.0f}s 在第 {index + 1} 步前耗尽（已用 {elapsed:.1f}s），本步未跑",
                                 hints=["这一步没跑 ≠ 这一步通过；预算是 spec §5 的数，不是这里量出来的"]))
            break
        out.append(by_name[name](client))
    return out


def run_breadth(client: object) -> list[Check]:  # Task 6 填实
    raise NotImplementedError("全域三查在 Task 6 接线；本任务不产出任何巡检行")


def reuse_base_url_check(base_url: str) -> Check:
    """`--base-url` 复用别人起的服务时，至少证明它真的在答话（探针 `hush_server.READY_PATH`）。

    两条边界都不许被一个 PASS 盖掉：
      * 连不上/答 非-200 = BLOCKED —— "我连的那个服务没在跑"是前置缺失，不是产品缺陷，也不是绿灯；
      * 它连的是**哪个库**HUSH 无从验证。按 `.env` 起的服务连的是 `data/audit.db` **原件**
        （评审 §12 记的本机 6 个 2026-10-19 存量 uvicorn 正是这种形状），拿它跑旅程就是把原件当靶
        —— 这个风险由台账明写，而不是靠使用者记得。
    """
    url = f"{base_url}{hush_server.READY_PATH}"
    try:
        resp = hush_server.httpx.get(url, timeout=3.0)
    except Exception as exc:  # 未就绪期间的连接错误一律是"这台机器上没这个东西"，记 BLOCKED
        return Check("boot_server", CHECK_BLOCKED,
                     f"复用的服务 {base_url} 不应答（{type(exc).__name__}: {exc}）",
                     command=f"curl {url}",
                     hints=["--base-url 指向一个没在跑（或没装本应用）的端口 —— 这是前置缺失，不是产品缺陷"])
    if resp.status_code != 200:
        return Check("boot_server", CHECK_BLOCKED,
                     f"复用的服务 {url} 返回 HTTP {resp.status_code}，不像本应用在答话",
                     command=f"curl {url}",
                     hints=["探针路径来自 hush_server.READY_PATH（进程活着 ≠ 连得上库，见 Task 1 的 M-1）"])
    return Check("boot_server", CHECK_PASS,
                 f"复用已经在跑的服务 {base_url}（{hush_server.READY_PATH} 答 200）",
                 hints=["该服务连的是哪个库 HUSH 无法验证：按 .env 起的服务连的是 data/audit.db 原件，"
                        "拿它跑旅程就是把原件当靶 —— 要 HUSH 自己起服务就别用 --base-url",
                        "HUSH 不自起自拆 → 拆场三判本轮不适用，因此也不进期望集"])


def snapshot_repo_evidence() -> tuple[list[str], tuple[tuple[str, bool, int, int, int, str], ...]] | None:
    """起跑前要对比的两面证据（I-6：只有第一面不够）。取不到就返回 None，由拆场那步记 BLOCKED。

      1. `worktree_snapshot()` —— `git status --porcelain`：只覆盖 tracked/未跟踪面；
      2. `db_family_fingerprint(data/audit.db)` —— 原件库**家族**指纹（size/mtime_ns/ctime_ns/md5
         加按名字前缀扫到的旁路）：补上 gitignored 与"只动元数据"那一类。与 tests/conftest.py
         的 N71 整轮守卫同源，所以口径必须一致（R-H8：`audit.db.backup_*` 也在"不许变"里）。
    """
    try:
        return hush_server.worktree_snapshot(), hush_server.db_family_fingerprint(hush_server.DEV_DB)
    except (hush_server.ServerLifecycleError, OSError):
        return None


def _teardown_checks(
    *, scratch: Path | None, own_service: bool,
    before: tuple[list[str], tuple[tuple[str, bool, int, int, int, str], ...]] | None,
) -> list[Check]:
    """拆场三判：child 没了 / scratch 真删掉了 / 仓库与原件库没被写脏。只产 Check，不 return。

    R-H6：`remove_scratch_dir` 不幂等（路径已不存在要响亮报错）—— 它是本文件里该函数的**唯一**
    调用点，except/finally 里都不许再调第二遍。
    """
    if not own_service:
        return []  # --base-url 连的是别人起的服务：HUSH 既不拆它，也不替它声称"拆场干净"
    out: list[Check] = []

    handle = _RUNTIME.get("handle")
    if isinstance(handle, hush_server.ServerHandle):
        try:
            hush_server.shutdown(handle)
        except hush_server.ServerLifecycleError as exc:
            out.append(Check("teardown_clean", CHECK_FAIL, f"拆场没拆干净：{exc}",
                             hints=["残留服务会把下一轮的“端口被占”读成产品缺陷；这条归工具不归产品", R_H7_HINT]))
        else:
            gone = handle.proc.poll() is not None
            out.append(Check(
                "teardown_clean", CHECK_PASS if gone else CHECK_FAIL,
                f"shutdown 拿到的那个直接 child pid={handle.proc.pid} 已离场（rc={handle.proc.returncode}）"
                if gone else f"pid={handle.proc.pid} terminate+kill 之后仍在场，属残留",
                hints=[] if gone else [R_H7_HINT],
            ))
    else:
        out.append(Check("teardown_clean", CHECK_PASS, "本轮没有自起的服务可拆（成因见 boot_server 那一行）"))

    if scratch is None:
        out.append(Check("teardown_scratch_removed", CHECK_PASS,
                         "scratch 目录没建出来（成因见 boot_server 那一行），本轮无目录可拆"))
    else:
        try:
            hush_server.remove_scratch_dir(scratch)
        except hush_server.ServerLifecycleError as exc:
            out.append(Check("teardown_scratch_removed", CHECK_FAIL, str(exc),
                             hints=["残留必须响亮：下一轮会把“上一轮没拆干净”读成“产品坏了”"]))
        else:
            out.append(Check("teardown_scratch_removed", CHECK_PASS,
                             f"{scratch.name} 已删除（`remove_scratch_dir` 本轮只被调用一次，R-H6）"))

    after = snapshot_repo_evidence()
    if before is None or after is None:
        out.append(Check("teardown_no_repo_writes", CHECK_BLOCKED,
                         "取不到“没写脏”的证据（git 不可用或 data/ 读不了）—— 未验证不等于通过",
                         hints=["这一行红/绿的强度取决于 hush_server.worktree_snapshot 与指纹读取，两者都要能跑"]))
    else:
        dirty = [line for line in after[0] if line not in before[0]]
        drift = hush_server.fingerprint_drift(before[1], after[1])
        if dirty or drift:
            out.append(Check(
                "teardown_no_repo_writes", CHECK_FAIL,
                "HUSH 把仓库写脏了："
                + (f"git 面新增 {dirty[:5]}" if dirty else "")
                + (f"；原件库家族漂移 {drift[:5]}" if drift else ""),
                hints=["运行期产物只准落 .superpowers/tmp；出现在这里就是 N24 同族病",
                       "漂移项按 R-H8 的口径连 data/audit.db.backup_before_cleanup 一起算"],
            ))
        else:
            out.append(Check(
                "teardown_no_repo_writes", CHECK_PASS,
                f"git 面没多出行，且原件库家族 {len(before[1])} 项指纹纹丝不动（I-6 的两面证据都取到了）",
            ))
    return out


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="HUSH 人工使用模拟器（只走 HTTP）")
    parser.add_argument("--serve-only", action="store_true",
                        help="只起服务并把 base_url/port 写进 --port-file，等 SIGINT/stdin 关闭（Playwright 用）")
    parser.add_argument("--port-file", type=Path, default=None,
                        help="--serve-only 时写 base_url 的文件（仓库内一律拒绝，除 .superpowers/tmp/ 之下）")
    parser.add_argument("--base-url", default=None, help="连一个**已经在跑**的服务（不自己起，便于复现）")
    parser.add_argument("--json", action="store_true", help="输出机器可读结果（不含任何口令）")
    parser.add_argument("--only", default="",
                        help="只跑这些步骤名，逗号分隔（调试用；过滤的是**已接线**的步骤，"
                             "写了没接线的名字会得到台账一句「没跑到」）")
    return parser


def port_file_refusal(path: Path) -> str | None:
    """`--port-file` 的落点栅栏（Min-5）：仓库内一律拒绝，唯一例外是运行期产物根 `.superpowers/tmp/`。

    这是个能往任意路径写文件的开关。口径与 `hush_server.make_scratch_db` 对 `data/` 的拒绝一致
    并**更严一档**：整个仓库都不许写（往 `data/` 写会让 N71 的整轮守卫红，往别处写就是给仓库
    留脏文件），仓库外（系统 tmp、Playwright 自己的目录）放行。返回 None = 放行。
    """
    resolved = Path(path).expanduser().resolve()
    repo = Path(hush_server.REPO_ROOT).resolve()
    runtime_tmp = repo / ".superpowers" / "tmp"
    if not resolved.is_relative_to(repo):
        return None
    if runtime_tmp in resolved.parents:
        return None
    return f"{resolved} 在仓库里（运行期产物只准落 {runtime_tmp} 之下或仓库外）"


def _serve_only(*, args: argparse.Namespace, scratch: Path | None) -> bool:
    """`--serve-only` 的正常路径：写出 base_url，阻塞到 stdin 关闭。返回"是否真的服务过"。

    `False` = 不是 serve-only 模式，或服务根本没起来 —— 两种都交回主流程把整本台账打出来，
    起不来也要有名有姓，不许只印一行就走。**True** 时退出码不在这里定：拆场在上一层的
    `finally` 里跑，结论由 `_emit_serve_only_verdict()` 跟着拆场结果给（I-1：Task 7 的
    Playwright `globalTeardown` 只吃这一个码，它必须等于拆场结论）。
    """
    if not args.serve_only:
        return False
    handle = _RUNTIME.get("handle")
    if not isinstance(handle, hush_server.ServerHandle):
        return False
    port_file = args.port_file or ((scratch / "port") if scratch is not None else None)
    print(f"# HUSH serve-only ready {handle.base_url}"
          + (f"（写进 {port_file}；stdin 关闭即拆场）" if port_file is not None else "（stdin 关闭即拆场）"),
          flush=True)
    if port_file is not None:
        port_file.parent.mkdir(parents=True, exist_ok=True)
        port_file.write_text(handle.base_url, encoding="utf-8", newline="\n")
    _wait_for_stdin_close()
    return True


def _run_journey_phase(steps: tuple[str, ...], *, skip: bool) -> list[Check]:
    """有可连的服务就跑旅程，没有就**一行都不产**（台账会按期望集补"没跑到"并判红）。

    `skip` = `--serve-only`：那条路上 Playwright 才是使用者，HUSH 替它把服务留着、自己不动它
    （stdout 契约也只有"ready 行 + 拆场结论行"两行，见 `_serve_only` 的 docstring）。

    执行器自己在这里炸掉时绝不许把整本台账一起带走（R-H5 的那个形状）：产**一行故意没登记过**的
    响亮行，于是台账同时以"未登记"与"没跑到"两处点名它 —— 崩溃不会变成一个安静的 0。
    """
    base_url = _RUNTIME.get("base_url")
    if skip or not base_url or not steps:
        return []
    client = _client_for(str(base_url))
    try:
        return run_journey(client, steps=steps)
    except Exception as exc:  # noqa: BLE001 - 这里要的就是"什么都不放过"
        return [Check("journey_crashed(执行器自己炸了)", CHECK_FAIL,
                      f"{type(exc).__name__}: {exc}",
                      hints=["这一行**故意**不在声明面里：执行器炸了必须让台账红两次（未登记 + 少产出），"
                             "而不是留一个没人解释的空档。剧本里每一步自己就该把异常收成语义行。"])]
    finally:
        client.close()


def _emit_serve_only_verdict(checks: list[Check]) -> int:
    """serve-only 只印**一行**拆场结论（整本台账会干扰 globalSetup 解析那行 ready）。

    坏掉的项按名字=状态点名；全绿时印 PASS。stdout 契约因此是"ready 行 + 拆场结论行"两行，
    第三件事由退出码表达：0=拆场干净，非 0=见那行点名的项。
    """
    bad = [f"{c.name}={c.status}" for c in checks if c.status != CHECK_PASS]
    code = exit_code(checks)
    print(f"# HUSH 拆场结论: {'PASS' if not bad else ' '.join(bad)}", flush=True)
    return code


def _wait_for_stdin_close() -> None:
    try:
        while True:
            if not sys.stdin.readline():
                return
            time.sleep(0.2)
    except (OSError, ValueError):
        return


def _emit(checks: list[Check], started: float, *, as_json: bool) -> None:
    counts = {CHECK_PASS: 0, CHECK_FAIL: 0, CHECK_BLOCKED: 0}
    for item in checks:
        counts[item.status] = counts.get(item.status, 0) + 1
    code = exit_code(checks)
    if as_json:
        print(json.dumps({  # 只印名字/状态/成因：口令、密钥、进程环境一律不出现在这里
            "checks": [{"name": c.name, "status": c.status, "detail": c.detail} for c in checks],
            "counts": counts,
            "elapsed_s": round(time.monotonic() - started, 1),
            "exit_code": code,
        }, ensure_ascii=False))
        return
    for c in checks:
        print(f"{c.status:<8}{c.name} —— {c.detail}")
        if c.command:
            print(f"        $ {c.command}")
        for hint in c.hints:
            print(f"        ↳ {hint}")
    print(f"\n小计: PASS={counts[CHECK_PASS]} FAIL={counts[CHECK_FAIL]} BLOCKED={counts[CHECK_BLOCKED]}"
          f"（用时 {time.monotonic() - started:.1f}s；预算 {TIMEBOX['total'] / 60:.0f} 分钟只是对照，"
          f"本文件没有任何一处按它判红）")
    if code == EXIT_FAIL:
        print("结论: 有 FAIL —— 见上，逐条有名有姓。")
    elif code == EXIT_BLOCKED:
        print("结论: 没有 FAIL 但有 BLOCKED（缺的前置已逐条写明）。这不是绿灯。")
    else:
        print("结论: 全部 PASS。")


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.serve_only and args.base_url:
        parser.error("--serve-only 与 --base-url 互斥")
    if args.port_file is not None and not args.serve_only:
        parser.error("--port-file 只在 --serve-only 下有意义（普通模式的 base_url 在台账里，不写文件）")
    if args.port_file is not None:
        refusal = port_file_refusal(args.port_file)
        if refusal is not None:
            parser.error(f"--port-file 的落点被拒绝：{refusal}")

    started = time.monotonic()
    own_service = args.base_url is None
    # 期望集与产出集**同源两处写**（Task 2 复审 N-7/N-8）：`expectation_input()` 从本轮**输入**
    # （`--only` + `--serve-only`）算出打算跑哪些步骤并喂给 `planned_names()`；下面
    # `_run_journey_phase()` 只可能产出同一张表（`planned_steps()`）选中的那些行。
    # 两处任何一处被改成"看已产出的行"，`test_no_argv_shape_may_absorb_an_undeclared_row` 就会红。
    steps = planned_steps(args.only)
    expected = planned_names(
        own_service=own_service,
        only=expectation_input(args.only, serve_only=args.serve_only),
    )
    before = snapshot_repo_evidence() if own_service else None
    checks: list[Check] = []
    teardown: list[Check] = []
    scratch: Path | None = None
    served = False
    try:
        if own_service:
            try:
                scratch = hush_server.make_scratch_dir(time.strftime("%Y%m%d-%H%M%S"))
            except OSError as exc:
                checks.append(Check("boot_server", CHECK_BLOCKED,
                                    f"scratch 目录都建不出来：{type(exc).__name__}: {exc}",
                                    hints=["运行期产物只准落 .superpowers/tmp —— 仓库 data/ 里写东西会让全量套件变红"]))
            else:
                checks.extend(boot_checks(
                    port=hush_server.pick_free_port(), scratch=scratch,
                    admin_password=session_admin_password(),
                ))
        else:
            base_url = str(args.base_url).rstrip("/")
            _RUNTIME["base_url"] = base_url
            checks.append(reuse_base_url_check(base_url))
        # Task 3 接线处：`JourneyClient(_RUNTIME["base_url"])` → `run_journey()`（J1–J3）。
        # 服务没起来 → `_RUNTIME` 里没有 base_url → 一行旅程都不产，由台账按期望集补"没跑到"（R-H3）。
        # `run_breadth()`（全域三查）仍是 Task 6 的活，它产的名字要另外并进 `planned_names(breadth_ran=…)`。
        checks.extend(_run_journey_phase(steps, skip=args.serve_only))
        served = _serve_only(args=args, scratch=scratch)
    finally:
        # R-H3：声明过的项必须有人产出（缺的由 assemble_ledger 补 BLOCKED 行）；
        # R-H5：finally 里不许 return（那会把 try 里的异常吞掉）。所以拆场只**产 Check**，
        # 台账与输出留在正常路径上做。
        teardown = _teardown_checks(scratch=scratch, own_service=own_service, before=before)
        checks.extend(teardown)

    # I-1：serve-only 的退出码就是拆场结论码（Playwright 的 globalTeardown 只吃这一个数）。
    # 服务没起来时 served=False，落回下面整本台账那条路 —— BLOCKED 也要有名有姓。
    if served:
        return _emit_serve_only_verdict(teardown)

    full = assemble_ledger(checks, expected)[0]
    _emit(full, started, as_json=args.json)
    return exit_code(full)


if __name__ == "__main__":
    raise SystemExit(main())
