import re
from typing import Dict, List, Optional, Set, Tuple
from dataclasses import dataclass
from datetime import datetime


@dataclass
class ExtractedEntity:
    name: str
    entity_type: str
    mentions: List[Tuple[str, int]]
    confidence: float


class AuditEntityExtractor:
    """审计实体自动抽取器"""
    
    ENTITY_PATTERNS = {
        "法规": [
            r"《[^》]+》",
            r"[^\s]+法",
            r"[^\s]+条例",
            r"[^\s]+规定",
            r"[^\s]+办法",
        ],
        "部门": [
            r"[财政部|审计署|国资委|发改委|财政部]",
            r"[^\s]+部",
            r"[^\s]+局",
            r"[^\s]+委员会",
        ],
        "金额": [
            r"\d+[亿万]?\s*元",
            r"人民币\s*\d+",
            r"\$\d+",
            r"¥\d+",
        ],
        "人员": [
            r"[^\s]+负责[人|者]",
            r"[^\s]+主管",
            r"[^\s]+领导",
        ],
        "时间": [
            r"\d{4}年\d{1,2}月\d{1,2}日",
            r"\d{4}年",
            r"截至\s*\d{4}",
        ],
    }
    
    RELATIONSHIP_PATTERNS = {
        "依据": ["根据", "依据", "按照", "遵照"],
        "处罚": ["处罚", "处分", "追究", "处理"],
        "包含": ["包括", "包含", "涉及", "含"],
        "引用": ["引用", "参照", "参见", "见"],
    }
    
    def __init__(self):
        self.entity_patterns = {
            et: [re.compile(p) for p in patterns]
            for et, patterns in self.ENTITY_PATTERNS.items()
        }
    
    def extract_entities(self, text: str) -> List[ExtractedEntity]:
        entities = []
        
        for entity_type, patterns in self.entity_patterns.items():
            for pattern in patterns:
                for match in pattern.finditer(text):
                    entity_name = match.group().strip()
                    if len(entity_name) > 1:
                        entities.append(ExtractedEntity(
                            name=entity_name,
                            entity_type=entity_type,
                            mentions=[(entity_name, match.start())],
                            confidence=0.85
                        ))
        
        return self._deduplicate_entities(entities)
    
    def extract_relationships(
        self, 
        source_text: str, 
        target_text: Optional[str] = None
    ) -> List[Dict]:
        relationships = []
        
        for rel_type, keywords in self.RELATIONSHIP_PATTERNS.items():
            for keyword in keywords:
                if keyword in source_text:
                    relationships.append({
                        "relation_type": rel_type,
                        "keyword": keyword,
                        "source_context": source_text[:100],
                        "target_context": target_text[:100] if target_text else None
                    })
        
        return relationships
    
    def _deduplicate_entities(self, entities: List[ExtractedEntity]) -> List[ExtractedEntity]:
        seen = {}
        for entity in entities:
            key = (entity.name, entity.entity_type)
            if key not in seen:
                seen[key] = entity
            else:
                seen[key].mentions.extend(entity.mentions)
                seen[key].confidence = min(1.0, seen[key].confidence + 0.1)
        
        return list(seen.values())
    
    def extract_from_regulation(self, regulation: Dict) -> Dict:
        content = regulation.get("content", "")
        name = regulation.get("name", "")
        category = regulation.get("category", "")
        
        entities = self.extract_entities(f"{name} {content}")
        
        return {
            "entities": [
                {"name": e.name, "type": e.entity_type, "confidence": e.confidence}
                for e in entities
            ],
            "category": category,
            "extracted_at": datetime.now().isoformat()
        }
    
    def extract_from_issue(self, issue: Dict) -> Dict:
        description = issue.get("description", "")
        category = issue.get("category", "")
        severity = issue.get("severity", "")
        
        entities = self.extract_entities(description)
        
        regulations = issue.get("regulations", [])
        
        return {
            "entities": [
                {"name": e.name, "type": e.entity_type, "confidence": e.confidence}
                for e in entities
            ],
            "related_regulations": regulations,
            "severity": severity,
            "category": category,
            "extracted_at": datetime.now().isoformat()
        }


class RelationshipReasoningEngine:
    """关系推理引擎 - 自动推断知识间关系"""
    
    @staticmethod
    def infer_issue_regulation_relations(
        issues: List[Dict],
        regulations: List[Dict]
    ) -> List[Dict]:
        relations = []
        
        regulation_keywords = {}
        for reg in regulations:
            keywords = reg.get("key_points", [])
            name = reg.get("name", "")
            for kw in keywords:
                if kw not in regulation_keywords:
                    regulation_keywords[kw] = []
                regulation_keywords[kw].append(reg)
        
        for issue in issues:
            issue_desc = issue.get("description", "")
            issue_category = issue.get("category", "")
            
            matched_regs = []
            for kw, regs in regulation_keywords.items():
                if kw in issue_desc:
                    matched_regs.extend(regs)
            
            for reg in matched_regs:
                relations.append({
                    "issue_id": issue.get("id"),
                    "regulation_id": reg.get("id"),
                    "relation_type": "引用",
                    "match_keyword": [kw for kw in regulation_keywords if kw in issue_desc][:3],
                    "confidence": 0.8
                })
        
        return relations
    
    @staticmethod
    def infer_case_similarity(
        case1: Dict,
        case2: Dict
    ) -> float:
        score = 0.0
        factors = 0
        
        cat1 = case1.get("category", "")
        cat2 = case2.get("category", "")
        if cat1 == cat2:
            score += 0.3
        factors += 1
        
        kw1 = set(case1.get("keywords", []))
        kw2 = set(case2.get("keywords", []))
        if kw1 and kw2:
            jaccard = len(kw1 & kw2) / len(kw1 | kw2)
            score += jaccard * 0.5
        factors += 1
        
        amount1 = case1.get("amount", 0)
        amount2 = case2.get("amount", 0)
        if amount1 and amount2:
            ratio = min(amount1, amount2) / max(amount1, amount2)
            score += ratio * 0.2
        factors += 1
        
        return score / factors if factors > 0 else 0.0
    
    @staticmethod
    def build_regulation_hierarchy(regulations: List[Dict]) -> List[Dict]:
        hierarchy = []
        
        category_map = {}
        for reg in regulations:
            cat = reg.get("category", "")
            if cat not in category_map:
                category_map[cat] = []
            category_map[cat].append(reg)
        
        for cat, regs in category_map.items():
            for reg in regs:
                parent_regulations = []
                
                related = reg.get("related_issues", [])
                related_ids = set(related) if related else set()
                
                for other_cat, other_regs in category_map.items():
                    if other_cat != cat:
                        for other_reg in other_regs:
                            if other_reg.get("id") in related_ids:
                                parent_regulations.append({
                                    "id": other_reg.get("id"),
                                    "name": other_reg.get("name"),
                                    "relation": "相关"
                                })
                
                hierarchy.append({
                    "regulation_id": reg.get("id"),
                    "name": reg.get("name"),
                    "category": cat,
                    "related_regulations": parent_regulations
                })
        
        return hierarchy


class MultiHopQueryOptimizer:
    """多跳查询优化器"""
    
    CACHE_TTL = 3600
    
    def __init__(self):
        self.query_cache = {}
    
    def optimize_path(
        self,
        start_entities: List[str],
        target_types: List[str],
        max_hops: int = 3
    ) -> List[Dict]:
        optimized_paths = []
        
        for start in start_entities:
            path = {
                "start": start,
                "steps": [],
                "estimated_cost": 0
            }
            
            hop = 1
            while hop <= max_hops:
                step = {
                    "hop": hop,
                    "current": start,
                    "next_relations": self._get_optimized_relations(hop),
                    "estimated_docs": 100 // (hop * 2)
                }
                
                path["steps"].append(step)
                path["estimated_cost"] += step["estimated_docs"]
                hop += 1
            
            optimized_paths.append(path)
        
        if len(optimized_paths) > 1:
            optimized_paths.sort(key=lambda x: x["estimated_cost"])
        
        return optimized_paths
    
    def _get_optimized_relations(self, hop: int) -> List[str]:
        if hop == 1:
            return ["引用", "包含", "相关"]
        elif hop == 2:
            return ["相关", "相似"]
        else:
            return ["有关联"]
    
    def cache_result(self, key: str, value: any):
        self.query_cache[key] = {
            "value": value,
            "timestamp": datetime.now()
        }
    
    def get_cached(self, key: str) -> Optional[any]:
        if key in self.query_cache:
            cached = self.query_cache[key]
            age = (datetime.now() - cached["timestamp"]).total_seconds()
            if age < self.CACHE_TTL:
                return cached["value"]
            else:
                del self.query_cache[key]
        return None