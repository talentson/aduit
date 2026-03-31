"""
知识管道单元测试
测试各个处理阶段的功能
"""

import pytest
import tempfile
import os
from pathlib import Path

from app.services.knowledge_pipeline import (
    KnowledgePipeline,
    PipelineStage,
    StageInput,
    StageOutput,
    PipelineStatus,
    StageStatus
)
from app.services.pipeline_stages.importer import ImportStage
from app.services.pipeline_stages.cleaner import (
    TextCleanerStage,
    TableCleanerStage,
    MetadataExtractorStage
)
from app.services.pipeline_stages.extractor import (
    EntityExtractorStage,
    RegulationExtractorStage
)
from app.services.pipeline_stages.classifier import (
    RuleBasedClassifier,
    ClassifyStage
)
from app.services.pipeline_stages.deduplicator import (
    ExactDeduplicator,
    DedupStage
)


class TestKnowledgePipeline:
    """知识管道测试"""

    def test_pipeline_initialization(self):
        """测试管道初始化"""
        pipeline = KnowledgePipeline()
        assert pipeline is not None
        assert pipeline.status == PipelineStatus.PENDING
        assert len(pipeline.stages) == 0

    def test_add_stage(self):
        """测试添加阶段"""
        pipeline = KnowledgePipeline()
        stage = TextCleanerStage()
        
        result = pipeline.add_stage(stage)
        
        assert result is pipeline  # 支持链式调用
        assert len(pipeline.stages) == 1
        assert pipeline.stages[0] == stage

    def test_remove_stage(self):
        """测试移除阶段"""
        pipeline = KnowledgePipeline()
        stage = TextCleanerStage()
        pipeline.add_stage(stage)
        
        result = pipeline.remove_stage("text_cleaner")
        
        assert result is True
        assert len(pipeline.stages) == 0

    def test_get_progress(self):
        """测试获取进度"""
        pipeline = KnowledgePipeline()
        stage = TextCleanerStage()
        pipeline.add_stage(stage)
        
        progress = pipeline.get_progress()
        
        assert progress is not None
        assert progress.total_stages == 1
        assert progress.current_stage == "text_cleaner"


class TestImportStage:
    """导入阶段测试"""

    def test_import_stage_initialization(self):
        """测试导入阶段初始化"""
        stage = ImportStage()
        assert stage is not None
        assert stage.name == "import"
        assert len(stage.SUPPORTED_FORMATS) > 0

    def test_import_text_file(self):
        """测试导入文本文件"""
        # 创建临时文本文件
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
            f.write("This is a test content.")
            temp_file = f.name

        try:
            stage = ImportStage()
            input_data = StageInput(data=[temp_file])
            
            output = stage.process(input_data)
            
            assert output.success is True
            assert len(output.data) == 1
            assert output.data[0]['content'] == "This is a test content."
        finally:
            os.unlink(temp_file)

    def test_import_unsupported_format(self):
        """测试导入不支持的格式"""
        # 创建临时文件（不支持的格式）
        with tempfile.NamedTemporaryFile(mode='w', suffix='.xyz', delete=False) as f:
            f.write("Test content")
            temp_file = f.name

        try:
            stage = ImportStage()
            input_data = StageInput(data=[temp_file])
            
            output = stage.process(input_data)
            
            # 应该跳过不支持的格式
            assert output.success is True
            assert len(output.data) == 0
        finally:
            os.unlink(temp_file)


class TestTextCleanerStage:
    """文本清洗阶段测试"""

    def test_clean_whitespace(self):
        """测试清洗空白字符"""
        stage = TextCleanerStage()
        
        documents = [{
            'content': "This  has   multiple    spaces.\n\n\n\nAnd multiple newlines."
        }]
        
        input_data = StageInput(data=documents)
        output = stage.process(input_data)
        
        assert output.success is True
        assert "  " not in output.data[0]['content']  # 不应有多个连续空格
        assert "\n\n\n" not in output.data[0]['content']  # 不应有多个连续换行

    def test_remove_control_chars(self):
        """测试移除控制字符"""
        stage = TextCleanerStage()
        
        documents = [{
            'content': "Text with\x00control\x08characters\x7f"
        }]
        
        input_data = StageInput(data=documents)
        output = stage.process(input_data)
        
        assert output.success is True
        assert '\x00' not in output.data[0]['content']
        assert '\x08' not in output.data[0]['content']
        assert '\x7f' not in output.data[0]['content']


class TestEntityExtractorStage:
    """实体提取阶段测试"""

    def test_extract_amounts(self):
        """测试提取金额"""
        stage = EntityExtractorStage()
        
        documents = [{
            'content': "项目预算为100万元，实际支出50.5万元。"
        }]
        
        input_data = StageInput(data=documents)
        output = stage.process(input_data)
        
        assert output.success is True
        entities = output.data[0]['entities']
        
        # 检查是否提取到金额
        amounts = [e for e in entities if e['type'] == 'amount']
        assert len(amounts) > 0

    def test_extract_dates(self):
        """测试提取日期"""
        stage = EntityExtractorStage()
        
        documents = [{
            'content': "审计时间为2024年3月15日，截止日期2024-12-31。"
        }]
        
        input_data = StageInput(data=documents)
        output = stage.process(input_data)
        
        assert output.success is True
        entities = output.data[0]['entities']
        
        # 检查是否提取到日期
        dates = [e for e in entities if e['type'] == 'date']
        assert len(dates) > 0

    def test_extract_departments(self):
        """测试提取部门"""
        stage = EntityExtractorStage()
        
        documents = [{
            'content': "被审计单位为XX市财政局，配合单位XX市教育局。"
        }]
        
        input_data = StageInput(data=documents)
        output = stage.process(input_data)
        
        assert output.success is True
        entities = output.data[0]['entities']
        
        # 检查是否提取到部门
        departments = [e for e in entities if e['type'] == 'department']
        assert len(departments) > 0


class TestRegulationExtractorStage:
    """法规引用提取阶段测试"""

    def test_extract_regulations(self):
        """测试提取法规引用"""
        stage = RegulationExtractorStage()
        
        documents = [{
            'content': "根据《审计法》第十五条规定，审计机关有权查阅被审计单位的会计凭证。"
        }]
        
        input_data = StageInput(data=documents)
        output = stage.process(input_data)
        
        assert output.success is True
        entities = output.data[0]['entities']
        
        # 检查是否提取到法规
        regulations = [e for e in entities if e['type'] == 'regulation']
        assert len(regulations) > 0
        assert regulations[0]['name'] == '审计法'
        assert regulations[0]['article'] == '十五'


class TestRuleBasedClassifier:
    """规则分类器测试"""

    def test_classify_financial_document(self):
        """测试分类财务文档"""
        classifier = RuleBasedClassifier()
        
        documents = [{
            'content': "财务报表显示，本年度收入1000万元，支出800万元。",
            'metadata': {'title': '财务报告'}
        }]
        
        input_data = StageInput(data=documents)
        output = classifier.process(input_data)
        
        assert output.success is True
        assert output.data[0]['category'] == '财务管理'
        assert output.data[0]['metadata']['classification']['confidence'] > 0

    def test_classify_procurement_document(self):
        """测试分类采购文档"""
        classifier = RuleBasedClassifier()
        
        documents = [{
            'content': "本次采购项目通过公开招标方式进行，中标金额为50万元。",
            'metadata': {'title': '采购公告'}
        }]
        
        input_data = StageInput(data=documents)
        output = classifier.process(input_data)
        
        assert output.success is True
        assert output.data[0]['category'] == '政府采购'


class TestExactDeduplicator:
    """精确去重器测试"""

    def test_remove_exact_duplicates(self):
        """测试移除精确重复"""
        deduplicator = ExactDeduplicator()
        
        documents = [
            {'content': "相同的内容", 'file_name': 'file1.txt'},
            {'content': "相同的内容", 'file_name': 'file2.txt'},
            {'content': "不同的内容", 'file_name': 'file3.txt'}
        ]
        
        input_data = StageInput(data=documents)
        output = deduplicator.process(input_data)
        
        assert output.success is True
        assert len(output.data) == 2  # 应该只剩2个
        assert output.statistics['duplicates_removed'] == 1

    def test_no_duplicates(self):
        """测试无重复情况"""
        deduplicator = ExactDeduplicator()
        
        documents = [
            {'content': "内容1", 'file_name': 'file1.txt'},
            {'content': "内容2", 'file_name': 'file2.txt'},
            {'content': "内容3", 'file_name': 'file3.txt'}
        ]
        
        input_data = StageInput(data=documents)
        output = deduplicator.process(input_data)
        
        assert output.success is True
        assert len(output.data) == 3
        assert output.statistics['duplicates_removed'] == 0


class TestDedupStage:
    """去重阶段测试"""

    def test_combined_deduplication(self):
        """测试组合去重"""
        dedup_stage = DedupStage()
        
        documents = [
            {'content': "相同内容", 'file_name': 'file1.txt'},
            {'content': "相同内容", 'file_name': 'file2.txt'},
            {'content': "不同内容", 'file_name': 'file3.txt'}
        ]
        
        input_data = StageInput(data=documents)
        output = dedup_stage.process(input_data)
        
        assert output.success is True
        assert len(output.data) < len(documents)  # 应该有去重
        assert output.statistics['total_duplicates_removed'] > 0


class TestMetadataExtractorStage:
    """元数据提取阶段测试"""

    def test_extract_metadata(self):
        """测试提取元数据"""
        stage = MetadataExtractorStage()
        
        documents = [{
            'content': "审计报告\n作者：张三\n日期：2024年3月15日\n2024年度财务审计",
            'metadata': {}
        }]
        
        input_data = StageInput(data=documents)
        output = stage.process(input_data)
        
        assert output.success is True
        metadata = output.data[0]['metadata']
        
        # 检查是否提取到元数据
        assert 'dates' in metadata or 'authors' in metadata or 'document_type' in metadata


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
