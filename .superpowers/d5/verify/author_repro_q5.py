"""我（作者）自己复现复审 Q5 的那一条：并发写者持锁时，被拒自批的独立留痕会不会**静默丢掉**。

只做一件事：在一次性副本库上起一个服务，另开一个连接 `begin immediate` 握住写锁 35 秒
（> `busy_timeout=30000`，`app/infrastructure/database.py:71`），期间发一次必然 403 的
自批请求，然后看三件事：状态码、耗时、链上 `finding_review_denied` 有没有那一行。
执行状态（老实写，别让下一个读的人以为它有读数）：
  本文件到 2026-10-25 这一轮结束时**没有执行记录** —— 我实际用来量"最坏等待"的是另一条
  一次性用例（跑完即删，逐字读数在 `.superpowers/evidence/d5_lock_budget_lab.txt`：
  `held_lock_for=100s status=200 waited=97.69s trail='degraded'`）。
  它的价值是**证的不是同一件事**：那条测登出，这一条测"被拒自批"那一支在 >busy_timeout
  持锁下会不会静默丢掉痕迹。所以别把 97.69s 当成这条的输出。
  要跑：`.venv/Scripts/python.exe -X utf8 .superpowers/d5/verify/author_repro_q5.py`
  （它要起真服务 + 拷一次性副本库，与 HUSH 同一套前置；本机 `data/audit.db` 在跑，
   但**绝不许**拿原件当靶 —— 见 CLAUDE.md 的硬约束。）
"""

from __future__ import annotations

import sqlite3
import sys
import threading
import time
from pathlib import Path

REPO = Path(r"D:/工作/audit")
for p in (str(REPO), str(REPO / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

import httpx  # noqa: E402
import hush_server as hs  # noqa: E402


def hold(db: Path, seconds: float, box: dict) -> None:
    con = sqlite3.connect(str(db), timeout=2)
    con.isolation_level = None
    try:
        con.execute("begin immediate")
        con.execute("update audit_seq_counter set value = value where name = 'audit_events'")
        box["held"] = True
        time.sleep(seconds)
    except Exception as exc:  # noqa: BLE008
        box["error"] = f"{type(exc).__name__}: {exc}"[:120]
    finally:
        box["done"] = True
        with_suppress = __import__("contextlib").suppress(Exception)
        with with_suppress:
            con.execute("commit")
        con.close()


def main() -> int:
    scratch = hs.make_scratch_dir("d5rev-mine-" + time.strftime("%Y%m%d-%H%M%S"))
    pw = hs.new_admin_password()
    try:
        with hs.server_session(scratch_dir=scratch, admin_password=pw) as h:
            base, db = h.base_url, h.db_path
            tok = httpx.post(f"{base}/api/v1/auth/login",
                             json={"username": "admin", "password": pw}, timeout=60).json()
            tok = str(tok["data"]["access_token"])
            me = httpx.get(f"{base}/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"},
                           timeout=30).json()["data"]
            admin_id = str(me["id"])
            pid = str(httpx.post(f"{base}/api/v1/projects/", headers={"Authorization": f"Bearer {tok}"},
                                 json={"name": "D5 复审自证项目"}, timeout=60).json()["data"]["id"])
            con = sqlite3.connect(str(db), timeout=30)
            con.isolation_level = None
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("update audit_findings set project_id=project_id where 1=0")
            con.close()
            # 用产品写路径造一条"产出者就是 admin"的高危结论（走服务内部函数，绕开端点的 403 前置）
            fid = _seed_finding(db, pid, admin_id)

            def denied(box: dict) -> None:
                t0 = time.time()
                try:
                    r = httpx.post(f"{base}/api/v1/findings/{fid}/review",
                                   headers={"Authorization": f"Bearer {tok}"},
                                   json={"reviewed": True}, timeout=180)
                    box.update(code=r.status_code, secs=round(time.time() - t0, 2))
                except Exception as exc:  # noqa: BLE008
                    box.update(code="EXC", secs=round(time.time() - t0, 2), err=str(exc)[:120])

            print("[对照] 无人持锁时的一次 403")
            ctrl: dict = {}
            denied(ctrl)
            print(f"   status={ctrl.get('code')} 用时={ctrl.get('secs')}s "
                  f"denied行数={_count(db, fid)}")

            print("\n[实验] 另一个连接握住链的写锁 35 秒（> busy_timeout=30000），期间发同一次 403")
            box: dict = {}
            th = threading.Thread(target=hold, args=(db, 35.0, box))
            th.start()
            while not box.get("held") and not box.get("done"):
                time.sleep(0.05)
            rbox: dict = {}
            t2 = threading.Thread(target=denied, args=(rbox,))
            t2.start()
            time.sleep(2.0)
            t2.join(timeout=180)
            th.join(timeout=60)
            print(f"   status={rbox.get('code')} 用时={rbox.get('secs')}s "
                  f"denied行数={_count(db, fid)}  握锁侧={box.get('error', 'ok')}")
            print("\n判读：如果第二次的 denied 行数没有 +1，而状态码仍是 403，"
                  "那就是『403 照样答复、留痕静默丢失』——复审 Q5 的形状。")
    finally:
        with __import__("contextlib").suppress(Exception):
            hs.remove_scratch_dir(scratch, timeout_s=120)
    return 0


def _seed_finding(db: Path, pid: str, admin_id: str) -> str:
    import uuid

    con = sqlite3.connect(str(db), timeout=30)
    cols = [r[1] for r in con.execute('PRAGMA table_info("audit_findings")')]
    strict = [r[1] for r in con.execute('PRAGMA table_info("audit_findings")')
              if r[3] == 1 and r[4] is None and r[1] != "id"]
    fid = str(uuid.uuid4())
    vals = {"id": fid, "project_id": pid, "module": "d5rev", "kind": "issue",
            "title": "同一账户出保证金", "severity": "high", "detail_json": "{}",
            "source": "rule_engine", "llm_provider": "none", "reviewed": 0,
            "reviewed_by": None, "reviewed_at": None, "created_by": admin_id,
            "created_at": "2026-10-25 00:00:00"}
    keys = [k for k in vals if k in cols]
    for col in strict:
        vals.setdefault(col, "d5rev")
    con.execute(f'insert into audit_findings ({",".join(chr(34) + k + chr(34) for k in keys)})'
                f' values ({",".join("?" * len(keys))})', [vals[k] for k in keys])
    con.commit()
    con.close()
    return fid


def _count(db: Path, fid: str) -> int:
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro&immutable=1", uri=True)
    try:
        return int(con.execute(
            "select count(*) from audit_events where action='finding_review_denied'"
        ).fetchone()[0])
    finally:
        con.close()


if __name__ == "__main__":
    sys.exit(main())
