import os
import pytest
from backend.config.loader import load_config


def test_config_loader_missing_vars_raises(monkeypatch):
    # Ensure required vars are missing
    monkeypatch.delenv("DB_URL", raising=False)
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(ValueError):
        load_config()


def test_config_loader_with_vars_returns_config(monkeypatch):
    monkeypatch.setenv("DB_URL", "sqlite:///./test.db")
    monkeypatch.setenv("SECRET_KEY", "super-secret")
    monkeypatch.setenv("AUDIT_RULES_PATH", "data/audit_rules.json")
    monkeypatch.setenv("KNOWLEDGE_INDEX_PATH", "data/knowledge_index")
    monkeypatch.setenv("LOG_DIR", "logs")
    cfg = load_config()
    assert cfg.DB_URL == "sqlite:///./test.db"
    assert isinstance(cfg.SSL_VERIFY, bool)
