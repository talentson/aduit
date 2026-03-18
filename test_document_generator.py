from app.services.document_generator import document_manager
import os

# 测试审计报告生成
def test_generate_audit_report():
    print("测试审计报告生成...")
    report_data = {
        "title": "审计报告",
        "subtitle": "XX单位2023年度财务审计",
        "audit_time": "2024年1月1日至1月31日",
        "audit_object": "XX单位",
        "audit_scope": "2023年度财务收支",
        "issues": [
            {
                "title": "财务违规",
                "description": "虚列支出套取资金",
                "severity": "重大",
                "suggestion": "追回违规资金，对相关责任人进行处理",
                "evidence": ["凭证号: P2023-001", "金额: 500,000元"]
            },
            {
                "title": "预算管理",
                "description": "超预算支出",
                "severity": "重要",
                "suggestion": "完善预算调整程序",
                "evidence": ["超预算金额: 120,000元"]
            }
        ],
        "conclusion": "本次审计发现了2个问题，需要及时整改。",
        "suggestions": ["加强财务管理，规范支出审批程序", "完善内部控制制度"]
    }
    
    output_path = "test_audit_report.docx"
    try:
        result = document_manager.create_audit_report(report_data, output_path)
        print(f"审计报告生成成功: {result}")
        if os.path.exists(output_path):
            print(f"文件已生成，大小: {os.path.getsize(output_path)} 字节")
        else:
            print("文件未生成")
    except Exception as e:
        print(f"生成失败: {e}")

# 测试审计通知书生成
def test_generate_audit_notification():
    print("\n测试审计通知书生成...")
    data = {
        "document_number": "审通〔2024〕1号",
        "audit_object": "XX单位",
        "audit_scope": "2023年度财务收支",
        "audit_content": "财务收支、资产管理、预算执行",
        "start_date": "2024年1月1日",
        "duration": "30",
        "team_members": ["张三（组长）", "李四", "王五"],
        "audit_unit": "XX审计局",
        "date": "2023年12月20日"
    }
    
    output_path = "test_audit_notification.docx"
    try:
        result = document_manager.create_audit_notification(data, output_path)
        print(f"审计通知书生成成功: {result}")
        if os.path.exists(output_path):
            print(f"文件已生成，大小: {os.path.getsize(output_path)} 字节")
        else:
            print("文件未生成")
    except Exception as e:
        print(f"生成失败: {e}")

if __name__ == "__main__":
    test_generate_audit_report()
    test_generate_audit_notification()
    print("\n测试完成！")
