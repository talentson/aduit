# API 域清单

> 本文档由 `scripts/gen_api_domains.py` 自动生成，请勿手动编辑。

生成时间：2026-10-17 12:01:07

---

**统计**: 共 33 个 API 域，333 个端点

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
| `PUT` | `/auth/profile` | - |
| `POST` | `/auth/change-password` | - |
| `POST` | `/auth/mfa/setup` | - |
| `POST` | `/auth/mfa/enable` | - |
| `POST` | `/auth/mfa/disable` | - |
| `POST` | `/auth/mfa/verify` | - |

## 审计项目 (/projects)

**模块**: `app.api.audit`

**前缀**: `/projects`

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/projects/` | Create audit project |
| `POST` | `/projects/classify` | 审计项目类型预识别 |
| `GET` | `/projects/{project_id}/structure` | 获取项目资料目录结构与现状 |
| `POST` | `/projects/{project_id}/scaffold` | (重新)生成标准资料/成果目录 |
| `POST` | `/projects/{project_id}/organize` | 自动归类并规范命名上传资料 |
| `GET` | `/projects/` | List audit projects |
| `GET` | `/projects/stats` | - |
| `GET` | `/projects/{project_id}/sync-status` | 获取项目同步状态 |
| `POST` | `/projects/{project_id}/sync` | 触发项目数据同步 |
| `GET` | `/projects/{project_id}/sync-logs` | 获取项目同步日志 |
| `GET` | `/projects/{project_id}` | Get project by ID |
| `PUT` | `/projects/{project_id}` | Update project |
| `DELETE` | `/projects/{project_id}` | Delete project |
| `POST` | `/projects/{project_id}/evidences` | Create evidence |
| `GET` | `/projects/{project_id}/evidences` | List project evidences |
| `PUT` | `/projects/evidences/{evidence_id}` | Update evidence |
| `DELETE` | `/projects/evidences/{evidence_id}` | Delete evidence |
| `POST` | `/projects/evidences/{evidence_id}/legal-provisions` | AI 生成法规依据 |
| `POST` | `/projects/evidences/{evidence_id}/ai-assist` | AI 辅助分析证据 |
| `POST` | `/projects/evidence/ai-generate` | AI自动生成取证单 |
| `POST` | `/projects/evidence/{evidence_id}/review` | 提交取证单复核 |
| `POST` | `/projects/evidence/{evidence_id}/confirm` | 复核通过取证单 |
| `POST` | `/projects/evidence/{evidence_id}/reject` | 驳回取证单 |

## 知识库 (/knowledge)

**模块**: `app.api.knowledge`

**前缀**: `/knowledge`

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/knowledge/search` | 搜索知识库 |
| `GET` | `/knowledge/categories` | 获取知识库分类 |
| `GET` | `/knowledge/stats` | 获取知识库统计信息 |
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
| `POST` | `/knowledge/qa` | 知识库智能问答 |
| `POST` | `/knowledge/web-search` | 网络搜索 |
| `POST` | `/knowledge/upload` | 上传知识文件（支持多文件/文件夹） |
| `POST` | `/knowledge/reindex` | 重建向量索引。**响应**（`app/api/knowledge.py:1113-1120`）：`data = {requested, written, collection_count, mismatch, indexed, status}`，`indexed` 是 `written` 的同义别名（兼容既有脚本/curl，不是第五个度量）。`status` 见 `app/services/knowledge_service.py:80-108`：`ok` / `empty` / `mismatch` / `unverified`，其中 **2xx 只会出现 `ok` 与 `empty`**（`mismatch > 0 or collection_count < 0` 在 `:1093` 改走 503）。**503**（`code="service_unavailable"`，`errors.unavailable("vector_store", ...)`）的 `data` 里带着**同一份四个数**加 `status` 与 `service`——核对不过不是 200+好数字。**空结果 ≠ 索引可用**：库里 0 条时四个数全 0、HTTP 200、`status="empty"`，"这一轮没建任何东西"不能被读成验收通过；`collection_count = -1` 是"条数读不出来"（索引坏），也不是"空的"。前端类型 `frontend/src/api/knowledge.ts` 的 `knowledgeAPI.reindex` 已按此对齐（N67(a)） |
| `GET` | `/knowledge/init-status` | 初始化状态检查 |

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
| `GET` | `/documents/` | 列出已上传文档 |
| `GET` | `/documents/{document_id}/preview` | 预览文档内容 |
| `GET` | `/documents/{document_id}/download` | 下载文档 |
| `DELETE` | `/documents/{document_id}` | 删除文档 |
| `POST` | `/documents/generate` | 生成文档(从模板) |
| `POST` | `/documents/{document_id}/analyze` | 智能分析文档 |
| `POST` | `/documents/upload-batch` | 批量上传文档(支持多文件夹+压缩包) |
| `GET` | `/documents/project/{project_id}` | 获取项目关联的所有文档 |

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
| `GET` | `/analysis/skills` | 获取可用技能列表 |
| `GET` | `/analysis/skills/metrics` | 获取技能系统指标 |
| `POST` | `/analysis/skills/chat` | Skills智能对话 |
| `POST` | `/analysis/skills/analyze` | Skills流水线审计分析 |
| `POST` | `/analysis/skills/execute` | 执行指定技能 |

## 报告生成 (/reports)

**模块**: `app.api.report_v2`

**前缀**: `/reports`

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/reports/` | R46 生成报告 |
| `POST` | `/reports/from-project/{project_id}` | R47 从项目自动生成 |
| `GET` | `/reports/templates` | R51 列出模板 |
| `POST` | `/reports/templates` | R52 创建模板 |
| `POST` | `/reports/templates/{template_id}/preview` | R53 模板预览 |
| `GET` | `/reports/` | 列出报告 |
| `GET` | `/reports/{report_id}` | 获取报告 |
| `GET` | `/reports/{report_id}/download` | R50 下载报告 |
| `POST` | `/reports/{report_id}/finalize` | R48 定稿 |
| `POST` | `/reports/{report_id}/archive` | R49 归档 |
| `DELETE` | `/reports/{report_id}` | 删除报告 |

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
| `GET` | `/system/config` | 获取公共系统配置 |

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
| `PUT` | `/workpapers/{work_paper_id}` | 更新工作底稿 |
| `POST` | `/workpapers/generate-from-forensics` | 从取证单生成工作底稿 |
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
| `GET` | `/graph/relations` | - |
| `GET` | `/graph/graph-data` | - |
| `GET` | `/graph/stats` | - |
| `POST` | `/graph/reset` | - |
| `POST` | `/graph/incremental-build` | 增量构建知识图谱 |
| `GET` | `/graph/relation-types` | 获取当前图谱中的关系类型列表 |
| `GET` | `/graph/search-entities` | 搜索实体名称 |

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
| `GET` | `/release/check-update` | - |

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
| `GET` | `/backup/status` | MT-3 备份系统状态 |
| `DELETE` | `/backup/{backup_id}` | MT-3 删除备份 |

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

## 用户满意度调查 (/survey)

**模块**: `app.api.survey`

**前缀**: `/survey`

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/survey/nps` | - |
| `GET` | `/survey/nps/stats` | - |
| `GET` | `/survey/nps` | - |

## 用户设置 (/settings)

**模块**: `app.api.settings`

**前缀**: `/settings`

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/settings/notifications` | 获取通知偏好设置 |
| `PUT` | `/settings/notifications` | 更新通知偏好设置 |
| `GET` | `/settings/system` | 获取系统/界面偏好设置 |
| `PUT` | `/settings/system` | 更新系统/界面偏好设置 |

## 审计技能Agent (/skills)

**模块**: `app.api.skills`

**前缀**: `/skills`

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/skills/agent/execute` | 审计技能智能融合Agent执行入口 |
| `GET` | `/skills/` | 列出所有可用审计技能 |
| `GET` | `/skills/metrics` | 技能系统全局指标 |
| `GET` | `/skills/pipelines` | 列出可用技能流水线 |
| `POST` | `/skills/trigger` | 手动触发审计事件 |
| `GET` | `/skills/scenes` | 列出所有支持的自动触发场景 |
| `GET` | `/skills/expert-perspectives` | 列出所有专家视角 |

## 同步任务 (/sync)

**模块**: `app.api.sync_tasks`

**前缀**: `/sync`

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/sync/tasks` | - |
| `POST` | `/sync/tasks` | - |
| `GET` | `/sync/tasks/{task_id}` | - |
| `PUT` | `/sync/tasks/{task_id}` | - |
| `DELETE` | `/sync/tasks/{task_id}` | - |
| `GET` | `/sync/import-tasks` | - |
| `GET` | `/sync/export-tasks` | - |
| `GET` | `/sync/stats` | - |
| `POST` | `/sync/tasks/{task_id}/cancel` | - |
| `POST` | `/sync/tasks/{task_id}/retry` | - |
| `GET` | `/sync/template` | - |

## 银行流水分析 (/bank-flow)

**模块**: `app.api.bank_flow`

**前缀**: `/bank-flow`

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/bank-flow/import` | 导入银行流水 |
| `POST` | `/bank-flow/analyze` | 分析银行流水 |
| `GET` | `/bank-flow/analyze/suspicious` | 获取可疑交易 |
| `GET` | `/bank-flow/analyze/patterns` | 交易模式分析 |
| `GET` | `/bank-flow/analyze/anomalies` | 获取异常类型统计 |
| `GET` | `/bank-flow/visualization` | 可视化数据 |
| `GET` | `/bank-flow/stats` | 统计概览 |
| `GET` | `/bank-flow/imports` | 已导入流水列表 |

## 招投标审查 (/bid-review)

**模块**: `app.api.bid_review`

**前缀**: `/bid-review`

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/bid-review/collusion/detect` | 检测围标串标 |
| `POST` | `/bid-review/collusion/analyze` | 深度分析围串标 |
| `POST` | `/bid-review/collusion/screen-cross-project` | 全量数据筛查(文章第1/3/4/5步) |
| `GET` | `/bid-review/collusion/evidence-chain` | 4类证据完整性评估 |
| `GET` | `/bid-review/collusion/results` | 查询串标检测结果 |
| `GET` | `/bid-review/collusion/records` | 查询审查记录 |
| `POST` | `/bid-review/collusion/records` | 创建审查记录 |
| `DELETE` | `/bid-review/collusion/records/{record_id}` | - |
| `GET` | `/bid-review/collusion/similarity-matrix` | 投标人相似度矩阵 |
| `POST` | `/bid-review/collusion/analyze-stream` | - |
| `POST` | `/bid-review/compliance/check` | 招投标合规检查 |
| `GET` | `/bid-review/compliance/results` | 查询合规检查结果 |
| `GET` | `/bid-review/compliance/records` | - |
| `POST` | `/bid-review/compliance/records` | - |
| `GET` | `/bid-review/compliance/records/{record_id}` | - |
| `DELETE` | `/bid-review/compliance/records/{record_id}` | - |
| `POST` | `/bid-review/compliance/analyze` | - |
| `POST` | `/bid-review/compliance/analyze-stream` | - |
| `GET` | `/bid-review/full-review/records` | - |
| `POST` | `/bid-review/full-review/records` | - |
| `GET` | `/bid-review/full-review/records/{record_id}` | - |
| `DELETE` | `/bid-review/full-review/records/{record_id}` | - |
| `POST` | `/bid-review/full-review/analyze` | - |
| `POST` | `/bid-review/full-review/run` | 全流程招标审查 |
| `GET` | `/bid-review/records` | 审查记录列表。**响应**（`app/api/bid_review.py:1101-1144`）：`data = {items, total, page, page_size, truncated}`。`total` 是**下界**（`full_review` 侧按 `_AGGREGATE_CAP=500` 取、用真实条数补回，`audit_findings` 侧每种 kind 各截 500 且不比较总数），所以 `ceil(total/page_size)` 可能翻出空页；`truncated` **只代表 `full_review` 那一侧触顶**，`false` 不等于"整个视图一条没少"。查询参数只有 `page`/`page_size`——**没有 `review_type`**（前端那个是死参数，见 N90） |
| `POST` | `/bid-review/records` | - |
| `GET` | `/bid-review/records/{record_id}` | - |
| `DELETE` | `/bid-review/records/{record_id}` | - |
| `GET` | `/bid-review/reports` | - |
| `POST` | `/bid-review/reports` | - |
| `GET` | `/bid-review/reports/{report_id}` | - |
| `GET` | `/bid-review/reports/{report_id}/download` | 下载招投标审查报告 |
| `DELETE` | `/bid-review/reports/{report_id}` | - |
| `POST` | `/bid-review/documents/upload` | 批量上传投标文档 |
| `GET` | `/bid-review/documents/batch/{batch_id}` | 获取批量分析结果 |
| `GET` | `/bid-review/documents/batch/{batch_id}/image-matches` | 获取图片相似匹配详情 |
| `GET` | `/bid-review/documents/image/{image_id}` | 获取提取的图片文件 |
| `GET` | `/bid-review/collusion/supported-formats` | 获取支持的文档格式 |

## 数据采集 (/data-collection)

**模块**: `app.api.data_collection`

**前缀**: `/data-collection`

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/data-collection/capabilities` | 获取数据采集能力清单 |
| `POST` | `/data-collection/upload` | 上传并导入数据文件（支持所有格式） |
| `POST` | `/data-collection/batch-upload` | 批量上传数据文件 |
| `GET` | `/data-collection/tables` | 获取所有已导入数据表列表 |
| `GET` | `/data-collection/tables/{table_name}/preview` | 获取表数据预览 |
| `GET` | `/data-collection/tables/{table_name}/profile` | 获取数据画像（质量报告） |
| `GET` | `/data-collection/profile` | 全局数据画像（所有表） |
| `POST` | `/data-collection/sql/execute` | 执行SQL查询 |
| `POST` | `/data-collection/sql/nl2sql` | 自然语言转SQL（AI辅助） |
| `POST` | `/data-collection/sql/ask` | 自然语言查询（自动生成SQL并执行） |
| `GET` | `/data-collection/export/{table_name}` | 导出数据表 |
| `GET` | `/data-collection/industry/detect` | 自动检测行业类型 |
| `GET` | `/data-collection/industry/templates` | 获取行业模板详情 |
| `GET` | `/data-collection/statistics` | 数据采集统计仪表盘 |
| `POST` | `/data-collection/database/connect` | 连接到外部数据库 |
| `POST` | `/data-collection/collect` | - |
| `POST` | `/data-collection/tasks` | - |
| `POST` | `/data-collection/tasks/{task_id}/progress` | - |
| `GET` | `/data-collection/projects/{project_id}/items` | - |
| `DELETE` | `/data-collection/tables/{table_name}` | 删除指定数据表 |
| `POST` | `/data-collection/tables/cleanup` | 清理空表/临时表 |
| `GET` | `/data-collection/tables/{table_name}/profile-fast` | 快速数据画像（SQL聚合，性能好） |
| `POST` | `/data-collection/tables/{table_name}/duplicates` | 检测重复记录 |
| `GET` | `/data-collection/tables/{table_name}/suggestions` | 获取智能查询建议 |
| `GET` | `/data-collection/sql/history` | 获取SQL执行历史 |
| `DELETE` | `/data-collection/sql/history` | 清空SQL执行历史 |
| `GET` | `/data-collection/join-suggestions` | 获取表关联推荐（JOIN建议） |

## 科目余额穿透 (/ledger-penetration)

**模块**: `app.api.ledger_penetration`

**前缀**: `/ledger-penetration`

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/ledger-penetration/analyze` | 跨年科目余额穿透分析 |
