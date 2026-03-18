# 审计系统 (Audit System)

## What This Is

A Python-based AI-powered audit system that automates document analysis, evidence extraction, working paper generation, and report creation for professional audit workflows.

## Core Value

Automate the end-to-end audit process using AI — from document upload to evidence extraction to report generation.

## Requirements

### Validated

(None yet — ship to validate)

### Active

- [ ] User can upload audit documents (PDF, Word, Excel)
- [ ] AI analyzes documents and extracts audit evidence
- [ ] User can create and manage audit evidence records (取证单)
- [ ] System generates standardized audit working papers (工作底稿)
- [ ] System generates audit reports
- [ ] User can search and query the knowledge base
- [ ] User can manage audit regulations and rules

### Out of Scope

- [Real-time collaboration] — Single-user workflow first
- [Mobile app] — Web-only for v1
- [Cloud deployment] — Local deployment only

## Context

**Technical Environment:**
- Python 3.12+ with FastAPI backend
- PostgreSQL/MongoDB for data storage
- Redis for caching
- React/Vue.js frontend (existing)
- AI models for document analysis

**Known Issues:**
- Current architecture needs modularization
- API routes need standardization
- Testing coverage needs improvement

## Constraints

- **[Tech Stack]**: Python, FastAPI, SQLAlchemy — existing codebase
- **[Timeline]**: No fixed deadline — continuous improvement
- **[Deployment]**: Local Windows server first

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| FastAPI over Flask | Modern async support, automatic API docs | — Pending |
| PostgreSQL + MongoDB | Structured + unstructured data needs | — Pending |
| AI-first approach | Core competitive advantage | — Pending |

---

*Last updated: 2026-03-18 after initialization*
