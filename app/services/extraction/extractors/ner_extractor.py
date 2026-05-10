from typing import List, Optional
from app.services.extraction.base import EntityExtractor, Entity, EntityType, ExtractionContext
from app.core.logger import logger


class NERExtractor(EntityExtractor):
    @property
    def name(self) -> str:
        return "ner"

    async def extract(self, text: str, context: Optional[ExtractionContext] = None) -> List[Entity]:
        try:
            from app.ai.audit_ner import audit_ner
            if hasattr(audit_ner, "extract_entities"):
                ner_results = await audit_ner.extract_entities(text)
                return self._convert_ner_results(ner_results)
        except ImportError:
            logger.debug("audit_ner module not available")
        return []

    def _convert_ner_results(self, ner_results: list) -> List[Entity]:
        entities = []
        type_map = {
            "PER": EntityType.PERSON, "PERSON": EntityType.PERSON,
            "ORG": EntityType.ORGANIZATION, "ORGANIZATION": EntityType.ORGANIZATION,
            "DATE": EntityType.DATE,
            "MONEY": EntityType.AMOUNT, "AMOUNT": EntityType.AMOUNT,
            "LAW": EntityType.REGULATION_ARTICLE, "REGULATION": EntityType.REGULATION_ARTICLE,
        }
        for item in ner_results:
            entity_type = type_map.get(item.get("type", "").upper(), EntityType.OTHER)
            entities.append(Entity(
                text=item.get("text", ""),
                entity_type=entity_type,
                start=item.get("start", 0),
                end=item.get("end", 0),
                confidence=item.get("confidence", 0.9),
                source="ner",
            ))
        return entities