# DEPRECATED: 已归档,使用方案:已被 scripts/import_knowledge_batch.py 替代
# 生成于: 2026-06-05T14:40:06.745929

import requests, json, sys, os, time, re, sqlite3
sys.stdout.reconfigure(encoding='utf-8')
import urllib3
urllib3.disable_warnings()

DB_PATH = r"E:\audit\audit_system.db"

VTYPE_MAP = {
    '挪用': '挪用资金', '贪污': '贪污受贿', '受贿': '贪污受贿',
    '行贿': '贪污受贿', '侵占': '侵占资产', '骗取': '骗取资金',
    '套取': '骗取资金', '虚列': '虚列支出', '串标': '串通投标',
    '围标': '串通投标', '违法分包': '转包违法分包', '转包': '转包违法分包',
    '超预算': '超预算支出', '违规采购': '违规采购', '违规收费': '违规收费',
    '小金库': '私设小金库', '社保': '社保违规', '医保': '医保违规',
    '骗保': '医保违规', '扶贫': '截留挪用惠农资金', '惠农': '截留挪用惠农资金',
    '举债': '违规举债', '隐性债务': '违规举债', '招标': '程序违规',
    '贷款': '金融违规', '金融': '金融违规', '银行': '金融违规',
    '保险': '金融违规', '房产': '违规处置资产', '土地': '违规处置资产',
    '国资流失': '国有资产流失', '国有资产': '国有资产流失',
    '环保': '环保违规', '生态': '环保违规', '教育': '教育资金违规',
    '义务教育': '教育资金违规', '营养餐': '教育资金违规',
    '公积金': '公积金违规', '住房': '公积金违规',
    '失职渎职': '失职渎职', '滥用职权': '滥用职权',
}

def classify_vtype(text):
    for kw, vt in VTYPE_MAP.items():
        if kw in text:
            return vt
    return '其他违规'

def extract_text(html):
    from html.parser import HTMLParser
    class TE(HTMLParser):
        def __init__(self):
            super().__init__()
            self.text = []
            self.skip = False
        def handle_starttag(self, tag, attrs):
            if tag in ('script', 'style', 'nav', 'header', 'footer'):
                self.skip = True
        def handle_endtag(self, tag):
            if tag in ('script', 'style', 'nav', 'header', 'footer'):
                self.skip = False
        def handle_data(self, data):
            if not self.skip and data.strip():
                self.text.append(data.strip())
    p = TE()
    try:
        p.feed(html)
    except:
        pass
    return '\n'.join(p.text)

def fetch_url(url, timeout=15):
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
    try:
        r = requests.get(url, headers=headers, timeout=timeout, verify=False)
        r.encoding = r.apparent_encoding or 'utf-8'
        return r.text
    except:
        return ""

def extract_cases(content, title, url):
    cases = []
    paras = re.split(r'\n+', content)
    buf = []
    buf_title = ""
    violation_kws = ['违规','违法','违纪','挪用','贪污','受贿','侵占','骗取','套取',
        '虚列','串标','小金库','处罚','处分','移送','查处','整改','罚款','追缴',
        '问责','通报','骗保','截留','国资流失','滥用职权','失职渎职']

    for p in paras:
        p = p.strip()
        if not p or len(p) < 10:
            continue
        is_h = bool(re.match(r'^[一二三四五六七八九十\d]+[、.．）]\s*', p))
        is_h = is_h or bool(re.match(r'^[（(]\s*[一二三四五六七八九十\d]+\s*[）)]\s*', p))
        has_v = any(kw in p for kw in violation_kws)

        if is_h and has_v:
            if buf and len('\n'.join(buf)) > 30:
                t = '\n'.join(buf)
                cases.append({'title': buf_title[:100], 'content': t[:3000],
                    'violation_type': classify_vtype(t+buf_title), 'source': url})
            buf_title = p
            buf = [p]
        elif has_v and len(p) > 20:
            if not buf:
                buf_title = p[:50]
            buf.append(p)

    if buf and len('\n'.join(buf)) > 30:
        t = '\n'.join(buf)
        cases.append({'title': buf_title[:100], 'content': t[:3000],
            'violation_type': classify_vtype(t+buf_title), 'source': url})
    return cases

# 主流程
with open(r'E:\audit\audit_data\web_scraping\search_cases_batch3.json', 'r', encoding='utf-8') as f:
    docs = json.load(f)

print(f"批次3: {len(docs)} 条URL")

conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()
max_id = cur.execute("SELECT MAX(id) FROM cases").fetchone()[0] or 0

total_added = 0
total_extracted = 0

for i, doc in enumerate(docs):
    url = doc.get('url', '')
    title = doc.get('title', '')
    if not url:
        continue

    html = fetch_url(url)
    if not html:
        continue
    
    content = extract_text(html)
    if len(content) < 50:
        continue

    cases = extract_cases(content, title, url)
    total_extracted += len(cases)

    for case in cases:
        dup = cur.execute("SELECT id FROM cases WHERE problem_desc LIKE ?",
            (case['content'][:80] + '%',)).fetchone()
        if dup:
            continue

        max_id += 1
        case_id = f"web3_{max_id:05d}"
        try:
            cur.execute("""INSERT INTO cases 
                (case_id, case_name, problem_desc, violation_type, handling_result,
                 related_regulation, source, category)
                VALUES (?,?,?,?,?,?,?,?)""",
                (case_id, case['title'][:200], case['content'], case['violation_type'],
                 '', '', case['source'][:200], '网络采集'))
            total_added += 1
        except:
            pass

    if (i + 1) % 20 == 0:
        conn.commit()
        print(f"  进度: {i+1}/{len(docs)}, 已入库: {total_added}", flush=True)
    
    time.sleep(1)

conn.commit()
total = cur.execute("SELECT COUNT(*) FROM cases").fetchone()[0]

# 违规类型分布
vtypes = {}
for row in cur.execute("SELECT violation_type, COUNT(*) FROM cases GROUP BY violation_type ORDER BY 2 DESC"):
    vtypes[row[0]] = row[1]

conn.close()

print(f"\n✅ 批次3完成: 提取 {total_extracted}, 入库 {total_added}")
print(f"   案例库总量: {total}")
print(f"\n违规类型TOP10:")
for vt, cnt in sorted(vtypes.items(), key=lambda x: -x[1])[:10]:
    print(f"  {vt}: {cnt}")
