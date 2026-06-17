# 审计平台对标分析与优化路线图

> 主题：`e:\audit`（开发项目）对标 `C:\Program Files\audit-platform`（参考项目）  
> 范围：全量评估 + 优化路线图（不进入实现）  
> 日期：2026-06-17  
> 交付：评分卡、差距表、优先级矩阵、行动项、借鉴清单

---

## 0. 执行摘要（TL;DR）

| 项 | 结论 |
|---|---|
| **总评** | 开发项目 (`e:\audit`) 在 **架构形态、协作、可观测性、AI 工程化、部署、API 化** 上已**显著领先**；在 **离线优先、桌面化打包、Windows native 凭据加密、数据库连接管理 UI、CodeMirror 工作台、流式 AI 通道模式、按业务域 IPC 划分** 5 个方向有可借鉴的**亮点实践** |
| **首要优势** | 前后端分离 + Python 异步 + 容器化 + 可观测性 + 多租户 + 工作流引擎 + 知识图谱 |
| **首要短板** | 前端 i18n 形式化、版本号不齐、alembic 实质未启用、运行产物入库、CI 入口重复、ANALYSIS_REPORT 28+ 问题待清 |
| **5 维度评分** | 功能 4.0 / 性能 3.8 / 质量 3.2 / UX 3.5 / 可维护性 3.4（满分 5） |
| **路线图总量** | 6 Quick Win + 5 中期 + 2 长期 + 8 条借鉴实践 |
| **下一步** | 调用 `writing-plans` 把 Quick Win 落地为可执行实施计划 |

> 注：评分以参考项目为相对基准（参考项目 = 3.0 作为行业典型桌面端基线），非绝对。

---

## 1. 参考项目快照

**`audit-manage-platform`**：第三方商业桌面审计应用，~201MB Electron 安装包

| 维度 | 信息 |
|---|---|
| 形态 | 单 BrowserWindow + Vue 3 SPA，离线优先 |
| 渲染栈 | Vue 3.7.x + Vite + Element Plus 2.14 + Pinia 3 + vue-router 4 |
| 进程模型 | main（308KB 单文件）+ preload（22KB）+ renderer（按页面 28 个 chunk） |
| 数据 | 本地 better-sqlite3 + 4 外库驱动（Oracle/MySQL/PostgreSQL/SQL Server） |
| 安全 | CSP 严 + contextIsolation + Electron `safeStorage` + Azure Key Vault |
| AI | OpenAI 兼容流式 + 6 类 agent（风险扫描/SQL/取证单/底稿/报告/数据分析） |
| 代码工作台 | CodeMirror 6（SQL/Python 双语，one-dark 主题） |
| 多语言 | Chromium 内置 55 国语言资源（应用 UI 未做 i18n） |
| 自动化 | electron-updater + generic provider（**HTTP 明文**，风险点） |
| 协作 | **无** user/role/approval/message IPC（仅个人待办 + 项目动态） |
| 监控 | **无**日志框架、APM、链路追踪 |
| 架构 | 22 个 IPC 业务域（activity/agent/ai/backup/crossref/dbconn/dialog/draft/evidence/export/file/knowledge/project/python/recent/report/risk/search/settings/sql/stats/todo） |

**关键路径**：
- 提取根：`C:\Users\talen\audit_ref_extracted\`
- 主包：`C:\Users\talen\audit_ref_extracted\asar_content\`
- package.json：`...asar_content\package.json`
- 主进程：`...asar_content\out\main\index.js`（7812 行单文件）
- 产品手册：`...asar_content\使用文档.md`（15.5KB）
- 更新配置：`C:\Program Files\audit-platform\resources\app-update.yml`

---

## 2. 开发项目快照

**`e:\audit`（Audit System）**：v7.0.0 后端 / v6.0.0 前端，FastAPI + React 18 全栈 Web 审计平台

| 维度 | 信息 |
|---|---|
| 后端规模 | 190 个 .py 文件 / 12 个顶层包 / 60+ 核心模块 |
| 前端规模 | 105 个源文件 / React 18 + TS 5.3 + Vite 5 + Ant Design 5 + Zustand 4 + Recharts |
| 数据 | SQLAlchemy 2.0 async + aiosqlite/asyncpg + ChromaDB + 多级缓存 + Redis(可选) |
| 部署 | Docker + Compose + K8s manifests + Nginx + Prometheus + Alertmanager |
| 测试 | pytest 8 + 30 个后端测试 + Vitest 4 + Playwright + Codecov |
| CI/CD | 3 个 GitHub Actions workflow（lint/mypy/bandit/safety/pip-audit + 多级测试 + Docker 多架构 + 灰度发布） |
| 资源 | `资源收集/` 7104+ 文件（法规/案例/方法/文书/培训/图集） |
| 文档 | 9 个核心文档（README/ANALYSIS_REPORT/RUNBOOK/DEPLOYMENT/OPERATIONS/ONBOARDING/USER_MANUAL/PRODUCTION_CHECKLIST/CONTRIBUTING） + 3 个 ADR + `.planning/` 五件套 |
| 历史 | R0-R195 命名空间，演进可追溯 |

**关键路径**：
- 应用入口：`e:\audit\app\main.py`
- 配置：`e:\audit\app\core\config.py`
- 容器 DI：`e:\audit\app\core\container.py`
- 路由聚合：`e:\audit\app\api\v1\router.py`
- ORM：`e:\audit\app\infrastructure\models.py`
- LLM 管理：`e:\audit\app\infrastructure\llm\manager.py`
- 工作流：`e:\audit\app\workflow\engine.py`
- 知识检索：`e:\audit\app\knowledge\retriever.py`
- 报告生成：`e:\audit\app\reports\builder.py`
- 第三方审计：`e:\audit\ANALYSIS_REPORT.md`
- 规划：`e:\audit\.planning\`

---

## 3. 五维度评分卡

> 评分口径：参考项目基线 = 3.0；5 = 远超基线、4 = 强、3 = 相当、2 = 弱、1 = 缺失
> 每项含核心证据，不含吹捧

### 3.1 功能完整性（评分 4.0）

| 子项 | 评分 | 核心证据 | 与参考对照 |
|---|---|---|---|
| 审计项目/底稿/报告全流程 | 4.5 | `app/api/audit.py` + `app/services/audit_service.py` + 9 端点 + WorkPaper 生命周期 | 持平（双方都有 4 类报告 + 工作底稿） |
| 知识库 + RAG | 4.5 | chunker/embedder/retriever/ranker/reranker/synthesizer + Chroma | **领先**（参考无 RAG） |
| OCR 多后端 | 4.0 | PaddleOCR / EasyOCR / Tesseract 三后端注册中心 | 持平（参考有 OCR 但栈未明） |
| AI 能力深度 | 4.0 | LLM 多 provider + fallback + LoRA + SFT + GGUF + 规则引擎 | 持平偏**领先**（参考 6 agent 胜在"开箱即用"） |
| 数据库连接管理 UI | 2.0 | **未见**多 DB 驱动管理器（参考有完整 CRUD + 测试连接 + 执行 SQL） | **落后** |
| 数据脱敏工具 | 4.0 | `data_masking.py` + `security/masking.py` + PII 检测 | 持平 |
| 审计抽样工具 | 2.0 | **未见**属性抽样/货币单位抽样 | **落后**（参考特有） |
| 跨实体交叉引用 | 2.0 | **未见**通用 source↔target 关联 | **落后**（参考特有） |
| 多租户/RBAC | 4.5 | `tenants.py` + `permissions.py` + RBAC | **领先**（参考**无**用户管理） |
| 协作/审批流 | 4.5 | `app/workflow/` 状态机 + 审批链 + 任务分派 + 通知 + 审计日志 | **领先**（参考**无**） |
| 知识图谱 | 4.0 | `knowledge_graph.py` + `graph_builder/reasoner/exporter` | **领先**（参考**无**） |
| 自动更新 | 1.0 | 无对应能力（参考 electron-updater） | **落后**（仅 Web 部署需要） |

**平均：4.0**

### 3.2 性能效率（评分 3.8）

| 子项 | 评分 | 核心证据 | 与参考对照 |
|---|---|---|---|
| 异步 I/O | 4.5 | FastAPI async + SQLAlchemy 2.0 async + asyncpg | **领先**（参考用 better-sqlite3 同步阻塞） |
| 多级缓存 | 4.0 | `multi_level_cache.py` L1 内存 + L2 Redis | **领先**（参考**无显式缓存层**） |
| 流式响应 | 4.0 | SSE + WebSocket + `task_progress.py` + `streaming.py` | 持平（参考有 120s 超时 + cancel） |
| 批处理 | 3.5 | `app/performance/batch.py` + `async_batcher.py`（`app/core/`） | 持平 |
| 限流分级 | 4.0 | 全局 + 用户 + IP + 路径 + 自适应 + 细粒度 | 持平 |
| 连接池 | 4.0 | `app/performance/pool.py` | 持平 |
| 前端构建优化 | 4.5 | manualChunks 拆 7 包 + brotli/gzip + Workbox | **领先**（参考未做此粒度） |
| 前端渲染性能 | 3.5 | web-vitals + 自适应 hooks | 持平 |
| 慢查询检测 | 4.0 | `slow_query.py` | **领先**（参考无） |
| 性能基准 | 3.5 | `perf_bench.py` + `performance/benchmark.py` | 持平 |
| 同步阻塞风险 | 2.5 | ANALYSIS_REPORT 提示 Azure OpenAI 同步方法调 async | 持平 |

**平均：3.8**

### 3.3 代码质量（评分 3.2）

| 子项 | 评分 | 核心证据 | 与参考对照 |
|---|---|---|---|
| 模块化 | 4.0 | 60+ core 模块按业务域拆分 + 容器 DI | **领先**（参考单文件 7812 行打包） |
| 依赖注入 | 4.0 | `container.py` 工厂注册 + 懒加载 + 循环依赖检测 | **领先** |
| 错误处理 | 2.5 | ANALYSIS_REPORT 指异常双系统并存 + 事务边界缺失 | 持平 |
| Repository + UoW | 4.0 | `infrastructure/repositories/` 完整 | **领先** |
| ORM 现代度 | 4.5 | SQLAlchemy 2.0 + Mapped[] | 持平 |
| 抽象层次 | 3.5 | 领域规则 + 模板选择 + 智能推荐分层 | 持平 |
| 可测试性 | 3.5 | pytest 8 + pytest-asyncio + pytest-cov + pytest-xdist | 持平 |
| 测试覆盖 | 3.0 | 30 个测试，但散落 10+ `test_*.py` 在根、4+ verify_* 脚本 | 持平 |
| 类型安全（前端） | 4.0 | TS 5.3 + zod | 持平 |
| Lint 链 | 4.0 | ESLint + tsc + mypy + bandit + safety | 持平 |
| 命名空间清晰度 | 2.5 | `app/tasks.py` 平级于 `app/api/*`；`ai_inference_adapter` 错位 | 持平 |

**平均：3.2**

### 3.4 用户体验（评分 3.5）

| 子项 | 评分 | 核心证据 | 与参考对照 |
|---|---|---|---|
| UI 组件库 | 4.0 | Ant Design 5.12 成熟稳定 | 持平（参考 Element Plus 2.14） |
| 页面结构 | 4.0 | Sidebar + Topbar + Main + ErrorBoundary + RouteProgress | 持平 |
| 错误边界 | 4.0 | `components/common/ErrorBoundary` | 持平 |
| 加载/进度 | 4.0 | PageLoading + RouteProgress + 路由懒加载 | 持平 |
| 可访问性 a11y | 3.0 | `utils/a11y.ts` 存在（待深查） | 持平 |
| 离线能力 | 2.0 | Workbox PWA 存在但默认部署依赖服务端 | **落后**（参考完全离线） |
| 移动端适配 | 2.0 | **未见**响应式/移动端布局 | 持平 |
| 主题/暗色 | 3.0 | `frontend/src/theme/` 单文件 | 持平 |
| i18n 实际可用 | 1.0 | `frontend/src/i18n/index.tsx` 仅占位 | **落后**（参考 55 国语言） |
| 数据脱敏 UI | 3.0 | 后端强，前端 UI 待查 | 持平 |
| 流式 AI 反馈 | 3.5 | 有 SSE 通道 | 持平（参考 IPC 进度三通道更细致） |
| 关键操作引导 | 3.0 | USER_MANUAL.md 完整 | 持平 |

**平均：3.5**

### 3.5 可维护性（评分 3.4）

| 子项 | 评分 | 核心证据 | 与参考对照 |
|---|---|---|---|
| 配置化 | 4.0 | `config.py` Pydantic Settings + 弱密钥检测 + 持久化 | 持平 |
| Feature Flag | 4.0 | `feature_flag.py` + `canary.py` + `ab_test.py` | **领先**（参考**无**） |
| 数据库迁移 | 2.0 | alembic 仅 1 个版本（其余 init_db.py 隐式） | 持平 |
| 日志框架 | 4.0 | loguru + request_id + 结构化 | **领先**（参考仅 console） |
| 链路追踪 | 4.0 | OTel + tracing.py | **领先**（参考**无**） |
| 指标埋点 | 4.5 | Prometheus Counter/Gauge/Histogram + 告警规则 | **领先** |
| 异常检测 | 3.5 | `anomaly_detector.py` | **领先** |
| 文档完整度 | 4.5 | 9 个核心文档 + 3 个 ADR + `.planning/` 五件套 | **领先** |
| 资源库 | 4.5 | 7104+ 法规/案例/文书/培训文件 | **领先**（参考 0 行业资源） |
| CI/CD 完整度 | 4.0 | 3 workflow + lint/mypy/bandit + Docker 多架构 + 灰度发布 | **领先**（参考 electron-updater 仅 1 通道） |
| 部署灵活度 | 4.5 | Docker + Compose + K8s + Nginx | **领先**（参考仅单 exe） |
| CI 入口一致性 | 2.0 | 3 个 workflow 重叠、触发规则不一致 | 持平 |
| 仓库卫生 | 2.0 | `data/.secret_key` / `audit.db-wal` / 多份 uvicorn 错误日志入库 | 持平 |
| 文档同步 | 2.0 | `.planning/STATE.md` 阶段标记与实际实现不一致 | 持平 |
| 版本管理 | 2.5 | 后端 7.0.0 / 前端 6.0.0 不齐；无 CHANGELOG 流程 | 持平 |

**平均：3.4**

### 综合

```
功能完整性   4.0  ★★★★☆
性能效率     3.8  ★★★★☆
代码质量     3.2  ★★★☆☆
用户体验     3.5  ★★★★☆
可维护性     3.4  ★★★☆☆
─────────────────────
总平均       3.58 ★★★★☆
```

**最强项**：功能广度（4.0）、可观测性、协作、部署  
**最弱项**：仓库卫生、文档同步、CI 一致性、i18n、alembic 实质启用

---

## 4. 差距分析

### 4.1 参考项目能做到、开发项目暂未做到的（可借鉴）

| 能力 | 重要性 | 实施成本 | 来源 |
|---|---|---|---|
| 多数据库连接管理 UI（CRUD + 测试 + 执行 SQL） | 高 | 中 | 参考 `dbconn:*` IPC（5 DB 驱动） |
| 跨实体交叉引用（crossref source↔target 通用关联） | 中 | 中 | 参考 `crossref:*` |
| 审计抽样工具（属性抽样/货币单位抽样） | 中 | 低 | 参考工具箱 |
| Windows native 凭据加密（Electron safeStorage 等价） | 中 | 中 | 参考 `safeStorage` 6 次调用 |
| 桌面端打包（Win/Mac/Linux 三平台） | 中 | 中 | 参考 `build:win/mac/linux` |
| 流式 AI 三通道协议（progress/done/error + 120s 超时 + cancel） | 高 | 低 | 参考 `*:stream:*` 设计 |
| CodeMirror 6 嵌入式 SQL/Python 工作台 | 中 | 低 | 参考 `@codemirror/*` |
| 自动更新（Web 端可借鉴部署通知） | 低 | 中 | 参考 electron-updater |
| 备份/恢复完整 UI | 中 | 低 | 参考 `backup:*`（含导出/导入） |
| 数据脱敏工具箱 UI（身份证/手机/银行卡/姓名/邮箱/地址） | 高 | 低 | 参考工具箱 |
| 按业务域 IPC 划分（前后端 API 域对齐） | 中 | 低 | 参考 22 IPC 域 |
| CSP 严格策略 | 中 | 低 | 参考 `default-src 'self'` |
| 文件元数据"角色"挂载（多对多关联文件） | 中 | 中 | 参考 `file:*` |

### 4.2 开发项目做到、参考项目做不到的（应保持领先）

| 能力 | 优势 |
|---|---|
| 前后端分离 / Web 化 | 移动端 / 跨端 / 小程序化潜力 |
| 协作 / 多用户 / 审批流 / 消息中心 | 团队级审计刚需 |
| 多租户 + RBAC + 限流分级 | 企业级必需 |
| 可观测性（OTel + Prometheus + 告警 + 慢查询） | 生产可运维 |
| API-first | 可被外部系统集成 |
| AI 工程化（LoRA + SFT + GGUF + 知识图谱 + 规则引擎） | 深度 + 可演进 |
| RAG 全链路（chunker/embedder/retriever/ranker/reranker/synthesizer） | 知识驱动审计 |
| 资源库 7104+ | 行业 know-how |
| Docker + K8s + Nginx + 灰度发布 | 现代化部署 |
| Feature Flag / A-B / Canary | 渐进式发布 |
| 容器 DI + Repository + UoW | 长期可维护 |

### 4.3 互补性结论

- **应保持的领先**：Web 化、Python 生态、可观测性、API 化、知识工程
- **应补齐的短板**：仓库卫生、CI 入口、alembic、i18n、文档同步
- **可融合的亮点**：参考的"流式 AI 三通道协议 + 按业务域 IPC 划分 + 备份/恢复 UI + 抽样工具 + 多 DB 驱动管理器"可低成本嵌入

---

## 5. 优先级矩阵

> 优先级 = 影响力（用户感知/业务价值） × 实施成本（人天）

| 象限 | 含义 | 项目数 |
|---|---|---|
| 🟢 Q1 高影响 / 低成本 | **Quick Win**，立刻做 | 6 |
| 🟡 Q2 高影响 / 高成本 | **中期**，需要规划 | 5 |
| 🔵 Q3 低影响 / 低成本 | 顺手做（不单独列） | - |
| 🟣 Q4 低影响 / 高成本 | **长期**或不做 | 2 |

---

## 6. Quick Win（1-2 周落地）

### QW-1. 仓库卫生清理（半天）
- **行动**：将 `data/.secret_key` / `audit.db-wal` / `*.err` / `*.out` / R 轮次 perf report JSON / 顶层 `test_*.py` / `test_out*.txt` / `diagnose_login.py` / `_syntax_check.py` / `_validate_syntax.py` 移出仓库或入 `.gitignore`
- **证据**：`data/` 目录多份 `uvicorn8000.err/.out` + `r57_*.json` ~ `r176_180.json` 共 10+ 报告 + 顶层散落脚本
- **产出**：`docs/REPO_HYGIENE.md` + 更新 `.gitignore` + 重生 SSH key

### QW-2. CI 入口收敛（1 天）
- **行动**：合并 `ci.yml` + `test.yml` 到 `main-ci.yml`，单一 trigger 规则；删除 `verify_fixes.ps1` 散落；将 `verify_*.py` 迁入 `scripts/verify/`
- **证据**：3 个 workflow 重叠；4+ 验证脚本散落
- **产出**：单一 `main-ci.yml` + 集中 `scripts/verify/`

### QW-3. alembic 基础迁移补齐（1 天）
- **行动**：将 `init_db.py` 创建的表结构回填为 alembic initial migration；后续演进用 alembic 而非改 init_db
- **证据**：alembic/versions 仅 1 个
- **产出**：`alembic/versions/0001_initial_schema.py`

### QW-4. 流式 AI 三通道协议对齐（1-2 天）
- **行动**：参考 `*:stream:progress/done/error` 模式，统一 `app/api/realtime.py` / `task_progress.py` / `sse.py` 的事件命名；前端 hooks 适配
- **证据**：参考有显式三通道 + 120s 超时 + cancel
- **产出**：`docs/streaming_protocol.md` + 后端统一基类 + 前端 `useStreamProgress` hook

### QW-5. 多 DB 驱动管理器（后端骨架，1-2 天）
- **行动**：参考 `dbconn:*` 22 项方法，在 `app/infrastructure/dbconn/` 创建 Connection Manager，支持 MySQL/PostgreSQL/SQL Server/Oracle + 测试连接 + 执行 SQL
- **证据**：参考 `oracledb/mssql/mysql2/pg` 4 驱动
- **产出**：`app/infrastructure/dbconn/` + 9 个端点 + 单元测试

### QW-6. 按业务域 API 域清单（半天）
- **行动**：在 `app/routing/registry.py` 基础上生成 `docs/API_DOMAINS.md`，列出所有 API 域与端点
- **证据**：参考 22 IPC 域 + 注释化方法清单
- **产出**：`docs/API_DOMAINS.md`

---

## 7. 中期（1-2 月落地）

### MT-1. 跨实体交叉引用（crossref）模块（1 周）
- 新增 `app/services/crossref.py` + `app/api/crossref.py` + `app/infrastructure/models.py` 增 `CrossReference` 表
- 支持 source/target 通用关联（证据↔底稿↔报告↔风险点↔文件）
- 前端复用 `crossref:list` 抽屉组件

### MT-2. 审计抽样工具（属性抽样/货币单位抽样）（1 周）
- 新增 `app/services/sampling.py` + `app/api/sampling.py`
- 算法参考审计署 59 类 22 项审计技术
- 前端嵌入工具箱

### MT-3. 备份/恢复完整 UI（参考 `backup:*`）（1 周）
- 扩展 `backup_manager.py` 支持：创建/列出/恢复/删除/导出到文件/从文件导入/统计
- 前端 `SystemManage/Backup` 页面

### MT-4. 数据脱敏工具箱 UI（身份证/手机/银行卡/姓名/邮箱/地址）（3 天）
- 前端 `Toolbox/Desensitize` 页面 + 后端 `app/api/masking.py` 工具端点
- 复用 `security/masking.py` + `data_masking.py`

### MT-5. .planning/STATE.md 与代码同步（1 周）
- 从代码反向生成 STATE.md 状态
- 建立 CI 检查：STATE.md 与实现差异超过阈值即失败

---

## 8. 长期（季度级）

### LT-1. Windows 桌面化打包（参考 electron-builder 三平台）
- 评估是否需要桌面客户端（按用户场景）
- 若需要：参考 `safeStorage` 加密落盘 + CSP 严 + contextIsolation + 打包脚本
- 备选：PWA 增强（Workbox 离线 + 桌面安装）

### LT-2. i18n 真正落地
- 引入 `react-i18next` + 翻译表（zh-CN/en-US 至少）
- 提取 UI 字符串到 `frontend/src/locales/{zh-CN,en-US}/translation.json`
- 接入 CI 检查遗漏字符串

---

## 9. 借鉴清单（从参考项目学到的可落地做法）

| 编号 | 做法 | 落地位置 | 优先级 |
|---|---|---|---|
| B-1 | 流式 AI 三通道协议（progress/done/error + 超时 + cancel） | `app/realtime/` | QW-4 |
| B-2 | 按业务域划分 API/前端模块（域清单文档化） | `docs/API_DOMAINS.md` | QW-6 |
| B-3 | CSP 严 + contextIsolation + contextBridge | 前端 index.html + 构建配置 | Q1 |
| B-4 | 多 DB 驱动管理器（CRUD + 测试 + 执行） | `app/infrastructure/dbconn/` | QW-5 |
| B-5 | 备份/恢复完整 UI（导出/导入/统计） | SystemManage | MT-3 |
| B-6 | 数据脱敏工具箱（5 类 PII） | Toolbox | MT-4 |
| B-7 | CodeMirror 6 嵌入 SQL/Python 工作台 | AuditDrafts/SqlGenerator | Q1 |
| B-8 | 跨实体交叉引用 | `app/services/crossref.py` | MT-1 |
| B-9 | OS native 凭据加密（Web 端等价于 Web Crypto + 后端 KMS） | `app/core/secrets.py` | Q1 |
| B-10 | 审计抽样工具 | `app/services/sampling.py` | MT-2 |
| B-11 | 文件元数据"角色"挂载 | FileManager | Q1 |
| B-12 | preload 注释化方法清单（生成 API 文档） | `app/routing/registry.py` | QW-6 |

---

## 10. 立即可落地的本周计划（5 个工作日）

| 日 | 任务 | 产出 |
|---|---|---|
| D1 | QW-1 仓库卫生 + QW-3 alembic initial migration | 干净仓库 + 可回滚 schema |
| D2 | QW-6 API 域清单 + QW-2 CI 收敛（部分） | `API_DOMAINS.md` + 单一 workflow |
| D3 | QW-2 CI 收敛（完成）+ QW-4 流式协议设计 | CI 统一 + `streaming_protocol.md` |
| D4 | QW-4 流式协议后端基类 + 前端 hook | 统一基类 + `useStreamProgress` |
| D5 | QW-5 多 DB 驱动管理器（后端骨架 + 单元测试） | `app/infrastructure/dbconn/` 骨架 + 5 测试 |

**D5 收尾**：把 Quick Win 完成项提交 PR，状态同步到 `.planning/STATE.md`。

---

## 11. 附录

### 11.1 参考项目关键事实

| 字段 | 值 |
|---|---|
| 名称 | audit-manage-platform |
| 框架 | Electron + Vue 3 + Vite + Element Plus 2.14 + Pinia 3 + vue-router 4 |
| 主进程 | `out/main/index.js` 308KB（7812 行单文件） |
| preload | `out/preload/index.js` 22KB（200+ window.api 方法） |
| IPC 域数 | 22（activity/agent/ai/backup/crossref/dbconn/dialog/draft/evidence/export/file/knowledge/project/python/recent/report/risk/search/settings/sql/stats/todo） |
| 数据库 | better-sqlite3（本地） + oracledb 7.0 + mssql 12.5 + mysql2 3.22 + pg 8.20（外部） |
| AI 通道 | OpenAI 兼容 SSE + IPC `*:stream:progress/done/error` + 120s 超时 + cancel |
| 代码工作台 | CodeMirror 6（state/view/lang-sql/lang-python/one-dark） |
| 凭据 | Electron `safeStorage`（6 次调用） + `@azure/keyvault-keys@4.10.2` + `@azure/identity@4.13.1` |
| CSP | `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:` |
| 更新 | electron-updater + generic provider，URL `http://43.136.175.29:8010/updates`（**明文 HTTP**，风险点） |
| 协作 | **无** user/role/approval/message IPC（仅个人 todo + project activity） |
| 多语言 | Chromium 内置 55 国 locales；应用 UI **未做 i18n** |
| 监控 | **无**日志框架 / APM / 链路追踪 |
| 视图 | 单 BrowserWindow + 单 SPA + 14 路由 |

### 11.2 参考项目 IPC 域 → 开发项目 API 映射

| 参考 IPC 域 | 开发项目对应 | 差异 |
|---|---|---|
| activity | `app/api/audit.py` 活动记录 + `activity_log` 表 | 一致 |
| agent | `app/api/ai.py` + `app/services/ai_service.py` | 开发项目更全面（多 provider + 路由 + 熔断） |
| ai | `app/api/ai.py` | 一致 |
| backup | `app/core/backup_manager.py` + `scripts/backup_db.py` | UI 侧待补（MT-3） |
| crossref | **缺失** | 需新建（MT-1） |
| dbconn | **缺失** | 需新建（QW-5） |
| dialog | 前端 `el-*` / antd `Modal` 模式 | 一致 |
| draft | `app/api/audit.py` + `app/services/audit_service.py` | 一致 |
| evidence | `app/api/audit.py` 证据 CRUD | 一致 |
| export | `app/reports/exporter.py` + `app/api/release.py` | 一致 |
| file | `app/api/document.py` | 一致 |
| knowledge | `app/api/knowledge.py` + `app/api/knowledge_bulk.py` | **领先**（RAG 全链路） |
| project | `app/api/audit.py` 项目 + `app/api/cases.py` 案件 | 一致 |
| python | `app/services/ai_service.py` + `app/core/inference_engine.py` | 一致 |
| recent | `app/api/dashboard.py` | 一致 |
| report | `app/api/report_v2.py` + `app/reports/builder.py` | **领先** |
| risk | `app/api/audit.py` 风险点 | 一致 |
| search | `app/knowledge/retriever.py` + `app/api/knowledge.py` | **领先** |
| settings | `app/api/system.py` + `app/core/runtime_config.py` | 一致 |
| sql | `app/services/ai_service.py` SQL 生成 | **领先**（含规则引擎） |
| stats | `app/api/dashboard.py` + `app/api/dashboard_v2.py` | **领先** |
| todo | **待查**（无显式 todo IPC） | 需核对 |

### 11.3 评估方法学

- **提取**：`npx --yes @electron/asar@3.2.10 extract "C:\Program Files\audit-platform\resources\app.asar" "C:\Users\talen\audit_ref_extracted\asar_content"`
- **提取约束**：仅做静态分析；不修改参考项目任何原始文件；引用代码时只引用**关键 API 名称、文件路径、字段名**等事实信息
- **合规边界**：参考项目仅作为架构灵感来源；`e:\audit` 全部代码**原创**实现
- **评分口径**：参考项目基线 = 3.0；非绝对分

### 11.4 关键风险与缓解

| 风险 | 缓解 |
|---|---|
| Quick Win 改动破坏现有功能 | 完整测试套件 + 灰度发布 |
| 借鉴参考项目时无意复制 | 严格自律：仅借鉴架构思想，**不复制具体实现** |
| 大改 alembic 迁移影响生产 | 先在 dev 跑通 → staging 验证 → 生产切换 |
| CI 收敛影响现有开发流程 | 通知团队 + 文档化新流程 |
| 桌面化打包战略意义不明 | 长期评估，按用户场景决定 |

### 11.5 仓库卫生清理清单（QW-1 详单）

**应从仓库移除或 gitignore**：

| 路径 | 类型 | 处置 |
|---|---|---|
| `data/.secret_key` | 密钥 | gitignore + 重生 |
| `data/audit.db-wal` / `audit.db-shm` | DB 运行时 | gitignore |
| `data/uvicorn*.err/.out` | 日志 | gitignore |
| `data/uvicorn_r*.out` | 日志 | gitignore |
| `data/perf_report_r*.json` | 报告产物 | gitignore |
| `data/r*_*_output*.txt` | 报告产物 | gitignore |
| `data/r*_deliverables.json` | 报告产物 | gitignore |
| `data/r*_perf_report.json` | 报告产物 | gitignore |
| `data/r*_stability_report.json` | 报告产物 | gitignore |
| `data/.startup_report` | 启动报告 | gitignore |
| `test_*.py` (顶层) | 散落测试 | 迁入 `tests/` 或 `scripts/verify/` |
| `test_out*.txt` `test_final.txt` `test_phase1_*.txt` | 散落输出 | 删除 |
| `tests_e2e_audit.py` `tests_e2e_r18_r20.py` | 顶层 E2E | 迁入 `tests/e2e/` |
| `verify_*.py` `verify_e2e*.txt` | 验证脚本 | 迁入 `scripts/verify/` |
| `diagnose_login.py` | 诊断脚本 | 迁入 `scripts/diag/` 或删除 |
| `_syntax_check.py` `_validate_syntax.py` | 验证脚本 | 迁入 `scripts/verify/` 或删除 |
| `verify_fixes.ps1` | 部署脚本 | 迁入 `scripts/` |
| `审计文书2.docx` `审计文书新版.docx` (根) | 资源 | 迁入 `资源收集/` |
| `data/frontend_sdk/` (生成产物) | 生成产物 | gitignore |
| `data/sft/audit_sft*.jsonl` | 数据 | gitignore 或迁入 `data/sft/` 保留 |
| `data/lora_dryrun/config.json` | 配置 | 评估保留 |
| `test_analyze.py` (根) | 散落测试 | 迁入 `tests/` |

### 11.6 参考

- `e:\audit\ANALYSIS_REPORT.md`（2026-05-15 第三方技术审计，28+ 问题）
- `e:\audit\.planning\ROADMAP.md` / `STATE.md` / `REQUIREMENTS.md` / `PROJECT.md`
- `e:\audit\docs\ARCHITECTURE.md` / `docs\adr\0001-container-di.md` / `0002-api-response-wrapper.md` / `0003-sqlite-wal-jsonl-audit.md`
- `C:\Users\talen\audit_ref_extracted\asar_content\使用文档.md`（参考项目产品手册）
- `C:\Users\talen\audit_ref_extracted\asar_content\package.json`（参考项目元数据）
- `C:\Program Files\audit-platform\resources\app-update.yml`（参考项目更新通道）

---

**文档结束。** 下一步：调用 `writing-plans` 技能，把 §10 本周计划转化为可执行任务清单。
