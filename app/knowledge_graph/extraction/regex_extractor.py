import re
from typing import Dict, List, Any, Optional
from app.knowledge_graph.models import Entity, Relation, EntityType, RelationType
from app.knowledge_graph.extraction.base import ExtractionStrategy


class RegexExtractor(ExtractionStrategy):
    strategy_name = "regex"

    NEGATION_WORDS = {"未", "不", "没有", "无", "非", "否", "不存在"}
    NEGATION_WINDOW = 10

    AUDIT_ENTITY_KEYWORDS = {
        EntityType.PERSON: ["局长", "处长", "科长", "主任", "会计", "出纳", "负责人", "主管", "领导", "员工"],
        EntityType.ORGANIZATION: ["财政局", "审计局", "银行", "公司", "单位", "部门", "科室", "事务所", "政府"],
        EntityType.AMOUNT: ["元", "万元", "亿元", "万", "亿"],
        EntityType.TIME: ["年", "月", "日", "期间"],
        EntityType.LOCATION: ["省", "市", "县", "区", "镇", "村"],
        EntityType.DOCUMENT: ["通知", "规定", "办法", "条例", "决定", "报告", "合同", "协议"],
        EntityType.VIOLATION: ["虚列支出", "虚列", "截留", "挪用", "套取", "骗取", "超标", "违规", "违法", "违纪"],
        EntityType.REGULATION: ["审计法", "预算法", "会计法", "政府采购法", "招标投标法"],
    }

    RELATION_KEYWORDS = {
        RelationType.BELONGS_TO: ["是", "属于", "为", "位于"],
        RelationType.RELATED_TO: ["相关", "涉及", "关联"],
        RelationType.VIOLATES: ["违反", "违背", "违犯", "不符合"],
        RelationType.BASED_ON: ["依据", "根据", "按照", "遵照"],
        RelationType.PROCESSES: ["处理", "处罚", "处分", "追究"],
        RelationType.FUND_FLOW: ["流入", "流出", "拨付", "支付", "转账"],
    }

    def extract_entities(self, text: str, context: Optional[Dict[str, Any]] = None) -> List[Entity]:
        entities = []
        seen = set()

        for entity_type, keywords in self.AUDIT_ENTITY_KEYWORDS.items():
            for keyword in keywords:
                if keyword not in text:
                    continue
                positions = [m.start() for m in re.finditer(re.escape(keyword), text)]
                confidence = 0.9
                for pos in positions:
                    if entity_type == EntityType.VIOLATION and self._has_negation(text, pos, pos + len(keyword)):
                        confidence = 0.2
                    ctx_start = max(0, pos - 20)
                    ctx_end = min(len(text), pos + len(keyword) + 20)
                    eid = Entity.generate_id(keyword, entity_type.value)
                    if (eid, entity_type.value) in seen:
                        continue
                    seen.add((eid, entity_type.value))
                    entities.append(Entity(
                        id=eid,
                        name=keyword,
                        entity_type=entity_type,
                        properties={"context": text[ctx_start:ctx_end], "position": pos},
                        confidence=confidence,
                        source="regex",
                        frequency=len(positions),
                    ))
        return entities

    def _has_negation(self, text: str, match_start: int, match_end: int) -> bool:
        context = text[max(0, match_start - self.NEGATION_WINDOW):match_start]
        return any(w in context for w in self.NEGATION_WORDS)

    def extract_relations(self, text: str, entities: List[Entity],
                          context: Optional[Dict[str, Any]] = None) -> List[Relation]:
        relations = []
        for rel_type, keywords in self.RELATION_KEYWORDS.items():
            for kw in keywords:
                if kw not in text:
                    continue
                kw_pos = text.find(kw)
                before = text[max(0, kw_pos - 30):kw_pos].strip()
                after = text[kw_pos + len(kw):min(len(text), kw_pos + len(kw) + 30)].strip()
                source_entity = self._find_nearest_entity(before, entities)
                target_entity = self._find_nearest_entity(after, entities)
                if source_entity and target_entity and source_entity.id != target_entity.id:
                    rid = Relation.generate_id(source_entity.id, target_entity.id, rel_type.value)
                    relations.append(Relation(
                        id=rid,
                        source_id=source_entity.id,
                        target_id=target_entity.id,
                        relation_type=rel_type,
                        confidence=0.8,
                        source="regex",
                        bidirectional=rel_type in (RelationType.BELONGS_TO, RelationType.RELATED_TO),
                        context=text[max(0, kw_pos - 30):min(len(text), kw_pos + len(kw) + 30)],
                    ))
        return relations

    def _find_nearest_entity(self, text_segment: str, entities: List[Entity]) -> Optional[Entity]:
        for entity in entities:
            if entity.name in text_segment:
                return entity
        return None