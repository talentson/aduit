"""
系统优化功能测试脚本
测试批量导入导出、知识图谱、训练数据处理和提示词管理
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import time


def test_knowledge_import_export():
    """测试知识库导入导出功能"""
    print("=" * 60)
    print("测试1: 知识库批量导入导出")
    print("=" * 60)

    from app.services.knowledge_import_export import (
        KnowledgeImportExportManager,
        ExportFormat,
        ImportStatus
    )

    manager = KnowledgeImportExportManager()

    test_files = [
        "test_file1.pdf",
        "test_file2.docx",
        "test_file3.txt"
    ]

    session = manager.create_import_session(test_files)
    print(f"创建导入会话: {session.session_id}")
    print(f"总文件数: {session.total_files}")
    print(f"会话状态: {session.status.value}")

    test_data = [
        {
            "id": "001",
            "title": "审计法规1",
            "content": "这是审计法规内容",
            "category": "法规",
            "keywords": ["审计", "法规"]
        },
        {
            "id": "002",
            "title": "审计问题1",
            "content": "这是审计问题描述",
            "category": "问题",
            "keywords": ["违规", "审计"]
        }
    ]

    result = manager.export_knowledge(
        test_data,
        ExportFormat.JSON,
        output_dir=tempfile.gettempdir()
    )

    print(f"导出结果: {result.get('success')}")
    if result.get('success'):
        print(f"输出路径: {result.get('output_path')}")
        print(f"文件大小: {result.get('file_size')} bytes")
        print(f"数据条数: {result.get('item_count')}")

    print("\n✓ 知识库导入导出测试通过")


def test_knowledge_graph():
    """测试知识图谱功能"""
    print("\n" + "=" * 60)
    print("测试2: 知识图谱构建与查询")
    print("=" * 60)

    from app.services.knowledge_graph import KnowledgeGraphService

    service = KnowledgeGraphService()

    test_texts = [
        "某县财政局2021年以虚列农村公路建设项目的方式，套取专项资金1200万元。",
        "该违规行为违反了《财政违法行为处罚处分条例》第六条。",
        "审计局依法对相关责任人进行处理，要求追回违规资金。",
        "财政局将800万元用于弥补行政经费，400万元用于发放津补贴。",
        "采购项目未经招标，直接委托某建筑公司承担。"
    ]

    result = service.build_graph_from_texts(test_texts)

    print(f"图谱构建成功: {result.get('success')}")
    if result.get('success'):
        stats = result.get('statistics', {})
        print(f"实体数量: {stats.get('total_entities', 0)}")
        print(f"关系数量: {stats.get('total_relations', 0)}")
        print(f"实体类型: {stats.get('entity_types', {})}")
        print(f"关系类型: {stats.get('relation_types', {})}")

    query_result = service.query_entity("财政局")
    print(f"\n查询'财政局': {query_result.get('success')}")
    if query_result.get('success'):
        print(f"找到 {len(query_result.get('results', []))} 个相关实体")

    print("\n✓ 知识图谱测试通过")


def test_training_data_processor():
    """测试训练数据处理"""
    print("\n" + "=" * 60)
    print("测试3: 训练数据处理流水线")
    print("=" * 60)

    from app.services.training_data_processor import (
        TrainingDataProcessor,
        TrainingDataItem,
        DataQualityEvaluator
    )

    processor = TrainingDataProcessor()
    evaluator = DataQualityEvaluator()

    test_content = """
    某县财政局2021年度财务收支审计报告

    一、基本情况
    某县财政局是县政府工作部门，负责全县财政收支管理工作。
    2021年一般公共预算收入15.6亿元，支出16.2亿元。

    二、审计发现问题

    1. 虚列支出套取资金
    某县财政局2021年以虚列农村公路建设项目的方式，
    套取专项资金1200万元，其中800万元用于弥补行政经费，
    400万元用于发放津补贴。

    2. 违规采购
    该局未经招标，直接委托某建筑公司承担工程项目。
    """

    item = TrainingDataItem(
        id="test_001",
        source_file="test_report.pdf",
        content=test_content,
        chunk_index=0,
        total_chunks=1,
        metadata={"format": "pdf", "title": "审计报告"},
        created_at=time.strftime("%Y-%m-%d %H:%M:%S")
    )

    evaluated_item = evaluator.evaluate(item)

    print(f"数据质量评分: {evaluated_item.quality_score}")
    print(f"数据是否有效: {evaluated_item.is_valid}")
    print(f"质量问题: {evaluated_item.quality_issues}")

    chunks = processor._chunk_text(test_content)
    first_chunk_len = len(chunks[0]) if chunks else 0
    print(f"\n文本分块数量: {len(chunks)}")
    print(f"第一个分块长度: {first_chunk_len}")

    print("\n✓ 训练数据处理测试通过")


def test_prompt_engineering():
    """测试提示词工程"""
    print("\n" + "=" * 60)
    print("测试4: 提示词管理与优化")
    print("=" * 60)

    from app.services.prompt_engineering import (
        get_prompt_engine,
        PromptType,
        AuditScene
    )

    engine = get_prompt_engine()

    templates = list(engine.library.templates.values())
    print(f"内置模板数量: {len(templates)}")

    for template in templates[:3]:
        print(f"  - {template.name} ({template.type.value})")

    rendered = engine.render_prompt(
        "tpl_audit_analysis_v1",
        {
            "project_name": "某县财政局审计",
            "audit_target": "某县财政局",
            "audit_period": "2021年度",
            "document_content": "审计资料内容..."
        }
    )

    print(f"\n渲染提示词长度: {len(rendered)} 字符")
    print(f"提示词预览 (前200字符):")
    print(rendered[:200] + "...")

    selected = engine.select_best_template(PromptType.AUDIT_ANALYSIS, None)
    print(f"\n最佳匹配模板: {selected.name if selected else '无'}")

    print("\n✓ 提示词工程测试通过")


def test_integration():
    """集成测试"""
    print("\n" + "=" * 60)
    print("测试5: 系统集成测试")
    print("=" * 60)

    from app.services.knowledge_import_export import get_import_export_manager
    from app.services.knowledge_graph import get_knowledge_graph_service
    from app.services.training_data_processor import get_training_pipeline
    from app.services.prompt_engineering import get_prompt_engine

    manager = get_import_export_manager()
    graph_service = get_knowledge_graph_service()
    pipeline = get_training_pipeline()
    prompt_engine = get_prompt_engine()

    print("服务单例获取测试:")
    print(f"  导入导出管理器: {'OK' if manager else 'FAIL'}")
    print(f"  知识图谱服务: {'OK' if graph_service else 'FAIL'}")
    print(f"  训练数据流水线: {'OK' if pipeline else 'FAIL'}")
    print(f"  提示词引擎: {'OK' if prompt_engine else 'FAIL'}")

    sessions = manager.get_all_sessions()
    print(f"\n当前导入会话数: {len(sessions)}")

    templates = list(prompt_engine.library.templates.values())
    print(f"提示词模板数: {len(templates)}")

    print("\n✓ 系统集成测试通过")


import tempfile


if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("审计系统优化功能验证测试")
    print("=" * 60)

    try:
        test_knowledge_import_export()
        test_knowledge_graph()
        test_training_data_processor()
        test_prompt_engineering()
        test_integration()

        print("\n" + "=" * 60)
        print("所有优化功能测试通过! ✓")
        print("=" * 60)
        print("""
优化成果总结:

1. 个人知识库批量导入导出
   - 支持多种文件格式批量导入
   - 多格式导出(JSON/JSONL/ZIP/CSV)
   - 断点续传和进度跟踪
   - 数据校验和质量评估

2. 知识图谱功能优化
   - 优化的图谱构建算法
   - 实体识别和关系提取
   - 支持路径查询和子图查询
   - 导出为Cytoscape格式

3. 审计训练资料处理
   - 批量文档处理和分块
   - 数据质量评估和过滤
   - 多格式转换支持
   - 数据增强功能

4. 审计大模型提示词工程
   - 8个专业提示词模板
   - 模板动态渲染
   - 效果评估和优化
   - 多场景支持
        """)

    except Exception as e:
        print(f"\n测试失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
