"""
关系分类模块单元测试
测试审计实体关系分类功能
"""

import pytest
from app.ai.relation_classifier import (
    RelationClassifier, Relation, RelationType,
    AuditEntity
)


class TestRelationClassifier:
    """测试RelationClassifier类"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.classifier = RelationClassifier(use_ml_model=False)

    def test_classify_law_relation(self):
        """测试法律关系分类"""
        entity1 = AuditEntity(
            text="套取资金",
            entity_type="audit-issue",
            start_pos=0,
            end_pos=4
        )
        entity2 = AuditEntity(
            text="《中华人民共和国审计法》",
            entity_type="audit-basis",
            start_pos=10,
            end_pos=24
        )
        context = "某公司套取资金，违反了《中华人民共和国审计法》的规定。"

        relation_type, confidence = self.classifier.classify(entity1, entity2, context)

        assert relation_type in [RelationType.LAW_OF_AUDIT, RelationType.UNKNOWN]
        assert 0 <= confidence <= 1

    def test_classify_org_relation(self):
        """测试被审计单位关系分类"""
        entity1 = AuditEntity(
            text="某公司",
            entity_type="audit-organization",
            start_pos=0,
            end_pos=3
        )
        entity2 = AuditEntity(
            text="套取资金问题",
            entity_type="audit-issue",
            start_pos=5,
            end_pos=11
        )
        context = "某公司存在套取资金问题。"

        relation_type, confidence = self.classifier.classify(entity1, entity2, context)

        assert relation_type == RelationType.ORG_OF_AUDIT
        assert confidence >= 0

    def test_classify_fraud_relation(self):
        """测试欺诈关系分类"""
        entity1 = AuditEntity(
            text="套取资金",
            entity_type="audit-issue",
            start_pos=0,
            end_pos=4
        )
        entity2 = AuditEntity(
            text="伪造发票",
            entity_type="audit-issue",
            start_pos=10,
            end_pos=14
        )
        context = "通过伪造发票的方式套取资金。"

        relation_type, confidence = self.classifier.classify(entity1, entity2, context)

        assert relation_type == RelationType.FRAUD_OF_AUDIT

    def test_classify_between_entities(self):
        """测试实体列表关系分类"""
        entities = [
            AuditEntity(text="某公司", entity_type="audit-organization", start_pos=0, end_pos=3),
            AuditEntity(text="套取资金", entity_type="audit-issue", start_pos=5, end_pos=9),
            AuditEntity(text="审计法", entity_type="audit-basis", start_pos=15, end_pos=18)
        ]
        context = "某公司套取资金，违反了审计法。"

        relations = self.classifier.classify_between_entities(entities, context)

        assert isinstance(relations, list)

    def test_classify_with_insufficient_entities(self):
        """测试实体数量不足的情况"""
        entities = [
            AuditEntity(text="某公司", entity_type="audit-organization", start_pos=0, end_pos=3)
        ]
        context = "某公司"

        relations = self.classifier.classify_between_entities(entities, context)

        assert len(relations) == 0

    def test_build_knowledge_graph(self):
        """测试构建知识图谱"""
        entities = [
            AuditEntity(text="某公司", entity_type="audit-organization", start_pos=0, end_pos=3),
            AuditEntity(text="套取资金", entity_type="audit-issue", start_pos=5, end_pos=9)
        ]
        relations = [
            Relation(
                subject=entities[0],
                predicate=RelationType.ORG_OF_AUDIT,
                object=entities[1],
                confidence=0.8
            )
        ]

        graph = self.classifier.build_knowledge_graph(entities, relations)

        assert "nodes" in graph
        assert "edges" in graph
        assert "stats" in graph
        assert graph["stats"]["total_nodes"] == 2
        assert graph["stats"]["total_edges"] == 1

    def test_unknown_relation_for_incompatible_types(self):
        """测试不兼容实体类型返回UNKNOWN"""
        entity1 = AuditEntity(
            text="某公司",
            entity_type="audit-organization",
            start_pos=0,
            end_pos=3
        )
        entity2 = AuditEntity(
            text="另一公司",
            entity_type="audit-organization",
            start_pos=10,
            end_pos=14
        )
        context = "某公司与另一公司"

        relation_type, confidence = self.classifier.classify(entity1, entity2, context)

        assert relation_type == RelationType.UNKNOWN
        assert confidence == 0.0


class TestRelation:
    """测试Relation数据类"""

    def test_relation_creation(self):
        """测试关系创建"""
        entity1 = AuditEntity(
            text="某公司",
            entity_type="audit-organization",
            start_pos=0,
            end_pos=3
        )
        entity2 = AuditEntity(
            text="套取资金",
            entity_type="audit-issue",
            start_pos=5,
            end_pos=9
        )
        relation = Relation(
            subject=entity1,
            predicate=RelationType.ORG_OF_AUDIT,
            object=entity2,
            confidence=0.85,
            evidence_text="某公司套取资金"
        )

        assert relation.predicate == RelationType.ORG_OF_AUDIT
        assert relation.confidence == 0.85

    def test_relation_to_dict(self):
        """测试关系转字典"""
        entity1 = AuditEntity(
            text="某公司",
            entity_type="audit-organization",
            start_pos=0,
            end_pos=3
        )
        entity2 = AuditEntity(
            text="套取资金",
            entity_type="audit-issue",
            start_pos=5,
            end_pos=9
        )
        relation = Relation(
            subject=entity1,
            predicate=RelationType.ORG_OF_AUDIT,
            object=entity2,
            confidence=0.8
        )
        d = relation.to_dict()

        assert d["predicate"] == "org_of_audit"
        assert d["predicate_name"] == "被审计单位关联"
        assert d["confidence"] == 0.8
        assert "subject" in d
        assert "object" in d


class TestRelationType:
    """测试RelationType枚举"""

    def test_relation_types(self):
        """测试关系类型定义"""
        assert RelationType.FRAUD_OF_AUDIT.value == "fraud_of_audit"
        assert RelationType.LAW_OF_AUDIT.value == "law_of_audit"
        assert RelationType.ORG_OF_AUDIT.value == "org_of_audit"
        assert RelationType.ITEM_OF_AUDIT.value == "item_of_audit"
        assert RelationType.METHOD_OF_AUDIT.value == "method_of_audit"
        assert RelationType.ACHIEVEMENT_OF_AUDIT.value == "achievement_of_audit"
        assert RelationType.INCLUDED_DOMAIN.value == "included_domain"

    def test_display_name(self):
        """测试显示名称"""
        assert RelationType.get_display_name(RelationType.FRAUD_OF_AUDIT) == "欺诈手段关联"
        assert RelationType.get_display_name(RelationType.LAW_OF_AUDIT) == "法律依据关联"
        assert RelationType.get_display_name(RelationType.ORG_OF_AUDIT) == "被审计单位关联"

    def test_description(self):
        """测试描述"""
        desc = RelationType.get_description(RelationType.LAW_OF_AUDIT)
        assert "法律" in desc
        assert len(desc) > 0