"""
文件验证器
验证上传文件的格式和大小
"""

from typing import List, Optional
from fastapi import UploadFile
from app.core.logger import logger


class FileValidationError(Exception):
    """文件验证异常"""
    pass


class UnsupportedFormatError(FileValidationError):
    """不支持的文件格式异常"""
    
    def __init__(self, format: str, supported_formats: List[str]):
        self.format = format
        self.supported_formats = supported_formats
        message = f"不支持的文件格式: {format}. 支持的格式: {', '.join(supported_formats)}"
        super().__init__(message)


class FileTooLargeError(FileValidationError):
    """文件过大异常"""
    
    def __init__(self, size: int, max_size: int):
        self.size = size
        self.max_size = max_size
        message = f"文件大小 {size} 字节超过限制 {max_size} 字节"
        super().__init__(message)


class FileValidator:
    """文件验证器"""
    
    # 支持的文件格式
    SUPPORTED_FORMATS = {
        # Word文档
        "application/msword": ".doc",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
        
        # Excel文档
        "application/vnd.ms-excel": ".xls",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
        
        # PDF文档
        "application/pdf": ".pdf",
        
        # 图片格式
        "image/png": ".png",
        "image/jpeg": ".jpg",
        "image/jpg": ".jpg",
        
        # 文本格式
        "text/plain": ".txt"
    }
    
    # 文件大小限制(50MB)
    MAX_FILE_SIZE = 50 * 1024 * 1024
    
    # 需要OCR的格式
    OCR_FORMATS = {
        "application/pdf",
        "image/png",
        "image/jpeg",
        "image/jpg"
    }
    
    def __init__(self, max_size: Optional[int] = None):
        """
        初始化文件验证器
        
        Args:
            max_size: 最大文件大小(字节),默认50MB
        """
        self.max_size = max_size or self.MAX_FILE_SIZE
    
    def validate(self, file: UploadFile) -> dict:
        """
        验证文件
        
        Args:
            file: 上传的文件
            
        Returns:
            验证结果
            
        Raises:
            UnsupportedFormatError: 不支持的格式
            FileTooLargeError: 文件过大
        """
        # 验证文件格式
        if file.content_type not in self.SUPPORTED_FORMATS:
            raise UnsupportedFormatError(
                file.content_type or "unknown",
                list(self.SUPPORTED_FORMATS.keys())
            )
        
        # 验证文件大小
        if hasattr(file, 'size') and file.size > self.max_size:
            raise FileTooLargeError(file.size, self.max_size)
        
        # 返回验证结果
        return {
            "valid": True,
            "content_type": file.content_type,
            "extension": self.SUPPORTED_FORMATS[file.content_type],
            "needs_ocr": file.content_type in self.OCR_FORMATS,
            "filename": file.filename
        }
    
    def validate_batch(self, files: List[UploadFile]) -> List[dict]:
        """
        批量验证文件
        
        Args:
            files: 文件列表
            
        Returns:
            验证结果列表
        """
        results = []
        
        for file in files:
            try:
                result = self.validate(file)
                results.append(result)
            except FileValidationError as e:
                results.append({
                    "valid": False,
                    "error": str(e),
                    "filename": file.filename
                })
        
        return results
    
    def is_supported(self, content_type: str) -> bool:
        """
        检查格式是否支持
        
        Args:
            content_type: 内容类型
            
        Returns:
            是否支持
        """
        return content_type in self.SUPPORTED_FORMATS
    
    def needs_ocr(self, content_type: str) -> bool:
        """
        检查是否需要OCR
        
        Args:
            content_type: 内容类型
            
        Returns:
            是否需要OCR
        """
        return content_type in self.OCR_FORMATS
    
    def get_extension(self, content_type: str) -> Optional[str]:
        """
        获取文件扩展名
        
        Args:
            content_type: 内容类型
            
        Returns:
            扩展名
        """
        return self.SUPPORTED_FORMATS.get(content_type)
    
    def get_supported_formats(self) -> dict:
        """
        获取支持的格式列表
        
        Returns:
            支持的格式
        """
        return {
            "formats": list(self.SUPPORTED_FORMATS.keys()),
            "extensions": list(self.SUPPORTED_FORMATS.values()),
            "max_size": self.max_size,
            "max_size_mb": self.max_size / (1024 * 1024)
        }
