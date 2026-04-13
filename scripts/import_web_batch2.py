import requests, json, sys, os, time, re, sqlite3, hashlib
sys.stdout.reconfigure(encoding='utf-8')

# 复用提取器逻辑
VTYPE_MAP = {
    '挪用': '挪用资金', '贪污': '贪污受贿', '受贿': '贪污受贿',
    '行贿': '贪污受贿', '侵占': '侵占资产', '骗取': '骗取资金',
    '套取': '骗取资金', '虚列': '虚列支出', '违规列支': '虚列支出',
    '串标': '串通投标', '围标': '串通投标', '违法分包': '转包违法分包',
    '转包': '转包违法分包', '超预算': '超预算支出', '违规采购': '违规采购',
    '违规收费': '违规收费', '小金库': '私设小金库', '账外': '私设小金库',
    '社保': '社保违规', '扶贫': '截留挪用惠农资金', '举债': '违规举债',
    '隐性债务': '违规举债', '招标': '程序违规', '贷款': '金融违规',
    '金融': '金融违规', '银行': '金融违规', '保险': '金融违规',
    '房产': '违规处置资产', '土地': '违规处置资产',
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
            if tag in ('script', 'style', 'nav'):
                self.skip = True
        def handle_endtag(self, tag):
            if tag in ('script', 'style', 'nav'):
                self.skip = False
        def handle_data(self, data):
            if not self.skip and data.strip():
                self.text.append(data.strip())
    p = TE()
    p.feed(html)
    return '\n'.join(p.text)

def fetch_and_extract(url, timeout=15):
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
    try:
        r = requests.get(url, headers=headers, timeout=timeout, verify=False)
        r.encoding = r.apparent_encoding or 'utf-8'
        return extract_text(r.text)
    except:
        return ""

def extract_cases(content, title, url):
    cases = []
    paras = re.split(r'\n+', content)
    buf = []
    buf_title = ""

    for p in paras:
        p = p.strip()
        if not p or len(p) < 10:
            continue
        is_h = bool(re.match(r'^[一二三四五六七八九十\d]+[、.．）]\s*', p))
        is_h = is_h or bool(re.match(r'^[（(]\s*[一二三四五六七八九十\d]+\s*[）)]\s*', p))
        has_v = any(kw in p for kw in ['违规','违法','违纪','挪用','贪污','受贿','侵占',
            '骗取','套取','虚列','串标','小金库','处罚','处分','移送','查处','整改',
            '罚款','追缴','问责','通报','查处情况'])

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
with open(r'E:\audit\audit_data\web_scraping\search_cases_batch2.json', 'r', encoding='utf-8') as f:
    docs = json.load(f)

print(f"批次2: {len(docs)} 条URL")

import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

DB_PATH = r"E:\audit\audit_system.db"
conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()
max_id = cur.execute("SELECT MAX(id) FROM cases").fetchone()[0] or 0

total_added = 0
for i, doc in enumerate(docs):
    url = doc.get('url', '')
    title = doc.get('title', '')
    if not url:
        continue
    
    print(f"\n[{i+1}/{len(docs)}] {title[:40]}")
    
    content = fetch_and_extract(url)
    if len(content) < 50:
        print(f"  内容过短: {len(content)}字")
        continue
    
    cases = extract_cases(content, title, url)
    print(f"  提取: {len(cases)} 条案例, 内容: {len(content)}字")
    
    for case in cases:
        # 去重
        dup = cur.execute("SELECT id FROM cases WHERE problem_desc LIKE ?",
            (case['content'][:80] + '%',)).fetchone()
        if dup:
            continue
        
        max_id += 1
        case_id = f"web_{max_id:05d}"
        try:
            cur.execute("""INSERT INTO cases 
                (case_id, case_name, problem_desc, violation_type, handling_result, 
                 related_regulation, source, category)
                VALUES (?,?,?,?,?,?,?,?)""",
                (case_id, case['title'][:200], case['content'], case['violation_type'],
                 '', '', case['source'][:200], '网络采集'))
            total_added += 1
        except Exception as ex:
            print(f"  插入失败: {ex}")
    
    conn.commit()
    time.sleep(1)  # 避免频繁请求

total = cur.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
conn.close()

print(f"\n✅ 批次2导入完成: 新增 {total_added} 条")
print(f"   案例库总量: {total} 条")
