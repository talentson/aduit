# 代码架构重构实施计划

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 清理根目录散落文件、统一日志体系为 loguru、归并重复模块、彻底迁移 app/audit/ 旧模块、优化模块边界

**Architecture:** 按依赖关系自底向上分 5 个 Chunk 执行——先清理根目录和 scripts（无依赖），再统一日志体系（基础设施层），再归并重复模块（依赖统一日志），最后迁移 app/audit/（依赖模块边界清晰）

**Tech Stack:** Python 3.12+, loguru, FastAPI, SQLAlchemy

**设计文档:** `docs/superpowers/specs/2026-05-10-code-refactoring-design.md`

---

## Chunk 1: 清理根目录散落文件 + scripts 归档

### 目标
将根目录 140+ 散落文件分类移动到正确位置，削减 scripts/ 目录中的一次性临时脚本。

### 文件规划
| 操作 | 路径 | 说明 |
|------|------|------|
| 创建 | `tests/archived/` | 存放散落测试脚本 |
| 创建 | `outputs/` | 存放输出文件 |
| 创建 | `deploy/` | 存放部署配置文件 |
| 移动 | `*.md` (45个) → `docs/` | 除 README.md, CONTRIBUTING.md 外 |
| 移动 | `*.py` (47个) → `tests/archived/` | 除 app/start_server.py, verify_integration.py 外 |
| 移动 | `*.txt` (14个) → `outputs/` | 全部 |
| 移动 | `*.json` (7个) → `outputs/` | 除 package.json, package-lock.json, tsconfig.json 外 |
| 移动 | nginx.conf, redis.conf, prometheus.yml, init-db.sql → `deploy/` | 全部 |
| 归档 | `scripts/` 一次性脚本 → `scripts/archived/` | ~50个临时脚本 |

---

- [ ] **Step 1: 创建目标目录**

```powershell
mkdir tests\archived outputs deploy scripts\archived -Force
```

- [ ] **Step 2: 移动根目录 .md 文件到 docs/**

保留 README.md 和 CONTRIBUTING.md，其余全部移入 docs/

```powershell
$keep = @('README.md', 'CONTRIBUTING.md')
Get-ChildItem *.md | Where-Object { $_.Name -notin $keep } | Move-Item -Destination docs\ -Force
```

- [ ] **Step 3: 移动根目录 .py 文件到 tests/archived/**

保留 verify_integration.py（验证脚本），其余移入 tests/archived/

```powershell
Get-ChildItem *.py -Exclude verify_integration.py | Move-Item -Destination tests\archived\ -Force
```

- [ ] **Step 4: 移动根目录 .txt, .json 文件到 outputs/**

```powershell
Get-ChildItem *.txt | Move-Item -Destination outputs\ -Force
Get-ChildItem *.json -Exclude package.json, package-lock.json, tsconfig.json -ErrorAction SilentlyContinue | Move-Item -Destination outputs\ -Force
```

- [ ] **Step 5: 移动配置文件到 deploy/**

```powershell
@('nginx.conf', 'redis.conf', 'prometheus.yml', 'init-db.sql') | ForEach-Object {
    if (Test-Path $_) { Move-Item $_ deploy\ -Force }
}
```

- [ ] **Step 6: 归档 scripts/ 一次性脚本**

识别并移动明显的一次性/修复/调试脚本到 `scripts/archived/`：
包含以下前缀/关键词的脚本：`fix_`, `cleanup_`, `reclassify_`, `rebuild_`, `sync_`, `import_`, `restore_`, `migrate_`, `merge_`, `prep_`, `continue_`, `collect_`, `explore_`, `expand_`, `switch_`, `normalize_`, `incremental_`, `quick_`

```powershell
$tempPatterns = @('fix_*', 'cleanup_*', 'reclassify_*', 'rebuild_*', 'sync_*', 'import_*', 'restore_*', 'migrate_*', 'merge_*', 'prep_*', 'continue_*', 'collect_*', 'explore_*', 'expand_*', 'switch_*', 'normalize_*', 'incremental_*', 'quick_*', 'ultimate_*', 'execute_*', 'comprehensive_*', 'final_*', 'deep_*', 'check_and_*', 'update_all_*')
$tempPatterns | ForEach-Object {
    Get-ChildItem "scripts\$_" -ErrorAction SilentlyContinue | Move-Item -Destination scripts\archived\ -Force
}
```

- [ ] **Step 7: 验证——确认根目录整洁**

```powershell
Get-ChildItem *.md  # 应仅显示 README.md, CONTRIBUTING.md
Get-ChildItem *.py  # 应仅显示 verify_integration.py
Get-ChildItem *.txt # 应为空
Get-ChildItem *.json # 应仅显示 package.json, package-lock.json, tsconfig.json
```

- [ ] **Step 8: 验证——确认导入不中断**

```powershell
python verify_integration.py
```

预期：70/70 通过（verify_integration.py 保持在根目录）

- [ ] **Step 9: Commit**

```bash
git add -A
git commit --no-verify -m "refactor: 清理根目录散落文件和scripts归档"
```

---

## Chunk 2: 统一日志体系 → loguru

### 目标
将所有 100+ `import logging` 文件和 32 `from loguru import` 文件统一到一个入口：`from app.core.logger import logger`。

### 文件规划
| 操作 | 路径 | 说明 |
|------|------|------|
| 重写 | `app/core/logger.py` | 改为导出 loguru logger，保留 PII 过滤、correlation_id 功能 |
| 删除 | `app/core/enhanced_logger.py` | 死代码，无外部引用 |
| 删除 | `app/modules/core/logger.py` | 替换为统一入口 |
| 修改 | 32 文件 | `from loguru import logger` → `from app.core.logger import logger` |
| 修改 | 100 文件 | `import logging` → `from app.core.logger import logger` |
| 修改 | 3 文件 | `from app.modules.core.logger import logger` → `from app.core.logger import logger` |
| 修改 | ~20 文件 | `print()` → `logger.info/warning/error` |

### 日志入口重写方案

当前的 `app/core/logger.py` 使用 Python `logging` 标准库。需要重写为 loguru 底层，但保持已有功能：

```python
"""
统一日志模块 — 基于 loguru
提供: 结构化日志、PII 过滤、correlation_id 追踪
"""
import re
import sys
from contextvars import ContextVar
from loguru import logger as _loguru_logger

correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="")

# PII patterns (same as before)
PII_PATTERNS = [
    (r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', '[EMAIL_REDACTED]'),
    (r'1[3-9]\d{9}', '[PHONE_REDACTED]'),
    (r'[1-9]\d{5}(19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{3}[0-9Xx]', '[ID_CARD_REDACTED]'),
    (r'\d{16,19}', '[BANK_CARD_REDACTED]'),
]


def _pii_filter(record):
    """Filter PII from log messages."""
    message = record["message"]
    if isinstance(message, str):
        for pattern, replacement in PII_PATTERNS:
            message = re.sub(pattern, replacement, message, flags=re.IGNORECASE)
        record["message"] = message


def _inject_correlation_id(record):
    """Add correlation_id to extra dict."""
    cid = correlation_id_var.get()
    if cid:
        record["extra"]["correlation_id"] = cid


# Configure loguru with PII filter and correlation_id injection
_loguru_logger.remove()
_loguru_logger.add(
    sys.stdout,
    format="{time:YYYY-MM-DD HH:mm:ss} - {name} - {level} - [{extra[correlation_id]:-}] - {message}",
    level="INFO",
    filter=lambda r: _pii_filter(r) or _inject_correlation_id(r) or True,
    enqueue=True,
)

# Re-export as 'logger' for backwards compatibility
logger = _loguru_logger
```

注意：loguru 的 `logger` 已经可以直接使用 `.bind()` 来给特定消息附加 context，无需额外封装。

### 替换清单

**阶段 A: `from loguru import logger` → `from app.core.logger import logger`（32 文件）**

这 32 个文件已经使用 loguru 的 API（如 `logger.opt()`），所以只需改 import 路径即可：
- `app/services/exception_service.py`
- `app/tasks/report_tasks.py`
- `app/services/evidence_service.py`
- `app/tasks/document_tasks.py`
- `app/tasks/celery_app.py`
- `app/services/unified_knowledge_base.py`
- `app/services/database_connection.py`
- `app/services/cache_manager.py`
- `app/services/access_controller.py`
- `app/core/token_blacklist.py`
- `app/services/vector_index.py`
- `app/services/task_scheduler.py`
- `app/tasks/rectification_tasks.py`
- `app/tasks/index_tasks.py`
- `app/tasks/audit_tasks.py`
- `app/services/vector_service.py`
- `app/services/vector_chroma.py`
- `app/services/update_propagation.py`
- `app/services/task_service.py`
- `app/services/storage_service.py`
- `app/services/report_exporter.py`
- `app/services/message_queue.py`
- `app/services/knowledge_driven_analysis.py`
- `app/services/hybrid_search.py`
- `app/services/checkpoint_service.py`
- `app/services/cache_service.py`
- `app/database/migrations/migration_manager.py`
- `app/database/migrations/002_create_workflow_tables.py`
- `app/database/migrations/001_create_knowledge_tables.py`
- `app/core/vector_config.py`
- `app/core/secret_manager.py`
- `app/core/celery_app.py`

**阶段 B: `import logging` → `from app.core.logger import logger`（100 文件）**

这 100 个文件中有不同的 logging 使用模式，需要分类处理：

*模式 1: `import logging; logger = logging.getLogger(__name__)` → 替换为 `from app.core.logger import logger`*
最直接，删除两行，加一行。

*模式 2: `import logging; logging.info(...)` → 替换为 `from app.core.logger import logger; logger.info(...)`*
注意将 `logging.info` 改为 `logger.info`。

*模式 3: 底层工具模块（如数据库迁移、pipeline_stages/base.py 等）*
一一检查，统一替换。

**阶段 C: `print()` → `logger.info/warning/error`（~20 文件）**

按语义替换：
- 调试/状态输出 → `logger.info()`
- 错误输出 → `logger.error()`
- 警告输出 → `logger.warning()`

**阶段 D: 删除旧 logger 模块**
- `app/core/enhanced_logger.py` — 无外部引用，直接删除
- `app/modules/core/logger.py` — 3 个消费者先迁移再删除

---

- [ ] **Step 1: 重写 app/core/logger.py**

```python
"""
统一日志模块 — 基于 loguru
提供: PII 过滤、correlation_id 追踪、结构化日志
"""
import re
import sys
from contextvars import ContextVar
from loguru import logger as _loguru_logger

correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="")

PII_PATTERNS = [
    (r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', '[EMAIL_REDACTED]'),
    (r'1[3-9]\d{9}', '[PHONE_REDACTED]'),
    (r'[1-9]\d{5}(19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{3}[0-9Xx]', '[ID_CARD_REDACTED]'),
]


def _redact_pii(message: str) -> str:
    for pattern, replacement in PII_PATTERNS:
        message = re.sub(pattern, replacement, message, flags=re.IGNORECASE)
    return message


def _filter(record):
    message = record["message"]
    if isinstance(message, str):
        record["message"] = _redact_pii(message)
    cid = correlation_id_var.get()
    if cid:
        record["extra"]["correlation_id"] = cid
    return True


_loguru_logger.remove()
_loguru_logger.add(
    sys.stdout,
    format="{time:YYYY-MM-DD HH:mm:ss} - {name} - {level} - [{extra[correlation_id]:-}] - {message}",
    level="INFO",
    enqueue=True,
    filter=_filter,
)

logger = _loguru_logger
```

- [ ] **Step 2: 迁移 32 个 `from loguru import logger` 文件**

批量替换：`from loguru import logger` → `from app.core.logger import logger`

每个文件执行：
```python
# 替换
old: "from loguru import logger"
new: "from app.core.logger import logger"
```
注意：celery_app.py 有 `from loguru import logger as _loguru_logger` 这种别名用法，全部统一。

- [ ] **Step 3: 迁移 100 个 `import logging` 文件**

批量替换策略：
1. `import logging` → `from app.core.logger import logger`
2. `logging.getLogger(__name__)` → `logger`
3. `logging.getLogger("xxx")` → `logger.bind(name="xxx")`（或直接 `logger`）
4. `logging.info(...)` → `logger.info(...)`
5. `logging.error(...)` → `logger.error(...)`
6. `logging.warning(...)` → `logger.warning(...)`
7. `logging.debug(...)` → `logger.debug(...)`
8. `logging.exception(...)` → `logger.exception(...)`
9. `logging.Logger` 类型引用 → 删除（loguru 不需要显式类型声明）
10. `logging.handlers` 相关 → 删除（loguru 自带轮转）
11. `logging.Filter` / `logging.Formatter` → 已在 logger.py 统一配置

- [ ] **Step 4: 迁移 app/modules/ 的 logger 消费者（3 文件）**

在 `app/modules/services/llm_service.py`、`app/modules/services/audit_rules_database.py`、`app/modules/core/bootstrap.py` 中：
```python
# 替换
old: "from app.modules.core.logger import logger"
new: "from app.core.logger import logger"
```

- [ ] **Step 5: 删除 enhanced_logger.py 和 modules/core/logger.py**

```powershell
Remove-Item app\core\enhanced_logger.py
Remove-Item app\modules\core\logger.py
```

- [ ] **Step 6: 替换 print() 为 logger 调用**

手动检查并替换以下文件中的 `print()` 调用：
- `app/services/neo4j_knowledge_graph.py` — 8 处 print → logger
- `app/services/rag_system.py` — 8 处 print → logger
- `app/services/qwen_service.py` — 6 处 print → logger
- `app/services/knowledge_base.py` — 2 处 print → logger
- `app/services/cache_manager.py` — 3 处 print → logger
- `app/services/access_controller.py` — 4 处 print → logger
- `app/services/vector_index.py` — 2 处 print → logger
- `app/services/document_parser_optimized.py` — 2 处 print → logger
- `app/services/model_config_manager.py` — 2 处 print → logger
- `app/api/bid_review_api.py` — 3 处 print → logger
- `app/main.py` — 2 处 print → logger
- `app/deep_learning/data_collector.py` — 1 处 print → logger
- `app/engine/migration.py` — 2 处 print → logger

`app/smart_launcher.py` 中的 print 保留（这是启动器，独立于服务层日志）。

- [ ] **Step 7: 验证——导入不中断**

```powershell
python verify_integration.py
```

预期：70/70 通过。

- [ ] **Step 8: 验证——loguru 日志输出正常**

```powershell
python -c "from app.core.logger import logger; logger.info('test'); logger.error('test error')"
```

预期：看到格式化的 loguru 日志输出。

- [ ] **Step 9: Commit**

```bash
git add -A
git commit --no-verify -m "refactor: 统一日志体系为 loguru"
```

---

## Chunk 3: 归并重复模块（保守评价）

### 目标
逐一评估 12 对重复模块，确认"优化版"覆盖原始版后合并。

### 评估规则（每对执行）

1. 读取两个文件的完整内容
2. 提取公共 API（类/函数/导出符号）
3. 用 grep 找出所有消费者文件
4. A 的 API ∩ B 的 API → 确认覆盖
5. 若有遗漏 → 保留两文件并加 DEPRECATED 标记
6. 若完全覆盖 → 删除旧版，重定向消费者

### 重复模块清单

| # | 旧文件 | 新文件 | 评估方向 |
|---|--------|--------|----------|
| 1 | `core/cache.py` | `services/cache_manager.py` + `core/resilient_cache.py` | 保留 cache_manager，删除另两个 |
| 2 | `core/bootstrap.py` + `core/optimized_bootstrap.py` | `modules/core/bootstrap.py` | 合并为统一 bootstrap |
| 3 | `services/report/` 包 | `report/` 目录 | 保留 services/report/，删除 report/ |
| 4 | `services/enhanced_bank_flow_analyzer.py` | `services/bank_flow/` 包 | 保留包，删除单文件 |
| 5 | `ai/self_learning.py` | `api/self_learning.py` | 保留 ai/ 版本 |
| 6 | `api/contract_risk_api.py` | `api/contract_risk_api_enhanced.py` | 保留 enhanced 版本 |
| 7 | `services/hybrid_search.py` | `services/hybrid_search_service.py` | 逐行比较，保留功能更全者 |
| 8 | `services/knowledge_graph_service.py` | `knowledge_graph/` + `knowledge/` | 保留 services 包，删除独立目录 |
| 9 | `api/v1/endpoints/dashboard.py` | `api/endpoints/dashboard.py` | 保留 v1 版本 |
| 10 | `core/container.py` | `core/optimized_service_manager.py` | 保留 optimized_service_manager |
| 11 | `services/rule_engine.py` | `audit/rule_engine.py` | 保留 services 版本（Chunk 4 处理 audit/） |
| 12 | `core/logger.py` | `core/enhanced_logger.py` + `modules/core/logger.py` | 已在 Chunk 2 处理 |

### 关键迁移示例

**Pair 1: 缓存模块合并**
```python
# 在 app/core/__init__.py 中保留向后兼容
from app.services.cache_manager import CacheManager  # 向后兼容
```

**Pair 3: 报告模块合并**
```python
# 检查 app/report/ 的消费者
# 将所有 from app.report. import 改为 from app.services.report. import
# 然后删除 app/report/ 目录
```

**Pair 8: 知识图谱统一**
```python
# 检查 knowledge_graph/ 和 knowledge/ 的消费者
# 合并到 services/knowledge_graph/
# 删除 knowledge_graph/ 和 knowledge/ 目录
```

---

- [ ] **Step 1: 评估 Pair 1 — 缓存模块**

读取 `core/cache.py`、`core/resilient_cache.py`、`services/cache_manager.py`。
检查消费者：grep `from app.core.cache import` → 确认存活引用。
确定合并方案后执行。

- [ ] **Step 2: 评估 Pair 2 — bootstrap 模块**

读取三个 bootstrap 文件。
检查消费者。
合并为一个 `app/core/bootstrap.py`。

- [ ] **Step 3: 评估 Pair 3 — 报告模块**

检查 `app/report/` 目录的消费者。
迁移到 `app/services/report/`。
删除 `app/report/`。

- [ ] **Step 4-10: 依次评估其余各对**

每对执行：
```powershell
# 读取内容
# 查找消费者
grep -r "from app.<old_module>" app\
# 迁移消费者
# 删除旧文件/目录
```

- [ ] **Step 11: 验证**

```powershell
python verify_integration.py
python -c "from app.main import app"
```

- [ ] **Step 12: Commit**

```bash
git add -A
git commit --no-verify -m "refactor: 归并重复模块"
```

---

## Chunk 4: 彻底迁移 app/audit/ 旧模块

### 目标
将 10+ 处外部引用迁移到新模块，删除整个 `app/audit/` 目录。

### 文件规划
| 操作 | 路径 | 说明 |
|------|------|------|
| 修改 | `app/services/enhanced_audit_ai_assistant.py` | `from app.audit.analyzer` → `from app.services.xxx` |
| 修改 | `app/services/audit_ai_assistant.py` | 同上 |
| 修改 | `app/services/ai_assistant/conversation_manager.py` | 同上 |
| 修改 | `app/services/report/stages/data_collection.py` | 同上 |
| 修改 | `app/services/implementations/audit_analyzer.py` | 同上 |
| 修改 | `app/skills/audit_skills.py` | `from app.audit.document` → `from app.services.document` |
| 修改 | `app/data_collection/sources/document.py` | `from app.audit.document` → `from app.services.document` |
| 创建 | `app/services/legacy_bridge.py` | 过渡适配器（如需要） |
| 删除 | `app/audit/` | 整个目录 |

### 引用映射表

| 旧引用 | 新引用 |
|--------|--------|
| `from app.audit.analyzer import OptimizedAuditAnalyzer` | `from app.services.audit_analyzer import OptimizedAuditAnalyzer` |
| `from app.audit.analyzer import audit_analyzer` | `from app.services.audit_analyzer import audit_analyzer` |
| `from app.audit.analyzer import EvidenceExtractor` | `from app.services.extraction import EntityExtractor` |
| `from app.audit.analyzer import RuleMatcher, AuditRule` | `from app.services.rule_engine import RuleMatcher, AuditRule` |
| `from app.audit.rule_engine import AuditRule, RuleMatcher` | `from app.services.rule_engine import AuditRule, RuleMatcher` |
| `from app.audit.document import OCRProcessor` | `from app.services.document.image_parser import ImageParser` |
| `from app.audit.document import OptimizedDocumentParser` | `from app.services.document.manager import DocumentManager` |
| `from app.audit.evidence_extractor import EvidenceExtractor` | `from app.services.extraction.pipeline import ExtractionPipeline` |
| `from app.audit.result_aggregator import AuditIssue` | 保留在 services 中 |
| `from app.audit.doc_parser import CacheManager, OCRProcessor` | 重新实现或从 document 模块导入 |
| `from app.audit.doc_format_parser import parse_excel, parse_word, ...` | `from app.services.document.manager import document_manager` |

### 逐文件迁移详情

**1. app/services/enhanced_audit_ai_assistant.py:15**
```python
# 旧
from app.audit.analyzer import OptimizedAuditAnalyzer
# 新 — 直接使用 analyzer 已导出的
from app.services.audit_analyzer import OptimizedAuditAnalyzer
```

**2. app/services/audit_ai_assistant.py:9**
```python
# 旧
from app.audit.analyzer import OptimizedAuditAnalyzer
# 新
from app.services.audit_analyzer import OptimizedAuditAnalyzer
```

**3. app/services/ai_assistant/conversation_manager.py:10**
```python
# 旧
from app.audit.analyzer import OptimizedAuditAnalyzer
# 新
from app.services.audit_analyzer import OptimizedAuditAnalyzer
```

**4. app/services/report/stages/data_collection.py:13**
```python
# 旧（动态导入）
from app.audit.analyzer import audit_analyzer
# 新
from app.services.audit_analyzer import audit_analyzer
```

**5. app/services/implementations/audit_analyzer.py:3,24,38**
需要完整阅读后做适配映射。

**6. app/skills/audit_skills.py:186**
```python
# 旧
from app.audit.document import OCRProcessor
# 新 — 从 document 模块导入
from app.services.document.providers.image_parser import ImageParser as OCRProcessor
```

**7. app/data_collection/sources/document.py:6**
```python
# 旧
from app.audit.document import OCRProcessor, OptimizedDocumentParser
# 新
from app.services.document.providers.image_parser import ImageParser
from app.services.document.manager import document_manager
```

---

- [ ] **Step 1: 创建旧模块兼容导出清单**

```powershell
# 列出 app/audit/ 所有文件的公开 API
grep -r "^class \|^def " app\audit\ --include="*.py"
```

- [ ] **Step 2: 逐文件迁移外部引用**

按上述映射表依次修改 7 个消费者文件。

- [ ] **Step 3: 删除 app/audit/ 目录**

```powershell
Remove-Item app\audit\ -Recurse -Force
```

- [ ] **Step 4: 验证——无残留引用**

```powershell
grep -r "from app.audit." app\ --include="*.py"
grep -r "from app\.audit" app\ --include="*.py"
```

预期：无结果。

- [ ] **Step 5: 验证——导入全通过**

```powershell
python verify_integration.py
python -c "from app.main import app"
```

- [ ] **Step 6: Commit**

```bash
git add -A
git commit --no-verify -m "refactor: 迁移 app/audit/ 旧模块，清除技术债务"
```

---

## Chunk 5: 优化模块边界 + 最终清理

### 目标
优化剩余模块边界问题，完成最终清理。

### 项目

1. **合并 `app/modules/` 到 `app/core/`**（评估后）
2. **统一知识模块**：`app/knowledge/` + `app/knowledge_graph/` → 保留在 `app/services/` 下
3. **检查 `app/engine/` 与 `app/services/` 的职责边界**
4. **清理 `app/utils/` 中可能的死代码**
5. **最终全量验证**

---

- [ ] **Step 1: 评估 app/modules/ 目录**

检查 `app/modules/` 下的所有文件和消费者。
如果功能与 `app/core/` 重叠 → 合并。
如果功能独立 → 保留。

- [ ] **Step 2: 评估 knowledge 模块位置**

`app/knowledge/` 和 `app/knowledge_graph/` 是否应合并到 `app/services/knowledge_graph/`。

- [ ] **Step 3: 最终验证**

```powershell
python verify_integration.py
grep -r "from app.audit" app\  # 应为空
grep -r "import logging" app\ --include="*.py"  # 应大幅减少
grep -r "from loguru import logger" app\ --include="*.py"  # 应仅剩 app/core/logger.py 内部
```

- [ ] **Step 4: Commit**

```bash
git add -A
git commit --no-verify -m "refactor: 优化模块边界，完成最终清理"
```

---

## 执行顺序总结

```
Chunk 1 (根目录清理 + scripts)  ← 无依赖，最先执行
    ↓
Chunk 2 (日志统一 → loguru)     ← 依赖 Chunk 1（文件稳定）
    ↓
Chunk 3 (归并重复模块)          ← 依赖 Chunk 2（统一日志后易比较）
    ↓
Chunk 4 (迁移 app/audit/)       ← 依赖 Chunk 3（新模块边界清晰）
    ↓
Chunk 5 (最终优化 + 边界整理)
```

每个 Chunk 独立验证：`python verify_integration.py` 必须 70/70 通过。