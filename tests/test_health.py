import json
import subprocess

def test_health_endpoint_simulated():
    # Import the health check module directly to simulate the health payload
    try:
        from backend.health.health_check import collect_health
        health = collect_health()
        assert isinstance(health, dict)
        # Basic sanity: keys exist
        for k in ["env", "paths", "llm", "db", "knowledge_index", "audit_rules"]:
            assert k in health
    except Exception as e:
        raise AssertionError(f"Health check import failed: {e}")
