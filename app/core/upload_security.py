"""
文件上传验证中间件

提供文件上传的安全验证功能，包括：
- 文件大小限制
- 文件类型验证（扩展名、魔法数字、MIME类型）
- 危险文件检测
- 文件名清理

使用方法：
    from app.core.upload_security import upload_security_middleware

    @app.post("/upload")
    async def upload_endpoint(file: UploadFile = File(...)):
        # 自动验证
        pass
"""

import os
import uuid
from pathlib import Path
from typing import List, Optional
from fastapi import UploadFile, HTTPException, status
from fastapi.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from fastapi.requests import Request

from app.core.file_validator import FileValidator
from app.core.logger import logger


class FileUploadSecurityMiddleware(BaseHTTPMiddleware):
    """文件上传安全验证中间件"""

    def __init__(self, app, max_file_size: int = 10 * 1024 * 1024):
        """
        初始化中间件

        Args:
            app: FastAPI应用实例
            max_file_size: 最大文件大小（字节）
        """
        super().__init__(app)
        self.max_file_size = max_file_size

    async def dispatch(self, request: Request, call_next):
        """处理请求"""
        # 只处理文件上传请求
        if request.method == "POST" and "multipart/form-data" in request.headers.get("content-type", ""):
            try:
                # 读取请求体
                body = await request.body()

                # 检查请求体大小
                if len(body) > self.max_file_size * 10:  # 10倍限制，允许多文件
                    logger.warning(f"请求体过大: {len(body)} bytes")
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"请求体过大，最大允许 {self.max_file_size * 10 / 1024 / 1024:.0f}MB"
                    )
            except Exception as e:
                logger.error(f"文件上传验证失败: {e}")
                if isinstance(e, HTTPException):
                    raise
                raise HTTPException(status_code=400, detail=str(e))

        response = await call_next(request)
        return response


class SecureFileUploadHandler:
    """安全的文件上传处理器"""

    def __init__(self, upload_dir: Path):
        """
        初始化处理器

        Args:
            upload_dir: 上传目录
        """
        self.upload_dir = Path(upload_dir)
        self.upload_dir.mkdir(parents=True, exist_ok=True)

    async def save_file(
        self,
        file: UploadFile,
        validate: bool = True,
        check_magic: bool = True,
        check_mime: bool = True
    ) -> dict:
        """
        保存上传的文件（带验证）

        Args:
            file: FastAPI UploadFile对象
            validate: 是否验证文件
            check_magic: 是否检查魔法数字
            check_mime: 是否检查MIME类型

        Returns:
            包含文件信息的字典
        """
        # 读取文件内容
        content = await file.read()

        # 生成安全的文件名
        safe_filename = FileValidator.sanitize_filename(file.filename or "unknown")
        file_ext = Path(safe_filename).suffix

        # 验证文件
        if validate:
            is_valid, error_msg = FileValidator.validate_file(
                file_content=content,
                file_extension=file_ext,
                file_size=len(content),
                check_magic=check_magic,
                check_mime=check_mime
            )

            if not is_valid:
                logger.warning(f"文件验证失败: {file.filename} - {error_msg}")
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"文件验证失败: {error_msg}"
                )

        # 生成唯一文件名
        unique_filename = f"{uuid.uuid4().hex}_{safe_filename}"
        file_path = self.upload_dir / unique_filename

        # 保存文件
        try:
            with open(file_path, "wb") as f:
                f.write(content)
        except Exception as e:
            logger.error(f"文件保存失败: {file_path} - {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"文件保存失败: {str(e)}"
            )

        # 获取文件信息
        file_info = FileValidator.get_file_info(content, safe_filename)
        file_info.update({
            "original_filename": file.filename,
            "saved_filename": unique_filename,
            "file_path": str(file_path),
            "upload_time": str(Path(file_path).stat().st_mtime),
        })

        logger.info(f"文件上传成功: {file.filename} -> {unique_filename}")
        return file_info

    async def save_multiple_files(
        self,
        files: List[UploadFile],
        max_files: int = 20,
        validate: bool = True
    ) -> List[dict]:
        """
        保存多个文件

        Args:
            files: 文件列表
            max_files: 最大文件数
            validate: 是否验证文件

        Returns:
            文件信息列表
        """
        if len(files) > max_files:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"最多支持上传 {max_files} 个文件"
            )

        results = []
        for file in files:
            try:
                file_info = await self.save_file(file, validate=validate)
                results.append(file_info)
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"文件 {file.filename} 保存失败: {e}")
                # 继续处理其他文件
                continue

        return results

    def cleanup_old_files(self, days: int = 7):
        """
        清理旧文件

        Args:
            days: 文件保留天数
        """
        import time
        from datetime import datetime, timedelta

        cutoff_time = time.time() - (days * 24 * 3600)
        cleaned = 0

        for file_path in self.upload_dir.iterdir():
            if file_path.is_file() and file_path.stat().st_mtime < cutoff_time:
                try:
                    file_path.unlink()
                    cleaned += 1
                    logger.info(f"清理旧文件: {file_path.name}")
                except Exception as e:
                    logger.error(f"清理文件失败 {file_path}: {e}")

        logger.info(f"清理完成，共删除 {cleaned} 个文件")


# 创建全局处理器实例
from app.core.config import config

upload_handler = SecureFileUploadHandler(config.UPLOAD_DIR)


def get_upload_handler():
    """获取文件上传处理器（用于依赖注入）"""
    return upload_handler
