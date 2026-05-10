import re
from typing import List, Optional
from app.services.extraction.base import EntityExtractor, Entity, EntityType, ExtractionContext


class RegexExtractor(EntityExtractor):
    _patterns = [
        (EntityType.AMOUNT, r'(?:金额|价款|金额为|涉资|涉案金额|合同金额)[：:]?\s*([\d,]+(?:\.\d{1,2})?\s*(?:万元|亿元|元|美元|欧元|港币)?)'),
        (EntityType.AMOUNT, r'([\d,]+(?:\.\d{1,2})?\s*(?:万元|亿元|元))'),
        (EntityType.DATE, r'(\d{4}[-/年]\d{1,2}[-/月]\d{1,2}[日号]?)'),
        (EntityType.REGULATION_ARTICLE, r'(第[一二三四五六七八九十百千\d]+[条章节款])'),
        (EntityType.REGULATION_ARTICLE, r'(《[^》]+》)'),
        (EntityType.RISK_LEVEL, r'(高风险|中风险|低风险|重大风险|一般风险)'),
        (EntityType.LEGAL_BASIS, r'(依据|根据|按照|参照)(《[^》]+》第[^条]+条)'),
        (EntityType.VIOLATION, r'(违规|违法|违纪|违反|不合规|不符合|未按规定|擅自)'),
    ]

    @property
    def name(self) -> str:
        return "regex"

    async def extract(self, text: str, context: Optional[ExtractionContext] = None) -> List[Entity]:
        entities = []
        for entity_type, pattern in self._patterns:
            for match in re.finditer(pattern, text):
                entities.append(Entity(
                    text=match.group(0),
                    entity_type=entity_type,
                    start=match.start(),
                    end=match.end(),
                    confidence=0.85,
                    source="regex",
                ))
        return entities