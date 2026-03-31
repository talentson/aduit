# AuditWen AI模块API使用文档

## 概述

本文档描述基于AuditWen论文(arXiv:2410.10873v1)实现的AI模块REST API接口。

**基础路径**: `/api/v1/ai`

## API响应格式

### 成功响应
```json
{
  "success": true,
  "data": { ... },
  "timestamp": "2026-03-30T12:00:00Z"
}
```

### 错误响应
```json
{
  "success": false,
  "data": null,
  "error": {
    "code": "NER_001",
    "message": "文本输入为空"
  },
  "timestamp": "2026-03-30T12:00:00Z"
}
```

---

## 1. NER实体识别API

### 1.1 单文本实体识别

**端点**: `POST /api/v1/ai/ner/recognize`

**请求体**:
```json
{
  "text": "某公司存在套取资金问题，违反了《中华人民共和国审计法》的规定。",
  "use_ml_fallback": false
}
```

**响应示例**:
```json
{
  "success": true,
  "data": {
    "entities": [
      {
        "text": "套取资金",
        "entity_type": "audit-issue",
        "entity_type_name": "审计问题",
        "start_pos": 5,
        "end_pos": 9,
        "confidence": 0.85,
        "source": "rule-based"
      }
    ],
    "statistics": {
      "total": 1,
      "by_type": {
        "audit-issue": 1,
        "audit-basis": 0,
        "audit-organization": 0
      }
    },
    "input_length": 42
  }
}
```

### 1.2 批量实体识别

**端点**: `POST /api/v1/ai/ner/batch`

**请求体**:
```json
{
  "texts": [
    "某公司存在套取资金问题。",
    "违反了《中华人民共和国审计法》的规定。"
  ],
  "use_ml_fallback": false
}
```

### 1.3 获取支持的实体类型

**端点**: `GET /api/v1/ai/ner/entity-types`

**响应示例**:
```json
{
  "success": true,
  "data": {
    "entity_types": [
      {
        "type": "audit-issue",
        "name": "审计问题",
        "description": "表达审计疑点的词语或短语"
      },
      {
        "type": "audit-basis",
        "name": "审计依据",
        "description": "表达法律法规的名称"
      },
      {
        "type": "audit-organization",
        "name": "审计对象",
        "description": "被审计单位实体"
      }
    ]
  }
}
```

**错误码**:
| 错误码 | 描述 |
|--------|------|
| NER_001 | 文本输入为空 |
| NER_002 | 实体识别失败 |
| NER_003 | 文本列表为空 |
| NER_004 | 文本数量超过限制(最大100条) |

---

## 2. 关系分类API

### 2.1 单关系分类

**端点**: `POST /api/v1/ai/relation/classify`

**请求体**:
```json
{
  "entity1": {
    "text": "套取资金",
    "entity_type": "audit-issue",
    "start_pos": 5,
    "end_pos": 9
  },
  "entity2": {
    "text": "《中华人民共和国审计法》",
    "entity_type": "audit-basis",
    "start_pos": 15,
    "end_pos": 29
  },
  "context": "某公司套取资金，违反了《中华人民共和国审计法》的规定。"
}
```

**响应示例**:
```json
{
  "success": true,
  "data": {
    "relation": {
      "subject": {"text": "套取资金", "type": "audit-issue"},
      "predicate": "law_of_audit",
      "predicate_name": "法律依据关联",
      "object": {"text": "《中华人民共和国审计法》", "type": "audit-basis"},
      "confidence": 0.75,
      "evidence": "套取资金，违反了《"
    }
  }
}
```

### 2.2 批量关系分类

**端点**: `POST /api/v1/ai/relation/classify-batch`

### 2.3 获取支持的关系类型

**端点**: `GET /api/v1/ai/relation/relation-types`

**支持的7种关系类型**:

| 关系类型 | 显示名称 | 描述 |
|----------|----------|------|
| fraud_of_audit | 欺诈手段关联 | 审计项目与欺诈手段 |
| item_of_audit | 审计科目关联 | 审计项目与具体审计科目 |
| law_of_audit | 法律依据关联 | 审计问题与适用法律 |
| method_of_audit | 审计方法关联 | 审计项目与审计方法 |
| org_of_audit | 被审计单位关联 | 审计项目与被审计单位 |
| achievement_of_audit | 审计成果关联 | 审计项目与审计成果 |
| included_domain | 所属领域关联 | 审计项目与所属领域 |

---

## 3. 法律推荐API

### 3.1 法律推荐

**端点**: `POST /api/v1/ai/legal/recommend`

**请求体**:
```json
{
  "audit_issue": {
    "description": "某公司存在套取专项资金的财务问题",
    "issue_type": "财务问题",
    "severity": "重要",
    "involved_parties": ["某公司"],
    "monetary_amount": 1000000.0
  },
  "top_k": 3,
  "include_penalty": true
}
```

**响应示例**:
```json
{
  "success": true,
  "data": {
    "audit_issue": {
      "description": "某公司存在套取专项资金的财务问题",
      "type": "财务问题",
      "severity": "重要"
    },
    "recommended_laws": [
      {
        "law_name": "会计法",
        "article": "相关条款",
        "content": "推荐适用: 会计法",
        "category": "财务法规",
        "similarity_score": 0.2,
        "keywords_matched": ["财务"],
        "applicability_score": 0.5
      }
    ],
    "penalty_guidance": {
      "severity": "重要",
      "emphasis": "应当追究行政责任",
      "applicable_laws": [],
      "possible_consequences": ["责令改正", "处以罚款"]
    },
    "total_candidates": 3
  }
}
```

### 3.2 支持的问题类型

**端点**: `GET /api/v1/ai/legal/issue-types`

支持的11种问题类型: 财务问题、合规问题、管理问题、质量问题、效率问题、廉政问题、环境问题、安全问题、采购问题、税务问题、土地问题、其他问题

---

## 4. 问题摘要API

### 4.1 生成问题摘要

**端点**: `POST /api/v1/ai/issue/summarize`

**请求体**:
```json
{
  "case_description": "审计发现某公司在2023年度存在套取专项资金的问题，涉及金额约500万元。",
  "context": null
}
```

**响应示例**:
```json
{
  "success": true,
  "data": {
    "issue_summary": "审计发现某公司在2023年度存在套取专项资金的问题，涉及金额约500万元。",
    "issue_type": "财务问题",
    "severity": "重要",
    "involved_subjects": ["某公司"],
    "legal_bases": [],
    "monetary_impact": "500.00万元",
    "time_scope": "2023年",
    "key_facts": ["存在套取专项资金的问题", "涉及金额约500万元"],
    "audit_recommendations": "建议加强财务管理和内部会计控制，完善财务制度，规范会计核算行为。"
  }
}
```

### 4.2 批量问题摘要

**端点**: `POST /api/v1/ai/issue/summarize-batch`

---

## 5. 报告生成API

### 5.1 生成审计报告

**端点**: `POST /api/v1/ai/report/generate`

**请求体**:
```json
{
  "workpaper_data": {
    "project_name": "2023年度财务审计",
    "audit_target": "某公司",
    "audit_period": "2023年1-12月",
    "findings": [
      {
        "description": "套取专项资金",
        "severity": "重大",
        "category": "财务问题"
      }
    ]
  },
  "report_type": "financial",
  "output_format": "json"
}
```

**支持的报告类型**:
- `economic_responsibility`: 领导干部经济责任审计报告
- `financial`: 财务收支审计报告
- `project`: 建设项目审计报告
- `special`: 专项审计调查报告

### 5.2 合并工作底稿

**端点**: `POST /api/v1/ai/report/merge`

**请求体**:
```json
{
  "workpapers": [...],
  "merge_type": "by_issue",
  "report_type": "financial"
}
```

**合并类型**:
- `by_issue`: 按问题类型合并
- `by_org`: 按单位合并
- `by_time`: 按时间合并

---

## 6. 基准测试API

### 6.1 获取支持的测试任务

**端点**: `GET /api/v1/ai/benchmark/tasks`

**响应示例**:
```json
{
  "success": true,
  "data": {
    "tasks": [
      {"type": "audit_ner", "name": "审计命名实体识别", "metrics": ["entity_f1", "accuracy", "missing"]},
      {"type": "relation_classification", "name": "关系分类", "metrics": ["accuracy", "f1", "missing"]},
      {"type": "audit_issue_summary", "name": "审计问题摘要", "metrics": ["rouge_1", "rouge_2", "rouge_l", "bert_score"]}
    ]
  }
}
```

### 6.2 执行基准测试

**端点**: `POST /api/v1/ai/benchmark/run`

**请求体**:
```json
{
  "task_type": "audit_ner",
  "test_data": {
    "predictions": ["entity1", "entity2"],
    "references": ["entity1", "entity3"]
  }
}
```

### 6.3 获取支持的评估指标

**端点**: `GET /api/v1/ai/benchmark/metrics`

**支持的评估指标**:
- `accuracy`: 准确率
- `f1`: F1分数
- `entity_f1`: 实体F1分数
- `precision`: 精确率
- `recall`: 召回率
- `missing`: 缺失率
- `rouge_1/2/l`: ROUGE分数
- `bert_score`: BERTScore
- `bart_score`: BARTScore

---

## 错误码说明

### NER模块错误码
| 错误码 | 描述 |
|--------|------|
| NER_001 | 文本输入为空 |
| NER_002 | 实体识别失败 |
| NER_003 | 文本列表为空 |
| NER_004 | 文本数量超过限制 |

### Relation模块错误码
| 错误码 | 描述 |
|--------|------|
| REL_001 | 关系分类失败 |
| REL_002 | 实体数量不足 |
| REL_003 | 批量关系分类失败 |

### Legal模块错误码
| 错误码 | 描述 |
|--------|------|
| LEGAL_001 | 法律推荐失败 |
| LEGAL_002 | 问题数量超过限制 |

### Issue模块错误码
| 错误码 | 描述 |
|--------|------|
| ISSUE_001 | 案例描述为空 |
| ISSUE_002 | 问题摘要生成失败 |

### Report模块错误码
| 错误码 | 描述 |
|--------|------|
| REPORT_001 | 报告生成失败 |
| REPORT_002 | 工作底稿合并失败 |

### Benchmark模块错误码
| 错误码 | 描述 |
|--------|------|
| BENCH_001 | 不支持的任务类型 |
| BENCH_002 | 基准测试执行失败 |

---

## 使用示例

### cURL示例

```bash
# NER实体识别
curl -X POST http://localhost:8000/api/v1/ai/ner/recognize \
  -H "Content-Type: application/json" \
  -d '{"text": "某公司存在套取资金问题"}'

# 关系分类
curl -X POST http://localhost:8000/api/v1/ai/relation/classify \
  -H "Content-Type: application/json" \
  -d '{"entity1": {...}, "entity2": {...}, "context": "..."}'

# 法律推荐
curl -X POST http://localhost:8000/api/v1/ai/legal/recommend \
  -H "Content-Type: application/json" \
  -d '{"audit_issue": {...}, "top_k": 3}'
```

### Python示例

```python
import httpx

async def call_ner_api():
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "http://localhost:8000/api/v1/ai/ner/recognize",
            json={"text": "某公司存在套取资金问题"}
        )
        return response.json()
```

---

## 技术规格

- **基于论文**: AuditWen (arXiv:2410.10873v1)
- **三层任务体系**: 句子层(NER/分类)、段落层(QA/摘要)、文档层(报告生成)
- **三类实体**: audit-issue、audit-basis、audit-organization
- **七种关系**: fraud_of_audit, item_of_audit, law_of_audit, method_of_audit, org_of_audit, achievement_of_audit, included_domain