#!/usr/bin/env python
"""R226: 数据库备份脚本 — 每天自动备份,保留 7 天。

2026-10-25（D4）改了性质：原来这里是 `shutil.copy2(src, dest)`，而本库跑在 WAL 模式下
（`app/infrastructure/database.py:67`），未回写的写在 `audit.db-wal` 里 —— 系统一边跑
一边备份会**静默少备数据**，还照样打印「✅ 备份完成 (8000.0 KB)」。副本库实测：
源 40 行、备份件 0 行（连表结构都不在主文件里），而备份件自己 `quick_check=ok`、
防篡改链校验 `ok=true` —— 一道都不会响。现在改两件事：
① 用 SQLite 在线备份 API 取**一致快照**（WAL 里的写也在内，且不需要停服）；
② 备份完自己验一遍，并把"源/备份件"的行数对照打进输出，让运维看得见它验了什么。
"""
from __future__ import annotations

import argparse
import gzip
import re
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path


class BackupVerificationError(RuntimeError):
    """备份件与源库对不上时抛 —— 宁可失败，也不要产出一个"看起来成功"的残缺备份。"""


#: SQLite 合法标识符的保守形状（表名只能长这样）。名字是从**被备份的那个库**的
#: sqlite_master 里读出来的 —— 一个能改表名的账号本来就能做别的事，但把"只数我自己
#: 认识的形状"写死在这里，可以省掉一次字符串拼 SQL 的判断负担，也让下面那条 nosec 站得住。
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _quote(name: str) -> str:
    if not _IDENT.match(name):
        raise ValueError(f"表名形状不认识，拒绝拼这条计数 SQL: {name!r}")
    return '"' + name.replace('"', '""') + '"'


def _table_counts(con: sqlite3.Connection) -> dict[str, int]:
    """逐表数行数。虚拟表/损坏表数不动就跳过，不让它把整次备份拖成失败。"""
    names = [
        str(r[0])
        for r in con.execute(
            "select name from sqlite_master where type='table' and name not like 'sqlite_%'"
        )
    ]
    counts: dict[str, int] = {}
    for n in names:
        try:
            # B608 的文本命中在这里，但表名已用 _IDENT 卡成 `[A-Za-z_][A-Za-z0-9_]*`
            # 且再包双引号：既无引号逃逸空间，也无法拼进任何关键字。
            query = f'select count(*) from {_quote(n)}'  # nosec B608
            counts[n] = int(con.execute(query).fetchone()[0])
        except sqlite3.OperationalError:
            continue
    return counts


def _open_source_ro(src: Path) -> sqlite3.Connection:
    """只读打开源库：**绝不**让备份这件事去改动生产库。

    普通 `sqlite3.connect(src)` 在最后一个连接关闭时会顺手做一次 WAL checkpoint，
    那是备份工具在替被备份的系统写文件 —— 不该发生。`mode=ro` 同时保证这里看到的
    是含 WAL 的当前状态，不是主文件的旧快照。
    """
    return sqlite3.connect(f"file:{src.resolve().as_posix()}?mode=ro", uri=True)


def backup_database(src: Path, backup_dir: Path, compress: bool = True, keep_days: int = 7) -> Path:
    """R226: 备份 SQLite 数据库（一致快照 + 自校验 + 压缩 + 自动清理过期）。"""
    if not src.exists():
        raise FileNotFoundError(f"源数据库不存在: {src}")
    backup_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    final = backup_dir / f"audit_{ts}.db"
    if compress:
        final = final.with_suffix(".db.gz")
    # 快照先落一个未压缩的中间件：gzip 只能压"已经写全"的东西，
    # 而且万一校验失败，要删的是这个中间件，不是已经报给运维的成品。
    payload = backup_dir / f"audit_{ts}.db.snapshot.part"

    src_con = _open_source_ro(src)
    dst_con = sqlite3.connect(str(payload))
    before: dict[str, int] = {}
    after: dict[str, int] = {}
    try:
        before = _table_counts(src_con)
        src_con.backup(dst_con)  # 在线备份：一致快照，未 checkpoint 的 WAL 内容也在内
        after = _table_counts(src_con)
    finally:
        src_con.close()
        dst_con.close()

    verify_con = sqlite3.connect(f"file:{payload.resolve().as_posix()}?mode=ro&immutable=1", uri=True)
    try:
        got = _table_counts(verify_con)
    finally:
        verify_con.close()

    # 备份件是"备份那一刻"的快照，所以它的每张表行数必须落在 [备份前, 备份后] 之间。
    # 严格相等会误报：源库在被备的同时还在写。少了就是真少（WAL 那批没带上的形状），
    # 多了不可能（快照不会凭空长行）。
    problems = [
        f"{name}: 备份件 {got.get(name, 0)} 行 < 备份前源库 {n} 行"
        for name, n in before.items()
        if got.get(name, 0) < n
    ]
    if problems:
        payload.unlink(missing_ok=True)
        raise BackupVerificationError(
            "备份自校验失败，成品已丢弃（不会留下一个报成功却没备全的文件）：\n  "
            + "\n  ".join(problems)
        )

    if compress:
        with payload.open("rb") as f_in, gzip.open(final, "wb", compresslevel=6) as f_out:
            shutil.copyfileobj(f_in, f_out)
        payload.unlink()
    else:
        payload.rename(final)

    # 输出必须让运维能自己判断"备全了没有"：原来这里只有一行「✅ 备份完成 (N KB)」，
    # 而文件大小与完整性无关 —— 一把 0 行的备份照样报 8000.0 KB。
    print(
        f"✅ 备份完成: {final} ({final.stat().st_size / 1024:.1f} KB) | "
        f"覆盖 {len(got)} 张表 | 源行数(快照前)={sum(before.values())} "
        f"备份件行数={sum(got.values())} 源行数(快照后)={sum(after.values())}"
    )
    print(
        "   逐表对照(源→备份件): "
        + ", ".join(f"{name} {before.get(name, 0)}→{got.get(name, 0)}" for name in sorted(before))
    )

    cleanup_old(backup_dir, keep_days)
    return final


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
