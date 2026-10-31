# 幂等键设计调研 — N-R1-4（Idempotency-Key 落进程内存，重启即失效）

- 调研日期：2026-10-28（本文件内所有 version/licence/pushed_at 均为当日本会话现读，非记忆、非博客）
- 流程依据：skill `oss-design-survey-before-implementing`（步骤 0 声明：本调研在任何实现代码之前运行）
- 触发缺陷：外部评审 N-R1-4（controller 任务 #26）
- 状态：**调研产物，不含任何实现**。落库/改承诺的产品承诺裁决权在用户。

## 1. 问题定义（rule 1：先说问题，不说工具）

**问题一句话**：让"相同幂等键只产生一份报告"这个承诺在进程重启后依然成立（或诚实降级该承诺）。

**代码事实（本会话实测，grep + Read 定位）**：
- 承诺文案在 `app/api/report_v2.py:392`（Query 参数 `idempotency_key` 的 description："R103 幂等键 - 相同键的请求只产生一份报告"），另见 `:400` docstring。
  注意：键走的是 **Query 参数**，不是 HTTP `Idempotency-Key` 请求头。
- 存储实现**不在 `app/services/report_service.py`**（该文件不存在；服务实现是 `app/services/report_generation_service.py`）。真正的幂等存储在
  `app/core/resilience.py:147` `class IdempotencyStore` —— `self._store: dict[str, IdempotencyResult] = {}`（`:159`），进程级单例
  `get_idempotency_store()`（`:262-268`），TTL 默认 86400s、max_size 50000（`:157`）。
- 调用链：`report_v2.generate_from_project`（`:384`）→ `make_idempotency_key`（sha256 截 32 位，`resilience.py:248`，复合范围=user+project+format+template+key，`report_v2.py:412-419`）→ `idem_store.start/finish/abort`（`:421/:522/:445,457,537`）。
- 现有实现的两个次生缺陷（读码可得，非猜测）：
  1. `idem_store.finish(cache_key, response=resp)`（`report_v2.py:522`）在外层事务提交（`get_db_transaction`）**之前**执行——提交失败时 dict 已记 completed，重放会指向不存在的报告。
  2. 缓存的 `resp` 里带着首次请求的 `task_id`（`report_v2.py:519`），重放时原样返回旧 task_id。

## 2. 本仓库许可证（rule：现读，不回忆）

```
$ head -1 LICENSE
MIT License
$ grep -n "^license\|license =" pyproject.toml
21:license = { text = "MIT" }
```
⇒ 本仓库 MIT。许可证门按 playbook 阶梯判：MIT/BSD/Apache-2.0/ISC 可借；LGPL 停下问人；GPL/AGPL 先问；NONE/NOASSERTION 必须读 LICENSE 文件。

## 3. 本环境实测事实（决策备忘的度量基线）

```
$ D:/工作/audit/.venv/Scripts/python.exe -c "import sqlite3;print(sqlite3.sqlite_version)"
3.53.1                     # ≥ 3.24 ⇒ 本 venv 的 SQLite 支持 UPSERT（ON CONFLICT DO NOTHING/DO UPDATE）
$ netstat -an | grep LISTENING | grep -E ":6379|:5433|:5432"
(无输出，exit 1)            # Redis 与 PostgreSQL 均未监听（5433 的 PG 是有意不启动的）
$ docker version
bash: docker: command not found   # 无 docker
```
- 应用在 SQLite WAL 模式运行，连接级 PRAGMA：`journal_mode=WAL`、`busy_timeout=30000`（`app/infrastructure/database.py:67-71`，另 `connect_args timeout=30` 在 `:59`）。
- 测试用 `alembic upgrade head` 从空文件造 schema（`tests/conftest.py:398-447` `build_alembic_shape`），生产禁 `create_all`（`database.py:110-132` QW-3.3）⇒ **任何落库新表必须配 alembic 迁移，否则 alembic 造型的测试库里没有它**。
- 仓库内已有"durable 唯一键表"先例：`SystemSetting.key`（`app/infrastructure/models.py:82`，`unique=True, index=True`）。
- 传输坑（playbook 实测 + 本会话复证）：`curl` 不带 `--compressed` 慢 ~25 倍；本会话再次证明 urlopen 拉 PyPI 大包 `idempotency`(6.5KB 压缩前) 走 urlopen 花了 84.6s。**GitHub API 在本机走 curl/schannel 直接 TLS 失败**：
  `curl: (35) schannel: ... CRYPT_E_NO_REVOCATION_CHECK`、`code=000`——改用 venv Python urllib（OpenSSL）+ JSON sanity gate 后成功（响应体均为小 JSON，管道内校验，无未验证文件落盘）。`oss_pkg_meta.sh` 本身已内置该 gate（非 200/解析失败 ⇒ NO_DATA，不落盘）。

## 4. 权威元数据（逐字粘贴，`oss_pkg_meta.sh` 输出）

```
pypi   django-idempotency-k | v1.3.0          | MIT                            | via=license | bytes=5286 secs=1.709746
pypi   fastapi-idempotent   | v0.0.3          | NONE                           | via=NONE | bytes=1887 secs=0.933630
pypi   idempotency          | v0.1.0          | MIT                            | via=license | bytes=4803 secs=0.616054
pypi   fastapi-idempotency  | v0.1.1          | MIT                            | via=license_expression | bytes=4894 secs=0.607569
pypi   idemperor            | NO_DATA http=404
```
（idemperor 为占名试探，404 即不存在，剔除。）

GitHub 活动轴（curl 路径 `http=000` 失败后，经 urlopen + JSON gate 取得；同格式逐字）：
```
github yoyowallet/django-idempotency-key | active | MIT | pushed=2025-01-13 stars=56 open_issues=11 | bytes=6996 secs=0.9
github ohshya/fastapi-idempotency | active | MIT | pushed=2026-09-23 stars=0 open_issues=0 | bytes=5642 secs=0.4
github ietf-wg-httpapi/idempotency | active | NOASSERTION | pushed=2026-10-22 stars=25 open_issues=10 | bytes=6756 secs=0.4
release v1.3.0 published=2023-05-02 | bytes=2067 secs=0.4     # django-idempotency-key /releases/latest，与 PyPI v1.3.0 交叉核对一致
```
维护活跃结论全部以上述 `pushed_at`/`archived` 为据，不以名气为据。

## 5. 三轴对比表

| 我要解决的问题 | 同类项目（版本/许可证，现读+时间戳） | 借了什么 / 没借什么 | 已知坑点 |
|---|---|---|---|
| R103 承诺在重启后成立 | **IETF HTTPAPI `Idempotency-Key` 草案**：draft-ietf-httpapi-idempotency-key-header-08，2026-10-22 更新，Active Internet-Draft（**尚未是 RFC**）；repo `ietf-wg-httpapi/idempotency` pushed=2026-10-22, archived=False, spdx=NOASSERTION（IETF 文档许可，非软件许可证） | **借语义**：键复用但载荷不同⇒4xx（草案：422）；同键并发⇒409；重试应得到与原始请求一致的重放响应。**不借机制**：它是协议规格，本仓库键走 Query 而非 header，改造面是产品决策不是本调研权限 | 仍是 Active Draft，条款可能继续变动（现读 datatracker 页 2026-10-28）：https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/ |
| 同上 | **Stripe API 幂等语义**（文档，无版本/许可证概念；现读 docs.stripe.com 2026-10-28） | **借语义**：键至少保留 24h；同键同参**重放原响应**（不是重新执行）；同键不同参报错；预执行校验失败时**不保存结果**（允许换键重试同一意图）。**不借机制**：Stripe 存储引擎不可见，无从借 | 文档明说校验失败等场景"we don't save the idempotent result because no API endpoint initiates the execution"——落库设计若不区分"未执行"与"已执行"会复刻这个坑：https://docs.stripe.com/api/idempotent_requests |
| 同上 | **django-idempotency-key v1.3.0 / MIT / via=license**（PyPI 现读；GitHub pushed=2025-01-13、archived=False；最新 release v1.3.0 发布于 **2023-05-02**） | **借语义**：键+请求体指纹入库、完成态缓存响应、冲突返回缓存。**不借机制**：Django middleware + Django ORM 模型，本仓库是 FastAPI+SQLAlchemy async，机制整体不可移植。**环境事实挡机制**：README 明写支持矩阵 Python 3.7–3.11 / Django 2.2–4.2 | README（本会话实读）警告：middleware 模式会强制**所有** non-safe 请求必须带键否则 400；发布停滞 2023-05（release 现读）：https://github.com/yoyowallet/django-idempotency-key |
| 同上 | **fastapi-idempotent v0.0.3 / NONE / via=NONE**（PyPI 现读；project_urls 为空、描述中无 GitHub 链接——本会话实测扫描） | **什么都不借**。许可证门：`NONE` ⇒ 必须读 LICENSE 文件，而**找不到可得的源仓库** ⇒ 未解决 ⇒ 不可借（rule 4：来源不明不进仓库） | 维护活跃：**待查**（无仓库可查）；许可证不可判定，这本身即是最硬的坑 |
| 同上 | **fastapi-idempotency v0.1.1 / MIT / via=license_expression**（PyPI 现读；GitHub `ohshya/fastapi-idempotency` pushed=2026-09-23、archived=False、**stars=0**） | **借语义+借模式（不借包）**：README 本会话实读，其默认 `MemoryStore` 的自述与 N-R1-4 同病——"the in-memory default does not survive a restart or a second worker"；它给的成熟形态值得照抄语义：claim/lease+heartbeat（慢请求不被误判为遗弃）、键复用但 method/path/query/body 不同⇒422、重放存储的原始响应、`Store` 协议把持久化留给调用方。**不借包**：stars=0（发布极新、无社区验证）；后端只有 tortoise（本仓库是 SQLAlchemy async）；装包本身需先问用户（依赖门） | README 明写两大坑：中间件的簿记与业务写库**不在同一事务时不原子**（"write the idempotency record in the same database transaction as the charge"）；默认按客户端 IP 分组，NAT/共享 IP 与 token 轮换会让键失效：https://github.com/ohshya/fastapi-idempotency |
| 同上 | **`idempotency` v0.1.0 / MIT / via=license**（PyPI 现读；summary："A function-level idempotency guard that prevents duplicate side effects"；requires_python >=3.10；无 project_urls） | **不借**（函数级装饰器路线与本缺陷的 HTTP 端点语义不同，且无仓库可读）。**读档失败即如实标注**：设计细节 **待查** | 维护活跃：**待查**（无仓库 URL，未能实读 docs/issues）；这正是"搜索只产生候选"的一例 |
| 同上 | **零依赖：SQLite UPSERT / PostgreSQL ON CONFLICT（官方文档现读 2026-10-28）** | **借机制**（这是唯一机制可直接落地的候选）：唯一索引键 + 冲突处理。SQLite 官方："UPSERT syntax was added to SQLite with version 3.24.0 (2018-06-04)"——本 venv 实测 **3.53.1**，可用；但跨方言更稳的是 INSERT + 捕获 IntegrityError（SQLAlchemy 通用，PG 5433 一旦启用同一代码成立）。**不借**：任何新运行时（本机无 Redis/PG/docker，实测 §3） | SQLite 官方 Limitations（现读）：DO UPDATE 的冲突解决算法恒为 ABORT，一条违反约束整个 INSERT 回滚；virtual tables 不支持 UPSERT。PostgreSQL 官方（现读）：排除约束不能作 DO UPDATE 的 arbiter；仅 NOT DEFERRABLE 约束/唯一索引可作 arbiter；输入提案重复行触发 cardinality violation；CONCURRENTLY 重建索引窗口期 ON CONFLICT 可能意外报 unique violation。https://www.sqlite.org/lang_UPSERT.html https://www.postgresql.org/docs/current/sql-insert.html |

列 4 自检：凡声明"坑点"的行均给出本会话实际读过的 URL；未能实读的一律写 **待查**（`idempotency`、`fastapi-idempotent` 两行）。

## 6. 许可证裁决（逐候选）

| 候选 | 许可证（现读字段） | 裁决 |
|---|---|---|
| django-idempotency-key v1.3.0 | MIT（via=license，PyPI；GitHub spdx 亦 MIT） | **可借**（借语义；引用处记项目+版本） |
| fastapi-idempotency v0.1.1 | MIT（via=license_expression，PyPI；GitHub spdx 亦 MIT，交叉一致） | **可借**（借语义+Store/lease 模式；**不采纳包**——依赖门需先问用户） |
| `idempotency` v0.1.0 | MIT（via=license） | 可借但无借鉴价值，未实读 → 不引入 |
| fastapi-idempotent v0.0.3 | **NONE**（via=NONE，PyPI） | **不可借**：无可达源仓库 ⇒ LICENSE 不可读 ⇒ 按门不判定、不使用（rule 4） |
| IETF HTTPAPI 草案 | GitHub spdx=NOASSERTION（IETF 文档许可条款，非软件许可） | 引用/借语义可（规格文本引用是标准做法，注明 draft 编号）；成段抄录条款文字需按 IETF Legal Provisions 注明出处 |
| Stripe 文档 | 专有文档，无代码借鉴 | 借语义可（引用 URL）；不复制文档正文 |
| SQLite/PostgreSQL 官方文档做法 | SQL 标准/厂商文档描述的机制，非受许可证约束的代码 | **可借机制**（自写代码，出处注释 lang_UPSERT.html / sql-insert.html + 版本） |

## 7. 决策备忘（给 controller：两个方向在本仓库真实环境里的代价）

### 方向 A：落库（durable key）

改动面（全部有本会话行号为据）：
1. 新表（如 `report_idempotency_keys`：复合键列 `unique=True`——沿用 `models.py:82` 的既有先例 + status(in_progress/completed) + 响应快照 + created_at）。**必须配 alembic 迁移**：`tests/conftest.py:408` 从 `alembic upgrade head` 造形状，生产 `database.py:123-132` 禁 `create_all`；漏迁移 = 测试库缺表 + 生产 schema 漂移。
2. 冲突处理选型（本环境实测）：venv SQLite **3.53.1 ≥ 3.24**，`ON CONFLICT DO NOTHING` 方言上可用；但捕获 `IntegrityError` 在 SQLite 与（未来启用的）PG 5433 两条路上同一份代码成立，且天然覆盖 SQLite "DO UPDATE 恒 ABORT" 坑（§5 最后一行）。
3. 并发/在途语义：`_in_progress` 集合（`resilience.py:160`）换成 DB 行状态 + 条件 UPDATE claim；现有"该幂等键正在处理中" 400（`report_v2.py:423`）可顺势对齐草案的 409——语义变更本身要用户点头。
4. **必须顺手修的原子性**：`finish` 在外层提交前写 dict（`report_v2.py:522`，§1 次生缺陷 1）。落库版必须把幂等行的 completed 写入放进与报告行**同一事务**（`get_db_transaction`），提交失败则键行一并回滚、允许重试——fastapi-idempotency README 的"same database transaction"告诫（§5）与此完全对上。
5. 写放大代价：每次报告生成多 1-2 次 INSERT/UPDATE。WAL + `busy_timeout=30000`（`database.py:67-71`）下单写者 SQLite 吸收得住；无新运行时依赖（本机无 Redis/PG/docker，实测 §3——**草案类"用 Redis 做共享键存储"的机制在此环境根本起不来，这是量出来的，不是偏好**）。

**同一键重放时"内容"怎么办（题设要求引用码路）**：
- `report_v2.generate_from_project` 命中缓存时的"同一份报告"来自 dict 里的响应快照重放（`report_v2.py:424-432`）；未命中则**整条重新执行**：重新读 evidences/workpapers（`:461-501`，两次请求之间证据行可变化）、重新 `Report(id=str(uuid.uuid4()))`（`report_generation_service.py:814`）、正文内嵌 `datetime.now(UTC)` 生成时间戳（`:275`、`:377`）。
- 本会话实测：`_ai_summary`（`report_generation_service.py:635-665`，`self._ai.chat(..., temperature=0.3)` 在 `:659-661`）在全 `app/` 内**没有任何调用方**（grep 全仓库仅命中定义行），且 `report_v2.py` 无 AI 服务 import ⇒ 当前 from-project 路径**不经过 LLM**。"同键不同 LLM 输出"今天还不是活路径的实然——非确定性来自 **时间戳/uuid/两次请求间 DB 状态**；若日后把 `_ai_summary` 接入（它是合并自旧 ReportService 的遗留口），temperature=0.3 会叠加真正的 LLM 非确定性。
- 结论（对两种设计都成立）：**durable key 必须重放存储的响应快照（或至少重放 report_id 指向的已生成文书），绝不重新执行生成**；否则"一份报告"承诺在时间戳与主键层面就已破产。

### 方向 B：改承诺（in-process + 文档如实）

- 改动面近乎纯文案：`report_v2.py:392,400` 的描述改为"仅在当前进程生命周期内（默认 24h TTL）保证同键一份；重启/多 worker 后不保证"，并同步 `docs/`。
- 零迁移、零 schema、零依赖——**这是它全部的优点**。
- 但这是**产品级承诺的降级**：R103 的现有文案是绝对陈述（"相同键的请求只产生一份报告"）。审计文书场景里"同一个键出两份报告"是业务事故而不是文档瑕疵。**本调研不代拍板——改承诺必须用户签字**（任务书亦如此要求）。
- 次生事实：若部署跑多 worker（uvicorn/gunicorn workers>1），in-process dict 连"不重启也守不住"——承诺降级要连这条一起写进文案。

## 8. 需要用户拍板的开放问题（每条一行）

1. R103 的"一份报告"承诺要不要跨重启成立（选 A），还是接受"进程内 24h"的诚实降级（选 B）？——这是产品承诺，只有用户能定。
2. 落库时重放的是响应 JSON 快照还是按 report_id 现拉？（dict 现在连旧 `task_id` 一起重放，`report_v2.py:519-522`——沿用即固化这个怪癖。）
3. 键复合范围维持 user+project+format+template+key（`report_v2.py:412-419`），还是改 Stripe/草案式"同键不同 payload ⇒ 422"？
4. `idempotency_key` 是否从 Query 参数迁到 `Idempotency-Key` 请求头（草案与 Stripe 的约定），OpenAPI 兼容窗口多长？
5. 键行保留与清理策略（Stripe 参照 ≥24h；草案不设上限）——谁批 alembic 迁移与清理任务？
6. 并发冲突文案从 400（现状 `report_v2.py:423`）改为草案规定的 409 是否纳入本次改动？

## 9. 推荐（含最强反方）

**推荐：方向 A（落库），零依赖形态**——唯一键表 + IntegrityError 捕获 + completed 行与报告行同事务 + 重放存储快照；借 `fastapi-idempotency` v0.1.1 (MIT) 的 claim/lease 与 422 语义、借 Stripe 的"重放而非重执行"语义、借 SQLite/PostgreSQL 官方文档的 upsert 机制（出处记于 §5 表与 §6）。不采纳任何新包、不引入任何新运行时。

**最强反方论证**：落库为一个端点发明了新的持久化装置（迁移、清理策略、状态机三件新面积），而成熟先例自己也不把承诺做成永久——Stripe 的键窗口才 24h，fastapi-idempotency 的默认存储同样是进程内存；若部署事实就是"单进程、重启罕见"，方向 B 用一段诚实文案零成本消除的是**同一个谎**，风险远小于给审计系统再加一张要永远维护的表。此反方成立的唯一前提是"重启后同键重试"在真实运维中不发生——这一点 controller 手里没有证据，用户有。

## 附：本会话引用出处

- https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/ （草案状态/版本，2026-10-28 实读）
- https://docs.stripe.com/api/idempotent_requests （Stripe 语义，2026-10-28 实读）
- https://www.sqlite.org/lang_UPSERT.html （"added with version 3.24.0 (2018-06-04)"、Limitations，实读）
- https://www.postgresql.org/docs/current/sql-insert.html （ON CONFLICT 全部坑点引文，实读）
- https://github.com/yoyowallet/django-idempotency-key （README/middleware 警告，实读 raw via API）
- https://github.com/ohshya/fastapi-idempotency （README 全文，实读 raw via API）
- PyPI: django-idempotency-key / fastapi-idempotent / fastapi-idempotency / idempotency 的 `/pypi/<pkg>/json`（oss_pkg_meta.sh + --compressed，逐字见 §4）
- 候选发现途径含一次 WebSearch（fastapi-idempotent 仓库检索，未产生可用仓库链接——搜索只生成候选的原则在此再次生效）。
