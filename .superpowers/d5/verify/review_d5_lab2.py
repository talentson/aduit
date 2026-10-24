"""D5 复审 R1 · lab2 —— 只跑 lab1 崩掉/丢掉的 D(锁压) 与 E(并发) 两段。

    cd 'D:/工作/audit' && .venv/Scripts/python.exe -X utf8 .superpowers/d5/verify/review_d5_lab2.py

lab1 里 logout 在 60s 超时把主流程炸了（那本身就是读数）。这里每个调用单独 try、
超时 120s、锁用 threading.Timer 精确 35s 释放，逐秒打时间线。
"""
from __future__ import annotations

import json
import sqlite3
import socket
import sys
import threading
import time
import uuid
from collections import Counter
from pathlib import Path

REPO = Path("D:/工作/audit")
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

import httpx  # noqa: E402
import hush_server as hs  # noqa: E402

OUT: list[str] = []
RUN = "review_R1b-" + time.strftime("%Y%m%d-%H%M%S")
SCRATCH = REPO / ".superpowers" / "d5" / "verify" / "scratch" / RUN
T_START = 0.0


def say(line: str) -> None:
    OUT.append(line)
    print(f"[t+{time.time()-T_START:6.1f}s] {line}", flush=True)


def free_port() -> int:
    for p in range(19101, 19111):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))
            except OSError:
                continue
            return p
    raise SystemExit("no free port")


def unwrap(body):
    if isinstance(body, dict) and isinstance(body.get("data"), dict):
        return body["data"]
    return body if isinstance(body, dict) else {}


def main() -> int:
    global T_START
    SCRATCH.mkdir(parents=True, exist_ok=True)
    db = hs.make_scratch_db(SCRATCH)
    port = free_port()
    pw = hs.new_admin_password()
    handle = hs.spawn_server(db_path=db, port=port, log_path=SCRATCH / "server.log",
                             admin_password=pw)
    say(f"spawned pid={handle.proc.pid} port={port}")
    base = handle.base_url
    T_START = time.time()
    try:
        hs.wait_ready(handle, timeout_s=150.0)
        con = sqlite3.connect(db, timeout=25.0)

        def rows_after(s0):
            return con.execute(
                "select seq, action from audit_events where seq > ? order by seq", (s0,)).fetchall()

        def call(label, fn):
            t = time.time()
            try:
                r = fn()
                out = (r.status_code, r.text[:150])
            except Exception as e:
                out = ("EXC", type(e).__name__ + ":" + str(e)[:120])
            say(f"{label:40} status={out[0]} dt={time.time()-t:5.1f}s body={out[1]}")
            return out

        def login_hdr():
            tok = unwrap(httpx.post(f"{base}/api/v1/auth/login",
                                    json={"username": "admin", "password": pw}, timeout=120).json())
            return {"Authorization": f"Bearer {tok.get('access_token')}"}

        h = login_hdr()
        say("D0 login ok")
        proj = httpx.post(f"{base}/api/v1/projects/", headers=h, timeout=60, json={
            "name": f"D5R1b {RUN[-6:]}", "description": "lab", "audit_object": "lab",
            "audit_period": "2026-01-01~2026-12-31", "auto_scaffold": False}).json()
        pid = unwrap(proj).get("id")
        rep = httpx.post(f"{base}/api/v1/reports/", headers=h, timeout=90, json={
            "project_id": pid, "project_name": "r1b", "format": "json",
            "issues": [{"issue": "x", "severity": "low"}]}).json()
        rid = unwrap(rep).get("id")
        say(f"D-setup done. report rid={rid}")

        say("===== D. 35s 精确写锁（threading.Timer 释放） =====")
        s0 = int(con.execute("select coalesce(max(seq),0) from audit_events").fetchone()[0])
        lc = sqlite3.connect(db, timeout=5.0, isolation_level=None, check_same_thread=False)
        lc.execute("begin immediate")
        say("D.1 lock acquired (begin immediate)")
        threading.Timer(35.0, lambda: (lc.execute("commit"), say("D.X lock RELEASED by timer"))).start()
        dres: dict[str, tuple] = {}

        def dl(i: int):
            c = httpx.Client(headers=h, timeout=120)
            t = time.time()
            try:
                resp = c.get(f"{base}/api/v1/reports/{rid}/download")
                dres[f"dl{i}"] = (resp.status_code, round(time.time() - t, 1))
            except Exception as e:
                dres[f"dl{i}"] = ("EXC", type(e).__name__)

        ths = [threading.Thread(target=dl, args=(i,)) for i in range(8)]
        for t in ths:
            t.start()
        call("D.2 finalize(in-txn) during lock", lambda: httpx.post(
            f"{base}/api/v1/reports/{rid}/finalize", headers=h, timeout=120, json={}))
        call("D.3 logout(standalone) during lock", lambda: httpx.post(
            f"{base}/api/v1/auth/logout", headers=h, timeout=120))
        call("D.4 login(in-txn) during lock", lambda: httpx.post(
            f"{base}/api/v1/auth/login", json={"username": "admin", "password": pw}, timeout=120))
        for t in ths:
            t.join()
        say("D.5 downloads: " + json.dumps(dres, ensure_ascii=False))
        time.sleep(2.0)
        say("D.6 chain delta during/after lock window: " + json.dumps(rows_after(s0)))
        st = con.execute("select status from reports where id=?", (str(rid),)).fetchone()
        say(f"D.7 report status after (expect draft=finalize 已回滚): {st}")
        # 重登，检查 token 状态：D.3 已登出旧 token
        r2 = call("D.8 relogin for next phases", lambda: httpx.post(
            f"{base}/api/v1/auth/login", json={"username": "admin", "password": pw}, timeout=120))
        tok2 = unwrap(r2[1] and json.loads(r2[1]) if False else httpx.post(
            f"{base}/api/v1/auth/login", json={"username": "admin", "password": pw},
            timeout=60).json())
        h = {"Authorization": f"Bearer {tok2.get('access_token')}"}

        say("===== D-short. 8s 锁：留痕排队但赶得上 =====")
        s0 = int(con.execute("select coalesce(max(seq),0) from audit_events").fetchone()[0])
        lc = sqlite3.connect(db, timeout=5.0, isolation_level=None, check_same_thread=False)
        lc.execute("begin immediate")
        threading.Timer(8.0, lambda: lc.execute("commit")).start()
        call("D9 download during 8s hold", lambda: httpx.get(
            f"{base}/api/v1/reports/{rid}/download", headers=h, timeout=60))
        call("D10 logout during 8s hold", lambda: httpx.post(
            f"{base}/api/v1/auth/logout", headers=h, timeout=60))
        time.sleep(9.0)
        say("D.11 chain delta in 8s-hold window: " + json.dumps(rows_after(s0)))
        r = call("D12 relogin", lambda: httpx.post(
            f"{base}/api/v1/auth/login", json={"username": "admin", "password": pw}, timeout=60))
        h = {"Authorization": f"Bearer {unwrap(httpx.post(f'{base}/api/v1/auth/login', json={'username': 'admin', 'password': pw}, timeout=60).json()).get('access_token')}"}

        say("===== E. 接受(同事务) × 被拒(独立) 12 轮并发 =====")
        row = con.execute("select * from users where username='admin'").fetchone()
        cols = [d[0] for d in con.execute("select * from users limit 1").description]
        admin_row = dict(zip(cols, row))
        admin_id = admin_row["id"]
        rev_name = f"d5rev{RUN[-6:]}"
        con.execute(
            "insert into users (id, username, email, hashed_password, full_name, phone, role,"
            " is_active, mfa_enabled, created_at, updated_at) values (?,?,?,?,?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), rev_name, f"{rev_name}@d5r1b.local", admin_row["hashed_password"],
             "lab", None, "reviewer", 1, 0, "2026-10-25 00:00:00", "2026-10-25 00:00:00"))
        con.commit()
        say(f"E.1 reviewer duplicated: {rev_name}, admin_id={admin_id} len={len(str(admin_id))}")
        tokr = unwrap(httpx.post(f"{base}/api/v1/auth/login",
                                 json={"username": rev_name, "password": pw}, timeout=60).json())
        hr = {"Authorization": f"Bearer {tokr.get('access_token')}"}
        proj4 = unwrap(httpx.post(f"{base}/api/v1/projects/", headers=h, timeout=60, json={
            "name": f"D5R1bE {RUN[-6:]}", "description": "lab", "audit_object": "lab",
            "audit_period": "2026-01-01~2026-12-31", "auto_scaffold": False}).json())
        pid4 = proj4.get("id")
        pairs = []
        for k in range(12):
            fA, fB = str(uuid.uuid4()), str(uuid.uuid4())
            for f, cb in ((fA, admin_id), (fB, str(uuid.uuid4()))):
                con.execute(
                    "insert into audit_findings (id, project_id, module, kind, title, severity,"
                    " detail_json, source, llm_provider, reviewed, reviewed_by, reviewed_at,"
                    " created_by, created_at) values (?,?,?,?,?,?,?,'rule_engine','none',0,"
                    "NULL,NULL,?,current_timestamp)",
                    (f, str(pid4)[:36], "d5r1b_race", "issue", f"race {k}", "low",
                     json.dumps({"issue": "r"}, ensure_ascii=False), cb))
            con.commit()
            pairs.append((fA, fB))
        s0 = int(con.execute("select coalesce(max(seq),0) from audit_events").fetchone()[0])
        codes: list = []
        lk = threading.Lock()

        def race(fA, fB):
            def a():
                rr = httpx.post(f"{base}/api/v1/findings/{fA}/review", headers=h, timeout=60,
                                json={"reviewed": True})
                with lk:
                    codes.append(("deny-arm", rr.status_code))

            def b():
                rr = httpx.post(f"{base}/api/v1/findings/{fB}/review", headers=hr, timeout=60,
                                json={"reviewed": True})
                with lk:
                    codes.append(("accept-arm", rr.status_code))

            ta, tb = threading.Thread(target=a), threading.Thread(target=b)
            ta.start(); tb.start(); ta.join(); tb.join()

        for fA, fB in pairs:
            race(fA, fB)
            time.sleep(0.2)
        say("E.2 codes: " + json.dumps({str(k): v for k, v in Counter(codes).items()}))
        time.sleep(1.0)
        new = rows_after(s0)
        say(f"E.3 chain delta={len(new)} counts=" + json.dumps(
            dict(Counter(a for _, a in new)), ensure_ascii=False))
        seqs = [s for s, _, in [(x[0], x[1], 0) for x in new]]
        say("E.4 new seqs: " + json.dumps(seqs) + " gapless? " +
            str(seqs == list(range(seqs[0], seqs[0] + len(seqs))) if seqs else True))
        ver = call("E.5 POST /audit-events/verify", lambda: httpx.post(
            f"{base}/api/v1/audit-events/verify", headers=h, timeout=120))
        ctr = con.execute("select name, value from audit_seq_counter").fetchall()
        tail = int(con.execute("select max(seq) from audit_events").fetchone()[0])
        say(f"E.6 counters={ctr} tail={tail} counter==tail? {all(int(v)==tail for _,v in ctr)}")
        con.close()
    finally:
        hs.shutdown(handle, grace_s=25.0)
        (SCRATCH / "out_review_R1b.txt").write_text("\n".join(OUT) + "\n", encoding="utf-8")
        say(f"output: {SCRATCH / 'out_review_R1b.txt'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
