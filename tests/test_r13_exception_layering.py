"""R13 异常分层测试。

验证:
  - errors helper 抛出的异常类型正确
  - AppError 序列化字段 (to_dict) 正确
  - error_handler 接管后能产生统一响应
"""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.errors import (
    bad_request,
    conflict,
    db_error,
    forbidden,
    not_found,
    service_error,
    unauthorized,
)
from app.core.exceptions import (
    AppError,
    AuthError,
    ConflictError,
    DatabaseError,
    ForbiddenError,
    NotFoundError,
    ServiceError,
    ValidationError,
)


def test_not_found_helper():
    e = not_found("问题", "abc-123")
    assert isinstance(e, NotFoundError)
    assert isinstance(e, AppError)
    assert e.status_code == 404
    assert e.code == "not_found"
    assert e.details == {"resource": "问题", "id": "abc-123"}


def test_bad_request_helper():
    e = bad_request("参数 x 缺失", {"field": "x"})
    assert isinstance(e, ValidationError)
    assert e.status_code == 422
    assert e.code == "validation_error"
    assert e.details == {"field": "x"}


def test_unauthorized_helper():
    e = unauthorized("token 失效")
    assert isinstance(e, AuthError)
    assert e.status_code == 401


def test_forbidden_helper():
    e = forbidden("role 不匹配")
    assert isinstance(e, ForbiddenError)
    assert e.status_code == 403


def test_conflict_helper():
    e = conflict("username 已存在", {"username": "admin"})
    assert isinstance(e, ConflictError)
    assert e.status_code == 409


def test_db_error_helper():
    e = db_error("insert", "violates unique")
    assert isinstance(e, DatabaseError)
    assert e.status_code == 500
    assert e.details["op"] == "insert"


def test_service_error_helper():
    e = service_error("knowledge.search", "搜索失败")
    assert isinstance(e, ServiceError)
    assert e.status_code == 500
    assert e.details["service"] == "knowledge.search"


def test_to_dict_includes_details():
    e = AppError(message="x", code="x_code", status_code=400, details={"a": 1})
    d = e.to_dict()
    assert d == {"code": "x_code", "message": "x", "status_code": 400, "details": {"a": 1}}


def test_to_dict_omits_empty_details():
    e = AppError(message="y")
    d = e.to_dict()
    assert "details" not in d


def test_error_handler_integration():
    """通过 TestClient 验证 AppError handler 正常返回统一响应格式。"""
    from app.api.error_handler import app_error_handler

    app = FastAPI()

    @app.get("/raise/notfound")
    async def _raise_nf():
        raise not_found("Foo", "bar")

    @app.get("/raise/badreq")
    async def _raise_br():
        raise bad_request("invalid input")

    @app.get("/raise/svc")
    async def _raise_svc():
        raise service_error("test.svc", "boom")

    app.add_exception_handler(AppError, app_error_handler)

    c = TestClient(app, raise_server_exceptions=False)
    r1 = c.get("/raise/notfound")
    assert r1.status_code == 404
    body1 = r1.json()
    assert body1["code"] == "not_found"
    assert body1["message"] == "Foo不存在"
    assert body1["data"]["id"] == "bar"
    assert "request_id" in body1

    r2 = c.get("/raise/badreq")
    assert r2.status_code == 422
    assert r2.json()["code"] == "validation_error"

    r3 = c.get("/raise/svc")
    assert r3.status_code == 500
    assert r3.json()["code"] == "service_error"
    assert r3.json()["data"]["service"] == "test.svc"
