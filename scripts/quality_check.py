import sqlite3, sys, json, re
sys.stdout.reconfigure(encoding='utf-8')

DB_PATH = r"E:\audit\audit_system.db"
conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()

print("=" * 60)
print("审计知识库数据质量测试报告")
print("=" * 60)

# 1. 基础统计
print("\n【1. 基础统计】")
for table in ['regulations', 'knowledge_items', 'cases', 'knowledge_graph']:
    cnt = cur.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    print(f"  {table}: {cnt}")

# 2. 案例库质量分析
print("\n【2. 案例库质量分析】")
total_cases = cur.execute("SELECT COUNT(*) FROM cases").fetchone()[0]

# 2.1 内容长度分布
lengths = cur.execute("""
    SELECT 
        CASE 
            WHEN LENGTH(problem_desc) < 50 THEN '过短(<50)'
            WHEN LENGTH(problem_desc) < 200 THEN '短(50-200)'
            WHEN LENGTH(problem_desc) < 500 THEN '中等(200-500)'
            WHEN LENGTH(problem_desc) < 1000 THEN '较长(500-1000)'
            ELSE '完整(>1000)'
        END as len_cat,
        COUNT(*) as cnt
    FROM cases
    GROUP BY len_cat
    ORDER BY 
        CASE len_cat
            WHEN '过短(<50)' THEN 1
            WHEN '短(50-200)' THEN 2
            WHEN '中等(200-500)' THEN 3
            WHEN '较长(500-1000)' THEN 4
            WHEN '完整(>1000)' THEN 5
        END
""").fetchall()

print("  内容长度分布:")
for cat, cnt in lengths:
    pct = cnt / total_cases * 100
    bar = '█' * int(pct / 2)
    print(f"    {cat}: {cnt} ({pct:.1f}%) {bar}")

# 2.2 缺失字段
null_stats = {}
for col in ['case_name', 'problem_desc', 'violation_type', 'source']:
    null_cnt = cur.execute(f"SELECT COUNT(*) FROM cases WHERE {col} IS NULL OR {col} = ''").fetchone()[0]
    null_stats[col] = null_cnt
    pct = null_cnt / total_cases * 100
    print(f"  字段缺失: {col} = {null_cnt} ({pct:.1f}%)")

# 2.3 重复检测
dup_content = cur.execute("""
    SELECT problem_desc, COUNT(*) as cnt
    FROM cases
    WHERE problem_desc IS NOT NULL AND problem_desc != ''
    GROUP BY problem_desc
    HAVING cnt > 1
    ORDER BY cnt DESC
    LIMIT 10
""").fetchall()

print(f"\n  内容重复(前10):")
if dup_content:
    for desc, cnt in dup_content:
        print(f"    [{cnt}次] {desc[:50]}...")
else:
    print("    无重复")

# 2.4 抽样检测 - 随机抽取5条案例
print(f"\n【3. 案例内容抽样检测】")
samples = cur.execute("""
    SELECT id, case_name, violation_type, problem_desc, source
    FROM cases
    WHERE violation_type != '审计取证'
    ORDER BY RANDOM()
    LIMIT 5
""").fetchall()

for i, (cid, name, vtype, desc, source) in enumerate(samples):
    print(f"\n  案例{i+1}: [{vtype}]")
    print(f"    标题: {name[:60]}")
    print(f"    内容: {desc[:150]}..." if desc else "    内容: (空)")
    print(f"    来源: {source[:50] if source else '(无)'}")
    
    # 检查内容质量
    if not desc or len(desc) < 30:
        print(f"    ⚠️ 内容过短或为空")
    elif desc in name:
        print(f"    ⚠️ 内容与标题高度重复")
    else:
        print(f"    ✅ 内容质量良好")

# 4. 法规库质量
print(f"\n【4. 法规库质量】")
reg_total = cur.execute("SELECT COUNT(*) FROM regulations").fetchone()[0]
reg_null = cur.execute("SELECT COUNT(*) FROM regulations WHERE content IS NULL OR content = ''").fetchone()[0]
print(f"  总量: {reg_total}, 空内容: {reg_null} ({reg_null/reg_total*100:.1f}%)")

# 法规类别分布
reg_cats = cur.execute("""
    SELECT category, COUNT(*) 
    FROM regulations 
    GROUP BY category 
    ORDER BY 2 DESC
    LIMIT 10
""").fetchall()
print(f"  类别TOP10:")
for cat, cnt in reg_cats:
    print(f"    {cat}: {cnt}")

# 5. 知识图谱质量
print(f"\n【5. 知识图谱质量】")
kg_total = cur.execute("SELECT COUNT(*) FROM knowledge_graph").fetchone()[0]
kg_null = cur.execute("SELECT COUNT(*) FROM knowledge_graph WHERE related_entity IS NULL OR related_entity = ''").fetchone()[0]
print(f"  总量: {kg_total}, 孤立实体: {kg_null} ({kg_null/kg_total*100:.1f}%)")

# 违规行为实体
vw_cnt = cur.execute("SELECT COUNT(*) FROM knowledge_graph WHERE entity_type = '违规行为'").fetchone()[0]
print(f"  违规行为实体: {vw_cnt}")

# 6. 违规类型分布
print(f"\n【6. 违规类型分布】")
vtypes = cur.execute("""
    SELECT violation_type, COUNT(*) as cnt
    FROM cases
    GROUP BY violation_type
    ORDER BY cnt DESC
""").fetchall()

total = sum(v[1] for v in vtypes)
for vtype, cnt in vtypes:
    pct = cnt / total * 100
    bar = '█' * int(pct / 2)
    flag = ''
    if vtype == '其他违规' and pct > 10:
        flag = ' ⚠️ 过高'
    if vtype == '审计取证':
        flag = ' ℹ️ 非违规案例'
    print(f"  {vtype:15} {cnt:4} ({pct:5.1f}%) {bar}{flag}")

# 7. 来源分析
print(f"\n【7. 来源分析】")
sources = cur.execute("""
    SELECT category, COUNT(*) as cnt
    FROM cases
    GROUP BY category
    ORDER BY cnt DESC
""").fetchall()

for cat, cnt in sources:
    print(f"  {cat}: {cnt}")

# 8. 质量评分
print(f"\n【8. 质量评分】")
scores = {}

# 内容完整度
proper_cases = cur.execute("""
    SELECT COUNT(*) FROM cases 
    WHERE violation_type NOT IN ('审计取证', '其他违规')
    AND LENGTH(problem_desc) >= 200
""").fetchone()[0]
scores['内容完整度'] = proper_cases / total_cases * 100

# 来源可追溯
sourced = cur.execute("SELECT COUNT(*) FROM cases WHERE source IS NOT NULL AND source != ''").fetchone()[0]
scores['来源追溯'] = sourced / total_cases * 100

# 违规类型覆盖
real_violations = cur.execute("""
    SELECT COUNT(DISTINCT violation_type) 
    FROM cases 
    WHERE violation_type NOT IN ('审计取证', '其他违规')
""").fetchone()[0]
scores['违规类型覆盖'] = min(real_violations / 20 * 100, 100)

for metric, score in scores.items():
    status = '✅' if score >= 70 else '⚠️' if score >= 50 else '❌'
    print(f"  {metric}: {score:.1f}% {status}")

overall = sum(scores.values()) / len(scores)
print(f"\n  综合质量: {overall:.1f}%")

conn.close()
print("\n" + "=" * 60)
