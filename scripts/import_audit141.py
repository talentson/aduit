import json, sys, re, sqlite3, hashlib, time
sys.stdout.reconfigure(encoding='utf-8')

DB_PATH = r"E:\audit\audit_system.db"

VTYPE_MAP = {
    '挪用': '挪用资金', '贪污': '贪污受贿', '受贿': '贪污受贿',
    '行贿': '贪污受贿', '侵占': '侵占资产', '骗取': '骗取资金',
    '套取': '骗取资金', '虚列': '虚列支出', '违规操作': '程序违规',
    '串标': '串通投标', '违法分包': '转包违法分包', '转包': '转包违法分包',
    '超预算': '超预算支出', '违规采购': '违规采购', '违规收费': '违规收费',
    '小金库': '私设小金库', '违规审批': '程序违规', '违规出让': '违规处置资产',
    '土地': '违规处置资产', '金融': '金融违规', '贷款': '金融违规',
    '失职渎职': '失职渎职', '滥用职权': '滥用职权',
    '国有权益损失': '国有资产流失', '国有资产': '国有资产流失',
}

def classify_vtype(text):
    for kw, vt in VTYPE_MAP.items():
        if kw in text:
            return vt
    return '其他违规'

# 加载内容
with open(r'E:\audit\audit_data\web_scraping\fetched_cases_20260413.json', 'r', encoding='utf-8') as f:
    docs = json.load(f)

# 找到141个问题线索页面
big_doc = None
for doc in docs:
    if doc.get('content_length', 0) > 20000 or '141' in doc.get('title', ''):
        big_doc = doc
        break

if not big_doc:
    print("未找到141个问题线索页面")
    sys.exit(1)

content = big_doc['content']
print(f"内容长度: {len(content)}")

# 按编号分割
pattern = r'([一二三四五六七八九十]+[、．.]\s*)(.*?)(?=[一二三四五六七八九十]+[、．.]|$)'
matches = re.findall(pattern, content, re.DOTALL)

cases = []
for num_prefix, text in matches:
    text = text.strip()
    if len(text) < 30:
        continue
    
    # 提取标题（第一行通常是案件名称）
    lines = text.split('\n')
    case_name = lines[0][:100] if lines else ''
    
    # 提取审计发现
    audit_find = ''
    find_match = re.search(r'审计发现[，,]?\s*(.*?)(?=移送|查处|给予|判处|经)', text, re.DOTALL)
    if find_match:
        audit_find = find_match.group(1).strip()
    
    # 提取查处结果
    handling = ''
    handle_match = re.search(r'(?:给予|判处|经.*?调查[，,])\s*(.*?)(?=$|[一二三四五六七八九十]+[、．.])', text, re.DOTALL)
    if handle_match:
        handling = handle_match.group(1).strip()[:500]
    
    vtype = classify_vtype(text)
    
    cases.append({
        'case_name': case_name,
        'problem_desc': text[:2000],
        'violation_type': vtype,
        'handling_result': handling or '待补充',
        'related_regulation': '',
        'source': big_doc['url'],
        'category': '审计署移送'
    })

print(f"提取: {len(cases)} 条案例")

# 统计违规类型
vtypes = {}
for c in cases:
    vt = c['violation_type']
    vtypes[vt] = vtypes.get(vt, 0) + 1

print("\n违规类型分布:")
for vt, cnt in sorted(vtypes.items(), key=lambda x: -x[1]):
    print(f"  {vt}: {cnt}")

# 写入数据库
conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()
max_id = cur.execute("SELECT MAX(id) FROM cases").fetchone()[0] or 0

added = 0
for case in cases:
    # 去重
    dup = cur.execute("SELECT id FROM cases WHERE case_name LIKE ?",
        (case['case_name'][:50] + '%',)).fetchone()
    if dup:
        continue
    
    max_id += 1
    case_id = f"audit_{max_id:05d}"
    
    try:
        cur.execute("""INSERT INTO cases 
            (case_id, case_name, problem_desc, violation_type, handling_result,
             related_regulation, source, category)
            VALUES (?,?,?,?,?,?,?,?)""",
            (case_id, case['case_name'], case['problem_desc'], case['violation_type'],
             case['handling_result'], case['related_regulation'],
             case['source'][:200], case['category']))
        added += 1
    except Exception as ex:
        print(f"  失败: {ex}")

conn.commit()
total = cur.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
conn.close()

print(f"\n✅ 导入完成: 新增 {added} 条, 案例库总量: {total} 条")

# 保存报告
report = {
    "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
    "source": "审计署移送141个违纪违法问题线索",
    "cases_extracted": len(cases),
    "cases_added": added,
    "total_cases": total,
    "vtype_distribution": vtypes
}
report_path = r"E:\audit\audit_data\case_expansion\audit141_import_20260413.json"
with open(report_path, 'w', encoding='utf-8') as f:
    json.dump(report, f, ensure_ascii=False, indent=2)
