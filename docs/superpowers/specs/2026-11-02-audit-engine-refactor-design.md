# 审计平台重构设计：技能层升格为 auditengine

日期：2026-11-02　状态：M6 已完成（2026-11-09；D3 串行干净检出 2629 绿，见 §7.6）
范围：`D:\工作\audit`（FastAPI + React 审计平台）与 `C:\Users\admin\.qoder-cn\skills\audit-*`（Qoder 技能层）
取代：`docs/superpowers/specs/2026-05-15-audit-system-comprehensive-analysis-design.md`（四层 DDD 路线）的**架构章节**；该文的核查方法不作废，但"以平台为主体重构"这条主轴由本文推翻。
断言账本：`.superpowers/claims/refactor.tsv`（本文每个数字都由其中一行命令产出；未经该账本复跑的数字不得进入实施brief）

## 1. 为什么要重构：不是"代码脏"，是两套真相互不相认

这台机器上并存三套审计系统，彼此零调用：

| 层 | 体量（账本行） | 真相载体 | 谁调用它 |
|---|---|---|---|
| Web 平台 `app/` | 339 端点（`endpoints-total-HEAD`）/ 44 个 api 文件 | `data/audit.db` 18 张表 | 前端与自家测试；**审计-events/skills/ledger-penetration 三域前端零调用**（正对照 auth=15 文件命中） |
| 平台内 `app/skills/` | 6,781 行（15 文件） | 无自有状态 | **仅 7 个包外文件引用**（`app-skills-importers-outside-pkg`；19 是含包内自引用的总数） |
| Qoder 技能 `audit-*` | 脚本 5,366 行 + 测试 5,765 行（`standards-scripts-loc`/`standards-tests-def-count` 348 个 def，实跑 374 passed） | `D:\审计业务` 下 5 张 CSV 台账 + 目录树 + docx | 用户与 AI 基座的日常办案路径 |

决定性证据是**平台没有承载办案流程**：`audit_events=0`、`audit_findings=0`、`bid_review_artifacts=0`、`audit_seq_counter=('audit_events',0)`——Phase 1 建的防篡改哈希链**一次都没发过号**（`dev-db-rows-…`）。库里 18 张表**没有一张表示"审计事项"**；问题台账 38 列（`ledger-header-widths-…` 实测 `18 8 38 16 17 8 5`）里的 本质发现/制度建议/流转状态/复核留痕/依据全文状态/销号/三标注/立卷/卷内/证据序号，在 `app/`+`alembic/` 全量 grep 均 0 命中。主键还是 UUID vs `2026-001`+`SX-###` 两套口径。

所以"技能化还是程序化"是假问题。真问题是**谁保证规则被执行**，而这件事在技能层已经被验证、在平台层被平台自己的文档否认（`docs/KNOWN_GAPS.md` N12 的 `alembic … || echo "Migration skipped"`；N85 那个结构上必定为空的索引 → 恒 `Hygiene OK` / rc 0）。

## 2. 目标与非目标

目标：办案全流程由**一个受版本控制的引擎**执行并强制校验；唯一真相是业务根上的 SQLite 单文件库；技能层退到只做判断与措辞。

阶段口径要说清，否则"六阶段"与"8 个 STAGES"看着自相矛盾：`audit_lib.STAGES` 有 **8** 个成员（计划/准备/实施/报告/处理/整改/归档/结项，账本 `ledger-header-widths-…` 末位），而 `check_project.py` 实际只有 **6** 条阶段分支（`准备/实施/报告/处理/整改/归档`，`grep -o 'stage == "..."'` 实测），`计划` 与 `结项` 没有门禁分支、请求它们会命中 `STAGE_NO_GATE`。

这里有一条本仓已有的治病先例值得引用与推广——`workflow-gates.md:180` 对 `STAGE_NO_GATE` 的说明原文是"**此前静默返回空表，退出码 0 会被读成'可以通过'，属假通过；现改为显式报错**"。本次重构新增的每一条门禁都按这个标准设计：宁可显式报错，不可返回"空但 rc=0"。

非目标（做了就是给没人用的 UI 后端续命，一律拒绝）：新增 FastAPI 端点 / pydantic schema / 前端 api client；修 dashboard、graph、knowledge、release、admin；PG 双方言兼容层与 `query_stats`/pg_trgm 那族物件；给 `app/skills/` 框架第二次机会；在 `.planning/STATE.md` 再写一次"生产就绪"。

## 3. 分界原则（本文唯一不可让步的东西）

- **可强制执行的** → 引擎代码：编号顺延、枚举值域、阶段门禁、时限计算、哈希链、模板骨架、docx staleness（手改保护）。
- **判断与措辞** → SKILL.md：该用哪个命令、结论怎么表述、证据够不够定性、什么不能编。
- **知识** → references 单一来源：法规全文、格式契约、审计类型插件、枚举值域定义点。

理由是本仓自己的历史：**散文禁令无人遵守，只有 checker 管用**。因此任何写进 SKILL.md 的"必须/不得"若没有对应可执行判据，视为未实现，不得在状态文档里计为完成。

## 3.1 一条 2026-11-03 的设计更正（推翻本文与计划里的 M2-②）

计划 M2-② 原写「SKILL.md + references 必须同时入仓，否则 `test_documented_commands` 依赖未受版本控制的目录」。
它的前提已被 M0-③ 消解：技能目录现在有自己的 git 仓（`~/.qoder-cn/skills` @ `7f0db94`），
"无人管"这个理由不再成立。而**照原话执行会造出两份都可编辑的 SKILL.md**（仓内一份、技能目录一份，
后者才是 Qoder 热扫描真正生效的那份）——那正是本文 §1 判定要消灭的病，不能由重构自己引入。

更正后的口径（决策 5 的字面意思保持不变）：

1. **SKILL.md 与 references 的唯一可编辑处仍是技能目录**，由那侧的 git 仓管历史与回退；仓内不建副本。
2. `auditengine/` 才是引擎代码的唯一处；M6 时 `scripts/`、`templates/` 从技能目录搬进包内并删除原件
   （技能仓那个提交本身就是回退点）。
3. 跨仓依赖必须**可见**而不是被复制掩盖：账本钉住技能仓的 HEAD 哈希，引擎侧的契约测试
   （`test_dual_path_equivalence.py`、`test_documented_commands.py`）都以那侧文件为输入；
   技能仓一旦前进，本仓账本行就 DRIFT，等于把"隔壁改了什么"变成这里的读数。
4. 由此 M2 的范围缩小：删去"入仓 SKILL.md"这一项，只留根口径统一、命令表改写、`CMD_RE` 扩展三件事。

代价与边界：本仓 CI 在没有技能目录的机器上跑不动这些测试。这已登记为
`docs/KNOWN_GAPS.md` N99，退场点是 M6（资源入包）——在那之前**引擎测试不入 CI 阻断位**，
只作为本地判据；这不是拖延，而是把一个真约束写在明处，避免造出一个在别的机器上恒绿的假门禁。

## 4. 架构

```
Qoder 会话（判断层）
  audit-*/SKILL.md + references      ← 只讲"用哪个命令、结论怎么表述"
        │ 单一口径 --root（AUDIT_ROOT 与 DEFAULT_ROOT 硬编码退场）
        ▼
auditengine/（现仓顶层包，受 git + pre-commit + CI 约束）   ← 执行层
  lib / bootstrap / ledger / gates / dictionary / basis / render / extract
  doc_contract / chain / dualrun / config / migrations
        │ 唯一写入口
        ▼
<业务根>\_系统\台账.db（SQLite 单文件，独立 alembic 链）
   ├─ 导出 5 张 CSV（只读产物，utf-8-sig，表头严格顺序）
   ├─ 渲染 28 份红头 docx（模板入包）
   └─ append-only audit_events 哈希链 + 门禁报告 md
```

引擎包**必须是顶层包**而不是 `app/` 的子包，两个实测理由：`pyproject.toml` 的 `coverage source_pkgs = ["app"]` + `fail_under = 80`（放里面会稀释覆盖率口径）；`.pre-commit-config.yaml` 的 ruff `files: ^(app|tests|scripts)/`（放里面会被一次淹没几百条 reformat，诱发 `--no-verify`）。

真相库**必须落在业务根**而不是仓内：`.gitignore:98` 有 `*.db`，放仓内会被静默不跟踪——一个"存在但不受版本控制"的库正是本次重构要消灭的病症。

## 5. 数据模型（14 表）

`project`(18 列)、`item`(9：project_code + 8 表头列)、`issue`(39)、`evidence`(17)、`workpaper`(DG：路径 + sha256，文件仍是真身、库为索引)、`report_doc`(BG)、`issue_review`(append-only 镜像 流转状态/复核留痕)、`dict_item`(13, PK `DS-####`)、`dict_category`(8)、`dict_aux`(6)、`dict_data_category`(2)、`id_seq`(project_code + kind → next)、`project_seq`(year → next)、`audit_events`。

- **落地时的四处改判（2026-11-04，`0001_ledger.sql` 实测建出 14 张表，与本节原写法不一致的地方以这里为准并说明理由）**：
  1. 表数 13→**14**：多出 `project_seq(year, next)`。`id_seq` 的作用域是"某项目下的某类编号"，
     而**项目编号本身**要按年度发号（`2026-100`），它不能 REFERENCES project（自己就是被发的那个），
     所以发号器必须两张：`id_seq` 管 SX/WT/DG/ZJ/BG，`project_seq` 管年。**不是冗余，是作用域不同。**
  2. 列名就是中文表头名，不另起 `code` 这类英文别名：`project` 的 PK 是 `("项目编号")`、
     `item` 是 `(project_code, "事项编号")`。理由是单源——导出按 `lib.*_HEADER` 逐字写 CSV，
     库里再维护一套英文名等于给同一件事起两个名字，映射表本身就是会漂的那层。
     唯一的英文列是结构列 `project_code`/`kind`/`path`/`seq` 这类 CSV 里根本不出现的。
  3. `audit_events.seq` 用 `INTEGER PRIMARY KEY AUTOINCREMENT`，**不走 `id_seq`**（原文说"seq 由
     id_seq 同事务取号"）。理由：AUTOINCREMENT 的取号发生在 INSERT 语句内部，本库单写者 +
     `BEGIN IMMEDIATE` 已经把"取号→读 `prev_hash`(seq-1)→INSERT→回填 hash"整段序列化，
     再套一层业务发号器只是多一个可能不同步的计数器。真正的判据不是说法而是那条
     **双进程并发追加 100 事件后 `verify_chain` 无断链**的用例（M4 后续单元）。
  4. `schema_version` 实到三列 `(version INTEGER PRIMARY KEY, applied_at TEXT, script TEXT)`——
     比原文两列多一个 `script`，因为"库比包新"这类拒绝必须能报出是哪个脚本；
     表名从私有 `_VERSION_TABLE` 升为公开的 `db.VERSION_TABLE`，让 schema 判据能认领它
     （它是迁移器建的，不在任何 .sql 里，不写进期望集就等于承认"库里可以多出没人认领的表"）。

- 追溯链 FK：**实到 3 条外键关系**（`item.project_code→project("项目编号")`、
  `issue(project_code,来源事项)→item`、`evidence(project_code,问题编号)→issue`，各表另有一条
  指向 `project` 的 `project_code` 外键；`PRAGMA foreign_key_list` 实测 `issue`/`evidence` 各 3 行），
  一律 `ON DELETE RESTRICT`。**`底稿编号→workpaper`、`报告编号→report_doc` 两条原计划的外键
  落地时删掉了，依据是对真实业务根的只读实测**（2026-11-04，读三案的 CSV 副本，未写真根）：
  `2026-100` 的问题台账 1 行写着 `底稿编号=DG-001`、`报告编号=BG-001`，证据台账 2 行都引 `DG-001`，
  而该案 `**/DG-*`、`**/BG-*` 文件实测 **0 个**——即"先挂号、后成文"是现有数据的常态。
  加了这两条 FK，`import-csv` 会在真实数据上直接拒绝导入，把数据质量问题变成工具不可用。
  正确处置是 M5 让 `check` 把它报成一条 finding（挂空编号），而不是建一条建不起来的约束。
  反过来 `evidence.问题编号→issue` 是**可满足**的（三案实测悬空引用 0 条），所以保留为硬约束。
  **每条连接都要显式 `PRAGMA foreign_keys=ON`**（SQLite 默认关，这是下一个"结构上不可能变红"的坑）。
- `issue_review` 是**有意的第二份**（v1 同时在 `issue` 保留那两列，以保证 38 列导出保真）。必须登记进 `docs/KNOWN_GAPS.md` 一条新 N__ 并写明收口条件，否则就是在制造本次重构要消灭的那个病。
- **主键必须是复合的（2026-11-04 实测改判，原写法会让库在建数据时就崩）**：业务编号是
  **项目内作用域**的——`SX-001` 在 `2026-100`、`2026-101`、`2027-001` 三个项目里各自存在，
  `WT-001` / `DG-001` 同理（读三张事项清单与问题台账的第一列实测）。所以
  `item` / `issue` / `evidence` / `workpaper` / `report_doc` 的 PK 一律是
  `(项目编号, 事项编号)` 这类复合键，追溯链的 FK 也按 `(项目编号, 编号)` 二元组指，
  否则第二个项目登记第一条事项就撞主键。字典侧相反，`DS-####` **全局唯一**
  （实测 1270 行去重后仍 1270），故 `dict_item` 用单列 PK 是对的。
- 编号即主键，不建 UUID 主键；目录名不落库，由 `{code}_*` glob 派生（避免库与盘两套真相）。
  台账行因此需要一个 CSV 里不存在的结构列 `project_code`：它**不参与导出**
  （导出是按 `project_code` 过滤后只写表头那几列），所以不影响"逐字节相等"判据。
- 平台旧 18 张表**一律不继承**（`projects` 全是 `status='draft'` 的 E2E 号；`knowledge_items` 是 RAG 语料不是事项；法规真身在 `_系统/法规库/*.txt`）。`data/audit.db` 连 `-wal/-shm` 转只读档案，md5 由 `tests/conftest.py` 哨兵继续盯（基线 `dev-db-md5` = `e3bc3f69…`）。
- 哈希链：移植 `app/services/chain_audit.py` 的三条约定（naive-UTC 规范化、`prev_hash` 按 `seq-1` 定位、`hash` 先空后回填）到 `auditengine/chain.py`，`seq` 由 `id_seq` 同事务取号；表在新库重建。
- 库层选型（**2026-11-04 由用户改判，推翻本文与"已拍板六条"第 2 条里的 alembic 建表**）：用
  **stdlib `sqlite3` + 自带小迁移器**——`auditengine/migrations/` 下放有序 `NNNN_名.sql`，
  一张 `schema_version(版本 INTEGER PRIMARY KEY, 应用时间 TEXT)` 表记录已应用步骤，
  升级按序执行未应用过的脚本，全部跑在单个 `BEGIN IMMEDIATE` 事务里。
  改判依据是本轮实测：`ast` 统计引擎包 19 个顶层 import 里**第三方只有 3 个**
  （`docx` / `openpyxl` / `yaml`），其余全是标准库；引入 alembic 会把 `SQLAlchemy + alembic`
  拖进一个纯 CLI，依赖 3→5，并为"单文件、单写者、无 ORM"的库背上 autogenerate 那套机制。
  平台侧那 8 条 alembic 迁移（含 PG-only 物件：`env.py:81,94` advisory lock、
  `r171:63-64` pg_trgm/unaccent、`:82-83` gin、`:168-179` tsvector、`:183-198` query_stats、
  `audit_seq_allocation:149-157` 序列）**一律不被引擎引用、也不与引擎共用版本表**——两套库互不相干。
  失去 alembic `check` 那道漂移闸的补偿：自建一道 schema 漂移判据（比对
  `PRAGMA table_info` 与期望列集），并配一条"故意少建一列必须红"的变异用例；
  没有变异证据的漂移闸在本仓历史里等同恒绿（N85 那一族）。
  若将来需要 PG，再单独立项评估——不提前为它付依赖成本。
- SQLite 跨进程无锁的对策：`journal_mode=WAL` + `busy_timeout=5000` + 把"取号→读前驱→INSERT→回填 hash"整段包进 `BEGIN IMMEDIATE`；并配一条**双进程并发追加 100 事件后 `verify_chain` 无断链**的用例。

## 5.1 CSV ↔ 库这一层落地时的四条口径（2026-11-04，M4-② `auditengine/csvstore.py`）

- **导入是整体重载，不是增量同步。** 库里 `project` 非空而没给 `--replace` 就拒绝；
  给了 `--replace` 但 `workpaper/report_doc/issue_review` 非空也拒绝——那三张由盘上扫描与
  事后追记维护，删项目行会把它们变成指向空号的孤儿，而 SQLite 那时只报一句
  `FOREIGN KEY constraint failed`，看不出是谁在挡。
- **失败不留半棵树。** 实测机制要说准：真正兜住的是 sqlite3 隐式事务 + 从不提交 + `close()`；
  把 `except` 里的 `conn.rollback()` 删掉，判据仍绿（变异 A），而在项目行插入后插一句
  `conn.commit()` 则判据红（变异 A2）。所以那句 rollback 是**冗余但有意**的一层，
  这条绿不记在它头上。
- **链接列空串存 NULL**（`issue.来源事项`、`evidence.问题编号`）。存空串的话 SQLite 会去
  父表找 `(项目, '')`，真实台账一行都导不进去；存 NULL 则"还没挂上"与"挂到不存在的编号"
  分得开——后者仍被外键拒（变异 C 把它逼红过）。导出时 NULL → 空串，往返逐字节。
- **导出把盘上文件收敛到库的内容**：库里 0 行的版本文件写成"只剩表头"（与旧路
  `save_entries(path, [], header)` 同形），**不删**用户的文件。这条是判据跑出来的真缺陷——
  第一版只按 `SELECT DISTINCT src_file` 写文件，清空字典后导出什么都不写，盘上那份旧字典
  原封不动留着。

`row_no` 为什么值得一个列：真实三案的 CSV 实测**都按业务编号升序**，所以今天按编号排序也能
逐字节相等；但那是数据的巧合不是工具的承诺。变异实测同时给出了本判据的上限——把
`ORDER BY row_no` 换成 `ORDER BY 1` 判据红（抓到了），换成 `ORDER BY rowid` 判据**绿**
（整体重载后两者同序，本判据区分不了）。row_no 相对 rowid 的价值在 M5 之后才出现：
`INSERT OR REPLACE` 会移动 rowid，不会移动我们自己维护的 row_no。

## 5.2 审计链的引擎版（2026-11-04，`auditengine/chain.py`；spec §5 那条"共存"的落地）

移植的是 `app/services/chain_audit.py` 的三条约定而不是它的壳：naive-UTC 规范化、
`prev_hash` 指向 `seq-1` 那一行（不是"我写入时读到的最后一行"）、hash 先空后回填。
摘要体沿用同一份契约：**11 个字段、同一顺序、JSON 紧凑数组** —— 不用 `|`.join，
因为平台侧实测过 `username="a|b", resource="c"` 与 `username="a", resource="b|c"`
拼出同一个串，那是"不改摘要地搬内容"。`None` 与 `""` 也不同形（同一来源的教训）。

落地时新定的三条：

- **密钥来源换成 `AUDIT_CHAIN_SECRET`，空值一律拒。** 平台侧那把是从母密钥按用途
  `derive_purpose_key` 派生的（域分离：泄漏 JWT 签名密钥不该连带能重签审计链）。
  引擎侧**没有第二个密钥消费者**（无 JWT、无 Fernet），所以直接用环境变量本身，
  不假装还有一层派生；将来引擎若开始用别的秘密，这笔账要重新算。
- **时间戳形状钉在写侧**，不在校验时偷偷规范：只收 `YYYY-MM-DDTHH:MM:SS`；
  `datetime` 进来先折成 naive UTC 的固定形状（`strftime` 而不是 `isoformat()` ——
  后者在秒恰为 0 时会省掉 `:SS`，同一时刻就有了两种可存形状），字符串带偏移量则**拒**。
- **单行链不许被降级成"疑似换密钥"。** "每行摘要都不符而链接完好 ⇒ 更像换密钥"这条
  归因规则，在只有一行时与"这一行被改写"无法区分；此时更该说的是篡改。CLI 判据实测到
  我第一版把一次单行篡改报成了 `suspected_key_change`，于是加了 `行数 ≥ 2` 的前提。

并发那条承诺（§5 的"双进程并发追加 100 事件后 `verify_chain` 无断链"）现在是常驻用例，
并且它**先证明两段时间窗真的重叠**再去数链：不重叠的话判的只是顺序追加，而那是另一件事。
`seq` 用 `INTEGER PRIMARY KEY AUTOINCREMENT` + `BEGIN IMMEDIATE`（§5.1 第 3 条改判的落地）。
退出码 {0,1,2,3}：0 完好 / 1 断（点名 seq 与原因）/ 2 装置不可用（密钥空、库未迁移）/ 3 根缺失。

## 6. CLI 契约

`bootstrap.py --project --unit --type` → `engine project new`（建根骨架另立 `engine init`）；`check_project.py --project/--all/--stage/--index` → `engine check …`；`ledger.py add|update|query --kind … --id … --set K=V` → `engine ledger …`（**参数名一字不改**，把 SKILL.md 改写面压到最小）；`dictionary.py …` → `engine dict …`；`find_basis.py` → `engine basis`；`render_docx.py` → `engine render`；`read_docx.py` → `engine extract`；`check_skill_docs.py` → `engine doc-contract`。新增 `engine migrate / import-csv / export / dual-run / events verify`。

退出码沿用**每脚本实测集**，不新增码、不假装存在统一 0–5 契约。实测口径（账本 `rc5-return-sites-scripts`、`ledger-main-return-codes`）：rc=5 只出现在 `render_docx.py`；`ledger.py` 的 main 只发 `0 1 3 4`，**没有 rc=2**。新增码会让文档与代码再次分家，正是本仓的老病。

`migrate / import-csv / export` 三条已落地（2026-11-04，M4-②；子命令总数由 8 变 11，账本
`engine-subcommand-count` 钉住）。它们**没有旧脚本对应**，因此不受"沿用旧码"约束，取引擎
已有的同码同义：`0` 成功、`3` 业务根不存在、`4` 被拒绝（缺源文件 / 库里已有别的写者 /
表头不符 / 外键拒收），参数错误由 argparse 发 `2`（与旧脚本 `--badflag` 同码，不算新增）。
端到端实测七步：migrate 0、import-csv 0、再 import-csv 无 `--replace` 4、带 `--replace` 0、
export 0、migrate 指向不存在的根 3、`--bogus` 2；且成功路径 stdout 全 ASCII（GBK 控制台）。

`--root` 单点解析（`--root` > `AUDIT_ROOT` > 常量）。现状是**两套口径并存**：standards 侧用 `--root` + `DEFAULT_ROOT = r"D:\审计业务"`（`audit_lib.py:7` 硬编码），drawing 侧三个脚本读 `os.environ.get("AUDIT_ROOT")`。统一到 `config.resolve_root()`。

搬家触点里有两个是可执行代码而非注释：`render_docx.py` 的 `FORM_DOCS`/`PARAGRAPH_FORM_DOCS` 两组写死的表单族名单（缺骨架直接拒绝出文）必须留在渲染层契约里；`test_documented_commands.py:23` 的 `SKILLS = HERE.parent.parent` 用**自身位置反推技能根**，搬进仓内后这行必改——它是"技能自检器"能否继续守门的开关。

## 7. 迁移与退场

`先整体导入 → 逐能力旧路/新路双跑对齐 → 旧 CSV 只读退役`，**禁止双写**。

双跑装置（`auditengine/dualrun.py` + `tests/engine/test_dual_run.py`）四条设计约束：

1. **输入固定**：`helpers.make_root()` 造临时根；案例两档缺一不可——合成案（SX/WT/DG/ZJ 全链）与**真案脱敏副本**（`cp -r /d/审计业务/2026-100_* $T/`）。只给合成案的装置不算交付：`取证方式`(14 种写法)/`证据来源`(35 种且混文件路径) 这类开放词表在合成案里各只出现一次，会给出"字段全等"的假安心。
2. **diff 四层**：表头逐字同序（18/8/38/16 缺一即红）→ 行集与业务编号全外连接（`SX-00n` 顺延逐字相等）→ 38 列逐字段字符串相等（只归一 `None→""` 与日期；**金额不做数值归一**，`"2.3万"` vs `"23000"` 必须报差）→ 枚举值域（要求"旧路能写而新路拒绝的行数 == 0"，非 0 逐条进例外表）。字节层单独断言导出仍是 `utf-8-sig`。
3. **最强一条不是字段 diff 而是门禁等价**：同一棵树旧路 vs 新路，`check` 的 finding `(code, level)` 多重集相等**且 rc 相等**。字段对了而门禁结论变，一样红。
4. **装置必须自带能变红的证明**：`AUDIT_DUAL_CANARY` = `field:本质发现` / `seq` / `gate:<码>` 三次，各要求 rc=1 且点名到那一列/那一码；rc=0 则 `test_dual_run_canary_breaks` 红。另加**落点围栏**：autouse fixture 记录 `lib.log` 与 `gates._write_report` 的落点，断言全部在临时根内——"跑在真业务根上即红"。

## 7.1 装置落地实况（2026-11-04，M3；与原设计的四处差别，都以这里为准）

- **真案那一臂不进 CI。** 原设计写"真案脱敏副本 `cp -r /d/审计业务/2026-100_* $T/`"，
  但把某一案的 CSV 拷进仓库当夹具就等于把办案内容写进工具仓 —— 与本次重构自己定的
  "涉密材料不进库"（`0001_ledger.sql` 里底稿/报告正文也不进库，只存路径与 sha256）直接冲突。
  落地拆成两半：常驻判据 `tests/engine/test_dual_run.py` 用**按真案实测形状造的合成案**
  （跨项目重号 SX-001/WT-001/ZJ-001、空 `来源事项`、金额写成 `2.3万`、多版本事项字典），
  真案臂做成操作者脚本 `scripts/prove_dual_run_on_real_root.py`。取舍登记在
  `docs/KNOWN_GAPS.md` N104。实测读数以 ASCII 计数行打印（控制台是 GBK 代码页）。
- **`--case` 只缩小比较范围，不缩小拷贝。** 第一版连拷贝一起缩小，新臂 import 时因
  "台账里有 2026-101、盘上没这个目录"直接 ValueError —— 装置自己造了一个源根里不存在
  的状态，那条红既不是新路缺陷也不是源根问题，纯属仪器自伤。两臂必须都是源根的完整副本。
- **`canary gate:<码>` 是"比较器的自检"，不是端到端行为。** 它把某条码只从**新臂**的结论
  里删掉，要求第⑤层报不等并点名该码；装置同时打印注入条数，注入数为 0 就判红 ——
  否则"用一个不存在码也能算验证过"就混得过去。端到端那一半由另一条用例真做：往新臂的
  问题台账多塞一行，实测两侧结论确实不等（第一版我用"删一份 md 文书"造差异，结果两侧
  完全一样 —— 那个案子里没有任何门禁在数文书数量，我造的是个**空差异**）。
- **第④层的覆盖面按实测说。** `ENUMS` 17 个键里 16 个直接就是列名，第 17 个 `类别层级`
  管的是 `dict_category.层级`，装置里显式挂了这个别名。**`风险等级` 不在 ENUMS 里**
  （它是自由文本），第一版选它当越界值，判定当然不响 —— 选错列比写错断言更难发现。

真案臂的一次完整读数（2026-11-04，本机业务根挂载中）：`verdict rc=0`，六层
（layer1..layer5 + bom）全 0 项，`source_write=0`，`compared=14`（= 项目台账 1 +
3 案 × 3 张台账 9 + 三份单文件字典 3 + 一份事项字典版本文件 1），`cases=3`。
报告正文写在仓外，因为里面含案目录名。

顺带纠正一条我自己犯过的错：技能测试"无副作用"只对**临时根**成立。`check_project._write_report()` 会写 `<root>/_系统/日志/门禁_*.md`、`audit_lib.log()` 追加 `变更日志.md`；1343→1343 之所以成立是因为测试用 `make_root()`。任何"在真根上跑一次看看"都会写盘。

> **2026-11-08 M6-B2：本文件已删。** 退役闸先量到 `1 failed, 12 passed, 11 skipped`，随后按计划删除；等价证明由 `engine dual-run` 接管，读数见 §7.6。

**M1 已经常驻一台前置装置**：`tests/engine/test_dual_path_equivalence.py`（M1 时 12 条用例，
实测 10.2s）。它比的是**命令面**——同一棵模板树复制两份，A 跑技能侧旧脚本、B 跑 `python -m auditengine <sub>`，比较 rc、归一化后的 stdout+stderr、以及树内产物清单（`.docx` 按原始字节比，其余只归一时钟与根路径）。它的存在是 **M2 敢于打破"逐字 diff"判据的前提**：M2 第一件事就是收敛 `--root`/`AUDIT_ROOT`/`DEFAULT_ROOT`，那之后 `diff <(tr -d CR <技能侧) <仓内副本>` 不再为空，唯一还能证明"搬过来的东西行为没变"的就是这台装置。

> **本行括号里的用例数是 M1 的读数，已经过期**（2026-11-06 复核实测 24 条：M3 加了
> `StampNormalizationTest` 一类，M5 又把 `_compare` 的 `db_backed` 那一支改成"先断言库文件
> 确实只在新臂里、再滤除"，今天有 2 个 `db_backed=True` 的调用点）。读数留在原文里是因为它记的是当时那次实测；引用本文件时用
> `grep -c '^    def test_' tests/engine/test_dual_path_equivalence.py` 重取，别抄这里。
>
> 同一次复核还核了两条：① 下面"三条一致失败臂"那段（`check` / `dict lookup·plan` / `basis`）
> 的 rc 状态**本批没有量成** —— 第一版我手写 argv，把 dict 两条臂的 `--root` 放错了位置
> （`--root` 是顶层选项，必须写在子命令**之前**），量出来的 rc=2 测的是我的调用习惯而不是
> 引擎。要拿权威读数就别自己拼命令行：把装置模块的 `_run` 包一层记录 rc，再按名字跑
> `DualPathEquivalenceTest` 的那几条用例本体（`test_check_all` / `test_check_project_stage` /
> `test_dict_lookup` / `test_dict_plan` / `test_basis`），让装置自己决定怎么调用 —— M6 开工时
> 照这个口径重测一次再更新下面那段。
> ② `docs/KNOWN_GAPS.md` N105 引用的判据名 `test_mixed_writer_does_not_answer_from_a_stale_db`
> **核过是真的**（`tests/engine/test_cutover_ledger.py` 里它与 `test_value_only_edit_…`
> 两条并存，前者管 add/删行、后者管原地改值），不是又一条悬空引用。

两条方向的牙都验过：反判据臂（A 侧 `--all` / B 侧 `--project`，必须报出差异，否则前面所有 EQUIVALENT 作废）；退役闸（把旧路径指向不存在处 ⇒ 恰好 `1 failed + 11 skipped`，rc=1，逼 M6 时删本文件而不是留一片 skip）。实测等价 10 条中，成功路径覆盖 `ledger query/add`、`project`、`render`、`extract`（rc=0/0）；`check`(2/2)、`dict lookup/plan`(2/2)、`basis`(4/4) 目前是**一致失败臂**，只证明两路同样失败——`完成状态` 必须取 `未开展`，写 `未开始` 会被值域拒成 rc=4 从而假等价。把这三条补成有数据的成功臂，是 M3 的验收项之一。

## 7.2 M5-①：`ledger` 的写路径已切库，开关的**半径**是这一刀真正的内容

切了什么：`store.SWITCHED = {item, issue, evidence}`（`project` 与 `dict` 仍在 CSV，
`update_project` 同时改 `00_项目信息.md`，那一半要单独一刀）。语义按决策 6：
**切过的能力以库为唯一真相，CSV 是 `export` 渲染出来的产物**；没有双写。

> 2026-11-08 M6-D2 更正：`project` 已进 `SWITCHED`（7 张）；卡片按人工文书处理，见 §7.6⑤。

三条不在原计划里、是落地时撞出来的：

1. **开关做成上下文，不做成模块常量。** 日常写路径只有 CLI 一条。如果把开关写成
   `store.SWITCHED` 直接生效，那么几百条**直接调 `ledger.add_item()`** 的用例、bootstrap、
   门禁会一起开始"建库 + 整体装载 + 重渲染"，日志里多出装载行、临时根里多出库文件，
   一片与切库无关的断言被牵连。所以只有 `ledger.main()` 进去时 `with store.enabled(...)`，
   外面一律 CSV。判据 `test_library_call_outside_cli_is_not_switched` 钉的就是这个圈。
2. **循环导入被模块级属性访问引爆。** 第一版在 `store.py` 里写
   `StoreError = csvstore.StoreError` 想复用同一个异常类；`ledger → store → csvstore → ledger`
   成环，那行读到的是半成品模块，整包 `AttributeError: partially initialized module`，
   实测把 11 条设备臂全打成 rc=1（红得很间接）。改成本层自己的 `StoreError` + 在边界处
   转抛，退出码仍然两侧同为 4。新增常驻判据 `PackageImportTest`：**八个模块每一个都要能
   作为第一个被 import**，再倒序整包 import 一遍——这条性质以前没人守。
3. **老表头案卷差一点被切库弄成查不了。** 旧路的 `ledger query` 会顺手
   `bootstrap.migrate_ledger_headers`，我的新路直接走库 ⇒ `import_csv` 撞 `HeaderError` ⇒ rc 从
   0 变 4。真实数据里 `2026-101` 就有过加列（`字典条目`）的先例，这不是假想敌。现在装载前先补表头。

比较器因此需要一处**有边界的**放宽：切过库的臂会多写四类日志（`import-csv …`、
`export 文件数=…`、`cutover 首次装载…`、`bootstrap 迁移表头：…`）。放宽按四类文案的
**行首锚点**做，不按子串（`dictionary.py import …` 里也有 "import"，按子串会把真实行为差异
一起洗掉），并且配套三条自证：`test_the_filter_drops_only_engine_lines`（旧路行为行一行都不许滤）、
`test_the_log_filter_replaces_the_root_before_hashing`（滤除必须照快照那侧的口径先换根路径，
少了这一步就永远不等——我第一版就是这么假红了两条臂）、
`_compare(db_backed=True)` 必须**先**断言新臂里库文件确实存在、旧臂里确实不存在，
再滤掉它们——否则"滤除"会把"什么都没写"洗成等价。
`bootstrap 迁移表头` 这一类之所以可以滤，是因为旧路的 `add` 用当前表头 `write_csv`
**同样**补了表头、只是不说；产物的表头一致性由快照逐字节判，不受这条影响。

4. **过渡期有两种写者，所以"库是真相"这句话必须带条件。** SKILL.md 还没翻（N100），日常写
   路径仍是技能侧脚本 ⇒ 只动 CSV 不动库。引擎读之前做**行数比对**（`store._is_stale`）：
   盘上行数与库里不一致就从 CSV 整体重载，并记一条 `cutover 首次装载：盘上 CSV 比库新，
   已重新装载`。判据 `test_mixed_writer_does_not_answer_from_a_stale_db` 实测：旧路 add 之后
   引擎 query 从 `rows=1` 变 `rows=2`，其后引擎再 add 也不会丢掉旧路那条。
   **残差**：`update` 改值不改行数，比对看不见 ⇒ 这条也钉成判据
   （`test_value_only_edit_by_another_writer_is_not_picked_up`：盘上写着"被手改过的假真相"，
   引擎仍答库里的值，同时不切的对照组答的是盘上值）。登记 **N105**，收口条件 = M6 翻掉
   调用目标；更早收口就要把比对升级为内容指纹（需 `0002_*.sql` 一张装载状态表）。
   这一条的口径本身改过一次：第一版写成"CSV 被改坏也不影响读"，加了重载之后那句话就不成立了
   —— 两个说法不能同时为真，于是拆成上面两条各判一种，而不是留一条含混的"库是真相"。
   **⚠️ 本条已被 §7.4 整段取代**：行数比对不只"看不见原地改值"，它在写侧还会**盖掉**别人的
   编辑。上面那句"残差"把后果说小了，那条判据的名字也已经反转；保留原文是为了让"当时以为
   只是答错、量出来是丢数据"这件事本身可查。

`id_seq` 这一刀故意没用：编号仍按旧路的 `lib.next_id` 从已有行算最大值。现在就改用发号器
会让两路对同一个案子发出不同的号——而那正是双跑要报的差。播种照做，它是 M6 之后
"不再渲染 CSV"时的基线。

## 7.3 M5-②：字典只切**写**，读侧那条"会记账不抛"的契约不许换掉

`store.SWITCHED` 加上 `dict_item / dict_category / dict_aux`，`dictionary.main` 只对
**写**子命令（`add/import/aux`）开上下文，`lookup/plan/coverage/synonyms` 是读，
读命令不许建库（`test_read_subcommands_do_not_create_a_database`）。

不对称是这一刀的核心判断，不是省事：

- 写切库：`save_entries` / `ensure_category` / `cmd_aux` 落库，再由 `export` 渲染回版本文件。
- 读不动：`lib.load_item_dict` 的契约是"把坏条目号、跨文件重号**收集成 problems** 交给门禁"，
  它不抛。库里 `条目号` 是主键，同一件事在 INSERT 那一刻就抛。把会记账的读法换成会抛的读法，
  等于换掉门禁的眼睛 —— 字典坏掉时本来应该说"先去修字典"，换完用户看到的是 traceback。
  这条被 `test_broken_dictionary_still_reports_problems_instead_of_crashing` 钉住。

一处**两路不等价**是实测出来的，不是推论（登记 N106）：旧路 `cmd_add` 是
"读全量合并 → 整份写进目标版本文件"，两份版本文件时它会把另一份里的 `DS-8001` 也塞进目标，
于是盘上两份出现同批条目号 —— 也就是旧路在这里**默默产出一个坏字典**
（`dict import` 那侧早就防着这件事：`不能新建第二个字典文件`）。新路拒绝（rc=4，
`UNIQUE constraint failed: dict_item.条目号`）。判据
`test_two_version_files_diverge_and_both_sides_are_measured` 同时测三件事：新路确实拒、
拒完不动另一份文件、旧路确实产出 `重复` problems。谁更对不由本条判据说，
但差异必须可见 —— 双跑口径在这里要写明"单一版本文件"这个前提，不然它会被当成假绿。

另外两处踩坑记录（都补了判据）：`except` 元组里引用未导入的 `sqlite3` 会把**任何**异常
变成 `NameError`，真错被完全盖掉 —— 这类错 ruff 能查（F821），我漏掉它是因为
"改完一批再 lint"，而正确做法是**每次改动后立刻 lint**；`store.header_of` 的
`HEADER_BY_TABLE` 只登记了四张台账表，字典表进来后 `KeyError`，现在改成
带表名清单的 `StoreError`（不认识就报名单，不让人对着裸 KeyError 猜）。

实测：`tests/engine/test_cutover_dict.py` 10 条全过；同一笔 `dict add` 走库与不走库，
盘上 CSV **逐字节相同**；门禁 (code,level) 两路相同且非空（`assertTrue(switched)` 防的是
"两边都空所以相等"那种空相等）。

## 7.4 M5-③：切库层的承重缺陷 —— **export 会盖掉别人的编辑**，0002 用内容指纹收口

这一刀不在原计划里，是 M5-② 做完之后回头量出来的。§7.2 第 4 条把"行数比对看不见原地改值"
叫作"残差"，说得太轻：真正的后果不是答旧值，是**写侧把盘上刚改的值渲染没了**。

两条复现（同日探针原话，业务根之外的临时根）：

```
A 同表：新路 add → 旧路原地改 责任人（行数没变）→ 新路 add
        OLD EDIT SURVIVES: False      detail: [('甲事项',''), ('乙事项','')]
B 跨表：改的是 事项清单.csv，动手的是一次 `dict add`
        CROSS_TABLE_EDIT_SURVIVES: False
```

B 那条是这一节存在的理由：`export_csv` 是**整批**渲染，所以危险面不是"我切的这张表"，
而是"export 摸得到的每一份文件"。任何一句"这张表还没切、不关它的事"都挡不住覆盖。

机制（`0002_load_state.sql` + `csvstore` 的同步状态一节）：

- `load_state(scope, file, fingerprint, synced_at)`，一行 = 一份 CSV 在"库与盘一致"那一刻
  的 sha256。`scope` 是逻辑键（`project` / `item:2026-001` / `dict_item:事项字典_本局口径.csv`
  / `dict_aux`…），主键是它而不是路径 —— 用路径当键，同一份文件被两条路各算一次就成了两行。
- `sync_scopes(root, codes)` 是 **import 与 export 共用的唯一枚举**。分开写两份的话，
  "export 认为自己还写了某份文件而记账侧不知道"就是永远查不出漂移的那道缝。
- `drift_scopes` 两个方向都比：记了而摘要变了（原地改值/删行/被删）、枚举到而根本没记
  （新增案卷、新增版本文件、账被人为删过）。
- `store.open_conn` 在把库交给任何读写**之前**先对账，不一致就整体重载（并照旧记
  `cutover 首次装载：…已重新装载`，形状与首次那条同构 —— 双跑装置按前缀滤库层噪声，
  换文案就等于给 M3 那套臂制造假红，所以 `test_dual_path_equivalence` 的 drop 名单
  同步加了这一行，判据侧也有一条 `LogShapeTest` 钉形状）。
- 顺序的讲究判据看不见：对账在**写之前**、记账在**渲染之后**。把对账挪到渲染之后，
  `record_sync` 会把刚被覆盖过的盘上内容当成"同步结果"记下来，覆盖就此被合法化，
  而"编辑存活"那条正判据**仍然全绿**（它判的是第二次写）。这件事只能靠注释与代码顺序守，
  所以写在这里，也写在 `upsert_row` 的文档字符串里。

判据 `tests/engine/test_load_state_sync.py` 11 条（M5-③b 之后同一文件里再加 3 条，共 14），
其中两条是"证明仪器本身"的：

1. `test_a_blind_drift_check_loses_the_edit` —— 运行时把 `drift_scopes` 换成永远返回空，
   断言数据**必须**丢。不丢就说明 A/B 两条正判据判的不是对账。
2. `test_a_partial_export_does_not_relabel_unwritten_files_as_synced` —— 局部渲染
   （`engine export-csv --project`）只该重记它写过的那几格。变异验证：注入"忽略 codes、
   永远整本重写"的 `record_sync`，本条红在 `'item:2026-002' not found in []`。

三条只有回头量才看得见的东西：

- `_is_stale` 当年"只比被读那张表的行数"，而 `export` 从来是整批重写 —— **检查范围小于
  覆盖范围**，这就是 B 类跨表覆盖的根因。现在两边是同一个函数算出来的同一份枚举，
  范围不可能再不一致。
- `test_value_only_edit_by_another_writer_is_not_picked_up` 这条判据把"看不见原地改值"
  当成**已知残差**钉住了，写得很好，但结论的方向错了：它没测写侧，而写侧的后果是丢数据
  不是答旧值。判据的名字随保证加强反转成 `..._is_picked_up`，反转的代价是 0002 而不是改测试。
- 加 0002 让三处写死的期望值变红（`migrate` 的 `head=1`、`applied_versions==[1]`、
  路径 spy 的调用次数 `[code, code]`）。前两处改成从迁移包算（`max(n for n,_ in
  db.read_scripts(...))`），第三处实测是 2→4：**记账那份枚举确实也走 `ledger._item_path`**，
  这正是"import/export/记账共用一份枚举"的可观察证据，所以它不该被当成噪声修回去。
  spy 那条只把"等于两次"放宽成"没有别的案号 + 不少于三个调用点"，
  强度靠上一句那两条断言合起来保，不是靠放宽。

代价实测（真业务根**只读**，未写 `D:/审计业务`）：同步范围 14 份文件、合计 532,204 字节、
3 个案号；枚举 7.7 ms；逐文件摘要热缓存 3.0–5.6 ms，冷缓存首趟 377.3 ms；
一次 `ledger add` 开库 6 次 ⇒ 热缓存下一条写命令多花约 20–40 ms。没有收窄成"只对本次动的
案号对账"：收窄意味着同时要把 export 与记账一起收窄，`--project` 那两条路今天还没接完，
接完再收（先收会重新打开"一个记窄一个记宽"那道缝）。

残余登记 **N107**：对账与渲染之间没有文件锁，两个写者同一时刻仍会互相看不见（窗口毫秒级，
需要真的并发）。纪律仍然是"同一案子同一时刻只准用一种入口"，M6 之前不许撤。

## 7.5 M5-③b：`gates` 决定**不**切库 —— 代价量出来了，并因此修掉一处窄捕异常

这一节是"M5 还剩哪几刀"的答案：三处判"不切"、一处推迟，都要有读数，不能只写"没必要"。

**为什么 M5-③ 之后剩下的刀收益变小了**：未切库的写者（技能侧旧脚本、`bootstrap`）写的 CSV
现在会被 `open_conn` 的内容对账吸收 —— 实测在 `test_a_new_case_directory_counts_as_drift`：
新案目录 ⇒ 漂移 ⇒ 重载 ⇒ 库里 `project` 从 1 变 2。于是"切"与"不切"的差别只剩少几次重载；
而把**读**也切过去的代价，是把一条天天被技能与门禁调用的命令变成"会建库、会装载、会重渲染"
的命令 —— 那正是 M5-② 已经判过一次的那个半径问题（`test_read_subcommands_do_not_create_a_database`）。

**但"读 CSV"有一个必须量出来的后果**：CSV 是产物，只在写的时候刷新，所以存在一段时间库里
已经有一条而盘上还没有，而门禁读的就是盘上那份。探针读数（临时根，故意让字典那份渲染失败）：

```
MEASURE db: ['DS-0001','DS-0002','DS-0003']  disk: ['DS-0001','DS-0002']
MEASURE dict gate codes: ['DICT_CATEGORY_UNDECLARED', 'DICT_ENTRY_UNKNOWN']
DICT_ENTRY_UNKNOWN FIRES: True
```

`DICT_ENTRY_UNKNOWN` 的原文是"问题 WT-001 引用的字典条目 DS-0003 在任何版本里都不存在"。
它存在，在库里 —— 这条 ERROR 是工具自己的半套状态造出来的。既然不是"以后也许会"，就做三件事：

1. 让窗口**说得出口**：`_render_after_write` 在渲染失败时记一条
   `cutover 渲染未完成：库已写入而 CSV 产物未刷新，下一次成功的写会整批补齐（或立刻跑
   engine export-csv）；原因：…`，异常原样再抛（rc 仍是 4，"这次写没完成"不许含糊）。
   前缀 `RENDER_PENDING_LINE` 与 LOAD_LINE 同样是导出的字面量：双跑滤除名单与文案对质同笔
   加上（`ENGINE_LOG_PREFIXES` 四类变五类，drop 名单 5→6），漂了当场红。
2. 三条常驻判据（`RenderPendingWindowTest`）：窗口可达且日志给出补救动作；窗口内门禁确实
   按旧产物报；任意一次成功的切库写（哪怕动的是另一张表）把窗口关上。
   第 2 条**钉的是代价不是愿望** —— M6 门禁改读库之后它必须反转，注释里写明了这句。
3. 顺带抓到一处只有新判据能抓到的实现错误：第一版只 `except csvstore.StoreError`，而真实故障
   长成 `OSError`（CSV 被 Excel 锁住、盘满）或 `HeaderError`，从 `export_csv` 直接冒出来时
   不经过任何转抛 ⇒ rc=4 报了、日志一句没有。先红的正是我自己那条"日志必须有"的断言。

**M5 的收口判定**：`item/issue/evidence/dict_item/dict_category/dict_aux` 六张表的写已切库；
`gates` 读不切（本节），`render/extract` 不切（它们产的本来就是 docx/xlsx 文书，不是真相，
没有可切的写路径）；`project` 侧推迟并另立 **N108**（`00_项目信息.md` 与 `项目台账.csv`
同时是产物，先定 md 的口径再切，归 M6 与资源入包一并做）。两种半套状态集中在 **N107**。

（本节落地时发现并修掉一处我自己造成的文档事故：插入 §7.4 时把 `## 8. 删除与收缩` 这一行
标题吃掉了，`e32e007` 带病提交 —— 事后 grep `^## 8` 命中 0 才发现。**改文档也要跑一遍
"章节还在不在"的对质**，尤其是那种"替换一段标题"的编辑。）

## 7.6 M6 实况（2026-11-08）：资源入包、命令面翻转、退役、真案夹具、project 切库

**① 资源入包（N99 结案）**：`auditengine/resources/` 现有 28 份 `.docx`、`references/类别编码.md` 与 `MANIFEST.md`（29 条清单行）。包内绝对路径豁免实测 **2 项**：`doc_contract.SKILLS_DIR`（判断层文档按设计在仓外）与 `lib.DEFAULT_ROOT`（业务盘默认根）；`ABS_PATH_EXEMPT` 集合判据同时判"多一项/少一项"。计划 Task 10 写的"1 项"是过时读数，以判据实测为准。

**② 文档命令面翻转（B1）**：技能仓 31 处旧形态（`python scripts/...`）归零，全部改为 `python -m auditengine <sub>`；`doc-engine-form-commands=31`，其中 `documented-cmds-runnable=16`（其余依赖真实业务盘或环境，判据只钉命令形态与可解析性）。技能仓回退点 `a2e1afa`（B1）、`bd4f8de`（B2 封存说明）。

**③ 双路装置退役（B2）**：`tests/engine/test_dual_path_equivalence.py` 24 条。先把技能脚本目录临时改名，退役闸实测 `1 failed, 12 passed, 11 skipped`；随后删文件，等价证明由 M3 的 `engine dual-run` 接管。删后引擎套件 550 passed，加 D1/D2 后 560 passed，加 A3 后 562 passed。

**④ 真案脱敏副本（N104 / §11.2）**：`tests/engine/fixtures/case_desensitized/` 19 文件 / 3 案 / 34 行，由 `scripts/make_desensitized_fixture.py` 确定性生成；真名（景德镇、雨污分流、PPP）零命中，跨项目重号/空链接/金额文本三形状齐备；`engine dual-run --root <fixture>` rc=0、layer1..5=0、bom=0、source_write=0；`test_desensitized_fixture.py` 5 条常驻判据，`--check` 清单与 `--rebuild-check` 重建均幂等。

**⑤ project 切库与卡片回归人工文书（N108）**：用户裁定 `00_项目信息.md` 是人工文书；`ledger.update_project` 不再写卡片，`gates.run_all` 的 stage 只取项目台账，卡片与台账不一致新增 `PROJECT_CARD_STAGE_STALE`（WARN，缺卡不报）。`store.SWITCHED` 由 6 张变 7 张（加 `project`），`update_project` 走 `store.upsert_row` 并渲染 CSV；`test_cutover_project.py` 6 条 + `test_project_card_is_human.py` 4 条。真根 `prove_dual_run_on_real_root.py` 读数：`verdict rc=0`、layer1..5=0、`bom=0`、`source_write=0`、`compared=14`、`cases=3`、`injected=0`。

**⑥ CI 阻断位（A3）**：2026-11-09 接入。`STEPS["engine-suite"]` + YAML `engine-suite` job，命令 `python -B -m pytest tests/engine -m "not slow" -q`；`scripts/ci_local.py --job engine-suite` 实测 `PASS=1 / FAIL=0`、`562 passed in 274.29s`；`tests/engine/test_ci_wiring.py` 2 条与 `tests/test_ci_local_contract.py` 21 条全过；`expected_selected` 2627→2629。并发会话已有的类型债务阈值 615 与 CI 管理员密码改动原样保留。

**⑦ 干净检出全量（D3）**：串行 `prove_fresh_checkout_tests.py` 实测 `collected 2629 = 2612 passed + 9 skipped + 8 deselected`，`pytest rc=0`；0 条名单外红，跳过 9 条逐点与名单一致且 ≤ 上限 9，副作用 2 项全在名单内，造库陷阱已武装且全程未触发。原始回执 `.superpowers/refactor/gate_run_867666b.txt`。这趟测的是 `867666b`，工作树里并发会话的 24 个未提交 `app/tests/scripts` 文件不在范围内。

## 8. 删除与收缩（允许删，但每批要能复测）


零调用域 `audit-events`/`skills`/`ledger-penetration` → "有 client 无 UI 消费者"的 13 域 → `app/skills/` 6,781 行 → 零引用 core 模块 → 仓根 36 个 0 字节碎片。每批"复测命令 → 删 → 仍绿判据"，一条删除批**独占一次提交**（本仓钩子会把未 stage 文件暂回 HEAD）。

不可删与假读数清单：`_route_modules` 里前端仍在调的域经 `importlib` 字符串挂载（`app/api/v1/router.py:89`），静态 import 图看不见；`@router.websocket` 2 条不在 339 口径内；`router.py:73` 那句"Stub 返 501，前端有调用"的注释**不可信也不可据此保留**；`pyproject.toml` mypy overrides 里的模块名是**假引用**，删模块不同批删它就 `mypy app/` 报 unknown module 变红；`app/infrastructure/audit_models.py:AuditEvent` 与 `chain_audit.py` 是先移植后删的资产。

## 9. M0 已完成的事实（本会话产出）

- `.superpowers/claims/refactor.tsv` 34 行钉基线，复跑 `PASS=34 DRIFT=0 ERROR=0 EMPTY=0 ORPHAN=0 MALFORMED=0 STALE=0`，rc=0。
- 技能层第一个提交 `7f0db94`（147 文件，工作树干净）。**未改动一个字符**是量出来的：提交前后 `cat audit-standards/scripts/*.py | md5sum` 同为 `037f7d103fbd0cd92ad64de0ece5212a`。因本机 `core.autocrlf=true` 而技能脚本全为 LF，快照仓加了 `.gitattributes` 声明 `* -text` 阻断行尾规范化。
- 本文档。

M0/M1 复核期间推翻了 5 条我自己的读数、1 条子代理转述，并记下 1 次自己的仪器事故（编号即下表，§1 表与 §10 验收里引用的数字以本节为准）：

1. **MSYS 假零**（最贵的一条）：本机 Git Bash 会把**以 `/` 开头的参数**当绝对路径改写，于是 `git grep '/auth/login'` 恒 0。加 `MSYS_NO_PATHCONV=1` 后 auth 立刻命中 15 个文件。凡模式以 `/` 开头的测量必须带这个变量，且每批零读数必须配一个能命中的正对照，否则 0 不是证据。
2. 我此前"前端从不写 `/api/v1/`"是同源假零：HEAD 上实有 8 个文件含 `/api/v1/`（`frontend/src/api/findings.ts`、`report.ts`、`dashboard-v2.ts`、`components/NPSSurvey.tsx`、`modules/dashboard/pages/Dashboard.tsx`、`types/index.ts`、`e2e/tests/audit-journey.spec.ts`、`Dashboard.test.tsx`）。可达面测量必须同时覆盖 `'/x'` 与 `'/api/v1/x'` 两种写法。

   **读数单位必须写进句子，否则不可复现**：§1 表里那句"正对照命中"有两个不同单位的读数——宽前缀 `/auth` 匹配 **15 个文件**，而账本钉的正对照行 `positive-control-auth-login-files` 用 `-F "auth/login"` 得 **1 个文件**。两者都对，混用就会造出"数字对不上"的假漂移。
3. `app/skills/` 的引用者数目：19 是含包内自引用的总数，包外为 **7**（已把单位钉进账本 label）。
4. 子代理转述的"退出码 0–5 统一契约"不成立：`ledger.py` 无 rc=2，rc=5 只在 `render_docx.py`。
5. 17 个脚本不能一次全搬：`.venv` 缺 `ezdxf`/`matplotlib`/`rapidocr_onnxruntime`（`cad-deps-presence-in-repo-venv` = `MISS`），drawing 侧 8 个且零测试，后置。
6. **M0 过程中自己踩的 `&&` 短路**（仪器事故，不是产品缺陷，但会造出"我以为验过"的假象）：把"三个域复测 + 正对照"串成一条 `&&` 链后，循环最后一条 rc=1 正是预期的"无匹配"，于是**正对照整条没跑**，而我打印的 `rc=$?` 读的是短路的状。对策（后续所有 brief 照此写）：测量命令一律无条件执行，命中数用 `$(… | wc -l)` 单独取、被测命令自身的 rc 用再一次独立调用取，**不要用 `&&` 把前置条件串进主命令**。
7. **"技能脚本全是 LF" 是我量错的，M1 复核推翻**（2026-11-03）：`audit-standards/scripts` 那 9 个文件**全部 100% CRLF**（实测 `audit_lib 432/432`、`ledger 284/284`、`check_project 1063/1063`、`bootstrap 272/272` 逐文件 `grep -c $'\r'` 对 `wc -l`）。造成假零的是我自己那条 **`grep -rlc $'\r' *.py | wc -l`**——`-l` 与 `-c` 同时给时读数不是"含 CR 的文件数"，它返回 0 而文件其实每行都有 CR。结论层面 `.gitattributes` 的 `* -text` 决定**仍然成立且更要紧**（CRLF + 本机 `core.autocrlf=true` 意味着 git 会在暂存时把 CRLF 折成 LF，快照就会改字节；"提交前后 md5 相同"这条已经把它证伪了），但**理由要换成实测的那条**。推论：M1 的"逐字搬迁"判据不能用 md5 直接比，必须 `diff <(tr -d '\r' < 技能侧) auditengine/<模块>`（W1 实际就是这么判的），而行为等价不受影响——Python 以 universal newlines 解析源码。

批1 的复测命令已按"两种写法都覆盖"改写并原样跑过：正对照 `/api/v1/auth|/auth` 命中 **16 个文件**（rc=0），`audit-events`/`skills`/`ledger-penetration` 各 **0** 且 grep 自身 rc=1（"确无匹配"而非报错）。三域零调用的结论在更严仪器下成立；账本行 `zero-call-domain-*` 与新增的 `positive-control-auth-both-forms-files` 已换成这条仪器，复跑 `PASS=35 DRIFT=0 ERROR=0 EMPTY=0 ORPHAN=0 MALFORMED=0`。

## 10. 验收（做完的定义）

1. `pytest tests/engine -q` ≥ 374 passed（技能测试全数入仓，条数不降）。
2. `pytest tests -q` 条数不低于 M0 基线，且 `expected_selected` 与"改变收集数的那笔"**同提交**登记（本仓 2026-10-31 一晚欠过四次）。
3. `claims-check.sh refactor.tsv` rc=0；DRIFT 只允许出现在 §4 里声明"钉它是因为它该变"的 5 行上。
4. `engine dual-run --root $T --case real` rc=0；同一命令带三种 canary 各 rc=1 且点名到列/码。
5. **端到端一个案子**：临时根上 `project new → 方案 → item 登记 → check 准备 → 取证/问题登记 → check 实施 → 报告 → check 报告 → 销号 → 归档 check`，**6 条有门禁分支的阶段**（准备/实施/报告/处理/整改/归档）rc 序列与旧路一致，`events verify` 无断链，**且 `audit_events` 第一次不再是 0 行**。
6. 技能目录只剩 SKILL.md + references；仓内 `auditengine` 被跟踪。
7. 端点数下降的差值逐批写入 `docs/KNOWN_GAPS.md`，并更正 `CLAUDE.md` 里"25 个域 185+ 端点"（实测 35 域 / 339 条）与 `.planning/STATE.md` 的"生产就绪"叙事——让 N1–N98 成为唯一状态口径。

## 11. 两处最可能失败的地方

1. **6 千行入仓撞 `ruff --fix --exit-non-zero-on-fix`** → 实施者第一反应 `--no-verify` → "引擎进了仓但门禁没了"，与本仓 N85 同形。对策：per-file-ignores 写**文件名清单**并配一条"清单只许缩短不许新增"的常驻用例；格式化单独一次提交；格式化后重跑 374。
2. **双跑只对齐合成案** → 真案导出错而装置恒绿。对策：真案脱敏副本那一档缺失即视为装置未交付，M6 不许动。
