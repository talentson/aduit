r"""防篡改审计链的引擎版（M4 遗留件，spec §5"哈希链共存"那条）。

移植的是 `app/services/chain_audit.py` 的三条约定，不是它的 shell —— 那三条每一条都是
别处踩过坑之后写下来的，照抄会丢东西：

1. **naive-UTC 规范化**：写入侧带时区、读回侧不带，两边的 `isoformat()` 不相等，
   不规范化就"校验必然全红"（平台侧 R2）。
2. **`prev_hash` 指向"`seq-1` 那一行"**，不是"我写入时读到的最后一行"。并发追加时后者会
   指错，链会断在中间而不是结尾（平台侧批 1）。
3. **hash 先空后回填**：摘要的输入里含 `prev_hash`，而 `prev_hash` 要等这一行的 seq 定下来
   才知道 —— 所以 INSERT 之后必须再 UPDATE 一次；任何"一次写全"的写法都算不出正确摘要。

摘要体（body）沿用平台侧同一份契约：**11 个字段、同一顺序、JSON 紧凑数组**
（`seq, ts, action, user_id, username, resource, path, method, status_code, payload_json, prev_hash`）。
不用 `|`.join：平台侧实测过 `username="a|b", resource="c"` 与 `username="a", resource="b|c"`
拼出**同一个串** —— 那是"不改摘要地搬内容"，防篡改原语内部就漏了。

密钥：`AUDIT_CHAIN_SECRET` 环境变量，空值一律拒（`secret=""` 正是平台侧 `app/security/audit.py`
那条链形同虚设的原因）。平台侧那把是从母密钥按用途派生的（域分离：泄漏 JWT 签名密钥不该
连带能重签审计链）；**引擎侧没有第二个密钥消费者**（没有 JWT、没有 Fernet），所以这里直接
用环境变量本身，不假装还有一层派生 —— 将来引擎若开始用别的秘密，这笔账要重新算。

`seq` 用 `INTEGER PRIMARY KEY AUTOINCREMENT`（spec §5.1 第 3 条改判）：取号发生在 INSERT
内部，配合 `BEGIN IMMEDIATE` 的单写者串行化，"取号→读前驱→INSERT→回填"整段是一个事务。

退出码 {0,1,2,3}：0 链完好 / 1 链断（report 点名到 seq）/ 2 用法或装置不可用 / 3 业务根缺失。
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import sqlite3
import sys
from datetime import datetime, UTC
from pathlib import Path

from auditengine import db, lib

SECRET_ENV = "AUDIT_CHAIN_SECRET"
FIELDS = ("seq", "ts", "action", "user_id", "username", "resource", "path",
          "method", "status_code", "payload_json", "prev_hash")
REASON_SEQ_GAP = "seq_gap"
REASON_PREV_MISMATCH = "prev_hash_mismatch"
REASON_HASH_MISMATCH = "hash_mismatch"
REASON_SUSPECTED_KEY_CHANGE = "suspected_key_change"


class ChainError(Exception):
    """链用不起来：密钥没给、库没迁移、表不存在。"""


def resolve_secret(secret=None) -> str:
    value = (os.environ.get(SECRET_ENV) if secret is None else secret) or ""
    if not value.strip():
        raise ChainError(
            f"审计链密钥为空（{SECRET_ENV} 未设或为空）—— HMAC 形同虚设，"
            "宁可不做链，也不做一条能被人随意重签的链")
    return value


def _ts_canonical(ts) -> str:
    if ts is None:
        return ""
    if isinstance(ts, str):
        return ts
    return ts.replace(tzinfo=None).isoformat() if ts.tzinfo else ts.isoformat()


def _hash_field(value):
    """单字段进摘要的表示：`None` 保持 `None`（JSON `null`），其余字符串化。

    平台侧把 `_s(None) == _s("")` 当成缺陷改掉：那让"把一列改成 NULL"与"把一列改成空串"
    算出同一个摘要。引擎这边的列大多是 NOT NULL DEFAULT ''，但读回来的行仍可能有 None
    （比如 `prev_hash` 回填之前的那一瞬），所以这条纪律照搬。
    全函数性质必须保住：校验器对任何脏数据都要给出"这一行断了"的结论，绝不能自己抛。
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        return _ts_canonical(value)
    return value if isinstance(value, str) else str(value)


def row_hash(row, secret: str) -> str:
    """`row` 是按 `FIELDS` 顺序取出的元组（或 dict）。摘要体 = JSON 紧凑数组。"""
    values = [row.get(k) for k in FIELDS] if isinstance(row, dict) else list(row)
    if len(values) != len(FIELDS):
        raise ChainError(f"摘要契约是 {len(FIELDS)} 个字段，拿到 {len(values)} 个 —— "
                         "少一个字段就有一列不受保护，多一个字段就等于换了一次编码")
    body = json.dumps([_hash_field(v) for v in values],
                      ensure_ascii=False, separators=(",", ":"))
    return hmac.new(secret.encode(), body.encode("utf-8"), hashlib.sha256).hexdigest()


def _now() -> str:
    """naive UTC 的 isoformat —— 存的就是规范化后的形状，读回来不必再规范一次。"""
    return datetime.now(UTC).replace(tzinfo=None).isoformat(timespec="seconds")


TS_SHAPE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$")


def _check_ts_shape(ts: str) -> str:
    """写侧就钉死形状：只收 naive UTC 的 `YYYY-MM-DDTHH:MM:SS`。

    平台侧 R2 那类"全链红"的成因是写入侧带时区、读回侧不带，两边 `isoformat()` 不同。
    引擎这边的列是 TEXT，哈希又是按**落库的那串文本**算的，所以写读天然一致；但一旦有人
    从别处塞进 `+08:00` 或毫秒尾巴，同一时刻就会有多种可存形状，校验器迟早对不上。
    与其在算哈希时偷偷规范（那等于替调用方改数据），不如在入口响亮拒绝。
    """
    if not TS_SHAPE.match(ts or ""):
        raise ChainError(
            f"审计链只收 naive UTC 的时间戳（YYYY-MM-DDTHH:MM:SS），拿到的是 {ts!r}；"
            "带偏移量或毫秒的形状会让同一时刻有多种存法，链迟早对不上")
    return ts


def _stamp(ts=None) -> str:
    """把调用方给的时间（或"现在"）折成唯一可存形状，再验形状。

    给 `datetime` 时先规范成 naive UTC —— 平台侧 R2 的坑就在这：tz-aware 与 naive 的
    `isoformat()` 差一个偏移量，摘要就对不上。给字符串时不猜、不改，形状不对就拒。
    """
    if ts is None:
        return _now()
    if isinstance(ts, datetime):
        # 不用 `isoformat()`：它在秒恰好为 0 时会省掉 `:SS`（`2026-11-04T09:42`），
        # 那样"同一时刻"就有了两种可存形状，摘要迟早对不上。形状在这里一次定死。
        aware = ts.astimezone(UTC) if ts.tzinfo else ts
        return aware.strftime("%Y-%m-%dT%H:%M:%S")
    return _check_ts_shape(ts)


def append(conn, action, *, user_id="", username="", resource="", path="",
           method="", status_code=0, payload_json="", secret=None, ts=None) -> int:
    """在**一个 `BEGIN IMMEDIATE` 事务**里追加一行并把链续上；返回它的 seq。

    顺序只能是：取号（INSERT 自带）→ 读 seq-1 的 hash → 回填 prev_hash+hash。
    `BEGIN IMMEDIATE` 让并发进程在这一段上串行 —— SQLite 的跨进程锁就在这一层，
    不在"我记得先读后写"这种自觉上。
    """
    key = resolve_secret(secret)
    if not db.table_columns(conn, "audit_events"):
        raise ChainError("库里没有 audit_events 表；先跑 engine migrate")
    stamp = _stamp(ts)
    conn.execute("BEGIN IMMEDIATE")
    try:
        cur = conn.execute(
            "INSERT INTO audit_events (ts, action, user_id, username, resource, path, "
            "method, status_code, payload_json, prev_hash, hash) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (stamp, action, user_id, username, resource, path, method,
             status_code, payload_json, "", ""))
        seq = int(cur.lastrowid)
        prev = conn.execute(
            "SELECT hash FROM audit_events WHERE seq=?", (seq - 1,)).fetchone()
        prev_hash = prev[0] if prev else ""
        # 摘要里的 ts 必须与落库那一列同值：再取一次"现在"来算摘要，读回校验时就会
        # 因为 ts 不同而全行 hash_mismatch —— 那是自毁式的假红，不是任何人的过错。
        stored = conn.execute(
            "SELECT ts, action, user_id, username, resource, path, method, status_code, "
            "payload_json FROM audit_events WHERE seq=?", (seq,)).fetchone()
        digest = row_hash([seq] + list(stored) + [prev_hash], key)
        conn.execute("UPDATE audit_events SET prev_hash=?, hash=? WHERE seq=?",
                     (prev_hash, digest, seq))
        conn.commit()
        return seq
    except Exception:
        conn.rollback()
        raise


def verify(conn, secret=None) -> tuple[int, list[tuple[int, str]]]:
    """走一遍链；返回 `(链长, [(seq, 原因)])`。原因空表就是"链完好"。

    校验器**不许抛**：有人把 NOT NULL 列硬塞成 NULL、或 status_code 里塞了非数字，
    这些都该得到"这一行断了"的结论，而不是 traceback。
    """
    key = resolve_secret(secret)
    rows = conn.execute(
        "SELECT seq, ts, action, user_id, username, resource, path, method, "
        "status_code, payload_json, prev_hash, hash FROM audit_events ORDER BY seq"
    ).fetchall()
    problems = []
    expect = 1
    prev_hash = ""
    for row in rows:
        seq, stored_hash = row[0], row[11]
        body = list(row[:10]) + [row[10]]        # 前 10 列 + prev_hash，seq 在最前
        if seq != expect:
            problems.append((seq, REASON_SEQ_GAP))
        if row[10] != prev_hash:
            problems.append((seq, REASON_PREV_MISMATCH))
        try:
            want = row_hash(body, key)
        except Exception as exc:                  # 脏数据也不能让校验器崩
            problems.append((seq, f"hash_undecodable:{type(exc).__name__}"))
            expect, prev_hash = seq + 1, stored_hash
            continue
        if want != stored_hash:
            problems.append((seq, REASON_HASH_MISMATCH))
        expect, prev_hash = seq + 1, stored_hash
    if not rows:
        return 0, []
    hashes_bad = [s for s, r in problems if r == REASON_HASH_MISMATCH]
    chaining_ok = not any(r in (REASON_SEQ_GAP, REASON_PREV_MISMATCH)
                          for _s, r in problems)
    if len(rows) >= 2 and len(hashes_bad) == len(rows) and chaining_ok:
        # 每一行摘要都不符、而链接关系完好 —— 这更像换了密钥，而不是有人改了内容。
        # 报成一个原因而不是 N 条 hash_mismatch：否则"密钥错了"与"整链被改写"在报告里
        # 长得一模一样，读的人不知道该往哪边查。
        #
        # 但**单行链一律不这么归因**（CLI 判据实测到这条）：只有一行时"每行摘要都不符"
        # 与"这一行被改写"无法区分，此时更该说的是篡改 —— 把可疑降级成"换密钥了吧"
        # 正是最省事的那种自我安慰。
        return len(rows), [(rows[0][0], REASON_SUSPECTED_KEY_CHANGE)]
    return len(rows), problems


def verify_root(root) -> tuple[int, list[tuple[int, str]]]:
    root = Path(root)
    if not db.db_path(root).is_file():
        raise ChainError(f"台账库不存在：{db.db_path(root)}；先跑 engine import-csv")
    conn = db.connect(root)
    try:
        db.migrate(conn)
        return verify(conn)
    finally:
        conn.close()


# ---------------------------------------------------------------------------- CLI

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="audit engine events (hash chain)")
    parser.add_argument("--root", default=None, help="business root (default: AUDIT_ROOT)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    ver = sub.add_parser("verify", help="walk the chain and report breaks")
    ver.add_argument("--json", action="store_true", help="machine-readable summary")
    app = sub.add_parser("append", help="append one event (testing aid, not a business write)")
    app.add_argument("--action", required=True)
    app.add_argument("--payload", default="")
    args = parser.parse_args(argv)
    try:
        root = lib.resolve_root(args.root)
    except lib.RootMissing as exc:
        p = lib.report_error(exc, args.root)
        print(f"error: business root missing; detail={p.name}", file=sys.stderr)
        return 3
    try:
        if args.cmd == "append":
            conn = db.connect(root)
            db.migrate(conn)
            try:
                seq = append(conn, args.action, payload_json=args.payload)
            finally:
                conn.close()
            print(f"events append ok seq={seq}")
            return 0
        count, problems = verify_root(root)
    except (ChainError, ValueError, sqlite3.Error) as exc:
        p = lib.report_error(exc, args.root)
        print(f"error: events rejected; detail={p.name}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"rows": count,
                          "problems": [{"seq": s, "reason": r} for s, r in problems]},
                         ensure_ascii=False))
    else:
        print(f"events rows={count} breaks={len(problems)}")
        for seq, reason in problems[:20]:
            print(f"  seq={seq} reason={reason}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
