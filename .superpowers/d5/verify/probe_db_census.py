"""Read-only census of audit_findings.created_by in the LIVE dev DB.

Opened with mode=ro&immutable=1 so no -wal/-shm sidecars are created.
The connection is closed explicitly (a `with sqlite3.connect(...)` does NOT close).
"""
from __future__ import annotations

import sqlite3

LIVE = "file:D:/工作/audit/data/audit.db?mode=ro&immutable=1"

QUERIES = [
    ("total findings", "select count(*) from audit_findings"),
    ("created_by IS NULL", "select count(*) from audit_findings where created_by is null"),
    ("created_by empty string", "select count(*) from audit_findings where created_by = ''"),
    ("created_by whitespace-only", "select count(*) from audit_findings where created_by is not null and trim(created_by) = ''"),
    ("NULL/empty by kind", "select kind, count(*) from audit_findings where created_by is null or trim(created_by) = '' group by kind order by 2 desc"),
    ("NULL/empty AND high severity AND not envelope",
     "select count(*) from audit_findings where (created_by is null or trim(created_by) = '') "
     "and severity in ('high','高','重大','严重') and kind not in ('detection_run')"),
    ("projects hit by that shape",
     "select project_id, count(*) from audit_findings where (created_by is null or trim(created_by) = '') "
     "and severity in ('high','高','重大','严重') and kind not in ('detection_run') group by project_id order by 2 desc limit 20"),
    ("reviewed=1 but reviewed_by empty/NULL", "select count(*) from audit_findings where reviewed = 1 and (reviewed_by is null or reviewed_by = '')"),
    ("distinct created_by values (top 15)", "select created_by, count(*) from audit_findings group by created_by order by 2 desc limit 15"),
    ("schema of created_by", "select sql from sqlite_master where type='table' and name='audit_findings'"),
]


def main() -> int:
    conn = sqlite3.connect(LIVE, uri=True)
    try:
        for label, sql in QUERIES:
            try:
                rows = conn.execute(sql).fetchall()
            except sqlite3.Error as exc:
                print(f"{label}: ERROR {exc}")
                continue
            if label == "schema of created_by":
                print("=== table sql ===")
                print(rows[0][0] if rows else "(none)")
                continue
            print(f"{label}: {rows if len(rows) != 1 else rows[0][0]}")
    finally:
        conn.close()
    print("closed ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
