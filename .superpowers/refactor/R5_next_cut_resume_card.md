# 接续卡（2026-10-31 03:12 落笔，HEAD `e4abdbf`）—— 下一刀与两笔欠账的精确起手式

这份卡片的存在理由：本轮预算耗尽时，工作树里有价值的状态**不能只活在对话里**。
下面每个数值都是本 session 亲自跑出来的；**但每条都带它自己的复核命令，开工前先重跑一次**
（同一棵树里有另一个会话在动，任何读数都可能已经过期）。

## 0. 开工前的三条复核（顺序无所谓，都要跑）

```bash
cd /d/工作/audit
# ① 上限实读（本卡片写的是 5；不是 5 就说明别人也动了 app/api）
git -c safe.directory='*' grep -l -E "session\.execute\(|[^_[:alnum:]]text\(" -- app/api | sort
# ② 收集数登记值（本卡片写的是 2059）
"D:/工作/audit/.venv/Scripts/python.exe" -B -X utf8 -c "import json;print(json.load(open('scripts/fresh_checkout_known_reds.json',encoding='utf-8'))['expected_selected'])"
# ③ 并发会话还持有这些文件（决定第 2 节的欠账能不能补）
git status --porcelain -- .superpowers/claims docs/KNOWN_GAPS.md
```

## 1. 第八刀：`app/api/report_v2.py`（上限 5 → 4）

**先补覆盖，再下沉**（这是重构批 2 每刀固定的三步，缺一步就会留下"改了但没人测"的洞）。
现量的三条零覆盖分支：

| 位置 | 今天的可观察行为 | 现量覆盖 | 要钉什么 |
|---|---|---|---|
| `report_v2.py:571` `select(ReportTemplate).where(name==body.name)` | `POST /api/v1/reports/templates` 重名 → **400「模板名称已存在」** | `git grep -l "模板名称已存在" HEAD -- tests` = 0；`/templates` 端点在 tests 里 0 命中 | 建一次→再建同名 → 400 + 文案原文；且第二次**不落新行**（按 name 数一次） |
| `:488` `select(WorkPaper).where(project_id==pid).order_by(updated_at.desc)` | 底稿 `status` 被印进正文（G1） | `workpaper` 命中的两个文件全是**路由/权限矩阵**用的字符串（`test_human_journey_findings.py:3610,3632,4049,4457`）；`驳回` 在 tests 里 0 命中 | 造两份底稿（一 `approved` 一 `rejected`），断正文里两个状态都印出来、不合并 |
| `:345` / `:440` `select(Project).where(id==pid)` | 查不到 → `not_found("项目", …)` 404 | ⚠️ **假覆盖**：`项目不存在` 在 HEAD 的 tests 里只出现两次，两次都是 `httpx.Response(404, …)` 由 MockTransport **造出来**的（`test_human_journey_findings.py:476`、`test_hush_executor.py:560`） | 真客户端打 `POST /api/v1/reports/from-project/<不存在的 uuid>` 拿 404；门禁与"项目不存在"的**先后**也要钉（不存在应说 404，不该把审计员引到"结论没复核"） |

`:464`（证据 severity 投影）**已有** `tests/test_report_severity_projection.py` 3 条真库断言，别重复写。
另两处：`bid_review.py:1299`（1 条）、`findings.py:187`（D2 那条有测量的 CAS —— 挪之前确认调用方一起走服务层，
别把 SQLite/PG 两种行为的性质说明留在 API 而函数进了服务层）。
`app/api/audit.py`、`app/api/workpapers.py` 由并发会话持有，**不碰**。

下沉先例（一条查询一个函数、异常处置与降级留在 API、不改变能被观测的失败粒度、注入点下移时断言不许跟着改）：
`user_settings_store` / `aggregate_feed` / `nps_stats` / `system_settings_store` / `dashboard_feed` /
`knowledge_dedup` / **`user_lookup`**（第七刀，`e5b1ae3`）。

裁判三件 + 台账：`scripts/prove_route_contract.py`（342/342、`response_model` 61/61）、
上限命令（只降不升）、**加用例与改 `expected_selected` 必须同一笔**，两口径同量
（仓外 worktree 直接 `pytest tests/ --collect-only -q -o addopts=""` + 算术）。
`grep -c '^def test_'` 会少数 parametrize，本 session 已第四次被咬（40 个 def → 收集 47）。

## 2. 两笔欠账：`.superpowers/claims/hush.tsv{,.expected}` 一干净就补

并发会话 2026-10-31 07:05 往这两个文件追加了 `refactor-tracked-credential-literal-ceiling`（读数 3），
所以我的改动**扣着没提交** —— 一起提交会在 pre-commit 的 stash/pop 里冲突并可能吃掉他们那行。
要改的两处（`hush.tsv.expected`）：

- `refactor-routes-doing-own-dataaccess-ceiling` 现钉 **7**，实读已是 **5**（`7462291` 7→6、`e5b1ae3` 6→5）。
- 新增一行静态守卫，钉住"展示层不再把份额/刻度显示成概率"：锚点必须落在**可执行那行**（JSX 模板串），
  不是注释；写完先证它会红（手工把某处改回 `可信度 {…}%` ⇒ 读数上升，再改回来）。
  目标字面量：`frontend/src/modules/audit/pages/DataCollection.tsx`、
  `frontend/src/modules/audit/pages/Projects.tsx`、`frontend/src/modules/dashboard/pages/Dashboard.tsx`
  里不再出现 `置信度`/`可信度` + `%` 的组合（本 session 已分别由 `aabb34f`、`c9f6390`、`b5ab4f8` 改掉）。

KNOWN_GAPS 入册积压同理由 #28 管；`docs/KNOWN_GAPS.md` 此刻仍是 ` M`（他们持有）。

## 3. #40 剩下的（按能验证的难度排序）

1. **S12**：给 `Projects.tsx` 的份额标签补一条**行为级**断言 —— `Projects.test.tsx` 今天不驱动
   `auditAPI.classify`（要造"输入项目名→防抖→自动识别"那条交互），所以 `c9f6390` 的改动目前只有 `tsc` 兜着。
2. **S5**：`app/api/findings.py:152` 的 `total = len(items)` + `finding_service.py:495` 只有 `.limit()` ⇒
   真分页要后端加 count/offset —— **契约变更**，要同步 `scripts/route_contract_baseline.json` 的 342 条口径。
3. **S6 时区**：后端 `isoformat()` 出 naive 串、前端 `new Date()` 按本地解 ⇒ 实测差 8 小时并跨日；全仓性。
4. **S8**：`kind` 英文 token（`collusion`/`compliance`）直进中文表格 —— 可读性，不是说谎。

## 4. 需要用户拍板的一件事

幂等键 **N-R1-4**（`app/core/resilience.py:147` 的进程内 `IdempotencyStore`，承诺写在 `app/api/report_v2.py:392`）：
「落库」还是「改承诺」。先验调研与许可证现读在 `.superpowers/d5/idempotency_survey.md`
（`fastapi-idempotent` = **NONE 不可借**；`django-idempotency-key`、`fastapi-idempotency` 均 MIT 但只借语义/模式），
文档末尾留了 6 个一行问题。**"改承诺"改的是产品级承诺 ⇒ 不由实现者决定。**

## 5. 本轮沉淀的两条判据（写在这里是为了下次不再重新踩）

- **一条会因缺陷而红的断言 > 一片绿**。`DataTable.test.tsx` 原有两条"排序"用例只断言 `rows.length > 0`，
  在拼音序覆盖比较函数的缺陷存在时照样绿。
- **grep 命中要分辨值是谁产出的**。`项目不存在` 在 tests 里的两处命中都是 mock 造的响应，
  不是对真 app 的断言 —— 照 `grep -l` 登记覆盖，就会把零覆盖的分支当成已测。
