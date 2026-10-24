"""D5 复审 R1 实验室 —— 独立复现改前读数 + 攻击改后留痕。

    cd 'D:/工作/audit' && .venv/Scripts/python.exe -X utf8 .superpowers/d5/verify/review_d5_lab.py

只在 scratch 副本上跑；端口 19101-19110；只终止自己 spawn 的 PID。
问题覆盖：Q1 每动作恰好一行 / 幂等重放 / async 路径；Q2 拒绝与回滚两向；
Q3 写锁压住 35s 时 download / logout / login / finalize 的 {200,500} 与留痕存亡；Q5 接受(同事务)与被拒(独立)并发赛跑。
"""
from __future__ import annotations

import json
import sqlite3
import socket
import sys
import threading
import time
import uuid
from pathlib import Path

REPO = Path("D:/工作/audit")
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

import httpx  # noqa: E402
import hush_server as hs  # noqa: E402

OUT: list[str] = []
RUN = "review_R1-" + time.strftime("%Y%m%d-%H%M%S")
SCRATCH = REPO / ".superpowers" / "d5" / "verify" / "scratch" / RUN
PRE_V2B = REPO / ".superpowers" / "d5" / "verify" / "scratch" / "v2b-20261025-010157" / "hush-audit.db"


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
    raise SystemExit("no free port 19101-19110")


def unwrap(body):
    if isinstance(body, dict) and isinstance(body.get("data"), dict):
        return body["data"]
    return body if isinstance(body, dict) else {}


def phase_a_pre() -> None:
    say("===== A. 改前主张独立复现（作者自己的 v2b 副本库，只读） =====")
    con = sqlite3.connect(PRE_V2B.as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        acts = con.execute("select action, count(*) from audit_events group by action").fetchall()
        say("A.1 actions in pre-fix v2b db: " + json.dumps(acts, ensure_ascii=False))
        rp = con.execute(
            "select count(*) from audit_events where action like 'report_%' or path like '%/reports%'"
        ).fetchone()[0]
        say(f"A.2 report-lifecycle rows (action like report_% OR path like %/reports%): {rp}")
        say(f"A.3 max seq = {con.execute('select max(seq) from audit_events').fetchone()[0]}")
    finally:
        con.close()


def main() -> int:
    SCRATCH.mkdir(parents=True, exist_ok=True)
    phase_a_pre()
    db = hs.make_scratch_db(SCRATCH)
    port = free_port()
    pw = hs.new_admin_password()
    handle = hs.spawn_server(db_path=db, port=port, log_path=SCRATCH / "server.log", admin_password=pw)
    say(f"spawned pid={handle.proc.pid} port={port}")
    base = handle.base_url
    try:
        hs.wait_ready(handle, timeout_s=150.0)
        con = sqlite3.connect(db, timeout=25.0)

        def max_seq() -> int:
            return int(con.execute("select coalesce(max(seq),0) from audit_events").fetchone()[0])

        def rows_after(s0: int):
            return con.execute(
                "select seq, action, substr(payload_json,1,400) from audit_events where seq > ? order by seq",
                (s0,)).fetchall()

        def op(label: str, fn, expect_rows: list[str] | None = None, note: str = ""):
            s0 = max_seq()
            t0 = time.time()
            code, payload = -1, None
            try:
                resp = fn()
                code = resp.status_code
                try:
                    payload = resp.json()
                except Exception:
                    payload = None
            except Exception as exc:
                code, payload = -2, {"err": str(exc)[:150]}
            time.sleep(1.0)
            new = rows_after(s0)
            acts = [r[1] for r in new]
            okmark = ""
            if expect_rows is not None:
                okmark = "MATCH" if sorted(acts) == sorted(expect_rows) else f"EXPECT={expect_rows}"
            say(f"{label:58} http={code:<4} dt={time.time()-t0:5.1f}s new={acts} {okmark} {note}")
            for r in new:
                say(f"      seq={r[0]} action={r[1]} payload={r[2]}")
            return code, payload

        say("")
        say("===== B. 改后：每个报告动作是否恰好一行（新会话、新顺序） =====")
        _, body = op("B0 POST /auth/login", lambda: httpx.post(
            f"{base}/api/v1/auth/login", json={"username": "admin", "password": pw}, timeout=60),
            expect_rows=["login"])
        h = {"Authorization": f"Bearer {unwrap(body).get('access_token')}"}
        _, me = op("B0b GET /auth/me (admin id)", lambda: httpx.get(
            f"{base}/api/v1/auth/me", headers=h, timeout=30), expect_rows=[])
        admin_id = unwrap(me).get("id")
        say(f"      admin_id={admin_id} len={len(str(admin_id))}")

        _, proj1 = op("B1 POST /projects/", lambda: httpx.post(
            f"{base}/api/v1/projects/", headers=h, timeout=60, json={
                "name": f"D5R1 项目A {RUN[-6:]}", "description": "lab", "audit_object": "lab",
                "audit_period": "2026-01-01~2026-12-31", "auto_scaffold": False}), expect_rows=[])
        pid1 = unwrap(proj1).get("id")

        _, rep = op("B2 POST /reports/ (manual)", lambda: httpx.post(
            f"{base}/api/v1/reports/", headers=h, timeout=90, json={
                "project_id": pid1, "project_name": f"D5R1 项目A {RUN[-6:]}", "format": "json",
                "issues": [{"issue": "r1 issue", "severity": "low"}]}),
            expect_rows=["report_generated"])
        rid = unwrap(rep).get("id")
        op("B3 finalize", lambda: httpx.post(f"{base}/api/v1/reports/{rid}/finalize", headers=h,
                                             timeout=90, json={}), expect_rows=["report_finalized"])
        op("B4 archive", lambda: httpx.post(f"{base}/api/v1/reports/{rid}/archive", headers=h,
                                            timeout=90), expect_rows=["report_archived"])
        op("B5 download", lambda: httpx.get(f"{base}/api/v1/reports/{rid}/download", headers=h,
                                            timeout=90), expect_rows=["report_downloaded"])
        op("B6 DELETE report", lambda: httpx.delete(f"{base}/api/v1/reports/{rid}", headers=h,
                                                    timeout=60), expect_rows=["report_deleted"])

        _, proj2 = op("B7 POST /projects/ (for from-project)", lambda: httpx.post(
            f"{base}/api/v1/projects/", headers=h, timeout=60, json={
                "name": f"D5R1 项目B {RUN[-6:]}", "description": "lab", "audit_object": "lab",
                "audit_period": "2026-01-01~2026-12-31", "auto_scaffold": False}), expect_rows=[])
        pid2 = unwrap(proj2).get("id")
        IDKEY = "d5r1-idem-" + uuid.uuid4().hex[:8]
        op(f"B8 from-project idem_key={IDKEY} (first)", lambda: httpx.post(
            f"{base}/api/v1/reports/from-project/{pid2}?idempotency_key={IDKEY}", headers=h,
            timeout=90, json={}), expect_rows=["report_generated"])
        _, cachehit = op("B9 from-project SAME idem_key (replay)", lambda: httpx.post(
            f"{base}/api/v1/reports/from-project/{pid2}?idempotency_key={IDKEY}", headers=h,
            timeout=90, json={}), expect_rows=[], note="(cached 200 => 0 new rows)")
        say("      replay body: " + json.dumps(cachehit, ensure_ascii=False)[:300])
        op("B10 from-project no key (plain)", lambda: httpx.post(
            f"{base}/api/v1/reports/from-project/{pid2}", headers=h, timeout=90, json={}),
            expect_rows=["report_generated"])
        op("B11 logout", lambda: httpx.post(f"{base}/api/v1/auth/logout", headers=h, timeout=60),
            expect_rows=["logout"])

        say("")
        say("===== C. 被拒绝的动作留不留痕 =====")
        _, body = op("C0 login again", lambda: httpx.post(
            f"{base}/api/v1/auth/login", json={"username": "admin", "password": pw}, timeout=60),
            expect_rows=["login"])
        h = {"Authorization": f"Bearer {unwrap(body).get('access_token')}"}
        _, proj3 = op("C1 POST /projects/ (gate project)", lambda: httpx.post(
            f"{base}/api/v1/projects/", headers=h, timeout=60, json={
                "name": f"D5R1 项目C {RUN[-6:]}", "description": "lab", "audit_object": "lab",
                "audit_period": "2026-01-01~2026-12-31", "auto_scaffold": False}), expect_rows=[])
        pid3 = unwrap(proj3).get("id")
        fid_gate = str(uuid.uuid4())
        con.execute(
            "insert into audit_findings (id, project_id, module, kind, title, severity, detail_json,"
            " source, llm_provider, reviewed, reviewed_by, reviewed_at, created_by, created_at)"
            " values (?,?,?,?,?,?,?,'rule_engine','none',0,NULL,NULL,NULL,current_timestamp)",
            (fid_gate, str(pid3)[:36], "d5r1_lab", "issue", "r1: 未复核高危", "high",
             json.dumps({"issue": "r1"}, ensure_ascii=False)))
        con.commit()
        op("C2 generate on gated project (409)", lambda: httpx.post(
            f"{base}/api/v1/reports/", headers=h, timeout=90, json={
                "project_id": pid3, "project_name": "gate", "format": "json",
                "issues": [{"issue": "x", "severity": "low"}]}), expect_rows=[], note="(rejection)")
        op("C3 from-project on gated project (409)", lambda: httpx.post(
            f"{base}/api/v1/reports/from-project/{pid3}", headers=h, timeout=90, json={}),
            expect_rows=[], note="(rejection)")
        op("C4 finalize nonexistent id (404)", lambda: httpx.post(
            f"{base}/api/v1/reports/{uuid.uuid4()}/finalize", headers=h, timeout=60, json={}),
            expect_rows=[], note="(rejection)")
        op("C5 delete nonexistent id (404)", lambda: httpx.delete(
            f"{base}/api/v1/reports/{uuid.uuid4()}", headers=h, timeout=60),
            expect_rows=[], note="(rejection)")
        op("C6 download nonexistent id (404)", lambda: httpx.get(
            f"{base}/api/v1/reports/{uuid.uuid4()}/download", headers=h, timeout=60),
            expect_rows=[], note="(rejection)")
        fid_self = str(uuid.uuid4())
        con.execute(
            "insert into audit_findings (id, project_id, module, kind, title, severity, detail_json,"
            " source, llm_provider, reviewed, reviewed_by, reviewed_at, created_by, created_at)"
            " values (?,?,?,?,?,?,?,'rule_engine','none',0,NULL,NULL,?,current_timestamp)",
            (fid_self, str(pid3)[:36], "d5r1_lab", "issue", "r1: admin 自产", "high",
             json.dumps({"issue": "s"}, ensure_ascii=False), admin_id))
        con.commit()
        op("C7 admin self-approve own row (403 denied)", lambda: httpx.post(
            f"{base}/api/v1/findings/{fid_self}/review", headers=h, timeout=60,
            json={"reviewed": True}), expect_rows=["finding_review_denied"])
        op("C8 reviewer-less 403: admin reviews gated fid (200 ok actually)", lambda: httpx.post(
            f"{base}/api/v1/findings/{fid_gate}/review", headers=h, timeout=60,
            json={"reviewed": True}), expect_rows=["finding_reviewed"])

        say("")
        say("===== D. 写锁 35s（> busy_timeout=30000）压住时：留痕路径的存亡 =====")
        _, rep3 = op("D1 create fresh report (target)", lambda: httpx.post(
            f"{base}/api/v1/reports/", headers=h, timeout=90, json={
                "project_id": pid2, "project_name": "locktarget", "format": "json",
                "issues": [{"issue": "y", "severity": "low"}]}), expect_rows=["report_generated"])
        rid3 = unwrap(rep3).get("id")
        s0 = max_seq()
        lc = sqlite3.connect(db, timeout=5.0, isolation_level=None)
        lc.execute("begin immediate")
        say("D.2 write lock held (begin immediate) t0")
        results: dict[str, list] = {}

        def dl(i: int):
            c = httpx.Client(headers=h, timeout=45.0)
            t = time.time()
            try:
                r = c.get(f"{base}/api/v1/reports/{rid3}/download")
                results[f"dl{i}"] = [r.status_code, round(time.time() - t, 1)]
            except Exception as e:
                results[f"dl{i}"] = ["EXC", str(e)[:80]]

        ths = [threading.Thread(target=dl, args=(i,)) for i in range(8)]
        for t in ths:
            t.start()
        time.sleep(2.0)
        t0 = time.time()
        rfin = httpx.post(f"{base}/api/v1/reports/{rid3}/finalize", headers=h, timeout=60, json={})
        say(f"D.3 finalize (in-txn trail) during lock: status={rfin.status_code} "
            f"dt={round(time.time()-t0,1)}s body={rfin.text[:160]}")
        t0 = time.time()
        rlo = httpx.post(f"{base}/api/v1/auth/logout", headers=h, timeout=60)
        say(f"D.4 logout (standalone trail) during lock: status={rlo.status_code} dt={round(time.time()-t0,1)}s")
        t0 = time.time()
        rli = httpx.post(f"{base}/api/v1/auth/login", json={"username": "admin", "password": pw}, timeout=60)
        say(f"D.5 login (in-txn trail) during lock: status={rli.status_code} dt={round(time.time()-t0,1)}s "
            f"body={rli.text[:140]}")
        for t in ths:
            t.join()
        time.sleep(2.0)
        newd = rows_after(s0)
        acts = [r[1] for r in newd]
        say(f"D.6 after 35s-hold window: lock still held? (commit next) chain rows since s0: {acts}")
        for t in ths:
            pass
        say("      8 parallel downloads: " + json.dumps(
            {k: results.get(f"dl{k[2:]}") for k in [f"dl{i}" for i in range(8)]}, ensure_ascii=False))
        lc.execute("commit")
        lc.close()
        time.sleep(1.5)
        fin = con.execute("select status from reports where id=?", (str(rid3),)).fetchone()
        say(f"D.7 post-release: report status={fin[0] if fin else None} "
            f"(expect draft/unchanged => rolled back); chain rows since s0 now: "
            f"{[r[1] for r in rows_after(s0)]}")
        op("D8 re-login after D5 lockout of token", lambda: httpx.post(
            f"{base}/api/v1/auth/login", json={"username": "admin", "password": pw}, timeout=60),
            expect_rows=["login"])
        _, body = op("D8b login", lambda: httpx.post(
            f"{base}/api/v1/auth/login", json={"username": "admin", "password": pw}, timeout=60),
            expect_rows=["login"])
        h = {"Authorization": f"Bearer {unwrap(body).get('access_token')}"}
        s0 = max_seq()
        lc = sqlite3.connect(db, timeout=5.0, isolation_level=None)
        lc.execute("begin immediate")
        say("D.9 short hold 8s, then downloads queued")
        t0 = time.time()
        r1 = httpx.get(f"{base}/api/v1/reports/{rid3}/download", headers=h, timeout=45)
        say(f"D.10 download during 8s hold: status={r1.status_code} dt={round(time.time()-t0,1)}s")
        time.sleep(8.0)
        lc.execute("commit")
        lc.close()
        time.sleep(1.5)
        say("D.11 chain rows in short-hold window: " + json.dumps([r[1] for r in rows_after(s0)]))

        say("")
        say("===== E. 接受(同事务) vs 被拒(独立短事务) 并发：链还是不是链 =====")
        row = con.execute("select * from users where username='admin'").fetchone()
        cols = [d[0] for d in con.execute("select * from users limit 1").description]
        admin_row = dict(zip(cols, row))
        rev_name = f"d5rev{RUN[-6:]}"
        cur = con.execute(
            "insert into users (id, username, email, hashed_password, full_name, phone, role,"
            " is_active, mfa_enabled, created_at, updated_at)"
            " values (?,?,?,?,?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), rev_name, f"{rev_name}@d5r1.local", admin_row["hashed_password"],
             "lab", None, "reviewer", 1, 0, "2026-10-25 00:00:00", "2026-10-25 00:00:00"))
        con.commit()
        say(f"E.1 reviewer duplicated via raw SQL: {rev_name} rowcount={cur.rowcount}")
        _, body = op("E2 login reviewer", lambda: httpx.post(
            f"{base}/api/v1/auth/login", json={"username": rev_name, "password": pw}, timeout=60),
            expect_rows=["login"])
        hr = {"Authorization": f"Bearer {unwrap(body).get('access_token')}"}
        _, me_r = op("E3 reviewer me", lambda: httpx.get(f"{base}/api/v1/auth/me", headers=hr,
                                                         timeout=30), expect_rows=[])
        rev_id = unwrap(me_r).get("id")

        _, proj4 = op("E4 POST /projects/ (race project)", lambda: httpx.post(
            f"{base}/api/v1/projects/", headers=h, timeout=60, json={
                "name": f"D5R1 项目E {RUN[-6:]}", "description": "lab", "audit_object": "lab",
                "audit_period": "2026-01-01~2026-12-31", "auto_scaffold": False}), expect_rows=[])
        pid4 = unwrap(proj4).get("id")
        pairs = []
        for k in range(12):
            fA, fB = str(uuid.uuid4()), str(uuid.uuid4())
            for f, cb in ((fA, admin_id), (fB, str(uuid.uuid4()))):
                con.execute(
                    "insert into audit_findings (id, project_id, module, kind, title, severity,"
                    " detail_json, source, llm_provider, reviewed, reviewed_by, reviewed_at,"
                    " created_by, created_at) values (?,?,?,?,?,?,?,'rule_engine','none',0,"
                    "NULL,NULL,?,current_timestamp)",
                    (f, str(pid4)[:36], "d5r1_race", "issue", f"r1 race {k}", "low",
                     json.dumps({"issue": "r"}, ensure_ascii=False), cb))
            con.commit()
            pairs.append((fA, fB))
        s0 = max_seq()
        codes: list = []
        lock = threading.Lock()

        def race(fA, fB):
            def a():
                r = httpx.post(f"{base}/api/v1/findings/{fA}/review", headers=h, timeout=45,
                               json={"reviewed": True})
                with lock:
                    codes.append(("A", r.status_code))

            def b():
                r = httpx.post(f"{base}/api/v1/findings/{fB}/review", headers=hr, timeout=45,
                               json={"reviewed": True})
                with lock:
                    codes.append(("B", r.status_code))

            ta, tb = threading.Thread(target=a), threading.Thread(target=b)
            ta.start(); tb.start(); ta.join(); tb.join()

        for fA, fB in pairs:
            race(fA, fB)
            time.sleep(0.3)
        say("E.5 race HTTP codes: " + json.dumps(codes))
        from collections import Counter
        say("E.5b code counts: " + json.dumps({str(k): v for k, v in Counter(codes).items()}))
        time.sleep(1.0)
        new = rows_after(s0)
        eacts = [r[1] for r in new]
        cnt = Counter(eacts)
        say(f"E.6 chain delta={len(new)} actions={json.dumps(dict(cnt), ensure_ascii=False)}")
        _, ver = op("E7 POST /audit-events/verify", lambda: httpx.post(
            f"{base}/api/v1/audit-events/verify", headers=h, timeout=120), expect_rows=[])
        say("      verify: " + json.dumps(ver, ensure_ascii=False)[:400])
        ctr = con.execute("select name, value from audit_seq_counter").fetchall()
        tail = max_seq()
        say(f"E.8 counters={ctr} chain tail seq={tail} counter==tail? "
            f"{all(int(v) == tail for _, v in ctr)}")
        con.close()
    finally:
        hs.shutdown(handle, grace_s=25.0)
        (SCRATCH / "out_review_R1.txt").write_text("\n".join(OUT) + "\n", encoding="utf-8")
        say(f"output kept at {SCRATCH / 'out_review_R1.txt'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
