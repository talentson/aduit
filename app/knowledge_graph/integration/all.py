from typing import Dict, Any, List
from app.knowledge_graph.models import Entity, EntityType


class IntegrationResult:
    def __init__(self):
        self.entities_added: int = 0
        self.relations_added: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {"entities_added": self.entities_added, "relations_added": self.relations_added}


class CaseBaseIntegration:
    def integrate(self, cases: List[Dict[str, Any]], engine) -> IntegrationResult:
        result = IntegrationResult()
        for case in cases:
            entity = Entity(
                id=Entity.generate_id(case.get("case_name", case.get("name", "")), EntityType.CASE.value),
                name=case.get("case_name", case.get("name", "")),
                entity_type=EntityType.CASE,
                properties={"summary": case.get("summary", ""), "source": "case_base"},
                labels=["案例"],
                source="integration",
            )
            if engine.add_entity(entity):
                result.entities_added += 1
        return result


class RegulationIntegration:
    def integrate(self, regulations: List[Dict[str, Any]], engine) -> IntegrationResult:
        result = IntegrationResult()
        for reg in regulations:
            entity = Entity(
                id=Entity.generate_id(reg.get("name", reg.get("title", "")), EntityType.REGULATION.value),
                name=reg.get("name", reg.get("title", "")),
                entity_type=EntityType.REGULATION,
                properties={"content": reg.get("content", ""), "source": "regulation_library"},
                labels=["法规"],
                source="integration",
            )
            if engine.add_entity(entity):
                result.entities_added += 1
        return result


class RuleBaseIntegration:
    def integrate(self, rules: List[Dict[str, Any]], engine) -> IntegrationResult:
        result = IntegrationResult()
        for rule in rules:
            entity = Entity(
                id=Entity.generate_id(rule.get("name", rule.get("title", "")), EntityType.RULE.value),
                name=rule.get("name", rule.get("title", "")),
                entity_type=EntityType.RULE,
                properties={"description": rule.get("description", ""), "source": "rule_base"},
                labels=["审计规则"],
                source="integration",
            )
            if engine.add_entity(entity):
                result.entities_added += 1
        return result