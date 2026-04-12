#!/usr/bin/env python3
"""
取证单深度处理 → 标准化违规案例库
从522条CASE_STUDY取证单中提取真实违规案例，
进行结构化分类，生成高质量违规案例
"""
import sqlite3, sys, os, re, json, hashlib
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "audit_system.db"
AUDIT_DATA = PROJECT_ROOT / "audit_data" / "case_expansion"
AUDIT_DATA.mkdir(parents=True, exist_ok=True)
sys.stdout.reconfigure(encoding='utf-8')

# 违规类型映射表
VIOLATION_TYPE_MAP = {
    # 序号类违规
    r'未按|未严格|未按规定|未经': '程序违规',
    r'违反.*规定|不符合.*规定': '法规违规',
    r'虚报|虚列|伪造|造假': '虚报套取',
    r'挪用|改变.*用途|用于': '挪用资金',
    r'截留|隐瞒|少记': '截留收入',
    r'私存|小金库|账外': '私设小金库',
    r'超标准|超标|超范围': '超标准支出',
    r'坐支|白条': '白条入账',
    r'拆分|化整为零|规避': '拆分规避招标',
    r'转包|违法分包': '转包违法分包',
    r'挂靠|借用资质': '挂靠资质',
    r'串通|围标|陪标': '串通投标',
    r'虚假|虚构': '虚假采购',
    r'骗取|冒领': '骗取资金',
    r'少缴|欠缴|未缴': '少缴税费',
    r'少计|多计|虚列.*支出': '虚列支出',
    r'滞留|欠拨|未拨': '滞留挪用资金',
    r'违规发放|超发|巧立.*发放': '违规发放津补贴',
    r'侵占|贪污|私分': '贪污侵占',
    r'采购.*不合规|应招标.*未|违规采购': '采购程序违规',
    r'质量问题|偷工减料|不按图': '工程质量违规',
    r'擅自.*变更|超规模': '违规变更工程',
    r'未批.*先建|未办.*审批': '未批先建',
    r'土地.*违规|违法占地|未批.*用地': '违规用地',
    r'环保.*违规|超标.*排污': '环保违规',
    r'骗保|过度医疗|虚列.*医疗': '骗取医保基金',
    r'科研.*违规|虚报.*差旅': '套取科研经费',
    r'移民.*违规|滞留.*移民': '滞留挪用移民资金',
    r'资产.*违规|低价转让|流失': '违规处置资产',
    r'政府债务.*违规|隐性债务|违规举债': '违规举借债务',
}

def get_connection():
    return sqlite3.connect(str(DB_PATH))

def generate_case_id(conn):
    cur = conn.cursor()
    row = cur.execute("SELECT MAX(CAST(SUBSTR(case_id, 6) AS INTEGER)) FROM cases WHERE case_id LIKE 'v%'").fetchone()[0]
    next_num = (row or 0) + 1
    return f"v{next_num:05d}"

def extract_case_from_evidence(item_id, title, content):
    """从取证单提取标准化案例"""
    results = []
    
    # 1. 提取审计项目名称
    project_match = re.search(r'《([^》]+)》', content)
    project_name = project_match.group(1) if project_match else re.sub(r'\[.*?\]\s*', '', title).strip()
    project_name = re.sub(r'\.docx$', '', project_name).strip()[:80]
    
    # 2. 提取被审计单位（多个）
    units = re.findall(r'被审计[（调查）]*\s*[单位或个人]*\s*\|\s*([^\n|]{2,50})', content)
    if not units:
        units = re.findall(r'被审计[（调查）]*[：:]\s*([^\n]{2,50})', content)
    if not units:
        units = re.findall(r'([^\s]{2,20}(?:公司|局|院|校|办|委|处|部|站|中心|委员会|管委会|管理委员会))', content)
    units = [u.strip() for u in units if len(u.strip()) > 2][:5]
    
    # 3. 提取审计金额（用于案例描述）
    amounts = re.findall(r'(\d+(?:[,.]\d+)*(?:\.\d+)?)\s*(?:万|亿|元|万元|亿元)', content)
    if amounts:
        amounts = [a.replace(',', '') for a in amounts[:3]]
    
    # 4. 提取具体问题（分点描述）
    # 按序号提取
    numbered_issues = re.findall(r'(\d+[．.、:：]\s*[^\n\d]{10,300})', content)
    # 也按换行+空格提取
    if not numbered_issues:
        paras = content.split('\n')
        for p in paras:
            p = p.strip()
            if len(p) > 20 and not p.startswith('审') and not p.startswith('第') and not p.startswith('附件') and not p.startswith('项目名称'):
                if re.match(r'^\d', p) or re.match(r'^[一二三四五六七八九十]+[．.、]', p):
                    numbered_issues.append(p)
    
    # 5. 提取关联法规
    regs = re.findall(r'《([^》]+)》', content)
    reg_str = '; '.join(regs[:3]) if regs else ''
    
    # 6. 分类违规类型
    def classify_violation(text):
        for pattern, vtype in VIOLATION_TYPE_MAP.items():
            if re.search(pattern, text):
                return vtype
        return '其他违规'
    
    # 7. 生成案例
    seen = set()
    for issue_text in numbered_issues:
        issue_text = issue_text.strip()
        issue_text = re.sub(r'\s+', ' ', issue_text)
        
        if len(issue_text) < 20:
            continue
        
        h = hashlib.md5(issue_text.encode()).hexdigest()
        if h in seen:
            continue
        seen.add(h)
        
        vtype = classify_violation(issue_text)
        unit = units[0] if units else '待查'
        
        # 构建案例名
        case_name = f"{project_name[:50]} - {vtype}"
        
        # 构建问题描述
        problem = issue_text
        if amounts and len(amounts) > 0:
            problem = f"{issue_text}"
        
        # 构建处理结果
        if '整改' in content or '纠正' in content:
            handling = '已要求整改，整改情况待报'
        elif '移送' in content:
            handling = '已移交相关部门处理'
        elif '收回' in content or '追缴' in content:
            handling = '已追缴违规资金'
        elif '处分' in content or '处理' in content:
            handling = '已对责任人进行处理'
        else:
            handling = '待审计机关依法处理'
        
        results.append({
            'case_id': None,  # 稍后生成
            'case_name': case_name,
            'problem_desc': problem[:500],
            'violation_type': vtype,
            'handling_result': handling,
            'related_regulation': reg_str or '相关法规待关联',
            'source': f'取证单-ID{item_id}',
            'category': '审计取证',
            'audited_unit': unit,
            'project_name': project_name,
            'content_hash': h,
        })
    
    return results

def categorize_cases(cases):
    """对案例进行分类统计"""
    stats = {}
    for c in cases:
        t = c['violation_type']
        stats[t] = stats.get(t, 0) + 1
    return stats

def main():
    print("=" * 70)
    print("取证单深度处理 → 标准化违规案例库")
    print("=" * 70)
    
    conn = get_connection()
    cur = conn.cursor()
    
    # 获取所有取证单
    items = cur.execute('''
        SELECT id, title, content 
        FROM knowledge_items 
        WHERE category = 'CASE_STUDY' 
        AND LENGTH(content) > 200
        ORDER BY id
    ''').fetchall()
    print(f"\n发现取证单: {len(items)} 份")
    
    # 提取所有案例
    all_extracted = []
    for item_id, title, content in items:
        extracted = extract_case_from_evidence(item_id, title, content)
        all_extracted.extend(extracted)
    
    print(f"提取到: {len(all_extracted)} 个违规案例片段")
    
    # 去重
    seen_hashes = set()
    
    unique_cases = []
    for c in all_extracted:
        if c['content_hash'] not in seen_hashes:
            seen_hashes.add(c['content_hash'])
            unique_cases.append(c)
    
    print(f"去重后: {len(unique_cases)} 个新案例")
    
    # 按违规类型统计
    stats = categorize_cases(unique_cases)
    print("\n按违规类型分布:")
    for t, n in sorted(stats.items(), key=lambda x: -x[1]):
        print(f"  {t}: {n}条")
    
    # 生成case_id并插入
    print("\n正在插入数据库...")
    inserted = 0
    for case in unique_cases:
        try:
            case_id = generate_case_id(conn)
            cur.execute('''
                INSERT INTO cases 
                (case_id, case_name, problem_desc, violation_type, handling_result, 
                 related_regulation, source, category)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                case_id, case['case_name'], case['problem_desc'], case['violation_type'],
                case['handling_result'], case['related_regulation'], case['source'],
                case['category']
            ))
            inserted += 1
            if inserted % 50 == 0:
                print(f"  已插入 {inserted} 条...")
        except Exception as e:
            print(f"  插入失败: {case['case_name'][:40]} - {e}")
    
    conn.commit()
    
    # 统计
    total = cur.execute("SELECT COUNT(*) FROM cases WHERE violation_type != '审计取证'").fetchone()[0]
    from_evidence = cur.execute("SELECT COUNT(*) FROM cases WHERE source LIKE '取证单-%'").fetchone()[0]
    
    print(f"\n✅ 插入完成: {inserted} 条")
    print(f"   案例库总真实违规: {total} 条")
    print(f"   取证单来源: {from_evidence} 条")
    
    # 保存详细报告
    report = {
        'timestamp': datetime.now().isoformat(),
        'total_extracted': len(all_extracted),
        'unique_inserted': inserted,
        'total_real_cases': total,
        'from_evidence': from_evidence,
        'by_violation_type': stats,
        'cases_sample': [
            {
                'case_id': case['case_id'],
                'case_name': case['case_name'],
                'violation_type': case['violation_type'],
            }
            for case in unique_cases[:20]
            for case in unique_cases[:20]
        ]
    }
    report_path = AUDIT_DATA / f"evidence_migration_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(report_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"\n报告: {report_path}")
    
    conn.close()

if __name__ == "__main__":
    main()
