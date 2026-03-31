"""
NER模块单元测试
测试审计命名实体识别功能
"""

import pytest
from app.ai.audit_ner import AuditNEREngine, AuditEntity, EntityType


class TestAuditNEREngine:
    """测试AuditNEREngine类"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.engine = AuditNEREngine(use_ml_enhanced=False)

    def test_recognize_empty_text(self):
        """测试空文本处理"""
        entities = self.engine.recognize("")
        assert entities == []

        entities = self.engine.recognize("   ")
        assert entities == []

    def test_recognize_audit_issues(self):
        """测试审计问题实体识别"""
        text = "某公司存在套取专项资金的问题"
        entities = self.engine.recognize(text)

        issue_entities = [e for e in entities if e.entity_type == EntityType.AUDIT_ISSUE]
        assert len(issue_entities) > 0

        issue_texts = [e.text for e in issue_entities]
        assert "套取" in issue_texts or "套取专项资金" in " ".join(issue_texts)

    def test_recognize_audit_basis(self):
        """测试审计依据实体识别"""
        text = "违反了《中华人民共和国审计法》的规定"
        entities = self.engine.recognize(text)

        basis_entities = [e for e in entities if e.entity_type == EntityType.AUDIT_BASIS]
        assert len(basis_entities) > 0

        basis_texts = [e.text for e in basis_entities]
        assert any("审计法" in t for t in basis_texts)

    def test_recognize_audit_org(self):
        """测试审计对象实体识别"""
        text = "对某公司进行了财务审计"
        entities = self.engine.recognize(text)

        org_entities = [e for e in entities if e.entity_type == EntityType.AUDIT_ORG]
        assert len(org_entities) > 0

    def test_recognize_multiple_entities(self):
        """测试多种实体识别"""
        text = "某公司存在套取资金问题，违反了《中华人民共和国审计法》"
        entities = self.engine.recognize(text)

        assert len(entities) >= 2

        entity_types = set(e.entity_type for e in entities)
        assert EntityType.AUDIT_ISSUE in entity_types
        assert EntityType.AUDIT_BASIS in entity_types

    def test_recognize_batch(self):
        """测试批量识别"""
        texts = [
            "某公司存在套取资金问题",
            "违反了审计法的规定"
        ]
        results = self.engine.recognize_batch(texts)

        assert len(results) == 2
        assert isinstance(results[0], list)
        assert isinstance(results[1], list)

    def test_entity_deduplication(self):
        """测试实体去重"""
        text = "套取资金套取资金套取资金"
        entities = self.engine.recognize(text)

        seen_texts = [e.text for e in entities]
        assert len(seen_texts) == len(set(seen_texts))

    def test_entity_overlap_filtering(self):
        """测试实体重叠过滤"""
        text = "套取专项资金问题"
        entities = self.engine.recognize(text)

        for i, e1 in enumerate(entities):
            for e2 in entities[i+1:]:
                assert not (e1.start_pos < e2.end_pos and e2.start_pos < e1.end_pos)

    def test_long_text(self):
        """测试长文本处理"""
        text = "某公司存在以下审计问题：" + "套取资金。" * 100
        entities = self.engine.recognize(text)
        assert isinstance(entities, list)

    def test_get_entity_statistics(self):
        """测试实体统计"""
        text = "某公司套取资金，违反了审计法"
        entities = self.engine.recognize(text)

        stats = self.engine.get_entity_statistics(entities)

        assert "total" in stats
        assert "by_type" in stats
        assert "by_confidence" in stats
        assert "by_source" in stats
        assert stats["total"] == len(entities)


class TestAuditEntity:
    """测试AuditEntity数据类"""

    def test_entity_creation(self):
        """测试实体创建"""
        entity = AuditEntity(
            text="套取资金",
            entity_type=EntityType.AUDIT_ISSUE,
            start_pos=0,
            end_pos=4,
            confidence=0.85
        )
        assert entity.text == "套取资金"
        assert entity.entity_type == EntityType.AUDIT_ISSUE
        assert entity.confidence == 0.85

    def test_entity_to_dict(self):
        """测试实体转换为字典"""
        entity = AuditEntity(
            text="套取资金",
            entity_type=EntityType.AUDIT_ISSUE,
            start_pos=0,
            end_pos=4,
            confidence=0.85
        )
        d = entity.to_dict()

        assert d["text"] == "套取资金"
        assert d["entity_type"] == "audit-issue"
        assert d["entity_type_name"] == "审计问题"
        assert d["confidence"] == 0.85


class TestEntityType:
    """测试EntityType枚举"""

    def test_entity_types(self):
        """测试实体类型定义"""
        assert EntityType.AUDIT_ISSUE.value == "audit-issue"
        assert EntityType.AUDIT_BASIS.value == "audit-basis"
        assert EntityType.AUDIT_ORG.value == "audit-organization"

    def test_display_name(self):
        """测试显示名称"""
        assert EntityType.get_display_name(EntityType.AUDIT_ISSUE) == "审计问题"
        assert EntityType.get_display_name(EntityType.AUDIT_BASIS) == "审计依据"
        assert EntityType.get_display_name(EntityType.AUDIT_ORG) == "审计对象"