"""
性能测试脚本

该测试脚本测试系统的性能指标：
1. 处理速度（分析时间）
2. 内存使用情况
3. CPU使用情况
4. 可扩展性
"""

import json
import os
import sys
import time
import unittest
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(PROJECT_ROOT)

import psutil

from app.ai.self_evolution import evolution_engine
from app.services.unified_audit_analyzer import unified_analyzer


class TestPerformance(unittest.TestCase):
    """测试系统性能"""

    def setUp(self):
        """设置测试环境"""
        # 准备测试数据
        self.test_project = "性能测试项目"
        self.test_target = "测试单位"
        self.test_period = "2023年度"

        # 准备不同大小的测试数据
        self.small_data = {"documents": [{"text": "发现虚列支出100万元"}]}

        self.medium_data = {
            "documents": [
                {"text": "发现虚列支出100万元，超预算支出50万元，资产闲置达1年以上"},
                {"text": "未招标采购，违规发放津补贴，公款旅游"},
            ]
        }

        # 生成大尺寸测试数据
        large_text = "发现虚列支出100万元 " * 100  # 重复100次
        self.large_data = {"documents": [{"text": large_text}]}

    def _measure_performance(self, data):
        """测量性能"""
        # 记录开始时间
        start_time = time.time()

        # 记录开始内存使用
        start_memory = psutil.Process().memory_info().rss / 1024 / 1024  # MB

        # 执行分析
        result = unified_analyzer.analyze(
            parsed_data=data,
            project_name=self.test_project,
            audit_target=self.test_target,
            audit_period=self.test_period,
        )

        # 记录结束时间
        end_time = time.time()

        # 记录结束内存使用
        end_memory = psutil.Process().memory_info().rss / 1024 / 1024  # MB

        # 计算性能指标
        processing_time = end_time - start_time
        memory_used = end_memory - start_memory

        return {
            "processing_time": processing_time,
            "memory_used": memory_used,
            "total_issues": len(result.get("issues", [])),
            "prioritized_issues": len(result.get("prioritized_issues", [])),
            "strategy": result.get("statistics", {}).get("strategy", "unknown"),
        }

    def test_small_data_performance(self):
        """测试小数据性能"""
        performance = self._measure_performance(self.small_data)

        # 验证处理时间
        self.assertLess(performance["processing_time"], 5.0, "小数据处理时间不应超过5秒")

        # 验证内存使用
        self.assertLess(performance["memory_used"], 100.0, "小数据内存使用不应超过100MB")

        print(f"小数据性能测试结果:")
        print(f"  处理时间: {performance['processing_time']:.4f}秒")
        print(f"  内存使用: {performance['memory_used']:.2f}MB")
        print(f"  发现问题数: {performance['total_issues']}")

    def test_medium_data_performance(self):
        """测试中等数据性能"""
        performance = self._measure_performance(self.medium_data)

        # 验证处理时间
        self.assertLess(performance["processing_time"], 10.0, "中等数据处理时间不应超过10秒")

        # 验证内存使用
        self.assertLess(performance["memory_used"], 200.0, "中等数据内存使用不应超过200MB")

        print(f"中等数据性能测试结果:")
        print(f"  处理时间: {performance['processing_time']:.4f}秒")
        print(f"  内存使用: {performance['memory_used']:.2f}MB")
        print(f"  发现问题数: {performance['total_issues']}")

    def test_large_data_performance(self):
        """测试大数据性能"""
        performance = self._measure_performance(self.large_data)

        # 验证处理时间
        self.assertLess(performance["processing_time"], 50.0, "大数据处理时间不应超过50秒")

        # 验证内存使用
        self.assertLess(performance["memory_used"], 300.0, "大数据内存使用不应超过300MB")

        print(f"大数据性能测试结果:")
        print(f"  处理时间: {performance['processing_time']:.4f}秒")
        print(f"  内存使用: {performance['memory_used']:.2f}MB")
        print(f"  发现问题数: {performance['total_issues']}")

    def test_scalability(self):
        """测试系统可扩展性"""
        # 测试多次执行的性能
        execution_times = []
        memory_usages = []

        for i in range(5):
            performance = self._measure_performance(self.medium_data)
            execution_times.append(performance["processing_time"])
            memory_usages.append(performance["memory_used"])

        # 计算平均值和标准差
        avg_time = sum(execution_times) / len(execution_times)
        avg_memory = sum(memory_usages) / len(memory_usages)

        # 验证性能稳定性
        max_time = max(execution_times)
        min_time = min(execution_times)
        time_variation = (max_time - min_time) / avg_time if avg_time > 0 else 0

        self.assertLess(time_variation, 0.5, "处理时间波动不应超过50%")

        print(f"可扩展性测试结果:")
        print(f"  平均处理时间: {avg_time:.4f}秒")
        print(f"  平均内存使用: {avg_memory:.2f}MB")
        print(f"  时间波动: {time_variation:.2f}%")

    def test_evolution_engine_performance(self):
        """测试进化引擎性能"""
        # 准备测试问题数据
        test_issues = [
            {
                "issue_id": "issue_1",
                "category": "财务违规",
                "description": "发现虚列支出问题",
                "severity": "重大",
                "confidence": 0.9,
                "evidence": ["虚列支出100万元"],
                "amount": 1000000,
            },
            {
                "issue_id": "issue_2",
                "category": "预算管理",
                "description": "超预算支出",
                "severity": "重要",
                "confidence": 0.8,
                "evidence": ["超预算支出50万元"],
                "amount": 500000,
            },
        ]

        # 测试优先级排序性能
        start_time = time.time()
        prioritized = evolution_engine.prioritize_issues(test_issues)
        priority_time = time.time() - start_time

        # 测试风险评估性能
        start_time = time.time()
        risk_assessment = evolution_engine.assess_risk(test_issues)
        risk_time = time.time() - start_time

        # 验证性能
        self.assertLess(priority_time, 1.0, "优先级排序时间不应超过1秒")
        self.assertLess(risk_time, 1.0, "风险评估时间不应超过1秒")

        print(f"进化引擎性能测试结果:")
        print(f"  优先级排序时间: {priority_time:.4f}秒")
        print(f"  风险评估时间: {risk_time:.4f}秒")

    def test_rule_update_performance(self):
        """测试规则更新性能"""
        # 准备测试数据
        test_issues = [
            {
                "issue_id": "issue_1",
                "category": "财务违规",
                "description": "发现虚列支出问题",
                "severity": "重大",
                "confidence": 0.9,
                "evidence": ["虚列支出100万元"],
                "amount": 1000000,
            }
        ]

        # 添加学习数据
        for i in range(3):
            evolution_engine.add_learning_data(
                audit_id=f"test_audit_{i}",
                project_name=self.test_project,
                audit_target=self.test_target,
                audit_period=self.test_period,
                issues=test_issues,
            )

        # 测试规则更新性能
        start_time = time.time()
        evolution_engine.update_rules()
        update_time = time.time() - start_time

        # 验证性能
        self.assertLess(update_time, 5.0, "规则更新时间不应超过5秒")

        print(f"规则更新性能测试结果:")
        print(f"  规则更新时间: {update_time:.4f}秒")

    def test_throughput(self):
        """测试系统吞吐量"""
        # 测试10次连续执行的总时间
        start_time = time.time()

        for i in range(10):
            self._measure_performance(self.small_data)

        total_time = time.time() - start_time
        avg_time_per_request = total_time / 10

        print(f"吞吐量测试结果:")
        print(f"  总执行时间: {total_time:.4f}秒")
        print(f"  平均每次请求时间: {avg_time_per_request:.4f}秒")
        print(f"  每秒处理请求数: {10 / total_time:.2f}")


if __name__ == "__main__":
    unittest.main()
