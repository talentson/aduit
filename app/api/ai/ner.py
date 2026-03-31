"""
审计NER识别API模块
基于AuditWen论文的三层任务体系实现
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
from datetime import datetime

from app.ai.audit_ner import AuditNEREngine, AuditEntity, EntityType

from app.api.deps import get_current_active_user

router = APIRouter(

    dependencies=[Depends(get_current_active_user)]

)

ner_engine = AuditNEREngine(use_ml_enhanced=False)


class NERRecognizeRequest(BaseModel):
    text: str = Field(..., description="待识别的审计文本", min_length=1)
    use_ml_fallback: bool = Field(default=True, description="规则匹配失败时是否使用ML模型")


class NERBatchRequest(BaseModel):
    texts: List[str] = Field(..., description="批量识别的文本列表", max_length=100)
    use_ml_fallback: bool = Field(default=True, description="规则匹配失败时是否使用ML模型")


class NEREntityResponse(BaseModel):
    text: str
    entity_type: str
    entity_type_name: str
    start_pos: int
    end_pos: int
    confidence: float
    source: str


class NERRecognizeResponse(BaseModel):
    success: bool = True
    data: Optional[Dict[str, Any]] = None
    error: Optional[Dict[str, str]] = None
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())


@router.post("/recognize", response_model=NERRecognizeResponse)
async def recognize_entities(request: NERRecognizeRequest) -> NERRecognizeResponse:
    """审计实体识别

    识别文本中的三类审计实体:
    - audit-issue: 审计问题
    - audit-basis: 审计依据
    - audit-organization: 审计对象
    """
    try:
        if not request.text.strip():
            return NERRecognizeResponse(
                success=False,
                data=None,
                error={"code": "NER_001", "message": "文本输入为空"}
            )

        entities = ner_engine.recognize(request.text, use_ml_fallback=request.use_ml_fallback)

        entity_list = [entity.to_dict() for entity in entities]
        statistics = ner_engine.get_entity_statistics(entities)

        return NERRecognizeResponse(
            success=True,
            data={
                "entities": entity_list,
                "statistics": statistics,
                "input_length": len(request.text)
            }
        )

    except Exception as e:
        return NERRecognizeResponse(
            success=False,
            data=None,
            error={"code": "NER_002", "message": f"实体识别失败: {str(e)}"}
        )


@router.post("/batch", response_model=NERRecognizeResponse)
async def recognize_batch(request: NERBatchRequest) -> NERRecognizeResponse:
    """批量审计实体识别

    最多支持100条文本的批量识别
    """
    try:
        if not request.texts:
            return NERRecognizeResponse(
                success=False,
                data=None,
                error={"code": "NER_003", "message": "文本列表为空"}
            )

        if len(request.texts) > 100:
            return NERRecognizeResponse(
                success=False,
                data=None,
                error={"code": "NER_004", "message": "文本数量超过限制(最大100条)"}
            )

        results = []
        total_entities = 0
        total_statistics = {"total": 0, "by_type": {}, "by_confidence": {}, "by_source": {}}

        for i, text in enumerate(request.texts):
            if not text.strip():
                results.append({
                    "index": i,
                    "text": "",
                    "entities": [],
                    "statistics": {}
                })
                continue

            entities = ner_engine.recognize(text, use_ml_fallback=request.use_ml_fallback)
            entity_list = [entity.to_dict() for entity in entities]
            statistics = ner_engine.get_entity_statistics(entities)

            results.append({
                "index": i,
                "text": text[:100] + "..." if len(text) > 100 else text,
                "entities": entity_list,
                "statistics": statistics
            })

            total_entities += len(entities)

        return NERRecognizeResponse(
            success=True,
            data={
                "results": results,
                "total_texts": len(request.texts),
                "total_entities": total_entities,
                "statistics": {
                    "total_entities": total_entities,
                    "avg_entities_per_text": total_entities / len(request.texts) if request.texts else 0
                }
            }
        )

    except Exception as e:
        return NERRecognizeResponse(
            success=False,
            data=None,
            error={"code": "NER_005", "message": f"批量识别失败: {str(e)}"}
        )


@router.get("/entity-types")
async def get_entity_types() -> Dict[str, Any]:
    """获取支持的实体类型列表"""
    return {
        "success": True,
        "data": {
            "entity_types": [
                {
                    "type": et.value,
                    "name": EntityType.get_display_name(et),
                    "description": _get_entity_type_description(et)
                }
                for et in EntityType
            ]
        },
        "timestamp": datetime.now().isoformat()
    }


def _get_entity_type_description(entity_type: EntityType) -> str:
    descriptions = {
        EntityType.AUDIT_ISSUE: "表达审计疑点的词语或短语，如'小金库'、'套取资金'等",
        EntityType.AUDIT_BASIS: "表达法律法规的名称，如'《中华人民共和国审计法》'",
        EntityType.AUDIT_ORG: "被审计单位实体，如'XX公司'、'XX局'"
    }
    return descriptions.get(entity_type, "")