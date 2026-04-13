import sqlite3, sys, re, json
sys.stdout.reconfigure(encoding='utf-8')

DB_PATH = r"E:\audit\audit_system.db"

# 更全面的违规类型映射 - 包含更多关键词
VTYPE_MAP = {
    # 招投标相关
    '招标': '程序违规', '投标': '程序违规', '中标': '程序违规',
    '招标文件': '程序违规', '开标': '程序违规', '评标': '程序违规',
    '邀请招标': '程序违规', '公开招标': '程序违规', '招标控制价': '程序违规',
    
    # 工程建设相关
    '建设': '工程违规', '施工': '工程违规', '工程': '工程违规',
    '竣工验收': '工程违规', '开工': '工程违规', '施工许可': '程序违规',
    '规划许可': '程序违规', '建设程序': '程序违规',
    
    # 资金管理相关
    '资金': '资金管理违规', '财务': '财务管理违规', '会计': '财务管理违规',
    '凭证': '财务管理违规', '账务': '财务管理违规', '核算': '财务管理违规',
    '预算': '预算管理违规', '决算': '预算管理违规',
    
    # 项目管理相关
    '项目': '项目管理违规', '新农村建设': '项目管理违规',
    '勘察设计': '程序违规', '可行性研究': '程序违规',
    
    # 合同管理
    '合同': '合同管理违规', '协议': '合同管理违规',
    
    # 具体违规行为
    '挪用': '挪用资金', '套取': '骗取资金', '骗取': '骗取资金',
    '贪污': '贪污受贿', '受贿': '贪污受贿', '行贿': '贪污受贿',
    '侵占': '侵占资产', '私分': '私分国有资产',
    '串标': '串通投标', '围标': '串通投标',
    '转包': '转包违法分包', '分包': '转包违法分包',
    '小金库': '私设小金库', '账外': '私设小金库',
    '国资': '国有资产流失', '国有资产': '国有资产流失',
    '医保': '医保违规', '社保': '社保违规', '骗保': '医保违规',
    '扶贫': '截留挪用惠农资金', '惠农': '截留挪用惠农资金',
    '教育': '教育资金违规', '学生': '教育资金违规', '营养餐': '教育资金违规',
    '贷款': '金融违规', '金融': '金融违规',
    '举债': '违规举债', '债务': '违规举债',
    '收费': '违规收费',
    '公积金': '公积金违规',
    '环保': '环保违规', '生态': '环保违规',
    '津贴': '违规发放津补贴', '补贴': '违规发放津补贴',
    '公款旅游': '公款旅游', '旅游': '公款旅游',
    '公车': '违规用车', '用车': '违规用车',
    '兼职': '违规兼职', '经商': '违规经商',
    '失职': '失职渎职', '渎职': '失职渎职', '滥用职权': '滥用职权',
    '决策': '违规决策',
}

def classify_case(case_name, problem_desc, handling=''):
    """分类案例"""
    # 合并所有文本
    full_text = f"{case_name} {problem_desc} {handling}".lower()
    
    # 检查是否有明确的违规关键词
    for keyword, vtype in VTYPE_MAP.items():
        if keyword in full_text:
            return vtype
    
    # 根据案例名称模式判断
    if '审计取证单' in case_name:
        # 从取证单名称提取信息
        if '工程招标' in case_name or '招标' in case_name:
            return '程序违规'
        if '建设程序' in case_name:
            return '程序违规'
        if '资金' in case_name:
            return '资金管理违规'
    
    # 根据问题描述模式判断
    if problem_desc:
        # 招标相关
        if any(kw in problem_desc for kw in ['招标', '投标', '中标', '开标', '评标']):
            return '程序违规'
        
        # 工程相关
        if any(kw in problem_desc for kw in ['建设', '施工', '工程', '竣工验收']):
            return '工程违规'
        
        # 财务相关
        if any(kw in problem_desc for kw in ['凭证', '财务', '账务', '核算', '资金']):
            return '财务管理违规'
        
        # 项目相关
        if any(kw in problem_desc for kw in ['项目', '新农村']):
            return '项目管理违规'
        
        # 合同相关
        if any(kw in problem_desc for kw in ['合同', '协议']):
            return '合同管理违规'
    
    return None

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
    
    new_type = classify_case(case_name, problem_desc, handling)
    
    if new_type:
        reclassified[new_type] = reclassified.get(new_type, 0) + 1
        cur.execute("UPDATE cases SET violation_type = ? WHERE id = ?", (new_type, cid))
    else:
        still_other.append(cid)

conn.commit()

print(f"\n本轮分类结果:")
print(f"  已分类: {sum(reclassified.values())} 条")
print(f"  仍待处理: {len(still_other)} 条")

print(f"\n新分类分布:")
for vtype, cnt in sorted(reclassified.items(), key=lambda x: -x[1]):
    print(f"  {vtype}: {cnt}")

# 统计所有违规类型
print(f"\n更新后违规类型TOP20:")
all_types = cur.execute("""
    SELECT violation_type, COUNT(*) 
    FROM cases 
    GROUP BY violation_type 
    ORDER BY 2 DESC
    LIMIT 20
""").fetchall()

for vt, cnt in all_types:
    print(f"  {vt}: {cnt}")

conn.close()
