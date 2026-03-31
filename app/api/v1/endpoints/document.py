# 文档处理API端点

from fastapi import APIRouter, Depends, HTTPException, File, UploadFile, Response
from typing import Dict, Any, List
from fastapi.responses import FileResponse
from pathlib import Path
import os
from app.core.logger import logger
from app.services.document_parser import create_parser
from app.services.docx_report_generator import DocxReportGenerator as ReportGenerator
from app.utils.security import input_validator
from app.auth.jwt import get_current_user, User
from app.database import SessionLocal
from app.database.models import Document
from sqlalchemy import select

router = APIRouter()

# 文档存储目录
DOCUMENTS_DIR = Path("./app/uploads/documents")
DOCUMENTS_DIR.mkdir(parents=True, exist_ok=True)


@router.post("/parse")
async def parse_document(files: List[UploadFile] = File(...)) -> Dict[str, Any]:
    """解析文档
    
    上传文档文件，解析文档内容。
    """
    try:
        # 验证文件类型和大小
        allowed_extensions = [".pdf", ".docx", ".doc", ".txt"]
        max_file_size = 20 * 1024 * 1024  # 20MB
        
        for file in files:
            # 验证文件扩展名
            if not input_validator.validate_file_extension(file.filename, allowed_extensions):
                raise HTTPException(status_code=400, detail=f"不支持的文件类型: {file.filename}")
            
            # 验证文件大小
            content = await file.read()
            if len(content) > max_file_size:
                raise HTTPException(status_code=400, detail=f"文件大小超过限制: {file.filename}")
            
            # 重置文件指针
            await file.seek(0)
        
        # 保存上传的文件
        file_paths = []
        for file in files:
            # 保存文件到临时目录
            import tempfile
            import os
            with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(file.filename)[1]) as temp_file:
                content = await file.read()
                temp_file.write(content)
                file_paths.append(temp_file.name)
        
        # 解析文档
        parser = create_parser(enable_ocr=True)
        result = parser.parse_files(file_paths)
        
        # 清理临时文件
        for path in file_paths:
            try:
                os.remove(path)
            except OSError:
                pass
        
        return {
            "success": True,
            "data": result
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Document parsing failed: {e}")
        raise HTTPException(status_code=500, detail="解析文档失败")


@router.post("/generate")
async def generate_document(doc_type: str, data: Dict[str, Any]) -> Dict[str, Any]:
    """生成文档

    基于模板和数据生成审计文档。
    """
    try:
        generator = ReportGenerator()
        file_path = generator.generate(doc_type, data)
        return {
            "success": True,
            "data": {
                "file_path": file_path
            }
        }
    except Exception as e:
        logger.error(f"Document generation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{document_id}/preview")
async def preview_document(
    document_id: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """预览文档

    返回文档的预览信息或内容
    """
    try:
        with SessionLocal() as session:
            # 查找文档
            query = select(Document).where(Document.id == int(document_id))
            result = session.execute(query)
            document = result.scalar_one_or_none()

            if not document:
                raise HTTPException(status_code=404, detail="文档不存在")

            # 检查文件是否存在
            file_path = Path(document.file_path) if document.file_path else None
            if not file_path or not file_path.exists():
                raise HTTPException(status_code=404, detail="文件不存在")

            # 根据文件类型返回预览信息
            file_extension = file_path.suffix.lower()
            preview_info = {
                "document_id": document.id,
                "name": document.name,
                "file_type": file_extension,
                "file_size": file_path.stat().st_size,
                "created_at": document.created_at.isoformat() if document.created_at else None,
            }

            # 对于文本文件,可以返回部分内容
            if file_extension in ['.txt', '.md']:
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read(1000)  # 读取前1000个字符
                    preview_info["content"] = content
                    preview_info["content_type"] = "text/plain"
            # 对于其他文件类型,返回文件信息
            else:
                preview_info["preview_url"] = f"/api/v1/documents/{document_id}/download"
                preview_info["content_type"] = "application/octet-stream"

            return {
                "success": True,
                "data": preview_info
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"文档预览失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{document_id}/download")
async def download_document(
    document_id: str,
    current_user: User = Depends(get_current_user)
) -> FileResponse:
    """下载文档

    返回文档文件供下载
    """
    try:
        with SessionLocal() as session:
            # 查找文档
            query = select(Document).where(Document.id == int(document_id))
            result = session.execute(query)
            document = result.scalar_one_or_none()

            if not document:
                raise HTTPException(status_code=404, detail="文档不存在")

            # 检查文件是否存在
            file_path = Path(document.file_path) if document.file_path else None
            if not file_path or not file_path.exists():
                raise HTTPException(status_code=404, detail="文件不存在")

            # 根据文件扩展名设置Content-Type
            content_type_map = {
                '.pdf': 'application/pdf',
                '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                '.doc': 'application/msword',
                '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                '.xls': 'application/vnd.ms-excel',
                '.txt': 'text/plain',
                '.md': 'text/markdown',
            }

            content_type = content_type_map.get(file_path.suffix.lower(), 'application/octet-stream')

            return FileResponse(
                path=str(file_path),
                media_type=content_type,
                filename=document.name,
                as_attachment=True  # 强制下载
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"文档下载失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/list")
async def list_documents(
    current_user: User = Depends(get_current_user),
    doc_type: str = None,
    limit: int = 20
) -> Dict[str, Any]:
    """获取文档列表

    返回用户可访问的文档列表
    """
    try:
        with SessionLocal() as session:
            query = select(Document).order_by(Document.created_at.desc())

            # 按类型过滤
            if doc_type:
                query = query.where(Document.doc_type == doc_type)

            # 限制返回数量
            query = query.limit(limit)

            result = session.execute(query)
            documents = result.scalars().all()

            document_list = []
            for doc in documents:
                # 计算文件大小
                size = 0
                if doc.file_path:
                    file_path = Path(doc.file_path)
                    if file_path.exists():
                        size = file_path.stat().st_size

                document_list.append({
                    "id": doc.id,
                    "name": doc.name,
                    "type": doc.doc_type,
                    "size": size,
                    "status": doc.status or "draft",
                    "created_at": doc.created_at.isoformat() if doc.created_at else None,
                })

            return {
                "success": True,
                "data": document_list,
                "total": len(document_list)
            }
    except Exception as e:
        logger.error(f"获取文档列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{document_id}")
async def delete_document(
    document_id: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """删除文档

    删除指定的文档
    """
    try:
        with SessionLocal() as session:
            # 查找文档
            query = select(Document).where(Document.id == int(document_id))
            result = session.execute(query)
            document = result.scalar_one_or_none()

            if not document:
                raise HTTPException(status_code=404, detail="文档不存在")

            # 删除文件
            if document.file_path:
                file_path = Path(document.file_path)
                if file_path.exists():
                    try:
                        file_path.unlink()
                    except Exception as e:
                        logger.warning(f"删除文件失败: {e}")

            # 删除数据库记录
            session.delete(document)
            session.commit()

            return {
                "success": True,
                "message": "文档删除成功"
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除文档失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
