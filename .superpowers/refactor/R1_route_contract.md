# R1｜路由面契约判据（重构批 1 的交付物）

生成：2026-10-30，HEAD `ce80fb1`（我提交 D1C 报告之后的头）。工具：`scripts/prove_route_contract.py`，
基线：`scripts/route_contract_baseline.json`（63,509 字节，342 条路由）。

## 现量（全部用 tracked-only 人口，理由见台账行 `t8-md5-pin-occurrences` 的历史）

| 量 | 值 | 怎么量的 |
|---|---|---|
| APIRoute 总数（方法×路径） | **342** | 裸 `FastAPI()` + `include_router(v1_router, prefix="/api/v1")` → `app.openapi()['paths']` |
| 去重路径 | 301 | 同上 |
| 方法分布 | GET 162 / POST 154 / PUT 9 / DELETE 17 | 同上 |
| 声明了 `response_model` 的 | **61** | 两个独立口径相符：`APIRoute.response_model is not None` = 61；`responses.200.content…schema` 非空 = 61 |
| **没有体契约**的路由 | **281** | 342 − 61 |
| `app/api` 下含裸 SQL 的文件 | ~~**19**~~ → **12**（共 44 个 tracked 文件） | 见下面的"提交后 25 分钟的更正" |

## 提交后 25 分钟的更正（`5bf57e2` 之后，2026-10-30 02:03）

上面那一行原本是 19，**错了**：我的正则 `text\(` 会匹配到 `read_text(`。
换成要求 `text(` 前面不是标识符字符（`[^_[:alnum:]]text\(`）之后，真实人口是 **12**，
被误判的 7 个是 `analysis / bank_flow / document / realtime / skills / state / sync_tasks`
（它们只有 `read_text(`，一条 SQL 都没有）。

发现路径本身值得记：批 2 我按"选个最小文件先验证回路"打开 `app/api/state.py`，
里面只有一行 `_SNAPSHOT_FILE.read_text(...)` —— 它根本不该在违反名单里。

修正动作（都留了证据）：

- 台账行 `refactor-sql-in-api-files-ceiling` 的命令换成新口径，钉值 19 → **12**；
- **先证敏感再重钉**：往一个不属于 12 的文件加一行真 `await session.execute("SELECT 1")` ⇒ 12→13，
  还原 ⇒ 13→12，文件 md5 逐字节相同；
- 更正就地写在本文与提交信息里，不偷偷改数；`5bf57e2` 的提交信息里那个 19 保留原样
  （那是当时那次跑的真实输出，抹掉它等于抹掉我自己的错）。

⇒ 对 批 2 的实际影响：**要下沉的是 12 个文件而不是 19 个**，工作量小三成，
而 `CLAUDE.md:187` 与现实的落差仍然是真的（12 个文件、`aggregate.py`/`audit.py` 里多处 `session.execute(`）。

教训归类型：**判据虚报的另一个方向**。上一次是我把覆盖面报小（61 报成 342 的反面），
这次是把违反数报大（19 vs 12）—— 同一条纪律管两边：**计数之前先问"这个 token 到底在数什么"**，
而不是看到非零就当人口。
| 声明额外 `responses` 的 | **0** | 逐条读 `APIRoute.responses` |

`CLAUDE.md:187` 写的是「所有查询使用 SQLAlchemy ORM (禁止裸 SQL)」，而 19 个文件里有 —— **规则在、违反在规模上、
没有任何东西能红**。这就是这一批要补的裁判。

## 工具**看不见**什么（写在这里，不允许用工具名冒充能力）

281/342 的端点不声明 `response_model`，本仓统一信封是**运行时**拼的，所以**响应体结构不在 OpenAPI 里**。
⇒ 契约快照管得到"路由面"（路径 / 方法 / 状态码 / 参数面 / 已声明模型的键），
**管不到**那 281 条的体形状；那部分由既有逐键比对用例守着
（先例：`tests/test_report_approval_gate.py` 的 `::test_finalize_endpoint_blocks_until_reviewed`
里有 `assert body["data"] == _gate_details(1, 0)` —— 整个 `data` 字典相等，多一个键少一个键都会红；
早先我在这儿写 `:387/:413` 是**旧报告里的行号**，本文件实测那两条用例在 401/424。
行号会漂，用例名和内容不会 —— 本仓台账纪律第 8 条说的就是这个）。
台账行 `refactor-routes-without-body-contract` 把 281 钉成**上限**：批 2 之后只许降。

## 三个"能红"证明（不是"跑绿了"，是改一下就动）

1. **路径改名**（`app/api/state.py` 的 `GET /current` → `GET /current-renamed-for-mutation`）
   ⇒ `rc=1`，打印 `新增: GET /api/v1/state/current-renamed-for-mutation` / `删除: GET /api/v1/state/current`；
   还原后 `rc=0`，文件 md5 逐字节回到 `9ad1be91…`。
2. **被引用模型的键改动**（给 `LedgerPenetrationResponse` 加一个可选字段）
   ⇒ `rc=1`，且只改那一条：`POST /api/v1/ledger-penetration/analyze :: resp: 'e241645c6904' → '929a2feae188'`。
   这一条是**修完 bug 之后**才成立的证明（见下面第 2 个错）。
3. **台账三行的敏感性**：删一条基线 ⇒ 342→341；把一条 `declared_model` 翻真 ⇒ 281→280；
   往一个**不含匹配**的 api 文件加一行 `session.execute(` ⇒ 19→20（第一次我加在 `state.py`，
   它本来就在 19 里，所以数字不动 —— 那是我的探针错，不是行不灵敏）。三处都还原后回到原值，
   探针文件 md5 相同、`git status` 干净。

## 工具自己的两个错（都是"判据虚报"型，比没有判据更坏）

1. **空 schema 也产出 token**：`_tokenize_schema({})` 原本返回 `["leaf:unknown"]`，
   于是 342 条全被标成"有体契约"，工具自报的覆盖面从真实的 61 虚报成 342（**5.6 倍**）。
   修成空 schema ⇒ 零 token。
2. **`$ref` 解析路径错**：`_SCHEMAS` 存的已经是 `components.schemas` 子树，我又从 `parts[1:]` 走
   （= `schemas/<Name>`），于是**每个顶层 `$ref` 都解析成 `{}`** ——
   表现就是"计数 60 而不是 61"这个我解释不了的差 1。追下去发现
   `POST /api/v1/ledger-penetration/analyze` 明明声明了 `LedgerPenetrationResponse`，
   它的键在契约里**全不可见**：谁改这个模型的键，契约不会红。
   修成从整份文档根走指针，然后上面第 2 条证明确认它真的能抓。

顺带记两条我自己的读数错（同一天第三次、第四次）：

- `subprocess(text=True)` 读 git 输出时，git 的中文报错是 GBK，UTF-8 解码把 reader 线程直接打死
  ⇒ 我的行命令在 python 里读到 **0**，而在 bash 里读到 **19**。差值不是世界的，是我的解码。
- `cmd | tail; echo $?` 第四次把 `tail` 的 0 当成被检程序的 rc。
  这次我改成"先重定向到文件、再取 `$?`"，并且把这条写进脚本注释。

## 提交前必须做的那一步（差点省掉）

基线是在**带着别人未提交改动**的工作树里生成的（`app/api/{analysis,audit,document,sync_tasks,workpapers}.py`
还是 ` M`）。如果那批改动里加了新路由，我的基线就会把**HEAD 并不拥有的**面钉成契约。
所以用 `git archive HEAD` 抽了一份纯 HEAD 树、把工具拷进去再跑一遍：
**342 vs 342，差集两侧都为空，交集 0 条字段差异** ⇒ 基线对 HEAD 可复现，这才敢钉。
（第一次我试 `git worktree add`，命令失败被 `>/dev/null` 吞掉，留下一个空目录 ——
  工具跑的是 `scripts/prove_route_contract.py`，而 HEAD 里还没有这个文件，因为我还没提交它。）

## 更正二（同日 02:06）：那 12 个文件不是"裸 SQL"，是"路由层自己做数据访问"——我上一条更正仍然错在语义

`session.execute(select(...))` 是**合法 ORM 用法**，`CLAUDE.md:187` 禁的是裸 SQL。所以"12 个文件违反禁令"这句话
本身错了。真口径全部现测（tracked-only）：

| 问题 | 人口 | 命令 |
|---|---|---|
| `app/api` 里用 SQLAlchemy 的 `text("…")` 包 SQL 的**文件** | **0** | `git grep -lE "text\(\s*(f?\"|f?')" -- app/api` |
| 把 SQL **字符串**直接喂给 `execute(...)` 的**站点** | **4**（全在 `app/api/data_collection.py`，DBAPI `cursor.execute` 做 `SHOW TABLES`/`information_schema` 自省，其中 1 处带 `# nosec B608`，而 `CLAUDE.md:188` 正是为"少数例外须标注并说明"留的口子） | `git grep -oE "(cursor\|session)\.execute\(\s*(f?\"|f?')" -- app/api \| wc -l` |
| 在路由层**自己发查询**（ORM 也算）的**文件** | **12** | 同上行，命令未变、**行名变了** |

⇒ 台账行改名 `refactor-sql-in-api-files-ceiling` → **`refactor-routes-doing-own-dataaccess-ceiling`（钉 12）**，
并新增 **`refactor-raw-sql-sites-in-api`（钉 4）** 让那条真禁令也可被看着收敛。两行都在检查器里 PASS。

这件事对重构计划的影响是**方向性的**：批 2 不是"执法"，是**分层**——把 12 个文件里路由自己发的查询
下沉到 service/repository。而初稿与批准版里那句"规则在、违反在规模上、没有任何东西能红"是**我读错了自己的口径**，
真实情况是：禁令基本被遵守，缺的是"路由不该直接摸数据"这一条约束（`CLAUDE.md` 里也确实没有这条）。

同一个数字（12）换了三次含义：`19 裸 SQL 文件` →（更正一）`12 含 execute/text 的文件` →（更正二）`12 路由层自己发查询的文件`。
**每一次都是数对了、说错了**——这就是为什么计数之前必须先固定"数的单位是什么"，
以及为什么判据的**行名**比它的数字更需要被审。

---

## 2026-10-30 更正三（这一行不该停在"钉 12"）

上面那句"**12**"是**批 2 开工前**的人口，现在它因为真实工作降到了 **7**。
台账行 `refactor-routes-doing-own-dataaccess-ceiling` 现读 7（工作树与 `HEAD` 两种形式都是 7，
命令原样重跑：`git grep -l -E "session\.execute\(|[^_[:alnum:]]text\(" -- app/api | wc -l`）。

每一刀都单独提交、单独重钉，且**都先有特征化测试再动代码**：

| 刀 | 落点 | 提交 | 上限 |
|---|---|---|---|
| 1 | `app/api/settings.py` → `app/services/user_settings_store.py` | `977dccf` | 12 → 11 |
| 2 | `app/api/aggregate.py` → `app/services/aggregate_feed.py` | `fe1c868` | 11 → 10 |
| 3 | `app/api/survey.py` → `app/services/nps_stats.py` | `36072bd` | 10 → 9 |
| 4 | `app/api/system.py` → `app/services/system_settings_store.py` | `7b94c29` | 9 → 8 |
| 5 | `app/api/dashboard.py` → `app/services/dashboard_feed.py` | 本笔（这段更正与第五刀同一次提交，SHA 见 `git log` 首行） | 8 → 7 |

剩 7 个：`audit.py`、`auth.py`、`bid_review.py`、`findings.py`、`knowledge.py`、`report_v2.py`、`workpapers.py`。
其中 `audit.py` 与 `workpapers.py` **被并发会话持有**（现量 `git status --porcelain` 是 ` M`），本批不碰。

两件从这一串里学到的、值得写进约定的事：

1. **一条查询一个函数**。第一版 `dashboard_feed` 想把六条计数打包成一次调用，
   马上发现症状会被合并：`/summary` 那七个板块各自包在 `except Exception` 里（登记项 N106），
   "只有知识库那一节归零"是能被观测到的故障形状；合并之后读不动 `evidences` 会连带把
   `projects` 一起拖成 0，那条钉住降级的用例也没法再表达。**分层不该改变可观测的失败粒度。**
2. **注入点会跟着代码往下走，但断言不许跟着改**。`tests/test_dashboard_faces.py` 里那条
   降级用例原来打 `app.api.dashboard.KnowledgeItem`，下沉之后要改打
   `app.services.dashboard_feed.KnowledgeItem` —— 换的是"从哪里把故障注进去"，
   断言一个字没动。这属于分层提交的正常账，必须在提交信息里说清，
   否则下一个人看到的是"测试改了"，分不清是断言让路还是注入点搬家。
