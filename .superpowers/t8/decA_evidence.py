"""决策 A 的取证脚本：**只读**，可对任意 sqlite 库重复跑。

为什么需要它：改锚当时的读数只落在 `.superpowers/tmp/decA_*.json`（`tmp/` 被 gitignore，
一次 `git clean -dx`（或换机器 clone）就没了），而"库内容没损失"是这次拍板 A 的唯一前提 —— 前提必须任何人随时能重验，
不能只存在于我跑过一遍的那条命令行里。

它证三件事，全部对着**两个文件**各算一遍（改前的带时间戳副本 vs 现在的 data/audit.db）：
  1. 逐表行数（含表数）：除 admin 那一行哈希外，任何计数都不许变；
  2. admin 的口令哈希指纹（哈希列内容的 sha256 前 16 位，**不是口令本身**）：必须**变**，
     因为 A 的内容就是"bootstrap 把不匹配的哈希重写成文件里的口令"；
  3. 口令与库里哈希是否匹配（admin / auditor 各一）：必须**都 True**，
     这就是"改完真能登录"而不是"改完只是没红"。

两个口令都**现读**、绝不打印、绝不写进任何文件，也**不在本脚本里复制字面量**
（演示账号口令的源在 `app/scripts/bootstrap.py` 里；把"证明口令能用"的脚本变成又一份
tracked 副本，等于我自己犯 F-1 那一族要防的错）。

用法：
    .venv/Scripts/python.exe -X utf8 .superpowers/t8/decA_evidence.py <db1> <db2>
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PASSWORD_FILE = REPO / "data" / ".generated_admin_password"
BOOTSTRAP = REPO / "app" / "scripts" / "bootstrap.py"


def demo_password_from_source() -> str:
    """演示账号（auditor）的口令：从 `bootstrap.py` 现读，不在这里复制。"""
    text = BOOTSTRAP.read_text(encoding="utf-8")
    match = re.search(r'demo_password\s*=\s*["\']([^"\']+)["\']', text)
    if match is None:
        raise RuntimeError(f"{BOOTSTRAP} 里找不到 demo_password —— 源改了，本脚本的读法要跟着改")
    return match.group(1)



def _hash_column(conn: sqlite3.Connection) -> str:
    """`users` 里存口令哈希的那一列 —— 本仓开发库实测是 `hashed_password`（PRAGMA 现读）。

    不写死：SQLAlchemy 属性叫 `password_hash`，落库列名却不是它，照属性名写 SQL 会
    `no such column`（我第一次跑就是这样红的）；读到什么用什么，两样都没有就中止并报出实际列。
    """
    columns = [str(row[1]) for row in conn.execute("PRAGMA table_info(users)")]
    for candidate in ("hashed_password", "password_hash"):
        if candidate in columns:
            return candidate
    raise RuntimeError(f"users 表里没有口令哈希列，实际列 = {columns}")


def _hash_fp(conn: sqlite3.Connection, username: str) -> tuple[str, str]:
    column = _hash_column(conn)
    row = conn.execute(f"select {column} from users where username = ?", (username,)).fetchone()
    if row is None or row[0] is None:
        return ("", "")
    stored = str(row[0])
    digest = hashlib.sha256(stored.encode("utf-8")).hexdigest()[:16]
    return (stored, digest)


def _verify(stored: str, candidate: str) -> bool:
    if not stored or not candidate:
        return False
    import bcrypt

    # 与 App 登录路径同一个原语（app/core/security.py:57-63 的 verify_password）；
    # 不直接 import 那个模块，是为了不在"读一个库"的过程中触发 Settings/SECRET_KEY 装载。
    try:
        return bool(bcrypt.checkpw(candidate.encode("utf-8"), stored.encode("utf-8")))
    except Exception:
        return False


def snapshot(db: Path) -> dict[str, object]:
    conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        tables = [
            str(row[0])
            for row in conn.execute(
                "select name from sqlite_master where type='table' and name not like 'sqlite_%' order by name"
            )
        ]
        counts = {name: int(conn.execute(f'select count(*) from "{name}"').fetchone()[0]) for name in tables}
        admin_stored, admin_fp = _hash_fp(conn, "admin")
        auditor_stored, auditor_fp = _hash_fp(conn, "auditor")
        generated = PASSWORD_FILE.read_text(encoding="utf-8").strip() if PASSWORD_FILE.exists() else ""
        return {
            "db": str(db),
            "md5": hashlib.md5(db.read_bytes()).hexdigest(),
            "table_count": len(tables),
            "counts": counts,
            "admin_hash_fp": admin_fp,
            "auditor_hash_fp": auditor_fp,
            "admin_login_matches_generated_password": _verify(admin_stored, generated) if generated else None,
            "auditor_login_matches_demo_password": _verify(auditor_stored, demo_password_from_source()),
        }
    finally:
        conn.close()


def main() -> int:
    if len(sys.argv) != 3:
        print("用法：decA_evidence.py <db1> <db2>", file=sys.stderr)
        return 2
    left, right = Path(sys.argv[1]), Path(sys.argv[2])
    for path in (left, right):
        if not path.exists():
            print(f"[缺文件] {path}", file=sys.stderr)
            return 2
    a, b = snapshot(left), snapshot(right)
    print(json.dumps(a, ensure_ascii=False, sort_keys=True))
    print(json.dumps(b, ensure_ascii=False, sort_keys=True))
    same_counts = a["counts"] == b["counts"]
    print(
        f"表数 {a['table_count']} → {b['table_count']} | 逐表计数完全一致 = {same_counts} | "
        f"md5 改前 {a['md5']} → 改后 {b['md5']} | "
        f"admin 哈希指纹 改前 {a['admin_hash_fp']} 改后 {b['admin_hash_fp']}（必须不同）| "
        f"admin 登录匹配 改前 {a['admin_login_matches_generated_password']} "
        f"改后 {b['admin_login_matches_generated_password']}（必须 False → True）| "
        f"auditor 登录匹配 = {b['auditor_login_matches_demo_password']}"
    )
    # PASS 的含义是"这两个文件确实是决策 A 的前后两半"，不是"库现在是好的"：
    # 改前不匹配（= A 要治的那个病根）、改后匹配、计数一字不差、指纹确实换了。
    ok = bool(
        same_counts
        and a["md5"] != b["md5"]
        and a["admin_hash_fp"] != b["admin_hash_fp"]
        and a["admin_login_matches_generated_password"] is False
        and b["admin_login_matches_generated_password"] is True
        and b["auditor_login_matches_demo_password"] is True
    )
    print("取证判定 =", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
