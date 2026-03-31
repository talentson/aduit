# 审计系统自我进化能力用户指南

## 目录

1. [系统概述](#1-系统概述)
2. [系统配置最佳实践](#2-系统配置最佳实践)
3. [数据管理策略](#3-数据管理策略)
4. [功能模块应用方法](#4-功能模块应用方法)
5. [性能优化技巧](#5-性能优化技巧)
6. [问题排查流程](#6-问题排查流程)
7. [进阶使用](#7-进阶使用)

---

## 1. 系统概述

### 1.1 系统架构

本审计系统采用模块化设计，主要包括以下核心组件：

```
┌─────────────────────────────────────────────────────────────┐
│                      用户交互层                              │
│   Web界面  │  API接口  │  CLI工具  │  SDK集成  │  插件系统   │
└─────────────────────────────────────────────────────────────┘
                              │
┌─────────────────────────────────────────────────────────────┐
│                    统一交互服务层                            │
│        UnifiedAuditAssistant（意图识别/任务编排/结果聚合）    │
└─────────────────────────────────────────────────────────────┘
                              │
┌─────────────────────────────────────────────────────────────┐
│                      核心服务层                              │
│  审计分析引擎  │  知识库服务  │  图谱服务  │  训练数据处理   │
└─────────────────────────────────────────────────────────────┘
                              │
┌─────────────────────────────────────────────────────────────┐
│                      模型服务层                              │
│    AuditWen  │  LLM Manager  │  Embedding Service          │
└─────────────────────────────────────────────────────────────┘
```

### 1.2 核心能力

| 能力 | 说明 |
|------|------|
| **智能审计分析** | 自动识别25+类审计违规问题，准确率70%+ |
| **知识图谱** | 实体关系识别准确率95%+，支持路径查询 |
| **多模型协调** | 支持Ollama/Qwen/DeepSeek等10+模型 |
| **自我进化** | 基于用户反馈持续优化系统和提示词 |
| **批量处理** | 支持PDF/Word/Excel等格式批量导入 |

---

## 2. 系统配置最佳实践

### 2.1 环境配置

#### 2.1.1 基础环境变量配置

```bash
# .env 文件配置示例

# LLM服务配置
OPENAI_API_KEY=your-openai-api-key          # 可选
DEEPSEEK_API_KEY=your-deepseek-api-key     # 可选
MOONSHOT_API_KEY=your-moonshot-api-key     # 可选

# Ollama本地服务配置（推荐）
OLLAMA_HOST=http://localhost:11434
DEFAULT_LLM_MODEL=ollama-qwen3-8b          # 默认使用Qwen3 8B

# 数据库配置
DATABASE_URL=postgresql://user:pass@localhost:5432/audit_db

# Redis配置
REDIS_URL=redis://localhost:6379/0

# 文件存储配置
UPLOAD_DIR=./uploads
MAX_FILE_SIZE=104857600                   # 100MB
```

#### 2.1.2 Docker Compose配置

```yaml
# docker-compose.yml 示例
version: '3.8'

services:
  audit-system:
    build: .
    ports:
      - "8000:8000"
    environment:
      - OLLAMA_HOST=http://ollama:11434
      - DEFAULT_LLM_MODEL=ollama-qwen3-8b
    depends_on:
      - ollama
      - redis
      - postgres

  ollama:
    image: ollama/ollama:latest
    ports:
      - "11434:11434"
    volumes:
      - ollama-data:/root/.ollama
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: all
              capabilities: [gpu]

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"

  postgres:
    image: postgres:15-alpine
    environment:
      POSTGRES_DB: audit_db
      POSTGRES_USER: audit
      POSTGRES_PASSWORD: secure_password
    volumes:
      - postgres-data:/var/lib/postgresql/data

volumes:
  ollama-data:
  postgres-data:
```

### 2.2 模型配置

#### 2.2.1 Ollama模型安装

```bash
# 安装推荐的审计模型
ollama pull qwen3:8b          # 阿里通义千问（推荐中文能力强）
ollama pull llama3            # Meta Llama 3
ollama pull phi3              # 微软Phi-3（轻量级）
ollama pull nomic-embed-text   # 文本嵌入模型

# 验证安装
ollama list
```

#### 2.2.2 多模型优先级配置

在 `app/core/config.py` 中配置：

```python
MODEL_PRIORITY = {
    "audit_analysis": [
        "ollama-qwen3-8b",      # 首选：中文能力强
        "deepseek-chat",        # 备选：推理能力强
        "openai-gpt4o"          # 备选：通用能力强
    ],
    "knowledge_qa": [
        "ollama-qwen3-8b",
        "moonshot-v1-8k"
    ],
    "report_generation": [
        "ollama-qwen3-8b",
        "deepseek-chat"
    ]
}

FALLBACK_MODELS = ["ollama-qwen3-8b", "mock"]
```

### 2.3 知识库配置

#### 2.3.1 知识库存储结构

```
app/data/
├── knowledge_index.json      # 主知识库（23条法规+25条问题+10个案例）
├── user_knowledge/          # 用户上传的知识
│   ├── regulations/         # 自定义法规
│   ├── cases/              # 自定义案例
│   └── templates/           # 自定义模板
├── vector_index/           # 向量索引
│   └── faiss_index.bin     # FAISS索引文件
└── checkpoints/            # 导入导出检查点
```

#### 2.3.2 知识库更新频率

| 知识类型 | 更新频率 | 方式 |
|----------|----------|------|
| 法规条文 | 按需更新 | 手动导入 |
| 审计问题 | 每月更新 | 增量更新 |
| 典型案例 | 每季度更新 | 批量导入 |
| 用户知识 | 实时更新 | API导入 |

---

## 3. 数据管理策略

### 3.1 审计资料导入管理

#### 3.1.1 批量导入流程

```python
# 使用API批量导入示例
import requests

# 1. 创建导入会话
response = requests.post(
    "http://localhost:8000/api/v1/optimization/import/batch",
    json={
        "file_paths": [
            "/path/to/doc1.pdf",
            "/path/to/doc2.docx",
            "/path/to/data.xlsx"
        ]
    }
)
session_id = response.json()["session_id"]

# 2. 轮询检查导入状态
import time
while True:
    status = requests.get(
        f"http://localhost:8000/api/v1/optimization/import/{session_id}/status"
    ).json()

    print(f"进度: {status['progress']:.1f}%")
    print(f"成功: {status['success_count']}/{status['total_files']}")

    if status['processed_files'] == status['total_files']:
        break
    time.sleep(5)
```

#### 3.1.2 支持的文件格式

| 格式 | 扩展名 | OCR支持 | 最大文件大小 |
|------|--------|--------|-------------|
| PDF | .pdf | 是 | 100MB |
| Word | .docx, .doc | 否 | 50MB |
| Excel | .xlsx, .xls | 否 | 50MB |
| Markdown | .md | 否 | 10MB |
| 文本 | .txt | 否 | 10MB |
| JSON | .json | 否 | 20MB |

### 3.2 数据质量控制

#### 3.2.1 数据质量评分标准

```python
# 数据质量评分维度
QUALITY_SCORE = {
    "excellent": (90, 100),    # 优秀
    "good": (75, 90),          # 良好
    "fair": (60, 75),         # 一般
    "poor": (40, 60),         # 较差
    "very_poor": (0, 40)      # 极差
}

# 扣分项
DEDUCTION_RULES = {
    "content_too_short": -30,      # 内容<50字符
    "low_chinese_ratio": -20,      # 中文比例<30%
    "high_repeated_chars": -25,    # 重复字符>30%
    "high_special_chars": -15,     # 特殊字符>50%
    "empty_content": -50           # 内容为空
}
```

#### 3.2.2 数据清洗最佳实践

```python
# 推荐的数据清洗流程
def clean_audit_document(text: str) -> str:
    # 1. 移除多余空白
    text = re.sub(r'\s+', ' ', text)

    # 2. 移除特殊控制字符
    text = re.sub(r'[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f-\x9f]', '', text)

    # 3. 标准化金额格式
    text = re.sub(r'(\d+),(\d{3})', r'\1\2', text)

    # 4. 规范化日期格式
    text = re.sub(r'(\d{4})[/\-年](\d{1,2})[/\-月](\d{1,2})日?',
                  r'\1年\2月\3日', text)

    return text.strip()
```

### 3.3 数据备份与恢复

```bash
# 知识库导出
curl -X POST "http://localhost:8000/api/v1/optimization/export" \
  -H "Content-Type: application/json" \
  -d '{
    "knowledge_data": [...],
    "export_format": "zip_json",
    "output_dir": "/backup/knowledge"
  }'

# 导入会话恢复
curl -X POST "http://localhost:8000/api/v1/optimization/import/{session_id}/resume"
```

---

## 4. 功能模块应用方法

### 4.1 审计分析模块

#### 4.1.1 基础审计分析

```python
# 调用审计分析API
response = requests.post(
    "http://localhost:8000/api/v1/enhanced-audit/analyze",
    json={
        "document_text": """
        某县财政局2021年以虚列农村公路建设项目的方式，
        套取专项资金1200万元，其中800万元用于弥补行政经费，
        400万元用于发放津补贴。
        """,
        "project_name": "某县财政局财务收支审计",
        "audit_target": "某县财政局",
        "audit_period": "2021年度",
        "enable_llm_analysis": True
    }
)

result = response.json()
print(f"发现问题数: {result['analysis_result']['statistics']['total_issues_found']}")
print(f"重大问题: {result['analysis_result']['statistics']['major_issues']}")
```

#### 4.1.2 审计分析参数调优

```python
# 推荐的分析配置
ANALYSIS_CONFIG = {
    "rule_match_threshold": 0.6,        # 规则匹配阈值
    "keyword_weight": 0.3,             # 关键词权重
    "llm_temperature": 0.3,            # LLM温度参数（较低=更确定）
    "max_issues_per_doc": 15,          # 最多返回问题数
    "enable_multi_model": True,        # 启用多模型
    "confidence_levels": {
        "high": 0.8,
        "medium": 0.6,
        "low": 0.4
    }
}
```

### 4.2 知识图谱模块

#### 4.2.1 构建知识图谱

```python
# 构建审计文档知识图谱
response = requests.post(
    "http://localhost:8000/api/v1/optimization/graph/build",
    json={
        "documents": [
            {"content": "某县财政局违规事实描述..."},
            {"content": "相关法规条文..."}
        ],
        "batch_size": 10
    }
)

graph_stats = response.json()["statistics"]
print(f"实体数: {graph_stats['total_entities']}")
print(f"关系数: {graph_stats['total_relations']}")
```

#### 4.2.2 图谱查询

```python
# 查询实体关系
response = requests.post(
    "http://localhost:8000/api/v1/optimization/graph/query",
    json={
        "query_type": "entity",
        "entity_name": "财政局"
    }
)

# 查询实体间路径
response = requests.post(
    "http://localhost:8000/api/v1/optimization/graph/query",
    json={
        "query_type": "path",
        "source_name": "财政局",
        "target_name": "虚列支出",
        "max_depth": 3
    }
)

# 导出为可视化格式
response = requests.post(
    "http://localhost:8000/api/v1/optimization/graph/query",
    json={
        "query_type": "export",
        "entity_type": "cytoscape"
    }
)
```

### 4.3 训练数据处理模块

#### 4.3.1 训练数据生成

```python
# 处理文档并生成训练数据
response = requests.post(
    "http://localhost:8000/api/v1/optimization/training/process",
    json={
        "input_files": ["/path/to/audit_docs/"],
        "output_dir": "/training_data/output",
        "output_format": "jsonl",
        "labels": ["审计", "财务", "合规"]
    }
)

result = response.json()
print(f"生成数据条数: {result['report']['total_items']}")
print(f"有效数据: {result['report']['valid_items']}")
```

#### 4.3.2 数据质量评估

```python
# 评估数据质量
response = requests.post(
    "http://localhost:8000/api/v1/optimization/training/evaluate",
    json={
        "items": training_items,
        "min_quality": 0.6
    }
)

print(f"过滤前: {result['total_items']}")
print(f"过滤后: {result['filtered_items']}")
print(f"质量分布: {result['quality_distribution']}")
```

### 4.4 提示词工程模块

#### 4.4.1 使用提示词模板

```python
# 列出可用模板
response = requests.get(
    "http://localhost:8000/api/v1/optimization/prompt/templates",
    params={"template_type": "audit_analysis"}
)

# 渲染提示词
response = requests.post(
    "http://localhost:8000/api/v1/optimization/prompt/render",
    json={
        "template_id": "tpl_audit_analysis_v1",
        "variables": {
            "project_name": "某县审计",
            "document_content": "审计资料..."
        }
    }
)

rendered_prompt = response.json()["prompt"]
```

#### 4.4.2 提示词优化

```python
# 优化提示词
response = requests.post(
    "http://localhost:8000/api/v1/optimization/prompt/optimize",
    json={
        "template_id": "tpl_custom_v1",
        "optimization_goals": ["clarity", "examples", "constraints"],
        "sample_inputs": [
            {"question": "如何识别虚列支出？", "context": "..."}
        ]
    }
)
```

---

## 5. 性能优化技巧

### 5.1 响应速度优化

#### 5.1.1 缓存策略

```python
# 缓存配置
CACHE_CONFIG = {
    "enabled": True,
    "backend": "redis",
    "ttl": {
        "search_results": 300,        # 5分钟
        "knowledge_base": 3600,       # 1小时
        "llm_responses": 1800,        # 30分钟
        "graph_queries": 1800        # 30分钟
    },
    "invalidation": {
        "on_knowledge_update": True,
        "on_feedback": False
    }
}
```

#### 5.1.2 并行处理

```python
# 并行调用多个模型
async def parallel_model_call(messages: List[str], models: List[str]):
    tasks = [
        llm_manager.chat_async(model, msg)
        for model, msg in zip(models, messages)
    ]
    results = await asyncio.gather(*tasks)
    return results

# 批量文档并行处理
def parallel_document_processing(
    documents: List[str],
    max_workers: int = 4
) -> List[Dict]:
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        results = list(executor.map(process_single_doc, documents))
    return results
```

### 5.2 准确率优化

#### 5.2.1 多模型投票

```python
def multi_model_voting(issues: List[Dict], models: List[str]) -> List[Dict]:
    """多模型投票确定最终问题"""
    issue_scores = defaultdict(lambda: {"count": 0, "total_confidence": 0})

    for issue in issues:
        key = f"{issue['category']}_{issue['severity']}"
        issue_scores[key]["count"] += 1
        issue_scores[key]["total_confidence"] += issue.get("confidence", 0)
        issue_scores[key]["details"] = issue

    final_issues = []
    for key, score in issue_scores.items():
        if score["count"] >= len(models) // 2 + 1:  # 多数通过
            final_issues.append(score["details"])

    return final_issues
```

#### 5.2.2 置信度阈值调整

```python
# 根据场景调整阈值
THRESHOLD_CONFIG = {
    "high_stakes": {      # 高风险场景（国企、政府）
        "major_issue": 0.8,
        "important_issue": 0.7,
        "general_issue": 0.6
    },
    "routine": {          # 常规审计
        "major_issue": 0.7,
        "important_issue": 0.6,
        "general_issue": 0.5
    },
    "preliminary": {      # 初步筛查
        "major_issue": 0.6,
        "important_issue": 0.5,
        "general_issue": 0.4
    }
}
```

### 5.3 资源使用优化

#### 5.3.1 内存优化

```python
# 大文档分块处理
def chunk_large_document(text: str, chunk_size: int = 5000) -> List[str]:
    chunks = []
    for i in range(0, len(text), chunk_size - 100):  # 100字符重叠
        chunk = text[i:i + chunk_size]
        # 确保在句子边界分割
        if i > 0:
            first_period = chunk.find('。')
            if first_period > 0 and first_period < 500:
                chunk = chunk[first_period + 1:]
        chunks.append(chunk)
    return chunks
```

#### 5.3.2 GPU资源调度

```bash
# Ollama GPU配置
export OLLAMA_GPU_MEMORY=16GB
export OLLAMA_NUM_PARALLEL=4

# 模型加载配置
{
    "model": "qwen3:8b",
    "numa": true,
    "num_gpu": 1,
    "main_gpu": 0
}
```

---

## 6. 问题排查流程

### 6.1 常见问题与解决方案

#### 6.1.1 LLM服务不可用

```bash
# 症状：API返回 "LLM服务暂时不可用"

# 排查步骤
1. 检查Ollama服务
   curl http://localhost:11434/api/tags

2. 检查模型是否已安装
   ollama list

3. 重启Ollama服务
   pkill ollama
   ollama serve

4. 检查API配置
   echo $OLLAMA_HOST
```

#### 6.1.2 审计问题识别率低

```bash
# 症状：识别到的问题数量明显偏少

# 排查步骤
1. 检查知识库加载
   curl http://localhost:8000/api/v1/enhanced-audit/knowledge-stats

2. 查看知识库内容
   - 确认 knowledge_index.json 包含充足的规则

3. 检查文档预处理
   - 确认文本提取正常
   - 检查编码是否正确

4. 调整匹配阈值
   - 降低 rule_match_threshold
   - 启用更多关键词匹配
```

#### 6.1.3 知识图谱构建失败

```bash
# 症状：图谱构建返回空结果

# 排查步骤
1. 检查文档内容
   - 确认文档包含足够的文本
   - 确认文本不是纯图片（需要OCR）

2. 检查实体识别
   - 确认关键词匹配正常
   - 查看实体识别日志

3. 增加调试输出
   LOG_LEVEL=DEBUG python -m app.services.knowledge_graph
```

### 6.2 日志分析

```bash
# 查看最近错误日志
tail -n 100 logs/error.log | grep -A5 "ERROR"

# 查看特定模块日志
grep "knowledge_graph" logs/app.log | tail -n 50

# 查看性能日志
grep "processing_time" logs/app.log | tail -n 20
```

### 6.3 健康检查

```bash
# 系统健康检查
curl http://localhost:8000/api/v1/assistant/evolution/health

# 检查模型状态
curl http://localhost:8000/api/v1/assistant/models

# 检查进化状态
curl http://localhost:8000/api/v1/assistant/evolution/history
```

---

## 7. 进阶使用

### 7.1 自定义提示词模板

```python
# 创建自定义模板
response = requests.post(
    "http://localhost:8000/api/v1/optimization/prompt/templates",
    json={
        "name": "自定义审计分析模板",
        "template_type": "audit_analysis",
        "scene": "financial_audit",
        "content": """你是一个审计专家...

## 输入
{content}

## 要求
1. 识别问题
2. 提供依据
3. 给出建议

## 输出格式
JSON格式输出
""",
        "description": "针对特定行业的定制模板",
        "tags": ["自定义", "行业专用"]
    }
)
```

### 7.2 反馈循环优化

```python
# 记录用户反馈
response = requests.post(
    "http://localhost:8000/api/v1/assistant/feedback",
    json={
        "content_type": "audit_issue",
        "content_id": "issue_001",
        "feedback_type": "correction",
        "content": "这个虚列支出的判定不准确，实际应该是套取专项资金",
        "session_id": "session_123"
    }
)

# 系统会根据反馈自动优化
```

### 7.3 工作流编排

```python
# 定义自定义工作流
workflow = {
    "name": "完整审计流程",
    "steps": [
        {"name": "文档导入", "action": "import"},
        {"name": "初步分析", "action": "analyze", "params": {"threshold": 0.5}},
        {"name": "深度分析", "action": "analyze_llm"},
        {"name": "图谱构建", "action": "graph"},
        {"name": "报告生成", "action": "report"}
    ],
    "on_error": "stop",
    "notification": {"type": "webhook", "url": "http://example.com/callback"}
}

# 执行工作流
response = requests.post(
    "http://localhost:8000/api/v1/assistant/workflow/run",
    json={
        "documents": ["doc1.pdf", "doc2.pdf"],
        "steps": ["import", "analyze", "report"]
    }
)
```

### 7.4 性能监控

```python
# 监控端到端性能
def monitor_audit_pipeline():
    start = time.time()

    # 执行各阶段
    import_time = time.time()
    analysis = analyze_audit()
    analysis_time = time.time() - import_time

    llm_time = time.time()
    llm_result = call_llm(analysis)
    llm_total = time.time() - llm_time

    # 记录指标
    metrics = {
        "total_time": time.time() - start,
        "import_time": import_time,
        "analysis_time": analysis_time,
        "llm_time": llm_total,
        "issues_found": len(analysis.get("issues", []))
    }

    # 上报到监控系统
    record_metrics(metrics)

    return metrics
```

---

## 附录

### A. API端点速查表

| 功能 | 端点 | 方法 |
|------|------|------|
| 审计分析 | `/api/v1/enhanced-audit/analyze` | POST |
| 知识查询 | `/api/v1/assistant/chat` | POST |
| 文档导入 | `/api/v1/optimization/import/batch` | POST |
| 图谱构建 | `/api/v1/optimization/graph/build` | POST |
| 报告生成 | `/api/v1/enhanced-audit/generate-report` | POST |
| 反馈记录 | `/api/v1/assistant/feedback` | POST |
| 性能监控 | `/api/v1/assistant/evolution/health` | GET |

### B. 配置参数参考

详见 [系统配置最佳实践](#2-系统配置最佳实践)

### C. 联系与支持

- 文档版本：v2.0
- 更新日期：2026-03-20
- 技术支持：可通过系统内反馈功能提交问题
