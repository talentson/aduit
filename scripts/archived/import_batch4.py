# DEPRECATED: 已归档,使用方案:已被 scripts/import_knowledge_batch.py 替代
# 生成于: 2026-06-05T14:40:06.746929

import requests, json, sys, os, time, re, sqlite3
sys.stdout.reconfigure(encoding='utf-8')
import urllib3
urllib3.disable_warnings()

DB_PATH = r"E:\audit\audit_system.db"

# 违规类型映射
VTYPE_MAP = {
    '挪用': '挪用资金', '骗取': '骗取资金', '套取': '骗取资金',
    '贪污': '贪污受贿', '受贿': '贪污受贿', '侵占': '侵占资产',
    '私分': '私分国有资产', '小金库': '私设小金库', '账外': '私设小金库',
    '串标': '串通投标', '围标': '串通投标', '转包': '转包违法分包',
    '违法分包': '转包违法分包', '分包': '转包违法分包',
    '工程': '工程违规', '施工': '工程违规', '建设': '工程违规',
    '招标': '程序违规', '投标': '程序违规', '评标': '程序违规',
    '超预算': '超预算支出', '超标': '超预算支出',
    '采购违规': '违规采购', '采购': '违规采购',
    '医保': '医保违规', '骗保': '医保违规',
    '社保': '社保违规', '低保': '低保违规',
    '扶贫': '截留挪用惠农资金', '惠农': '截留挪用惠农资金',
    '教育': '教育资金违规', '营养餐': '教育资金违规',
    '贷款': '金融违规', '金融违规': '金融违规',
    '举债': '违规举债', '隐性债务': '违规举债',
    '收费': '违规收费', '乱收费': '违规收费',
    '公积金': '公积金违规',
    '环保': '环保违规', '生态': '环保违规',
    '国资流失': '国有资产流失', '国有资产': '国有资产流失',
    '违规决策': '违规决策', '决策失误': '违规决策',
    '津贴': '违规发放津补贴', '补贴': '违规发放津补贴',
    '违规发放': '违规发放津补贴', '滥发': '违规发放津补贴',
    '公款旅游': '公款旅游', '公车': '违规用车',
    '兼职': '违规兼职', '经商': '违规经商',
    '失职': '失职渎职', '渎职': '失职渎职', '滥用职权': '滥用职权',
    '票': '财务管理违规', '凭证': '财务管理违规',
    '土地': '土地违规', '出让金': '土地违规',
    '保障房': '住房保障违规', '安居工程': '住房保障违规',
    '高速': '工程违规', '地铁': '工程违规', '机场': '工程违规',
    '水利': '水利违规', '灌溉': '水利违规',
    '粮': '粮食违规', '耕地': '土地违规',
    '招商': '招商引资违规', '优惠': '招商引资违规',
    '园区': '园区建设违规', '开发区': '园区建设违规',
    '就业': '就业补贴违规', '培训': '就业补贴违规',
    '民政': '民政资金违规', '福利': '民政资金违规',
    '彩票': '彩票资金违规', '公益金': '彩票资金违规',
    '资产闲置': '资产管理违规', '资产流失': '国有资产流失',
    '挪用资金': '挪用资金', '资金闲置': '资金闲置',
    '滞留': '资金滞留', '挤占': '挤占挪用',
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
            if tag in ('script','style','nav','header','footer'):
                self.skip = True
        def handle_endtag(self, tag):
            if tag in ('script','style','nav','header','footer'):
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
    v_kws = ['违规','违法','违纪','挪用','贪污','受贿','侵占','骗取','套取',
        '虚列','串标','小金库','处罚','处分','移送','查处','整改','罚款','追缴',
        '问责','通报','骗保','截留','国资流失','滥用职权','失职','资金问题',
        '骗补','套取','挤占','滞留','闲置']

    for p in paras:
        p = p.strip()
        if not p or len(p) < 15:
            continue
        is_h = bool(re.match(r'^[一二三四五六七八九十\d]+[、.．）]\s*', p))
        is_h = is_h or bool(re.match(r'^[（(]\s*[一二三四五六七八九十\d]+\s*[）)]\s*', p))
        has_v = any(kw in p for kw in v_kws)

        if is_h and has_v:
            if buf and len('\n'.join(buf)) > 30:
                t = '\n'.join(buf)
                cases.append({'title': buf_title[:100], 'content': t[:3000],
                    'violation_type': classify_vtype(t+buf_title), 'source': url})
            buf_title = p
            buf = [p]
        elif has_v and len(p) > 30:
            if not buf:
                buf_title = p[:50]
            buf.append(p)

    if buf and len('\n'.join(buf)) > 30:
        t = '\n'.join(buf)
        cases.append({'title': buf_title[:100], 'content': t[:3000],
            'violation_type': classify_vtype(t+buf_title), 'source': url})
    return cases

# 主流程
with open(r'E:\audit\audit_data\web_scraping\search_cases_batch4.json', 'r', encoding='utf-8') as f:
    docs = json.load(f)

print(f"批次4: {len(docs)} 条URL")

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
    if len(content) < 100:
        continue

    cases = extract_cases(content, title, url)
    total_extracted += len(cases)

    for case in cases:
        dup = cur.execute("SELECT id FROM cases WHERE problem_desc LIKE ?",
            (case['content'][:80] + '%',)).fetchone()
        if dup:
            continue

        max_id += 1
        case_id = f"web4_{max_id:05d}"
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

    if (i + 1) % 30 == 0:
        conn.commit()
        print(f"  进度: {i+1}/{len(docs)}, 已入库: {total_added}", flush=True)

    time.sleep(0.5)

conn.commit()
total = cur.execute("SELECT COUNT(*) FROM cases").fetchone()[0]

# 最终违规类型分布
vtypes = {}
for row in cur.execute("SELECT violation_type, COUNT(*) FROM cases GROUP BY violation_type ORDER BY 2 DESC LIMIT 20"):
    vtypes[row[0]] = row[1]

conn.close()

print(f"\n✅ 批次4完成: 提取 {total_extracted}, 入库 {total_added}")
print(f"   案例库总量: {total}")
print(f"\n违规类型TOP15:")
for vt, cnt in sorted(vtypes.items(), key=lambda x: -x[1])[:15]:
    print(f"  {vt}: {cnt}")
