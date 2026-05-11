from fastapi import APIRouter, HTTPException, Depends
from typing import Dict, Any, Optional

from app.services.enhanced_audit_ai_assistant import enhanced_audit_ai_assistant
from app.services.error_handler import (
    CircuitBreakerOpenError,
    ErrorType,
    classify_error,
)
from app.auth.jwt import get_current_user
from app.database import User

router = APIRouter()


@router.post("/chat")
async def ai_chat(
    query: str,
    context: Optional[str] = None,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    try:
        if not query or not query.strip():
            return {"success": False, "error": "查询内容不能为空", "data": None}

        ctx = None
        if context:
            import json
            try:
                ctx = json.loads(context)
            except (json.JSONDecodeError, TypeError):
                ctx = context

        result = enhanced_audit_ai_assistant.chat(query, ctx)

        if result.get("success"):
            return {"success": True, "data": result}
        else:
            return {"success": False, "error": result.get("error", "对话处理失败"), "data": result}

    except CircuitBreakerOpenError:
        return {"success": False, "error": "AI对话服务暂时不可用，请稍后重试"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/analyze")
async def ai_analyze(
    data: Dict[str, Any],
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    try:
        if not data:
            return {"success": False, "error": "数据不能为空", "data": None}

        result = enhanced_audit_ai_assistant.analyze_data(data)

        if result.get("success"):
            return {"success": True, "data": result}
        else:
            return {"success": False, "error": result.get("error", "分析失败"), "data": result}

    except CircuitBreakerOpenError:
        return {"success": False, "error": "AI分析服务暂时不可用，请稍后重试"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/generate")
async def ai_generate(
    prompt: str,
    context: Optional[str] = None,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    try:
        if not prompt or not prompt.strip():
            return {"success": False, "error": "生成提示不能为空", "data": None}

        ctx = None
        if context:
            import json
            try:
                ctx = json.loads(context)
            except (json.JSONDecodeError, TypeError):
                ctx = context

        result = enhanced_audit_ai_assistant.generate_content(prompt, ctx)

        if result.get("success"):
            return {"success": True, "data": result}
        else:
            return {"success": False, "error": result.get("error", "内容生成失败"), "data": result}

    except CircuitBreakerOpenError:
        return {"success": False, "error": "内容生成服务暂时不可用，请稍后重试"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
