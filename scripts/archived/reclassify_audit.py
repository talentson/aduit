import sqlite3, sys, re
sys.stdout.reconfigure(encoding='utf-8')

DB_PATH = r"E:\audit\audit_system.db"
conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()

print("【处理审计取证类300条案例】\n")

# 这些案例的violation_type是"审计取证"，不是真正的违规类型
# 需要根据内容重新分类

VTYPE_RULES = [
    (['挪用', '截留', '挤占'], '挪用资金'),
    (['套取', '骗取', '虚报', '冒领'], '骗取资金'),
    (['贪污', '受贿', '行贿'], '贪污受贿'),
    (['侵占', '私分'], '侵占资产'),
    (['串标', '围标'], '串通投标'),
    (['转包', '违法分包'], '转包违法分包'),
    (['小金库', '账外'], '私设小金库'),
    (['招标', '投标', '中标', '评标'], '程序违规'),
    (['合同'], '合同管理违规'),
    (['工程', '施工', '竣工'], '工程违规'),
    (['财务', '会计', '凭证'], '财务管理违规'),
    (['资金', '拨款'], '资金管理违规'),
    (['预算'], '预算管理违规'),
    (['采购'], '违规采购'),
    (['土地', '用地', '征地'], '土地违规'),
    (['环保', '生态'], '环保违规'),
    (['医保', '社保'], '社保违规'),
]

def classify(text):
    text = text.lower()
    for kws, vt in VTYPE_RULES:
        for kw in kws:
            if kw in text:
                return vt
    return '工程违规'  # 默认

# 统计重新分类结果
reclass = {}
unchanged = []

cases = cur.execute("""
    SELECT id, case_name, problem_desc
    FROM cases
    WHERE violation_type = '审计取证'
""").fetchall()

print(f"审计取证类案例: {len(cases)}条")

for cid, name, desc in cases:
    new_type = classify(f"{name} {desc}")
    reclass[new_type] = reclass.get(new_type, 0) + 1
    cur.execute("UPDATE cases SET violation_type = ? WHERE id = ?", (new_type, cid))

conn.commit()

print("\n重新分类结果:")
for vt, cnt in sorted(reclass.items(), key=lambda x: -x[1]):
    print(f"  {vt}: {cnt}")

# 最终统计
print("\n【清理后最终违规类型TOP15】")
vtypes = cur.execute("""
    SELECT violation_type, COUNT(*) as cnt
    FROM cases
    WHERE violation_type != '内容不足'
    GROUP BY violation_type
    ORDER BY cnt DESC
    LIMIT 15
""").fetchall()

total = sum(v[1] for v in vtypes)
for vt, cnt in vtypes:
    pct = cnt / total * 100
    bar = '█' * int(pct / 2)
    print(f"  {vt:15} {cnt:4} ({pct:5.1f}%) {bar}")

# 数据质量重评
print("\n【清理后质量评分】")
total_all = cur.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
valid = cur.execute("""
    SELECT COUNT(*) FROM cases 
    WHERE LENGTH(problem_desc) >= 200
    AND violation_type NOT IN ('内容不足')
""").fetchone()[0]
short = cur.execute("SELECT COUNT(*) FROM cases WHERE LENGTH(problem_desc) < 30").fetchone()[0]

print(f"  案例总量: {total_all}")
print(f"  有效案例(>=200字): {valid} ({valid/total_all*100:.1f}%)")
print(f"  过短案例(<30字): {short}")

# 内容长度分布
print("\n【清理后内容长度分布】")
lengths = cur.execute("""
    SELECT 
        CASE 
            WHEN LENGTH(problem_desc) < 50 THEN '过短(<50)'
            WHEN LENGTH(problem_desc) < 200 THEN '短(50-200)'
            WHEN LENGTH(problem_desc) < 500 THEN '中等(200-500)'
            WHEN LENGTH(problem_desc) < 1000 THEN '较长(500-1000)'
            ELSE '完整(>1000)'
        END as cat,
        COUNT(*)
    FROM cases
    WHERE violation_type != '内容不足'
    GROUP BY cat
    ORDER BY 
        CASE cat
            WHEN '过短(<50)' THEN 1 WHEN '短(50-200)' THEN 2
            WHEN '中等(200-500)' THEN 3 WHEN '较长(500-1000)' THEN 4
            WHEN '完整(>1000)' THEN 5 END
""").fetchall()

for cat, cnt in lengths:
    pct = cnt / total_all * 100
    bar = '█' * int(pct / 2)
    print(f"  {cat:15} {cnt:4} ({pct:5.1f}%) {bar}")

conn.close()
print("\n✅ 审计取证类重新分类完成")
