import sqlite3, sys, re, json
sys.stdout.reconfigure(encoding='utf-8')

DB_PATH = r"E:\audit\audit_system.db"

# 扩展违规类型关键词映射
VTYPE_MAP = {
    # 资金类
    '挪用公款': '挪用资金', '挪用专项资金': '挪用资金', '挪用财政资金': '挪用资金',
    '截留': '截留资金', '挤占': '挤占挪用', '滞留': '资金滞留',
    '套取资金': '骗取资金', '骗取财政': '骗取资金', '骗取补贴': '骗取资金',
    '虚报冒领': '骗取资金', '冒领': '骗取资金',
    '虚列支出': '虚列支出', '虚列费用': '虚列支出', '虚列项目': '虚列支出',
    '超预算': '超预算支出', '超标准': '超预算支出', '超标支出': '超预算支出',
    
    # 贪腐类
    '贪污': '贪污受贿', '受贿': '贪污受贿', '索贿': '贪污受贿',
    '行贿': '贪污受贿', '介绍贿赂': '贪污受贿',
    '侵占': '侵占资产', '私分': '私分国有资产',
    '私设小金库': '私设小金库', '账外资金': '私设小金库', '账外账': '私设小金库',
    
    # 采购/工程类
    '串通投标': '串通投标', '串标': '串通投标', '围标': '串通投标',
    '转包': '转包违法分包', '违法分包': '转包违法分包', '挂靠': '挂靠经营',
    '违规采购': '违规采购', '规避招标': '程序违规', '化整为零': '程序违规',
    '工程违规': '工程违规', '工程质量': '工程质量违规',
    
    # 资产类
    '违规处置资产': '违规处置资产', '低价处置': '违规处置资产',
    '国有资产流失': '国有资产流失', '国资流失': '国有资产流失',
    
    # 社保医保类
    '骗保': '医保违规', '医保违规': '医保违规', '医疗保险': '医保违规',
    '社保违规': '社保违规', '养老保险': '社保违规', '工伤保险': '社保违规',
    
    # 专项资金类
    '扶贫资金': '截留挪用惠农资金', '惠农资金': '截留挪用惠农资金',
    '教育资金': '教育资金违规', '营养餐': '教育资金违规', '学生餐': '教育资金违规',
    
    # 金融类
    '违规放贷': '金融违规', '违规贷款': '金融违规', '信贷违规': '金融违规',
    '金融违规': '金融违规', '银行违规': '金融违规',
    
    # 债务类
    '违规举债': '违规举债', '隐性债务': '违规举债', '地方债': '违规举债',
    
    # 收费类
    '违规收费': '违规收费', '乱收费': '违规收费', '超标准收费': '违规收费',
    
    # 公积金类
    '公积金违规': '公积金违规', '住房公积金': '公积金违规',
    
    # 环保类
    '环保违规': '环保违规', '生态资金': '环保违规', '环境违法': '环保违规',
    
    # 程序类
    '程序违规': '程序违规', '违规审批': '程序违规', '越权审批': '程序违规',
    
    # 其他特定类型
    '违规发放津贴': '违规发放津补贴', '滥发津贴': '违规发放津补贴',
    '公款旅游': '公款旅游', '公款消费': '公款消费',
    '违规用车': '违规用车', '公车私用': '违规用车',
    '违规兼职': '违规兼职', '经商办企业': '违规经商',
    '失职渎职': '失职渎职', '滥用职权': '滥用职权', '玩忽职守': '失职渎职',
    '违规决策': '违规决策', '决策失误': '违规决策',
}

def classify_text(text):
    """根据文本内容分类违规类型"""
    text = text.lower() if text else ''
    
    # 优先匹配更具体的类型
    for keyword, vtype in VTYPE_MAP.items():
        if keyword in text:
            return vtype
    
    # 二次匹配 - 更通用的关键词
    general_map = {
        '挪用': '挪用资金', '套取': '骗取资金', '骗取': '骗取资金',
        '贪污': '贪污受贿', '受贿': '贪污受贿', '行贿': '贪污受贿',
        '侵占': '侵占资产', '私分': '私分国有资产',
        '串标': '串通投标', '串通投标': '串通投标',
        '转包': '转包违法分包', '分包': '转包违法分包',
        '小金库': '私设小金库', '账外': '私设小金库',
        '采购违规': '违规采购', '采购': '违规采购',
        '招标违规': '程序违规', '投标违规': '程序违规',
        '国资': '国有资产流失', '国有资产': '国有资产流失',
        '医保': '医保违规', '社保': '社保违规',
        '扶贫': '截留挪用惠农资金', '惠农': '截留挪用惠农资金',
        '教育': '教育资金违规', '学生': '教育资金违规',
        '贷款': '金融违规', '金融': '金融违规',
        '举债': '违规举债', '债务': '违规举债',
        '收费': '违规收费',
        '公积金': '公积金违规',
        '环保': '环保违规', '生态': '环保违规',
        '审批违规': '程序违规', '越权': '程序违规',
        '津贴': '违规发放津补贴', '补贴': '违规发放津补贴',
        '公款旅游': '公款旅游', '旅游': '公款旅游',
        '公车': '违规用车', '用车违规': '违规用车',
        '兼职': '违规兼职', '经商': '违规经商',
        '失职': '失职渎职', '渎职': '失职渎职', '滥用职权': '滥用职权',
        '决策': '违规决策',
    }
    
    for keyword, vtype in general_map.items():
        if keyword in text:
            return vtype
    
    return None  # 无法分类

# 连接数据库
conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()

# 获取所有"其他违规"案例
cases = cur.execute("""
    SELECT id, case_id, case_name, problem_desc, handling_result
    FROM cases 
    WHERE violation_type = '其他违规'
    ORDER BY id
""").fetchall()

print(f"其他违规案例: {len(cases)} 条")

# 分析并分类
reclassified = {}
still_other = []

for case in cases:
    cid, case_id, case_name, problem_desc, handling = case
    
    # 合并文本进行分析
    full_text = f"{case_name} {problem_desc} {handling or ''}"
    
    new_type = classify_text(full_text)
    
    if new_type:
        reclassified[new_type] = reclassified.get(new_type, 0) + 1
        # 更新数据库
        cur.execute("UPDATE cases SET violation_type = ? WHERE id = ?", (new_type, cid))
    else:
        still_other.append({
            'id': cid,
            'case_name': case_name[:100],
            'problem_desc': problem_desc[:200] if problem_desc else ''
        })

conn.commit()

print(f"\n重新分类结果:")
print(f"  已分类: {sum(reclassified.values())} 条")
print(f"  待人工处理: {len(still_other)} 条")

print(f"\n新分类分布:")
for vtype, cnt in sorted(reclassified.items(), key=lambda x: -x[1]):
    print(f"  {vtype}: {cnt}")

# 统计所有违规类型
print(f"\n更新后违规类型分布:")
all_types = cur.execute("""
    SELECT violation_type, COUNT(*) 
    FROM cases 
    GROUP BY violation_type 
    ORDER BY 2 DESC
""").fetchall()

for vt, cnt in all_types[:15]:
    print(f"  {vt}: {cnt}")

# 保存待人工处理的案例
if still_other:
    output = r"E:\audit\audit_data\case_expansion\pending_classification.json"
    with open(output, 'w', encoding='utf-8') as f:
        json.dump(still_other[:50], f, ensure_ascii=False, indent=2)
    print(f"\n待人工处理案例(前50): {output}")

conn.close()
