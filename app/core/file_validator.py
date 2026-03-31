"""
文件验证模块

该模块提供文件上传的安全验证功能，包括：
- 文件类型验证（魔法数字）
- MIME类型检测
- 文件大小限制
- 文件内容验证
- 危险文件检测

使用方法:
    from app.core.file_validator import FileValidator

    # 验证文件
    is_valid = FileValidator.validate_file(file_content, file_extension)
"""

import os
from typing import List, Tuple, Optional
from pathlib import Path
import re

# Windows兼容性：magic库在Windows上可能导致崩溃
import platform
MAGIC_AVAILABLE = False
if platform.system() != 'Windows':
    try:
        import magic
        MAGIC_AVAILABLE = True
    except (ImportError, Exception):
        MAGIC_AVAILABLE = False
else:
    # Windows上使用python-magic-bin或禁用magic
    try:
        import magic
        MAGIC_AVAILABLE = True
    except Exception:
        MAGIC_AVAILABLE = False

from app.core.config import config


class FileValidator:
    """文件验证器 - 提供全面的文件上传安全验证"""

    # 文件魔法数字映射
    MAGIC_NUMBERS = {
        # PDF
        b'%PDF-': '.pdf',

        # Office documents (ZIP-based)
        b'PK\x03\x04': ['.docx', '.xlsx', '.pptx', '.zip'],

        # Legacy Office
        b'\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1': ['.doc', '.xls', '.ppt'],

        # Images
        b'\xFF\xD8\xFF': ['.jpg', '.jpeg'],
        b'\x89PNG\r\n\x1A\n': '.png',
        b'GIF87a': '.gif',
        b'GIF89a': '.gif',
        b'BM': '.bmp',
        b'II*\x00': '.tiff',  # Little-endian TIFF
        b'MM\x00*': '.tiff',  # Big-endian TIFF
        b'\x49\x49\x2A\x00': '.tiff',
        b'\x4D\x4D\x00\x2A': '.tiff',
        b'WEBP': '.webp',

        # Text files (no magic number, but can detect BOM)
        b'\xEF\xBB\xBF': '.txt',  # UTF-8 BOM
        b'\xFF\xFE': '.txt',  # UTF-16 LE BOM
        b'\xFE\xFF': '.txt',  # UTF-16 BE BOM

        # Executables (dangerous)
        b'MZ': '.exe',
        b'\x7FELF': '.elf',
        b'\xCA\xFE\xBA\xBE': '.class',  # Java
        b'\xFE\xED\xFA': '.dylib',  # macOS
    }

    # 危险文件签名
    DANGEROUS_SIGNATURES = [
        b'\x4D\x5A',  # Windows可执行文件 (MZ)
        b'\x7F\x45\x4C\x46',  # ELF文件
        b'\xCA\xFE\xBA\xBE',  # Java类文件
        b'\x3C\x3F\x78\x6D\x6C',  # XML文件（可能包含恶意代码）
        b'\x3C\x21\x44\x4F\x43\x54\x59\x50\x45',  # HTML文件
        b'\x3C\x48\x54\x4D\x4C',  # HTML文件
    ]

    # MIME类型白名单
    ALLOWED_MIME_TYPES = {
        'application/pdf',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'application/vnd.openxmlformats-officedocument.presentationml.presentation',
        'application/msword',
        'application/vnd.ms-excel',
        'application/vnd.ms-powerpoint',
        'text/plain',
        'text/csv',
        'application/csv',
        'image/jpeg',
        'image/jpg',
        'image/png',
        'image/tiff',
        'image/bmp',
        'image/gif',
        'image/webp',
    }

    @classmethod
    def validate_file(
        cls,
        file_content: bytes,
        file_extension: str,
        file_size: int,
        check_magic: bool = True,
        check_mime: bool = True
    ) -> Tuple[bool, str]:
        """
        全面验证文件

        Args:
            file_content: 文件内容字节
            file_extension: 文件扩展名（如 '.pdf'）
            file_size: 文件大小（字节）
            check_magic: 是否检查魔法数字
            check_mime: 是否检查MIME类型

        Returns:
            (is_valid, error_message): 验证结果和错误信息

        Raises:
            ValueError: 当文件内容为空时
        """
        # 1. 检查文件内容是否为空
        if not file_content:
            return False, "文件内容为空"

        # 2. 检查文件大小
        max_size = getattr(config, 'MAX_FILE_SIZE', 50 * 1024 * 1024)
        if file_size > max_size:
            return False, f"文件大小超过限制 ({max_size / 1024 / 1024:.0f}MB)"

        # 3. 检查文件扩展名
        allowed_extensions = getattr(config, 'ALLOWED_EXTENSIONS', [])
        if file_extension.lower() not in allowed_extensions:
            return False, f"不支持的文件类型: {file_extension}"

        # 4. 检查危险文件签名
        for signature in cls.DANGEROUS_SIGNATURES:
            if file_content.startswith(signature):
                return False, "检测到潜在的恶意文件"

        # 5. 检查魔法数字
        if check_magic and MAGIC_AVAILABLE:
            is_valid, message = cls.validate_magic_number(file_content, file_extension)
            if not is_valid:
                return False, message

        # 6. 检查MIME类型
        if check_mime and MAGIC_AVAILABLE:
            is_valid, message = cls.validate_mime_type(file_content, file_extension)
            if not is_valid:
                return False, message

        return True, "文件验证通过"

    @classmethod
    def validate_magic_number(cls, file_content: bytes, claimed_ext: str) -> Tuple[bool, str]:
        """
        验证文件内容的魔法数字与声明的扩展名是否匹配

        Args:
            file_content: 文件内容字节
            claimed_ext: 声明的文件扩展名（如 '.pdf'）

        Returns:
            (is_valid, error_message): 验证结果和错误信息
        """
        if not file_content:
            return False, "文件内容为空"

        claimed_ext = claimed_ext.lower()

        # 检查文件前几个字节
        for magic_sig, allowed_exts in cls.MAGIC_NUMBERS.items():
            if file_content.startswith(magic_sig):
                # 找到匹配的魔法数字
                if isinstance(allowed_exts, list):
                    # ZIP文件可以匹配多种扩展名
                    if claimed_ext in allowed_exts:
                        return True, "文件类型验证通过"
                else:
                    # 精确匹配
                    if claimed_ext == allowed_exts:
                        return True, "文件类型验证通过"

                # 魔法数字匹配但扩展名不匹配
                return False, f"文件内容为{allowed_exts}类型，但扩展名为{claimed_ext}"

        # 如果是文本文件，可能没有魔法数字，进行额外检查
        if claimed_ext in ['.txt', '.csv']:
            # 简单检查是否为纯文本
            try:
                file_content[:1000].decode('utf-8')
                return True, "文件类型验证通过"
            except UnicodeDecodeError:
                return False, "文件不是有效的文本文件"

        # 没有匹配的魔法数字
        return False, f"无法识别的文件类型，扩展名: {claimed_ext}"

    @classmethod
    def validate_mime_type(cls, file_content: bytes, claimed_ext: str) -> Tuple[bool, str]:
        """
        验证文件的MIME类型

        Args:
            file_content: 文件内容字节
            claimed_ext: 声明的文件扩展名

        Returns:
            (is_valid, error_message): 验证结果和错误信息
        """
        if not MAGIC_AVAILABLE:
            return True, "MIME类型检测不可用，跳过验证"

        try:
            ms = magic.Magic(mime=True)
            actual_mime = ms.from_buffer(file_content)

            # 检查MIME类型是否在白名单中
            if actual_mime not in cls.ALLOWED_MIME_TYPES:
                return False, f"不支持的MIME类型: {actual_mime}"

            # 检查MIME类型与扩展名是否匹配
            ext_mime_map = {
                '.pdf': 'application/pdf',
                '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                '.pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
                '.doc': 'application/msword',
                '.xls': 'application/vnd.ms-excel',
                '.jpg': 'image/jpeg',
                '.jpeg': 'image/jpeg',
                '.png': 'image/png',
                '.bmp': 'image/bmp',
                '.gif': 'image/gif',
                '.tiff': 'image/tiff',
                '.tif': 'image/tiff',
                '.webp': 'image/webp',
                '.txt': 'text/plain',
                '.csv': ['text/csv', 'application/csv'],
            }

            expected_mimes = ext_mime_map.get(claimed_ext.lower())
            if expected_mimes:
                if isinstance(expected_mimes, list):
                    if actual_mime not in expected_mimes:
                        return False, f"MIME类型不匹配: 预期{expected_mimes}，实际{actual_mime}"
                else:
                    if actual_mime != expected_mimes:
                        return False, f"MIME类型不匹配: 预期{expected_mimes}，实际{actual_mime}"

            return True, "MIME类型验证通过"

        except Exception as e:
            # MIME类型检测失败，但不应阻止文件上传
            return True, f"MIME类型检测失败: {str(e)}，跳过验证"

    @classmethod
    def sanitize_filename(cls, filename: str) -> str:
        """
        清理文件名，移除危险字符

        Args:
            filename: 原始文件名

        Returns:
            清理后的安全文件名
        """
        # 移除路径遍历字符
        filename = filename.replace('..', '').replace('/', '').replace('\\', '')

        # 移除危险字符
        filename = re.sub(r'[<>:"|?*\x00-\x1f]', '', filename)

        # 限制文件名长度
        name, ext = os.path.splitext(filename)
        if len(name) > 200:
            name = name[:200]

        # 限制扩展名长度
        if len(ext) > 20:
            ext = ext[:20]

        return name + ext

    @classmethod
    def get_file_info(cls, file_content: bytes, filename: str) -> dict:
        """
        获取文件详细信息

        Args:
            file_content: 文件内容字节
            filename: 文件名

        Returns:
            包含文件信息的字典
        """
        file_size = len(file_content)
        file_ext = Path(filename).suffix.lower()

        info = {
            'filename': filename,
            'extension': file_ext,
            'size': file_size,
            'size_human': f"{file_size / 1024:.2f} KB" if file_size < 1024 * 1024 else f"{file_size / 1024 / 1024:.2f} MB"
        }

        # 尝试获取MIME类型
        if MAGIC_AVAILABLE and file_content:
            try:
                ms = magic.Magic(mime=True)
                info['mime_type'] = ms.from_buffer(file_content)

                # 获取文件类型描述
                ms_desc = magic.Magic()
                info['file_type'] = ms_desc.from_buffer(file_content)
            except Exception:
                pass

        return info
