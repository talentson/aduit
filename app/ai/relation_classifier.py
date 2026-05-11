"""
审计实体关系分类模块 (Audit Relation Classifier)
基于AuditWen论文定义的审计实体关系实现

关系类型 (参考论文Table 7):
- fraud_of_audit: 审计项目与欺诈手段
- item_of_audit: 审计项目与具体审计科目
- law_of_audit: 审计问题与适用法律
- method_of_audit: 审计项目与审计方法
- org_of_audit: 审计项目与被审计单位
- achievement_of_audit: 审计项目与审计成果
- included_domain: 审计项目与所属领域

参考: 2410.10873v1 - AuditWen论文 Section 4.1, Table 7
"""

import re
import json
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum
from collections import defaultdict
from app.core.logger import logger
# logger migrated to app.core.logger
class RelationType(Enum):
    FRAUD_OF_AUDIT = "fraud_of_audit"
    ITEM_OF_AUDIT = "item_of_audit"
    LAW_OF_AUDIT = "law_of_audit"
    METHOD_OF_AUDIT = "method_of_audit"
    ORG_OF_AUDIT = "org_of_audit"
    ACHIEVEMENT_OF_AUDIT = "achievement_of_audit"
    INCLUDED_DOMAIN = "included_domain"
    UNKNOWN = "unknown"

    @classmethod
    def get_display_name(cls, relation_type: 'RelationType') -> str:
        display_names = {
            cls.FRAUD_OF_AUDIT: "欺诈手段关联",
            cls.ITEM_OF_AUDIT: "审计科目关联",
            cls.LAW_OF_AUDIT: "法律依据关联",
            cls.METHOD_OF_AUDIT: "审计方法关联",
            cls.ORG_OF_AUDIT: "被审计单位关联",
            cls.ACHIEVEMENT_OF_AUDIT: "审计成果关联",
            cls.INCLUDED_DOMAIN: "所属领域关联",
            cls.UNKNOWN: "未知关系"
        }
        return display_names.get(relation_type, relation_type.value)

    @classmethod
    def get_description(cls, relation_type: 'RelationType') -> str:
        descriptions = {
            cls.FRAUD_OF_AUDIT: "审计项目与发现的欺诈舞弊手段之间的关系",
            cls.ITEM_OF_AUDIT: "审计项目与具体审计科目/科目明细之间的关系",
            cls.LAW_OF_AUDIT: "审计问题与适用的法律法规之间的关系",
            cls.METHOD_OF_AUDIT: "审计项目与采用审计方法之间的关系",
            cls.ORG_OF_AUDIT: "审计项目与被审计单位之间的关系",
            cls.ACHIEVEMENT_OF_AUDIT: "审计项目与取得的审计成果之间的关系",
            cls.INCLUDED_DOMAIN: "审计项目与其所属专业领域之间的关系",
            cls.UNKNOWN: "未能识别的关系类型"
        }
        return descriptions.get(relation_type, "")


@dataclass
class AuditEntity:
    text: str
    entity_type: str
    start_pos: int
    end_pos: int
    confidence: float = 1.0


@dataclass
class Relation:
    subject: AuditEntity
    predicate: RelationType
    object: AuditEntity
    confidence: float = 1.0
    evidence_text: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "subject": {
                "text": self.subject.text,
                "type": self.subject.entity_type,
                "start": self.subject.start_pos,
                "end": self.subject.end_pos
            },
            "predicate": self.predicate.value,
            "predicate_name": RelationType.get_display_name(self.predicate),
            "object": {
                "text": self.object.text,
                "type": self.object.entity_type,
                "start": self.object.start_pos,
                "end": self.object.end_pos
            },
            "confidence": self.confidence,
            "evidence": self.evidence_text
        }


class RelationClassifier:
    """
    审计实体关系分类器
    基于规则和语义相似度实现实体对关系预测
    """

    RELATION_KEYWORDS = {
        RelationType.FRAUD_OF_AUDIT: [
            (r'欺诈', r'舞弊', r'骗取', r'伪造', r'虚构', r'套取', r'骗取'),
            (r'通过', r'利用', r'采取', r'手段', r'方式')
        ],
        RelationType.ITEM_OF_AUDIT: [
            (r'科目', r'账户', r'项目', r'明细'),
            (r'属于', r'包括', r'涉及', r'对应', r'归属')
        ],
        RelationType.LAW_OF_AUDIT: [
            (r'违反', r'依据', r'根据', r'适用', r'遵照', r'按照', r'符合'),
            (r'规定', r'法律', r'法规', r'条例', r'准则', r'条款', r'第[一二三四五六七八九十百]+条')
        ],
        RelationType.METHOD_OF_AUDIT: [
            (r'审计', r'检查', r'核查', r'审查', r'核对', r'盘点', r'函证', r'询问', r'分析'),
            (r'采用', r'使用', r'通过', r'运用', r'方法', r'程序', r'步骤')
        ],
        RelationType.ORG_OF_AUDIT: [
            (r'公司', r'企业', r'单位', r'机构', r'局', r'办', r'处', r'厅', r'部'),
            (r'对', r'于', r'被', r'审计', r'检查', r'审查')
        ],
        RelationType.ACHIEVEMENT_OF_AUDIT: [
            (r'审计', r'发现', r'查处', r'揭示', r'查出'),
            (r'成果', r'效果', r'成效', r'结果', r'业绩', r'成就')
        ],
        RelationType.INCLUDED_DOMAIN: [
            (r'属于', r'归属', r'纳入', r'列入', r'属于.*领域'),
            (r'领域', r'范围', r'类别', r'类型', r'方面')
        ]
    }

    ENTITY_TYPE_COMPATIBILITY = {
        'audit-issue': [
            RelationType.FRAUD_OF_AUDIT,
            RelationType.LAW_OF_AUDIT,
            RelationType.ORG_OF_AUDIT,
            RelationType.INCLUDED_DOMAIN
        ],
        'audit-basis': [
            RelationType.LAW_OF_AUDIT,
            RelationType.ITEM_OF_AUDIT
        ],
        'audit-organization': [
            RelationType.ORG_OF_AUDIT,
            RelationType.ACHIEVEMENT_OF_AUDIT
        ]
    }

    def __init__(self, use_ml_model: bool = False):
        self.use_ml_model = use_ml_model
        self._init_ml_components()

    def _init_ml_components(self):
        self._embedding_model = None
        if self.use_ml_model:
            try:
                from sentence_transformers import SentenceTransformer
                self._embedding_model = SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2')
                logger.info("Sentence transformer model loaded for relation classification")
            except Exception as e:
                logger.warning(f"Failed to load embedding model: {e}")
                self.use_ml_model = False

    def classify(
        self,
        entity1: AuditEntity,
        entity2: AuditEntity,
        context: str = ""
    ) -> Tuple[RelationType, float]:
        subject, obj = entity1, entity2

        if entity2.start_pos < entity1.start_pos:
            subject, obj = entity2, entity1

        compatible_relations = self._get_compatible_relations(subject.entity_type, obj.entity_type)

        if not compatible_relations:
            return RelationType.UNKNOWN, 0.0

        best_relation = RelationType.UNKNOWN
        best_confidence = 0.0

        for relation_type in compatible_relations:
            confidence = self._compute_relation_confidence(subject, obj, relation_type, context)
            if confidence > best_confidence:
                best_confidence = confidence
                best_relation = relation_type

        return best_relation, best_confidence

    def classify_between_entities(
        self,
        entities: List[AuditEntity],
        context: str = ""
    ) -> List[Relation]:
        relations = []
        n = len(entities)

        for i in range(n):
            for j in range(i + 1, n):
                entity1, entity2 = entities[i], entities[j]
                relation_type, confidence = self.classify(entity1, entity2, context)

                if relation_type != RelationType.UNKNOWN and confidence >= 0.5:
                    evidence = self._extract_evidence(entity1, entity2, context)
                    relations.append(Relation(
                        subject=entity1,
                        predicate=relation_type,
                        object=entity2,
                        confidence=confidence,
                        evidence_text=evidence
                    ))

        relations = self._deduplicate_relations(relations)
        return relations

    def _get_compatible_relations(self, type1: str, type2: str) -> List[RelationType]:
        compatible = set()

        for etype, relations in self.ENTITY_TYPE_COMPATIBILITY.items():
            if etype == type1 or etype == type2:
                compatible.update(relations)

        return list(compatible)

    def _compute_relation_confidence(
        self,
        subject: AuditEntity,
        obj: AuditEntity,
        relation_type: RelationType,
        context: str
    ) -> float:
        subject_text = subject.text.lower()
        obj_text = obj.text.lower()
        context_lower = context.lower()

        base_confidence = 0.5

        if relation_type == RelationType.LAW_OF_AUDIT:
            law_keywords = ['违反', '依据', '根据', '适用', '法律', '法规', '条例', '规定']
            if any(kw in context_lower for kw in law_keywords):
                base_confidence += 0.2
            if '《' in obj_text and '》' in obj_text:
                base_confidence += 0.15

        elif relation_type == RelationType.FRAUD_OF_AUDIT:
            fraud_keywords = ['欺诈', '舞弊', '骗取', '伪造', '套取', '虚构', '规避', '小金库']
            if any(kw in context_lower for kw in fraud_keywords):
                base_confidence += 0.25

        elif relation_type == RelationType.ORG_OF_AUDIT:
            org_keywords = ['公司', '企业', '单位', '机构', '局', '办']
            if any(kw in obj_text for kw in org_keywords):
                base_confidence += 0.2
            if any(kw in context_lower for kw in ['被审计', '审计对象', '受审计']):
                base_confidence += 0.15

        elif relation_type == RelationType.METHOD_OF_AUDIT:
            method_keywords = ['审计', '检查', '核查', '盘点', '函证', '询问', '分析性复核']
            if any(kw in obj_text for kw in method_keywords):
                base_confidence += 0.25

        elif relation_type == RelationType.ITEM_OF_AUDIT:
            item_keywords = ['科目', '账户', '明细', '项目']
            if any(kw in obj_text for kw in item_keywords):
                base_confidence += 0.2

        distance = abs(subject.end_pos - obj.start_pos) if subject.end_pos <= obj.start_pos else abs(obj.end_pos - subject.start_pos)
        if distance < 50:
            base_confidence += 0.1
        elif distance > 200:
            base_confidence -= 0.1

        return min(max(base_confidence, 0.0), 1.0)

    def _extract_evidence(
        self,
        entity1: AuditEntity,
        entity2: AuditEntity,
        context: str
    ) -> str:
        start = min(entity1.start_pos, entity2.start_pos)
        end = max(entity1.end_pos, entity2.end_pos)

        evidence_start = max(0, start - 20)
        evidence_end = min(len(context), end + 20)

        evidence = context[evidence_start:evidence_end]
        evidence = evidence.strip()

        return evidence

    def _deduplicate_relations(self, relations: List[Relation]) -> List[Relation]:
        seen = {}
        result = []

        for relation in relations:
            key = (
                relation.subject.text,
                relation.object.text,
                relation.predicate.value
            )

            if key not in seen:
                seen[key] = relation
                result.append(relation)
            else:
                existing = seen[key]
                if relation.confidence > existing.confidence:
                    seen[key] = relation
                    result[result.index(existing)] = relation

        return result

    def build_knowledge_graph(
        self,
        entities: List[AuditEntity],
        relations: List[Relation]
    ) -> Dict[str, Any]:
        graph = {
            "nodes": [],
            "edges": [],
            "stats": {
                "total_nodes": 0,
                "total_edges": 0,
                "relation_types": defaultdict(int)
            }
        }

        node_ids = {}
        for i, entity in enumerate(entities):
            node_id = f"node_{i}"
            node_ids[(entity.text, entity.entity_type)] = node_id

            graph["nodes"].append({
                "id": node_id,
                "text": entity.text,
                "type": entity.entity_type,
                "position": entity.start_pos
            })

        for relation in relations:
            subject_key = (relation.subject.text, relation.subject.entity_type)
            object_key = (relation.object.text, relation.object.entity_type)

            if subject_key in node_ids and object_key in node_ids:
                graph["edges"].append({
                    "from": node_ids[subject_key],
                    "to": node_ids[object_key],
                    "relation": relation.predicate.value,
                    "relation_name": RelationType.get_display_name(relation.predicate),
                    "confidence": relation.confidence
                })

                graph["stats"]["relation_types"][relation.predicate.value] += 1

        graph["stats"]["total_nodes"] = len(graph["nodes"])
        graph["stats"]["total_edges"] = len(graph["edges"])
        graph["stats"]["relation_types"] = dict(graph["stats"]["relation_types"])

        return graph


class RelationClassifierTrainer:
    """
    关系分类器训练器
    用于训练和评估关系分类模型
    """

    def __init__(self, model_dir: Optional[str] = None):
        self.model_dir = model_dir or "app/data/relation_models"
        self.relation_types = list(RelationType)
        self.label2id = {rt.value: i for i, rt in enumerate(self.relation_types)}
        self.id2label = {i: rt.value for i, rt in enumerate(self.relation_types)}

    def prepare_training_data(
        self,
        texts: List[str],
        entity_pairs: List[Tuple[AuditEntity, AuditEntity]],
        relation_labels: List[RelationType]
    ) -> List[Dict[str, Any]]:
        training_data = []

        for text, (entity1, entity2), label in zip(texts, entity_pairs, relation_labels):
            distance = abs(entity1.end_pos - entity2.start_pos) if entity1.end_pos <= entity2.start_pos else abs(entity2.end_pos - entity1.start_pos)

            context_start = max(0, min(entity1.start_pos, entity2.start_pos) - 50)
            context_end = min(len(text), max(entity1.end_pos, entity2.end_pos) + 50)
            context = text[context_start:context_end]

            training_data.append({
                "text": text,
                "entity1_text": entity1.text,
                "entity1_type": entity1.entity_type,
                "entity2_text": entity2.text,
                "entity2_type": entity2.entity_type,
                "context": context,
                "distance": distance,
                "label": label.value,
                "label_id": self.label2id[label.value]
            })

        return training_data

    def compute_metrics(
        self,
        predictions: List[RelationType],
        references: List[RelationType]
    ) -> Dict[str, Any]:
        from sklearn.metrics import precision_recall_fscore_support, accuracy_score, classification_report

        pred_labels = [p.value for p in predictions]
        ref_labels = [r.value for r in references]

        accuracy = accuracy_score(ref_labels, pred_labels)
        precision, recall, f1, support = precision_recall_fscore_support(
            ref_labels, pred_labels,
            labels=[rt.value for rt in self.relation_types if rt != RelationType.UNKNOWN],
            average='weighted',
            zero_division=0
        )

        per_relation_metrics = {}
        for rt in self.relation_types:
            if rt == RelationType.UNKNOWN:
                continue

            rt_precision, rt_recall, rt_f1, _ = precision_recall_fscore_support(
                ref_labels, pred_labels,
                labels=[rt.value],
                average='binary',
                zero_division=0
            )

            per_relation_metrics[rt.value] = {
                "precision": rt_precision,
                "recall": rt_recall,
                "f1": rt_f1
            }

        return {
            "accuracy": accuracy,
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "per_relation_type": per_relation_metrics,
            "missing_rate": sum(1 for p in predictions if p == RelationType.UNKNOWN) / len(predictions)
        }


relation_classifier = RelationClassifier(use_ml_model=False)
relation_classifier_trainer = RelationClassifierTrainer()
