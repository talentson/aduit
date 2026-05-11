from app.engine.quality.quality_gate import QualityGate


class TestQualityGate:
    def setup_method(self):
        self.gate = QualityGate()

    def test_pass_healthy_item(self):
        result = self.gate.check_import({
            "title": "预算管理审计", "content": "关于预算管理的详细审计知识内容和方法指南文件"
        })
        assert result["status"] == QualityGate.PASS

    def test_reject_empty_title(self):
        result = self.gate.check_import({"title": "", "content": "some content"})
        assert result["status"] == QualityGate.REJECT

    def test_reject_short_content(self):
        result = self.gate.check_import({"title": "test", "content": "ab"})
        assert result["status"] == QualityGate.REJECT

    def test_warn_encoding_anomaly(self):
        result = self.gate.check_import({
            "title": "test", "content": "文本包含\ufffd替换字符和其他更多详细内容信息"
        })
        assert result["status"] == QualityGate.WARN