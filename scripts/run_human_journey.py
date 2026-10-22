#!/usr/bin/env python
"""HUSH 人工使用模拟器 —— 只走 HTTP 的角色剧本执行器（规格 §4/§7/§9）。

形状沿用 scripts/prove_* 那套被反复验证有效的判据结构：
逐项 PASS/FAIL/BLOCKED + 小计 + 台账自检 + 退出码。退出码 2 是 argparse 的用法错误（全族一致），
不是结论态。**没有 skip**：跑不动就是 BLOCKED 并写明缺什么。

设计上的两条硬线：
  * 不 import app/ 内部 —— 测的是"人看得见的行为"，不是"内部函数还在不在"；
  * 期望项从**输入**派生（本轮模式 + 打算跑哪些步骤），**不许**从已产出的行回填 —— 否则少产出
    一行时台账会自报"完整"（R37/WI2 与终审 C-1 两次都是这个病）。

本文件当前是 Task 2 的骨架：`Check`/台账/退出码/CLI/`--serve-only`/`--json`/`--base-url` 加
"起服务 → 拆场"这条最小闭环。`run_journey()`（J1–J9）与 `run_breadth()`（全域三查）在
Task 3–6 填实，接线点就是 `planned_names()` 期望集与 `main()` 里那句注释 —— 骨架阶段的运行
**不产出**任何旅程行，因此也不声称跑过旅程（要跑会由台账按期望集补"本轮没跑到"并判红）。

三条来自 Task 1 评审的下游约束（不是建议，是本文件的判据，见 tests/test_hush_executor.py）：
  * R-H6 `remove_scratch_dir` 不幂等 → 全文件只允许一个调用点，就在 `_teardown_checks()` 里；
  * R-H7 `shutdown()` 只收割它拿到的那个直接子进程（真服务是两层进程、监听套接字在孩子手上，
    今天拆得干净靠 job object 不是靠它）→ `teardown_clean` 只断"那个 child 没了"，
    结论文本里不许出现"进程树"这种它做不到的承诺（树收割是 Task 7/8 的前置）；
  * I-6 `worktree_snapshot` 只看得见 tracked/未跟踪面，gitignored 的写动作一律看不见 →
    "没把仓库弄脏"由**两面**证据各判一次：git 新增行 + 原件库家族指纹漂移（与 conftest 的
    N71 整轮守卫同源）。scratch 一律落 `.superpowers/tmp/`，往仓库 `data/` 写东西会让全量套件变红。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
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
#: 只剩 `total` 一个键有消费者（`_emit` 那句对照）；`journey`/`breadth` 是零消费者的死数据，
#: 等 Task 6 真按它们判红时再随看门狗一起加回来。
TIMEBOX = {"total": 30 * 60.0}
#: `teardown_clean` 的边界提示（R-H7）：结论只覆盖它拿到的那个 child，不覆盖进程树。
R_H7_HINT = (
    "这一行只断 `shutdown()` 拿到的那个直接 child；两层进程与进程树收割的边界见 "
    "scripts/hush_server.py 模块 docstring（R-H7）—— 树收割是 Task 7/8 的前置，不是这里的保证。"
)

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


def boot_checks(*, port: int, scratch: Path, admin_password: str | None = None) -> list[Check]:
    """起服务这一步自己也要进台账：起不来 = BLOCKED（不是 FAIL，不是绿灯）。

    `handle` 在 `Popen` 成功之后就登记进 `_RUNTIME`（不是"就绪之后"）—— 否则
    `wait_ready()` 超时/提前退出这条路径会留下一个没人收的活 uvicorn（Task 1 评审 M-2 的下游形态）。
    """
    anchored = original_db_anchor_check()
    if anchored is not None:
        return [anchored]
    password = session_admin_password(admin_password)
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
        tail, masked = _log_tail(log_path, (password,))
        if tail:
            hints.insert(
                0,
                f"{log_path.name} 尾部已内联留证（上限 {LOG_TAIL_LINES} 行；scratch 连同日志会被拆场删掉，"
                f"路径留着也读不回来）"
                + (f"，命中口令 {masked} 处、已脱敏" if masked else "，未发现口令")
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
def run_journey(client: object, *, tamper_hook: object = None) -> list[Check]:  # Task 3–5 填实
    raise NotImplementedError("主旅程 J1–J9 在 Task 3–5 接线；本任务不产出任何旅程行")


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
                        help="只跑这些步骤名，逗号分隔（调试用；Task 3–6 接线前它只会得到“本轮没跑到”）")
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
    expected = planned_names(own_service=own_service, only=args.only)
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
        # Task 3–6 从这里接线：client = JourneyClient(_RUNTIME["base_url"], ...) → run_journey/run_breadth，
        # 并把步骤名同时喂给上面的 planned_names()（期望集与产出集必须同源不同笔）。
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
