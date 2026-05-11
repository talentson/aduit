# 知识图谱统一重构设计文档

**创建日期**: 2026-05-10
**方案**: 方案二 — 统一重构 (Unified Refactor)
**状态**: 设计完成，待评审

---

## 一、背景与动机

### 1.1 现状问题

当前知识图谱功能存在 **4 套独立实现**，功能高度重叠但互不打通：

| 文件 | 角色 | 数据模型 | 存储方式 |
|------|------|---------|---------|
| `app/services/knowledge_graph.py` | 核心算法（实体/关系提取 + 图谱构建） | Entity/Relation (dataclass) | 内存 |
| `app/services/knowledge_graph_service.py` | RESTful CRUD 服务 | GraphNode/GraphEdge (class) | 内存 |
| `app/services/knowledge_graph_pipeline.py` | 审计实体抽取 + 推理 | ExtractedEntity (dataclass) | 内存 + 缓存 |
| `app/services/neo4j_knowledge_graph.py` | Neo4j 图数据库集成 | 复用 knowledge_graph 模型 | Neo4j / 内存 fallback |
| `app/services/unified_knowledge_graph.py` | 统一整合服务 | dict 结构 | JSON 文件持久化 |
| `app/engine/knowledge_graph.py` | 基于 KnowledgeStore 的图分析 | dict 结构 | SQLite (KnowledgeStore) |
| `app/knowledge/graph_evolution.py` | 自演进（推理 + 质量） | KnowledgeNode/Relation (dataclass) | 内存 |

**核心问题**：
- 4 种不同的数据模型，字段不一致，序列化格式各异
- 实体识别和关系提取完全依赖关键词 + 正则，精度有限（NER ~60%，RE ~45%）
- 4 套存储方案没有统一入口，无法根据数据规模自适应选择
- 跨库集成（案例库、法规库、规则库）仅在 unified 中部分实现，未形成业务闭环
- 缺少前端可视化支持

### 1.2 设计目标

| 维度 | 目标 |
|------|------|
| **功能完整 (A)** | 四套实现整合为统一服务，支持路径分析、子图查询、跨库集成、可视化导出 |
| **性能精度 (B)** | 实体识别准确率 ≥ 85%，关系提取准确率 ≥ 75%，大规模图谱构建 < 30s |
| **业务闭环 (C)** | 知识图谱真正驱动审计业务，自动关联法规-案例-违规类型，配合前端可视化 |

### 1.3 约束条件

- **混合兼容策略**：核心 API 保持兼容，内部实现可以大胆重构
- **混合双模存储**：小规模用内存/JSON 文件，大规模自动切换 Neo4j
- **LLM 驱动抽取**：全面用本地 Ollama 模型驱动实体识别和关系抽取

---

## 二、整体架构

### 2.1 分层架构

新知识图谱引擎采用 **4 层 + 1 横切** 的架构：

```
┌──────────────────────────────────────────────────────────────┐
│                       API Layer                               │
│  app/knowledge_graph/api/router.py                            │
│  13+ RESTful 端点：build / entities / path / subgraph /       │
│  recommend / evolution / integration / export / stats         │
├──────────────────────────────────────────────────────────────┤
│                     Service Layer                             │
│  app/knowledge_graph/engine.py                                │
│  KnowledgeGraphEngine (单例 Facade，统一入口)                  │
├──────────────────────────────────────────────────────────────┤
│                     Strategy Layer                            │
│  ┌──────────────┐  ┌──────────────┐  ┌────────────────────┐  │
│  │ Extraction   │  │   Storage    │  │  Query & Analytics │  │
│  │ Strategy     │  │   Backend    │  │  PathFinder         │  │
│  │ Regex / LLM  │  │ Mem/JSON/    │  │  SubgraphQuery      │  │
│  │              │  │ Neo4j/Hybrid │  │  Recommender        │  │
│  └──────────────┘  └──────────────┘  └────────────────────┘  │
├──────────────────────────────────────────────────────────────┤
│                      Domain Layer                             │
│  app/knowledge_graph/models.py                                │
│  Entity / Relation / KnowledgeGraph (统一数据模型)            │
├──────────────────────────────────────────────────────────────┤
│                    Cross-Cutting                              │
│  Logger / Metrics / Cache / Evolution Engine                 │
└──────────────────────────────────────────────────────────────┘
```

### 2.2 目录结构

```
app/knowledge_graph/                # 新统一模块
├── __init__.py                     # 公开导出 + 向后兼容适配器
├── engine.py                       # KnowledgeGraphEngine (Facade)
├── models.py                       # Entity, Relation, KnowledgeGraph
│
├── extraction/                     # 抽取层
│   ├── __init__.py
│   ├── base.py                     # ExtractionStrategy (ABC)
│   ├── regex_extractor.py         # 规则引擎 NER + RE（保留优化）
│   ├── llm_extractor.py           # LLM 驱动 NER + RE（核心新增）
│   └── pipeline.py                # ExtractionPipeline（编排 regex → LLM）
│
├── storage/                        # 存储层
│   ├── __init__.py
│   ├── base.py                     # StorageBackend (ABC)
│   ├── memory.py                   # 内存存储（开发/测试）
│   ├── json_file.py               # JSON 文件持久化（小规模生产）
│   ├── neo4j.py                   # Neo4j 图数据库（大规模生产）
│   └── hybrid.py                  # 混合自适应存储
│
├── query/                          # 查询分析层
│   ├── __init__.py
│   ├── path.py                     # 双向 BFS 路径查找
│   ├── subgraph.py                 # k-hop 子图扩展
│   ├── recommend.py                # 多路召回推荐
│   └── similarity.py              # Jaccard + 结构相似度
│
├── evolution/                      # 演进层
│   ├── __init__.py
│   ├── inference.py               # 关系推理引擎
│   └── quality.py                 # 质量评估器 + 异常检测
│
├── integration/                    # 跨库集成层
│   ├── __init__.py
│   ├── case_base.py               # 案例库 → KG
│   ├── regulation.py              # 法规库 → KG
│   └── rule_base.py               # 规则库 → KG
│
└── api/                            # API 层
    ├── __init__.py
    ├── router.py                   # FastAPI Router
    └── schemas.py                 # Pydantic 请求/响应模型
```

### 2.3 核心设计原则

| 原则 | 实现方式 |
|------|---------|
| 单一职责 | 每个文件只做一件事，extraction/storage/query/evolution 完全解耦 |
| 策略模式 | ExtractionStrategy / StorageBackend 均为抽象基类，运行时注入 |
| 依赖倒置 | Engine 依赖接口不依赖实现，切换策略无需改动 Engine |
| 向后兼容 | 旧全局函数通过适配器桥接到新 Engine，API 路径和响应格式不变 |
| 线程安全 | Engine 单例内部使用 threading.Lock 保护写操作 |

### 2.4 旧代码迁移映射

| 旧文件 | 迁移目标 |
|--------|---------|
| `app/services/knowledge_graph.py` | → `models.py` + `extraction/regex_extractor.py` + `query/` |
| `app/services/knowledge_graph_service.py` | → `storage/memory.py` + `api/router.py` |
| `app/services/knowledge_graph_pipeline.py` | → `extraction/pipeline.py` + `extraction/llm_extractor.py` |
| `app/services/neo4j_knowledge_graph.py` | → `storage/neo4j.py` + `storage/hybrid.py` |
| `app/services/unified_knowledge_graph.py` | → `engine.py` + `integration/` |
| `app/engine/knowledge_graph.py` | → `query/path.py` + `query/recommend.py` |
| `app/knowledge/graph_evolution.py` | → `evolution/inference.py` + `evolution/quality.py` |
| `app/api/v1/endpoints/knowledge_graph.py` | → `api/router.py` |

---

## 三、统一数据模型

### 3.1 Entity（统一实体）

```python
@dataclass
class Entity:
    id: str                                       # MD5(name + entity_type)[:12]
    name: str                                     # 实体名称
    entity_type: EntityType                       # 实体类型（枚举）
    properties: Dict[str, Any]                    # 扩展属性
    aliases: List[str]                            # 别名列表
    labels: List[str]                             # 标签列表
    confidence: float = 1.0                       # 置信度
    source: str = "unknown"                       # "regex" | "llm" | "manual" | "import"
    frequency: int = 1                            # 出现频次
    created_at: str                               # 创建时间 ISO
    updated_at: str                               # 更新时间 ISO
    access_count: int = 0                         # 访问计数
```

### 3.2 Relation（统一关系）

```python
@dataclass
class Relation:
    id: str                                       # MD5(source + target + type)[:12]
    source_id: str                                # 源实体 ID
    target_id: str                                # 目标实体 ID
    relation_type: RelationType                   # 关系类型（枚举）
    properties: Dict[str, Any]                    # 扩展属性
    confidence: float = 1.0                       # 置信度
    source: str = "unknown"                       # "regex" | "llm" | "inference" | "manual"
    bidirectional: bool = False                   # 是否双向
    strength: float = 1.0                         # 关系强度
    context: Optional[str]                        # 提取该关系的原始文本片段
    created_at: str                               # 创建时间 ISO
    updated_at: str                               # 更新时间 ISO
```

### 3.3 KnowledgeGraph（统一容器）

```python
@dataclass
class KnowledgeGraph:
    entities: Dict[str, Entity]                   # id → Entity
    relations: Dict[str, Relation]                # id → Relation
    entity_index: Dict[str, List[str]]            # type → entity_ids
    relation_index: Dict[str, List[str]]          # type → relation_ids
    statistics: Dict[str, Any]                    # 统计信息
    metadata: Dict[str, Any]                      # 元数据
    created_at: str
    updated_at: str
```

### 3.4 枚举类型

**EntityType**: `人员` | `组织` | `金额` | `时间` | `地点` | `文件` | `违规类型` | `法规` | `案例` | `审计规则` | `主题` | `概念` | `自定义`

**RelationType**: `属于` | `相关` | `违反` | `依据` | `处理` | `资金流向` | `时间顺序` | `因果` | `并列` | `包含` | `引用` | `相似` | `是一种` | `部分` | `规范` | `衍生`

### 3.5 向后兼容

- `to_dict()` 同时输出 `entity_type` 和 `type` 字段，兼容新旧 API
- `api/schemas.py` 提供 `to_legacy_response()` 适配函数
- 旧模型类的字段在新模型中全部保留并扩展

---

## 四、LLM 驱动的抽取管线

### 4.1 策略抽象

```python
class ExtractionStrategy(ABC):
    @abstractmethod
    def extract_entities(self, text: str, context: Dict) -> List[Entity]: ...
    @abstractmethod
    def extract_relations(self, text: str, entities: List[Entity],
                          context: Dict) -> List[Relation]: ...
    @property
    @abstractmethod
    def strategy_name(self) -> str: ...
```

### 4.2 Regex 规则引擎（保留优化）

- 保留原有 `AUDIT_ENTITY_TYPES` 和 `RELATION_PATTERNS` 逻辑
- **新增**：否定词检测（"未"、"不存在"、"没有" → 降低 confidence 至 0）
- **新增**：实体别名归一化（"A集团有限公司" ↔ "A公司" 合并）
- 统一输出 Entity/Relation 模型

### 4.3 LLM 抽取器（核心新增）

- 基于 Ollama `qwen2.5:3b` 模型
- **实体抽取 Prompt**：定义 8 种审计实体类型，要求严格 JSON 输出
- **关系抽取 Prompt**：传入已识别实体列表 + 8 种审计关系类型，要求输出关系 JSON
- **容错机制**：JSON 解析失败 → 重试一次 → 降级为 Regex 结果

### 4.4 抽取管线编排

```
文本输入
  │
  ├── Phase 1: RegexExtractor 快速预抽取
  │     └── 输出: entities_regex + relations_regex
  │
  ├── Phase 2: LLMExtractor 精抽取 (use_llm=True)
  │     ├── Prompt: 传入文本 + regex 结果作为上下文参考
  │     ├── 输出: entities_llm + relations_llm
  │     └── 失败: 降级为 regex 结果
  │
  └── 合并去重: LLM 结果优先，regex 补充未覆盖的实体类型
       └── 缓存: 文本哈希 → 抽取结果（避免重复计算）
```

### 4.5 性能权衡

| 场景 | 策略 | 原因 |
|------|------|------|
| 短文本 (<500字) | LLM 直接抽取 | 延迟可接受，精度优先 |
| 中等文本 (500-2000字) | Regex 预抽取 + LLM 精炼 | 平衡速度与精度 |
| 长文本 (>2000字) | Regex 为主 + LLM 抽样验证 | 控制 token 成本 |
| 批量构建 (>50篇) | 合并提交 + 缓存 | 减少 API 调用次数 |

---

## 五、混合双模存储

### 5.1 存储后端抽象

```python
class StorageBackend(ABC):
    """统一存储接口：add/get/find/delete entity + add/get relation + path + count + export/import"""
```

### 5.2 三种后端

| 后端 | 适用场景 | 持久化 | 性能特征 |
|------|---------|--------|---------|
| InMemoryBackend | 开发调试、单元测试 | ❌ | O(1) 查找，最快 |
| JSONFileBackend | 小规模生产 (<5000 实体) | ✅ | 读快（内存缓存），写慢（全量序列化） |
| Neo4jBackend | 大规模生产 (>5000 实体) | ✅ | 图查询最优 |

**JSON 优化**：增量刷盘（30s 批次）+ 读写锁分离 + `shutil.copy` 自动备份
**Neo4j 优化**：UNWIND 批量写入 + 连接池 + Cypher `shortestPath` 原生算法

### 5.3 HybridBackend（核心创新）

```python
class HybridBackend(StorageBackend):
    AUTO_SWITCH_THRESHOLD = 5000  # 实体数超过阈值自动切换

    def add_entity(self, entity):
        result = self._active.add_entity(entity)
        self._maybe_switch()      # 写后检查阈值
        return result

    def _maybe_switch(self):
        count = self._active.count()
        if count["entities"] >= THRESHOLD:
            self._ensure_heavy()  # 惰性初始化 Neo4j + 数据同步
            self._active = self._heavy
        elif count["entities"] < THRESHOLD * 0.8:  # 滞回
            self._active = self._light
```

**滞回设计**：避免在阈值附近频繁切换（上切 5000，下切 4000）

---

## 六、查询、演进与集成

### 6.1 查询分析层

| 组件 | 功能 | 算法 |
|------|------|------|
| PathFinder | 双向 BFS 路径查找 | 从源头和目标同时搜索，加速 ~50% |
| SubgraphQuery | k-hop 子图扩展 | 按关系类型过滤的 BFS 扩展 |
| SimilarityCalculator | 多维度相似度 | Jaccard（标签）+ TF-IDF（属性）+ Adamic-Adar（结构） |
| Recommender | 多路召回推荐 | 标签共现 + 图结构邻居 + 语义相似（三路加权融合） |

### 6.2 自演进引擎

- **推理规则**：对称性 + 传递性 + 违规链组合 + 资金链路（4 条规则）
- **增量推理**：只对新增实体/关系推理，避免全量 O(n³)
- **质量评估**：完整性 + 关联度 + 置信度 + 活跃度（4 维度评分）
- **异常检测**：孤立节点、矛盾关系、循环引用、低置信度聚类

### 6.3 跨库集成（业务闭环核心）

```
案例库 (AuditKnowledgeBase)
  └─→ CASE 实体 + LLM 分析 → CASE-[涉及]→VIOLATION + CASE-[引用]→REGULATION

法规库 (AuditKnowledgeBase)
  └─→ REGULATION 实体 + LLM 分析 → REGULATION-[约束]→VIOLATION + 法规层级关系

规则库 (optimized_audit_rules_database)
  └─→ RULE 实体 → RULE-[适用]→VIOLATION + RULE-[依据]→REGULATION
```

**业务闭环数据流**：文档上传 → LLM 抽取 → 图谱分析（自动关联 + 资金追踪 + 推荐）→ 前端可视化

### 6.4 API 端点 (13+)

```
POST   /build              — 从文本/文档构建图谱
GET    /entities            — 分页列出实体
GET    /entities/:id        — 实体详情 + 关联关系
POST   /entities            — 创建实体
PUT    /entities/:id        — 更新实体
DELETE /entities/:id        — 删除实体
GET    /search              — 实体搜索
GET    /path                — 路径查找
GET    /subgraph            — 子图查询
GET    /recommend           — 推荐
POST   /evolution/infer     — 触发关系推理
GET    /quality             — 质量报告
POST   /integration/cases   — 案例库集成
POST   /integration/regulations — 法规库集成
GET    /export/:format      — 导出 (json/cytoscape/neo4j-cypher)
GET    /stats               — 统计信息
```

---

## 七、迁移策略

### 7.1 三阶段迁移

```
Phase 1 构建期: 新模块独立开发，旧代码不受影响
  ├── models.py + extraction/regex.py + storage/memory.py
  └── 全部通过单元测试

Phase 2 切换期: 新模块上线，旧代码通过适配器转发
  ├── engine.py + api/router.py 就绪
  ├── extraction/llm.py + storage/hybrid.py 就绪
  ├── 旧 API 端点路由重新指向新 api/router.py
  └── 旧全局函数保留签名，内部转发到新 Engine

Phase 3 清理期: 删除旧代码
  ├── 删除 app/services/knowledge_graph.py 等 7 个旧文件
  └── 更新所有旧 import 路径
```

### 7.2 兼容性保障

| 保障项 | 措施 |
|--------|------|
| 全局函数 | `get_knowledge_graph_service()` 保留，转发到新 Engine |
| API 路径 | `/api/v1/knowledge-graph/*` 不变 |
| 响应格式 | 通过 `to_legacy_response()` 适配器保证兼容 |
| 旧数据 | 自动从 `data/knowledge_graph.json` 迁移 |
| 导入路径 | `app/services/knowledge_graph.py` 改为重导出 |

### 7.3 风险缓解

| 风险 | 缓解 |
|------|------|
| LLM 抽取不稳定 | Regex fallback 始终在线 |
| Neo4j 连接失败 | HybridBackend 自动回退 JSON |
| API 兼容遗漏 | 全量 API 契约测试 + 响应快照对比 |
| 大数据迁移 | 分批迁移 + 可中断续传 |

---

## 八、测试策略

| 层级 | 覆盖范围 |
|------|---------|
| 单元测试 | models / extraction / storage / query / evolution / integration 全模块 |
| 集成测试 | extraction_pipeline (Regex→LLM 链路 + fallback) / hybrid_backend (切换 + 一致性) / engine (端到端) |
| API 契约测试 | 新旧 API 响应格式对比 / 边界情况（空图谱/大图谱/并发） |
| 性能测试 | 图谱构建 <30s (5000实体) / 路径查询 <1s (3-hop) |

---

## 九、成功标准

| 指标 | 当前值 | 目标值 | 测量方法 |
|------|:--:|:--:|---------|
| 实体识别准确率 | ~60% | ≥85% | 人工标注 200 条审计文本 F1 |
| 关系提取准确率 | ~45% | ≥75% | 同上 |
| 图谱构建速度 | ~45s | <30s | time 计时 |
| 代码重复度 | 4 套实现 | 1 套 | 删除重复代码行数 |
| API 端点数 | 6 | 13+ | 端点统计 |
| 前端可视化 | ❌ | ✅ Cytoscape | 功能验收 |
| 业务闭环 | ❌ | ✅ 法规-案例-违规自动关联 | 功能验收 |

---

## 十、技术依赖

| 依赖 | 用途 |
|------|------|
| Python ≥3.12 | 运行环境 |
| FastAPI | API 框架 |
| Ollama (qwen2.5:3b) | LLM 实体/关系抽取 |
| Neo4j ≥5.0 (可选) | 大规模图数据库 |
| neo4j-driver (可选) | Neo4j Python 驱动 |
| Pydantic | API 请求/响应模型校验 |
| pytest | 测试框架 |

---

*设计完成日期: 2026-05-10*