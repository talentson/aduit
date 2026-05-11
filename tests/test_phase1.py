"""Phase 1 完成验证测试"""
import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app


@pytest.fixture
def client():
    transport = ASGITransport(app=app)
    with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


class TestPhase1Complete:
    """验证所有P0问题已修复"""

    def test_health_check(self, client):
        """健康检查必须返回200"""
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "healthy"

    def test_no_duplicate_routes(self):
        """不应有重复路由"""
        routes = [r.path for r in app.routes]
        from collections import Counter
        counts = Counter(routes)
        duplicates = {
            path: count for path, count in counts.items()
            if count > 1 and path not in ("/openapi.json", "/docs", "/redoc")
        }
        assert len(duplicates) == 0, f"Found duplicate routes: {duplicates}"

    def test_document_upload_endpoint_exists(self, client):
        """文档上传端点必须存在"""
        resp = client.get("/api/v1/documents/upload")
        assert resp.status_code != 404, "Document upload endpoint not found"

    def test_knowledge_search_endpoint_exists(self, client):
        """知识库搜索端点必须存在"""
        resp = client.post("/api/v1/knowledge/search", json={"query": "test"})
        assert resp.status_code != 404, "Knowledge search endpoint not found"

    def test_api_v1_core_routes_exist(self, client):
        """核心业务路由必须存在"""
        core_routes = [
            "/api/v1/knowledge/list",
            "/api/v1/documents",
            "/api/v1/audit",
            "/api/v1/reports",
            "/api/v1/evidence",
            "/api/v1/working-papers",
            "/api/v1/knowledge-graph",
            "/api/v1/regulations",
        ]
        for route in core_routes:
            resp = client.get(route)
            assert resp.status_code != 404, f"Route {route} not found (404)"

    def test_ai_routes_exist(self, client):
        """AI路由必须存在"""
        ai_routes = [
            "/api/v1/ai/legal-documents",
            "/api/v1/ai/issues",
            "/api/v1/ai-assistant/chat",
        ]
        for route in ai_routes:
            resp = client.get(route)
            assert resp.status_code != 404, f"AI Route {route} not found (404)"
