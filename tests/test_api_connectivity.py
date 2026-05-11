"""
前后端API联通性验证测试
测试所有前端声明的API端点是否在后端正确注册，避免404错误。
"""

import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock

from app.main import app
from app.auth.jwt import get_current_user
from app.database import User
from app.domain.entities import UserRole

client = TestClient(app)


class MockUser:
    id = 1
    username = "test_user"
    email = "test@example.com"
    role = UserRole.ADMIN
    is_active = True
    is_superuser = True
    mfa_enabled = False
    created_at = None
    last_login = None
    full_name = "Test User"


class MockUserService:
    async def register(self, **kwargs):
        return MagicMock(id=1, username=kwargs.get("username"), email=kwargs.get("email"),
                         role=UserRole.VIEWER, created_at=None)

    async def authenticate(self, username, password):
        user = MagicMock(id=1, username=username, email="test@example.com",
                         role=UserRole.ADMIN, is_active=True, last_login=None)
        return user

    async def change_password(self, user_id, old_password, new_password):
        return True


@pytest.fixture(autouse=True)
def override_dependencies():
    app.dependency_overrides[get_current_user] = lambda: MockUser()
    from app.api.deps import get_user_service, get_current_active_user
    app.dependency_overrides[get_user_service] = lambda: MockUserService()
    app.dependency_overrides[get_current_active_user] = lambda: MockUser()
    yield
    app.dependency_overrides.clear()


class TestAuthEndpoints:

    def test_login_route_registered(self):
        """POST /api/v1/auth/login"""
        resp = client.post("/api/v1/auth/login", json={"username": "admin", "password": "123456"})
        assert resp.status_code not in (404, 500), f"Expected non-404/500, got {resp.status_code}"

    def test_register_route_registered(self):
        """POST /api/v1/auth/register"""
        resp = client.post("/api/v1/auth/register", json={
            "username": "newuser",
            "email": "new@example.com",
            "password": "123456"
        })
        assert resp.status_code not in (404, 500), f"Expected non-404/500, got {resp.status_code}"

    def test_logout_route_registered(self):
        """POST /api/v1/auth/logout"""
        resp = client.post("/api/v1/auth/logout")
        assert resp.status_code not in (404, 500), f"Expected non-404/500, got {resp.status_code}"

    def test_me_route_registered(self):
        """GET /api/v1/auth/me"""
        resp = client.get("/api/v1/auth/me")
        assert resp.status_code not in (404, 500), f"Expected non-404/500, got {resp.status_code}"

    def test_change_password_route_registered(self):
        """POST /api/v1/auth/change-password"""
        resp = client.post("/api/v1/auth/change-password", json={
            "old_password": "old", "new_password": "new123456"
        })
        assert resp.status_code not in (404, 500), f"Expected non-404/500, got {resp.status_code}"

    def test_mfa_setup_route_registered(self):
        """POST /api/v1/auth/mfa/setup"""
        resp = client.post("/api/v1/auth/mfa/setup")
        assert resp.status_code not in (404, 500), f"Expected non-404/500, got {resp.status_code}"

    def test_mfa_enable_route_registered(self):
        """POST /api/v1/auth/mfa/enable"""
        resp = client.post("/api/v1/auth/mfa/enable", json={"token": "123456"})
        assert resp.status_code not in (404, 500), f"Expected non-404/500, got {resp.status_code}"

    def test_mfa_disable_route_registered(self):
        """POST /api/v1/auth/mfa/disable"""
        resp = client.post("/api/v1/auth/mfa/disable", json={"password": "123456"})
        assert resp.status_code not in (404, 500), f"Expected non-404/500, got {resp.status_code}"


class TestAuditEndpoints:

    def test_projects_list_route_registered(self):
        """GET /api/v1/audit/projects"""
        resp = client.get("/api/v1/audit/projects")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_get_project_route_registered(self):
        """GET /api/v1/audit/projects/{id}"""
        resp = client.get("/api/v1/audit/projects/1")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_create_project_route_registered(self):
        """POST /api/v1/audit/projects"""
        resp = client.post("/api/v1/audit/projects", json={"name": "Test"})
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_analyze_route_registered(self):
        """POST /api/v1/audit/projects/{id}/analyze"""
        resp = client.post("/api/v1/audit/projects/1/analyze")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_issues_route_registered(self):
        """GET /api/v1/audit/projects/{id}/issues"""
        resp = client.get("/api/v1/audit/projects/1/issues")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_update_issue_route_registered(self):
        """PUT /api/v1/audit/issues/{id}"""
        resp = client.put("/api/v1/audit/issues/1", json={"status": "已处理"})
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_sync_status_route_registered(self):
        """GET /api/v1/audit/projects/{id}/sync-status"""
        resp = client.get("/api/v1/audit/projects/1/sync-status")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_sync_route_registered(self):
        """POST /api/v1/audit/projects/{id}/sync"""
        resp = client.post("/api/v1/audit/projects/1/sync")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_sync_logs_route_registered(self):
        """GET /api/v1/audit/projects/{id}/sync-logs"""
        resp = client.get("/api/v1/audit/projects/1/sync-logs")
        assert resp.status_code not in (404,), f"Unexpected 404"


class TestDocumentEndpoints:

    def test_parse_route_registered(self):
        """POST /api/v1/document/parse (multipart)"""
        resp = client.post("/api/v1/document/parse")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_list_route_registered(self):
        """GET /api/v1/document/list"""
        resp = client.get("/api/v1/document/list")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_content_route_registered(self):
        """GET /api/v1/document/{id}/content"""
        resp = client.get("/api/v1/document/1/content")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_preview_route_registered(self):
        """GET /api/v1/document/{id}/preview"""
        resp = client.get("/api/v1/document/1/preview")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_download_route_registered(self):
        """GET /api/v1/document/{id}/download"""
        resp = client.get("/api/v1/document/1/download")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_generate_route_registered(self):
        """POST /api/v1/document/generate"""
        resp = client.post("/api/v1/document/generate", json={"template": "standard", "project_id": "1"})
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_delete_route_registered(self):
        """DELETE /api/v1/document/{id}"""
        resp = client.delete("/api/v1/document/1")
        assert resp.status_code not in (404,), f"Unexpected 404"


class TestAIEndpoints:

    def test_chat_route_registered(self):
        """POST /api/v1/ai/chat"""
        resp = client.post("/api/v1/ai/chat?query=测试")
        assert resp.status_code not in (404, 500), f"Unexpected {resp.status_code}"

    def test_analyze_route_registered(self):
        """POST /api/v1/ai/analyze"""
        resp = client.post("/api/v1/ai/analyze", json={"test": "data"})
        assert resp.status_code not in (404, 500), f"Unexpected {resp.status_code}"

    def test_generate_route_registered(self):
        """POST /api/v1/ai/generate"""
        resp = client.post("/api/v1/ai/generate?prompt=测试")
        assert resp.status_code not in (404, 500), f"Unexpected {resp.status_code}"


class TestBankFlowEndpoints:

    def test_import_route_registered(self):
        """POST /api/v1/bank-flow/import"""
        resp = client.post("/api/v1/bank-flow/import")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_analyze_route_registered(self):
        """POST /api/v1/bank-flow/analyze"""
        resp = client.post("/api/v1/bank-flow/analyze")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_Analyze_route_registered(self):
        """POST /api/v1/bank-flow/Analyze (capital A)"""
        resp = client.post("/api/v1/bank-flow/Analyze")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_suspicious_route_registered(self):
        """GET /api/v1/bank-flow/analyze/suspicious"""
        resp = client.get("/api/v1/bank-flow/analyze/suspicious")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_patterns_route_registered(self):
        """GET /api/v1/bank-flow/analyze/patterns"""
        resp = client.get("/api/v1/bank-flow/analyze/patterns")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_anomalies_route_registered(self):
        """GET /api/v1/bank-flow/analyze/anomalies"""
        resp = client.get("/api/v1/bank-flow/analyze/anomalies")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_visualization_route_registered(self):
        """GET /api/v1/bank-flow/visualization"""
        resp = client.get("/api/v1/bank-flow/visualization")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_stats_route_registered(self):
        """GET /api/v1/bank-flow/stats"""
        resp = client.get("/api/v1/bank-flow/stats")
        assert resp.status_code not in (404,), f"Unexpected 404"


class TestForensicsEndpoints:

    def test_create_route_registered(self):
        """POST /api/v1/forensics/"""
        resp = client.post("/api/v1/forensics/", json={
            "project_name": "Test", "audit_target": "Target",
            "audit_period": "2024", "matters": "Test matters"
        })
        assert resp.status_code not in (404, 500), f"Unexpected {resp.status_code}"

    def test_list_route_registered(self):
        """GET /api/v1/forensics/"""
        resp = client.get("/api/v1/forensics/")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_get_route_registered(self):
        """GET /api/v1/forensics/{id}"""
        resp = client.get("/api/v1/forensics/1")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_update_route_registered(self):
        """PUT /api/v1/forensics/{id}"""
        resp = client.put("/api/v1/forensics/1", json={"test": "data"})
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_delete_route_registered(self):
        """DELETE /api/v1/forensics/{id}"""
        resp = client.delete("/api/v1/forensics/1")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_legal_provisions_route_registered(self):
        """POST /api/v1/forensics/{id}/legal-provisions"""
        resp = client.post("/api/v1/forensics/1/legal-provisions")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_ai_assistance_route_registered(self):
        """POST /api/v1/forensics/{id}/ai-assistance"""
        resp = client.post("/api/v1/forensics/1/ai-assistance?query=test")
        assert resp.status_code not in (404,), f"Unexpected 404"


class TestWorkingPaperEndpoints:

    def test_from_forensics_route_registered(self):
        """POST /api/v1/working-paper/from-forensics"""
        resp = client.post("/api/v1/working-paper/from-forensics?forensics_id=1")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_custom_route_registered(self):
        """POST /api/v1/working-paper/custom"""
        resp = client.post("/api/v1/working-paper/custom", json={"test": "data"})
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_templates_route_registered(self):
        """GET /api/v1/working-paper/templates"""
        resp = client.get("/api/v1/working-paper/templates")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_list_route_registered(self):
        """GET /api/v1/working-paper"""
        resp = client.get("/api/v1/working-paper")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_get_route_registered(self):
        """GET /api/v1/working-paper/{id}"""
        resp = client.get("/api/v1/working-paper/1")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_update_route_registered(self):
        """PUT /api/v1/working-paper/{id}"""
        resp = client.put("/api/v1/working-paper/1", json={"test": "data"})
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_delete_route_registered(self):
        """DELETE /api/v1/working-paper/{id}"""
        resp = client.delete("/api/v1/working-paper/1")
        assert resp.status_code not in (404,), f"Unexpected 404"


class TestKnowledgeEndpoints:

    def test_search_route_registered(self):
        """GET /api/v1/knowledge/search"""
        resp = client.get("/api/v1/knowledge/search?query=test")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_list_route_registered(self):
        """GET /api/v1/knowledge/list"""
        resp = client.get("/api/v1/knowledge/list")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_create_route_registered(self):
        """POST /api/v1/knowledge"""
        resp = client.post("/api/v1/knowledge", json={
            "title": "Test", "content": "Content", "category": "法规", "tags": ["test"]
        })
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_get_route_registered(self):
        """GET /api/v1/knowledge/{id}"""
        resp = client.get("/api/v1/knowledge/test-id")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_update_route_registered(self):
        """PUT /api/v1/knowledge/{id}"""
        resp = client.put("/api/v1/knowledge/test-id", json={"title": "Updated"})
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_delete_route_registered(self):
        """DELETE /api/v1/knowledge/{id}"""
        resp = client.delete("/api/v1/knowledge/test-id")
        assert resp.status_code not in (404,), f"Unexpected 404"


class TestKnowledgeGraphEndpoints:

    def test_get_graph_route_registered(self):
        """GET /api/v1/graph"""
        resp = client.get("/api/v1/graph")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_get_node_route_registered(self):
        """GET /api/v1/graph/nodes/{id}"""
        resp = client.get("/api/v1/graph/nodes/test-node")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_create_node_route_registered(self):
        """POST /api/v1/graph/nodes"""
        resp = client.post("/api/v1/graph/nodes", json={"name": "Test Node"})
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_update_node_route_registered(self):
        """PUT /api/v1/graph/nodes/{id}"""
        resp = client.put("/api/v1/graph/nodes/test-node", json={"name": "Updated"})
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_delete_node_route_registered(self):
        """DELETE /api/v1/graph/nodes/{id}"""
        resp = client.delete("/api/v1/graph/nodes/test-node")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_search_route_registered(self):
        """GET /api/v1/graph/search"""
        resp = client.get("/api/v1/graph/search?keyword=test")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_stats_route_registered(self):
        """GET /api/v1/graph/stats"""
        resp = client.get("/api/v1/graph/stats")
        assert resp.status_code not in (404,), f"Unexpected 404"


class TestSettingsEndpoints:

    def test_profile_get_route_registered(self):
        """GET /api/v1/settings/profile"""
        resp = client.get("/api/v1/settings/profile")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_profile_update_route_registered(self):
        """PUT /api/v1/settings/profile"""
        resp = client.put("/api/v1/settings/profile", json={"email": "new@example.com"})
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_settings_change_password_route_registered(self):
        """POST /api/v1/settings/change-password"""
        resp = client.post("/api/v1/settings/change-password", json={
            "old_password": "old", "new_password": "new123456"
        })
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_notifications_get_route_registered(self):
        """GET /api/v1/settings/notifications"""
        resp = client.get("/api/v1/settings/notifications")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_notifications_update_route_registered(self):
        """PUT /api/v1/settings/notifications"""
        resp = client.put("/api/v1/settings/notifications", json={"audit_issue_alert": True})
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_system_settings_get_route_registered(self):
        """GET /api/v1/settings/system"""
        resp = client.get("/api/v1/settings/system")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_system_settings_update_route_registered(self):
        """PUT /api/v1/settings/system"""
        resp = client.put("/api/v1/settings/system", json={"language": "zh-CN"})
        assert resp.status_code not in (404,), f"Unexpected 404"


class TestSyncEndpoints:

    def test_import_tasks_route_registered(self):
        """GET /api/v1/sync/import-tasks"""
        resp = client.get("/api/v1/sync/import-tasks")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_export_tasks_route_registered(self):
        """GET /api/v1/sync/export-tasks"""
        resp = client.get("/api/v1/sync/export-tasks")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_stats_route_registered(self):
        """GET /api/v1/sync/stats"""
        resp = client.get("/api/v1/sync/stats")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_cancel_task_route_registered(self):
        """POST /api/v1/sync/tasks/{id}/cancel"""
        resp = client.post("/api/v1/sync/tasks/test-task/cancel")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_retry_task_route_registered(self):
        """POST /api/v1/sync/tasks/{id}/retry"""
        resp = client.post("/api/v1/sync/tasks/test-task/retry")
        assert resp.status_code not in (404,), f"Unexpected 404"


class TestDataCollectionEndpoints:

    def test_collect_route_registered(self):
        """POST /api/v1/data-collection/collect"""
        resp = client.post("/api/v1/data-collection/collect", json={
            "audit_id": "1", "project_name": "Test"
        })
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_statistics_route_registered(self):
        """GET /api/v1/data-collection/statistics"""
        resp = client.get("/api/v1/data-collection/statistics")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_list_route_registered(self):
        """GET /api/v1/data-collection"""
        resp = client.get("/api/v1/data-collection")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_get_route_registered(self):
        """GET /api/v1/data-collection/{id}"""
        resp = client.get("/api/v1/data-collection/1")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_cancel_route_registered(self):
        """POST /api/v1/data-collection/{id}/cancel"""
        resp = client.post("/api/v1/data-collection/1/cancel")
        assert resp.status_code not in (404,), f"Unexpected 404"


class TestDashboardEndpoints:

    def test_kpi_route_registered(self):
        """GET /api/v1/dashboard/kpi"""
        resp = client.get("/api/v1/dashboard/kpi")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_issues_distribution_route_registered(self):
        """GET /api/v1/dashboard/issues/distribution"""
        resp = client.get("/api/v1/dashboard/issues/distribution")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_issues_trend_route_registered(self):
        """GET /api/v1/dashboard/issues/trend"""
        resp = client.get("/api/v1/dashboard/issues/trend")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_issues_list_route_registered(self):
        """GET /api/v1/dashboard/issues"""
        resp = client.get("/api/v1/dashboard/issues")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_health_route_registered(self):
        """GET /api/v1/dashboard/health"""
        resp = client.get("/api/v1/dashboard/health")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_metrics_route_registered(self):
        """GET /api/v1/dashboard/metrics"""
        resp = client.get("/api/v1/dashboard/metrics")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_activities_route_registered(self):
        """GET /api/v1/dashboard/activities"""
        resp = client.get("/api/v1/dashboard/activities")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_export_route_registered(self):
        """GET /api/v1/dashboard/export/issues"""
        resp = client.get("/api/v1/dashboard/export/issues?format=csv")
        assert resp.status_code not in (404,), f"Unexpected 404"


class TestBidReviewEndpoints:

    def test_compliance_list_route_registered(self):
        """GET /api/v1/bid-review/compliance"""
        resp = client.get("/api/v1/bid-review/compliance")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_compliance_create_route_registered(self):
        """POST /api/v1/bid-review/compliance"""
        resp = client.post("/api/v1/bid-review/compliance", json={"name": "Test"})
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_compliance_run_route_registered(self):
        """POST /api/v1/bid-review/compliance/{id}/run"""
        resp = client.post("/api/v1/bid-review/compliance/test/run")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_compliance_results_route_registered(self):
        """GET /api/v1/bid-review/compliance/{id}/results"""
        resp = client.get("/api/v1/bid-review/compliance/test/results")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_collusion_list_route_registered(self):
        """GET /api/v1/bid-review/collusion"""
        resp = client.get("/api/v1/bid-review/collusion")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_collusion_detect_route_registered(self):
        """POST /api/v1/bid-review/collusion/{id}/detect"""
        resp = client.post("/api/v1/bid-review/collusion/test/detect")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_collusion_similarity_route_registered(self):
        """GET /api/v1/bid-review/collusion/{id}/similarity"""
        resp = client.get("/api/v1/bid-review/collusion/test/similarity")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_full_review_list_route_registered(self):
        """GET /api/v1/bid-review/full"""
        resp = client.get("/api/v1/bid-review/full")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_full_review_run_route_registered(self):
        """POST /api/v1/bid-review/full/{id}/run"""
        resp = client.post("/api/v1/bid-review/full/test/run")
        assert resp.status_code not in (404,), f"Unexpected 404"

    def test_full_review_report_route_registered(self):
        """GET /api/v1/bid-review/full/{id}/report"""
        resp = client.get("/api/v1/bid-review/full/test/report")
        assert resp.status_code not in (404,), f"Unexpected 404"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
