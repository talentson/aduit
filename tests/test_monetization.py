import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


class TestMonetizationAPI:
    def test_get_subscription_tiers(self):
        response = client.get("/api/monetization/tiers")
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert len(data["data"]) == 3
        assert data["data"][0]["id"] == "free"
        assert data["data"][1]["id"] == "pro"
        assert data["data"][2]["id"] == "enterprise"

    def test_get_specific_tier(self):
        response = client.get("/api/monetization/tier/pro")
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["id"] == "pro"
        assert data["data"]["price"] == 299

    def test_get_nonexistent_tier(self):
        response = client.get("/api/monetization/tier/nonexistent")
        assert response.status_code == 404

    def test_check_feature_access_free_tier(self):
        response = client.post(
            "/api/monetization/check-feature?feature=audit_analysis&tier_id=free"
        )
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["feature"] == "audit_analysis"
        assert data["data"]["tier"] == "free"

    def test_check_feature_access_pro_tier(self):
        response = client.post(
            "/api/monetization/check-feature?feature=bank_flow_analysis&tier_id=pro"
        )
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["has_access"] is True

    def test_check_premium_feature_free_tier(self):
        response = client.post(
            "/api/monetization/check-feature?feature=bank_flow_analysis&tier_id=free"
        )
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["has_access"] is False

    def test_increment_usage(self):
        response = client.post(
            "/api/monetization/usage/increment?feature=audit_analysis&user_id=test_user"
        )
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "documents_analyzed" in data["data"]

    def test_get_usage(self):
        response = client.get("/api/monetization/usage/test_user")
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "documents_analyzed" in data["data"]
        assert "ai_queries_used" in data["data"]

    def test_process_payment(self):
        response = client.post(
            "/api/monetization/payment/process",
            json={"tier_id": "pro", "payment_method": "alipay", "user_id": "test_payment_user"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["tier_id"] == "pro"
        assert data["data"]["amount"] == 299
        assert data["data"]["status"] == "completed"

    def test_get_ab_tests(self):
        response = client.get("/api/monetization/ab-tests")
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "pricing_display" in data["data"]
        assert "upgrade_button" in data["data"]

    def test_get_specific_ab_test(self):
        response = client.get("/api/monetization/ab-test/pricing_display")
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["id"] == "pricing_display"
        assert len(data["data"]["variants"]) == 2

    def test_get_nonexistent_ab_test(self):
        response = client.get("/api/monetization/ab-test/nonexistent")
        assert response.status_code == 404

    def test_track_ab_test_event(self):
        response = client.post(
            "/api/monetization/ab-test/event",
            json={
                "test_id": "pricing_display",
                "variant_id": "control",
                "event_type": "impression",
                "metadata": {"page": "pricing"},
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["message"] == "事件已记录"

    def test_get_analytics(self):
        response = client.get("/api/monetization/analytics/test_user")
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "usage" in data["data"]
        assert "payments" in data["data"]
        assert "total_revenue" in data["data"]

    def test_get_revenue_report(self):
        response = client.get("/api/monetization/revenue/report")
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "total_revenue" in data["data"]
        assert "total_users" in data["data"]
        assert "tier_distribution" in data["data"]
        assert "average_revenue_per_user" in data["data"]


class TestMonetizationIntegration:
    def test_full_upgrade_flow(self):
        tier_response = client.get("/api/monetization/tier/pro")
        assert tier_response.status_code == 200

        payment_response = client.post(
            "/api/monetization/payment/process",
            json={"tier_id": "pro", "payment_method": "alipay", "user_id": "integration_test_user"},
        )
        assert payment_response.status_code == 200
        assert payment_response.json()["data"]["status"] == "completed"

        analytics_response = client.get("/api/monetization/analytics/integration_test_user")
        assert analytics_response.status_code == 200
        assert analytics_response.json()["data"]["total_revenue"] > 0

    def test_usage_tracking_flow(self):
        for i in range(3):
            response = client.post(
                "/api/monetization/usage/increment?feature=audit_analysis&user_id=usage_test_user"
            )
            assert response.status_code == 200

        usage_response = client.get("/api/monetization/usage/usage_test_user")
        assert usage_response.status_code == 200
        data = usage_response.json()
        assert data["data"]["documents_analyzed"] >= 3

    def test_ab_test_tracking_flow(self):
        for event_type in ["impression", "click", "conversion"]:
            response = client.post(
                "/api/monetization/ab-test/event",
                json={
                    "test_id": "upgrade_button",
                    "variant_id": "control",
                    "event_type": event_type,
                    "metadata": {"revenue": 299} if event_type == "conversion" else {},
                },
            )
            assert response.status_code == 200

        test_response = client.get("/api/monetization/ab-test/upgrade_button")
        assert test_response.status_code == 200
        data = test_response.json()
        assert data["data"]["metrics"]["impressions"] >= 1
        assert data["data"]["metrics"]["clicks"] >= 1
        assert data["data"]["metrics"]["conversions"] >= 1
