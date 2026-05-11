#!/usr/bin/env python3
"""
从抓取的网页内容中提取结构化违规案例
导入到cases表和knowledge_items表
"""
import json, sys, os, re, sqlite3, hashlib, time
sys.stdout.reconfigure(encoding='utf-8')

DB_PATH = r"E:\audit\audit_system.db"
INPUT = r"E:\audit\audit_data\web_scraping\fetched_cases_20260413.json"

# 违规类型映射
VTYPE_MAP = {
    '挪用': '挪用资金', '贪污': '贪污受贿', '受贿': '贪污受贿',
    '行贿': '贪污受贿', '侵占': '侵占资产', '骗取': '骗取资金',
    '套取': '骗取资金', '虚列': '虚列支出', '违规列支': '虚列支出',
    '串标': '串通投标', '串通投标': '串通投标', '围标': '串通投标',
    '转包': '转包违法分包', '违法分包': '转包违法分包',
    '超预算': '超预算支出', '超标': '超预算支出',
    '违规采购': '违规采购', '采购违规': '违规采购',
    '违规收费': '违规收费', '乱收费': '违规收费',
    '虚假发票': '虚假票据', '假发票': '虚假票据',
    '小金库': '私设小金库', '账外': '私设小金库',
    '工程': '工程违规', '建设': '程序违规',
    '社保': '社保违规', '医保': '社保违规',
    '扶贫': '截留挪用惠农资金', '惠农': '截留挪用惠农资金',
    '举债': '违规举债', '地方债': '违规举债',
    '房产': '违规处置资产', '土地': '违规处置资产',
    '招标': '程序违规', '投标': '程序违规',
    '贷款': '金融违规', '金融': '金融违规', '银行': '金融违规',
}

def classify_vtype(text):
    """根据文本分类违规类型"""
    for keyword, vtype in VTYPE_MAP.items():
        if keyword in text:
            return vtype
    return '其他违规'

def extract_cases_from_text(content, title, source_url):
    """从文本中提取案例"""
    cases = []
    
    # 模式1: 编号列表 "一、二、三、" 或 "1. 2. 3." 或 "（一）（二）"
    # 找包含违规关键词的段落
    paragraphs = re.split(r'\n+', content)
    
    case_buffer = []
    case_title = ""
    
    for para in paragraphs:
        para = para.strip()
        if not para or len(para) < 10:
            continue
        
        # 检测是否是案例标题
        is_heading = bool(re.match(r'^[一二三四五六七八九十\d]+[、.．）]\s*', para))
        is_heading = is_heading or bool(re.match(r'^[（(]\s*[一二三四五六七八九十\d]+\s*[）)]\s*', para))
        
        # 检测违规关键词
        has_violation = any(kw in para for kw in ['违规', '违法', '违纪', '挪用', '贪污', '受贿',
            '侵占', '骗取', '套取', '虚列', '串标', '超预算', '小金库', '处罚', '处分',
            '移送', '查处', '整改', '罚款', '追缴', '收缴'])
        
        if is_heading and has_violation:
            # 保存上一个案例
            if case_buffer:
                case_text = '\n'.join(case_buffer)
                if len(case_text) > 30:
                    vtype = classify_vtype(case_text + case_title)
                    cases.append({
                        'title': case_title[:100],
                        'content': case_text[:3000],
                        'violation_type': vtype,
                        'source': source_url
                    })
            
            case_title = para
            case_buffer = [para]
        
        elif has_violation and len(para) > 20:
            if not case_buffer:
                case_title = para[:50]
            case_buffer.append(para)
    
    # 保存最后一个
    if case_buffer:
        case_text = '\n'.join(case_buffer)
        if len(case_text) > 30:
            vtype = classify_vtype(case_text + case_title)
            cases.append({
                'title': case_title[:100],
                'content': case_text[:3000],
                'violation_type': vtype,
                'source': source_url
            })
    
    return cases

# 主流程
with open(INPUT, 'r', encoding='utf-8') as f:
    docs = json.load(f)

print(f"加载: {len(docs)} 条网页")

all_cases = []
for doc in docs:
    content = doc.get('content', '')
    title = doc.get('title', '')
    url = doc.get('url', '')
    
    if len(content) < 50:
        continue
    
    cases = extract_cases_from_text(content, title, url)
    print(f"\n{title[:40]}: 提取 {len(cases)} 条案例")
    all_cases.extend(cases)

print(f"\n总计提取: {len(all_cases)} 条案例")

# 按违规类型统计
vtype_counts = {}
for c in all_cases:
    vt = c['violation_type']
    vtype_counts[vt] = vtype_counts.get(vt, 0) + 1

print("\n违规类型分布:")
for vt, cnt in sorted(vtype_counts.items(), key=lambda x: -x[1]):
    print(f"  {vt}: {cnt}")

# 写入数据库
conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()

# 获取当前最大case_id
max_id = cur.execute("SELECT MAX(id) FROM cases").fetchone()[0] or 0
added = 0
dupes = 0

for case in all_cases:
    max_id += 1
    case_id = f"web_{max_id:05d}"
    
    # MD5去重
    content_hash = hashlib.md5(case['content'][:500].encode()).hexdigest()
    existing = cur.execute(
        "SELECT id FROM cases WHERE problem_desc LIKE ?",
        (case['content'][:100] + '%',)
    ).fetchone()
    
    if existing:
        dupes += 1
        continue
    
    try:
        cur.execute("""
            INSERT INTO cases (case_id, case_name, problem_desc, violation_type, 
                             handling_result, related_regulation, source, category)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            case_id,
            case['title'][:200],
            case['content'],
            case['violation_type'],
            '',
            '',
            case['source'][:200],
            '网络采集'
        ))
        added += 1
    except Exception as ex:
        print(f"  插入失败: {ex}")

conn.commit()
total = cur.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
conn.close()

print(f"\n✅ 导入完成: 新增 {added} 条, 跳过重复 {dupes} 条")
print(f"   案例库总量: {total} 条")

# 保存报告
report = {
    "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
    "source": "网络采集(ProSearch)",
    "pages_fetched": len(docs),
    "cases_extracted": len(all_cases),
    "cases_added": added,
    "cases_duplicate": dupes,
    "total_cases": total,
    "vtype_distribution": vtype_counts
}
report_path = r"E:\audit\audit_data\case_expansion\web_import_20260413.json"
with open(report_path, 'w', encoding='utf-8') as f:
    json.dump(report, f, ensure_ascii=False, indent=2)
print(f"报告: {report_path}")
