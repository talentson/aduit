import sqlite3, sys
sys.stdout.reconfigure(encoding='utf-8')

DB_PATH = r"E:\audit\audit_system.db"

# 分类规则
VTYPE_RULES = [
    (['挪用', '套取', '骗取', '截留'], '挪用资金'),
    (['招标', '投标', '中标', '串标', '围标'], '程序违规'),
    (['合同'], '合同管理违规'),
    (['采购'], '违规采购'),
    (['财务', '会计', '凭证', '账务', '核算'], '财务管理违规'),
    (['资金', '拨款', '经费'], '资金管理违规'),
    (['工程', '施工', '建设'], '工程违规'),
    (['审批', '程序', '许可'], '程序违规'),
]

def classify_text(text):
    text = text.lower()
    for keywords, vtype in VTYPE_RULES:
        for kw in keywords:
            if kw in text:
                return vtype
    return '财务管理违规'  # 默认

conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()

# 重新分类"序号违规"
cases = cur.execute("""
    SELECT id, case_name, problem_desc
    FROM cases 
    WHERE violation_type = '序号违规'
""").fetchall()

print(f"序号违规案例: {len(cases)} 条")

reclassified = {}
for cid, name, desc in cases:
    vtype = classify_text(f"{name} {desc}")
    reclassified[vtype] = reclassified.get(vtype, 0) + 1
    cur.execute("UPDATE cases SET violation_type = ? WHERE id = ?", (vtype, cid))

conn.commit()

print(f"\n分类结果:")
for vtype, cnt in sorted(reclassified.items(), key=lambda x: -x[1]):
    print(f"  {vtype}: {cnt}")

# 最终统计
print(f"\n最终违规类型分布TOP15:")
final = cur.execute("""
    SELECT violation_type, COUNT(*) 
    FROM cases 
    GROUP BY violation_type 
    ORDER BY 2 DESC
    LIMIT 15
""").fetchall()

total = 0
for vt, cnt in final:
    print(f"  {vt}: {cnt}")
    total += cnt

print(f"\n案例库总量: {cur.execute('SELECT COUNT(*) FROM cases').fetchone()[0]}")

conn.close()
