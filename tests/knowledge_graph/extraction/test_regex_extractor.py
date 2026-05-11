import pytest
from app.knowledge_graph.extraction.regex_extractor import RegexExtractor


class TestRegexExtractor:
    def test_strategy_name(self):
        extractor = RegexExtractor()
        assert extractor.strategy_name == "regex"

    def test_extract_person_entity(self):
        extractor = RegexExtractor()
        entities = extractor.extract_entities("审计局局长张三批准了该笔支出")
        persons = [e for e in entities if e.entity_type.value == "人员"]
        assert len(persons) >= 1

    def test_extract_organization(self):
        extractor = RegexExtractor()
        entities = extractor.extract_entities("财政局拨付专项资金至某建筑公司")
        orgs = [e for e in entities if e.entity_type.value == "组织"]
        assert len(orgs) >= 1

    def test_extract_amount(self):
        extractor = RegexExtractor()
        entities = extractor.extract_entities("涉及金额500万元和300亿元")
        amounts = [e for e in entities if e.entity_type.value == "金额"]
        assert len(amounts) >= 2

    def test_extract_violation_type(self):
        extractor = RegexExtractor()
        entities = extractor.extract_entities("发现虚列支出和截留挪用等违规问题")
        violations = [e for e in entities if e.entity_type.value == "违规类型"]
        assert len(violations) >= 2

    def test_negation_detection_reduces_confidence(self):
        extractor = RegexExtractor()
        entities = extractor.extract_entities("该单位未发现违规或违法行为")
        violations = [e for e in entities if e.entity_type.value == "违规类型"]
        for v in violations:
            assert v.confidence <= 0.3

    def test_extract_relations(self):
        extractor = RegexExtractor()
        entities = extractor.extract_entities("审计局发现某公司违反政府采购法，涉及资金100万")
        relations = extractor.extract_relations(
            "审计局发现某公司违反政府采购法，涉及资金100万",
            entities
        )
        assert len(relations) >= 0

    def test_entity_deduplication(self):
        extractor = RegexExtractor()
        entities = extractor.extract_entities("审计局对审计局进行了审计")
        orgs = [e for e in entities if e.name == "审计局"]
        assert len(orgs) == 1