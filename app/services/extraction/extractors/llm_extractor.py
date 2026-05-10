import json
from typing import List, Optional
from app.services.extraction.base import EntityExtractor, Entity, EntityType, ExtractionContext
from app.core.logger import logger


class LLMExtractor(EntityExtractor):
    @property
    def name(self) -> str:
        return "llm"

    async def extract(self, text: str, context: Optional[ExtractionContext] = None) -> List[Entity]:
        try:
            from app.services.llm.manager import llm_manager
            prompt = self._build_prompt(text, context)
            response = await llm_manager.generate(prompt)
            return self._parse_response(response, text)
        except ImportError:
            logger.debug("llm_manager not available, LLM extraction skipped")
        except Exception as e:
            logger.error(f"LLM extraction failed: {e}")
        return []

    def _build_prompt(self, text: str, context: Optional[ExtractionContext]) -> str:
        return f"""你是一个专业的审计实体提取工具。请从以下文本中提取审计相关实体。

文本：
{text[:4000]}

请提取以下类型的实体并以 JSON 格式返回：
- regulation_article: 法规条款
- amount: 金额
- date: 日期
- person: 人名
- organization: 机构/单位名
- violation: 违规事项
- legal_basis: 法律依据
- evidence: 证据材料
- risk_level: 风险等级

返回格式：{{"entities": [{{"type": "...", "text": "...", "start": 0, "end": 0, "confidence": 0.95}}]}}
只返回JSON，不要其他文字。"""

    def _parse_response(self, response: str, original_text: str) -> List[Entity]:
        try:
            data = json.loads(response)
        except json.JSONDecodeError:
            import re
            match = re.search(r'\{.*\}', response, re.DOTALL)
            if match:
                try:
                    data = json.loads(match.group())
                except json.JSONDecodeError:
                    return []
            else:
                return []
        entities = []
        for item in data.get("entities", []):
            try:
                entity_type = EntityType(item.get("type", "other"))
            except ValueError:
                entity_type = EntityType.OTHER
            ent_text = item.get("text", "")
            entities.append(Entity(
                text=ent_text,
                entity_type=entity_type,
                start=item.get("start", original_text.find(ent_text) if ent_text else 0),
                end=item.get("end", original_text.find(ent_text) + len(ent_text) if ent_text else 0),
                confidence=float(item.get("confidence", 0.9)),
                source="llm",
            ))
        return entities