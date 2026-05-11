from fastapi.testclient import TestClient
from backend.app import app

client = TestClient(app)

def test_health_endpoint_basic():
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, dict)
    assert "env" in data
    assert "paths" in data
    assert "llm" in data
