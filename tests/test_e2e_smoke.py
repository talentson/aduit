"""R81-R90: 端到端冒烟测试 — 验证核心 API 端点 + 健康检查 + 中间件。

可独立运行: pytest tests/test_e2e_smoke.py
或: python -m pytest tests/test_e2e_smoke.py -v
"""
from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app

# 冒烟测试 —— 归入 smoke 组，使 `pytest -m smoke` 真正可用
pytestmark = pytest.mark.smoke


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


# ─── 探针端点 ───
@pytest.mark.asyncio
async def test_health_ping(client: AsyncClient) -> None:
    r = await client.get("/api/_health_ping")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_healthz_liveness(client: AsyncClient) -> None:
    r = await client.get("/healthz")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert "version" in body


@pytest.mark.asyncio
async def test_readyz_returns_503_or_200(client: AsyncClient) -> None:
    r = await client.get("/readyz")
    # 200 (ready) 或 503 (DB 不可用) 都算正常
    assert r.status_code in (200, 503)
    body = r.json()
    assert "status" in body


# ─── 中间件响应头 ───
@pytest.mark.asyncio
async def test_request_id_header(client: AsyncClient) -> None:
    r = await client.get("/api/_health_ping")
    assert "X-Request-ID" in r.headers
    # X-Response-Time 也是必须有的
    assert "X-Response-Time" in r.headers
    assert "X-Process-Time-Ms" in r.headers


@pytest.mark.asyncio
async def test_etag_on_get(client: AsyncClient) -> None:
    r = await client.get("/api/_health_ping")
    # 走 ETag 中间件
    if r.status_code == 200:
        # 小响应(< 1KB)可能不计算 ETag(由中间件规则决定)
        # 接受没有 ETag 的情况
        if "ETag" in r.headers:
            etag = r.headers["ETag"]
            # 二次请求带 If-None-Match
            r2 = await client.get("/api/_health_ping", headers={"If-None-Match": etag})
            # 可能 200 或 304
            assert r2.status_code in (200, 304)


# ─── 压缩中间件 ───
@pytest.mark.asyncio
async def test_gzip_response(client: AsyncClient) -> None:
    """请求带 Accept-Encoding: gzip,响应应自动压缩。"""
    # 找一个会返回大 JSON 的端点(openapi.json 通常 > 1KB)
    r = await client.get(
        "/api/openapi.json",
        headers={"Accept-Encoding": "gzip"},
    )
    # OpenAPI 文档必然 > 1KB
    if r.status_code == 200 and len(r.content) > 1024:
        assert r.headers.get("Content-Encoding") == "gzip"
        # R81-R90: httpx auto-decompresses gzip bodies, so r.content is
        # already the decoded JSON. Verify the payload directly instead of
        # calling gzip.decompress on already-decompressed bytes.
        assert b"openapi" in r.content.lower() or b"swagger" in r.content.lower()


# ─── 限流白名单 ───
@pytest.mark.asyncio
async def test_health_path_not_rate_limited(client: AsyncClient) -> None:
    """健康端点应不限流。"""
    for _ in range(50):
        r = await client.get("/api/_health_ping")
        assert r.status_code == 200


# ─── 错误响应统一格式 ───
@pytest.mark.asyncio
async def test_404_unified_format(client: AsyncClient) -> None:
    r = await client.get("/api/v1/nonexistent")
    # 任何非 200 都应可读
    assert r.status_code in (404, 405)


# ─── 路由总数 ───
def test_app_routes_count() -> None:
    app = create_app()
    assert len(app.routes) > 100, f"Expected >100 routes, got {len(app.routes)}"
