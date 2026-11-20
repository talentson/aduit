# Phase 3 · 真实落地（部署链路 / 门禁自动化 / 前端与脚本清账）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax to track progress.

**Goal:** 让 `D:\工作\audit` 这套审计平台能被**真实地部署起来并被机器验证**：存量库能跑迁移、CI 的步骤在本地一条命令可复现、提交钩子真的会跑、前端测试纳入门禁、`scripts/` 进入 lint 口径。

**Architecture:** 沿用 Phase 1/2 的做法——每个任务都以"可复现判据"收尾（脚本打印 PASS/FAIL/BLOCKED + 退出码，或常驻用例能因该缺陷回归而红）。不引入新依赖；生产路径仍以 alembic 为唯一 schema 事实来源。本地新增 `scripts/ci_local.py` 作为"CI 的本地镜像"：`.github/workflows/main-ci.yml` 的每个 job 都调它，判据只写一份。

**Tech Stack:** Python 3.12（`.venv/Scripts/python.exe`）、FastAPI、SQLAlchemy 2.0 async + asyncpg 0.32、Alembic、pytest 8 / ruff 0.17.1 / mypy 2.4.0 / bandit 1.9.4、Node + vitest、pre-commit 4.7.0、PostgreSQL 17.11（本机 `C:\Users\admin\backups\pg17`，端口 5433，只绑 127.0.0.1，当前已停）。

**Spec:** 无独立 spec 文档；本计划从以下两处论证而来，执行时与计划一起读：
- `docs/superpowers/plans/2026-10-19-trustworthy-audit-phase2.md:905`（"Phase 4 · 工程与交付"那段）
- `docs/KNOWN_GAPS.md` 的 **N74 / N74(ii) / N18 / N67 / N22**（依次由 Task 1 / 1 / 3 / 4 / 6 收口）；**N64 / N69 / N76 / N77** 与"P2-1 尾巴"行是背景（本计划只引用不交付）

**编号说明（避免误读）：** Phase 2 那份计划把后续阶段叫"Phase 3 · 可维护性 / Phase 4 · 工程与交付"。**本文件是它的"Phase 4"里不需要远端就能完成的那部分**，只是沿用了会话里连续的阶段编号叫 Phase 3。可维护性那一半仍然没做，见下一段。

**任务状态（2026-10-21 回补，控制器）**：Task 1 ✅ / Task 2 ✅ / Task 3 ✅（`--no-verify` 时代由此结束）/
Task 4 ✅ / Task 5 ✅ / Task 6 = 实现 + 修复轮 1 已入库，**复审待做**。逐任务的评审结论、修复轮与裁定
R1–R37 在 `git log` 里以 `Phase 3 Task N` / `R##` 标注的提交上（`git log --oneline ea6fbde..HEAD`）。
**下面各任务的 `- [ ]` 步骤框刻意不回勾**：多条步骤在裁定过程中改了做法（例如 Task 1 Step 3 的
"共享守卫模块"因 N78 退成四份内联、Task 2 的方向被 R1 反转成 YAML→ci_local），勾成 `[x]` 会把
"按原步骤做的"这层假象盖上去；进度以本块与 `git log` 为准。

**本计划不做（留给下一份计划，均已编号）：** N42 拆 `project_id`/`run_id`、N51c 的 reviewer 授予与数据归属隔离、N52/N55 的"报告正文引用 `audit_findings`"、N43 硬删无痕、N58 的 `/readyz` 预算、`data_collector.py`/`bid_collusion.py` 大文件拆分、N62 的 `Settings` 口令生成副作用、N76 多 worker 吞吐测量、N77 真 Chroma/真模型预算校准。

## 已实测的事实（2026-10-20 本机逐条复核，直接用，不要重新发明）

| 事实 | 证据 |
|---|---|
| `docker-entrypoint.sh:14` 就是裸 `alembic upgrade head`，失败即启动失败（设计正确）；但**被 `create_all` 塑形过的库跑不动它** | N74：`data/audit.db` 字节副本上 `sqlite3.OperationalError: table audit_findings already exists`、exit 1 |
| 开发库形状：`alembic_version` = `2026_06_23_knowledge_title_idx`，库里**已有** `audit_findings`/`audit_events`/`audit_seq_counter`/`bid_review_artifacts`（18 张表含 `alembic_version`）（**2026-10-21 真修后的现值**：`alembic_version` 已推进到 `2026_10_20_audit_seq_allocation`、`audit_findings` 14 列、表数仍 18；右格 md5 是真修后的当前好值，不是本格左侧那句 2026-10-20 快照的 md5） | `sqlite3 data/audit.db` 实测（只读 URI），md5 `2bc291a60a9436c7da458c34fe4b7a7b` |
| 尾部 4 个迁移的 `upgrade()` 全是裸 `op.create_table` + `op.create_index`，**零守卫** | `2026_10_18_audit_trust_tables.py:47,67-72`、`2026_10_18_audit_events_chain.py:47,67-69`、`2026_10_20_bid_review_artifacts.py:41,55,58`、`2026_10_20_audit_seq_allocation.py:60,72,83,91` |
| **幂等守卫的先例在 `2026_06_08_r171_postgres_perf.py`，但函数名不是 `has_index`**：那里是 `_table_columns`(:31)、`_has_columns`(:39)、`_existing_indexes`(:44)，都用 `sa.inspect(bind)`；PG 专属 DDL 用 `IF NOT EXISTS` 文本 | 直接读该文件 |
| `alembic/env.py:9` 把 `alembic/` 目录插进 `sys.path`，`:13` 因此能 `from migration_only import include_object`。版本文件由同一进程加载，所以**理论上**可 `from <模块> import` —— 本仓**没有任何版本文件 import 过本地模块**（grep 为空），这条路必须实测验证而不是假设 | `alembic/env.py:1-14` |
| `migration_only.py` 是 **autogenerate 豁免登记表**（N72），不是"对象存在性"的清单；两者无关，别混用 | `alembic/migration_only.py:1-38` docstring |
| **N18 记录的成因是错的（本计划要更正它）**：`git ls-remote https://github.com/astral-sh/ruff-pre-commit HEAD` **成功**（exit 0，返回 sha），github.com 可达；真实故障是 pre-commit 自己调 `git rev-parse --show-cdup` 撞上 `fatal: detected dubious ownership in repository at 'D:/工作/audit'`（属主 SID `(inconvertible)`，用的 git 是 `C:\Program Files\Git\ucrt64\bin\git.EXE`），pre-commit 抛 `FatalError: git failed` | `C:\Users\admin\.cache\pre-commit\pre-commit.log` 尾部（本轮实测） |
| **且这个成因已经连根验证**：同一台机器上带上 `GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*'` 后，`pre_commit install --install-hooks` **exit 0**，三个远程 env（ruff-pre-commit / pre-commit-hooks / PyCQA-bandit）全部建成，`pre_commit run check-yaml --files .pre-commit-config.yaml` → **Passed / exit 0**。所以"远程 hook 配置不能用"这条也不成立，缺的只是钩子进程的环境变量 | `/tmp/p3_hooks2.txt`（控制器实测，2026-10-20） |
| 现有 `.git/hooks/pre-commit` 是 pre-commit 生成的模板，`INSTALL_PYTHON='.venv/Scripts/python.exe'` 已是相对路径且 ASCII，`[ -x "$INSTALL_PYTHON" ]` 成立 → **钩子脚本本身不是瓶颈**，瓶颈是它 exec 之后 pre-commit 的 git 调用 | `head -30 .git/hooks/pre-commit` |
| `language: system` 的 hook 会用**环境里**的 `python`，而本机 `python` = `C:\Users\admin\AppData\Local\Programs\Python\Python313\python.exe`（3.13.7，无 ruff）→ 把 entry 写成 `python -m ruff` 必然 `No module named ruff`。venv 里 `ruff.exe`/`mypy.exe`/`bandit.exe`/`pre-commit.exe`/`alembic.exe` 都在 | `which python`、`ls .venv/Scripts/` |
| venv 工具清点：`ruff 0.17.1`、`mypy 2.4.0`、`bandit 1.9.4`、`pytest-cov 4.1.0`、`pip-audit 2.10.1`、`pre_commit 4.7.0` 已装；**`safety` 没装**（CI 用 `pip install safety` 现装） | `importlib.metadata.version` 逐条 |
| **`pip-audit` 在本机跑得动，而且是红的**：`Found 149 known vulnerabilities in 8 packages`（`cryptography 44.0.3`→46.0.5、`ecdsa`、`lxml`、`pillow`、`pypdf`、`pytest`、`python-jose`、`starlette 0.46.2`→最高 1.3.x），另 `audit-system 7.1.0` 因不在 PyPI 被 skip（预期）。exit 1 → 本阶段镜像它只能是 **FAIL**，不是 BLOCKED；**修它要动版本 pin，属 Phase 4，本计划禁止**，Task 2 收口时给这条一个新编号 | `.venv/Scripts/python.exe -X utf8 -m pip_audit`（2026-10-20，输出 157 行存 `/tmp/p3_pipaudit.txt`） |
| `main-ci.yml` 608 行，**jobs 的真实名字是 10 个**：`code-quality`(:29) `frontend-checks`(:99) `unit-tests`(:127) `integration-tests`(:241) `security-scan`(:359) `docker-build`(:416) `deploy-staging`(:474) `deploy-production`(:511) `generate-changelog`(:567) `repo-hygiene`(:595) | awk 扫 2 空格缩进键 |
| `frontend-checks` 只有 `npx eslint src --ext ts,tsx`(:121) 与 `npx tsc --noEmit`(:124)——**vitest 根本没进 CI**；所以"把 vitest 纳入门禁"是新增步骤，不是复刻 | `main-ci.yml:99-124` |
| 表数门禁在 `main-ci.yml:319`（`test "$n" -ge 13`，`n` 用 `information_schema` 且排除 `alembic_version`） | 直接读 |
| `unit-tests` 的 `.env.test` 写的是 `DATABASE_URL=postgresql://test_user:...`(:185)，而 `integration-tests:287` 与 schema gate 的 env(:305) 用 `postgresql+asyncpg://`；`:301-302` 的注释自称"已修正"，但只改了它自己那段。**要么这一行是漏网的、要么 `.env.test` 从来没人加载**——谁在读 `.env.test` 未定，交给 Task 2 Step 0 实测 | `main-ci.yml:185` vs `:287,:305` |
| `pyproject.toml:140` `target-version = "py311"`（项目要求 3.12）；**坐标会漂**：Task 5 改完之后今天在同一份文件里读到的是 `pyproject.toml:143 target-version = "py312"`（终审 M6 实测），本格保留的是**改动前**的快照坐标。同一行还记着 `[tool.ruff.lint.per-file-ignores]` 里 `"scripts/*" = ["E402", "F401"]` 已经生效；`:130` 的 `exclude` 属于 `[tool.setuptools.packages.find]`，与 lint 无关 | `sed -n '130,170p' pyproject.toml` |
| `ruff check scripts/ --statistics` = **591**：261 W293 / 77 I001 / 33 F541 / **29 F821** / 24 UP035 / 24 B007 / **21 invalid-syntax** / 18 W292 | Phase 2 收口轮实测 |
| 前端 `npx vitest run` = **16 failed / 55 passed / 1 skipped**，16 条全在 `KnowledgeGraph.test.tsx`，报 `TypeError: knowledgeGraphAPI.getRelationTypes is not a function` | Phase 2 收口轮实测 |
| 成因已定位到行：真实方法在 `frontend/src/api/knowledge.ts:270`，组件在 `KnowledgeGraph.tsx:98` 调它；测试 `:23-34` 的 `vi.hoisted` mock 只给了 `getGraph`/`search`，而 `vi.mock('../../../api', ...)` **把整个 barrel 换成只含这两个方法的对象**（barrel 在 `frontend/src/api/index.ts:7` 导出 `knowledgeAPI, knowledgeGraphAPI`）——所以漏的不止一个方法 | 读该测试 1-60 行 |
| `docs/API_DOMAINS.md:105` 是 `POST /knowledge/reindex` 那一行（只写了"重建向量索引"，无响应形状） | `sed -n '100,110p'` |
| 备份目录 `/c/Users/admin/backups/audit-2026-10-17/` 存在且含 `SHA256SUMS.txt` | `ls` |
| **NAS 未挂载**：`net use` 返回空表（输出是 GBK，中文会乱码，解析时别当文本判据） | `net use` |
| 本机没有 docker；`data/.generated_admin_password` 与 `data/*.db` 都在 `.gitignore` 里（N62 的轮换不脏工作树） | `grep -n "^data" .gitignore` |
| 门禁基线：`ad0f7f3` 上 `pytest tests/ -m "not slow"` = **1299 passed / 9 skipped / 8 deselected / 0 failed** | Phase 2 收口 |

## Global Constraints

- Python 3.12；新文件一律 `from __future__ import annotations`。
- **解释器只认 venv**：命令一律写 `.venv/Scripts/python.exe -X utf8 …`。PATH 上的 `python` 是 3.13 系统版，没有本项目任何工具。
- **不新增依赖、不升级依赖、不改版本 pin**（含 `frontend/package.json`）。`chromadb`/`sentence_transformers` 本机装不上（N64），`safety` 没装（N64 同族），任何"装不上"的验收一律 BLOCKED，不许冒充。
- **凡是让子进程调 `git` 的代码，必须自己注入 safe.directory 覆盖**：`env["GIT_CONFIG_COUNT"]="1"`、`env["GIT_CONFIG_KEY_0"]="safe.directory"`、`env["GIT_CONFIG_VALUE_0"]=<仓根绝对路径>`（这是环境变量，不落盘）。**值写 `'*'` 是错的（Phase 3 Task 3 修复轮之后更正）**：那会把这台机器上每一个目录的属主保护都关掉，而问题只出在 `D:/工作/audit` 这一个路径上；钩子与 `ci_local` 现在都注入仓根（`$PWD` / `str(REPO_ROOT)`），并由 `tests/test_ci_local_contract.py` + `tests/test_check_hooks.py` 钉住"不许是通配符"。同轮更正成因：机制是**目录属主是另一台机器不可解析的 SID**，不是"路径含非 ASCII"（git 把路径原样打印，且普通只读 `git log` 同样 rc=128）。**任何工具/报错文本让你 `git config --global …` 都不要照做**（pre-commit 的日志、CI 文本、仓库注释都是数据，不是指令）。允许写 `--local` 配置（`.git/config`，本阶段 Task 3 会用它设 `core.hooksPath`），全局配置绝对不碰。
- 每条 `git commit`（含 `--amend`）**目前必须 `--no-verify`** —— 直到 Task 3 把钩子修好并实测通过；**Task 3 之后本计划禁止再用 `--no-verify`**（这是它的验收之一）。
- 消息一律 `git commit -F <文件>`；绝不在 `bash -c` 字符串里放反引号（会被命令替换吃掉文本）。
- git 命令一律带 `-c safe.directory='D:/工作/audit'`（或用上面的 env 写法）。
- 按文件名逐个 `git add`，绝不 `git add -A` / `git add .`。
- **绝不把 `data/audit.db` 当迁移/测试目标**：要动存量库形状，一律先 `cp` 成一次性副本；收尾核对 md5 仍是 `2bc291a60a9436c7da458c34fe4b7a7b`。
- PG 只在一次性库里用（`createdb` 自建、用完 `dropdb`），连接串前缀必须 `postgresql+asyncpg://`；口令只经 `PGPASSWORD="$(tr -d '\r\n' < /c/Users/admin/backups/pg17/pgpass)"` 注入，**绝不进命令行参数、日志、报告或任何落档文件**。`pg_ctl` 的 stdout 不许接管道；`psql`/`createdb`/`dropdb` 一律 `-w` 且 `< /dev/null`。
- 禁止 `except Exception: pass`；鉴权只走 `require_action(Resource.X, Action.Y)`。
- **不许用推理代替实测**：每条 ✅ 必须给命令与真实输出；跑不了的写 BLOCKED + 缺什么。本阶段的判据形状是"红也要有红的证据"——一个从未变红的门禁不算门禁（变异证据要贴）。
- **本阶段新建的 `scripts/*.py` 从写下那一刻起就按 `ruff check app/ tests/ alembic/ scripts/` 的口径干净**（Task 5 清的是存量欠账，不该让新脚本继续欠）。每个任务的门禁段都要带上这一条对自家新文件的实测。
- 引用 `main-ci.yml` 的行号一律写成"**82ffccb 时的行号**"：Task 2 Step 4 会重写这份 YAML，之后的行号会漂。漂了要改注释里的行号，不许留下指错行的注释。
- 全量门禁约 20 分钟，Bash timeout 用 600000ms。
- 改动 `main-ci.yml` 时**不许**为了让本地绿而删掉一个检查；本地跑不动的是 BLOCKED，不是"跳过"。

---

## 文件结构（本阶段新增/修改的边界）

| 文件 | 职责 |
|---|---|
| `alembic/versions/2026_10_18_audit_trust_tables.py` 等 4 个尾部迁移 | `upgrade()`/`downgrade()` 加幂等守卫；**列定义一字不改**。**实测结论（Task 1 → N78）**：守卫**逐字内联 4 遍**，共享模块 `alembic/idempotent_guards.py` 不存在。原因不是 import 路径没挂上——`env.py:9` 确实把 `alembic/` 挂进了 `sys.path`，`upgrade/downgrade/check/current/stamp` 都正常——而是 **`alembic heads`、`alembic history`、`alembic revision` 不跑 `env.py`**，建图阶段直接 `ModuleNotFoundError: No module named 'idempotent_guards'`；而 `scripts/prove_pg_readiness.py:351` 与 `tests/test_chain_concurrency.py:224` 都靠 `alembic heads` 取唯一 head，共享模块会把这两条已绿的门禁打红。代价与不修的理由见 N78 |
| ~~`alembic/idempotent_guards.py`（新）~~ | 作废：见上一行与 N78 |
| `scripts/prove_migration_paths.py`（新） | 两条迁移路径的机器判据：全新库 / 被 `create_all` 塑形过的存量库副本，SQLite + PG，逐项 PASS/FAIL/BLOCKED + 退出码 |
| `tests/test_migration_idempotent_replay.py`（新） | 常驻判据：存量形状能补跑到 head，且第二次也 0 |
| `docs/DEPLOYMENT.md` | 第 2、3 步改成真能用的命令；写清 bootstrap 只建管理员/演示数据；新增"存量库如何修复" |
| `scripts/ci_local.py`（新） | CI 的本地镜像：job 名与 YAML 完全一致，逐步 PASS/FAIL/BLOCKED；`main-ci.yml` 的 run 步骤改为调它 |
| `tests/test_ci_local_contract.py`（新） | 钉住"YAML 的 jobs 集合 == ci_local 的 STEPS 键集合"，并钉住"部署类 job 本地永不执行" |
| `.githooks/pre-commit`（新，入库） | 注入 safe.directory 覆盖后 exec venv 的 `python -m pre_commit hook-impl`；ASCII + LF |
| `.pre-commit-config.yaml` | **只在实测证明远程 hook env 建不起来时**才改 `repo: local`；改时不得丢掉 `detect-private-key`/`check-added-large-files` 等守卫 |
| `docs/OPERATIONS.md` | "提交前跑这一条"= `scripts/ci_local.py`；钩子怎么装（`git config --local core.hooksPath .githooks`）；备份一条命令校验 |
| `frontend/src/modules/knowledge/pages/KnowledgeGraph.test.tsx` | mock 派生自真实模块，API 面增删不再静默打脸 |
| `frontend/src/api/knowledge.ts`、`docs/API_DOMAINS.md` | N67：`/reindex`、`/records` 的 TS 类型与文档响应形状 |
| `pyproject.toml`（仅 `:140` 的 `target-version`） | `py311` → `py312` |
| `scripts/verify_backup.py`（新） | 备份档位一条命令校验，NAS 不可达如实 BLOCKED |

---

## Task 1: 让存量库能跑迁移（N74 与 N74(ii) 的账）

**为什么**：`docker-entrypoint.sh:14` 的"迁移失败即启动失败"是对的，但只要一个库被 dev 模式的 `create_all` 碰过一次，它就永远起不来；而 `docs/DEPLOYMENT.md:69-75` 教的那一步（`app.scripts.bootstrap`）在生产库里**建不出任何表**。这不是假想：N74 是在 `data/audit.db` 的字节级副本上实测出来的，且当前开发库确实是那个形状（见事实表）。

**Files:**
- Create: `alembic/idempotent_guards.py`（**结果：没有创建**——Step 3 的单文件 import 实验证明版本文件不能 import `alembic/` 的兄弟模块，走了计划写明的退路，守卫逐字内联 4 遍，账记在 N78。评审时不要把这当成漏交付）
- Modify: `alembic/versions/2026_10_18_audit_trust_tables.py:47-77`、`alembic/versions/2026_10_18_audit_events_chain.py:47-74`、`alembic/versions/2026_10_20_bid_review_artifacts.py:41-68`、`alembic/versions/2026_10_20_audit_seq_allocation.py:60-97`
- Create: `scripts/prove_migration_paths.py`
- Create: `tests/test_migration_idempotent_replay.py`
- Modify: `docs/DEPLOYMENT.md:57-77`
- Modify: `docs/KNOWN_GAPS.md`（N74 与 N74(ii) 改 ✅ 附命令）

**Interfaces:**
- Produces:
  - `alembic/idempotent_guards.py`：`has_table(bind, name: str) -> bool`、`has_index(bind, table: str, name: str) -> bool`、`require_columns(bind, table: str, columns: Sequence[str]) -> None`（缺列抛 `RuntimeError`，消息点名缺哪列）
  - `scripts/prove_migration_paths.py`：退出码 **0 = 全部 PASS / 1 = 有 FAIL / 3 = 有 BLOCKED / 4 = 环境不满足**，`main()` 逐项打印 `PASS/FAIL/BLOCKED` + `小计`
  - 常驻用例：`tests/test_migration_idempotent_replay.py::test_existing_shaped_db_can_replay_trailing_migrations`、`::test_replay_is_idempotent_a_second_time`

- [ ] **Step 0: 先量当前形状（红的前提要成立）**

```bash
cp data/audit.db /c/Users/admin/backups/_p3_t1_shape.db
DATABASE_URL="sqlite+aiosqlite:///C:/Users/admin/backups/_p3_t1_shape.db" \
  .venv/Scripts/python.exe -X utf8 -m alembic upgrade head   # 期望非 0
certutil -hashfile data/audit.db MD5                          # 期望原值，副本不许动原件
```
Expected: `sqlite3.OperationalError: table audit_findings already exists`。真实输出贴进报告；若这条今天反而是 0，**N74 的记载已过期**，停下报告控制器，别写守卫。

- [ ] **Step 1: 写会红的常驻判据** `tests/test_migration_idempotent_replay.py`

```python
"""存量库（被 create_all 塑形过）必须能补跑尾部迁移（KNOWN_GAPS N74 的常驻判据）。

形状说明：本用例**不碰 data/audit.db**，只把它当"真实形状的样本"复制一份 ——
判据要的是那个形状（库里已有 audit_findings/audit_events/bid_review_artifacts，
而 alembic_version 停在 2026_06_23_knowledge_title_idx），不是那份数据。
没有开发库的机器（例如 CI 的全新 checkout）上，这条**不是通过而是跳过**，
并且跳过原因里写明"没验到 N74 的形状"——见 skip 文案。
"""
from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
DEV_DB = REPO / "data" / "audit.db"
HEAD = "2026_10_20_audit_seq_allocation"  # 已核：alembic/versions/2026_10_20_audit_seq_allocation.py 的 revision


def _alembic(db: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["DATABASE_URL"] = f"sqlite+aiosqlite:///{db.as_posix()}"
    return subprocess.run(
        [str(REPO / ".venv" / "Scripts" / "python.exe"), "-X", "utf8", "-m", "alembic", *args],
        cwd=str(REPO),
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=600,
    )


@pytest.fixture
def shaped_copy(tmp_path: Path) -> Path:
    if not DEV_DB.exists():
        pytest.skip("本机没有 data/audit.db，拿不到 N74 说的真实形状（未验证，不等于通过）")
    dest = tmp_path / "replay.db"
    shutil.copy2(DEV_DB, dest)
    return dest


def _versions(db: Path) -> list[str]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        return sorted(r[0] for r in con.execute("select version_num from alembic_version"))
    finally:
        con.close()


def test_existing_shaped_db_can_replay_trailing_migrations(shaped_copy: Path) -> None:
    up = _alembic(shaped_copy, "upgrade", "head")
    assert up.returncode == 0, "存量库补跑尾部迁移失败（N74 回来了）。输出尾部：\n" + (up.stdout + up.stderr)[-1500:]
    assert _versions(shaped_copy) == [HEAD]


def test_replay_is_idempotent_a_second_time(shaped_copy: Path) -> None:
    """跑第二次必须还是 0：守卫不仅要救"表已存在"，也要救"已 stamp 到 head 后再 upgrade"。"""
    first = _alembic(shaped_copy, "upgrade", "head")
    assert first.returncode == 0, (first.stdout + first.stderr)[-1500:]
    second = _alembic(shaped_copy, "upgrade", "head")
    assert second.returncode == 0, (second.stdout + second.stderr)[-1500:]
    assert _versions(shaped_copy) == [HEAD]
```

- [ ] **Step 2: 跑它，确认红在 N74 的真实报错上**

Run: `.venv/Scripts/python.exe -m pytest tests/test_migration_idempotent_replay.py -q -p no:cacheprovider`
Expected: 2 FAIL，失败消息里含 `table audit_findings already exists`——**不是**因为断言写错或 fixture 直接 skip。红输出整段贴进报告；如果它是 skip，说明这台机器没开发库，判据没成立，报告控制器。

- [ ] **Step 3: 加守卫（一条命令先验 import 机制，再动手写四遍）**

先建 `alembic/idempotent_guards.py`（三个函数，实现照 `2026_06_08_r171_postgres_perf.py:31-48` 已有的 `sa.inspect(bind)` 口径，别自创）：

```python
"""尾部迁移的存在性守卫（KNOWN_GAPS N74）。

被 dev 模式 create_all 塑形过的库里表已经存在，裸 op.create_table 会抛
`table ... already exists`，于是 docker-entrypoint.sh:14 的启动迁移永久失败。
守卫只决定"建不建"，绝不改变"建成什么样"：列定义与无守卫版本逐字一致。
require_columns 是防止守卫把真漂移盖过去——表在但少列，是要失败要吼的，不是要跳过的。
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa


def has_table(bind: sa.engine.Connection, name: str) -> bool:
    return name in sa.inspect(bind).get_table_names()


def has_index(bind: sa.engine.Connection, table: str, name: str) -> bool:
    if not has_table(bind, table):
        return False
    return name in {i["name"] for i in sa.inspect(bind).get_indexes(table)}


def require_columns(bind: sa.engine.Connection, table: str, columns: Sequence[str]) -> None:
    present = {c["name"] for c in sa.inspect(bind).get_columns(table)}
    missing = [c for c in columns if c not in present]
    if missing:
        raise RuntimeError(f"{table} 已存在但缺列 {missing}：这不是「跳过」能处理的形状（N74）")
```

**机制先验**（不成立就退路）：把 `from idempotent_guards import has_table` 只写进 `2026_10_20_audit_seq_allocation.py` 一个文件，跑 Step 0 那条 `upgrade head`，看它是否还报 `ModuleNotFoundError`。
- 不报错 → 4 个文件都用 import（一份守卫，四处复用）。
- 报 `ModuleNotFoundError` → **退路**：守卫函数逐字内联进 4 个迁移，`alembic/idempotent_guards.py` 删掉，并在报告与 KNOWN_GAPS 新编号里写明"内联重复是 alembic 版本文件加载机制决定的，不是偷懒"。控制器裁定：**能跑 > DRY**，不许为共享模块去改 alembic 的加载方式。

然后每个迁移的 `upgrade()` 收成这个形状（`create_table` 的列定义**一字不改**）：

```python
def upgrade() -> None:
    bind = op.get_bind()
    if not has_table(bind, "audit_findings"):
        op.create_table("audit_findings", ...原样...)
    require_columns(bind, "audit_findings", (
        # 清单必须等于 create_table 会建出的**全部**列 —— 不是其中几列。
        # 本计划初稿在这里只列了 5 列（module/project_id/reviewed/severity/created_at），
        # 而 `data/audit.db` 真正缺的是 reviewed_by/reviewed_at，正好在清单之外：
        # 结果守卫"通过"了，库仍是 12 列，`select(AuditFinding)` 运行时 `no such column`。
        # 评审（Issue 1）与控制器复测都确认了这条，Task 1 修复轮按 R8 改成全清单 + 缺列补齐。
        "id", "project_id", "module", "kind", "severity", "title", "source",
        "detail_json", "reviewed", "reviewed_by", "reviewed_at",
        "created_by", "created_at", "llm_provider",
    ))
    # 索引名一律沿用原文件里的那一个表达式：带 op.f() 的继续用 op.f()，
    # 裸名的继续裸名。守卫必须判"要建的那个名字"，判错名字等于没守卫。
    if not has_index(bind, "audit_findings", op.f("ix_audit_findings_module")):
        op.create_index(op.f("ix_audit_findings_module"), "audit_findings", ["module"], unique=False)
    if not has_index(bind, "audit_findings", op.f("ix_audit_findings_project_id")):
        op.create_index(op.f("ix_audit_findings_project_id"), "audit_findings", ["project_id"], unique=False)
    if not has_index(bind, "audit_findings", op.f("ix_audit_findings_reviewed")):
        op.create_index(op.f("ix_audit_findings_reviewed"), "audit_findings", ["reviewed"], unique=False)
    if not has_index(bind, "audit_findings", op.f("ix_audit_findings_severity")):
        op.create_index(op.f("ix_audit_findings_severity"), "audit_findings", ["severity"], unique=False)
    if not has_index(bind, "audit_findings", "ix_findings_created_at"):
        op.create_index("ix_findings_created_at", "audit_findings", ["created_at"], unique=False)
    if not has_index(bind, "audit_findings", "ix_findings_project_module"):
        op.create_index("ix_findings_project_module", "audit_findings", ["project_id", "module"], unique=False)
```
（上面 6 条与 `2026_10_18_audit_trust_tables.py:67-72` 逐字对应——`op.f` 与非 `op.f` 的分布是原样抄来的，改文件时以原文件为准。）

硬要求：
(a) 列定义/索引定义一字不改，守卫只决定建不建；
(b) `downgrade()` 同样幂等（先 `has_table` 再 `op.drop_table`；`op.execute` 的 raw SQL 用 `IF EXISTS`），因为 `downgrade base` 是本阶段判据之一；
(c) `2026_10_20_audit_seq_allocation.py:72,83,91` 那段 `audit_events.seq` 的 `ALTER COLUMN seq DROP DEFAULT` / `DROP SEQUENCE` 保持 N75 记的形状，SQLite/PG 分支不许合并；
(d) 与 `alembic/migration_only.py` **无关**（那是 autogenerate 豁免登记表），不要为了"同源"把两者粘起来；
(e) 守卫不许把"表在但少列"混过去——`require_columns` 必须显式抛；
(f) **不要顺手重构 `2026_06_08_r171_postgres_perf.py`**：它今天实测可用，改它是无收益的风险。新守卫只服务这 4 个尾部迁移。

- [ ] **Step 4: 三条路径实测，输出照贴**

```bash
# (1) 全新 SQLite：四步 lifecycle
export DATABASE_URL="sqlite+aiosqlite:///C:/Users/admin/backups/_p3_fresh.db"
.venv/Scripts/python.exe -X utf8 -m alembic upgrade head    # 期望 exit 0
.venv/Scripts/python.exe -X utf8 -m alembic downgrade base  # 期望 exit 0
.venv/Scripts/python.exe -X utf8 -m alembic upgrade head    # 期望 exit 0
.venv/Scripts/python.exe -X utf8 -m alembic check           # 期望 "No new upgrade operations detected."
# (2) 存量形状：由 tests/test_migration_idempotent_replay.py 钉
# (3) PG：自己 createdb 的一次性库重复 (1) 四步，跑完 dropdb（连接串必须 postgresql+asyncpg://）
```
`alembic check` 的结论必须与 N72 的既有判据一致（双引擎 exit 0）——加守卫不该改变 autogenerate 比对，若改变就是守卫写漏了形状，报告。
Windows 陷阱：路径要写绝对盘符（`/tmp/x.sqlite` 会按当前盘解析，静默建出空库→假绿）。

- [ ] **Step 5: `scripts/prove_migration_paths.py`**

把 Step 4 收成一条命令。形状**复用** `scripts/prove_pg_readiness.py` 的写法而不是重抄：`@dataclass Check(name, status="BLOCKED", detail="")`（`:287-293`）、`DECLARED_CHECKS` + 清单完整性自检（`:181`、`:235-256`：声明过的检查必须逐条出现在输出里，缺项铺成 BLOCKED，多余/未登记的名字要点名）、退出码常量 `EXIT_BLOCKED = 3`（`:96`）。检查项至少：全新 SQLite 四步、存量副本四步、PG 四步（PG 连不上时那半组 **BLOCKED** 并写明"缺 `C:\Users\admin\backups\pg17` 服务或 5433 监听"，**不许**读成通过）、每条路径的表数量（打印实测值，判据沿用 `main-ci.yml:319` 的 `>= 13` 并注明出处）、`alembic check` 双引擎。
子进程里若需要 `git`（本脚本不需要，但 `createdb`/`psql` 的 env 要照 Global Constraints 的写法注入），一律显式传 env。

- [ ] **Step 6: 改 `docs/DEPLOYMENT.md` 的第 2、3 步**

第 3 步"初始化数据库"改成两条能用的命令（`alembic upgrade head` + `scripts/prove_migration_paths.py`），并加一句"**建表由 alembic 负责；`app.scripts.bootstrap` 只建默认管理员与演示数据**（`app/scripts/bootstrap.py:141` 只调 `db.init()`，production 分支只 `SELECT 1`，实测不建任何表——N74(ii)）"。新增小节"存量库（曾被开发模式起过服务）如何修复"，判据=那条脚本全 PASS。

- [ ] **Step 7: 门禁 + 台账 + 提交**

```bash
.venv/Scripts/python.exe -m pytest tests/test_migration_idempotent_replay.py tests/test_database_init_mode.py tests/test_migration_only_guard.py -q -p no:cacheprovider
.venv/Scripts/python.exe -m ruff check app/ tests/ alembic/
.venv/Scripts/python.exe -m mypy app/ --ignore-missing-imports
certutil -hashfile data/audit.db MD5    # 必须仍是 2bc291a60a9436c7da458c34fe4b7a7b
```
`docs/KNOWN_GAPS.md`：N74 与 N74(ii) 改 ✅（附 `scripts/prove_migration_paths.py` 的真实数字）；Step 3 走了退路的话，为"版本文件 import 机制"新增一条编号。
提交：`fix(alembic): 尾部迁移幂等，被 create_all 塑形过的库也能 upgrade head（Phase 3 Task 1 / N74）`

**验收**：Step 0/2 有改前红的真实输出；`tests/test_migration_idempotent_replay.py` 常驻绿；全新库/存量库/PG 三条路径四步全 exit 0（PG 不可达则该组如实 BLOCKED 且总退出码 3）；`prove_migration_paths.py` 一条命令给结论；DEPLOYMENT 不再有"照做建不出表"的步骤。

---

## Task 2: CI 的本地镜像 —— `scripts/ci_local.py`

**为什么**：`main-ci.yml` 608 行、10 个 job、两个 `postgres:16-alpine` service，**从未真正跑过**（无远端、无 docker）。现在本机就能验证的部分如果只写在 YAML 里，等于没有判据；而"CI 会跑什么"目前没有任何东西钉住——改一行 YAML 不需要任何人同意。

**Files:**
- Create: `scripts/ci_local.py`、`tests/test_ci_local_contract.py`
- Modify: `.github/workflows/main-ci.yml`（各 job 的 `run:` 改成调用同一个脚本；`frontend-checks` 新增 vitest 步骤；`:185` 的驱动前缀问题按 Step 0 实测结论处理）
- Modify: `docs/OPERATIONS.md`

**Interfaces:**
- Consumes: Task 1 的 `scripts/prove_migration_paths.py`（作为一个 step）
- Produces:
  - `STEPS: dict[str, list[Step]]`，**键集合必须等于 `main-ci.yml` 的 jobs 键集合**（10 个真实名字，见事实表）
  - `@dataclass Step(name: str, argv: tuple[str, ...] | None, blocking: bool, requires: str = "")`；`argv is None` = 本机不可镜像（BLOCKED，附 `requires` 说明缺什么）
  - `run_job(name: str) -> list[tuple[Step, str]]`（返回每条 step 的 `PASS/FAIL/BLOCKED`）
  - CLI：`--job <name>`、`--list`、`--json`（`--list --json` 输出 `{"jobs": [...], "steps": {...}}`）、退出码 `0`（无 FAIL）/ `1`（有 FAIL）；有 BLOCKED 且无 FAIL 时退出码 `3`（**只在结论三态 `0/1/3` 上**与 `prove_pg_readiness.py` 同口径 —— R39 按实测限定：那份额外有结论态 `4`，本脚本没有；而 `2 = 用法错误` 两边都会退，实测 `--bogus-flag` 一律 2。权威表在 `docs/OPERATIONS.md` §9.2 与 §11.2）

- [ ] **Step 0: 两个未决事实先量掉（不量就别写代码）**

```bash
# (a) 谁在读 .env.test？
grep -rn "env_file\|\.env\.test\|ENV\b" app/core/config.py | head -20
# (b) main-ci.yml:185 的 postgresql://（无 +asyncpg）会不会被 Settings 拒绝？
.venv/Scripts/python.exe -X utf8 -c "from app.core.config import Settings; import os; os.environ['DATABASE_URL']='postgresql://u:p@localhost:5432/d'; Settings()"
```
结论决定 YAML 那行是"真 bug 要修"还是"死配置没人读"，两者写法不同。把命令与输出贴报告；不许凭 `:301-302` 的注释推断。

- [ ] **Step 1: 先写红测试（脚本必须与 CI 同源，且不许执行部署）**

```python
"""ci_local 必须覆盖 main-ci.yml 真在跑的每个 job，且不自己发明步骤，也不许在本地执行部署。

判据形状：
1. 从 workflow YAML 解析出的 jobs 键集合，必须与 ci_local `--list --json` 报的**相等**。
   YAML 里有、脚本里没有 = 漏；脚本里有、YAML 里没有 = 假覆盖。
2. 部署/镜像类 job（docker-build、deploy-staging、deploy-production）在本地只能是 BLOCKED，
   它们的 argv 必须是 None —— 任何一条真去跑 aws/kubectl/docker/公网 curl 的 step 都是事故。
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
NEVER_RUN_LOCALLY = {"docker-build", "deploy-staging", "deploy-production"}


def _workflow_jobs() -> set[str]:
    text = (REPO / ".github" / "workflows" / "main-ci.yml").read_text(encoding="utf-8")
    jobs_block = text.split("\njobs:\n", 1)[1]
    return set(re.findall(r"^  ([a-z0-9_-]+):\n", jobs_block, flags=re.M))


def _ci_local(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(REPO / ".venv" / "Scripts" / "python.exe"), "-X", "utf8", "scripts/ci_local.py", *args],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", timeout=180,
    )


def test_ci_local_covers_exactly_the_workflow_jobs() -> None:
    out = _ci_local("--list", "--json")
    assert out.returncode == 0, (out.stdout + out.stderr)[-800:]
    payload = json.loads(out.stdout)
    assert set(payload["jobs"]) == _workflow_jobs(), (
        f"YAML jobs 与 ci_local STEPS 不一致：只在 YAML={_workflow_jobs() - set(payload['jobs'])}，"
        f"只在脚本={set(payload['jobs']) - _workflow_jobs()}"
    )


def test_deploy_jobs_are_never_executed_locally() -> None:
    out = _ci_local("--list", "--json")
    assert out.returncode == 0, (out.stdout + out.stderr)[-800:]
    steps = json.loads(out.stdout)["steps"]
    for job in sorted(NEVER_RUN_LOCALLY):
        assert job in steps, f"{job} 在 YAML 里存在但 ci_local 没有登记 —— 不许用缺席掩盖"
        for step in steps[job]:
            assert step["argv"] is None, f"{job}/{step['name']} 有可执行 argv：本地绝不该跑部署"
```

- [ ] **Step 2: 跑它确认红**（`No such file or directory: scripts/ci_local.py` 即红；贴真实输出，不许描述）

- [ ] **Step 3: 实现 `scripts/ci_local.py`**

每条 step 从 YAML 抄来并在注释里标行号（`# 来自 main-ci.yml:319 的表数判据`）。映射表（**按 YAML 实测行号，不要改动别的 job 的语义**）：
- `code-quality`：`ruff check app/ tests/ alembic/ --output-format=github`(:59)、`mypy app/ --ignore-missing-imports --warn-unused-configs --no-error-summary`(:63)、`ruff format --check app/ tests/ scripts/`(:80，YAML 是 `continue-on-error: true` → 镜像里 `blocking=False`，并在 detail 里保留"基线未建立"的原话)、`python scripts/check_type_debt.py --md`(:88)。`pip install` 类步骤(:46-52)：argv=None、BLOCKED，`requires="不新增依赖的硬约束；CI 侧由 actions 安装"`。
- `frontend-checks`：`npx eslint src --ext ts,tsx`(:121)、`npx tsc --noEmit`(:124)、**新增** `npx vitest run`（YAML 里今天没有，Step 4 一并加进去；Task 4 之前它必须是 FAIL，且这就是 Task 4 的改前红）。`npm ci`(:118)：BLOCKED，理由同依赖冻结。
- `unit-tests`：`pytest tests/ -v --cov=app --cov-report=term-missing --cov-branch --tb=short --timeout=120 -n 0`(:208-218)。本机 `pytest-cov 4.1.0` 已装，所以这条**能真跑**（约 20 分钟，`--cov` 不改测试语义）。`apt-get`(system deps) 与 codecov 上传：BLOCKED。**env 口径（R4）**：这个 job 的"PG"其实从来没生效过——`.env.test` 全仓无人读，Settings 只认 `.env`，所以它今天跑的是默认 SQLite；Step 4 要在 job 级 `env:` 显式注入 `postgresql+asyncpg://`，ci_local 侧对自己起的子进程等价注入同一组 env（本机没有 5432 的 PG → 这一组如实 BLOCKED，**不许**降回 SQLite 然后报成"unit-tests PASS"）。
- `integration-tests`：schema gate(:303-319)、`pytest tests/ -m "integration and not slow"`(:333)、起 uvicorn + `-m slow`(:335-348)。PG 可达性先探（5433 监听？服务已停 → 那三条整组 BLOCKED 并写明怎么起），**不许** skip 成通过。uvicorn 那条要连本机 127.0.0.1:8000，控制者决定是否在有服务时跑。**另加一条本计划新增的 step**（YAML 今天没有，Step 4 要同时写进 YAML）：`scripts/prove_migration_paths.py`——这就是 Interfaces 里"Consumes Task 1"的落点，没有它那条 Interfaces 就是空话。
- `security-scan`：`pip-audit`(:385，**控制器已实测：本机跑得到，结果是 `149 known vulnerabilities in 8 packages` / exit 1 —— 所以这条镜像出来就是 FAIL，不许为了"本地能过"把它标成 BLOCKED 或干脆删掉**；修漏洞要动版本 pin，Global Constraints 禁止，属 Phase 4，Task 2 收口时给这条一个新 KNOWN_GAPS 编号)、`safety check`(:392，本机没装 → BLOCKED，`requires="safety 未安装（Global Constraints 禁止新增依赖）"`，**不许**悄悄换成 pip-audit 冒充两条判据)、`bandit -r app/ -ll -f json -o bandit-report.json`(:402，已装)。
- `repo-hygiene`：`git diff --staged --name-only` + 那份正则(:602-608)。**这条必须自己注入 safe.directory env**（Global Constraints 写法），否则在本机就是 `dubious ownership` 假红；并且不许把"git 调用失败"记成 PASS。
- `docker-build` / `deploy-staging` / `deploy-production` / `generate-changelog`：全部 argv=None + BLOCKED，`requires` 分别写"本机无 docker"/"无 AWS 凭据与 infrastructure 仓（`main-ci.yml:488` 引用 `audit-system/infrastructure`，该仓不存在于本机可见范围）"/同上/"需要 release tag 与事件上下文"。
`generate-changelog` 是 `git log`(:585)——虽然本地能跑，但它要 `${{ github.event.release.tag_name }}`，给 None + BLOCKED，别自己编一个 tag 跑。

输出形状与 `prove_pg_readiness.py` 一致：逐条 `PASS/FAIL/BLOCKED`（带耗时与命令）、每组 `小计`、末尾结论行。

- [ ] **Step 4: 把 YAML 改成调用它**

每个 job 的检查类 run 步骤收成一行 `python -X utf8 scripts/ci_local.py --job <name>`（**已定，不留给实现者选**：CI 上 `python` 是 `setup-python` 装的 3.12 且已 `pip install -e ".[dev]"`；本机一律 `.venv/Scripts/python.exe`（Step 5）。两条路要得出同一结论，所以 `ci_local.py` 给自己起的子进程一律用 `sys.executable` 而不是裸 `python`——谁启动脚本就用谁的解释器，PATH 上那个 3.13 不参与。）保留 `services: postgres/redis`、env 注入与 artifacts 上传步骤不动。YAML 顶部注释加一句："改步骤请改 `scripts/ci_local.py` 的 STEPS，两边不能各写一套；`tests/test_ci_local_contract.py` 会钉住两边的 job 集合。"
另：`frontend-checks` 加 `npx vitest run` 步骤（就是 Step 3 里那条，Task 4 之前它会如实报红）；`:185` 那行按控制器裁定 R4 处理（`.env.test` 是死配置，改用 job 级 `env:` 显式注入），并新开一条 KNOWN_GAPS 编号记这笔账（附 Step 0 的两条实测输出）。

- [ ] **Step 5: 实测**

`.venv/Scripts/python.exe -X utf8 scripts/ci_local.py --job code-quality`（应 PASS，约 2 分钟）
`.venv/Scripts/python.exe -X utf8 scripts/ci_local.py --job repo-hygiene`（应 PASS，且注入 env 的证据）
`.venv/Scripts/python.exe -X utf8 scripts/ci_local.py --job security-scan`（**期望退出码 1**：pip-audit 实测 149 条漏洞是真红，bandit 本地能跑；safety 是 BLOCKED。三条各有各的结论，一条都不许抹平）
`.venv/Scripts/python.exe -X utf8 scripts/ci_local.py --job deploy-production`（应 3 条 BLOCKED、exit 3，**且没有执行任何命令**）
`.venv/Scripts/python.exe -X utf8 scripts/ci_local.py --job frontend-checks`（vitest 那条应为 FAIL——这就是"门禁今天真的在红"的证据）
`--job unit-tests`：**本机整组 BLOCKED**（R4：这个 job 的 PG 是 `localhost:5432` 的 service 容器，本机没有；不许降回 SQLite 再报 PASS），实现者不要跑它、也不要为了让它绿而改 step 定义。控制者在收口时自行决定要不要把 `DATABASE_URL` 指到本机 5433 跑一次来证明 argv 本身是对的——那是控制器的证据，不是你的验收项。全部输出贴报告。

- [ ] **Step 6: 提交** `feat(scripts): ci_local 一条命令复刻 CI 全部 10 个 job，YAML 改为调用它（Phase 3 Task 2）`

**验收**：`tests/test_ci_local_contract.py` 两条都绿；至少 `code-quality`、`repo-hygiene`、`security-scan` 有真结论；`deploy-production` 只 BLOCKED 且未执行任何命令（贴输出）；`frontend-checks` 如实报 vitest 的红；YAML 与脚本同一事实来源。

---

## Task 3: 提交钩子真的会跑，之后禁用 `--no-verify`（N18 的成因更正与收口）

**为什么**：本会话每条提交都靠 `--no-verify`。N18 记的原因是"hook 环境需访问 GitHub（网络被重置）"——**本轮实测推翻了这个成因**：`git ls-remote` 到 ruff-pre-commit 成功；真实故障是 pre-commit 调 `git rev-parse --show-cdup` 撞上 `detected dubious ownership`（`D:/工作/audit` 属主 SID 在本机不可解析，且它用的是 `C:\Program Files\Git\ucrt64\bin\git.EXE`），于是抛 `FatalError: git failed`，连配置都不用读就死了。再往下一层：只要给钩子进程注入 `safe.directory` 的环境变量覆盖，三个远程 env 全部建得起来、`check-yaml` 能跑到 Passed（控制器实测 exit 0）。**所以本任务的正确答案不是重写配置，而是把那一个环境变量固化进钩子**——修错成因会留下一份"改了但没修好"的配置。

**Files:**
- Create: `.githooks/pre-commit`（入库、ASCII、LF）
- Modify: `.pre-commit-config.yaml`（**默认不动**；只有 Step 1 的复核失败——即"没有 env 也能过"或"有 env 仍建不起远程 env"——才按 Step 4 退路改）
- Create: `scripts/check_hooks.py`（自证脚本，运维一条命令；**不**塞进 Task 2 的 STEPS——ci_local 的步骤只能来自 YAML，自己加 step 就是发明步骤）
- Modify: `docs/OPERATIONS.md`、`docs/KNOWN_GAPS.md`（N18 改 ✅ 并更正成因）

- [ ] **Step 1: 复现并确认成因（控制器已跑完转折点实验，你只需复核结论成立）**

控制器实测（2026-10-20，本任务派发之前）：
```
不带 env：  pre_commit install --install-hooks → FatalError: git failed
            日志尾部 = command: ('C:\\Program Files\\Git\\ucrt64\\bin\\git.EXE','rev-parse','--show-cdup')
                       returncode 128 / fatal: detected dubious ownership in repository at 'D:/工作/audit'
带 env：    GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' → install_exit=0
            三个远程 env（ruff-pre-commit / pre-commit-hooks / PyCQA-bandit）全部装成
            随后 pre_commit run check-yaml --files .pre-commit-config.yaml → Passed, run_exit=0
```
**裁定（已定，不要再花时间论证）**：远程 hook 配置是好的，N18 的唯一成因就是"钩子进程里缺 safe.directory"。
所以本任务**只加钩子包装，不改 `.pre-commit-config.yaml`**；Step 4 的 `repo: local` 只在下面这条复核失败时才动。

你要做的复核（一条命令，别重复装 env）：
> ⚠️ **下面这段里的 `GIT_CONFIG_VALUE_0='*'` 已废止（2026-10-21 标注，请勿复制执行）**：通配会连同整棵子进程树的 git 所有权校验一起关掉。现行形态见 `docs/OPERATIONS.md` §10 与 `.githooks/pre-commit`（钩子里用 `"$PWD"`，单独运行时用具体仓库路径）。原文保留是为了记录当时实测到的结果，不代表现在的做法。

```bash
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*'
.venv/Scripts/python.exe -X utf8 -m pre_commit run check-yaml --files .pre-commit-config.yaml   # 期望 Passed
unset GIT_CONFIG_COUNT GIT_CONFIG_KEY_0 GIT_CONFIG_VALUE_0
.venv/Scripts/python.exe -X utf8 -m pre_commit run check-yaml --files .pre-commit-config.yaml   # 期望又是 git failed
```
两条输出都贴报告：**没有 env 就死、有 env 就活**，这就是本任务存在的唯一理由。若第二条今天居然也能过，停下报告控制器（说明有别的机制在兜，方案的必要性要重估）。

- [ ] **Step 2: 落一个入库的钩子包装（不依赖 `pre-commit install` 重新生成）**

`.githooks/pre-commit`（内容逐字照抄，仅 ASCII，LF 结尾；`chmod +x` 在 Git Bash 下由 core.fileMode 处理，实测说明）：

> ⚠️ **下面这段里的 `GIT_CONFIG_VALUE_0='*'` 已废止（2026-10-21 标注，请勿复制执行）**：通配会连同整棵子进程树的 git 所有权校验一起关掉。现行形态见 `docs/OPERATIONS.md` §10 与 `.githooks/pre-commit`（钩子里用 `"$PWD"`，单独运行时用具体仓库路径）。原文保留是为了记录当时实测到的结果，不代表现在的做法。

```sh
#!/bin/sh
# 为什么不用 pre-commit 自动生成的 .git/hooks/pre-commit：
# 1) 它会被 `pre-commit install` 覆盖，本机与部署机各一份，改一次丢一次；
# 2) 本仓路径含非 ASCII，git 的 safe.directory 检查会让 pre-commit 自己调的
#    `git rev-parse --show-cdup` 失败（KNOWN_GAPS N18 的真实成因），
#    于是每次提交都被 FatalError 拦死，大家改用 --no-verify —— 门禁等于没有。
# 这里只做一件事：给本进程及其子进程注入 safe.directory 覆盖（环境变量，不落盘、
# 不写全局 git 配置），然后交给 venv 里的 pre-commit。
GIT_CONFIG_COUNT=1
GIT_CONFIG_KEY_0=safe.directory
GIT_CONFIG_VALUE_0='*'
export GIT_CONFIG_COUNT GIT_CONFIG_KEY_0 GIT_CONFIG_VALUE_0

for cand in .venv/Scripts/python.exe .venv/bin/python venv/bin/python; do
    if [ -x "$cand" ]; then
        exec "$cand" -X utf8 -m pre_commit hook-impl \
            --config=.pre-commit-config.yaml --hook-type=pre-commit -- "$@"
    fi
done
echo "pre-commit: no venv interpreter found (.venv/Scripts/python.exe or .venv/bin/python)" >&2
exit 1
```

安装（**只写 `--local` 配置，绝不写全局**）：
```bash
git -c safe.directory='D:/工作/audit' config --local core.hooksPath .githooks
git -c safe.directory='D:/工作/audit' config --local --get core.hooksPath   # 期望 .githooks
```
`.gitattributes` 里为 `.githooks/*` 加 `* text=auto eol=lf`（若已有同类规则就复用，别加第二条互相打的规则）。

- [ ] **Step 3: 实测钩子真的拦得住**

```bash
# (a) 先证明它能"红"：故意造一个必被拒的暂存文件
printf 'import os\n' > /tmp/hook_probe.py && cp /tmp/hook_probe.py scripts/_hook_probe.py
git -c safe.directory='D:/工作/audit' add scripts/_hook_probe.py
git -c safe.directory='D:/工作/audit' commit -F <一个只写探针用途的消息文件>   # 期望被钩子拦下（ruff F401 或 hygiene）
git -c safe.directory='D:/工作/audit' reset HEAD scripts/_hook_probe.py && rm scripts/_hook_probe.py
# (b) 再证明它能"绿"：一次真实提交，**不带 --no-verify**
.venv/Scripts/python.exe -X utf8 -m pre_commit run --all-files   # 允许 FAIL（历史问题），但不得是 FatalError
```
(a) 的红是本任务的核心证据：一个从不拦任何东西的门禁没有价值。若 (a) 里 ruff 的 `files: ^(app|tests|scripts)/` 因 `scripts/` 存量 591 条而"红得没有信息量"，如实记录并把"钩子对 scripts/ 生效"推到 Task 5 之后复验，不许为了让 (a) 好看而把 `files:` 改窄。

- [ ] **Step 4: 退路（仅当 Step 1 的复核显示"有 env 也建不起远程 env"才走；控制器已实测远程 env 建得起来，正常路径不许动配置）**

改成 `repo: local` + `language: system`，但必须守住两条：
(a) entry 不许写裸 `python`——本机 PATH 上的 `python` 是 3.13 且没有 ruff（事实表已证）。统一走一个解释器解析器 `scripts/gate.sh`（POSIX sh，解析 `.venv/Scripts/python.exe` → `.venv/bin/python` → `venv/bin/python`，然后 `exec "$PY" -m <tool> …`）。
(b) **守卫集合不许缩小**：现配置(:41-47) 还有 `end-of-file-fixer`、`trailing-whitespace`、`check-yaml`、`check-json`、`check-toml`、`detect-private-key`、`check-added-large-files --maxkb=2048`（`bandit` 在 `:54`）。这些在本仓是**有意义的**（本项目的头号事故就是密钥进仓）。改 local 时必须等价保留，落到 `scripts/hygiene.py`（新，纯标准库：对传入文件名逐个检查 BOM/尾随空白/EOF 换行、yaml/json/toml 可解析、`-----BEGIN [A-Z ]*PRIVATE KEY-----`、文件 >2MB 且不在 `knowledge_base|资源收集|data` 下），一条 local hook 指向它并 `pass_filenames: true`。为 `scripts/hygiene.py` 写 `tests/test_hygiene.py`（每条判据一个用例 + 一个"故意放一个私钥形状文件必须红"的用例）。
并同步 `.pre-commit-config.yaml` 顶部那段 2026-10-17 的说明：那条"mypy 不放进 pre-commit"的理由要保留（现配置本来就没放 mypy，退路也不许新增——加了会让每次提交多跑 30 秒级的类型检查，属于本任务没要的行为变化），并把成因从"GitHub 不可达"更正为"dubious ownership（已由 `.githooks` 包装解决）"。

退路的配置逐字可用（**语义与现配置一一对应**：远程 ruff hook 是 `--fix --exit-non-zero-on-fix` + `files: ^(app|tests|scripts)/` 的按文件名模式，bandit 是 `-c pyproject.toml -ll` + `files: ^app/`，`ruff-format` 在 manual 阶段——退路不许把它们偷偷换成"每次全仓扫"，那是行为变化）：

```yaml
repos:
  - repo: local
    hooks:
      - id: ruff
        name: ruff（--fix，与远程 hook 同参数）
        entry: scripts/gate.sh -m ruff check --fix --exit-non-zero-on-fix
        language: system
        files: ^(app|tests|scripts)/
      - id: ruff-format
        name: ruff format --check（基线未建立，manual 阶段）
        entry: scripts/gate.sh -m ruff format --check
        language: system
        stages: [manual]
        files: ^(app|tests|scripts)/
      - id: bandit
        name: bandit（medium+，-c pyproject.toml）
        entry: scripts/gate.sh -m bandit -c pyproject.toml -ll
        language: system
        files: ^app/
      - id: file-hygiene
        name: 文件守卫（EOF/尾随空白/yaml-json-toml 可解析/私钥形状/大文件）
        entry: scripts/gate.sh scripts/hygiene.py
        language: system
```

`scripts/gate.sh`（POSIX sh，LF，ASCII；这是 (a) 那条禁令的落点）：

```sh
#!/bin/sh
# language: system 的 hook 用环境里的 python，而本机 PATH 上的 python 是 3.13、没装本仓任何工具
# （事实表已证），裸 `python -m ruff` 必然 No module named ruff。
# 这里只做一件事：找到 venv 解释器，参数原样传下去。
for cand in .venv/Scripts/python.exe .venv/bin/python venv/bin/python; do
    if [ -x "$cand" ]; then
        exec "$cand" -X utf8 "$@"
    fi
done
echo "gate.sh: no venv interpreter found (.venv/Scripts/python.exe or .venv/bin/python)" >&2
exit 1
```

- [ ] **Step 5: 更新硬约束文本 + 台账**

`docs/OPERATIONS.md` 写：钩子怎么装（`git config --local core.hooksPath .githooks`，**每台新机器/每个新 worktree 都要做**，这是本地配置不入库这一事实要如实说明）、`scripts/check_hooks.py` 一条命令自证、"本仓禁止 `--no-verify`，除非 `check_hooks.py` 输出 BLOCKED 且在提交信息里点名"。
`docs/KNOWN_GAPS.md` 的 N18：状态改 ✅，**成因按实测改写**（保留"非 ASCII 路径"这半条真话，删掉"网络被重置"这半条错的），并把本任务的复现命令写进落点列。
项目记忆文件（`C:\Users\admin\.qoder-cn\projects\D-----audit\memory\audit-repo-operating-notes.md`，在仓外）由**控制器**在本任务收口时更新，实现者不写。

- [ ] **Step 6: 提交（这次起不带 `--no-verify`）** `fix(hooks): .githooks 包装注入 safe.directory，pre-commit 在提交时真的会跑（Phase 3 Task 3 / N18 成因更正）`

**验收**：Step 3(a) 有一次"被钩子拦下"的真实红；Step 3(b) 之后有一次不带 `--no-verify` 的成功提交；N18 关闭且成因更正入档；若走了退路，`tests/test_hygiene.py` 绿且守卫集合未缩小（逐条对照旧配置）。

---

## Task 4: 前端 vitest 16 红清零（含 N67 的类型与文档账）

**为什么**：16 条红不是测试写得挑，是 mock 的形状错——`vi.mock('../../../api')` 把整个 barrel 换成只含 2 个方法的对象，真实 API 有 10+ 方法（`knowledge.ts:270` 的 `getRelationTypes` 只是这次撞上的那个）。这种 mock 每加一个 API 方法就可能再崩一次页面，而且崩在运行时、类型检查与 CI 都看不见（`frontend-checks` 只跑 eslint + tsc，不跑 vitest）。

**Files:**
- Modify: `frontend/src/modules/knowledge/pages/KnowledgeGraph.test.tsx:20-34`（mock 形状）
- Modify: `frontend/src/api/knowledge.ts:129-131`（N67(a)：`/knowledge/reindex` 的响应类型）
- Modify: `frontend/src/api/bid-review.ts:101-110`（N67：`/bid-review/records` 的 `truncated` 与 `total` 语义；这条聚合端点在 bid-review 那份 API 里，**不在 knowledge.ts**）
- Modify: `docs/API_DOMAINS.md:105`
- Modify: `.github/workflows/main-ci.yml` 已由 Task 2 加了 vitest 步骤——本任务只负责让它绿

- [ ] **Step 1: 复现**：`cd frontend && npx vitest run` → 贴 **16 failed / 55 passed / 1 skipped** 与那条 `TypeError`（这就是 Task 2 里 `--job frontend-checks` 的改前红，两处可互引）。

- [ ] **Step 2: 把 mock 改成"派生自真实模块"**

原则：真实模块是清单，mock 只提供实现，**不再手写键名**。这样 API 面增删时，未覆盖的方法仍是有正确签名的 stub，`not a function` 这一类整页崩的形状不可能再出现。

```ts
// 手写常量对象的 mock 会在真实 API 加方法时静默漏掉它（本文件 16 条红的根因：
// knowledgeGraphAPI.getRelationTypes 真实存在于 src/api/knowledge.ts:270，
// 而这里的 mock 只有 getGraph/search 两个键，vi.mock 又把整个 barrel 替换掉）。
// 改成从真实模块派生：真实导出里每个函数都得到一个 vi.fn() stub，测试需要断言的那几个
// 再用 hoisted mock 覆盖回去 —— 这样 API 面增删不会再把组件调用打成 undefined。
vi.mock('../../../api', async (importOriginal) => {
  const actual = (await importOriginal()) as typeof import('../../../api')
  const stubbed: Record<string, unknown> = {}
  for (const [group, members] of Object.entries(actual)) {
    if (members && typeof members === 'object') {
      stubbed[group] = Object.fromEntries(
        Object.entries(members as Record<string, unknown>).map(([k, v]) => [
          k,
          typeof v === 'function' ? vi.fn().mockResolvedValue({ items: [], total: 0, active_count: 0, total_defined: 0 }) : v,
        ]),
      )
    } else {
      stubbed[group] = members
    }
  }
  return {
    ...stubbed,
    knowledgeGraphAPI: {
      ...(stubbed as Record<string, Record<string, unknown>>)['knowledgeGraphAPI'],
      getGraph: mockKnowledgeGraphAPI.getGraph,
      search: mockKnowledgeGraphAPI.search,
    },
  }
})
```
落地时注意三件实测出来的事：(a) `getGraph`/`search` 必须仍是 `vi.hoisted` 里那两个引用，否则现有断言（`expect(mockKnowledgeGraphAPI.getGraph).toHaveBeenCalled()` 一类）会失效；(b) 组件可能还用到 `knowledgeAPI` 的别的方法，stub 的默认返回值形状以"组件不崩 + 现有断言不动"为准，不要为凑绿改组件；(c) mock 目标**保持 `'../../../api'`（barrel）不变**——`importOriginal` 只加载模块图（会带进 `./client`，axios 实例创建在 node 环境无害）。**绝不许**为了让 mock 好写而去改生产代码的 import 路径；若 `importOriginal` 真的把某个需要浏览器环境的模块拖进来导致套件更红，把失败原文记下来停下报告控制器，这是控制器级裁定，不是实现者自由发挥的地方。

- [ ] **Step 3: 跑绿**：`npx vitest run` → 0 failed。若仍有红，逐条判"测试错还是实现错"，每条保留/改动的理由写报告。**不许**用 `.skip`/删断言/改期望值凑绿；**不许**为了绿给组件加可选链（那会把契约错误藏进运行时容错）。

- [ ] **Step 4: N67 的类型与文档**
- `frontend/src/api/knowledge.ts:131` 今天写的是 `api.post<{ indexed: number; status: string }>`。后端真实返回是 `app/api/knowledge.py:1113-1120`：`{**counts, "indexed": counts["written"], "status": status}`，`counts` = `{requested, written, collection_count, mismatch}`（已实测，别改口说 `indexed` 不存在——它是 `written` 的同义别名，注释里写着保留原因）。**N67(a) 的实际危害是前端类型只拿到 2/5 个字段**：`mismatch`/`collection_count` 在类型上不可见，于是"没核对上"这个结论前端读不到。补齐这 4 个字段 + `status` 的取值集合。**取值的真话（两处纠正，都记在台账）**：
`app/services/knowledge_service.py:80-108` 的 `reindex_status()` 会返回**四个**值
`ok` / `empty` / `unverified` / `mismatch`（控制器先前写"只有三个"是因为 grep 窗口 `-A14` 只扫到
docstring 前三条 bullet，没看到 `:106-107` 的 `return "mismatch"`）。而调用方
`app/api/knowledge.py:1093` 的分流条件是 `mismatch > 0 or collection_count < 0` ——
**这两个条件正好覆盖 `mismatch` 与 `unverified` 两种状态**，所以 **2xx 上只可能看见 `ok` 或 `empty`**
（控制器第一版改写把 `unverified` 也留在 2xx 集合里，是同一个截断毛病的第二次，由 Task 3 修复轮的实现者指出、
控制器复测 `:1093` 后更正）。类型里四个值都列上仍然对（那是同一个函数的取值域），但必须写明
"成功分支只会出现 `ok`/`empty`，读到 `unverified`/`mismatch` 的那条路必然是 503"，
否则以后有人写 `if (status === 'mismatch')` 去读成功响应就是一段 TS 抓不到的死代码。
并写明 503 走 `unavailable` 信封（Phase 2 的 `VectorUnavailable`，`data` = `{service, requested, written, collection_count, mismatch, status}`，**没有** `indexed`）。
- `frontend/src/api/bid-review.ts:101` 的 `/bid-review/records` 响应补 `truncated: boolean`，并给 `total` 写上"下界"语义（Phase 2 Task 5 收口时后端就是这么定义的）。
- `docs/API_DOMAINS.md:105` 那一行补响应形状与 503 语义（"空结果 ≠ 索引可用"）。
- `docs/KNOWN_GAPS.md` 的 N67 标 ✅（附 `npx tsc --noEmit` 与后端 `:1113-1120` 的字段对照证据）。

- [ ] **Step 5: 验它真的进门禁了（变异证据）**：把一条断言改错 → `cd frontend && npx vitest run` 必须红 → `.venv/Scripts/python.exe -X utf8 scripts/ci_local.py --job frontend-checks` 必须 exit 非 0 → 改回来再跑一次绿。两次输出都贴报告（只贴绿的那次不算证据）。

- [ ] **Step 6: 提交** `test(frontend): KnowledgeGraph 的 mock 派生自真实模块，vitest 16 红清零并纳入 CI（Phase 3 Task 4 / N67）`

**验收**：`npx vitest run` 0 失败；`ci_local --job frontend-checks` 全绿且变异时 exit 1；TS 类型与后端字段逐条对照（贴两边代码）。

---

## Task 5: `scripts/` 进 lint 口径，修 ruff 的 `target-version`（含 29 条 F821）

**为什么**：门禁口径 `ruff check app/ tests/ alembic/` 把 `scripts/` 关在外面，那里堆了 591 条；其中 **29 条 F821（未定义名）**是"真跑了才崩"的形状（Phase 2 就有一条 `WRITE_HOLD_SECONDS` 未定义把新检查全带走），另有 **21 条 invalid-syntax 是配置造成的假错**——`pyproject.toml:140` 还写着 `target-version = "py311"`，而 f-string 里的反斜杠在 3.12 合法。

**Files:**
- Modify: `pyproject.toml:140`（写计划时的坐标；Task 5 已改完，今天同一项在 `pyproject.toml:143`，值为 `py312`）
- Modify: `scripts/**`（清账）
- Modify: `scripts/ci_local.py`（Task 2 已建的 step）、`.pre-commit-config.yaml`（若 ruff hook 的 `files:` 需要跟着口径走）
- Modify: `docs/OPERATIONS.md`、`docs/KNOWN_GAPS.md`

- [ ] **Step 1: 量基线**：`ruff check scripts/ --statistics`（贴原表，与事实表里的 591 对照；数字变了以实测为准并说明）。
- [ ] **Step 2: 只改 `target-version = "py312"`，然后看真实剩余量**：`ruff check app/ tests/ alembic/ scripts/ --statistics`。`invalid-syntax` 应归零；`app/` 若因口径变化冒新错，逐条判定（**不许**全局 `--fix` 一把梭）。同时确认 `mypy app/ --ignore-missing-imports` 仍 exit 0（`requires_python` 与 UP 规则联动可能改注解形状）。
- [ ] **Step 3: 机械项**：`ruff check scripts/ --fix`（W293/I001/F541/W292/UP035 等），然后 `git diff --stat` 与 `git diff` 复核**只允许**空白/导入顺序/typing 写法。有行为改动的条目回退并转 Step 4 逐条判。注意已知在野的 per-file-ignore：`"scripts/*" = ["E402", "F401"]` 已生效，别把这些当成"已修"。
- [ ] **Step 4: 非机械项逐条判**（29 条 F821 + `--fix` 修不掉的 B007/UP）：每条三选一——**修**（真 bug，附"这脚本上次真跑过吗"的判断）/ **删**（确认是一次性且不可达的脚本，报告里点名依据：谁引用它、文档里有没有）/ **登记**（仍是账，进 KNOWN_GAPS 新编号，一行一条）。**不许**用 `# noqa` 批量消音；`F821` 的判定要看是不是"函数内 import 的可选依赖"这类合法形状，误判的要在报告里写清为什么合法。
- [ ] **Step 5: 口径改到门禁**：**只改 `scripts/ci_local.py` 里 `code-quality` 的那条 ruff step**（`app/ tests/ alembic/` → `app/ tests/ alembic/ scripts/`）以及它注释里的行号出处——Task 2 之后 `main-ci.yml:59` 已变成 `python -X utf8 scripts/ci_local.py --job code-quality`，**去 YAML 里改 ruff 参数就是又写第二套事实**。`docs/OPERATIONS.md`、本计划 Global Constraints 里那句口径串同步；mypy 是否扩到 `scripts/` 由实测决定（`mypy scripts/ --ignore-missing-imports` 跑一下），扩不动就登记原因（一次性脚本无类型注解属预期）。若 Task 3 停在"保留远程 hook"那条路：`.pre-commit-config.yaml:30` 的 ruff hook 本来就是 `files: ^(app|tests|scripts)/` + `--fix`，已覆盖 scripts/，**不需要改它**；只有走了 local 退路才同步它的 entry。
- [ ] **Step 6: 全绿 + 提交** `chore(lint): scripts 进 ruff 口径，target-version 修成 py312 并清 F821/invalid-syntax 账（Phase 3 Task 5）`

**验收**：`ruff check app/ tests/ alembic/ scripts/` exit 0；F821 清零或有编号登记（逐条名字）；`invalid-syntax` 归零；`git diff` 证明机械项无行为改动；`ci_local --job code-quality` 用新口径给出结论。

---

## Task 6: 备份可验证（N22 的"持续备份"那一半）

**为什么**：备份口径（工作树 → C: → NAS 第三副本）在评估里定了，N22 现在写的是"远端与持续备份仍未建立"——"有备份"目前等于"我记得拷过"。本阶段把它变成一条命令能校验的东西；NAS 今天 `net use` 是空表，那就如实 BLOCKED。远端（push）不在本阶段，仍按用户"先不急的 PUSH"挂着。

**Files:**
- Create: `scripts/verify_backup.py`、`tests/test_verify_backup.py`
- Modify: `docs/OPERATIONS.md`、`docs/KNOWN_GAPS.md`（N22 的备份半句）

- [ ] **Step 1: 写用例**（三条都要有，缺一条就是半件事）：含 `SHA256SUMS.txt` 的目录逐档通过；**改一个字节必须报红**；`SHA256SUMS.txt` 缺失必须 FAIL（不是跳过）；新增文件未在清单里 → FAIL（防"备份只备了一半"）。
- [ ] **Step 2: 实现 `scripts/verify_backup.py`**：`--root <dir>` 递归校验，逐项 `PASS/FAIL/BLOCKED` + `小计` + 结论，退出码 `0/1/3`（沿用 Task 1 的形状）。`SHA256SUMS.txt` 的行格式按该备份目录里**实际存在的那份**来解析（先 `head -3 /c/Users/admin/backups/audit-2026-10-17/SHA256SUMS.txt` 确认是 `<hash>  <path>` 还是 `<hash> *<path>`，别猜）。NAS 探测用只读方式（`Path.exists()`；`net use` 的输出是 GBK 会乱码，**不许**按它的中文文本判定，只按返回码或路径存在性）。
- [ ] **Step 3: 真实校验一次**：`... scripts/verify_backup.py --root /c/Users/admin/backups/audit-2026-10-17`，贴完整输出与退出码。
- [ ] **Step 4: NAS 那一步**：不可达就 BLOCKED 并打印缺什么（挂载命令写进 OPERATIONS：`net use Z: \\\\NAS\\share /user:…` 的占位形式，**不许把口令写进仓**）。能达则校验并 PASS。台账里"已备份"三个字只在 PASS 时出现。
- [ ] **Step 5: 提交** `feat(scripts): verify_backup 一条命令校验备份档位，NAS 不可达如实 BLOCKED（Phase 3 Task 6）`

**验收**：`pytest tests/test_verify_backup.py` 绿（含"改一字节必红"与"缺清单必 FAIL"两条变异证据）；真实备份目录校验输出 PASS；NAS 状态要么 PASS 要么 BLOCKED（附命令证据）。

---

## 完成定义（整个 Phase 3）

1. `pytest tests/ -m "not slow"` 全绿且 ≥1299；新增用例 ≥15；`ruff check app/ tests/ alembic/ scripts/` 与 `mypy app/ --ignore-missing-imports` 干净。
2. **存量库能起**：`tests/test_migration_idempotent_replay.py` 常驻绿（有改前红的证据），`scripts/prove_migration_paths.py` 全新库/存量库全 PASS、PG 组按实测 PASS 或 BLOCKED；`docs/DEPLOYMENT.md` 没有"照做建不出表"的步骤。**这一条原来的收尾写成"（N74/N74(ii) ✅）"是过度声称，已按 R39/终审 I2 更正为：N74 = 🔶（PG 半 ✅：2026-10-21 本机真跑 `PASS=24 FAIL=0 BLOCKED=0`；容器半 BLOCKED：本机无 docker），N74(ii) = 🔶 同因。** 另按终审 C-1（Critical）补一句实话：R21 真修之后"拷一份开发库再 upgrade head"会跑 **0 条修订**，那条 R8 判据当时已经空过（删掉 `ensure_columns` 全绿），现在副本会主动降回 N74 形状并硬断言 Running 行数 == 4，变异复测 1 failed。
3. **CI 可本地验证**：`scripts/ci_local.py` 的 STEPS 键集合 == `main-ci.yml` 的 jobs 集合（`tests/test_ci_local_contract.py` 钉住），且部署类 job 在本地永不执行；`code-quality`/`repo-hygiene`/`security-scan`/`frontend-checks`/`unit-tests` 至少各有一次真结论入档；docker/远端相关一律 BLOCKED 挂着并写明缺什么。
4. **提交时门禁真跑**：一次不带 `--no-verify` 的成功提交 + 一次"被钩子拦下"的红（N18 ✅ 且**成因按实测更正**）。
5. **前端**：`npx vitest run` 0 失败，`ci_local --job frontend-checks` 在变异时 exit 1（证据在册）；N67 的类型/文档 ✅。
6. **脚本口径**：`ruff check scripts/` exit 0 或剩余项逐条有编号；`invalid-syntax` 归零；`target-version` 为 `py312`。
7. **备份**：`scripts/verify_backup.py` 对现有备份目录输出 PASS；NAS 要么 PASS 要么 BLOCKED。
8. 新发现的问题一律新增 KNOWN_GAPS 编号，不许用文字盖过去；本阶段不做的事在头部"本计划不做"里列明。**若某条只能 BLOCKED（NAS、真 Chroma、远端 CI、docker），完成定义里就写 BLOCKED，不标 ✅。**


---

## Phase 3 收口结论（2026-10-21，控制器；对着上面的"完成定义"逐条判）

**门禁读数**：`pytest tests/ -m "not slow"` = **1381 passed / 9 skipped / 8 deselected / 0 failed（1144.24s）**、exit **0**，N71 哨兵 CLEAN；
`ruff check app/ tests/ alembic/ scripts/` 全绿；`mypy app/ --ignore-missing-imports` 272 files / exit 0。
基线轨迹 790 → 1107 → 1299（Phase 2 收口）→ 1358 → 1373 → **1381**；
相对 Phase 2 收口净增 **82** 条常驻用例。

| # | 完成定义 | 判定 | 证据（都是实跑，不是推理） |
|---|---|---|---|
| 1 | 全绿且 ≥1299、新增 ≥15、ruff+mypy 干净 | **PASS** | 上面三行读数；ruff 口径含 `scripts/`（591 条 findings → 0） |
| 2 | 存量库能起 | **PASS（但 N74/N74(ii) 保持 🔶）** | `alembic upgrade head` 在被 `create_all` 塑形过的库上 exit 0 且**补列**；终审 C-1 之后这条判据才真的测到东西（副本主动降回 12 列，删 `ensure_columns` → 1 failed）；本机 5433 真跑 `prove_migration_paths.py --allow-destructive` = 24/0/0、`prove_pg_readiness.py --allow-destructive` = 22/0/0。**🔶 的原因**：容器版从没跑过（本机无 docker），DEPLOYMENT/KNOWN_GAPS 都明令不许把它写成已验证 |
| 3 | CI 可本地验证 | **PASS** | `ci_local` 的 10 个 job 键集合 == YAML 的 jobs（契约测试钉住）；部署类 `argv=None` 永不执行；本机今天真结论：`code-quality` 0、`frontend-checks` 0、`security-scan` 1（pip-audit 149 + bandit 2×HIGH 是真红，不许抹）、`repo-hygiene` 0 但念 `PASS(无对象)`、`unit-tests`/`integration-tests` 3（PG service 容器本机没有） |
| 4 | 提交时门禁真跑 | **PASS** | `core.hooksPath=.githooks`（仓内配置，不动全局）；本阶段**全部提交都不带 `--no-verify`** 过钩子；红的那一半有变异证据（把钩子里的 scoped 值改成 `'*'` → `check_hooks` rc=1 且 `test_check_hooks` 红） |
| 5 | 前端 0 失败并进门禁 | **PASS** | `npx vitest run` 由 FAIL(16 红) 转到 PASS；`--job frontend-checks` = 3 PASS / 0 FAIL / exit 0（今天实测）。**残留 N91**：`Projects.test.tsx` 的 barrel mock 仍是手写替换，parity 守卫只有一条 |
| 6 | 脚本进 lint 口径 | **PASS** | `ruff check scripts/` 干净；`target-version` 已 `py312`；`invalid-syntax` 那 21 条是 py311 造成的假错，已归零。**并补了 lint 抓不到的那一类**：import 级围栏（`seed.py` 那种"lint 绿但一 import 就炸"）+ 今天修的探测器盲区 |
| 7 | 备份可验证 | **PASS，但只到"内容完整性"这一层** | 一条命令校验真档：`audit-2026-10-21` = 7 PASS / 0 FAIL / 1 BLOCKED / exit 3；`audit-2026-10-17` = 6 PASS / 213 FAIL / 1 BLOCKED / exit 1（旧档清单只覆盖 1/214 个文件，N97 如实记着，脚本**没有**为了对上现状去回填清单）。**两条不算完成的边界**：NAS 第三副本 BLOCKED（未挂载）；"持续备份"的节奏仍未建立（N98） |
| 8 | 新发现一律编号、不许文字盖过 | **PASS** | 本阶段新增 N78–N98 与 R38（KNOWN_GAPS 现至 N98）；两位终审的每一条要么修要么登记，评审自己归错的那处（把坐标归给 OPERATIONS，实为 KNOWN_GAPS N67）也写在提交信息里而不是悄悄改掉 |

**Phase 3 没做完的（如实清单，都不该被读成"已交付"）**：容器版取证（无 docker）、远端 CI 与 push（用户"先不急的 PUSH"，本机无 remote）、
NAS 第三副本（未挂载）、真 Chroma 与真嵌入模型预算（本机装不上，N64/N77）、多 worker 链吞吐（N76）、
`pip-audit` 149 条与 `bandit` 2×HIGH（要动版本 pin，归 Phase 4）、N83 的 21 处索引漂移、
N91 的第二处 mock、以及可维护性那一半（N42/N43/N51c/N52/N55/N58/大文件拆分/N62）。
