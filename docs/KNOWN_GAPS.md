# 已知差距 (Known Gaps)

> 最后更新：2026-10-16
>
> 本文档诚实记录**设计意图与代码实际状态之间的差距**。
> 目的不是自我批评，而是避免 README/CLAUDE.md 的能力声明被误当作已兑现的事实。
> 每条都标注了证据位置与当前处置状态。

处置状态图例：
- 🔧 **修复中** — 本轮已动工
- ⏳ **待处理** — 已定位，未动工
- 🚧 **已显式降级** — 主动把门禁/配置改为非阻断，并记录了理由与偿还路径

---

## P0 — 构建与 CI（🔧 已修复）

| # | 问题 | 证据 | 状态 |
|---|------|------|------|
| 1 | `pyproject.toml` 缺 `[project]` / `[build-system]`，`pip install -e .` 必失败；连带 CI 的 `pip install -e ".[dev]"` 失败、`config.py` 版本永远 fallback | `pyproject.toml`（修复前只有 `[tool.*]`） | ✅ 已补齐并验证：wheel 构建成功，24 个子包 / 262 个模块全部入包 |
| 2 | `Dockerfile` 非法语法 `COPY ... 2>/dev/null \|\| true`，`docker build` 必失败 | 原 `Dockerfile:73` | ✅ 已改为合法 COPY |
| 3 | `Dockerfile` 手写依赖列表缺 `python-docx`(19 处 import) / `pandas`(10) / `PyMuPDF`(5) / `numpy`(4) 等，文档解析一调用即 ImportError；且未 COPY `requirements.txt`、`alembic.ini`、`knowledge_base/` | 原 `Dockerfile:30-41,70-73` | ✅ 改为以 `requirements.txt` 为单一来源，补齐全部运行期文件 |
| 4 | CI `pytest tests/integration/` 指向不存在目录 → exit 4；该 job 又是 `deploy-production` 的 `needs`，生产部署链条永久断开 | `main-ci.yml:239,382`（修复前） | ✅ 改为按 marker 选择，并补齐真实 e2e 覆盖 |
| 5 | 全部安全扫描 `\|\| true`，形同虚设 | `main-ci.yml:262,266,270` + `:61,66,67` | ✅ pip-audit / safety / bandit 改为阻断（bandit 用 `-ll`） |
| 6 | mypy 对 `app.*` 设 `disallow_untyped_defs=true`，而 354/2856 (12.4%) def 无返回注解 → 门禁必然红灯 | `pyproject.toml` `[[tool.mypy.overrides]]` | 🚧 显式降级为非阻断，并用 `scripts/check_type_debt.py` 把债务变成可度量指标 |

---

## P1 — 安全（部分修复）

### ✅ 已修复

| 问题 | 证据 | 修复 |
|------|------|------|
| MFA provisioning URI（含 TOTP 明文共享密钥）被拼进境外第三方二维码服务 URL 返回 | `app/api/auth.py` 原 `:590` | 移除第三方 URL，仅返回 `otpauth://` URI，由前端 antd `<QRCode>` 本地渲染 |
| 生产 CORS 默认 `*` + `allow_credentials=True` | `docker-compose.yml:33` | 改为 `${CORS_ORIGINS:?必须显���设置}`，无通配回退 |
| 生产环境 `cors_allow_origin_regex` 宽松匹配（注释说要收紧但无代码执行） | `app/core/config.py` 原 `:189-192` | `is_production` 时强制：拒绝 `*`、拒绝空列表、拒绝非空 regex，否则拒绝启动 |
| `.env.production` 占位密钥可通过弱密钥校验（37 字符、无匹配弱模式）→ 任何人可伪造 admin token | `.env.production:26` + `config.py:22-61` | `_PLACEHOLDERS` 补入 5 个实际占位符；`_WEAK_PATTERNS` 补入 11 类"待生成/待替换"模式（现共 41 条）。已用 9 组用例验证无误报 |
| token 黑名单查询失败 → 已登出 token 恢复有效（fail-open） | `app/api/deps.py` 原 `:106-108` | 改为 fail-closed：查询异常返回 503 并记录 ERROR |
| 测试中认证失败用 `pytest.skip` → 认证整体故障时 CI 反而变绿 | `tests/conftest.py` 原 `:134` | 改为 `pytest.fail` |
| 生产 Postgres 弱默认口令 `audit` 静默生效 | `docker-compose.prod.yml:56` | 改为 `${DB_PASSWORD:?必须设置}` |
| 单 worker / 多 worker 三处配置互相矛盾（SQLite + 2 workers） | `main.py:481` vs `Dockerfile:91` vs `docker-compose.yml:21` | 统一为 1 worker，`WORKERS` 改为显式环境变量；`--forwarded-allow-ips *` 改为可控且默认仅本机 |

### ⏳ 待处理（高优先级）

| # | 问题 | 证据 | 影响 |
|---|------|------|------|
| 1 | **审计日志哈希链在生产路径上不存在**：真正带 SHA-256 + `prev_hash` + HMAC 的实现在 `app/security/audit.py`，但全仓仅 2 处引用（≈死代码）；实际生效的是 `app/core/audit_log.py`（内存 buffer + JSONL，**无任何防篡改**） | `auth.py:125` 导入的是 `core.audit_log` | 登录 / MFA 等最需防篡改的事件，记录在无完整性保护的日志中。对政府审计系统，「日志不可篡改」通常是合规硬性要求 |
| 2 | `get_current_user` 不查库，role 直接取自 JWT payload；`get_active_user`（会校验 `is_active`）全仓 0 处使用 | `app/api/deps.py:110-115` | 管理员降权/禁用账号后，对方手中 token 在 30 分钟内仍保留 admin 权限 |
| 3 | 权限粒度过粗：`require_admin` 仅用于 36/337 个端点。知识库**全量删除** `knowledge.py:660 /items/bulk-delete` 对任意已认证用户开放 | 统计自 `app/api/*.py` | 普通登录用户可清空全局知识库 |
| 4 | 无提示注入防护：审计文档直接进 LLM 上下文，全仓 0 处防护逻辑 | grep `prompt.?injection` = 0 命中 | 文档内藏一句指令即可操纵审计结论 |
| 5 | 敏感文档默认发往境外云端 LLM（`deepseek_base_url` 默认境外地址），缺出网白名单 / 数据分级 / 用户明示同意 | `app/core/config.py:236` | 数据出境合规风险 |
| 6 | TOTP 无重放缓存，`window=1` 时同一验证码在 90 秒内可复用 | `app/core/security.py:170-178` | MFA 码可重放 |
| 7 | 两处 fail-open 未修：中间件注册失败 `_safe_add_middleware`、路由模块导入失败 `router.py:88` | `app/core/middleware_setup.py:54-68`、`app/api/v1/router.py:88-93` | 限流/安全头中间件静默缺失 → 服务照常启动无防护；业务域模块坏了端点静默消失 |
| 8 | `deps.py` 的 `get_active_user` 未使用 + 大量端点只做认证不做授权 | 同上 | 同 #2/#3 |

---

## P2 — 架构与性能

| # | 问题 | 证据 | 状态 |
|---|------|------|------|
| 1 | **事件循环被同步阻塞**：`document_service.py` 的 `extract_text`/`analyze_document` 声明 async，内部 pdfplumber/fitz/python-docx/openpyxl/OCR 全同步执行，无 `asyncio.to_thread`。单 worker 下一次大文档解析会冻结 `/health_ping`、`/readyz` | `app/services/document_service.py:79,486,527` | ⏳ 待处理（README 性能声明已加注说明） |
| 2 | `data_collector.py` 1914 行 God Class：~90 方法混杂 10 种文件导入器 + 手写 SQL DDL/INSERT 解析器 + NL→SQL + 异常检测 + 自建 sqlite 连接管理 | `app/services/data_collector.py` | ⏳ 待处理（建议拆 importer / nl2sql / schema / anomaly） |
| 3 | `bid_collusion.py` 1882 行单文件 | 同上 | ⏳ 待评估 |
| 4 | 160 处 `except ...: pass`，违反项目自身 `CLAUDE.md` 的「禁止静默」约定；其中含 `auth.py` 4 处审计日志写入被吞 | `app/**/*.py` | ⏳ 待处理 |
| 5 | pytest 三个 marker（`integration`/`smoke`/`slow`）声明后零使用，`-m smoke` 选中 0 例 | `pyproject.toml:96-101` | ✅ 已为 3 个 e2e 文件补标记 |
| 6 | 测试用 `-n auto` 与全局单例架构（`get_settings` lru_cache / 模块级 `_container` / limiter 全局 storage / brute_force 全局 guard）冲突 | `main-ci.yml:179` | ✅ 改为 `-n 0` 串行 |
| 7 | `pytest -x` 首个失败即中止，永远看不到完整失败面 | `main-ci.yml:177` | ✅ 已移除 |
| 8 | `ruff format --check` 全量基线未建立 | 新增步骤 | 🚧 `continue-on-error: true` + 显式 warning |
| 9 | 版本号 4 个值并存：README v7.1.0（已统一）/ CLAUDE.md v7.1.0 / `frontend/package.json` 6.0.0 / `.env.production` v4.0.0 / egg-info 6.0.0 | 各文件 | 🚧 pyproject 已是权威源；frontend 与旧 egg-info 未同步 |

---

## P3 — 仓库卫生

| 问题 | 量化 |
|------|------|
| `.worktrees/` 目录 | **1.45 GB / 67,119 文件** |
| `backups/` | 175.5 MB |
| `logs/` | 53.3 MB（14 个日志文件） |
| `data/` | 258.1 MB / 116 文件 |
| AI 工具目录并存：`.trae`(166) `.codeartsdoer`(838) `.workbuddy`(11) `.sisyphus`(8) `.lingma` `.mimocode` `.arts` `.claude` | 7 个 |
| 根目录 `nul`（Windows 残留 0 字节）、`审计方案2.docx`、`需求文档.docx` | — |
| 代码轮次痕迹：`app/` 内 518 处 `R<数字>` 标记，最高到 **R301** | — |

`.gitignore` 本身配置合理（`.env` 系列 / `*.key` / `*.db` / `data/.secret_key` 均已覆盖），
主要问题是运行时产物已经存在于工作区/版本库，且无清理脚本。

---

## 修复顺序建议

1. **P0 剩余**：跑一次完整 CI，确认 4 个此前必然失败的 job 现在能通过
2. **P1-1 审计哈希链接入** — 合规硬要求，收益最大
3. **P1-2/#2 + #3 鉴权查库与权限粒度** — 需改 `deps.py` 与各路由依赖，注意影响面
4. **P2-1 事件循环** — 决定 README 性能声明能否成立
5. **P3 仓库瘦身** — 一次性清理并加 pre-commit 钩子防复发