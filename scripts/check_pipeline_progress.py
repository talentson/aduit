import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding='utf-8')
conn = sqlite3.connect(r'E:\audit\audit_system.db')
cur = conn.cursor()
r = cur.execute("SELECT COUNT(*) FROM cases WHERE problem_desc LIKE '%【审计背景】%'").fetchone()[0]
print(f"含审计背景: {r}")
r2 = cur.execute("SELECT COUNT(*) FROM cases WHERE problem_desc LIKE '%【审计案例】%'").fetchone()[0]
print(f"含审计案例模板: {r2}")
r3 = cur.execute("SELECT AVG(LENGTH(problem_desc)) FROM cases").fetchone()[0]
print(f"平均长度: {r3:.0f} 字")
conn.close()
