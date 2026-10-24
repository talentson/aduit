"""D5/V1 lab — can a PRODUCT path create an audit_findings row with no creator?

Runs the real API against a scratch copy of data/audit.db (never the original).
Port is taken from 19000-19099 and only the spawned PID is terminated.

    cd 'D:/工作/audit' && .venv/Scripts/python.exe -X utf8 .superpowers/d5/verify/lab_v1.py
"""
from __future__ import annotations

import json
import socket
import sqlite3
import sys
import time
import uuid
from pathlib import Path

REPO = Path("D:/工作/audit")
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

import httpx  # noqa: E402
import hush_server as hs  # noqa: E402

OUT: list[str] = []
RUN = "v1-" + time.strftime("%Y%m%d-%H%M%S")
SCRATCH = REPO / ".superpowers" / "d5" / "verify" / "scratch" / RUN


def say(line: str) -> None:
    OUT.append(line)
    print(line, flush=True)


def free_port() -> int:
    for p in range(19001, 19010):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))
            except OSError:
                continue
            return p
    raise SystemExit("no free port in 19001-19009")


def unwrap(body: dict) -> dict:
    return body.get("data") if isinstance(body, dict) and isinstance(body.get("data"), dict) else body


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
        say("ready: /api/_health_ping 200")

        r = httpx.post(f"{base}/api/v1/auth/login", json={"username": "admin", "password": pw}, timeout=60)
        say(f"login(admin) -> {r.status_code}")
        tok = unwrap(r.json()).get("access_token")
        h = {"Authorization": f"Bearer {tok}"}
        admin_id = None
        me = httpx.get(f"{base}/api/v1/auth/me", headers=h, timeout=30)
        say(f"GET /auth/me -> {me.status_code}")
        if me.status_code < 300:
            admin_id = unwrap(me.json()).get("id")
        say(f"admin_id_present={bool(admin_id)} len={len(str(admin_id or ''))}")

        stamp = time.strftime("%H%M%S")

        # ---- Step 1: create findings through documented endpoints ----
        detect = httpx.post(f"{base}/api/v1/bid-review/collusion/detect", headers=h, timeout=90, json={
            "project_name": f"D5V1 检测 {stamp}",
            "control_price": 10000000,
            "bidders": [
                {"company_name": "A建设有限公司", "bid_price": 9850000, "legal_person": "张三",
                 "mac_address": "00:1A:2B:3C:4D:5E", "ip_address": "10.0.0.7", "is_winner": True},
                {"company_name": "B建设有限公司", "bid_price": 9840000, "legal_person": "张三",
                 "mac_address": "00:1A:2B:3C:4D:5E", "ip_address": "10.0.0.7", "is_winner": False},
            ],
        })
        say(f"POST /bid-review/collusion/detect -> {detect.status_code}")

        screen = httpx.post(f"{base}/api/v1/bid-review/collusion/screen-cross-project", headers=h, timeout=90, json={
            "projects": [
                {"project_name": f"D5V1 跨项目 {stamp}", "purchase_engineer": "张工",
                 "bidders": [{"company_name": "A公司", "is_winner": True, "bid_price": 100},
                             {"company_name": "B公司", "is_winner": False, "bid_price": 99}]},
            ]
        })
        say(f"POST /collusion/screen-cross-project -> {screen.status_code}")

        rec1 = httpx.post(f"{base}/api/v1/bid-review/collusion/records", headers=h, timeout=60, json={
            "title": f"D5V1 串标审查记录 {stamp}", "severity": "high", "description": "lab"})
        say(f"POST /collusion/records -> {rec1.status_code}")
        rec2 = httpx.post(f"{base}/api/v1/bid-review/compliance/records", headers=h, timeout=60, json={
            "title": f"D5V1 合规审查记录 {stamp}", "severity": "重大", "description": "lab"})
        say(f"POST /compliance/records -> {rec2.status_code}")

        # ---- Step 2: read created_by back OUT of the DB (not just the API) ----
        con = sqlite3.connect(db, timeout=20.0)
        try:
            rows = con.execute(
                "select kind, count(*), sum(case when created_by is null or trim(created_by)='' then 1 else 0 end)"
                " from audit_findings group by kind order by 2 desc").fetchall()
            total = sum(r[1] for r in rows)
            no_creator = sum(r[2] for r in rows)
            say(f"DB census: audit_findings total={total} rows_without_creator={no_creator}")
            for k, c, n in rows:
                say(f"  kind={k} rows={c} without_creator={n}")
            detail = con.execute(
                "select id, project_id, module, kind, severity, reviewed, reviewed_by,"
                " case when created_by is null then 'NULL' when trim(created_by)='' then 'EMPTY' else 'HAS' end"
                " from audit_findings order by created_at desc limit 5").fetchall()
            for d in detail:
                say(f"  sample {d}")

            # ---- Step 3: control — product-made row, same admin tries to self-approve ----
            prod_row = con.execute(
                "select id from audit_findings where created_by is not null and trim(created_by)<>'' limit 1").fetchone()
            if prod_row:
                rev = httpx.post(f"{base}/api/v1/findings/{prod_row[0]}/review", headers=h, timeout=60,
                                 json={"reviewed": True})
                say(f"CONTROL self-approve product row -> {rev.status_code} (expect 403)")
                say("  body: " + json.dumps(rev.json(), ensure_ascii=False)[:220])

            # ---- Step 4: the shape the reviewer asked about, injected by raw SQL ----
            proj = httpx.post(f"{base}/api/v1/projects/", headers=h, timeout=60, json={
                "name": f"D5V1 门禁项目 {stamp}", "description": "lab", "audit_object": "lab",
                "audit_period": "2026-01-01~2026-12-31", "auto_scaffold": False})
            say(f"POST /projects/ -> {proj.status_code}")
            pid = unwrap(proj.json()).get("id") or unwrap(proj.json()).get("project_id")
            say(f"project_id_present={bool(pid)}")

            fid = str(uuid.uuid4())
            con.execute(
                "insert into audit_findings (id, project_id, module, kind, title, severity, detail_json,"
                " source, llm_provider, reviewed, reviewed_by, reviewed_at, created_by, created_at)"
                " values (?,?,?,?,?,?,?,'rule_engine','none',0,NULL,NULL,NULL,current_timestamp)",
                (fid, str(pid)[:36], "d5v1_lab", "issue", "raw SQL 注入的无产出者高危结论", "high",
                 json.dumps({"issue": "lab-injected", "creator": None}, ensure_ascii=False)))
            con.commit()
            back = con.execute("select created_by, reviewed, severity from audit_findings where id=?", (fid,)).fetchone()
            say(f"INSERT(raw SQL, NOT a product path) created_by={back[0]!r} reviewed={back[1]} severity={back[2]}")

            # 4a: gate must block BEFORE review
            g1 = httpx.post(f"{base}/api/v1/reports/", headers=h, timeout=90, json={
                "project_id": pid, "project_name": f"D5V1 门禁项目 {stamp}", "format": "json",
                "issues": [{"issue": "lab issue", "severity": "high"}]})
            say(f"REPORT before review -> {g1.status_code}")
            say("  body: " + json.dumps(g1.json(), ensure_ascii=False)[:300])

            # 4b: sole admin reviews the creator-less row
            rev2 = httpx.post(f"{base}/api/v1/findings/{fid}/review", headers=h, timeout=60, json={"reviewed": True})
            say(f"REVIEW creator-less row as SAME single admin -> {rev2.status_code}")
            say("  body: " + json.dumps(rev2.json(), ensure_ascii=False)[:300])

            # 4c: gate after that single-person review
            g2 = httpx.post(f"{base}/api/v1/reports/", headers=h, timeout=90, json={
                "project_id": pid, "project_name": f"D5V1 门禁项目 {stamp}", "format": "json",
                "issues": [{"issue": "lab issue", "severity": "high"}]})
            say(f"REPORT after that review -> {g2.status_code}")
            body2 = json.dumps(g2.json(), ensure_ascii=False)
            say("  body: " + body2[:400])
            rid = unwrap(g2.json()).get("id") if g2.status_code < 300 else None
            if rid:
                fin = httpx.post(f"{base}/api/v1/reports/{rid}/finalize", headers=h, timeout=90, json={})
                say(f"FINALIZE -> {fin.status_code} " + json.dumps(fin.json(), ensure_ascii=False)[:200])

            after = con.execute("select reviewed, reviewed_by, created_by from audit_findings where id=?", (fid,)).fetchone()
            say(f"ROW after lab: reviewed={after[0]} reviewed_by_len={len(str(after[1] or ''))} created_by={after[2]!r}")
            chain = con.execute("select action, count(*) from audit_events group by action order by 2 desc").fetchall()
            say("audit_events by action: " + json.dumps(chain, ensure_ascii=False))
        finally:
            con.close()

        # ---- Step 5: API-side read-back of created_by ----
        fl = httpx.get(f"{base}/api/v1/findings", headers=h, timeout=60,
                       params={"limit": 500, "include_runs": "true"})
        say(f"GET /api/v1/findings -> {fl.status_code}")
        items = unwrap(fl.json()).get("items", []) if fl.status_code < 300 else []
        missing = [i["id"] for i in items if not str(i.get("created_by") or "").strip()]
        say(f"API items={len(items)} created_by missing/empty={len(missing)}")
    finally:
        hs.shutdown(handle, grace_s=25.0)
        say("server shut down")
        (SCRATCH / "out_v1.txt").write_text("\n".join(OUT) + "\n", encoding="utf-8")
        say(f"output kept at {SCRATCH / 'out_v1.txt'}")
        say(f"scratch db kept at {db} (md5={hs.file_md5(db)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
