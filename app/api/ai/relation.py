"""
审计关系分类API模块
基于AuditWen论文定义的7种关系类型实现
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
from datetime import datetime

from app.ai.relation_classifier import (
    RelationClassifier, Relation, RelationType,
    AuditEntity
)
from app.api.deps import get_current_active_user

router = APIRouter(

    dependencies=[Depends(get_current_active_user)]

)

classifier = RelationClassifier(use_ml_model=False)


class EntityInput(BaseModel):
    text: str
    entity_type: str
    start_pos: int = 0
    end_pos: int = 0
    confidence: float = 1.0


class RelationClassifyRequest(BaseModel):
    entity1: EntityInput
    entity2: EntityInput
    context: str = Field(default="", description="上下文文本，用于关系判断")


class RelationClassifyBatchRequest(BaseModel):
    entities: List[EntityInput] = Field(..., description="实体列表", max_length=50)
    context: str = Field(default="", description="上下文文本")


class RelationResponse(BaseModel):
    subject: Dict[str, Any]
    predicate: str
    predicate_name: str
    object: Dict[str, Any]
    confidence: float
    evidence: str


class RelationClassifyResponse(BaseModel):
    success: bool = True
    data: Optional[Dict[str, Any]] = None
    error: Optional[Dict[str, str]] = None
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())


def _entity_input_to_audit_entity(entity_input: EntityInput) -> AuditEntity:
    return AuditEntity(
        text=entity_input.text,
        entity_type=entity_input.entity_type,
        start_pos=entity_input.start_pos,
        end_pos=entity_input.end_pos,
        confidence=entity_input.confidence
    )


@router.post("/classify", response_model=RelationClassifyResponse)
async def classify_relation(request: RelationClassifyRequest) -> RelationClassifyResponse:
    """关系分类

    判断两个审计实体之间的关系类型
    支持的7种关系类型:
    - fraud_of_audit: 欺诈手段关联
    - item_of_audit: 审计科目关联
    - law_of_audit: 法律依据关联
    - method_of_audit: 审计方法关联
    - org_of_audit: 被审计单位关联
    - achievement_of_audit: 审计成果关联
    - included_domain: 所属领域关联
    """
    try:
        entity1 = _entity_input_to_audit_entity(request.entity1)
        entity2 = _entity_input_to_audit_entity(request.entity2)

        relation_type, confidence = classifier.classify(entity1, entity2, request.context)

        relation_result = Relation(
            subject=entity1,
            predicate=relation_type,
            object=entity2,
            confidence=confidence,
            evidence_text=_extract_evidence(entity1, entity2, request.context)
        )

        return RelationClassifyResponse(
            success=True,
            data={
                "relation": relation_result.to_dict(),
                "relation_types": [
                    {"type": rt.value, "name": RelationType.get_display_name(rt)}
                    for rt in RelationType if rt != RelationType.UNKNOWN
                ]
            }
        )

    except Exception as e:
        return RelationClassifyResponse(
            success=False,
            data=None,
            error={"code": "REL_001", "message": f"关系分类失败: {str(e)}"}
        )


@router.post("/classify-batch", response_model=RelationClassifyResponse)
async def classify_between_entities(request: RelationClassifyBatchRequest) -> RelationClassifyResponse:
    """批量关系分类

    分析实体列表中所有实体对之间的关系
    """
    try:
        entities = [_entity_input_to_audit_entity(e) for e in request.entities]

        if len(entities) < 2:
            return RelationClassifyResponse(
                success=False,
                data=None,
                error={"code": "REL_002", "message": "实体数量至少需要2个"}
            )

        relations = classifier.classify_between_entities(entities, request.context)

        relation_list = [rel.to_dict() for rel in relations]
        knowledge_graph = classifier.build_knowledge_graph(entities, relations)

        return RelationClassifyResponse(
            success=True,
            data={
                "relations": relation_list,
                "total_relations": len(relations),
                "knowledge_graph": knowledge_graph,
                "entity_count": len(entities)
            }
        )

    except Exception as e:
        return RelationClassifyResponse(
            success=False,
            data=None,
            error={"code": "REL_003", "message": f"批量关系分类失败: {str(e)}"}
        )


@router.get("/relation-types")
async def get_relation_types() -> Dict[str, Any]:
    """获取支持的关系类型列表"""
    return {
        "success": True,
        "data": {
            "relation_types": [
                {
                    "type": rt.value,
                    "name": RelationType.get_display_name(rt),
                    "description": RelationType.get_description(rt)
                }
                for rt in RelationType if rt != RelationType.UNKNOWN
            ]
        },
        "timestamp": datetime.now().isoformat()
    }


def _extract_evidence(entity1: AuditEntity, entity2: AuditEntity, context: str) -> str:
    if not context:
        return ""
    start = min(entity1.start_pos, entity2.start_pos)
    end = max(entity1.end_pos, entity2.end_pos)
    evidence_start = max(0, start - 20)
    evidence_end = min(len(context), end + 20)
    return context[evidence_start:evidence_end].strip()