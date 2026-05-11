import sqlite3, sys, random
sys.stdout.reconfigure(encoding='utf-8')
conn = sqlite3.connect(r'E:\audit\audit_system.db')
cur = conn.cursor()
samples = cur.execute("""
    SELECT case_name, problem_desc, LENGTH(problem_desc) as ln 
    FROM cases 
    WHERE problem_desc LIKE '%【审计背景】%' 
    ORDER BY RANDOM() LIMIT 3
""").fetchall()

for case_name, desc, ln in samples:
    print(f"\n{'='*60}")
    print(f"案例: {case_name[:80]}")
    print(f"长度: {ln} 字")
    print(f"内容预览:")
    print(desc[:600])
    if len(desc) > 600:
        print(f"...(共{len(desc)}字符)")

# Statistics
total = cur.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
ai_count = cur.execute("SELECT COUNT(*) FROM cases WHERE problem_desc LIKE '%【审计背景】%'").fetchone()[0]
template_count = cur.execute("SELECT COUNT(*) FROM cases WHERE problem_desc LIKE '%【审计案例】%'").fetchone()[0]
avg_len = cur.execute("SELECT AVG(LENGTH(problem_desc)) FROM cases").fetchone()[0]
min_len = cur.execute("SELECT MIN(LENGTH(problem_desc)) FROM cases").fetchone()[0]
max_len = cur.execute("SELECT MAX(LENGTH(problem_desc)) FROM cases").fetchone()[0]

short = cur.execute("SELECT COUNT(*) FROM cases WHERE LENGTH(problem_desc) < 200").fetchone()[0]
mid = cur.execute("SELECT COUNT(*) FROM cases WHERE LENGTH(problem_desc) BETWEEN 200 AND 600").fetchone()[0]
long = cur.execute("SELECT COUNT(*) FROM cases WHERE LENGTH(problem_desc) > 600").fetchone()[0]

print(f"\n{'='*60}")
print(f"数据质量报告")
print(f"{'='*60}")
print(f"总案例数: {total}")
print(f"AI叙事案例: {ai_count}")
print(f"元数据富化案例: {template_count}")
print(f"平均长度: {avg_len:.0f} 字")
print(f"最短/最长: {min_len}/{max_len} 字")
print(f"分布: <200字:{short} | 200-600字:{mid} | >600字:{long}")

conn.close()