import sqlite3, sys
sys.stdout.reconfigure(encoding='utf-8')
conn = sqlite3.connect(r'E:\audit\audit_system.db')
cur = conn.cursor()
rows = cur.execute("SELECT case_name, problem_desc, LENGTH(problem_desc) as ln FROM cases WHERE LENGTH(problem_desc) < 300 ORDER BY ln LIMIT 5").fetchall()
for r in rows:
    print(f"[{r[2]}字] {r[0][:60]}")
    desc = r[1]
    has_template = '【审计案例】' in desc or '【审计背景】' in desc
    print(f"  模板标记: {has_template}")
    print(f"  内容: {desc[:250]}")
    print()
conn.close()