# 知识库API端点

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, BackgroundTasks
from fastapi.responses import JSONResponse
from typing import Dict, Any, List, Optional
from datetime import datetime
import os
import uuid
import asyncio
import hashlib
from pathlib import Path
from PIL import Image
import io

from app.services.knowledge_base import knowledge_base
from app.core.logger import logger
from app.database import AsyncSessionLocal
from app.database.models import Document
from app.auth.jwt import get_current_user
from app.database import User

router = APIRouter(tags=["Knowledge"])

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".doc", ".txt"}
MAX_FILE_SIZE = 200 * 1024 * 1024
UPLOAD_DIR = Path("uploads/knowledge")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

DOCUMENT_UPLOAD_TASKS: Dict[str, Dict[str, Any]] = {}


async def _extract_doc_text(file_path: str) -> str:
    """
    从.DOC文件中提取文本内容

    支持多种解析方式，优先级如下：
    1. pywin32 (Windows COM) - 仅Windows平台，提供最完整的解析
    2. antiword (命令行工具) - Linux/Mac平台，解析纯文本
    3. python-docx (备用) - 将.doc转为.docx后解析
    4. 回退方案 - 返回错误提示
    """
    import platform
    import subprocess
    import tempfile
    import shutil

    system = platform.system()

    if system == "Windows":
        try:
            import win32com.client
            word = win32com.client.Dispatch("Word.Application")
            word.Visible = False
            doc = word.Documents.Open(os.path.abspath(file_path))
            doc_content = doc.Content.Text
            doc.Close()
            word.Quit()
            logger.info(f"使用pywin32成功解析DOC文件: {file_path}")
            return doc_content
        except ImportError:
            logger.warning("pywin32未安装，尝试其他解析方式")
        except Exception as e:
            logger.warning(f"pywin32解析DOC失败: {e}，尝试其他方式")

    if system != "Windows" or shutil.which("antiword"):
        try:
            result = subprocess.run(
                ["antiword", file_path],
                capture_output=True,
                text=True,
                timeout=60
            )
            if result.returncode == 0 and result.stdout:
                logger.info(f"使用antiword成功解析DOC文件: {file_path}")
                return result.stdout
            else:
                logger.warning(f"antiword解析DOC失败或无输出: {result.stderr}")
        except FileNotFoundError:
            logger.warning("antiword未安装")
        except subprocess.TimeoutExpired:
            logger.warning("antiword解析DOC超时")
        except Exception as e:
            logger.warning(f"antiword解析DOC异常: {e}")

    try:
        from docx import Document as DocxDocument
        import zipfile
        import xml.etree.ElementTree as ET

        logger.info("尝试将DOC转换为DOCX格式进行解析")
        with tempfile.NamedTemporaryFile(suffix='.docx', delete=False) as tmp:
            tmp_path = tmp.name

        try:
            subprocess.run(
                ['soffice', '--headless', '--convert-to', 'docx', '--outdir',
                 os.path.dirname(tmp_path), os.path.abspath(file_path)],
                capture_output=True,
                timeout=60
            )

            if os.path.exists(tmp_path):
                doc = DocxDocument(tmp_path)
                text_parts = [para.text for para in doc.paragraphs]
                logger.info(f"使用LibreOffice转换并解析DOC文件成功: {file_path}")
                return "\n".join(text_parts)
        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)

    except ImportError:
        logger.warning("python-docx未安装，无法使用转换方式解析DOC")
    except subprocess.TimeoutExpired:
        logger.warning("LibreOffice转换DOC超时")
    except Exception as e:
        logger.warning(f"LibreOffice转换DOC异常: {e}")

    logger.warning(f"所有DOC解析方式均失败，返回错误提示: {file_path}")
    return "[DOC文件 - 无法解析，请转换为DOCX或PDF格式后重新上传]"


async def _process_document_upload(task_id: str, file_path: str, document_id: str):
    try:
        DOCUMENT_UPLOAD_TASKS[task_id]["status"] = "processing"
        DOCUMENT_UPLOAD_TASKS[task_id]["progress"] = 20

        extracted_text = ""
        file_ext = Path(file_path).suffix.lower()

        if file_ext == ".txt":
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                extracted_text = f.read()
            DOCUMENT_UPLOAD_TASKS[task_id]["progress"] = 50

        elif file_ext == ".pdf":
            try:
                import pypdf
                with open(file_path, "rb") as f:
                    reader = pypdf.PdfReader(f)
                    text_parts = []
                    for page in reader.pages:
                        text_parts.append(page.extract_text())
                    extracted_text = "\n".join(text_parts)
            except ImportError:
                logger.warning("pypdf未安装，PDF文本提取不可用")
                extracted_text = "[PDF文件 - 文本提取不可用]"
            DOCUMENT_UPLOAD_TASKS[task_id]["progress"] = 50

        elif file_ext == ".docx":
            try:
                from docx import Document as DocxDocument
                doc = DocxDocument(file_path)
                text_parts = [para.text for para in doc.paragraphs]
                extracted_text = "\n".join(text_parts)
            except ImportError:
                logger.warning("python-docx未安装，DOCX文本提取不可用")
                extracted_text = "[DOCX文件 - 文本提取不可用]"
            DOCUMENT_UPLOAD_TASKS[task_id]["progress"] = 50

        elif file_ext == ".doc":
            extracted_text = await _extract_doc_text(file_path)
            DOCUMENT_UPLOAD_TASKS[task_id]["progress"] = 50

        DOCUMENT_UPLOAD_TASKS[task_id]["progress"] = 80

        async with AsyncSessionLocal() as session:
            result = await session.execute(
                Document.__table__.select().where(Document.id == int(document_id))
            )
            doc_record = result.fetchone()
            if doc_record:
                await session.execute(
                    Document.__table__.update().where(Document.id == int(document_id)).values(
                        extracted_text=extracted_text,
                        is_processed=True
                    )
                )
                await session.commit()

        DOCUMENT_UPLOAD_TASKS[task_id]["progress"] = 100
        DOCUMENT_UPLOAD_TASKS[task_id]["status"] = "completed"
        DOCUMENT_UPLOAD_TASKS[task_id]["completed_at"] = datetime.now().isoformat()
        DOCUMENT_UPLOAD_TASKS[task_id]["extracted_text_length"] = len(extracted_text)
        logger.info(f"文档处理任务 {task_id} 完成，文档ID: {document_id}")

    except Exception as e:
        DOCUMENT_UPLOAD_TASKS[task_id]["status"] = "failed"
        DOCUMENT_UPLOAD_TASKS[task_id]["error"] = str(e)
        logger.error(f"文档处理任务 {task_id} 失败: {e}")


@router.post("/upload")
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(..., description="上传的文件，支持PDF、DOCX、DOC、TXT格式"),
    category: Optional[str] = Query(None, description="文档分类"),
    project_id: Optional[int] = Query(None, description="关联项目ID"),
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    文档上传接口

    支持PDF、DOCX、DOC、TXT格式
    文件大小限制: 200MB
    返回文档ID和元数据
    """
    task_id = str(uuid.uuid4())

    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名不能为空")

    file_ext = Path(file.filename).suffix.lower()
    if file_ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件格式，仅支持: {', '.join(ALLOWED_EXTENSIONS)}"
        )

    content = await file.read()
    file_size = len(content)

    if file_size > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=400,
            detail=f"文件大小超过限制，最大支持 {MAX_FILE_SIZE // (1024*1024)}MB"
        )

    if file_size == 0:
        raise HTTPException(status_code=400, detail="文件内容为空")

    file_id = str(uuid.uuid4())
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_filename = f"{timestamp}_{file_id}{file_ext}"
    file_path = UPLOAD_DIR / safe_filename

    with open(file_path, "wb") as f:
        f.write(content)

    file_hash = hashlib.md5(content).hexdigest()

    DOCUMENT_UPLOAD_TASKS[task_id] = {
        "task_id": task_id,
        "status": "pending",
        "progress": 0,
        "filename": file.filename,
        "file_size": file_size,
        "file_type": file_ext[1:],
        "created_at": datetime.now().isoformat(),
        "document_id": None
    }

    try:
        async with AsyncSessionLocal() as session:
            doc_record = Document(
                document_id=file_id,
                project_id=project_id,
                file_name=safe_filename,
                original_name=file.filename,
                file_type=file_ext[1:],
                file_size=file_size,
                file_path=str(file_path),
                is_processed=False
            )
            session.add(doc_record)
            await session.commit()
            await session.refresh(doc_record)

            DOCUMENT_UPLOAD_TASKS[task_id]["document_id"] = doc_record.id

    except Exception as e:
        if file_path.exists():
            os.remove(file_path)
        raise HTTPException(status_code=500, detail=f"数据库存储失败: {str(e)}")

    background_tasks.add_task(
        _process_document_upload,
        task_id,
        str(file_path),
        str(doc_record.id)
    )

    return {
        "success": True,
        "message": "文档上传成功，正在后台处理",
        "data": {
            "document_id": doc_record.document_id,
            "id": doc_record.id,
            "filename": file.filename,
            "file_type": file_ext[1:],
            "file_size": file_size,
            "file_hash": file_hash,
            "category": category,
            "status": "processing",
            "task_id": task_id,
            "created_at": doc_record.created_at.isoformat() if doc_record.created_at else datetime.now().isoformat()
        }
    }


@router.get("/upload/{task_id}/status")
async def get_upload_status(
    task_id: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    查询上传任务状态

    返回上传和处理的进度
    """
    if task_id not in DOCUMENT_UPLOAD_TASKS:
        raise HTTPException(status_code=404, detail="上传任务不存在")

    task = DOCUMENT_UPLOAD_TASKS[task_id]

    return {
        "success": True,
        "task_id": task["task_id"],
        "status": task["status"],
        "progress": task["progress"],
        "filename": task["filename"],
        "file_size": task["file_size"],
        "file_type": task["file_type"],
        "created_at": task["created_at"],
        "completed_at": task.get("completed_at"),
        "document_id": task.get("document_id"),
        "error": task.get("error")
    }


@router.get("/documents")
async def list_documents(
    page: int = Query(default=1, ge=1, description="页码"),
    page_size: int = Query(default=10, ge=1, le=100, description="每页数量"),
    category: Optional[str] = Query(None, description="文档分类筛选"),
    file_type: Optional[str] = Query(None, description="文件类型筛选"),
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    获取文档列表

    支持分页和筛选
    """
    try:
        async with AsyncSessionLocal() as session:
            from sqlalchemy import select, func, desc

            query = select(Document)

            if file_type:
                query = query.where(Document.file_type == file_type)

            count_query = select(func.count(Document.id))
            if file_type:
                count_query = count_query.where(Document.file_type == file_type)

            count_result = await session.execute(count_query)
            total = count_result.scalar() or 0

            query = query.order_by(desc(Document.created_at))
            query = query.offset((page - 1) * page_size).limit(page_size)

            result = await session.execute(query)
            documents = result.scalars().all()

            doc_list = []
            for doc in documents:
                doc_list.append({
                    "id": doc.id,
                    "document_id": doc.document_id,
                    "filename": doc.original_name,
                    "file_type": doc.file_type,
                    "file_size": doc.file_size,
                    "is_processed": doc.is_processed,
                    "category": doc.extra_data.get("category") if doc.extra_data else None,
                    "created_at": doc.created_at.strftime("%Y-%m-%d %H:%M:%S") if doc.created_at else None
                })

            return {
                "success": True,
                "data": doc_list,
                "total": total,
                "page": page,
                "page_size": page_size,
                "total_pages": (total + page_size - 1) // page_size if total > 0 else 0
            }

    except Exception as e:
        logger.error(f"获取文档列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/documents/{document_id}")
async def get_document(
    document_id: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    获取文档详情

    返回文档的完整元数据
    """
    try:
        async with AsyncSessionLocal() as session:
            from sqlalchemy import select

            query = select(Document)
            if document_id.isdigit():
                query = query.where(Document.id == int(document_id))
            else:
                query = query.where(Document.document_id == document_id)

            result = await session.execute(query)
            doc = result.scalar_one_or_none()

            if not doc:
                raise HTTPException(status_code=404, detail="文档不存在")

            return {
                "success": True,
                "data": {
                    "id": doc.id,
                    "document_id": doc.document_id,
                    "filename": doc.original_name,
                    "file_type": doc.file_type,
                    "file_size": doc.file_size,
                    "file_path": doc.file_path,
                    "is_processed": doc.is_processed,
                    "processing_error": doc.processing_error,
                    "category": doc.extra_data.get("category") if doc.extra_data else None,
                    "created_at": doc.created_at.strftime("%Y-%m-%d %H:%M:%S") if doc.created_at else None,
                    "updated_at": doc.updated_at.strftime("%Y-%m-%d %H:%M:%S") if doc.updated_at else None
                }
            }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取文档详情失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/documents/{document_id}")
async def delete_document(
    document_id: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    删除文档

    删除指定ID的文档及其文件
    """
    try:
        async with AsyncSessionLocal() as session:
            from sqlalchemy import select

            query = select(Document)
            if document_id.isdigit():
                query = query.where(Document.id == int(document_id))
            else:
                query = query.where(Document.document_id == document_id)

            result = await session.execute(query)
            doc = result.scalar_one_or_none()

            if not doc:
                raise HTTPException(status_code=404, detail="文档不存在")

            if doc.file_path and os.path.exists(doc.file_path):
                os.remove(doc.file_path)

            await session.delete(doc)
            await session.commit()

            return {
                "success": True,
                "message": "文档删除成功"
            }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除文档失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/add")
async def add_knowledge_item(title: str, content: str, category: str, tags: List[str] = None) -> Dict[str, Any]:
    """添加知识库项

    向知识库添加新的知识项。
    """
    try:
        result = knowledge_base.add_item(
            title=title,
            content=content,
            category=category,
            tags=tags or []
        )
        return {
            "success": True,
            "data": result
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/search")
async def search_knowledge(
    query: str,
    category: str = None,
    limit: int = 10,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """搜索知识库

    搜索知识库中的相关内容。
    """
    try:
        results = knowledge_base.search(
            query=query,
            category=category,
            limit=limit
        )
        return {
            "success": True,
            "data": results
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/list")
async def list_knowledge_items(
    category: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """获取知识库列表

    获取知识库中的所有知识项。
    """
    try:
        from app.services.knowledge_base import SimpleKnowledgeBase
        kb = SimpleKnowledgeBase()

        all_items = kb.get_all_knowledge()

        if category == "法规" or category == "审计准则":
            all_items = kb.get_regulations()
        elif category == "问题" or category == "审计问题":
            all_items = kb.get_issues()
        elif category == "案例" or category == "典型案例":
            all_items = kb.get_cases()

        total = len(all_items)
        items = all_items[offset:offset + limit]

        return {
            "success": True,
            "data": items,
            "total": total,
            "limit": limit,
            "offset": offset
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


def get_knowledge_base():
    from app.services.knowledge_base import AuditKnowledgeBase
    return AuditKnowledgeBase()


@router.get("/categories")
async def get_categories(current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    """获取知识库分类

    获取知识库的所有分类。
    """
    try:
        kb = get_knowledge_base()
        categories = kb.get_all_categories()
        return {
            "success": True,
            "data": categories
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ==================== 增强搜索 API ====================

@router.get("/enhanced-search")
async def enhanced_search(
    query: str,
    max_results: int = Query(10, ge=1, le=50),
    include_ai_answer: bool = Query(True),
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """增强网络搜索 - Tavily AI + 知识库

    使用 Tavily AI 搜索引擎进行实时网络搜索，
    支持 AI 生成答案和多源结果聚合。
    """
    try:
        from app.services.enhanced_web_search import get_enhanced_web_search
        
        service = get_enhanced_web_search()
        results = service.search(
            keyword=query,
            max_results=max_results,
            include_ai_answer=include_ai_answer
        )
        
        return {
            "success": True,
            "data": results
        }
    except Exception as e:
        logger.error(f"Enhanced search error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/search-status")
async def search_status(current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    """获取搜索服务状态

    返回 Tavily 搜索服务的配置状态。
    """
    try:
        from app.services.enhanced_web_search import get_enhanced_web_search
        
        service = get_enhanced_web_search()
        status = service.get_status()
        
        return {
            "success": True,
            "data": status
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e)
        }


@router.post("/deep-research")
async def deep_research(
    query: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """深度研究模式

    使用 Tavily 的深度研究模式，
    生成带引用的详细研究报告。
    """
    try:
        from app.services.enhanced_web_search import get_enhanced_web_search
        
        service = get_enhanced_web_search()
        results = service.tavily_research(query=query)
        
        return {
            "success": True,
            "data": results
        }
    except Exception as e:
        logger.error(f"Deep research error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
