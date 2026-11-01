# 第八刀的前置裁判：`app/api/report_v2.py` 那 5 条查询里，三条所在的分支今天没人测

## 为什么先做这一票（读这段再动手）

重构批 2 的每刀都是固定三步：**①先证明这条查询被断到了 → ②再下沉 → ③三件裁判 + 台账只降不升**。
第六刀（`knowledge_dedup`）与第七刀（`user_lookup`，11 条查询、`auth.py` 里 `session.execute` 现读 0 条）都按这个走完了。
下一刀要动 `app/api/report_v2.py` 的 5 条查询，而其中三条的分支**一条断言都没有**（见下面账本，全是我这一趟跑的）。

最要提防的一条：`项目不存在 → 404` 看着"有测试提到"，其实是**假覆盖** ——
`项目不存在` 在 HEAD 的 tests 里命中 2 个文件，而**这 2 处都是 MockTransport 自己造的 `httpx.Response(404, …)`**
（`tests/test_human_journey_findings.py:476`、`tests/test_hush_executor.py:560`），
不是对真 app 的断言。照 `grep -l` 的命中数登记，就会把零覆盖的分支当成已测 —— 这正是本票要挡的事。

## 断言账本（每条都是"命令的合并 stdout+stderr 就是值"，可重跑）

| 项 | 值 | 标签 | 测得于 | 由什么测得 |
|---|---|---|---|---|
| head-hash | 0496e0c | PINNED | 2026-11-01T03:20:08Z | `git -C 'D:/工作/audit' log --oneline -n 1 \| cut -c1-7` |
| reportv2-execute-sites | 5 | PINNED | 2026-11-01T03:20:09Z | `git grep -c "session\.execute" app/api/report_v2.py \| awk -F: '{print $NF}'` |
| tests-hit-template-conflict-msg | 0 | PINNED | 2026-11-01T03:20:09Z | `git grep -l "模板名称已存在" HEAD -- tests \| wc -l` |
| tests-hit-templates-endpoint | 0 | PINNED | 2026-11-01T03:20:09Z | `git grep -l "/templates" HEAD -- tests \| wc -l` |
| tests-hit-project-not-found-msg | 2 | PINNED | 2026-11-01T03:20:10Z | `git grep -l "项目不存在" HEAD -- tests \| wc -l` |
| tests-project-not-found-is-mock | 2 | PINNED | 2026-11-01T03:20:10Z | `git grep -h -E "httpx\.Response\(4..*项目不存在" HEAD -- tests \| wc -l` |
| tests-hit-reject-word | 0 | PINNED | 2026-11-01T03:20:10Z | `git grep -l "驳回" HEAD -- tests \| wc -l` |
| tests-hit-workpaper | 3 | PINNED | 2026-11-01T03:20:10Z | `git grep -l -i "workpaper" HEAD -- tests \| wc -l` |
| tests-hit-severity-projection | 1 | PINNED | 2026-11-01T03:20:11Z | `git grep -l "test_from_project_counts_the_high_evidence_it_was_given" HEAD -- tests \| wc -l` |
| ceiling-files-join | audit / bid_review / findings / report_v2 / workpapers | PINNED | 2026-11-01T03:20:08Z | 上限命令，现读 5 个文件 |
| expected-selected | 2059 | PINNED | 2026-11-01T03:20:09Z | `json.load(scripts/fresh_checkout_known_reds.json)['expected_selected']` |

**账本要你自己重跑一遍**（`bash C:/Users/admin/.qoder-cn/skills/evidence-grade-report/scripts/claims-check.sh .superpowers/claims/cut8_claims.tsv`）。
这是一棵**共享工作树**：另一个会话正在改 `app/api/audit.py`、`workpapers.py`、`scripts/ci_local.py`、`tests/test_e2e_*` 等，
所以上面每个读数在你动手时都可能已经变了；对不上就以你的读数为准，并把差异写进报告（不要按我写的数字硬凑）。

## 五条查询与要钉的分支

**行号按当前 HEAD 校准过**（`grep -n "session.execute" app/api/report_v2.py` 现读 = `384 :479 :503 :527 :610`；
我先前那组 `345/440/464/488/571` 是 `062af93` 那笔幂等修复**之前**的读数，已被我自己挪了位 —— 以本表为准，动手前再跑一次那条 grep）。

| # | 行 | 查询 | 端点 | 这一条今天决定什么 | 要做的事 |
|---|-----|------|------|--------------------|----------|
| 1 | `:384` | `select(Project).where(id==pid)` | `POST /api/v1/reports/`（R46） | 查不到 → `not_found("项目", …)`（`:388`）404 | **真客户端**打不存在的 project_id，钉 404 + `code=not_found` + 文案 |
| 2 | `:479` | 同上 | `POST /api/v1/reports/from-project/{pid}`（R47） | 同上（`:485`），且**必须先于门禁**（门禁在 `:494`） | 同上；再钉一条"项目不存在时不许把人引到『结论未复核』"（顺序断言，见下） |
| 3 | `:503` | `select(Evidence).where(project_id==pid).order_by(created_at.desc)` | R47 | 证据 severity 投影 | **已由 `tests/test_report_severity_projection.py` 3 条真库断言覆盖，别重复写**；只在报告里写明"已由 X 覆盖" |
| 4 | `:527` | `select(WorkPaper).where(project_id==pid).order_by(updated_at.desc)` | R47 | 底稿进正文，G1 要求 `status` 印出来（`:537`） | 造两份底稿（`approved` 与 `rejected`/被驳回的真实取值），断**渲染出来的正文里两个状态都出现、不被合并**；并钉"汇总不按状态过滤"。⚠️ `_to_report_response`（`:237-256`）的响应里**没有正文字段**，这一支只能从 `GET /api/v1/reports/{id}/download` 返回的**字节内容**读，或读 `Report.content` 列 —— 前者才是"审计员实际拿到的那张纸"，优先用它；用后者要在注释里说明它不等于渲染结果 |
| 5 | `:610` | `select(ReportTemplate).where(ReportTemplate.name == body.name)`（`:611`） | `POST /api/v1/reports/templates`（R52） | 重名 → 400「模板名称已存在」 | 建一次 → 同名再建：钉 400 + 文案原文，且**库里仍是 1 行**（别只看状态码） |

### 两条容易被糊过去的地方（必须逐条试，不许推理）

1. **可达性**：`:384`/`:479` 的"查不到"分支要能在真客户端上打出来才算数。
   `project_id` 走 `to_uuid_str()`，所以**非法 uuid** 与**合法但不存在的 uuid** 是两条不同的路（前者可能 400/422）。
   两条都试，把实际拿到的状态码与响应体原文写进报告；只有"合法但不存在"才应落到 `not_found`。
2. **门禁与存在性的先后**（`:479` 之后的注释明写过这个设计意图）：
   造一个"不存在的项目"与一个"存在但有未复核 high 结论的项目"，分别请求，断前者 404、后者 409；
   再断**404 那一支不落任何报告行**（拒绝不许留下痕迹，这是完成定义 #6 的同一族）。

### 其它硬约束（违反任何一条这票就算废）

- **只许创建/修改这两个文件**：`tests/test_report_v2_faces.py` 与
  `.superpowers/refactor/R6_report_v2_characterization_report.md`。别人未提交的改动很多，碰一个就前功尽弃。
- **禁止任何会动工作树的 git 命令**：`git add` / `commit` / `stash` / `checkout` / `restore` / `clean` 全禁。
  需要看基线用 `git show HEAD:<path>`（只读可以）。提交由我（控制者）评审后打。
- **不许改被测代码**。做变异验证时先 `cp` 出备份、按字节写回并核对 md5（禁止用 `git checkout --` 回滚）。
- 不许加 `@pytest.mark.slow`、不许 skip / xfail。
- 断言里不许写"至少 / 或者"式糊话：`in (400, 404)` 不行，钉今天真实那一个。
- 特征化测试的定义：把**今天**可观察的行为原样钉住。你觉得它是 bug 就写在注释里，断言仍按现状；
  真该修的另开一票。**唯一例外**：如果某条断言今天根本打不红（分支不可达 / 变异杀不掉），
  那它就是空断言 —— 必须点名并说明为什么改不成能红的形状。

### 造数姿势（沿用本仓已验证的形状，别自己发明）

参照 `tests/test_report_approval_gate.py`：
- 只走 `client` / `auth_headers` 夹具（二者都依赖 `isolated_settings`：临时 sqlite + reset_container），
  **绝不裸调 `get_container()`**（那会直写开发库 `data/audit.db`）；
- 模块顶层必须 `import app.infrastructure.audit_models  # noqa: F401`，否则 `create_all(checkfirst=True)` 建不出 `audit_findings`；
- 底稿/模板的创建优先走 HTTP 端点（`/api/v1/workpapers`、`/api/v1/reports/templates`），
  端点覆盖不到的字段再用 SQL 直写临时库，并在注释里说明为什么必须直写。

### 跑完必须自己交回的验证（缺一不可，逐条附原样输出）

用这台机器的 venv，别用 PATH 上的 python：

```
cd /d/工作/audit && "D:/工作/audit/.venv/Scripts/python.exe" -B -X utf8 -m pytest tests/test_report_v2_faces.py -q --no-header
```

1. **全绿**，贴最后 5 行原文（含 `[N71 哨兵]` 那两行 —— 它证明没碰开发库）。
2. **三发变异**，每发单独跑、单独记录，跑完立刻按字节写回并核对 md5。
   锚点唯一性我已按字节试过（`"status": w.status` = 1 处（`:537`）、`ReportTemplate.name == body.name` = 1 处（`:611`）、
   而 `raise not_found("项目"` = **2 处**（`:388`、`:485`）—— 所以 M-c 不许用这个串当锚点，必须按行号定位）：
   - M-a：把 `:611` 的 `select(ReportTemplate).where(ReportTemplate.name == body.name)` 改成
     `where(ReportTemplate.name == body.name + "x")`（永远撞不上）→ 期望：**重名 400** 那条红。
   - M-b：把 `:537` 那一键 `"status": w.status,` 删掉 → 期望：**底稿状态印进正文**那条红。
   - M-c：只动 `:485` 这一处（按行号，别按字符串）：把"项目不存在就 raise"挪到 `:494` 的门禁调用**之后**
     （模拟顺序漂移）→ 期望：**顺序断言**那条红（存在性应说"项目不存在"，不该先被门禁拦住）。
     如果这一发做不出来（改动量大到不像变异而像重写），照实说明并换成一条等价但可做的变异，
     别把它悄悄写成"做不了"就算过。
3. `ruff check tests/test_report_v2_faces.py` 干净。
4. 报告里写一张**收集数表**：这份新文件 `--collect-only -q` 收集到几条（数 `def test_` 会少数 parametrize，
   本仓已第四次被咬 —— 请以收集数为准），我要用它同步 `expected_selected`（现 2059）。

## 交回什么

`.superpowers/refactor/R6_report_v2_characterization_report.md`：
① 用例清单（函数名 → 钉上表哪一行的哪一支）；② **未钉住的分支表**（试过什么路径 → 为什么进不去）；
③ 上面四步的**原样命令 + 原样输出**（中文输出别转写、别摘要）；④ 三发变异的 rc 与被打红的用例名；
⑤ 收集数；⑥ 一句话结论：这批断言够不够格当第八刀的前置裁判。
