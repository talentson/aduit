from typing import List, Optional
from app.services.extraction.base import EntityExtractor, Entity, EntityType, ExtractionContext


class KeywordExtractor(EntityExtractor):
    _audit_keywords = {
        EntityType.VIOLATION: ["违规", "违法", "不合规", "虚列", "挪用", "贪污", "受贿", "侵占", "私设", "小金库", "账外", "白条", "坐支"],
        EntityType.EVIDENCE: ["证据", "凭证", "发票", "合同", "协议", "验收单", "签收单", "对账单", "询证函"],
        EntityType.RISK_LEVEL: ["高风险", "重大", "严重", "重点关注", "疑似"],
    }

    @property
    def name(self) -> str:
        return "keyword"

    async def extract(self, text: str, context: Optional[ExtractionContext] = None) -> List[Entity]:
        entities = []
        for entity_type, keywords in self._audit_keywords.items():
            for kw in keywords:
                idx = 0
                while True:
                    idx = text.find(kw, idx)
                    if idx == -1:
                        break
                    entities.append(Entity(
                        text=kw,
                        entity_type=entity_type,
                        start=idx,
                        end=idx + len(kw),
                        confidence=0.7,
                        source="keyword",
                    ))
                    idx += 1
        return entities