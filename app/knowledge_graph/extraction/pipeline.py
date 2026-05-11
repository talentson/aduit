from typing import List, Tuple
from app.knowledge_graph.models import Entity, Relation
from app.knowledge_graph.extraction.regex_extractor import RegexExtractor
from app.knowledge_graph.extraction.llm_extractor import LLMExtractor


class ExtractionPipeline:
    def __init__(self, regex_extractor: RegexExtractor = None,
                 llm_extractor: LLMExtractor = None):
        self.regex = regex_extractor or RegexExtractor()
        self.llm = llm_extractor or LLMExtractor()
        self._cache = {}

    def extract(self, text: str, use_llm: bool = True) -> Tuple[List[Entity], List[Relation]]:
        text_hash = hash(text)
        if text_hash in self._cache:
            return self._cache[text_hash]

        regex_entities = self.regex.extract_entities(text)
        regex_relations = self.regex.extract_relations(text, regex_entities)

        if not use_llm:
            self._cache[text_hash] = (regex_entities, regex_relations)
            return regex_entities, regex_relations

        try:
            llm_entities = self.llm.extract_entities(
                text, context={"regex_entities": [e.to_dict() for e in regex_entities]}
            )
            entities = self._merge_entities(regex_entities, llm_entities)

            llm_relations = self.llm.extract_relations(
                text, entities,
                context={"regex_relations": [r.to_dict() for r in regex_relations]}
            )
            relations = self._merge_relations(regex_relations, llm_relations)
        except Exception:
            entities, relations = regex_entities, regex_relations

        self._cache[text_hash] = (entities, relations)
        return entities, relations

    def _merge_entities(self, regex_entities: List[Entity], llm_entities: List[Entity]) -> List[Entity]:
        seen_names = {e.name for e in llm_entities}
        merged = list(llm_entities)
        for re_entity in regex_entities:
            if re_entity.name not in seen_names:
                merged.append(re_entity)
                seen_names.add(re_entity.name)
        return merged

    def _merge_relations(self, regex_relations: List[Relation], llm_relations: List[Relation]) -> List[Relation]:
        seen = {(r.source_id, r.target_id, r.relation_type.value) for r in llm_relations}
        merged = list(llm_relations)
        for rr in regex_relations:
            key = (rr.source_id, rr.target_id, rr.relation_type.value)
            if key not in seen:
                merged.append(rr)
                seen.add(key)
        return merged