"""D5/V3 lab — who can grant "the right to approve" at all.

    cd 'D:/工作/audit' && .venv/Scripts/python.exe -X utf8 .superpowers/d5/verify/lab_v3.py
"""
from __future__ import annotations

import json
import socket
import sqlite3
import sys
import time
from pathlib import Path

REPO = Path("D:/工作/audit")
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

import httpx  # noqa: E402
import hush_server as hs  # noqa: E402

OUT: list[str] = []
RUN = "v3-" + time.strftime("%Y%m%d-%H%M%S")
SCRATCH = REPO / ".superpowers" / "d5" / "verify" / "scratch" / RUN


def say(line: str) -> None:
    OUT.append(line)
    print(line, flush=True)


def free_port() -> int:
    for p in range(19004, 19013):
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
    handle = hs.spawn_server(db_path=db, port=port, log_path=SCRATCH / "server.log", admin_password=pw)
    say(f"spawned pid={handle.proc.pid} port={port}")
    base = handle.base_url
    try:
        hs.wait_ready(handle, timeout_s=150.0)
        con = sqlite3.connect(db, timeout=25.0)

        def max_seq() -> int:
            return int(con.execute("select coalesce(max(seq),0) from audit_events").fetchone()[0])

        def newrows(s0: int) -> list[str]:
            return [g[0] for g in con.execute(
                "select action from audit_events where seq > ? order by seq", (s0,)).fetchall()]

        # ---- A. machine reading of the whole API surface ----
        spec = httpx.get(f"{base}/api/_health_ping", timeout=20)
        say(f"health -> {spec.status_code}")
        o = httpx.get(f"{base}/openapi.json", timeout=60)
        paths = unwrap(o.json()) if o.status_code < 300 else {}
        doc = o.json()
        npaths = len(doc.get("paths", {}))
        say(f"GET /openapi.json -> {o.status_code} paths={npaths}")
        hits = []
        for p, item in doc.get("paths", {}).items():
            for m, opspec in item.items():
                txt = json.dumps(opspec, ensure_ascii=False)
                if "is_active" in txt or '"role"' in txt:
                    hits.append((m.upper(), p))
        say(f"endpoints whose OpenAPI operation mentions role/is_active anywhere = {len(hits)}")
        for m, p in hits[:25]:
            say(f"   {m:6} {p}")
        say("paths containing 'user' (case-insensitive): " + json.dumps(
            sorted({p for p in doc.get("paths", {}) if "user" in p.lower()}), ensure_ascii=False))
        (SCRATCH / "openapi_paths.txt").write_text(
            "\n".join(f"{m.upper()} {p}" for p, it in doc.get("paths", {}).items() for m in it) + "\n",
            encoding="utf-8")
        say(f"all {sum(len(v) for v in doc.get('paths', {}).values())} method+path lines -> openapi_paths.txt")

        # ---- B. probe every plausible member-management route ----
        login = httpx.post(f"{base}/api/v1/auth/login", json={"username": "admin", "password": pw}, timeout=60)
        say(f"login(admin) -> {login.status_code}")
        s0 = max_seq()
        time.sleep(0.5)
        h = {"Authorization": f"Bearer {unwrap(login.json()).get('access_token')}"}
        stamp = time.strftime("%H%M%S")
        user_b = f"d5v3b{stamp[-5:]}"
        probes = [
            ("GET", "/api/v1/users"),
            ("POST", "/api/v1/users"),
            ("PUT", "/api/v1/users/whatever"),
            ("PATCH", "/api/v1/users/whatever"),
            ("DELETE", "/api/v1/users/whatever"),
            ("PUT", "/api/v1/admin/users/whatever"),
            ("POST", "/api/v1/admin/users"),
            ("PATCH", "/api/v1/auth/profile"),
            ("PUT", "/api/v1/auth/profile"),
            ("PUT", "/api/v1/admin/roles"),
            ("POST", "/api/v1/admin/permissions/grant"),
        ]
        for m, p in probes:
            r = httpx.request(m, f"{base}{p}", headers=h, timeout=30, json={"role": "reviewer", "is_active": False})
            say(f"probe {m:6} {p:40} -> {r.status_code}")
        say(f"probes produced chain rows: {newrows(s0)}")

        # ---- C. can register() grant a role? ----
        s0 = max_seq()
        reg = httpx.post(f"{base}/api/v1/auth/register", timeout=60, json={
            "username": user_b, "email": f"{user_b}@example.com",
            "password": "D5v3Lab#202601", "role": "reviewer"})
        say(f"POST /auth/register (body asks role=reviewer) -> {reg.status_code}")
        say("   body: " + json.dumps(reg.json(), ensure_ascii=False)[:260])
        tok_b = unwrap(reg.json()).get("access_token")
        if tok_b:
            hb = {"Authorization": f"Bearer {tok_b}"}
            me = httpx.get(f"{base}/api/v1/auth/me", headers=hb, timeout=30)
            say(f"GET /auth/me as the new account -> {me.status_code} role={unwrap(me.json()).get('role')}")
            s1 = max_seq()
            proj = httpx.post(f"{base}/api/v1/projects/", headers=h, timeout=60, json={
                "name": f"D5V3 项目 {stamp}", "description": "lab", "audit_object": "lab",
                "audit_period": "2026-01-01~2026-12-31", "auto_scaffold": False})
            pid = unwrap(proj.json()).get("id")
            rec = httpx.post(f"{base}/api/v1/bid-review/collusion/records", headers=h, timeout=60, json={
                "title": f"D5V3 结论 {stamp}", "severity": "high", "project_id": pid})
            crid = unwrap(rec.json()).get("id")
            frow = con.execute("select id, created_by from audit_findings where project_id=?",
                               (str(pid)[:36],)).fetchone()
            fid = frow[0] if frow else None
            say(f"admin created finding id_present={bool(fid)} created_by_is_admin={str(frow[1]) if frow else None}")
            selfrev = httpx.post(f"{base}/api/v1/findings/{fid}/review", headers=h, timeout=60,
                                 json={"reviewed": True})
            say(f"CONTROL admin self-approve its own row -> {selfrev.status_code} (expect 403)")
            b_rev = httpx.post(f"{base}/api/v1/findings/{fid}/review", headers=hb, timeout=60,
                               json={"reviewed": True})
            say(f"role=user account tries review -> {b_rev.status_code} (expect 403: no APPROVE grant)")
            say("   body: " + json.dumps(b_rev.json(), ensure_ascii=False)[:200])

            # ---- D. the only remaining path: DBA raw SQL on the users table ----
            time.sleep(0.3)
            cur = con.execute("update users set role='reviewer' where username=?", (user_b,))
            con.commit()
            say(f"RAW SQL (NOT a product path): UPDATE users SET role='reviewer' rowcount={cur.rowcount}")
            s2 = max_seq()
            time.sleep(1.0)
            say(f"chain rows produced by that role change = {newrows(s2)}")
            time.sleep(13.0)  # keep well inside the 5/minute login tier
            relog = httpx.post(f"{base}/api/v1/auth/login", timeout=60,
                               json={"username": user_b, "password": "D5v3Lab#202601"})
            say(f"login as the promoted account -> {relog.status_code}")
            tok2 = unwrap(relog.json()).get("access_token")
            if tok2:
                hb2 = {"Authorization": f"Bearer {tok2}"}
                me2 = httpx.get(f"{base}/api/v1/auth/me", headers=hb2, timeout=30)
                say(f"GET /auth/me after promotion -> {me2.status_code} role={unwrap(me2.json()).get('role')}")
                rev2 = httpx.post(f"{base}/api/v1/findings/{fid}/review", headers=hb2, timeout=60,
                                  json={"reviewed": True})
                say(f"SECOND principal reviews admin's row -> {rev2.status_code}")
                say("   body: " + json.dumps(rev2.json(), ensure_ascii=False)[:240])
                rep = httpx.post(f"{base}/api/v1/reports/", headers=h, timeout=90, json={
                    "project_id": pid, "project_name": f"D5V3 项目 {stamp}", "format": "json",
                    "issues": [{"issue": "lab", "severity": "high"}]})
                say(f"admin generates formal report -> {rep.status_code}")
                fin = httpx.post(f"{base}/api/v1/reports/{unwrap(rep.json()).get('id')}/finalize",
                                 headers=h, timeout=90, json={})
                say(f"admin finalizes -> {fin.status_code}")
            say(f"chain rows produced since register() = {newrows(s1)}")
        say("actions now on chain: " + json.dumps(
            con.execute("select action, count(*) from audit_events group by action order by 2 desc").fetchall(),
            ensure_ascii=False))
        say("distinct actions: " + json.dumps(
            [r[0] for r in con.execute("select distinct action from audit_events order by 1").fetchall()],
            ensure_ascii=False))
        con.close()
    finally:
        hs.shutdown(handle, grace_s=25.0)
        say("server shut down")
        (SCRATCH / "out_v3.txt").write_text("\n".join(OUT) + "\n", encoding="utf-8")
        say(f"output kept at {SCRATCH / 'out_v3.txt'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
