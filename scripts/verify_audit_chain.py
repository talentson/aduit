#!/usr/bin/env python
"""离线校验审计链：`python scripts/verify_audit_chain.py`（Phase 1 Task 4 / P1-1）。

给合规检查与 CI 用的只读入口：连 `settings.database_url`，把 `audit_events` 整条链
重算一遍，打印 `total / ok / broken_at / empty`，并按退出码给结论。

    0 = 链完整且有留痕（ok=True 且 total>0；空表要拿 0 必须显式 `--allow-empty`）
    1 = 链断（ok=False，会指出断在哪一行 seq）
    2 = 没法校验（密钥不可用 / 表不存在 / 连不上库）
    3 = 没有留痕可校验（audit_events 是空表）

第 2 类一定要和"断链"分开（裁定 R9）：密钥没配好时每一行都会算出不匹配的哈希，
若照实回 ok=False，运维读到的是"有人篡改了审计"，而真因是自己没配 SECRET_KEY。
所以这两种情况都非零退出并说清楚，绝不给出假的"篡改"结论。

第 3 类是修复轮 FIX-B 加的：`total=0` 过去会打印"链完整"并退 0，于是"把整张表删空"
——破坏力最大的那一种篡改——反而把合规门禁点成绿灯，而且和"刚装好的新库"完全无法
区分。空表**不是**"验出了问题"（`ok` 仍然 True，因为确实没发现断点），但绝不是绿灯，
默认非零退出；确属新装库/CI 引导时显式加 `--allow-empty` 放行。

密钥默认取 `settings.secret_key`（与写入侧同一个来源）；空/纯空白一律拒绝启动。
本脚本**从不打印密钥**。`--details` 的逐行明细默认不含哈希值，要看哈希得再加
`--show-hashes`。

只读工具不许改本机凭据（批 1 F5.2 / 评审 T4-14，docs/KNOWN_GAPS.md N57(b)）：
`app/core/config.py` 在 `DEFAULT_ADMIN_PASSWORD` 缺失时（非生产）会**当场生成一个随机
密码并写进 `data/.generated_admin_password`** —— 这个副作用长在"任何一次 Settings 构造"
上，而本脚本连库要读 `settings.database_url`，就一定会构造 Settings。于是"我只是校验
一下审计链"会把本机管理员口令换掉/写出来，一个合规检查工具不能这样。现在 `_run()`
全程在一个临时压住该分支的上下文里执行：环境变量本就设了就不动；没设就放一个
**占位值**让那条分支不被触发（本脚本从不登录，占位值因此不可能变成任何凭据），
退出时原样恢复。 stderr 会明说了这件事。
一处必须如实保留的边界：`settings.secret_key` 仍然按原样解析 —— 在 `data/.secret_key`
不存在时它会生成并落盘（N49 记的就是这条路径）。这条**不能**压：写侧用的就是这把钥匙，
校验侧若拿一个临时值，等于每次都报"全表 HMAC 不符"的假警。工具因此不是零副作用，
但它动的只有"与写入侧同源的那把钥匙"，不再动口令。

用法示例：
    python scripts/verify_audit_chain.py
    python scripts/verify_audit_chain.py --details
    python scripts/verify_audit_chain.py --allow-empty   # 新装库/CI 引导：认可"暂无留痕"
    DATABASE_URL=postgresql+asyncpg://... python scripts/verify_audit_chain.py --json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.services.chain_audit import (
    REASON_CHAIN_HEAD_NOT_FIRST,
    REASON_SEQ_GAP,
    REASON_SUSPECTED_KEY_CHANGE,
    REASON_TAIL_BELOW_COUNTER,
    ChainReport,
    resolve_secret,
    verify_chain,
)

EXIT_OK = 0
EXIT_BROKEN = 1
EXIT_CANNOT_VERIFY = 2
EXIT_NO_TRAIL = 3

_ADMIN_PASSWORD_ENV = "DEFAULT_ADMIN_PASSWORD"
# 只用来让 config.py 那条"缺省即生成并写文件"的分支不被触发；本脚本从不认证，
# 这个值不会成为任何凭据，也从不被打印。
_ADMIN_PASSWORD_PLACEHOLDER = "verify-audit-chain-placeholder-not-a-credential"


@contextmanager
def _no_admin_password_side_effect() -> Iterator[None]:
    """在本进程内压掉"没有 DEFAULT_ADMIN_PASSWORD 就生成一个并写文件"的副作用。

    - 环境变量本来就非空 → 什么都不做（绝不覆盖运维真设的口令）；
    - 否则临时放一个占位值，`finally` 里原样摘掉 —— 不泄漏给同进程里后来的构造者
      （测试里 import 本脚本时尤其重要）；
    - 全程不打印口令，也不打印占位值的内容以外的东西。
    """
    existing = os.environ.get(_ADMIN_PASSWORD_ENV, "").strip()
    if existing:
        yield
        return
    os.environ[_ADMIN_PASSWORD_ENV] = _ADMIN_PASSWORD_PLACEHOLDER
    print(
        "提示        : 本机未设置 DEFAULT_ADMIN_PASSWORD。本工具只做只读校验，已用占位值绕过"
        "「自动生成管理员密码并写 data/.generated_admin_password」那一步（KNOWN_GAPS N57(b)），"
        "不会改动本机口令文件。",
        file=sys.stderr,
    )
    try:
        yield
    finally:
        if os.environ.get(_ADMIN_PASSWORD_ENV) == _ADMIN_PASSWORD_PLACEHOLDER:
            os.environ.pop(_ADMIN_PASSWORD_ENV, None)


def _mask_url(url: str) -> str:
    """库地址可以打印，里面的口令不行。"""
    try:
        from sqlalchemy.engine.url import make_url

        return make_url(url).render_as_string(hide_password=True)
    except Exception as e:  # 拼不出合法 URL 时宁可整个不打，也不要漏出口令
        print(f"（库地址无法安全展示，已省略: {type(e).__name__}）", file=sys.stderr)
        return "<redacted>"


async def _rows_for_detail(session: AsyncSession, limit: int, show_hashes: bool) -> list[dict]:
    """逐行明细。哈希值默认不打印（R9），要看请加 `--show-hashes`。seq 升序 = 链的顺序。"""
    from app.infrastructure.audit_models import AuditEvent

    rows = list(
        (
            await session.scalars(
                select(AuditEvent).order_by(AuditEvent.seq.asc()).limit(limit)
            )
        ).all()
    )
    out: list[dict] = []
    for row in rows:
        item = {
            "seq": row.seq,
            "ts": row.ts.isoformat() if row.ts else None,
            "action": row.action,
            "user_id": row.user_id,
            "username": row.username,
            "resource": row.resource,
            "path": row.path,
            "status_code": row.status_code,
        }
        if show_hashes:
            item["prev_hash"] = row.prev_hash
            item["hash"] = row.hash
        out.append(item)
    return out


async def _run(args: argparse.Namespace) -> int:
    settings = get_settings()
    try:
        # 先验密钥再生成引擎：不可用的密钥不该表现成"全表都被改过"。
        resolve_secret(args.secret)
    except ValueError as e:
        print(f"无法校验：{e}", file=sys.stderr)
        print("请设置有效的 SECRET_KEY（与写入审计链时同一个值）。", file=sys.stderr)
        return EXIT_CANNOT_VERIFY

    url = settings.database_url
    connect_args = (
        {"check_same_thread": False, "timeout": 30} if url.startswith("sqlite") else {}
    )
    engine = create_async_engine(url, connect_args=connect_args, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        async with session_factory() as session:
            report: ChainReport = await verify_chain(session, secret=args.secret)
            details = (
                await _rows_for_detail(session, args.details_limit, args.show_hashes)
                if args.details
                else []
            )
    except SQLAlchemyError as e:
        print(f"无法校验：读取审计链失败 -> {type(e).__name__}: {e}", file=sys.stderr)
        print(
            "如果提示 no such table / relation does not exist，请先执行 `alembic upgrade head`。",
            file=sys.stderr,
        )
        print(f"目标库: {_mask_url(url)}", file=sys.stderr)
        return EXIT_CANNOT_VERIFY
    finally:
        await engine.dispose()

    payload = {
        "database": _mask_url(url),
        **report.to_dict(),
        **({"rows": details} if args.details else {}),
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False))
    else:
        print(f"目标库      : {_mask_url(url)}")
        print(f"total       : {report.total}")
        print(f"ok          : {report.ok}")
        print(f"empty       : {report.empty}")
        print(f"broken_at   : {report.broken_at}")
        if report.empty:
            # FIX-B：这三种状态必须能被区分开 —— 验过没事 / 断在第几行 / 根本没有留痕。
            print(
                "结论        : 没有留痕可校验 —— audit_events 是空表（0 行）。"
                "无留痕 ≠ 链完整：整张表被删空与刚装好的新库在这张表里一模一样，"
                "所以这里不给绿灯。"
            )
            if args.allow_empty:
                print("            : 已按 --allow-empty 认可空表（仅适用于刻意的新装库 / CI 引导）。")
            else:
                print(
                    "            : 确属新装库或 CI 首次引导，请显式加 --allow-empty；"
                    "否则请按「留痕缺失」上报。"
                )
        elif report.ok:
            print(f"结论        : 已校验 {report.total} 行，链完整，没有发现篡改痕迹。")
        else:
            hint = "（见下方明细）" if args.details else "（加 --details 看逐行明细）"
            if report.reason == REASON_SEQ_GAP:
                # FIX-C：seq 是 AUTOINCREMENT 分配出来的，中间少一个号只能是"那一行被删了"。
                print(
                    f"结论        : 链在 seq={report.broken_at} 处断开 —— seq 不连续，"
                    "它的前一行不在表里。这不是尾部截断那种「看不见」，而是删过之后"
                    "又被续写：最近那段轨迹被替换过。" + hint
                )
            elif report.reason == REASON_SUSPECTED_KEY_CHANGE:
                # FIX-D：换密钥与伪造长得一样（每行 HMAC 都不符），但先查的东西完全不同。
                # 批 1 F1.3 的更正：这里原先断言"不是有人改写了内容"—— 过度自信。
                # **把每一行的内容整体重写一遍**给出的恰好是同一个形状（每行都不符、
                # 而 seq/prev_hash 自洽），所以那句话会把一种真实破坏读成"虚惊一场"。
                # 现在两种可能都点名，红灯本身不变（仍然非零退出、仍然不给合规结论）。
                print(
                    f"结论        : 全部 {report.total} 行从 seq={report.broken_at} 起 HMAC 都对不上，"
                    "而 seq 连续、prev_hash 一路接得上。这个形状有两种来源，两种都要排查："
                    "**签名密钥与写入时不是同一个**（SECRET_KEY 轮换 / 丢失 / 换了环境或换了库），"
                    "**或者有人把整表内容逐行重写了一遍**（整体改写同样能留下这个形状）。"
                )
                print(
                    "            : 先核对 SECRET_KEY 的来源与轮换记录；对不上、或行数与外部记录"
                    "对不齐时，按篡改流程继续排查并保留现场。仅凭这个形状既不能结案为「换了钥匙」，"
                    "也不能结案为「内部人改历史」。要在历史上真正把轮换与伪造分开，"
                    "需要每行存密钥指纹，见 docs/KNOWN_GAPS.md N49。"
                )
            elif report.reason == REASON_TAIL_BELOW_COUNTER:
                # D1（2026-10-24）：删掉链的**末行**是这条链以前唯一整组判据都看不见的形状 ——
                # 末行的 hash 不被任何存活行引用，所以 HMAC 与 prev_hash 两道都惊不动它，
                # 也**不需要持密钥**。能抓住它的是分配器水位：`next_event_seq()` 与插入行在
                # 同一个事务里 +1，而 `DELETE` 碰不到 `audit_seq_counter`。
                print(
                    f"结论        : 表里最后一行的 seq 比分配器水位小 —— {report.broken_at} 号"
                    "（及之后）被用过而现在不在表里。典型形状是**尾部留痕被删掉**（截断），"
                    "它不需要密钥、也不需要重签，是以前整组判据都看不见的那一种。"
                )
                print(
                    "            : 这一锚点的强度只到「数据库写权限是否覆盖 audit_seq_counter」为止。"
                    "同时改过那张表的人，这里同样验不出来 —— 要防住持密钥且能写全库的对手，"
                    "仍需 docs/KNOWN_GAPS.md N47(a) 那条外部锚点。"
                )
            elif report.reason == REASON_CHAIN_HEAD_NOT_FIRST:
                # 批 1 F1.2：链头不是 seq=1 —— AUTOINCREMENT 的号只会往前走，
                # 所以它前面的号被用过，而那些行现在不在表里（典型 = 整表删空后重新写入）。
                print(
                    f"结论        : 链的第一个 seq={report.broken_at}，不是 1。"
                    "AUTOINCREMENT 分配的号只增不减，所以它前面的号已经被用过、而那些行现在不在表里 —— "
                    "典型形状是「整表删空之后重新写入」：SQLite 上 `DELETE FROM audit_events` "
                    "**不会**清零计数器（本机实测），于是新写的那段链自己完全自洽、每行 HMAC 都对，"
                    "只有链头暴露了「前面少过东西」。这不是尾部截断那种看不见的破坏，"
                    "请按「留痕被重置」上报，并核对删空之前那次校验的记录；"
                    "见 docs/KNOWN_GAPS.md N47(a)。"
                )
                print(f"            : 逐行明细请加 --details 查看（reason={report.reason}）。")
            else:
                print(f"结论        : 链在 seq={report.broken_at} 处断开{hint}。")
        if args.details:
            for item in details:
                line = (
                    "  seq={seq} ts={ts} action={action} user={username} "
                    "resource={resource} status={status_code}".format(**item)
                )
                if args.show_hashes:
                    line += " prev_hash={prev_hash} hash={hash}".format(**item)
                print(line)

    if report.empty:
        return EXIT_OK if args.allow_empty else EXIT_NO_TRAIL
    return EXIT_OK if report.ok else EXIT_BROKEN


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="离线校验 audit_events 防篡改审计链")
    parser.add_argument(
        "--secret",
        default=None,
        help="显式指定链密钥（默认取 settings.secret_key）。注意：命令行参数在同机可见，"
        "生产环境优先用环境变量 SECRET_KEY，不要把密钥打进命令行。",
    )
    parser.add_argument("--details", action="store_true", help="打印逐行明细（默认不含哈希值）")
    parser.add_argument("--details-limit", type=int, default=200, help="明细最多打印多少行")
    parser.add_argument(
        "--show-hashes", action="store_true", help="明细里附带 prev_hash / hash"
    )
    parser.add_argument("--json", action="store_true", help="以 JSON 输出（供 CI 采集）")
    parser.add_argument(
        "--allow-empty",
        action="store_true",
        help="认可「表里一行都没有」并退 0。默认不认可：空表按「没有留痕可校验」"
        "非零退出（EXIT_NO_TRAIL=3），因为整表被删空与刚装好的新库同样都是 0 行。",
    )
    args = parser.parse_args(argv)
    try:
        # 整个校验过程都压住"生成管理员密码"的副作用（F5.2）：构造 Settings 的每一次机会
        # ——本脚本自己的、以及 verify_chain 里 resolve_secret 走 settings 的那一次——
        # 都在这个上下文之内。
        with _no_admin_password_side_effect():
            return asyncio.run(_run(args))
    except KeyboardInterrupt:
        print("已中断。", file=sys.stderr)
        return EXIT_CANNOT_VERIFY


if __name__ == "__main__":
    raise SystemExit(main())
