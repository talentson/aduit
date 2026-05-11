"""
审计命名实体识别模块 (Audit NER)
基于AuditWen论文的三类审计实体定义实现:
- audit-issue (审计问题): 表达审计疑点的词语或短语
- audit-basis (审计依据): 表达法律法规的名称
- audit-organization (审计对象): 被审计单位实体

参考: 2410.10873v1 - AuditWen论文 Section 4.1
"""

import re
import json
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from enum import Enum
from app.core.logger import logger
# logger migrated to app.core.logger
class EntityType(Enum):
    AUDIT_ISSUE = "audit-issue"
    AUDIT_BASIS = "audit-basis"
    AUDIT_ORG = "audit-organization"

    @classmethod
    def get_display_name(cls, entity_type: 'EntityType') -> str:
        display_names = {
            cls.AUDIT_ISSUE: "审计问题",
            cls.AUDIT_BASIS: "审计依据",
            cls.AUDIT_ORG: "审计对象"
        }
        return display_names.get(entity_type, entity_type.value)


@dataclass
class AuditEntity:
    text: str
    entity_type: EntityType
    start_pos: int
    end_pos: int
    confidence: float = 1.0
    source: str = "rule-based"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "text": self.text,
            "entity_type": self.entity_type.value,
            "entity_type_name": EntityType.get_display_name(self.entity_type),
            "start_pos": self.start_pos,
            "end_pos": self.end_pos,
            "confidence": self.confidence,
            "source": self.source
        }


class AuditNEREngine:
    """
    审计命名实体识别引擎
    基于规则+词典的混合方法实现审计实体识别
    """

    AUDIT_ISSUE_PATTERNS = [
        r'小金库',
        r'规避招标',
        r'重复[^\s]{0,4}缴存',
        r'套取[^\s]{0,10}资金',
        r'虚列[^\s]{0,10}支出',
        r'截留[^\s]{0,10}款项',
        r'挪用[^\s]{0,10}资金',
        r'侵占[^\s]{0,10}资产',
        r'贪污[^\s]{0,6}款',
        r'受贿[^\s]{0,6}款',
        r'行贿[^\s]{0,6}款',
        r'违规[^\s]{0,10}',
        r'违法[^\s]{0,10}',
        r'舞弊[^\s]{0,6}',
        r'欺诈[^\s]{0,6}',
        r'失职[^\s]{0,6}',
        r'渎职[^\s]{0,6}',
        r'越权[^\s]{0,6}',
        r'未经[^\s]{0,10}批准',
        r'擅自[^\s]{0,10}',
        r'伪造[^\s]{0,6}',
        r'篡改[^\s]{0,6}',
        r'隐瞒[^\s]{0,6}',
        r'虚报[^\s]{0,6}',
        r'漏报[^\s]{0,6}',
        r'少缴[^\s]{0,6}',
        r'多缴[^\s]{0,6}',
        r'转移[^\s]{0,6}资金',
        r'坐支[^\s]{0,6}现金',
        r'白条[^\s]{0,6}入账',
        r'账外[^\s]{0,6}资产',
        r'账外[^\s]{0,6}资金',
        r'公款[^\s]{0,6}私存',
        r'私设[^\s]{0,6}账户',
        r'隐瞒[^\s]{0,6}收入',
        r'偷逃[^\s]{0,6}税款',
        r'骗取[^\s]{0,6}资金',
        r'滞留[^\s]{0,6}资金',
        r'闲置[^\s]{0,6}资金',
        r'浪费[^\s]{0,6}资源',
        r'损失[^\s]{0,6}浪费',
        r'超标准[^\s]{0,6}',
        r'超范围[^\s]{0,6}',
        r'无依据[^\s]{0,6}',
        r'不规范[^\s]{0,6}',
    ]

    AUDIT_BASIS_PATTERNS = [
        r'《[^》]+》',
        r'中华人民共和国[^\s]{1,20}法',
        r'[^\s]+条例',
        r'[^\s]+准则',
        r'[^\s]+规定',
        r'[^\s]+办法',
        r'[^\s]+制度',
        r'[^\s]+规范',
        r'[^\s]+标准',
        r'[^\s]+通知',
        r'[^\s]+决定',
        r'[^\s]+批复',
        r'[^\s]+函',
        r'财政部[^\s]{0,20}文件',
        r'审计署[^\s]{0,20}规定',
        r'国务院[^\s]{0,20}条例',
    ]

    AUDIT_ORG_PATTERNS = [
        r'[^\s]{2,20}公司',
        r'[^\s]{2,20}医院',
        r'[^\s]{2,20}学校',
        r'[^\s]{2,20}医院',
        r'[^\s]{2,20}局',
        r'[^\s]{2,20}委',
        r'[^\s]{2,20}办',
        r'[^\s]{2,20}厅',
        r'[^\s]{2,20}部',
        r'[^\s]{2,20}处',
        r'[^\s]{2,20}科',
        r'[^\s]{2,20}股',
        r'[^\s]{2,20}站',
        r'[^\s]{2,20}所',
        r'[^\s]{2,20}队',
        r'[^\s]{2,20}团',
        r'[^\s]{2,20}厂',
        r'[^\s]{2,20}矿',
        r'[^\s]{2,20}场',
        r'[^\s]{2,20}馆',
        r'[^\s]{2,20}院',
        r'[^\s]{2,20}校',
        r'[^\s]{2,20}镇',
        r'[^\s]{2,20}乡',
        r'[^\s]{2,20}村',
        r'[^\s]{2,20}街',
        r'[^\s]{2,20}路',
        r'[^\s]{2,20}社区',
        r'[^\s]{2,20}管委会',
        r'[^\s]{2,20}办事处',
        r'[^\s]{2,20}人民政府',
        r'[^\s]{2,20}财政局',
        r'[^\s]{2,20}审计局',
        r'[^\s]{2,20}教育局',
        r'[^\s]{2,20}卫生局',
        r'[^\s]{2,20}建设局',
        r'[^\s]{2,20}交通局',
        r'[^\s]{2,20}农业局',
        r'[^\s]{2,20}林业局',
        r'[^\s]{2,20]水利局',
        r'[^\s]{2,20}国土局',
        r'[^\s]{2,20}规划局',
        r'[^\s]{2,20]环保局',
    ]

    LEGAL_NAME_CLASSIFICATION = {
        '法律': ['法', '法律'],
        '行政法规': ['条例', '办法', '规定', '规范', '标准'],
        '部门规章': ['通知', '决定', '批复', '函', '规则', '细则'],
        '地方性法规': ['省条例', '市规定', '地方性法规'],
        '党内法规': ['准则', '条例', '规定'],
    }

    def __init__(self, use_ml_enhanced: bool = False):
        self.use_ml_enhanced = use_ml_enhanced
        self._compile_patterns()
        self._init_ml_model()

    def _compile_patterns(self):
        self._issue_patterns = [re.compile(p, re.IGNORECASE) for p in self.AUDIT_ISSUE_PATTERNS]
        self._basis_patterns = [re.compile(p, re.IGNORECASE) for p in self.AUDIT_BASIS_PATTERNS]
        self._org_patterns = [re.compile(p, re.IGNORECASE) for p in self.AUDIT_ORG_PATTERNS]

    def _init_ml_model(self):
        self._ml_model = None
        if self.use_ml_enhanced:
            try:
                from transformers import pipeline, AutoModelForTokenClassification, AutoTokenizer
                model_name = "hfl/chinese-roberta-wwm-ext"
                self._tokenizer = AutoTokenizer.from_pretrained(model_name)
                self._ml_model = AutoModelForTokenClassification.from_pretrained(model_name)
                self._ml_ner_pipeline = pipeline("ner", model=self._ml_model, tokenizer=self._tokenizer)
                logger.info("ML-enhanced NER model loaded successfully")
            except Exception as e:
                logger.warning(f"Failed to load ML model, falling back to rule-based: {e}")
                self.use_ml_enhanced = False

    def recognize(self, text: str, use_ml_fallback: bool = True) -> List[AuditEntity]:
        """
        识别文本中的审计实体

        Args:
            text: 输入文本
            use_ml_fallback: 当规则匹配失败时是否使用ML模型

        Returns:
            识别出的实体列表
        """
        if not text or not text.strip():
            return []

        entities = []

        entities.extend(self._recognize_audit_issues(text))
        entities.extend(self._recognize_audit_basis(text))
        entities.extend(self._recognize_audit_orgs(text))

        entities = self._deduplicate_entities(entities)
        entities = self._filter_overlapping_entities(entities)

        if use_ml_fallback and len(entities) == 0 and self.use_ml_enhanced:
            entities.extend(self._ml_recognize(text))

        return entities

    def _recognize_audit_issues(self, text: str) -> List[AuditEntity]:
        entities = []
        seen_positions = set()

        for pattern in self._issue_patterns:
            for match in pattern.finditer(text):
                start, end = match.start(), match.end()
                pos_key = (start, end)

                if pos_key not in seen_positions:
                    seen_positions.add(pos_key)
                    entities.append(AuditEntity(
                        text=match.group(),
                        entity_type=EntityType.AUDIT_ISSUE,
                        start_pos=start,
                        end_pos=end,
                        confidence=0.85,
                        source="rule-based"
                    ))

        return entities

    def _recognize_audit_basis(self, text: str) -> List[AuditEntity]:
        entities = []
        seen_positions = set()

        for pattern in self._basis_patterns:
            for match in pattern.finditer(text):
                start, end = match.start(), match.end()
                matched_text = match.group()

                if len(matched_text) >= 4:
                    pos_key = (start, end)
                    if pos_key not in seen_positions:
                        seen_positions.add(pos_key)

                        category = self._classify_legal_name(matched_text)

                        entities.append(AuditEntity(
                            text=matched_text,
                            entity_type=EntityType.AUDIT_BASIS,
                            start_pos=start,
                            end_pos=end,
                            confidence=0.90,
                            source="rule-based"
                        ))

        return entities

    def _recognize_audit_orgs(self, text: str) -> List[AuditEntity]:
        entities = []
        seen_positions = set()

        org_exclude_keywords = ['本公司', '本医院', '本公司', '贵公司', '该公司',
                                '贵单位', '该单位', '本公司', '本项目', '本工程']

        for pattern in self._org_patterns:
            for match in pattern.finditer(text):
                start, end = match.start(), match.end()
                matched_text = match.group()
                pos_key = (start, end)

                if pos_key not in seen_positions and len(matched_text) >= 3:
                    if not any(kw in matched_text for kw in org_exclude_keywords):
                        seen_positions.add(pos_key)
                        entities.append(AuditEntity(
                            text=matched_text,
                            entity_type=EntityType.AUDIT_ORG,
                            start_pos=start,
                            end_pos=end,
                            confidence=0.80,
                            source="rule-based"
                        ))

        return entities

    def _classify_legal_name(self, legal_name: str) -> str:
        for category, keywords in self.LEGAL_NAME_CLASSIFICATION.items():
            if any(kw in legal_name for kw in keywords):
                return category
        return '其他'

    def _deduplicate_entities(self, entities: List[AuditEntity]) -> List[AuditEntity]:
        seen = {}
        result = []

        for entity in entities:
            key = (entity.text, entity.entity_type)
            if key not in seen:
                seen[key] = entity
                result.append(entity)
            else:
                existing = seen[key]
                if entity.confidence > existing.confidence:
                    seen[key] = entity
                    result[result.index(existing)] = entity

        return result

    def _filter_overlapping_entities(self, entities: List[AuditEntity]) -> List[AuditEntity]:
        if not entities:
            return []

        sorted_entities = sorted(entities, key=lambda e: (e.start_pos, -e.end_pos))

        filtered = []
        last_end = -1

        for entity in sorted_entities:
            if entity.start_pos >= last_end:
                filtered.append(entity)
                last_end = entity.end_pos

        return filtered

    def _ml_recognize(self, text: str) -> List[AuditEntity]:
        try:
            ml_results = self._ml_ner_pipeline(text)
            entities = []

            entity_type_mapping = {
                'B-AUDIT_ISSUE': EntityType.AUDIT_ISSUE,
                'I-AUDIT_ISSUE': EntityType.AUDIT_ISSUE,
                'B-AUDIT_BASIS': EntityType.AUDIT_BASIS,
                'I-AUDIT_BASIS': EntityType.AUDIT_BASIS,
                'B-AUDIT_ORG': EntityType.AUDIT_ORG,
                'I-AUDIT_ORG': EntityType.AUDIT_ORG,
            }

            current_entity = None
            current_text = []
            current_type = None

            for result in ml_results:
                word = result['word']
                entity_label = result['entity']

                if entity_label.startswith('B-'):
                    if current_entity:
                        entities.append(AuditEntity(
                            text=''.join(current_text),
                            entity_type=current_type,
                            start_pos=current_entity['start'],
                            end_pos=current_entity['end'],
                            confidence=current_entity['score'],
                            source="ml-enhanced"
                        ))

                    current_type = entity_type_mapping.get(entity_label, EntityType.AUDIT_ISSUE)
                    current_text = [word]
                    current_entity = {
                        'start': result['start'],
                        'end': result['end'],
                        'score': result['score']
                    }
                elif entity_label.startswith('I-') and current_entity:
                    current_text.append(word)
                    current_entity['end'] = result['end']
                    current_entity['score'] = (current_entity['score'] + result['score']) / 2
                else:
                    if current_entity:
                        entities.append(AuditEntity(
                            text=''.join(current_text),
                            entity_type=current_type,
                            start_pos=current_entity['start'],
                            end_pos=current_entity['end'],
                            confidence=current_entity['score'],
                            source="ml-enhanced"
                        ))
                    current_entity = None
                    current_text = []
                    current_type = None

            if current_entity:
                entities.append(AuditEntity(
                    text=''.join(current_text),
                    entity_type=current_type,
                    start_pos=current_entity['start'],
                    end_pos=current_entity['end'],
                    confidence=current_entity['score'],
                    source="ml-enhanced"
                ))

            return entities

        except Exception as e:
            logger.error(f"ML recognition failed: {e}")
            return []

    def recognize_batch(self, texts: List[str]) -> List[List[AuditEntity]]:
        return [self.recognize(text) for text in texts]

    def get_entity_statistics(self, entities: List[AuditEntity]) -> Dict[str, Any]:
        stats = {
            "total": len(entities),
            "by_type": {
                EntityType.AUDIT_ISSUE.value: 0,
                EntityType.AUDIT_BASIS.value: 0,
                EntityType.AUDIT_ORG.value: 0,
            },
            "by_confidence": {
                "high": 0,
                "medium": 0,
                "low": 0
            },
            "by_source": {
                "rule-based": 0,
                "ml-enhanced": 0
            }
        }

        for entity in entities:
            stats["by_type"][entity.entity_type.value] += 1

            if entity.confidence >= 0.8:
                stats["by_confidence"]["high"] += 1
            elif entity.confidence >= 0.6:
                stats["by_confidence"]["medium"] += 1
            else:
                stats["by_confidence"]["low"] += 1

            stats["by_source"][entity.source] += 1

        return stats


class AuditNERTrainer:
    """
    审计NER模型训练器
    用于训练和评估审计实体识别模型
    """

    def __init__(self, model_dir: Optional[str] = None):
        self.model_dir = model_dir or "app/data/ner_models"
        self.label_list = [
            'O',
            'B-AUDIT_ISSUE', 'I-AUDIT_ISSUE',
            'B-AUDIT_BASIS', 'I-AUDIT_BASIS',
            'B-AUDIT_ORG', 'I-AUDIT_ORG'
        ]
        self.label2id = {label: i for i, label in enumerate(self.label_list)}
        self.id2label = {i: label for i, label in enumerate(self.label_list)}

    def prepare_training_data(
        self,
        texts: List[str],
        entities: List[List[AuditEntity]]
    ) -> List[Dict[str, Any]]:
        training_data = []

        for text, entity_list in zip(texts, entities):
            entity_map = {}
            for entity in entity_list:
                for i in range(entity.start_pos, entity.end_pos):
                    if i not in entity_map:
                        if i == entity.start_pos:
                            prefix = 'B-'
                        else:
                            prefix = 'I-'
                        entity_map[i] = prefix + entity.entity_type.value

            tokens = []
            labels = []

            for i, char in enumerate(text):
                tokens.append(char)
                label = entity_map.get(i, 'O')
                labels.append(label)

            if any(label != 'O' for label in labels):
                training_data.append({
                    "text": text,
                    "tokens": tokens,
                    "labels": labels
                })

        return training_data

    def compute_metrics(self, predictions: List[List[str]], references: List[List[str]]) -> Dict[str, float]:
        from sklearn.metrics import precision_recall_fscore_support, accuracy_score, classification_report

        flat_preds = [p for seq in predictions for p in seq]
        flat_refs = [r for seq in references for r in seq]

        accuracy = accuracy_score(flat_refs, flat_preds)

        relevant_labels = [l for l in self.label_list if l != 'O']
        precision, recall, f1, support = precision_recall_fscore_support(
            flat_refs, flat_preds,
            labels=relevant_labels,
            average='weighted',
            zero_division=0
        )

        entity_types = ['AUDIT_ISSUE', 'AUDIT_BASIS', 'AUDIT_ORG']
        type_metrics = {}

        for et in entity_types:
            b_label = f'B-{et}'
            i_label = f'I-{et}'
            et_labels = [b_label, i_label]

            et_precision, et_recall, et_f1, _ = precision_recall_fscore_support(
                flat_refs, flat_preds,
                labels=et_labels,
                average='micro',
                zero_division=0
            )

            type_metrics[et] = {
                "precision": et_precision,
                "recall": et_recall,
                "f1": et_f1
            }

        return {
            "accuracy": accuracy,
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "per_entity_type": type_metrics,
            "classification_report": classification_report(flat_refs, flat_preds, labels=relevant_labels, zero_division=0)
        }


audit_ner_engine = AuditNEREngine(use_ml_enhanced=False)
audit_ner_trainer = AuditNERTrainer()
