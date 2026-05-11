import sqlite3, sys, os, json, re, time, requests
from pathlib import Path
from collections import defaultdict
sys.stdout.reconfigure(encoding='utf-8')

DB_PATH = r"E:\audit\audit_system.db"
RESOURCE_DIR = Path(r"E:\audit\资源收集")
OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
MODEL_NAME = "qwen2.5:3b"
CHECKPOINT_FILE = Path(r"E:\audit\data\enrichment_checkpoint.json")

def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)

def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def save_checkpoint(data):
    CHECKPOINT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(CHECKPOINT_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def load_checkpoint():
    if CHECKPOINT_FILE.exists():
        with open(CHECKPOINT_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {"processed_ids": [], "enriched": 0, "failed": 0, "ai_enriched": 0, "last_idx": 0}

# ============================================================
# Phase 1: 元数据提取引擎
# ============================================================
log("=" * 60); log("Phase 1: 元数据提取引擎"); log("=" * 60)

def extract_metadata(title, content, source=""):
    text = f"{title or ''} {content or ''}"
    meta = {"codes": [], "dates": [], "amounts": [], "industry_tags": [],
            "liability_subjects": [], "penalty_types": [], "regulations": []}

    code_patterns = [
        r'([\u4e00-\u9fff]+\[\d{4}\]\d+号)', r'([\u4e00-\u9fff]+令第\d+号)',
        r'(第[一二三四五六七八九十百千]+\s*[章节条])', r'([A-Z]*\d+[-–]\d+)',
        r'(赣[a-zA-Z]*\[\d{4}\]\d+号)', r'(财[\u4e00-\u9fff]*\[\d{4}\]\d+)',
    ]
    for pat in code_patterns:
        meta["codes"].extend(re.findall(pat, text))

    meta["dates"].extend(re.findall(r'(\d{4}[-年]\d{1,2}[-月]\d{1,2}[日]?)', text))
    meta["dates"].extend(re.findall(r'(\d{4}\.\d{1,2}\.\d{1,2})', text))

    amount_patterns = [
        r'([\d,]+\.?\d*\s*[万元亿]元)', r'([\d,]+\.?\d*\s*万[元]?)',
        r'([\d,]+\.?\d*\s*[美]元)', r'涉及资金([\d,]+\.?\d*\s*[万元亿])',
    ]
    seen = set()
    for pat in amount_patterns:
        for m in re.findall(pat, text):
            clean = m.strip().replace(',', '')
            if clean not in seen and len(clean) <= 20:
                seen.add(clean); meta["amounts"].append(m.strip())

    industry_map = {
        '公路':'公路交通','交通':'公路交通','铁路':'铁路交通',
        '建筑':'建筑工程','房建':'建筑工程','市政':'市政工程',
        '水利':'水利水电','水电':'水利水电','水库':'水利水电',
        '教育':'教育','学校':'教育','高校':'教育',
        '医疗':'医疗卫生','医院':'医疗卫生','卫生':'医疗卫生',
        '社保':'社会保障','养老':'社会保障','医保':'社会保障',
        '扶贫':'乡村振兴','农村':'乡村振兴','农业':'乡村振兴','惠农':'乡村振兴',
        '环保':'资源环境','环境':'资源环境','生态':'资源环境','污染':'资源环境',
        '财政':'财政预算','预算':'财政预算','国库':'财政预算','税收':'税务','税务':'税务',
        '金融':'金融','银行':'金融','贷款':'金融','债券':'金融',
        '土地':'国土资源','矿产':'国土资源','审计':'审计',
        '采购':'政府采购','招标':'招标投标','投标':'招标投标',
        '合同':'合同管理','工程':'工程建设','粮食':'粮食安全',
        '安居':'安居工程','保障房':'安居工程','危房':'安居工程','棚改':'安居工程',
        '民政':'社会保障','低保':'社会保障',
    }
    for kw, tag in industry_map.items():
        if kw in text and tag not in meta["industry_tags"]:
            meta["industry_tags"].append(tag)

    liab_pat = [r'([\u4e00-\u9fff]+局)', r'([\u4e00-\u9fff]+委)',
                r'([\u4e00-\u9fff]+办)', r'([\u4e00-\u9fff]+处)',
                r'([\u4e00-\u9fff]+公司)', r'([\u4e00-\u9fff]+企业)',
                r'([\u4e00-\u9fff]+单位)', r'([\u4e00-\u9fff]+部门)']
    for pat in liab_pat:
        for m in re.findall(pat, text):
            if len(m) >= 3 and m not in meta["liability_subjects"]:
                meta["liability_subjects"].append(m)

    penalty_keywords = ['罚款','警告','责令整改','移送','追缴','没收',
                        '撤职','降级','开除','追责','问责','处理','通报','处分']
    for p in penalty_keywords:
        if p in text and p not in meta["penalty_types"]:
            meta["penalty_types"].append(p)

    for k in meta:
        meta[k] = list(dict.fromkeys([v for v in meta[k] if v]))
    return meta

conn = connect(); cur = conn.cursor()
cases = cur.execute("SELECT id, case_name, problem_desc, violation_type, source, category FROM cases").fetchall()
log(f"案例总数: {len(cases)}")

cases_meta = {}
for r in cases:
    meta = extract_metadata(r["case_name"], r["problem_desc"], r["source"] or "")
    meta["case_name"] = r["case_name"]
    meta["problem_desc"] = r["problem_desc"]
    meta["violation_type"] = r["violation_type"]
    meta["source"] = r["source"]
    meta["category"] = r["category"]
    cases_meta[r["id"]] = meta

log(f"  元数据提取完成, 平均标签: {sum(len(m['industry_tags'])+len(m['penalty_types']) for m in cases_meta.values())/len(cases_meta):.1f}")

regs = cur.execute("SELECT id, title, content, category FROM regulations WHERE LENGTH(content) >= 100").fetchall()
log(f"法规(>=100字): {len(regs)}")

regs_meta = {}
for r in regs:
    meta = extract_metadata(r["title"], r["content"] or "")
    regs_meta[r["id"]] = {"title": r["title"], "category": r["category"], **meta}

cat_regs = defaultdict(list)
for rid, rm in regs_meta.items():
    cat_regs[rm["category"]].append((rid, rm))
conn.close()
log("Phase 1 完成")

# ============================================================
# Phase 2: 资源匹配
# ============================================================
log("\n" + "=" * 60); log("Phase 2: 资源匹配引擎"); log("=" * 60)

md_files = list(RESOURCE_DIR.rglob("*.md"))
resource_docs = []
log(f"扫描资源: {len(md_files)}")

for f in md_files[:7066]:
    try:
        text = f.read_text(encoding="utf-8", errors="ignore")
        resource_docs.append({
            "name": f.stem, "text": text[:2000],
            "tokens": set(re.findall(r'[\u4e00-\u9fff]+', text[:500]))
        })
    except: pass

log(f"加载: {len(resource_docs)}")

def match_resource(query_text, top_k=2):
    query_tokens = set(re.findall(r'[\u4e00-\u9fff]+', query_text[:300]))
    if not query_tokens: return []
    scores = []
    for doc in resource_docs:
        inter = len(query_tokens & doc["tokens"])
        union = len(query_tokens | doc["tokens"])
        jc = inter / union if union > 0 else 0
        nm = sum(0.15 for qt in query_tokens if qt in doc["name"])
        sc = jc * 0.6 + min(nm, 0.4)
        if sc > 0.05: scores.append((sc, doc))
    scores.sort(key=lambda x: x[0], reverse=True)
    return scores[:top_k]

resource_matches = {}
for cid, meta in cases_meta.items():
    query = f"{meta['problem_desc'] or ''} {meta['case_name'] or ''}"
    resource_matches[cid] = match_resource(query)

high = sum(1 for m in resource_matches.values() if m and m[0][0] > 0.25)
log(f"  高关联案例: {high}/{len(resource_matches)}")

graph_edges = []
for cid, meta in cases_meta.items():
    cat = meta.get("category", "")
    if cat and cat in cat_regs:
        for rid, rm in cat_regs[cat][:5]:
            graph_edges.append((cid, rid, "related_to"))
log(f"  案例-法规关联边: {len(graph_edges)}")
log("Phase 2 完成")

# ============================================================
# Phase 3: AI 叙事生成 + 元数据富化
# ============================================================
log("\n" + "=" * 60); log("Phase 3: AI 审计分析生成 (qwen2.5:3b)"); log("=" * 60)

checkpoint = load_checkpoint()
processed_ids = set(checkpoint["processed_ids"])

def call_ollama_narrative(case_name, problem_desc, vtype, category, meta):
    industry = '、'.join(meta.get('industry_tags', [])[:3]) or '未分类'
    amounts = '、'.join(meta.get('amounts', [])[:3]) or '未明确'
    codes = '、'.join(meta.get('codes', [])[:3]) or '无'

    prompt = f"""你是资深政府审计专家。请将以下审计发现展开为300-500字的专业审计分析报告。

案例名称: {case_name}
违规摘要: {problem_desc or case_name}
违规类型: {vtype or '违规问题'}
审计领域: {category or '综合审计'}
涉及行业: {industry}
涉及金额: {amounts}
法规文号: {codes}

按以下格式输出:
【审计背景】项目来源和审计范围简介
【违规事实】违规行为的具体过程和手段
【违规定性】违反的具体法规条款
【责任界定】主要责任单位或责任人
【处理建议】具体整改措施和处理意见"""

    try:
        resp = requests.post(OLLAMA_URL, json={
            "model": MODEL_NAME, "prompt": prompt, "stream": False,
            "options": {"temperature": 0.3, "num_predict": 800}
        }, timeout=120)
        if resp.status_code == 200:
            return resp.json().get("response", "").strip()
    except Exception as e:
        log(f"    Ollama调用异常: {e}")
    return None

def quality_check(text):
    if not text or len(text) < 100:
        return False
    sections = ['审计背景', '违规事实', '违规定性', '责任界定', '处理建议']
    found = sum(1 for s in sections if s in text)
    return found >= 3

def build_metadata_header(meta, resources):
    parts = []
    if meta.get("industry_tags"):
        parts.append(f"【涉及行业】{'、'.join(meta['industry_tags'][:5])}")
    if meta.get("amounts"):
        parts.append(f"【涉及金额】{'、'.join(meta['amounts'][:3])}")
    if meta.get("penalty_types"):
        parts.append(f"【处理措施】{'、'.join(meta['penalty_types'][:5])}")
    if meta.get("liability_subjects"):
        parts.append(f"【责任主体】{'、'.join(meta['liability_subjects'][:3])}")
    if meta.get("codes"):
        parts.append(f"【文号依据】{'、'.join(meta['codes'][:3])}")
    if resources and resources[0][0] > 0.2:
        parts.append(f"【参考文件】{resources[0][1]['name']}")
    return '\n'.join(parts)

def build_fallback_content(case_name, problem_desc, vtype, category, meta, resources):
    parts = [f"【审计案例】{case_name}"]
    if vtype:
        parts.append(f"【违规类型】{vtype}")
    if category:
        parts.append(f"【审计领域】{category}")

    header = build_metadata_header(meta, resources)
    if header:
        parts.append(header)

    parts.append(f"\n【问题摘要】{problem_desc or case_name}")

    if category and category in cat_regs:
        regs_ref = [rm['title'] for _, rm in cat_regs[category][:3]]
        parts.append(f"【相关法规】{'、'.join(regs_ref)}")

    return '\n'.join(parts)

conn = connect(); cur = conn.cursor()

case_list = list(cases_meta.items())
case_list.sort(key=lambda x: len(x[1].get('problem_desc', '') or ''))
log(f"按内容长度排序, 优先处理短板案例")

total_enriched = checkpoint["enriched"]
total_failed = checkpoint["failed"]
total_ai = checkpoint["ai_enriched"]
start_idx = checkpoint["last_idx"]

MAX_AI_CASES = 500
ai_count = 0

for idx, (cid, meta) in enumerate(case_list[start_idx:], start_idx):
    if cid in processed_ids:
        continue

    conn2 = sqlite3.connect(DB_PATH)
    conn2.row_factory = sqlite3.Row
    cur2 = conn2.cursor()
    row = cur2.execute("SELECT case_name, problem_desc, violation_type, category FROM cases WHERE id = ?", (cid,)).fetchone()
    if not row:
        conn2.close(); continue

    case_name = row["case_name"]
    original_desc = row["problem_desc"]
    vtype = row["violation_type"]
    cat = row["category"]
    resources = resource_matches.get(cid, [])

    enriched_text = None
    ai_used = False

    if ai_count < MAX_AI_CASES and len(original_desc or '') < 400:
        narrative = call_ollama_narrative(case_name, original_desc, vtype, cat, meta)
        if narrative and quality_check(narrative):
            header = build_metadata_header(meta, resources)
            parts = [narrative]
            if header:
                parts.append(f"\n{header}")
            if cat and cat in cat_regs:
                regs_ref = [rm['title'] for _, rm in cat_regs[cat][:3]]
                parts.append(f"【关联法规】{'、'.join(regs_ref)}")
            enriched_text = '\n'.join(parts)
            ai_used = True
            ai_count += 1

    if not enriched_text:
        enriched_text = build_fallback_content(case_name, original_desc, vtype, cat, meta, resources)

    if len(enriched_text) > len(original_desc or '') + 30:
        try:
            cur2.execute("UPDATE cases SET problem_desc = ? WHERE id = ?", (enriched_text, cid))
            total_enriched += 1
            if ai_used:
                total_ai += 1
        except Exception as e:
            total_failed += 1
    else:
        total_failed += 1

    processed_ids.add(cid)
    conn2.commit(); conn2.close()

    if (idx + 1) % 50 == 0:
        log(f"  进度: {idx+1}/{len(case_list)} | 富化:{total_enriched} AI:{total_ai} 失败:{total_failed}")
        save_checkpoint({
            "processed_ids": list(processed_ids), "enriched": total_enriched,
            "failed": total_failed, "ai_enriched": total_ai, "last_idx": idx + 1
        })
        conn.commit()

    if ai_count >= MAX_AI_CASES and idx % 100 == 0:
        log(f"  AI配额用完({MAX_AI_CASES}), 剩余用元数据富化")

conn.commit(); conn.close()

save_checkpoint({
    "processed_ids": list(processed_ids), "enriched": total_enriched,
    "failed": total_failed, "ai_enriched": total_ai, "last_idx": len(case_list)
})

log(f"\nPhase 3 完成: 富化{total_enriched} | AI叙事{total_ai} | 跳过{total_failed}")

# ============================================================
# Phase 4: 知识图谱
# ============================================================
log("\n" + "=" * 60); log("Phase 4: 知识图谱构建"); log("=" * 60)

conn = connect(); cur = conn.cursor()
kg_exists = cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='knowledge_graph'").fetchone()

if kg_exists:
    cur.execute("DELETE FROM knowledge_graph WHERE edge_type = 'inferred_link'")
    for source_id, target_id, rel in graph_edges[:30000]:
        try:
            cur.execute("INSERT OR IGNORE INTO knowledge_graph VALUES (?,?,?,0.85)",
                       (source_id, target_id, rel))
        except: pass
    conn.commit()
    kg_total = cur.execute("SELECT COUNT(*) FROM knowledge_graph").fetchone()[0]
    log(f"  知识图谱: {kg_total} 条边")
else:
    log("  knowledge_graph 表不存在")

conn.close()

# ============================================================
# 最终统计
# ============================================================
log("\n" + "=" * 60)
log("全流程完成")
log("=" * 60)

conn = connect(); cur = conn.cursor()
cases_final = cur.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
avg_len = cur.execute("SELECT AVG(LENGTH(problem_desc)) FROM cases").fetchone()[0] or 0
log(f"  案例: {cases_final} 条 | 平均长度: {avg_len:.0f} 字")
log(f"  AI叙事: {total_ai} 条 | 元数据富化: {total_enriched - total_ai} 条")

log("\n运行巡检...")
import subprocess
subprocess.run(["python", str(Path(r"E:\audit\scripts\scheduled\daily_quality_inspection.py"))])
conn.close()

log("\n数据全面深度扩充完成!")