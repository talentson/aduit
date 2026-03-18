from app.services.document_generator import document_manager
import datetime

# 生成所有审计文书文档
def generate_all_documents():
    print("开始生成所有审计文书文档...")
    
    # 1. 生成审计报告
    print("\n1. 生成审计报告...")
    report_data = {
        'title': '财务审计报告',
        'subtitle': '关于某公司2023年度财务状况的审计报告',
        'audit_time': '2024年1月1日至2024年1月15日',
        'audit_object': '某有限公司',
        'audit_scope': '2023年度财务收支情况',
        'issues': [
            {
                'title': '财务报表不准确',
                'description': '发现部分财务数据记录不准确，存在账实不符的情况。',
                'severity': '严重',
                'suggestion': '建议加强财务核算，确保数据准确性。',
                'evidence': ['财务凭证1', '财务凭证2']
            },
            {
                'title': '内部控制不完善',
                'description': '部分内部控制流程存在漏洞，可能导致财务风险。',
                'severity': '中等',
                'suggestion': '建议完善内部控制制度，加强风险管控。',
                'evidence': ['内部控制手册', '流程检查表']
            }
        ],
        'conclusion': '本次审计发现了一些问题，需要被审计单位及时整改。',
        'suggestions': [
            '加强财务人员培训，提高业务水平。',
            '完善内部控制制度，加强监督检查。',
            '定期进行财务自查，及时发现和纠正问题。'
        ]
    }
    report_path = document_manager.create_audit_report(report_data, 'audit_report.docx')
    print(f"审计报告生成成功：{report_path}")
    
    # 2. 生成审计通知书
    print("\n2. 生成审计通知书...")
    notification_data = {
        'document_number': '审通字[2024]第001号',
        'audit_object': '某有限公司',
        'audit_scope': '2023年度财务收支情况',
        'audit_content': '财务报表真实性、合法性和效益性',
        'start_date': '2024年1月1日',
        'duration': '15',
        'team_members': ['张三（审计组长）', '李四（审计员）', '王五（审计员）'],
        'audit_unit': '某审计局',
        'date': datetime.datetime.now().strftime('%Y年%m月%d日')
    }
    notification_path = document_manager.create_audit_notification(notification_data, 'audit_notification.docx')
    print(f"审计通知书生成成功：{notification_path}")
    
    # 3. 生成审计实施方案
    print("\n3. 生成审计实施方案...")
    implementation_plan_data = {
        'subtitle': '某公司2023年度财务审计实施方案',
        'audit_objective': '查明被审计单位财务收支的真实性、合法性和效益性',
        'time_scope': '2023年1月1日至2023年12月31日',
        'space_scope': '某有限公司及其下属单位',
        'audit_contents': [
            {
                'title': '财务报表审计',
                'description': '审查财务报表的真实性、准确性和完整性。'
            },
            {
                'title': '内部控制审计',
                'description': '评估内部控制制度的健全性和有效性。'
            },
            {
                'title': '合规性审计',
                'description': '检查财务收支是否符合相关法律法规和规章制度。'
            }
        ],
        'audit_method': '采用抽查法、核对法、分析法等方法进行审计。',
        'schedule': [
            {'stage': '准备阶段', 'time': '2023年12月20日至2023年12月31日', 'content': '制定审计方案，收集相关资料。'},
            {'stage': '实施阶段', 'time': '2024年1月1日至2024年1月10日', 'content': '现场审计，收集审计证据。'},
            {'stage': '报告阶段', 'time': '2024年1月11日至2024年1月15日', 'content': '撰写审计报告，提出审计建议。'}
        ],
        'team': [
            {'name': '张三', 'responsibility': '审计组长，负责整体审计工作。'},
            {'name': '李四', 'responsibility': '审计员，负责财务报表审计。'},
            {'name': '王五', 'responsibility': '审计员，负责内部控制审计。'}
        ],
        'requirements': [
            '严格遵守审计职业道德和审计准则。',
            '确保审计证据的充分性、适当性和可靠性。',
            '及时沟通审计发现的问题，确保审计质量。',
            '按时完成审计任务，提交审计报告。'
        ]
    }
    implementation_plan_path = document_manager.create_audit_implementation_plan(implementation_plan_data, 'audit_implementation_plan.docx')
    print(f"审计实施方案生成成功：{implementation_plan_path}")
    
    # 4. 生成审计取证单
    print("\n4. 生成审计取证单...")
    evidence_data = {
        'project_name': '某公司2023年度财务审计',
        'audit_object': '某有限公司',
        'evidence_item': '银行存款余额',
        'evidence_time': datetime.datetime.now().strftime('%Y年%m月%d日'),
        'evidence_location': '某有限公司财务室',
        'evidence_method': '检查银行对账单、银行存款日记账',
        'content': '经检查，某有限公司2023年12月31日银行存款余额为100万元，与银行对账单核对一致。',
        'attachments': ['银行对账单复印件', '银行存款日记账复印件']
    }
    evidence_path = document_manager.create_audit_evidence(evidence_data, 'audit_evidence.docx')
    print(f"审计取证单生成成功：{evidence_path}")
    
    # 5. 生成审计工作底稿
    print("\n5. 生成审计工作底稿...")
    working_paper_data = {
        'project_name': '某公司2023年度财务审计',
        'audit_object': '某有限公司',
        'audit_item': '应收账款审计',
        'auditor': '李四',
        'audit_time': datetime.datetime.now().strftime('%Y年%m月%d日'),
        'reviewer': '张三',
        'review_time': '',
        'audit_process': '1. 获取应收账款明细表；2. 抽查应收账款余额；3. 函证应收账款；4. 分析应收账款账龄。',
        'findings': [
            '应收账款余额较大，账龄较长。',
            '部分应收账款存在坏账风险。',
            '应收账款管理制度不完善。'
        ],
        'conclusion': '应收账款管理存在问题，需要加强管理。',
        'attachments': ['应收账款明细表', '函证回函', '账龄分析表']
    }
    working_paper_path = document_manager.create_audit_working_paper(working_paper_data, 'audit_working_paper.docx')
    print(f"审计工作底稿生成成功：{working_paper_path}")
    
    # 6. 生成审计决定书
    print("\n6. 生成审计决定书...")
    decision_data = {
        'document_number': '审决字[2024]第001号',
        'audit_object': '某有限公司',
        'issues': [
            {'description': '虚列费用，套取资金10万元。'},
            {'description': '未按规定计提折旧，少计成本5万元。'}
        ],
        'decisions': [
            '责令追回套取的资金10万元，并处以罚款2万元。',
            '责令调整账目，补提折旧5万元。'
        ],
        'audit_unit': '某审计局',
        'date': datetime.datetime.now().strftime('%Y年%m月%d日')
    }
    decision_path = document_manager.create_audit_decision(decision_data, 'audit_decision.docx')
    print(f"审计决定书生成成功：{decision_path}")
    
    # 7. 生成审计移送处理书
    print("\n7. 生成审计移送处理书...")
    transfer_data = {
        'document_number': '审移字[2024]第001号',
        'transfer_to': '某检察院',
        'audit_object': '某有限公司',
        'transfer_items': [
            {
                'title': '涉嫌挪用公款',
                'description': '发现公司财务经理涉嫌挪用公款50万元。',
                'evidence': ['银行转账记录', '财务凭证', '证人证言']
            }
        ],
        'transfer_basis': '根据《中华人民共和国审计法》第四十二条和《中华人民共和国刑法》第三百八十四条的规定。',
        'attachments': ['审计报告', '银行转账记录复印件', '财务凭证复印件'],
        'audit_unit': '某审计局',
        'date': datetime.datetime.now().strftime('%Y年%m月%d日')
    }
    transfer_path = document_manager.create_audit_transfer(transfer_data, 'audit_transfer.docx')
    print(f"审计移送处理书生成成功：{transfer_path}")
    
    # 8. 生成审计工作方案
    print("\n8. 生成审计工作方案...")
    work_plan_data = {
        'subtitle': '2024年度财务审计工作方案',
        'audit_objective': '全面了解被审计单位财务状况，发现和纠正财务问题，提高财务管理水平。',
        'audit_object': '某有限公司',
        'audit_period': '2023年1月1日至2023年12月31日',
        'audit_contents': [
            {
                'title': '财务报表审计',
                'description': '审查资产负债表、利润表、现金流量表的真实性和准确性。'
            },
            {
                'title': '财务收支审计',
                'description': '审查各项财务收支的合法性和效益性。'
            },
            {
                'title': '资产管理审计',
                'description': '审查资产的真实性、完整性和使用效益。'
            }
        ],
        'team': [
            {'name': '张三', 'responsibility': '审计组长，负责整体工作。'},
            {'name': '李四', 'responsibility': '审计员，负责财务报表审计。'},
            {'name': '王五', 'responsibility': '审计员，负责财务收支和资产管理审计。'}
        ],
        'schedule': [
            {'stage': '准备阶段', 'time': '2023年12月1日至2023年12月20日'},
            {'stage': '实施阶段', 'time': '2024年1月1日至2024年1月31日'},
            {'stage': '报告阶段', 'time': '2024年2月1日至2024年2月15日'}
        ],
        'requirements': [
            '严格执行审计程序，确保审计质量。',
            '遵守审计职业道德，保守审计秘密。',
            '及时沟通审计发现，确保问题得到及时解决。',
            '按时完成审计任务，提交高质量的审计报告。'
        ]
    }
    work_plan_path = document_manager.create_audit_work_plan(work_plan_data, 'audit_work_plan.docx')
    print(f"审计工作方案生成成功：{work_plan_path}")
    
    print("\n所有审计文书文档生成完成！")

if __name__ == "__main__":
    generate_all_documents()
