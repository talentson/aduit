"""异常处理单元测试 - Round 5 验证。

目的: 确认每种异常类型都走专属 handler,无死代码。
"""
from __future__ import annotations

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient

from app.api.error_handler import (
    app_error_handler,
    http_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from app.core.exceptions import (
    AppError,
    AuthError,
    NotFoundError,
    ValidationError,
)


@pytest.fixture
def app():
    """创建一个最小测试 app,挂上所有 handler。"""
    application = FastAPI()
    application.add_exception_handler(HTTPException, http_exception_handler)
    application.add_exception_handler(AppError, app_error_handler)
    application.add_exception_handler(RequestValidationError, validation_exception_handler)
    application.add_exception_handler(Exception, unhandled_exception_handler)

    @application.get("/http_exc")
    def http_exc():
        raise HTTPException(status_code=404, detail="not found here")

    @application.get("/app_error")
    def app_error():
        raise NotFoundError("资源未找到", resource="User", resource_id="abc-123")

    @application.get("/auth_error")
    def auth_error():
        raise AuthError("无效凭据")

    @application.get("/validation_error")
    def validation_error():
        raise ValidationError("字段不合法", details={"field": "username"})

    @application.get("/unhandled")
    def unhandled():
        raise ValueError("something unexpected")

    @application.post("/req_validation")
    def req_validation(payload: int):  # type 必须为 int,非 int 会触发 422
        return {"ok": True}

    return application


@pytest.fixture
def client(app):
    return TestClient(app, raise_server_exceptions=False)


def test_http_exception_handler_uses_specific_handler(client):
    """HTTPException 走 http_exception_handler,返回 404 + code=404。"""
    r = client.get("/http_exc")
    assert r.status_code == 404
    body = r.json()
    assert body["code"] == 404
    assert body["message"] == "not found here"


def test_app_error_handler_uses_specific_handler(client):
    """AppError 走 app_error_handler,返回 404 + code='not_found'。"""
    r = client.get("/app_error")
    assert r.status_code == 404
    body = r.json()
    assert body["code"] == "not_found"
    assert "资源未找到" in body["message"]


def test_auth_error_handler(client):
    """AuthError 走 app_error_handler,返回 401 + code='auth_error'。"""
    r = client.get("/auth_error")
    assert r.status_code == 401
    body = r.json()
    assert body["code"] == "auth_error"


def test_validation_error_handler(client):
    """ValidationError 走 app_error_handler,返回 422 + code='validation_error'。"""
    r = client.get("/validation_error")
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == "validation_error"


def test_unhandled_exception_caught_by_fallback(client):
    """ValueError 等未匹配异常走 unhandled_exception_handler,返回 500。"""
    r = client.get("/unhandled")
    assert r.status_code == 500
    body = r.json()
    assert body["code"] == "internal_error"
    assert "服务器内部错误" in body["message"]


def test_unhandled_database_error_logs_no_sql_bind_parameters(app, caplog):
    from sqlalchemy.exc import IntegrityError

    secret_note = "复核意见中的绝密内容不得进入异常日志"

    @app.get("/database_error_with_review_note")
    def database_error_with_review_note():
        raise IntegrityError(
            "UPDATE workbench_masked_exports SET review_note = ?",
            {"note": secret_note},
            Exception("UNIQUE constraint failed"),
        )

    client = TestClient(app, raise_server_exceptions=False)
    with caplog.at_level("ERROR"):
        response = client.get("/database_error_with_review_note")

    assert response.status_code == 500
    assert secret_note not in caplog.text
    assert "UPDATE workbench_masked_exports" not in caplog.text
    assert "sql_statement_and_parameters_omitted" in caplog.text


def test_request_validation_error(client):
    """RequestValidationError 走 validation_exception_handler,返回 422 + 字段级错误。"""
    # 传入字符串而非 int,触发 RequestValidationError
    r = client.post("/req_validation", json={"payload": "not_an_int"})
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == 422
    assert isinstance(body["data"], list)
    assert len(body["data"]) > 0


def test_response_format_consistent(client):
    """所有 handler 返回统一格式: {code, message, data, request_id}。"""
    for path in ["/http_exc", "/app_error", "/auth_error", "/validation_error", "/unhandled"]:
        r = client.get(path)
        body = r.json()
        for key in ("code", "message", "data", "request_id"):
            assert key in body, f"missing {key} for {path}: {body}"
