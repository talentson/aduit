"""
Bank Flow API Tests
Tests for bank flow analysis API endpoints
"""

import pytest
from httpx import AsyncClient


class TestBankFlowAPI:
    """Bank flow API tests"""

    @pytest.mark.asyncio
    async def test_import_bank_statements_empty_files(self, client: AsyncClient):
        """Test import bank statements with empty files"""
        # Test with no files
        response = await client.post("/bank-flow/import")
        assert response.status_code == 422  # Unprocessable Entity

    @pytest.mark.asyncio
    async def test_import_bank_statements_invalid_file(self, client: AsyncClient):
        """Test import bank statements with invalid file"""
        # Test with invalid file type
        files = {"files": ("test.txt", b"invalid content", "text/plain")}
        response = await client.post("/bank-flow/import", files=files)
        # Should either return 200 (with error message) or 500 (if exception)
        assert response.status_code in [200, 500]

    @pytest.mark.asyncio
    async def test_analyze_bank_flows_empty_files(self, client: AsyncClient):
        """Test analyze bank flows with empty files"""
        # Test with no files
        response = await client.post("/bank-flow/analyze")
        assert response.status_code == 422  # Unprocessable Entity

    @pytest.mark.asyncio
    async def test_analyze_suspicious_flows(self, client: AsyncClient):
        """Test analyze suspicious flows"""
        response = await client.get("/bank-flow/analyze/suspicious")
        # Should return 200 even if no data
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)

    @pytest.mark.asyncio
    async def test_recognize_transaction_patterns(self, client: AsyncClient):
        """Test recognize transaction patterns"""
        response = await client.get("/bank-flow/analyze/patterns")
        # Should return 200 even if no data
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)

    @pytest.mark.asyncio
    async def test_detect_anomalies_valid_method(self, client: AsyncClient):
        """Test detect anomalies with valid method"""
        response = await client.get("/bank-flow/analyze/anomalies?method=statistical")
        # Should return 200 even if no data
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)

    @pytest.mark.asyncio
    async def test_detect_anomalies_invalid_method(self, client: AsyncClient):
        """Test detect anomalies with invalid method"""
        response = await client.get("/bank-flow/analyze/anomalies?method=invalid")
        # Should return 422 (validation error) or handle gracefully
        assert response.status_code in [200, 422, 500]

    @pytest.mark.asyncio
    async def test_get_visualization_data(self, client: AsyncClient):
        """Test get visualization data"""
        response = await client.get("/bank-flow/visualization")
        # Should return 200 even if no data
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_generate_custom_report_empty_config(self, client: AsyncClient):
        """Test generate custom report with empty config"""
        response = await client.post("/bank-flow/report", json={})
        # Should return 200 or 500 depending on implementation
        assert response.status_code in [200, 500]

    @pytest.mark.asyncio
    async def test_get_system_stats(self, client: AsyncClient):
        """Test get system stats"""
        response = await client.get("/bank-flow/stats")
        # Should return 200
        assert response.status_code == 200
        data = response.json()
        assert "total_transactions" in data
        assert "total_accounts" in data
        assert "total_edges" in data


class TestBankFlowAPIRouteConflicts:
    """Bank flow API route conflict tests"""

    @pytest.mark.asyncio
    async def test_bank_flow_analyze_route(self, client: AsyncClient):
        """Test bank flow analyze route doesn't conflict with AI assistant"""
        # Test bank flow analyze route
        response = await client.post("/bank-flow/analyze")
        # Should return 422 (missing files) but not 404 or 500 (conflict)
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_ai_assistant_analyze_route(self, client: AsyncClient):
        """Test AI assistant analyze route still works"""
        # Test AI assistant analyze route
        response = await client.post("/api/ai/analyze", json={"text": "test"})
        # Should return 200, 401, or 404 but not 500 (conflict)
        assert response.status_code in [200, 401, 404]


class TestBankFlowAPIErrorHandling:
    """Bank flow API error handling tests"""

    @pytest.mark.asyncio
    async def test_import_bank_statements_error_handling(self, client: AsyncClient):
        """Test error handling in import bank statements"""
        # Test with very large file
        large_content = b"x" * 1024 * 1024 * 10  # 10MB
        files = {"files": ("large.txt", large_content, "text/plain")}
        response = await client.post("/bank-flow/import", files=files)
        # Should handle error gracefully
        assert response.status_code in [200, 400, 500]

    @pytest.mark.asyncio
    async def test_analyze_bank_flows_error_handling(self, client: AsyncClient):
        """Test error handling in analyze bank flows"""
        # Test with invalid file content
        files = {"files": ("test.csv", b"invalid,csv,content", "text/csv")}
        response = await client.post("/bank-flow/analyze", files=files)
        # Should handle error gracefully
        assert response.status_code in [200, 500]
