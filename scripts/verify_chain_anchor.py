"""从树外往锚点目录看一次：把每个 `checkpoint-*.txt` 读成 `{文件名: 文本}`。

目录不存在或为空 ⇒ `AnchorBlockedError`（**BLOCKED 而不是"没什么可核所以通过"** ——
这是简报 §4 第 4 条的形状；D6 判据在套件侧抓过两次同类静默）。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.services.anchor_checkpoint import (  # noqa: E402
    ANCHOR_DIR_ENV,
    AnchorBlockedError,
    load_anchor_public_key,
)
from app.services.anchor_verify import (  # noqa: E402
    STATUS_BLOCKED,
    STATUS_FAIL,
    STATUS_OK,
    AnchorVerifyBlockedError,
    custody_note,
    tail_verdict,
    verify,
)

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_BLOCKED = 2


def load_documents(anchor_dir: Path) -> dict[str, str]:
    if not anchor_dir.is_dir():
        raise AnchorBlockedError(f"锚点目录不存在：{anchor_dir}（{ANCHOR_DIR_ENV} 有没有指对？）")
    docs = {p.name: p.read_text(encoding="utf-8") for p in sorted(anchor_dir.glob("checkpoint-*.txt"))}
    if not docs:
        raise AnchorBlockedError(
            f"锚点目录里一个检查点都没有：{anchor_dir} —— 这不是『链是干净的』，这是『没有锚可核』。"
        )
    return docs


async def _db_state(url: str) -> tuple[list[dict], int, str, int]:
    """返回 (按 seq 升序的叶行, 事件条数, audit_seq_counter, alembic revision 现状)。"""
    from sqlalchemy import text

    connect_args = {"check_same_thread": False, "timeout": 30} if url.startswith("sqlite") else {}
    engine = create_async_engine(url, connect_args=connect_args, pool_pre_ping=True)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        async with factory() as session:
            # 复用锚点自己的读路径，保证"核验时读的字节"与"出检查点时读的字节"是同一条规范化路径；
            # 两处各写一份 SQL 的话，锚点与核验就会在某个改动之后悄悄分叉。
            from app.services.anchor_checkpoint import _read_db_state

            rows, counter, revision = await _read_db_state(session)
            total = int((await session.execute(text("SELECT COUNT(*) FROM audit_events"))).scalar_one())
            return rows, total, counter, revision
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="用公钥独立复核锚点检查点（不读库里的期望值）")
    parser.add_argument("--pubkey-file", required=True, help="Ed25519 公钥文件（独立复核方持有）")
    parser.add_argument("--anchor-dir", default="", help=f"锚点目录（默认取 {ANCHOR_DIR_ENV}）")
    parser.add_argument("--json", action="store_true", help="机器可读输出")
    parser.add_argument(
        "--max-unanchored-tail",
        type=int,
        default=None,
        help="策略闸：链尾未锚定的行数超过它就判红（默认 None = 不设限，只看前缀相符）",
    )
    args = parser.parse_args(argv)

    try:
        from app.services.anchor_checkpoint import resolve_anchor_dir

        anchor_dir = resolve_anchor_dir(args.anchor_dir or None)
        public_key = load_anchor_public_key(args.pubkey_file)
        documents = load_documents(anchor_dir)
        settings = get_settings()
        url = settings.database_url
        rows, total, counter, revision = asyncio.run(_db_state(url))
    except (AnchorBlockedError, AnchorVerifyBlockedError) as exc:
        print(f"BLOCKED：{exc}", file=sys.stderr)
        return EXIT_BLOCKED
    except Exception as exc:  # noqa: BLE001 - 连不上库/读不到公钥都是"没法判定"，不是"判定通过"
        print(f"BLOCKED：核验没能跑起来 —— {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_BLOCKED

    verdict = verify(
        documents,
        verify_signature=lambda parsed: parsed.verify_signature(public_key),
        db_event_count=total,
        db_seq_counter=counter,
        db_alembic_revision=revision,
        leaf_rows_by_seq=rows,
    )
    status, conclusion = tail_verdict(verdict, max_unanchored_tail=args.max_unanchored_tail)
    note = custody_note(str(anchor_dir), url)
    payload = {
        "ok": verdict.ok,
        "status": status,
        "blocked": verdict.blocked,
        "fully_anchored": verdict.fully_anchored,
        "frontier_size": verdict.frontier_size,
        "db_event_count": verdict.db_event_count,
        "unanchored_tail": verdict.unanchored_tail,
        "max_unanchored_tail": args.max_unanchored_tail,
        "custody_note": note,
        "conclusion": conclusion,
        "files": sorted(documents),
        "problems": verdict.problems,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    else:
        print(f"锚点目录      : {anchor_dir}")
        # 注意别写 `size_from_filename(n) or -1`：size=0 是合法的锚点起点（空链检查点），
        # 而 0 是假值 —— 那样会把 checkpoint-000000000000.txt 显示成 -1（本轮实测踩过）。
        listed = sorted(n for n in documents)
        print(f"检查点文件    : {len(listed)} 个（{', '.join(listed)}）")
        print(f"前沿 size     : {verdict.frontier_size}  库内条数: {verdict.db_event_count}  未锚尾: {verdict.unanchored_tail}")
        for line in verdict.problems:
            print(f"问题          : {line}")
        print(f"结论          : {conclusion}")
        if note:
            print(f"带外托管      : {note}")

    if status == STATUS_BLOCKED:
        return EXIT_BLOCKED
    if status == STATUS_FAIL:
        return EXIT_FAIL
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
