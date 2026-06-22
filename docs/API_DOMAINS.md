# API 域清单

> 本文档由 `scripts/gen_api_domains.py` 自动生成，请勿手动编辑。

生成时间：2026-06-22 12:36:33

---

**统计**: 共 25 个 API 域，185 个端点

## 健康检查 (/health)

**模块**: `app.api.health`

**前缀**: `/health`

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/health/` | Basic health check |
| `GET` | `/health/live` | Liveness probe |
| `GET` | `/health/ready` | Readiness probe |
| `GET` | `/health/detailed` | Detailed health check |
| `GET` | `/health/ping` | Ping |
| `GET` | `/health/config` | Show masked configuration (admin only) |

## 认证 (/auth)

**模块**: `app.api.auth`

**前缀**: `/auth`

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/auth/register` | - |
| `POST` | `/auth/login` | - |
| `POST` | `/auth/refresh` | - |
| `GET` | `/auth/me` | - |
| `POST` | `/auth/logout` | - |

## 审计项目 (/projects)

**模块**: `app.api.audit`

**前缀**: `/projects`

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/projects/` | Create audit project |
| `GET` | `/projects/` | List audit projects |
| `GET` | `/projects/stats` | - |
| `GET` | `/projects/{project_id}` | Get project by ID |
| `DELETE` | `/projects/{project_id}` | Delete project |
| `POST` | `/projects/{project_id}/evidences` | Create evidence |
| `GET` | `/projects/{project_id}/evidences` | List project evidences |
| `PUT` | `/projects/evidences/{evidence_id}` | Update evidence |
| `DELETE` | `/projects/evidences/{evidence_id}` | Delete evidence |

## 知识库 (/knowledge)

**模块**: `app.api.knowledge`

**前缀**: `/knowledge`

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/knowledge/categories` | 获取知识库分类 |
| `POST` | `/knowledge/match` | 关键词匹配问题 |
| `GET` | `/knowledge/regulation/{issue_category}` | 查找相关法规 |
| `GET` | `/knowledge/export` | 导出知识库 |
| `GET` | `/knowledge/issue/{issue_id}` | 获取问题详情 |
| `GET` | `/knowledge/case/{case_id}` | 获取案例详情 |
| `GET` | `/knowledge/list-cursor` | 游标分页列出知识库条目 |
| `POST` | `/knowledge/items` | Create knowledge item |
| `GET` | `/knowledge/items/{item_id}` | Get knowledge item |
| `PUT` | `/knowledge/items/{item_id}` | Update knowledge item |
| `DELETE` | `/knowledge/items/{item_id}` | Delete knowledge item |
| `GET` | `/knowledge/items` | List knowledge items |
| `POST` | `/knowledge/items/bulk` | R9 批量创建知识库条目 |
| `POST` | `/knowledge/items/bulk-delete` | R9 批量删除知识库条目 |

## 知识库批量 (/knowledge/bulk)

**模块**: `app.api.knowledge_bulk`

**前缀**: `/knowledge/bulk`

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/knowledge/bulk/create` | - |
| `POST` | `/knowledge/bulk/delete` | - |

## 文档管理 (/documents)

**模块**: `app.api.document`

**前缀**: `/documents`

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/documents/upload` | - |
| `POST` | `/documents/extract` | - |
| `POST` | `/documents/parse` | - |
| `GET` | `/documents/ocr/status` | - |
| `POST` | `/documents/ocr/recognize` | - |
| `POST` | `/documents/process` | R12 端到端文档处理管道 |
| `GET` | `/documents/ocr/stats` | - |

## AI分析 (/analysis)

**模块**: `app.api.analysis`

**前缀**: `/analysis`

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/analysis/chat` | - |
| `POST` | `/analysis/chat/stream` | - |
| `POST` | `/analysis/chat/messages` | R14 多轮对话 |
| `POST` | `/analysis/chat/messages/stream` | R14 多轮对话流式 |
| `POST` | `/analysis/forensics` | - |
| `POST` | `/analysis/analyze` | - |
| `POST` | `/analysis/stream` | - |
| `POST` | `/analysis/workbench` | R26 AI 分析工作台 |
| `POST` | `/analysis/batch` | R31 批量分析 |
| `POST` | `/analysis/workpaper-draft` | R32 工作底稿草稿 |

## 报告生成 (/reports)

**模块**: `app.api.report_v2`

**前缀**: `/reports`

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/reports/` | R46 生成报告 |
| `POST` | `/reports/from-project/{project_id}` | R47 从项目自动生成 |
| `GET` | `/reports/` | 列出报告 |
| `GET` | `/reports/{report_id}` | 获取报告 |
| `GET` | `/reports/{report_id}/download` | R50 下载报告 |
| `POST` | `/reports/{report_id}/finalize` | R48 定稿 |
| `POST` | `/reports/{report_id}/archive` | R49 归档 |
| `DELETE` | `/reports/{report_id}` | 删除报告 |
| `GET` | `/reports/templates` | R51 列出模板 |
| `POST` | `/reports/templates` | R52 创建模板 |
| `POST` | `/reports/templates/{template_id}/preview` | R53 模板预览 |

## 系统配置 (/system)

**模块**: `app.api.system`

**前缀**: `/system`

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/system/settings` | - |
| `GET` | `/system/settings/{key}` | - |
| `PUT` | `/system/settings/{key}` | - |
| `DELETE` | `/system/settings/{key}` | - |
| `GET` | `/system/metrics` | Prometheus metrics |

## 案例库 (/cases)

**模块**: `app.api.cases`

**前缀**: `/cases`

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/cases/` | R18 搜索案例 |
| `GET` | `/cases/stats` | R18 案例库统计 |
| `GET` | `/cases/similar/{case_id}` | R18 查找相似案例 |
| `GET` | `/cases/{case_id}` | R18 案例详情 |
| `POST` | `/cases/{case_id}/remediation` | R18 案例整改建议 |

## 规则引擎 (/rules)

**模块**: `app.api.rules`

**前缀**: `/rules`

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/rules/` | R19 规则列表 |
| `GET` | `/rules/stats` | R19 规则统计 |
| `GET` | `/rules/{code}` | R19 规则详情 |
| `POST` | `/rules/match` | R19 规则匹配 |

## 业务辅助 (/dashboard)

**模块**: `app.api.dashboard`

**前缀**: `/dashboard`

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/dashboard/summary` | R20 Dashboard 汇总 |
| `GET` | `/dashboard/trends` | R20 Dashboard 趋势 |
| `GET` | `/dashboard/audit-log/recent` | R20 审计日志(最近) |
| `GET` | `/dashboard/audit-log/stats` | R20 审计日志统计 |
| `POST` | `/dashboard/audit-log/record` | R20 记录审计事件 |

## 内部仪表盘 (/dashboard/v2)

**模块**: `app.api.dashboard_v2`

**前缀**: `/dashboard/v2`

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/dashboard/v2/overview` | - |
| `GET` | `/dashboard/v2/modules` | - |
| `GET` | `/dashboard/v2/health-deep` | - |

## 平台管理(管理员) (/admin)

**模块**: `app.api.admin`

**前缀**: `/admin`

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/admin/api-keys` | - |
| `GET` | `/admin/api-keys` | - |
| `POST` | `/admin/api-keys/revoke` | - |
| `POST` | `/admin/webhooks` | - |
| `GET` | `/admin/webhooks` | - |
| `GET` | `/admin/webhooks/{webhook_id}/logs` | - |
| `GET` | `/admin/notifications` | - |
| `POST` | `/admin/notifications/mark-read` | - |
| `POST` | `/admin/tenants` | - |
| `GET` | `/admin/tenants` | - |
| `GET` | `/admin/platform-stats` | - |

## 审计工作底稿 (/workpapers)

**模块**: `app.api.workpapers`

**前缀**: `/workpapers`

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/workpapers/` | R36 创建工作底稿 |
| `GET` | `/workpapers/{work_paper_id}` | R36 获取工作底稿 |
| `GET` | `/workpapers/` | R36 列出项目工作底稿 |
| `DELETE` | `/workpapers/{work_paper_id}` | R36 删除工作底稿 |
| `POST` | `/workpapers/{work_paper_id}/submit` | R40 提交审核 |
| `POST` | `/workpapers/{work_paper_id}/approve` | R40 审核通过 |
| `POST` | `/workpapers/{work_paper_id}/reject` | R40 审核驳回 |
| `POST` | `/workpapers/{work_paper_id}/archive` | R40 归档 |
| `POST` | `/workpapers/{work_paper_id}/evidences` | R42 关联证据 |
| `GET` | `/workpapers/{work_paper_id}/evidences` | R42 列出关联证据 |
| `POST` | `/workpapers/{work_paper_id}/re-render` | R43 重新渲染 Markdown |

## 知识图谱 (/graph)

**模块**: `app.api.graph`

**前缀**: `/graph`

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/graph/entities` | - |
| `GET` | `/graph/entities/{entity_id}` | - |
| `GET` | `/graph/entities` | - |
| `POST` | `/graph/relations` | - |
| `GET` | `/graph/entities/{entity_id}/relations` | - |
| `GET` | `/graph/entities/{entity_id}/related` | - |
| `GET` | `/graph/path` | - |
| `POST` | `/graph/build/from-document` | - |
| `POST` | `/graph/build/from-knowledge-base` | - |
| `POST` | `/graph/qa` | - |
| `GET` | `/graph/entities/{entity_id}/suggest-relations` | - |
| `GET` | `/graph/export/{fmt}` | - |
| `POST` | `/graph/export-to-file` | - |
| `GET` | `/graph/stats` | - |
| `POST` | `/graph/reset` | - |

## 实时推送 (/realtime)

**模块**: `app.api.realtime`

**前缀**: `/realtime`

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/realtime/sse/{channel}` | - |
| `GET` | `/realtime/sse` | - |
| `POST` | `/realtime/publish` | - |
| `POST` | `/realtime/broadcast` | - |
| `GET` | `/realtime/stats` | - |
| `POST` | `/realtime/tasks/progress` | - |
| `POST` | `/realtime/tasks/complete` | - |

## 聚合 API (/aggregate)

**模块**: `app.api.aggregate`

**前缀**: `/aggregate`

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/aggregate/dashboard` | - |
| `GET` | `/aggregate/health-summary` | - |
| `POST` | `/aggregate/warm-cache` | - |

## 灰度发布 (/release)

**模块**: `app.api.release`

**前缀**: `/release`

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/release/flags` | - |
| `POST` | `/release/flags` | - |
| `GET` | `/release/flags/{name}` | - |
| `POST` | `/release/flags/{name}/enable` | - |
| `POST` | `/release/flags/{name}/disable` | - |
| `POST` | `/release/flags/{name}/rollout` | - |
| `POST` | `/release/flags/{name}/users/add` | - |
| `POST` | `/release/flags/{name}/users/remove` | - |
| `POST` | `/release/flags/{name}/set-users` | - |
| `GET` | `/release/flags/{name}/evaluate` | - |
| `POST` | `/release/flags/evaluate-all` | - |
| `GET` | `/release/canary` | - |
| `POST` | `/release/canary` | - |
| `POST` | `/release/canary/{name}/start` | - |
| `POST` | `/release/canary/{name}/rollback` | - |
| `GET` | `/release/canary/{name}/check` | - |
| `GET` | `/release/canary/stats` | - |
| `GET` | `/release/ab` | - |
| `POST` | `/release/ab` | - |
| `POST` | `/release/ab/{name}/start` | - |
| `POST` | `/release/ab/{name}/pause` | - |
| `POST` | `/release/ab/{name}/complete` | - |
| `GET` | `/release/ab/{name}/assign` | - |
| `POST` | `/release/ab/{name}/conversion` | - |
| `GET` | `/release/ab/{name}/stats` | - |
| `GET` | `/release/ab/{name}/significance` | - |
| `GET` | `/release/ab/all-stats` | - |

## 数据库连接 (/dbconn)

**模块**: `app.api.dbconn`

**前缀**: `/dbconn`

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/dbconn/` | - |
| `POST` | `/dbconn/test` | - |
| `POST` | `/dbconn/add` | - |
| `DELETE` | `/dbconn/{name}` | - |

## 备份管理 (/backup)

**模块**: `app.api.backup`

**前缀**: `/backup`

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/backup/list` | MT-3 列出所有备份 |
| `POST` | `/backup/create` | MT-3 创建备份 |
| `POST` | `/backup/restore` | MT-3 恢复备份 |
| `DELETE` | `/backup/{backup_id}` | MT-3 删除备份 |
| `GET` | `/backup/status` | MT-3 备份系统状态 |

## 交叉引用 (/crossref)

**模块**: `app.api.crossref`

**前缀**: `/crossref`

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/crossref/{entity_type}/{entity_id}/related` | MT-1 查找相关实体 |
| `GET` | `/crossref/graph` | MT-1 获取关系图谱 |
| `POST` | `/crossref/index` | MT-1 索引实体或关系 |
| `GET` | `/crossref/stats` | MT-1 交叉引用统计 |

## 项目状态 (/state)

**模块**: `app.api.state`

**前缀**: `/state`

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/state/current` | 获取当前项目状态 |
| `GET` | `/state/metrics` | 获取关键指标 |
| `POST` | `/state/sync` | 触发状态同步 |

## 审计抽样 (/sampling)

**模块**: `app.api.sampling`

**前缀**: `/sampling`

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/sampling/random` | MT-2 随机抽样 |
| `POST` | `/sampling/stratified` | MT-2 分层抽样 |
| `POST` | `/sampling/monetary` | MT-2 货币单元抽样 |
| `POST` | `/sampling/systematic` | MT-2 系统抽样 |
| `GET` | `/sampling/methods` | MT-2 可用抽样方法列表 |

## 数据脱敏 (/masking)

**模块**: `app.api.masking`

**前缀**: `/masking`

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/masking/mask` | MT-4 数据脱敏 |
| `POST` | `/masking/detect` | MT-4 PII 检测 |
| `GET` | `/masking/rules` | MT-4 脱敏规则列表 |
| `POST` | `/masking/test` | MT-4 脱敏测试 |
