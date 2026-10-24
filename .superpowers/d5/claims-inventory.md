# D5 前置件：文档可验证承诺清单（claims-inventory）

## 怎么读这份表

**目的**：把这份政务/国企审计平台"写在文档里的每一个可证伪承诺"机械地清点出来，按"假一条会造成多大伤害"排序。**我只清点、不判断善恶**——文档作者不能自己裁定自己的文档说了什么。

**方法**：逐字摘录（引号内不意译、不改义），每条给 `file:line` 锚点 + 一条可 `grep` 的内容锚点（行号会漂，字符串不会）。分类用五个口径：功能存在 / 数字或规模 / 安全或合规控制 / 运维可执行步骤 / 状态或保证。然后判"不经作者首肯能否证伪"：(a) HTTP 或代码级测试；(b) 机器可读的计数（行数/文件数/列数）；(c) 必须**被执行**（restore/deploy/crash）且只能由其输出裁决的操作；(d) 不可证伪——意图陈述、自指（"文档说…"）或判据是人眼。对 (a)-(c) 给出"能让它变红的最小观测"。伤害 1..5（5＝使用者会据此签字出审计报告）。

**我**没有**运行**：pytest、uvicorn/任何服务、pip/npm、迁移、Playwright、PostgreSQL、任何 benchmark、`scripts/` 下的任何脚本、任何写 `data/` 的动作。`data/audit.db` 全程只读、未碰（md5 哨兵归并发套件所有）。我读的代码只用于**界定 RED 观测的形状**，不复测 D1/D3 已量的结论。凭据值一律不入本文（含我从源码/文档瞥见的任何口令）。
被点名的五个并发文件（`docs/KNOWN_GAPS.md`、`pyproject.toml`、`scripts/ci_local.py`、`tests/test_audit_chain.py`、`docs/superpowers/plans/…`）只读未改。
`docs/KNOWN_GAPS.md`（P0–P3 + N 系列）**仅**用作"已承认缺失清单"——凡 KNOWN_GAPS 已入账的**代码**缺口我不重报；但若**用户面文档**仍在断言那条已被 KNOWN_GAPS 认假的承诺，这是**跨文档不一致**，仍入表（标注所引 N 号）。

**一句话总览**：诚实的是 `DEPLOYMENT.md / OPERATIONS.md / PRODUCTION_CHECKLIST.md / README.md / REPO_HYGIENE.md / chain_audit.py 等代码内文档`——它们反复自我更正、给出处不贴值、把局限写死。不诚实（陈旧、未随修）的是 **`USER_MANUAL.md`（自署 7.0.0 / 2026-06-05，比 README 的 7.1.0 早一代）**、**`ONBOARDING.md`**、**`ARCHITECTURE.md` 的部署拓扑**、**`ADR-003`**。D5 的杀伤面几乎全部集中在后一批。

---

## 承诺总表

| # | 逐字承诺 | 锚点（file:line · grep 串） | 类型 | 可证伪（不经作者）？ | 最小 RED 观测 | 伤害 |
|---|---|---|---|---|---|---|
| C01 | 「系统自动抽取审计问题 … 进入"报告" → 选择项目 → 一键生成 → 检查并定稿」 | `docs/ONBOARDING.md:64-66` · `一键生成` | 功能存在＋状态("自动") | (a) HTTP/code | 高危结论未复核时按手册走完五步：定稿被 `report_gate` 409 拦死，手册从未提这道闸 → 手册的可执行流程为假 | **5** |
| C02 | 手册全篇**未**说正式报告须先人工复核；§7 只有「POST …/reports/generate」「finalize」「archive」 | `docs/USER_MANUAL.md:424-458` · `报告生成` | 安全或合规控制（缺失型） | (a)/(d) | 以 `admin` 身份对含未复核 high 结论的项目调 `POST /api/v1/reports/` → 409「存在 N 条高危结论未经复核」，而手册通篇 0 次"复核门禁" | **5** |
| C03 | 登录「完整审计日志（记录 IP、用户名、结果）」 | `docs/USER_MANUAL.md:100` · `完整审计日志` | 状态或保证("完整") | (a)/(b) | 读改/删一条 evidence 或 finding 正文后查 `audit_events` 链：内容编辑/删除行**不在链上**（链只收 login/login_failed/login_mfa/finding_reviewed 等）——"完整"被读成"所有操作留痕"即假 | **5** |
| C04 | README「因此不存在"某个写死在全仓的默认密码"这种全局固定凭据」 | `README.md:124` · `不存在` | 状态或保证 | (a) HTTP login | 与 C05/C06 直接对撞：手册类文档仍印固定口令；`cat` 该表→登录失败或暴露真实默认口令，二者其一即证伪其一 | **5** |
| C05 | 默认账号表：`admin` 配一个固定口令（值不入本文） | `docs/ONBOARDING.md:26-30` · `首次登录后请立即修改密码` | 功能存在 | (a) HTTP login | 起 dev 栈用表里 admin 口令 `POST /auth/login` → 401；真实 admin 口令来自 `DEFAULT_ADMIN_PASSWORD`／`data/.generated_admin_password`（README:120-122） | **5** |
| C06 | 「用户名: `admin` 密码: `<手册此处印了一个固定默认口令值，本文不复述>`（开发环境默认值）」 | `docs/USER_MANUAL.md:47-49` · `默认值` | 功能存在 | (a) HTTP login | 以该手册所印 admin 口令登录 → 401；`bootstrap` 建 admin 用 env/生成值，非手册那个固定串（`app/scripts/bootstrap.py:74-82`） | **5** |
| C07 | 「审计员/观察者」两账户各配固定口令（值不入本文） | `docs/ONBOARDING.md:29-30` · `观察者` | 功能存在 | (a) HTTP login | `viewer` 账户**从未被创建**（`bootstrap` 仅建 admin + 一个演示 `auditor`，`app/scripts/bootstrap.py:105-116`）→ 文档承诺的第三个角色不存在 | **5** |
| C08 | 分布式(生产)：`[Uvicorn×4 replicas] → [Postgres HA]` | `docs/ARCHITECTURE.md:163` · `Uvicorn×4` | 运维可执行步骤＋安全 | (c) crash | 照 ARCHITECTURE 上 4 worker：SQLite 下单写者假设被破（DEPLOYMENT:205-222, N46）→ 审计链 `prev_hash` 断头**永久写坏**（DEPLOYMENT:210） | **5** |
| C09 | 部署后验证：「跑 `python scripts/test_r57_perf_baseline.py`」等 7 条 perf/security/e2e 脚本 | `docs/PRODUCTION_CHECKLIST.md:75-86` · `test_r57_perf_baseline` | 运维可执行步骤 | (b) 文件存在 | `ls scripts/test_r57_perf_baseline.py` → No such file（本轮实测 7 条全缺）→ 上线验收被静默跳过；README:94-97 已认此事实 | **5** |
| C10 | 恢复：「`gunzip -c backup_*.sql.gz \| docker-compose exec -T postgres psql …`」 | `docs/DEPLOYMENT.md:259` · `恢复` | 运维可执行步骤 | (c) perform | 备份→在空库执行该 restore→文档**未写任何"恢复后核对"步骤**（无行数/无链校验）→假绿"恢复成功" | **5** |
| C11 | 「`audit_events` 表带 HMAC 哈希链」＋「退出码 0 = 链连续完整；空表退出码 3」 | `docs/PRODUCTION_CHECKLIST.md:32-34` · `HMAC 哈希链` | 安全或合规控制 | (c) perform | 与代码一致（`scripts/verify_audit_chain.py` EXIT 0/1/2/3 + `--allow-empty`，已核对）——**此条为真**；伤害在于"可校验"被读者当作"所有关键事件都可校验"（见 C03/ Q2） | **5**（真，但语义可被误读） |
| C12 | 「所有操作均……」类：README 能力表「🔐 安全合规 \| …＋审计日志＋PII 脱敏」 | `README.md:13` · `安全合规` | 状态或保证 | (a)/(b) | README:18-19 自带"设计意图/已知差距"免责声明——故按 (d) 处理（作者已声明不作数），伤害降为 **4** | 4 |
| C13 | 「`logs/audit.log.jsonl` … 审计日志可被 `grep`/`jq`/`ELK` 直接消费」 | `docs/adr/0003-sqlite-wal-jsonl-audit.md:13,23` · `audit.log.jsonl` | 状态或保证 | (b)/(a) | 该文件默认**停写**（OPERATIONS:648 `AUDIT_LOG_JSONL_MIRROR=false`；CHECKLIST:35-37 明说"断流"）→ ADR 未标 Superseded 即与生产默认相悖 | 4 |
| C14 | 「ADR 一旦 Accepted，不应修改，如需变更应创建新 ADR 并标记旧 ADR 为 Superseded」 | `docs/adr/README.md:122` · `标记旧 ADR 为 Superseded` | 状态或保证（自指） | (d) 自指流程 | 自指条款；但 ADR-003 事实上被取代却仍标 Accepted（见 C13），违反其自身流程 → 可作 (b) 计数：`grep -l Superseded docs/adr` = 0 | 3 |
| C15 | 「数据库崩溃时可能丢失最后 1s 的事务(可接受)」 | `docs/adr/0003-…:24` · `丢失最后` | 安全或合规控制 | (c) crash | 对**审计留痕**而言"synchronous=NORMAL、可丢 1s、可接受"是否成立是**人的裁断**，非平台可自证 → (d)；但伤害面：审计证据可丢 | 4 |
| C16 | 报告下载「支持 PDF、DOCX、Markdown 格式」 | `docs/USER_MANUAL.md:457` · `PDF、DOCX、Markdown` | 功能存在 | (a) HTTP | `GET /api/v1/reports/{id}/download?fmt=` 逐一试：若 PDF/DOCX 未实现或 500/mock，则承诺假（须真调；API_DOMAINS 仅有 `/download` 无格式参数佐证） | 4 |
| C17 | 「`POST /api/v1/reports/generate`」作为主报告端点（速查表亦列此路径） | `docs/USER_MANUAL.md:428,670` · `reports/generate` | 功能存在 | (a) HTTP | 真实路由是 `POST /api/v1/reports/`（`app/api/report_v2.py:280`，`@router.post("/")`；API_DOMAINS 正确写作 `/reports/`）→ 手册路径 `POST …/reports/generate` 返回 404/405 | 4 |
| C18 | 「级联删除项目下所有证据」 | `docs/USER_MANUAL.md:213` · `级联删除` | 功能存在＋状态 | (a)/(b) | 建项目→加证据→`DELETE /projects/{id}`→查证据是否物理/级联清除；且删除动作**是否入链**（C03 相关，链未覆盖删除） | 4 |
| C19 | 角色表：`superadmin/admin/auditor/user`（含"只读知识""仅基础查询"） | `docs/USER_MANUAL.md:104-109` · `superadmin` | 安全或合规控制 | (a)/(b) 权限矩阵 | 代码实际 APPROVE 集为 `{reviewer, admin, superadmin}` 且 **不含 auditor**（`findings.py:27`），`reviewer` 无授予入口、`register` 硬编码 `role=user`（:32-33）；`user/viewer` 术语三套文档各说各话（Q1） | 4 |
| C20 | 「时间侧信道防护（无论用户是否存在均执行 bcrypt 校验）」 | `docs/USER_MANUAL.md:99` · `时间侧信道` | 安全或合规控制 | (a)/(b) code | 已核对为真（`app/api/auth.py:232-233` 对 dummy hash 校验）——**真**，仍入表以示"该承诺可被代码级复核" | 3（真） |
| C21 | 密钥轮换：「更新环境变量并重启 / 旧 JWT 全部失效,用户需重新登录」 | `docs/OPERATIONS.md:581-589` · `密钥轮换` | 运维可执行步骤 | (c) perform | 手册未写任何"轮换后如何验证旧 token 确失效"的输出检查 → 只能靠人执行＋观察（Q4）；(c) | 3 |
| C22 | RPO/RTO：「Postgres \| 5min(WAL 归档) \| 30min(冷备恢复)」「单实例 RPO 0」 | `docs/OPERATIONS.md:705-708` · `RPO` | 数字或规模＋保证 | (c) perform | 从未实跑 DR（OPERATIONS:724 自陈 PG DR"从未真跑过"）→ 数字是设计目标非实测，需真做一次冷备恢复计时（Q4） | 3 |
| C23 | 灾难恢复流程 1–5：「启动备用实例→恢复数据库(从备份)→启动 API→验证健康检查→切流量」 | `docs/OPERATIONS.md:710-716` · `灾难恢复` | 运维可执行步骤 | (c) perform | 步骤有但**每步无写死成功判据**（除"验证健康检查"一句，未给命令/期望码）；(c) | 3 |
| C24 | 「链的写入侧改成数据库级串行化（`pg_advisory_lock` 或 `SELECT … FOR UPDATE`）……在那之前不要设置 `WORKERS`」 | `docs/DEPLOYMENT.md:214-222` · `pg_advisory_lock` | 状态或保证（诚实披露） | (d)/代码 | 与 `chain_audit.py:20-22,58` 单写者前提一致；此为**正确的自我限制声明**，真 | 3（真） |
| C25 | 「用 SQLite 作为数据库时，本系统今天只能跑单进程」＋链正确性"建立在单写者假设上" | `docs/DEPLOYMENT.md:205-211` · `只能跑单进程` | 安全或合规控制 | (d) 意图陈述为主 | 陈述局限、诚实；(a) 可反证为假若有人做出多进程仍链完好——目前为真 | 4（真且高价值） |
| C26 | 「`data/.generated_admin_password` … 任何本机登录用户都读得到、也改得动」`chmod 600 在 Windows 上不给保护` | `docs/OPERATIONS.md:596-599` · `chmod` | 安全或合规控制（诚实披露） | (b) `icacls` | 诚实声明自身弱点；真——需 `icacls` 读数佐证（本机已量，值不入本文） | 3（真） |
| C27 | 统计：「共 33 个 API 域，333 个端点」 | `docs/API_DOMAINS.md:9` · `33 个 API 域` | 数字或规模 | (b) 双重 | 文档**内部**一致（本表实测 `## ` 段=33、方法行=333）；对外真值需与 `GET /api/openapi.json` 差分（生成时间 2026-10-17 可能已漂） | 3 |
| C28 | 「本文档由 `scripts/gen_api_domains.py` 自动生成，请勿手动编辑」 | `docs/API_DOMAINS.md:3` · `gen_api_domains.py` | 状态或保证("自动") | (b) 文件存在 | 脚本存在（本轮实测）——真；但"自动生成" vs 表内含大量人工长注释（如 reindex/records 单元格）→ 纯"勿手改"承诺与实文不符 | 2 |
| C29 | `/bid-review/collusion/screen-cross-project`＝「全量数据筛查(文章第1/3/4/5步)」 | `docs/API_DOMAINS.md:558` · `全量数据筛查` | 数字或规模＋功能 | (a)/(b) code | 同文档 `/bid-review/records` 自陈 `total 是下界`、`_AGGREGATE_CAP=500`（:580）→ "全量"与 500 截断口径冲突（Q3） | 4 |
| C30 | `/bid-review/collusion/evidence-chain`＝「4类证据完整性评估」 | `docs/API_DOMAINS.md:559` · `4类证据` | 数字或规模＋功能 | (a)/(b) code | "4 类"是否恰为 4、"完整性评估"评的是存在性还是可采信度——需读端点实现核口径；(b) | 4 |
| C31 | 告警阈值：`error_rate_high … 5xx 错误率 > 0.1`；`disk_usage_high … > 0.9` 等 | `docs/OBSERVABILITY.md:163-169` · `error_rate_high` | 数字或规模 | (b) code | 读 `app/observability/alerting_rules.py` 逐条比阈值数字；不符即红 | 2 |
| C32 | 指标埋点名：`audit_http_requests_total{method,path,status}` … | `docs/OBSERVABILITY.md:242-245` · `audit_http_requests_total` | 数字或规模 | (a)/(b) | `/metrics` 实际指标名三处不一致：DEPLOYMENT:272 写 `audit_api_requests_total`、USER_MANUAL:468 写 `http_requests_total`、此处 `audit_http_requests_total` → 至少两处与真渲染名不符 | 3 |
| C33 | 外部暴露：「`GET /metrics` \| `app/api/system.py`」 | `docs/OBSERVABILITY.md:234` · `GET /metrics` | 运维可执行步骤 | (a) HTTP | 真路径为 `/api/v1/system/metrics`（`app/api/v1/router.py:36` prefix `/system` + `main.py:383` `/api/v1`）；OBSERVABILITY 的裸 `/metrics` 抓取会 404 | 2 |
| C34 | Prometheus 关键指标列表「`audit_api_requests_total` …」＋抓取 `curl …/api/v1/system/metrics` | `docs/DEPLOYMENT.md:264-276` · `audit_api_requests_total` | 数字或规模 | (a)/(b) | 见 C32 三方指标名打架；且 Prometheus 路径正确（与 USER_MANUAL:465 一致） | 3 |
| C35 | 「规则引擎兜底: LLM 不可用时仍能识别 30+ 类常见审计问题」／「规则引擎（30+ 模式，覆盖 7 大领域）」 | `docs/USER_MANUAL.md:27,410,558` · `30+ 类` | 数字或规模 | (b) code | 计数为真：`_AUDIT_PATTERNS` = 37 条、7 个 `category`（本轮 `app/services/ai_service.py:37` 起解析）——**数对** | 3（真） |
| C36 | 上述"7 大领域"被逐条列举为「财务管理 / 投资审计 / 民生资金 …」 | `docs/USER_MANUAL.md:413-420` · `投资审计` | 数字或规模（口径清单） | (b) code | 代码的 7 类实为 财务收支/工程审计/政府采购/专项资金/合同管理/内控合规/资产管理；手册列的"投资审计/民生资金"**不在代码 category 集内** → **数(7)对、清单口径错**（Q3 目标类） | 3 |
| C37 | 「进程内缓存（最近 100 份）」报告 LRU | `docs/USER_MANUAL.md:449-450` · `最近 100 份` | 数字或规模 | (b)/(a) code | 读报告缓存实现核上限是否为 100、键是否"相同输入+相同项目 ID"；不符即红 | 2 |
| C38 | 「首包延迟 < 100ms」（SSE） | `docs/USER_MANUAL.md:29,367,612` · `首包延迟` | 数字或规模（性能） | (c) benchmark | 属 benchmark，本轮不可跑 → (c)，且与 README:152-160"文档处理路径会阻塞整事件循环"直接冲突（大文档时首包不可能 <100ms） | 3 |
| C39 | 性能基准表「`/api/_health_ping` 230+ QPS、<5ms」等 | `README.md:146-150` · `230+` | 数字或规模（性能） | (c) benchmark | README:144 自陈"采集于架构调整之前""不能代表文档处理路径"→ 作者已降级为历史值；对 (c) 需真跑，本轮不可 | 2 |
| C40 | ADR-003/索引「单机并发读性能提升 3-5 倍」 | `docs/adr/0003-…:22`, `docs/adr/README.md:72` · `3-5 倍` | 数字或规模（性能） | (c) benchmark | 需真跑并发对比，本轮不可；无口径（对什么基线、几并发） | 3 |
| C41 | 「`pytest tests/ -v` # 全部（实测 758 项，collection 约 3s）」 | `README.md:87` · `758 项` | 数字或规模 | (b) collection | `pytest --collect-only -q` 计数（现由并发套件跑，本 agent 不可跑）→ 758 会随代码漂 | 3 |
| C42 | 「覆盖率（pyproject 设 `fail_under=80`）」 | `README.md:91` · `fail_under=80` | 数字或规模 | (b) 静态可读 | 已核：`pyproject.toml:216 fail_under = 80` ——**真**（静态可证，无需运行） | 1（真） |
| C43 | 「`SECRET_KEY` 已生成强随机(>= 32 字节)」＋生产强校验 | `docs/PRODUCTION_CHECKLIST.md:6,136` · `>= 32 字节` | 安全或合规控制 | (a)/(b) code | 读 `app/core/config.py` 的 `is_production` 校验分支是否真强制 32/大小写数字特殊；手册 139 又写"满足大小写+数字+特殊字符，>=8 位"（口令）→ 两处"32 vs 8"不同对象需分辨 | 3 |
| C44 | `DEEPSEEK_API_KEY` … 「不满足时后端拒绝启动并点名该变量」 | `docs/PRODUCTION_CHECKLIST.md:11` · `DEEPSEEK_API_KEY` | 状态或保证("拒绝启动") | (a) HTTP/启动 | 需起服务证伪（本轮不可）；变量名口径已由 :8-10 诚实更正（旧写 OPENAI_API_KEY 没人读） | 3 |
| C45 | 「`app/scripts/bootstrap.py:141` 只调 `db.init()`，production 分支只 `SELECT 1` … 实测不建任何表」 | `docs/DEPLOYMENT.md:113-116` · `不建任何表` | 状态或保证 | (b)/(c) code | 与 `bootstrap.py`（建 admin+演示 auditor）+ `N74(ii)` 一致——**真**；关键是它**纠正**了旧文档"跑 bootstrap=初始化数据库" | 3（真） |
| C46 | 「`verify_audit_chain.py` 退出码 … `3` = 表是空的。**没有轨迹不等于合规**」 | `docs/OPERATIONS.md:636` · `没有轨迹不等于合规` | 状态或保证（诚实披露） | (b) code | 与 `scripts/verify_audit_chain.py` `EXIT_NO_TRAIL=3` + `--allow-empty` 一致——**真**，是本域最诚实的一条 | 3（真） |
| C47 | 「逐行改写全部内容也会是这个形状（`suspected_key_change`）」（=持钥者可无痕改写） | `docs/OPERATIONS.md:637-638` · `suspected_key_change` | 安全或合规控制（诚实披露） | (c) perform | 已认（N49）：链只防"无钥写库者"，不防"有钥者改写内容并重算" → 与"防篡改"三字对普通读者的含义有落差（Q2） | 5（真但被误读风险高） |
| C48 | `ARCHITECTURE.md` `app/security`：「`audit.py`: 审计日志 + 哈希链」 | `docs/ARCHITECTURE.md:65` · `audit.py` | 功能存在 | (b)/(d) code | 该 `audit.py` 链是**死链**（`AuditLogger.default() secret=""`、`verify_hash_chain` 全仓 0 调用点，OPERATIONS:645-647/N45）→ 架构文档指向已失效实现 | 4 |
| C49 | 报告生成数据流：「调用 LLM 生成章节 → 持久化到 DB → 返回 ReportResponse」 | `docs/ARCHITECTURE.md:121-136` · `调用 LLM 生成章节` | 功能存在（含缺失型） | (d)/代码 | 全流程图**无"人工复核闸"**；且报告正文实读 `evidences`+`work_papers`，一条 `audit_findings` 都不印（report_gate 自陈/N52）→ 图与门禁语义两不相关 | 5 |
| C50 | 「`GET /api/v1/audit/export`」为审计日志导出端点 | `docs/OPERATIONS.md:655` · `audit/export` | 功能存在 | (a) HTTP | 路由表无 `/audit/export`（仅 `/audit-events`、`/audit-events/verify`）→ 该导出路径 404（本轮 router 注册核对） | 3 |
| C51 | 令牌：「原令牌仍然有效直至过期（默认 7 天）」(指 access) | `docs/USER_MANUAL.md:119` · `默认 7 天` | 数字或规模 | (b) config | 代码 `access_token_expire_minutes=30`、`refresh_token_expire_days=7`（`app/core/config.py:299-300`）→ 7 天是 refresh；:550 又写"30 分钟过期"。同一手册对 access 寿命给出两个数 | 3 |
| C52 | 「就绪探针（检查 DB/缓存/向量/LLM）」＋「无需任何依赖」启动探针 | `docs/USER_MANUAL.md:502-504` · `就绪探针` | 功能存在 | (a) HTTP | `GET /api/v1/health/ready`：若 LLM/向量未配却返回 ready=true（或反之不查 LLM 却宣称查），即口径不符 | 3 |
| C53 | 「失败时自动重试最多 3 次 / 文件锁被占用时返回只读健康检查应用」 | `docs/USER_MANUAL.md:528-530` · `自动重试` | 状态或保证("自动") | (c) crash | 需制造锁冲突观察（本轮不可）；`data/.startup.lock` 判据可 (b) 读代码 | 2 |
| C54 | REPO_HYGIENE：「文档（README、docs/*.md、*.bat）含测试默认 admin 口令值本身 = 0 处」 | `docs/REPO_HYGIENE.md:79` · `0 处` | 数字或规模 | (b) 其自带脚本 | 对 `conftest` 那**一个**值为真（本轮实测 5 个文档均 False 命中）；但口径窄——**未**覆盖 ONBOARDING/USER_MANUAL 里另一批固定默认口令（C05/C06/C07）→ "文档面=0"读起来像"文档无凭据"，实为"无该特定值" | 4 |
| C55 | REPO_HYGIENE：「tracked 含值文件 = 18 / 行 = 24」（并自我更正旧稿 13/19） | `docs/REPO_HYGIENE.md:81-82,123` · `18 个文件` | 数字或规模 | (b) 其自带脚本 | 需 `git ls-files` 全量脚本跑（本轮不跑写操作/不跑 py 脚本）；文档诚实标注旧数为错 | 3 |
| C56 | 验收：「`git ls-files \| grep -E …` && VIOLATION || Hygiene OK」(2026-10-17 复检输出 Hygiene OK) | `docs/REPO_HYGIENE.md:241-247` · `Hygiene OK` | 运维可执行步骤 | (b)/(c) | grep 只读命令可核；"已移除索引"属 (c)——历史某刻的红/绿不可由当前静态读复现 | 2 |
| C57 | 反向代理 `client_max_body_size 100M;` | `docs/DEPLOYMENT.md:190` · `client_max_body_size` | 运维可执行步骤 | (b) file | 读 `deploy/nginx.conf` 是否与手册一致 | 2 |
| C58 | ONBOARDING：「Webhooks 在管理后台订阅事件 / API Keys 在管理后台创建」 | `docs/ONBOARDING.md:75-76` · `Webhooks` | 功能存在 | (a) HTTP | 端点存在（API_DOMAINS `/admin/webhooks`、`/admin/api-keys`）——真；但均 `admin` 前置，非"管理后台"若前端无对应页则 UI 承诺落空（需前端核） | 3 |
| C59 | ONBOARDING：「一次完整的审计任务,包含 审计证据/审计问题/工作底稿/报告」＋「索引到证据」 | `docs/ONBOARDING.md:36-54` · `索引到证据` | 功能存在＋状态 | (a)/(d) | "底稿索引到证据"这一可追溯性承诺能否被证明：底稿↔证据 ↔ 结论 ↔ 报告 的链接闭合，还是仅概念罗列（人裁）→ 部分 (d) | 5 |
| C60 | README 免责：「上表描述的是设计意图……与当前代码存在已知差距」 | `README.md:18-19` · `设计意图` | 状态（自指免责声明） | (d) 自指 | 这是把整张能力表降级为 (d) 的元声明——诚实，但也意味着**除被点名外的表项不可被文档自身证明** | —（免责） |

---

## Q1 复核与批准（制衡）

**哪份文档断言"高危结论须人工复核才能出正式报告"？** 检索用户面文档后近乎 **0 命中**：
`grep -rn "复核|门禁|批准|approve|未复核|人工" README.md docs/USER_MANUAL.md docs/ONBOARDING.md docs/API_DOMAINS.md docs/ARCHITECTURE.md docs/adr/*.md`
——唯一沾边的是 API_DOMAINS 里"取证单复核/工作底稿审核通过"（`:74-75`、`:289-291`）和 USER_MANUAL 的 `pending_reviews` 字段名（`:207`）。**`USER_MANUAL.md §7 报告生成`通篇不谈复核闸**；`ONBOARDING.md:64-66` 的"一键生成 → 检查并定稿"五步流程把定稿写成人的自觉，而不是系统强制的门禁（C01/C02/C49）。

**哪份断言"谁可以复核"？** 只有代码内文档与运维文档如实写明，用户面文档一律含糊：
- `docs/OPERATIONS.md:629-656`（§6.2）与 `findings.py`/`report_gate.py` docstring：APPROVE 集 = `{reviewer, admin, superadmin}`，**刻意不含 `auditor`**；`report_gate.py:6-8` 原话：「给出结论的人不能批准它被印成对外文书」。
- 三份文档给了**三套角色词表**：`USER_MANUAL.md:104-109` = superadmin/admin/auditor/user；`ONBOARDING.md:26-30` = admin/auditor/**viewer**；代码真实 APPROVE 依赖 **reviewer**——而 `findings.py:32-33` 承认「`reviewer` 角色还没有授予入口（`register` 硬编码 `role=user`），所以可当批准人的实际是 {admin, superadmin}；单人部署因此必须有第二个账户」。

**哪份文档比代码更"强"地承诺制衡？——反过来了：文档比代码更弱/含糊。** 代码的制衡三处硬伤（都不该由我判定，列出可测形状）：
1. **自批 403 只覆盖 `created_by==actor` 且非空**：`findings.py:270-271` `if creator and creator == actor: forbidden()`。**`created_by` 为空的行不拦**（:276-277 明说"当作已经分离过同样是假的"所以不拦它，但结果是空归因行任何人可批）。RED 观测 (a)：插一条 `created_by=NULL` 的 high 结论 → 单一 admin 一步批准 → 过闸。
2. **admin/superadmin 无条件短路放行 APPROVE**：`findings.py:28-31,273-274` 自陈"这条分离不能交给权限矩阵，因为 `has_permission()` 对 admin/superadmin 无条件短路放行"。RED (a)：admin 复核**他人**产出的结论永远放行（只挡自己产自己批）。
3. **报告闸只读表、不读报告正文**：`report_gate.py:43-45`「报告正文汇总的是 `evidences`+`work_papers`，今天一行 `audit_findings` 都不会被印出来（N52）」。RED (a)/(d)：闸拦住的是**不会进文书的那张表**——被拦者去 `/api/v1/findings` 找不到拦他的东西（:78-80, :121-123 已自认这是最糟组合）。

**有没有文档承诺"复核人必须与被审计单位/项目无关"或"按项目指派复核人"？** 检索 `grep -rn "回避|独立|无关|利益|按项目.*复核|per-project" docs README.md` 后 **0 命中**。文档沉默——而这是审计制衡的核心（详见「文档沉默面」）。`report_gate.py:21-36` 的口径只有 `project_id`+高危+两位凭据，**没有**复核人独立性/回避关系。

---

## Q2 防篡改链

**所有关于"链记录什么、防住什么"的承诺**（按文档）：
- `README.md:13` 能力表「审计日志」（宽泛，:18-19 已降级为设计意图）。
- `docs/USER_MANUAL.md:100`「完整审计日志（记录 IP、用户名、结果）」——**"完整"未界定事件集**（C03）。
- `docs/PRODUCTION_CHECKLIST.md:32-34`「`audit_events` 表带 HMAC 哈希链 … 部署后跑 `verify_audit_chain.py`，退出码 0 = 链连续完整；空表退出码 3」——**真**（与脚本 EXIT 0/1/2/3+`--allow-empty` 一致，本轮核）。
- `docs/OPERATIONS.md:629-630`「留痕落在 `audit_events`，每行带 HMAC-SHA256 链（`prev_hash` 指向 `seq-1` 的 hash），密钥来自 `SECRET_KEY`；空密钥直接拒绝构造」。
- `docs/ARCHITECTURE.md:65`「`audit.py`: 审计日志 + 哈希链」——指向**死链**（N45，OPERATIONS:645-647 自曝 `secret=""`、`verify_hash_chain` 0 调用点）（C48）。
- `docs/adr/0003:13,23`「审计日志写 `logs/audit.log.jsonl`，与业务数据库解耦，可被 grep/jq/ELK 直接消费」——**默认已停写**（OPERATIONS:648 / CHECKLIST:35-37）（C13）。

**"哪些事件在链上"文档说得清吗？** 用户面文档**从不点名事件集**。代码实况（本轮 grep 定界，非复测）：链上的动作为 `login`（`auth.py:313`）、`login_failed` 三种 reason（:241/:254/:265）、`login_mfa`（:767）、`finding_reviewed`（`findings.py:326`）。

**读者会怎么误判四类敏感事件（对照可测形状）：**
- **失败登录**：现已入链（D1-B 补，`auth.py:238-243` 注释"链上以前只有成功的登录"）。**旧版"previous investigation 只 login/review"的读数已过期**——文档未更新事件清单，读者无从知道失败登录已受保护。
- **被删的行**：`OPERATIONS.md:633` 说退出码 1 覆盖"`seq` 空洞 = 尾部被删后重写"，`chain_audit.py:171` 的 `tail_below_counter` 就是水位哨兵（**这是后来补的**）。读者若只看 README/USER_MANUAL，会以为"删了就查得出"其实直到该水位检查加入前**尾部删行不可侦测**（与 prompt 给的历史一致）。
- **被改的行**：`chain_audit.py:102-134` `_row_hash` 字段集 `seq,ts,action,user_id,username,resource,path,method,status_code,payload_json,prev_hash`——列出的列被 HMAC 罩住，**未列的列不受保护**（:106-108 原话"少一个字段就有一列不受保护"）。
- **重新签名的链**：`OPERATIONS.md:637-638`＋`chain_audit.py` 诚实承认：持 `SECRET_KEY` 者逐行改写内容并重算 HMAC，`verify` 仍判 `ok`（`suspected_key_change` 只是**推断**，N49）。**RED 观测 (c)**：拿密钥改一行 `action` 并重算该行与其后继的 `hash/prev_hash` → `verify_chain` 返回 `ok=True` → "防篡改"对**能读环境变量的人**不成立。链的真实边界＝防"能写库但没有 HMAC 密钥的人"，文档从未把这边界写给审计读者（C47 rank 5）。

---

## Q3 数字与口径

文档里可数的平台计算类承诺（除性能外，性能见 C38-C40 属 (c) benchmark）：

| 承诺 | 锚点 | 口径是否写明 | 判定 |
|---|---|---|---|
| 「30+ 类 / 30+ 模式，覆盖 7 大领域」 | `USER_MANUAL.md:27,410` | 数=37 模式、7 类（`ai_service.py:37` 解析，本轮 (b) 核） | **可查，真** |
| 7 领域逐条列名（含"投资审计/民生资金"） | `USER_MANUAL.md:413-420` | 代码 7 类名为 财务收支/工程审计/政府采购/专项资金/合同管理/内控合规/资产管理 | **可查，口径清单错（数对名错）** ← 本次新发现，同 D3"数字对口径错"一族 |
| 「全量数据筛查」 | `API_DOMAINS.md:558` | 同文档 `:580` 自陈 `total 是下界`、`_AGGREGATE_CAP=500` | **可查，口径冲突（"全量" vs 500 截断）** |
| 「4类证据完整性评估」 | `API_DOMAINS.md:559` | 未写"4 类是哪四类、完整性=存在还是可采信" | **不可查（口径未定）** |
| `/projects/stats` 返回 `total_evidences`/`pending_reviews` | `USER_MANUAL.md:201-207` | 未写"数哪些行"（是否含信封 kind、是否按 project_id、跨项目泄漏） | **不可查（口径未定）** ← 与 D3 `issue_count=evidence_count` 同族：文档给字段名不给取数口径 |
| `/data-collection/…/profile`（全局/分表画像、`profile-fast`） | `API_DOMAINS.md:608-609,624` | 文档只写"质量报告/SQL聚合"，未写 sum 覆盖整表还是前 N 行 | **不可查（口径未定）**；D3 实测 `profile` 的 `sum` 是前 5000 行、`profile-fast` 才全量——**手册层无此区分提示** |
| 报告缓存「最近 100 份」 | `USER_MANUAL.md:449-450` | 可 (b) 读实现核上限 | **可查** |
| 令牌「默认 7 天」/「30 分钟」 | `USER_MANUAL.md:119,550` | 代码 30min access + 7d refresh（`config.py:299-300`） | **可查，手册对 access 寿命给了两个数** |
| 「33 域 / 333 端点」 | `API_DOMAINS.md:9` | 文档内部自洽（本表实测 33/333），对 code 需 OpenAPI 差分 | **可查（内部真；对外待差）** |
| 「`fail_under=80`」「758 项」 | `README.md:87,91` | 80 静态可证（真，`pyproject.toml:216`）；758 需 collect（(b)） | **可查** |

**新发现（非重复 D3）**：`USER_MANUAL.md:413-420` 的领域列举与 `report_gate`/`ai_service` 的真实 category 集**名实不符**（数对、名错、口径未锚定），属"稳定地错但读起来对"的那一族；以及 `API_DOMAINS.md:558`「全量」vs `:580`「下界/500 截断」的**同文档内口径自相矛盾**。

---

## Q4 部署与恢复（每步：字面命令 / 成功可观测成什么 / 文档是否写出）

诚实提醒：`DEPLOYMENT.md/OPERATIONS.md/CHECKLIST.md` 大量步骤**自带**退出码判据（如 `verify_audit_chain.py` 0/1/2/3、`prove_*` 小计行、`alembic check` 退出码 0），这类是"有输出检查"的。**下面只列"无输出检查写死"或"命令指向不存在之物"的**：

| 步骤 | 文档字面命令 | "成功"应可观测为 | 文档是否写出该判据 |
|---|---|---|---|
| 健康验证 | `curl http://localhost:8000/api/_health_ping` 应返回 `{"status":"ok"}` | HTTP 200 + 体 | ✅ 写出（DEPLOYMENT:33-34、CHECKLIST:60） |
| 建 schema | `docker-compose exec api alembic upgrade head` | 无（未给期望退出码/无 `alembic current` 核对） | ⚠️ 部分：CHECKLIST:38 另处要求 `alembic check` 退出码 0，但 DEPLOYMENT 本节不核 |
| 迁移自证 | `python scripts/prove_migration_paths.py --allow-destructive` | `PASS=* FAIL=0`/exit 0 | ✅ 写出（DEPLOYMENT:88-90,105-110），但**容器版从未实跑**（N74 :95-111 自认 🔶） |
| 备份（PG） | `pg_dump -U audit audit \| gzip > backup_*.sql.gz` | 无（不校验 gzip 完整性、不校验库行数） | ❌ 未写 |
| 备份（Chroma） | `tar czf chroma_*.tgz /var/lib/docker/volumes/…` | 无；**且恢复段无对应 chroma 恢复命令** | ❌ 未写（备份了但没教怎么回） |
| **恢复** | `gunzip -c backup_*.sql.gz \| docker-compose exec -T postgres psql -U audit audit` | 未定义（无行数核对、无 `verify_audit_chain.py` 重跑） | ❌ **未写任何成功判据**（C10, rank 5） |
| 灾难恢复流程 | 「启动备用→恢复库→启 API→验证健康→切流量」 | 仅"验证健康检查"一句，无命令/期望码 | ⚠️ 半成品（OPERATIONS:710-716）；RTO/RPO 数字从未实测（:724 自认） |
| 密钥轮换 | 「生成新密钥→更新环境变量并重启→旧 JWT 失效」 | 未给"如何确认旧 token 已失效"（应 = 拿旧 token 调 API 期望 401） | ❌ 未写（C21）；且 `verify_audit_chain` 会因此报 `suspected_key_change`（:637）——**轮换后链校验的预期红态文档未与"这是正常"关联说明** |
| 服务 down | `docker-compose restart api` | 无（应随后 `_health_ping`/`/readyz`） | ❌ 未写判据（CHECKLIST:111） |
| 数据库锁死 | `docker-compose restart postgres` | 无 | ❌ 未写判据（CHECKLIST:113） |
| 密钥泄露 | 「立即轮换 SECRET_KEY(全员重登)」 | 无（全员重登如何验证旧会话全断？） | ❌ 未写判据（CHECKLIST:115） |
| **部署后验收** | 「跑 `scripts/test_r57_perf_baseline.py` 等 7 条」 | 脚本根本不存在 → 无法产出任何信号 | ❌ **命令指向不存在的脚本**（C09, rank 5；README:94-97 已认，但 CHECKLIST 未同步） |

**Q4 一句话**：真正被执行才能裁决的动作里，**恢复（C10）、验收（C09）、密钥轮换（C21）三条最危险**——前两条要么无判据要么无对象，第三条的副作用（旧 token 断、链报 `suspected_key_change`）没跟"这是预期"连起来写。

---

## 文档沉默面

政务/国企审计部署通常需要、而上述文档**通篇未提**（`grep` 全域 0 命中，除非注明）。每条给"为何期待它"。标准条款**不凭记忆引用**：涉及国标的写"需要外部核对"，并说明要哪段文本。

- **被审计单位之间的多租户隔离**：`app/api/findings.py:5-9` 明确任何 `DATA.READ` 角色能看到**全部**结论、无行级归属。ONBOARDING/USER_MANUAL 均无"甲单位审计员看不到乙单位数据"的承诺。为何期待：审计平台跨多个被审计单位部署，串味即泄密。（存在 `/admin/tenants` 端点但用户文档不解释其隔离语义。）
- **审计 / 复核 / 批准 三角色在**同一账户系统**里的强制分离（职务回避）**：见 Q1——`reviewer` 无授予入口、admin 短路放行、空 `created_by` 不拦，文档未承诺"给出结论的人不得是批准人、批准人不得与被审计单位有利害关系"。需外部核对：《国家审计准则》中关于复核层级/回避的条文（需要：准则中"审计组—复核—业务会议审定"三级职责的原文，才能判本平台是否满足）。
- **数据保留期限 / 归档（NAS/磁带）**：`docs/OPERATIONS.md:1553` 仅出现一次 NAS 探测（属取证脚本语境），无任何"审计档案保存 N 年、到期归档到哪、如何验证归档完整性"的承诺。ADR-003 甚至写"崩溃可丢最后 1s 事务(可接受)"（C15）——与审计档案"零丢失"预期相反。需外部核对：审计档案/会计档案保管期限的具体年限文本（不凭记忆给数字）。
- **电子数据取证的证据链（chain of custody）**：`API_DOMAINS.md:559`「evidence-chain 4类证据完整性评估」是唯一近邻，但未界定"完整性"=存在校验还是采集—封存—流转全程可追溯。`OPERATIONS.md:4,130` 出现"取证"多指**本机调试取证目录**，非司法取证链。为何期待：政务审计常需向被审计单位/司法移交，采集时间、操作人、封存哈希须成链——而这恰是本平台审计链该覆盖却未覆盖"编辑/删除"的（Q2）。
- **国产化 OS/DB 支持（信创）**：README/DEPLOYMENT 只写 Windows/Linux/macOS + SQLite/PostgreSQL。无麒麟/统信、达梦/人大金仓/GaussDB 适配声明。为何期待：政务国企采购常要求信创目录兼容。
- **时间源 / 时钟同步（NTP）对时间戳的影响**：`chain_audit.py:12-15` 把时间戳规范化用于哈希，但全文档无"服务器时钟漂移/跳变会如何影响链与审计时间可信度、须配 NTP"的运维项。为何期待：审计留痕的时间不可信＝证据不可采信。
- **离线 / 内网（air-gapped）安装**：ONBOARDING/DEPLOYMENT 全依赖 `git clone`、`docker-compose pull`、`pip install`、外网 LLM/OpenAI、Ollama。无"内网离线介质安装、模型权重离线导入"路径。为何期待：涉密审计系统常物理隔离。
- **备份加密与备份介质上的凭据保护**：DEPLOYMENT 备份命令直接 `pg_dump | gzip` 明文落盘，无加密/访问控制/离线保管要求；`data/.generated_admin_password` 的 Windows ACL 弱点文档已自认（C26）但备份文件层面沉默。
- **RBAC 与实际授予入口的一致性**（角色被"发明"却发不出去）：`reviewer`/`viewer` 在文档存在、在授予路径缺位（Q1）——文档无"如何创建一个有 APPROVE 权的复核账户"的可执行说明。为何期待：制衡要能用第二账户落地，DEPLOYMENT:230 说"单人部署从此必须有第二个账户"却没给建账户步骤。

---

## 我没做到什么

1. **未运行任何服务/测试/benchmark/脚本**（硬约束）——因此 (c) 类承诺（性能 230+/30+/3-5 倍/首包<100ms、恢复成功、crash 后链行为、密钥轮换副作用、RTO/RPO）我**只界定 RED 形状、不判红绿**；需 D4 实跑或独立 benchmark 才能定。`data/audit.db` 未碰（md5 哨兵归并发套件）。
2. **未与真实 OpenAPI 差分**：C27「33 域/333 端点」我核到了"文档内部自洽"，但"是否等于运行中 app 的真路由集"需 `GET /api/openapi.json` 比对——生成时间 2026-10-17，可能已漂。
3. **代码"编辑/删除是否入链"只做了 grep 定界、未复测**：Q2 的事件集来自调用点静态识别（login/login_failed/login_mfa/finding_reviewed）；`action="create"/"delete"` 出现在 `admin.py`/`knowledge_bulk.py` 但**疑似走旧 `AuditLogger`（内存/闭集 ActionType）而非哈希链**（`chain_audit.py:1-8` 自陈两套链并存、旧链 secret=""）。**需外部核对**：逐调用点确认哪些写入真正落到 `audit_events` 链、哪些只进死链或缓冲区——这决定"完整审计日志"（C03）究竟覆盖到什么。
4. **凭据值未逐条核验登录**：C05/C06/C07 的"手册默认口令登录失败"是据 `bootstrap.py` 逻辑（admin 用 env/生成值、auditor 用源码硬编码值、viewer 不创建）推断，未起服务真 `POST /auth/login`（本轮禁止）。值本身未入本文。
5. **`USER_MANUAL.md` 版本陈旧性未穷尽比对**：该手册自署 v7.0.0/2026-06-05，早于 README 7.1.0 与 10 月那轮诚实化。我抽取了其高伤害承诺，但**未**逐条判断每条在"诚实化之后"是否已被别处更正——跨文档一致性矩阵留待成文阶段。
6. **未覆盖的文档面**：`docs/AUDIT_PLATFORM_EVALUATION_ROADMAP*.md`、`docs/WORKFLOW.md`、`docs/SSE_PROTOCOL.md`、`docs/OCR_BACKENDS.md`、`docs/production_readiness_assessment_*.md`、`docs/code-quality-report-*`、顶层 `RUNBOOK.md` / `DEPLOYMENT_CHECKLIST.md` / `CLAUDE.md` / `CONTRIBUTING.md`——任务未点名，未清点；其中 `DEPLOYMENT_CHECKLIST.md` 与 `docs/PRODUCTION_CHECKLIST.md` 疑似两份并存、口径可能不一，**需外部核对**（值得单列一条"为什么有两个上线清单"）。
