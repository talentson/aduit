# Migration Plan: Audit Rules from File to DB

- Rationale: Centralize audit rule management to avoid drift across environments and support multi-instance deployments.
- Target Schema (minimal): audit_rules(id SERIAL PRIMARY KEY, name TEXT, rule JSONB, enabled BOOLEAN, updated_at TIMESTAMP)
- Migration Steps:
  1. Create new table in the target DB.
  2. Export existing JSON rules from AUDIT_RULES_PATH into the new table as initial data.
  3. Update backend to read rules from DB with a fallback to file until migration completes.
  4. Add a migration script/versioning and a rollback plan.
- Rollback: Revert DB changes and revert to file-based rules loading if migration fails.
- Risks: Data format compatibility, downtime during migration, and potential sync issues between file and DB.
- Success indicator: All runtime reads/writes to audit rules occur via DB path; file path is deprecated.
