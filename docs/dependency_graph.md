# 项目依赖图 (Dependency Graph)

- 生成时间: 自动 (R11 审计)
- 模块总数: 190
- 循环路径数: 8
- 最大依赖深度: 9

## 1. 模块层级 (按依赖深度)

| 层级 | 模块 |
|------|------|
| 0 | `api` |
| 0 | `api.pagination` |
| 0 | `api.rate_limits` |
| 0 | `api.schemas` |
| 0 | `core.adaptive_limiter` |
| 0 | `core.advanced_db` |
| 0 | `core.anomaly_detector` |
| 0 | `core.anti_scraping` |
| 0 | `core.api_keys` |
| 0 | `core.async_batcher` |
| 0 | `core.backup_manager` |
| 0 | `core.brute_force` |
| 0 | `core.doc_classifier` |
| 0 | `core.exceptions` |
| 0 | `core.fine_limiter` |
| 0 | `core.gguf_exporter` |
| 0 | `core.knowledge_graph` |
| 0 | `core.limiter` |
| 0 | `core.logging` |
| 0 | `core.metrics` |
| 0 | `core.multi_level_cache` |
| 0 | `core.notifications` |
| 0 | `core.perf_bench` |
| 0 | `core.security` |
| 0 | `core.sft_builder` |
| 0 | `core.slow_query` |
| 0 | `core.smart_importer` |
| 0 | `core.smart_recommender` |
| 0 | `core.sse` |
| 0 | `core.template_selector` |
| 0 | `core.tenants` |
| 0 | `core.token_blacklist` |
| 0 | `core.user_profile` |
| 0 | `core.utils` |
| 0 | `core.webhooks` |
| 0 | `core.websocket` |
| 0 | `infrastructure` |
| 0 | `infrastructure.cache` |
| 0 | `infrastructure.llm.prompts` |
| 0 | `infrastructure.llm.retry` |
| 0 | `infrastructure.llm.types` |
| 0 | `infrastructure.llm.usage` |
| 0 | `infrastructure.repositories` |
| 0 | `infrastructure.vector` |
| 0 | `knowledge.chunker` |
| 0 | `knowledge.embedder` |
| 0 | `knowledge.tokenizer` |
| 0 | `middleware.request_id` |
| 0 | `observability.alerting` |
| 0 | `observability.alerting_rules` |
| 0 | `observability.profiling` |
| 0 | `observability.tracing` |
| 0 | `performance.batch` |
| 0 | `performance.benchmark` |
| 0 | `performance.cache` |
| 0 | `performance.index` |
| 0 | `performance.pool` |
| 0 | `performance.profiler` |
| 0 | `performance.scheduler` |
| 0 | `reports.cache` |
| 0 | `reports.templates` |
| 0 | `reports.types` |
| 0 | `scripts` |
| 0 | `security.audit` |
| 0 | `security.headers` |
| 0 | `security.masking` |
| 0 | `security.pii` |
| 0 | `security.sanitizer` |
| 0 | `security.secrets` |
| 0 | `services.ai_enhance` |
| 0 | `services.dedup` |
| 0 | `services.domain_rules` |
| 0 | `workflow.approvals` |
| 0 | `workflow.assignments` |
| 0 | `workflow.audit_log` |
| 0 | `workflow.checklist` |
| 0 | `workflow.notifications` |
| 0 | `workflow.types` |
| 1 | `api.v1.router` |
| 1 | `core.ab_test` |
| 1 | `core.audit_log` |
| 1 | `core.canary` |
| 1 | `core.config` |
| 1 | `core.data_masking` |
| 1 | `core.errors` |
| 1 | `core.feature_flag` |
| 1 | `core.frontend_sdk` |
| 1 | `core.graph_builder` |
| 1 | `core.graph_exporter` |
| 1 | `core.graph_reasoner` |
| 1 | `core.inference_engine` |
| 1 | `core.input_validation` |
| 1 | `core.lock` |
| 1 | `core.lora_trainer` |
| 1 | `core.profiling` |
| 1 | `core.realtime_perf` |
| 1 | `core.recovery` |
| 1 | `core.resilience` |
| 1 | `core.streaming` |
| 1 | `core.task_progress` |
| 1 | `infrastructure.db_metrics` |
| 1 | `infrastructure.llm.cache` |
| 1 | `infrastructure.llm.circuit` |
| 1 | `infrastructure.llm.mock` |
| 1 | `infrastructure.repositories.base` |
| 1 | `knowledge` |
| 1 | `knowledge.loader` |
| 1 | `knowledge.ranker` |
| 1 | `middleware` |
| 1 | `middleware.compression` |
| 1 | `middleware.error_boundary` |
| 1 | `observability` |
| 1 | `performance` |
| 1 | `reports.findings` |
| 1 | `reports.renderers` |
| 1 | `security` |
| 1 | `services.ai_service` |
| 1 | `services.case_library` |
| 1 | `services.ocr.base` |
| 1 | `workflow.states` |
| 2 | `api.error_handler` |
| 2 | `api.graph` |
| 2 | `api.realtime` |
| 2 | `api.release` |
| 2 | `api.response` |
| 2 | `core` |
| 2 | `core.chroma_health` |
| 2 | `core.model_router` |
| 2 | `core.runtime_config` |
| 2 | `core.secrets` |
| 2 | `infrastructure.database` |
| 2 | `infrastructure.devops` |
| 2 | `infrastructure.llm.provider` |
| 2 | `infrastructure.llm.router` |
| 2 | `infrastructure.models` |
| 2 | `knowledge.retriever` |
| 2 | `middleware.security` |
| 2 | `reports.exporter` |
| 2 | `reports.risk` |
| 2 | `services.ocr.easy_ocr` |
| 2 | `services.ocr.paddle_ocr` |
| 2 | `services.ocr.tesseract_ocr` |
| 2 | `tasks` |
| 2 | `workflow.engine` |
| 3 | `core.ai_inference_adapter` |
| 3 | `core.middleware_setup` |
| 3 | `infrastructure.llm.manager` |
| 3 | `infrastructure.repositories.repository` |
| 3 | `infrastructure.vector.store` |
| 3 | `knowledge.reranker` |
| 3 | `knowledge.synthesizer` |
| 3 | `reports` |
| 3 | `reports.builder` |
| 3 | `scripts.bootstrap` |
| 3 | `services.ocr.registry` |
| 3 | `workflow` |
| 4 | `infrastructure.llm` |
| 4 | `services.audit_service` |
| 4 | `services.evidence_service` |
| 4 | `services.ocr` |
| 4 | `services.report_generation_service` |
| 4 | `services.workpaper_service` |
| 5 | `services.document_service` |
| 6 | `core.container` |
| 6 | `services.knowledge_service` |
| 7 | `api.deps` |
| 7 | `core.health` |
| 7 | `core.startup` |
| 7 | `infrastructure.repositories.unit_of_work` |
| 7 | `services` |
| 8 | `api.admin` |
| 8 | `api.analysis` |
| 8 | `api.audit` |
| 8 | `api.auth` |
| 8 | `api.cases` |
| 8 | `api.dashboard_v2` |
| 8 | `api.document` |
| 8 | `api.health` |
| 8 | `api.knowledge` |
| 8 | `api.knowledge_bulk` |
| 8 | `api.report_v2` |
| 8 | `api.rules` |
| 8 | `api.system` |
| 8 | `api.workpapers` |
| 8 | `core.permissions` |
| 8 | `main` |
| 8 | `routing.registry` |
| 9 | `api.aggregate` |
| 9 | `api.dashboard` |
| 9 | `routing` |

## 2. 循环依赖 (Cycles)

### Cycle 1
`core.container` → `services.knowledge_service` → `core.container`

### Cycle 2
`core.logging` → `middleware.request_id` → `core.logging`

### Cycle 3
`infrastructure.database` → `infrastructure.models` → `infrastructure.database`

### Cycle 4
`infrastructure.models` → `infrastructure.database` → `infrastructure.models`

### Cycle 5
`middleware.request_id` → `core.logging` → `middleware.request_id`

### Cycle 6
`observability.alerting` → `observability.alerting_rules` → `observability.alerting`

### Cycle 7
`observability.alerting_rules` → `observability.alerting` → `observability.alerting_rules`

### Cycle 8
`services.knowledge_service` → `core.container` → `services.knowledge_service`


## 3. 各模块的依赖 (出度)

| 模块 | 直接依赖数 | 依赖列表 |
|------|----------|---------|
| `api.admin` | 8 | `api.deps`, `api.response`, `core.api_keys`, `core.audit_log`, `core.logging`, `core.notifications`, `core.tenants`, `core.webhooks` |
| `api.aggregate` | 8 | `api.audit`, `api.deps`, `api.knowledge`, `core.container`, `core.health`, `core.logging`, `infrastructure.cache`, `infrastructure.models` |
| `api.analysis` | 10 | `api.deps`, `api.response`, `api.schemas`, `core.container`, `core.exceptions`, `core.logging`, `core.utils`, `services.ai_service`, `services.evidence_service`, `services.knowledge_service` |
| `api.audit` | 7 | `api.deps`, `api.response`, `api.schemas`, `core.errors`, `core.utils`, `services.audit_service`, `services.evidence_service` |
| `api.auth` | 13 | `api.deps`, `api.rate_limits`, `api.response`, `core.audit_log`, `core.brute_force`, `core.config`, `core.errors`, `core.limiter`, `core.logging`, `core.security`, `core.token_blacklist`, `core.utils`, `infrastructure.models` |
| `api.cases` | 7 | `api.deps`, `api.response`, `api.schemas`, `core.container`, `core.logging`, `services.case_library`, `services.domain_rules` |
| `api.dashboard` | 11 | `api.cases`, `api.deps`, `api.response`, `api.rules`, `api.schemas`, `core.container`, `core.health`, `core.logging`, `infrastructure.models`, `services.audit_service`, `workflow.audit_log` |
| `api.dashboard_v2` | 9 | `api.deps`, `api.response`, `core.audit_log`, `core.config`, `core.container`, `core.logging`, `core.profiling`, `infrastructure.cache`, `services.ai_enhance` |
| `api.deps` | 6 | `core.config`, `core.container`, `core.security`, `core.token_blacklist`, `core.utils`, `infrastructure.models` |
| `api.document` | 7 | `api.deps`, `api.response`, `api.schemas`, `core.config`, `core.logging`, `services.document_service`, `services.ocr` |
| `api.error_handler` | 3 | `core.exceptions`, `core.logging`, `middleware` |
| `api.graph` | 4 | `core.graph_builder`, `core.graph_exporter`, `core.graph_reasoner`, `core.knowledge_graph` |
| `api.health` | 5 | `api.deps`, `api.response`, `core.health`, `core.logging`, `core.secrets` |
| `api.knowledge` | 7 | `api.deps`, `api.response`, `api.schemas`, `core.errors`, `core.logging`, `infrastructure.models`, `services.knowledge_service` |
| `api.knowledge_bulk` | 5 | `api.deps`, `api.response`, `core.audit_log`, `core.logging`, `infrastructure.repositories.repository` |
| `api.realtime` | 4 | `core.realtime_perf`, `core.sse`, `core.task_progress`, `core.websocket` |
| `api.release` | 3 | `core.ab_test`, `core.canary`, `core.feature_flag` |
| `api.report_v2` | 9 | `api.deps`, `api.response`, `core.errors`, `core.logging`, `core.resilience`, `core.task_progress`, `core.utils`, `infrastructure.models`, `services.report_generation_service` |
| `api.response` | 1 | `middleware` |
| `api.rules` | 5 | `api.deps`, `api.response`, `api.schemas`, `core.logging`, `services.domain_rules` |
| `api.system` | 6 | `api.deps`, `api.response`, `api.schemas`, `core.metrics`, `core.utils`, `infrastructure.models` |
| `api.v1.router` | 1 | `core.logging` |
| `api.workpapers` | 7 | `api.deps`, `api.response`, `core.errors`, `core.logging`, `core.utils`, `infrastructure.models`, `services.workpaper_service` |
| `core` | 4 | `core.config`, `core.exceptions`, `core.logging`, `core.security` |
| `core.ab_test` | 1 | `core.logging` |
| `core.ai_inference_adapter` | 3 | `core.inference_engine`, `core.logging`, `core.model_router` |
| `core.audit_log` | 1 | `core.logging` |
| `core.canary` | 1 | `core.logging` |
| `core.chroma_health` | 2 | `core.config`, `core.logging` |
| `core.config` | 1 | `core.logging` |
| `core.container` | 13 | `core.config`, `core.logging`, `infrastructure.cache`, `infrastructure.database`, `infrastructure.llm.manager`, `infrastructure.repositories.repository`, `infrastructure.vector.store`, `services.ai_service`, `services.audit_service`, `services.document_service`, `services.evidence_service`, `services.knowledge_service`, `services.report_generation_service` |
| `core.data_masking` | 2 | `security.masking`, `security.pii` |
| `core.errors` | 1 | `core.exceptions` |
| `core.feature_flag` | 1 | `core.logging` |
| `core.frontend_sdk` | 1 | `core.knowledge_graph` |
| `core.graph_builder` | 1 | `core.knowledge_graph` |
| `core.graph_exporter` | 1 | `core.knowledge_graph` |
| `core.graph_reasoner` | 1 | `core.knowledge_graph` |
| `core.health` | 3 | `core.container`, `infrastructure.vector.store`, `services.document_service` |
| `core.inference_engine` | 1 | `core.sft_builder` |
| `core.input_validation` | 1 | `core.exceptions` |
| `core.lock` | 1 | `core.logging` |
| `core.logging` | 1 | `middleware.request_id` |
| `core.lora_trainer` | 1 | `core.sft_builder` |
| `core.middleware_setup` | 6 | `core.config`, `core.limiter`, `middleware`, `middleware.compression`, `middleware.error_boundary`, `middleware.security` |
| `core.model_router` | 1 | `core.inference_engine` |
| `core.permissions` | 2 | `api.deps`, `core.errors` |
| `core.profiling` | 1 | `core.logging` |
| `core.realtime_perf` | 1 | `core.logging` |
| `core.recovery` | 1 | `core.logging` |
| `core.resilience` | 2 | `core.exceptions`, `core.logging` |
| `core.runtime_config` | 1 | `core.config` |
| `core.secrets` | 2 | `core.config`, `core.logging` |
| `core.startup` | 3 | `core.config`, `core.container`, `core.logging` |
| `core.streaming` | 2 | `core.logging`, `infrastructure.cache` |
| `core.task_progress` | 2 | `core.sse`, `core.websocket` |
| `infrastructure.database` | 4 | `core.config`, `core.logging`, `infrastructure.db_metrics`, `infrastructure.models` |
| `infrastructure.db_metrics` | 1 | `core.logging` |
| `infrastructure.devops` | 1 | `core.config` |
| `infrastructure.llm` | 10 | `infrastructure.llm.cache`, `infrastructure.llm.circuit`, `infrastructure.llm.manager`, `infrastructure.llm.mock`, `infrastructure.llm.prompts`, `infrastructure.llm.provider`, `infrastructure.llm.retry`, `infrastructure.llm.router`, `infrastructure.llm.types`, `infrastructure.llm.usage` |
| `infrastructure.llm.cache` | 1 | `infrastructure.llm.types` |
| `infrastructure.llm.circuit` | 1 | `core.exceptions` |
| `infrastructure.llm.manager` | 5 | `core.config`, `core.exceptions`, `core.logging`, `infrastructure.llm.mock`, `infrastructure.llm.provider` |
| `infrastructure.llm.mock` | 2 | `core.exceptions`, `infrastructure.llm.types` |
| `infrastructure.llm.provider` | 3 | `core.config`, `core.exceptions`, `core.logging` |
| `infrastructure.llm.router` | 4 | `core.exceptions`, `core.logging`, `infrastructure.llm.circuit`, `infrastructure.llm.usage` |
| `infrastructure.models` | 1 | `infrastructure.database` |
| `infrastructure.repositories.base` | 1 | `core.logging` |
| `infrastructure.repositories.repository` | 1 | `infrastructure.models` |
| `infrastructure.repositories.unit_of_work` | 5 | `core.config`, `core.container`, `core.logging`, `infrastructure.database`, `infrastructure.repositories.repository` |
| `infrastructure.vector.store` | 2 | `core.chroma_health`, `core.logging` |
| `knowledge` | 1 | `knowledge.tokenizer` |
| `knowledge.loader` | 1 | `knowledge.chunker` |
| `knowledge.ranker` | 2 | `knowledge.embedder`, `knowledge.tokenizer` |
| `knowledge.reranker` | 2 | `knowledge.retriever`, `knowledge.tokenizer` |
| `knowledge.retriever` | 4 | `knowledge.chunker`, `knowledge.embedder`, `knowledge.ranker`, `knowledge.tokenizer` |
| `knowledge.synthesizer` | 1 | `knowledge.retriever` |
| `main` | 9 | `api.error_handler`, `api.v1.router`, `core.config`, `core.container`, `core.exceptions`, `core.logging`, `core.middleware_setup`, `core.startup`, `scripts.bootstrap` |
| `middleware` | 3 | `core.logging`, `core.metrics`, `middleware.request_id` |
| `middleware.compression` | 1 | `core.logging` |
| `middleware.error_boundary` | 3 | `core.logging`, `core.metrics`, `middleware.request_id` |
| `middleware.request_id` | 1 | `core.logging` |
| `middleware.security` | 4 | `core.input_validation`, `core.logging`, `security.audit`, `security.headers` |
| `observability` | 3 | `observability.alerting`, `observability.profiling`, `observability.tracing` |
| `observability.alerting` | 1 | `observability.alerting_rules` |
| `observability.alerting_rules` | 1 | `observability.alerting` |
| `performance` | 7 | `performance.batch`, `performance.benchmark`, `performance.cache`, `performance.index`, `performance.pool`, `performance.profiler`, `performance.scheduler` |
| `reports` | 6 | `reports.exporter`, `reports.findings`, `reports.renderers`, `reports.risk`, `reports.templates`, `reports.types` |
| `reports.builder` | 4 | `reports.findings`, `reports.risk`, `reports.templates`, `reports.types` |
| `reports.exporter` | 2 | `reports.renderers`, `reports.types` |
| `reports.findings` | 1 | `reports.types` |
| `reports.renderers` | 1 | `reports.types` |
| `reports.risk` | 2 | `reports.findings`, `reports.types` |
| `routing` | 1 | `routing.registry` |
| `routing.registry` | 2 | `api.deps`, `core.logging` |
| `scripts.bootstrap` | 5 | `core.config`, `core.logging`, `core.security`, `infrastructure.database`, `infrastructure.models` |
| `security` | 6 | `security.audit`, `security.headers`, `security.masking`, `security.pii`, `security.sanitizer`, `security.secrets` |
| `services` | 6 | `services.ai_service`, `services.audit_service`, `services.document_service`, `services.evidence_service`, `services.knowledge_service`, `services.report_generation_service` |
| `services.ai_service` | 1 | `core.logging` |
| `services.audit_service` | 3 | `core.utils`, `infrastructure.models`, `infrastructure.repositories.repository` |
| `services.case_library` | 1 | `services.domain_rules` |
| `services.document_service` | 3 | `core.config`, `core.logging`, `services.ocr` |
| `services.evidence_service` | 3 | `core.utils`, `infrastructure.models`, `infrastructure.repositories.repository` |
| `services.knowledge_service` | 5 | `core.container`, `core.logging`, `infrastructure.cache`, `infrastructure.repositories.repository`, `infrastructure.vector.store` |
| `services.ocr` | 2 | `services.ocr.base`, `services.ocr.registry` |
| `services.ocr.base` | 1 | `core.logging` |
| `services.ocr.easy_ocr` | 2 | `core.logging`, `services.ocr.base` |
| `services.ocr.paddle_ocr` | 2 | `core.logging`, `services.ocr.base` |
| `services.ocr.registry` | 5 | `core.logging`, `services.ocr.base`, `services.ocr.easy_ocr`, `services.ocr.paddle_ocr`, `services.ocr.tesseract_ocr` |
| `services.ocr.tesseract_ocr` | 2 | `core.logging`, `services.ocr.base` |
| `services.report_generation_service` | 3 | `core.logging`, `infrastructure.models`, `infrastructure.repositories.repository` |
| `services.workpaper_service` | 3 | `core.logging`, `infrastructure.models`, `infrastructure.repositories.repository` |
| `tasks` | 1 | `core.config` |
| `workflow` | 8 | `workflow.approvals`, `workflow.assignments`, `workflow.audit_log`, `workflow.checklist`, `workflow.engine`, `workflow.notifications`, `workflow.states`, `workflow.types` |
| `workflow.engine` | 6 | `workflow.approvals`, `workflow.assignments`, `workflow.audit_log`, `workflow.notifications`, `workflow.states`, `workflow.types` |
| `workflow.states` | 1 | `workflow.types` |

## 4. 优化建议

⚠️ 存在循环依赖,建议:
- 将被循环引用的类/函数移到独立的 `app.core.types` 或 `app.core.protocols`
- 使用 Protocol / TypeAlias 后向兼容
- 在函数体内 import (lazy import) 打破模块级循环
