#!/usr/bin/env python3
"""OPERATIONS §0 的一条"照 §1 手敲起不来"读数，取的是**不调 uvicorn 的那一半**。

为什么不直接 `python -m app.main`：那是真人会敲的那一条，但它在策略函数之后就要
`uvicorn.run(...)` 绑 **:8000**（HUSH 的 R-H42 明令保留端口），而且 `app/main.py:57-58`
会在 startup 里调 `ensure_default_admin` —— A/B/C 未拍板之前那一次启动会重写
`data/audit.db` 里 admin 的哈希。所以这里**只**把策略函数请出来：
读同一个 `.env`、走同一个 `resolve_worker_count`，异常文本与真人看到的那一句逐字相同，
但不绑端口、不 startup、不开库。
本脚本前后各取一次 `data/audit.db` 家族与两个指针文件的指纹，证明它自己也没写脏。
"""
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

REPO = Path(r"D:/工作/audit")


def digest(path: Path) -> str:
    if not path.exists():
        return "<absent>"
    return hashlib.md5(path.read_bytes()).hexdigest() + f"/{path.stat().st_size}B"


def snapshot() -> dict[str, str]:
    names = ["data/audit.db", "data/audit.db-wal", "data/audit.db-shm",
             "data/.generated_admin_password", "data/.secret_key"]
    return {n: digest(REPO / n) for n in names}


def shape(path: Path) -> str:
    """只报**长度与形状**，绝不打印值（凭据不进任何工件；OPERATIONS 与报告同一条规矩）。
    特别地：不打印前若干字符 —— 那枚陈旧值是随机串，前 5 个字符就已经是凭据的一部分。"""
    if not path.exists():
        return "<absent>"
    text = path.read_text(encoding="utf-8", errors="replace").strip()
    return (f"len={len(text)} 是否带 Hush-dev@ 前缀={text.startswith('Hush-dev@')}"
            f"（值不打印）")


def main() -> int:
    before = snapshot()
    print("== 运行前指纹 ==")
    for key, value in before.items():
        print(f"  {key}: {value}")
    print(f"== 本机两个指针文件的形状 ==\n  .generated_admin_password: {shape(REPO / 'data/.generated_admin_password')}")
    print(f"  .secret_key: {shape(REPO / 'data/.secret_key')}")

    # 与真人同一个 .env（DATABASE_URL 例外：显式改指副本，任何意外都不许落到原件上）
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{REPO / '.superpowers/tmp/t8/doc-copy.db'}"
    sys.path.insert(0, str(REPO))
    from app.core.config import get_settings  # noqa: E402
    from app.main import resolve_worker_count  # noqa: E402

    settings = get_settings()
    print("== 读到的配置（来自本机 .env）==")
    print(f"  env={settings.env!r} debug={settings.debug!r} workers={settings.workers!r} "
          f"is_sqlite={settings.is_sqlite}")
    print(f"  database_url(本次注入)={settings.database_url}")
    try:
        resolved = resolve_worker_count(settings)
        print(f"  resolve_worker_count -> {resolved}（**没有**拒绝）")
    except Exception as exc:  # noqa: BLE001 - 这条要的就是拒绝文本本身
        print(f"  resolve_worker_count -> {type(exc).__name__}:")
        print("  " + str(exc).replace("\n", "\n  "))
    after = snapshot()
    print("== 运行后指纹 ==")
    drift = {k: (before[k], after[k]) for k in before if before[k] != after[k]}
    print("  与运行前一致" if not drift else f"  !!! 漂移: {drift}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
