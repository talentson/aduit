#!/usr/bin/env python3
"""
审计系统优化功能综合测试脚本

测试内容包括：
1. 统一分析引擎功能测试
2. 容错机制测试
3. 动态配置管理测试
4. 前端页面功能测试
5. 性能基准测试
"""

import json
import logging
import os
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

# 配置日志
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class TestUnifiedAuditAnalyzer(unittest.TestCase):
    """统一审计分析引擎测试"""

    def setUp(self):
        """测试前置条件"""
        from app.services.unified_audit_analyzer import (
            AnalysisConfig,
            AnalysisStrategy,
            UnifiedAuditAnalyzer,
        )

        # 创建测试配置
        self.config = AnalysisConfig(
            strategy=AnalysisStrategy.HYBRID,
            min_confidence=0.2,
            enable_deduplication=True,
            parallel_processing=False,  # 测试时关闭并行处理以便调试
        )

        self.analyzer = UnifiedAuditAnalyzer(self.config)

    def test_basic_analysis(self):
        """基础分析功能测试"""
        # 模拟解析数据
        test_data = {
            "documents": [
                {"text": "发现虚列支出100万元，严重违反财政纪律", "file_path": "test_doc1.docx"}
            ],
            "texts": [
                {"text": "资产闲置严重，固定资产利用率不足30%", "file_path": "test_text1.txt"}
            ],
        }

        issues = self.analyzer.analyze(test_data, "测试项目", "测试单位", "2023年")

        self.assertIsInstance(issues, list)
        logger.info(f"基础分析测试通过，发现 {len(issues)} 个问题")

        # 验证问题结构
        if issues:
            issue = issues[0]
            self.assertTrue(hasattr(issue, "issue_id"))
            self.assertTrue(hasattr(issue, "category"))
            self.assertTrue(hasattr(issue, "confidence"))

    def test_rule_matching(self):
        """规则匹配测试"""
        from app.services.unified_audit_analyzer import AuditRule, RuleMatcher

        # 创建测试规则
        test_rule = AuditRule(
            id="TEST001",
            category="测试类别",
            keywords=["测试关键词"],
            severity="重要",
            regulations=["测试法规"],
            suggestion="测试建议",
        )

        matcher = RuleMatcher([test_rule])
        matches = matcher.match_exact("包含测试关键词的文本")

        self.assertGreater(len(matches), 0)
        logger.info("规则匹配测试通过")

    def test_semantic_matching(self):
        """语义匹配测试"""
        from app.services.unified_audit_analyzer import SemanticMatcher

        matcher = SemanticMatcher()
        matcher.initialize()

        similarity = matcher.calculate_similarity("虚列支出", "虚假支出")
        self.assertGreater(similarity, 0.5)
        logger.info(f"语义匹配测试通过，相似度: {similarity:.3f}")


class TestFaultTolerance(unittest.TestCase):
    """容错机制测试"""

    def test_retry_mechanism(self):
        """重试机制测试"""
        from app.core.fault_tolerance import RetryConfig, retry_on_failure

        call_count = 0

        @retry_on_failure(RetryConfig(max_attempts=3, base_delay=0.1))
        def unreliable_function():
            nonlocal call_count
            call_count += 1
            if call_count < 2:  # 前两次失败
                raise Exception("模拟失败")
            return "success"

        result = unreliable_function()
        self.assertEqual(result, "success")
        self.assertEqual(call_count, 2)
        logger.info("重试机制测试通过")

    def test_circuit_breaker(self):
        """熔断器测试"""
        from app.core.fault_tolerance import CircuitBreakerConfig, circuit_breaker

        failure_count = 0

        @circuit_breaker(
            "test_service", CircuitBreakerConfig(failure_threshold=2, recovery_timeout=1)
        )
        def failing_function():
            nonlocal failure_count
            failure_count += 1
            raise Exception("模拟服务失败")

        # 前两次应该失败
        for i in range(2):
            with self.assertRaises(Exception):
                failing_function()

        # 第三次应该被熔断
        with self.assertRaises(Exception) as context:
            failing_function()

        self.assertIn("熔断器打开", str(context.exception))
        logger.info("熔断器测试通过")

    def test_timeout_decorator(self):
        """超时装饰器测试"""
        from app.core.fault_tolerance import timeout

        @timeout(seconds=0.1, fallback_value="timeout_result")
        def slow_function():
            time.sleep(0.2)
            return "should_not_return_this"

        result = slow_function()
        self.assertEqual(result, "timeout_result")
        logger.info("超时机制测试通过")


class TestDynamicConfig(unittest.TestCase):
    """动态配置测试"""

    def setUp(self):
        """创建临时配置文件"""
        self.temp_config = Path("test_config.yaml")
        test_config_data = {
            "model": {"name": "test-bert-model", "max_length": 256, "batch_size": 8},
            "analysis": {"min_confidence": 0.4, "enable_deduplication": False},
        }

        import yaml

        with open(self.temp_config, "w", encoding="utf-8") as f:
            yaml.dump(test_config_data, f)

    def tearDown(self):
        """清理临时文件"""
        if self.temp_config.exists():
            self.temp_config.unlink()

    def test_config_loading(self):
        """配置加载测试"""
        from app.core.dynamic_config import DEFAULT_CONFIG_SCHEMA, DynamicConfigManager

        config_manager = DynamicConfigManager(
            config_file=str(self.temp_config), config_schema=DEFAULT_CONFIG_SCHEMA
        )

        # 测试配置获取
        model_name = config_manager.get("model.name")
        self.assertEqual(model_name, "test-bert-model")

        # 测试默认值
        undefined_value = config_manager.get("undefined.key", "default_value")
        self.assertEqual(undefined_value, "default_value")

        logger.info("配置加载测试通过")

    def test_config_update(self):
        """配置更新测试"""
        from app.core.dynamic_config import DEFAULT_CONFIG_SCHEMA, DynamicConfigManager

        config_manager = DynamicConfigManager(
            config_file=str(self.temp_config), config_schema=DEFAULT_CONFIG_SCHEMA
        )

        # 测试配置更新
        success = config_manager.set("model.batch_size", 16)
        self.assertTrue(success)

        updated_value = config_manager.get("model.batch_size")
        self.assertEqual(updated_value, 16)

        logger.info("配置更新测试通过")


class TestPerformance(unittest.TestCase):
    """性能测试"""

    def setUp(self):
        """准备测试数据"""
        from app.services.unified_audit_analyzer import (
            AnalysisConfig,
            AnalysisStrategy,
            UnifiedAuditAnalyzer,
        )

        self.config = AnalysisConfig(
            strategy=AnalysisStrategy.HYBRID,
            min_confidence=0.1,  # 降低阈值以获得更多结果
            enable_deduplication=True,
            parallel_processing=False,
        )
        self.analyzer = UnifiedAuditAnalyzer(self.config)

    def test_analysis_performance(self):
        """分析性能测试"""
        # 创建大量测试数据
        large_dataset = {
            "documents": [
                {
                    "text": f"这是第{i}个文档，包含虚列支出、资产闲置等关键词",
                    "file_path": f"doc_{i}.txt",
                }
                for i in range(100)  # 100个文档
            ]
        }

        start_time = time.time()
        issues = self.analyzer.analyze(large_dataset, "性能测试项目", "测试单位", "2023年")
        end_time = time.time()

        processing_time = end_time - start_time
        docs_per_second = len(large_dataset["documents"]) / processing_time

        logger.info(f"性能测试结果:")
        logger.info(f"  处理文档数: {len(large_dataset['documents'])}")
        logger.info(f"  处理时间: {processing_time:.2f}秒")
        logger.info(f"  处理速度: {docs_per_second:.2f}文档/秒")
        logger.info(f"  发现问题数: {len(issues)}")

        # 性能基准要求（可根据实际需求调整）
        self.assertLess(processing_time, 30.0)  # 30秒内完成
        self.assertGreater(docs_per_second, 2.0)  # 每秒处理2个以上文档

        logger.info("性能测试通过")


class TestIntegration(unittest.TestCase):
    """集成测试"""

    def test_full_workflow(self):
        """完整工作流测试"""
        from app.services.document_parser import DocumentParser
        from app.services.unified_audit_analyzer import (
            AnalysisConfig,
            AnalysisStrategy,
            UnifiedAuditAnalyzer,
        )

        # 初始化组件
        config = AnalysisConfig(strategy=AnalysisStrategy.HYBRID, min_confidence=0.2)
        analyzer = UnifiedAuditAnalyzer(config)
        parser = DocumentParser()

        # 创建测试文件
        test_content = """
        审计发现报告
        
        1. 发现虚列支出500万元，严重违反财政纪律
        2. 资产闲置率达到40%，管理不善
        3. 超预算支出200万元，未经审批
        4. 合同管理不规范，存在先施工后招标现象
        
        建议：
        1. 追回违规资金
        2. 加强资产管理
        3. 严格预算管理
        4. 规范合同程序
        """

        test_file = Path("integration_test.txt")
        with open(test_file, "w", encoding="utf-8") as f:
            f.write(test_content)

        try:
            # 模拟解析过程
            parsed_data = {
                "documents": [{"text": test_content, "file_path": str(test_file)}],
                "texts": [],
            }

            # 执行分析
            issues = analyzer.analyze(parsed_data, "集成测试项目", "测试单位", "2023年")

            # 验证结果
            self.assertIsInstance(issues, list)
            self.assertGreater(len(issues), 0)

            # 检查问题类别多样性
            categories = {issue.category for issue in issues}
            self.assertGreater(len(categories), 1)

            logger.info(f"集成测试通过，发现 {len(issues)} 个问题，涉及 {len(categories)} 个类别")

        finally:
            # 清理测试文件
            if test_file.exists():
                test_file.unlink()


def run_comprehensive_tests():
    """运行综合测试"""
    logger.info("=" * 60)
    logger.info("开始审计系统优化功能综合测试")
    logger.info("=" * 60)

    # 创建测试套件
    test_suite = unittest.TestSuite()

    # 添加各个测试类
    test_suite.addTest(unittest.makeSuite(TestUnifiedAuditAnalyzer))
    test_suite.addTest(unittest.makeSuite(TestFaultTolerance))
    test_suite.addTest(unittest.makeSuite(TestDynamicConfig))
    test_suite.addTest(unittest.makeSuite(TestPerformance))
    test_suite.addTest(unittest.makeSuite(TestIntegration))

    # 运行测试
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(test_suite)

    # 输出测试总结
    logger.info("=" * 60)
    logger.info("测试总结:")
    logger.info(f"  运行测试数: {result.testsRun}")
    logger.info(f"  失败数: {len(result.failures)}")
    logger.info(f"  错误数: {len(result.errors)}")
    logger.info(
        f"  成功率: {(result.testsRun - len(result.failures) - len(result.errors)) / result.testsRun * 100:.1f}%"
    )
    logger.info("=" * 60)

    return result.wasSuccessful()


if __name__ == "__main__":
    # 运行测试
    success = run_comprehensive_tests()

    # 退出码
    sys.exit(0 if success else 1)
