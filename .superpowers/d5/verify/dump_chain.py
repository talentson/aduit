"""Dump the chain rows left by a lab run (argv[1] = scratch db path)."""
from __future__ import annotations

import sqlite3
import sys

db = sys.argv[1]
con = sqlite3.connect(db, timeout=20.0)
try:
    print("db:", db)
    for row in con.execute(
        "select seq, action, user_id, username, method, path, status_code, resource,"
        " substr(payload_json,1,200) from audit_events order by seq"
    ).fetchall():
        print(row)
    print("columns:", [c[1] for c in con.execute("PRAGMA table_info(audit_events)").fetchall()])
    print("reports rows:", con.execute("select count(*) from reports").fetchone()[0])
    print("reports rows created today by lab:", con.execute(
        "select count(*) from reports where created_at >= date('now')").fetchone()[0])
finally:
    con.close()
