"""Standard API response helpers - 统一响应格式。

修复要点:
  - api_success 返回格式与前端 client.ts 期望一致: {code: 0, data: ..., meta: ...}
  - api_error 返回格式与 error_handler.py 的 _format_response 一致
  - 添加完整的类型注解
"""
from __future__ import annotations

from typing import Any

from fastapi.responses import JSONResponse


def api_success(
    data: Any = None,
    message: str = "success",
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """构造成功响应 — 前端 client.ts 期望 {code: 0, data: ..., meta: ...}。

    Args:
        data: 业务数据(对象、列表或原始值)
        message: 成功消息(默认 "success")
        meta: 分页/游标等元信息(前端会合并到 data 顶层)

    Returns:
        统一格式的响应字典,code=0 表示成功
    """
    resp: dict[str, Any] = {"code": 0, "message": message, "data": data}
    if meta:
        resp["meta"] = meta
    return resp


def api_error(
    message: str = "error",
    code: int = -1,
    data: Any = None,
    status_code: int = 400,
) -> JSONResponse:
    """构造错误响应 — 与 error_handler.py 的 _format_response 格式一致。

    Args:
        message: 错误消息
        code: 业务错误码(负数表示业务错误,正数表示 HTTP 状态码)
        data: 附加错误详情
        status_code: HTTP 响应状态码

    Returns:
        JSONResponse,格式为 {code, message, data, request_id}
    """
    # 获取 request_id(与 error_handler 保持一致)
    try:
        from app.middleware import request_id_var
        rid = request_id_var.get("-")
    except Exception:
        rid = "-"

    return JSONResponse(
        status_code=status_code,
        content={
            "code": code,
            "message": message,
            "data": data,
            "request_id": rid,
        },
    )
