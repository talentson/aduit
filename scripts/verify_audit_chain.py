#!/usr/bin/env python
"""离线校验审计链：`python scripts/verify_audit_chain.py`（Phase 1 Task 4 / P1-1）。

给合规检查与 CI 用的只读入口：连 `settings.database_url`，把 `audit_events` 整条链
重算一遍，打印 `total / ok / broken_at`，并按退出码给结论。

    0 = 链完整（ok=True）
    1 = 链断（ok=False，会指出断在哪一行 seq）
    2 = 没法校验（密钥不可用 / 表不存在 / 连不上库）

第 2 类一定要和"断链"分开（裁定 R9）：密钥没配好时每一行都会算出不匹配的哈希，
若照实回 ok=False，运维读到的是"有人篡改了审计"，而真因是自己没配 SECRET_KEY。
所以这两种情况都非零退出并说清楚，绝不给出假的"篡改"结论。

密钥默认取 `settings.secret_key`（与写入侧同一个来源）；空/纯空白一律拒绝启动。
本脚本**从不打印密钥**。`--details` 的逐行明细默认不含哈希值，要看哈希得再加
`--show-hashes`。

用法示例：
    python scripts/verify_audit_chain.py
    python scripts/verify_audit_chain.py --details
    DATABASE_URL=postgresql+asyncpg://... python scripts/verify_audit_chain.py --json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.services.chain_audit import ChainReport, resolve_secret, verify_chain

EXIT_OK = 0
EXIT_BROKEN = 1
EXIT_CANNOT_VERIFY = 2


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
        print(f"broken_at   : {report.broken_at}")
        if report.ok:
            print("结论        : 链完整，没有发现篡改痕迹。")
        else:
            hint = "（见下方明细）" if args.details else "（加 --details 看逐行明细）"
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
    args = parser.parse_args(argv)
    try:
        return asyncio.run(_run(args))
    except KeyboardInterrupt:
        print("已中断。", file=sys.stderr)
        return EXIT_CANNOT_VERIFY


if __name__ == "__main__":
    raise SystemExit(main())
