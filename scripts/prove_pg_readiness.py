#!/usr/bin/env python
"""一条命令复现"PG 真的就绪"的全部证据（Phase 2 Task 6）.

这个脚本存在的理由是本任务的主题：**不许再用推理代替实测**。
Phase 1 全程在 SQLite 上验证，`docker-compose.prod.yml` 与 CI 里写了
`postgres:16-alpine` 却从未真跑过，于是"PG 上应该没问题"这句话在本仓一直只是推理。
第一轮真跑就抓到过一条静默失败（`alembic upgrade head` 逐条打印、exit 0、
整个 schema 被回滚，因为 `run_async_migrations()` 没 commit —— 已由 `0e45299` 修），
所以这里每一项都要**打出命令与真实结果**，任何一项 FAIL/BLOCKED 都非零退出。

覆盖范围（6A 交付骨架 + 迁移全流程 + 索引存在性 + FK 三例；6B 把 F 组从 BLOCKED 填成实测；
修复轮 1 补上 C 组的 head 断言与集合相等判据）：

    A 连得上 PG            select version()
    B 迁移全流程           upgrade head → downgrade base → upgrade head → alembic check
                           （`--allow-destructive` 才会跑，因为这三步会 drop 目标库的 schema）
    C schema 真的落库       两条：`alembic_version_at_head`（库里的 stamp 必须等于
                           `alembic heads` 的**唯一** head）与 `domain_table_set`
                           （public 下的表必须与 `Base.metadata` ∪ 迁移专属登记表**集合相等**）。
                           判据从"域表 >= 15"改成集合相等是因为 15 这个下限实测有 18 张余量，
                           "链上某张表整体失踪"照样能绿；0 张必红那条静默回滚探针保留。
    D PG 专属对象真存在     ix_knowledge_title_trgm / ix_knowledge_search_vector /
                           ix_query_stats_created + pg_trgm / unaccent 扩展
                           （"只在 PG 有意义"的清单在 SQLite 上会被静默忽略，这是最容易骗人的地方）
    E FK 三例（N54/N42）    reports.project_id 凭空值必须被拒；audit_findings 必须**没有** FK
                           且凭空值必须被接受；全库 FK 约束数必须等于 7
    F 链的并发与空洞（N46） 回滚不留洞（无残迹，不需旗标）+ 8 路并发写链
                           （要真并发提交，跟 B 组一样受 --allow-destructive 管）
    G 读写同时压同一条链     brief Step 4 的后半："再并发跑一次 /api/v1/audit-events/verify
                           与 scripts/verify_audit_chain.py"。G1 = 进程内 verify_chain()
                           （就是那个端点体调用的同一支函数）× 4 路，G2 = 真子进程跑
                           scripts/verify_audit_chain.py × 3 路，都排在 8 路并发写的同一个
                           gather 里。判据口径写在 _read_write_items 的 docstring：
                           收尾必须全链 ok / CLI exit 0；**还必须给出两份重叠性证据**
                           （非空真前缀 0<total<CONCURRENCY，且取快照/起飞时仍有 writer 没返回），
                           否则"读比写早起来"就能空过 —— 那是修复轮复审实测到的形状。
                           中途读到未提交完的前缀不算 FAIL，"看全了仍报断"或出现 exit=2 才算 FAIL。
                           同样受 --allow-destructive 管；收尾 wipe() 清掉自己写的行
                           （否则 G2 用应用真实密钥留下的 8 行会让下一次 F1 假红）。
    元判据 清单完整性       声明过的检查（DECLARED_CHECKS）必须逐条出现在输出里，
                           跑不到的显式标 BLOCKED；缺项/重复/未登记 = check_ledger_complete
                           自己判 FAIL（以前 C 组一条预期失败的读会把共享事务打成 aborted，
                           于是 D/E 两组 9 项从清单上直接消失）。

退出码（三态必须可区分，理由同 `scripts/verify_audit_chain.py` 的 R9 裁定）。
**两个脚本的口径不一样，别混着读**（修复轮 1 的账：派发里说过"2 = 连不上"，
那个 2 其实是 `verify_audit_chain.py` 的 `EXIT_CANNOT_VERIFY`。Task 6 修复轮 1 更正措辞：
本脚本的**结论态**里没有 2，但"根本没有 2 这一态"说过头了 —— `2 = 用法错误` 全族都有，
2026-10-21 实测本脚本带 `--bogus-flag` 就退 2，那是 argparse 退的，与校验结论无关）：

    本脚本 prove_pg_readiness.py：
        0 = 全部 PASS
        1 = 至少一项 FAIL（真出问题；**连不上 PG 也走这一态**，不是静默跳过）
        3 = 没有 FAIL，但有 BLOCKED（缺东西，没验成 —— 不是绿灯）
        4 = 连库地址都没给出来 / 给的不是 PG（连清单都进不去）
        （2 不是结论态；argparse 的用法错误仍退 2）

    scripts/verify_audit_chain.py：
        0 = 链连续且逐行 HMAC 对得上
        1 = 有行被改过/删过（点名断裂的 seq）
        2 = 验不了（连不上库、表不存在等，`EXIT_CANNOT_VERIFY`）
        3 = 表是空的，没有轨迹可验（`--allow-empty` 才回 0）
    两边的数字对照见 docs/OPERATIONS.md 6.2 与 8.3。

库地址只从环境变量取，**绝不写死 `data/audit.db`**：
`PROVE_PG_DATABASE_URL` 优先，其次 `DATABASE_URL`；指向 `sqlite` 一律拒绝（本脚本证明的是
PG 就绪度，在 SQLite 上"全绿"等于什么都没证明）。前缀必须是 `postgresql+asyncpg://`，
与 `app/core/config.py` 的白名单一致（写 `postgresql://` 会当场被拒，CI 已经踩过）。

    # 开发机一次性库（起 PG 的办法见 docs/OPERATIONS.md"开发机如何重现这个 PG 环境"）
    export PROVE_PG_DATABASE_URL="postgresql+asyncpg://<user>:<pw>@127.0.0.1:5433/<一次性库>"
    .venv/Scripts/python.exe -X utf8 scripts/prove_pg_readiness.py --allow-destructive

口令只从环境里读，脚本从不打印它（`_mask_url` 走 SQLAlchemy 的 hide_password）。
每一行无论 PASS 还是 FAIL 都跟着打命令/来源，读的人不需要去猜某一项是怎么来的。
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import importlib.util
import json
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import delete, func, select, text
from sqlalchemy.engine.url import make_url
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

REPO_ROOT = Path(__file__).resolve().parent.parent
EXIT_ALL_PASS = 0
EXIT_FAIL = 1
EXIT_BLOCKED = 3
EXIT_NO_TARGET = 4

# config.py 在 DEFAULT_ADMIN_PASSWORD 缺失时会"生成随机口令并写 data/.generated_admin_password"
# （N57(b)）。本脚本自己不构造 Settings，但它要拉起 alembic 子进程，子进程会构造。
# 所以给子进程塞一个占位值：本脚本从不登录，这个值不可能变成凭据，
# 而运维的真实环境变量若已存在则原样保留、绝不覆盖。
_ADMIN_PASSWORD_ENV = "DEFAULT_ADMIN_PASSWORD"
_ADMIN_PASSWORD_PLACEHOLDER = "prove-pg-readiness-placeholder-not-a-credential"
# 本脚本从修复轮 1 起会**在进程内** import 模型来算期望表集合（C 组的集合相等判据），
# 所以这句占位要在 import app 之前生效，否则 `data/.generated_admin_password` 会被改写
# （N57(b) 那条副作用）。子进程那侧沿用同一个值。
os.environ.setdefault(_ADMIN_PASSWORD_ENV, _ADMIN_PASSWORD_PLACEHOLDER)

# 域表判据：修复轮 1 把"下限 15 张"换成**集合相等**（评审 Important #3）。
# 原来的 `MIN_DOMAIN_TABLES = 15` 是 brief Step 2 的判据，但实测 head 上是 18 张
# （17 张受管模型表 + 迁移专属的 query_stats，查询已排除 alembic_version），
# 15 这个下限的余量意味着"链上某张表整体失踪"照样能绿。
# 现在期望集合取自 `Base.metadata` ∪ `alembic/migration_only.py` 的登记表（type_ == "table"），
# 少一张、多一张都 FAIL；静默回滚探针（0 张必红）作为独立一项保留。
_EXPECTED_TABLES_QUERY = "select table_name from information_schema.tables where table_schema='public'"


def _expected_domain_tables() -> tuple[set[str] | None, str]:
    """期望表集合 = 受管模型 ∪ 迁移专属登记表；取不到模型时返回 (None, 原因)。

    取不到就 BLOCKED 并写明缺什么，**绝不退回一个写死的数字**：写死的下限正是本条
    判据要消灭的形状（"余量够大就不会红"）。
    """
    try:
        import app.infrastructure.audit_models  # noqa: F401  (audit_events / audit_findings / audit_seq_counter)
        import app.infrastructure.bid_models  # noqa: F401  (bid_review_artifacts)
        import app.infrastructure.models  # noqa: F401  (users / projects / reports / …)
        import app.models.feedback  # noqa: F401  (feedbacks)
        import app.models.survey  # noqa: F401  (nps_surveys)
        from app.infrastructure.database import Base
    except Exception as exc:  # noqa: BLE001 - 取不到期望集合必须点名，不能悄悄按旧下限放行
        return None, f"import 模型失败：{type(exc).__name__}: {str(exc).splitlines()[0][:160]}"
    try:
        # 登记表按**文件位置**加载（与 alembic 自己加载 env.py 的做法一致）：
        # 直接 `import alembic.migration_only` 会撞上 site-packages 里的 alembic 库，
        # 而仓库的 alembic/ 是个没有 __init__.py 的命名空间目录，两种解析结果都不确定。
        spec = importlib.util.spec_from_file_location(
            "_registry_for_readiness", REPO_ROOT / "alembic" / "migration_only.py"
        )
        if spec is None or spec.loader is None:
            raise ImportError(f"读不出 {REPO_ROOT / 'alembic' / 'migration_only.py'} 的 module spec")
        registry = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(registry)
    except Exception as exc:  # noqa: BLE001 - 同上：拿不到登记表就是拿不到期望集合，必须点名
        return None, f"import 迁移专属登记表失败：{type(exc).__name__}: {str(exc).splitlines()[0][:160]}"

    names = set(Base.metadata.tables)
    for (type_, name), _parent in registry.MIGRATION_ONLY_OBJECTS.items():
        if type_ == "table":
            names.add(name)
    if not names:
        return None, "Base.metadata 里一张表都没有 —— 模型导入被架空了，期望集合不成立"
    return names, (
        f"Base.metadata {len(Base.metadata.tables)} 张 + 登记表里的迁移专属表 "
        f"{sorted(n for (t, n), _ in registry.MIGRATION_ONLY_OBJECTS.items() if t == 'table')}"
    )


# 实测的 FK 约束数（pg_constraint contype='f'，且限 namespace='public'），
# 与模型里 7 处 ForeignKey 声明一一对应。
EXPECTED_FK_CONSTRAINTS = 7
# "只在 PG 有意义"的对象清单：SQLite 侧要么被方言忽略、要么根本不存在。
REQUIRED_PG_INDEXES = (
    "ix_knowledge_title_trgm",
    "ix_knowledge_search_vector",
    "ix_query_stats_created",
)
REQUIRED_PG_EXTENSIONS = ("pg_trgm", "unaccent")

# ── 清单完整性（整枝/复审点名的"能空过"那一族的最后一处）──
# 本脚本的结论只有在"每一项都出现在清单上"时才可读。C 组那条**预期失败**的读
# （读不出 alembic_version 就是它的结论之一）过去打在同一连接的事务上：一次失败之后
# PG 侧那条事务变成 aborted，D 组 5 条 + E 组 4 条既不是 PASS 也不是 FAIL/BLOCKED ——
# 直接从账上消失（本机实测：小计从 20 掉到 13，而 `pg_reachable` 反而出现两次）。
# "项数变少"必须是脚本自己的 FAIL，所以这里**先把声明过的检查名全部铺开**，
# 跑不到的显式标 BLOCKED，再用 check_ledger_complete 逐条核对。
# 名字必须与代码里 Check(...) 的字面值一一对应；改了代码忘了改这里，
# 自检会因为"未登记 / 项数不等"当场红 —— 这正是这条判据要的形状。
LEDGER_CHECK_NAME = "check_ledger_complete(项数不许变少)"
DECLARED_CHECKS: tuple[str, ...] = (
    # A 连得上 PG
    "pg_reachable",
    # B 迁移全流程（非破坏性运行时是 BLOCKED，但名字必须在清单上）
    "alembic_upgrade_head#1",
    "alembic_downgrade_base",
    "alembic_upgrade_head#2",
    "alembic_check(N72)",
    # C schema 真的落库
    "alembic_version_at_head",
    "domain_table_set",
    "silent_rollback_probe",
    # D PG 专属对象真存在
    *(f"pg_index:{idx}" for idx in REQUIRED_PG_INDEXES),
    *(f"pg_extension:{ext}" for ext in REQUIRED_PG_EXTENSIONS),
    # E FK 三例（N54/N42）
    "fk_constraint_count",
    "fk:audit_findings_has_no_constraint(N42)",
    "fk:reports_rejects_bogus_project_id",
    "fk:audit_findings_accepts_bogus_project_id",
    # F 链的并发与空洞（N46）
    "chain_rollback_leaves_no_seq_gap(N46)",
    "chain_concurrent_writes_verify_ok",
    # G 读写同时压同一条链（N46）
    "chain_concurrent_reads_during_writes(N46)",
    "chain_cli_verifier_during_writes(N46)",
    # 元判据自身
    LEDGER_CHECK_NAME,
)


def _cli_reported_total(proc: subprocess.CompletedProcess[str]) -> int | None:
    """从 `scripts/verify_audit_chain.py --json` 的输出里取**它自己报的** total。

    G2 要的重叠性证据必须来自读路径本身（CLI 看到的行数），而不是"CLI 的进程生命周期
    正好和写窗口重叠"这种弱说法。取不到就返回 None —— 判据把"一份半途快照都没有"
    判成 FAIL，绝不因为解析不出来就放行。
    """
    for line in reversed((proc.stdout or "").splitlines()):
        stripped = line.strip()
        if not stripped.startswith("{"):
            continue
        try:
            payload = json.loads(stripped)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict) and isinstance(payload.get("total"), int):
            return int(payload["total"])
    return None


def _assemble_ledger(checks: list[Check]) -> tuple[list[Check], list[str], list[str], list[str]]:
    """把声明过的检查铺开成完整清单，并返回 (清单, 没跑到的, 重复的, 未登记的)。

    没跑到的项**显式补一条 BLOCKED**（不是把它悄悄抹掉），重复与未登记的名字保留在
    输出里 —— 信息一条不许藏，代价只是清单上多几行。判红交给 `check_ledger_complete`。
    """
    first: dict[str, Check] = {}
    repeated: list[Check] = []
    for item in checks:
        if item.name in first:
            repeated.append(item)
        else:
            first[item.name] = item
    missing = [n for n in DECLARED_CHECKS if n != LEDGER_CHECK_NAME and n not in first]
    extra = [n for n in first if n not in DECLARED_CHECKS]
    for name in missing:
        first[name] = Check(
            name,
            "BLOCKED",
            "本轮没跑到：所在检查组在它之前就被打断（以前这种项会**直接从清单上消失**，"
            "小计跟着变少 —— 那正是本脚本要消灭的形状）。现在显式铺成 BLOCKED，"
            f"真因见同组 FAIL 项与 {LEDGER_CHECK_NAME}。",
            "（未执行）",
        )
    ordered = [first[n] for n in DECLARED_CHECKS if n != LEDGER_CHECK_NAME and n in first]
    return ordered + [first[n] for n in extra] + repeated, missing, sorted(
        {c.name for c in repeated}
    ), extra


# F2 的并发度：与 tests/test_chain_concurrency.py 的 CONCURRENCY 同一个数字，
# 两侧测的必须是同一件事，否则"脚本 PASS"与"用例 PASS"会各说各话。
CONCURRENCY = 8
# G 组的读并发度：4 路进程内 verify_chain + 3 路 CLI 子进程。
# 数字小是有理由的：每一路 CLI 是一个独立 python 进程（构造 Settings + 全表重算），
# 8 路会把这一项的运行时间推到分钟级，而它要测的是"读写同时打同一条链会不会互锁/误报"，
# 4+3 路已经足以让读落在写的提交窗口里（实测中途确有读到前缀的快照）。
READERS = 4
CLI_READERS = 3
# G 组的两个时间常数。写事务在提交前握这么久，是为了把"写开着锁、读正在重算"的窗口
# 拉开到可观测的尺度（8 路写被链上的串行化钉成近似串行，≈ 8 × 0.35s ≈ 2.8s 的写窗口）；
# 读侧每 50ms 采一次快照，一个窗口能采到几十次，"中途确实读到了不完整前缀"才是有数字
# 的结论而不是运气。
# 调大 WRITE_HOLD_SECONDS 会让这一项更慢但更稳；**调小（或调成 0）现在会让 G1/G2 直接
# FAIL** —— 修复轮复审的账：以前调成 0.0 照样 PASS，因为判据把"写还没开始时的空表快照"
# 也算成前缀，那条检查于是只需要"读比写早起来"就能空过，与它 docstring 里的承诺相反。
WRITE_HOLD_SECONDS = 0.35
READ_POLL_SECONDS = 0.05
# G2 的写窗口要比 G1 长：那一侧的读路径是一个**独立 python 进程**
# （解释器启动 + import app + 构造 Settings + 全表重算），几百毫秒的窗口里它连库都没连上，
# "读写同时打在同一条链上"就退化成"写完再读"。1.0s × 8 路 ≈ 8s 窗口，实测足以让 CLI
# 在半途取到快照（判据要看的就是它自己报出来的 total）。
G2_WRITE_HOLD_SECONDS: float = 1.0


@dataclass
class Check:
    """一项证据。`status` 三态：PASS / FAIL / BLOCKED，绝不允许 skip 被读成通过。"""

    name: str
    status: str = "BLOCKED"
    detail: str = ""
    command: str = ""
    hints: list[str] = field(default_factory=list)


def _mask_url(url: str) -> str:
    """库地址可以打印，里面的口令不行。"""
    try:
        return make_url(url).render_as_string(hide_password=True)
    except Exception as exc:  # noqa: BLE001 - 拼不出合法 URL 时宁可整个不打，也不能漏口令
        print(f"（库地址无法安全展示，已整体省略: {type(exc).__name__}）", file=sys.stderr)
        return "<redacted>"


def _resolve_url(args: argparse.Namespace) -> tuple[str | None, str]:
    """返回 (url, 说明)。取不到或不是 PG 时 url 为 None，由调用方直接退出。"""
    for env_name in ("PROVE_PG_DATABASE_URL", "DATABASE_URL"):
        value = os.environ.get(env_name, "").strip()
        if value:
            return value, f"取自环境变量 {env_name}"
    return None, (
        "缺 PROVE_PG_DATABASE_URL（或 DATABASE_URL）。本脚本刻意没有默认值，"
        "更不会退回到 data/audit.db —— 那是一条会让人把开发库当验证件的路。"
    )


def _run_alembic(url: str, *argv: str) -> subprocess.CompletedProcess[str]:
    """在子进程里跑 alembic，并把目标库显式钉成 url（绝不落到 .env 里的开发库）。"""
    env = dict(os.environ)
    env["DATABASE_URL"] = url
    if not env.get(_ADMIN_PASSWORD_ENV, "").strip():
        env[_ADMIN_PASSWORD_ENV] = _ADMIN_PASSWORD_PLACEHOLDER
    cmd = [sys.executable, "-X", "utf8", "-m", "alembic", *argv]
    proc = subprocess.run(  # noqa: S603 - 命令是自己拼的，没有外部输入
        cmd,
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=600,
    )
    return proc


def _tail(proc: subprocess.CompletedProcess[str], limit: int = 3) -> str:
    lines = [ln.strip() for ln in (proc.stdout + "\n" + proc.stderr).splitlines() if ln.strip()]
    return " | ".join(lines[-limit:]) if lines else "(无输出)"


def _alembic_heads(url: str) -> tuple[list[str], str]:
    """跑 `alembic heads` 取仓库的唯一 head（C1 的判据用）。

    `heads` 不连库（只看 versions/ 目录），但 `_run_alembic` 一律显式钉 DATABASE_URL，
    省得子进程退回 `.env` 的开发库 —— 那个动作正是 N71 的机制。
    返回 (head 列表, 给人看的命令回显)；跑不动时列表为空，由调用方判 FAIL。
    """
    cmd = f"DATABASE_URL={_mask_url(url)} python -m alembic heads"
    try:
        proc = _run_alembic(url, "heads")
    except Exception as exc:  # noqa: BLE001 - 子进程起不来要把异常交给判据，不能吞
        return [], f"{cmd} :: 起不动 {type(exc).__name__}: {str(exc)[:120]}"
    if proc.returncode != 0:
        return [], f"{cmd} :: exit={proc.returncode} {_tail(proc, 1)}"
    heads = [line.split()[0] for line in proc.stdout.splitlines() if "(head)" in line]
    return heads, cmd


async def _alembic_item(url: str, argv: list[str], label: str) -> Check:
    cmd_repr = f"DATABASE_URL={_mask_url(url)} python -m alembic {' '.join(argv)}"
    try:
        proc = _run_alembic(url, *argv)
    except Exception as exc:  # noqa: BLE001 - 子进程起不来必须点名，不能吞
        return Check(label, "FAIL", f"{type(exc).__name__}: {str(exc)[:200]}", cmd_repr)
    if proc.returncode != 0:
        return Check(label, "FAIL", f"exit={proc.returncode} :: {_tail(proc)}", cmd_repr)
    return Check(label, "PASS", f"exit=0 :: {_tail(proc, 1)}", cmd_repr)


async def _sql_items(url: str) -> tuple[list[Check], dict[str, object]]:
    """连上 PG 后的存在性检查 + FK 三例。返回 (清单, 观测值)。"""
    checks: list[Check] = []
    obs: dict[str, object] = {}
    engine = create_async_engine(url, pool_pre_ping=True)
    try:
        async with engine.connect() as conn:
            version = (await conn.execute(text("select version()"))).scalar()
            checks.append(Check("pg_reachable", "PASS", str(version)[:70], "select version()"))
            obs["version"] = str(version)

            tables = (
                await conn.execute(
                    text(
                        "select table_name from information_schema.tables "
                        "where table_schema = 'public' and table_name <> 'alembic_version'"
                    )
                )
            ).scalars().all()
            n_tables = len(tables)

            # ── C1: 库里的 stamp 必须等于 `alembic heads`（docstring 早就承诺的那条）──
            # 这条读**必须单开一条连接**：它按设计就是会失败的（表不存在时"读不出 stamp"
            # 正是这一项的结论之一），而 PG 里一次失败会把那条事务打成
            # `current transaction is aborted`，后面同连接的查询全部报错 ——
            # 实测后果就是 D/E 两组 9 项从清单上消失（复审 Important #2）。
            heads, heads_cmd = _alembic_heads(url)
            stamped: list[str] | None
            stamp_error = ""
            try:
                async with engine.connect() as stamp_conn:
                    stamped = list(
                        (
                            await stamp_conn.execute(text("select version_num from alembic_version"))
                        )
                        .scalars()
                        .all()
                    )
            except Exception as exc:  # noqa: BLE001 - "读不出 alembic_version"本身就是这一项要报的结论
                stamped = None
                stamp_error = f"{type(exc).__name__}: {str(exc).splitlines()[0][:140]}"
            stamp_cmd = "select version_num from alembic_version"
            if not heads:
                checks.append(
                    Check(
                        "alembic_version_at_head",
                        "FAIL",
                        f"`alembic heads` 跑不出 head —— 无法判定 stamp。输出：{heads_cmd}",
                        heads_cmd,
                        hints=["跑不动通常是 alembic.ini/env.py 或模型导入坏了；先看那条命令的真实输出。"],
                    )
                )
            elif len(heads) != 1:
                checks.append(
                    Check(
                        "alembic_version_at_head",
                        "FAIL",
                        f"`alembic heads` 给出 {len(heads)} 个 head：{heads} —— 分叉仓库里"
                        "'等于 head'没有唯一含义，先解分叉再来判 PASS。",
                        f"{heads_cmd} | {stamp_cmd}",
                    )
                )
            elif stamped is None:
                checks.append(
                    Check(
                        "alembic_version_at_head",
                        "FAIL",
                        f"库里读不出 alembic_version（{stamp_error}）—— 这张库没被迁移管过"
                        "（create_all 出来的形状也算），链上取证只能算模型形状。",
                        f"{heads_cmd} | {stamp_cmd}",
                        hints=["把目标库升到 head：DATABASE_URL=… python -m alembic upgrade head"
                              "（一次性库才许这么干）"],
                    )
                )
            elif len(stamped) != 1 or stamped[0] != heads[0]:
                checks.append(
                    Check(
                        "alembic_version_at_head",
                        "FAIL",
                        f"库里 stamp = {stamped}，而 `alembic heads` = {heads[0]} —— 不在 head 上"
                        f"（落后或 stamp 漂了都算）。head = {heads[0]} 时才是判据要的形状。",
                        f"{heads_cmd} | {stamp_cmd}",
                        hints=["DATABASE_URL=… python -m alembic upgrade head（一次性库）"],
                    )
                )
            else:
                checks.append(
                    Check(
                        "alembic_version_at_head",
                        "PASS",
                        f"alembic_version 只有一行且等于唯一 head：{heads[0]}",
                        f"{heads_cmd} | {stamp_cmd}",
                    )
                )

            # ── C2: public 下的表必须与"模型 ∪ 迁移专属登记表"**集合相等** ──
            # （修复轮 1 前这里是 `>= 15 张`，实测 18 张：余量意味着"某张表整体失踪"照样绿。）
            expected, basis = _expected_domain_tables()
            actual = set(tables)
            if expected is None:
                checks.append(
                    Check(
                        "domain_table_set",
                        "BLOCKED",
                        f"取不到期望表集合：{basis}（所以既不能说相等也不能说失踪）",
                        _EXPECTED_TABLES_QUERY,
                        hints=["缺一个可 import 的仓库根（editable install 的 .pth）"
                              "或 alembic/migration_only.py 读不出来。"],
                    )
                )
            else:
                missing = sorted(expected - actual)
                extra = sorted(actual - expected)
                set_ok = not missing and not extra
                checks.append(
                    Check(
                        "domain_table_set",
                        "PASS" if set_ok else "FAIL",
                        (
                            f"public 下 {len(actual)} 张与期望集合相等（期望 {len(expected)} 张："
                            f"{basis}；已排除 alembic_version）"
                            if set_ok
                            else f"库里有 {len(actual)} 张，期望 {len(expected)} 张："
                            f"失踪 {missing or '无'}；多出来 {extra or '无'}"
                        ),
                        _EXPECTED_TABLES_QUERY,
                        hints=[]
                        if set_ok
                        else [
                            "失踪 = 迁移没跑全或被静默回滚（对照 B 组四条与 alembic_version_at_head）；"
                            "多出来 = 有人手工建表或登记表/模型改了就同步这两处判据，别改数字。"
                        ],
                    )
                )
            obs["domain_tables"] = len(actual)
            # 这条探针以前**只在 0 张时才出现在清单上** —— 健康库上它凭空少一项，
            # 与本轮要消灭的"项数变少"同族，现在常驻清单（0 张才是它的靶子）。
            checks.append(
                Check(
                    "silent_rollback_probe",
                    "PASS" if n_tables > 0 else "FAIL",
                    (
                        f"public 下 {n_tables} 张域表，不是"
                        "「alembic 命令 exit 0 而库里一张表都没有」那个形状（0 张才是本探针的靶子）。"
                        if n_tables > 0
                        else "域表 0 张而 alembic 命令 exit 0 —— 这正是 `run_async_migrations()` 不 commit "
                        "时 PG 上的表现（0e45299 修掉的静默失败）。检查 env.py 是否又丢了 commit。"
                    ),
                    "同 domain_table_set",
                )
            )

            # ── D: PG 专属对象与扩展 ──
            index_rows = (
                await conn.execute(text("select indexname from pg_indexes where schemaname='public'"))
            ).scalars().all()
            index_set = set(index_rows)
            for idx in REQUIRED_PG_INDEXES:
                checks.append(
                    Check(
                        f"pg_index:{idx}",
                        "PASS" if idx in index_set else "FAIL",
                        "在 pg_indexes 里" if idx in index_set else "pg_indexes 里没有这个索引",
                        "select indexname from pg_indexes",
                    )
                )
            ext_rows = (await conn.execute(text("select extname from pg_extension"))).scalars().all()
            for ext in REQUIRED_PG_EXTENSIONS:
                checks.append(
                    Check(
                        f"pg_extension:{ext}",
                        "PASS" if ext in ext_rows else "FAIL",
                        f"pg_extension = {sorted(ext_rows)}",
                        "select extname from pg_extension",
                    )
                )

            # ── E: FK 三例（N54 / N42）──
            # 两处 pg_constraint 查询都过 namespace='public'（修复轮 1 的账：同函数其它查询
            # 都限了 schema，这一条没限 —— 换个 schema 里多出外键就会假红/假绿）。
            fk_rows = (
                await conn.execute(
                    text(
                        "select c.conrelid::regclass::text, c.conname from pg_constraint c "
                        "join pg_namespace n on n.oid = c.connamespace "
                        "where c.contype='f' and n.nspname='public' order by 1, 2"
                    )
                )
            ).all()
            obs["fk_constraints"] = len(fk_rows)
            checks.append(
                Check(
                    "fk_constraint_count",
                    "PASS" if len(fk_rows) == EXPECTED_FK_CONSTRAINTS else "FAIL",
                    f"public 下 FK 约束 {len(fk_rows)} 条（期望 {EXPECTED_FK_CONSTRAINTS}）："
                    f"{', '.join(f'{t}.{n}' for t, n in fk_rows[:3])} …",
                    "select c.conname from pg_constraint c join pg_namespace n "
                    "on n.oid=c.connamespace where c.contype='f' and n.nspname='public'",
                )
            )
            # 这一条以前用 `c.conrelid='public.audit_findings'::regclass`：在**没被迁移管过的库**
            # 上那个 cast 自己就抛 `relation "public.audit_findings" does not exist`，
            # 于是把 E 组后面三条判据一起带走（清单完整性自检实测抓到了它，但那三条本来该跑）。
            # 改成 join pg_class 按名字取，缺表时计数为 0，不再制造第二个失败源。
            # 但"计数为 0"于是又成了**第二种空过**：表根本不存在的库照样 PASS（收口轮复审实测）。
            # 所以先问一次表在不在：不在就是 BLOCKED（缺什么写清楚），绝不报成"这一列不受保护，符合预期"。
            findings_exists = (
                await conn.execute(
                    text("select to_regclass('public.audit_findings')")
                )
            ).scalar()
            findings_fk = (
                await conn.execute(
                    text(
                        "select count(*) from pg_constraint c "
                        "join pg_namespace n on n.oid = c.connamespace "
                        "join pg_class t on t.oid = c.conrelid "
                        "where c.contype='f' and n.nspname='public' and t.relname='audit_findings'"
                    )
                )
            ).scalar()
            checks.append(
                Check(
                    "fk:audit_findings_has_no_constraint(N42)",
                    (
                        "PASS"
                        if findings_exists is not None and findings_fk == 0
                        else ("FAIL" if findings_exists is not None and findings_fk else "BLOCKED")
                    ),
                    (
                        "audit_findings 上 0 条 FK —— 这一列不受数据库保护（N42 的复用列，"
                        "拆分前就这样）"
                        if findings_exists is not None and findings_fk == 0
                        else (
                            f"audit_findings 上出现 {findings_fk} 条 FK：N42 已改？请同步 KNOWN_GAPS"
                            if findings_exists is not None
                            else "public.audit_findings 不存在：这是一张没被迁移管过的空库，"
                            "FK 计数为 0 说明不了任何事。缺什么：先跑 B 组的 `alembic upgrade head`"
                            "（或加 --allow-destructive 让本脚本自己跑）。"
                        )
                    ),
                    "select count(*) from pg_constraint c join pg_namespace n on n.oid=c.connamespace "
                    "join pg_class t on t.oid=c.conrelid "
                    "where c.contype='f' and n.nspname='public' and t.relname='audit_findings'",
                )
            )


            async def dangling_insert(table: str, columns: dict[str, object]) -> tuple[str, str]:
                """在事务里插一条凭空 project_id，返回 (结果, 异常摘要)。永远 rollback。"""
                keys = ", ".join(columns)
                binds = {f"v_{k}": v for k, v in columns.items()}
                stmt = text(f"insert into {table} ({keys}) values ({', '.join(f':v_{k}' for k in columns)})")  # noqa: E501
                try:
                    await conn.execute(stmt, binds)
                except Exception as exc:  # noqa: BLE001 - 这一项的主角就是异常类与消息
                    await conn.rollback()
                    return "rejected", f"{type(exc).__module__}.{type(exc).__name__}: {str(exc).splitlines()[0][:200]}"
                await conn.rollback()
                return "accepted", ""

            # ①凭空 reports.project_id：PG 必须拒
            outcome, detail = await dangling_insert(
                "reports",
                {
                    "id": "prove-fk-reports-row",
                    "project_id": "no-such-project-prove-pg-readiness",
                    "title": "凭空句柄",
                    "summary": "",
                    "risk_level": "low",
                    "format": "markdown",
                    "content": "",
                    "byte_size": 0,
                    "issues_count": 0,
                    "high_severity_count": 0,
                    "medium_severity_count": 0,
                    "total_amount": 0.0,
                    "status": "draft",
                    "version": 1,
                    "created_at": dt.datetime(2026, 1, 1, 0, 0, 0),
                    "updated_at": dt.datetime(2026, 1, 1, 0, 0, 0),
                },
            )
            checks.append(
                Check(
                    "fk:reports_rejects_bogus_project_id",
                    "PASS" if outcome == "rejected" and "ForeignKeyViolation" in detail else "FAIL",
                    detail or "被接受了 —— PG 竟然没拒，说明约束或本次目标库不对",
                    "insert into reports(project_id='no-such-project-…') within rolled-back tx",
                )
            )
            # ②凭空 audit_findings.project_id：今天必须被接受（这一列没有 FK）
            outcome2, detail2 = await dangling_insert(
                "audit_findings",
                {
                    "id": "prove-fk-findings-row",
                    "project_id": "no-such-project-prove-pg-readiness",
                    "module": "prove",
                    "kind": "issue",
                    "title": "凭空句柄",
                    "severity": "low",
                    "detail_json": "{}",
                    "source": "unknown",
                    "llm_provider": "none",
                    "reviewed": False,
                    "created_at": dt.datetime(2026, 1, 1, 0, 0, 0),
                },
            )
            checks.append(
                Check(
                    "fk:audit_findings_accepts_bogus_project_id",
                    "PASS" if outcome2 == "accepted" else "FAIL",
                    (
                        "PG 也接受了（该列无 FK 保护）—— 记录为 N42/N54，不写成通过与否的夸奖"
                        if outcome2 == "accepted"
                        else "被拒：这条插入直接被拒 —— 若异常是 `relation ... does not exist`，"
                        "真因是这张库没被迁移管过（对照 C 组），不是这一列有了 FK；"
                        "只有 ForeignKeyViolation 才是『N42 已改』的信号，异常原文如下：" + detail2
                    ),
                    "insert into audit_findings(project_id='no-such-project-…') within rolled-back tx",
                )
            )
    except Exception as exc:  # noqa: BLE001 - 连不上/查不了必须点名并 FAIL，绝不静默跳过
        checks.append(
            Check(
                "pg_reachable",
                "FAIL",
                f"{type(exc).__module__}.{type(exc).__name__}: {str(exc).splitlines()[0][:220]}",
                f"connect({_mask_url(url)})",
                hints=[
                    "一个能连上的 PostgreSQL。开发机按 docs/OPERATIONS.md 的"
                    " initdb/pg_ctl/createdb 三步起实例（端口 5433，只听 127.0.0.1）。",
                    "口令只从环境读；不要把它写进命令行、报告或仓库。",
                ],
            )
        )
    finally:
        await engine.dispose()
    return checks, obs


async def _chain_items(url: str, *, allow_destructive: bool) -> list[Check]:
    """F 组：链号回滚不留洞（N46）与 8 路并发写链 —— Task 6B 交付的判据本体。

    6A 的骨架在这里只放了两条 BLOCKED，因为那时"回滚吃掉号"在 PG 上是实测到的坏行为
    （一次性库上 `[a1, a2, (a3 真回滚), a4]` → `seqs=[1,2,4]` +
    `verify_chain ok=False / reason=seq_gap`，而且写第 4 行时 `prev_hash` 已按"读不到前驱"
    记成空串提交）。现在号由 `audit_seq_counter` 在同一事务里发，两条都必须真跑真判，
    **不许改成 skip 蒙过去**（三态里 skip 与 PASS 只差一个词，后果差一整条证据链）。

    F1 刻意做成**不留残迹**的：整支四步脚本跑在一个外层事务里，第三条用 SAVEPOINT 回滚，
    收尾把外层事务整个回滚 —— 于是它不需要 `--allow-destructive` 也能给出真 PASS/FAIL，
    而库里一行探针都不留（用小计数字验证并把数字打出来）。
    F2 必须让 8 个事务**真并发地提交**才能测到串行化，做不到无残迹，所以它跟着 B 组
    一起受 `--allow-destructive` 管；没给旗标就是 BLOCKED + 缺什么。
    """
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.infrastructure.audit_models import AuditEvent
    from app.services.chain_audit import ChainAuditLogger, verify_chain

    probe_secret = "prove-pg-readiness-chain-probe-secret-0123456789"
    checks: list[Check] = []
    engine = create_async_engine(url, pool_pre_ping=True, pool_size=CONCURRENCY + 2, max_overflow=0)
    try:
        async with engine.connect() as conn:
            present = (
                await conn.execute(
                    text(
                        "select count(*) from information_schema.tables where table_schema='public' "
                        "and table_name in ('audit_events', 'audit_seq_counter')"
                    )
                )
            ).scalar()
        if int(present or 0) < 2:
            detail = (
                "目标库上 audit_events / audit_seq_counter 不齐（查到 "
                f"{present} 张）—— 链号分配器需要迁移 2026_10_20_audit_seq_allocation"
            )
            for label in (
                "chain_rollback_leaves_no_seq_gap(N46)",
                "chain_concurrent_writes_verify_ok",
            ):
                checks.append(
                    Check(
                        label,
                        "BLOCKED",
                        detail,
                        "DATABASE_URL=… python -m alembic upgrade head",
                        hints=["把目标库升到 head（含 6B 那条迁移）再跑本脚本。"],
                    )
                )
            return checks

        maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        log = ChainAuditLogger(secret=probe_secret)

        # ── F1：写两条 → 第三条 SAVEPOINT 真回滚 → 第四条落库，号必须没被吃掉 ──
        async with maker() as outer:
            tx = await outer.begin()
            count_before = int((await outer.scalar(select(func.count()).select_from(AuditEvent))) or 0)
            base = int((await outer.scalar(select(func.max(AuditEvent.seq)))) or 0)
            await log.log(outer, action="n46_a1", username="probe")
            await log.log(outer, action="n46_a2", username="probe")
            nested = await outer.begin_nested()
            await log.log(outer, action="n46_a3-rolled-back", username="probe")
            await nested.rollback()
            await log.log(outer, action="n46_a4", username="probe")
            new_seqs = list(
                await outer.scalars(
                    select(AuditEvent.seq)
                    .where(AuditEvent.seq > base)
                    .order_by(AuditEvent.seq.asc())
                )
            )
            report = await verify_chain(outer, secret=probe_secret)
            await tx.rollback()

        async with maker() as residue:
            count_after = int((await residue.scalar(select(func.count()).select_from(AuditEvent))) or 0)

        expected = [base + 1, base + 2, base + 3]
        f1_ok = new_seqs == expected and report.ok and count_after == count_before
        checks.append(
            Check(
                "chain_rollback_leaves_no_seq_gap(N46)",
                "PASS" if f1_ok else "FAIL",
                (
                    f"外层 base={base}，第三条真回滚后新行 seq={new_seqs}（应为 {expected}）；"
                    f"verify_chain ok={report.ok} total={report.total} reason={report.reason}；"
                    f"外层事务回滚后库内行数 {count_before} → {count_after}（探针不留残迹）。"
                    f"口径要知道：这里判的是**整条链**（total={report.total} 含库里已有的 "
                    f"{count_before} 行历史），不是本次写的 3 行 —— 目标库里若有以**别的密钥**"
                    "写过的历史行，这一项会以 hash_mismatch 报 FAIL（假红，不是假绿），"
                    "换一次性库或按应用真实 secret_key 重建再跑"
                ),
                "tests/test_chain_concurrency.py::test_rolled_back_audit_write_leaves_no_seq_gap_on_pg",
                hints=[]
                if f1_ok
                else [
                    "号被回滚吃掉 == N46 复发：一次普通回滚会在链上留下一个不是删除造成的"
                    "永久空洞。查 next_event_seq() 是否还走 audit_seq_counter 的 UPDATE … RETURNING。",
                    "这一项报 hash_mismatch 而 seq 连续时，先怀疑**库里混了别的密钥写的历史行**"
                    "（本脚本 G 组收尾会 wipe() 清掉自己写的行，所以对它用过的一次性库是幂等的；"
                    "真红与假红的区分办法：换一个新库跑同一趟命令）。",
                ],
            )
        )

        # ── F2：8 路并发（各自事务、各自连接）写完链必须整条验得过 ──
        label = "chain_concurrent_writes_verify_ok"
        if not allow_destructive:
            checks.append(
                Check(
                    label,
                    "BLOCKED",
                    "未执行：本项要让 8 个事务真并发提交到目标库（清空 audit_events 后重写），"
                    "做不到无残迹，所以与 B 组同一条规矩。",
                    "--allow-destructive",
                    hints=["确属一次性库时显式加 --allow-destructive；缺它就不算验过。"],
                )
            )
            return checks

        async with maker() as s:
            async with s.begin():
                await s.execute(delete(AuditEvent))
                await s.execute(text("delete from audit_seq_counter"))

        async def one(index: int) -> int:
            async with maker() as s:
                async with s.begin():
                    return await log.log(s, action=f"concurrent_{index}", username="probe")

        written = sorted(await asyncio.gather(*(one(i) for i in range(CONCURRENCY))))
        async with maker() as s:
            seqs = list(await s.scalars(select(AuditEvent.seq).order_by(AuditEvent.seq.asc())))
            report2 = await verify_chain(s, secret=probe_secret)

        f2_ok = (
            written == list(range(1, CONCURRENCY + 1))
            and seqs == list(range(1, CONCURRENCY + 1))
            and report2.ok
            and report2.total == CONCURRENCY
        )
        checks.append(
            Check(
                label,
                "PASS" if f2_ok else "FAIL",
                (
                    f"8 路并发（每路自己的事务与连接）：log() 返回 {written}，"
                    f"落库 seq={seqs}，verify_chain ok={report2.ok} total={report2.total} "
                    f"reason={report2.reason} broken_at={report2.broken_at}"
                ),
                "tests/test_chain_concurrency.py::test_concurrent_chain_writes_verify_ok_on_pg",
                hints=[]
                if f2_ok
                else [
                    "分叉/空洞/prev_hash 空串都说明串行化不对：pg_advisory_xact_lock 必须在"
                    "读 prev_hash 之前拿到并覆盖到 INSERT 完成（范围实测见 "
                    "test_advisory_xact_lock_covers_the_previous_row_read_on_pg）。"
                ],
            )
        )
    except Exception as exc:  # noqa: BLE001 - 跑不成必须点名并 FAIL，绝不静默跳过
        for label in (
            "chain_rollback_leaves_no_seq_gap(N46)",
            "chain_concurrent_writes_verify_ok",
        ):
            checks.append(
                Check(
                    label,
                    "FAIL",
                    f"{type(exc).__module__}.{type(exc).__name__}: {str(exc).splitlines()[0][:220]}",
                    "F 组链上探针",
                )
            )
    finally:
        await engine.dispose()
    return checks


async def _read_write_items(url: str, *, allow_destructive: bool) -> list[Check]:
    """G 组：**写的同时压读路径**（brief Step 4 后半；评审 Important #4 说这笔没做也没入账）。

    Step 4 原文是"8 路并发写之后 verify_chain 必须 ok=True；**再并发跑一次**
    `/api/v1/audit-events/verify` 与 `python scripts/verify_audit_chain.py`"。
    F 组只做了前一半（写完再读），这一组做的是后一半：**读写同时压在同一条链上**。
    两条检查各盯一条读路径：

      G1 `chain_concurrent_reads_during_writes` —— 进程内 `verify_chain()`，
         也就是 `POST /api/v1/audit-events/verify` 那一行调用的同一个函数
         （端点本体就是 `report = await verify_chain(session)` + 信封，见
         `app/api/audit_events.py:163`）；用 probe_secret 自洽，不牵扯应用密钥。
      G2 `chain_cli_verifier_during_writes` —— 真子进程跑 `scripts/verify_audit_chain.py`，
         写侧改用**应用自己的** `settings.secret_key`（否则 CLI 会以 hash_mismatch 报断，
         那测的就不是并发而是密钥）。

    判据的口径要先说清，否则这条会读成"随便绿"：
      * 收尾**必须**是全链长 `ok=True` / seq 连续到 CONCURRENCY —— 这是硬结论；
      * 中途的读**允许**看到还没提交完的前缀（PG 的 READ COMMITTED 只能看见已提交的行，
        而 8 个事务的提交顺序与取号顺序不必一致）。所以"中途 ok=False"不是 FAIL，
        但"中途 ok=False **且它已经看全了 8 行**"就是永久误报，必须 FAIL；
      * **必须真的重叠**（修复轮复审的账：这一条以前不存在，G1 只要"读比写早起来"
        就能拿 `total == 0` 的空快照冒充前缀，G2 更是 3 路 CLI 全在写之前或全在写之后
        都算 PASS）。G1 要看两份直接证据：`0 < total < CONCURRENCY` 的**非空真前缀**，
        以及取那份快照时"还没交回号的 writer 数"确实不为 0；G2 同样要两份 ——
        CLI 起飞时仍有 writer 没返回，且**CLI 自己报的 total** 落在 (0, CONCURRENCY) 里。
        把 WRITE_HOLD_SECONDS 调成 0（读写毫无重叠）现在必须让这两项一起红；
      * 任何一路读**抛异常**、或 CLI 回 `2`（`EXIT_CANNOT_VERIFY`：连不上/锁等待超时）都 FAIL。
    数字（并发度、每次的 seq 快照、结论、CLI 的退出码与它报的 total、
    每份快照起飞时的 writer 数）全部打进 detail。

    收尾会再 `wipe()` 一次：G2 用**应用自己的** `secret_key` 写了 8 行，
    留在库里会让下一次非破坏性运行的 F1（按 probe 密钥重算整条链）假红 ——
    这是选择"清场"而不是"把 F1 改成只判本次区间"的理由：F1 判整条链是它的价值
    （链头不是 seq=1、别把钥匙写的行混进来都该红），不该为了迁就脚本自己的残迹把判据放宽。

    与 F2 同一条规矩：要真并发提交，做不到无残迹，所以受 `--allow-destructive` 管。
    """
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.infrastructure.audit_models import AuditEvent
    from app.services.chain_audit import ChainAuditLogger, verify_chain

    labels = ("chain_concurrent_reads_during_writes(N46)", "chain_cli_verifier_during_writes(N46)")
    if not allow_destructive:
        return [
            Check(
                label,
                "BLOCKED",
                "未执行：本项要让写事务与读路径**同时**打到目标库（先清空链再 8 路并发写），"
                "做不到无残迹，所以与 B/F2 组同一条规矩。",
                "--allow-destructive",
                hints=["确属一次性库时显式加 --allow-destructive；缺它就不算验过。"],
            )
            for label in labels
        ]

    probe_secret = "prove-pg-readiness-chain-probe-secret-0123456789"
    checks: list[Check] = []
    command_g = "python -X utf8 scripts/prove_pg_readiness.py --allow-destructive  (G 组)"
    engine = create_async_engine(url, pool_pre_ping=True, pool_size=CONCURRENCY + READERS + 2, max_overflow=0)
    try:
        maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

        async def wipe() -> None:
            async with maker() as s:
                async with s.begin():
                    await s.execute(delete(AuditEvent))
                    await s.execute(text("delete from audit_seq_counter"))

        # "已经把自己那个号交回来的 writer 数"。快照与它同一时刻取，是**重叠性的直接证据**：
        # 一份 total 落在 (0, CONCURRENCY) 的快照，只有在还有 writer 没返回时取到，
        # 才证明读写真的撞在一起（复审 Important #1：以前 `total < CONCURRENCY`
        # 把"写还没开始时的空表快照"也算成前缀，判据可以空过）。
        g1_writers_returned = 0

        async def snapshot_read(secret: str) -> dict[str, object]:
            """一条全新的读路径：取 seq 快照 + 跑 verify_chain（与端点同一支函数）。"""
            writers_at_start = g1_writers_returned
            async with maker() as s:
                seqs = list(await s.scalars(select(AuditEvent.seq).order_by(AuditEvent.seq.asc())))
                report = await verify_chain(s, secret=secret)
            return {
                "seqs": seqs,
                "ok": report.ok,
                "total": report.total,
                "reason": report.reason,
                "broken_at": report.broken_at,
                # 起点值（不是终点值）：终点值会被"读的过程中又有 writer 提交了"污染，
                # 用起点才能说"这次读起飞时写窗口还开着"。
                "writers_at_start": writers_at_start,
            }

        # ── G1：读循环**先起来**，8 路写在同一个 gather 里进行 ──
        await wipe()
        log_probe = ChainAuditLogger(secret=probe_secret)

        async def write_probe(index: int) -> int:
            nonlocal g1_writers_returned
            async with maker() as s:
                async with s.begin():
                    # 返回**真值**：log() 分配到的 seq。以前这里是 `return index + 1`
                    # （把 log() 的返回值丢了），于是 `written == [1..8]` 是拿输入下标
                    # 自证的空断言，链上真分配了什么号它一个字都不知道。
                    seq = await log_probe.log(s, action=f"grw_{index}", username="probe")
                    # 提交前握一小会儿：把"写事务开着、读正在重算"的窗口拉开。
                    # 这一段就是 N77 那条没测过的账（advisory 锁与计数器行锁持到 COMMIT），
                    # 在这里它是**被压的对象**而不是缺陷。
                    await asyncio.sleep(WRITE_HOLD_SECONDS)
                g1_writers_returned += 1  # 事务已提交，这一路真的把号交回来了
            return int(seq)


        async def sample_until(done: asyncio.Event) -> list[dict[str, object]]:
            snaps: list[dict[str, object]] = []
            while not done.is_set():
                snaps.append(await snapshot_read(probe_secret))
                await asyncio.sleep(READ_POLL_SECONDS)
            return snaps

        g1_done = asyncio.Event()
        g1_readers = [asyncio.ensure_future(sample_until(g1_done)) for _ in range(READERS)]
        g1_written_raw = await asyncio.gather(*(write_probe(i) for i in range(CONCURRENCY)), return_exceptions=True)
        g1_done.set()
        g1_snap_raw = await asyncio.gather(*g1_readers, return_exceptions=True)

        g1_exceptions = [
            f"{type(x).__name__}: {str(x).splitlines()[0][:120]}"
            for x in list(g1_written_raw) + list(g1_snap_raw)
            if isinstance(x, BaseException)
        ]
        written = sorted(x for x in g1_written_raw if isinstance(x, int))
        mid_reads = [snap for item in g1_snap_raw if isinstance(item, list) for snap in item]
        final = await snapshot_read(probe_secret)

        seqs_final = [int(v) for v in final["seqs"]]  # type: ignore[arg-type]
        transient = [r for r in mid_reads if r["ok"] is False]
        # "看全了还报洞" = 永久误报，这一条必须红。
        permanent_false = [r for r in transient if r["total"] == CONCURRENCY]
        # 前缀判据：**非空**真前缀（`0 < total < CONCURRENCY`）。
        # 以前这里是 `total < CONCURRENCY`，把"写还没开始时的空表快照"（total == 0）
        # 也算成前缀 —— 复审把 WRITE_HOLD_SECONDS 调成 0.0 后这一项照样 PASS，
        # 就是这个空过形状的实测（docstring 早就写了"否则它只是写完再读一次"）。
        true_prefix = [r for r in mid_reads if 0 < int(str(r["total"])) < CONCURRENCY]
        # 重叠性判据：取这份快照时，至少还有一路 writer 没把号交回来。
        overlapped_prefix = [r for r in true_prefix if int(str(r["writers_at_start"])) < CONCURRENCY]
        g1_ok = (
            not g1_exceptions
            and written == list(range(1, CONCURRENCY + 1))
            and seqs_final == list(range(1, CONCURRENCY + 1))
            and final["ok"] is True
            and not permanent_false
            and bool(true_prefix)
            and bool(overlapped_prefix)
        )
        totals_seen = sorted({int(str(r["total"])) for r in mid_reads})
        writers_at_prefix_snapshots = sorted({int(str(r["writers_at_start"])) for r in true_prefix})
        checks.append(
            Check(
                labels[0],
                "PASS" if g1_ok else "FAIL",
                (
                    f"{CONCURRENCY} 路并发写（每路提交前握 {WRITE_HOLD_SECONDS}s）与 "
                    f"{READERS} 路采样读同一个 gather，共采到 {len(mid_reads)} 份快照，"
                    f"看到的 total 分布 {totals_seen}；其中**非空真前缀**（0<total<{CONCURRENCY}）"
                    f"{len(true_prefix)} 份，其中 {len(overlapped_prefix)} 份是"
                    f"还有 writer 没交回号时取到的（这些快照起飞时已交号数分布 "
                    f"{writers_at_prefix_snapshots}）；{len(transient)} 份报 ok=False"
                    f"（样例 {[(r['seqs'], r['reason']) for r in transient[:3]]}）；"
                    f"看全 {CONCURRENCY} 行仍报断的 {len(permanent_false)} 份；"
                    f"log() 返回的真实号 {written}；收尾全链重算 "
                    f"seqs={seqs_final} ok={final['ok']} total={final['total']} reason={final['reason']}"
                    + (f"；异常 {g1_exceptions}" if g1_exceptions else "")
                    + (
                        ""
                        if true_prefix
                        else "；一份非空真前缀都没采到（total==0 的空快照不算前缀）—— "
                        "读没压进写窗口，本项没测到东西"
                    )
                    + (
                        ""
                        if overlapped_prefix
                        else "；采到前缀时 8 路 writer 都已返回 —— 重叠性没有证据，本项没测到东西"
                    )
                ),
                command_g,
                hints=[]
                if g1_ok
                else [
                    "收尾不再是全链 ok，或某一路读已经看全 8 行仍报 seq_gap/prev_hash_mismatch —— "
                    "那就是 N46 的永久误报回来了：查 next_event_seq() 是否还在同一事务里发号、"
                    "acquire_chain_write_lock() 是否还盖住'读 seq-1 + 写本行'那一段。"
                    "异常那一路若是连接池超时，说明 pool_size 没跟着并发度走。",
                    "如果是'非空前缀 0 份'或'采到前缀时 writer 已全部返回'：读写其实没重叠。"
                    "把 WRITE_HOLD_SECONDS 调大 / READ_POLL_SECONDS 调小再跑，"
                    "别把判据改回 total<CONCURRENCY（那个形状连 WRITE_HOLD_SECONDS=0 都能绿），"
                    "更别改成 skip。",
                ],
            )
        )

        # ── G2：写的同时真跑 CLI 校验脚本（读路径的另一个入口）──
        await wipe()
        from app.core.config import get_settings

        app_secret = get_settings().secret_key  # CLI 默认取同一个来源，不写进命令行
        log_app = ChainAuditLogger(secret=app_secret)
        # 与 G1 同一个形状的重叠性账：CLI 是独立进程，只能记"起飞时有几路 writer 还没返回"，
        # 外加它**自己报出来的 total**（--json），后者才是"这一路读真看见了半途的链"的直接证据。
        g2_writers_returned = 0

        async def write_app(index: int) -> int:
            nonlocal g2_writers_returned
            async with maker() as s:
                async with s.begin():
                    seq = await log_app.log(s, action=f"grw_cli_{index}", username="probe")
                    # 每路握 G2_WRITE_HOLD_SECONDS（比 G1 长，理由见那个常数旁边的注释）：
                    # 没有这一段，8 路写在 CLI 连上库之前就全提交完了，
                    # 这一项会退化成"写完再读一次"，而它以前正是这样空过的。
                    await asyncio.sleep(G2_WRITE_HOLD_SECONDS)
                g2_writers_returned += 1
            return int(seq)

        def run_cli() -> subprocess.CompletedProcess[str]:
            env = dict(os.environ)
            env["DATABASE_URL"] = url
            if not env.get(_ADMIN_PASSWORD_ENV, "").strip():
                env[_ADMIN_PASSWORD_ENV] = _ADMIN_PASSWORD_PLACEHOLDER
            return subprocess.run(  # noqa: S603 - 命令是自己拼的，目标库显式钉死
                [sys.executable, "-X", "utf8", "scripts/verify_audit_chain.py", "--json"],
                cwd=str(REPO_ROOT),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=300,
            )

        async def cli_probe() -> dict[str, object]:
            started_with = g2_writers_returned
            proc = await asyncio.to_thread(run_cli)
            return {
                "proc": proc,
                "writers_at_start": started_with,
                "total": _cli_reported_total(proc),
            }

        # 写先起来，再放 CLI 起飞：顺序反了就成了"写完再读"，正是本项要防的空过形状。
        g2_write_tasks = [asyncio.ensure_future(write_app(i)) for i in range(CONCURRENCY)]
        await asyncio.sleep(0.2)
        g2_cli_raw = await asyncio.gather(*(cli_probe() for _ in range(CLI_READERS)), return_exceptions=True)
        g2_written_raw = await asyncio.gather(*g2_write_tasks, return_exceptions=True)
        g2_exceptions = [
            f"{type(x).__name__}: {str(x).splitlines()[0][:120]}"
            for x in list(g2_written_raw) + list(g2_cli_raw)
            if isinstance(x, BaseException)
        ]
        written2 = sorted(x for x in g2_written_raw if isinstance(x, int))
        claims = [x for x in g2_cli_raw if isinstance(x, dict)]
        mid_cli = [x["proc"] for x in claims if isinstance(x.get("proc"), subprocess.CompletedProcess)]
        mid_codes = [p.returncode for p in mid_cli]
        mid_totals = [x["total"] for x in claims]
        lifecycle_overlap = [c for c in claims if int(str(c["writers_at_start"])) < CONCURRENCY]
        # CLI 自己报的半途快照（0 < total < CONCURRENCY）。
        prefix_claims = [
            c for c in claims if isinstance(c.get("total"), int) and 0 < int(str(c["total"])) < CONCURRENCY
        ]
        final_cli = run_cli()
        final_cli_codes_tail = _tail(final_cli, 1)
        # 退出码口径 = scripts/verify_audit_chain.py 的 R9 裁定（本组只把 2 当崩溃）：
        #   0 = 它看到的这段链自洽（读到未提交完的**连续前缀**同样是 0，
        #       这就是以前"中途全是 0"却毫无重叠证据的成因，图例已按实测改口径）
        #   1 = 链断（读到有空洞的前缀也是这一态）
        #   2 = 验不了（连不上/锁等待超时）—— 并发下出现就是互锁，必须 FAIL
        #   3 = 它读到的是空表（写窗口还没开出第一行就被读到；不作为 FAIL，但也不给它重叠证据）
        # 2 = EXIT_CANNOT_VERIFY（连不上/表不在）—— 并发下出现这一态就是互锁到超时，必须红。
        g2_ok = (
            not g2_exceptions
            and written2 == list(range(1, CONCURRENCY + 1))
            and final_cli.returncode == 0
            and 2 not in mid_codes
            and bool(lifecycle_overlap)
            and bool(prefix_claims)
        )
        checks.append(
            Check(
                labels[1],
                "PASS" if g2_ok else "FAIL",
                (
                    f"{CONCURRENCY} 路并发写（每路提交前握 {G2_WRITE_HOLD_SECONDS}s，"
                    f"写侧用应用自己的 secret_key 与 CLI 同源）"
                    f"+ {CLI_READERS} 路并发 `scripts/verify_audit_chain.py --json`："
                    f"log() 返回的真实号 {written2}；中途 CLI 退出码 {mid_codes}"
                    f"（0=它看到的这段自洽，1=链断，都含读到未提交完的前缀；2 才是'验不了'；"
                    f"3=读到空表）；它自己报的 total {mid_totals}；"
                    f"起飞时已交号数 {[c['writers_at_start'] for c in claims]}"
                    f"（{len(lifecycle_overlap)} 路是在 writer 没全返回时起飞的，"
                    f"{len(prefix_claims)} 路报到了非空前缀）；"
                    f"收尾 CLI exit={final_cli.returncode} :: {final_cli_codes_tail}"
                    + (f"；异常 {g2_exceptions}" if g2_exceptions else "")
                    + (
                        ""
                        if prefix_claims
                        else "；没有一路 CLI 报到半途快照（0<total<"
                        f"{CONCURRENCY}）—— 读没压进写窗口，本项没测到东西"
                    )
                ),
                command_g,
                hints=[]
                if g2_ok
                else [
                    "收尾 CLI 不是 0，或中途出现 exit=2：先分清是链真断了（对照 G1 的收尾重算）"
                    "还是读路径被压到超时（pool_size / db_pool_timeout）。"
                    "中途的 1 不作为 FAIL —— 那是 READ COMMITTED 看见前缀的正常后果。",
                    "如果是'没有一路 CLI 报到半途快照'：CLI 起得太晚或写窗口太短。"
                    "把 G2_WRITE_HOLD_SECONDS 调大再跑（8s 窗口是实测够用的下限附近），"
                    "别把这条判据降级成'CLI 全跑完就 PASS'—— 那正是它以前空过的形状。",
                ],
            )
        )
        # 收尾清场（工作项 1 第 2 条选了"wipe"而不是"把 F1 改成只判本次区间"）：
        # G2 这 8 行是拿**应用真实 secret_key** 写的，留着的话下一次非破坏性运行的
        # F1（按 probe 密钥重算整条链）会假红 —— 复审实测复现过。
        await wipe()

    except Exception as exc:  # noqa: BLE001 - 跑不成必须点名并 FAIL，绝不静默跳过
        for label in labels:
            checks.append(
                Check(
                    label,
                    "FAIL",
                    f"{type(exc).__module__}.{type(exc).__name__}: {str(exc).splitlines()[0][:220]}",
                    command_g,
                )
            )
    finally:
        await engine.dispose()
    return checks


async def _run(args: argparse.Namespace) -> int:
    url, note = _resolve_url(args)
    if url is None:
        print(f"无法开始：{note}", file=sys.stderr)
        print("用法见 --help；库地址必须来自 PROVE_PG_DATABASE_URL 或 DATABASE_URL。", file=sys.stderr)
        return EXIT_NO_TARGET
    if url.startswith("sqlite"):
        print(
            f"无法开始：目标库是 SQLite（{_mask_url(url)}）。本脚本证明的是 PG 就绪度，"
            "在 SQLite 上报全绿等于什么都没证明；N46/N54 的 PG 侧结论只能来自真 PG。",
            file=sys.stderr,
        )
        return EXIT_NO_TARGET
    if not url.startswith("postgresql+asyncpg://"):
        print(
            f"无法开始：前缀必须是 postgresql+asyncpg://（app/core/config.py 只认这一种 PG 写法），"
            f"当前是 {_mask_url(url) if '://' in url else url}",
            file=sys.stderr,
        )
        return EXIT_NO_TARGET

    print(f"目标库 : {_mask_url(url)}  ({note})")
    print(f"仓库   : {REPO_ROOT}")
    print("说明   : B 组三步会 drop 目标库的 schema，只能指向一次性库。\n")

    checks: list[Check] = []

    # B 组：迁移全流程（destructive，需要显式旗标）
    if args.allow_destructive:
        for label, argv in (
            ("alembic_upgrade_head#1", ["upgrade", "head"]),
            ("alembic_downgrade_base", ["downgrade", "base"]),
            ("alembic_upgrade_head#2", ["upgrade", "head"]),
        ):
            checks.append(await _alembic_item(url, argv, label))
        checks.append(await _alembic_item(url, ["check"], "alembic_check(N72)"))
    else:
        for label in (
            "alembic_upgrade_head#1",
            "alembic_downgrade_base",
            "alembic_upgrade_head#2",
            "alembic_check(N72)",
        ):
            checks.append(
                Check(
                    label,
                    "BLOCKED",
                    "未执行：这三步 + check 会重建（并暂时 drop）目标库的 schema。",
                    "--allow-destructive",
                    hints=["确属一次性库时显式加 --allow-destructive；缺它就不算验过。"],
                )
            )

    # C/D/E 组：连库做存在性与 FK 实测
    sql_checks, obs = await _sql_items(url)
    checks.extend(sql_checks)

    # F 组：链的并发与空洞（N46）—— Task 6B 交付，真跑真判（见 _chain_items 的 docstring）
    checks.extend(await _chain_items(url, allow_destructive=args.allow_destructive))

    # G 组：写的同时压读路径（brief Step 4 后半，N46；见 _read_write_items 的 docstring）
    checks.extend(await _read_write_items(url, allow_destructive=args.allow_destructive))

    # ── 元判据：声明过的检查必须逐条出现在清单上 ──
    full_list, missing, repeated, extra = _assemble_ledger(checks)
    ledger_ok = not missing and not repeated and not extra
    full_list.append(
        Check(
            LEDGER_CHECK_NAME,
            "PASS" if ledger_ok else "FAIL",
            (
                f"声明 {len(DECLARED_CHECKS)} 项（含本项），逐条出现且各出现一次。"
                if ledger_ok
                else f"声明 {len(DECLARED_CHECKS)} 项，实际没跑到 {len(missing)} 项：{missing or '无'}；"
                f"重复 {len(repeated)} 个名字：{repeated or '无'}；未登记 {len(extra)} 项：{extra or '无'}。"
                "缺失项已按 BLOCKED 铺开（清单还是能逐条读），但'某项没跑却出现不了'本身就是"
                "脚本的缺陷 —— 判 FAIL，不允许用'总体还是非零退出'糊过去。"
            ),
            "DECLARED_CHECKS 与实际输出逐条核对（readiness 自己的元判据）",
            hints=[]
            if ledger_ok
            else [
                "最常见成因：某一组在共享连接上抛了异常，后面的组整个没执行。"
                "先看同组那条 FAIL 的异常文本；会失败的读必须单开连接（C 组的 alembic_version 就是这样）。"
                "如果是加了新检查忘了登记，把它补进 DECLARED_CHECKS（顺序按组）。",
            ],
        )
    )

    width = max(len(c.name) for c in full_list)
    n_pass = n_fail = n_blocked = 0
    for c in full_list:
        if c.status == "PASS":
            n_pass += 1
        elif c.status == "FAIL":
            n_fail += 1
        else:
            n_blocked += 1
        print(f"[{c.status:7s}] {c.name:<{width}}  {c.detail}")
        if c.command:
            print(f"           命令/来源: {c.command}")
        for hint in c.hints:
            print(f"           缺什么   : {hint}")

    print(f"\n小计: PASS={n_pass} FAIL={n_fail} BLOCKED={n_blocked}")
    for key, value in obs.items():
        print(f"观测: {key} = {value}")

    # 最后一道：行数不等说明连"铺开"这件事都没成立（清单被代码改动带跑了）。
    if len(full_list) != len(DECLARED_CHECKS):
        print(
            f"脚本自检 FAIL: 输出 {len(full_list)} 行 ≠ 声明的 {len(DECLARED_CHECKS)} 项 —— "
            "清单不完整，结论不可读。",
            file=sys.stderr,
        )
        return EXIT_FAIL

    if n_fail:
        print("结论: 有 FAIL —— PG 就绪度不成立（见上面逐条）。")
        return EXIT_FAIL
    if n_blocked:
        print("结论: 没有 FAIL，但有 BLOCKED —— 缺的东西已逐条写明，这不是绿灯。")
        return EXIT_BLOCKED
    print("结论: 全部 PASS（A/B/C/D/E/F/G 组 + 清单完整性自检，含链上的回滚、8 路并发写"
          "与读写同压；两项重叠性证据都取到了）。")
    return EXIT_ALL_PASS


def main() -> int:
    parser = argparse.ArgumentParser(
        description="在真实 PostgreSQL 上复现 PG 就绪度证据（Phase 2 Task 6）",
    )
    parser.add_argument(
        "--allow-destructive",
        action="store_true",
        help="允许跑 upgrade head → downgrade base → upgrade head → check（会 drop 目标库 schema）",
    )
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        return asyncio.run(_run(args))
    except KeyboardInterrupt:
        print("已中断", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
