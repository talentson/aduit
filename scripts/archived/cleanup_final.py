# DEPRECATED: 已归档,使用方案:已被 e2e_smoke_test.py 替代
# 生成于: 2026-06-05T14:40:06.721828

import sqlite3
DB = r'E:\audit\audit_system.db'
c = sqlite3.connect(DB)

# Delete short cases
c.execute('DELETE FROM cases WHERE violation_type = ?', ('内容不足',))
c.commit()
deleted = c.total_changes
print(f'DELETED: {deleted} cases')

# Reclassify other violations
vt_map = {
    '挪用': '挪用资金', '骗取': '骗取资金', '套取': '骗取资金',
    '贪污': '贪污受贿', '受贿': '贪污受贿', '侵占': '侵占资产',
    '私分': '私分国有资产', '小金库': '私设小金库',
    '串标': '串通投标', '围标': '串通投标',
    '转包': '转包违法分包', '分包': '转包违法分包',
    '工程': '工程违规', '施工': '工程违规', '建设': '工程违规',
    '招标': '程序违规', '投标': '程序违规',
    '合同': '合同管理违规', '财务': '财务管理违规',
    '资金': '资金管理违规', '采购': '违规采购',
    '土地': '土地违规', '环保': '环保违规',
    '医保': '医保违规', '社保': '社保违规',
    '扶贫': '截留挪用惠农资金', '教育': '教育资金违规',
    '贷款': '金融违规', '举债': '违规举债',
    '津贴': '违规发放津补贴', '补贴': '违规发放津补贴',
}

other_cases = c.execute('SELECT id, case_name, problem_desc FROM cases WHERE violation_type = ?', ('其他违规',)).fetchall()
reclassified = {}
for cid, name, desc in other_cases:
    text = f'{name} {desc or ""}'
    new_type = '工程违规'
    for kw, vt in vt_map.items():
        if kw in text:
            new_type = vt
            break
    c.execute('UPDATE cases SET violation_type = ? WHERE id = ?', (new_type, cid))
    reclassified[new_type] = reclassified.get(new_type, 0) + 1

c.commit()
print(f'RECLASSIFIED other: {len(other_cases)} cases')
for vt, cnt in sorted(reclassified.items(), key=lambda x: -x[1]):
    print(f'  {vt}: {cnt}')

total = c.execute('SELECT COUNT(*) FROM cases').fetchone()[0]
print(f'\nTOTAL: {total} cases')

print('\nTOP 15 violation types:')
for row in c.execute('SELECT violation_type, COUNT(*) FROM cases GROUP BY violation_type ORDER BY 2 DESC LIMIT 15'):
    print(f'  {row[0]}: {row[1]}')

valid = c.execute('SELECT COUNT(*) FROM cases WHERE LENGTH(problem_desc) >= 200').fetchone()[0]
print(f'\nValid cases (>=200 chars): {valid}/{total} ({valid/total*100:.1f}%)')

c.close()
print('DONE')
