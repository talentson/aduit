# 审计系统 API 文档

## 概述

本文档描述审计系统的 RESTful API 接口，包括认证、文档处理、审计分析、报告生成等功能。

- **基础URL**: `http://localhost:8080`
- **API版本**: v4.0.0
- **文档地址**: `http://localhost:8080/docs` (Swagger UI)

## 认证

所有API接口（除公开接口外）都需要JWT认证。在请求头中添加：

```
Authorization: Bearer <access_token>
```

## 通用响应格式

### 成功响应
```json
{
  "success": true,
  "data": { ... },
  "message": "操作成功"
}
```

### 错误响应
```json
{
  "success": false,
  "error": "错误描述",
  "error_code": "ERROR_CODE"
}
```

## 接口列表

### 1. 系统接口

#### 健康检查
```
GET /health
```

**响应示例**:
```json
{
  "status": "healthy",
  "service": "audit-ai-system",
  "version": "4.0.0",
  "startup_status": "success"
}
```

#### 系统监控
```
GET /monitoring
```

**响应示例**:
```json
{
  "start_time": 1234567890,
  "services": { ... },
  "resources": { ... }
}
```

#### 服务列表
```
GET /services
```

---

### 2. 认证接口

#### 用户注册
```
POST /auth/register
```

**请求参数**:
| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| username | string | 是 | 用户名，3-50字符 |
| email | string | 是 | 邮箱地址 |
| password | string | 是 | 密码，至少8位 |

**请求示例**:
```json
{
  "username": "audit_user",
  "email": "user@example.com",
  "password": "SecurePass123!"
}
```

#### 用户登录
```
POST /auth/login
```

**请求参数**:
| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| username | string | 是 | 用户名 |
| password | string | 是 | 密码 |

**响应示例**:
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "expires_in": 1800
}
```

#### 用户登出
```
POST /auth/logout
```

---

### 3. AI助手接口

#### AI智能分析
```
POST /api/ai/analyze
```

**Content-Type**: `multipart/form-data`

**请求参数**:
| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| project_name | string | 是 | 项目名称，1-200字符 |
| audit_target | string | 是 | 审计对象，1-200字符 |
| audit_period | string | 是 | 审计期间，1-100字符 |
| audit_type | string | 否 | 审计类型，默认"general" |
| files | file[] | 是 | 审计文档文件，最多20个 |

**文件限制**:
- 支持格式: PDF, DOCX, XLSX, TXT, CSV
- 单个文件最大: 10MB
- 总文件数限制: 20个

**响应示例**:
```json
{
  "success": true,
  "issues": [
    {
      "issue_id": "ISSUE_001",
      "category": "财务违规",
      "description": "发现异常资金流动",
      "severity": "重大",
      "evidence": ["证据1", "证据2"],
      "regulations": ["相关法规条款"],
      "suggestion": "建议处理措施"
    }
  ],
  "processing_time": 12.5,
  "files_count": 3
}
```

#### 创建对话会话
```
POST /api/ai/chat/create-session
```

**请求参数**:
| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| project_name | string | 是 | 项目名称 |
| audit_target | string | 是 | 审计对象 |
| audit_period | string | 是 | 审计期间 |

#### 发送对话消息
```
POST /api/ai/chat/message
```

**请求参数**:
| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| session_id | string | 是 | 会话ID |
| message | string | 是 | 消息内容，最多5000字符 |

---

### 4. 文档处理接口

#### 上传并解析文档
```
POST /api/document/upload
```

**Content-Type**: `multipart/form-data`

**请求参数**:
| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| file | file | 是 | 文档文件 |
| extract_tables | boolean | 否 | 是否提取表格，默认true |
| use_ocr | boolean | 否 | 是否使用OCR，默认false |

#### 批量处理文档
```
POST /api/document/batch-process
```

**请求参数**:
| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| file_ids | string[] | 是 | 文件ID列表 |
| process_type | string | 是 | 处理类型：analyze/extract/convert |

---

### 5. 银行流水分析接口

#### 上传银行流水
```
POST /api/bank-flow/upload
```

**请求参数**:
| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| file | file | 是 | 银行流水文件（Excel/CSV） |
| bank_name | string | 是 | 银行名称 |
| account_number | string | 否 | 账号（脱敏处理） |

#### 分析异常交易
```
POST /api/bank-flow/analyze
```

**请求参数**:
| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| flow_id | string | 是 | 流水记录ID |
| analysis_type | string | 是 | 分析类型：fraud/suspicious/pattern |

**响应示例**:
```json
{
  "success": true,
  "anomalies": [
    {
      "transaction_id": "TXN_001",
      "type": "大额交易",
      "amount": 500000,
      "risk_level": "high",
      "description": "超出正常范围的大额转账"
    }
  ]
}
```

---

### 6. 知识库接口

#### 搜索知识库
```
GET /api/knowledge/search
```

**查询参数**:
| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| keyword | string | 是 | 搜索关键词 |
| category | string | 否 | 分类过滤 |
| limit | integer | 否 | 返回数量，默认10 |

#### 添加知识条目
```
POST /api/knowledge/add
```

**请求参数**:
| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| title | string | 是 | 标题 |
| content | string | 是 | 内容 |
| category | string | 是 | 分类 |
| tags | string[] | 否 | 标签 |

---

### 7. 数据收集接口

#### 创建数据收集任务
```
POST /api/data-collection/create
```

**请求参数**:
| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| source_type | string | 是 | 数据源类型 |
| source_config | object | 是 | 数据源配置 |
| schedule | string | 否 | 调度规则（cron表达式） |

#### 获取任务状态
```
GET /api/data-collection/status/{task_id}
```

---

## 错误码说明

| 错误码 | 说明 | HTTP状态码 |
|--------|------|-----------|
| AUTH_001 | 认证失败 | 401 |
| AUTH_002 | Token过期 | 401 |
| AUTH_003 | 权限不足 | 403 |
| VALID_001 | 参数验证失败 | 422 |
| VALID_002 | 文件类型不支持 | 400 |
| VALID_003 | 文件过大 | 400 |
| SYS_001 | 系统内部错误 | 500 |
| SYS_002 | 服务不可用 | 503 |
| DB_001 | 数据库错误 | 500 |
| AI_001 | AI服务调用失败 | 502 |

---

## 限流说明

- 普通用户：100请求/分钟
- 认证用户：1000请求/分钟
- 管理员：无限制

超过限流将返回 429 Too Many Requests

---

## 安全说明

1. **输入验证**: 所有输入参数都经过严格验证，防止SQL注入和XSS攻击
2. **文件上传**: 限制文件类型和大小，检查文件内容
3. **敏感数据**: 密码等敏感数据使用bcrypt加密存储
4. **传输安全**: 生产环境建议使用HTTPS

---

## 更新日志

### v4.0.0 (2026-03-09)
- 新增统一的输入验证机制
- 新增完整的API文档
- 优化错误响应格式
- 加强安全验证

### v3.1.0 (2026-02-28)
- 基础API功能

---

**文档版本**: 4.0.0  
**最后更新**: 2026-03-09
