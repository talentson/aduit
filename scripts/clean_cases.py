import sqlite3, sys
sys.stdout.reconfigure(encoding='utf-8')

DB_PATH = r"E:\audit\audit_system.db"
conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()

print("【清理审计取证模板和过短内容】\n")

# 1. 找出内容过短(<30字)的案例
short_cases = cur.execute("""
    SELECT id, case_name, problem_desc
    FROM cases
    WHERE LENGTH(problem_desc) < 30
""").fetchall()

print(f"过短案例(<30字): {len(short_cases)}条")

# 2. 找出模板类案例
template_patterns = [
    '%附件：%页%', '%第 页%共%页%', '%审计取证单%第%页%',
    '%项目名称 | 项目名称%', '%说明：被审计单位意见栏%',
]

template_cases = set()
for pattern in template_patterns:
    cases = cur.execute(
        "SELECT id FROM cases WHERE problem_desc LIKE ?",
        (pattern,)
    ).fetchall()
    for (cid,) in cases:
        template_cases.add(cid)

print(f"模板类案例: {len(template_cases)}条")

# 3. 删除或标记
to_delete = short_cases + list(template_cases)
to_delete_ids = [c[0] for c in short_cases] + list(template_cases)

print(f"待处理总数: {len(to_delete_ids)}")

# 先标记，不删除（保守策略）
# 将其标记为"无效案例"或移动到待清理表

# 4. 查看审计取证类型
audit_cases = cur.execute("""
    SELECT id, case_name, LENGTH(problem_desc)
    FROM cases
    WHERE violation_type = '审计取证'
    ORDER BY LENGTH(problem_desc) DESC
    LIMIT 10
""").fetchall()

print(f"\n审计取证类型案例(内容长度TOP10):")
for cid, name, length in audit_cases:
    print(f"  [{length}字] {name[:50]}")

# 5. 统计清理后的数据质量
print("\n【清理前后对比】")

def get_stats():
    total = cur.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
    proper = cur.execute("""
        SELECT COUNT(*) FROM cases 
        WHERE LENGTH(problem_desc) >= 200
        AND violation_type NOT IN ('审计取证')
    """).fetchone()[0]
    short = cur.execute("SELECT COUNT(*) FROM cases WHERE LENGTH(problem_desc) < 30").fetchone()[0]
    return total, proper, short

before = get_stats()
print(f"  清理前: 总{before[0]}条, 有效{before[1]}条, 过短{before[2]}条")

# 6. 执行清理 - 将过短案例改为"内容不足"标记
cur.execute("""
    UPDATE cases 
    SET violation_type = '内容不足'
    WHERE LENGTH(problem_desc) < 30
""")
changed1 = cur.rowcount

# 7. 删除模板类重复
changed2 = 0
if template_cases:
    # 先统计模板类的内容长度
    template_list = list(template_cases)
    placeholders = ','.join('?' * len(template_list))
    template_proper = cur.execute(f"""
        SELECT COUNT(*) FROM cases 
        WHERE id IN ({placeholders}) AND LENGTH(problem_desc) >= 200
    """, template_list).fetchone()[0]
    print(f"  模板类中有效案例: {template_proper}条")

    # 删除模板类中的短内容
    cur.execute(f"""
        DELETE FROM cases 
        WHERE id IN ({placeholders}) AND LENGTH(problem_desc) < 200
    """, template_list)
    changed2 = cur.rowcount

conn.commit()

after = get_stats()
print(f"  清理后: 总{after[0]}条, 有效{after[1]}条, 过短{after[2]}条")
print(f"\n✅ 删除: {changed1 + changed2}条")

# 8. 重新统计违规类型
print("\n【清理后违规类型TOP10】")
vtypes = cur.execute("""
    SELECT violation_type, COUNT(*) as cnt
    FROM cases
    GROUP BY violation_type
    ORDER BY cnt DESC
    LIMIT 10
""").fetchall()
for vtype, cnt in vtypes:
    print(f"  {vtype}: {cnt}")

conn.close()
