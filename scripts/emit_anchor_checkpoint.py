"""出检查点（任务 #24 D1-C 工作项 4 的入口）。

    python scripts/emit_anchor_checkpoint.py --gen-key      # 一次性：在树外生成密钥对
    python scripts/emit_anchor_checkpoint.py                # 出当前链的检查点并落盘

纪律（全部由 `app/services/anchor_checkpoint.py` 把关，这里只负责接线与退出码）：
  * 私钥只来自 `AUDIT_ANCHOR_KEY_FILE`，缺失 ⇒ **BLOCKED（rc=2）**，不退化成"用仓里派生的链密钥签"；
  * 锚点目录与私钥都**禁止**落在仓库工作树里（否则判据的逐文件快照会把它读成名单外副作用）；
  * 成功时打印可 grep 的 `ANCHOR_EMIT ...` 行：盖到哪个 size、root、counter、下次从哪续。

退出码：0 写出成功 / 1 判定红 / 2 BLOCKED（缺密钥、缺目录、库连不上）。
"""

from __future__ import annotations

import argparse
import asyncio
import os
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.services.anchor_checkpoint import (  # noqa: E402
    ANCHOR_DIR_ENV,
    ANCHOR_KEY_FILE_ENV,
    AnchorBlockedError,
    AnchorFilePolicyError,
    AnchorKeyPolicyError,
    AnchorPathPolicyError,
    build_checkpoint_for_db,
    emit_anchor_checkpoint_sync_bytes,
    key_id,
    load_anchor_private_key,
    public_key_of,
    resolve_anchor_dir,
    write_checkpoint,
)

# 三类"策略拒绝"都是 BLOCKED（不是判据红），四类都是 RuntimeError 的后代，逐个列出不猜基类名。
_POLICY_ERRORS = (AnchorBlockedError, AnchorPathPolicyError, AnchorKeyPolicyError, AnchorFilePolicyError)


def _gen_key(key_file: Path) -> int:
    """生成 32 字节种子 + 公钥文件，都落在树外；已存在就拒绝覆盖。"""
    seed = secrets.token_bytes(32)
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    private = Ed25519PrivateKey.from_private_bytes(seed)
    key_file.parent.mkdir(parents=True, exist_ok=True)
    if key_file.exists():
        print(f"BLOCKED：私钥文件已存在，拒绝覆盖 —— {key_file}", file=sys.stderr)
        return 2
    key_file.write_bytes(seed)
    os.chmod(key_file, 0o600)
    pub = key_file.with_suffix(".pub")
    pub.write_text(public_key_of(private), encoding="utf-8", newline="\n")
    print(f"已生成锚点密钥：私钥 {key_file}（0600）/ 公钥 {pub} / kid={key_id(private.public_key())}")
    print("提醒：私钥丢失 = 历史无法再续锚；公钥要分发给独立复核方（不经过这台机器）。")
    return 0


async def _emit(args: argparse.Namespace) -> int:
    # 空串要归一成 None：否则 load_anchor_private_key("") 会被当成"显式传了个空路径"而拒绝看环境变量。
    private = load_anchor_private_key(args.key_file or None)
    anchor_dir = resolve_anchor_dir(args.anchor_dir or None)
    settings = get_settings()
    url = settings.database_url
    connect_args = {"check_same_thread": False, "timeout": 30} if url.startswith("sqlite") else {}
    engine = create_async_engine(url, connect_args=connect_args, pool_pre_ping=True)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        async with factory() as session:
            checkpoint = await build_checkpoint_for_db(session, private_key=private, db_identity=args.db_identity)
            path = write_checkpoint(anchor_dir, checkpoint, private)
    finally:
        await engine.dispose()
    for line in emit_anchor_checkpoint_sync_bytes(checkpoint, private):
        print(line)
    print(f"ANCHOR_EMIT file={path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="给防篡改审计链出一份带外签名检查点")
    parser.add_argument("--gen-key", action="store_true", help="只在树外生成一次性密钥对，不出检查点")
    parser.add_argument("--key-file", default="", help=f"私钥文件（默认取 {ANCHOR_KEY_FILE_ENV}）")
    parser.add_argument("--anchor-dir", default="", help=f"锚点目录（默认取 {ANCHOR_DIR_ENV}）")
    parser.add_argument("--db-identity", default="", help="写进检查点的库标识（脱敏标签，不放连接串本体）")
    args = parser.parse_args(argv)

    if args.gen_key:
        target = Path(args.key_file or os.environ.get(ANCHOR_KEY_FILE_ENV, "").strip())
        if not str(target):
            print(f"BLOCKED：--gen-key 需要 {ANCHOR_KEY_FILE_ENV} 或 --key-file 指定落点", file=sys.stderr)
            return 2
        try:
            from app.services.anchor_checkpoint import ensure_outside_repo_tree

            ensure_outside_repo_tree(target.parent if target.suffix else target.parent, "锚点私钥")
        except AnchorPathPolicyError as exc:
            print(f"BLOCKED：{exc}", file=sys.stderr)
            return 2
        return _gen_key(target)

    try:
        return asyncio.run(_emit(args))
    except _POLICY_ERRORS as exc:  # 缺密钥 / 路径在树内 / 命中派生密钥 —— 都是 BLOCKED，不是绿也不是红
        print(f"BLOCKED：{exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001 - 连不上库等运行故障要点名成因，不许裸 traceback 冒充判定
        print(f"FAIL：出检查点没完成 —— {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
