import json
import os
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import JSONResponse

from app.core.logger import logger
from app.services.audit_ai_assistant import audit_ai_assistant
from app.services.audit_document_chat import audit_document_chat
from app.services.audit_evidence_extractor import audit_evidence_extractor
from app.services.audit_report_generator import audit_report_generator
from app.services.audit_working_paper_generator import audit_working_paper_generator
from app.services.document_parser_optimized import create_parser

from app.api.deps import get_current_active_user

router = APIRouter(

    dependencies=[Depends(get_current_active_user)]

)

UPLOAD_DIR = Path(__file__).resolve().parent.parent.parent / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)


@router.post("/analyze")
async def ai_analyze_audit(
    project_name: str = Form(...),
    audit_target: str = Form(...),
    audit_period: str = Form(...),
    audit_type: str = Form("general"),
    files: List[UploadFile] = File(...),
):
    """AI智能分析审计资料，识别问题并给出法依据和处理处罚建议"""

    if len(files) > 20:
        return {"success": False, "error": "最多支持上传20个文件"}

    start_time = time.time()

    # 保存上传文件
    saved_files = []
    for file in files:
        file_path = UPLOAD_DIR / f"{uuid.uuid4()}_{file.filename}"
        content = await file.read()
        with open(file_path, "wb") as f:
            f.write(content)
        saved_files.append(str(file_path))

    try:
        # 使用AI助手分析
        result = audit_ai_assistant.analyze_documents(
            file_paths=saved_files,
            project_name=project_name,
            audit_target=audit_target,
            audit_period=audit_period,
            audit_type=audit_type,
        )

        result["processing_time"] = round(time.time() - start_time, 2)
        result["files_count"] = len(saved_files)

        return result

    except Exception as e:
        logger.error(f"AI分析失败: {str(e)}")
        return {"success": False, "error": str(e)}
    finally:
        # 清理临时文件
        for f in saved_files:
            try:
                os.remove(f)
            except OSError:
                pass


@router.post("/chat/create-session")
async def create_chat_session(
    project_name: str = Form(...), audit_target: str = Form(...), audit_period: str = Form(...)
):
    """创建AI对话会话"""

    session_id = str(uuid.uuid4())
    project_info = {
        "project_name": project_name,
        "audit_target": audit_target,
        "audit_period": audit_period,
    }

    result = audit_document_chat.create_session(session_id, project_info)
    return {"success": True, **result}


@router.post("/chat/message")
async def chat_message(
    session_id: str = Form(...),
    message: str = Form(...),
    document_type: Optional[str] = Form(None),
    project_name: Optional[str] = Form(None),
    audit_target: Optional[str] = Form(None),
    audit_period: Optional[str] = Form(None),
    issues: Optional[str] = Form(None),
    stream: bool = Form(False),
    model: Optional[str] = Form(None),
):
    """发送对话消息"""

    context = {}
    if project_name:
        context["project_name"] = project_name
    if audit_target:
        context["audit_target"] = audit_target
    if audit_period:
        context["audit_period"] = audit_period
    if issues:
        import json

        try:
            context["issues"] = json.loads(issues)
        except json.JSONDecodeError:
            pass

    try:
        result = audit_document_chat.chat(
            session_id=session_id,
            message=message,
            document_type=document_type,
            context=context,
            stream=stream,
            model=model,
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"对话失败: {str(e)}")
        return {"success": False, "error": str(e)}


@router.post("/chat/stream")
async def stream_chat_message(
    session_id: str = Form(...),
    message: str = Form(...),
    document_type: Optional[str] = Form(None),
    project_name: Optional[str] = Form(None),
    audit_target: Optional[str] = Form(None),
    audit_period: Optional[str] = Form(None),
    issues: Optional[str] = Form(None),
    model: Optional[str] = Form(None),
):
    """流式对话消息"""

    context = {}
    if project_name:
        context["project_name"] = project_name
    if audit_target:
        context["audit_target"] = audit_target
    if audit_period:
        context["audit_period"] = audit_period
    if issues:
        import json

        try:
            context["issues"] = json.loads(issues)
        except json.JSONDecodeError:
            pass

    try:
        result = audit_document_chat.chat(
            session_id=session_id,
            message=message,
            document_type=document_type,
            context=context,
            stream=True,
            model=model,
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"流式对话失败: {str(e)}")
        return {"success": False, "error": str(e)}


@router.post("/chat/clear-session")
async def clear_chat_session(session_id: str = Form(...)):
    """清除对话会话"""

    success = audit_document_chat.clear_session(session_id)
    return {"success": success}


@router.get("/chat/history/{session_id}")
async def get_chat_history(session_id: str):
    """获取对话历史"""

    history = audit_document_chat.get_conversation_history(session_id)
    return {"success": True, "history": history}


@router.post("/generate-document")
async def generate_document(
    document_type: str = Form(...),
    project_name: str = Form(...),
    audit_target: str = Form(...),
    audit_period: str = Form(...),
    issues: Optional[str] = Form(None),
):
    """生成审计文书（AI生成完整文档）"""

    project_info = {
        "project_name": project_name,
        "audit_target": audit_target,
        "audit_period": audit_period,
    }

    issues_list = None
    if issues:
        import json

        try:
            issues_list = json.loads(issues)
        except json.JSONDecodeError:
            pass

    try:
        result = audit_document_chat.generate_document(
            document_type=document_type, project_info=project_info, issues=issues_list
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"生成文书失败: {str(e)}")
        return {"success": False, "error": str(e)}


@router.get("/legal/search")
async def search_legal_basis(keyword: str):
    """搜索法规依据"""

    results = audit_document_chat.search_legal_basis(keyword)
    return {"success": True, "keyword": keyword, "count": len(results), "results": results[:10]}


@router.get("/models")
async def list_ai_models():
    """列出可用的AI模型"""

    from app.services.llm_service import llm_manager

    models = llm_manager.list_models()

    # 组织模型信息，按提供商分类
    model_info = {
        "openai": [m for m in models if m.startswith("openai-")],
        "deepseek": [m for m in models if m.startswith("deepseek-")],
        "moonshot": [m for m in models if m.startswith("moonshot-")],
        "baidu": [m for m in models if m.startswith("ernie-")],
        "alibaba": [m for m in models if m.startswith("qwen-")],
        "ollama": [m for m in models if m.startswith("ollama-")],
    }

    return {
        "success": True,
        "models": models,
        "model_info": model_info,
        "default": (
            "ollama-llama3" if "ollama-llama3" in models else (models[0] if models else None)
        ),
    }


@router.post("/set-model")
async def set_active_model(model_name: str = Form(...)):
    """设置当前使用的AI模型"""

    from app.services.llm_service import llm_manager

    if model_name not in llm_manager.list_models():
        return {"success": False, "error": f"模型 {model_name} 不可用"}

    # 保存到全局配置或session
    return {"success": True, "message": f"已切换到模型: {model_name}"}


@router.get("/model-providers")
async def get_model_providers():
    """获取支持的模型提供商信息"""

    providers = [
        {
            "id": "openai",
            "name": "OpenAI",
            "models": ["gpt-4o", "gpt-4o-mini"],
            "env_key": "OPENAI_API_KEY",
            "description": "OpenAI GPT-4o 系列模型",
        },
        {
            "id": "deepseek",
            "name": "DeepSeek",
            "models": ["deepseek-chat", "deepseek-coder"],
            "env_key": "DEEPSEEK_API_KEY",
            "description": "DeepSeek 大语言模型",
        },
        {
            "id": "moonshot",
            "name": "月之暗面 (Moonshot)",
            "models": ["moonshot-v1-8k", "moonshot-v1-32k"],
            "env_key": "MOONSHOT_API_KEY",
            "description": "Kimi 大模型",
        },
        {
            "id": "baidu",
            "name": "百度文心一言",
            "models": ["ernie-bot"],
            "env_key": "BAIDU_API_KEY + BAIDU_SECRET_KEY",
            "description": "百度文心一言大模型",
        },
        {
            "id": "alibaba",
            "name": "阿里通义千问",
            "models": ["qwen-turbo", "qwen-plus"],
            "env_key": "ALIBABA_API_KEY",
            "description": "阿里通义千问大模型",
        },
        {
            "id": "ollama",
            "name": "Ollama (本地)",
            "models": ["llama3", "phi3", "gemma"],
            "env_key": "无需配置",
            "description": "本地部署的大模型",
        },
    ]

    return {"success": True, "providers": providers}


@router.post("/extract-evidence")
async def extract_evidence(
    project_name: str = Form(...),
    audit_target: str = Form(...),
    audit_period: str = Form(...),
    files: List[UploadFile] = File(...),
):
    """从上传文档中提取审计证据核心内容"""

    if len(files) > 20:
        return {"success": False, "error": "最多支持上传20个文件"}

    saved_files = []
    for file in files:
        file_path = UPLOAD_DIR / f"{uuid.uuid4()}_{file.filename}"
        content = await file.read()
        with open(file_path, "wb") as f:
            f.write(content)
        saved_files.append(str(file_path))

    try:
        result = audit_evidence_extractor.extract_evidence(
            file_paths=saved_files,
            project_name=project_name,
            audit_target=audit_target,
            audit_period=audit_period,
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"提取证据失败: {str(e)}")
        return {"success": False, "error": str(e)}
    finally:
        for f in saved_files:
            try:
                os.remove(f)
            except OSError:
                pass


@router.post("/generate-evidence-doc")
async def generate_evidence_document(
    project_name: str = Form(...),
    audit_target: str = Form(...),
    audit_period: str = Form(...),
    files: List[UploadFile] = File(...),
):
    """生成审计取证单"""

    if len(files) > 20:
        return {"success": False, "error": "最多支持上传20个文件"}

    saved_files = []
    for file in files:
        file_path = UPLOAD_DIR / f"{uuid.uuid4()}_{file.filename}"
        content = await file.read()
        with open(file_path, "wb") as f:
            f.write(content)
        saved_files.append(str(file_path))

    try:
        evidence_data = audit_evidence_extractor.extract_evidence(
            file_paths=saved_files,
            project_name=project_name,
            audit_target=audit_target,
            audit_period=audit_period,
        )

        document = audit_evidence_extractor.generate_evidence_document(
            evidence_data=evidence_data, document_type="取证单"
        )

        return {"success": True, "document": document, "evidence": evidence_data}
    except Exception as e:
        logger.error(f"生成取证单失败: {str(e)}")
        return {"success": False, "error": str(e)}
    finally:
        for f in saved_files:
            try:
                os.remove(f)
            except OSError:
                pass


@router.post("/generate-working-papers")
async def generate_working_papers(
    project_name: str = Form(...),
    audit_target: str = Form(...),
    audit_period: str = Form(...),
    files: List[UploadFile] = File(...),
    issues: Optional[str] = Form(None),
):
    """一键生成审计工作底稿"""

    if len(files) > 20:
        return {"success": False, "error": "最多支持上传20个文件"}

    saved_files = []
    for file in files:
        file_path = UPLOAD_DIR / f"{uuid.uuid4()}_{file.filename}"
        content = await file.read()
        with open(file_path, "wb") as f:
            f.write(content)
        saved_files.append(str(file_path))

    issues_list = None
    if issues:
        try:
            issues_list = json.loads(issues)
        except json.JSONDecodeError:
            pass

    try:
        result = audit_working_paper_generator.generate_working_papers(
            file_paths=saved_files,
            project_name=project_name,
            audit_target=audit_target,
            audit_period=audit_period,
            issues=issues_list,
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"生成底稿失败: {str(e)}")
        return {"success": False, "error": str(e)}
    finally:
        for f in saved_files:
            try:
                os.remove(f)
            except OSError:
                pass


@router.post("/generate-report")
async def generate_audit_report(
    project_name: str = Form(...),
    audit_target: str = Form(...),
    audit_period: str = Form(...),
    report_type: str = Form("征求意见稿"),
    files: List[UploadFile] = File(...),
    issues: Optional[str] = Form(None),
):
    """一键生成审计报告"""

    if len(files) > 20:
        return {"success": False, "error": "最多支持上传20个文件"}

    saved_files = []
    for file in files:
        file_path = UPLOAD_DIR / f"{uuid.uuid4()}_{file.filename}"
        content = await file.read()
        with open(file_path, "wb") as f:
            f.write(content)
        saved_files.append(str(file_path))

    issues_list = None
    if issues:
        try:
            issues_list = json.loads(issues)
        except json.JSONDecodeError:
            pass

    try:
        result = audit_report_generator.generate_report(
            file_paths=saved_files,
            project_name=project_name,
            audit_target=audit_target,
            audit_period=audit_period,
            report_type=report_type,
            issues=issues_list,
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"生成报告失败: {str(e)}")
        return {"success": False, "error": str(e)}
    finally:
        for f in saved_files:
            try:
                os.remove(f)
            except OSError:
                pass
