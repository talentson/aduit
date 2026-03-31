"""
API集成测试
测试新增的API端点
"""

import pytest
from httpx import AsyncClient


class TestKnowledgeAPI:
    """测试知识库API"""

    @pytest.mark.asyncio
    async def test_get_formats(self, client: AsyncClient, auth_headers: dict):
        response = await client.get("/api/v1/knowledge/formats", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert len(data["formats"]) > 0

    @pytest.mark.asyncio
    async def test_get_stats(self, client: AsyncClient, auth_headers: dict):
        response = await client.get("/api/v1/knowledge/stats", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True

    @pytest.mark.asyncio
    async def test_search(self, client: AsyncClient, auth_headers: dict):
        response = await client.post(
            "/api/v1/knowledge/search",
            json={"query": "审计", "top_k": 5},
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert "results" in data


class TestAuditRulesAPI:
    """测试审计规则API"""

    @pytest.mark.asyncio
    async def test_get_rules(self, client: AsyncClient, auth_headers: dict):
        response = await client.get("/api/v1/audit-rules/", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert len(data["rules"]) > 0

    @pytest.mark.asyncio
    async def test_get_categories(self, client: AsyncClient, auth_headers: dict):
        response = await client.get(
            "/api/v1/audit-rules/categories", headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "procurement" in data["categories"]

    @pytest.mark.asyncio
    async def test_match_rules(self, client: AsyncClient, auth_headers: dict):
        response = await client.post(
            "/api/v1/audit-rules/match",
            json={"text": "发现未招标直接委托的情况", "top_k": 5},
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data["matches"]) > 0

    @pytest.mark.asyncio
    async def test_get_stats(self, client: AsyncClient, auth_headers: dict):
        response = await client.get("/api/v1/audit-rules/stats", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True

    @pytest.mark.asyncio
    async def test_detect_conflicts(self, client: AsyncClient, auth_headers: dict):
        response = await client.get(
            "/api/v1/audit-rules/conflicts", headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True


class TestDocumentGenerationAPI:
    """测试文档生成API"""

    @pytest.mark.asyncio
    async def test_get_templates(self, client: AsyncClient, auth_headers: dict):
        response = await client.get("/api/v1/documents/templates", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert len(data["templates"]) > 0

    @pytest.mark.asyncio
    async def test_get_template_types(self, client: AsyncClient, auth_headers: dict):
        response = await client.get(
            "/api/v1/documents/template-types", headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True

    @pytest.mark.asyncio
    async def test_render_template(self, client: AsyncClient, auth_headers: dict):
        response = await client.post(
            "/api/v1/documents/render",
            json={
                "template_id": "TPL001",
                "variables": {
                    "project_name": "测试项目",
                    "audit_target": "测试单位",
                    "audit_period": "2024年",
                    "report_date": "2024-03-01",
                    "audit_basis": "审计依据",
                    "target基本情况": "单位基本情况",
                    "suggestions": "审计建议",
                    "auditor组长": "张三",
                    "auditor成员": "李四",
                },
            },
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "测试项目" in data["content"]

    @pytest.mark.asyncio
    async def test_render_template_missing_vars(
        self, client: AsyncClient, auth_headers: dict
    ):
        response = await client.post(
            "/api/v1/documents/render",
            json={
                "template_id": "TPL001",
                "variables": {"project_name": "测试项目"},
            },
            headers=auth_headers,
        )
        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_export_document(
        self, client: AsyncClient, auth_headers: dict, tmp_path
    ):
        response = await client.post(
            "/api/v1/documents/export",
            json={
                "content": "测试内容",
                "title": "测试文档",
                "format": "txt",
            },
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True

    @pytest.mark.asyncio
    async def test_get_export_formats(self, client: AsyncClient, auth_headers: dict):
        response = await client.get("/api/v1/documents/formats", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert len(data["formats"]) == 4

    @pytest.mark.asyncio
    async def test_generate_issue_description(
        self, client: AsyncClient, auth_headers: dict
    ):
        response = await client.post(
            "/api/v1/documents/generate-issue-description",
            params={
                "rule_name": "未招标直接委托",
                "evidence": "发现某项目未经招标直接委托实施",
                "amount": 100000,
                "severity": "重大",
            },
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "未招标直接委托" in data["description"]

    @pytest.mark.asyncio
    async def test_generate_report_section(
        self, client: AsyncClient, auth_headers: dict
    ):
        response = await client.post(
            "/api/v1/documents/generate-report-section",
            json={
                "issues": [
                    {
                        "name": "问题1",
                        "description": "描述1",
                        "severity": "重大",
                        "category": "采购",
                        "regulation_basis": ["法规1"],
                        "handling_suggestion": "建议1",
                    }
                ],
                "section_type": "issues",
            },
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "问题1" in data["content"]
