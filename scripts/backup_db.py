#!/usr/bin/env python
"""R226: 数据库备份脚本 — 每天自动备份,保留 7 天。"""
from __future__ import annotations

import argparse
import gzip
import shutil
import sys
from datetime import datetime
from pathlib import Path


def backup_database(src: Path, backup_dir: Path, compress: bool = True, keep_days: int = 7) -> Path:
    """R226: 备份 SQLite 数据库(支持压缩 + 自动清理过期)。"""
    if not src.exists():
        raise FileNotFoundError(f"源数据库不存在: {src}")
    backup_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = backup_dir / f"audit_{ts}.db"
    if compress:
        dest = dest.with_suffix(".db.gz")
        with src.open("rb") as f_in, gzip.open(dest, "wb", compresslevel=6) as f_out:
            shutil.copyfileobj(f_in, f_out)
    else:
        shutil.copy2(src, dest)
    print(f"✅ 备份完成: {dest} ({dest.stat().st_size / 1024:.1f} KB)")

    # 清理过期
    cleanup_old(backup_dir, keep_days)
    return dest


def cleanup_old(backup_dir: Path, keep_days: int) -> int:
    """R227: 清理 N 天前的备份。"""
    import time
    cutoff = time.time() - keep_days * 86400
    removed = 0
    for p in backup_dir.glob("audit_*.db*"):
        if p.stat().st_mtime < cutoff:
            p.unlink()
            removed += 1
    if removed:
        print(f"🗑️  清理过期备份: {removed} 个")
    return removed


def main() -> int:
    parser = argparse.ArgumentParser(description="审计系统数据库备份")
    parser.add_argument("--src", default="./data/audit.db", help="源数据库路径")
    parser.add_argument("--dest", default="./backups", help="备份目录")
    parser.add_argument("--no-compress", action="store_true", help="禁用压缩")
    parser.add_argument("--keep-days", type=int, default=7, help="保留天数")
    args = parser.parse_args()
    try:
        backup_database(
            src=Path(args.src),
            backup_dir=Path(args.dest),
            compress=not args.no_compress,
            keep_days=args.keep_days,
        )
        return 0
    except Exception as e:
        print(f"❌ 备份失败: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
