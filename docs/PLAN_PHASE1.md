# PLAN: Phase 1 Health, Config Validation, SSL Convergence, Logging

Goals
- Complete health endpoints wiring and data aggregation for core subsystems.
- Enforce strict configuration loading with explicit validation and sane defaults.
- Centralize SSL verification behavior across LLM providers.
- Harden logging (format, rotation, directory creation) and ensure observability.

Success Criteria
- /health endpoint returns comprehensive health payload (env, paths, llm, db, knowledge_index, audit_rules, ssl_verify).
- Config loader raises on missing required vars; returns a structured Config when present.
- SSL_VERIFY is centralized and consistently applied to LLM provider calls.
- Logging framework is initialized with console + rotating file handlers; log dir exists.

Milestones
- 1. Health endpoint completion and non-intrusive LLm readiness probe.
- 2. Strict config loader with tests (Phase 1-02).
- 3. SSL verify centralization and global config exposure (Phase 1-03).
- 4. Logging hardening (Phase 1-04).
- 5. Smoke tests scaffold for health/config (Phase 1-09).
- 6. Documentation updates (Phase 1-10).

Planned Deliverables
- health_router wired endpoint, health_check improvements.
- loader.py with explicit SSL_VERIFY and validated config.
- logging_config.py and bootstrap wiring.
- tests: health and config loader tests.
- PLAN_PHASE2 bootstrap notes for batch upload and audit migration.
