#!/usr/bin/env python
"""一条命令复现"PG 真的就绪"的全部证据（Phase 2 Task 6A 工作项 3）.

这个脚本存在的理由是本任务的主题：**不许再用推理代替实测**。
Phase 1 全程在 SQLite 上验证，`docker-compose.prod.yml` 与 CI 里写了
`postgres:16-alpine` 却从未真跑过，于是"PG 上应该没问题"这句话在本仓一直只是推理。
第一轮真跑就抓到过一条静默失败（`alembic upgrade head` 逐条打印、exit 0、
整个 schema 被回滚，因为 `run_async_migrations()` 没 commit —— 已由 `0e45299` 修），
所以这里每一项都要**打出命令与真实结果**，任何一项 FAIL/BLOCKED 都非零退出。

覆盖范围（6A 交付的是骨架 + 迁移全流程 + 索引存在性 + FK 三例）：

    A 连得上 PG            select version()
    B 迁移全流程           upgrade head → downgrade base → upgrade head → alembic check
                           （`--allow-destructive` 才会跑，因为这三步会 drop 目标库的 schema）
    C schema 真的落库       域表数 >= 15 且 alembic_version 等于 `alembic heads`（静默回滚的探针）
    D PG 专属对象真存在     ix_knowledge_title_trgm / ix_knowledge_search_vector /
                           ix_query_stats_created + pg_trgm / unaccent 扩展
                           （"只在 PG 有意义"的清单在 SQLite 上会被静默忽略，这是最容易骗人的地方）
    E FK 三例（N54/N42）    reports.project_id 凭空值必须被拒；audit_findings 必须**没有** FK
                           且凭空值必须被接受；全库 FK 约束数必须等于 7
    F 链的并发与空洞（N46） 6B 的刀口，本骨架显式报 BLOCKED，不给绿的

退出码（三态必须可区分，理由同 `scripts/verify_audit_chain.py` 的 R9 裁定）：

    0 = 全部 PASS
    1 = 至少一项 FAIL（真出问题）
    3 = 没有 FAIL，但有 BLOCKED（缺东西，没验成 —— **不是绿灯**）
    4 = 连库地址都没给出来 / 给的不是 PG（连清单都进不去）

库地址只从环境变量取，**绝不写死 `data/audit.db`**：
`PROVE_PG_DATABASE_URL` 优先，其次 `DATABASE_URL`；指向 `sqlite` 一律拒绝（本脚本证明的是
PG 就绪度，在 SQLite 上"全绿"等于什么都没证明）。前缀必须是 `postgresql+asyncpg://`，
与 `app/core/config.py` 的白名单一致（写 `postgresql://` 会当场被拒，CI 已经踩过）。

    # 开发机一次性库（起 PG 的办法见 docs/OPERATIONS.md"开发机如何重现这个 PG 环境"）
    export PROVE_PG_DATABASE_URL="postgresql+asyncpg://<user>:<pw>@127.0.0.1:5433/<一次性库>"
    .venv/Scripts/python.exe -X utf8 scripts/prove_pg_readiness.py --allow-destructive

口令只从环境里读，脚本从不打印它（`_mask_url` 走 SQLAlchemy 的 hide_password）。
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine.url import make_url
from sqlalchemy.ext.asyncio import create_async_engine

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

# 域表下限：brief Step 2 的判据（"information_schema.tables 里 >=15 张域表"）。
# 实测 head 上是 18 张（含 alembic_version 与 query_stats），域表 16 张。
MIN_DOMAIN_TABLES = 15
# 实测的 FK 约束数（pg_constraint contype='f'），与模型里 7 处 ForeignKey 声明一一对应。
EXPECTED_FK_CONSTRAINTS = 7
# "只在 PG 有意义"的对象清单：SQLite 侧要么被方言忽略、要么根本不存在。
REQUIRED_PG_INDEXES = (
    "ix_knowledge_title_trgm",
    "ix_knowledge_search_vector",
    "ix_query_stats_created",
)
REQUIRED_PG_EXTENSIONS = ("pg_trgm", "unaccent")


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

            # ── C: schema 真的落库了吗（静默回滚的探针）──
            tables = (
                await conn.execute(
                    text(
                        "select table_name from information_schema.tables "
                        "where table_schema = 'public' and table_name <> 'alembic_version'"
                    )
                )
            ).scalars().all()
            n_tables = len(tables)
            obs["domain_tables"] = n_tables
            checks.append(
                Check(
                    "domain_table_count",
                    "PASS" if n_tables >= MIN_DOMAIN_TABLES else "FAIL",
                    f"public 下域表 {n_tables} 张（下限 {MIN_DOMAIN_TABLES}）；含: "
                    f"{', '.join(sorted(tables)[:6])} …",
                    "select table_name from information_schema.tables where table_schema='public'",
                )
            )
            if n_tables == 0:
                checks.append(
                    Check(
                        "silent_rollback_probe",
                        "FAIL",
                        "域表 0 张而 alembic 命令 exit 0 —— 这正是 `run_async_migrations()` 不 commit "
                        "时 PG 上的表现（0e45299 修掉的静默失败）。检查 env.py 是否又丢了 commit。",
                        "同 domain_table_count",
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
            fk_rows = (
                await conn.execute(
                    text(
                        "select conrelid::regclass::text, conname from pg_constraint "
                        "where contype='f' order by 1, 2"
                    )
                )
            ).all()
            obs["fk_constraints"] = len(fk_rows)
            checks.append(
                Check(
                    "fk_constraint_count",
                    "PASS" if len(fk_rows) == EXPECTED_FK_CONSTRAINTS else "FAIL",
                    f"全库 FK 约束 {len(fk_rows)} 条（期望 {EXPECTED_FK_CONSTRAINTS}）："
                    f"{', '.join(f'{t}.{n}' for t, n in fk_rows[:3])} …",
                    "select conrelid::regclass, conname from pg_constraint where contype='f'",
                )
            )
            findings_fk = (
                await conn.execute(
                    text(
                        "select count(*) from pg_constraint "
                        "where contype='f' and conrelid='audit_findings'::regclass"
                    )
                )
            ).scalar()
            checks.append(
                Check(
                    "fk:audit_findings_has_no_constraint(N42)",
                    "PASS" if findings_fk == 0 else "FAIL",
                    (
                        "audit_findings 上 0 条 FK —— 这一列不受数据库保护（N42 的复用列，"
                        "拆分前就这样）"
                        if findings_fk == 0
                        else f"audit_findings 上出现 {findings_fk} 条 FK：N42 已改？请同步 KNOWN_GAPS"
                    ),
                    "select count(*) from pg_constraint where contype='f' and conrelid='audit_findings'::regclass",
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
                        else f"被拒：{detail2} —— 这一列已受保护？请同步 KNOWN_GAPS 与本脚本"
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
                    "缺什么：一个能连上的 PostgreSQL。开发机按 docs/OPERATIONS.md 的"
                    " initdb/pg_ctl/createdb 三步起实例（端口 5433，只听 127.0.0.1）。",
                    "口令只从环境读；不要把它写进命令行、报告或仓库。",
                ],
            )
        )
    finally:
        await engine.dispose()
    return checks, obs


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

    # F 组：链的并发与空洞（N46）—— 6B 的刀口，这里只占位，绝不伪装成绿
    for label, why in (
        ("chain_rollback_leaves_no_seq_gap(N46)", "next_event_seq 事务内分配尚未交付"),
        ("chain_concurrent_writes_verify_ok", "pg_advisory_xact_lock 与 8 路并发用例尚未交付"),
    ):
        checks.append(
            Check(
                label,
                "BLOCKED",
                f"6B 未交付：{why}。SQLite 上 sqlite_autoincrement 的行为已有 Phase 1 用例，"
                "PG 侧的空洞现象已在报告里如实记录（N46），修法不在本骨架里。",
                "tests/test_chain_concurrency.py（Task 6B）",
            )
        )

    width = max(len(c.name) for c in checks)
    n_pass = n_fail = n_blocked = 0
    for c in checks:
        if c.status == "PASS":
            n_pass += 1
        elif c.status == "FAIL":
            n_fail += 1
        else:
            n_blocked += 1
        print(f"[{c.status:7s}] {c.name:<{width}}  {c.detail}")
        if c.command and c.status != "PASS":
            print(f"           命令/来源: {c.command}")
        for hint in c.hints:
            print(f"           缺什么   : {hint}")

    print(f"\n小计: PASS={n_pass} FAIL={n_fail} BLOCKED={n_blocked}")
    for key, value in obs.items():
        print(f"观测: {key} = {value}")

    if n_fail:
        print("结论: 有 FAIL —— PG 就绪度不成立（见上面逐条）。")
        return EXIT_FAIL
    if n_blocked:
        print("结论: 没有 FAIL，但有 BLOCKED —— 缺的东西已逐条写明，这不是绿灯。")
        return EXIT_BLOCKED
    print("结论: 全部 PASS（A/B/C/D/E 组）。链上并发（F 组）归 6B，不在本骨架的判据里。")
    return EXIT_ALL_PASS


def main() -> int:
    parser = argparse.ArgumentParser(
        description="在真实 PostgreSQL 上复现 PG 就绪度证据（Phase 2 Task 6A）",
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
