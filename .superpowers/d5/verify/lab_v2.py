"""D5/V2 lab — which privileged actions actually leave a row on the tamper-evident chain.

Measures per-operation deltas on audit_events in a scratch copy of data/audit.db.

    cd 'D:/工作/audit' && .venv/Scripts/python.exe -X utf8 .superpowers/d5/verify/lab_v2.py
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
RUN = "v2-" + time.strftime("%Y%m%d-%H%M%S")
SCRATCH = REPO / ".superpowers" / "d5" / "verify" / "scratch" / RUN


def say(line: str) -> None:
    OUT.append(line)
    print(line, flush=True)


def free_port() -> int:
    for p in range(19002, 19011):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))
            except OSError:
                continue
            return p
    raise SystemExit("no free port in 19002-19010")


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
    rows: list[tuple[str, int, list[str]]] = []
    try:
        hs.wait_ready(handle, timeout_s=150.0)
        con = sqlite3.connect(db, timeout=25.0)
        con.execute("PRAGMA journal_mode=WAL")

        def tail(after_seq: int) -> list[str]:
            got = con.execute(
                "select action from audit_events where seq > ? order by seq", (after_seq,)
            ).fetchall()
            return [g[0] for g in got]

        def max_seq() -> int:
            return int(con.execute("select coalesce(max(seq),0) from audit_events").fetchone()[0])

        def op(label: str, fn) -> object:
            s0 = max_seq()
            try:
                resp = fn()
                code = resp.status_code
                payload = None
                try:
                    payload = resp.json()
                except Exception:
                    pass
            except Exception as exc:  # noqa: BLE001
                code, payload = -1, {"err": str(exc)[:120]}
            time.sleep(1.2)  # let the 5s-flush window / buffered writer settle a bit
            new = tail(s0)
            rows.append((label, code, new))
            say(f"{label:52} http={code:<5} new_chain_rows={new}")
            return payload

        # baseline: how many chain rows already exist in the copy
        base_rows = int(con.execute("select count(*) from audit_events").fetchone()[0])
        say(f"baseline audit_events rows in fresh copy = {base_rows}")
        say("--- this run, op by op ---")

        login_body = op("POST /auth/login (admin)", lambda: httpx.post(
            f"{base}/api/v1/auth/login", json={"username": "admin", "password": pw}, timeout=60))
        tok = unwrap(login_body).get("access_token")
        h = {"Authorization": f"Bearer {tok}"}
        stamp = time.strftime("%H%M%S")

        proj_body = op("POST /projects/ (create project)", lambda: httpx.post(
            f"{base}/api/v1/projects/", headers=h, timeout=60, json={
                "name": f"D5V2 项目 {stamp}", "description": "lab", "audit_object": "lab",
                "audit_period": "2026-01-01~2026-12-31", "auto_scaffold": False}))
        pid = unwrap(proj_body).get("id")
        op("PUT  /projects/{id} (update project)", lambda: httpx.put(
            f"{base}/api/v1/projects/{pid}", headers=h, timeout=60, json={
                "name": f"D5V2 项目改名 {stamp}", "description": "lab2"}))

        ev_body = op("POST /projects/{id}/evidences (create evidence)", lambda: httpx.post(
            f"{base}/api/v1/projects/{pid}/evidences", headers=h, timeout=60, json={
                "issue": f"D5V2 证据 {stamp}", "amount": 1234.5, "severity": "high"}))
        eid = unwrap(ev_body).get("id")
        op("DELETE /projects/evidences/{id} (delete evidence)", lambda: httpx.delete(
            f"{base}/api/v1/projects/evidences/{eid}", headers=h, timeout=60))

        det = op("POST /bid-review/collusion/detect (detection run)", lambda: httpx.post(
            f"{base}/api/v1/bid-review/collusion/detect", headers=h, timeout=90, json={
                "project_name": f"D5V2 检测 {stamp}", "control_price": 10000000, "project_id": pid,
                "bidders": [
                    {"company_name": "A公司", "bid_price": 9850000, "legal_person": "张三",
                     "mac_address": "00:1A:2B:3C:4D:5E", "ip_address": "10.0.0.7", "is_winner": True},
                    {"company_name": "B公司", "bid_price": 9840000, "legal_person": "张三",
                     "mac_address": "00:1A:2B:3C:4D:5E", "ip_address": "10.0.0.7", "is_winner": False},
                ]}))
        fids = []
        fl = httpx.get(f"{base}/api/v1/findings", headers=h, timeout=60,
                       params={"project_id": pid, "limit": 50})
        if fl.status_code < 300:
            fids = [i["id"] for i in unwrap(fl.json()).get("items", [])]
        say(f"  findings for project: http={fl.status_code} n={len(fids)}")

        if fids:
            op("POST /findings/{id}/review (human review)", lambda: httpx.post(
                f"{base}/api/v1/findings/{fids[0]}/review", headers=h, timeout=60,
                json={"reviewed": True}))

        rep = op("POST /reports/ (generate formal report)", lambda: httpx.post(
            f"{base}/api/v1/reports/", headers=h, timeout=90, json={
                "project_id": pid, "project_name": f"D5V2 项目 {stamp}", "format": "json",
                "issues": [{"issue": "lab issue", "severity": "high"}]}))
        rid = unwrap(rep).get("id")
        op("POST /reports/{id}/finalize (定稿)", lambda: httpx.post(
            f"{base}/api/v1/reports/{rid}/finalize", headers=h, timeout=90, json={}))
        op("POST /reports/from-project/{id} (auto generate)", lambda: httpx.post(
            f"{base}/api/v1/reports/from-project/{pid}?format=json", headers=h, timeout=90))
        op("DELETE /reports/{id} (delete report)", lambda: httpx.delete(
            f"{base}/api/v1/reports/{rid}", headers=h, timeout=60))

        op("PUT  /system/settings/{key} (system_settings write)", lambda: httpx.put(
            f"{base}/api/v1/system/settings/d5v2_probe", headers=h, timeout=60,
            json={"value": "1", "description": "d5 v2 lab"}))
        op("DELETE /system/settings/{key}", lambda: httpx.delete(
            f"{base}/api/v1/system/settings/d5v2_probe", headers=h, timeout=60))

        op("POST /auth/register (new account)", lambda: httpx.post(
            f"{base}/api/v1/auth/register", timeout=60, json={
                "username": f"d5v2u{stamp[-4:]}", "email": f"d5v2{stamp[-4:]}@example.invalid",
                "password": "D5lab#2026"}))
        op("POST /admin/api-keys (create API key, log_action path)", lambda: httpx.post(
            f"{base}/api/v1/admin/api-keys", headers=h, timeout=60, json={
                "name": f"d5v2key{stamp}", "scopes": ["read"]}))
        op("POST /admin/api-keys/revoke", lambda: httpx.post(
            f"{base}/api/v1/admin/api-keys/revoke", headers=h, timeout=60, json={"key_id": "nope"}))
        op("POST /bid-review/collusion/records (finding write)", lambda: httpx.post(
            f"{base}/api/v1/bid-review/collusion/records", headers=h, timeout=60, json={
                "title": f"D5V2 记录 {stamp}", "severity": "high", "project_id": pid}))
        op("DELETE /bid-review/collusion/records/{ref} (HARD delete findings)", lambda: httpx.delete(
            f"{base}/api/v1/bid-review/collusion/records/cr-{stamp}", headers=h, timeout=60))

        # second login + logout + a failed login for the negative path
        op("POST /auth/logout", lambda: httpx.post(f"{base}/api/v1/auth/logout", headers=h, timeout=60))
        op("POST /auth/login (bad password, unknown user)", lambda: httpx.post(
            f"{base}/api/v1/auth/login", json={"username": "nosuchuser99", "password": "Wrong#Pass123"},
            timeout=60))
        op("POST /audit-events/verify (re-verify the chain itself)", lambda: httpx.post(
            f"{base}/api/v1/audit-events/verify", headers=h, timeout=120))
        op("DELETE /projects/{id} (delete project, cascade)", lambda: httpx.delete(
            f"{base}/api/v1/projects/{pid}", headers=h, timeout=60))

        # ---- summary ----
        total = int(con.execute("select count(*) from audit_events").fetchone()[0])
        by_action = con.execute(
            "select action, count(*) from audit_events group by action order by 2 desc").fetchall()
        ops = len(rows)
        covered = sum(1 for _, _, new in rows if new)
        say("")
        say(f"SUMMARY privileged ops attempted={ops} ops_that_left_a_chain_row={covered} "
            f"chain_rows_written_this_run={total - base_rows}")
        say("actions on chain (whole table): " + json.dumps(by_action, ensure_ascii=False))
        say("ACTIONS_NOT_ON_CHAIN for: " + json.dumps(
            [label for label, _, new in rows if not new], ensure_ascii=False))
        rep2 = con.execute("select count(*) from reports").fetchone()[0]
        say(f"reports rows in db = {rep2}")
        con.close()
    finally:
        hs.shutdown(handle, grace_s=25.0)
        say("server shut down")
        # re-check after shutdown: anything the buffer flushed on its way out?
        con2 = sqlite3.connect(db, timeout=20.0)
        try:
            say("post-shutdown audit_events by action: " + json.dumps(
                con2.execute("select action, count(*) from audit_events group by action order by 2 desc").fetchall(),
                ensure_ascii=False))
        finally:
            con2.close()
        (SCRATCH / "out_v2.txt").write_text("\n".join(OUT) + "\n", encoding="utf-8")
        say(f"output kept at {SCRATCH / 'out_v2.txt'}")
        say(f"scratch db kept at {db}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
