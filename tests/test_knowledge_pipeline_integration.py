"""
知识管道集成测试
测试完整的管道流程
"""

import pytest
import tempfile
import os
import json
from pathlib import Path

from app.services.knowledge_pipeline import (
    KnowledgePipeline,
    StageInput,
    PipelineStatus
)
from app.services.pipeline_stages.importer import ImportStage
from app.services.pipeline_stages.cleaner import (
    TextCleanerStage,
    MetadataExtractorStage
)
from app.services.pipeline_stages.extractor import EntityExtractorStage
from app.services.pipeline_stages.classifier import ClassifyStage
from app.services.pipeline_stages.deduplicator import DedupStage
from app.services.pipeline_stages.indexer import IndexStage


class TestKnowledgePipelineIntegration:
    """知识管道集成测试"""

    def test_full_pipeline_with_single_file(self):
        """测试单文件完整管道流程"""
        # 创建临时测试文件
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
            f.write("""
审计报告

作者：张三
日期：2024年3月15日

XX市财政局2024年度财务审计报告

一、审计概况
本次审计对XX市财政局2024年度财务收支情况进行了审计。
项目预算为1000万元，实际支出950万元。

二、审计发现
根据《审计法》第十五条规定，发现以下问题：
1. 部分支出未按规定程序审批
2. 固定资产管理不规范

三、审计建议
建议加强内部控制，规范财务管理流程。
            """)
            temp_file = f.name

        try:
            # 创建管道
            pipeline = KnowledgePipeline()

            # 添加处理阶段
            pipeline.add_stage(ImportStage())
            pipeline.add_stage(TextCleanerStage())
            pipeline.add_stage(MetadataExtractorStage())
            pipeline.add_stage(EntityExtractorStage())
            pipeline.add_stage(ClassifyStage())
            pipeline.add_stage(DedupStage())

            # 运行管道
            result = pipeline.run_pipeline([temp_file])

            # 验证结果
            assert result.status == PipelineStatus.SUCCESS
            assert result.total_items > 0
            assert len(result.stage_results) == 6

            # 验证各阶段执行成功
            for stage_name, stage_output in result.stage_results.items():
                assert stage_output.success is True, f"Stage {stage_name} failed"

        finally:
            os.unlink(temp_file)

    def test_full_pipeline_with_multiple_files(self):
        """测试多文件完整管道流程"""
        # 创建多个临时测试文件
        temp_files = []
        
        for i in range(3):
            with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
                f.write(f"""
审计报告 {i+1}

作者：审计员{i+1}
日期：2024年3月{i+1}日

XX单位{i+1}财务审计报告

审计发现：
项目预算为{(i+1)*100}万元，实际支出{(i+1)*90}万元。
                """)
                temp_files.append(f.name)

        try:
            # 创建管道
            pipeline = KnowledgePipeline()

            # 添加处理阶段
            pipeline.add_stage(ImportStage())
            pipeline.add_stage(TextCleanerStage())
            pipeline.add_stage(MetadataExtractorStage())
            pipeline.add_stage(EntityExtractorStage())
            pipeline.add_stage(ClassifyStage())
            pipeline.add_stage(DedupStage())

            # 运行管道
            result = pipeline.run_pipeline(temp_files)

            # 验证结果
            assert result.status == PipelineStatus.SUCCESS
            assert result.total_items == 3
            assert len(result.stage_results) == 6

            # 验证统计信息
            assert 'statistics' in result.statistics
            assert result.statistics['statistics']['total_stages'] == 6

        finally:
            for temp_file in temp_files:
                os.unlink(temp_file)

    def test_pipeline_with_duplicates(self):
        """测试包含重复文件的管道流程"""
        # 创建重复内容文件
        content = """
审计报告

XX单位财务审计报告

审计发现：项目预算为100万元，实际支出90万元。
        """
        
        temp_files = []
        for i in range(3):
            with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
                if i < 2:
                    f.write(content)  # 前两个文件内容相同
                else:
                    f.write(content + "\n额外内容")  # 第三个文件内容不同
                temp_files.append(f.name)

        try:
            # 创建管道
            pipeline = KnowledgePipeline()

            # 添加处理阶段
            pipeline.add_stage(ImportStage())
            pipeline.add_stage(TextCleanerStage())
            pipeline.add_stage(DedupStage())

            # 运行管道
            result = pipeline.run_pipeline(temp_files)

            # 验证结果
            assert result.status == PipelineStatus.SUCCESS
            
            # 验证去重效果
            dedup_result = result.stage_results.get('dedup')
            if dedup_result:
                assert dedup_result.statistics['total_duplicates_removed'] > 0

        finally:
            for temp_file in temp_files:
                os.unlink(temp_file)

    def test_pipeline_progress_callback(self):
        """测试管道进度回调"""
        # 创建临时测试文件
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
            f.write("测试内容")
            temp_file = f.name

        try:
            # 进度记录
            progress_records = []

            def progress_callback(progress_info):
                progress_records.append({
                    'stage': progress_info.current_stage,
                    'progress': progress_info.overall_progress
                })

            # 创建管道
            pipeline = KnowledgePipeline()
            pipeline.set_progress_callback(progress_callback)

            # 添加处理阶段
            pipeline.add_stage(ImportStage())
            pipeline.add_stage(TextCleanerStage())

            # 运行管道
            result = pipeline.run_pipeline([temp_file])

            # 验证进度回调被调用
            assert len(progress_records) > 0

        finally:
            os.unlink(temp_file)

    def test_pipeline_error_handling(self):
        """测试管道错误处理"""
        # 创建管道
        pipeline = KnowledgePipeline()

        # 添加处理阶段
        pipeline.add_stage(ImportStage())
        pipeline.add_stage(TextCleanerStage())

        # 使用不存在的文件
        result = pipeline.run_pipeline(['/nonexistent/file.txt'])

        # 验证错误处理
        # 管道应该能够处理错误，不崩溃
        assert result.status in [PipelineStatus.SUCCESS, PipelineStatus.FAILED]

    def test_pipeline_stage_skip(self):
        """测试跳过阶段"""
        # 创建临时测试文件
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
            f.write("测试内容")
            temp_file = f.name

        try:
            # 创建管道，只添加部分阶段
            pipeline = KnowledgePipeline()

            # 只添加导入和清洗阶段
            pipeline.add_stage(ImportStage())
            pipeline.add_stage(TextCleanerStage())

            # 运行管道
            result = pipeline.run_pipeline([temp_file])

            # 验证结果
            assert result.status == PipelineStatus.SUCCESS
            assert len(result.stage_results) == 2  # 只有2个阶段

        finally:
            os.unlink(temp_file)

    def test_pipeline_with_different_file_formats(self):
        """测试不同文件格式的管道处理"""
        temp_files = []

        # 创建不同格式的文件
        # TXT文件
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
            f.write("TXT文件内容")
            temp_files.append(f.name)

        # MD文件
        with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False) as f:
            f.write("# Markdown文件\n\n内容")
            temp_files.append(f.name)

        try:
            # 创建管道
            pipeline = KnowledgePipeline()

            # 添加处理阶段
            pipeline.add_stage(ImportStage())
            pipeline.add_stage(TextCleanerStage())

            # 运行管道
            result = pipeline.run_pipeline(temp_files)

            # 验证结果
            assert result.status == PipelineStatus.SUCCESS
            assert result.total_items == 2

        finally:
            for temp_file in temp_files:
                os.unlink(temp_file)

    def test_pipeline_statistics(self):
        """测试管道统计信息"""
        # 创建临时测试文件
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
            f.write("""
审计报告

XX单位财务审计报告

项目预算为100万元，实际支出90万元。
根据《审计法》第十五条规定进行审计。
            """)
            temp_file = f.name

        try:
            # 创建管道
            pipeline = KnowledgePipeline()

            # 添加处理阶段
            pipeline.add_stage(ImportStage())
            pipeline.add_stage(TextCleanerStage())
            pipeline.add_stage(EntityExtractorStage())
            pipeline.add_stage(ClassifyStage())

            # 运行管道
            result = pipeline.run_pipeline([temp_file])

            # 验证统计信息
            assert result.status == PipelineStatus.SUCCESS
            assert 'statistics' in result.statistics

            # 验证各阶段统计
            stats = result.statistics['statistics']
            assert stats['total_stages'] == 4
            assert stats['completed_stages'] == 4
            assert stats['failed_stages'] == 0
            assert stats['execution_time'] > 0

        finally:
            os.unlink(temp_file)


class TestPipelinePerformance:
    """管道性能测试"""

    def test_pipeline_with_large_file(self):
        """测试大文件处理"""
        # 创建较大的测试文件
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
            # 生成大量内容
            for i in range(1000):
                f.write(f"第{i+1}行内容：审计发现项目预算为{(i+1)*10}万元。\n")
            temp_file = f.name

        try:
            # 创建管道
            pipeline = KnowledgePipeline()

            # 添加处理阶段
            pipeline.add_stage(ImportStage())
            pipeline.add_stage(TextCleanerStage())
            pipeline.add_stage(EntityExtractorStage())

            # 运行管道
            result = pipeline.run_pipeline([temp_file])

            # 验证结果
            assert result.status == PipelineStatus.SUCCESS

            # 验证实体提取
            entity_result = result.stage_results.get('entity_extractor')
            if entity_result:
                assert entity_result.statistics['total_entities'] > 0

        finally:
            os.unlink(temp_file)

    def test_pipeline_with_many_files(self):
        """测试多文件处理性能"""
        # 创建多个小文件
        temp_files = []
        num_files = 50

        for i in range(num_files):
            with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
                f.write(f"文件{i+1}内容：审计报告")
                temp_files.append(f.name)

        try:
            # 创建管道
            pipeline = KnowledgePipeline()

            # 添加处理阶段
            pipeline.add_stage(ImportStage())
            pipeline.add_stage(TextCleanerStage())

            # 运行管道
            result = pipeline.run_pipeline(temp_files)

            # 验证结果
            assert result.status == PipelineStatus.SUCCESS
            assert result.total_items == num_files

        finally:
            for temp_file in temp_files:
                os.unlink(temp_file)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
