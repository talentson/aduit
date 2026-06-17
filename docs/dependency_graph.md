# 项目依赖图 (Dependency Graph)

- 生成时间: 自动 (R11 审计)
- 模块总数: 124
- 循环路径数: 0
- 最大依赖深度: 0

## 1. 模块层级 (按依赖深度)

| 层级 | 模块 |
|------|------|
| 0 | `api` |
| 0 | `api.analysis` |
| 0 | `api.audit` |
| 0 | `api.auth` |
| 0 | `api.cases` |
| 0 | `api.dashboard` |
| 0 | `api.deps` |
| 0 | `api.document` |
| 0 | `api.error_handler` |
| 0 | `api.health` |
| 0 | `api.knowledge` |
| 0 | `api.rate_limits` |
| 0 | `api.report` |
| 0 | `api.response` |
| 0 | `api.rules` |
| 0 | `api.schemas` |
| 0 | `api.system` |
| 0 | `api.v1.router` |
| 0 | `core` |
| 0 | `core.config` |
| 0 | `core.container` |
| 0 | `core.exceptions` |
| 0 | `core.health` |
| 0 | `core.limiter` |
| 0 | `core.lock` |
| 0 | `core.logging` |
| 0 | `core.metrics` |
| 0 | `core.middleware_setup` |
| 0 | `core.recovery` |
| 0 | `core.security` |
| 0 | `core.startup` |
| 0 | `core.utils` |
| 0 | `infrastructure` |
| 0 | `infrastructure.cache` |
| 0 | `infrastructure.database` |
| 0 | `infrastructure.db_metrics` |
| 0 | `infrastructure.devops` |
| 0 | `infrastructure.llm` |
| 0 | `infrastructure.llm.cache` |
| 0 | `infrastructure.llm.circuit` |
| 0 | `infrastructure.llm.manager` |
| 0 | `infrastructure.llm.mock` |
| 0 | `infrastructure.llm.prompts` |
| 0 | `infrastructure.llm.provider` |
| 0 | `infrastructure.llm.retry` |
| 0 | `infrastructure.llm.router` |
| 0 | `infrastructure.llm.types` |
| 0 | `infrastructure.llm.usage` |
| 0 | `infrastructure.models` |
| 0 | `infrastructure.repositories` |
| 0 | `infrastructure.repositories.base` |
| 0 | `infrastructure.repositories.repository` |
| 0 | `infrastructure.vector` |
| 0 | `infrastructure.vector.store` |
| 0 | `knowledge` |
| 0 | `knowledge.chunker` |
| 0 | `knowledge.embedder` |
| 0 | `knowledge.loader` |
| 0 | `knowledge.ranker` |
| 0 | `knowledge.reranker` |
| 0 | `knowledge.retriever` |
| 0 | `knowledge.synthesizer` |
| 0 | `knowledge.tokenizer` |
| 0 | `main` |
| 0 | `middleware` |
| 0 | `middleware.request_id` |
| 0 | `observability` |
| 0 | `observability.alerting` |
| 0 | `observability.alerting_rules` |
| 0 | `observability.profiling` |
| 0 | `observability.tracing` |
| 0 | `performance` |
| 0 | `performance.batch` |
| 0 | `performance.benchmark` |
| 0 | `performance.cache` |
| 0 | `performance.index` |
| 0 | `performance.pool` |
| 0 | `performance.profiler` |
| 0 | `performance.scheduler` |
| 0 | `reports` |
| 0 | `reports.builder` |
| 0 | `reports.cache` |
| 0 | `reports.exporter` |
| 0 | `reports.findings` |
| 0 | `reports.renderers` |
| 0 | `reports.risk` |
| 0 | `reports.templates` |
| 0 | `reports.types` |
| 0 | `routing` |
| 0 | `routing.registry` |
| 0 | `scripts` |
| 0 | `scripts.bootstrap` |
| 0 | `security` |
| 0 | `security.audit` |
| 0 | `security.headers` |
| 0 | `security.masking` |
| 0 | `security.pii` |
| 0 | `security.sanitizer` |
| 0 | `security.secrets` |
| 0 | `services` |
| 0 | `services.ai_service` |
| 0 | `services.audit_service` |
| 0 | `services.case_library` |
| 0 | `services.document_service` |
| 0 | `services.domain_rules` |
| 0 | `services.evidence_service` |
| 0 | `services.knowledge_service` |
| 0 | `services.ocr` |
| 0 | `services.ocr.base` |
| 0 | `services.ocr.easy_ocr` |
| 0 | `services.ocr.paddle_ocr` |
| 0 | `services.ocr.registry` |
| 0 | `services.ocr.tesseract_ocr` |
| 0 | `services.report_service` |
| 0 | `tasks` |
| 0 | `workflow` |
| 0 | `workflow.approvals` |
| 0 | `workflow.assignments` |
| 0 | `workflow.audit_log` |
| 0 | `workflow.checklist` |
| 0 | `workflow.engine` |
| 0 | `workflow.notifications` |
| 0 | `workflow.states` |
| 0 | `workflow.types` |

## 2. 循环依赖 (Cycles)

✅ **无循环依赖** — 架构干净

## 3. 各模块的依赖 (出度)

| 模块 | 直接依赖数 | 依赖列表 |
|------|----------|---------|
| `api.analysis` | 6 | `app.api.deps`, `app.api.response`, `app.api.schemas`, `app.core.exceptions`, `app.core.logging`, `app.services.ai_service` |
| `api.audit` | 6 | `app.api.deps`, `app.api.response`, `app.api.schemas`, `app.core.utils`, `app.services.audit_service`, `app.services.evidence_service` |
| `api.auth` | 9 | `app.api.deps`, `app.api.rate_limits`, `app.api.response`, `app.core.config`, `app.core.limiter`, `app.core.logging`, `app.core.security`, `app.core.utils`, `app.infrastructure.models` |
| `api.cases` | 7 | `app.api.deps`, `app.api.response`, `app.api.schemas`, `app.core.container`, `app.core.logging`, `app.services.case_library`, `app.services.domain_rules` |
| `api.dashboard` | 11 | `app.api.cases`, `app.api.deps`, `app.api.response`, `app.api.rules`, `app.api.schemas`, `app.core.container`, `app.core.health`, `app.core.logging`, `app.infrastructure.models`, `app.services.audit_service`, `app.workflow.audit_log` |
| `api.deps` | 5 | `app.core.config`, `app.core.container`, `app.core.security`, `app.core.utils`, `app.infrastructure.models` |
| `api.document` | 7 | `app.api.deps`, `app.api.response`, `app.api.schemas`, `app.core.config`, `app.core.logging`, `app.services.document_service`, `app.services.ocr` |
| `api.error_handler` | 3 | `app.core.exceptions`, `app.core.logging`, `app.middleware` |
| `api.health` | 3 | `app.api.response`, `app.core.health`, `app.core.logging` |
| `api.knowledge` | 7 | `app.api.deps`, `app.api.response`, `app.api.schemas`, `app.core.logging`, `app.infrastructure.models`, `app.infrastructure.repositories.repository`, `app.services.knowledge_service` |
| `api.report` | 5 | `app.api.deps`, `app.api.response`, `app.api.schemas`, `app.core.logging`, `app.services.report_service` |
| `api.rules` | 5 | `app.api.deps`, `app.api.response`, `app.api.schemas`, `app.core.logging`, `app.services.domain_rules` |
| `api.system` | 6 | `app.api.deps`, `app.api.response`, `app.api.schemas`, `app.core.metrics`, `app.core.utils`, `app.infrastructure.models` |
| `api.v1.router` | 11 | `app.api.analysis`, `app.api.audit`, `app.api.auth`, `app.api.cases`, `app.api.dashboard`, `app.api.document`, `app.api.health`, `app.api.knowledge`, `app.api.report`, `app.api.rules`, `app.api.system` |
| `core` | 4 | `app.core.config`, `app.core.exceptions`, `app.core.logging`, `app.core.security` |
| `core.container` | 12 | `app.core.config`, `app.infrastructure.cache`, `app.infrastructure.database`, `app.infrastructure.llm.manager`, `app.infrastructure.repositories.repository`, `app.infrastructure.vector.store`, `app.services.ai_service`, `app.services.audit_service`, `app.services.document_service`, `app.services.evidence_service`, `app.services.knowledge_service`, `app.services.report_service` |
| `core.health` | 3 | `app.core.container`, `app.infrastructure.vector.store`, `app.services.document_service` |
| `core.lock` | 1 | `app.core.logging` |
| `core.logging` | 1 | `app.middleware.request_id` |
| `core.middleware_setup` | 3 | `app.core.config`, `app.core.limiter`, `app.middleware` |
| `core.recovery` | 1 | `app.core.logging` |
| `core.startup` | 3 | `app.core.config`, `app.core.container`, `app.core.logging` |
| `infrastructure.database` | 4 | `app.core.config`, `app.core.logging`, `app.infrastructure.db_metrics`, `app.infrastructure.models` |
| `infrastructure.db_metrics` | 1 | `app.core.logging` |
| `infrastructure.llm` | 10 | `app.infrastructure.llm.cache`, `app.infrastructure.llm.circuit`, `app.infrastructure.llm.manager`, `app.infrastructure.llm.mock`, `app.infrastructure.llm.prompts`, `app.infrastructure.llm.provider`, `app.infrastructure.llm.retry`, `app.infrastructure.llm.router`, `app.infrastructure.llm.types`, `app.infrastructure.llm.usage` |
| `infrastructure.llm.cache` | 1 | `app.infrastructure.llm.types` |
| `infrastructure.llm.circuit` | 1 | `app.core.exceptions` |
| `infrastructure.llm.manager` | 4 | `app.core.config`, `app.core.logging`, `app.infrastructure.llm.mock`, `app.infrastructure.llm.provider` |
| `infrastructure.llm.mock` | 2 | `app.core.exceptions`, `app.infrastructure.llm.types` |
| `infrastructure.llm.provider` | 3 | `app.core.config`, `app.core.exceptions`, `app.core.logging` |
| `infrastructure.llm.router` | 4 | `app.core.exceptions`, `app.core.logging`, `app.infrastructure.llm.circuit`, `app.infrastructure.llm.usage` |
| `infrastructure.models` | 1 | `app.infrastructure.database` |
| `infrastructure.repositories.base` | 1 | `app.core.logging` |
| `infrastructure.repositories.repository` | 1 | `app.infrastructure.models` |
| `infrastructure.vector.store` | 1 | `app.core.logging` |
| `knowledge` | 1 | `app.knowledge.tokenizer` |
| `knowledge.loader` | 1 | `app.knowledge.chunker` |
| `knowledge.ranker` | 2 | `app.knowledge.embedder`, `app.knowledge.tokenizer` |
| `knowledge.reranker` | 2 | `app.knowledge.retriever`, `app.knowledge.tokenizer` |
| `knowledge.retriever` | 4 | `app.knowledge.chunker`, `app.knowledge.embedder`, `app.knowledge.ranker`, `app.knowledge.tokenizer` |
| `knowledge.synthesizer` | 1 | `app.knowledge.retriever` |
| `main` | 9 | `app.api.error_handler`, `app.api.v1.router`, `app.core.config`, `app.core.container`, `app.core.exceptions`, `app.core.logging`, `app.core.middleware_setup`, `app.core.startup`, `app.scripts.bootstrap` |
| `middleware` | 3 | `app.core.logging`, `app.core.metrics`, `app.middleware.request_id` |
| `middleware.request_id` | 1 | `app.core.logging` |
| `observability` | 3 | `app.observability.alerting`, `app.observability.profiling`, `app.observability.tracing` |
| `observability.alerting` | 1 | `app.observability.alerting_rules` |
| `observability.alerting_rules` | 1 | `app.observability.alerting` |
| `performance` | 7 | `app.performance.batch`, `app.performance.benchmark`, `app.performance.cache`, `app.performance.index`, `app.performance.pool`, `app.performance.profiler`, `app.performance.scheduler` |
| `reports` | 6 | `app.reports.exporter`, `app.reports.findings`, `app.reports.renderers`, `app.reports.risk`, `app.reports.templates`, `app.reports.types` |
| `reports.builder` | 4 | `app.reports.findings`, `app.reports.risk`, `app.reports.templates`, `app.reports.types` |
| `reports.exporter` | 2 | `app.reports.renderers`, `app.reports.types` |
| `reports.findings` | 1 | `app.reports.types` |
| `reports.renderers` | 1 | `app.reports.types` |
| `reports.risk` | 2 | `app.reports.findings`, `app.reports.types` |
| `routing` | 1 | `app.routing.registry` |
| `routing.registry` | 2 | `app.api.deps`, `app.core.logging` |
| `scripts.bootstrap` | 5 | `app.core.config`, `app.core.logging`, `app.core.security`, `app.infrastructure.database`, `app.infrastructure.models` |
| `security` | 6 | `app.security.audit`, `app.security.headers`, `app.security.masking`, `app.security.pii`, `app.security.sanitizer`, `app.security.secrets` |
| `services` | 6 | `app.services.ai_service`, `app.services.audit_service`, `app.services.document_service`, `app.services.evidence_service`, `app.services.knowledge_service`, `app.services.report_service` |
| `services.ai_service` | 2 | `app.core.container`, `app.core.logging` |
| `services.audit_service` | 3 | `app.core.utils`, `app.infrastructure.models`, `app.infrastructure.repositories.repository` |
| `services.case_library` | 1 | `app.services.domain_rules` |
| `services.document_service` | 3 | `app.core.config`, `app.core.logging`, `app.services.ocr` |
| `services.evidence_service` | 3 | `app.core.utils`, `app.infrastructure.models`, `app.infrastructure.repositories.repository` |
| `services.knowledge_service` | 5 | `app.core.container`, `app.core.logging`, `app.infrastructure.cache`, `app.infrastructure.models`, `app.infrastructure.vector.store` |
| `services.ocr` | 2 | `app.services.ocr.base`, `app.services.ocr.registry` |
| `services.ocr.base` | 1 | `app.core.logging` |
| `services.ocr.easy_ocr` | 2 | `app.core.logging`, `app.services.ocr.base` |
| `services.ocr.paddle_ocr` | 2 | `app.core.logging`, `app.services.ocr.base` |
| `services.ocr.registry` | 5 | `app.core.logging`, `app.services.ocr.base`, `app.services.ocr.easy_ocr`, `app.services.ocr.paddle_ocr`, `app.services.ocr.tesseract_ocr` |
| `services.ocr.tesseract_ocr` | 2 | `app.core.logging`, `app.services.ocr.base` |
| `services.report_service` | 4 | `app.core.logging`, `app.core.utils`, `app.infrastructure.repositories.repository`, `app.services.ai_service` |
| `tasks` | 1 | `app.core.config` |
| `workflow` | 8 | `app.workflow.approvals`, `app.workflow.assignments`, `app.workflow.audit_log`, `app.workflow.checklist`, `app.workflow.engine`, `app.workflow.notifications`, `app.workflow.states`, `app.workflow.types` |
| `workflow.engine` | 6 | `app.workflow.approvals`, `app.workflow.assignments`, `app.workflow.audit_log`, `app.workflow.notifications`, `app.workflow.states`, `app.workflow.types` |
| `workflow.states` | 1 | `app.workflow.types` |

## 4. 优化建议

✅ 当前无循环依赖,继续保持模块边界清晰
