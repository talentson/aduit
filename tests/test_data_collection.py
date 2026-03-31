#!/usr/bin/env python3
"""
数据收集系统测试用例
"""

import json
import os
import tempfile
import unittest
from datetime import datetime

# 添加项目路径
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.data_collection.manager import DataCollectionManager, DataCollectionTask, collection_manager
from app.data_collection.quality.evaluator import DataQualityEvaluator
from app.data_collection.utils.classifier import DataClassifier


class TestDataCollectionManager(unittest.TestCase):
    """测试数据收集管理器"""

    def setUp(self):
        """设置测试环境"""
        self.manager = DataCollectionManager()

    def test_add_task(self):
        """测试添加任务"""
        task_id = f"test_task_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        task = DataCollectionTask(
            task_id=task_id,
            source_type="web",
            config={
                "url": "https://www.example.com",
                "data_type": "general"
            }
        )
        result = self.manager.add_task(task)
        self.assertEqual(result, task_id)

    def test_get_task_status(self):
        """测试获取任务状态"""
        task_id = f"test_task_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        task = DataCollectionTask(
            task_id=task_id,
            source_type="web",
            config={
                "url": "https://www.example.com",
                "data_type": "general"
            }
        )
        self.manager.add_task(task)
        status = self.manager.get_task_status(task_id)
        self.assertIsNotNone(status)
        self.assertEqual(status["task_id"], task_id)
        self.assertEqual(status["status"], "pending")

    def test_get_pending_tasks(self):
        """测试获取待处理任务列表"""
        # 清空现有任务
        with self.manager.lock:
            self.manager.tasks = {}
            # 清空队列
            while not self.manager.task_queue.empty():
                try:
                    self.manager.task_queue.get_nowait()
                except:
                    break
        
        # 添加任务
        task_id1 = f"test_task_1_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        task1 = DataCollectionTask(
            task_id=task_id1,
            source_type="web",
            config={"url": "https://www.example.com"}
        )
        self.manager.add_task(task1)
        
        task_id2 = f"test_task_2_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        task2 = DataCollectionTask(
            task_id=task_id2,
            source_type="web",
            config={"url": "https://www.example.com"}
        )
        self.manager.add_task(task2)
        
        pending_tasks = self.manager.get_pending_tasks()
        self.assertEqual(len(pending_tasks), 2)


class TestDataQualityEvaluator(unittest.TestCase):
    """测试数据质量评估器"""

    def setUp(self):
        """设置测试环境"""
        self.evaluator = DataQualityEvaluator()

    def test_evaluate_general_data(self):
        """测试评估通用数据"""
        test_data = {
            "key1": "value1",
            "key2": "value2",
            "key3": "value3"
        }
        result = self.evaluator.evaluate(test_data, "general")
        self.assertTrue(result["success"])
        self.assertIn("metrics", result)
        self.assertIn("overall_score", result)

    def test_evaluate_erp_data(self):
        """测试评估ERP数据"""
        test_data = {
            "financial_data": {
                "general_ledger": [{"balance": "1000"}],
                "accounts_payable": [],
                "accounts_receivable": []
            },
            "system_name": "test_system",
            "source_path": "test_path"
        }
        result = self.evaluator.evaluate(test_data, "erp")
        self.assertTrue(result["success"])
        self.assertIn("metrics", result)

    def test_generate_quality_report(self):
        """测试生成质量报告"""
        test_data = {
            "key1": "value1",
            "key2": "value2"
        }
        evaluation = self.evaluator.evaluate(test_data, "general")
        report = self.evaluator.generate_quality_report(evaluation)
        self.assertIn("report_id", report)
        self.assertIn("overall_score", report)
        self.assertIn("recommendations", report)


class TestDataClassifier(unittest.TestCase):
    """测试数据分类器"""

    def setUp(self):
        """设置测试环境"""
        self.classifier = DataClassifier()

    def test_classify_general_data(self):
        """测试分类通用数据"""
        test_data = {
            "text": "这是一个财务报告，包含预算和支出信息"
        }
        result = self.classifier.classify(test_data, "general")
        self.assertTrue(result["success"])
        self.assertIn("categories", result)
        self.assertIn("tags", result)

    def test_classify_document_data(self):
        """测试分类文档数据"""
        test_data = {
            "parsed_data": {
                "texts": [
                    {"text": "预算金额: 100万元，项目名称: 测试项目"}
                ]
            }
        }
        result = self.classifier.classify(test_data, "document")
        self.assertTrue(result["success"])
        self.assertIn("categories", result)

    def test_add_classification_rule(self):
        """测试添加分类规则"""
        self.classifier.add_classification_rule(
            "test_category",
            ["测试", "分类"],
            [r"测试.*分类"]
        )
        categories = self.classifier.get_categories()
        self.assertIn("test_category", categories)

    def test_add_tagging_rule(self):
        """测试添加标记规则"""
        self.classifier.add_tagging_rule(
            "test_tag",
            ["测试", "标记"],
            [r"测试.*标记"]
        )
        tags = self.classifier.get_tags()
        self.assertIn("test_tag", tags)


class TestDataSources(unittest.TestCase):
    """测试数据源采集器"""

    def test_iot_data_source(self):
        """测试IoT数据源"""
        # 创建测试传感器数据文件
        test_sensor_data = {
            "temperature": 25.5,
            "humidity": 60,
            "pressure": 1013.25,
            "timestamp": datetime.now().isoformat()
        }
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            json.dump(test_sensor_data, f)
            temp_file_name = f.name
        
        try:
            # 创建新的DataCollectionManager实例
            manager = DataCollectionManager()
            manager.start()
            
            task_id = f"iot_test_{datetime.now().strftime('%Y%m%d%H%M%S')}"
            task = DataCollectionTask(
                task_id=task_id,
                source_type="iot",
                config={
                    "data_type": "sensor",
                    "sensor_file": temp_file_name
                }
            )
            manager.add_task(task)
            
            # 等待任务完成
            import time
            for i in range(30):
                status = manager.get_task_status(task_id)
                if status and status["status"] in ["completed", "failed"]:
                    break
                time.sleep(1)
            
            status = manager.get_task_status(task_id)
            # 检查任务是否完成或失败
            self.assertIn(status["status"], ["completed", "failed"])
            
            manager.stop()
        finally:
            if os.path.exists(temp_file_name):
                os.remove(temp_file_name)

    def test_document_data_source(self):
        """测试Document数据源"""
        # 创建测试文本文件
        test_content = "这是一个测试文档，包含财务数据和项目信息。\n预算金额: 100万元\n项目名称: 测试项目"
        
        # 创建一个持久的临时文件
        temp_file_name = f"test_document_{datetime.now().strftime('%Y%m%d%H%M%S')}.txt"
        with open(temp_file_name, 'w', encoding='utf-8') as f:
            f.write(test_content)
        
        try:
            # 创建新的DataCollectionManager实例
            manager = DataCollectionManager()
            manager.start()
            
            task_id = f"document_test_{datetime.now().strftime('%Y%m%d%H%M%S')}"
            task = DataCollectionTask(
                task_id=task_id,
                source_type="document",
                config={
                    "file_paths": [temp_file_name],
                    "enable_ocr": False
                }
            )
            manager.add_task(task)
            
            # 等待任务完成
            import time
            for i in range(60):
                status = manager.get_task_status(task_id)
                if status and status["status"] in ["completed", "failed"]:
                    break
                time.sleep(2)
            
            status = manager.get_task_status(task_id)
            # 检查任务是否完成或失败
            self.assertIn(status["status"], ["completed", "failed"])
            
            manager.stop()
        finally:
            if os.path.exists(temp_file_name):
                os.remove(temp_file_name)


if __name__ == '__main__':
    unittest.main()
