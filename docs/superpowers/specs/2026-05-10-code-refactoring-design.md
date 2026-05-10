# 代码架构重构设计文档

**日期**: 2026-05-10  
**状态**: 已确认  
**目标**: 清理弃用代码、统一代码风格、消除技术债务、优化模块边界

---

## 1. 问题全景（5 大类技术债务）

### 1.1 根目录严重污染（140+ 个文件散落）

| 类别 | 数量 | 目标路径 |
|------|------|----------|
| 散落 .md 文档 | 45 | `docs/` |
| 散落 .py 脚本 | 47 | `tests/archived/` |
| 散落 .txt 输出 | 14 | `outputs/` |
| 散落 .json 输出 | 7 | `outputs/` |
| 配置/脚本文件 | 6+ | `deploy/` |

### 1.2 弃用模块 `app/audit/`（19 文件，仍被 10+ 处引用）

与 4 个新模块完全重叠：
- `doc_parser.py` / `doc_format_parser.py` / `doc_parser_engine.py` / `doc_manager.py` ↔ `app/services/document/`
- `doc_generator.py` / `audit_doc_generator.py` / `report_generator.py` ↔ `app/services/report/`
- `evidence_extractor.py` ↔ `app/services/extraction/`
- `rule_engine.py` ↔ `app/services/rule_engine.py`

外部引用文件：
- `app/services/enhanced_audit_ai_assistant.py`
- `app/services/audit_ai_assistant.py`
- `app/services/ai_assistant/conversation_manager.py`
- `app/services/report/stages/data_collection.py`
- `app/services/implementations/audit_analyzer.py`
- `app/skills/audit_skills.py`
- `app/data_collection/sources/document.py`

### 1.3 日志体系三重混战

- 32 文件使用 `loguru`
- 100 文件使用 `logging`
- `app/core/enhanced_logger.py` (630行) 为第三种方案
- `app/modules/core/logger.py` 为第四个 logger 模块
- 20+ 生产文件含 `print()` 直接输出

### 1.4 模块重复/架构碎片化（15+ 对）

| 重复组 | 文件 |
|--------|------|
| 缓存 | `core/cache.py` / `core/resilient_cache.py` / `services/cache_manager.py` |
| 启动 | `core/bootstrap.py` / `core/optimized_bootstrap.py` / `modules/core/bootstrap.py` |
| 日志 | `core/logger.py` / `core/enhanced_logger.py` / `modules/core/logger.py` |
| 报告 | `services/report/` / `report/` |
| 银行流水 | `services/bank_flow/` / `services/enhanced_bank_flow_analyzer.py` |
| 自学习 | `ai/self_learning.py` / `api/self_learning.py` |
| 合同风险 | `api/contract_risk_api.py` / `api/contract_risk_api_enhanced.py` |
| 混合搜索 | `services/hybrid_search.py` / `services/hybrid_search_service.py` |
| 知识图谱 | `services/knowledge_graph_service.py` / `knowledge_graph/` / `knowledge/` |
| 规则引擎 | `services/rule_engine.py` / `audit/rule_engine.py` |
| 仪表盘 | `api/v1/endpoints/dashboard.py` / `api/endpoints/dashboard.py` |
| DI/服务管理 | `core/container.py` / `core/optimized_service_manager.py` |

### 1.5 scripts/ 膨胀（86 脚本）+ 模块边界混乱

---

## 2. 设计方案（5 大行动线）

### 行动线 1: 清理根目录污染
**依赖**: 无  
**策略**: 批量移动，不删除

```
docs/          ← 所有 .md 文档
tests/archived/← 所有散落 .py 测试/验证脚本
outputs/       ← 所有 .txt / .json 输出文件
deploy/        ← nginx.conf, redis.conf, prometheus.yml, init-db.sql
根目录保留      ← README.md, CONTRIBUTING.md, .env, requirements.txt, pyproject.toml
```

### 行动线 2: 归并重复模块（保守评价）
**依赖**: 行动线3（统一日志后更容易比较）  
**策略**: 每对逐一分析 — 确认覆盖后再删除

评估规则：
1. 读取两个文件的完整内容
2. 对比公共 API（类/函数/导出）
3. 检查消费者导入链
4. 确认"优化版"覆盖原始版所有功能后 → 删除原始版，重定向消费者
5. 若功能差异不明 → 保留两者并添加 DEPRECATED 注释

### 行动线 3: 统一日志体系 → loguru
**依赖**: 行动线1（模块稳定后）  
**策略**: 统一入口 `from app.core.logger import logger`

步骤：
1. 重写 `app/core/logger.py` 为 loguru 统一入口
2. 批量替换 `import logging` → `from app.core.logger import logger`
3. 替换 `print()` → `logger.info/warning/error`
4. 评估 `enhanced_logger.py` → 提取有用功能到 `app/core/logger.py`，删除原文件
5. 删除 `app/modules/core/logger.py`

### 行动线 4: 彻底迁移 app/audit/ 旧模块
**依赖**: 行动线3 + 行动线2（新模块边界清晰后）  
**策略**: 迁移所有引用 → 删除整个目录

步骤：
1. 逐个迁移 10+ 处外部引用到新模块
2. 删除 `app/audit/` 目录
3. 验证无残留 `from app.audit.` 引用

### 行动线 5: 清理 scripts/ + 优化模块边界
**依赖**: 无  
**策略**:
- 归档一次性脚本到 `scripts/archived/`
- 合并 `app/modules/` 到 `app/core/`（评估后）
- 统一知识模块：`app/knowledge/` + `app/knowledge_graph/` → `app/services/knowledge_graph/`

### 执行依赖图

```
行动线1 (根目录)     ──→ 无依赖
行动线5 (scripts)    ──→ 无依赖
    ↓
行动线3 (日志统一)   ──→ 依赖 行动线1
    ↓
行动线2 (重复模块)   ──→ 依赖 行动线3
    ↓
行动线4 (app/audit/) ──→ 依赖 行动线2, 行动线3
```

---

## 3. 不变原则

1. **不改业务逻辑** — 仅重构结构、清理死代码、统一风格
2. **不改 API 接口** — 对外 API 路径和参数保持不变
3. **不删未理解的代码** — 行动线2中，差异不明则保留并标记
4. **每次行动线独立验证** — 运行 `verify_integration.py` 确保 70 个导入通过

## 4. 验证策略

每条行动线完成后：
```bash
python verify_integration.py   # 70 导入全部通过
python -c "from app.main import app"  # FastAPI 应用可启动
```

全部行动线完成后：
```bash
python verify_integration.py
grep -r "from app.audit" app/   # 应无结果
grep -r "import logging" app/   # 应大幅减少
dir *.md | measure              # 根目录 .md 应仅保留 README.md 等核心文件
```

## 5. Git 策略

每条行动线独立 commit，便于回滚：
```
commit 1: "refactor: 清理根目录散落文件"
commit 2: "refactor: 归档 scripts/ 一次性脚本"
commit 3: "refactor: 统一日志体系为 loguru"
commit 4: "refactor: 归并重复模块"
commit 5: "refactor: 迁移 app/audit/ 旧模块"
commit 6: "refactor: 优化模块边界"
```