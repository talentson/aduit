"""
测试API认证 - 验证无认证端点修复
"""
import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app


@pytest.fixture
async def client():
    """创建异步测试客户端"""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


class TestForensicsAuth:
    """测试取证单端点认证"""

    @pytest.mark.asyncio
    async def test_forensics_requires_auth(self, client):
        """验证取证单端点需要认证"""
        response = await client.get("/api/v1/forensics/")
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_forensics_post_requires_auth(self, client):
        """验证创建取证单需要认证"""
        response = await client.post("/api/v1/forensics/", json={
            "project_name": "test",
            "audit_target": "test",
            "audit_period": "2024",
            "matters": "test"
        })
        assert response.status_code == 401


class TestWorkingPaperAuth:
    """测试工作底稿端点认证"""

    @pytest.mark.asyncio
    async def test_working_paper_requires_auth(self, client):
        """验证工作底稿端点需要认证"""
        response = await client.get("/api/v1/working-paper/")
        assert response.status_code == 401
