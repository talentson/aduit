#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
输入验证模块
提供统一的输入验证和安全检查功能
"""
import re
from typing import Optional, List, Pattern
from pathlib import Path


class ValidationError(Exception):
    """验证错误异常"""
    pass


class InputValidator:
    """输入验证器"""

    # 危险字符模式
    DANGEROUS_CHARS = re.compile(r'[<>'"&;|\\$`\x00-\x1f]')

    # 文件名非法字符
    ILLEGAL_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

    # SQL注入模式
    SQL_INJECTION_PATTERNS = [
        re.compile(r'(\b(SELECT|INSERT|UPDATE|DELETE|DROP|CREATE|ALTER|EXEC|EXECUTE)\b)', re.IGNORECASE),
        re.compile(r'(\b(OR|AND)\b\s+\d+\s*=\s*\d+)', re.IGNORECASE),
        re.compile(r'(union\s+select)', re.IGNORECASE),
        re.compile(r'(;\s*drop\s+table)', re.IGNORECASE),
    ]

    # 路径遍历模式
    PATH_TRAVERSAL_PATTERN = re.compile(r'\.\./|\.\.\\|%2e%2e%2f|%2e%2e/', re.IGNORECASE)

    # 允许的文件扩展名
    ALLOWED_EXTENSIONS = {
        '.pdf', '.docx', '.doc', '.xlsx', '.xls',
        '.txt', '.csv', '.json', '.xml', '.html'
    }

    @classmethod
    def sanitize_string(cls, value: str, max_length: int = 1000, allow_empty: bool = False) -> str:
        """
        清理字符串输入

        Args:
            value: 输入字符串
            max_length: 最大长度
            allow_empty: 是否允许空字符串

        Returns:
            清理后的字符串

        Raises:
            ValidationError: 验证失败
        """
        if not isinstance(value, str):
            raise ValidationError(f"输入必须是字符串，当前类型: {type(value)}")

        if not allow_empty and not value.strip():
            raise ValidationError("输入不能为空")

        # 检查长度
        if len(value) > max_length:
            raise ValidationError(f"输入长度超过限制: {len(value)} > {max_length}")

        # 移除危险字符
        sanitized = cls.DANGEROUS_CHARS.sub('', value)

        return sanitized.strip()

    @classmethod
    def validate_filename(cls, filename: str, allow_extensions: Optional[set] = None) -> str:
        """
        验证文件名

        Args:
            filename: 文件名
            allow_extensions: 允许的扩展名集合

        Returns:
            验证通过的文件名

        Raises:
            ValidationError: 验证失败
        """
        if not filename:
            raise ValidationError("文件名不能为空")

        # 检查路径遍历
        if cls.PATH_TRAVERSAL_PATTERN.search(filename):
            raise ValidationError("文件名包含非法路径遍历字符")

        # 检查非法字符
        if cls.ILLEGAL_FILENAME_CHARS.search(filename):
            raise ValidationError("文件名包含非法字符")

        # 检查扩展名
        ext = Path(filename).suffix.lower()
        allowed = allow_extensions or cls.ALLOWED_EXTENSIONS

        if ext not in allowed:
            raise ValidationError(f"不支持的文件类型: {ext}，允许的类型: {', '.join(allowed)}")

        return filename

    @classmethod
    def validate_sql_input(cls, value: str) -> str:
        """
        验证SQL输入，防止SQL注入

        Args:
            value: 输入字符串

        Returns:
            验证通过的字符串

        Raises:
            ValidationError: 检测到SQL注入
        """
        if not value:
            return value

        for pattern in cls.SQL_INJECTION_PATTERNS:
            if pattern.search(value):
                raise ValidationError("输入包含潜在的SQL注入风险")

        return value

    @classmethod
    def validate_id(cls, value: str, pattern: Optional[str] = None) -> str:
        """
        验证ID格式

        Args:
            value: ID字符串
            pattern: 自定义正则模式

        Returns:
            验证通过的ID

        Raises:
            ValidationError: 验证失败
        """
        if not value:
            raise ValidationError("ID不能为空")

        if pattern:
            if not re.match(pattern, value):
                raise ValidationError(f"ID格式不符合要求: {value}")
        else:
            # 默认只允许字母、数字、下划线、连字符
            if not re.match(r'^[a-zA-Z0-9_-]+$', value):
                raise ValidationError(f"ID包含非法字符: {value}")

        return value

    @classmethod
    def validate_email(cls, email: str) -> str:
        """
        验证邮箱格式

        Args:
            email: 邮箱地址

        Returns:
            验证通过的邮箱

        Raises:
            ValidationError: 验证失败
        """
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(pattern, email):
            raise ValidationError(f"邮箱格式不正确: {email}")
        return email

    @classmethod
    def validate_phone(cls, phone: str) -> str:
        """
        验证手机号格式

        Args:
            phone: 手机号

        Returns:
            验证通过的手机号

        Raises:
            ValidationError: 验证失败
        """
        # 中国手机号格式
        pattern = r'^1[3-9]\d{9}$'
        if not re.match(pattern, phone):
            raise ValidationError(f"手机号格式不正确: {phone}")
        return phone


class FileValidator:
    """文件验证器"""

    # 最大文件大小 (10MB)
    MAX_FILE_SIZE = 10 * 1024 * 1024

    # 危险文件签名
    DANGEROUS_SIGNATURES = [
        b'\x4D\x5A',  # Windows可执行文件
        b'\x7F\x45\x4C\x46',  # ELF文件
        b'\xCA\xFE\xBA\xBE',  # Java类文件
        b'\x50\x4B\x03\x04',  # ZIP (可能包含危险文件)
    ]

    @classmethod
    def validate_file_size(cls, content: bytes, max_size: Optional[int] = None) -> bool:
        """
        验证文件大小

        Args:
            content: 文件内容
            max_size: 最大大小（字节）

        Returns:
            是否通过验证

        Raises:
            ValidationError: 文件过大
        """
        max_size = max_size or cls.MAX_FILE_SIZE

        if len(content) > max_size:
            raise ValidationError(
                f"文件大小超过限制: {len(content)} bytes > {max_size} bytes"
            )

        return True

    @classmethod
    def validate_file_content(cls, content: bytes) -> bool:
        """
        验证文件内容，检查危险签名

        Args:
            content: 文件内容

        Returns:
            是否通过验证

        Raises:
            ValidationError: 包含危险签名
        """
        if not content:
            raise ValidationError("文件内容不能为空")

        # 检查危险签名
        for signature in cls.DANGEROUS_SIGNATURES:
            if content.startswith(signature):
                raise ValidationError("文件类型不安全，可能包含可执行代码")

        return True

    @classmethod
    def validate_upload_file(cls, filename: str, content: bytes,
                           allowed_extensions: Optional[set] = None,
                           max_size: Optional[int] = None) -> tuple:
        """
        完整验证上传文件

        Args:
            filename: 文件名
            content: 文件内容
            allowed_extensions: 允许的扩展名
            max_size: 最大大小

        Returns:
            (验证通过的文件名, 文件内容)

        Raises:
            ValidationError: 验证失败
        """
        # 验证文件名
        valid_filename = InputValidator.validate_filename(filename, allowed_extensions)

        # 验证文件大小
        cls.validate_file_size(content, max_size)

        # 验证文件内容
        cls.validate_file_content(content)

        return valid_filename, content


# 便捷函数
def sanitize_input(value: str, max_length: int = 1000) -> str:
    """清理输入字符串"""
    return InputValidator.sanitize_string(value, max_length)


def validate_filename(filename: str) -> str:
    """验证文件名"""
    return InputValidator.validate_filename(filename)


def validate_id(value: str) -> str:
    """验证ID"""
    return InputValidator.validate_id(value)
