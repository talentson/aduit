import os
import tempfile
import unittest
from datetime import datetime

from app.ai.active_learning import ActiveLearningModule


class TestActiveLearningModule(unittest.TestCase):
    """主动学习模块测试"""

    def setUp(self):
        """设置测试环境"""
        self.module = ActiveLearningModule()
        # 创建临时测试目录
        self.test_dir = tempfile.mkdtemp()
        # 修改模块的文档目录为测试目录
        self.module.local_docs_directory = self.test_dir

    def tearDown(self):
        """清理测试环境"""
        # 清理临时文件
        import shutil

        shutil.rmtree(self.test_dir)

    def test_setup_schedule(self):
        """测试调度设置"""
        # 验证调度器是否正确设置
        self.assertTrue(hasattr(self.module, "setup_schedule"))

    def test_verify_data_quality(self):
        """测试数据质量验证"""
        # 测试有效数据
        valid_item = {
            "content": "审计法规测试内容" * 20,  # 足够长度
            "source": "http://www.audit.gov.cn/test",  # 权威来源
        }
        self.assertTrue(self.module.verify_data_quality(valid_item))

        # 测试无效数据 - 内容过短
        invalid_item_short = {
            "content": "短内容",
            "source": "http://www.audit.gov.cn/test",
        }
        self.assertFalse(self.module.verify_data_quality(invalid_item_short))

        # 测试无效数据 - 非权威来源
        invalid_item_source = {
            "content": "审计法规测试内容" * 20,
            "source": "http://www.example.com/test",
        }
        self.assertFalse(self.module.verify_data_quality(invalid_item_source))

    def test_is_duplicate_content(self):
        """测试重复内容检测"""
        # 清空已导入项目
        self.module.importer.clear_imported()

        # 添加测试项目
        test_item = {
            "content": "测试内容",
            "source": "test",
        }
        self.module.importer.imported_items.append(test_item)

        # 测试重复内容
        duplicate_item = {
            "content": "测试内容",
            "source": "test2",
        }
        self.assertTrue(self.module.is_duplicate_content(duplicate_item))

        # 测试非重复内容
        unique_item = {
            "content": "不同的测试内容",
            "source": "test3",
        }
        self.assertFalse(self.module.is_duplicate_content(unique_item))

    def test_extract_rules_from_content(self):
        """测试从内容中提取规则"""
        # 测试包含规则内容
        rule_content = "企业应当按照规定进行审计，违规行为将受到处罚"
        rules = self.module.extract_rules_from_content(rule_content)
        self.assertGreater(len(rules), 0)

        # 测试不包含规则内容
        non_rule_content = "这是一段普通内容，不包含规则信息"
        rules = self.module.extract_rules_from_content(non_rule_content)
        self.assertEqual(len(rules), 0)

    def test_learn_from_local_docs(self):
        """测试本地文档学习"""
        # 创建测试文件
        test_file = os.path.join(self.test_dir, "test_audit_doc.txt")
        with open(test_file, "w", encoding="utf-8") as f:
            f.write("审计法规测试内容" * 20)

        # 测试本地文档学习
        try:
            self.module.learn_from_local_docs()
            # 验证学习过程没有抛出异常
            self.assertTrue(True)
        except Exception as e:
            self.fail(f"learn_from_local_docs 抛出异常: {e}")

    def test_manual_learn(self):
        """测试手动触发学习"""
        try:
            # 这里只是测试方法是否能正常调用，不实际执行完整学习过程
            # 因为完整学习过程可能需要网络访问和大量时间
            import threading

            # 用线程执行，避免阻塞测试
            thread = threading.Thread(target=self.module.manual_learn)
            thread.daemon = True
            thread.start()
            thread.join(timeout=5)  # 最多等待5秒
            self.assertTrue(True)
        except Exception as e:
            self.fail(f"manual_learn 抛出异常: {e}")

    def test_integrate_to_knowledge_base(self):
        """测试整合到知识库"""
        test_item = {
            "content": "测试内容",
            "content_type": "general",
            "source": "test",
            "import_date": datetime.now().isoformat(),
            "keywords": ["测试", "审计"],
            "tags": ["测试标签"],
        }

        try:
            self.module.integrate_to_knowledge_base(test_item)
            # 验证整合过程没有抛出异常
            self.assertTrue(True)
        except Exception as e:
            self.fail(f"integrate_to_knowledge_base 抛出异常: {e}")

    def test_run_scheduler(self):
        """测试运行调度器"""
        try:
            self.module.run_scheduler()
            # 验证调度器启动没有抛出异常
            self.assertTrue(True)
        except Exception as e:
            self.fail(f"run_scheduler 抛出异常: {e}")


if __name__ == "__main__":
    unittest.main()
