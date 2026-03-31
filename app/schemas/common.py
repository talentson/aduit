#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
通用Pydantic模型
提供统一的请求/响应模型和验证
"""
from typing import Optional, List, Any
from pydantic import BaseModel, Field, validator


class BaseRequest(BaseModel):
    """基础请求模型"""
    pass


class BaseResponse(BaseModel):
    """基础响应模型"""
    success: bool = True
    message: Optional[str] = None
    data: Optional[Any] = None


class ErrorResponse(BaseResponse):
    """错误响应模型"""
    success: bool = False
    error_code: Optional[str] = None
    error_details: Optional[dict] = None


class PaginationParams(BaseModel):
    """分页参数"""
    page: int = Field(default=1, ge=1, description="页码")
    page_size: int = Field(default=20, ge=1, le=100, description="每页数量")

    @validator('page_size')
    def validate_page_size(cls, v):
        if v > 100:
            raise ValueError('每页数量不能超过100')
        return v


class PaginatedResponse(BaseResponse):
    """分页响应模型"""
    total: int = Field(..., ge=0, description="总数量")
    page: int = Field(..., ge=1, description="当前页码")
    page_size: int = Field(..., ge=1, description="每页数量")
    total_pages: int = Field(..., ge=0, description="总页数")


class FileUploadRequest(BaseModel):
    """文件上传请求"""
    filename: str = Field(..., min_length=1, max_length=255, description="文件名")
    content_type: str = Field(..., description="文件类型")

    @validator('filename')
    def validate_filename(cls, v):
        # 检查危险字符
        dangerous_chars = '<>:"/\\|?*\x00-\x1f'
        if any(c in v for c in dangerous_chars):
            raise ValueError('文件名包含非法字符')
        # 检查路径遍历
        if '..' in v or '/' in v or '\\' in v:
            raise ValueError('文件名不能包含路径')
        return v


class DocumentAnalysisRequest(BaseModel):
    """文档分析请求"""
    project_name: str = Field(..., min_length=1, max_length=200, description="项目名称")
    audit_target: str = Field(..., min_length=1, max_length=200, description="审计对象")
    audit_period: str = Field(..., min_length=1, max_length=100, description="审计期间")
    audit_type: str = Field(default="general", max_length=50, description="审计类型")

    @validator('project_name', 'audit_target', 'audit_period')
    def validate_required_fields(cls, v):
        if not v or not v.strip():
            raise ValueError('该字段不能为空')
        # 清理危险字符
        dangerous = '<>"&;|\\$`'
        for char in dangerous:
            v = v.replace(char, '')
        return v.strip()


class ChatMessageRequest(BaseModel):
    """聊天消息请求"""
    session_id: str = Field(..., min_length=1, max_length=100, description="会话ID")
    message: str = Field(..., min_length=1, max_length=5000, description="消息内容")

    @validator('session_id')
    def validate_session_id(cls, v):
        # 只允许字母、数字、连字符、下划线
        import re
        if not re.match(r'^[a-zA-Z0-9_-]+$', v):
            raise ValueError('会话ID格式不正确')
        return v

    @validator('message')
    def validate_message(cls, v):
        if not v.strip():
            raise ValueError('消息不能为空')
        # 限制消息长度
        if len(v) > 5000:
            raise ValueError('消息长度不能超过5000字符')
        return v.strip()


class SearchRequest(BaseModel):
    """搜索请求"""
    keyword: str = Field(..., min_length=1, max_length=200, description="搜索关键词")
    filters: Optional[dict] = Field(default=None, description="过滤条件")

    @validator('keyword')
    def validate_keyword(cls, v):
        # 清理危险字符
        dangerous = '<>"&;|\\$`'
        for char in dangerous:
            v = v.replace(char, '')
        return v.strip()


class IDRequest(BaseModel):
    """ID请求"""
    id: str = Field(..., min_length=1, max_length=100, description="ID")

    @validator('id')
    def validate_id(cls, v):
        import re
        if not re.match(r'^[a-zA-Z0-9_-]+$', v):
            raise ValueError('ID格式不正确')
        return v
