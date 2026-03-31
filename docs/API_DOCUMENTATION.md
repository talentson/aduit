# 知识库AI优化系统 - API文档

## 📚 文档概述

本文档提供知识库AI优化系统的完整API接口说明，帮助开发者快速集成和使用系统功能。

**基础URL**: `http://localhost:8080/api/v1`  
**认证方式**: JWT Bearer Token  
**响应格式**: JSON

---

## 🔐 认证接口

### 1. 用户登录

**接口**: `POST /auth/login`

**描述**: 用户登录并获取JWT令牌

**请求参数**:
```json
{
  "username": "admin",
  "password": "password123"
}
```

**响应示例**:
```json
{
  "code": 200,
  "message": "登录成功",
  "data": {
    "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
    "token_type": "bearer",
    "expires_in": 7200,
    "user_info": {
      "user_id": "user-001",
      "username": "admin",
      "role": "系统管理员"
    }
  },
  "timestamp": "2024-03-17T10:00:00Z"
}
```

---

## 📖 知识管理接口

### 2. 创建知识

**接口**: `POST /knowledge`

**描述**: 创建新的知识条目

**认证**: 需要

**请求头**:
```
Authorization: Bearer {token}
```

**请求参数**:
```json
{
  "title": "审计案例：异常登录检测",
  "content": "检测到用户在非工作时间进行敏感操作，建议加强访问控制...",
  "category": "案例",
  "tags": ["审计", "安全", "登录"],
  "is_sensitive": false,
  "access_level": "内部"
}
```

**响应示例**:
```json
{
  "code": 200,
  "message": "创建成功",
  "data": {
    "knowledge_id": "uuid-12345",
    "title": "审计案例：异常登录检测",
    "category": "案例",
    "version": 1,
    "created_at": "2024-03-17T10:05:00Z"
  },
  "timestamp": "2024-03-17T10:05:00Z"
}
```

### 3. 获取知识详情

**接口**: `GET /knowledge/{knowledge_id}`

**描述**: 根据ID获取知识详情

**认证**: 需要

**路径参数**:
- `knowledge_id`: 知识ID

**响应示例**:
```json
{
  "code": 200,
  "message": "success",
  "data": {
    "knowledge_id": "uuid-12345",
    "title": "审计案例：异常登录检测",
    "content": "检测到用户在非工作时间进行敏感操作...",
    "category": "案例",
    "tags": ["审计", "安全", "登录"],
    "version": 1,
    "is_sensitive": false,
    "access_level": "内部",
    "created_at": "2024-03-17T10:05:00Z",
    "updated_at": "2024-03-17T10:05:00Z",
    "created_by": "user-001"
  },
  "timestamp": "2024-03-17T10:10:00Z"
}
```

### 4. 更新知识

**接口**: `PUT /knowledge/{knowledge_id}`

**描述**: 更新知识内容

**认证**: 需要

**路径参数**:
- `knowledge_id`: 知识ID

**请求参数**:
```json
{
  "title": "审计案例：异常登录检测（更新版）",
  "content": "更新后的内容...",
  "tags": ["审计", "安全", "登录", "更新"]
}
```

**响应示例**:
```json
{
  "code": 200,
  "message": "更新成功",
  "data": {
    "knowledge_id": "uuid-12345",
    "version": 2,
    "updated_at": "2024-03-17T10:15:00Z"
  },
  "timestamp": "2024-03-17T10:15:00Z"
}
```

### 5. 删除知识

**接口**: `DELETE /knowledge/{knowledge_id}`

**描述**: 删除知识条目

**认证**: 需要

**路径参数**:
- `knowledge_id`: 知识ID

**响应示例**:
```json
{
  "code": 200,
  "message": "删除成功",
  "timestamp": "2024-03-17T10:20:00Z"
}
```

---

## 🔍 知识检索接口

### 6. 语义检索

**接口**: `GET /knowledge/search`

**描述**: 基于语义相似度检索知识

**认证**: 需要

**查询参数**:
- `query`: 查询文本（必填）
- `top_k`: 返回数量（默认10）
- `min_similarity`: 最小相似度（默认0.5）
- `category`: 分类过滤（可选）

**请求示例**:
```
GET /knowledge/search?query=异常登录检测&top_k=10&min_similarity=0.7&category=案例
```

**响应示例**:
```json
{
  "code": 200,
  "message": "success",
  "data": {
    "results": [
      {
        "knowledge_id": "uuid-12345",
        "title": "审计案例：异常登录检测",
        "content": "检测到用户在非工作时间...",
        "category": "案例",
        "similarity": 0.92,
        "version": 1
      }
    ],
    "total": 1,
    "query_time_ms": 45
  },
  "timestamp": "2024-03-17T10:25:00Z"
}
```

---

## 🕸️ 知识图谱接口

### 7. 获取知识图谱

**接口**: `GET /knowledge/{knowledge_id}/relations`

**描述**: 获取知识的关联图谱

**认证**: 需要

**路径参数**:
- `knowledge_id`: 知识ID

**查询参数**:
- `depth`: 图谱深度（默认2）
- `min_strength`: 最小关联强度（默认0.5）

**响应示例**:
```json
{
  "code": 200,
  "message": "success",
  "data": {
    "nodes": [
      {
        "id": "uuid-12345",
        "title": "审计案例：异常登录检测",
        "category": "案例"
      },
      {
        "id": "uuid-67890",
        "title": "访问控制最佳实践",
        "category": "最佳实践"
      }
    ],
    "edges": [
      {
        "source": "uuid-12345",
        "target": "uuid-67890",
        "type": "相关",
        "strength": 0.85
      }
    ]
  },
  "timestamp": "2024-03-17T10:30:00Z"
}
```

---

## 🤖 AI分析接口

### 8. 知识驱动AI分析

**接口**: `POST /analysis/knowledge-driven`

**描述**: 基于知识库的智能审计分析

**认证**: 需要

**请求参数**:
```json
{
  "audit_data": {
    "log_entries": [
      {
        "timestamp": "2024-03-17T02:00:00Z",
        "user": "user123",
        "operation": "data_export",
        "result": "success"
      }
    ],
    "event_type": "user_login",
    "timestamp": "2024-03-17T02:00:00Z"
  },
  "analysis_options": {
    "knowledge_top_k": 10,
    "min_similarity": 0.7,
    "max_context_tokens": 8000,
    "include_sources": true
  }
}
```

**响应示例**:
```json
{
  "code": 200,
  "message": "success",
  "data": {
    "analysis_result": {
      "risk_level": "中",
      "findings": [
        {
          "type": "异常行为",
          "description": "检测到用户在非工作时间进行敏感操作",
          "severity": "中",
          "evidence": "日志条目显示用户在凌晨2点执行了数据导出操作"
        }
      ],
      "recommendations": [
        {
          "action": "加强访问控制",
          "description": "建议对非工作时间的敏感操作实施多因素认证",
          "priority": "高"
        }
      ],
      "confidence": 0.85
    },
    "knowledge_sources": [
      {
        "knowledge_id": "uuid-12345",
        "title": "审计案例：异常登录检测",
        "version": 1,
        "similarity": 0.92
      }
    ],
    "context_tokens": 6542
  },
  "timestamp": "2024-03-17T10:35:00Z"
}
```

---

## 📊 统计与监控接口

### 9. 获取缓存统计

**接口**: `GET /cache/stats`

**描述**: 获取缓存统计信息

**认证**: 需要

**响应示例**:
```json
{
  "code": 200,
  "message": "success",
  "data": {
    "l1_cache": {
      "hit_rate": 0.65,
      "size": 850,
      "max_size": 1000
    },
    "l2_cache": {
      "hit_rate": 0.28,
      "size": 5200,
      "avg_latency_ms": 5
    },
    "overall_hit_rate": 0.93
  },
  "timestamp": "2024-03-17T10:40:00Z"
}
```

### 10. 健康检查

**接口**: `GET /health`

**描述**: 系统健康检查

**认证**: 不需要

**响应示例**:
```json
{
  "status": "healthy",
  "components": {
    "knowledge_base": "healthy",
    "vector_index": "healthy",
    "cache": "healthy",
    "message_queue": "degraded"
  },
  "version": "1.0.0"
}
```

---

## 🏦 银行流水分析接口

### 11. 导入银行流水文件

**接口**: `POST /bank-flow/import`

**描述**: 导入银行流水文件

**认证**: 需要

**请求参数**:
- `files`: 银行流水文件列表（FormData格式）

**响应示例**:
```json
{
  "success": true,
  "message": "导入成功",
  "data": {
    "total_transactions": 1000,
    "total_accounts": 50,
    "import_time": "2024-03-17T10:45:00Z"
  }
}
```

### 12. 导入并分析银行流水

**接口**: `POST /bank-flow/analyze`

**描述**: 导入并分析银行流水

**认证**: 需要

**请求参数**:
- `files`: 银行流水文件列表（FormData格式）

**响应示例**:
```json
{
  "success": true,
  "import_result": {
    "total_transactions": 1000,
    "total_accounts": 50
  },
  "suspicious_count": 15,
  "message": "分析完成，发现15个可疑交易"
}
```

### 13. 分析可疑资金流向

**接口**: `GET /bank-flow/analyze/suspicious`

**描述**: 分析可疑资金流向

**认证**: 需要

**响应示例**:
```json
[
  {
    "path_id": "path-001",
    "source_account": "6222021234567890123",
    "target_account": "6222029876543210987",
    "total_amount": 500000,
    "transaction_count": 5,
    "path_nodes": ["6222021234567890123", "6222024567890123456", "6222029876543210987"],
    "risk_level": "高",
    "risk_factors": ["频繁转账", "金额异常"],
    "pattern": "洗钱嫌疑"
  }
]
```

### 14. 识别交易模式

**接口**: `GET /bank-flow/analyze/patterns`

**描述**: 识别交易模式

**认证**: 需要

**响应示例**:
```json
[
  {
    "pattern": "正常交易",
    "transaction_count": 850,
    "confidence": 0.95,
    "description": "常规商业交易",
    "recommendations": []
  },
  {
    "pattern": "洗钱嫌疑",
    "transaction_count": 15,
    "confidence": 0.85,
    "description": "可疑的资金流向模式",
    "recommendations": ["进一步调查", "冻结相关账户"]
  }
]
```

### 15. 检测异常交易

**接口**: `GET /bank-flow/analyze/anomalies`

**描述**: 检测异常交易

**认证**: 需要

**查询参数**:
- `method`: 检测方法，支持 statistical (统计方法) 或 cluster (聚类方法)，默认 statistical

**响应示例**:
```json
[
  {
    "transaction_id": "tx-001",
    "account_id": "6222021234567890123",
    "transaction_date": "2024-03-17 12:34:56",
    "amount": 999999,
    "transaction_type": "转账",
    "counterparty_account": "6222029876543210987",
    "counterparty_name": "张三",
    "transaction_summary": "大额转账",
    "risk_score": 0.95
  }
]
```

### 16. 获取数据可视化数据

**接口**: `GET /bank-flow/visualization`

**描述**: 获取数据可视化所需的数据

**认证**: 需要

**响应示例**:
```json
{
  "nodes": [
    {
      "id": "6222021234567890123",
      "name": "账户A",
      "value": 1000000
    },
    {
      "id": "6222029876543210987",
      "name": "账户B",
      "value": 800000
    }
  ],
  "links": [
    {
      "source": "6222021234567890123",
      "target": "6222029876543210987",
      "value": 500000
    }
  ]
}
```

### 17. 生成自定义报表

**接口**: `POST /bank-flow/report`

**描述**: 生成自定义报表

**认证**: 需要

**请求参数**:
```json
{
  "report_type": "summary",
  "date_range": {
    "start": "2024-01-01",
    "end": "2024-03-31"
  },
  "filters": {
    "account_ids": ["6222021234567890123"],
    "transaction_types": ["转账"]
  }
}
```

**响应示例**:
```json
{
  "report_type": "summary",
  "date_range": "2024-01-01 至 2024-03-31",
  "total_transactions": 1000,
  "total_amount": 5000000,
  "suspicious_transactions": 15,
  "recommendations": ["进一步调查可疑交易"]
}
```

### 18. 获取系统统计信息

**接口**: `GET /bank-flow/stats`

**描述**: 获取系统统计信息

**认证**: 需要

**响应示例**:
```json
{
  "total_transactions": 1000,
  "total_accounts": 50,
  "total_edges": 200
}
```

---

## 🚨 错误码说明

| 错误码 | 说明 |
|--------|------|
| 200 | 成功 |
| 400 | 请求参数错误 |
| 401 | 未认证或令牌无效 |
| 403 | 权限不足 |
| 404 | 资源不存在 |
| 500 | 服务器内部错误 |

**错误响应格式**:
```json
{
  "code": 400,
  "message": "请求参数错误",
  "error": "标题不能为空",
  "timestamp": "2024-03-17T10:45:00Z"
}
```

---

## 📝 使用示例

### Python示例

```python
import requests

# 登录获取令牌
response = requests.post('http://localhost:8080/api/v1/auth/login', json={
    'username': 'admin',
    'password': 'password123'
})
token = response.json()['data']['access_token']

# 创建知识
headers = {'Authorization': f'Bearer {token}'}
response = requests.post(
    'http://localhost:8080/api/v1/knowledge',
    headers=headers,
    json={
        'title': '测试知识',
        'content': '这是测试内容',
        'category': '案例'
    }
)
print(response.json())

# 搜索知识
response = requests.get(
    'http://localhost:8080/api/v1/knowledge/search',
    headers=headers,
    params={'query': '测试', 'top_k': 5}
)
print(response.json())
```

### JavaScript示例

```javascript
// 登录获取令牌
const loginResponse = await fetch('http://localhost:8080/api/v1/auth/login', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
        username: 'admin',
        password: 'password123'
    })
});
const {data: {access_token}} = await loginResponse.json();

// 创建知识
const createResponse = await fetch('http://localhost:8080/api/v1/knowledge', {
    method: 'POST',
    headers: {
        'Authorization': `Bearer ${access_token}`,
        'Content-Type': 'application/json'
    },
    body: JSON.stringify({
        title: '测试知识',
        content: '这是测试内容',
        category: '案例'
    })
});
console.log(await createResponse.json());

// 搜索知识
const searchResponse = await fetch(
    'http://localhost:8080/api/v1/knowledge/search?query=测试&top_k=5',
    {
        headers: {'Authorization': `Bearer ${access_token}`}
    }
);
console.log(await searchResponse.json());
```

---

## 🔧 开发者工具

### Swagger UI
访问 `http://localhost:8080/docs` 查看交互式API文档

### ReDoc
访问 `http://localhost:8080/redoc` 查看美观的API文档

### Postman Collection
导入Postman集合文件进行API测试

---

**文档版本**: v1.0  
**最后更新**: 2024-03-17  
**维护者**: CodeArts Agent
