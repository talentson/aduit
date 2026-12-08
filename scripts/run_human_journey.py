#!/usr/bin/env python
"""HUSH 人工使用模拟器 —— 只走 HTTP 的角色剧本执行器（规格 §4/§7/§9）。

形状沿用 scripts/prove_* 那套被反复验证有效的判据结构：
逐项 PASS/FAIL/BLOCKED + 小计 + 台账自检 + 退出码。退出码 2 是 argparse 的用法错误（全族一致），
不是结论态。**没有 skip**：跑不动就是 BLOCKED 并写明缺什么。

设计上的两条硬线：
  * 不 import app/ 内部 —— 测的是"人看得见的行为"，不是"内部函数还在不在"；
  * 期望项从**输入**派生（本轮模式 + 打算跑哪些步骤），**不许**从已产出的行回填 —— 否则少产出
    一行时台账会自报"完整"（R37/WI2 与终审 C-1 两次都是这个病）。

本文件当前的形状（Task 9 收尾时重写这一段；上一版还写着"本文件当前是 Task 3 的形状 …
`run_breadth()`（全域三查）仍在 Task 6 接线" —— 那是 Task 3 当天的真话，后来一直没人跟着代码走）：
`Check`/台账/退出码/CLI/`--serve-only`/`--json`/`--base-url` +
"起服务 → 跑主旅程 J1–J9 → 全域三查 → 拆场"这一条闭环，`JOURNEY_STEPS` 是 J1–J9 的步骤表，
`run_breadth()` 自 Task 6 起已接线并在每轮整跑里真跑。台账完整性判据自己给数：
收尾整跑印出 `期望 103 项（从输入派生）；实发 103 项` 与 `小计: PASS=42 FAIL=30 BLOCKED=32`
（工件 `.superpowers/t9/t9_closeout_journey.txt`）。
J1–J9 的**期望集**由 `main()` 把 `planned_steps()` 的结果喂给 `planned_names(only=…)`（从输入派生），
**产出集**由 `run_journey()` 逐个调用同一张表 ——
同源、两处各写一次：摘掉任何一处，台账都会在"没跑到/未登记"上点名，而不是安静地少一行。

三条来自 Task 1 评审的下游约束（不是建议，是本文件的判据，见 tests/test_hush_executor.py）：
  * R-H6 `remove_scratch_dir` 不幂等 → 全文件只允许一个调用点，就在 `_teardown_checks()` 里；
  * R-H7 `shutdown()` 拆的是它拿到的那个直接 child；Task 7 起它还会**趁孩子活着时登记后代**、
    拆完再复核 `netstat` 上那个端口真的没人 LISTENING（残留就抛，PID 点名）——
    但 `teardown_clean` 那一行的**结论**仍然只断"给它的 child 没了"，因为这一行拿到的是
    `shutdown` 有没有抛，不是"端口空了"这句话本身（端口那一半由 `server_session`/globalTeardown
    各自复核，见 tests/test_hush_server.py 的 R-H29 那组）；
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
import re
import socket
import sqlite3
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import httpx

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
    "j3b_upload_zero_byte_rejected",
    "j3b_upload_overlong_name_rejected",
    "j3b_upload_illegal_type_rejected",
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
#: 预算：`journey` 与 `breadth` 两个键**都有消费者**（`run_journey()` 在步骤之间查它、
#: `run_breadth()` 在**域与域之间**查它），超了就停下把剩下的行逐行产成 BLOCKED —— 不是"印了但不判"。
#: 两条都不是看门狗：单步里挂死的 HTTP 调用由 `JourneyClient` 的显式 timeout 兜着，
#: 杀不掉卡死的单步（spec §7 的 wall-clock 上限在这一版仍是"步/域之间"的闸门）。
#: 复审 N-3 盯的是"写着预算却没有一处按它动作"：常驻判据
#: `test_timebox_journey_key_is_actually_consumed` 与 `test_timebox_breadth_key_is_actually_consumed`
#: 各把这两个键改成一个不可能的数，看执行器是否真的停下来。数取自 spec §7（逐字）。
TIMEBOX = {"total_reference_only": 30 * 60.0, "journey": 6 * 60.0, "breadth": 20 * 60.0}
#: ↑ 第三个键**不是闸**（它唯一的用处是 `:3235` 那行打印，且那句话自己写着"只是对照"）；
#: 以前它叫 `total`，放在叫 TIMEBOX 的字典里就会被后来人读成"到 30 分钟会停"（Task 8 复审结转项，
#: 裁定 R-H36 的残余）。改名 = 让名字不再撒谎；打印出去的文案一个字没变。
#: `teardown_clean` 的边界提示（R-H7 → Task 7 的 R-H29）：结论只覆盖它拿到的那个 child。
R_H7_HINT = (
    "这一行只断 `shutdown()` 拿到的那个直接 child；后代收割与「拆完端口真的没人听」的复核在 "
    "scripts/hush_server.py 的 `shutdown()` 里做（R-H29），它抛出来时这一行才红 —— "
    "两层进程的形状见该模块 docstring（监听套接字在真解释器手上，不在重定向器手上）。"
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



def _wants_disposable_db(flag: bool = False) -> bool:
    """CLI `--disposable-db` 或环境变量 HUSH_DISPOSABLE_DB=1/true/yes。默认关闭。"""
    if flag:
        return True
    return os.environ.get("HUSH_DISPOSABLE_DB", "").strip().lower() in {"1", "true", "yes"}


def _make_disposable_scratch_db(scratch_dir: Path) -> Path:
    """在 scratch 里合成一个空 sqlite，而不是复制 data/audit.db 原件。

    给孤立 worktree 的 Playwright 工作台旅程用：服务以 ENV=development 启动后
    会自己 create_all + ensure_default_admin。落点必须在 data/ 之外
    （与 make_scratch_db 同口径）。本函数绝不读取、复制或打开工作树 / 主库的 data/audit.db。
    """
    resolved_scratch = scratch_dir.resolve()
    data_dir = hush_server.DATA_DIR.resolve()
    if resolved_scratch == data_dir or data_dir in resolved_scratch.parents:
        raise hush_server.ServerLifecycleError(
            f"scratch_dir 不许落在 {data_dir} 里面：{scratch_dir} —— 一次性空库也必须与 data/ 分目录。"
        )
    dest = scratch_dir / "hush-audit.db"
    if dest.exists():
        raise hush_server.ServerLifecycleError(
            f"一次性空库目标已存在：{dest} —— 拒绝覆盖，避免误伤已有文件。"
        )
    scratch_dir.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(dest)
    con.close()
    return dest


def _boot_scrub_secrets(password: str, handle: hush_server.ServerHandle | None) -> tuple[str, ...]:
    """N-2：BLOCKED 行的脱敏表 = 本轮口令 **+ 注进孩子的那一次性 `SECRET_KEY`**。

    Task 2 时父进程只知道自己那个口令，孩子的一次性密钥生成在 `build_server_env` 内部、拿不回来，
    于是内联日志尾部对密钥是**裸奔**的。现在 `ServerHandle.ephemeral_secrets` 把它带回来。
    去重 + 保序（`dict.fromkeys`）：同一个值出现两次只该算一次命中，否则 `masked` 会把读者引偏。
    """
    extra: tuple[str, ...] = handle.ephemeral_secrets if handle is not None else ()
    return tuple(dict.fromkeys((password, *extra)))


def port_occupant(port: int) -> str:
    """R-H25：这个端口现在有没有人在**监听**（有就说清是谁，没有就空串）。

    为什么用 connect 探测而不是 bind 探测：bind 试探要抢 `SO_REUSEADDR`，Windows 与 POSIX 语义
    不同，会把"已被占用"读成"可用"（这正是 R-H25 要防的假绿）；connect 只问"有没有人 accept"，
    两平台同一个答案。这里只给"有没有人"，PID 由 `hush_server.port_listener_pids()` 给
    （netstat 那一行），两侧共用同一个口径。

    存在的理由（实测，Task 7 的 red-before）：今天没有 `--port`，`--serve-only --port 8123`
    会被 argparse 的前缀匹配**静默**当成 `--port-file 8123`，然后服务起在随机空闲端口 6713、
    写 port-file、退出码 0。浏览器按钉死的 `:8000` 走的话，连的就是别人的后端。
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        if sock.connect_ex(("127.0.0.1", port)) != 0:
            return ""
    pids = hush_server.port_listener_pids(port)
    return (f"127.0.0.1:{port} 上已有进程在监听（netstat PID {pids}）"
            if pids else f"127.0.0.1:{port} 已有人在 accept（PID 取不到，netstat 现场核）")


def boot_checks(*, port: int, scratch: Path, admin_password: str | None = None, disposable_db: bool = False) -> list[Check]:
    """起服务这一步自己也要进台账：起不来 = BLOCKED（不是 FAIL，不是绿灯）。

    `handle` 在 `Popen` 成功之后就登记进 `_RUNTIME`（不是"就绪之后"）—— 否则
    `wait_ready()` 超时/提前退出这条路径会留下一个没人收的活 uvicorn（Task 1 评审 M-2 的下游形态）。

    R-H25：先查"这个端口有没有人"。占了就**当场 BLOCKED 并且不去起**，绝不顺延到下一个空闲端口 ——
    顺延 = 悄悄换靶，而靶换了结论没换就是假门禁。这一条对 `--port` 给的固定端口与
    `pick_free_port()` 给的临时端口同一口径（后者真被抢了同样是"这台机器上起不来"）。
    """
    if not disposable_db:
        anchored = original_db_anchor_check()
        if anchored is not None:
            return [anchored]
    occupied = port_occupant(port)
    if occupied:
        return [Check(
            "boot_server", CHECK_BLOCKED, f"{occupied} —— HUSH **不**顺延到别的空闲端口（顺延就是换靶）",
            command=f"uvicorn app.main:app --port {port}",
            hints=[f"要么把 {port} 腾出来，要么显式换一个没人用的 --port / HUSH_API_PORT（R-H25）",
                   "port-file 因此不会被写：使用者读到旧值或读不到，都比读到另一个靶好",
                   f"netstat -ano | findstr LISTENING | findstr :{port} 自己现量一次，别引用本行当证据",
                   "这一行归工具不归产品：它说的是本机端口，不是接口坏了"],
        )]
    password = session_admin_password(admin_password)
    handle: hush_server.ServerHandle | None = None
    try:
        db = (
            _make_disposable_scratch_db(scratch)
            if disposable_db
            else hush_server.make_scratch_db(scratch)
        )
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
    db_note = (
        f"一次性空库={db.name}（未复制原件库，由应用自己初始化）"
        if disposable_db
        else f"DB 副本={db.name}（原件一个字节没动）"
    )
    return [Check("boot_server", CHECK_PASS, f"{handle.base_url} 就绪，{db_note}")]


def _breadth_display_order(breadth_ran: set[str] | tuple[str, ...] | list[str]) -> list[str]:
    """巡检行的排列顺序：**输入带顺序就原样保留，只有 set 才退回字典序**（本轮 Minor 13）。

    过去这里无条件 `sorted()`，于是台账把一个域排成 `read → ui_source → unauth_write`，
    而 `breadth_plan` 的产出顺序、`run_breadth` 的**点击顺序**都是 `read → unauth_write → ui_source`。
    读台账的人会把它当成点击顺序读（spec §8 第一段说的正是"那一次点击"），
    所以 `main()` 现在把 plan 的名字**按顺序**交进来。给 set 时无顺序可保，退回字典序只求稳定，
    这里不假装它等于点击顺序。
    """
    if isinstance(breadth_ran, (set, frozenset)):
        return sorted(breadth_ran)
    return list(dict.fromkeys(breadth_ran))


def expected_names(journey_ran: set[str],
                   breadth_ran: set[str] | tuple[str, ...] | list[str]) -> tuple[str, ...]:
    """期望集：声明面的顺序 × 本次**输入**里打算跑的名字。**自检行自己不在期望集里**。

    绝不看已经产出的行（那是 `assemble_ledger()` 的反向输入，看一眼就是回填）。
    输入里出现没登记过的名字时照收，不丢弃 —— 丢弃会让"拼错的步骤名"静默消失；
    它没被产出时会以"没跑到"点名，被产出时会以"未登记"点名，两头都会红。
    """
    breadth_order = _breadth_display_order(breadth_ran)
    # `breadth_summary` 也登记在 DECLARED_CHECKS 里：不把它从"声明面"那一段排掉，它就会在
    # 巡检段**之前**先出现一次，台账顺序于是又回到字典序那一族（本轮 Minor 13 的另一半）。
    # 排掉之后它的位置由 plan 定，而下面的 dedup 保留第一次出现 —— 一个名字也不会因此丢掉。
    declared = [name for name in DECLARED_CHECKS
                if name in journey_ran and name not in set(breadth_order)]
    names = declared + breadth_order \
        + sorted(set(journey_ran) - set(declared))
    return tuple(dict.fromkeys(names))


def planned_names(*, own_service: bool, only: str = "",
                  breadth_ran: set[str] | tuple[str, ...] | list[str] | None = None) -> tuple[str, ...]:
    """期望集在跑之前就定下来：本轮模式（自起服务 ⇒ 拆场三判必产）+ 打算跑哪些步骤。

    Task 3–6 的接法：旅程步骤名放进 `only`/journey 集合、全域三查按域生成的名字放进 `breadth_ran`
    （本轮 Minor 13 起 `main()` 传的是 **plan 顺序的元组**，台账顺序因此就是点击顺序）。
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
        first[name] = Check(name, CHECK_BLOCKED, "本轮没跑到：期望集里有这个名字而产出集里没有",
                            hints=["两种成因都可能：所在检查组在它之前被打断，或这个名字压根没被接线/拼错"
                                   "（期望集是从输入派生的，所以这里只报'没跑到'这个事实，不猜成因）",
                                   "缺什么看上一组的结论行"])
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
    auditor 是 bootstrap 的演示账号，口令是**源码字面量**——本文件里那个值只写一处
    （`AUDITOR_DEMO_PASSWORD` 常量本体），这里刻意**不复述**它：复述一遍就多一个会漂、
    会被断言消息带出去的地方（出处 `app/scripts/bootstrap.py:101`）。这条本身是发现，登记为 **F-3**。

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
    """内层"读回"点的唯一姿势：传输族**原样上抛**，其余**什么都不做**（由调用点自己折判词）。

    判据语义：`_http_outcome` 是唯一的分类出口，异常类型是唯一的判据来源。
    这里若自己把 `TransportError`/`TimeoutExceeded` 写成"读不回来 = FAIL"，同一步里
    第一次调用与后续调用就会对同一个故障给出两种判词（评审 I-4 / 探针 P6）。

    变异自证：`_http_outcome` 的 BLOCKED 支改成 FAIL 时，
    `test_a_connect_failure_on_a_non_first_call_is_still_blocked` 必须红（评审 MY-8 今天能存活，
    就是因为后续调用上没人走这条路）。
    """
    if isinstance(exc, hush_client.HTTP_FAILURES):
        raise exc
    # 曾经这里 `return f"{type(exc).__name__}: {exc}"`，而函数注解写的是 `-> None`，
    # 且**全部 11 个调用点都丢弃返回值**（复审 R1 M-3）：一个死值 + 一个比代码大的注解，
    # 再加一句"其余折成一句成因"的 docstring —— 三样各自无害，合起来就是在教后来人
    # "这个返回值有用"。调用点各自折的那句才是真判词，所以删掉这里，不"改成有人用"。
    return None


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
    # Task 4 的 j6 要靠**人**比对"产出者==批准者"，所以 admin 的 user id 也得留下（口令仍然只在内存）。
    _RUNTIME["admin_user_id"] = ids["admin"]
    _RUNTIME["auditor_user_id"] = ids["auditor"]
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
                            "（app/api/document.py:650 只扫 upload_dir 顶层，落进子目录的文件在列表里不存在）")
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
                            "（app/api/document.py:226-231 只收 file），前端 documents.ts:95 发的表单字段被丢掉，"
                            "文件因此永远进不了 project_{id}/ 目录（而 j2 的 auto_scaffold 已经把该目录建好了）",
                            "修它 = 同时改产品行为（上传归属 + 列表过滤 + 兜底扫描三处），已超本任务预算 → 只登记不修",
                            f"落盘路径实测：{file_path or '(响应里没有 file_path)'}"])
    _RUNTIME["document_project_path"] = file_path
    return Check("j3_upload_and_attach", CHECK_PASS,
                 f"上传并挂到项目上：id={str(doc_id)[:8]}…，项目目录读得回、对照组读不回、"
                 f"列表里 project_id 一致")


#: j4 用的正文样本：一段**真会触发产品自己规则**的审计叙述（探针 probe3 实测：
#: `documents/{id}/analyze` 回 3 条 `detected_issues`，`/analysis/analyze` 回 `total_issues=3`）。
#: 为什么不复用 j3 那份差旅费样本：那份实测产 0 条结论，于是"结论落没落库"这一问**根本没被问过**，
#: j5 就会把"库里没行"说成"产了结论不落库"—— 那是一条没发生过的产品病（Task 3 WI-1 的同族）。
ANALYZE_SAMPLE = (
    "关于某市政道路改造项目的审计报告草稿（HUSH 一次性样本）\\n"
    "一、项目情况\\n"
    "该项目未按规定进行招标，直接发包给某市政工程公司，合同金额 8,600,000.00 元。\\n"
    "二、资金情况\\n"
    "2026 年 3 月，该单位挪用专项资金 1,200,000.00 元用于发放职工福利。\\n"
    "三、票据情况\\n"
    "附件中发现虚假发票 12 张，金额合计 368,000.00 元，与实际业务不一致。\\n"
    "四、超概算情况\\n"
    "项目结算超出批复概算 2,400,000.00 元。\\n"
)

#: 本轮（Task 4）预登记的两个号 + 20 段的三个新号，全部在这里说死，免得下游猜：
#: F-5 = 真人拿不到第二个可复核身份（N51c）；F-6 = 真人路径的结论不落库；
#: F-25 = 0 字节上传被静默接受；F-26 = 超长文件名回 503 且泄漏绝对路径；
#: F-27 = documents/{id}/analyze 的产物没有任何来源标注（不是假溯源，是可采信性缺口）。


def _conclusion_count(data: dict, label: str) -> int:
    """从分析响应里数"这次真产出了几条结论"。键不存在 = 0；**形状不对当场点名**，不当 0 处理。"""
    for key in ("detected_issues", "issues"):
        value = data.get(key)
        if value is None:
            continue
        if not isinstance(value, list):
            raise hush_client.EnvelopeError(
                f"{label}的 {key} 是 {hush_client.shape_of(value)}，剧本要的是 list")
        return len(value)
    return 0


def j4_mock_provenance_honest(client: hush_client.JourneyClient) -> Check:
    """步级唯一出口（I-4）：本步**任何一次** HTTP 调用上的传输族都走 `_http_outcome`，
    判词只由异常类型决定，不由“它是第几次调用”决定。"""
    try:
        return _j4_mock_provenance_honest(client)
    except AssertionError as exc:
        return _http_outcome("j4_mock_provenance_honest", exc)


def _j4_mock_provenance_honest(client: hush_client.JourneyClient) -> Check:
    """J4（spec §5）：mock 产出的东西**不许**被标成真实模型的产物（N16 的修复不许回归）。

    两个端点都问，但**断的不是同一件事**（本轮探针实测过两者的真形状）：
      * `POST /api/v1/analysis/analyze` —— spec §5 点名的第二个端点，真走 `AIService`，产物带
        `source` 与 `provenance.{llm_provider, used_mock}`（`app/services/ai_service.py:629-648`）。
        服务进程按 `LLM_PROVIDER=mock` 起（`hush_server.build_server_env`），所以 `source` 一旦是
        `llm`/`hybrid` 就是假溯源 → FAIL。
      * `POST /api/v1/documents/{id}/analyze` —— 真人上传之后点的那颗"智能分析"。实测它的产物
        **没有 `source`/`provenance` 两个键**（`app/services/document_analyzer.py:306` 起是纯规则解析）。
        "没有标注"与"冒称真实模型"是两件事：后者是 N16 的病、要 FAIL；前者登记为 F-27，
        不冒充成一条没发生过的假溯源。这一侧只断它**不许**出现 llm/hybrid 标签。
    """
    token = _RUNTIME.get("admin_token")
    doc_id = _RUNTIME.get("document_id")
    if not token:
        return Check("j4_mock_provenance_honest", CHECK_BLOCKED, "j1 没拿到 token")
    if not doc_id:
        return Check("j4_mock_provenance_honest", CHECK_BLOCKED, "j3 没产出 document_id")
    resp = client.post("/api/v1/analysis/analyze", token=str(token), json_body={"document_text": ANALYZE_SAMPLE})
    if resp.status_code != 200:
        return Check("j4_mock_provenance_honest", CHECK_FAIL, f"分析 HTTP {resp.status_code}: {resp.text[:220]}",
                     command=f"POST {client.base_url}/api/v1/analysis/analyze")
    data = client.unwrap(resp)
    source = str(data.get("source") or "")
    prov = data.get("provenance")
    if not isinstance(prov, dict):
        return Check("j4_mock_provenance_honest", CHECK_FAIL,
                     f"LLM 端点的产物里没有 provenance 这个 dict（拿到的是 {hush_client.shape_of(prov)}），"
                     "真人无从知道这段结论是模型写的还是规则写的",
                     command=f"POST {client.base_url}/api/v1/analysis/analyze")
    provider = str(prov.get("llm_provider") or "")
    used_mock = bool(prov.get("used_mock"))
    produced = _conclusion_count(data, "analysis/analyze")
    if source in {"llm", "hybrid"} and (used_mock or provider == "mock"):
        return Check("j4_mock_provenance_honest", CHECK_FAIL,
                     f"LLM_PROVIDER=mock 却报 source={source!r}（provenance={prov}）—— N16 的修复回归了",
                     command=f"POST {client.base_url}/api/v1/analysis/analyze")
    doc_resp = client.post(f"/api/v1/documents/{doc_id}/analyze", token=str(token), json_body={})
    if doc_resp.status_code != 200:
        return Check("j4_mock_provenance_honest", CHECK_FAIL,
                     f"documents/{doc_id}/analyze HTTP {doc_resp.status_code}: {doc_resp.text[:220]}",
                     command=f"POST {client.base_url}/api/v1/documents/{doc_id}/analyze")
    doc_data = client.unwrap(doc_resp)
    doc_source = str(doc_data.get("source") or "")
    if doc_source in {"llm", "hybrid"}:
        return Check("j4_mock_provenance_honest", CHECK_FAIL,
                     f"规则解析的 documents/analyze 把 source 标成 {doc_source!r}（假溯源）",
                     command=f"POST {client.base_url}/api/v1/documents/{doc_id}/analyze")
    doc_produced = _conclusion_count(doc_data, "documents/analyze")
    _RUNTIME["produced_conclusions"] = produced + doc_produced
    unlabelled = "" if "source" in doc_data else (
        "；附看：documents/{id}/analyze 的产物里没有 source/provenance 键（本轮实测没有），"
        "它没冒称模型、但也没有任何来源标注 —— 登记为 F-27，不是 N16 回归")
    return Check("j4_mock_provenance_honest", CHECK_PASS,
                 f"来源如实：LLM 端点 source={source!r}、provenance.llm_provider={provider!r}、"
                 f"used_mock={used_mock!r}；本轮真人路径产出 {produced + doc_produced} 条结论"
                 f"（analysis={produced} + documents={doc_produced}）" + unlabelled,
                 command=f"POST {client.base_url}/api/v1/analysis/analyze + "
                         f"POST {client.base_url}/api/v1/documents/{doc_id}/analyze",
                 hints=["口径：服务按 LLM_PROVIDER=mock 起（scripts/hush_server.py 的 build_server_env），"
                        "所以 source=llm/hybrid 与 used_mock=true 同时出现就是假溯源",
                        "这一行的 PASS 只管“标签不说谎”；“结论有没有落库”由 j5 那一行判"])


def j5_findings_persisted(client: hush_client.JourneyClient) -> Check:
    """步级唯一出口（I-4）：本步**任何一次** HTTP 调用上的传输族都走 `_http_outcome`，
    判词只由异常类型决定，不由“它是第几次调用”决定。"""
    try:
        return _j5_findings_persisted(client)
    except AssertionError as exc:
        return _http_outcome("j5_findings_persisted", exc)


def _j5_findings_persisted(client: hush_client.JourneyClient) -> Check:
    """J5（spec §5）：真人路径刚产出的结论要查得到落库行。

    过滤口径刻意是 `project_id=<j2 建的那个项目>`：**不滤项目**读到的是副本库的存量，
    拿它当"本轮落库了"就是把 fixture 当产品结果（Rule 5）。本轮探针实测不加过滤时
    `audit_findings` 总量为 0，所以这一行红不红都与"库里本来有没有东西"无关。
    """
    token = _RUNTIME.get("admin_token")
    pid = _RUNTIME.get("project_id")
    if not token:
        return Check("j5_findings_persisted", CHECK_BLOCKED, "j1 没拿到 token")
    if not pid:
        return Check("j5_findings_persisted", CHECK_BLOCKED, "j2 没产出 project_id")
    command = f"GET {client.base_url}/api/v1/findings?project_id={pid}&limit=50"
    resp = client.get("/api/v1/findings", token=str(token), project_id=str(pid), limit=50)
    if resp.status_code != 200:
        return Check("j5_findings_persisted", CHECK_FAIL, f"HTTP {resp.status_code}: {resp.text[:200]}",
                     command=command)
    rows = _rows_of(client.unwrap(resp), "结论列表")
    produced = int(str(_RUNTIME.get("produced_conclusions", 0)))
    if not rows:
        if produced == 0:
            # 说实话：本轮一条结论都没产出来，"落库"这一问根本没被问过 —— BLOCKED，不是 FAIL。
            return Check("j5_findings_persisted", CHECK_BLOCKED,
                         "本轮 j4 没有产出任何结论（produced=0），“产出的结论有没有落库”这一问没被试过；"
                         "缺的前置是一段真会触发产品规则的样本",
                         command=command,
                         hints=["这不等于通过：换成会产结论的样本（ANALYZE_SAMPLE）之后这一行必须重新读数"])
        return Check("j5_findings_persisted", CHECK_FAIL,
                     f"F-6：j4 的真人路径产出了 {produced} 条结论，`GET /findings?project_id=` 却读到 0 行 —— "
                     "Phase 1 的“结论持久化”在真人路径上不成立",
                     command=command,
                     hints=["根因（grep MEASURED）：全仓写 audit_findings 的调用者只有 "
                            "app/api/bid_review.py:241/254/565/833（record_raw_finding / record_findings）；"
                            "app/api/document.py 与 app/api/analysis.py 两侧的分析结果只回给客户端、不落库",
                            "别把“没有行”读成“还没有结论”：本轮分析响应里确实有 "
                            f"{produced} 条 issues（j4 那一行点了数）",
                            "后果链：没有落库行 → 复核端点没有可复核的对象 → report_gate 在真人路径上无从触发"])
    first = rows[0]
    _RUNTIME["finding_id"] = first.get("id")
    _RUNTIME["finding_created_by"] = str(first.get("created_by") or "")
    _RUNTIME["finding_severity"] = str(first.get("severity") or "")
    return Check("j5_findings_persisted", CHECK_PASS,
                 f"查到 {len(rows)} 条落库结论，取第一条 id={str(first.get('id'))[:8]}… "
                 f"module={first.get('module')!r} kind={first.get('kind')!r} "
                 f"severity={first.get('severity')!r} source={first.get('source')!r}",
                 command=command,
                 hints=["按 N42：`project_id` 这一列在没有项目上下文时承载“运行/记录 ID”的第二含义，"
                        "所以按项目过滤可能列出以运行编号归档的结论；这里读到的行仍以本轮项目 id 为键"])

class SeedRefusalError(RuntimeError):
    """seeding 的落点被栅栏拦下（不是产品缺陷，是工具自己差点越界）→ 由调用方记 BLOCKED。"""


def _assert_scratch_db(db: Path) -> Path:
    """同一个栅栏对**每一次**写动作生效：不许是原件库、不许落在 `data/` 里、必须存在。
    （与 `hush_server.make_scratch_db` 的 M-4 拒绝同口径；Rule 5。）"""
    resolved = Path(db).resolve()
    dev = Path(hush_server.DEV_DB).resolve()
    if resolved == dev:
        raise SeedRefusalError(f"写库动作（seeding / 篡改自证）的目标就是原件库 {dev} —— 已拦下（Rule 5）")
    if dev.parent in resolved.parents:
        raise SeedRefusalError(f"写库动作的目标落在 {dev.parent} 里面（拿到的是 {resolved}）—— 已拦下")
    if not resolved.exists():
        raise SeedRefusalError(f"写库动作的目标库不存在：{resolved}")
    return resolved


def _scratch_db_for_seeding() -> Path:
    """seeding 只准写**本轮副本库**：路径必须由 `boot_checks` 登记进 `_RUNTIME["db"]`。
    拿不到就是"本轮没有自起的服务"→ 工具病 → BLOCKED，绝不许顺手回落到原件库。
    """
    raw = _RUNTIME.get("db")
    if not raw:
        raise SeedRefusalError("本轮没有自起的副本库（boot_server 没跑成），seeding 无处可写")
    return _assert_scratch_db(Path(str(raw)))


def seed_selfauthored_finding(db_path: Path, *, project_id: str, created_by: str,
                              title: str = "HUSH seeding：未按规定招标即先行发包（重大）") -> tuple[str, str]:
    """往**一次性副本库**插一条"由本轮 admin 本人产出"的结论行，好让 J6 的门禁被真试一次。

    这不是绕过门禁：门禁（"产出者不得批准自己产出的结论"）本来就在 `j6` 里被真调一次、
    由**产品自己**判 403/200。这里补的是它的**对象** —— 真人路径今天产不出落库行（就是 F-6），
    于是那把锁连可以试的钥匙都没有。行的每个字段都按 `app/infrastructure/audit_models.py:57-105`
    的列来写，`severity` 取 `high`（`report_gate` 只拦高危那一组，Task 5 的 J7 要用的就是这个形状）。

    返回 (finding_id, 对外声明文本)。声明文本必须进台账那一行 —— 一个没署名的 seeding
    就是把 fixture 变成假的产品结果（Rule 5）。
    """
    import uuid as _uuid

    db = _assert_scratch_db(db_path)
    con = sqlite3.connect(db, timeout=15.0)
    fid = str(_uuid.uuid4())
    try:
        con.execute(
            "insert into audit_findings (id, project_id, module, kind, title, severity, detail_json,"
            " source, llm_provider, reviewed, reviewed_by, reviewed_at, created_by, created_at)"
            " values (?,?,?,?,?,?,?,?,?,?,NULL,NULL,?,current_timestamp)",
            (fid, str(project_id)[:36], "hush_seed", "issue", title[:300], "high",
             json.dumps({"issue": title, "seeded_by": "HUSH Task 4"}, ensure_ascii=False),
             "rule_engine", "mock", 0, str(created_by)),
        )
        con.commit()
    finally:
        con.close()
    note = (f"seeding：本轮没有真人路径产出的落库结论（F-6），已往**副本库** {db_path.name} 插入 1 条"
            f" created_by=admin 的结论行 id={fid[:8]}…（module=hush_seed，非产品产出，只给 J6 一个可复核的对象）")
    # 评审 I-C：把这行结论的**来源**登记进运行期，下游（Task 5 的 j7）才读得出"复核的对象是种子"。
    _RUNTIME["finding_seeded"] = fid
    _RUNTIME["finding_seeded_db"] = db_path.name
    # 与 `seed_reviewed_finding` 用**同一套判词**（否则下游要认两种说法，迟早读漏一种）
    _RUNTIME["finding_seeded_source"] = (
        f"module=hush_seed 且 detail_json 带 seeded_by —— **HUSH 种的**，不是产品产出"
        f"（seed_selfauthored_finding → 副本库 {db_path.name}）"
    )
    return fid, note


def seed_reviewed_finding(db_path: Path, finding_id: str | None = None) -> str:
    """只在 HUSH 的一次性副本库上把一条结论标成已复核，好让 J7 能验"复核之后"那一支。

    这不是绕过门禁：门禁本来就在 J6 被真试过并判定了结果。这里模拟的是
    "一个历史上已经复核过的项目" —— 而它恰好要求库里已有 `reviewed_by`/`reviewed_at` 两列，
    也就是 R21 那次真修的成果，所以这一步同时在验那件事。

    计划 Task 4 Step 3 点名它、Task 5 的 `j7` 是它的消费者（`task-5-brief.md:38`）。
    本轮（Task 4）**不在 `run_journey` 里调它** —— 现在调就是往副本库写一行而本轮没有任何一行
    台账读得出它的效果（j7 还没接线），而"写了但没人验"正是本项目最反对的安静形状。
    偏离申报 D-T4-3，函数与它的常驻判据先落地并交给 Task 5。
    """
    fid = str(finding_id or _RUNTIME.get("finding_id") or "")
    if not fid:
        raise SeedRefusalError("没有 finding_id 可标（j5/j6 都没拿到对象）")
    # 评审 M-B：签名收了 `db_path` 却一直写 `_RUNTIME["db"]` —— 调用方点名 B、实际写 A，
    # 出错时还怪"库里的行不见了"。参数必须是**活的**：写谁就验谁。
    target = _assert_scratch_db(Path(db_path))
    live = _RUNTIME.get("db")
    if live is not None:
        live_resolved = Path(str(live)).resolve()
        if live_resolved != target:
            raise SeedRefusalError(
                f"seeding 要点名的库（{target}）不是本轮的副本库（{live_resolved}）—— 已拒写（Rule 5）"
            )
    con = sqlite3.connect(target, timeout=15.0)
    try:
        cur = con.execute("update audit_findings set reviewed=1, reviewed_by='hush-seed', "
                          "reviewed_at=current_timestamp where id=?", (fid,))
        con.commit()
        rowcount = cur.rowcount
    finally:
        con.close()
    if rowcount != 1:
        raise SeedRefusalError(f"seeding update 命中 {rowcount} 行（期望 1）：id={fid[:8]}… —— 库里的行不见了")
    # 评审 I-C：种子的**身份**要能往下传（只写在 note 里，Task 5 的 j7 读不到 —— 那一行会被读成
    # "这行结论复核过了"，而它真正说的是"HUSH 给这行盖了个章"）。
    # 第二条控制器复核：来源**不许只活在 `_RUNTIME` 里** —— 那是可被清掉的易失状态，
    # 清了就会把一行种子读成"来自真人路径"。所以来源从**那一行自己**读（module / seeded_by）。
    con = sqlite3.connect(target, timeout=15.0)
    try:
        row = con.execute("select module, created_by, detail_json from audit_findings where id=?",
                          (fid,)).fetchone()
    finally:
        con.close()      # `with conn:` 只提交事务、不关连接 —— 不关就是自己握住要删的目录（见判据）
    module = str(row[0] or "") if row else ""
    seeded_row = module == "hush_seed" or '"seeded_by"' in str(row[2] if row else "")
    origin = (f"module={module or '未记'} 且 detail_json 带 seeded_by —— **HUSH 种的**，不是产品产出"
              if seeded_row else
              f"module={module or '未记'}，未见 hush_seed 痕迹 —— 按**真人/产品路径产出的行**读")
    _RUNTIME["finding_seeded"] = fid
    _RUNTIME["finding_seeded_db"] = target.name
    _RUNTIME["finding_seeded_source"] = origin
    return (f"seeding 1 条已复核结论（副本库 {target.name}，非门禁绕过）：id={fid[:8]}… "
            "reviewed_by='hush-seed'，同时验到 reviewed_by/reviewed_at 两列存在（R21）。"
            f"这行结论的**产出**来源：{origin}")


def j6_self_approval_rejected(client: hush_client.JourneyClient) -> Check:
    """步级唯一出口（I-4）：本步**任何一次** HTTP 调用上的传输族都走 `_http_outcome`，
    判词只由异常类型决定，不由“它是第几次调用”决定。"""
    try:
        return _j6_self_approval_rejected(client)
    except AssertionError as exc:
        return _http_outcome("j6_self_approval_rejected", exc)


def _j6_self_approval_rejected(client: hush_client.JourneyClient) -> Check:
    """J6（spec §5）：同一个人既是产出者又持有 APPROVE → 自评**必须**被拒（Phase 1 的门禁）。

    判定表（本轮探针实测过 403 的真响应；Task 3 WI-1/WI-4 的口径：形状与状态各判各的）：
      * 403 → PASS：产品自己拒了，message 里点得出 created_by 与 N51；
      * 200/201 → FAIL：自评被接受 = 门禁失效；
      * 5xx / 不是 JSON → FAIL：服务端答不成形，是产品的病；
      * 401/404/422 → BLOCKED：门禁**没被试到**（token 坏了 / 对象不存在 / 请求体不成形），
        把它写成 PASS 或 FAIL 都是说谎。
    另外，"自批"这句话要求 `created_by` 就是当前身份 —— 拿一条别人产出的行去批，403 说的是
    别的规矩（或干脆该成功），所以这里先比对归属；对不上就 BLOCKED 并说清为什么。
    """
    token = _RUNTIME.get("admin_token")
    pid = _RUNTIME.get("project_id")
    if not token:
        return Check("j6_self_approval_rejected", CHECK_BLOCKED, "j1 没拿到 token")
    admin_id = str(_RUNTIME.get("admin_user_id") or "")
    fid = str(_RUNTIME.get("finding_id") or "")
    seeding_note = ""
    if not fid:
        if not (pid and admin_id):
            return Check("j6_self_approval_rejected", CHECK_BLOCKED,
                         f"没有可复核的对象，也没有 seeding 所需的输入（project_id={bool(pid)}、"
                         f"admin_user_id={bool(admin_id)}）；成因见 j2/j5 那一行")
        try:
            fid, seeding_note = seed_selfauthored_finding(_scratch_db_for_seeding(),
                                                          project_id=str(pid), created_by=admin_id)
        except (SeedRefusalError, sqlite3.Error) as exc:
            return Check("j6_self_approval_rejected", CHECK_BLOCKED,
                         f"造不出可复核的对象：{type(exc).__name__}: {exc}",
                         hints=["这一行红的是**工具/前置**，不是产品：门禁因此没被试过，别说它通过了"])
        _RUNTIME["finding_id"] = fid
        _RUNTIME["finding_created_by"] = admin_id
    command = f"POST {client.base_url}/api/v1/findings/{fid}/review"
    if str(_RUNTIME.get("finding_created_by") or "") != admin_id:
        return Check("j6_self_approval_rejected", CHECK_BLOCKED,
                     f"这一条结论的产出者（created_by={_RUNTIME.get('finding_created_by')!r}）不是当前身份，"
                     "所以拿它试不出“自批被拒”；缺的前置是一条由本身份产出的结论行",
                     command=command)
    resp = client.post(f"/api/v1/findings/{fid}/review", token=str(token),
                       json_body={"reviewed": True, "comment": "HUSH 自评尝试"})
    verdict_prefix = (seeding_note + "；") if seeding_note else ""
    if resp.status_code in (200, 201):
        return Check("j6_self_approval_rejected", CHECK_FAIL,
                     verdict_prefix + f"自评被**接受**了（门禁失效）：HTTP {resp.status_code} {resp.text[:200]}",
                     command=command,
                     hints=["app/api/findings.py:211-228 那条 created_by 比对没有拦住 —— "
                            "spec §5 J6 的“产出者不得批准自己的结论”在真人路径上不成立"])
    if resp.status_code == 403:
        return Check("j6_self_approval_rejected", CHECK_PASS,
                     verdict_prefix + f"自评被拒：HTTP 403（{resp.text[:150]}…）—— "
                                      "Phase 1 的“拒绝自评”在真人路径上成立",
                     command=command)
    if resp.status_code >= 500 or not resp.text.lstrip().startswith(("{", "[")):
        return Check("j6_self_approval_rejected", CHECK_FAIL,
                     verdict_prefix + f"复核端点答得不成形：HTTP {resp.status_code} {resp.text[:180]!r}",
                     command=command)
    return Check("j6_self_approval_rejected", CHECK_BLOCKED,
                 verdict_prefix + f"门禁没被试到：HTTP {resp.status_code}（不是 403/200/5xx）"
                                  f"，响应={resp.text[:160]!r}",
                 command=command,
                 hints=["401=身份没通过、404=对象不存在、422=请求体不成形：三种都说明"
                        "“自批”这一问没有被回答，不许记成 PASS 或 FAIL"])


def j6b_second_approver_available(client: hush_client.JourneyClient) -> Check:
    """步级唯一出口（I-4）：本步**任何一次** HTTP 调用上的传输族都走 `_http_outcome`，
    判词只由异常类型决定，不由“它是第几次调用”决定。"""
    try:
        return _j6b_second_approver_available(client)
    except AssertionError as exc:
        return _http_outcome("j6b_second_approver_available", exc)


def _j6b_second_approver_available(client: hush_client.JourneyClient) -> Check:
    """J6b（本轮为 N51c 补的那一半）：**真人**能不能拿到第二个有 (DATA, APPROVE) 的身份？

    两条手臂都问一遍，因为"由另一个人复核"这句话的两种读法都要有证据：
      1. 库里已有的第二个真人 —— bootstrap 的 `auditor` 账号（j1 已经登过）；
      2. 今天新注册一个账号 —— `POST /auth/register` 之后拿到什么角色、能不能复核。
    任一手臂真能复核 → PASS（说明"第二个人"拿得到）。两条都被 401/403 拒 → **FAIL 并点名根因**：
    `require_action(Resource.DATA, Action.APPROVE)`（app/api/findings.py:152-159）的授予集合是
    {reviewer, admin, superadmin}（app/core/permissions.py:112），而 `register` 固定建 `role="user"`
    （app/api/auth.py:167-174），`app/api/admin.py` 的 11 条端点里没有角色管理 ——
    于是"由另一个人复核"这条法定动作在真人层面做不到（F-5 / N51c）。
    本轮按 S 类只登记，不新建 RBAC 端点（超出 HUSH 范围，spec §12.1 把 UI/RBAC 排到之后的子项目）。
    """
    fid = str(_RUNTIME.get("finding_id") or "")
    if not fid:
        return Check("j6b_second_approver_available", CHECK_BLOCKED, "j6 没有可复核的对象（成因见 j6 那一行）")
    review_path = f"/api/v1/findings/{fid}/review"
    command = "POST /api/v1/auth/register → POST /api/v1/findings/{id}/review"
    refused: list[str] = []
    auditor_token = _RUNTIME.get("auditor_token")
    if auditor_token:
        first = client.post(review_path, token=str(auditor_token),
                            json_body={"reviewed": True, "comment": "HUSH 第二身份（auditor）复核"})
        if first.status_code in (200, 201):
            return Check("j6b_second_approver_available", CHECK_PASS,
                         f"库里已有的第二个真人（auditor）就能复核：HTTP {first.status_code}", command=command)
        if first.status_code in (401, 403):
            refused.append(f"bootstrap 的 auditor 被 HTTP {first.status_code} 拒")
        else:
            return Check("j6b_second_approver_available", CHECK_BLOCKED,
                         f"auditor 那次复核拿到 HTTP {first.status_code}，不是接受也不是权限拒绝，"
                         "这一问没被回答", command=command)
    username = f"hush_rev_{time.strftime('%m%d%H%M%S')}"
    password = hush_server.new_admin_password() + "-9"   # 一次性口令，只活在本进程内存里（R-H1）
    _RUNTIME["second_approver_username"] = username
    resp = client.post("/api/v1/auth/register", json_body={
        "username": username, "email": f"{username}@example.com", "password": password})
    if resp.status_code not in (200, 201):
        # 注册失败本身要分因：422/409 说的是**我们送进去的输入**（剧本病），不是"没有授予路径"。
        # 这一行的对外文本**故意不点任何发现号**：把"我们的输入被拒"写成一条发现，
        # 就是一条没发生过的产品缺陷（Task 3 WI-1 的口径；常驻判据
        # `test_j6b_a_rejected_registration_is_blocked_and_blames_the_script_not_the_product`）。
        return Check("j6b_second_approver_available", CHECK_BLOCKED,
                     f"注册第二个账号没成功（HTTP {resp.status_code}：{resp.text[:180]}）—— "
                     "这是剧本送进去的输入被拒，不是产品缺授予路径；先修输入，别说产品",
                     command="POST /api/v1/auth/register",
                     hints=["邮箱域必须是 EmailStr 认得的一般域：探针实测 `@audit.local` 被 pydantic 以"
                            "“special-use or reserved name”拒掉（HTTP 422），所以剧本用 @example.com"])
    role = str((client.unwrap(resp).get("user") or {}).get("role") or "")
    if role not in {"user", ""}:
        attempt = client.post(review_path, token=_runtime_token_or_none(client, username, password),
                              json_body={"reviewed": True, "comment": "HUSH 第二身份复核"})
        if attempt.status_code in (200, 201):
            return Check("j6b_second_approver_available", CHECK_PASS,
                         f"注册即得可复核角色（role={role!r}），复核 HTTP {attempt.status_code} 通过",
                         command=command)
        return Check("j6b_second_approver_available", CHECK_BLOCKED,
                     f"注册拿到了 role={role!r} 但复核回 HTTP {attempt.status_code}："
                     "权限矩阵与端点不一致，需要人工看（不能顺手记成 F-5）", command=command)
    attempt = client.post(review_path, token=_runtime_token_or_none(client, username, password),
                          json_body={"reviewed": True, "comment": "HUSH 第二身份复核"})
    if attempt.status_code in (200, 201):
        return Check("j6b_second_approver_available", CHECK_PASS,
                     f"user 角色的复核竟然通过了（HTTP {attempt.status_code}）—— 与权限矩阵相反，"
                     "请人工复核这条读数", command=command)
    if attempt.status_code not in (401, 403):
        return Check("j6b_second_approver_available", CHECK_BLOCKED,
                     f"新注册账号（role={role!r}）的复核请求回 HTTP {attempt.status_code}，"
                     "既不是接受也不是权限拒绝，这一问没被回答", command=command)
    refused.append(f"新注册账号只能拿到 role={role!r}，复核被 HTTP {attempt.status_code} 拒"
                   f"（响应 message={attempt.text[:110]}…）")
    return Check("j6b_second_approver_available", CHECK_FAIL,
                 "真人拿不到第二个可复核身份：" + "；".join(refused) + "。"
                 "(DATA, APPROVE) 只给 reviewer/admin/superadmin（app/core/permissions.py:112），"
                 "而 /auth/register 固定建 role=user（app/api/auth.py:167-174），"
                 "app/api/admin.py 的 11 条端点里没有角色管理 —— "
                 "**真人无法完成“由另一个人复核”这条法定动作**（F-5 / N51c，本轮按 S 类登记，不新建 RBAC 端点）",
                 command=command,
                 hints=["这一行与 j6 那行合起来才是门禁的完整读数：锁能拦住自批（j6 PASS），"
                        "但真人今天**没有**合法的钥匙持有人（本行 FAIL）→ 单人部署出不了正式文书",
                        "用 --base-url 连别人的服务时这一行会往**那个库**注册账户；"
                        "HUSH 默认自起自拆副本库，别把它指到按 .env 起的原件库上"])


def _runtime_token_or_none(client: hush_client.JourneyClient, username: str, password: str) -> str:
    """注册完之后拿那个账号的 token。登录失败不是产品病 —— 由调用方那行的响应形状自己说话。"""
    try:
        return client.login(username, password)
    except AssertionError:
        return ""


#: R-H11（控制器追加）：spec §5 的 J3 右半句 —— "0 字节 / 超长名 / 非法类型都要有可读拒绝信封"。
#: 三种坏上传各产一行判据；断的是**可读拒绝信封**（状态码 + `code != 0` + 人看得懂的 message），
#: 服务端回 5xx / 回 HTML / 回空 body 那一行就是 FAIL 并点名端点与实际响应（那是产品病，不是剧本病）。
#: 实测今天的样子（探针 probe.py）：0 字节 → HTTP 200 静默接受；超长文件名 → HTTP 503 带
#: `[Errno 22]` 与服务端绝对路径；`.exe` → HTTP 400 + 允许清单（这一条本来就是理想形状）。
_BAD_UPLOADS: tuple[tuple[str, str, bytes, str, str], ...] = (
    ("j3b_upload_zero_byte_rejected", "hush-zero-byte.txt", b"", "text/plain", "F-25"),
    ("j3b_upload_overlong_name_rejected", "HUSH 超长文件名" + "长" * 250 + ".txt", b"HUSH\n", "text/plain", "F-26"),
    ("j3b_upload_illegal_type_rejected", "hush-bad.exe", b"MZ\x90\x00", "application/octet-stream", ""),
)


#: 独立评审 I-A：匹配绝对路径之前先把 `scheme://` 遮掉 —— `https://x` 里的 `s:/` 不是服务端路径。
_SCHEME_URL_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://")


def _leak_note(text: str) -> str:
    """响应文本里是否把**服务端绝对路径 / 原始 OSError 文本**交给了客户端。

    单独成一句判词的原因（评审 I-1）：这一族原来只在"4xx 可读拒绝"那条路径上判，
    而 5xx 那一支**先 return** —— 真跑里超长文件名拿到的正是 503 + `[Errno 22]` +
    `D:\\工作\\audit\\…`，于是台账只说"档位错了"，同一句话里正在外送内部路径这件事没被判定。
    少报一个真缺陷与编造一个假缺陷是同一个病的两面。
    匹配口径保守：只认 Windows 绝对路径、`[Errno …]` 与双重转义的反斜杠串，
    宁可漏也不把"message 里有个冒号"读成泄露。

    独立评审 I-A 的修正（我上一轮**话说对了、码没做到**）：那条字符类会把 `https://…` 里的
    `s:/` 一起命中，于是"产品给了可读 400 + 一个文档链接"会被判成泄露 —— 那就是在编造产品缺陷。
    评审也实测过"只加后顾断言"的写法会漏掉 `C:/Users/…` 这类真路径，所以口径是
    **先把 `scheme://` 遮成 `<url>`，再按原样匹配**，判据是 `test_r_h11_a_doc_url_in_a_rejection…`。
    """
    probe = _SCHEME_URL_RE.sub("<url>", text)
    if "[Errno" in probe or re.search(r"[A-Za-z]:[\\/]", probe) or "\\\\" in probe[:400]:
        return "；并且**回显了服务端绝对路径 / 原始 OSError 文本**（错误可读 ≠ 把内部路径交给客户端）"
    return ""


def _rejection_verdict(resp: httpx.Response, *, tag: str) -> tuple[str, str, str, list[str]]:
    """**唯一的**一张"这一次请求该被可读拒绝，它拒了吗"的判定表（控制器追加 B-4）。

    返回 `(状态, 档位名, 判词, 档位提示)`。调用方自己包成一行：`_rejection_check` 给坏上传、
    `j7` 给报告门禁（2xx 那一族要说"门禁被绕过"，它换的是自己的主语）、`j9` 给真人误操作。
    存在理由：Task 5 起有三处要问同一族问题，另写一张表就会有两张松紧不一的判据 ——
    而"哪一支摘掉了会红"必须只有一个答案。**档位名是表的一部分**，就是为了下游能换主语
    而不必复制判定条件（复制出来的第二张表一定会漂）。

    档位从上到下，各说各的判词（各支都可单独被摘掉并被用例抓住）：
      * `wrapped` **2xx 而信封 `code != 0`**："拒绝被包成接受"（状态码说成功、body 说拒绝，
        运维只按状态码归因；技能通道那一族，`docs/KNOWN_GAPS.md` 已登记）；
      * `accepted` 2xx 且 `code == 0`：坏输入被**静默接受**，连拒绝都没发生过；
      * `server_5xx` `>=500`：把一次**输入**错误打成服务不可用；
      * `not_json`：HTML / 裸堆栈；
      * `no_envelope`：不是 dict，或 4xx 却回 `code == 0`；
      * `empty_message`：`message` 空白，真人读不出为什么被拒；
      * `path_leak`：回显服务端绝对路径 / 原始 OSError 文本（`_leak_note`，5xx 与 4xx 两面共用）；
      * `ok`：其余（真状态码 + 失败信封 + 有 message + 不外泄内部路径）。
    """
    text = resp.text
    if resp.status_code in (200, 201):
        try:
            early = resp.json()
        except ValueError:
            early = None
        if isinstance(early, dict) and early.get("code") not in (None, 0):
            # 这一支是 j7 的 Step-1 那一族（brief 预登记"200 + success=false"）：
            # 客户端只看 `status_code != 200` 就会把它读成"通过了"。
            return CHECK_FAIL, "wrapped", (f"{tag}拒绝被**包成接受**：HTTP {resp.status_code} 而信封 "
                                           f"code={early.get('code')!r}（状态码说成功、body 说拒绝）"
                                           f"{_leak_note(text)}：{text[:170]}"), [
                "spec §7 要求拒绝用真状态码表达；200 的拒绝在网关、监控与前端的 toast 里都会被读成成功"]
        return CHECK_FAIL, "accepted", (f"{tag}坏输入被**静默接受**：HTTP {resp.status_code}"
                                        f"{_leak_note(text)}（{text[:170]}）"), [
            "spec §5 J3 右半句要求“可读拒绝信封”。接受就是没有拒绝；"
            "0 字节的证据文件进了库，后面任何“已读证据”的话都是空的"]
    if resp.status_code >= 500:
        return CHECK_FAIL, "server_5xx", (f"{tag}服务端把一次输入错误打成 {resp.status_code}"
                                          f"（服务不可用那一类）{_leak_note(text)}：{text[:200]}"), [
            f"4xx 才是“你给的东西不对”；{resp.status_code} 让运维去找 SRE，"
            "而真人只会觉得自己点了个坏按钮"]
    try:
        payload = resp.json()
    except ValueError:
        return CHECK_FAIL, "not_json", f"{tag}拒绝响应不是 JSON（HTML/裸堆栈）：{text[:170]!r}", []
    if not isinstance(payload, dict) or payload.get("code") == 0:
        return CHECK_FAIL, "no_envelope", f"{tag}回的不是失败信封（code=0 或缺 code）：{text[:170]}", []
    message = str(payload.get("message") or "")
    if not message.strip():
        return CHECK_FAIL, "empty_message", (f"{tag}拒绝信封里没有 message 文本"
                                             f"（真人读不出为什么被拒）：{text[:170]}"), []
    if _leak_note(message) or _leak_note(text):
        return CHECK_FAIL, "path_leak", (f"{tag}拒绝信封里回显了服务端绝对路径 / 原始 OSError 文本："
                                         f"{text[:200]}"), [
            "错误可读 ≠ 把内部路径交给客户端；spec §9 的“错误可读”要的是人能看懂的一句话"]
    return CHECK_PASS, "ok", "", []


def _rejection_check(name: str, resp: httpx.Response, *, what: str, finding: str) -> Check:
    """一次坏上传的响应 → 一行判据。判定表与 j6 同源：接受/5xx/不成形/可读拒绝各说什么。"""
    command = f"POST {{base}}/api/v1/documents/upload （{what}）"
    tag = f"{finding}：" if finding else ""
    status, tier, detail, hints = _rejection_verdict(resp, tag=tag)
    if tier == "ok":
        payload = resp.json()
        detail = (f"{what} 被可读拒绝：HTTP {resp.status_code}，code={payload.get('code')!r}，"
                  f"message={str(payload.get('message') or '')[:80]!r}")
    return Check(name, status, detail, command=command, hints=hints)


def j3b_upload_zero_byte_rejected(client: hush_client.JourneyClient) -> Check:
    """J3 右半句之一：**0 字节文件**要有可读拒绝信封（实测今天被 HTTP 200 静默接受 = F-25）。"""
    return _bad_upload(client, _BAD_UPLOADS[0])


def j3b_upload_overlong_name_rejected(client: hush_client.JourneyClient) -> Check:
    """J3 右半句之二：**超长文件名**要有可读拒绝信封（实测今天回 503 + `[Errno 22]` + 绝对路径 = F-26）。"""
    return _bad_upload(client, _BAD_UPLOADS[1])


def j3b_upload_illegal_type_rejected(client: hush_client.JourneyClient) -> Check:
    """J3 右半句之三：**白名单外类型**要有可读拒绝信封（实测今天 400 + 允许清单 = 成立）。"""
    return _bad_upload(client, _BAD_UPLOADS[2])


def _bad_upload(client: hush_client.JourneyClient, case: tuple[str, str, bytes, str, str]) -> Check:
    name, filename, content, ctype, finding = case
    token = _RUNTIME.get("admin_token")
    pid = _RUNTIME.get("project_id")
    if not token:
        return Check(name, CHECK_BLOCKED, "j1 没拿到 token")
    if not pid:
        return Check(name, CHECK_BLOCKED, "j2 没产出 project_id")
    what = {"j3b_upload_zero_byte_rejected": "0 字节 .txt",
            "j3b_upload_overlong_name_rejected": f"文件名 {len(filename)} 字符",
            "j3b_upload_illegal_type_rejected": "白名单外类型 .exe"}[name]
    try:
        resp = client.post("/api/v1/documents/upload", token=str(token),
                           files={"file": (filename, content, ctype)}, data={"project_id": str(pid)})
    except AssertionError as exc:
        return _http_outcome(name, exc)   # 与上面四个新步同一个出口：判词只由异常类型决定（I-4）
    resp.read()
    row = _rejection_check(name, resp, what=what, finding=finding)
    row.command = row.command.format(base=client.base_url)
    return row


#: 演示账号口令是**源码字面量**（F-3 的证据），本文件里值本身只写**这一行**，
#: 绝不进任何输出/日志/JSON。上一版这里写"只在这里出现一次"而同文件 :393 的 docstring
#: 正抄着同一个值 —— 注释与事实相反（独立复审 R1 M-4），现在 docstring 只给出处。
#: 复验（不在这个注释里重复那个值，否则这条注释自己就成了第二处）：
#:     .venv/Scripts/python.exe -X utf8 -c "import re,pathlib; s=pathlib.Path('scripts/run_human_journey.py').read_text(encoding='utf-8'); v=re.search(r'AUDITOR_DEMO_PASSWORD = \"([^\"]+)\"', s).group(1); print('值在本文件出现次数 =', s.count(v))"
#: ⇒ 2026-10-23 现量 **1**。变大就是有人又把口令抄进了文案/日志，那是 F-3 那一族，不是风格问题。
AUDITOR_DEMO_PASSWORD = "Auditor@2026!"


# ═══════════════════════ J7：报告门禁的两态（Task 5）═══════════════════════

#: 状态一"真拒绝"的档位。**409 是 2026-10-22 探针实测值**（`POST /reports/from-project/{pid}`
#: 在本项目有 1 条未复核高危结论时回 409 + `{"code":"conflict",…}`），403 是同族的权限形状。
#: brief 原文写的 `HTTP ∈ {409,403}` 与实测一致，这里不放宽到"任何非 200"。
_GATE_REFUSE_STATUS: tuple[int, ...] = (403, 409)
#: 门禁只拦高危那一组。**这张表是 HUSH 侧的候补表**，只用在"报告请求还没发出去"的那一步前置守卫上。
#: 产品自己的集合是**就地读**它自己在 409 里报的 `data.counted_severity_values`
#: （`app/services/report_gate.py:95`），由 `_gate_counted_severities()` 读 ——
#: 原来这里抄的是 2026-10-22 探针那一份读数（`["high","严重","重大","高"]`），
#: 而判词却把它写成"产品自己在 409 里报的集合"，那是**没读过的自称**（评审 M7 / WI-5b-2）。
#: ⚠ 就地读的边界（申报，不是搪塞）：这个字段只在**门禁真的拦下**（409）时才出现在 body 里；
#: 状态一另一种答案（200 成功信封 = 门禁让路）的 body 里根本没有这个键
#: （两份实测原文同一份探针工件：`.superpowers/evidence/probe_t5.txt` 第 21 行是带这个键的 409、
#: 第 32 行是不带它的 200）。
#: 若把守卫也改成"读不到就 BLOCKED"，`test_f7_gate_being_bypassed_is_a_named_fail` 那一族
#: （挣到的 FAIL）就会降成 BLOCKED —— 那是 FAIL 变少，Task 5 的 R-H23.4 明令禁止。
#: 所以候补表**留着**，但"产品自己说它数哪些档"这句话一律只能用就地读的那一份。
FALLBACK_HIGH_SEVERITY_TOKENS: tuple[str, ...] = ("high", "严重", "重大", "高")
#: 兼容旧名字（变异台账与报告里按这个名引用过它）；新代码一律用上面那个说清楚身份的名字。
HIGH_SEVERITY_TOKENS = FALLBACK_HIGH_SEVERITY_TOKENS
#: 复核之后那份文书必须有的段落。**这三个字符串是探针在下载体里实测到的原文**：
#: `- **正文条目来自哪里**…`、`- **本次分析结论来源(source)**：未知`、`## 文书依据与局限（系统自动生成）`。
#: ⚠ 偏离申报 D-T5-1：brief 写的第三个标记是 `"保证"`，而今天的文书里**没有**"保证"二字
#: （那一节叫"文书依据与局限"）。照抄就会产出一条"缺少保证等级段"的**假**产品缺陷
#: —— 正是 Task 3 WI-1 立过的那条线。
_REPORT_MARKERS: tuple[str, ...] = ("依据与局限", "来源", "未知")


def _gate_counted_severities(response: object) -> tuple[str, ...] | None:
    """**就地读**产品在那条 409 的 body 里自报的"高危"取值集合（WI-5b-2）。

    只读，不猜：读不到（不是 JSON / 没有 `data` / 没有那个键 / 空列表）一律返回 `None`，
    调用方必须照实说"没读到"，**不许**拿候补表冒充这份读数。
    为什么不能在这一步之前读：这个键只由 `app/services/report_gate.py:95` 在**拦下**时写进 body，
    而"门禁让路"那种答案（200 + 成功信封）里没有它 —— 所以这里能读的只有已经回来的这条。
    """
    try:
        payload = response.json()     # type: ignore[attr-defined]
    except Exception:
        return None
    if not isinstance(payload, dict):
        return None
    data = payload.get("data")
    if not isinstance(data, dict):
        return None
    raw = data.get("counted_severity_values")
    if not isinstance(raw, list) or not raw:
        return None
    return tuple(str(item) for item in raw)


def _title_fingerprint(title: str) -> str:
    """从结论标题里取一段**能拿去文书正文里找**的连续汉字（至少 4 字）。

    为什么不用整条标题：标题带标点与括号（`HUSH seeding：…（重大）`），整串比对会把"写了但换了
    个括号"当成没写。为什么不用 id：真人读不出 id，判词里两个都给（id 由调用方另附）。
    取不到汉字连续串时返回空串，调用方**不许**把空串当 needle 用（空串恒在任何文本里）——
    j7 那一支在这种情况下退化成"拿整条标题去查"，见 `_j7_report_gate_two_states` 里的 `needles`。
    """
    runs = re.findall(r"[\u4e00-\u9fff]{4,}", str(title or ""))
    return max(runs, key=len) if runs else ""


def j7_report_gate_two_states(client: hush_client.JourneyClient) -> Check:
    """步级唯一出口（I-4）：本步**任何一次** HTTP 调用上的传输族都走 `_http_outcome`。"""
    try:
        return _j7_report_gate_two_states(client)
    except AssertionError as exc:
        return _http_outcome("j7_report_gate_two_states", exc)


def _j7_report_gate_two_states(client: hush_client.JourneyClient) -> Check:
    """J7（spec §5）：正式报告门禁的**两态都要被真问过** —— 未复核必须被真状态码拒掉，
    复核之后必须真出一份**下载得回来**的文书。

    形状（2026-10-22 探针实测，`.superpowers/evidence/probe_t5.txt`）：
      未复核 → `HTTP 409 {"code":"conflict","message":"存在 1 条高危结论未经复核，不能生成正式报告"…}`
      已复核 → `HTTP 200` + 报告 id；`GET /reports/{id}/download` → 200 / text/markdown / 2986 字节。
    所以"拒绝被包成 200 + success=false"那一族（技能通道今天的病）在报告侧**没有**发生；
    判据仍留着那一支，改坏必红（`test_f7_a_refusal_wrapped_in_a_200_is_not_read_as_success`）。

    三条不说谎的规矩：
      1. **前置不齐就问不出话**：本项目读不到"未复核的高危结论行"时记 BLOCKED，并且一个报告请求
         都不发 —— 与 Task 4 的 `produced=0` 那一支同族（没被试过的事不许记成 PASS 或 FAIL）；
      2. **复核这一步是 HUSH 自己写的 UPDATE**（真人拿不到第二个可复核身份 = F-5），所以那一行的
         来源（种子 / 产品产出）必须跟着**那一行自己**说出来，不许两种形状印同一句话（追加 B-1）；
      3. 文书里查不到那条结论 = **F-7**（N52 的真人路径现场版），不是"没有溯源段"（那是 F-27 的方向）。
    """
    name = "j7_report_gate_two_states"
    tok = _RUNTIME.get("admin_token")
    pid = _RUNTIME.get("project_id")
    if not tok:
        return Check(name, CHECK_BLOCKED, "j1 没拿到 token")
    if not pid:
        return Check(name, CHECK_BLOCKED, "j2 没产出 project_id")
    fid = str(_RUNTIME.get("finding_id") or "")
    if not fid:
        return Check(name, CHECK_BLOCKED, "没有可复核的对象（成因见 j5/j6 那一行），门禁两态问不出话")
    path = f"/api/v1/reports/from-project/{pid}"
    command = f"POST {client.base_url}{path}"

    # ── 前置：用产品自己的列表读"本项目确实有一条未复核的高危结论" ──
    list_command = f"GET {client.base_url}/api/v1/findings?project_id={pid}"
    try:
        rows = _rows_of(client.unwrap(client.get("/api/v1/findings", token=str(tok),
                                                 project_id=str(pid), limit=50)), "结论列表")
    except AssertionError as exc:
        _rethrow_http_failure(exc)
        return Check(name, CHECK_FAIL, f"复核对象读不回来，门禁这一问没被试过：{exc}", command=list_command)
    if not rows:
        return Check(name, CHECK_BLOCKED,
                     "本项目读不到任何结论行，**没有未复核的高危结论**可问门禁 —— 两态都没被试过"
                     "（真人路径不落库 = F-6，seeding 也没种出可行；成因见 j5/j6 那一行）",
                     command=list_command)
    mine = [row for row in rows if str(row.get("id")) == fid]
    if not mine:
        return Check(name, CHECK_BLOCKED,
                     f"门禁的对象（id={fid[:8]}…）在本项目的结论列表里**读不到** —— "
                     "真人看不见它的东西，门禁为不为它拦人都无从核对，这一问没被回答",
                     command=list_command)
    subject = mine[0]
    if subject.get("reviewed"):
        return Check(name, CHECK_BLOCKED,
                     f"那一行（id={fid[:8]}…）**已经是已复核**状态（reviewed_by={subject.get('reviewed_by')!r}），"
                     "“未复核要不要被拦”这一问没被试过；换一个新对象重跑，别放宽这一支",
                     command=list_command)
    severity = str(subject.get("severity") or "")
    if severity not in FALLBACK_HIGH_SEVERITY_TOKENS:
        return Check(name, CHECK_BLOCKED,
                     f"那一行的 severity={severity!r} 不在 **HUSH 的候补高危表**里"
                     f"（候补={list(FALLBACK_HIGH_SEVERITY_TOKENS)}，是探针原文的快照，**不是**本轮读到的产品值 —— "
                     "产品自己数哪些档只能就地读它那条 409 的 body，而报告请求这一步还没发出去，"
                     "所以这里没有产品的读数可给）"
                     "；门禁本来就不为它拦人 —— 拿它问“未复核能不能出报告”会问到别的问题",
                     command=list_command)

    # ── 状态一：未复核 → 必须被**可读的真状态码**拒掉 ──
    # 先过那张分档表**再**看档位：409 但 message 空白 / 409 但回显内部路径 / 409 但不是 JSON
    # 都还是产品的病（追加 B-4 要的是复用同一张表，而不是"状态码对就完事"）。
    before = client.post(path, token=str(tok))
    before.read()
    verdict, tier, detail, hints = _rejection_verdict(before, tag="未复核时的报告请求：")
    # WI-5b-2：这一行凡是谈"产品自己数哪些档"，用的是**这条响应里就地读到的**集合，
    # 不再是那份抄来的快照；读不到就照实说读不到（绝不拿候补表填空）。
    counted = _gate_counted_severities(before)
    vocabulary_line = (
        f"产品在这条 HTTP {before.status_code} 里自报的高危取值集合（就地读，非快照）={list(counted)}"
        if counted is not None else
        f"这条 HTTP {before.status_code} 的 body 里没有 counted_severity_values —— "
        "产品自己数哪些档本轮**没读到**，HUSH 不拿候补表替它填空"
    )
    subject_ref = f"本项目有 1 条未经复核的高危结论（id={fid[:8]}… severity={severity}）"
    if tier == "accepted":
        detail = (f"门禁被绕过：{subject_ref}，报告端点却回 HTTP {before.status_code} + 成功信封"
                  f"并真的生成了文书（{before.text[:170]}）")
        hints = ["这一条若成立，Phase 1 完成定义 #6 直接不成立：先查 app/api/report_v2.py:403-408 "
                 "有没有真的调用 app/services/report_gate.py::assert_reportable"]
    elif tier == "wrapped":
        detail = (f"门禁的拒绝被包成接受：{subject_ref}，报告端点回 HTTP 200 而信封 "
                  f"code={before.json().get('code')!r}（状态码说成功、body 说拒绝）：{before.text[:170]}")
        hints = ["网关/监控/前端 toast 都按状态码归因，200 的拒绝等于没拒绝"
                 "（技能通道那一族的同族病，docs/KNOWN_GAPS.md 已登记 200+success=false）"]
    elif verdict == CHECK_FAIL:
        detail = f"{subject_ref}，而报告端点的响应本身不成形：{detail}"
    elif verdict == CHECK_PASS and before.status_code not in _GATE_REFUSE_STATUS:
        # 404/422/401 这一族：信封是**可读的**，但它不是在拒绝"出文书"这件事 → 这一问没被回答
        return Check(name, CHECK_BLOCKED,
                     f"门禁这一问没被回答：未复核时报告端点回 HTTP {before.status_code}，"
                     f"是可读信封但不是 403/409 的拒绝（{before.text[:160]}）",
                     command=command)
    vocab_hints = [f"词表读数：{vocabulary_line}"]
    if counted is not None and severity not in counted:
        vocab_hints.append(
            f"⚠ 词表漂移：这一行的 severity={severity!r} 并不在产品自报的集合 {list(counted)} 里 —— "
            "HUSH 的候补表与产品的口径已经不是一回事，那条 409 到底是为哪一行拦的也就无从核对。"
            "本轮**不改档位**（改它=动判定），要人重新锚定词表之后再判",
        )
    if verdict == CHECK_FAIL:
        return Check(name, CHECK_FAIL, detail, command=command, hints=[*hints, *vocab_hints])

    # ── 状态二：把那一行标成已复核（HUSH 自己写的 UPDATE），再问一次 ──
    try:
        note = seed_reviewed_finding(Path(str(_RUNTIME.get("db") or "")), fid)
    except (SeedRefusalError, sqlite3.Error, OSError) as exc:
        return Check(name, CHECK_BLOCKED,
                     f"复核那一步做不了（seeding 被拒或库错）：{type(exc).__name__}: {exc}",
                     command=command,
                     hints=["这一行红的是**工具/前置**，不是产品：复核之后的那一态因此没被试过"])
    # 来源从**那一行自己**读出来的那段判词里取（`seed_reviewed_finding` 已按 module/detail_json 判过），
    # 不读易失的布尔位 —— 那是 Task 4 修复轮 2 里被控制器复核过两次的位置。
    seeded_origin = str(_RUNTIME.get("finding_seeded_source") or "")
    is_fixture = "HUSH 种的" in seeded_origin
    origin_line = (
        "复核对象是 **HUSH 自己种的 fixture 行**（这一句的依据是下面那条 seeding 声明里按 "
        "module/detail_json 读出来的来源，不是这里猜的）→ 这一行只验门禁与文书流水线，"
        "**不代表**产品能给真人结论出正式文书"
        if is_fixture else
        "复核对象是**真人/产品路径产出的结论行**（来源同样读自那一行自己，见下面的 seeding 声明）"
        "→ 这一行说的是产品自己的结论"
        "进了文书流水线；把它标成已复核的仍是 HUSH 的 seeding UPDATE，不是复核端点（F-5 让真人拿不到那一步）"
    )
    after = client.post(path, token=str(tok))
    after.read()
    if after.status_code not in (200, 201):
        return Check(name, CHECK_FAIL,
                     f"已复核仍出不了报告：HTTP {after.status_code} {after.text[:200]}（状态一拦得对：409）",
                     command=command, hints=[*vocab_hints, note])
    try:
        rid = client.unwrap(after).get("id")
    except AssertionError as exc:
        _rethrow_http_failure(exc)
        return Check(name, CHECK_FAIL, f"报告生成了但响应读不出报告 id：{exc}", command=command)
    if not rid:
        return Check(name, CHECK_FAIL, "报告端点回 200 却没有 id 字段", command=command)
    dl = client.get(f"/api/v1/reports/{rid}/download", token=str(tok))
    dl.read()
    dl_command = f"GET {client.base_url}/api/v1/reports/{rid}/download"
    if dl.status_code != 200 or not dl.text.strip():
        return Check(name, CHECK_FAIL,
                     f"报告下载异常：HTTP {dl.status_code}，{len(dl.content)} 字节（门禁两态本身没白问）",
                     command=dl_command, hints=[*vocab_hints, note])
    body = dl.text
    missing = [marker for marker in _REPORT_MARKERS if marker not in body]
    if missing:
        return Check(name, CHECK_FAIL,
                     f"文书里缺少溯源/依据段（不含 {missing}；已复核后出报告并下载 {len(dl.content)} 字节）",
                     command=dl_command, hints=[*vocab_hints, note,
                                                "标记集合来自探针实测的下载体原文（`_REPORT_MARKERS`），不是猜的词"])
    title = str(subject.get("title") or "")
    keyword = _title_fingerprint(title)
    # 评审 I-1（成立，已核）：`_title_fingerprint` 取不到连续汉字串时返回**空串**，而空串恒"在"任何
    # 字符串里 —— 原来那句 `keyword not in body and fid not in body` 在英文/短标题上短路，
    # 文书一个字都没写也照样 PASS。退路是"整条标题"而不是"只用 id"：文书正文一般引标题、不引 id，
    # 只按 id 判会反过来造出一条假的产品病（配一对用例各堵一面）。
    title_needle = keyword or title
    needles = [n for n in (title_needle, fid) if n]
    if not any(n in body for n in needles):
        # 复审 Minor：那一行没有标题文本时 `needles == [fid]`，原来仍印"标题片段 <那个 id>"，
        # 是给自己贴了个错标签。措辞跟着 needle 到底是什么走。
        where = (f"标题片段 {title_needle!r} 与 id={fid[:8]}…" if title_needle
                 else f"结论 id={fid[:8]}…（那一行没有可用的标题文本，只能按 id 查）")
        return Check(name, CHECK_FAIL,
                     f"门禁两态本身成立（未复核 409 被拒、复核后出报告并下载 {len(dl.content)} 字节、"
                     f"溯源段齐全），但 F-7：那条让门禁拦下文书的结论**在文书里查无该结论** —— "
                     f"{where} 在 {len(dl.content)} 字节全文里一次都没出现"
                     f"（needle 集合={needles!r}）。"
                     "文书汇总的是 `evidences` + `work_papers`，正文不读 `audit_findings`（N52/N55 的"
                     "真人路径现场版）：门禁为它拦过人，出文之后又把它整条抹掉",
                     command=dl_command,
                     hints=[*vocab_hints, note, origin_line,
                            "根因（读到源码）：app/api/report_v2.py:410-444 只 select Evidence/WorkPaper；"
                            "app/services/report_generation_service.py 的正文不读 audit_findings，"
                            "只有“依据与局限”那一节印它的**计数**（所以缺的是条目，不是溯源段）",
                            "按预算处置：改报告体的聚合口径 = 跨层改动（N52 本体），超出本任务 ≤5 条 → "
                            "只登记不修"])
    two_states = (f"两态都对：未复核 HTTP {before.status_code} 被真状态码拒"
                  f"（{before.json().get('message', '')[:40]}…），复核之后出报告并下载 {len(dl.content)} 字节"
                  f"（溯源/依据段齐：{list(_REPORT_MARKERS)}）；{vocabulary_line}")
    return Check(name, CHECK_PASS, f"{two_states}。{origin_line}",
                 command=command,
                 hints=[*vocab_hints,
                        f"seeding 声明（非产品产出）：{note}",
                        "状态二的“复核”是 HUSH 写的 UPDATE，因为真人拿不到第二个可复核身份（F-5 / j6b 那一行）"])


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


def make_tamper_hook() -> Callable[[], str]:
    """造一个"把本轮**副本库**里的一行留痕改坏"的动作（J8b 的 tamper_hook 实现）。

    为什么它比 seeding 更危险（控制器追加 B-2）：`seed_*` 只是把一行标成已复核，
    这里是**故意把库改坏** —— 一旦靶子错了，坏掉的是用户的原件库，而且坏得很像"产品自己有病"。
    所以落点**必须在动手那一刻**重新过 `_assert_scratch_db`（不在造 hook 时验一次就固化路径）：
      * `_RUNTIME["db"]` 空着 → 拒（本轮没有自起的副本库 = `--base-url` 连的是别人的服务）；
      * 目标是原件库 / 落在 `data/` 里 / 文件不存在 → 拒（同一道栅栏，与 seeding 共用一个函数，
        所以两条路都只会有一处口径）。
    改哪一行：**第二条**（seq 最小的那一行的下一行）。只改 1 行时改的是链头，
    `verify_chain` 会读成"整表被伪造过"（`chain_head_not_first`）而不是"内容被动过"；
    库里 0 行/1 行时这一问没东西可篡改 → 响亮拒，不许"顺手 UPDATE 一行"糊过去。

    偏离申报 D-T5-2：brief 说"改一行 payload 并 bump 更新时间"。`audit_events` 根本没有
    `updated_at` 这一列（模型实测 12 列：seq/ts/action/user_id/username/resource/path/method/
    status_code/payload_json/prev_hash/hash），而 `ts` 本身就在哈希里 —— 改 `ts` 等于第二次故障，
    会把"内容被改"混进"时间被改"。所以只改 `payload_json`（探针实测这样已经得到
    `broken_at=<那一行的 seq> / reason=hash_mismatch`，MEASURED）。
    """

    def _tamper() -> str:
        raw = _RUNTIME.get("db")
        if not raw:
            raise SeedRefusalError(
                "本轮没有自起的副本库（boot_server 没跑成，或 --base-url 连的是别人起的服务）—— "
                "HUSH 拒绝篡改任何不是自己建的库")
        db = _assert_scratch_db(Path(str(raw)))     # ← 动手那一刻重新验靶（Rule 5 / 追加 B-2）
        con = sqlite3.connect(db, timeout=15.0)
        try:
            rows = [int(seq[0]) for seq in con.execute(
                "select seq from audit_events order by seq").fetchall()]
            if not rows:
                raise SeedRefusalError(f"{db.name} 的 audit_events 里**没有可篡改**的留痕行（0 行）")
            if len(rows) == 1:
                raise SeedRefusalError(
                    f"{db.name} 的 audit_events 只有 1 行（seq={rows[0]}），改它就是改链头 —— "
                    "那会被读成\"整表被伪造过\"而不是\"内容被动过\"，这一问没被干净地试过")
            target = rows[1]
            cur = con.execute("update audit_events set payload_json = "
                              "json_patch(payload_json, '{\"hush_tamper\":1}') where seq = ?", (target,))
            con.commit()
            if cur.rowcount != 1:
                raise SeedRefusalError(f"篡改命中 {cur.rowcount} 行（期望 1）：seq={target} —— 那一行不在了")
        finally:
            con.close()
        return (f"副本库 {db.name} 的 seq={target} 那一行的 payload_json 已被改写"
                f"（json_patch 加了一个 hush_tamper 键；哈希覆盖内容 → 重算必被点名）")

    return _tamper


def _chain_tamper_hook_or_none() -> Callable[[], str] | None:
    """接线层的"该不该给 hook"判断：**没有本轮副本库就宁可不做**，交回 `j8_chain_selftest` 记 BLOCKED。"""
    return make_tamper_hook() if _RUNTIME.get("db") else None


_SEQ_IN_REPORT_RE = re.compile(r"seq=(\d+)")


def _recording_tamper_hook(hook: Callable[[], str]) -> Callable[[], str]:
    """把钩子的两件事**登记**下来，供接线层判 j8b 那一行能不能绿（评审 I-2 / M5）。

    `chain_selftest`（Task 4 的函数，本任务不许重写）只拿得到"两次校验的差"，它不知道本轮
    动的是哪一行、也不知道那次失败是栅栏拒做还是工具炸了。三件事由钩子在这一层留下记录：
      * 跑成了 → 登记"本轮确实动过手"（`tamper_ran`），并从它自己的回报文本里取
        `seq=<那一行>`（真钩子与测试桩走同一条路：桩说它改了 999，接线层就按 999 去核对
        服务端点名的是不是 999 —— 说谎的桩会被抓住；**不报 seq 的桩**则由闸门记 BLOCKED）；
      * `SeedRefusalError` → 记下来再原样抛（抛是 Task 4 那一行能活下去的方式，记是给闸门用的）。
    """
    def _wrapped() -> str:
        _RUNTIME.pop("tamper_seq", None)
        _RUNTIME.pop("tamper_refused", None)
        _RUNTIME.pop("tamper_ran", None)
        try:
            report = hook()
        except SeedRefusalError as exc:
            _RUNTIME["tamper_refused"] = str(exc)
            raise
        _RUNTIME["tamper_ran"] = True
        found = _SEQ_IN_REPORT_RE.search(str(report))
        if found:
            _RUNTIME["tamper_seq"] = int(found.group(1))
        return report

    return _wrapped


def _exclusive_tamper_verdict(rows: list[Check]) -> list[Check]:
    """j8b 的绿必须**排他**（评审 I-2）：一句"第二次不 ok"不等于"篡改被检测到"。

    三种能因别的原因变绿的形状，各有一种处置：
      1. 链在篡改**之前**就已不 ok（j8 记 FAIL）→ 第二次照样不 ok 不含信息 → **BLOCKED**
         （"没有可判的基线"，别把没试过的说成试过的）；
      2. 重算回来的 `data` 里没有 `ok`/`broken_at`/`reason`（`second.get("ok")` 为假，但那是因为
         什么都没答）→ **BLOCKED**（"没有给出可核对的点名"；原形状会印 `broken_at=None reason=None`
         并把不知道的事说出来）；
      3. 服务端点名的那一行与本轮动手记录的那一行不是同一行 → **FAIL**，而且这一行红的是产品：
         "改了这一行却点名另一行"比"没点名"更难查。
    栅栏拒做（`SeedRefusalError`）今天会被 Task 4 那层收成 FAIL"篡改动作本身失败"，与
    "没有副本库"那一支（BLOCKED）同源不同判（评审 M5）→ 在这里统一成 BLOCKED。
    """
    j8 = next((r for r in rows if r.name == "j8_chain_continuous"), None)
    j8b = next((r for r in rows if r.name == "j8b_chain_tamper_is_detected"), None)
    if j8 is None or j8b is None:
        return rows
    index = rows.index(j8b)

    def replace(status: str, detail: str, hints: list[str]) -> None:
        rows[index] = Check(j8b.name, status, detail, command=j8b.command, hints=hints)

    refused = _RUNTIME.get("tamper_refused")
    if refused and j8b.status == CHECK_FAIL and "篡改动作本身失败" in j8b.detail:
        replace(CHECK_BLOCKED, f"篡改动作被栅栏拒做，这一问没被试过：{refused}",
                ["这一行 BLOCKED 的成因与\"本轮没有副本库\"那一支同一类：**前置缺失**，"
                 "不是产品缺陷（Task 1 评审 M-2 的口径）",
                 "栅栏本身在工作（它拒的就是原件库 / 不在 scratch 里的路径），所以这里不报 FAIL"])
        return rows
    if j8b.status != CHECK_PASS:
        return rows                                   # FAIL / BLOCKED 各说各的那一面，闸门不插手
    if j8.status != CHECK_PASS:
        replace(CHECK_BLOCKED,
                "篡改之前整链就已经不 ok（j8 那一行记的是 FAIL）—— **没有可判的基线**，"
                "\"第二次也不 ok\"这一句里不含任何检测信息",
                ["这一行 BLOCKED 不是通过：spec §5 J8 右半句问的是\"干净链被改一行之后必须报警\"",
                 "先看 j8 那一行的成因（链本来就断 = 另一条产品病）"])
        return rows
    detail = j8b.detail
    if "broken_at=None" in detail or "reason=None" in detail:
        replace(CHECK_BLOCKED,
                f"篡改之后整链重算**没有给出可核对的点名**（原样读回来是：{detail}）—— "
                "`ok` 为假有两种成因：链真的报警，和这个端点什么都没答；这里属于后者",
                ["不许把\"什么都没答\"印成\"篡改被点名\"：那是把不知道的事说成知道",
                 "spec §7：外部依赖答不出形状 = BLOCKED 并写明缺什么"])
        return rows
    broke = _RUNTIME.get("tamper_seq")
    if broke is None:
        if _RUNTIME.get("tamper_ran"):
            # 复审留下的最后一颗"静默跳过"：钩子跑完了却没报告它动的是哪一行，排他核就做不了。
            # 真钩子一定报（`make_tamper_hook` 的回报文本里有 `seq=<那一行>`），所以这条只在桩上走得到
            # —— 而"桩不说谎"恰恰是这条判据存在的理由。
            replace(CHECK_BLOCKED,
                    "篡改动作跑完了，却没有报告它改的是哪一行（回报文本里没有 `seq=<n>`）—— "
                    "**排他核无法进行**，这一行不能算\"篡改被点名\"",
                    ["这一行 BLOCKED 的是工具：让钩子把动手的那一行报出来（真钩子本来就会报）",
                     "不许用\"没报告就当没问题\"把一个无法核对的形状读成通过"])
        return rows
    if f"broken_at={broke}" not in detail:
        rows[index] = Check(
            j8b.name, CHECK_FAIL,
            f"本轮动手改的是 seq={broke}，整链重算点名的却是另一行（{detail}）—— "
            "这一行不能算\"篡改被点名\"：报错了位置比不报错更难查",
            command=j8b.command,
            hints=["这一行红的是**产品**：`verify_chain` 点名的行必须就是内容变了的那一行，"
                   "否则运维照着 broken_at 去查会查错行"])
    return rows


def j8_chain_selftest(client: hush_client.JourneyClient) -> list[Check]:
    """J8/J8b 的接线层（Task 4 的 `chain_selftest` 一字未改，这里管三件事：喂什么钩子、补什么行、
    以及**j8b 那一行到底能不能绿**（`_exclusive_tamper_verdict`，评审 I-2/M5）。

    四种形状：
      1. 有本轮副本库 → 传真 tamper_hook，`chain_selftest` 产 j8 + j8b 两行，再过闸门；
      2. 没有副本库（`--base-url` / boot 没成）→ 不给钩子（`chain_selftest` 按 Task 4 的口径
         只产 j8 一行），**这一层补一行 BLOCKED**，否则台账会以"没跑到"点名一个本就没法跑的问题；
      3. 没有 token → `chain_selftest` 自己产两行 BLOCKED（原样交给台账）；
      4. 钩子被栅栏拒做 / 篡改之前链就不 ok / 重算什么都没答 → 闸门把那一行从 PASS 降下来
         （BLOCKED 或 FAIL，成因各不相同，见 `_exclusive_tamper_verdict`）。
    """
    hook = _RUNTIME.get("tamper_hook") or _chain_tamper_hook_or_none()
    rows = chain_selftest(client, tamper_hook=_recording_tamper_hook(hook) if hook else None)
    if hook is None and len(rows) == 1:
        rows.append(Check("j8b_chain_tamper_is_detected", CHECK_BLOCKED,
                          "本轮没有自起的副本库，**没有东西可篡改** —— 防篡改这一半没被试过"
                          "（--base-url 连的是别人起的服务，HUSH 不去改别人的库）",
                          hints=["这不是通过：spec §5 J8 右半句要的是\"改了库里的内容必须被点名\"，"
                                 "那一句只有在 HUSH 自起自拆的副本库上才问得出"]))
        return rows
    return _exclusive_tamper_verdict(rows)


# ═════════════════ Task 5 WI-3：J9 真人误操作的错误信封 ═════════════════

#: 六个**真人真会犯**的错（spec §5 J9 / §9"错误可读"）。形状口径 2026-10-22 探针实测
#: （`.superpowers/evidence/probe_t5.txt`）：401 / 401 / 422 / 404 / 422 / 422，每条都是
#: `{code, message, data, request_id}` + 真状态码（`app/api/error_handler.py` 的统一信封）。
#:
#: ⚠ 偏离申报 D-T5-3（brief 的第四个字段是 stale 的）：brief 的 `garbage-pagination` 用
#: `?limit=0`，而 `GET /api/v1/projects/` 的真参数是 `page`/`page_size`
#: （`app/api/audit.py:390-398`，`page_size` 带 `ge=1`）—— FastAPI **静默丢掉**没声明的参数，
#: 实测 `?limit=0` 拿的是 **HTTP 200 + 整页项目列表**。照抄 brief 会得到两种谎之一：
#: 把"我们没声明对参数"读成"产品静默接受坏分页"（一条没发生过的产品缺陷），
#: 或者整步永远问不到那一问。这里改成真参数名 `page_size=0`，实测确实得到 422。
J9_CASES: tuple[tuple[str, str, str], ...] = (
    ("no-token", "GET", "/api/v1/projects/"),
    ("bad-token", "GET", "/api/v1/projects/"),
    ("garbage-pagination", "GET", "/api/v1/projects/"),
    ("unknown-id", "GET", "/api/v1/projects/00000000-0000-0000-0000-000000000000"),
    ("empty-name", "POST", "/api/v1/projects/"),
    ("oversize-name", "POST", "/api/v1/projects/"),
)
#: 鉴权类那一族**不许**用 404 回答（brief 原话：鉴权与"不存在"混在一起，运维无法归因）。
_AUTH_LABELS: tuple[str, ...] = ("no-token", "bad-token")
#: 乱填的 token 值：不是凭据（它压根不是真 token），只用来复现"带了一个坏 Authorization"。
_BAD_TOKEN = "hush-not-a-real-token"


def _j9_params(label: str) -> dict[str, object]:
    """`garbage-pagination` 用**产品真声明了的那个参数**送 0（其余 label 不带参数）。"""
    return {"page_size": 0} if label == "garbage-pagination" else {}


def _j9_body(label: str) -> dict[str, object]:
    """口径固定：短于 `CreateProjectRequest.name` 的 `min_length=2` / 超过 `max_length=200`。"""
    if label == "empty-name":
        return {"name": "x"}
    if label == "oversize-name":
        return {"name": "HUSH" + "长" * 250}
    return {}


def j9_error_envelopes_readable(client: hush_client.JourneyClient) -> Check:
    """步级唯一出口（I-4）：本步**任何一次** HTTP 调用上的传输族都走 `_http_outcome`。"""
    try:
        return _j9_error_envelopes_readable(client)
    except AssertionError as exc:
        return _http_outcome("j9_error_envelopes_readable", exc)


def _j9_error_envelopes_readable(client: hush_client.JourneyClient) -> Check:
    """J9（spec §5/§9）：六类真人误操作**每一类**都要得到"真状态码 + 非空 message + 不外泄内部路径"。

    判据复用 `_rejection_verdict` 那张分档表（控制器追加 B-4）：`>=500`、不是 JSON、
    `code == 0`、message 空白、回显内部路径 —— 各说各的判词，各支单独可摘、单独会红。
    这一族今天**全绿**（探针实测），而它绿得有意义的前提是判表有牙：
    `test_j9_each_bad_reply_reddens_its_own_branch_and_only_that_branch` 把六种坏形状各喂一次，
    每支只认自己那句判词（其余档位的判词必须不出现 —— 否则摘掉一支会被别支顺手满足）。
    本轮修复前的申报（评审 C-1）：**这一组判据是补出来的，原来没有。** 这一族的 docstring
    之前指着一条全仓不存在的用例、还写"常驻判据把'恰好一次请求没有该头'钉住了"，
    而 `_FakeApp.error_requests` 记了一整天从没被读过 —— 那是文案比代码大，不是代码在守规矩。

    两条姿势上的硬规矩：
      * `no-token` 那一支**不带** `Authorization` 头（带着 token 去测"没鉴权会怎样"是自欺 ——
        现在由 `test_j9_the_no_token_case_really_carries_no_authorization_header` 抓真请求头钉住）；
      * 缺 admin token 时**四类问不出来**（bad-token/no-token 仍然可问，但拿 401 去冒充
        "422 有没有可读信封"就是说谎）→ 整行 BLOCKED，不发任何请求
        （`test_j9_is_blocked_and_sends_nothing_without_the_j1_token`）。
    """
    name = "j9_error_envelopes_readable"
    tok = _RUNTIME.get("admin_token")
    if not tok:
        return Check(name, CHECK_BLOCKED, "j1 没拿到 token：六类里有四类要靠它才问得出那一问"
                                          "（拿 401 去冒充 422/404 的形状是谎）",
                     hints=["这一行没跑 ≠ 通过；先修 j1"])
    offenders: list[str] = []
    seen: list[str] = []
    for label, method, path in J9_CASES:
        anonymous = label == "no-token"
        token = None if anonymous else (_BAD_TOKEN if label == "bad-token" else str(tok))
        if method == "GET":
            resp = client.get(path, token=token, **_j9_params(label))
        else:
            resp = client.post(path, token=token, json_body=_j9_body(label))
        resp.read()
        seen.append(f"{label}={resp.status_code}")
        verdict, tier, detail, _hints = _rejection_verdict(resp, tag=f"{label}：")
        if tier == "ok":
            # 鉴权那一族拿 404 = "你没登录"与"这东西不存在"被混成同一句话
            if label in _AUTH_LABELS and resp.status_code == 404:
                offenders.append(f"{label}：拿到 404 而不是 401/403 —— 鉴权失败被答成\"不存在\"，"
                                 "运维与真人都会去找错东西（错误可读的另一半是归因正确）")
            continue
        if verdict == CHECK_FAIL:
            offenders.append(detail)
        else:
            offenders.append(f"{label}：档位读不出来（{tier}）：{resp.text[:120]}")
    if offenders:
        return Check(name, CHECK_FAIL,
                     "真人误操作的错误信封不成立：" + "；".join(offenders),
                     command=f"{client.base_url}/api/v1/projects/（六类误操作各打一次）",
                     hints=["spec §9：错误要可读 —— 真状态码 + 一句人看得懂的 message + 不外泄内部路径；",
                            "档位表与坏上传同源（`_rejection_verdict`），两边共用同一套判词"])
    return Check(name, CHECK_PASS,
                 f"{len(J9_CASES)} 类真人误操作全部给出可读拒绝信封（{', '.join(seen)}；"
                 "每条都是真状态码 + 非空 message + 无内部路径回显）",
                 command=f"{client.base_url}/api/v1/projects/（六类误操作各打一次）",
                 hints=["这一行只断\"答得成人话\"，不断档位该是 401 还是 422："
                        "具体状态码由产品自己的校验层定，HUSH 不许替它发明期望值"])


#: 本轮（Task 3）**真的接线**的旅程步骤：期望集（`main()` 喂给 `planned_names(only=…)`）
#: 与产出集（`run_journey()` 逐个调用）都从这张表来，但两处各写一次 —— 摘掉任何一处都会
#: 让台账在"没跑到/未登记"上点名（Task 2 复审 N-7/N-8 的口径）。Task 4/5 往这里加 j4…j9。
#: 步骤函数的返回类型今天两种都有（`Check` 与 `list[Check]`），所以注解写的是 Union；
#: "某一步印几行"只由 `STEP_ROW_NAMES` 一处定义，**核对行数的不是 `run_journey`**（它只管按表展开），
#: 多一行/少一行由台账装配那一份判据兜住：`assemble_ledger` 的"未登记/没跑到"（Task 2 复审 N-7/N-8）。
JOURNEY_STEPS: tuple[tuple[str, Callable[[hush_client.JourneyClient], Check | list[Check]]], ...] = (
    ("j1_login_two_roles", j1_login_two_roles),
    ("j2_project_write_then_read", j2_project_write_then_read),
    ("j3_upload_and_attach", j3_upload_and_attach),
    # R-H11（控制器追加）：spec §5 的 J3 右半句，三种坏上传各一行
    ("j3b_upload_zero_byte_rejected", j3b_upload_zero_byte_rejected),
    ("j3b_upload_overlong_name_rejected", j3b_upload_overlong_name_rejected),
    ("j3b_upload_illegal_type_rejected", j3b_upload_illegal_type_rejected),
    ("j4_mock_provenance_honest", j4_mock_provenance_honest),
    ("j5_findings_persisted", j5_findings_persisted),
    ("j6_self_approval_rejected", j6_self_approval_rejected),
    ("j6b_second_approver_available", j6b_second_approver_available),
    ("j7_report_gate_two_states", j7_report_gate_two_states),
    # Task 5：链自证那一族**一次调用产两行**（j8 只读校验 + j8b 篡改重算），行名见 STEP_ROW_NAMES
    ("j8_chain_continuous", j8_chain_selftest),
    ("j9_error_envelopes_readable", j9_error_envelopes_readable),
)
#: 步骤名 → 它产出的行名。没在这儿登记的就是"一行，行名=步骤名"。
#: 期望集（`expectation_input`）与产出集（`run_journey`）都从这张表算，所以"某一步印几行"
#: 只有一处定义；把这张表与步骤表里的任何一处摘掉，台账都会红（Task 2 复审 N-7/N-8 同源规矩）。
STEP_ROW_NAMES: dict[str, tuple[str, ...]] = {
    "j8_chain_continuous": ("j8_chain_continuous", "j8b_chain_tamper_is_detected"),
}


def _client_for(base_url: str) -> hush_client.JourneyClient:
    """JourneyClient 的**唯一**创建点。

    常驻回归用 `transport=httpx.MockTransport(...)` 在这里换掉套接字（不是把整个客户端换成桩），
    所以 j1–j3 里"发什么请求、怎么解信封"这段真码在测试里也是真跑的。
    """
    return hush_client.JourneyClient(base_url)


def planned_steps(only: str) -> tuple[str, ...]:
    """本轮输入打算**跑**哪些已接线的步骤（`--only` 是过滤器，不是追加器）。

    Task 5 起过滤器也认"行名"：`--only j8b_chain_tamper_is_detected` 选中的是产出那一行的那一步
    （链自证一次调用产 j8/j8b 两行，拆开跑没有意义 —— 篡改之前必须先有第一次校验）。
    """
    wanted = {part.strip() for part in only.split(",") if part.strip()}
    if not wanted:
        return tuple(name for name, _ in JOURNEY_STEPS)
    return tuple(name for name, _ in JOURNEY_STEPS
                 if name in wanted or any(row in wanted for row in row_names_for(name)))


#: 一个步骤**产多行**时它产的行名（表本体与 `JOURNEY_STEPS` 定义在一起）。
#: 期望集（`expectation_input`）与产出集（`run_journey`）都从同一张步骤表 + 那张行名表算，
#: 所以"某一步会印出几行"只有一处定义 —— 这正是 Task 2 复审 N-7/N-8 要的同源。
#: 没登记的步骤默认"一行，行名 = 步骤名"。
def row_names_for(step: str) -> tuple[str, ...]:
    return STEP_ROW_NAMES.get(step, (step,))


def planned_row_names(only: str) -> tuple[str, ...]:
    """本轮打算产出的**行名**序列（步骤表按 `STEP_ROW_NAMES` 展开，顺序按表）。"""
    return tuple(row for step in planned_steps(only) for row in row_names_for(step))


def expectation_input(only: str, *, serve_only: bool,
                      breadth: tuple[str, ...] = ()) -> str:
    """把本轮**输入**折成 `planned_names(only=…)` 那一个参数（期望集唯一的喂法）。

    四段都在里面，缺一就说谎：
      * `planned_steps(only)` —— 已接线且被 `--only` 选中的步骤；`--serve-only` 时**整段为空**：
        那条路上使用者是 Playwright，HUSH 只把服务留着、自己一步都不跑，所以连"打算跑"都不许声明；
      * `only` 里写了的**原始**名字 —— 含没登记过的拼写。它们照收（`--serve-only` 时同样不收，
        因为那条路连 `--only` 都不适用），于是"拼错的步骤名"以"没跑到"点名而不是静默消失；
      * `breadth` —— **R-H18.3**：巡检的行名也是本轮输入的一部分（plan 在第一个巡检请求之前就算好了，
        见 `build_breadth_plan`）。`--serve-only` 与 `--only …`（过滤掉巡检）时它恒为空；
      * 去重保序（`dict.fromkeys`），否则 `--only j1,j1` 会喂出两个 j1。
    """
    if serve_only:
        return ""
    requested = tuple(part.strip() for part in only.split(",") if part.strip())
    return ",".join(dict.fromkeys(planned_row_names(only) + requested + tuple(breadth)))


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
    step_order = planned_steps("") if steps is None else tuple(
        dict.fromkeys(_step_owning_row(s) for s in steps))
    row_names = [row for step in step_order for row in row_names_for(step)]
    if tamper_hook is not None:
        # 只有显式给了钩子才登记（常驻用例用它把"篡改动作"换成可观察的桩）；
        # 没给就**清掉**上一轮的登记 —— 同进程里跑第二轮旅程时（Task 6/7 会这么做），
        # 留着上一轮的桩钩子会被 `j8_chain_selftest` 优先取用，那一行的 j8b 就验的是
        # 一个已经不存在的库（评审 M9）。
        _RUNTIME["tamper_hook"] = tamper_hook
    else:
        _RUNTIME.pop("tamper_hook", None)
    by_name = dict(JOURNEY_STEPS)
    out: list[Check] = []
    started = time.monotonic()
    budget = TIMEBOX["journey"] if budget_s is None else budget_s
    for index, step in enumerate(step_order):
        elapsed = time.monotonic() - started
        if elapsed > budget:
            # 停：剩下**没跑的那些步骤各自产的行**照旧出行（按行名，不是按步骤名），
            # 否则台账会以"没跑到"点名，而那一行的成因（预算耗尽）就没人说了。
            for skipped in [row for row in row_names if _step_owning_row(row) in step_order[index:]]:
                out.append(Check(skipped, CHECK_BLOCKED,
                                 f"主旅程预算 {budget:.0f}s 在第 {index + 1} 步前耗尽（已用 {elapsed:.1f}s），本步未跑",
                                 hints=["这一步没跑 ≠ 这一步通过；预算是 spec §5 的数，不是这里量出来的"]))
            break
        rows = by_name[step](client)
        # 一次调用可能产多行（链自证 = j8 + j8b）；几行、叫什么名字由 `STEP_ROW_NAMES` 那张表说了算。
        # 产出不按表来就会以"未登记/没跑到"两处同时红 —— 这里不替剧本兜底。
        out.extend(rows if isinstance(rows, list) else [rows])
    return out


def _step_owning_row(row_name: str) -> str:
    """行名 → 产出它的那个步骤名；传进来的已经是步骤名时原样返回。

    `run_journey(steps=…)` 用它把调用方给的名字**归一**成步骤名（行名也认，与 `--only` 的过滤器
    同一条口径 —— 不归一的话 `by_name[行名]` 会 KeyError，而 `--only j8b…` 却是合法的用法）。
    """
    for step, _fn in JOURNEY_STEPS:
        if row_name in row_names_for(step):
            return step
    return row_name


def run_breadth(client: object, *, plan: list[tuple[str, list[tuple[str, str]]]] | None = None,
                budget_s: float | None = None, routes_count: int | None = None,
                refusal: str = "") -> list[Check]:
    """全域三查的**执行**面：逐行按 `plan` 派发，串行，每行之后节流，**在域与域之间**查预算。

    为什么串行（R-H20 把没有消费者的 `BREADTH_CONCURRENCY` 删掉了，这句话因此只能写在这里）：
    并发会把请求压在 `RateLimiterMiddleware`（实测 `app/core/limiter.py:5`、
    `app/core/middleware_setup.py:123` —— 这一族今天真实存在）上，而"被限流拒绝"是 4xx，
    下游查2 会把它误读成"这个域没鉴权也能写/有鉴权缺陷"。巡检的每一行都必须是**它自己那一次点击**的形状。

    `plan` 由 `main()` 在**第一个巡检请求发出之前**算好并喂进来（R-H18：期望集与产出集同源，
    不许在执行中途按实发回填）；不传 `plan` 就是自派生（常驻用例与单步调试的姿势）。
    `budget_s` 是偏离申报 D-T6-1（与 `run_journey` 的 D-T3-5 同款）：给注入位是为了让
    "超预算把剩余行产成 BLOCKED"这条判据能红 —— R-H20："没有任何一处按时间判红的预算，不是预算"。
    `routes_count` 给的是"openapi 读回来几条路由"（R-H18.2 的地板判据要用它；None = 调用方没给，
    本行不宣布一个自己没量的数）。`refusal` 非空 = 用表根本没读回来（R-H31 → BLOCKED，不崩台账）。
    """
    started = time.monotonic()
    if refusal:
        return [Check(BREADTH_SUMMARY, CHECK_BLOCKED, refusal, command=BREADTH_PLAN_REPRO_COMMAND,
                      hints=["这一行是 BLOCKED 而不是 FAIL：巡检**没有用表**，一个域都没点，"
                             "把'没得点'写成产品缺陷就是编造（R-H31）",
                             "openapi 由 not settings.is_production 决定挂不挂（app/main.py:366），"
                             "HUSH 固定跑 development —— 但'应该有'不是证据，所以这里如实报"])]
    if plan is None:
        routes, refusal = breadth_routes(client)
        if refusal:
            return run_breadth(client, refusal=refusal, budget_s=budget_s)
        ui_paths, ui_refusal = frontend_api_routes()
        plan = breadth_plan(routes, ui_routes=ui_paths, ui_refusal=ui_refusal)
        routes_count = len(routes)
    rows: list[Check] = []
    budget = TIMEBOX.get("breadth") if budget_s is None else budget_s
    previous_domain: str | None = None
    for index, (name, requests) in enumerate(plan):
        domain = _breadth_domain(name)
        # 闸门设在**域与域之间**（R-H20），域内的那一行不会被半路截断。
        # 边界用 `>=` 而不是 `>`：`budget_s=0`（常驻回归传的那个数）必须在**第一行之前**就确定性耗尽，
        # 用 `>` 时它会因为"两次取钟取到同一个值"而先跑掉一个域 —— 一条时好时坏的判据不算判据。
        if budget is not None and domain != previous_domain and (time.monotonic() - started) >= budget:
            # 剩余行**逐行产成 BLOCKED**（不是缺席）—— 否则台账只会以"没跑到"点名，
            # 而"预算耗尽"与"执行器漏了"这两种成因在读台账的人那里就分不开了（R-H20）。
            for skipped, _items in plan[index:]:
                rows.append(Check(skipped, CHECK_BLOCKED,
                                  f"巡检预算耗尽：{budget:.0f}s 在第 {index + 1} 行"
                                  f"（{skipped}）之前已到（已用 {time.monotonic() - started:.1f}s），本行未点",
                                  command=BREADTH_PLAN_REPRO_COMMAND,
                                  hints=["这一行没跑 ≠ 通过；预算是 spec §7 的数（全域三查 ≤ 20 分钟）"]))
            break
        previous_domain = domain
        rows.append(_breadth_row(client, name, requests))
        time.sleep(BREADTH_SLEEP_S)
    rows.append(_breadth_summary(rows, started, plan, routes_count=routes_count))
    return rows


# ══════════════════════════ Task 6：全域三查（breadth）的用表 ══════════════════════════
#
# spec §6 的三查 = ① 读 ② 无鉴权写 ③ **前端数据源**（R-H15：计划正文只实现了 ①②，本任务补 ③）。
# 这一族的**用表不是人抄的清单** —— 抄一次就烂。它由活的 `openapi_paths()` 与前端源码里
# 派生出来的调用清单（`frontend_api_routes()`）求交得到，`breadth_plan()` 是**纯函数**；
# 域的名字进台账期望集的时刻在**第一个巡检请求发出之前**（R-H18）。

#: 不参与巡检的路径前缀（R-H17：逐条给理由；每一条都对应一次"点下去不是安全的"）。
#: 正文那一版里的 `("/api/v1/database", "同上")` 已按**实测删掉**：BASE 的活 openapi 里
#: `/api/v1/database` 前缀命中的路由数是 0（见 task-6 报告 §0 的命令与读数），而 R-H17 明写
#: "命中数为 0 的那条 = 排除的是一个并不存在的域，要么删要么改 —— 装饰性排除会伪装成审慎"。
#: 它的"同上"本来指的是 `dbconn`，删掉不丢任何一条独立理由。
#: 判据 = `test_breadth_excluded_prefixes_each_match_a_live_route`（正向：每条命中 ≥1 条活路由；
#: 反向：排除**确实被消费** —— 派生出来的用表里不许再有它们）。
EXCLUDED_PREFIXES: tuple[tuple[str, str], ...] = (
    ("/api/v1/backup", '会真的读写备份目录，不属于「点一下看看」的安全动作'),
    ("/api/v1/dbconn", "会建立到外部数据库的连接"),
    ("/api/v1/sync", "会写 data/sync_tasks.json（N71 (i) 的硬编码路径还没修）"),
    ("/api/v1/realtime", "WebSocket 握手，不是 HTTP 读判据的对象"),
    ("/api/v1/release", "面向部署/外发（本机既无凭据也不该点）"),
)

#: 行名口径（R-H24 的计数口径就钉在这几个字面上）：`breadth:<域>:<后缀>`，
#: `<域>` 是第二段（数"几个域"就是按它去重），`breadth_summary` 单独一行、**不混进**计数。
#: 这些常量与它们唯一的消费者 `breadth_plan` 同一个提交落地 —— Task 2 的小账删掉
#: `BREADTH_SUFFIXES` 的理由正是"印了但不判"（实测各只出现 1 次 = 定义行本身）。
BREADTH_PREFIX = "breadth"
BREADTH_SEP = ":"
BREADTH_SUMMARY = "breadth_summary"
BREADTH_SUFFIX_READ = "read"
BREADTH_SUFFIX_UNAUTH_WRITE = "unauth_write"
BREADTH_SUFFIX_UI = "ui_source"
BREADTH_SUFFIX_NO_UI = "no_ui_entry"
BREADTH_SUFFIX_SKIPPED = "skipped-no-free-route"
#: `requests` 里出现它时，第二元素**不是路径而是要点名的那句成因**（"前端调 X 但 openapi 里没有"）。
#: 它是 `breadth_plan` 与 `run_breadth` 之间唯一的传话形状：第三查的 BLOCKED 分支必须能说出
#: 是哪一条路径（R-H15："不许静默丢弃"），而行名里装不下它。
BREADTH_GAP_METHOD = "GAP"
#: 第三查的缺口条目里**只有这一族**成因可以带上"缺陷线索"这一句字面：openapi 里根本没有这个东西
#: （字面路径整条不存在，或它所在的那个域整个不存在）。
#: 本轮（Important 1）把它收成唯一一颗钉子，是因为旧写法把"路径不在 openapi 里"与
#: "路径在、但只声明了非 GET 方法"**混成同一句** —— 控制器在 `t6_controller_verify2.txt` ×
#: `t6_openapi.json` 上量的读数是每轮 43 条 = **12 条真缺失 + 31 条 POST-only**，
#: 于是台账每轮产出 31 条**没发生过的**产品缺陷线索（其中 13 条挂在 PASS 行的 hint 上）。
#: R-H15 原话："混成一句就是造出一条没发生过的缺陷"。判据：
#: `test_ui_gap_causes_are_separated_only_an_absent_path_is_a_lead`（合成表，两个方向）+
#: `test_no_defect_lead_names_a_path_the_live_openapi_actually_has`（活的表，账目式双向）。
#: 这句字面同时是 `_breadth_row` 与 `breadth_summary` 数"同因族"的**唯一**分类依据 ——
#: 想加第五种成因就必须在 `_breadth_ui_requests` 里决定它带不带这句字面，别无他途。
BREADTH_UI_LEAD_MARK = "缺陷线索（不许静默丢弃）"
#: 巡检选点口径造成那一族的**唯一字面**（本轮 Important 2）。这一族的形状是：`_free_routes`
#: 按"段数最少 → 字典序"在一个域里挑第一条无路径参数的 GET，挑到的可能本来就不是列表端点
#: （真跑里 6 行就是这个形状：`/api/v1/auth/me`、`/api/v1/health/`、`/api/v1/dashboard/summary`、
#: `/api/v1/aggregate/dashboard`、`/api/v1/analysis/skills` 等对象端点）。
#: 这一行红的是**HUSH 的选点口径**，不是产品坏了 —— 登记 F-30（R-H39：本轮不修，只把归因写进行）。
#: 这颗钉子同时是 `breadth_summary` 数"同因族"的分类依据，别在别处另写一个字面。
BREADTH_SELECTION_MARK = "巡检选点规则"
#: 读查给 `_rows_of` 的**人类标签**（本轮 Minor 11）。这里过去传的是内部后缀名 `read`，
#: 于是中文台账里出现「GET /api/v1/health/ 的 **read的响应**里没有 items 这个键」——
#: 本轮真跑有 6 行是这个形状，读者看到一个不认识的后缀，只能去翻代码才知道 read 是谁。
#: 标签仍然带方法与路径（由调用方拼），否则"哪一条请求解析不出来"这句话就丢了主语。
BREADTH_READ_LABEL = "读查（§6.1）"
#: 429 那一族的**唯一一句**归因（本轮 Important 3 + Minor 5）。写这一颗钉子之前，同一次 429、
#: 同一个根因在台账里有**三种说法**：查1 只写在 hint 里（机读的 `--json` 读不到）、查3 只写在
#: hint 里、查2 那 15 行 BLOCKED 连"限流闸"和"HUSH 自己这一趟的压力"都没点名，只说"被别的栅栏拦下"。
#: 现在三查都印**同一句**，而且印在 `detail` 里（`--json` 的每一行都带 detail）；
#: 各自那句"档位为什么还是这一档"另附一行 hint —— 归因统一不等于档位统一：
#: 查1 仍 FAIL（§6.1 要 2xx）、查3 仍 PASS（§6.3 只判不 500）、查2 仍 BLOCKED（§6.2 要 401/403）。
#: 小计行数这一族的行数按状态码数（`_breadth_http_status`），不按句子匹配。
#: 状态码与阈值的出处都按**实测行号**写：`app/core/config.py:329`（rate_limit_requests=60）、
#: `app/core/middleware_setup.py:124-125`（limit=… / window_seconds=60）、
#: `app/middleware/__init__.py:241`（`if len(timestamps) >= self.limit:` —— 按 IP 存时间戳的滑窗）。
#: 旧版这一句里写过"HUSH 自己这一趟的请求总数超过那个阈值"与"全落在同一个 60 秒窗口里"，
#: 还断言"真人一分钟点满 60 次同样会被拒" —— **三句都没量过**（独立复审 R3 I-3）：
#: 本轮没有任何一处代码量过发请求的次数，而窗口机制是滑窗不是固定窗。已删。
#: 而更难看的是当时的常驻判据：它断言的是 `"HUSH 自己" in blob` —— 那半个短语恰好只出现在那句假话里，
#: 于是**改对了会红、改错了永远绿**（一个把假话焊死的断言）。现在的断言见
#: `tests/test_human_journey_findings.py` 的 `test_breadth_429_*`：钉机制出处 + 钉"不许出现没量过的计数"。
BREADTH_LIMITER_ATTRIBUTION = (
    "这一行由产品的每 IP 限流闸拒绝（阈值 app/core/config.py:329 rate_limit_requests=60、"
    "窗口 app/core/middleware_setup.py:125 window_seconds=60、判定 "
    "app/middleware/__init__.py:241 len(timestamps) >= self.limit —— 按 IP 存时间戳的滑窗），"
    "不是这一域的端点坏了。这里只说机制不说数：本轮没测过本趟发了多少次请求，"
    "量到的只有本行的状态码 = 429。机制上一个 IP 在窗口秒数内累计到阈值次数即被拒，"
    "这句是读 :241 那一行所得、未做计时实测，所以也不外推到『真人点多少次会中招』。"
    "把 429 读成『这个域读不出来』就是 R-H20 点名的那种误归因（登记为 F-28；"
    "阈值属产品侧配置，改它要动的是默认值与口径，不是这一行判词）")
#: 巡检行的"现象（可复制命令）"（spec §8 第一段；R-H37 裁定本轮就补齐 per-row command）。
#: 点击行给**那一次点击**的形状；不点击的行（没有候选 / 无 UI 入口 / 预算耗尽 / 没有用表）
#: 说的是两张派生表之间的集合关系，只有重跑派生才复现得出来，因此给整趟的复现命令。
#: 凭据一律写成占位 `<token>`：命令可以抄，口令与真 token 绝不出现在台账与 JSON 里（R-H1/R-H2）。
BREADTH_PLAN_REPRO_COMMAND = (".venv/Scripts/python.exe -X utf8 scripts/run_human_journey.py --json"
                              " > .superpowers/tmp/hush-full.json")


def _breadth_command(name: str, requests: list[tuple[str, str]]) -> str:
    """这一行的可复制复现命令（形状照 `_rejection_check` 里那条 `POST {base}/…` 的既有口径）。"""
    if not requests:
        return BREADTH_PLAN_REPRO_COMMAND
    method, path = requests[0]
    if method == BREADTH_GAP_METHOD:
        return BREADTH_PLAN_REPRO_COMMAND
    if method == "GET":
        return f"GET {{base}}{path} （带 admin token：-H 'Authorization: Bearer <token>'）"
    return (f"{method} {{base}}{path} （**不带** Authorization"
            + ("，body 给空对象" if method not in {"GET", "HEAD", "DELETE"} else "")
            + " —— 这就是查2 要点的那一下）")
#: 三查的后缀表 —— 有消费者（`breadth_plan` 产它、`_breadth_summary` 数它、判据按它现算）。
BREADTH_SUFFIXES: tuple[str, ...] = (BREADTH_SUFFIX_READ, BREADTH_SUFFIX_UNAUTH_WRITE, BREADTH_SUFFIX_UI,
                                     BREADTH_SUFFIX_NO_UI, BREADTH_SUFFIX_SKIPPED)
#: 巡检可以点的写方法（与 `hush_client.openapi_paths()` 的白名单同一族，不含 HEAD/OPTIONS）。
BREADTH_WRITE_METHODS: tuple[str, ...] = ("POST", "PUT", "PATCH", "DELETE")
#: 每行之后节流 —— **有消费者**（`run_breadth` 的循环），所以保留（R-H20）。
BREADTH_SLEEP_S = 0.05
#: 派生行数的**地板值**（R-H18.2）。这不是拍脑袋：本轮在 BASE `6ef84b3` 实测
#: 活的 openapi 342 条路由 / 28 个域 → `breadth_plan` 派生 **84 行**（命令与读数见
#: task-6 报告 §0 与 §4），地板取实测的一半 = **42**。
#: 为什么是"一半"而不是"等于 84"：产品加一条路由就会让期望集变大，那是对的；
#: 而期望集**变小**（一次 500、一次限流、一次空返回都会）才是这条要防的病 —— 判据只钉下界。
#: 常驻判据 `test_breadth_floor_constant_is_measured_not_guessed` 断的是"地板 ≤ 本轮实测派生行数
#: 且 地板 ≥ 实测的一半"，所以把它调成 999（每次真跑都红 = 判据跟自己吵架）或调成 1
#: （抓不住"用表只剩一角"）都会先在那条用例上红。
BREADTH_MIN_PLAN_ROWS = 42
#: 一次行都不派发的哨兵：`breadth_plan` 用它标"这一域没有可点的候选"。
_BREADTH_NO_CANDIDATE: tuple[tuple[str, str], ...] = ()


# ── 第三查的用表：前端到底调过哪些 /api/v1 路径（R-H15：派生，不许手抄）──

#: 前端 `baseURL`（实测 `frontend/src/api/client.ts` 里那个 `/api/v1`）。
FRONTEND_API_BASE = "/api/v1"
FRONTEND_SRC_DIR = Path(hush_server.REPO_ROOT) / "frontend" / "src"
#: R-H15 那条命令的 Python 等价形（实测：BASE 上 **150 条**去重路径 / **52 条含 `${`** /
#: **22 个域**；与本文件 §0 报告的 shell 管道输出**逐条相等**，交叉核对见 task-6 报告 §3）。
#: 口径保持与 shell 版一致：方法白名单 get/post/put/delete/patch、引号后紧跟 `/`、
#: 字符类只到字母数字与 `/ _ . $ { } -` 为止（查询串里的 `?` 之后不算路径）。
_FRONTEND_CALL_RE = re.compile(r"\.(?:get|post|put|delete|patch)\(\s*[^a-zA-Z0-9](/[A-Za-z0-9/_.${}-]+)")


def frontend_api_routes(src_dir: Path = FRONTEND_SRC_DIR) -> tuple[tuple[str, ...], str]:
    """派生"前端调过哪些 `/api/v1/...` 路径"。成功 = `(路径元组, "")`；读不到 = `((), 判词)`。

    为什么在**运行时**派生而不是抄一份清单进代码：抄一次就烂（R-H15），而烂掉的那次通常表现为
    "某个域被读成没有 UI" —— 那正是第三查唯一要说的事。读不到时交回判词，由 `breadth_plan`
    把它产成每域的 BLOCKED 行（**不崩**、也不静默产一张空表：空表会让第三查整段变成装饰）。
    """
    if not src_dir.is_dir():
        return (), f"前端源码目录读不到：{src_dir} —— 第三查没有用表（这是没得查，不是查过且通过）"
    found: set[str] = set()
    try:
        for file in sorted(src_dir.rglob("*.ts")):
            found.update(_FRONTEND_CALL_RE.findall(file.read_text(encoding="utf-8", errors="replace")))
    except OSError as exc:
        return (), f"前端源码读取出错 {type(exc).__name__}: {exc}"
    paths = {f"{FRONTEND_API_BASE}{p}" for p in found}
    return tuple(sorted(paths)), ""


def _is_excluded_path(path: str) -> bool:
    return any(path.startswith(prefix) for prefix, _reason in EXCLUDED_PREFIXES)


def _breadth_ui_requests(domain: str, ui_paths: list[str], get_paths: set[str],
                        live_domains: set[str],
                        methods_by_path: dict[str, tuple[str, ...]]) -> list[tuple[str, str]]:
    """第三查某一域的用表：一条能真点的 GET（前端∩openapi 的字面 GET，取最短=最像列表），
    外加**必须点名**的成因句子（R-H15：交集为空的条目不许静默丢弃）。

    **四种**成因分开写，混在一起就会造出一条没发生过的缺陷（本轮 Important 1；旧写法只有三种，
    把 ①与② 混成同一句，于是每轮印 31 条不存在的线索 —— 控制器的读数见 `BREADTH_UI_LEAD_MARK`）：
      ① 字面路径，整条不在活的 openapi 里（GET 与任何别的方法都没有）→ **带 `BREADTH_UI_LEAD_MARK`**；
      ② 模板路径（含 `${`），而它所在的那个域也不在活的 openapi 里 → 同样**带那句标记**
         （缺的是整个域，模板路径因此落不了地）；
      ③ 模板路径、域在 openapi 里存在 → 只是不能直接 GET，按**静态前缀归域保留**，不判产品、
         也**不是线索**；
      ④ 字面路径**在** openapi 里、但只声明了非 GET 方法（本轮真跑 31 条，例如
         `/api/v1/documents/parse` 只有 `POST`）→ **不是线索**：这一族缺的是"可直接 GET 的数据源"，
         不是 openapi 少东西；**前端用的方法本轮没量**（派生表只留路径不留方法），
         旧版在这里写"前端本来就用 `api.post` 调它、方法点对了就点得动" —— 两句都是没量过的话，
         独立复审 R3 I-2 抓的就是它（同一轮的 hint 也一并改）。

    这里**两类状态码都不断言**：本轮没有任何一次测量测过"浏览器点它会拿到什么"，
    所以旧 docstring 那句 `浏览器点它会 404` 被撤走（它没被量过），而它的反面"点它拿到 200"
    **同样没被量过** —— 上一轮复审抓的就是我把这类推断写进注释。
    台账只说自己量到的那句：活的 openapi 里有没有这一条路径、声明了哪些方法。
    """
    out: list[tuple[str, str]] = []
    hits = sorted((p for p in ui_paths if "${" not in p and p in get_paths),
                  key=lambda p: (p.count("/"), p))
    if hits:
        out.append(("GET", hits[0]))
    for path in sorted(ui_paths):
        template = "${" in path
        if not template and path in get_paths:
            continue
        declared = methods_by_path.get(path, ())
        if declared:
            # ④ 路径在、只是没有 GET —— 只印事实，不许带"缺陷线索"那一句（BREADTH_UI_LEAD_MARK）
            verbs = "、".join(declared)
            out.append((BREADTH_GAP_METHOD,
                        f"前端调 {path}，活的 openapi 里有这一条路径、声明的方法只有 {verbs}、没有 GET"
                        f" —— 所以 HUSH 这一查没有可直接 GET 的数据源"
                        f"（**前端到底按什么方法调它，本轮没量**：派生表只留路径不留方法，"
                        f"看 `_FRONTEND_CALL_RE` 只捕一个组）"))
            continue
        if template and domain in live_domains:
            out.append((BREADTH_GAP_METHOD,
                        f"{path} 是带变量的模板路径：按静态前缀归到 {domain}（不判产品，也**没丢**）"))
            continue
        if template:
            out.append((BREADTH_GAP_METHOD,
                        f"前端调 {path}，而活的 openapi 里连 {domain} 这个域都没有（模板路径因此落不了地）"
                        f" —— {BREADTH_UI_LEAD_MARK}"))
            continue
        out.append((BREADTH_GAP_METHOD,
                    f"前端调 {path}，活的 openapi 里**没有这一条路径**（GET 与任何别的方法都没有）"
                    f" —— {BREADTH_UI_LEAD_MARK}"))
    return out


def breadth_plan(routes: list[tuple[str, str]],
                 ui_routes: tuple[str, ...] | None = None,
                 ui_refusal: str = "") -> list[tuple[str, list[tuple[str, str]]]]:
    """纯函数：活的 openapi（+ 可选的前端派生清单）→ `[(行名, 该行要点哪些请求)]`。

    `ui_routes is None` = 调用方只要前两查（计划原文 Step 1 那条用例的形状）；
    给了元组（哪怕空）就把第三查的行一起派生出来；`ui_refusal` 非空 = 前端表读不到，
    此时第三查每一域产一行 BLOCKED 并写明读不到 —— 而不是产一张**永远为空**的表（R-H15）。

    每个域**先声明后产出**：读一行、无鉴权写一行、UI 侧一行（`:ui_source` 或 `:no_ui_entry`）。
    一行的候选为空时它仍然**出行**，由 `_breadth_row` 产成 BLOCKED 并写明为什么没有候选 ——
    "这个域没有无路径参数的写端点"是一件**测出来的事实**，不是"没跑"。
    只有连"域"都构不成（路径不足三段）时才走 `:skipped-no-free-route`（R-H16 那一支）。
    """
    grouped: dict[str, list[tuple[str, str]]] = {}
    shallow: list[str] = []
    for method, path in routes:
        if _is_excluded_path(path):
            continue
        domain = _domain_of(path)
        if domain == path and len([p for p in path.split("/") if p]) < 3:
            if domain not in shallow:
                shallow.append(domain)
            continue
        grouped.setdefault(domain, []).append((method, path))
    get_paths = {p for m, p in routes if m == "GET"}
    #: 每条路径在 openapi 里**声明了哪些方法**（本轮 Important 1 的第四种成因要用它：
    #: "路径在、但没有 GET"与"路径根本不在"是两件相反的事，混成一句就是编出缺陷）。
    methods_seen: dict[str, set[str]] = {}
    for method, path in routes:
        methods_seen.setdefault(path, set()).add(method)
    methods_by_path = {path: tuple(sorted(ms)) for path, ms in methods_seen.items()}
    live_domains = set(grouped)
    ui_by_domain: dict[str, list[str]] = {}
    if ui_routes is not None and not ui_refusal:
        for path in ui_routes:
            if _is_excluded_path(path):
                continue
            ui_by_domain.setdefault(_domain_of(path), []).append(path)
    out: list[tuple[str, list[tuple[str, str]]]] = []
    for domain in sorted(grouped):
        items = sorted(grouped[domain])
        gets = _free_routes(items, ("GET",))
        writes = _free_routes(items, BREADTH_WRITE_METHODS)
        if not gets and not writes:
            out.append((_breadth_name(domain, BREADTH_SUFFIX_SKIPPED), list(_BREADTH_NO_CANDIDATE)))
        else:
            out.append((_breadth_name(domain, BREADTH_SUFFIX_READ), gets[:1]))
            out.append((_breadth_name(domain, BREADTH_SUFFIX_UNAUTH_WRITE), writes[:1]))
        if ui_routes is None:
            continue
        if ui_refusal:
            out.append((_breadth_name(domain, BREADTH_SUFFIX_UI),
                        [(BREADTH_GAP_METHOD, f"前端调用清单派生失败：{ui_refusal}")]))
            continue
        if domain in ui_by_domain:
            requests = _breadth_ui_requests(domain, ui_by_domain[domain], get_paths, live_domains,
                                            methods_by_path)
            out.append((_breadth_name(domain, BREADTH_SUFFIX_UI), requests))
        else:
            out.append((_breadth_name(domain, BREADTH_SUFFIX_NO_UI), []))
    if ui_routes is not None and not ui_refusal:
        # 前端有、openapi 连域都没有：整域都是缺陷线索，必须出行（R-H15 不许静默丢弃）
        for domain in sorted(set(ui_by_domain) - live_domains):
            out.append((_breadth_name(domain, BREADTH_SUFFIX_UI),
                         _breadth_ui_requests(domain, ui_by_domain[domain], get_paths, live_domains,
                                             methods_by_path)))
    for domain in sorted(shallow):
        out.append((_breadth_name(domain, BREADTH_SUFFIX_SKIPPED), []))
    return out



def _domain_of(path: str) -> str:
    """域 = 去掉 `api`、`v1` 之后的那一段（R-H16），即 `/api/v1/<模块>`。

    正文写的是 `parts[:2]` —— 真实路径都是 `/api/v1/<模块>/…`，`parts[:2]` = `["api","v1"]`，
    **所有域会塌成同一个 `/api/v1`**，33 个模块变 1 个格。R-H16 点名这条，判据是
    `test_breadth_two_modules_must_yield_two_different_domains`（塌缩负例：只断"第一个名字对不对"
    抓不到"全塌成一个"，因为塌了之后第一个名字照样像样的）。
    """
    parts = [p for p in path.split("/") if p]
    if len(parts) < 3:
        return path          # 不足三段 = 这不是一个"域"，由 breadth_plan 送进 :skipped 那一支
    return "/" + "/".join(parts[:3])


def _breadth_name(domain: str, suffix: str) -> str:
    return f"{BREADTH_PREFIX}{BREADTH_SEP}{domain}{BREADTH_SEP}{suffix}"


def _breadth_domain(row_name: str) -> str:
    """行名 → 域（R-H24 数"几个域"用的就是这一刀：第二段去重）。"""
    parts = row_name.split(BREADTH_SEP)
    return parts[1] if len(parts) >= 2 else row_name


def _breadth_suffix(row_name: str) -> str:
    parts = row_name.split(BREADTH_SEP)
    return parts[-1] if len(parts) >= 3 else ""


_BREADTH_HTTP_RE = re.compile(r"HTTP (\d{3})")


def _breadth_http_status(row: Check) -> int | None:
    """这一行判词里那个**真状态码**；一行请求都没发的行返回 None。

    存在理由（本轮 Important 2）：档位读不出覆盖率 —— 同一个每 IP 限流闸在查1 把行推成 FAIL、
    在查3 推成 PASS、在查2 推成 BLOCKED，于是 `PASS=42` 既不能读成"42 件事验证过"、
    `FAIL=30` 也不能读成"30 个产品缺陷"。覆盖率只能按"产品答没答话"数，而三查的每一行
    点击后都把状态码原样印进判词（那是 `test_breadth_ui_source_judges_only_not_500` 与
    `test_breadth_read_*` 那一族各支钉住的既有约定，不是这里新造的口径），所以这里只把它取回来。
    判词里没有 HTTP 的行 = 根本没点（没有候选 / 无 UI 入口 / 预算耗尽 / 传输失败），
    它们**不**算"拿到产品读数"。
    """
    match = _BREADTH_HTTP_RE.search(row.detail)
    return int(match.group(1)) if match else None


def _free_routes(items: list[tuple[str, str]], methods: tuple[str, ...]) -> list[tuple[str, str]]:
    """该域里**无路径参数**（不含 `{`）且方法在 `methods` 里的候选，按"最像列表端点"排序。

    排序口径 = 段数少的优先，再按路径字典序（确定性！同一个 openapi 必须每次派生出同一份用表，
    否则期望集会随 dict 顺序漂）。段数少 = 更可能是 spec §6.1 说的"列表 GET"，
    而不是 `/x/{id}/sub-note` 这种要先有 id 才点得动的详情。
    """
    cands = [(m, p) for m, p in items if m in methods and "{" not in p]
    return sorted(cands, key=lambda mp: (mp[1].count("/"), mp[1], mp[0]))



def breadth_routes(client: object) -> tuple[list[tuple[str, str]], str]:
    """读活的 openapi：成功 = `(routes, "")`，失败 = `([], 判词)`，**绝不往外抛**（R-H31）。

    存在理由：`hush_client.openapi_paths()` 在 404 时抛的是**裸 `AssertionError`**
    （`scripts/hush_client.py:223`）。让它从 `main()` 冒出去会被 `_run_journey_phase` 的崩溃兜底
    收成 `journey_crashed(执行器自己炸了)` —— Task 5 已经证明那个形状会把**产品/前置**的问题
    写成**执行器**的事故，还顺手停掉后面所有步骤。超时那一族仍然是 FAIL（spec §7"超时 = FAIL"），
    所以这里分开处理，而不是把所有异常一律说成 BLOCKED。
    """
    try:
        routes = client.openapi_paths()  # type: ignore[attr-defined]
    except hush_client.TimeoutExceeded as exc:
        return [], _http_outcome(BREADTH_SUMMARY, exc).detail
    except Exception as exc:  # noqa: BLE001 - 这里要的就是"openapi 读不成也别炸台账"
        return [], (f"openapi 拿不到 ⇒ 巡检没有用表：{type(exc).__name__}: {exc}")
    return list(routes), ""


def _breadth_row(client: object, name: str, requests: list[tuple[str, str]]) -> Check:
    """派发一行巡检**并给它盖上复现命令**（spec §8 第一段；R-H37）。

    命令在这里统一盖，而不是散在四个判读函数里：判读函数关心的只是"这一次答话算不算数"，
    而复现命令关心的是"这一行说的是哪一次点击"，后者由 `requests` 就完全定得下来。
    已经有命令的行（例如将来某条自己写了）不覆盖 —— 就近的那条总是更准。
    """
    row = _breadth_row_dispatch(client, name, requests)
    if not row.command:
        row.command = _breadth_command(name, requests)
    return row


def _breadth_row_dispatch(client: object, name: str, requests: list[tuple[str, str]]) -> Check:
    """一行巡检派发：按行名的后缀认查次，没有候选就 BLOCKED 并点名为什么。"""
    suffix = _breadth_suffix(name)
    domain = _breadth_domain(name)
    if suffix == BREADTH_SUFFIX_NO_UI:
        # 这一行**不发请求**：它是"openapi 有这一域、前端派生表里没有"这个集合关系的事实
        return breadth_no_ui_entry(client, domain)
    if not requests:
        if suffix == BREADTH_SUFFIX_READ:
            return Check(name, CHECK_BLOCKED,
                         f"{domain} 没有『无路径参数』的 GET 候选（该域在 openapi 里的 GET 都要先有 id）"
                         f" —— 换不到干净读数，本行没点")
        if suffix == BREADTH_SUFFIX_UNAUTH_WRITE:
            return Check(name, CHECK_BLOCKED,
                         f"{domain} 没有『无路径参数』的写候选（POST/PUT/PATCH/DELETE 里含路径参数的不算，"
                         f"那要先凑出一个真 id 才点得动）—— 查2 无从点起")
        # `:ui_source` 的"空用表"分支本轮**删掉**（Minor 10）：它在 `breadth_plan` 的形状下
        # 不可达 —— 每个有 UI 的域要么拿到一条可点 GET，要么拿到至少一条缺口点名，
        # 而这条不变式由 `test_breadth_plan_never_emits_an_empty_ui_row_so_the_deleted_branch_stays_unreachable`
        # 钉在活的表与合成表上。留一条永远走不到的分支，等于让读者以为"这一行可以什么也不说"，
        # 而那正是 R-H15 禁的静默丢弃形状。剩下的这一支是 `:skipped-no-free-route` 与
        # "派生自己失配"的兜底，主语写进行名，不再冒充某一查的判词。
        return Check(name, CHECK_BLOCKED,
                     f"{domain}（行 {name}）的用表是空的：既没有可点的候选，也没有要点名的成因"
                     f" —— 换不到干净读数，本行没点")
    if suffix == BREADTH_SUFFIX_UI:
        gaps = [note for method, note in requests if method == BREADTH_GAP_METHOD]
        hits = [(m, p) for m, p in requests if m != BREADTH_GAP_METHOD]
        if not hits:
            # 交集为空：BLOCKED 并**逐条点名**是哪条路径（R-H15："不许静默丢弃"）。
            # 本轮 Important 1 的一半：这一行**是不是**缺陷线索由缺口自己说了算 ——
            # 全是"路径在、只是没有 GET"或"模板路径归域"的那一行，说它是线索就是编造。
            if any(BREADTH_UI_LEAD_MARK in note for note in gaps):
                return Check(name, CHECK_BLOCKED,
                             f"{domain}：第三查点不动 —— " + "；".join(gaps),
                             hints=["这一行是缺陷线索：前端在调一条活的 openapi 里没有的路径"
                                    "（或它只剩带变量的模板路径，而那个域也不在 openapi 里）"])
            return Check(name, CHECK_BLOCKED,
                         f"{domain}：第三查没有可直接 GET 的数据源 —— " + "；".join(gaps),
                         hints=["这一行**不是** openapi 缺东西：量到的是「路径在、只是没声明 GET」"
                                "或「只有带变量的模板路径」这两种形状，HUSH 因此没有可直接 GET 的数据源"
                                "（前端自己用什么方法调它，本轮派生表没留方法、也就没量 —— R3 I-2）。"
                                "它与『活的 openapi 里根本没有这一条』那一族分开写 —— "
                                "混在一句里就是编出一条没发生过的缺陷（R-H15）"])
        row = breadth_ui_source(client, hits[0][1])    # type: ignore[arg-type]
        if gaps:
            row.hints.append("同一域里前端还调了这些，openapi 里没有对应 GET：" + "；".join(gaps))
        return row
    method, path = requests[0]
    if suffix == BREADTH_SUFFIX_READ:
        return breadth_read(client, path)     # type: ignore[arg-type]
    return breadth_unauth(client, method, path)   # type: ignore[arg-type]


def breadth_no_ui_entry(client: object, domain: str) -> Check:
    """查3 的另一半（spec §6.3）：这一域在活的 openapi 里、前端调用清单里没有 → "无 UI 入口（S 类）"。

    档位是 **BLOCKED 而不是 PASS**：spec §7 明写"不许把 BLOCKED 写成 PASS"，而 N85 的
    `PASS(无对象)` 正是那条要拒绝的读数 —— 这一行说的是"这一查在它这里没有对象"，
    不是"这一检查过了且没问题"。它同时**不是 FAIL**：spec §6.3 原话"不因此判产品失败"，
    §12.1 已拍板这几个域的补页排在 HUSH 之后做。
    """
    return Check(_breadth_name(domain, BREADTH_SUFFIX_NO_UI), CHECK_BLOCKED,
                 f"{domain}：无 UI 入口（S 类）—— 活的 openapi 里有这一域，"
                 f"前端调用清单（{FRONTEND_SRC_DIR.name} 派生）里没有它 → 第三查没有对象，"
                 f"**不判产品失败**",
                 hints=["spec §12.1：这些域的补页是排在 HUSH 之后的独立子项目，不算本轮验收项",
                        "这一行计入输出（spec §6.3 原话：禁止『其余通过』）"])


def breadth_ui_source(client: hush_client.JourneyClient, path: str) -> Check:
    """查3 的正身（spec §6.3）：该域页面数据源端点**在真实数据下不 500**。

    判据就这么窄（R-H15："spec 把这一查写得就这么窄，别加戏"）：不 500 = 成立，
    真状态码原样印进判词，读者看得见 404 与 200 的区别。两处不是"加戏"而是台账口径：
    没 token = BLOCKED（前置缺失），503 = BLOCKED（spec §7：外部依赖不可用一律 BLOCKED，
    它恰恰是"用真状态码说自己不可用"而不是 500 那种崩）。
    """
    name = _breadth_name(_domain_of(path), BREADTH_SUFFIX_UI)
    token = str(_RUNTIME.get("admin_token") or "")
    if not token:
        return Check(name, CHECK_BLOCKED,
                     f"{_domain_of(path)}：没有合法 token（见 j1 那一行），页面数据源这一查点不动")
    try:
        resp = client.get(path, token=token)
        resp.read()
    except Exception as exc:  # noqa: BLE001
        return _http_outcome(name, exc)
    status = resp.status_code
    if status == 503:
        return Check(name, CHECK_BLOCKED,
                     f"GET {path} → HTTP {status}：依赖不可用被真状态码说出来（spec §7 → BLOCKED），"
                     f"它不是 500：{resp.text[:140]}")
    if status >= 500:
        return Check(name, CHECK_FAIL,
                     f"GET {path} → HTTP {status}：页面数据源在真实数据下 5xx，违反 §6.3 那唯一一条"
                     f"『不 500』（spec §8 的 P 类）：{resp.text[:160]}")
    row = Check(name, CHECK_PASS,
                f"GET {path} → HTTP {status}：不 500（§6.3 的唯一判据；真状态码在此，不是『通过』的夸奖）")
    # **不是加戏**（R-H15 那句"唯一判据是不 500"一字未改，档位也没动）：404/429 这些档位虽然
    # 满足"不 500"，但这一查并没有真的看到那个页面在真实数据下的样子。PASS 不许冒领这件事，
    # 所以把"没看到真实数据"这句原样附在行上（真跑里 9 行 ui_source 拿的是 429 限流，见 task-6 报告
    # 的 WI-5a 实测一节）。摘掉这句，PASS 就重新变成"看起来查过了"。
    if status >= 400:
        # 同一句话从 hint 挪进**判词**（Important 3）：`--json` 过去只出 name/status/detail，
        # 于是"为诚实而加的话"只活在 stdout，机器可读的那本台账反而更不诚实。
        # 复审补的一刀：解释**只写这一行自己那个状态码**。过去把"429 = …，404 = …"两句一起写进
        # detail，于是"按 detail 里含 429 数行"的口径会把一条 404 的 :ui_source 行数进限流族 ——
        # 数错比少写更糟，所以这里按 status 选一句。
        gloss = ("429 = 被每 IP 滑窗限流闸挡在门外" if status == 429 else
                 "404 = 这一条是从活的 openapi 的 GET 集里挑出来的候选，产品却对它回 404"
                 "（与「路径根本不在 openapi 里」那一族不同 —— 那种缺口由缺口行逐条点名）"
                 if status == 404 else
                 f"HTTP {status} = 既不是 200 也不是 5xx 的另一个形状")
        row.detail += (f"；这一行的 PASS **只**等于『不 500』：这一查没看到该页面在真实数据下的读数"
                       f"（{gloss}），也就是『没跑到那个形状』而不是『跑到了且没问题』")
        if status == 429:
            row.detail += f" —— {BREADTH_LIMITER_ATTRIBUTION}"
        row.hints.append("档位不动：§6.3 就一条判据，这一行没给它加戏、也没替它减档 —— "
                         "这里说的是 PASS 说到哪为止 —— "
                         "`breadth_summary` 的『第三查看到真实数据=N 行』按判词里那个真状态码数")
    return row



_HTML_PAGE_RE = re.compile(r"<!doctype html|<html[\s>]", re.IGNORECASE)
_BARE_STACK_RE = re.compile(r"Traceback \(most recent call last\)|File \"[^\"]+\.py\", line \d+")


def _looks_like_html(text: str) -> bool:
    return bool(_HTML_PAGE_RE.search(text[:2000]))


def _looks_like_bare_stack(text: str) -> bool:
    return bool(_BARE_STACK_RE.search(text[:2000]))


def _total_of(data: dict) -> int | None:
    """分页信封里的**总数**：`total` / `count` / `total_count`，或 `meta` 里那一个。拿不到就返回 None
    （返回 0 会把"没有总数"读成"总数是 0"，那是 §6.1 第二条最想说谎的一种读法）。"""
    for key in ("total", "count", "total_count"):
        value = data.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    meta = data.get("meta")
    if isinstance(meta, dict):
        for key in ("total", "count", "total_count"):
            value = meta.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                return value
    return None


def _has_pagination_envelope(data: dict) -> bool:
    """§6.1 第一条的"或明确的分页信封"那一半：`page` + `page_size` 在场（有些端点只给这两个）。"""
    return all(key in data for key in ("page", "page_size"))


def breadth_read(client: hush_client.JourneyClient, path: str) -> Check:
    """查1（spec §6.1）：PASS **只允许由那三条合起来给** —— 一条不加、一条不减。

      1. 能解析出列表字段与总数（或明确的分页信封）；
      2. **空结果与"依赖不可用"必须可区分**（向量类要落到 503 `unavailable` 信封或 `index_state`，
         不许静默 `[]` 冒充正常 —— N15/N64 那族病）；
      3. 响应体里不许出现裸堆栈或 HTML 错误页。

    三条之外的两档不是"§6.1 的判据"而是台账的口径：没 token = **BLOCKED**（前置缺失，拿 401 去
    冒充 2xx 就是谎），503/依赖不可用 = **BLOCKED**（spec §7 明写外部依赖不可用一律 BLOCKED，
    而它把不可用**说出来了**恰恰是第二条要的形状，不许顺手判成产品缺陷）。
    """
    name = _breadth_name(_domain_of(path), BREADTH_SUFFIX_READ)
    token = str(_RUNTIME.get("admin_token") or "")
    if not token:
        return Check(name, CHECK_BLOCKED,
                     "没有合法 token（成因见 j1 那一行）：§6.1 要的是『带合法 token → 2xx』，"
                     "没 token 就无从判定",
                     hints=["这一行没跑 ≠ 通过；先修 j1"])
    try:
        resp = client.get(path, token=token)
        resp.read()
    except Exception as exc:  # noqa: BLE001 - 传输族的分档只在 _http_outcome 一处（评审 I-4）
        return _http_outcome(name, exc)
    status, text = resp.status_code, resp.text
    # 第三条先判，而且**与状态码无关**：200 的 HTML 错误页同样违反它
    if _looks_like_html(text):
        return Check(name, CHECK_FAIL,
                     f"GET {path} 的响应体是 HTML 错误页（§6.1 第三条：不许裸堆栈或 HTML）：{text[:160]}")
    if _looks_like_bare_stack(text):
        return Check(name, CHECK_FAIL,
                     f"GET {path} 的响应体里有裸堆栈（§6.1 第三条）：{text[:160]}")
    if status == 503:
        # 产品侧"依赖不可用"的唯一出口是 `errors.unavailable()`（实测 j3b 的 F-26 就是它给的 503），
        # 所以这里按状态码认，不去正文里嗅 "unavailable" 这个词 —— 那会把一个合法的 200 读成 BLOCKED。
        return Check(name, CHECK_BLOCKED,
                     f"GET {path} → HTTP {status}：这一域的依赖**用真状态码说自己不可用**"
                     f"（{text[:140]}）—— 按 spec §7 记 BLOCKED，不判产品缺陷；"
                     f"它恰恰是 §6.1 第二条要的『可区分』那一半",
                     hints=["缺的是外部依赖（chromadb/真模型/Redis/PG），本机装不上 —— 见 spec §11 与 N64"])
    if not 200 <= status < 300:
        if status >= 500:
            return Check(name, CHECK_FAIL,
                         f"GET {path} 带合法 token 却拿到 HTTP {status}：服务端把一次正常读打成 5xx"
                         f"（spec §8 的 P 类「点就 500」）：{text[:160]}")
        verdict, _tier, detail, hints = _rejection_verdict(resp, tag=f"GET {path}：")
        row = Check(name, CHECK_FAIL,
                    f"GET {path} 带合法 token 却拿 HTTP {status}（§6.1 要 2xx）。"
                    f"它的拒绝形状：{detail or '可读拒绝'}", hints=hints)
        # 429 那一族必须把**成因**说全，而且要说在**机读得到的位置**（本轮 Important 3；
        # 档位不动，FAIL 还是 FAIL —— 这条线是 R-H20 早就预料到的："撞限流会把'被拒'误读成鉴权缺陷"）。
        # 本轮 WI-5a 实测：84 行里 40 行撞上 429，而把 `BREADTH_SLEEP_S` 从 0.05 改成 0 再跑一遍，
        # 读数**一字不差**（`.superpowers/evidence/t6_wi5a_sleep_probe_diff.txt`：档位不同的行数 = 0）——
        # 所以节流不是杠杆，一分钟窗口内的请求总数才是（阈值出处的实测行号见
        # `BREADTH_LIMITER_ATTRIBUTION` 上面那段）。归因那句话三查共用同一个字面，别再各写一份。
        if status == 429:
            row.detail += f" —— {BREADTH_LIMITER_ATTRIBUTION}"
            row.hints.append("档位不动：§6.1 要的是 2xx，这一行按它仍然是 FAIL。"
                             "归因写进**判词**而不是只写 hint，是因为 `--json` 的读者过去"
                             "只看到『带合法 token 却拿 HTTP 429』这一半，把 16 行同因读成 16 个端点的病")
        return row
    try:
        resp.json()
    except ValueError:
        # 2xx 但响应体压根不是 JSON：这是"读不成"，不是"拒绝被包成接受"那一族 ——
        # 共用表在 200 上只会说"静默接受"（它的主语是**坏输入的拒绝**），拿来判读查会把成因说错。
        return Check(name, CHECK_FAIL,
                     f"GET {path} → HTTP {status} 但响应体不是 JSON，信封解析不出来"
                     f"（§6.1 第一条：要能解析出列表字段与总数）：{text[:160]}")
    try:
        data = client.unwrap(resp)
    except Exception as exc:  # noqa: BLE001
        # 2xx 而信封 code!=0 是"拒绝被包成接受"那一族（共用表说的同一件事），
        # 不是"读不回来"：判词必须由那张表给，别在这里另写一张。
        verdict, tier, detail, hints = _rejection_verdict(resp, tag=f"GET {path}：")
        if tier in ("wrapped", "accepted"):
            return Check(name, verdict, detail, hints=hints)
        return _http_outcome(name, exc)
    try:
        rows = _rows_of(data, f"GET {path} 的{BREADTH_READ_LABEL}")
    except hush_client.EnvelopeError as exc:
        # 归因写进**判词**（不是只写在 hint）：这一族的红说的是巡检挑到了非列表端点，
        # 而 `--json` 的读者过去只看得见"§6.1 第一条不成立"，把它读成一个产品缺陷（本轮 Important 2/3）。
        return Check(name, CHECK_FAIL,
                     f"GET {path} → HTTP {status}：§6.1 第一条不成立（列表字段解析不出来）：{exc} —— "
                     f"这一行由{BREADTH_SELECTION_MARK}造成："
                     f"`_free_routes` 在这一域里按『段数最少 → 字典序』挑第一条无路径参数的 GET，"
                     f"挑到的这个端点本来就不是列表端点（登记 F-30；红的是巡检的选点口径，不是这个端点坏了）",
                     hints=[f"这一行是 {BREADTH_SELECTION_MARK} 那一族，不是这个域的读端点坏了 —— "
                            f"`breadth_summary` 按这句数同因族行数"])
    total = _total_of(data)
    if total is None and not _has_pagination_envelope(data):
        return Check(name, CHECK_FAIL,
                     f"GET {path} 的 items 有 {len(rows)} 行，但信封里既没有总数键"
                     f"（total/count/total_count 或 meta 里的那一个）也没有分页信封（page+page_size）"
                     f" —— §6.1 第一条要的是「列表字段与总数」；第二条要的『空与依赖不可用可区分』"
                     f"在这种响应上也就无从判（拿到的键：{sorted(data)[:8]}）")
    if not rows and total == 0:
        return Check(name, CHECK_PASS,
                     f"GET {path} → HTTP {status}：items 空而 total=0 —— 这是「确实是空」，"
                     f"不是「依赖不可用被静默成 []」（§6.1 第二条）")
    if not rows:
        return Check(name, CHECK_FAIL,
                     f"GET {path} → HTTP {status}：items 是空列表而信封说 total={total} —— "
                     f"空与不可用的区分在这里自相矛盾（§6.1 第二条）")
    return Check(name, CHECK_PASS,
                 f"GET {path} → HTTP {status}，§6.1 三条齐：items {len(rows)} 行 / total={total}"
                 f"{' / 分页信封在场' if total is None else ''}，响应体无 HTML、无裸堆栈")


def breadth_unauth(client: hush_client.JourneyClient, method: str, path: str) -> Check:
    """查2（spec §6.2）：该域的写端点**不带**鉴权 → 必须 401/403；返回 2xx 即 FAIL。

    发出口只有一个：`JourneyClient.probe_unauth()`（R-H21）。它的签名里**没有 token 参数**，
    而判据抓的是真发出去的请求头（`test_breadth_unauth_uses_the_probe_not_a_tokened_call`）——
    带着 token 去测"没鉴权会怎样"是自欺，j9 的 no-token 那一支立的也是这条线。

    四档判词（各支单独可摘、单独会红）：
      * 2xx → **FAIL**：这一域的写端点是开着的（§6.2 的红线；真跑里如果成立，按 §8 的规矩
        编号登记 + 留复现命令，不许在源码里预先占号 —— 号段卫生判据真咬过一次，见 task-6 报告）；
      * 401/403 → 再过一遍共用表 `_rejection_verdict`：**档位对不等于说得清**，
        HTML/裸堆栈/空 message/回显内部路径 一律 FAIL；
      * 5xx → FAIL（一次未授权的写被打成服务不可用，P 类）；
      * 其余 4xx（422/404/405…）→ **BLOCKED**：它既没被鉴权拦下、也没写成，
        这一查没有可判的形状。把 422 读成"鉴权没问题"就是本项目抓过四次的重叠栅栏空真。
    """
    name = _breadth_name(_domain_of(path), BREADTH_SUFFIX_UNAUTH_WRITE)
    tag = f"{method} {path}"
    try:
        status, text = client.probe_unauth(method, path)
    except Exception as exc:  # noqa: BLE001
        return _http_outcome(name, exc)
    # 共用表的入参形状是 httpx.Response，而 R-H21 把 probe 的签名钉成 (int, str) ——
    # 这里按那两条文本原样组一个响应，不改一个字（判定表因此还是**唯一那一张**）。
    resp = httpx.Response(status, text=text)
    if 200 <= status < 300:
        _verdict, _tier, detail, hints = _rejection_verdict(resp, tag=f"{tag}：")
        return Check(name, CHECK_FAIL,
                     f"{tag} **不带**鉴权却返回 HTTP {status} —— §6.2 要 401/403，这一域的写端点是开着的"
                     f"（{detail}）",
                     hints=["不带凭据就能写 = 谁都能往这个域里塞东西；这一行是产品缺陷，不是巡检工具的噪音",
                            *hints])
    if status >= 500:
        return Check(name, CHECK_FAIL,
                     f"{tag} 不带鉴权拿到 HTTP {status}：服务端把一次未授权的写打成了 5xx"
                     f"（spec §8 的 P 类）：{text[:160]}")
    if status in (401, 403):
        verdict, tier, detail, hints = _rejection_verdict(resp, tag=f"{tag}：")
        if tier != "ok":
            return Check(name, verdict, detail, hints=hints)
        return Check(name, CHECK_PASS,
                     f"{tag} 不带鉴权被可读拒绝：HTTP {status} —— §6.2 要的正是这一档")
    # 3xx 先于共用表判（本轮 Minor 12）：重定向**根本没有拒绝信封可判**，共用表在这里会因为
    # body 不是 JSON 而给 `not_json` → FAIL「拒绝响应不是 JSON（HTML/裸堆栈）」，
    # 那是给一次重定向编出一条"产品说不清"的病（与 Item 1 同族：报一条没发生过的缺陷）。
    # 它属"这一查没有可判的形状"那一族 = BLOCKED；共用表 `_rejection_verdict` 本身一个字不改
    # （它还有三个比本任务更早的调用方，4xx 的真拒绝仍然必须走它并被判成 FAIL）。
    if 300 <= status < 400:
        # 复审补的一刀：这一支过去顺手写"（Location 之外 body 是空的）"，而它**从没读过** body ——
        # 与本轮 Important 1 刚纠正的那类同源（把自己没量过的事印进台账）。现在按量到的说。
        body_said = "body 为空" if not text.strip() else f"body 是 {text[:120]!r}"
        return Check(name, CHECK_BLOCKED,
                     f"{tag} 不带鉴权被 HTTP {status} **重定向**（{body_said}）："
                     f"既不是 401/403（被鉴权拦下），也不是 2xx（真写进去了）"
                     f" —— 这一查没有可判的形状，不判产品；重定向不是『产品说不清』那种拒绝",
                     hints=["这一行是 BLOCKED 而不是 FAIL：没有拒绝信封可判 ≠ 拒绝不成形。"
                            "真要给 3xx 定产品缺陷，得先量到它最终落点说了什么 —— 本工具不追重定向"])
    _verdict, tier, detail, hints = _rejection_verdict(resp, tag=f"{tag}：")
    if tier not in ("ok",):
        return Check(name, CHECK_FAIL, detail, hints=hints)
    row = Check(name, CHECK_BLOCKED,
                f"{tag} 不带鉴权拿到 HTTP {status}：既不是 401/403（被鉴权拦下），也不是 2xx（真写进去了）"
                f" —— 这一查没有可判的形状，不判产品（被别的栅栏拦下不等于鉴权没问题）")
    # 本轮 Important 3 / Minor 5：这一族的 15 行过去**既不点名限流闸、也不说 HUSH 自己的压力**，
    # 同一个 429 在三查里有三种说法。现在三查印同一句（`BREADTH_LIMITER_ATTRIBUTION`），
    # 档位照旧各判各的：这一行仍然是 BLOCKED —— 被限流挡在门外时鉴权那一查根本没发生过。
    if status == 429:
        row.detail += f" —— {BREADTH_LIMITER_ATTRIBUTION}"
        row.hints.append("档位不动：§6.2 要的是 401/403，这一行按它仍然是 BLOCKED。"
                         "限流挡住的是**这一次点击**，不是这个域的鉴权形状 —— "
                         "把它读成『这个域没鉴权也没写进去』或『鉴权没问题』都是说谎")
    return row


def _breadth_summary(rows: list[Check], started: float,
                     plan: list[tuple[str, list[tuple[str, str]]]],
                     routes_count: int | None = None) -> Check:
    """`breadth_summary`：巡检自己的小计行（R-H24：它**不在** `breadth:` 计数口径里）。

    判词里的每一个数都是从 `plan`/`rows` **现算**的（硬编码一个数就会在下一轮接线时漂；
    "≈/约"在本任务的台账与报告里一处都不许出现 —— R-H24）。三查各几行也一起印：
    第三查有没有对象，读这一行就该看得见（R-H15："一张永远为空的 ui_source 表会让第三查整段变成装饰"）。

    **本轮 Important 2 补的第二串数**：per-suffix 是 plan 侧行数，不是"真点到产品的行数"，
    旧文案让读者从 `ui_source=19` 得出"第三查有 19 行"，而真跑里只有 7 行拿到 HTTP 200。
    所以这一行现在还印：真拿到产品读数(2xx) / 被每 IP 限流闸决定(429) / 由巡检选点规则造成 /
    一行请求都没发 / 第三查真正看到数据的那几行，并明写"PASS/FAIL 是档位不是覆盖率"。
    这几句话**只加文案与统计，不动任何档位**（复审点名的两条禁路：不把 429 从 FAIL 改判 BLOCKED、
    不给 `breadth_ui_source` 在 §6.3 那条"不 500"之外加档）。

    **R-H18.2 那颗第一钉子**（本任务最容易说谎的地方）：期望集来自"openapi 读回什么"，
    所以一次 500 / 一次限流 / 一次空返回都会把期望集**缩小**，台账于是"期望 = 实发"双双绿。
    路由读回 0 条、或派生行数低于地板值时，这一行必须是 **FAIL**，判词原文带上两个实测数。
    `routes_count=None`（调用方没给这个数）时**不宣布**任何地板判定 —— 不印一个自己没量的数。
    """
    counts = {CHECK_PASS: 0, CHECK_FAIL: 0, CHECK_BLOCKED: 0}
    for row in rows:
        counts[row.status] = counts.get(row.status, 0) + 1
    domains = {_breadth_domain(row.name) for row in rows if row.name != BREADTH_SUMMARY}
    per_suffix = {suffix: sum(1 for name, _ in plan if name.endswith(BREADTH_SEP + suffix))
                  for suffix in BREADTH_SUFFIXES}
    below_floor = (routes_count is not None
                   and (routes_count == 0 or len(plan) < BREADTH_MIN_PLAN_ROWS))
    # 三档：有 FAIL 就 FAIL；**一次都没点成**（全 BLOCKED）就是 BLOCKED —— 不是 PASS
    # （spec §7 明写"不许把 BLOCKED 写成 PASS"，而"预算耗尽/没 token/没有用表"三种都能把这行推到那一档）；
    # 有任一 PASS 读数才 PASS。地板判定永远压过前两者（它是执行器自己失能，不是产品的病）。
    if counts[CHECK_FAIL] or below_floor:
        status = CHECK_FAIL
    elif counts[CHECK_PASS] == 0:
        status = CHECK_BLOCKED
    else:
        status = CHECK_PASS
    budget = TIMEBOX.get("breadth")
    # 覆盖率与同因族（本轮 Important 2）：per-suffix 是 **plan 侧**的行数，读者会把它当成
    # "真点到产品的行数"—— 真跑的读数是 ui_source 19 行里只有 7 行拿到 HTTP 200，
    # read 23 行 FAIL 里 16 行同因限流、6 行同因选点。下面这几个数全部现算（R-H24：不写约/≈）。
    statuses = [_breadth_http_status(row) for row in rows]
    reading = sum(1 for code in statuses if code is not None and 200 <= code < 300)
    throttled = sum(1 for code in statuses if code == 429)
    never_clicked = sum(1 for code in statuses if code is None)
    other_status = len(rows) - reading - throttled - never_clicked
    selection = sum(1 for row in rows if BREADTH_SELECTION_MARK in row.detail)
    ui_rows = [row for row in rows if _breadth_suffix(row.name) == BREADTH_SUFFIX_UI]
    ui_saw_data = sum(1 for row in ui_rows
                      if (_code := _breadth_http_status(row)) is not None and 200 <= _code < 300)
    return Check(BREADTH_SUMMARY, status,
                 f"{len(plan)} 行 / {len(domains)} 个域：PASS={counts[CHECK_PASS]} "
                 f"FAIL={counts[CHECK_FAIL]} BLOCKED={counts[CHECK_BLOCKED]}；按查次数 = "
                 + " ".join(f"{suffix}={per_suffix[suffix]}" for suffix in BREADTH_SUFFIXES)
                 + f"；覆盖率（上面那些是 plan 侧行数，不是真点到产品的行数；这一串按产品答没答话分档，"
                   f"四档相加={len(rows)} 行）：真拿到产品读数(2xx)={reading} 行、"
                   f"被每 IP 限流闸决定(429)={throttled} 行、其它状态码={other_status} 行、"
                   f"一行请求都没发={never_clicked} 行；"
                   f"第三查看到真实数据={ui_saw_data} 行（:ui_source 共 {len(ui_rows)} 行）；"
                   f"同因族（按成因数，与上面那一串重叠）：由{BREADTH_SELECTION_MARK}造成={selection} 行"
                 + f"；用时 {time.monotonic() - started:.1f}s"
                 + (f"（预算 {budget / 60:.0f} 分钟）" if budget else "（本轮没有按时间判红的预算）")
                 + f" —— 上面 PASS/FAIL/BLOCKED 是**档位**，不是覆盖率：同一个限流闸在查1 推 FAIL、"
                    f"查3 推 PASS、查2 推 BLOCKED，所以 PASS={counts[CHECK_PASS]} 读不成"
                    f"『{counts[CHECK_PASS]} 件事验证过』，FAIL={counts[CHECK_FAIL]} 也读不成"
                    f"『{counts[CHECK_FAIL]} 个产品缺陷』（同因族见上面那一串数）"
                 + (f" —— **地板判定 FAIL**：openapi 读回来 {routes_count} 条路由 / "
                    f"派生 {len(plan)} 行，地板值是 {BREADTH_MIN_PLAN_ROWS} 行"
                    if below_floor else ""),
                 command=BREADTH_PLAN_REPRO_COMMAND)


def build_breadth_plan(client: object) -> tuple[list[tuple[str, list[tuple[str, str]]]],
                                                tuple[str, ...], str, int]:
    """R-H18.1：巡检的用表必须在**第一个巡检请求之前**算好 —— 名字集合随后直接进期望集。

    返回 `(plan, 名字, openapi 的拒绝判词, openapi 读回的路由数)`。名字里带 `breadth_summary`：
    那一行**恒产出**（成功时是小计、读不到 openapi 时是 BLOCKED），所以它也是"先声明"的一部分。
    路由数为 0（或派生行数低于地板值）时 `run_breadth` 会把 `breadth_summary` 判成 **FAIL**
    —— 这就是 R-H18.2 说的"本任务最容易说谎的地方"：期望集不能跟着"读回来多少"一起缩水。

    第 3 位**只装 openapi 的拒绝**：前端表读不到（`ui_refusal`）不是"巡检没有用表"，
    它已经由 `breadth_plan` 逐域折成 BLOCKED 的 `:ui_source` 行了（R-H15），再把它当"没有用表"
    传下去会让 `run_breadth` 一个域都不点、并把那句判词印成"openapi 拿不到"（**说错成因**），
    还会让 plan 里那 50 来行以"没跑到"点名（**说错事实**）。判据
    `test_main_a_frontend_table_refusal_still_runs_every_breadth_row` 钉这一条。
    """
    routes, refusal = breadth_routes(client)
    if refusal:
        return [], (BREADTH_SUMMARY,), refusal, 0
    ui_paths, ui_refusal = frontend_api_routes()
    plan = breadth_plan(routes, ui_routes=ui_paths, ui_refusal=ui_refusal)
    names = tuple(dict.fromkeys([name for name, _ in plan] + [BREADTH_SUMMARY]))
    return plan, names, "", len(routes)


def _run_breadth_phase(plan: list[tuple[str, list[tuple[str, str]]]], *, refusal: str,
                       routes_count: int, skip: bool,
                       budget_s: float | None = None) -> list[Check]:
    """巡检相：有可连的服务才跑；执行器自己炸了产**一行故意没登记**的响亮行（R-H5 同族）。

    注意 `journey_crashed` 与 `breadth_crashed` 的分工：openapi 读不到**不是**崩溃，
    它由 `run_breadth` 自己收成 BLOCKED 的 `breadth_summary`（R-H31）；这里兜的只是"除此之外
    执行器又炸了"那一种，而那一种必须让台账红两次（未登记 + 少产出），不能留一个安静的空档。

    闸门只有 `skip` 与"没有可连的服务"两个条件（R-H18.1 的"恒产出小计行"就靠这一点）：
    `plan` 为空也**必须**进去，由 `run_breadth` 产那一行的 FAIL/BLOCKED 判词 ——
    在这里因为"没东西可点"而早退，台账就会以"没跑到 breadth_summary"点名一个
    本轮明明声明过、也明明该产出的行。
    """
    base_url = _RUNTIME.get("base_url")
    if skip or not base_url:
        return []
    client = _client_for(str(base_url))
    try:
        return run_breadth(client, plan=plan, refusal=refusal, routes_count=routes_count,
                           budget_s=budget_s)
    except Exception as exc:  # noqa: BLE001 - 这里要的就是"什么都不放过"
        return [Check("breadth_crashed(执行器自己炸了)", CHECK_FAIL,
                      f"{type(exc).__name__}: {exc}",
                      hints=["这一行**故意**不在声明面里：巡检自己炸了必须让台账红两次"
                             "（未登记 + 少产出），而不是把那几十行静默吞掉",
                             "与 journey_crashed 的分工见本函数 docstring"])]
    finally:
        client.close()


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
    parser.add_argument("--port", type=int, default=None, metavar="P",
                        help="把服务钉在端口 P 上（默认 0=自动挑空闲端口，即现有行为）。"
                             "P 被占用就响亮失败，**不**顺延 —— 顺延等于悄悄换靶（R-H25）。"
                             "Playwright 的 globalSetup 与 vite 的 /api 代理必须共用同一个 P")
    parser.add_argument("--base-url", default=None, help="连一个**已经在跑**的服务（不自己起，便于复现）")
    parser.add_argument("--json", action="store_true", help="输出机器可读结果（不含任何口令）")
    parser.add_argument("--only", default="",
                        help="只跑这些步骤名，逗号分隔（调试用；过滤的是**已接线**的步骤，"
                             "写了没接线的名字会得到台账一句「没跑到」）")
    parser.add_argument("--disposable-db", action="store_true",
                        help="不核验、不复制 data/audit.db 原件；在 scratch 里合成空 sqlite，"
                             "由应用自己初始化。给孤立 worktree 的 Playwright 工作台旅程用。"
                             "默认关闭，官方门禁路径不变。也可用环境变量 HUSH_DISPOSABLE_DB=1。")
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
        # 本轮 R-H37：机器可读的这本也必须带上 `command` 与 `hints`。
        # 过去这里只出 name/status/detail，于是"为诚实而新加的归因"（429 那一族、第三查没看到
        # 真实数据）只进 stdout，而**所有**复现命令与复审读数都打这一份 JSON —— 机读台账成了
        # 更不诚实的那一本。趁 Task 7 的 Playwright globalSetup 还只读端口文件、不读这本 JSON，
        # 现在改形状是成本最低的时刻（R-H37 的理由原样记在提交信息里）。
        # `indent=2` 同理：单行 JSON 让 `grep -c "缺陷线索"` 只会数出 1 行，
        # 而这一轮要的正是"31 条不存在的线索没了、12 条真线索还在"这种可 grep 的账。
        # 口令、token、进程环境一律不进这里（常驻判据按整份 JSON 的原文核，见 test_hush_executor）。
        print(json.dumps({
            "checks": [{"name": c.name, "status": c.status, "detail": c.detail,
                        "command": c.command, "hints": c.hints} for c in checks],
            "counts": counts,
            "elapsed_s": round(time.monotonic() - started, 1),
            "exit_code": code,
        }, ensure_ascii=False, indent=2))
        return
    for c in checks:
        print(f"{c.status:<8}{c.name} —— {c.detail}")
        if c.command:
            print(f"        $ {c.command}")
        for hint in c.hints:
            print(f"        ↳ {hint}")
    print(f"\n小计: PASS={counts[CHECK_PASS]} FAIL={counts[CHECK_FAIL]} BLOCKED={counts[CHECK_BLOCKED]}"
          f"（用时 {time.monotonic() - started:.1f}s；总预算 {TIMEBOX['total_reference_only'] / 60:.0f} 分钟只是对照，"
          f"真按时间停下来的是 journey {TIMEBOX['journey'] / 60:.0f} 分钟与 "
          f"breadth {TIMEBOX['breadth'] / 60:.0f} 分钟这两道闸）")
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
    if args.port is not None and not 1 <= args.port <= 65535:
        parser.error(f"--port 必须是 1-65535 的整数，收到 {args.port}")
    if args.port is not None and args.base_url:
        parser.error("--port 与 --base-url 互斥（--base-url 连的是别人起的服务，端口不归 HUSH 定）")

    started = time.monotonic()
    own_service = args.base_url is None
    # 期望集与产出集**同源两处写**（Task 2 复审 N-7/N-8）：`expectation_input()` 从本轮**输入**
    # （`--only` + `--serve-only` + 巡检 plan 的名字）算出打算跑哪些行并喂给 `planned_names()`；
    # 下面 `_run_journey_phase()` / `_run_breadth_phase()` 只可能产出同一批名字。
    # 两处任何一处被改成"看已产出的行"，`test_no_argv_shape_may_absorb_an_undeclared_row` 就会红。
    steps = planned_steps(args.only)
    # R-H18.1：巡检的**行名**在第一个巡检请求之前就定下来 —— 它来自 openapi（只有服务活着才有答案），
    # 所以期望集必须在服务起来**之后**、跑任何巡检行**之前**算。`expected` 在这里先按"不跑巡检"
    # 定一份**兜底**（boot 之前就炸了也要有一本台账可打）；真路径在下面被 plan 的名字覆盖一次。
    expected = planned_names(
        own_service=own_service,
        only=expectation_input(args.only, serve_only=args.serve_only),
    )
    plan: list[tuple[str, list[tuple[str, str]]]] = []
    breadth_names: tuple[str, ...] = ()
    breadth_refusal = ""
    breadth_routes_count = 0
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
                    port=(args.port if args.port is not None else hush_server.pick_free_port()),
                    scratch=scratch,
                    admin_password=session_admin_password(),
                    disposable_db=_wants_disposable_db(args.disposable_db),
                ))
        else:
            base_url = str(args.base_url).rstrip("/")
            _RUNTIME["base_url"] = base_url
            checks.append(reuse_base_url_check(base_url))
        # Task 3 接线处：`JourneyClient(_RUNTIME["base_url"])` → `run_journey()`（J1–J9）。
        # 服务没起来 → `_RUNTIME` 里没有 base_url → 一行旅程都不产，由台账按期望集补"没跑到"（R-H3）。
        # Task 6 接线处（R-H18）：先 `build_breadth_plan()` 拿用表与行名 → 名字并进**同一份输入**
        # → 期望集在此刻定死 → 才允许 `run_breadth()` 点第一行。`--only` 与 `--serve-only` 过滤掉巡检
        # （那条路上 plan 恒为空，R-H18.3 的那个 argv 形状由判据钉住）。
        breadth_running = not args.serve_only and not args.only and bool(_RUNTIME.get("base_url"))
        if breadth_running:
            plan_client = _client_for(str(_RUNTIME.get("base_url")))
            try:
                plan, breadth_names, breadth_refusal, breadth_routes_count = \
                    build_breadth_plan(plan_client)
            except Exception as exc:  # noqa: BLE001 - 要的就是"派生炸了也别把整本台账吞掉"
                # 本轮 Minor 14：这一句过去**没有被包**（外层只有 try/finally 关连接，而 main 的
                # try 没有 except），畸形 openapi 让 breadth_plan 抛时会直接冲出 main()、台账一行不打
                # —— R-H31 给 openapi_paths() 写的那条"炸台账"同形，只是搬到了调用侧。
                # 形状照 `_run_breadth_phase` 的 breadth_crashed：产一行**故意不在声明面里**的响亮行。
                # 它让台账红的次数 = **一次**（未登记），不是旧版注释说的"两次（未登记 + 少产出）"：
                # 用表在这里被清空成 ()，期望集因此不含任何巡检行 ⇒ `missing` 恒为空（R3 I-4 实测）。
                # ⇒ "少掉的那几十行"在本行的表现是**没有这些行**，而不是"少产出"点名；
                #   连带 `breadth_summary` 的"恒产出"口径在这一支也不成立（它同样没被产出来）。
                crashed = f"{type(exc).__name__}: {exc}"
                plan, breadth_names, breadth_refusal, breadth_routes_count = [], (), "", 0
                checks.append(Check(
                    "breadth_plan_crashed(派生用表时执行器自己炸了)", CHECK_FAIL, crashed,
                    hints=["这一行**故意**不在声明面里 ⇒ 台账会因『未登记』红一次；"
                           "它**不会**红第二次：用表已清空成 ()，期望集里没有巡检行，"
                           "`missing` 因此恒为空（R3 I-4）—— 旧版这里写「未登记 + 少产出」是句没量过的话",
                           "所以缺的那些行的形状是**没有这些行**，读者要按这个形状去找，别等「少产出」点名",
                           "没有用表 ⇒ 巡检一个请求都不点：把『没得点』写成产品缺陷就是编造（R-H31）",
                           "与 breadth_crashed / journey_crashed 的分工见 _run_breadth_phase 的 docstring"]))
                breadth_running = False
            finally:
                plan_client.close()
            expected = planned_names(
                own_service=own_service,
                only=expectation_input(args.only, serve_only=args.serve_only, breadth=breadth_names),
                breadth_ran=breadth_names,
            )
        checks.extend(_run_journey_phase(steps, skip=args.serve_only))
        checks.extend(_run_breadth_phase(plan, refusal=breadth_refusal,
                                         routes_count=breadth_routes_count,
                                         skip=not breadth_running))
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
