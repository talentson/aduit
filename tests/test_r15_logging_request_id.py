"""R15 日志 + request_id 全链路测试。

验证:
  - current_request_id() 在无上下文时返回 '-'
  - bind_request_id() 临时设置并在 with 退出后还原
  - RequestIDFilter 把 request_id 注入到 LogRecord
  - log_event() 把字段附加到日志
  - middleware 端到端:响应头回传 X-Request-ID
"""
import logging
from io import StringIO

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.logging import JsonFormatter, get_logger, log_event, setup_logging
from app.middleware.request_id import (
    RequestIDFilter,
    RequestIDMiddleware,
    bind_request_id,
    current_request_id,
    new_request_id,
    request_id_var,
)


def setup_function(_):
    """每个测试前重置 request_id 上下文。"""
    request_id_var.set("-")


def test_current_request_id_default():
    assert current_request_id() == "-"


def test_bind_request_id_temporary():
    rid = "test-rid-12345"
    with bind_request_id(rid):
        assert current_request_id() == rid
    # 退出后还原
    assert current_request_id() == "-"


def test_bind_request_id_restores_previous():
    """嵌套 bind 时退出后还原到上一个值。"""
    with bind_request_id("outer-rid-12345"):
        with bind_request_id("inner-rid-12345"):
            assert current_request_id() == "inner-rid-12345"
        assert current_request_id() == "outer-rid-12345"
    assert current_request_id() == "-"


def test_new_request_id_is_uuid_format():
    rid = new_request_id()
    # UUID 4 格式:8-4-4-4-12 = 36 字符
    assert len(rid) == 36
    assert rid.count("-") == 4


def test_request_id_filter_injects_into_record():
    f = RequestIDFilter()
    record = logging.LogRecord(
        name="test", level=logging.INFO, pathname="", lineno=0,
        msg="hello", args=(), exc_info=None,
    )
    with bind_request_id("filter-rid-12345"):
        assert f.filter(record) is True
        assert record.request_id == "filter-rid-12345"


def test_log_event_includes_request_id():
    """log_event 应该把 request_id 写入 LogRecord。"""
    buf = StringIO()
    handler = logging.StreamHandler(buf)
    handler.setFormatter(JsonFormatter())
    handler.addFilter(RequestIDFilter())

    logger = logging.getLogger("test_r15_audit")
    logger.handlers = [handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False

    with bind_request_id("event-rid-12345"):
        log_event(logger, logging.INFO, "user login", user_id=42, ip="1.2.3.4")

    output = buf.getvalue()
    assert "user login" in output
    assert "event-rid-12345" in output
    assert "user_id" in output and "42" in output
    assert "ip" in output and "1.2.3.4" in output


def test_log_event_explicit_request_id_overrides_context():
    buf = StringIO()
    handler = logging.StreamHandler(buf)
    handler.setFormatter(JsonFormatter())
    handler.addFilter(RequestIDFilter())

    logger = logging.getLogger("test_r15_audit2")
    logger.handlers = [handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False

    with bind_request_id("context-rid-12345"):
        log_event(logger, logging.INFO, "explicit", request_id="override-rid-12345")

    assert "override-rid-12345" in buf.getvalue()


def test_middleware_integration_echo_header():
    """Middleware 端到端: 客户端 X-Request-ID 应回传到响应头。"""
    app = FastAPI()
    app.add_middleware(RequestIDMiddleware)

    @app.get("/ping")
    async def _ping():
        return {"rid": current_request_id()}

    c = TestClient(app)
    r = c.get("/ping", headers={"X-Request-ID": "client-rid-12345"})
    assert r.status_code == 200
    assert r.headers["X-Request-ID"] == "client-rid-12345"
    assert "X-Process-Time-Ms" in r.headers
    body = r.json()
    # service 内 current_request_id() 应拿到 middleware 设置的值
    assert body["rid"] == "client-rid-12345"


def test_middleware_generates_id_when_missing():
    app = FastAPI()
    app.add_middleware(RequestIDMiddleware)

    @app.get("/ping")
    async def _ping():
        return {"rid": current_request_id()}

    c = TestClient(app)
    r = c.get("/ping")
    rid_header = r.headers.get("X-Request-ID")
    assert rid_header is not None
    assert len(rid_header) >= 8
    assert r.json()["rid"] == rid_header


def test_middleware_sanitizes_invalid_id():
    """非法字符的 request_id 应该被替换为 UUID。"""
    app = FastAPI()
    app.add_middleware(RequestIDMiddleware)

    @app.get("/ping")
    async def _ping():
        return {"rid": current_request_id()}

    c = TestClient(app)
    # 包含特殊字符:应该被替换
    r = c.get("/ping", headers={"X-Request-ID": "bad/rid with spaces!"})
    rid_header = r.headers["X-Request-ID"]
    # 应该是 UUID (被替换)
    assert "/" not in rid_header
    assert " " not in rid_header
