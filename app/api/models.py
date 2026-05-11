from typing import Any, Generic, Optional, TypeVar
from pydantic import BaseModel

T = TypeVar("T")


class APIResponse(BaseModel, Generic[T]):
    success: bool
    data: Optional[T] = None
    message: str = ""
    error: Optional[dict] = None

    class Config:
        arbitrary_types_allowed = True


class APIError(BaseModel):
    code: str
    detail: str


def success_response(data: Any = None, message: str = "操作成功") -> dict:
    return {"success": True, "data": data, "message": message, "error": None}


def error_response(code: str, detail: str, message: str = "操作失败") -> dict:
    return {"success": False, "data": None, "message": message, "error": {"code": code, "detail": detail}}
