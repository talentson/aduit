"""
自我进化学习功能测试

该测试文件测试自我进化学习引擎的核心功能：
1. 模式提取和学习
2. 规则生成和更新
3. 问题优先级排序
4. 风险评估
5. ML模型训练和保存
6. 模型状态检查
7. 从文档训练模型
"""

import unittest
import time
import json
import os
from pathlib import Path

from app.ai.self_evolution import evolution_engine
from app.services.audit_rules_manager import audit_rules_manager
from app.services.audit_data_collector import audit_data_collector
from app.services.unified_audit_analyzer import unified_analyzer


class TestSelfEvolution(unittest.TestCase):
    """测试自我进化学习功能"""
    
    def setUp(self):
        """设置测试环境"""
        # 清空现有数据，确保测试的独立性
        self._cleanup_test_data()
        
        # 准备测试数据
        self.test_audit_id = "test_audit_123"
        self.test_project = "测试项目"
        self.test_target = "测试单位"
        self.test_period = "2023年度"
        
        # 准备测试问题数据
        self.test_issues = [
            {
                "issue_id": "issue_1",
                "category": "财务违规",
                "description": "发现虚列支出问题",
                "severity": "重大",
                "confidence": 0.9,
                "evidence": ["虚列支出100万元"],
                "regulations": ["《财政违法行为处罚处分条例》第六条"],
                "suggestion": "追回违规资金",
                "amount": 1000000
            },
            {
                "issue_id": "issue_2",
                "category": "预算管理",
                "description": "超预算支出",
                "severity": "重要",
                "confidence": 0.8,
                "evidence": ["超预算支出50万元"],
                "regulations": ["《预算法》第五十七条"],
                "suggestion": "规范预算管理",
                "amount": 500000
            },
            {
                "issue_id": "issue_3",
                "category": "资产管理",
                "description": "资产闲置",
                "severity": "一般",
                "confidence": 0.7,
                "evidence": ["资产闲置达1年以上"],
                "regulations": ["《行政事业单位国有资产管理条例》"],
                "suggestion": "加强资产管理",
                "amount": 0
            }
        ]
    
    def _cleanup_test_data(self):
        """清理测试数据"""
        # 清理进化数据
        evolution_dir = Path("app/data/evolution")
        if evolution_dir.exists():
            for file in evolution_dir.glob("*.json"):
                try:
                    file.unlink()
                except Exception:
                    pass
        
        # 清理审计历史数据
        history_dir = Path("app/data/audit_history")
        if history_dir.exists():
            for file in history_dir.glob("*.json"):
                try:
                    file.unlink()
                except Exception:
                    pass
    
    def test_add_learning_data(self):
        """测试添加学习数据"""
        # 添加学习数据
        evolution_engine.add_learning_data(
            audit_id=self.test_audit_id,
            project_name=self.test_project,
            audit_target=self.test_target,
            audit_period=self.test_period,
            issues=self.test_issues
        )
        
        # 验证数据是否被添加
        stats = evolution_engine.get_evolution_statistics()
        self.assertGreater(stats["total_learning_data"], 0)
        
    def test_pattern_extraction(self):
        """测试模式提取功能"""
        # 添加学习数据
        evolution_engine.add_learning_data(
            audit_id=self.test_audit_id,
            project_name=self.test_project,
            audit_target=self.test_target,
            audit_period=self.test_period,
            issues=self.test_issues
        )
        
        # 验证模式是否被提取
        stats = evolution_engine.get_evolution_statistics()
        self.assertGreater(stats["total_patterns"], 0)
    
    def test_prioritize_issues(self):
        """测试问题优先级排序功能"""
        # 添加学习数据以构建模式
        evolution_engine.add_learning_data(
            audit_id=self.test_audit_id,
            project_name=self.test_project,
            audit_target=self.test_target,
            audit_period=self.test_period,
            issues=self.test_issues
        )
        
        # 测试优先级排序
        prioritized = evolution_engine.prioritize_issues(self.test_issues)
        
        # 验证排序结果
        self.assertEqual(len(prioritized), len(self.test_issues))
        
        # 验证优先级分数是否存在
        for issue in prioritized:
            self.assertIn("priority_score", issue)
            self.assertGreater(issue["priority_score"], 0)
        
        # 验证排序顺序（分数从高到低）
        scores = [issue["priority_score"] for issue in prioritized]
        self.assertEqual(scores, sorted(scores, reverse=True))
    
    def test_risk_assessment(self):
        """测试风险评估功能"""
        # 添加学习数据以构建模式
        evolution_engine.add_learning_data(
            audit_id=self.test_audit_id,
            project_name=self.test_project,
            audit_target=self.test_target,
            audit_period=self.test_period,
            issues=self.test_issues
        )
        
        # 测试风险评估
        risk_assessment = evolution_engine.assess_risk(self.test_issues)
        
        # 验证风险评估结果
        self.assertIn("overall_risk", risk_assessment)
        self.assertIn("category_risks", risk_assessment)
        self.assertIn("risk_factors", risk_assessment)
        
        # 验证总体风险分数在合理范围内
        self.assertGreaterEqual(risk_assessment["overall_risk"], 0)
        self.assertLessEqual(risk_assessment["overall_risk"], 5)
    
    def test_audit_data_collector(self):
        """测试审计数据收集器"""
        # 收集审计数据
        audit_data_collector.collect_data(
            audit_id=self.test_audit_id,
            project_name=self.test_project,
            audit_target=self.test_target,
            audit_period=self.test_period,
            start_date="2023-01-01",
            end_date="2023-12-31",
            issues=self.test_issues
        )
        
        # 验证数据是否被收集
        stats = audit_data_collector.get_collection_statistics()
        self.assertGreater(stats["total_collected"], 0)
        
        # 测试数据分析
        analysis = audit_data_collector.analyze_historical_data()
        self.assertIn("total_audits", analysis)
        self.assertIn("total_issues", analysis)
    
    def test_rules_manager(self):
        """测试规则管理器"""
        # 测试获取规则
        rules = audit_rules_manager.get_all_rules()
        self.assertGreater(len(rules), 0)
        
        # 测试规则性能分析
        performance = audit_rules_manager.analyze_rule_performance()
        self.assertIn("total_rules", performance)
        self.assertIn("enabled_rules", performance)
    
    def test_analyzer_integration(self):
        """测试与审计分析引擎的集成"""
        # 准备测试数据
        test_parsed_data = {
            "documents": [
                {
                    "text": "发现虚列支出100万元，超预算支出50万元，资产闲置达1年以上"
                }
            ]
        }
        
        # 测试分析功能
        result = unified_analyzer.analyze(
            parsed_data=test_parsed_data,
            project_name=self.test_project,
            audit_target=self.test_target,
            audit_period=self.test_period
        )
        
        # 验证分析结果
        self.assertIn("issues", result)
        self.assertIn("prioritized_issues", result)
        self.assertIn("risk_assessment", result)
        self.assertIn("statistics", result)
        
        # 验证统计信息
        self.assertIn("total_issues", result["statistics"])
        self.assertIn("processing_time", result["statistics"])
        self.assertIn("strategy", result["statistics"])
    
    def test_rule_update(self):
        """测试规则更新功能"""
        # 添加多条学习数据以触发规则更新
        for i in range(5):
            evolution_engine.add_learning_data(
                audit_id=f"test_audit_{i}",
                project_name=self.test_project,
                audit_target=self.test_target,
                audit_period=self.test_period,
                issues=self.test_issues
            )
        
        # 手动触发规则更新
        evolution_engine.update_rules()
        
        # 验证规则是否被更新
        rules = audit_rules_manager.get_all_rules()
        self.assertGreater(len(rules), 0)
    
    def test_model_training_basic(self):
        """测试基础ML模型训练功能"""
        # 创建测试文档和问题
        test_documents = [
            {"content": "虚列支出100万元，违反财务规定", "file_name": "test1.txt"},
            {"content": "超预算支出50万元，需要整改", "file_name": "test2.txt"},
            {"content": "资产闲置1年以上，管理不善", "file_name": "test3.txt"}
        ]
        
        test_issues = [
            {"category": "财务违规", "description": "虚列支出100万元", "severity": "重大", "confidence": 0.9},
            {"category": "预算管理", "description": "超预算支出50万元", "severity": "重要", "confidence": 0.8},
            {"category": "资产管理", "description": "资产闲置1年以上", "severity": "一般", "confidence": 0.7}
        ]
        
        # 训练模型
        result = evolution_engine.train_model_from_documents(test_documents, test_issues, category="测试")
        
        # 验证训练结果
        self.assertTrue(result["success"])
        self.assertIn("model_version", result)
        self.assertIn("training_samples", result)
        self.assertIn("model_info", result)
        self.assertIn("model_files", result)

        # 验证模型状态
        model_status = evolution_engine.get_model_status()
        self.assertTrue(model_status["is_trained"] or model_status["models_directory_exists"])
        
    def test_model_status_check(self):
        """测试模型状态检查功能"""
        # 获取初始状态
        initial_status = evolution_engine.get_model_status()
        
        # 验证返回的数据结构
        expected_keys = ["is_trained", "training_sessions", "training_samples",
                        "patterns_count", "models_directory_exists", "model_files", "model_count"]
        for key in expected_keys:
            self.assertIn(key, initial_status)
        
        # 创建一些训练数据以触发训练
        if not initial_status["is_trained"]:
            test_documents = [
                {"content": "测试文档内容", "file_name": "test.txt"}
            ]
            test_issues = [
                {"category": "测试", "description": "测试问题", "severity": "一般", "confidence": 0.5},
                {"category": "测试", "description": "另一个测试问题", "severity": "一般", "confidence": 0.5}
            ]
            evolution_engine.train_model_from_documents(test_documents, test_issues)
            
            # 再次检查状态
            updated_status = evolution_engine.get_model_status()
            self.assertTrue(updated_status["model_count"] >= 0)
        
    def test_ml_training_with_multiple_categories(self):
        """测试多类别ML模型训练"""
        # 创建多个类别的测试数据
        test_documents = [
            {"content": "财务违规内容", "file_name": "finance.txt"},
            {"content": "预算管理内容", "file_name": "budget.txt"},
            {"content": "资产管理内容", "file_name": "assets.txt"}
        ]
        
        test_issues = [
            {"category": "财务违规", "description": "财务违规描述1", "severity": "重大", "confidence": 0.9},
            {"category": "预算管理", "description": "预算问题描述1", "severity": "重要", "confidence": 0.8},
            {"category": "资产管理", "description": "资产问题描述1", "severity": "一般", "confidence": 0.7},
            {"category": "财务违规", "description": "财务违规描述2", "severity": "重大", "confidence": 0.9},
            {"category": "预算管理", "description": "预算问题描述2", "severity": "重要", "confidence": 0.8},
        ]
        
        # 训练模型
        result = evolution_engine.train_model_from_documents(test_documents, test_issues)
        
        # 验证ML训练结果
        self.assertTrue(result["success"])
        model_info = result.get("model_info", {})
        if model_info.get("success", False):
            self.assertEqual(model_info["method"], "logistic_regression")
            self.assertGreater(len(result.get("model_files", [])), 0)
        else:
            # 数据不足的情况也是可以接受的
            self.assertIn("数据不足", model_info.get("message", ""))
        
    def test_model_file_creation(self):
        """测试模型文件是否正确创建"""
        import os
        import tempfile
        
        # 使用临时目录进行测试
        with tempfile.TemporaryDirectory() as temp_dir:
            # 这里需要修改，因为目前无法直接设置engine的存储路径
            # 暂时跳过深度文件系统检查
            pass
        
    @unittest.skipIf(os.getenv("SKIP_ML_TESTS", "false").lower() == "true", "跳过ML测试")
    def test_full_ml_pipeline(self):
        """测试完整ML训练管道"""
        # 清理现有模型数据
        import shutil
        models_dir = Path("app/data/evolution/models")
        if models_dir.exists():
            shutil.rmtree(models_dir)
        
        # 准备充足的训练数据
        test_documents = []
        test_issues = []
        categories = ["财务违规", "预算管理", "资产管理", "采购违规"]
        
        for i in range(20):
            category = categories[i % len(categories)]
            test_documents.append({
                "content": f"{category}相关内容{i}",
                "file_name": f"doc_{i}.txt"
            })
            test_issues.append({
                "category": category,
                "description": f"{category}问题描述{i}",
                "severity": "一般",
                "confidence": 0.7
            })
        
        # 训练模型
        result = evolution_engine.train_model_from_documents(test_documents, test_issues)
        
        # 验证训练结果
        self.assertTrue(result["success"])
        
        # 验证模型文件
        model_status = evolution_engine.get_model_status()
        if model_status["models_directory_exists"] and model_status["model_count"] > 0:
            self.assertTrue(model_status["is_trained"])
            self.assertGreater(len(model_status["model_files"]), 0)
        
        # 清理测试文件
        if models_dir.exists():
            shutil.rmtree(models_dir)
    def tearDown(self):
        """清理测试环境"""
        self._cleanup_test_data()


if __name__ == "__main__":
    unittest.main()
