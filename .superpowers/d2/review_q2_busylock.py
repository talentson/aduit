"""D2 复审 Q2：SQLite 上**真**写-写撞车时，输的那一方到底拿到什么？

`_approve_cas` 的 docstring 说「输的一方 `rowcount=0`，在两个引擎上都成立
（…… SQLite 靠单写者）」。这句话把两件事混成一件：

  * 「谓词在新值上重判」——SQLite 的 UPDATE 是语句级原子，重判确实发生；
  * 「输的一方拿到 rowcount=0」——它**不是**撞车时的第一响应。撞车时第二条写者
    先在库端的写锁上**阻塞**（本项目每个连接都执行 `PRAGMA busy_timeout=30000`，
    `app/infrastructure/database.py:71`），阻塞到对方提交之后才执行、才可能拿到 0。

所以真正的可证伪问题是：**阻塞时间超过 busy_timeout 时，本应 409 的那一趟会变成什么？**

本实验室用另一个**进程**（不是同一个 asyncio 循环里的两次交错）在副本库上开一个
写事务并握着不放，同时在服务端发真请求，量三种情形：

  A  holder 只改 title（不碰 reviewed），握 8 秒后提交  → 请求该等得起，最终 200
  B  holder 直接把这行批成别人的（reviewed=1 / reviewed_by=HOLDER）握 8 秒后提交 →
     请求等完之后谓词在新值上重判，该拿到 rowcount=0 并响亮地 409
  C  holder 握 **35 秒**（> busy_timeout 30s）后提交 → 请求会怎样？

只碰 hush 的 scratch 副本。
跑法：.venv/Scripts/python.exe -X utf8 .superpowers/d2/review_q2_busylock.py
"""
from __future__ import annotations

import contextlib
import sqlite3
import sys
import threading
import time
import traceback
import uuid
from pathlib import Path

REPO = Path(r"D:/工作/audit")
for _p in (str(REPO), str(REPO / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import httpx  # noqa: E402
import hush_server as hs  # noqa: E402


def say(line: str = "") -> None:
    print(line, flush=True)


def hold_write(db: Path, fid: str, sql: str, hold_s: float, box: dict, extra: tuple = ()) -> None:
    """另开一个**连接**（等效于另一个进程握锁；aiosqlite 每连接一线程，锁本来就是库级的）。"""
    c = sqlite3.connect(str(db), timeout=5)
    try:
        c.isolation_level = None
        c.execute("begin immediate")
        t0 = time.time()
        c.execute(sql, tuple(extra) + (fid,))
        box["acquired_at"] = round(time.time() - t0, 2)
        box["acquired"] = True
        time.sleep(hold_s)
        c.execute("commit")
        box["released_at"] = round(time.time() - t0, 2)
    except Exception as e:  # noqa: BLE001
        box["error"] = f"{type(e).__name__}: {e}"
    finally:
        box["done"] = True
        c.close()


def fire(base: str, tok: str, fid: str, box: dict) -> None:
    t0 = time.time()
    try:
        r = httpx.post(f"{base}/api/v1/findings/{fid}/review",
                       headers={"Authorization": f"Bearer {tok}"},
                       json={"reviewed": True}, timeout=180)
        body = r.text[:200].replace("\n", " ")
        box.update(status=r.status_code, secs=round(time.time() - t0, 2), body=body)
    except Exception as e:  # noqa: BLE001
        box.update(status="EXC", secs=round(time.time() - t0, 2), body=f"{type(e).__name__}: {e}"[:200])


def fresh_finding(db: Path, pid: str, creator: str) -> str:
    c = sqlite3.connect(str(db), timeout=60)
    c.execute("PRAGMA busy_timeout=60000")
    try:
        cols = [r[1] for r in c.execute('PRAGMA table_info("audit_findings")').fetchall()]
        strict = [r[1] for r in c.execute('PRAGMA table_info("audit_findings")').fetchall()
                  if r[3] == 1 and r[4] is None and r[1] != "id"]
        fid = str(uuid.uuid4())
        vals = {"id": fid, "project_id": pid, "module": "d2rev", "kind": "detection",
                "title": "Q2 撞车实验", "severity": "high", "detail_json": "{}",
                "source": "rule_engine", "llm_provider": "none", "reviewed": 0,
                "reviewed_by": None, "reviewed_at": None, "created_by": creator,
                "created_at": "2026-10-24 00:00:00"}
        for col in strict:
            vals.setdefault(col, "d2rev")
        vals["created_at"] = "2026-10-24 00:00:00"
        keys = [k for k in vals if k in cols]
        c.execute(f'insert into audit_findings ({",".join(chr(34) + k + chr(34) for k in keys)})'
                  f' values ({",".join("?" * len(keys))})', [vals[k] for k in keys])
        c.commit()
        return fid
    finally:
        c.close()


def read(db: Path, sql: str, params: tuple = ()) -> object:
    c = sqlite3.connect(str(db), timeout=60)
    c.execute("PRAGMA busy_timeout=60000")
    try:
        r = c.execute(sql, params).fetchone()
        return r[0] if r else None
    finally:
        c.close()


def main() -> int:
    scratch = hs.make_scratch_dir("d2revQ2-" + time.strftime("%Y%m%d-%H%M%S"))
    pw = hs.new_admin_password()
    started = False
    try:
        with hs.server_session(scratch_dir=scratch, admin_password=pw) as h:
            started = True
            base, db = h.base_url, h.db_path
            say(f"[服务] {base} 副本={db}")
            tok = httpx.post(f"{base}/api/v1/auth/login", json={"username": "admin", "password": pw},
                             timeout=60).json()["data"]["access_token"]
            me = httpx.get(f"{base}/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"},
                           timeout=30).json()
            admin_id = str(me["data"]["id"])
            auditor = str(read(db, "select id from users where role='auditor' limit 1") or "no-aud")
            pid = str(read(db, "select id from projects limit 1") or "d2rev-q2")
            say(f"[身份] 复核人=admin（不是结论产出者，避开 403），产出者={auditor[:8]}…")

            cases = [
                ("A 握写锁 8s，只改 title（与复核无关的写）",
                 "update audit_findings set title=? where id=?", 8.0, ("被外部改过的标题",)),
                ("B 握写锁 8s，并把这行批成 HOLDER（真撞车）",
                 "update audit_findings set reviewed=1, reviewed_by='HOLDER', reviewed_at='2026-01-01 00:00:00' where id=?",
                 8.0, ()),
                ("C 握写锁 35s（> busy_timeout=30000ms）再提交",
                 "update audit_findings set reviewed=1, reviewed_by='HOLDER35', reviewed_at='2026-01-01 00:00:00' where id=?",
                 35.0, ()),
            ]
            only = set(int(x) for x in sys.argv[1:]) if len(sys.argv) > 1 else None
            for ci, (title, sql, hold_s, extra_params) in enumerate(cases):
                if only and ci not in only:
                    continue
                fid = fresh_finding(db, pid, auditor)
                hbox: dict = {}
                th = threading.Thread(target=hold_write, args=(db, fid, sql, hold_s, hbox, extra_params))
                th.start()
                while not hbox.get("acquired"):
                    time.sleep(0.05)
                    if hbox.get("done"):
                        break
                say(f"\n===== {title} =====")
                say(f"  [锁] 外部连接已握上（{hbox.get('acquired_at')}s 拿到）")
                hbox["acquired"] = False
                fbox: dict = {}
                fth = threading.Thread(target=fire, args=(base, tok, fid, fbox))
                t_fire = time.time()
                fth.start()
                time.sleep(1.5)          # 确保请求已经落在锁上
                say(f"  [中途 1.5s] 服务侧还没返回（这是常态：它在等库的写锁）")
                fth.join(timeout=200)
                say(f"  [请求] status={fbox.get('status')} 用时={fbox.get('secs')}s "
                    f"（从发起到返回；其中约 {hold_s}s 在等锁）")
                say(f"  [响应体前 700 字] {str(fbox.get('body'))[:700]}")
                say(f"  [库里] reviewed={read(db, 'select reviewed from audit_findings where id=?', (fid,))}"
                    f" 归属={read(db, 'select reviewed_by from audit_findings where id=?', (fid,))}"
                    f" 链事件={read(db, 'select count(*) from audit_events where action=?', ('finding_reviewed',))}")
                if "error" in hbox:
                    say(f"  [外部握锁连接自己的报错] {hbox['error']}")
                th.join(timeout=30)

            say("\n[服务日志尾部 20 行]")
            log = scratch / "server.log"
            if log.exists():
                say("\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-20:]))
    except Exception:
        say("实验室自己出错（不是产品结论）：")
        traceback.print_exc()
        return 1
    finally:
        if started:
            with contextlib.suppress(Exception):
                hs.remove_scratch_dir(scratch, timeout_s=120)
    return 0


if __name__ == "__main__":
    sys.exit(main())
