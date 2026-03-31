# AI助手API端点

from fastapi import APIRouter, HTTPException, Depends
from typing import Dict, Any, List
from app.services.enhanced_audit_ai_assistant import enhanced_audit_ai_assistant
from app.services.error_handler import (
    CircuitBreakerOpenError,
    ErrorType,
    classify_error,
)
from app.auth.jwt import get_current_user
from app.database import User

router = APIRouter()


@router.post("/assist")
async def get_ai_assistance(
    query: str,
    context: Dict[str, Any] = None,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """获取AI辅助

    基于用户查询和上下文，提供专业的审计辅助。
    """
    try:
        if not query or not query.strip():
            return {
                "success": False,
                "error": "查询内容不能为空",
                "data": None
            }

        result = enhanced_audit_ai_assistant.get_assistance(query, context)

        if result.get("success"):
            return {
                "success": True,
                "data": result
            }
        else:
            return {
                "success": False,
                "error": result.get("error", result.get("response", "处理失败")),
                "data": result
            }

    except CircuitBreakerOpenError as e:
        return {
            "success": False,
            "error": "AI服务暂时不可用，请稍后重试",
            "detail": "服务熔断器已开启"
        }
    except ErrorType as e:
        error_type = classify_error(e)
        raise HTTPException(status_code=503, detail=f"服务暂时不可用: {error_type.value}")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"参数错误: {str(e)}")
    except TypeError as e:
        raise HTTPException(status_code=400, detail=f"数据类型错误: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"服务器内部错误: {str(e)}")


@router.post("/chat")
async def chat_with_ai(query: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
    """自然语言对话接口

    基于用户查询和上下文，提供专业的审计对话服务。
    """
    try:
        if not query or not query.strip():
            return {
                "success": False,
                "error": "查询内容不能为空",
                "data": None
            }

        result = enhanced_audit_ai_assistant.chat(query, context)

        if result.get("success"):
            return {
                "success": True,
                "data": result
            }
        else:
            return {
                "success": False,
                "error": result.get("error", "对话处理失败"),
                "data": result
            }

    except CircuitBreakerOpenError as e:
        return {
            "success": False,
            "error": "AI对话服务暂时不可用，请稍后重试",
            "detail": "服务熔断器已开启"
        }
    except ErrorType as e:
        error_type = classify_error(e)
        raise HTTPException(status_code=503, detail=f"服务暂时不可用: {error_type.value}")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"参数错误: {str(e)}")
    except TypeError as e:
        raise HTTPException(status_code=400, detail=f"数据类型错误: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"服务器内部错误: {str(e)}")


@router.get("/suggestions")
async def get_ai_suggestions(
    context: Dict[str, Any] = None,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """获取AI建议接口

    根据当前审计数据生成审计建议。
    """
    try:
        result = enhanced_audit_ai_assistant.get_suggestions(context)

        if result.get("success"):
            return {
                "success": True,
                "data": result
            }
        else:
            return {
                "success": False,
                "error": result.get("error", "建议生成失败"),
                "data": result
            }

    except CircuitBreakerOpenError as e:
        return {
            "success": False,
            "error": "AI建议服务暂时不可用，请稍后重试",
            "detail": "服务熔断器已开启"
        }
    except ErrorType as e:
        error_type = classify_error(e)
        raise HTTPException(status_code=503, detail=f"服务暂时不可用: {error_type.value}")
    except TypeError as e:
        raise HTTPException(status_code=400, detail=f"数据类型错误: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"服务器内部错误: {str(e)}")


@router.get("/models")
async def get_model_status(current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    """获取模型状态接口

    获取可用的AI模型列表和默认模型。
    """
    try:
        result = enhanced_audit_ai_assistant.list_models()

        if result.get("success"):
            return {
                "success": True,
                "data": result
            }
        else:
            return {
                "success": False,
                "error": result.get("error", "获取模型列表失败"),
                "data": result
            }

    except ErrorType as e:
        error_type = classify_error(e)
        raise HTTPException(status_code=503, detail=f"服务暂时不可用: {error_type.value}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"服务器内部错误: {str(e)}")


@router.post("/analyze")
async def analyze_audit_data(data: Dict[str, Any]) -> Dict[str, Any]:
    """分析审计数据

    使用AI分析审计数据，识别潜在问题。
    """
    try:
        if not data:
            return {
                "success": False,
                "error": "数据不能为空",
                "data": None
            }

        result = enhanced_audit_ai_assistant.analyze_data(data)

        if result.get("success"):
            return {
                "success": True,
                "data": result
            }
        else:
            return {
                "success": False,
                "error": result.get("error", "分析失败"),
                "data": result
            }

    except CircuitBreakerOpenError as e:
        return {
            "success": False,
            "error": "AI分析服务暂时不可用，请稍后重试",
            "detail": "服务熔断器已开启"
        }
    except ErrorType as e:
        error_type = classify_error(e)
        raise HTTPException(status_code=503, detail=f"服务暂时不可用: {error_type.value}")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"数据格式错误: {str(e)}")
    except TypeError as e:
        raise HTTPException(status_code=400, detail=f"数据类型错误: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"服务器内部错误: {str(e)}")


@router.post("/generate")
async def generate_audit_content(
    prompt: str,
    context: Dict[str, Any] = None,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """生成审计内容

    基于提示和上下文，生成审计相关内容。
    """
    try:
        if not prompt or not prompt.strip():
            return {
                "success": False,
                "error": "生成提示不能为空",
                "data": None
            }

        result = enhanced_audit_ai_assistant.generate_content(prompt, context)

        if result.get("success"):
            return {
                "success": True,
                "data": result
            }
        else:
            return {
                "success": False,
                "error": result.get("error", "内容生成失败"),
                "data": result
            }

    except CircuitBreakerOpenError as e:
        return {
            "success": False,
            "error": "内容生成服务暂时不可用，请稍后重试",
            "detail": "服务熔断器已开启"
        }
    except ErrorType as e:
        error_type = classify_error(e)
        raise HTTPException(status_code=503, detail=f"服务暂时不可用: {error_type.value}")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"参数错误: {str(e)}")
    except TypeError as e:
        raise HTTPException(status_code=400, detail=f"数据类型错误: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"服务器内部错误: {str(e)}")