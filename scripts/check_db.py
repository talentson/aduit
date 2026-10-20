import sqlite3

conn = sqlite3.connect('./data/audit.db')
cur = conn.cursor()
cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
tables = [r[0] for r in cur.fetchall()]
print('Tables:')
for t in tables:
    print(f'  - {t}')
    cur.execute(f'PRAGMA table_info({t})')
    cols = [c[1] for c in cur.fetchall()]
    print(f'    columns: {cols}')
    cur.execute(f'SELECT COUNT(*) FROM {t}')
    cnt = cur.fetchone()[0]
    print(f'    rows: {cnt}')
conn.close()
