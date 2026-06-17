"""API endpoint tests."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import create_app


class TestHealthAPI:
    """Test health check endpoints."""

    def setup_method(self):
        from app.core.container import reset_container
        reset_container()
        self.app = create_app()
        self.client = TestClient(self.app)

    def test_live_endpoint(self):
        response = self.client.get("/api/v1/health/live")
        assert response.status_code == 200
        data = response.json()
        assert data["data"]["status"] == "ok"

    def test_ping_endpoint(self):
        response = self.client.get("/api/v1/health/ping")
        assert response.status_code == 200
        assert response.json()["data"]["ping"] == "pong"


class TestAuthAPI:
    """Test auth endpoints."""

    def setup_method(self):
        from app.core.container import reset_container
        reset_container()
        self.app = create_app()
        self.client = TestClient(self.app)

    def test_login_missing_fields(self):
        response = self.client.post("/api/v1/auth/login", json={})
        assert response.status_code == 422  # validation error

    def test_register_validation(self):
        response = self.client.post("/api/v1/auth/register", json={
            "username": "u",
            "email": "not-an-email",
            "password": "12",
        })
        assert response.status_code == 422  # validation error


class TestProjectAPI:
    """Test project endpoints."""

    def setup_method(self):
        from app.core.container import reset_container
        reset_container()
        self.app = create_app()
        self.client = TestClient(self.app)

    def test_list_projects_unauthorized(self):
        response = self.client.get("/api/v1/projects/")
        assert response.status_code == 401  # no auth header

    def test_create_project_unauthorized(self):
        response = self.client.post("/api/v1/projects/", json={
            "name": "Test Project",
        })
        assert response.status_code == 401


class TestAnalysisAPI:
    """Test analysis endpoints."""

    def setup_method(self):
        from app.core.container import reset_container
        reset_container()
        self.app = create_app()
        self.client = TestClient(self.app)

    def test_chat_unauthorized(self):
        response = self.client.post("/api/v1/analysis/chat", json={
            "message": "Hello",
        })
        assert response.status_code == 401

    def test_analyze_unauthorized(self):
        response = self.client.post("/api/v1/analysis/analyze", json={
            "document_text": "This is a test document with enough text for analysis.",
        })
        assert response.status_code == 401


class TestKnowledgeAPI:
    """Test knowledge endpoints."""

    def setup_method(self):
        from app.core.container import reset_container
        reset_container()
        self.app = create_app()
        self.client = TestClient(self.app)

    def test_search_regulations_unauthorized(self):
        response = self.client.get("/api/v1/knowledge/regulations")
        assert response.status_code == 401


class TestSystemAPI:
    """Test system endpoints."""

    def setup_method(self):
        from app.core.container import reset_container
        reset_container()
        self.app = create_app()
        self.client = TestClient(self.app)

    def test_list_settings_unauthorized(self):
        response = self.client.get("/api/v1/system/settings")
        assert response.status_code == 401