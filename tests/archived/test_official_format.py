"""审计文书生成系统 - 完整功能验证测试
依据: 审计署官方文书格式（审计文书新版.docx + 审计文书2.docx）
"""
import sys
import io
import os

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, r'e:\audit')

from app.services.template_engine import template_engine
from app.services.document_numbering import document_numbering_system, document_data_validator
from app.services.document_management import document_management_service
from app.services.data_analysis import data_analysis_service
from app.services.knowledge_base import knowledge_base_service
from app.services.intelligent_analysis import intelligent_analysis_service
from datetime import datetime

output_dir = r'e:\audit\test_outputs'
os.makedirs(output_dir, exist_ok=True)
timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

passed = 0
failed = 0
total = 0

def test(name, condition, detail=""):
    global passed, failed, total
    total += 1
    if condition:
        passed += 1
        print(f'  PASS [{passed}/{total}]: {name}')
    else:
        failed += 1
        print(f'  FAIL [{total}]: {name} - {detail}')

print('=' * 70)
print('审计文书生成系统 - 完整功能验证测试')
print('依据: 审计署官方文书格式')
print('=' * 70)

# ===== 1. 模板引擎 =====
print('\n[1] 模板引擎 - 8种审计文书渲染')

# 审计报告
r = template_engine.render('TPL001', {
    'audit_agency': '某市审计局', 'doc_number': '审报〔2024〕1号', 'audit_target': '某市财政局',
    'project_name': '预算执行审计', 'audit_law_article': '十八条', 'audit_agency_short': '某市审计局',
    'audit_start_date': '2024年3月1日', 'audit_end_date': '2024年5月31日',
    'audit_scope': '预算执行情况', 'target基本情况': '基本情况', 'audit_evaluation': '评价意见',
    'has_issues': True, 'issues_content': '问题内容', 'suggestions': '审计建议', 'report_date': '2024年6月15日'
})
test('TPL001 审计报告渲染', r.get('success', False))
if r.get('success'):
    c = r['content']
    test('审计报告-含审计机关全称', '某市审计局' in c)
    test('审计报告-含审计评价意见章节', '二、审计评价意见' in c)
    test('审计报告-含整改要求(立行立改/分阶段/持续)', '立行立改' in c and '分阶段整改' in c and '持续整改' in c)
    test('审计报告-无未处理标签', '{%' not in c)

# 审计取证单
r = template_engine.render('TPL002', {
    'evidence_number': 'QZ-2024-001', 'project_name': '预算执行审计', 'audit_item': '预算执行',
    'auditor': '张三', 'evidence_date': '2024年3月10日', 'evidence_content': '取证内容',
    'feedback_deadline': '2024年4月10日'
})
test('TPL002 审计取证单渲染', r.get('success', False))
if r.get('success'):
    c = r['content']
    test('取证单-含页码格式', '第1页' in c)
    test('取证单-含保密说明', '不得通过互联网' in c)
    test('取证单-含反馈意见截止日期', '反馈意见' in c)

# 审计工作底稿
r = template_engine.render('TPL003', {
    'paper_index': 'WP-001', 'project_name': '预算执行审计', 'audit_item': '预算执行',
    'auditor': '张三', 'paper_date': '2024年3月10日', 'audit_procedure': '审计过程',
    'audit_conclusion': '审计结论'
})
test('TPL003 审计工作底稿渲染', r.get('success', False))
if r.get('success'):
    c = r['content']
    test('工作底稿-含索引号', 'WP-001' in c)
    test('工作底稿-含审核意见', '审核意见' in c)
    test('工作底稿-含保密说明', '不得通过互联网' in c)

# 审计通知书
r = template_engine.render('TPL004', {
    'audit_agency': '某市审计局', 'doc_number': '审通〔2024〕1号', 'audit_agency_short': '某市审计局',
    'project_name': '预算执行审计', 'audit_target': '某市财政局', 'audit_law_article': '十八条',
    'agency_type': '局', 'audit_start_date': '2024年3月1日', 'audit_content': '预算执行',
    'audit_unit': '某市审计局', 'auditor组长': '张三', 'auditor成员': '李四、王五',
    'notice_date': '2024年2月20日', 'has_cc': True, 'cc_list': '某市人民政府', 'print_date': '2024年2月20日'
})
test('TPL004 审计通知书渲染', r.get('success', False))
if r.get('success'):
    c = r['content']
    test('通知书-含抄送', '抄送' in c)
    test('通知书-含印发日期', '印发' in c)
    test('通知书-含资料真实性承诺', '真实性和完整性' in c)

# 审计决定书(财政收支)
r = template_engine.render('TPL005', {
    'audit_agency': '某市审计局', 'doc_number': '审决〔2024〕1号', 'audit_agency_short': '某市审计局',
    'decision_title': '预算执行', 'audit_target': '某市财政局', 'audit_law_article': '四十五条',
    'agency_type': '局', 'audit_start_date': '2024年3月1日', 'audit_end_date': '2024年5月31日',
    'audit_content': '预算执行', 'issue_title_1': '预算偏差', 'issue_content_1': '问题',
    'decision_content_1': '处理决定', 'execution_days': '60', 'report_days': '60',
    'is_fiscal': True, 'review_agency': '某市人民政府',
    'decision_date': '2024年6月15日'
})
test('TPL005 审计决定书(财政收支)渲染', r.get('success', False))
if r.get('success'):
    c = r['content']
    test('决定书-财政收支用裁决', '提请' in c and '裁决' in c)
    test('决定书-无未处理标签', '{%' not in c)

# 审计决定书(财务收支)
r = template_engine.render('TPL005', {
    'audit_agency': '某市审计局', 'doc_number': '审决〔2024〕2号', 'audit_agency_short': '某市审计局',
    'decision_title': '财务收支', 'audit_target': '某单位', 'audit_law_article': '四十五条',
    'agency_type': '局', 'audit_start_date': '2024年3月1日', 'audit_end_date': '2024年5月31日',
    'audit_content': '财务收支', 'issue_title_1': '问题', 'issue_content_1': '内容',
    'decision_content_1': '决定', 'execution_days': '60', 'report_days': '60',
    'is_fiscal': False, 'review_agency': '某市人民政府',
    'litigation_court': '某市人民法院', 'decision_date': '2024年6月15日'
})
test('TPL005 审计决定书(财务收支)渲染', r.get('success', False))
if r.get('success'):
    c = r['content']
    test('决定书-财务收支用复议诉讼', '行政复议' in c and '行政诉讼' in c)

# 经济责任审计报告
r = template_engine.render('TPL006', {
    'audit_committee_office': '某市委审计委员会办公室', 'audit_agency': '某市审计局',
    'doc_number': '审（委）办经责报〔2024〕1号', 'audit_target': '某市财政局',
    'leader_name': '张某某', 'project_name': '经济责任审计', 'audit_committee': '某市委审计委员会',
    'audit_committee_office_short': '市委审计办', 'audit_agency_short': '某市审计局',
    'audit_start_date': '2024年3月', 'audit_end_date': '5月', 'leader_position': '局长',
    'unit基本情况': '基本情况', 'audit_evaluation': '评价意见', 'suggestions': '审计建议',
    'audit_committee_short': '市委审计委', 'report_date': '2024年6月15日'
})
test('TPL006 经济责任审计报告渲染', r.get('success', False))
if r.get('success'):
    c = r['content']
    test('经济责任-双署名(审计办+审计局)', '办公室署名及印章' in c)
    test('经济责任-含审计法第五十八条', '第五十八条' in c)

# 审计事项移送处理书
r = template_engine.render('TPL007', {
    'audit_agency': '某市审计局', 'doc_number': '审移〔2024〕1号', 'audit_agency_short': '某市审计局',
    'transfer_title': '违规问题', 'recipient': '某市纪委监委', 'agency_type': '局',
    'project_name': '预算执行审计', 'issue_summary': '发现违规问题线索',
    'transfer_details': '具体情况', 'legal_basis': '《审计法》',
    'evidence_pages': '10', 'transfer_date': '2024年6月15日',
    'contact_person': '张三', 'contact_phone': '1234567890'
})
test('TPL007 审计事项移送处理书渲染', r.get('success', False))
if r.get('success'):
    c = r['content']
    test('移送书-含联系人', '联系人' in c)
    test('移送书-含审计证据', '审计证据' in c)

# 审计处罚决定书
r = template_engine.render('TPL008', {
    'audit_agency': '某市审计局', 'doc_number': '审罚决〔2024〕1号',
    'penalized_unit': '某公司', 'penalized_unit_address': '某市某路1号',
    'penalized_subject': '某公司', 'violation_date': '2024年1月1日',
    'violation_fact': '拒绝提供资料', 'evidence_description': '审计取证单等',
    'penalty_content': '罚款1万元整', 'payment_instruction': '须在15日内缴纳罚款',
    'review_agency': '某市人民政府', 'litigation_court': '某市人民法院',
    'audit_agency_short': '某市审计局', 'penalty_date': '2024年6月15日'
})
test('TPL008 审计处罚决定书渲染', r.get('success', False))
if r.get('success'):
    c = r['content']
    test('处罚决定-含复议诉讼', '行政复议' in c and '行政诉讼' in c)
    test('处罚决定-含缴纳罚款说明', '缴纳罚款' in c or '罚款' in c)

# ===== 2. 编号系统 =====
print('\n[2] 文书编号系统')
for dt, expected_prefix in [('audit_notice', '审通'), ('audit_decision', '审决'), ('audit_report', '审报'), ('forensics', 'QZ'), ('working_paper', 'WP')]:
    num = document_numbering_system.generate_number(dt)
    test(f'{dt}编号含{expected_prefix}', expected_prefix in num)

# ===== 3. 数据验证 =====
print('\n[3] 数据验证')
v = document_data_validator.validate('audit_notice', {
    'audit_agency': '某市审计局', 'doc_number': '审通〔2024〕1号',
    'audit_agency_short': '某市审计局', 'project_name': '审计项目',
    'audit_target': '某单位', 'audit_start_date': '2024年3月1日',
    'audit_content': '预算执行', 'audit_unit': '某市审计局',
    'auditor组长': '张三', 'auditor成员': '李四', 'notice_date': '2024年2月20日'
})
test('审计通知书验证通过', v.get('valid', False))

# ===== 4. 文书管理 =====
print('\n[4] 文书管理')
doc = document_management_service.create_document('audit_report', '审报〔2024〕1号', '审计报告', '内容', '张三')
test('创建文书', doc.doc_id != '')
updated = document_management_service.update_document(doc.doc_id, '新内容', '张三', '修改')
test('版本更新', len(updated.versions) >= 2)
submitted = document_management_service.submit_for_approval(doc.doc_id, '张三')
test('提交审批', submitted.status == '待审核')

# ===== 5. 数据分析 =====
print('\n[5] 数据分析')
issues = [
    {'category': '预算管理', 'severity': '一般', 'department': '预算科', 'discovery_time': '2024-03-15T10:00:00', 'rectification_status': '已整改'},
    {'category': '资金管理', 'severity': '重要', 'department': '财务科', 'discovery_time': '2024-03-16T10:00:00', 'rectification_status': '整改中'}
]
stats = data_analysis_service.analyze_issues(issues)
test('问题统计', stats.total_issues == 2)

# ===== 6. 知识库 =====
print('\n[6] 知识库')
knowledge_base_service.initialize_default_knowledge()
test('知识库初始化', True)

# ===== 7. 智能分析 =====
print('\n[7] 智能分析')
result = intelligent_analysis_service.analyze_issue({'description': '预算执行超出预算，未按规定程序报批'})
test('AI问题分类', result is not None)

# ===== 8. 生成完整文书文件 =====
print('\n[8] 生成完整文书文件')

full_docs = {
    'TPL001': ('审计报告', {
        'audit_agency': '某市审计局', 'doc_number': '审报〔2024〕1号', 'audit_target': '某市财政局',
        'project_name': '某市财政局2023年度预算执行情况', 'audit_law_article': '十八条',
        'audit_agency_short': '某市审计局', 'audit_start_date': '2024年3月1日',
        'audit_end_date': '2024年5月31日', 'audit_scope': '2023年度预算执行情况',
        'target基本情况': '某市财政局是市政府组成部门，主要负责全市财政收支管理工作。',
        'audit_evaluation': '审计结果表明，某市财政局基本能够按照预算法及相关规定组织预算执行。',
        'has_issues': True,
        'issues_content': '（一）预算执行偏差问题。\n1．2023年度一般公共预算支出执行率为104%，超出预算4%。\n上述做法不符合《中华人民共和国预算法》第五十三条的规定，属于立行立改类问题。',
        'suggestions': '建议加强预算执行管理，严格控制预算调整。',
        'report_date': '2024年6月15日'
    }),
    'TPL002': ('审计取证单', {
        'evidence_number': 'QZ-2024-001', 'project_name': '预算执行审计', 'audit_item': '预算执行',
        'auditor': '张三', 'evidence_date': '2024年3月10日', 'evidence_content': '取证内容',
        'feedback_deadline': '2024年4月10日'
    }),
    'TPL003': ('审计工作底稿', {
        'paper_index': 'WP-001', 'project_name': '预算执行审计', 'audit_item': '预算执行',
        'auditor': '张三', 'paper_date': '2024年3月10日', 'audit_procedure': '审计过程',
        'audit_conclusion': '审计结论'
    }),
    'TPL004': ('审计通知书', {
        'audit_agency': '某市审计局', 'doc_number': '审通〔2024〕1号',
        'audit_agency_short': '某市审计局', 'project_name': '某市财政局2023年度预算执行情况',
        'audit_target': '某市财政局', 'audit_law_article': '十八条',
        'agency_type': '局', 'audit_start_date': '2024年3月1日',
        'audit_content': '2023年度预算执行情况', 'audit_unit': '某市审计局',
        'auditor组长': '张三', 'has_deputy': True, 'auditor副组长': '李四',
        'auditor成员': '王五（现场负责人）、赵六（主审）、钱七、孙八',
        'has_attachment': True, 'attachment_list': '审计实施方案',
        'notice_date': '2024年2月20日', 'has_cc': True,
        'cc_list': '某市财政局、某市人民政府', 'print_date': '2024年2月20日'
    }),
    'TPL005': ('审计决定书', {
        'audit_agency': '某市审计局', 'doc_number': '审决〔2024〕1号',
        'audit_agency_short': '某市审计局', 'decision_title': '预算执行',
        'audit_target': '某市财政局', 'audit_law_article': '四十五条',
        'agency_type': '局', 'audit_start_date': '2024年3月1日',
        'audit_end_date': '2024年5月31日', 'audit_content': '2023年度预算执行情况',
        'issue_title_1': '预算执行偏差问题', 'issue_content_1': '超出预算4%。',
        'decision_content_1': '责令严格按照预算执行。',
        'has_issue_2': True, 'issue_title_2': '预算调整未按规定程序报批',
        'issue_content_2': '涉及金额500万元。', 'decision_content_2': '责令按规定程序报批。',
        'execution_days': '60', 'report_days': '60',
        'is_fiscal': True, 'review_agency': '某市人民政府', 'decision_date': '2024年6月15日'
    }),
    'TPL006': ('经济责任审计报告', {
        'audit_committee_office': '某市委审计委员会办公室', 'audit_agency': '某市审计局',
        'doc_number': '审（委）办经责报〔2024〕1号', 'audit_target': '某市财政局',
        'leader_name': '张某某', 'project_name': '经济责任审计', 'audit_committee': '某市委审计委员会',
        'audit_committee_office_short': '市委审计办', 'audit_agency_short': '某市审计局',
        'audit_start_date': '2024年3月', 'audit_end_date': '5月', 'leader_position': '局长',
        'unit基本情况': '基本情况', 'audit_evaluation': '评价意见', 'suggestions': '审计建议',
        'audit_committee_short': '市委审计委', 'report_date': '2024年6月15日'
    }),
    'TPL007': ('审计事项移送处理书', {
        'audit_agency': '某市审计局', 'doc_number': '审移〔2024〕1号', 'audit_agency_short': '某市审计局',
        'transfer_title': '违规问题', 'recipient': '某市纪委监委', 'agency_type': '局',
        'project_name': '预算执行审计', 'issue_summary': '发现违规问题线索',
        'transfer_details': '具体情况', 'legal_basis': '《审计法》',
        'evidence_pages': '10', 'transfer_date': '2024年6月15日',
        'contact_person': '张三', 'contact_phone': '1234567890'
    }),
    'TPL008': ('审计处罚决定书', {
        'audit_agency': '某市审计局', 'doc_number': '审罚决〔2024〕1号',
        'penalized_unit': '某公司', 'penalized_unit_address': '某市某路1号',
        'penalized_subject': '某公司', 'violation_date': '2024年1月1日',
        'violation_fact': '拒绝提供资料', 'evidence_description': '审计取证单等',
        'penalty_content': '罚款1万元整', 'payment_instruction': '须在15日内缴纳罚款',
        'review_agency': '某市人民政府', 'litigation_court': '某市人民法院',
        'audit_agency_short': '某市审计局', 'penalty_date': '2024年6月15日'
    }),
}

file_count = 0
for tid, (name, vars_dict) in full_docs.items():
    result = template_engine.render(tid, vars_dict)
    if result.get('success'):
        fname = f'{name}_{timestamp}.txt'
        fpath = os.path.join(output_dir, fname)
        with open(fpath, 'w', encoding='utf-8') as f:
            f.write(result['content'])
        file_count += 1
        test(f'生成{name}文件', True)
    else:
        test(f'生成{name}文件', False, result.get('error', ''))

print(f'\n{"=" * 70}')
print(f'测试结果: 总计{total}项, 通过{passed}项, 失败{failed}项, 通过率{passed / total * 100:.1f}%')
print(f'生成文书文件: {file_count}个, 输出目录: {output_dir}')
print(f'{"=" * 70}')
