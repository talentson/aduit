"""句子层审计任务服务 - 实现NER、关系分类、短语分类"""

import json
import re
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum

from app.core.logger import logger


class EntityType(str, Enum):
    """审计实体类型"""
    AUDIT_ISSUE = "audit_issue"
    ORG = "ORG"
    AUDIT_BASIS = "audit_basis"
    AMOUNT = "amount"
    DATE = "date"
    PERSON = "person"


class RelationType(str, Enum):
    """审计实体关系类型"""
    VIOLATION_BASIS = "违规依据"
    AUDIT_TARGET = "审计对象"
    PENALTY_BASIS = "处罚依据"
    RECTIFICATION = "整改措施"
    RELATED_PARTY = "关联方"


@dataclass
class AuditEntity:
    """审计实体"""
    name: str
    entity_type: str
    start_pos: int = 0
    end_pos: int = 0
    confidence: float = 1.0


@dataclass
class AuditRelation:
    """审计实体关系"""
    entity1: str
    entity2: str
    relation_type: str
    confidence: float = 1.0


@dataclass
class SentenceLayerResult:
    """句子层任务结果"""
    task_type: str
    entities: List[AuditEntity] = field(default_factory=list)
    relations: List[AuditRelation] = field(default_factory=list)
    classifications: List[Dict[str, Any]] = field(default_factory=list)
    raw_response: str = ""


class SentenceLayerService:
    """句子层审计任务服务"""

    ENTITY_PATTERNS = {
        EntityType.AMOUNT: r'(\d[\d,]*\.?\d*)\s*(?:元|万元|亿元)',
        EntityType.DATE: r'\d{4}[-/年]\d{1,2}[-/月]\d{1,2}[日]?',
        EntityType.ORG: r'(?:公司|单位|部门|局|厅|处|委|办|中心|机构)(?:[^\s，。]{0,10})',
    }

    AUDIT_ISSUE_KEYWORDS = [
        "违规", "挪用", "侵占", "虚列", "套取", "截留", "私设小金库",
        "超标准", "超范围", "未按规定", "擅自", "违反"
    ]

    LAW_KEYWORDS = [
        "法", "条例", "规定", "办法", "细则", "准则", "制度"
    ]

    def __init__(self, llm_service=None):
        self.llm = llm_service

    async def extract_entities(self, text: str) -> List[AuditEntity]:
        """提取审计实体"""
        entities = []

        for entity_type, pattern in self.ENTITY_PATTERNS.items():
            matches = re.finditer(pattern, text)
            for match in matches:
                entities.append(AuditEntity(
                    name=match.group(0),
                    entity_type=entity_type.value,
                    start_pos=match.start(),
                    end_pos=match.end()
                ))

        for keyword in self.AUDIT_ISSUE_KEYWORDS:
            pos = text.find(keyword)
            if pos != -1:
                context = text[max(0, pos-10):min(len(text), pos+len(keyword)+10)]
                entities.append(AuditEntity(
                    name=keyword,
                    entity_type=EntityType.AUDIT_ISSUE.value,
                    start_pos=pos,
                    end_pos=pos + len(keyword)
                ))

        if self.llm:
            llm_entities = await self._extract_with_llm(text)
            entities.extend(llm_entities)

        return self._deduplicate_entities(entities)

    async def _extract_with_llm(self, text: str) -> List[AuditEntity]:
        """使用LLM提取实体"""
        prompt = f"""文本: {text}

在上面的文本中，请完成命名实体识别任务，即识别代表审计疑点('audit_issue')、机构('ORG')、审计法律法规('audit_basis')三类实体类型的实体名称。
答案应遵循格式: '实体名称, 实体类型'
"""

        try:
            response = await self.llm.chat([{"role": "user", "content": prompt}])
            return self._parse_llm_entities(response)
        except Exception as e:
            logger.error(f"LLM实体提取失败: {e}")
            return []

    def _parse_llm_entities(self, response: str) -> List[AuditEntity]:
        """解析LLM返回的实体"""
        entities = []
        lines = response.strip().split('\n')

        for line in lines:
            parts = line.strip().split(',')
            if len(parts) == 2:
                name = parts[0].strip()
                entity_type = parts[1].strip()
                if name and entity_type:
                    entities.append(AuditEntity(
                        name=name,
                        entity_type=entity_type
                    ))

        return entities

    def _deduplicate_entities(self, entities: List[AuditEntity]) -> List[AuditEntity]:
        """去重实体"""
        seen = set()
        unique = []

        for entity in entities:
            key = (entity.name, entity.entity_type)
            if key not in seen:
                seen.add(key)
                unique.append(entity)

        return unique

    async def classify_relation(
        self,
        text: str,
        entity1: str,
        entity2: str
    ) -> AuditRelation:
        """分类实体关系"""
        relation_types = [rt.value for rt in RelationType]

        prompt = f"""给定以下实体对和句子，请判断它们之间的关系。
句子: {text}
实体1: {entity1}
实体2: {entity2}
关系类别: {', '.join(relation_types)}
请从上述类别中选择最合适的关系。"""

        if self.llm:
            try:
                response = await self.llm.chat([{"role": "user", "content": prompt}])
                relation_type = self._parse_relation_response(response, relation_types)
                return AuditRelation(
                    entity1=entity1,
                    entity2=entity2,
                    relation_type=relation_type
                )
            except Exception as e:
                logger.error(f"关系分类失败: {e}")

        return AuditRelation(
            entity1=entity1,
            entity2=entity2,
            relation_type=RelationType.RELATED_PARTY.value
        )

    def _parse_relation_response(self, response: str, valid_types: List[str]) -> str:
        """解析关系分类响应"""
        for rt in valid_types:
            if rt in response:
                return rt
        return valid_types[-1]

    async def classify_phrase(
        self,
        phrase: str,
        categories: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """短语分类"""
        if categories is None:
            categories = ["审计问题", "审计依据", "审计对象", "审计程序", "审计结论"]

        for category in ["审计依据", "法规"]:
            if any(kw in phrase for kw in self.LAW_KEYWORDS):
                return {"phrase": phrase, "category": "审计依据", "confidence": 0.8}

        for keyword in self.AUDIT_ISSUE_KEYWORDS:
            if keyword in phrase:
                return {"phrase": phrase, "category": "审计问题", "confidence": 0.8}

        if self.llm:
            prompt = f"""请将以下审计短语分类到正确的类别中。
短语: {phrase}
类别选项: {', '.join(categories)}
请输出最合适的类别名称。"""

            try:
                response = await self.llm.chat([{"role": "user", "content": prompt}])
                for cat in categories:
                    if cat in response:
                        return {"phrase": phrase, "category": cat, "confidence": 0.9}
            except Exception as e:
                logger.error(f"短语分类失败: {e}")

        return {"phrase": phrase, "category": categories[0], "confidence": 0.5}

    async def process(self, text: str, task_type: str = "all") -> SentenceLayerResult:
        """处理句子层任务"""
        result = SentenceLayerResult(task_type=task_type)

        if task_type in ["all", "ner"]:
            result.entities = await self.extract_entities(text)

        if task_type in ["all", "relation"] and len(result.entities) >= 2:
            entity_names = [e.name for e in result.entities[:2]]
            relation = await self.classify_relation(text, entity_names[0], entity_names[1])
            result.relations.append(relation)

        if task_type in ["all", "phrase"]:
            for entity in result.entities[:5]:
                classification = await self.classify_phrase(entity.name)
                result.classifications.append(classification)

        return result


def create_sentence_layer_service(llm_service=None) -> SentenceLayerService:
    """创建句子层服务实例"""
    return SentenceLayerService(llm_service)
