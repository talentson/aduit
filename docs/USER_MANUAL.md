# 审计智能分析系统 - 用户操作手册

## 目录

1. [快速入门](#1-快速入门)
2. [系统登录与认证](#2-系统登录与认证)
3. [审计项目管理](#3-审计项目管理)
4. [审计证据管理](#4-审计证据管理)
5. [知识库检索](#5-知识库检索)
6. [AI 智能分析](#6-ai-智能分析)
7. [报告生成](#7-报告生成)
8. [系统管理与监控](#8-系统管理与监控)
9. [健康检查与诊断](#9-健康检查与诊断)
10. [常见问题 FAQ](#10-常见问题-faq)
11. [最佳实践](#11-最佳实践)

---

## 1. 快速入门

### 系统简介

审计智能分析系统（Audit Intelligent Analysis System）是一个面向政府审计机关、企事业单位内审部门的智能审计平台，集成大语言模型（LLM）、向量知识库与规则引擎，提供：

- **项目全周期管理**: 项目创建、证据收集、问题定性、报告生成
- **AI 智能分析**: 基于 LLM 的文档分析、问题识别、法规匹配
- **规则引擎兜底**: LLM 不可用时仍能识别 30+ 类常见审计问题
- **知识库 RAG**: 内置法规库与案例库，向量检索 + 关键词检索双引擎
- **流式响应**: AI 分析与对话支持 SSE 流式输出，首包延迟 < 100ms
- **强韧启动**: 文件锁 + 启动重试 + 降级模式 + 启动诊断端点

### 系统要求

| 项目 | 最低配置 | 推荐配置 |
|------|----------|----------|
| 操作系统 | Windows 10 / Linux / macOS | Windows 11 / Ubuntu 22.04 |
| Python | 3.11+ | 3.12 |
| 内存 | 4 GB | 8 GB+ |
| 磁盘 | 2 GB | 10 GB+ |
| 浏览器 | Chrome 100+ | Chrome 最新版 |

### 首次访问

1. 启动后端服务（参考 `start-all.ps1` 或 `start-all.sh`）
2. 打开浏览器，访问：`http://localhost:8000`（API 文档：`http://localhost:8000/api/docs`）
3. 访问前端：`http://localhost:5173`（Vite 开发服务器）
4. 使用管理员账号登录：
   - **用户名**: `admin`
   - **密码**: 本手册不贴值。设置了 `DEFAULT_ADMIN_PASSWORD` 就是那个值；没设置时，首次启动会
     **随机生成**并写入 `data/.generated_admin_password`（`cat data/.generated_admin_password` 读到它）。
     生产环境（`ENV=production`）必须显式设置，否则启动直接被拒。
5. 登录成功后跳转到项目仪表盘

### 一分钟体验流程

```
1. 创建项目        → POST /api/v1/projects/
2. 添加证据        → POST /api/v1/projects/{id}/evidences
3. 触发 AI 分析    → POST /api/v1/analysis/analyze
4. 生成报告        → POST /api/v1/reports/generate
```

---

## 2. 系统登录与认证

### 2.1 登录

**API**: `POST /api/v1/auth/login`

**请求体**:
```json
{
  "username": "admin",
  "password": "<管理员口令：见 DEFAULT_ADMIN_PASSWORD 或 data/.generated_admin_password>"
}
```

**响应**:
```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "access_token": "eyJ...",
    "refresh_token": "eyJ...",
    "token_type": "bearer",
    "user": {
      "id": "uuid",
      "username": "admin",
      "email": "admin@example.com",
      "role": "admin",
      "is_active": true
    }
  }
}
```

**安全特性**:
- 统一错误消息（防止用户名枚举）
- 时间侧信道防护（无论用户是否存在均执行 bcrypt 校验）
- 完整审计日志（记录 IP、用户名、结果）

### 2.2 角色说明

| 角色 | 权限 |
|------|------|
| `superadmin` | 全部权限，含系统设置 |
| `admin` | 项目/证据/知识/分析/报告 |
| `auditor` | 项目/证据/分析/报告（只读知识） |
| `user` | 仅基础查询 |

### 2.3 刷新令牌

**API**: `POST /api/v1/auth/refresh`

```json
{ "refresh_token": "eyJ..." }
```

返回新的 `access_token`，原令牌仍然有效直至过期（默认 7 天）。

### 2.4 当前用户

**API**: `GET /api/v1/auth/me`

返回当前登录用户的完整信息（id、username、email、role、is_active、created_at）。

### 2.5 注册新用户

**API**: `POST /api/v1/auth/register`

```json
{
  "username": "newuser",
  "email": "user@example.com",
  "password": "<换成你自己定的强口令：至少 12 位，含大小写字母、数字与符号>"
}
```

**密码强度要求**:
- 长度 ≥ 8 字符
- 包含大小写字母
- 包含数字
- 包含特殊字符

### 2.6 前端拦截器

前端 axios 拦截器会自动：
1. 注入 `Authorization: Bearer <access_token>` 头
2. 检测 `code !== 0` 的业务错误并抛出
3. 401 错误时清除本地 token 并跳转登录

---

## 3. 审计项目管理

### 3.1 创建项目

**API**: `POST /api/v1/projects/`

```json
{
  "name": "2026年XX专项资金审计",
  "description": "针对 XX 单位 2025 年度专项资金使用情况的审计"
}
```

**响应**:
```json
{
  "code": 0,
  "data": {
    "id": "uuid",
    "name": "2026年XX专项资金审计",
    "status": "draft",
    "description": "..."
  }
}
```

### 3.2 项目状态

| 状态值 | 含义 |
|--------|------|
| `draft` | 草稿（刚创建） |
| `in_progress` | 进行中 |
| `completed` | 已完成 |
| `archived` | 已归档 |

### 3.3 列出项目

**API**: `GET /api/v1/projects/?page=1&page_size=20`

支持分页，返回 `PaginatedResponse` 格式。

### 3.4 项目详情

**API**: `GET /api/v1/projects/{project_id}`

### 3.5 项目统计

**API**: `GET /api/v1/projects/stats`

返回：
- `total_projects`: 项目总数
- `active_projects`: 进行中项目数
- `total_evidences`: 证据总数
- `pending_reviews`: 待审核问题数

### 3.6 删除项目

**API**: `DELETE /api/v1/projects/{project_id}`

级联删除项目下所有证据。

---

## 4. 审计证据管理

### 4.1 创建证据

**API**: `POST /api/v1/projects/{project_id}/evidences`

```json
{
  "issue": "化整为零规避招标，将200万元工程拆分为4个50万元以下标段",
  "regulation_basis": "《中华人民共和国招标投标法》第三条",
  "amount": 2000000.0
}
```

### 4.2 证据字段

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `issue` | string | 是 | 问题描述（2-2000 字符） |
| `regulation_basis` | string | 否 | 法规依据（≤ 5000 字符） |
| `amount` | number | 否 | 涉及金额（≥ 0） |

### 4.3 证据状态

| 状态值 | 含义 |
|--------|------|
| `pending` | 待处理 |
| `verified` | 已核实 |
| `rejected` | 已驳回 |
| `reported` | 已纳入报告 |

### 4.4 列出证据

**API**: `GET /api/v1/projects/{project_id}/evidences?page=1&page_size=20`

### 4.5 更新证据

**API**: `PUT /api/v1/evidences/{evidence_id}`

只更新提供的字段：
```json
{
  "status": "verified",
  "regulation_basis": "更新的法规依据"
}
```

### 4.6 删除证据

**API**: `DELETE /api/v1/evidences/{evidence_id}`

---

## 5. 知识库检索

### 5.1 知识库结构

知识库支持以下分类：

- `regulation`: 法规库（审计法、招标投标法、会计法等）
- `case`: 案例库（典型审计案例）
- `best_practice`: 最佳实践
- `technical`: 技术文档
- `general`: 通用知识

### 5.2 关键词检索

**API**: `GET /api/v1/knowledge/search?keyword=招标&category=regulation&top_k=10`

### 5.3 高级检索

**API**: `POST /api/v1/knowledge/issues`

```json
{
  "keywords": ["化整为零", "规避招标"],
  "category": "regulation",
  "severity": "high"
}
```

### 5.4 检索模式

| 模式 | 说明 |
|------|------|
| `vector` | 纯向量检索（语义相似） |
| `keyword` | 纯关键词检索（精确匹配） |
| `hybrid` | 混合检索（默认，推荐） |

### 5.5 知识库管理

#### 添加知识
**API**: `POST /api/v1/knowledge/items`
```json
{
  "title": "...",
  "content": "...",
  "category": "regulation"
}
```

#### 更新知识
**API**: `PUT /api/v1/knowledge/items/{id}`

#### 删除知识
**API**: `DELETE /api/v1/knowledge/items/{id}`

### 5.6 检索降级

当 ChromaDB 不可用时，系统自动降级到数据库关键词检索（jieba 分词 + 倒排索引），保证检索功能始终可用。

---

## 6. AI 智能分析

### 6.1 文档分析

**API**: `POST /api/v1/analysis/analyze`

```json
{
  "document_text": "化整为零规避招标,白条入账,涉及金额200万元",
  "verify_regulations": true
}
```

**响应**:
```json
{
  "code": 0,
  "data": {
    "issues": [
      {
        "type": "化整为零",
        "severity": "high",
        "description": "...",
        "regulation_refs": ["《招标投标法》第三条"]
      }
    ],
    "summary": "检测到 1 类问题",
    "duration_ms": 1234,
    "chunks_analyzed": 3
  }
}
```

### 6.2 流式分析（SSE）

**API**: `POST /api/v1/analysis/stream`

SSE 协议，首包延迟 < 100ms：
```
data: {"type":"progress","stage":"started","pct":0}

data: {"type":"progress","stage":"preprocessing","pct":20}

data: {"type":"progress","stage":"analyzing","pct":50}

data: {"type":"result","data":{...}}

data: [DONE]
```

### 6.3 LLM 对话

**API**: `POST /api/v1/analysis/chat`
```json
{
  "message": "解释化整为零规避招标的审计定性",
  "system_prompt": "你是资深审计专家",
  "temperature": 0.1
}
```

**流式对话**: `POST /api/v1/analysis/chat/stream`

### 6.4 取证分析

**API**: `POST /api/v1/analysis/forensics`
```json
{
  "document_text": "...",
  "evidence_issues": ["问题1", "问题2"],
  "project_context": "项目背景信息"
}
```

### 6.5 降级策略

系统采用 4 级降级：

1. **主 LLM**（如 GPT-4 / Qwen-72B）
2. **备 LLM**（如 GPT-3.5 / Qwen-7B）
3. **规则引擎**（30+ 模式，覆盖 7 大领域）
4. **空响应 + 错误提示**

规则引擎覆盖领域：
- 工程审计（化整为零、违规分包等）
- 政府采购（围标、串标等）
- 财务管理（白条入账、小金库等）
- 合同管理（阴阳合同、条款违规等）
- 投资审计（虚报投资、重复计费）
- 民生资金（截留挪用、虚报冒领）
- 资产管理（账实不符、闲置浪费）

---

## 7. 报告生成

### 7.1 生成审计报告

**API**: `POST /api/v1/reports/generate`

```json
{
  "project_id": "uuid",
  "template": "standard",
  "include_evidence": true
}
```

### 7.2 报告模板

| 模板 ID | 适用场景 |
|---------|----------|
| `standard` | 标准审计报告 |
| `special` | 专项审计调查报告 |
| `follow_up` | 跟踪审计报告 |
| `internal` | 内部审计报告 |

### 7.3 报告缓存

系统对生成的报告实施 LRU 缓存：
- 进程内缓存（最近 100 份）
- 相同输入 + 相同项目 ID 命中缓存，避免重复计算

### 7.4 报告下载

**API**: `GET /api/v1/reports/{report_id}/download`

支持 PDF、DOCX、Markdown 格式。

---

## 8. 系统管理与监控

### 8.1 Prometheus 指标

**API**: `GET /api/v1/system/metrics`

暴露以下指标：
- `http_requests_total`: HTTP 请求总数
- `http_request_duration_seconds`: 请求延迟分布
- `http_requests_in_progress`: 进行中请求
- `http_errors_total`: 错误总数（4xx/5xx）
- `slow_requests_total`: 慢请求（> 1s）

### 8.2 系统设置

#### 列出设置
**API**: `GET /api/v1/system/settings?page=1&page_size=20`（需 admin）

#### 获取设置
**API**: `GET /api/v1/system/settings/{key}`（需 admin）

#### 更新设置
**API**: `PUT /api/v1/system/settings/{key}`（需 admin）
```json
{
  "value": "...",
  "description": "..."
}
```

#### 删除设置
**API**: `DELETE /api/v1/system/settings/{key}`（需 admin）

---

## 9. 健康检查与诊断

### 9.1 健康检查端点

| 端点 | 用途 | 鉴权 |
|------|------|------|
| `GET /api/v1/health/` | 启动探针，无需任何依赖 | 否 |
| `GET /api/v1/health/live` | 存活探针 | 否 |
| `GET /api/v1/health/ready` | 就绪探针（检查 DB/缓存/向量/LLM） | 否 |
| `GET /api/v1/health/detailed` | 详细健康（带内存/CPU） | 否 |
| `GET /api/v1/health/ping` | Ping/Pong | 否 |

### 9.2 启动诊断

| 端点 | 用途 |
|------|------|
| `GET /api/_startup_error` | 启动错误诊断（仅在启动失败时返回 503） |
| `GET /api/_health_ping` | 最简化探针（不依赖任何服务） |

启动错误会持久化到 `data/.startup_error`，包含错误类型、消息、完整堆栈。

### 9.3 启动诊断文件

| 文件 | 用途 |
|------|------|
| `data/.startup_error` | 启动错误详情（JSON） |
| `data/.startup_report` | 启动检查报告 |
| `data/.startup.lock` | 启动文件锁（防多进程并发） |
| `data/.secret_key` | 持久化 JWT 密钥 |

### 9.4 启动保护机制

1. **文件锁**: 防止多 uvicorn 进程并发启动导致 SQLite 锁
2. **启动重试**: 失败时自动重试最多 3 次
3. **降级应用**: 文件锁被占用时返回只读健康检查应用
4. **诊断端点**: 始终可访问，便于运维定位

---

## 10. 常见问题 FAQ

### Q1: 登录提示"用户名或密码错误"但密码确实正确？

A: 检查以下几点：
1. 确认服务已正常启动（`GET /api/v1/health/ping` 应返回 pong）
2. 检查 `data/audit.db` 是否存在且包含 `users` 表
3. 确认管理员账号已自动创建（查看启动日志）
4. 如果之前修改过默认密码，查看 `data/.secret_key` 是否变更

### Q2: 前端报 401 错误一直跳转登录页？

A:
1. 检查 `Authorization: Bearer <token>` 头是否正确
2. Token 默认 30 分钟过期，使用 refresh token 刷新
3. 后端 JWT 密钥（`SECRET_KEY`）重启后变更会导致旧 token 失效

### Q3: AI 分析返回空结果？

A:
1. 检查 LLM 是否配置（`get_settings().llm_provider`）
2. 若使用本地 LLM（Ollama），确认服务在 `127.0.0.1:11434` 运行
3. 系统会自动降级到规则引擎，返回基于模式匹配的结果
4. 规则引擎覆盖 30+ 模式，可在文档中包含关键词触发

### Q4: 向量库初始化失败？

A:
1. ChromaDB 不可用时系统自动降级到数据库关键词检索
2. 检查 `data/chroma` 目录是否可写
3. 详细错误查看启动日志

### Q5: 端口被占用？

A:
1. 修改 `start-all.ps1` / `start-all.sh` 中的端口号
2. 或设置环境变量 `PORT=8001`
3. 或运行 `scripts/stop_service.bat` 停止旧服务

### Q6: pytest 测试失败，提示文件锁冲突？

A:
1. 测试前清理 `data/.startup.lock` 文件
2. 或设置环境变量 `SKIP_STARTUP_LOCK=1`

### Q7: 数据库表结构如何升级？

A:
1. 修改 `app/infrastructure/models.py`
2. 删除 `data/audit.db` 让系统自动重建（开发环境）
3. 或使用 `alembic upgrade head`（生产环境，推荐）

### Q8: 启动慢，第二次启动仍然慢？

A:
1. 确认 `data/audit.db` 表已存在（系统会跳过 create_all）
2. 关闭 debug 模式：`DEBUG=false`
3. 关闭 `db_echo`

---

## 11. 最佳实践

### 11.1 安全管理

1. **生产环境必须修改默认密码**
2. **生产环境必须显式设置 `SECRET_KEY`（≥ 32 字符）**
3. **生产环境必须设置 `ENV=production`**
4. **定期备份数据库与链的密钥**：用 `python scripts/backup_db.py --src data/audit.db --dest <备份目录>`，
   而不是手拷 `data/audit.db` —— 本库跑在 WAL 模式下，未回写的写在 `audit.db-wal` 里，
   直接拷主文件会**静默少备数据**（D4 实测：服务在跑时备一份 40 行的库，恢复件里一行都没有，
   而它照样打印"备份完成"）。备份脚本现在取一致快照并自己数行数，输出里必须看得见
   「源行数(快照前)/备份件行数/源行数(快照后)」这一行对照。
   另一件必须一起备走的是 **`data/.secret_key`**：防篡改链的 HMAC 用的是从它派生的子密钥，
   密钥没跟着恢复，恢复件的链校验会报 `suspected_key_change` —— 那既可能是"密钥不对"，
   也可能是"确实被人动过"，两者分不开就等于校验作废。密钥本身别复制进第三份地方，
   但**必须**有独立的托管与恢复路径（口径见 `docs/OPERATIONS.md` §11）。
5. **HTTPS 反向代理（Nginx）必须启用**
6. **限制 CORS 来源（不要使用 `*`）**

### 11.2 性能优化

1. **启用缓存**: 报告、知识库检索结果
2. **批量操作**: 创建多个证据时使用事务
3. **分页查询**: 大列表使用 `page` + `page_size`
4. **流式响应**: AI 分析使用 SSE，首包立即可达
5. **关闭 ORM echo**: 生产环境 `db_echo=false`

### 11.3 数据质量

1. **知识库定期更新**: 法律法规变化时同步入库
2. **案例库脱敏**: 移除敏感单位名、人名
3. **证据描述规范**: 使用 "问题 + 依据 + 金额" 三段式
4. **审计项目命名**: 包含年度 + 单位 + 主题

### 11.4 开发规范

1. **统一日志**: 使用 `get_logger(__name__)`
2. **统一异常**: 业务异常继承 `AppError`
3. **统一响应**: 使用 `api_success(data=...)` 和 `api_error(...)`
4. **统一 ID**: 使用 `to_uuid_str()` 归一化用户 ID
5. **路由注册**: 使用 `app.routing.registry.RouteRegistry` 集中管理

### 11.5 监控告警

1. **配置 Prometheus 抓取 `/api/v1/system/metrics`**
2. **关键告警**:
   - 服务不可用（`up == 0`）
   - 错误率 > 5%（`rate(http_errors_total[5m])`）
   - 慢请求 > 10/min（`rate(slow_requests_total[5m])`）
   - LLM 全部失败
3. **参考配置**: `monitoring/alert_rules.yml`

---

## 附录 A: API 端点速查表

| 模块 | 方法 | 路径 | 鉴权 |
|------|------|------|------|
| 健康 | GET | `/api/v1/health/` | 否 |
| 健康 | GET | `/api/v1/health/ready` | 否 |
| 健康 | GET | `/api/v1/health/detailed` | 否 |
| 认证 | POST | `/api/v1/auth/register` | 否 |
| 认证 | POST | `/api/v1/auth/login` | 否 |
| 认证 | POST | `/api/v1/auth/refresh` | 否 |
| 认证 | GET | `/api/v1/auth/me` | 是 |
| 项目 | POST | `/api/v1/projects/` | 是 |
| 项目 | GET | `/api/v1/projects/` | 是 |
| 项目 | GET | `/api/v1/projects/{id}` | 是 |
| 项目 | DELETE | `/api/v1/projects/{id}` | 是 |
| 项目 | GET | `/api/v1/projects/stats` | 是 |
| 证据 | POST | `/api/v1/projects/{id}/evidences` | 是 |
| 证据 | GET | `/api/v1/projects/{id}/evidences` | 是 |
| 证据 | PUT | `/api/v1/evidences/{id}` | 是 |
| 证据 | DELETE | `/api/v1/evidences/{id}` | 是 |
| 知识 | GET | `/api/v1/knowledge/search` | 是 |
| 知识 | POST | `/api/v1/knowledge/issues` | 是 |
| 知识 | POST | `/api/v1/knowledge/items` | 是 |
| 分析 | POST | `/api/v1/analysis/analyze` | 是 |
| 分析 | POST | `/api/v1/analysis/stream` | 是 |
| 分析 | POST | `/api/v1/analysis/chat` | 是 |
| 分析 | POST | `/api/v1/analysis/chat/stream` | 是 |
| 分析 | POST | `/api/v1/analysis/forensics` | 是 |
| 报告 | POST | `/api/v1/reports/generate` | 是 |
| 系统 | GET | `/api/v1/system/metrics` | 否 |
| 系统 | GET | `/api/v1/system/settings` | admin |
| 诊断 | GET | `/api/_startup_error` | 否 |
| 诊断 | GET | `/api/_health_ping` | 否 |

---

## 附录 B: 环境变量

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `ENV` | `development` | 运行环境 |
| `DEBUG` | `false` | 调试模式 |
| `HOST` | `0.0.0.0` | 监听地址 |
| `PORT` | `8000` | 监听端口 |
| `DATABASE_URL` | `sqlite+aiosqlite:///./data/audit.db` | 数据库连接 |
| `SECRET_KEY` | (自动生成持久化) | JWT 密钥（≥ 32 字符） |
| `CORS_ORIGINS` | `http://localhost:5173,...` | 允许跨域来源 |
| `LLM_PROVIDER` | `mock` | LLM 提供商（mock/openai/qwen/ollama） |
| `LLM_API_KEY` | (空) | LLM API 密钥 |
| `LLM_BASE_URL` | (空) | LLM Base URL |
| `LLM_MODEL` | (空) | LLM 模型名 |
| `SKIP_STARTUP_LOCK` | (空) | 跳过启动文件锁（测试用） |

---

**手册版本**: v2.0
**最后更新**: 2026-06-05
**系统版本**: 7.0.0
