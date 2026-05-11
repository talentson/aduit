# 知识库数据质量体系设计文档

**日期**: 2026-05-07  
**版本**: v1.0  
**范围**: 知识库全生命周期数据质量测试、提升与监控

---

## 1. 背景与目标

### 1.1 现状分析

当前知识库系统由以下组件构成：

| 组件 | 文件 | 职责 |
|------|------|------|
| 存储层 | `app/engine/knowledge_store.py` | SQLite 持久化存储，含条目/版本/关系/审计日志4张表 |
| 搜索引擎 | `app/engine/knowledge_search.py` | FAISS 语义搜索 + TF-IDF 关键词搜索 + 混合搜索 |
| 数据导入 | `app/services/knowledge_importer.py` | 支持 15+ 种文件格式导入、网页抓取、API/数据库导入 |
| 监控 | `app/engine/monitoring.py` | 组件级健康检查（sqlite/faiss/embedding/importer） |
| 数据质量 | `app/services/data_quality.py` | 返回硬编码值（0.9/1.0/0.8），无实际分析能力 |

**核心问题**：
- `DataQualityService` 所有质量指标返回硬编码值，未进行任何实际分析
- 缺少内容级质量检查：无空内容检测、过短内容检测、编码异常检测
- 缺少一致性校验：同一法规在不同条目中可能表述不一致
- 缺少时效性追踪：法规废止/修订后知识库中旧版本没有标记
- 关系完整性缺失：知识图谱的关系可能指向不存在的条目
- 缺少重复/近似重复检测：仅有基于 `content_hash` 的完全重复去重

### 1.2 目标

构建纵深智能级数据质量体系，覆盖**准确性、完整性、一致性、时效性、可用性**五维质量标准：

- **纵深智能层（Level 3）**：覆盖存储层 + 向量索引质量 + 导入流程数据质量，引入 LLM 辅助进行内容语义级别的准确性和一致性深度分析
- **高度自动化**：所有可自动修复的问题直接修复，LLM 辅助判断内容质量问题并给出修复建议，人工只需最终确认
- **事件驱动**：数据变更时（导入/更新/删除）自动触发增量质量检查，同时支持定时全量扫描和手动触发

---

## 2. 整体架构

### 2.1 新增模块结构

```
app/engine/quality/                    # 新模块
├── __init__.py
├── interfaces.py                      # 统一接口定义 (QualityChecker, Fixer)
├── base.py                            # 基础检查器抽象类
├── checkers/
│   ├── completeness_checker.py        # 完整性检查器
│   ├── accuracy_checker.py            # 准确性检查器（含 LLM 辅助）
│   ├── consistency_checker.py         # 一致性检查器（含 LLM 辅助）
│   ├── timeliness_checker.py          # 时效性检查器
│   ├── usability_checker.py           # 可用性检查器（检索命中率等）
│   └── relation_checker.py            # 关系完整性检查器
├── fixers/
│   ├── completeness_fixer.py          # 完整性修复器
│   ├── relation_fixer.py              # 关系修复器（孤儿关系清理）
│   ├── timeliness_fixer.py            # 时效性标记修复器
│   └── dedup_fixer.py                 # 去重修复器
├── quality_engine.py                  # 质检引擎核心（编排检查/修复/报告）
├── quality_gate.py                    # 质量门禁（导入流程中的前置校验）
├── event_hooks.py                     # 事件钩子（数据变更时触发增量检查）
└── report_generator.py                # 报告生成器（JSON + Markdown）
```

### 2.2 核心接口

```python
# interfaces.py

@dataclass
class QualityIssue:
    """质量问题实体"""
    id: str                    # 唯一标识
    dimension: str             # 维度: completeness/accuracy/consistency/timeliness/usability/relation
    severity: str              # critical / high / medium / low
    entry_id: str              # 关联的条目ID
    field: str                 # 问题字段
    description: str           # 问题描述
    suggestion: str            # 修复建议
    auto_fixable: bool         # 是否可自动修复
    detected_at: str           # 检测时间

class QualityChecker(ABC):
    """质检器统一接口"""
    dimension: str

    @abstractmethod
    def check(self, entries: List[Dict]) -> List[QualityIssue]: ...

    @abstractmethod
    def check_single(self, entry: Dict) -> List[QualityIssue]: ...

class Fixer(ABC):
    """修复器统一接口"""

    @abstractmethod
    def can_fix(self, issue: QualityIssue) -> bool: ...

    @abstractmethod
    def fix(self, issue: QualityIssue) -> Dict[str, Any]: ...

    @abstractmethod
    def dry_run(self, issue: QualityIssue) -> Dict[str, Any]: ...
```

### 2.3 数据流

```
数据变更事件 (导入/更新/删除)
     │
     ▼
event_hooks.py  ──► 增量质量检查 (check_single)
     │                    │
     │                    ▼
     │              QualityIssue 列表
     │                    │
     │         ┌─────────┼─────────┐
     │         ▼         ▼         ▼
     │    可自动修复   需 LLM    高风险
     │         │         │         │
     │    Fixer.fix()  LLM审查   人工确认
     │         │         │         │
     │         ▼         ▼         ▼
     └──► 质量报告  ◄── 修复结果汇总
              │
              ▼
        KnowledgeMonitor (指标追踪)
```

---

## 3. 六维检查器详细设计

### 3.1 完整性检查器 (`completeness_checker.py`)

检测知识条目中关键字段是否缺失或内容质量低下。

| 检查项 | 规则 | 严重度 | 可自动修复 |
|--------|------|--------|-----------|
| 标题为空/纯空白 | `title` 为空或仅含空白字符 | critical | 否 |
| 内容为空/纯空白 | `content` 为空或仅含空白字符 | critical | 否 |
| 分类缺失 | `category` 为空字符串 | high | 否 |
| 内容过短 | `content` 字符数 < `MIN_CONTENT_LENGTH`(20) | medium | 否 |
| 关键词缺失 | `keywords` 为空数组 | low | 是（自动从内容提取） |
| 标签缺失 | `tags` 为空数组 | low | 否 |
| 导入来源缺失 | `created_by` / `source` 为空 | low | 否 |
| 内容截断标记 | 以 `[截断]`/`[未完整读取]` 等标记结尾 | high | 否 |

**自动修复**：关键词缺失时，复用 `KnowledgeImporter._extract_keywords()` 从内容中提取关键词并回写。

---

### 3.2 准确性检查器 (`accuracy_checker.py`) — LLM 辅助

分两层设计：

**规则层（无需 LLM，快速扫描）**：

| 检查项 | 规则 | 严重度 |
|--------|------|--------|
| 编码异常字符 | 检测 `\ufffd`、乱码序列、混合编码残留 | critical |
| 法规编号格式异常 | `regulation_number` 不符合常见编号格式 | medium |
| 日期逻辑错误 | `effective_date` > `issue_date` 等 | high |
| 嵌入向量与内容不一致 | 向量条目数与 SQLite 条目数偏差 > 10% | high |

**LLM 语义层**：

```python
class LLMAccuracyReviewer:
    """LLM 准确性审查器"""

    def review_batch(self, entries: List[Dict]) -> List[QualityIssue]:
        """
        批量审查，将条目内容发送给 LLM，要求：
        1. 判断知识内容是否与常识/专业认知相悖
        2. 识别明显的数字错误（如金额单位错误：万元写成元）
        3. 检查法规条款引用是否可能错误
        """

    def review_single(self, entry: Dict) -> List[QualityIssue]:
        """单条审查，用于增量模式"""
```

**LLM Prompt 设计**：
```
你是一个审计知识库质量审查员。审查以下知识条目，识别可能的准确性错误：

【标题】{title}
【分类】{category}
【内容】{content}

请重点检查：
1. 法规条款编号、日期、数额是否有明显逻辑矛盾
2. 专业知识表述是否与审计行业常识一致
3. 是否存在 OCR/格式转换导致的文字错误

返回 JSON 格式：{"issues": [{ "description": "...", "severity": "high|medium|low" }]}
若无问题返回：{"issues": []}
```

**自动修复**：LLM 发现的明确 typo / OCR 错误，由 LLM 给出修正文本，自动应用到条目。

---

### 3.3 一致性检查器 (`consistency_checker.py`) — LLM 辅助

| 检查项 | 规则 | 严重度 |
|--------|------|--------|
| 同名法规内容不一致 | 相同 `regulation_number` 的条目内容差异大 | high |
| 类别与内容不匹配 | `category="法规条文"` 但内容看起来像案例描述 | medium |
| 版本号跳跃 | `version` 字段不连续（如从 v1 跳到 v3） | low |
| 标签/关键词与内容不相关 | `tags`/`keywords` 中的词在 `content` 中从未出现 | medium |
| 关联关系双向不一致 | A→B 存在但 B→A 不存在（如需要双向的关系类型） | high |

**LLM 一致性审查**：将疑似冲突的两条或多条条目内容发给 LLM，让 LLM 判断是否真正存在矛盾，以及哪条更可靠。

---

### 3.4 时效性检查器 (`timeliness_checker.py`)

| 检查项 | 规则 | 严重度 | 可自动修复 |
|--------|------|--------|-----------|
| 法规已废止未标记 | 法规类别中 `status` 为有效但实际已废止 | critical | 是（标记 status） |
| 内容超过 N 年未更新 | `updated_at` 与当前日期差距 > 设定阈值 | medium | 否 |
| 引用旧版法规 | 内容中引用的法规编号已有新版本 | high | 是（LLM 辅助替换） |
| 无版本历史 | `version == 1` 但 `updated_at` ≠ `created_at` | low | 否 |

**自动修复**：维护一个法规废止清单（`app/data/abolished_regulations.json`），按规则自动将匹配条目标记为废止。

---

### 3.5 可用性检查器 (`usability_checker.py`)

| 检查项 | 规则 | 严重度 |
|--------|------|--------|
| 检索脱靶 | 条目标题/关键词包含某词，但该词搜索不到它 | high |
| 重复/近似重复 | 内容相似度 > 85% 的条目对 | high |
| 索引覆盖率 | SQLite 活跃条目数 vs FAISS 向量数不一致 | critical |
| 知识图谱孤岛 | 无任何关联关系的孤立条目 | low |
| 搜索日志低命中 | 高频查询词命中率 < 30% | medium |

---

### 3.6 关系完整性检查器 (`relation_checker.py`)

| 检查项 | 规则 | 严重度 | 可自动修复 |
|--------|------|--------|-----------|
| 孤儿引用 | `source_id` 或 `target_id` 指向不存在的条目 | critical | 是（删除孤儿关系） |
| 自引用 | `source_id == target_id` | medium | 是（删除） |
| 重复关系 | 完全相同的 (source, target, type) 多条 | low | 是（合并） |
| 关系类型无效 | `relation_type` 不在预定义类型列表中 | medium | 否 |

---

## 4. 核心引擎与流程

### 4.1 质检引擎 (`quality_engine.py`)

作为所有检查器和修复器的编排中心：

```python
class QualityEngine:
    """质检引擎 - 单例，编排检查/修复/报告全流程"""

    def __init__(self, store: KnowledgeStore, search: KnowledgeSearch):
        self._checkers: List[QualityChecker] = [
            CompletenessChecker(),
            AccuracyChecker(llm_client),
            ConsistencyChecker(llm_client),
            TimelinessChecker(),
            UsabilityChecker(store, search),
            RelationChecker(store),
        ]
        self._fixers: Dict[str, Fixer] = {
            "completeness": CompletenessFixer(store),
            "relation": RelationFixer(store),
            "timeliness": TimelinessFixer(store),
            "dedup": DedupFixer(store),
        }

    def full_scan(self) -> QualityReport: ...
    def incremental_scan(self, entry_id: str) -> List[QualityIssue]: ...
    def auto_fix(self, issues: List[QualityIssue]) -> FixReport: ...
    def get_health_score(self) -> Dict[str, float]: ...
```

**综合质量得分公式**：

```
综合得分 = 完整性 * 0.25 + 准确性 * 0.25 + 一致性 * 0.15
         + 时效性 * 0.15 + 可用性 * 0.10 + 关系完整性 * 0.10

每维度得分 = (总条目数 - 该维度问题条目数) / 总条目数
```

---

### 4.2 事件驱动机制 (`event_hooks.py`)

在数据变更时实时触发质量检查：

```python
class QualityEventHook:
    def after_add(self, entry_id, data):
        """新增条目后触发增量质量检查并自动修复"""
    def after_update(self, entry_id, data):
        """更新条目后触发增量质量检查"""
    def after_delete(self, entry_id):
        """删除后检查关系和索引一致性"""
```

**集成方式**：在 `KnowledgeStore` 的关键方法末尾调用钩子，通过可选依赖避免循环导入：

```python
class KnowledgeStore:
    _quality_hook: Optional[Any] = None

    def add_entry(self, data):
        entry_id = ...  # 原有逻辑
        if self._quality_hook:
            self._quality_hook.after_add(entry_id, data)
        return entry_id
```

---

### 4.3 质量门禁 (`quality_gate.py`)

在数据导入流程中设置前置质量校验，阻止低质量数据入库：

```python
class QualityGate:
    PASS = "pass"        # 通过，直接入库
    WARN = "warn"        # 有低风险问题，入库但标记
    REJECT = "reject"    # 致命问题，拒绝入库

    def check_import(self, item: Dict) -> Dict:
        """
        三道关：
        1. 结构关：字段非空、格式合法
        2. 内容关：字符数合理、编码正常、无敏感信息未脱敏
        3. 去重关：content_hash 不重复 + 近似重复检测
        """
```

**集成到导入流程**：在 `KnowledgeImporter.import_file()`、`fetch_webpage()`、`import_from_api()` 等方法中，入库前调用质量门禁。

---

### 4.4 定时全量扫描

在 `KnowledgeMonitor` 中新增全量扫描调度：

```python
class KnowledgeMonitor:
    _last_full_scan: float = 0

    def maybe_run_full_scan(self):
        """如果距离上次全量扫描超过阈值，则触发"""
        if time.time() - self._last_full_scan > self._config.QUALITY_SCAN_INTERVAL:
            self._quality_engine.full_scan()
            self._last_full_scan = time.time()
```

---

## 5. 报告系统与监控

### 5.1 报告生成器 (`report_generator.py`)

生成两级报告：

**JSON 报告结构**：
```json
{
  "report_id": "QR-20260507-001",
  "generated_at": "2026-05-07T10:30:00",
  "scan_type": "full",
  "summary": {
    "total_entries": 1250,
    "healthy_entries": 1103,
    "problematic_entries": 147,
    "overall_score": 0.88,
    "dimension_scores": {
      "completeness": 0.92,
      "accuracy": 0.85,
      "consistency": 0.82,
      "timeliness": 0.78,
      "usability": 0.95,
      "relation_integrity": 0.91
    }
  },
  "issues": [...],
  "fixes": {
    "auto_fixed": 23,
    "pending_review": 8,
    "unfixable": 5
  },
  "trend": {
    "previous_score": 0.84,
    "delta": 0.04,
    "direction": "improving"
  }
}
```

**Markdown 报告**核心内容：
- 总览摘要（条目数、健康率、综合得分及趋势）
- 六维评分表（得分 + 状态指示灯）
- 严重问题清单（按严重度分组）
- 需人工确认项（LLM 发现的模糊问题）
- 自动修复记录

报告存储路径：`app/data/quality_reports/QR-{YYYYMMDD}-{seq}.json / .md`

---

### 5.2 监控面板扩展

扩展现有 `KnowledgeMonitor`，增加质量指标追踪：

- `record_quality_scan()`：记录每次扫描结果到历史（保留最近 100 条）
- `get_quality_trend(days)`：获取指定天数的质量趋势数据
- `get_health_status()`：扩展原有健康检查，加入质量指标和趋势

---

## 6. API 端点

新增知识库质量相关的 REST API 端点：

```
GET    /api/v1/knowledge/quality/status       # 获取当前质量状态概览
POST   /api/v1/knowledge/quality/scan         # 手动触发全量扫描
POST   /api/v1/knowledge/quality/scan/{id}    # 手动触发单条扫描
GET    /api/v1/knowledge/quality/reports      # 获取历史报告列表
GET    /api/v1/knowledge/quality/reports/{id} # 获取特定报告详情
POST   /api/v1/knowledge/quality/fix/{id}     # 手动触发单条修复
POST   /api/v1/knowledge/quality/fix/confirm  # 确认 LLM 建议的修复
GET    /api/v1/knowledge/quality/trend        # 获取质量趋势数据
```

端点实现位置：在现有 `app/api/v1/endpoints/knowledge.py` 中扩展，或新建 `app/api/v1/endpoints/knowledge_quality.py`。

---

## 7. 与现有代码的整合改造

| 现有文件 | 改造内容 |
|----------|----------|
| `app/services/data_quality.py` | 完全重写，变为 `QualityEngine` 的薄封装层，对外保持兼容接口 |
| `app/engine/knowledge_store.py` | 添加 `_quality_hook` 属性，在 `add_entry/update_entry/delete_entry` 末尾触发 |
| `app/engine/monitoring.py` | `KnowledgeMonitor` 增加质量追踪能力 |
| `app/services/knowledge_base.py` | `KnowledgeEngine.__init__` 中初始化 `QualityEngine` 和 `QualityGate` |
| `app/services/knowledge_importer.py` | `import_file` / `fetch_webpage` / `import_from_api` 等方法入库前调用 `QualityGate` |
| `app/engine/config.py` | 新增质量相关配置项 |

---

## 8. 新增配置项

```python
# engine/config.py 新增
QUALITY_SCAN_INTERVAL: int = 86400         # 全量扫描间隔（秒），默认24h
QUALITY_LLM_ENABLED: bool = True           # 是否启用 LLM 辅助审查
QUALITY_LLM_SAMPLE_RATE: float = 0.1       # LLM 审查抽样率（全量扫描时）
QUALITY_AUTO_FIX_ENABLED: bool = True       # 是否启用自动修复
QUALITY_MIN_CONTENT_LENGTH: int = 20        # 最小内容长度阈值
QUALITY_DUPLICATE_SIMILARITY: float = 0.85  # 近似重复相似度阈值
QUALITY_REPORT_RETENTION: int = 30          # 报告保留天数
```

---

## 9. 实施原则

- **遵守现有代码规范**：遵循项目现有的模块组织方式、命名约定和测试模式
- **渐进式改造**：新模块独立于 `app/engine/quality/`，通过可选依赖钩子与现有代码集成，避免破坏性变更
- **向后兼容**：重写的 `DataQualityService` 保持对外接口兼容，旧调用方不受影响
- **测试驱动**：每个 Checker 和 Fixer 配备独立单元测试（参照现有 `tests/unit/engine/test_knowledge_store.py` 的 pytest 模式）
- **无注释**：代码中不添加注释，通过清晰的命名和结构表达意图
