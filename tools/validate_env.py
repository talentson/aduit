#!/usr/bin/env python3
"""Environment validation utility for Phase 0-01 checks.

Checks essential environment variables and key paths used by the backend.
Exit code 1 if any required condition is not met.
"""
import os
import json
import sys

REQUIRED_VARS = ["DB_URL", "SECRET_KEY"]

def main():
    out = {
        "env_ok": True,
        "missing": [],
        "paths": {}
    }

    # Check required environment variables
    for var in REQUIRED_VARS:
        if not os.environ.get(var):
            out["missing"].append(var)

    # Paths commonly used by the app
    out["paths"]["AUDIT_RULES_PATH"] = os.environ.get("AUDIT_RULES_PATH", "data/audit_rules.json")
    out["paths"]["KNOWLEDGE_INDEX_PATH"] = os.environ.get("KNOWLEDGE_INDEX_PATH", "data/knowledge_index")
    out["paths"]["LOG_DIR"] = os.environ.get("LOG_DIR", "logs")

    # Validate path existence (best-effort, do not fail on missing directories for dev)
    for name, path in out["paths"].items():
        if not os.path.exists(path):
            out["paths"][name] = {
                "exists": False,
                "path": path
            }
            out["env_ok"] = False
        else:
            out["paths"][name] = {
                "exists": True,
                "path": path
            }

    print(json.dumps(out, indent=2))
    if out["missing"] or not out["env_ok"]:
        sys.exit(1)

if __name__ == "__main__":
    main()
