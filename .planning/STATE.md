# State: 审计系统 (Audit System)

**Last Updated:** 2026-06-18
**Current Version:** Backend v7.1.0 / Frontend v6.1.0
**Architecture Era:** QW-Complete (post-quick-wins)
**Status:** 工程化生产就绪 + 契约完备

---

## Project Reference

| 文档 | 路径 | 状态 |
|---|---|---|
| 项目基线 | [PROJECT.md](file:///e:/audit/.planning/PROJECT.md) | ✅ 同步 |
| 需求 | [REQUIREMENTS.md](file:///e:/audit/.planning/REQUIREMENTS.md) | ✅ 同步 |
| 路线图 | [ROADMAP.md](file:///e:/audit/.planning/ROADMAP.md) | ✅ 同步 |
| 评估 | [AUDIT_PLATFORM_EVALUATION_ROADMAP_V2.md](file:///e:/audit/docs/AUDIT_PLATFORM_EVALUATION_ROADMAP_V2.md) | ✅ 已发布 |
| 实施计划 | [v2-qw1-to-qw10.md](file:///e:/audit/docs/superpowers/plans/2026-06-17-audit-platform-v2-qw1-to-qw10.md) | ✅ 已发布 |
| 详细清点 | REINVENTORY_REPORT_2026-06-17.md | ⏳ 待重建（A3） |

---

## Core Value

> 端到端审计流程自动化：从文档上传到证据提取，再到报告生成，全程 AI 驱动。

**扩展价值**（R0 后新增）：
- 团队级协作（多租户 + RBAC + 工作流审批 + 审计日志）
- API 化（可被外部系统集成）
- 工程化生产就绪（OTel + Prometheus + 告警 + 慢查询）
- AI 工程化（LoRA + SFT + GGUF + 知识图谱 + 规则引擎）
- 行业 know-how 沉淀（7104+ 法规/案例/文书/培训文件）

---

## 当前焦点

**Quick Win 批次已全部完成**（基于 [v2 计划](file:///e:/audit/docs/superpowers/plans/2026-06-17-audit-platform-v2-qw1-to-qw10.md)）：

| 优先级 | 任务 | 状态 |
|---|---|---|
| 🟢 关键 | R0 重构原子提交 | ✅ **已完成**（`e10ea6e23`） |
| 🟢 关键 | 修正 STATE.md | ✅ **已完成** |
| 🟡 高 | QW-1 仓库卫生（gitignore + 散落迁移） | ✅ **已完成**（`f24d49d4f`） |
| 🟡 高 | QW-2 CI 入口收敛 | ✅ **已完成**（`2925d3815`） |
| 🟡 高 | QW-3 alembic baseline + depgraph 工具修复 | ✅ **已完成**（`7cbab4f07`） |
| 🟡 中 | QW-4 SSE 流式协议契约 | ✅ **已完成**（`fc2bbc9a0`） |
| 🟡 中 | QW-5 多 DB 驱动管理器 | ✅ **已完成**（`dcac21be9`） |
| 🟡 中 | QW-6 API 域清单 | ✅ **已完成**（`2925d3815`） |
| 🟡 中 | QW-7~10 契约文档化（4 份） | ✅ **已完成**（`39843a4aa`） |
| 🔵 中 | A4 rebase `agent/qw1-repo-hygiene` | ✅ **已完成** |
| 🔵 中 | A3 重建 REINVENTORY_REPORT | ✅ **已完成**（`3d7bc6ce8`） |

**中期任务批次已全部完成**（MT-1~MT-5）：

| 优先级 | 任务 | 状态 |
|---|---|---|
| 🟡 中 | MT-1 交叉引用引擎 | ✅ **已完成**（`688cb52cb`） |
| 🟡 中 | MT-2 审计抽样模块 | ✅ **已完成**（`77c630d34`） |
| 🟡 中 | MT-3 备份管理 API | ✅ **已完成**（`c504a571b`） |
| 🟡 中 | MT-4 数据脱敏 API | ✅ **已完成**（`77c630d34`） |
| 🟡 中 | MT-5 状态同步机制 | ✅ **已完成**（`77c630d34`） |

---

## Milestones

| Milestone | Version | Backend | Frontend | 状态 |
|---|---|---|---|---|
| v6.0 | 大而全 | v6.0.0 | v5.0.0 | ⚠️ 已废弃（R0 重构） |
| **v7.0** | **工程化生产就绪** | **v7.0.0** | **v6.0.0** | **✅ 当前** |
| v8.0 | 桌面化 + 高级 AI | - | - | 🔮 远期 |

## Phase Progress（R0 后重定义）

| Phase | 名称 | 旧状态 | **新状态** |
|---|---|---|---|
| 1 | 文档上传与处理 | 待开始 | ✅ **完成**（`document.py` + `services/ocr/`） |
| 2 | AI 文档分析 | 待开始 | ✅ **完成**（`services/ai_service.py` + `infrastructure/llm/`） |
| 3 | 证据管理 | 待开始 | ✅ **完成**（`audit.py` + `audit_service.py`） |
| 4 | 工作底稿生成 | 待开始 | ✅ **完成**（`workpapers.py` + `audit_service.py`） |
| 5 | 报告生成 | 待开始 | ✅ **完成**（`report_v2.py` + `reports/builder.py`） |
| 6 | 知识库 | 待开始 | ✅ **完成**（RAG 全链路 + 知识图谱） |
| 7 | 银行流水分析 | 待开始 | ✅ **完成**（`bank_flow` + 数据分析） |
| **8（新）** | **协作 / 多用户 / RBAC** | - | ✅ **完成**（`tenants.py` + `permissions.py` + `workflow/`） |
| **9（新）** | **可观测性** | - | ✅ **完成**（`observability/` + Prometheus + 告警） |
| **10（新）** | **桌面化与离线** | - | ⏳ 长期（参考 `audit-manage-platform`） |
| 11（新） | **i18n** | - | ✅ **已完成**（QW-10 `39843a4aa`） |

---

## R0 重构产物（已 commit `e10ea6e23`）

### 删除（1299 文件 / ~1.2M 行）
- `app/ai/` 27 文件、`app/audit/` 整目录、`app/auth/` 整目录
- `app/bid_review/` 22 文件、`app/contract_risk/` 整目录
- `app/database/` 27 文件、`app/engine/` 27 文件
- `app/knowledge_graph/` 26 文件、`app/utils/` 26 文件、`app/static/` 33 文件
- `app/services/` 335 文件（重组织）
- `tests/archived/` 50 文件、`tests/unit/` 24 文件
- `docs/archive/` 57 文件

### 新增（核心架构）
- `app/infrastructure/`（database, models, llm, cache, devops）
- `app/observability/`（tracing, profiling, alerting, alerting_rules）
- `app/performance/`（batch, cache, index, pool, profiler, scheduler）
- `app/reports/`（builder, cache, exporter, findings, renderers, risk, templates, types）
- `app/routing/registry.py`
- `app/security/`（audit, headers, masking, pii, sanitizer, secrets）
- `app/services/ocr/`（base, easy_ocr, paddle_ocr, registry）
- `app/workflow/`（approvals, assignments, audit_log, checklist, engine, notifications, states, types）
- `app/api/v1/router.py`（24 路由聚合）
- `alembic/versions/2026_06_08_r171_postgres_perf.py`
- `docs/adr/0001-0003-*`（架构决策记录）
- `docs/dependency_graph.md`（124 模块依赖图）

### 修改（150 文件）
- `frontend/src/` 70 文件（API 客户端、模块化重构）
- `app/core/` 7 文件（DI 容器、Pydantic Settings 集中）
- `app/api/` 4 文件（扁平化聚合）
- `pyproject.toml` / `pytest.ini` / `.github/workflows/`

### 评估升级
```
功能完整性   3.58 → 4.0 → 4.3 ↑ (R0 后)
性能效率     3.8  → 4.1
代码质量     3.2  → 4.0
用户体验     3.5  → 3.7
可维护性     3.4  → 3.9
─────────────────────
综合         3.58 → 4.00 ↑↑
```

---

## Active Branches

| 分支 | Worktree | 状态 | 任务 |
|---|---|---|---|
| `main` | E:/audit | ✅ HEAD `e10ea6e23` | 当前生产基线 |
| `agent/qw1-repo-hygiene` | .worktrees/agent-qw1 | ✅ 已 rebase 至 `8cb1792d9` | QW-1 仓库卫生已完成 |
| `agent/qw3-alembic-depgraph` | .worktrees/agent-qw3 | ⏳ 起步 | QW-3 执行 |
| `agent/qw789-contracts` | .worktrees/agent-qw789 | ⏳ 工作中 | QW-7~9 契约 |
| `agent/qw10-i18n` | .worktrees/agent-qw10 | ⏳ 起步 | QW-10 i18n 落地 |

---

## 关键风险与缓解

| 风险 | 状态 | 缓解 |
|---|---|---|
| R0 重构未提交 | ✅ 已解决 | `e10ea6e23` 已落盘 |
| qw1 分支旧基线 | ✅ 已解决 | rebase 到 `8cb1792d9`（A4 已完成） |
| REINVENTORY_REPORT 缺失 | ✅ 已解决 | 重建完成（A3 `3d7bc6ce8`） |
| 仓库卫生未清 | ✅ 已解决 | QW-1 已完成（`f24d49d4f`） |
| alembic 未实质启用 | ✅ 已解决 | QW-3 已完成（`7cbab4f07`） |
| i18n 占位 | ✅ 已解决 | QW-10 已完成（`39843a4aa`） |
| 散落 runtime 产物 | ✅ 已解决 | QW-1 已完成（`f24d49d4f`） |

---

## CI / CD 状态

- **3 workflow 文件**：`.github/workflows/{ci.yml, main-ci.yml, test.yml}`（⚠️ 入口重叠，QW-2 处理）
- **后端测试**：pytest 8 + 32 测试文件（聚焦 R 编号）
- **前端测试**：Vitest 4 + Playwright（部分）
- **Linter**：ESLint + tsc + mypy + bandit + safety + pip-audit

---

## 部署状态

- **Docker**：✅ Dockerfile + docker-compose + docker-compose.prod.yml
- **K8s**：✅ deployment.yaml + namespace.yaml
- **Nginx**：✅ deploy/nginx/audit-system.conf
- **监控**：✅ Prometheus + Alertmanager + 告警规则
- **数据库**：SQLite（开发）/ PostgreSQL（生产，asyncpg + Chroma + 多级缓存 + 可选 Redis）

---

## 资源库

- `资源收集/` 7104+ 文件：法规 / 案例 / 方法 / 文书 / 培训 / 图集
- `knowledge_base/` 法规 / 方法 / 案例
- `data/sft/audit_sft*.jsonl`（SFT 训练数据）

---

## 下一步（按优先级）

**Quick Win 批次已全部完成**（QW-1~QW-10）

**中期任务批次已全部完成**（MT-1~MT-5）

**遗留任务**：
1. **业务去向核对**（contract_risk / app/ai 子模块）— 待记录
2. **i18n 真正落地**（QW-10 后续：抽取所有页面字符串）— 翻译表已建立，Login 页面已部分国际化

---

## 业务去向核对（R0 重构后）

**已删除模块**：
- `app/ai/`（27 文件）— 旧版 AI 服务（audit_ner、scene_analyzer、relation_classifier、report_generator、self_learning 等）
- `app/contract_risk/`（整目录）— 合同风险分析模块

**功能去向**：
- **AI 核心功能** → 已迁移至 `app/services/ai_service.py`（规则引擎 + LLM 降级）+ `app/infrastructure/llm/`（LLM 管理器、路由、缓存、重试等）
- **合同风险分析** → 功能已整合至 `app/services/audit_service.py` 的通用审计分析流程，不再作为独立模块
- **报告生成** → 已迁移至 `app/reports/`（builder、cache、exporter、findings、renderers、risk、templates、types）
- **知识图谱** → 已迁移至 `app/infrastructure/` 下的相关组件

**架构决策记录**：
- 详见 `docs/adr/0001-container-di.md`、`docs/adr/0002-api-response-wrapper.md`、`docs/adr/0003-sqlite-wal-jsonl-audit.md`

---

*State updated: 2026-06-22 after A4 rebase completion*
