# 死代码分析与清理计划

生成日期: 2026-04-26
基于实际导入引用分析。

## 可直接删除（零外部引用）

| 文件 | 说明 |
|------|------|
| `app/services/enhanced_active_learning.py` | 无任何导入引用 |
| `app/services/unified_llm_service.py` | 无任何导入引用 |
| `app/services/unified_pipeline.py` | 无任何导入引用 |
| `app/services/optimized_knowledge_service.py` | 无任何导入引用 |
| `app/services/unified_knowledge_service.py` | 仅自引用，无外部导入 |
| `app/services/knowledge_base.py.bak_kb` | 备份文件，非 .py 后缀 |

## 需保留（仍有导入引用）

| 文件 | 引用数 | 说明 |
|------|--------|------|
| `app/services/knowledge_base.py` | 30+ | 标记为已废弃但广泛使用 |
| `app/services/enhanced_audit_ai_assistant.py` | 多个 | 由统一助手和 API 路由使用 |
| `app/services/unified_audit_assistant.py` | 多个 | 当前主入口之一 |
| `app/services/unified_knowledge_base.py` | 多个 | 当前主知识库实现 |
| `app/services/enhanced_bank_flow_analyzer.py` | 1 | `app/api/bank_flow_api.py` |
| `app/services/enhanced_document_processor.py` | 1 | `app/api/enhanced_document.py` |
| `app/services/optimized_rule_engine.py` | 2 | 被 bootstrap 引用 |
| `app/services/enhanced_web_search.py` | 1 | `knowledge.py` 端点 |
| `app/services/enhanced_audit_analyzer.py` | 多个 | 被多个分析类引用 |

## 清理建议

### 第1步：直接删除（零风险）
```
rm app/services/enhanced_active_learning.py
rm app/services/unified_llm_service.py
rm app/services/unified_pipeline.py
rm app/services/optimized_knowledge_service.py
rm app/services/unified_knowledge_service.py
rm app/services/knowledge_base.py.bak_kb
```

### 第2步：重构冗余模块（需代码迁移）
- `knowledge_base.py` → 改为只从 `unified_knowledge_base.py` re-export 的垫片
- `enhanced_*` 系列 → 逐步将功能合并到非 `enhanced_` 命名版本
- `unified_*` 系列 → 保留 `unified_knowledge_base.py` 和 `unified_audit_assistant.py`，其余合并

### 第3步：巨型文件拆分
- `document_generator.py`（1691行）→ 拆分为 `styles/` `templates/` `generator/`
- `unified_knowledge_base.py`（1777行）→ 拆分为 `models/` `search/` `cache/`
- `enhanced_audit_ai_assistant.py`（1405行）→ 拆分为 `analysis/` `chat/` `report/`
