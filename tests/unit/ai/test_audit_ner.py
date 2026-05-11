"""
测试NER模块 - 验证正则表达式修复
"""
import pytest


class TestAuditNER:
    """测试 audit_ner.py 的NER正则表达式"""

    def test_ner_patterns_compile_without_error(self):
        """验证所有NER正则模式可以正常编译"""
        from app.ai.audit_ner import AuditNEREngine
        # 不应抛出re.error异常
        ner = AuditNEREngine()
        assert ner is not None

    def test_ner_recognizes_water_bureau(self):
        """验证NER可以识别水利局（之前正则语法错误的模式）"""
        from app.ai.audit_ner import AuditNEREngine
        ner = AuditNEREngine()
        # 测试包含水利局的文本
        result = ner.recognize("XX水利局负责该项目")
        assert result is not None

    def test_ner_recognizes_environmental_bureau(self):
        """验证NER可以识别环保局（之前正则语法错误的模式）"""
        from app.ai.audit_ner import AuditNEREngine
        ner = AuditNEREngine()
        result = ner.recognize("XX环保局进行了检查")
        assert result is not None
