# -*- coding: utf-8 -*-
"""
审计文书生成系统改进功能测试脚本
测试新增的所有功能模块
"""

import os
import sys
import io
from pathlib import Path
from datetime import datetime

# Fix stdout encoding for Chinese characters on Windows
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from app.services.template_engine import template_engine
from app.services.document_numbering import document_numbering_system, document_data_validator
from app.services.intelligent_analysis import intelligent_analysis_service
from app.services.document_management import document_management_service
from app.services.data_analysis import data_analysis_service
from app.services.knowledge_base import knowledge_base_service


def test_enhanced_templates():
    """测试增强的模板库"""
    print("\n" + "=" * 80)
    print("测试1: 增强的模板库")
    print("=" * 80)
    
    # 获取模板统计
    stats = template_engine.get_stats()
    print(f"✅ 模板总数: {stats['total_templates']}")
    print(f"✅ 活跃模板: {stats['active_templates']}")
    print(f"✅ 模板类型: {stats['type_distribution']}")
    
    # 测试审计通知书模板
    notice_data = {
        "audit_agency": "某市审计局",
        "notice_year": "2024",
        "notice_number": "001",
        "audit_target": "某市财政局",
        "audit_start_date": "2024年3月1日",
        "audit_end_date": "2024年5月31日",
        "audit_period": "2023年度",
        "audit_content": "预算执行情况",
        "audit_scope": "2023年度预算执行情况",
        "audit_content_detail": "预算编制、执行、调整及决算情况",
        "auditor组长": "张三",
        "auditor成员": "李四、王五",
        "contact_phone": "1234567890",
        "contact_address": "某市审计局",
        "notice_date": "2024年2月20日"
    }
    
    result = template_engine.render("TPL004", notice_data)
    if result.get("success"):
        print("✅ 审计通知书模板渲染成功")
    else:
        print(f"❌ 审计通知书模板渲染失败: {result.get('error')}")
    
    # 测试审计决定书模板
    decision_data = {
        "audit_agency": "某市审计局",
        "decision_year": "2024",
        "decision_number": "001",
        "audit_target": "某市财政局",
        "audit_start_date": "2024年3月1日",
        "audit_end_date": "2024年5月31日",
        "audit_period": "2023年度",
        "audit_content": "预算执行情况",
        "issue_title_1": "预算执行偏差",
        "issue_content_1": "2023年度预算执行率为104%，超出预算4%",
        "decision_content_1": "责令调整预算，规范预算执行",
        "execution_days": "60",
        "review_agency": "某市人民政府",
        "litigation_court": "某市人民法院",
        "decision_date": "2024年6月15日"
    }
    
    result = template_engine.render("TPL005", decision_data)
    if result.get("success"):
        print("✅ 审计决定书模板渲染成功")
    else:
        print(f"❌ 审计决定书模板渲染失败: {result.get('error')}")


def test_document_numbering():
    """测试文书编号系统"""
    print("\n" + "=" * 80)
    print("测试2: 文书编号系统")
    print("=" * 80)
    
    # 生成各类文书编号
    doc_types = [
        "audit_notice",
        "audit_decision",
        "audit_report",
        "forensics",
        "working_paper"
    ]
    
    for doc_type in doc_types:
        number = document_numbering_system.generate_number(doc_type)
        print(f"✅ 生成 {doc_type} 编号: {number}")
    
    # 验证编号格式
    test_number = "审通〔2024〕001号"
    is_valid = document_numbering_system.validate_number(test_number)
    print(f"✅ 编号验证: {test_number} - {'有效' if is_valid else '无效'}")


def test_data_validation():
    """测试数据验证功能"""
    print("\n" + "=" * 80)
    print("测试3: 数据验证功能")
    print("=" * 80)
    
    # 测试审计通知书数据验证
    notice_data = {
        "audit_agency": "某市审计局",
        "notice_year": "2024",
        "notice_number": "001",
        "audit_target": "某市财政局",
        "audit_start_date": "2024年3月1日",
        "audit_end_date": "2024年5月31日",
        "audit_period": "2023年度",
        "audit_content": "预算执行情况",
        "auditor组长": "张三",
        "auditor成员": "李四、王五"
    }
    
    result = document_data_validator.validate("audit_notice", notice_data)
    print(f"✅ 数据验证结果: {'通过' if result['valid'] else '失败'}")
    if result['errors']:
        print(f"   错误: {result['errors']}")
    if result['warnings']:
        print(f"   警告: {result['warnings']}")


def test_intelligent_analysis():
    """测试智能化分析功能"""
    print("\n" + "=" * 80)
    print("测试4: 智能化分析功能")
    print("=" * 80)
    
    # 测试问题定性
    issue = {
        "description": "2023年度预算执行率为104%，超出预算4%，未按规定程序调整预算",
        "amount": "400万元",
        "time": "2023年12月",
        "department": "预算科"
    }
    
    print("测试AI问题定性...")
    analysis_result = intelligent_analysis_service.analyze_issue(issue)
    
    print(f"✅ 问题类别: {analysis_result['classification']['category']}")
    print(f"✅ 严重程度: {analysis_result['classification']['severity']}")
    print(f"✅ 置信度: {analysis_result['classification']['confidence']:.2f}")
    print(f"✅ 推荐法规数量: {len(analysis_result['regulations'])}")
    
    if analysis_result['regulations']:
        print(f"   主要法规: {analysis_result['regulations'][0]['regulation_name']}")


def test_document_management():
    """测试文书管理功能"""
    print("\n" + "=" * 80)
    print("测试5: 文书管理功能")
    print("=" * 80)
    
    # 创建文书
    document = document_management_service.create_document(
        doc_type="audit_report",
        doc_number="审报〔2024〕001号",
        title="某市财政局2023年度预算执行审计报告",
        content="审计报告内容...",
        created_by="张三",
        metadata={"project_name": "某市财政局2023年度预算执行审计"}
    )
    
    print(f"✅ 创建文书: {document.doc_id}")
    print(f"   状态: {document.status}")
    print(f"   版本: {document.versions[0].version_number}")
    
    # 更新文书
    updated_doc = document_management_service.update_document(
        document.doc_id,
        "更新后的审计报告内容...",
        "张三",
        "补充审计发现"
    )
    
    print(f"✅ 更新文书: {updated_doc.doc_id}")
    print(f"   新版本: {updated_doc.versions[-1].version_number}")
    print(f"   版本历史: {len(updated_doc.versions)} 个版本")
    
    # 提交审批
    submitted_doc = document_management_service.submit_for_approval(
        document.doc_id,
        "张三",
        "提交审核"
    )
    
    print(f"✅ 提交审批: {submitted_doc.doc_id}")
    print(f"   状态: {submitted_doc.status}")


def test_data_analysis():
    """测试数据分析功能"""
    print("\n" + "=" * 80)
    print("测试6: 数据分析功能")
    print("=" * 80)
    
    # 模拟问题数据
    issues = [
        {
            "description": "预算执行偏差问题",
            "category": "预算管理",
            "severity": "一般",
            "department": "预算科",
            "discovery_time": "2024-03-15T10:00:00",
            "rectification_status": "已整改"
        },
        {
            "description": "资金管理不规范",
            "category": "资金管理",
            "severity": "重要",
            "department": "财务科",
            "discovery_time": "2024-03-16T10:00:00",
            "rectification_status": "整改中"
        },
        {
            "description": "三公经费超支",
            "category": "三公经费",
            "severity": "一般",
            "department": "办公室",
            "discovery_time": "2024-03-17T10:00:00",
            "rectification_status": "未整改"
        }
    ]
    
    # 问题统计分析
    statistics = data_analysis_service.analyze_issues(issues)
    
    print(f"✅ 问题总数: {statistics.total_issues}")
    print(f"✅ 整改率: {statistics.rectification_rate:.1%}")
    print(f"✅ 按类别统计: {statistics.by_category}")
    print(f"✅ 按严重程度统计: {statistics.by_severity}")
    
    # 创建整改计划
    rectification = data_analysis_service.create_rectification_plan(
        issue_id="ISS001",
        issue_title="预算执行偏差问题",
        responsible_person="李四",
        deadline="2024-06-30",
        rectification_measures="加强预算执行监控，及时调整预算"
    )
    
    print(f"✅ 创建整改计划: {rectification.issue_id}")
    print(f"   责任人: {rectification.responsible_person}")
    print(f"   期限: {rectification.deadline}")
    
    # 更新整改进度
    updated_rectification = data_analysis_service.update_rectification_progress(
        "ISS001",
        progress=50,
        status="整改中",
        remarks="已完成50%整改工作"
    )
    
    print(f"✅ 更新整改进度: {updated_rectification.progress}%")


def test_knowledge_base():
    """测试知识库功能"""
    print("\n" + "=" * 80)
    print("测试7: 知识库功能")
    print("=" * 80)
    
    # 初始化默认知识库
    knowledge_base_service.initialize_default_knowledge()
    
    # 测试方法库
    methods = knowledge_base_service.recommend_methods("预算执行审计")
    print(f"✅ 推荐审计方法: {len(methods)} 个")
    for method in methods:
        print(f"   - {method.method_name}")
    
    # 测试法规库
    regulations = knowledge_base_service.search_regulations(
        keywords=["预算"],
        status="有效"
    )
    print(f"✅ 搜索法规: {len(regulations)} 个")
    for reg in regulations:
        print(f"   - {reg.regulation_name}")
    
    # 添加案例
    case = knowledge_base_service.add_case(
        case_name="某市财政局预算执行审计案例",
        case_type="预算执行审计",
        audit_target="某市财政局",
        audit_period="2023年度",
        issues=[
            {
                "description": "预算执行偏差问题",
                "severity": "一般"
            }
        ],
        methods=["检查法", "分析性复核"],
        regulations=["中华人民共和国预算法"],
        lessons="加强预算执行监控，及时调整预算",
        tags=["预算", "执行"]
    )
    
    print(f"✅ 添加审计案例: {case.case_id}")
    
    # 搜索相似案例
    similar_cases = knowledge_base_service.get_similar_cases(
        "预算执行偏差问题",
        top_k=3
    )
    
    print(f"✅ 相似案例: {len(similar_cases)} 个")


def main():
    """主函数"""
    print("\n" + "=" * 80)
    print("审计文书生成系统改进功能测试")
    print("=" * 80)
    print(f"测试时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 80)
    
    try:
        # 运行所有测试
        test_enhanced_templates()
        test_document_numbering()
        test_data_validation()
        test_intelligent_analysis()
        test_document_management()
        test_data_analysis()
        test_knowledge_base()
        
        print("\n" + "=" * 80)
        print("所有测试完成！")
        print("=" * 80)
        
    except Exception as e:
        print(f"\n❌ 测试失败: {str(e)}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
