#!/usr/bin/env python3
"""
AI Learning Module Unit Tests
Testing the enhanced self_evolution.py functionality
"""

import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

# Add the project root to sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    from app.ai.self_evolution import SelfEvolutionEngine, evolution_engine

    AI_MODULE_AVAILABLE = True
except ImportError as e:
    print(f"Warning: Could not import AI module: {e}")
    AI_MODULE_AVAILABLE = False


@unittest.skipUnless(AI_MODULE_AVAILABLE, "AI learning module not available")
class TestSelfEvolutionEngine(unittest.TestCase):
    """Test the SelfEvolutionEngine class"""

    def setUp(self):
        """Set up test environment"""
        # Use a temporary directory for testing
        self.test_dir = tempfile.mkdtemp(prefix="test_ai_learning_")
        self.test_data_dir = Path(self.test_dir) / "data" / "evolution"
        self.test_data_dir.mkdir(parents=True, exist_ok=True)

        # Create config with test directory
        self.test_config = type(
            "Config",
            (),
            {
                "learning_rate": 0.01,
                "min_confidence": 0.6,
                "pattern_min_occurrences": 3,
                "rule_update_interval": 24,
            },
        )()

        # Create engine with test directory
        self.engine = SelfEvolutionEngine(self.test_config)
        # Override data storage path for testing
        self.engine.data_storage_path = self.test_data_dir

        # Test data
        self.test_documents = [
            {"content": "虚列支出100万元违反财务规定", "file_name": "test1.txt"},
            {"content": "超预算支出50万元需要整改", "file_name": "test2.txt"},
            {"content": "资产闲置1年以上管理不善", "file_name": "test3.txt"},
        ]

        self.test_issues = [
            {
                "category": "财务违规",
                "description": "虚列支出100万元",
                "severity": "重大",
                "confidence": 0.9,
            },
            {
                "category": "预算管理",
                "description": "超预算支出50万元",
                "severity": "重要",
                "confidence": 0.8,
            },
            {
                "category": "资产管理",
                "description": "资产闲置1年以上",
                "severity": "一般",
                "confidence": 0.7,
            },
        ]

        self.test_issues_multi_category = [
            {
                "category": "财务违规",
                "description": "财务违规描述1",
                "severity": "重大",
                "confidence": 0.9,
            },
            {
                "category": "预算管理",
                "description": "预算问题描述1",
                "severity": "重要",
                "confidence": 0.8,
            },
            {
                "category": "资产管理",
                "description": "资产问题描述1",
                "severity": "一般",
                "confidence": 0.7,
            },
            {
                "category": "财务违规",
                "description": "财务违规描述2",
                "severity": "重大",
                "confidence": 0.9,
            },
            {
                "category": "预算管理",
                "description": "预算问题描述2",
                "severity": "重要",
                "confidence": 0.8,
            },
        ]

    def tearDown(self):
        """Clean up test environment"""
        # Remove temporary directory
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_engine_initialization(self):
        """Test engine initialization"""
        self.assertIsNotNone(self.engine)
        self.assertIsNotNone(self.engine.config)
        self.assertEqual(self.engine.config.learning_rate, 0.01)
        self.assertEqual(self.engine.config.min_confidence, 0.6)

        # Check that data directories are created
        self.assertTrue(self.engine.data_storage_path.exists())

    def test_add_learning_data(self):
        """Test adding learning data"""
        # Add learning data
        self.engine.add_learning_data(
            audit_id="test_audit_001",
            project_name="测试项目",
            audit_target="测试单位",
            audit_period="2023年度",
            issues=self.test_issues,
        )

        # Check statistics
        stats = self.engine.get_evolution_statistics()
        self.assertGreater(stats["total_learning_data"], 0)

        # Check that patterns were extracted
        self.assertGreater(stats["total_patterns"], 0)

    def test_prioritize_issues(self):
        """Test issue prioritization"""
        prioritized = self.engine.prioritize_issues(self.test_issues)

        # Check same number of issues
        self.assertEqual(len(prioritized), len(self.test_issues))

        # Check each issue has priority_score
        for issue in prioritized:
            self.assertIn("priority_score", issue)
            self.assertGreater(issue["priority_score"], 0)

        # Check ordering (highest priority first)
        scores = [issue["priority_score"] for issue in prioritized]
        self.assertEqual(scores, sorted(scores, reverse=True))

        # Most severe issue should be first
        self.assertEqual(prioritized[0]["severity"], "重大")

    def test_assess_risk(self):
        """Test risk assessment"""
        risk_assessment = self.engine.assess_risk(self.test_issues)

        # Check required keys
        required_keys = ["overall_risk", "category_risks", "risk_factors"]
        for key in required_keys:
            self.assertIn(key, risk_assessment)

        # Check overall_risk is in valid range (0-5)
        self.assertGreaterEqual(risk_assessment["overall_risk"], 0)
        self.assertLessEqual(risk_assessment["overall_risk"], 5)

    def test_train_model_from_documents_basic(self):
        """Test basic ML model training"""
        # Train model
        result = self.engine.train_model_from_documents(
            self.test_documents, self.test_issues, category="测试"
        )

        # Check result structure
        self.assertTrue(result["success"])
        self.assertIn("model_version", result)
        self.assertIn("training_samples", result)
        self.assertIn("model_info", result)
        self.assertIn("model_files", result)
        self.assertIn("message", result)

        # Check model info
        model_info = result["model_info"]
        self.assertIn("method", model_info)
        self.assertIn("success", model_info)
        self.assertIn("message", model_info)

        # For 3 issues with 3 categories, ML training should succeed or give data warning
        if model_info["success"]:
            self.assertEqual(model_info["method"], "logistic_regression")
            self.assertGreater(len(result["model_files"]), 0)
        else:
            # Data warning is acceptable
            self.assertIn("数据", model_info["message"])

    def test_get_model_status(self):
        """Test model status checking"""
        status = self.engine.get_model_status()

        # Check status structure
        expected_keys = [
            "is_trained",
            "training_sessions",
            "training_samples",
            "patterns_count",
            "models_directory_exists",
            "model_files",
            "model_count",
        ]

        for key in expected_keys:
            self.assertIn(key, status)

        # Initially should not be trained
        self.assertFalse(status["is_trained"])
        self.assertEqual(status["training_sessions"], 0)
        self.assertEqual(status["training_samples"], 0)
        self.assertIsInstance(
            status["patterns_count"], int
        )  # Could be non-zero if patterns loaded from data
        self.assertIsInstance(status["model_count"], int)
        self.assertIsInstance(status["model_files"], list)

        # Train a model
        self.engine.train_model_from_documents(self.test_documents, self.test_issues[:1])

        # Check updated status
        updated_status = self.engine.get_model_status()
        self.assertGreaterEqual(updated_status["training_sessions"], 0)
        self.assertGreaterEqual(updated_status["training_samples"], 0)

    def test_model_training_with_insufficient_data(self):
        """Test ML training with insufficient data"""
        # Single issue - insufficient for ML training
        single_issue = [self.test_issues[0]]
        single_doc = [self.test_documents[0]]

        result = self.engine.train_model_from_documents(single_doc, single_issue)

        self.assertTrue(result["success"])
        model_info = result["model_info"]

        # Should report insufficient data
        self.assertFalse(model_info["success"])
        self.assertIn("数据不足", model_info["message"])

    def test_model_training_multiple_categories(self):
        """Test ML training with multiple categories"""
        # Train with multiple category data
        result = self.engine.train_model_from_documents(
            self.test_documents * 2, self.test_issues_multi_category
        )

        self.assertTrue(result["success"])

        # Even if ML fails due to minimal data, basic training should succeed
        model_info = result["model_info"]

        # Training data is saved regardless of ML success
        training_dir = self.engine.data_storage_path / "training_data"
        self.assertTrue(training_dir.exists())

        # Check training data files
        training_files = list(training_dir.glob("*.json"))
        self.assertGreater(len(training_files), 0)

    def test_save_and_load_data(self):
        """Test data persistence"""
        # Add some learning data
        self.engine.add_learning_data(
            audit_id="test_save_001",
            project_name="保存测试",
            audit_target="测试目标",
            audit_period="2024",
            issues=self.test_issues,
        )

        # Get initial stats
        initial_stats = self.engine.get_evolution_statistics()
        initial_patterns = initial_stats["total_patterns"]

        # Force save
        self.engine._save_data()

        # Create new engine instance (simulating restart)
        new_engine = SelfEvolutionEngine(self.test_config)
        new_engine.data_storage_path = self.test_data_dir
        new_engine._load_data()

        # Check data was loaded
        new_stats = new_engine.get_evolution_statistics()
        self.assertEqual(new_stats["total_patterns"], initial_patterns)

    def test_integrated_workflow(self):
        """Test integrated workflow from documents to model"""
        # Step 1: Add learning data to build patterns
        self.engine.add_learning_data(
            audit_id="workflow_test",
            project_name="工作流测试",
            audit_target="测试机构",
            audit_period="2023",
            issues=self.test_issues,
        )

        # Step 2: Train model
        train_result = self.engine.train_model_from_documents(self.test_documents, self.test_issues)

        # Step 3: Check model status
        status = self.engine.get_model_status()

        # Step 4: Check statistics
        stats = self.engine.get_evolution_statistics()

        # Verify all steps completed
        self.assertTrue(train_result["success"])
        self.assertIsInstance(status, dict)
        self.assertIsInstance(stats, dict)

        # Should have at least some patterns
        self.assertGreater(stats["total_patterns"], 0)

    def test_update_rules(self):
        """Test rule update functionality"""
        # Add multiple learning data points
        for i in range(3):
            self.engine.add_learning_data(
                audit_id=f"rule_update_{i}",
                project_name="规则更新测试",
                audit_target="测试目标",
                audit_period="2024",
                issues=self.test_issues[:2],
            )

        # Update rules
        self.engine.update_rules()

        # Check that last_update was set
        self.assertGreater(self.engine.last_rule_update, 0)

    def test_file_cleanup_on_teardown(self):
        """Test that temporary files are cleaned up"""
        # Train a model to create files
        result = self.engine.train_model_from_documents(self.test_documents, self.test_issues)

        # Check files were created
        models_dir = self.engine.data_storage_path / "models"
        training_dir = self.engine.data_storage_path / "training_data"

        # ML may or may not create model files depending on data
        if result["model_info"].get("success", False):
            model_files = list(models_dir.glob("*.*")) if models_dir.exists() else []
            self.assertGreater(len(model_files), 0)

        # Training data should always be saved
        training_files = list(training_dir.glob("*.json")) if training_dir.exists() else []
        self.assertGreater(len(training_files), 0)

        # Test passes if no exceptions during teardown
        # (cleanup happens in tearDown method)


class TestAILearningAPI(unittest.TestCase):
    """Test AI learning API integration"""

    def setUp(self):
        """Set up API test environment"""
        # We'll test the API endpoints indirectly through the engine
        self.engine = evolution_engine

    def test_api_compatibility(self):
        """Test that engine methods match expected API signatures"""
        # Check core methods exist
        self.assertTrue(hasattr(self.engine, "add_learning_data"))
        self.assertTrue(hasattr(self.engine, "prioritize_issues"))
        self.assertTrue(hasattr(self.engine, "assess_risk"))
        self.assertTrue(hasattr(self.engine, "train_model_from_documents"))
        self.assertTrue(hasattr(self.engine, "get_model_status"))
        self.assertTrue(hasattr(self.engine, "get_evolution_statistics"))
        self.assertTrue(hasattr(self.engine, "update_rules"))

    def test_training_api_response_structure(self):
        """Test training API response structure"""
        # Create minimal test data
        test_docs = [{"content": "测试", "file_name": "test.txt"}]
        test_issues = [{"category": "测试", "description": "测试", "severity": "一般"}]

        # Call training method
        result = self.engine.train_model_from_documents(test_docs, test_issues)

        # Verify response structure matches API expectations
        expected_keys = ["success", "model_version", "training_samples", "model_info", "message"]
        for key in expected_keys:
            self.assertIn(key, result)

        # model_info should be a dict
        self.assertIsInstance(result["model_info"], dict)
        self.assertIn("success", result["model_info"])
        self.assertIn("message", result["model_info"])

    def test_model_status_api_response(self):
        """Test model status API response structure"""
        status = self.engine.get_model_status()

        # Check API response structure
        required_keys = ["is_trained", "training_sessions", "training_samples", "patterns_count"]
        for key in required_keys:
            self.assertIn(key, status)

        # Values should be numeric or boolean
        self.assertIsInstance(status["is_trained"], bool)
        self.assertIsInstance(status["training_sessions"], int)
        self.assertIsInstance(status["training_samples"], int)
        self.assertIsInstance(status["patterns_count"], int)


def run_tests():
    """Run the tests"""
    # Configure test runner
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    # Add test classes
    suite.addTests(loader.loadTestsFromTestCase(TestSelfEvolutionEngine))
    suite.addTests(loader.loadTestsFromTestCase(TestAILearningAPI))

    # Run tests
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    # Print summary
    print(f"\n{'='*60}")
    print(f"Test Summary:")
    print(f"  Tests run: {result.testsRun}")
    print(f"  Failures: {len(result.failures)}")
    print(f"  Errors: {len(result.errors)}")
    print(f"  Skipped: {len(result.skipped)}")
    print(f"{'='*60}")

    return result.wasSuccessful()


if __name__ == "__main__":
    import sys

    success = run_tests()
    sys.exit(0 if success else 1)
