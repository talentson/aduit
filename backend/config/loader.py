from pathlib import Path
import os

class Config:
    def __init__(self, db_url, secret_key, llm_keys, audit_rules_path, knowledge_index_path, log_dir, ssl_verify: bool = True):
        self.DB_URL = db_url
        self.SECRET_KEY = secret_key
        self.LLM_KEYS = llm_keys or {}
        self.AUDIT_RULES_PATH = audit_rules_path
        self.KNOWLEDGE_INDEX_PATH = knowledge_index_path
        self.LOG_DIR = log_dir
        self.SSL_VERIFY = ssl_verify

def load_config() -> Config:
    db_url = os.environ.get("DB_URL")
    secret_key = os.environ.get("SECRET_KEY")

    llm_keys = {
        "OPENAI_API_KEY": os.environ.get("OPENAI_API_KEY"),
        "AZURE_OPENAI_API_KEY": os.environ.get("AZURE_OPENAI_API_KEY"),
        # Additional providers can be added here
    }

    audit_rules_path = os.environ.get("AUDIT_RULES_PATH", str(Path("data") / "audit_rules.json"))
    knowledge_index_path = os.environ.get("KNOWLEDGE_INDEX_PATH", str(Path("data") / "knowledge_index"))
    log_dir = os.environ.get("LOG_DIR", str(Path("logs")))

    missing = []
    for v in ["DB_URL", "SECRET_KEY"]:
        if not os.environ.get(v):
            missing.append(v)
    if missing:
        raise ValueError(f"Missing required environment variables: {', '.join(missing)}")

    # SSL verify default True; can be overridden by env var
    ssl_verify = os.environ.get("SSL_VERIFY", "true").lower() in ("1", "true", "yes", "on")
    cfg = Config(db_url, secret_key, llm_keys, audit_rules_path, knowledge_index_path, log_dir, ssl_verify)
    return cfg
