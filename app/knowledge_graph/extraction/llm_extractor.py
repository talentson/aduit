import json
from typing import List, Dict, Any, Optional
from app.knowledge_graph.models import Entity, Relation, EntityType, RelationType
from app.knowledge_graph.extraction.base import ExtractionStrategy


class LLMExtractor(ExtractionStrategy):
    strategy_name = "llm"

    def __init__(self, model: str = "qwen2.5:3b", base_url: str = "http://localhost:11434"):
        self.model = model
        self.base_url = base_url

    def extract_entities(self, text: str, context: Optional[Dict[str, Any]] = None) -> List[Entity]:
        prompt = self._build_entity_prompt(text)
        response = self._call_ollama(prompt)
        return self._parse_entity_response(response)

    def extract_relations(self, text: str, entities: List[Entity],
                          context: Optional[Dict[str, Any]] = None) -> List[Relation]:
        entities_json = [{"name": e.name, "entity_type": e.entity_type.value} for e in entities]
        prompt = self._build_relation_prompt(text, json.dumps(entities_json, ensure_ascii=False))
        response = self._call_ollama(prompt)
        return self._parse_relation_response(response, entities)

    def _call_ollama(self, prompt: str) -> str:
        try:
            from ollama import chat
            response = chat(model=self.model, messages=[{"role": "user", "content": prompt}])
            return response.get("message", {}).get("content", "")
        except ImportError:
            raise RuntimeError("ollama package not installed. Run: pip install ollama")
        except Exception as e:
            raise RuntimeError(f"Ollama LLM call failed: {e}")

    def _build_entity_prompt(self, text: str) -> str:
        entity_defs = "\n".join([
            "- 人员：涉及的个人（姓名、职务、角色）",
            "- 组织：机关单位、公司、部门、机构",
            "- 金额：涉及的具体金额数值",
            "- 时间：日期、时间段、关键时间节点",
            "- 地点：省、市、县、区等地理信息",
            "- 文件：通知、规定、办法、合同、报告等",
            "- 违规类型：虚列支出、截留、挪用、套取、骗取、围标串标等",
            "- 法规：审计法、预算法、会计法等",
        ])
        return f"""你是一个审计领域的知识图谱构建专家。请从以下审计文本中提取所有实体。

## 实体类型定义
{entity_defs}

## 规则
1. 只提取审计文本中明确出现的实体，不要臆造
2. 同一个实体如果多次出现，只需要列出一次
3. 如果有否定表述（"不存在"、"没有发现"），不要提取为违规

## 输出格式
请严格按照以下JSON格式输出，不要输出任何其他内容：
{{"entities": [{{"name": "实体名称", "entity_type": "类型", "confidence": 0.95}}]}}

## 待分析文本
{text}"""

    def _build_relation_prompt(self, text: str, entities_json: str) -> str:
        return f"""你是一个审计领域的知识图谱关系分析专家。以下是已识别出的实体列表和原始文本，请分析实体之间的关系。

## 关系类型定义
- 属于：组织归属关系
- 违反：违规关系
- 依据：依据关系
- 资金流向：资金转移关系
- 相关：一般关联关系

## 已识别实体
{entities_json}

## 规则
1. 只提取实体列表中存在的实体之间的关系
2. 关系方向要正确

## 输出格式
{{"relations": [{{"source_name": "源实体名称", "target_name": "目标实体名称", "relation_type": "关系类型", "confidence": 0.85}}]}}

## 原始文本
{text}"""

    def _parse_entity_response(self, response: str) -> List[Entity]:
        try:
            if "```json" in response:
                response = response.split("```json")[1].split("```")[0]
            elif "```" in response:
                response = response.split("```")[1].split("```")[0]
            data = json.loads(response.strip())
            entities = []
            for item in data.get("entities", []):
                entity_type_str = item.get("entity_type", "自定义")
                try:
                    entity_type = EntityType(entity_type_str)
                except ValueError:
                    entity_type = EntityType.CUSTOM
                entity = Entity(
                    id=Entity.generate_id(item["name"], entity_type.value),
                    name=item["name"],
                    entity_type=entity_type,
                    confidence=item.get("confidence", 0.85),
                    source="llm",
                )
                entities.append(entity)
            return entities
        except (json.JSONDecodeError, KeyError, IndexError):
            return []

    def _parse_relation_response(self, response: str, entities_list: List[Entity]) -> List[Relation]:
        try:
            if "```json" in response:
                response = response.split("```json")[1].split("```")[0]
            elif "```" in response:
                response = response.split("```")[1].split("```")[0]
            data = json.loads(response.strip())
            name_to_id = {e.name: e.id for e in entities_list}
            relations = []
            for item in data.get("relations", []):
                source_name = item.get("source_name", "")
                target_name = item.get("target_name", "")
                source_id = name_to_id.get(source_name)
                target_id = name_to_id.get(target_name)
                if not source_id or not target_id:
                    continue
                rel_type_str = item.get("relation_type", "相关")
                try:
                    rel_type = RelationType(rel_type_str)
                except ValueError:
                    rel_type = RelationType.RELATED_TO
                relation = Relation(
                    id=Relation.generate_id(source_id, target_id, rel_type.value),
                    source_id=source_id,
                    target_id=target_id,
                    relation_type=rel_type,
                    confidence=item.get("confidence", 0.8),
                    source="llm",
                )
                relations.append(relation)
            return relations
        except (json.JSONDecodeError, KeyError, IndexError):
            return []