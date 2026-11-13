"""知识图谱实体关系提取服务 - 使用LLM进行结构化抽取。

核心功能:
  - GraphExtractor: 使用LLM从文本中提取实体和关系
  - 多轮提取策略: 先提取实体,再基于实体提取关系
  - LLM不可用时降级为基于规则的正则提取
  - 模糊匹配实体去重与合并
  - 图谱质量验证(validate_graph_quality)
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any

from app.core.logging import get_logger

logger = get_logger("audit.graph_extractor")

# ────────────── 实体/关系类型定义 ──────────────

ENTITY_TYPES: dict[str, str] = {
    "person": "人物（领导干部、责任人、财务人员、审批人等）",
    "organization": "机构/单位（被审计单位、部门、公司、政府机关、财政局、审计组等）",
    "amount": "金额（资金数额、预算金额、支出金额、违规金额等）",
    "date": "时间/日期（审计期间、发生时间、整改期限等）",
    "regulation": "法规条款（《审计法》《预算法》《会计法》《财政违法行为处罚处分条例》等法规）",
    "project": "审计项目（审计项目名称、项目编号）",
    "account": "会计科目（预算支出、事业收入、其他应付款、固定资产等）",
    "document": "审计文书/凭证（凭证、发票、合同、报告、账本、报表等）",
    "issue": "审计问题（违规问题、管理缺陷、风险点、问题定性）",
    "fund": "资金项目（专项资金、项目资金、补贴资金、财政资金等）",
}

RELATION_TYPES: dict[str, str] = {
    "belongs_to": "隶属/属于",
    "audits": "审计/检查",
    "involves": "涉及/包含",
    "violates": "违反/违规",
    "reports_to": "汇报/隶属",
    "manages": "管理/负责",
    "transfers": "资金往来/拨付",
    "refers": "引用/依据",
    "occurs_at": "发生于/时间",
    "relates_to": "关联/相关",
    "approved_by": "审批/签字",
    "responsible_for": "负责/主管",
    "funded_to": "拨付至/资金流向",
    "regulated_by": "依据/规范",
    "found_in": "发现于/来源于",
    "causes": "导致/造成",
    "similar_to": "相似/同类",
}

# ────────────── LLM提示词 ──────────────

_ENTITY_PROMPT = """你是一位资深审计知识图谱专家，精通审计业务和相关法规。请从以下审计文档文本中全面、准确地识别所有实体。

实体类型包括（请重点识别审计领域相关实体）:
{entity_type_desc}

识别原则:
1. 尽可能全面地提取所有相关实体，不要遗漏
2. 机构名称要完整（如"XX市财政局"不要只提取"财政局"）
3. 金额实体要提取具体数字和单位（如"500万元"）
4. 法规引用要完整包含书名号（如《中华人民共和国审计法》）
5. 审计问题要提取具体的问题描述短语
6. 凭证文书要提取具体类型（如"记账凭证"、"采购合同"）
7. 资金项目要提取具体的资金名称（如"扶贫专项资金"）

输出格式:
返回JSON数组，每个元素包含:
- name: 实体名称（原文中出现的原始名称）
- type: 实体类型key
- description: 实体的简要描述或上下文说明（一句话）
- confidence: 置信度（0-1，越确定越接近1）

只返回JSON数组，不要任何其他解释说明或markdown标记。

审计文档文本:
{text}"""

_RELATION_PROMPT = """你是一位资深审计知识图谱专家。基于以下已识别的实体列表，请仔细阅读文档文本，提取实体之间存在的明确关系。

关系类型包括:
{relation_type_desc}

已识别的实体列表:
{entities_desc}

提取原则:
1. 只提取文本中有明确证据支持的关系，不要臆测
2. 关系描述要具体说明关系的性质
3. 重点关注: 谁负责什么、什么单位违反了什么法规、资金流向哪里、问题出在哪里、什么依据什么法规
4. source和target必须严格使用上面实体列表中已有的准确名称

输出格式:
返回JSON数组，每个元素包含:
- source: 源实体名称（必须是列表中已有的）
- target: 目标实体名称（必须是列表中已有的）
- relation_type: 关系类型key
- description: 关系的具体描述（说明两个实体是如何关联的）
- confidence: 置信度（0-1）

只返回JSON数组，不要任何其他解释说明或markdown标记。

审计文档文本:
{text}"""

# ────────────── 正则提取规则(降级方案) ──────────────

# 金额正则: 数字+万元/元/千元等
_AMOUNT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(万元|千元|元|圆|亿)")
# 日期正则: YYYY年MM月DD日 / YYYY-MM-DD / YYYY.MM.DD / YYYY年MM月
_DATE_RE = re.compile(
    r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})?\s*[日号]?"
    r"|(\d{4})[-./](\d{1,2})[-./](\d{1,2})"
)
# 法规名称正则: 《名称》
_LAW_BOOK_RE = re.compile(r"[《\u300A\u300C](.{2,40}?)[》\u300B\u300D]")
# 机构名关键词后缀(用于匹配XX局/XX厅等)
_ORG_SUFFIXES = ("审计署", "财政局", "发改委", "建设局", "交通局", "教育局", "卫健委", "民政局", "中心", "公司", "集团", "院所")
# 机构名单字后缀(需要前文不是动词/介词)
_ORG_SINGLE_SUFFIXES = ("局", "厅", "处", "委", "办")
# 不应作为机构名开头的字(动词/介词/连词等)
_ORG_PREFIX_BLACKLIST = {"对", "被", "将", "由", "在", "向", "从", "到", "与", "和", "及", "的", "了", "是", "有", "使", "让", "给", "把", "该", "此", "发现", "涉及", "经", "按", "据"}
# 人员标识: XX长/XX主任/XX经理
_PERSON_RE = re.compile(r"([\u4e00-\u9fa5]{2,4})(局长|厅长|处长|主任|经理|负责人|主管|科长|股长|队长)")


# ────────────── 数据类 ──────────────

@dataclass
class ExtractionResult:
    """提取结果。"""

    entities: list[dict[str, Any]] = field(default_factory=list)
    relations: list[dict[str, Any]] = field(default_factory=list)
    source: str = ""
    method: str = ""  # "llm" | "llm:mock" | "mock" | "rule" | "hybrid" | "empty"
    # N111：走 LLM 路径时用的 provider 身份（`provider_name`）。为空 = 不知道该问谁。
    # 为什么不把 provider 拼进 `method` 当唯一真相：`method` 的消费方（`api/graph.py`）
    # 只关心“算不算大模型抽取”，两列分开才能既说清来源又不拆判据。
    provider: str = ""
    duration_ms: int = 0


# ────────────── 核心类 ──────────────


class GraphExtractor:
    """使用LLM从文本中提取实体和关系。

    提取策略:
      1. 第一轮: 提取所有实体
      2. 第二轮: 基于已识别实体提取关系
      3. 合并结果,去重

    LLM不可用时降级为基于规则的正则提取。
    """

    def __init__(self, llm_provider: Any = None) -> None:
        self.llm = llm_provider

    async def extract(self, text: str, source: str = "") -> ExtractionResult:
        """从文本提取实体和关系。

        使用多轮提取策略:
        1. 第一轮: 提取所有实体
        2. 第二轮: 提取实体间关系
        3. 合并结果,去重
        """
        start = time.time()
        if not text or not text.strip():
            return ExtractionResult(source=source, method="empty")

        # 尝试LLM提取
        if self.llm is not None:
            provider_name = str(getattr(self.llm, "provider_name", "") or "").strip().lower()
            try:
                entities = await self._extract_entities(text)
                relations = await self._extract_relations(text, entities)
                # 去重
                entities = self.deduplicate_entities(entities)
                relations = self.deduplicate_relations(relations)
                elapsed = int((time.time() - start) * 1000)
                # N111：`MockProvider` 的正则命中 **不是** 模型推理。修前无论 provider 是谁
                # 都写 `method="llm"`，于是一个 canned 正则产物会被 `api/graph.py` 计进
                # `llm_extracted`（同一函数里 `bid_review.py:30` 的口径明确写“绝不伪造成 llm”）。
                # 这里只改标签不改结果：provider 是 mock 就如实写 `mock`，其余写 `llm`。
                method = "mock" if provider_name == "mock" else "llm"
                return ExtractionResult(
                    entities=entities,
                    relations=relations,
                    source=source,
                    method=method,
                    provider=provider_name,
                    duration_ms=elapsed,
                )
            except Exception as e:
                logger.warning("LLM提取失败,降级为规则提取: %s", e)

        # 降级: 基于规则的正则提取
        entities = self._rule_extract_entities(text)
        relations = self._rule_extract_relations(text, entities)
        entities = self.deduplicate_entities(entities)
        relations = self.deduplicate_relations(relations)
        elapsed = int((time.time() - start) * 1000)
        return ExtractionResult(
            entities=entities,
            relations=relations,
            source=source,
            method="rule",
            duration_ms=elapsed,
        )

    async def _extract_entities(self, text: str) -> list[dict]:
        """LLM提取实体,返回 [{name, type, description, confidence}]。"""
        entity_type_desc = "\n".join(f"  - {k}: {v}" for k, v in ENTITY_TYPES.items())
        prompt = _ENTITY_PROMPT.format(
            entity_type_desc=entity_type_desc,
            text=text[:6000],
        )
        messages = [
            {"role": "system", "content": "你是一个精确的知识图谱实体抽取系统,只返回JSON。"},
            {"role": "user", "content": prompt},
        ]
        response = await self.llm.chat(messages, temperature=0.1)
        return self._parse_json_list(response)

    async def _extract_relations(self, text: str, entities: list[dict]) -> list[dict]:
        """LLM提取关系,返回 [{source, target, relation_type, description, confidence}]。"""
        if not entities:
            return []
        relation_type_desc = "\n".join(f"  - {k}: {v}" for k, v in RELATION_TYPES.items())
        entities_desc = "\n".join(
            f"  - {e.get('name', '')} ({e.get('type', '')})"
            for e in entities[:50]
        )
        prompt = _RELATION_PROMPT.format(
            relation_type_desc=relation_type_desc,
            entities_desc=entities_desc,
            text=text[:6000],
        )
        messages = [
            {"role": "system", "content": "你是一个精确的知识图谱关系抽取系统,只返回JSON。"},
            {"role": "user", "content": prompt},
        ]
        response = await self.llm.chat(messages, temperature=0.1)
        return self._parse_json_list(response)

    # ────────────── 规则提取(降级方案) ──────────────

    def _rule_extract_entities(self, text: str) -> list[dict]:
        """基于正则的实体提取,在LLM不可用时使用。"""
        entities: list[dict] = []
        seen: set[str] = set()

        # 提取金额
        for m in _AMOUNT_RE.finditer(text):
            amount_str = f"{m.group(1)}{m.group(2)}"
            key = f"amount:{amount_str}"
            if key not in seen:
                seen.add(key)
                entities.append({
                    "name": amount_str,
                    "type": "amount",
                    "description": f"金额: {amount_str}",
                    "confidence": 0.9,
                })

        # 提取日期
        for m in _DATE_RE.finditer(text):
            if m.group(1):
                date_str = f"{m.group(1)}年{m.group(2)}月"
                if m.group(3):
                    date_str += f"{m.group(3)}日"
            else:
                date_str = f"{m.group(4)}-{m.group(5)}-{m.group(6)}"
            key = f"date:{date_str}"
            if key not in seen:
                seen.add(key)
                entities.append({
                    "name": date_str,
                    "type": "date",
                    "description": f"日期: {date_str}",
                    "confidence": 0.9,
                })

        # 提取法规
        for m in _LAW_BOOK_RE.finditer(text):
            law_name = m.group(1).strip()
            key = f"regulation:{law_name}"
            if key not in seen and 2 < len(law_name) < 40:
                seen.add(key)
                entities.append({
                    "name": law_name,
                    "type": "regulation",
                    "description": f"法规: {law_name}",
                    "confidence": 0.85,
                })

        # 提取机构名
        # 先匹配长后缀(如审计署、财政局等),使用负向前瞻排除跨子句匹配
        for suffix in _ORG_SUFFIXES:
            # 要求机构名内不包含"对/被/将/由"等介词/动词
            pattern = re.compile(
                rf"([\u4e00-\u9fa5]{{2,10}}{re.escape(suffix)})"
            )
            for m in pattern.finditer(text):
                org_name = m.group(1)
                # 排除含介词/动词的跨子句匹配
                if any(p in org_name for p in ("对", "被", "将", "由", "向", "从", "到", "给", "把")):
                    continue
                if any(org_name.startswith(p) for p in _ORG_PREFIX_BLACKLIST):
                    continue
                key = f"org:{org_name}"
                if key not in seen:
                    seen.add(key)
                    entities.append({
                        "name": org_name,
                        "type": "organization",
                        "description": f"机构: {org_name}",
                        "confidence": 0.75,
                    })
        # 再匹配单字后缀(局/厅/处/委/办),要求前面是中文字符而非动词
        for suffix in _ORG_SINGLE_SUFFIXES:
            pattern = re.compile(rf"([\u4e00-\u9fa5]{{2,8}}{re.escape(suffix)})")
            for m in pattern.finditer(text):
                org_name = m.group(1)
                # 排除含介词/动词的跨子句匹配
                if any(p in org_name for p in ("对", "被", "将", "由", "向", "从", "到", "给", "把")):
                    continue
                if any(org_name.startswith(p) for p in _ORG_PREFIX_BLACKLIST):
                    continue
                # 跳过过短的匹配(如"该局")
                if len(org_name) < 3:
                    continue
                # 单字后缀需要更严格的检查: 名称不应是法规条文的一部分
                # 如"财政违法行为处罚处"实际是法规条款,不是机构
                if any(org_name.endswith(t) for t in ("行为", "办法", "规定", "条例", "处罚处")):
                    continue
                key = f"org:{org_name}"
                if key not in seen:
                    seen.add(key)
                    entities.append({
                        "name": org_name,
                        "type": "organization",
                        "description": f"机构: {org_name}",
                        "confidence": 0.65,
                    })

        # 提取人员
        for m in _PERSON_RE.finditer(text):
            person_name = m.group(1) + m.group(2)
            key = f"person:{person_name}"
            if key not in seen:
                seen.add(key)
                entities.append({
                    "name": person_name,
                    "type": "person",
                    "description": f"人员: {person_name}",
                    "confidence": 0.65,
                })

        return entities

    def _rule_extract_relations(self, text: str, entities: list[dict]) -> list[dict]:
        """基于规则的简单关系提取。"""
        relations: list[dict] = []
        {e["name"]: e for e in entities}

        # 法规 → 引用关系: 提及法规的实体自动关联
        regulations = [e for e in entities if e["type"] == "regulation"]
        orgs = [e for e in entities if e["type"] == "organization"]
        amounts = [e for e in entities if e["type"] == "amount"]
        projects = [e for e in entities if e["type"] == "project"]
        persons = [e for e in entities if e["type"] == "person"]

        # 机构 → 审计/隶属关系
        for org in orgs:
            for proj in projects:
                relations.append({
                    "source": org["name"],
                    "target": proj["name"],
                    "relation_type": "audits",
                    "description": f"{org['name']}审计{proj['name']}",
                    "confidence": 0.5,
                })

        # 人员 → 隶属机构
        for person in persons:
            for org in orgs:
                relations.append({
                    "source": person["name"],
                    "target": org["name"],
                    "relation_type": "belongs_to",
                    "description": f"{person['name']}隶属{org['name']}",
                    "confidence": 0.4,
                })

        # 金额 → 涉及关系(金额与最近的机构/项目)
        for amt in amounts:
            targets = orgs[:1] or projects[:1]
            for target in targets:
                relations.append({
                    "source": target["name"],
                    "target": amt["name"],
                    "relation_type": "involves",
                    "description": f"{target['name']}涉及金额{amt['name']}",
                    "confidence": 0.4,
                })

        # 法规 → 引用关系
        for reg in regulations:
            for org in orgs:
                relations.append({
                    "source": org["name"],
                    "target": reg["name"],
                    "relation_type": "refers",
                    "description": f"{org['name']}引用{reg['name']}",
                    "confidence": 0.4,
                })

        return relations

    # ────────────── 实体去重 ──────────────

    def deduplicate_entities(self, entities: list[dict]) -> list[dict]:
        """实体去重: 相同名称+类型合并,保留高confidence的描述。

        去重策略:
          1. 同名同类型: 直接合并
          2. 名称相似度>0.8: 合并(模糊匹配)
          3. 合并时保留confidence最高的描述
        """
        if not entities:
            return []

        merged: list[dict] = []
        used: set[int] = set()  # 已合并的索引

        for i, ent in enumerate(entities):
            if i in used:
                continue
            current = dict(ent)
            for j in range(i + 1, len(entities)):
                if j in used:
                    continue
                other = entities[j]
                if self._fuzzy_match_entities(current, other):
                    # 合并: 保留高confidence的描述
                    if (other.get("confidence", 0) or 0) > (current.get("confidence", 0) or 0):
                        current["description"] = other.get("description", current.get("description", ""))
                        current["confidence"] = other.get("confidence", current.get("confidence", 0))
                    used.add(j)
            merged.append(current)

        return merged

    def _fuzzy_match_entities(self, a: dict, b: dict) -> bool:
        """判断两个实体是否应合并。

        规则:
          - 同名同类型: 直接合并
          - 名称相似度>0.8 且同类型: 合并
        """
        if a.get("type") != b.get("type"):
            return False
        name_a = (a.get("name") or "").strip()
        name_b = (b.get("name") or "").strip()
        if not name_a or not name_b:
            return False
        # 同名
        if name_a == name_b:
            return True
        # 模糊匹配: Jaccard相似度或编辑距离
        similarity = self._compute_similarity(name_a, name_b)
        return similarity > 0.8

    @staticmethod
    def _compute_similarity(a: str, b: str) -> float:
        """计算两个字符串的相似度(使用SequenceMatcher,即编辑距离的变体)。"""
        return SequenceMatcher(None, a, b).ratio()

    # ────────────── 关系去重 ──────────────

    def deduplicate_relations(self, relations: list[dict]) -> list[dict]:
        """关系去重: 相同source+target+type合并。"""
        if not relations:
            return []

        seen: dict[str, dict] = {}
        for rel in relations:
            key = (
                f"{(rel.get('source') or '').strip()}"
                f"::{(rel.get('target') or '').strip()}"
                f"::{rel.get('relation_type', '')}"
            )
            if key in seen:
                existing = seen[key]
                # 保留高confidence
                if (rel.get("confidence", 0) or 0) > (existing.get("confidence", 0) or 0):
                    existing["description"] = rel.get("description", existing.get("description", ""))
                    existing["confidence"] = rel.get("confidence", existing.get("confidence", 0))
            else:
                seen[key] = dict(rel)

        return list(seen.values())

    # ────────────── JSON解析 ──────────────

    @staticmethod
    def _parse_json_list(text: str) -> list[dict]:
        """解析LLM返回的JSON数组,容忍markdown代码块包裹。"""
        if not text:
            return []
        # 去除markdown代码块包裹
        cleaned = text.strip()
        if cleaned.startswith("```"):
            # 移除开头的 ```json 或 ```
            first_newline = cleaned.find("\n")
            if first_newline != -1:
                cleaned = cleaned[first_newline + 1:]
            # 移除结尾的 ```
            if cleaned.endswith("```"):
                cleaned = cleaned[:-3]
            cleaned = cleaned.strip()
        try:
            parsed = json.loads(cleaned)
            if isinstance(parsed, list):
                return [item for item in parsed if isinstance(item, dict)]
            return []
        except json.JSONDecodeError:
            # 尝试提取JSON数组部分
            start = cleaned.find("[")
            end = cleaned.rfind("]")
            if start != -1 and end != -1 and end > start:
                try:
                    parsed = json.loads(cleaned[start:end + 1])
                    if isinstance(parsed, list):
                        return [item for item in parsed if isinstance(item, dict)]
                except json.JSONDecodeError:
                    pass
            logger.warning("LLM返回的JSON解析失败: %s...", text[:100])
            return []


# ────────────── 图谱质量验证 ──────────────


def validate_graph_quality(entities: list[dict], relations: list[dict]) -> dict:
    """验证图谱质量。

    返回:
      {
        "total_entities": N,
        "total_relations": N,
        "orphan_ratio": 0.X,  # 孤立实体比例
        "relation_type_distribution": {...},
        "low_confidence_count": N,  # confidence < 0.5 的数量
        "quality_score": 0.X,  # 总体质量分 0-1
        "issues": ["孤立实体比例过高", ...]  # 问题描述
      }
    """
    total_entities = len(entities)
    total_relations = len(relations)

    if total_entities == 0:
        return {
            "total_entities": 0,
            "total_relations": 0,
            "orphan_ratio": 0.0,
            "relation_type_distribution": {},
            "low_confidence_count": 0,
            "quality_score": 0.0,
            "issues": ["图谱为空,无任何实体"],
        }

    connected_names = _collect_connected_entity_names(relations)
    orphan_ratio = _calculate_orphan_ratio(entities, connected_names, total_entities)
    rel_type_dist = _count_type_distribution(relations, "relation_type")
    entity_type_dist = _count_type_distribution(entities, "type")
    low_confidence_count = _count_low_confidence_items(entities, relations)
    issues = _collect_quality_issues(orphan_ratio, rel_type_dist, low_confidence_count, entity_type_dist, total_entities, total_relations)
    quality_score = _calculate_quality_score(orphan_ratio, rel_type_dist, low_confidence_count, entity_type_dist, total_entities, total_relations)

    return {
        "total_entities": total_entities,
        "total_relations": total_relations,
        "orphan_ratio": round(orphan_ratio, 4),
        "relation_type_distribution": rel_type_dist,
        "entity_type_distribution": entity_type_dist,
        "low_confidence_count": low_confidence_count,
        "quality_score": round(quality_score, 4),
        "issues": issues,
    }


def _collect_connected_entity_names(relations: list[dict]) -> set[str]:
    connected_names: set[str] = set()
    for rel in relations:
        src = (rel.get("source") or "").strip()
        dst = (rel.get("target") or "").strip()
        if src:
            connected_names.add(src)
        if dst:
            connected_names.add(dst)
    return connected_names


def _calculate_orphan_ratio(entities: list[dict], connected_names: set[str], total_entities: int) -> float:
    entity_names = {(e.get("name") or "").strip() for e in entities if e.get("name")}
    return (len(entity_names - connected_names) / total_entities) if total_entities > 0 else 0.0


def _count_type_distribution(items: list[dict], type_key: str) -> dict[str, int]:
    dist: dict[str, int] = {}
    for item in items:
        t = item.get(type_key, "unknown")
        dist[t] = dist.get(t, 0) + 1
    return dist


def _count_low_confidence_items(entities: list[dict], relations: list[dict], threshold: float = 0.5) -> int:
    count = sum(1 for e in entities if (e.get("confidence") or 1.0) < threshold)
    count += sum(1 for r in relations if (r.get("confidence") or 1.0) < threshold)
    return count


def _collect_quality_issues(orphan_ratio: float, rel_type_dist: dict, low_conf_count: int, entity_type_dist: dict, total_entities: int, total_relations: int) -> list[str]:
    issues: list[str] = []
    if orphan_ratio > 0.3:
        issues.append(f"孤立实体比例过高({orphan_ratio:.0%}),图谱连通性差")
    elif orphan_ratio > 0.1:
        issues.append(f"孤立实体比例偏高({orphan_ratio:.0%})")
    if total_relations > 0:
        max_ratio = max(rel_type_dist.values()) / total_relations
        if max_ratio > 0.8 and len(rel_type_dist) > 1:
            dominant_type = max(rel_type_dist, key=rel_type_dist.get)
            issues.append(f"关系类型分布不均衡,'{dominant_type}'占比{max_ratio:.0%}")
    if low_conf_count > total_entities * 0.3:
        issues.append(f"低置信度实体/关系数量过多({low_conf_count}个)")
    if len(entity_type_dist) == 1 and total_entities > 5:
        issues.append("实体类型单一,缺乏多样性")
    return issues


def _calculate_quality_score(orphan_ratio: float, rel_type_dist: dict, low_conf_count: int, entity_type_dist: dict, total_entities: int, total_relations: int) -> float:
    score = 1.0
    if orphan_ratio > 0.3:
        score -= 0.4
    elif orphan_ratio > 0.1:
        score -= 0.2
    if total_relations > 0:
        max_ratio = max(rel_type_dist.values()) / total_relations
        if max_ratio > 0.8 and len(rel_type_dist) > 1:
            score -= 0.15
    total_items = total_entities + total_relations
    if total_items > 0:
        low_ratio = low_conf_count / total_items
        if low_ratio > 0.3:
            score -= 0.2
        elif low_ratio > 0.1:
            score -= 0.1
    if len(entity_type_dist) == 1 and total_entities > 5:
        score -= 0.1
    return max(0.0, min(1.0, score))
