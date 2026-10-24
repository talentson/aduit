"""D5/V2 lab, run 2 — corrected sequencing (logout last, gate opened by a creator-less row).

    cd 'D:/工作/audit' && .venv/Scripts/python.exe -X utf8 .superpowers/d5/verify/lab_v2b.py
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
RUN = "v2b-" + time.strftime("%Y%m%d-%H%M%S")
SCRATCH = REPO / ".superpowers" / "d5" / "verify" / "scratch" / RUN


def say(line: str) -> None:
    OUT.append(line)
    print(line, flush=True)


def free_port() -> int:
    for p in range(19003, 19012):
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
    rows: list[tuple[str, int, list[str], str]] = []
    try:
        hs.wait_ready(handle, timeout_s=150.0)
        con = sqlite3.connect(db, timeout=25.0)

        def max_seq() -> int:
            return int(con.execute("select coalesce(max(seq),0) from audit_events").fetchone()[0])

        def tail(after_seq: int) -> list[str]:
            return [g[0] for g in con.execute(
                "select action from audit_events where seq > ? order by seq", (after_seq,)).fetchall()]

        def op(label: str, fn, note: str = "") -> object:
            s0 = max_seq()
            code, payload = -1, None
            try:
                resp = fn()
                code = resp.status_code
                try:
                    payload = resp.json()
                except Exception:  # noqa: BLE001
                    payload = None
            except Exception as exc:  # noqa: BLE001
                code, payload = -2, {"err": str(exc)[:120]}
            time.sleep(1.0)
            new = tail(s0)
            rows.append((label, code, new, note))
            say(f"{label:50} http={code:<5} new_chain_rows={new}")
            return payload

        base_rows = int(con.execute("select count(*) from audit_events").fetchone()[0])
        say(f"baseline audit_events in copy={base_rows}")
        stamp = time.strftime("%H%M%S")

        login_body = op("POST /auth/login", lambda: httpx.post(
            f"{base}/api/v1/auth/login", json={"username": "admin", "password": pw}, timeout=60))
        h = {"Authorization": f"Bearer {unwrap(login_body).get('access_token')}"}

        proj = op("POST /projects/ (create project)", lambda: httpx.post(
            f"{base}/api/v1/projects/", headers=h, timeout=60, json={
                "name": f"D5V2b 项目 {stamp}", "description": "lab", "audit_object": "lab",
                "audit_period": "2026-01-01~2026-12-31", "auto_scaffold": False}))
        pid = unwrap(proj).get("id")

        # Open the gate the only way a single admin can: a row with no creator (raw SQL, NOT product)
        fid = str(uuid.uuid4())
        con.execute(
            "insert into audit_findings (id, project_id, module, kind, title, severity, detail_json,"
            " source, llm_provider, reviewed, reviewed_by, reviewed_at, created_by, created_at)"
            " values (?,?,?,?,?,?,?,'rule_engine','none',0,NULL,NULL,NULL,current_timestamp)",
            (fid, str(pid)[:36], "d5v2_lab", "issue", "lab: 无产出者高危结论", "high",
             json.dumps({"issue": "lab"}, ensure_ascii=False)))
        con.commit()

        op("POST /findings/{id}/review (creator-less row)", lambda: httpx.post(
            f"{base}/api/v1/findings/{fid}/review", headers=h, timeout=60, json={"reviewed": True}))

        rep = op("POST /reports/ (generate formal report)", lambda: httpx.post(
            f"{base}/api/v1/reports/", headers=h, timeout=90, json={
                "project_id": pid, "project_name": f"D5V2b 项目 {stamp}", "format": "json",
                "issues": [{"issue": "lab issue", "severity": "high"}]}))
        rid = unwrap(rep).get("id")
        op("POST /reports/{id}/finalize (定稿)", lambda: httpx.post(
            f"{base}/api/v1/reports/{rid}/finalize", headers=h, timeout=90, json={}))
        op("POST /reports/{id}/archive", lambda: httpx.post(
            f"{base}/api/v1/reports/{rid}/archive", headers=h, timeout=90))
        op("GET  /reports/{id}/download (export)", lambda: httpx.get(
            f"{base}/api/v1/reports/{rid}/download", headers=h, timeout=90))
        op("DELETE /reports/{id}", lambda: httpx.delete(
            f"{base}/api/v1/reports/{rid}", headers=h, timeout=60))

        ev = op("POST /projects/{id}/evidences", lambda: httpx.post(
            f"{base}/api/v1/projects/{pid}/evidences", headers=h, timeout=60, json={
                "issue": f"D5V2b 证据 {stamp}", "amount": 1234.5, "severity": "high"}))
        eid = unwrap(ev).get("id")
        op("PUT  /projects/evidences/{id} (content edit)", lambda: httpx.put(
            f"{base}/api/v1/projects/evidences/{eid}", headers=h, timeout=60, json={
                "issue": "被改写过的证据", "amount": 999999.0, "severity": "high"}))
        op("DELETE /projects/evidences/{id}", lambda: httpx.delete(
            f"{base}/api/v1/projects/evidences/{eid}", headers=h, timeout=60))

        op("POST /bid-review/collusion/detect (detection)", lambda: httpx.post(
            f"{base}/api/v1/bid-review/collusion/detect", headers=h, timeout=90, json={
                "project_name": f"D5V2b 检测 {stamp}", "control_price": 10000000, "project_id": pid,
                "bidders": [
                    {"company_name": "A公司", "bid_price": 9850000, "legal_person": "张三",
                     "mac_address": "00:1A:2B:3C:4D:5E", "ip_address": "10.0.0.7", "is_winner": True},
                    {"company_name": "B公司", "bid_price": 9840000, "legal_person": "张三",
                     "mac_address": "00:1A:2B:3C:4D:5E", "ip_address": "10.0.0.7", "is_winner": False}]}))
        rec = op("POST /bid-review/collusion/records", lambda: httpx.post(
            f"{base}/api/v1/bid-review/collusion/records", headers=h, timeout=60, json={
                "title": f"D5V2b 记录 {stamp}", "severity": "high", "project_id": pid}))
        crid = unwrap(rec).get("id")
        op("DELETE /bid-review/collusion/records/{ref} (HARD delete)", lambda: httpx.delete(
            f"{base}/api/v1/bid-review/collusion/records/{crid}", headers=h, timeout=60))

        op("PUT  /system/settings/{key}", lambda: httpx.put(
            f"{base}/api/v1/system/settings/d5v2b_probe", headers=h, timeout=60,
            json={"value": "1", "description": "d5 v2b lab"}))
        op("DELETE /system/settings/{key}", lambda: httpx.delete(
            f"{base}/api/v1/system/settings/d5v2b_probe", headers=h, timeout=60))

        reg = op("POST /auth/register", lambda: httpx.post(
            f"{base}/api/v1/auth/register", timeout=60, json={
                "username": f"d5v2b{stamp[-4:]}", "email": f"d5v2b{stamp[-4:]}@example.invalid",
                "password": "D5v2bLab#202601"}), note="reg")
        say("   register body: " + json.dumps(reg, ensure_ascii=False)[:260])

        op("POST /admin/api-keys (log_action buffered path)", lambda: httpx.post(
            f"{base}/api/v1/admin/api-keys", headers=h, timeout=60, json={
                "name": f"d5v2bkey{stamp}", "scopes": ["read"]}))

        ver = op("POST /audit-events/verify (chain self-check)", lambda: httpx.post(
            f"{base}/api/v1/audit-events/verify", headers=h, timeout=120))
        say("   verify body: " + json.dumps(ver, ensure_ascii=False)[:260])

        op("PUT  /projects/{id} (update project)", lambda: httpx.put(
            f"{base}/api/v1/projects/{pid}", headers=h, timeout=60, json={
                "name": f"D5V2b 改名 {stamp}", "description": "lab2"}))
        op("DELETE /projects/{id} (cascade delete)", lambda: httpx.delete(
            f"{base}/api/v1/projects/{pid}", headers=h, timeout=60))
        op("POST /auth/logout (last)", lambda: httpx.post(
            f"{base}/api/v1/auth/logout", headers=h, timeout=60))

        total = int(con.execute("select count(*) from audit_events").fetchone()[0])
        say("")
        say(f"SUMMARY privileged ops={len(rows)} ops_that_left_chain_row="
            f"{sum(1 for _, _, n, _ in rows if n)} chain_rows_this_run={total - base_rows}")
        say("actions whole table: " + json.dumps(
            con.execute("select action, count(*) from audit_events group by action order by 2 desc").fetchall(),
            ensure_ascii=False))
        say("NO chain row for: " + json.dumps([l for l, _, n, _ in rows if not n], ensure_ascii=False))
        say("HTTP non-2xx (op not really performed): " + json.dumps(
            [f"{l} -> {c}" for l, c, _, _ in rows if not (200 <= c < 300)], ensure_ascii=False))
        con.close()
    finally:
        hs.shutdown(handle, grace_s=25.0)
        con2 = sqlite3.connect(db, timeout=20.0)
        try:
            say("post-shutdown actions: " + json.dumps(
                con2.execute("select action, count(*) from audit_events group by action order by 2 desc").fetchall(),
                ensure_ascii=False))
        finally:
            con2.close()
        (SCRATCH / "out_v2b.txt").write_text("\n".join(OUT) + "\n", encoding="utf-8")
        say(f"output kept at {SCRATCH / 'out_v2b.txt'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
