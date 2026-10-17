# 知识库生产就绪升级 — 设计规格

**日期:** 2026-07-02
**状态:** 已批准
**范围:** P0阻塞项 + P1体验提升（方案B：生产就绪升级）

---

## 1. 背景与问题

当前知识库系统存在以下关键问题：

| 编号 | 问题 | 严重度 | 影响 |
|------|------|--------|------|
| P0-1 | HashEmbedding无语义检索能力 | 阻塞 | 向量检索≈随机匹配，仅DB LIKE可用 |
| P0-2 | 知识数据未在启动时自动导入 | 阻塞 | 新部署环境DB为空，搜索无结果 |
| P0-3 | 两套检索逻辑并存(KnowledgeService vs app/knowledge/) | 高 | BM25+RRF混合检索未接入主链路 |
| P1-1 | 知识图谱问答(GraphReasoner)无UI | 中 | 6类审计问题智能回答能力闲置 |
| P1-2 | 批量上传按钮无功能 | 中 | 无法批量导入知识文档 |
| P1-3 | 分块策略未针对审计法规优化 | 中 | 法规条文被粗暴截断，检索精度低 |
| P1-4 | RAG回答未融合图谱证据 | 中 | 回答缺少法规/案例引用关联 |
| P1-5 | reranker未接入主检索链路 | 低 | top-k排序精度可进一步提升 |

## 2. 目标

1. 向量检索从"随机匹配"提升到"语义检索可用"
2. 服务启动即有知识数据可搜，无需手动导入
3. 统一检索链路：BM25+向量+RRF融合，替代旧双轨逻辑
4. 前端提供RAG智能问答界面，融合检索+图谱推理
5. 支持批量文件上传导入知识
6. 审计文档智能分块（法规按条文、案例按问题）

## 3. 非目标

- 不引入FAISS（继续使用ChromaDB，减少依赖）
- 不处理122MB资源收集目录Markdown（后续独立批次）
- 不引入额外的交叉编码器重排序模型（使用嵌入余弦距离做轻量rerank）
- 不做多跳推理（GraphReasoner能力已足够）

## 4. 架构设计

### 4.1 整体架构

```
API Layer (knowledge.py + knowledge_qa.py)
       │
       ▼
UnifiedKnowledgeService (统一入口)
       │
       ├─► HybridSearchEngine
       │     ├─ BM25Scorer (app/knowledge/ranker.py BM25)
       │     ├─ VectorSearch (ChromaDB + LocalEmbedder)
       │     ├─ RRFFusion (倒数排名融合, k=60)
       │     └─ SimpleReranker (余弦距离精排)
       │
       ├─ GraphQAEngine (app/core/graph_reasoner.py GraphReasoner)
       │     ├─ IntentDetect (6类正则模式)
       │     ├─ EntityLink (多策略匹配)
       │     └─ AnswerGen (按意图模板生成)
       │
       └─ DataLayer
             ├─ ChromaDB (向量索引, persist_dir=data/chroma_db)
             ├─ SQLite (knowledge_items表, Repository收口)
             └─ InMemoryKG (启动时从DB构建)
```

### 4.2 启动初始化流程

```
App startup (lifepsan)
       │
       ▼
KnowledgeInitializer.initialize()
       │
       ├─ 1. 检查DB中knowledge_items数量
       │     ├─ 为空 → 调用_load_seed_data()导入knowledge_base/*.json
       │     └─ 非空 → 跳过(保留用户数据)
       │
       ├─ 2. 初始化ChromaDB向量库
       │     ├─ LocalEmbedder可用 → 使用sentence-transformers
       │     └─ 不可用 → 降级HashEmbedding(日志警告)
       │
       ├─ 3. 同步向量索引（确保DB中每条记录都有向量）
       │
       └─ 4. 构建知识图谱(GraphBuilder.build_from_knowledge_base)
```

### 4.3 搜索流程（混合检索）

```
query → tokenize(jieba)
       │
       ├─► BM25检索 → bm25_ranked[]
       │
       ├─► 向量检索(ChromaDB) → vec_ranked[]
       │
       ├─► RRF融合(bm25*0.4 + vec*0.6) → fused[]
       │
       ├─► 轻量Reranker(余弦距离调整分数) → reranked[]
       │
       └─► 返回top_k结果(含score/source/bm25_score/vector_score)
```

### 4.4 问答流程

```
question
       │
       ├─► GraphReasoner.answer(question) → graph_result
       │     (intent, entity, answer, evidence, confidence)
       │
       ├─► HybridSearchEngine.search(question) → search_results
       │
       ├─► 证据融合: search_results + graph_result.evidence
       │
       ├─► Synthesizer.synthesize() → context
       │
       ├─► build_prompt(question, context) → messages
       │
       ├─► LLM.chat(messages) → llm_answer (若LLM可用)
       │     └─ LLM不可用 → 用graph_result.answer + 检索结果摘要
       │
       └─► 返回 {answer, sources, intent, entity, confidence}
```

## 5. 组件设计

### 5.1 LocalEmbedder（新增/修改）

**文件:** `app/knowledge/embedder.py`

**职责:** 提供真实语义嵌入能力

**设计:**
- 新增 `SentenceTransformerEmbedder` 类
- 模型: `paraphrase-multilingual-MiniLM-L12-v2`（384维，多语言，本地运行）
- 懒加载：首次调用时加载模型，避免启动阻塞
- 加载失败时所有embed调用抛异常，由上层降级到HashEmbedding
- 使用LRU缓存（复用现有CachedEmbedder包装）

**降级策略:**
1. 尝试加载sentence-transformers模型
2. 若sentence-transformers未安装 → 记录WARNING，降级HashEmbedding
3. 若模型下载失败 → 记录WARNING，降级HashEmbedding
4. HashEmbedding继续可用，保证搜索不崩溃

### 5.2 AuditChunker（增强）

**文件:** `app/knowledge/chunker.py`

**职责:** 审计文档智能分块

**新增策略:**
- 法规类：按"第X条"正则切分，每个条文一个chunk
- 案例类：按"主要问题/审计方法/法规依据"等段落切分
- 通用类：保留现有段落+滑动窗口策略
- chunk元数据增加：doc_type (regulation/case/method/issue/general), article_number

### 5.3 UnifiedRetriever（重构）

**文件:** `app/knowledge/retriever.py`

**职责:** 统一混合检索，接入主链路

**改动:**
- HybridRetriever.search() 增加RRF融合模式（已有，确认w_bm25=0.4, w_vector=0.6）
- 增加轻量rerank步骤：对top_k*2结果用query向量与chunk向量余弦距离调整分数
- 从KnowledgeService.search()中移除旧的_try_vector_search/_db_search双轨逻辑
- KnowledgeService.search() 改为委托UnifiedRetriever

### 5.4 KnowledgeInitializer（新建）

**文件:** `app/core/knowledge_init.py`

**职责:** 启动时自动初始化知识库

**方法:**
```python
class KnowledgeInitializer:
    async def initialize(self) -> dict:
        """返回初始化统计: {items_loaded, vectors_built, graph_entities, graph_relations}"""
        
    async def _load_seed_data(self, session) -> int:
        """从knowledge_base/*.json导入初始数据"""
        
    async def _ensure_vectors(self, session) -> int:
        """确保DB中所有条目都有向量索引"""
        
    def _build_graph(self, items) -> dict:
        """构建知识图谱"""
```

**JSON文件解析:**
- regulations.json: 数组，每项含 regulation_name/regulation_type/promulgation_authority/articles[]
- methods.json: 数组，每项含 method_name/category/description/steps
- cases.json: 数组，每项含 case_name/domain/issues/methods/regulations
- issues.json: 数组，每项含 issue_name/domain/description/risks/controls

### 5.5 KnowledgeQAService（新建）

**文件:** `app/services/knowledge_qa.py`

**职责:** RAG问答服务

**方法:**
```python
class KnowledgeQAService:
    async def answer(self, question: str, category: str | None = None, top_k: int = 5) -> QAResponse:
        """回答问题，融合检索+图谱"""
```

**QAResponse schema:**
```python
class QAResponse(BaseModel):
    answer: str                    # 最终回答
    sources: list[dict]            # 引用来源[id, title, score, snippet]
    intent: str                    # 识别的意图
    entity: str | None             # 链接到的实体
    confidence: float              # 置信度0-1
    graph_answer: str | None       # 图谱推理答案(若有)
    took_ms: int                   # 耗时
```

### 5.6 KnowledgeParser（新建）

**文件:** `app/services/knowledge_parser.py`

**职责:** 文件上传解析

**支持格式:**
- .txt: 纯文本
- .md: Markdown（移除markdown标记提取纯文本）
- .json: 结构化知识（与knowledge_base/*.json同格式）
- .pdf: 使用PyPDF2或pdfplumber提取文本（若库可用，否则提示）

**方法:**
```python
class KnowledgeParser:
    def parse_file(self, file_path: str, filename: str) -> list[dict]:
        """解析文件，返回标准条目列表[{title, content, category}]"""
```

### 5.7 API端点新增

**文件:** `app/api/knowledge.py`新增 + `app/api/knowledge_qa.py`新建

**新增端点:**

| 端点 | 方法 | 功能 | 认证 |
|------|------|------|------|
| `/knowledge/qa` | POST | RAG智能问答 | ✅ |
| `/knowledge/upload` | POST | 批量文件上传解析导入 | ✅ |
| `/knowledge/reindex` | POST | 重建向量索引（管理员） | ✅ |
| `/knowledge/init-status` | GET | 初始化状态检查 | ✅ |

### 5.8 前端改动

**KnowledgeBase.tsx增强:**
- 顶部增加RAG问答面板（折叠式，默认展开搜索区）
- 搜索区增加"AI问答"切换按钮
- 批量上传区域：拖拽+点击上传，支持多文件，显示解析进度
- 搜索结果增加score列和来源标签

**KnowledgeGraph.tsx增强:**
- 增加智能问答输入框（底部固定或侧边面板）
- 回答区域展示：答案文本 + 引用来源（可点击跳转到知识条目）+ 关联实体高亮
- 搜索图谱节点时高亮路径

## 6. 错误处理

| 场景 | 处理方式 |
|------|---------|
| sentence-transformers未安装 | WARNING日志 + HashEmbedding降级，搜索功能正常但无语义 |
| 模型下载失败 | WARNING日志 + HashEmbedding降级 |
| 知识库JSON文件缺失/损坏 | WARNING日志 + 跳过损坏文件，不阻止启动 |
| LLM服务不可用 | QA返回图谱推理答案+检索结果摘要，不报错 |
| ChromaDB初始化失败 | WARNING日志 + 纯BM25+DB搜索降级 |
| 文件上传格式不支持 | 返回400错误，提示支持的格式 |
| 向量同步部分失败 | 记录失败ID，继续处理其他条目 |

## 7. 配置项

在`app/core/config.py`中新增:

```python
# 知识库配置
KNOWLEDGE_AUTO_INIT: bool = True           # 启动时自动导入初始数据
KNOWLEDGE_EMBEDDING_MODEL: str = "paraphrase-multilingual-MiniLM-L12-v2"
KNOWLEDGE_USE_SEMANTIC_SEARCH: bool = True  # 是否使用语义检索(可关闭以强制关键词)
KNOWLEDGE_CHUNK_SIZE: int = 500             # 通用分块大小
KNOWLEDGE_CHUNK_OVERLAP: int = 50           # 分块重叠
KNOWLEDGE_TOP_K: int = 10                   # 默认返回结果数
KNOWLEDGE_RRF_K: int = 60                   # RRF融合参数k
KNOWLEDGE_BM25_WEIGHT: float = 0.4          # BM25权重
KNOWLEDGE_VECTOR_WEIGHT: float = 0.6        # 向量权重
```

## 8. 测试验证

### 8.1 后端验证
1. 启动服务后，GET /knowledge/categories返回total > 0
2. GET /knowledge/search?query=审计法 返回相关结果，took_ms < 1000
3. POST /knowledge/qa {"question": "什么是小金库"} 返回结构化回答
4. POST /knowledge/upload 上传txt/md文件成功导入
5. GET /graph/stats 返回entities > 0
6. GET /knowledge/init-status 返回initialized=true

### 8.2 前端验证
1. 知识库页面加载后列表有数据（非空）
2. 搜索"审计法"返回相关法规条目
3. AI问答面板输入问题能得到回答
4. 批量上传文件后列表刷新显示新条目
5. 知识图谱页面能看到节点，问答面板可交互

### 8.3 降级验证
1. 卸载sentence-transformers后重启，搜索仍可工作（HashEmbedding降级）
2. 关闭LLM服务后，QA仍返回图谱推理答案
3. 删除ChromaDB目录后重启，向量库自动重建

## 9. 文件变更清单

### 新建文件
| 文件 | 用途 |
|------|------|
| `app/core/knowledge_init.py` | 启动自动初始化 |
| `app/services/knowledge_qa.py` | RAG问答服务 |
| `app/services/knowledge_parser.py` | 文件上传解析 |
| `app/api/knowledge_qa.py` | 问答+上传API |

### 修改文件
| 文件 | 改动 |
|------|------|
| `app/knowledge/embedder.py` | 新增SentenceTransformerEmbedder |
| `app/knowledge/chunker.py` | 新增AuditChunker审计文档分块 |
| `app/knowledge/retriever.py` | HybridRetriever增强rerank |
| `app/services/knowledge_service.py` | search()委托UnifiedRetriever，移除旧双轨 |
| `app/infrastructure/vector/store.py` | 支持注入真实embedding_fn |
| `app/core/config.py` | 新增知识库配置项 |
| `app/core/container.py` | 注册KnowledgeInitializer、KnowledgeQAService |
| `app/main.py` (lifespan) | 启动时调用KnowledgeInitializer |
| `app/api/knowledge.py` | 增加reindex/init-status端点，注册新路由 |
| `app/api/v1/router.py` | 注册knowledge_qa和knowledge_bulk路由 |
| `frontend/src/api/knowledge.ts` | 新增qa/upload/reindex API方法 |
| `frontend/src/modules/knowledge/pages/KnowledgeBase.tsx` | 问答面板+批量上传 |
| `frontend/src/modules/knowledge/pages/KnowledgeGraph.tsx` | 智能问答面板 |
