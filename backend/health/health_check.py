from pathlib import Path
import os
import json
import logging

def collect_health() -> dict:
    # Basic health surface for Phase 0
    health = {
        "env": {
            "DB_URL": bool(os.environ.get("DB_URL")),
            "SECRET_KEY": bool(os.environ.get("SECRET_KEY")),
            "LLM_keys_present": bool(os.environ.get("OPENAI_API_KEY")) or bool(os.environ.get("AZURE_OPENAI_API_KEY"))
        },
        "paths": {
            "AUDIT_RULES_PATH": {
                "path": os.environ.get("AUDIT_RULES_PATH", str(Path("data") / "audit_rules.json")),
                "exists": Path(os.environ.get("AUDIT_RULES_PATH", str(Path("data") / "audit_rules.json"))).exists()
            },
            "KNOWLEDGE_INDEX_PATH": {
                "path": os.environ.get("KNOWLEDGE_INDEX_PATH", str(Path("data") / "knowledge_index")),
                "exists": Path(os.environ.get("KNOWLEDGE_INDEX_PATH", str(Path("data") / "knowledge_index"))).exists()
            },
            "LOG_DIR": {
                "path": os.environ.get("LOG_DIR", str(Path("logs"))),
                "exists": Path(os.environ.get("LOG_DIR", str(Path("logs")))).exists()
            }
        }
    }
    # Basic LLM activity probing (non-intrusive): log a trace for readiness check
    llm_ready = ("OPENAI_API_KEY" in os.environ and os.environ.get("OPENAI_API_KEY")) or (
        os.environ.get("AZURE_OPENAI_API_KEY")
    )
    health["llm"] = {"ready": bool(llm_ready)}
    # Lightweight checks for core subsystems
    health["db"] = {
        "ready": bool(os.environ.get("DB_URL"))
    }
    knowledge_exists = Path(os.environ.get("KNOWLEDGE_INDEX_PATH", str(Path("data") / "knowledge_index"))).exists()
    health["knowledge_index"] = {"ready": knowledge_exists}
    audit_exists = Path(os.environ.get("AUDIT_RULES_PATH", str(Path("data") / "audit_rules.json"))).exists()
    health["audit_rules"] = {"ready": audit_exists}
    logging.getLogger("health").debug("LLM readiness computed: %s", health["llm"])
    return health

if __name__ == "__main__":
    print(json.dumps(collect_health(), indent=2))
