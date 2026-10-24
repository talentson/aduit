"""D5 复审 R1 · lab3 —— 只补 lab2 崩掉的 E 段：接受(同事务) × 被拒(独立短事务) 12 轮并发。

    cd 'D:/工作/audit' && .venv/Scripts/python.exe -X utf8 .superpowers/d5/verify/review_d5_lab3.py
"""
from __future__ import annotations

import json
import socket
import sqlite3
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
RUN = "review_R1c-" + time.strftime("%Y%m%d-%H%M%S")
SCRATCH = REPO / ".superpowers" / "d5" / "verify" / "scratch" / RUN


def say(line: str) -> None:
    OUT.append(line)
    print(line, flush=True)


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
    SCRATCH.mkdir(parents=True, exist_ok=True)
    db = hs.make_scratch_db(SCRATCH)
    port = free_port()
    pw = hs.new_admin_password()
    handle = hs.spawn_server(db_path=db, port=port, log_path=SCRATCH / "server.log",
                             admin_password=pw)
    say(f"spawned pid={handle.proc.pid} port={port}")
    base = handle.base_url
    try:
        hs.wait_ready(handle, timeout_s=150.0)
        con = sqlite3.connect(db, timeout=25.0)
        tok = unwrap(httpx.post(f"{base}/api/v1/auth/login",
                                json={"username": "admin", "password": pw}, timeout=60).json())
        h = {"Authorization": f"Bearer {tok.get('access_token')}"}

        cols = [r[1] for r in con.execute("PRAGMA table_info(users)").fetchall()]
        say("E.0 users columns: " + json.dumps(cols, ensure_ascii=False))
        admin = con.execute("select * from users where username='admin'").fetchone()
        admin_row = dict(zip(cols, admin))
        admin_id = admin_row["id"]
        rev_name = f"d5rev{RUN[-6:]}"
        values = dict(admin_row)
        new_id = str(uuid.uuid4())
        values.update({"id": new_id, "username": rev_name,
                       "email": f"{rev_name}@d5r1c.local", "role": "reviewer"})
        ph = ",".join("?" for _ in cols)
        con.execute(f"insert into users ({','.join(cols)}) values ({ph})",
                    [values[c] for c in cols])
        con.commit()
        say(f"E.1 reviewer duplicated: {rev_name} admin_id={admin_id} len={len(str(admin_id))}")
        tokr = unwrap(httpx.post(f"{base}/api/v1/auth/login",
                                 json={"username": rev_name, "password": pw}, timeout=60).json())
        hr = {"Authorization": f"Bearer {tokr.get('access_token')}"}

        proj = unwrap(httpx.post(f"{base}/api/v1/projects/", headers=h, timeout=60, json={
            "name": f"D5R1cE {RUN[-6:]}", "description": "lab", "audit_object": "lab",
            "audit_period": "2026-01-01~2026-12-31", "auto_scaffold": False}).json())
        pid = proj.get("id")
        pairs = []
        for k in range(12):
            fA, fB = str(uuid.uuid4()), str(uuid.uuid4())
            for f, cb in ((fA, admin_id), (fB, str(uuid.uuid4()))):
                con.execute(
                    "insert into audit_findings (id, project_id, module, kind, title, severity,"
                    " detail_json, source, llm_provider, reviewed, reviewed_by, reviewed_at,"
                    " created_by, created_at) values (?,?,?,?,?,?,?,'rule_engine','none',0,"
                    "NULL,NULL,?,current_timestamp)",
                    (f, str(pid)[:36], "d5r1c_race", "issue", f"race {k}", "low",
                     json.dumps({"issue": "r"}, ensure_ascii=False), cb))
            con.commit()
            pairs.append((fA, fB))
        s0 = int(con.execute("select coalesce(max(seq),0) from audit_events").fetchone()[0])
        codes: list = []
        lk = threading.Lock()

        def post(url, hdrs, tag):
            try:
                rr = httpx.post(url, headers=hdrs, timeout=60, json={"reviewed": True})
                c = rr.status_code
            except Exception as e:
                c = type(e).__name__
            with lk:
                codes.append((tag, c))

        for fA, fB in pairs:
            ta = threading.Thread(target=post,
                                  args=(f"{base}/api/v1/findings/{fA}/review", h, "deny"))
            tb = threading.Thread(target=post,
                                  args=(f"{base}/api/v1/findings/{fB}/review", hr, "accept"))
            ta.start(); tb.start(); ta.join(); tb.join()
            time.sleep(0.2)
        say("E.2 codes: " + json.dumps({str(k): v for k, v in Counter(codes).items()}))
        time.sleep(1.5)
        new = con.execute(
            "select seq, action from audit_events where seq > ? order by seq", (s0,)).fetchall()
        say(f"E.3 chain delta={len(new)} counts=" + json.dumps(
            dict(Counter(a for _, a in new))))
        seqs = [s for s, _ in new]
        gapless = seqs == list(range(min(seqs), min(seqs) + len(seqs))) if seqs else True
        say(f"E.4 new seqs gapless={gapless} first={seqs[:3]} last={seqs[-3:]}")
        ver = httpx.post(f"{base}/api/v1/audit-events/verify", headers=h, timeout=120).json()
        d = unwrap(ver)
        say("E.5 verify: ok=" + str(d.get("ok")) + " total=" + str(d.get("total")) +
            " broken_at=" + json.dumps(d.get("broken_at"), ensure_ascii=False))
        ctr = con.execute("select name, value from audit_seq_counter").fetchall()
        tail = int(con.execute("select max(seq) from audit_events").fetchone()[0])
        say(f"E.6 counters={ctr} chain_tail={tail} counter==tail? "
            f"{all(int(v) == tail for _, v in ctr)}")
        bad = con.execute("select seq, action from audit_events where action in "
                          "('seq_gap','prev_hash_mismatch')").fetchall()
        say("E.7 gap/mismatch action rows: " + json.dumps(bad))
        con.close()
    finally:
        hs.shutdown(handle, grace_s=25.0)
        (SCRATCH / "out_review_R1c.txt").write_text("\n".join(OUT) + "\n", encoding="utf-8")
        say(f"output: {SCRATCH / 'out_review_R1c.txt'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
