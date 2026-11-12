# 重构批 3 实施计划：API 自建数据访问 5 → 2（第八刀 / 第九刀）

- 日期：2026-11-10
- 工作树：`D:\工作\audit`，HEAD `c5ed9a4`（**工作树不干净**，与另一个会话共享，见 §0.3）
- 上一轮：重构批 2 第七刀（`user_lookup`，`e5b1ae3`）已落，接续卡 `.superpowers/refactor/R5_next_cut_resume_card.md`
- 本轮范围：`app/api/report_v2.py`、`app/api/bid_review.py`、`app/api/findings.py` + 一个新服务模块 + 覆盖件入仓
- 本轮不做：`app/api/audit.py`、`app/api/workpapers.py`（并发会话持有）；auditengine M7（见 §0.2）

---

## 0. 为什么是这一轮

### 0.1 现状读数（2026-11-10 本机实跑，命令附在每行）

```bash
git -c safe.directory='*' grep -l -E "session\.execute\(|[^_[:alnum:]]text\(" -- app/api | sort
```

```
app/api/audit.py
app/api/bid_review.py
app/api/findings.py
app/api/report_v2.py
app/api/workpapers.py
```

**5 个文件**——与接续卡登记的起点一致。本轮的靶子是其中两个"整文件清干净"的：
`report_v2.py`（5 处，可一次归零）与 `bid_review.py` / `findings.py`（各 1 处）。

```bash
git -c safe.directory='*' grep -nE "session\.execute\(|[^_[:alnum:]]text\(" -- app/api/report_v2.py
```

```
384:    project_row = (await session.execute(
479:        project_row = (await session.execute(
503:        ev_rows = (await session.execute(
527:        wp_rows = (await session.execute(
610:    existing = (await session.execute(
```

### 0.2 为什么不是 auditengine M7

`spec §7.5` 把 M7 写成两件事：N106（字典读也进库）与 N107②（**门禁改读库**，且写明
`RenderPendingWindowTest` 的第 2 条到那天要**反转**）。N107② 的落点就是 `auditengine/gates.py`，
而此刻它**正被另一个会话改动且未提交**：

```bash
git diff --stat -- auditengine/gates.py tests/engine/test_check_project.py
```

```
 auditengine/gates.py                | 144 +++++++++++++++++++++++-
 tests/engine/test_check_project.py  | 106 ++++++++++++++++++++++
```

在这两笔落地前动 `gates.py`，等于把别人的改动卷进我的提交（本仓钩子会把未 stage 文件暂回 HEAD，
冲突面比数字大）。**M7 顺延到这两笔落地之后**，不在本轮假装开始。

### 0.3 工作树里不属于本轮的东西（不许被我带进提交）

实测 `git status --porcelain`：`app/api/{analysis,audit,document,sync_tasks,workpapers}.py`、
`app/services/ocr/paddle_ocr.py`、`auditengine/gates.py`、`scripts/*`（9 个）、`pyproject.toml`、
`requirements.txt`、`.superpowers/claims/{hush.tsv,hush.tsv.expected,refactor.tsv.expected}`、
`.superpowers/d6/known_gaps_pending_rows.md`、3 个未跟踪用例文件
（`tests/test_auth_self_service_faces.py`、`tests/test_path_guards.py`、`tests/test_report_v2_faces.py`）。

提交时**逐文件 `git add`**，禁止 `git add -A`；`git diff --cached --stat` 必须只含本轮四个文件
（新增的服务模块、`report_v2.py`、覆盖件、本计划）。

---

## 1. 完成定义（本轮做完的样子）

1. 上限读数 **5 → 4**（第八刀），再 **4 → 2**（第九刀）：

   ```bash
   git -c safe.directory='*' grep -l -E "session\.execute\(|[^_[:alnum:]]text\(" -- app/api | wc -l
   ```

   终态 `2`，且剩下两个文件恰为 `audit.py` / `workpapers.py`（并发会话持有，本轮不碰）。
2. **契约不变**：`python scripts/prove_route_contract.py` rc=0，342 条路由 / 61 条 `response_model` /
   281 条未声明，三个数一个都不动。下沉不是改契约。
3. **失败粒度不变**：`报告不存在` / `项目不存在` / `模板名称已存在` 的状态码与文案逐字不变
   （模板重名今天实测是 **422**，不是 docstring 说的 400 —— 见 Task 1 Step 3 的说明）。
4. 改过的文件 `ruff check` exit 0、`mypy app/` exit 0；靶向用例全绿。

## 2. 纪律（沿用批 2，缺一步就会留下"改了但没人测"的洞）

- **先补覆盖 → 再下沉 → 上限降一**。顺序不许换：先下沉再补覆盖，写出来的用例会照着新实现写。
- **一条查询一个函数**；状态码、文案、降级、`try/except` 的处置**留在 API 层**（先例
  `app/services/user_lookup.py` 的模块 docstring 把"留在上面的是什么"逐条列了）。
- **注入点下移时断言不许跟着改**。要改断言才能过的下沉，是改了行为，不是搬了代码。
- **加用例与 `expected_selected` 必须同一笔**；上限命令**只降不升**。

---

## Task 1：第八刀 `app/api/report_v2.py`（5 → 4）

**Files**
- Create: `app/services/report_queries.py`
- Modify: `app/api/report_v2.py`
- Add（已存在但未跟踪）: `tests/test_report_v2_faces.py`

### Step 1：覆盖件入仓（先补覆盖）

`tests/test_report_v2_faces.py` 是上一轮补的覆盖，**至今未跟踪**（`git status` 为 `??`）：

```bash
.venv/Scripts/python.exe -B -X utf8 -m pytest tests/test_report_v2_faces.py -q -p no:cacheprovider
```

实测 `7 passed in 24.69s`。七条覆盖三支零覆盖分支：项目不存在 404（两条路径 × 两种句柄形态）、
存在性**先于**门禁、底稿状态逐个印进正文、模板重名 422 + 不落第二行。
**没有它，第八刀的"先补覆盖"这一步在干净检出上不存在。**

> 注意：它把模板重名的现状钉成 **422**（`code=validation_error`），而 `report_v2.py:611` 的
> docstring 与接续卡都写 400。**判据不许为了迁就散文而改**；散文改法见 Step 3。

### Step 2：建 `app/services/report_queries.py`（只搬"怎么问库"）

四个函数，一个查询一个：

| 函数 | 现位置 | 语义 |
|---|---|---|
| `project_by_id(session, pid)` | `:384`、`:479` | 按主键取项目，取不到返回 `None`（不抛） |
| `evidences_of_project(session, pid)` | `:503` | 本项目证据，`created_at` 倒序 |
| `workpapers_of_project(session, pid)` | `:527` | 本项目底稿，`updated_at` 倒序 |
| `template_by_name(session, name)` | `:610` | 按名称取模板，取不到返回 `None` |

排序放在这一层（它是"怎么问"的一部分，两处端点的正文顺序都由它决定）；
**不放在这一层**：`not_found(...)` / `bad_request(...)` 的发出、`e.issue → dict` 的投影、
`gate_state` / `item_origin` 的口径、幂等键的 `abort`。
模块 docstring 要写明"这里只回答'有没有/有哪些'，'没有'意味着 404 还是别的由调用方决定"。

### Step 3：改 5 个注入点，逐处保留原状

1. `:384`（`POST /`）：`project_row = await report_queries.project_by_id(session, pid)`；
   `if project_row is None: raise not_found("项目", body.project_id)` **原样保留**
   （报的是调用方给的原始句柄，不是 `pid` —— 非法 uuid 也走这一支）。
2. `:479`（`POST /from-project/{id}`）：同上，但文案用路径段的 `project_id`，且
   `idem_store.abort(cache_key)` 这半步留在原处、顺序不变（404 之前释放幂等预留）。
3. `:503`：`ev_rows = await report_queries.evidences_of_project(session, pid)`；
   列表推导（含 `severity` 那一支的注释）**一字不改**。
4. `:527`：`wp_rows = await report_queries.workpapers_of_project(session, pid)`；
   `status` 进投影这一点不改（G1）。
5. `:610`：`existing = await report_queries.template_by_name(session, body.name)`；
   `raise bad_request("模板名称已存在")` **保留**——它今天实测落成 422（`bad_request` 在
   `app/core/errors.py` 的映射），**本刀不改状态码**；若确要改成 400，那是独立一票（改断言=改契约）。

顺带（同一笔，因为不修就 lint 红）：删掉 `from sqlalchemy import ..., select` 里的 `select`、
删掉 `:502` / `:526` / `:609` 三处函数内 `from app.infrastructure.models import ...`，
顶层 `from app.infrastructure.models import Project, Report` 改成 `Report, ReportTemplate`。

### Step 4：判据（改完立刻跑，别攒着）

```bash
.venv/Scripts/python.exe -B -X utf8 -m pytest \
  tests/test_report_v2_faces.py tests/test_report_approval_gate.py \
  tests/test_report_severity_projection.py tests/test_report_idempotency_commit_ordering.py \
  tests/test_reports.py -q -p no:cacheprovider
.venv/Scripts/python.exe -B -X utf8 -m ruff check app/services/report_queries.py app/api/report_v2.py
.venv/Scripts/python.exe -B -X utf8 -m mypy app/
```

Expect: 全绿 / `All checks passed!` / `Success`。

### Step 5：上限复测 + 契约复测

```bash
git -c safe.directory='*' grep -l -E "session\.execute\(|[^_[:alnum:]]text\(" -- app/api | wc -l
.venv/Scripts/python.exe -B -X utf8 scripts/prove_route_contract.py
```

Expect: `4` / rc=0（342 路由、61 `response_model`、281 未声明，三个数不变）。

### Step 6：提交（只提本轮四个文件）

提交信息必须同时写"绿"与"读数"：`4`（上限）、`7 passed`（覆盖件）、契约 rc=0。

---

## Task 2：第九刀 `bid_review.py:1299` + `findings.py:187`（4 → 2）

两个文件各只剩 1 处，但都不是纯搬运：

- `bid_review.py:1299`（1 条）：先补一条覆盖，再搬。它今天在 `app/api/bid_review.py` 的
  围标串标线索查询里，属于"读一次、按结果分支"的形状。
- `findings.py:187` 是 **D2 那条有测量的 CAS**：挪之前必须确认**调用方一起走服务层**，
  否则会出现"函数进了服务层、SQLite/PG 两种行为的性质说明还留在 API"的分裂。
  这一处要不要搬，**先量后定**：若搬完无法保持"比较并交换"的原子性，就登记不搬的理由
  （上限仍为 2，因为 `findings.py` 届时可以整文件归零或保留一条有据的例外）。

产出：上限 `2`；若 `findings.py` 判"不搬"，允许上限停在 `3`——但必须在账本行里写明是哪一个文件、
为什么，不许用 `4` 含糊过去。

---

## Task 3：账本结清（**仍阻塞；守卫已建并验牙，待落账**）

> **2026-11-10 状态**：`.superpowers/claims/hush.tsv` / `hush.tsv.expected` 仍为 `M`（另一会话的
> `refactor-tracked-credential-literal-ceiling` 行未提交），按要求**不强改、不强提**。
> 守卫本体已落地：`scripts/check_probability_labels.py`（按行剥离注释后计数，stdout 只印读数）。
> 验牙读数：原件副本 **0**；注入一行 `<span>可信度 {…}%</span>` **1**；再注入一行注释 **仍 1**
> （注释不计数）；再注入第二行可执行 **2**；真实三靶子 **0 / rc=0**。
> 第一版按"行首 `//`/`*`"判注释，在**未改动的真实文件**上就误报 `Projects.tsx:545`
> （`/** */` 块注释续行）—— 已改成状态机逐行剥注释。

`.superpowers/claims/hush.tsv` 与 `.expected` 此刻是 `M`（并发会话追加了
`refactor-tracked-credential-literal-ceiling`）。在这里改会撞 pre-commit 的 stash/pop。
待它们干净后要做的三件事：

1. `refactor-routes-doing-own-dataaccess-ceiling` 现值 **7**，本轮结束后实读应为 **2**（或 3，见 Task 2）。
2. 新增一条静态守卫：`frontend/src/modules/audit/pages/{DataCollection,Projects}.tsx` 与
   `frontend/src/modules/dashboard/pages/Dashboard.tsx` 里不再出现 `置信度`/`可信度` + `%` 的
   可执行组合（锚点落在 JSX 模板串，不落注释）。**写完先证它会红**：手工改回一处 ⇒ 读数上升 ⇒ 改回。
3. `docs/KNOWN_GAPS.md` 的入册积压（`.superpowers/d6/known_gaps_pending_rows.md` 里 N112/N113/N114 三条
   等在册），同理由：文件被持有则不动。

---

## Task 4：#40 余项（本轮**不实施**，只落登记，避免"顺手做"扩大范围）

登记不凭记忆，下面每条锚点都是 2026-11-10 本机重测的（命令随行）：

| 编号 | 实测锚点 | 为什么不在本轮 |
|---|---|---|
| S5 | `app/api/findings.py:150` 仍是 `total = len(items)`；`app/services/finding_service.py:496` 与 `:542` **只有 `.limit(...)`、全文无 `.offset(`** → 真分页要后端加 count/offset | **契约变更**：`total` 的语义一变，`route_contract_baseline.json` 的 342 条口径与 `meta` 形状要同笔改 |
| S6 | `app/api/*.py` 里 `.isoformat()` **43 行**；`frontend/src` 里 `new Date(` **26 行**（`git grep -n 'new Date(' -- frontend/src`）→ naive 串被按本地解，实测差 8 小时并可跨日 | 全仓性，且两端口径必须同一笔改（只改一端会把错变成另一种错） |
| S8 | 英文 token 直进中文面：`bid-review/pages/FullReview.tsx:232,253`（`compliance` / `collusion`）、`bid-review/pages/Reports.tsx:38,39` | 可读性，不是错；且它依赖 S8 所在页面的 i18n 收口 |
| S12 | `git grep -n 'classify\|organize\|documentAPI' -- frontend/src/modules/audit/pages/Projects.test.tsx` **命中 0**（rc=1）——该文件根本不驱动这三个 API，`c9f6390` 的份额标签改动今天只有 `tsc` 兜着 | 需造"输入项目名→防抖→自动识别"的交互，与本轮无依赖；且 `Projects.test.tsx` 的 barrel mock 另有 N91 在册 |

---

## 5. 验收命令汇总（一条一条跑，不许 `&&` 串前置）

```bash
git -c safe.directory='*' grep -l -E "session\.execute\(|[^_[:alnum:]]text\(" -- app/api | sort
git -c safe.directory='*' grep -l -E "session\.execute\(|[^_[:alnum:]]text\(" -- app/api | wc -l
.venv/Scripts/python.exe -B -X utf8 scripts/prove_route_contract.py
.venv/Scripts/python.exe -B -X utf8 -m pytest tests/test_report_v2_faces.py tests/test_report_approval_gate.py tests/test_report_severity_projection.py -q -p no:cacheprovider
.venv/Scripts/python.exe -B -X utf8 -m ruff check app/services/report_queries.py app/api/report_v2.py
.venv/Scripts/python.exe -B -X utf8 -m mypy app/
```

> `&&` 会把前置失败吞成"后面的没跑但看起来没问题"（spec §9 第 6 条踩过）。每条独立执行、独立读 rc。

---

## 6. 实施记录（2026-11-10，本 session 实跑）

### Task 1 第八刀 —— 已完成

- 新增 `app/services/report_queries.py`（`evidences_of_project` / `workpapers_of_project` / `template_by_name`）；`report_v2.py` 的 5 个注入点归零。
- 读数：上限 **5 → 4**；`prove_route_contract.py` **rc=0（342/342、61/61）**；定向回归 **151 passed in 243.16s**；`ruff check` 两文件 `All checks passed!`。
- `tests/test_report_v2_faces.py` 当时仍是 `??`，随本轮入仓（7 passed / 24.69s）。

### Task 2 第九刀 —— 已完成（上限落到 2，没有触发"停在 3"的例外）

- 新增 `app/services/project_lookup.py::by_id`：`project_id → Project` 这一条被 `report_v2`（2 处）与 `bid_review`（1 处）共用；`report_queries` 因此**不含**项目行查询（避免 `bid_review` 去 import 一个叫 report 的模块）。
- `findings.py` 的 CAS **原样搬**进 `app/services/finding_service.py::approve_cas`：docstring 里 SQLite 写锁阻塞 / PG 未实测那一段跟着函数一起走（接续卡警告的"性质说明留在 API"没有发生）；`tests/test_review_concurrency.py` 改为直接 import 服务层，仍是"路由用的同一个函数"，不是另抄一份谓词。
- 先补覆盖：`tests/test_bid_review_artifact_endpoints.py::test_report_with_unknown_project_is_not_found_and_writes_no_row`，改前实测 **1 passed**，钉住 404 + `code=not_found` + `message="项目不存在"` + `data.id` 是调用方原串 + 报告总数不变。
- 读数：上限 **4 → 2**（只剩 `audit.py` / `workpapers.py`，并发会话持有）；定向回归 **55 passed in 180.68s**；`prove_route_contract.py` **rc=0（342/342、61/61）**；`ruff check` 八个文件 `All checks passed!`。
- `mypy app/` 仍 **exit 1**：4 条错误全在**本轮未改动**的文件（未跟踪的 `app/services/_backup_20261027_122901.py` 3 条、已跟踪未改的 `app/services/system_settings_store.py:66` 1 条）。不是本轮引入，但按"门禁不许被静默"的规矩原样登记：改前改后同数、同位置。

### 未提交（与 §0.3 同一理由）

拟 add 的文件恰为 10 个：

```
app/services/report_queries.py
app/services/project_lookup.py
app/api/report_v2.py
app/api/bid_review.py
app/api/findings.py
app/services/finding_service.py
tests/test_report_v2_faces.py
tests/test_review_concurrency.py
tests/test_bid_review_artifact_endpoints.py
docs/superpowers/plans/2026-11-10-api-dataaccess-round3.md
```

本轮**没有**新增用例文件，所以 `expected_selected` / `fresh_checkout_known_reds.json` 一个数都不该动（`test_bid_review_artifact_endpoints.py` 是已有文件加一条用例，收集数会 +1 —— 登记动作留到提交那一笔，与"加用例同提交"的规矩一致）。
