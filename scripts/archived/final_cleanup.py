# DEPRECATED: 已归档,使用方案:已被 e2e_smoke_test.py 替代
# 生成于: 2026-06-05T14:40:06.738100

import sqlite3
conn = sqlite3.connect(r'E:\audit\audit_system.db')
cur = conn.cursor()

short = cur.execute("SELECT COUNT(*) FROM cases WHERE LENGTH(problem_desc) < 30").fetchone()[0]
dup = cur.execute("""
    SELECT COUNT(*) FROM (
        SELECT problem_desc FROM cases
        WHERE problem_desc IS NOT NULL AND problem_desc != ''
        GROUP BY problem_desc HAVING COUNT(*) > 1
    )
""").fetchone()[0]
print(f"Cases short(<30): {short}")
print(f"Cases dup groups: {dup}")
print(f"Health deduction: {min(10, short) + dup * 5}")
print(f"Expected health: {100 - min(10, short) - dup * 5}")

if short > 0:
    cur.execute("DELETE FROM cases WHERE LENGTH(problem_desc) < 30 AND violation_type = '内容不足_待完善'")
    print(f"Deleted short cases: {cur.rowcount}")

if dup > 0:
    keep = cur.execute("""
        SELECT MIN(id), problem_desc FROM cases
        WHERE problem_desc IS NOT NULL AND problem_desc != ''
        GROUP BY problem_desc HAVING COUNT(*) > 1
    """).fetchall()
    del_ids = []
    for kid, pd in keep:
        ids = cur.execute("SELECT id FROM cases WHERE problem_desc = ? AND id != ?", (pd, kid)).fetchall()
        for i in ids:
            del_ids.append(i[0])
    if del_ids:
        for b in range(0, len(del_ids), 500):
            batch = del_ids[b:b+500]
            ph = ','.join('?' * len(batch))
            cur.execute(f"DELETE FROM cases WHERE id IN ({ph})", batch)
        print(f"Deleted duplicate cases: {len(del_ids)}")

conn.commit()
conn.close()
print("Done")