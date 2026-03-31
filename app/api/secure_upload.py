"""
创建增强的文件上传API端点，集成安全验证
"""

from fastapi import APIRouter, Depends, File, Form, UploadFile, HTTPException, status
from typing import List, Dict, Any
import uuid
from pathlib import Path

from app.core.upload_security import upload_handler
from app.core.logger import logger

from app.api.deps import get_current_active_user

router = APIRouter(

    dependencies=[Depends(get_current_active_user)]

)


@router.post("/secure-upload/single")
async def secure_upload_single(
    file: UploadFile = File(..., description="要上传的文件"),
    project_name: str = Form(default="", description="项目名称"),
    validate: bool = Form(default=True, description="是否验证文件内容")
):
    """
    安全的文件上传端点（单文件）

    安全特性：
    - 文件大小限制（10MB）
    - 文件类型验证（扩展名、魔法数字、MIME类型）
    - 危险文件检测
    - 文件名清理（防止路径遍历）
    """
    try:
        # 使用安全的文件上传处理器
        file_info = await upload_handler.save_file(
            file=file,
            validate=validate,
            check_magic=True,
            check_mime=True
        )

        return {
            "success": True,
            "message": "文件上传成功",
            "file": file_info,
            "project": project_name
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"文件上传失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"文件上传失败: {str(e)}"
        )


@router.post("/secure-upload/multiple")
async def secure_upload_multiple(
    files: List[UploadFile] = File(..., description="要上传的文件列表"),
    project_name: str = Form(default="", description="项目名称"),
    max_files: int = Form(default=20, description="最大文件数量"),
    validate: bool = Form(default=True, description="是否验证文件内容")
):
    """
    安全的文件上传端点（多文件）

    安全特性：
    - 文件数量限制
    - 文件大小限制
    - 文件类型验证
    - 危险文件检测
    - 文件名清理
    """
    try:
        # 验证文件数量
        if len(files) > max_files:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"最多支持上传 {max_files} 个文件"
            )

        # 使用安全的文件上传处理器
        file_infos = await upload_handler.save_multiple_files(
            files=files,
            max_files=max_files,
            validate=validate
        )

        return {
            "success": True,
            "message": f"成功上传 {len(file_infos)} 个文件",
            "files": file_infos,
            "project": project_name
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"文件批量上传失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"文件批量上传失败: {str(e)}"
        )


@router.delete("/secure-upload/{filename}")
async def delete_uploaded_file(filename: str):
    """
    删除已上传的文件

    Args:
        filename: 文件名
    """
    try:
        # 清理文件名
        safe_filename = Path(filename).name
        file_path = upload_handler.upload_dir / safe_filename

        if not file_path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="文件不存在"
            )

        # 删除文件
        file_path.unlink()
        logger.info(f"文件删除成功: {safe_filename}")

        return {
            "success": True,
            "message": "文件删除成功",
            "filename": safe_filename
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"文件删除失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"文件删除失败: {str(e)}"
        )


@router.post("/secure-upload/cleanup")
async def cleanup_old_files(days: int = 7):
    """
    清理旧文件

    Args:
        days: 文件保留天数
    """
    try:
        upload_handler.cleanup_old_files(days=days)

        return {
            "success": True,
            "message": f"已清理 {days} 天前的旧文件"
        }

    except Exception as e:
        logger.error(f"清理旧文件失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"清理失败: {str(e)}"
        )


@router.get("/secure-upload/list")
async def list_uploaded_files():
    """
    列出所有已上传的文件
    """
    try:
        files = []
        for file_path in upload_handler.upload_dir.iterdir():
            if file_path.is_file():
                stat = file_path.stat()
                files.append({
                    "filename": file_path.name,
                    "size": stat.st_size,
                    "size_human": f"{stat.st_size / 1024:.2f} KB" if stat.st_size < 1024 * 1024 else f"{stat.st_size / 1024 / 1024:.2f} MB",
                    "upload_time": stat.st_mtime,
                    "path": str(file_path)
                })

        # 按上传时间排序（最新在前）
        files.sort(key=lambda x: x["upload_time"], reverse=True)

        return {
            "success": True,
            "count": len(files),
            "files": files
        }

    except Exception as e:
        logger.error(f"列出文件失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"列出文件失败: {str(e)}"
        )
