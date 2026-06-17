# 评估与路线图 — 状态更正附录（v2）

> 主题：基于工作区实际状态（HEAD `6be58c50c` + 1784 未提交变更）对原评估的更正  
> 配套文档：[AUDIT_PLATFORM_EVALUATION_ROADMAP.md](file:///e:/audit/docs/AUDIT_PLATFORM_EVALUATION_ROADMAP.md)（v1，已部分失效）  
> 详细清点：[REINVENTORY_REPORT_2026-06-17.md](file:///e:/audit/REINVENTORY_REPORT_2026-06-17.md)（5800 字）  
> 日期：2026-06-17

---

## 1. 重要更正

v1 评估**基于 HEAD `6be58c50c` 的文件清单**，但工作区实际状态与 HEAD 严重不一致——存在 R0 重构（2026-06-06）+ R8~R195 系列增量的 1784 项未提交变更。

### 关键变化

| 维度 | v1 假设 | 实际工作区 |
|---|---|---|
| AI 入口 | `app/ai/*.py` 30 文件 | 整目录删除；能力迁至 `app/services/ai_service.py` + `app/infrastructure/llm/*` + `app/api/analysis.py` |
| API 路由 | ~75 散点 | 24 扁平文件 + 1 个 `v1/router.py` 聚合 |
| 认证 | `app/auth/{jwt,router}.py` | 整目录删除；能力迁入 `app/core/security.py` + `app/api/auth.py` |
| 业务模块 | `app/bid_review/`, `app/contract_risk/`, `app/skills/`, `app/tasks/` 6 文件 | 全部删除；能力下沉至 services 层 |
| ORM | `app/database/{config, models_pkg}` | 迁至 `app/infrastructure/{database, models}` |
| DI 容器 | class-based `Container` | function-based `AppContainer`（循环依赖检测 + 闭包解耦） |
| 配置 | class `Config` 198 行 | Pydantic `Settings` 426 行 + 持久化密钥 + 25 弱密钥模式 |
| alembic | 1 个 initial + 1 个 index | 0 个 initial（删除）+ 1 个 PG 性能索引 |
| 测试 | ~200 文件 | 32 文件（按 R 编号聚焦） |
| 顶层文档 | 0 | 5 顶层 + 10 docs + 3 ADR + .planning/ 6 件套 |
| 资源 | 7104 文件 | 7104 文件（保留） |

---

## 2. 五维度评分修正

| 维度 | v1 评分 | **v2 修正** | 关键证据 |
|---|---|---|---|
| 功能完整性 | 4.0 | **4.3** ↑ | AI 能力未丢（迁移到 services + infrastructure）；新增 `app/workflow/`（R57 状态机/审批/通知/审计日志）、`app/observability/tracing.py`（R72 OTel 风格追踪）、`app/routing/registry.py`（R11 智能路由）、`app/security/{pii,masking,secrets}.py`；OCR 多后端落地 |
| 性能效率 | 3.8 | **4.1** ↑ | `app/performance/{batch,cache,index,pool,profiler,scheduler}.py` + `app/infrastructure/db_metrics.py`（慢查询 + 连接池快照）；`multi_level_cache.py` L1+L2 多级缓存 |
| 代码质量 | 3.2 | **4.0** ↑↑ | 200+ 文件 → 124 模块 + 24 路由；Pydantic Settings 集中 + 25 弱密钥检测；DI 容器循环依赖检测 + 闭包解耦；`dependency_graph.md` 报告 124 模块 0 循环路径；测试从 200 → 32 聚焦 |
| 用户体验 | 3.5 | **3.7** ↑ | `hooks/{adaptive,useRealtime}.ts`、`i18n/index.tsx`、`utils/{a11y,device,perf,performance,sseClient,vitals}.ts`；`components/common/{PageLoading,PageSkeleton,RouteProgress,EmptyState,GlobalSearch,CommandPalette,Visualizations}` |
| 可维护性 | 3.4 | **3.9** ↑ | 12 个核心文档 + 3 个 ADR + `.planning/` 6 件套；alembic 路径清晰；**但**运行产物仍未入 `.gitignore`（QW-1 待办） |
| **综合** | **3.58** | **4.00** ↑ | 仓库整体向"工程化生产就绪"明显推进 |

---

## 3. v1 QW-1~QW-6 适用性结论

| QW | 状态 | 行动 |
|---|---|---|
| **QW-1 仓库卫生** | 部分抢跑 | 补 .gitignore + git rm --cached + 迁移散落 + 写 REPO_HYGIENE.md |
| **QW-2 CI 收敛** | 部分抢跑 | 完成 .github/workflows 整合 |
| **QW-3 alembic** | **方向已转** | 改为"为 `app/infrastructure/models.py` 当前所有表建立 baseline 迁移 + 生产禁 `create_all`" |
| **QW-4 流式协议** | 强适用（调整目标） | 扫描点改为 `app/api/realtime.py` + `app/core/sse.py` + `sseClient.ts` 端到端契约 |
| **QW-5 DB 驱动** | 强适用 | 复用现有 `Database` 类 + 在 `app/api/admin.py` 中确认/补全 `dbconn` 路由 |
| **QW-6 API 域清单** | 需重设计 | 扫描规则改为基于 `v1/router.py._route_modules` + 各 `app/api/*.py` 的 `APIRouter()` |

### 已抢跑完成（无需重复工作）

- QW-2 主体：`main-ci.yml` 已加 `frontend-checks` + 删 `continue-on-error`
- alembic env.py 路径重写（Settings + app.infrastructure.models.Base）
- DI 容器 AppContainer（R0）
- 路由聚合 `v1/router.py`（R11）
- 异常体系 R13（`exceptions.py` + `errors.py` + `test_r13_*`）
- 配置中心化 R14
- 日志 + request_id R15
- 3 个 ADR

---

## 4. 新增 QW（v2 特有）

| QW | 标题 | 优先级 | 来源 |
|---|---|---|---|
| **QW-7** | 工作流契约文档化 | 中 | `app/workflow/` 8 文件（Round 57）尚无外部契约文档 |
| **QW-8** | 可观测性接入契约 | 中 | `app/observability/{alerting,alerting_rules,profiling,tracing}.py` 需 Span/Alert 数据契约 |
| **QW-9** | OCR 注册中心契约 | 中 | `app/services/ocr/{base,easy_ocr,paddle_ocr,tesseract_ocr,registry}.py` 需 `OCRBackend` 协议文档 |
| **QW-10** | 前端 i18n 真实化 | 中 | `frontend/src/i18n/index.tsx` 仍为占位 |

### 风险与待调查项

1. **`dependency_graph.md` 报告 124 模块 + 0 循环 + 最大深度 0**——疑似自动生成工具 bug（QW-1 前置修复）
2. **`app/contract_risk/` 业务去向**：整目录删除，需确认能力是否丢失
3. **`app/ai/` 业务逐项核对**：active_learning / human_ai_collaboration / self_evolution / self_learning / behavior_simulator 是否在 `app/services/ai_enhance.py` 中保留
4. **`scripts/archived/` 120+ 文件**全部 M——选择性 commit 决策
5. **`.codeartsdoer/`** 存在（untracked），疑似 Trae IDE 本地状态，需 `.gitignore`
6. **`.planning/STATE.md` 阶段标记同步** R0~R195 实际进度

---

## 5. v2 推荐路线图

### 立即可执行（本周）

1. **QW-1.1 补 .gitignore + git rm --cached + 迁移散落文件 + 写 REPO_HYGIENE.md**（半天）
2. **QW-2.1 完成 CI 收敛**（半天，主体已抢跑）
3. **QW-3.1 修复 dependency_graph.md 工具 bug**（半天，前置）
4. **QW-3.2 为 models.py 建立 baseline 迁移 + 生产禁 create_all**（1 天）
5. **QW-6 重新设计 API 域扫描器**（半天）
6. **QW-7~QW-10 写 4 份契约文档**（各 2-4 小时，共 1-2 天）

### 中期（1-2 月）

- QW-4 流式 SSE 端到端契约（基于 realtime + sse + sseClient）
- QW-5 DB 驱动管理器（复用 Database 类 + admin.py 路由补全）
- 业务去向核对（contract_risk / app/ai 子模块）

### 长期（季度）

- LT-1 Windows 桌面化打包评估
- LT-2 i18n 真正落地（与 QW-10 衔接）

---

## 6. 结论

v1 评估仍有参考价值（特别是"功能广度 vs 协作 vs 可观测性"等结构化维度），但**所有数字、路径、文件清单需以 v2 为准**。

**最显著发现**：`e:\audit` 在 6 月期间已经历 R0 重大重构（从 v6 大而全到 v7.0.0 工程化生产架构），技术债已被主动清理，5 维度综合评分从 3.58 跃升至 **4.00**。

**最优先行动**：
1. 修复 `dependency_graph.md` 工具 bug
2. 完成 QW-1（仓库卫生）
3. 写 4 份新顶层文档（QW-7~QW-10）
4. 修订 QW-3 方向（建立 baseline 迁移 + 生产禁 create_all）

详细清点见 [REINVENTORY_REPORT_2026-06-17.md](file:///e:/audit/REINVENTORY_REPORT_2026-06-17.md)。
