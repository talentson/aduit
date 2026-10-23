# 【控制器脱敏记录 2026-10-23】本文件入库前把一处**凭据值**换成了占位串；评审原文在那里引的就是被评审的缺陷本体（R1 I-5 / R2 I-5）。
# 只替换该值，其余一字未动；被评审的工件同样已按同一占位清理。登记为发现 **F-17**。

# T9 独立复审 R1 —— HUSH 机械（hush_server / hush_client / 执行器 / e2e TS / 判据 / 变异工具）

**结论一行：Needs fixes。**（没有发现会产假绿的产品级 bug；全部问题在"文案/引用/台账窄度"这一族，
每条都可在既有闭环内修，不需要新子系统。）

评审范围与前置读数（全部 MEASURED）：

- `git -c safe.directory='D:/工作/audit' rev-list --count f149b53..HEAD` ⇒ **82**（与 brief 一致，HEAD=`79d9731`）。
- `md5sum data/audit.db` ⇒ `e3bc3f69e50025fdcd4ce927bd4cdc18` —— 与钉值一致；我全程未把它当靶。
  套件跑完 conftest 哨兵自印 `[N71 哨兵] CLEAN：…会话首尾指纹一致（md5=e3bc3f69…）`（MEASURED）。
- `.venv/Scripts/python.exe -X utf8 -m pytest tests/test_hush_server.py tests/test_hush_executor.py
  tests/test_human_journey_findings.py tests/test_scripts_importable.py -q -p no:cacheprovider`
  ⇒ **`387 passed in 84.22s`，rc=0**（MEASURED；与 `.superpowers/t9/t9_f16_gate.txt` 的 387 同口径：这四支文件、这棵树）。
- 五支并发会话脏文件（KNOWN_GAPS / pyproject / ci_local / test_audit_chain / phase3 plan）一律未动；
  本报告是本次评审写下的唯一新文件。

判级依据按 HEAD 现码。标签：**MEASURED** = 我跑了这条命令；**ECHOED** = 抄自仓内工件。

---

## Important

### I-1 执行器头 docstring 对机械本体说了假话（Task 3 形状已不存在）
**期望**：`scripts/run_human_journey.py` 头部"本文件当前是 ×× 的形状"描述 HEAD 的真实覆盖面。
**实际**：`run_human_journey.py:13-17` 写
> 本文件当前是 Task 3 的形状：… + "起服务 → 跑主旅程 **J1–J3** → 拆场"这条闭环。`run_breadth()`（全域三查）**仍在 Task 6 接线**。

而 HEAD 的 `JOURNEY_STEPS`（`:1960-1976`）含 j1…**j3b×3、j4、j5、j6、j6b、j7、j8、j9** 共 13 项；
`run_breadth` 经 `_run_breadth_phase`（`:2977`）在 `main()`（`:3337`）里真接线并已真跑
（`.superpowers/t9/t9_closeout_journey.txt:4` 的 42/30/32 就是含 breadth 的整跑 —— ECHOED）。
读者从第一屏就会把执行器的覆盖面读成"只有 J1–J3、巡检没接"——这是对本仓最重的那台机械的
状态撒谎，方向恰好相反（低估已验证的部分同样是引用漂移）。
**命令（MEASURED）**：`grep -n "run_breadth\|J1–J3" scripts/run_human_journey.py` ⇒ `:14` "仍在 Task 6 接线"；
`:3337 checks.extend(_run_breadth_phase(…))`。

### I-2 一个总数引用没跟上：`tests/test_hush_server.py` 不是"27 条"
**期望**：`tests/test_hush_executor.py:21-22` "也不测 hush_server 自己的生命周期（tests/test_hush_server.py，**27 条**）"
**实际**：collect 为 **32**（Task 7 WI-2 的 R-H29 五支落地后没人回来改这个数）。
**命令（MEASURED）**：
`… pytest tests/test_hush_server.py --collect-only -q -p no:cacheprovider` ⇒ `32 tests collected in 0.06s`。
（对照：`grep -c "^def test_" tests/test_hush_server.py` ⇒ 32。）这正是本仓第 3 号病——总数不带"在哪棵树、
哪一刻"的量法；这次是数本身漂了。

### I-3 三条**被印进台账文本**的 file:line 已漂移（不是注释，是对外读数）
判词里引用坐标是本仓的立身之本（"这句话的强度就是这条函数的强度"）；这三条现在指错：

1. **`app/core/config.py:328`（rate_limit_requests=60）** —— 现值在 **:329**（:328 是 `cors_max_age_seconds`）。
   它被原样印在 `BREADTH_LIMITER_ATTRIBUTION`（`run_human_journey.py:2224`）里，即**每一行 429 的台账判词**
   都带一条错坐标（注释 `:2220-2222` 与 `tests/test_human_journey_findings.py:546` 同错）。
2. **`scripts/hush_client.py:201`**（`run_human_journey.py:2495` 说 openapi 404 的裸 `AssertionError` 在这里）——
   实际 `raise AssertionError(...)` 在 **:223**；`:201` 是 `unwrap_list` 的 `if not isinstance(data, list):`。
3. **`app/api/document.py:646 只扫 upload_dir 顶层`**（F-20 判词原文，`run_human_journey.py:698`；
   findings `:1650` 的 docstring 也在转引）—— 实际扫描行是 **:650** `for f in upload_dir.iterdir():`；
   `:646` 是 FILE_TYPE_MAP 里的 `"epub": "电子书",`。

**命令（MEASURED）**：
```
.venv/Scripts/python.exe -X utf8 -c "…splitlines()[327/328, 200/222, 645/649]…"
328: cors_max_age_seconds: int = 60
329: rate_limit_requests: int = 60
hush_client 201: if not isinstance(data, list):
hush_client 223: raise AssertionError("openapi 拿不到（生产口径会关掉 docs；HUSH 必须跑在 development）")
document 646: "epub": "电子书",
document 650: for f in upload_dir.iterdir():
```
（三支文件 `git diff` 均干净 —— 不是脏工作树造成的错觉。）

### I-4 一条被引用的判据名不存在：`test_main_a_refusal_to_derive_the_frontend_table_still_runs_every_row`
`run_human_journey.py:2947`（`build_breadth_plan` docstring）："判据 `test_main_a_refusal_to_derive_the_frontend_table_still_runs_every_row` 钉这一条。"
全仓没有这个名字（`grep -r "refusal_to_derive_the_frontend" tests/ scripts/` ⇒ 只有这行引用本身，MEASURED）。
真在的那条是 `tests/test_hush_executor.py:1401`
`test_main_a_frontend_table_refusal_still_runs_every_breadth_row` —— 牙在，**名字漂了**。
这恰好是 F-16b 要防的病反过来：docstring 与用例之间靠字面名对接，改名不双锚，下一个人 grep 不到
就会以为这条防护是散文。修法一行：把引用换成真名（或在用例名里保留旧锚）。

### I-5 口令值进了入库工件：`.superpowers/t8/t8_wi1_red.txt:184`（"断言消息打印整份文件"病留下的实物）
**期望**（failure mode 6）：committed 文件里零口令**值**。
**实际**：该工件第 184 行是 pytest 红证里 `E` 前缀的 start.bat 全文 dump 中的一行，把默认 admin 口令
**值**原样印了进去（形状 `admin / <值>` —— 值本身不抄进本报告，它同时存在于 `tests/conftest.py:27` 的
setdefault 与仓里既有若干文件；我复现引用只用行号）。
**命令（MEASURED）**：
`sed -n '180,190p' .superpowers/t8/t8_wi1_red.txt` ⇒ 184 行 `E     echo   默认账户: admin / <REDACTED-凭据值>`；
`git log --oneline f149b53..HEAD -- .superpowers/t8/t8_wi1_red.txt` ⇒ `6a8e358`（**本范围内提交**）。
**必须如实的缓解语境**：同范围自己抓到了这个病并把判据改成"只打相关那一行"
（`tests/test_human_journey_findings.py:4787-4789` 原文点名了这个工件），值本身早在 22 个既有跟踪
文件里公开（`.superpowers/t8/msg_wiK.txt:33-34`，"不是首次披露"）。**残留的错**是：修复之后没有把
那行值从已入库的红证里脱敏掉——工件与它承载的"这条红曾经印了整份文件"的证据，一个口令抹除就两全。

---

## Minor

- **M-1 注释级引用漂移 5 处**（同类各一命令，全部 MEASURED 逐行核）：
  `run_human_journey.py:98` 说 `total_reference_only` 的唯一用处是 "`:3232` 那行打印" —— 那句打印在 **:3235**；
  `:710` 引 `documents.ts:94`（`project_id` 的 append 在 **:95**；findings `:981` 同引 94）；
  findings `:4596` 引 `tests/test_hush_server.py:655` 为"活断言" —— :655 是另一条用例内部的 `fake.unlink()`，
  锚点断言在 **:659/:668**（`test_original_db_family_is_anchored_to_the_pinned_md5`）；
  `test_hush_executor.py:60` 引 `test_scripts_importable.py:86` 的 `sys.modules.pop(...)` —— 实际在 **:104**；
  `.superpowers/t7/mut_wi3_teardown.py:9` 引 `global-teardown.ts:71` —— `typeof … === 'number'` 在 **:80**。
- **M-2 `hush-port.ts:8` 的 playwright 路径缺 `frontend/` 前缀**：从仓库根解析该路径不存在
  （`ls node_modules/playwright/lib/runner/` ⇒ 无此目录，MEASURED）；真文件在
  `frontend/node_modules/playwright/lib/runner/index.js`，`createGlobalSetupTasks` 在 :5828，
  且 `createPluginSetupTasks` **确实排在 globalSetups 之前**（:5831-5833，MEASURED）——结论成立，路径写法误导。
- **M-3 `_rethrow_http_failure` 注解 `-> None` 却 `return f"{type(exc).__name__}: {exc}"`**
  （`run_human_journey.py:428/441`），且**全部 12 个调用点都丢弃返回值**、在调用侧自己折句 ——
  注解与 docstring（"其余折成一句成因"）都比代码大。无害，但正是"死值 + 假注解"的形状。
- **M-4 `AUDITOR_DEMO_PASSWORD` 的注释"只在这里出现一次"在本文件内就是假的**：值同时出现在
  `run_human_journey.py:388`（`_creds` docstring 转引）与 `:1337`（常量本体）。常量本体可辩护
  （F-3 证据 + 登录需要），注释措辞不该反向夸大。
- **M-5 `test_hush_executor.py:824` 红时会把本轮生成口令打回控制台**：
  `assert str(client.server.registrations[-1]["password"]) not in raw, …` —— pytest 断言重写对
  `not in` 会展开左侧操作数原值；这与同文件 `:763-765` 自己立的规矩（"绝不把那个口令抄进任何断言消息"）
  相抵。只在泄漏那一次红、且是一次性随机口令，故 Minor；`_pw_digest`（findings `:192-200`）是正确姿势的先例。
- **M-6 连接写法扫描只认一个别名拼法**：`tests/test_human_journey_findings.py:3121-3123` 把禁形拼成
  `"with _sql.connect("`，docstring 声称覆盖"本文件每一处'那种带 connect 的 with'"——将来若有编辑
  `import sqlite3`（不带 `as _sql`）写 `with sqlite3.connect(...) as con:` 会从这条全文扫描眼下溜过。
- **M-7 合成 BLOCKED 行的一句成因没量过**：`assemble_ledger`（`run_human_journey.py:353-354`）给每个
  missing 名写"所在检查组在它之前就被打断"；对"拼错/未接线的声明名"这一族，成因是名字本身而非
  "被打断"。`expectation_input` 的注释（`:306-307`）说的是实话，合成行的文案比它窄的这件事没说出来。

---

## I looked for and it holds（每条都查过，附证据种类）

1. **原件库零触碰**：`md5sum data/audit.db` = 钉值（MEASURED）；`make_scratch_db` 在复制**之前**拒
   `data/` 落点与 dest==source，测试断到"拒绝且没先把目录/文件造出来"（`test_hush_server.py:159-191`，
   跑过）；seeding/tamper 三道栅栏各有独立用例点名"是哪一道拦的"（findings `:2096/:2107/:2147/:2988-3014`）。
2. **白名单不是装饰**：投毒基环境 + 手抄注入键表 + 双哨兵 + `PROVE_*`，断**键集**而非仅覆写值
   （`test_hush_server.py:194-238`）；`.env` 现量 `WORKERS=2`（`grep -n "^WORKERS" .env`，MEASURED）与
   `app/main.py:300` 的 RuntimeError 引用逐行核中。
3. **拆场三态与"未验证≠通过"**：`port_listener_pids`/`process_table` 的 `None` 分支各有用例；
   `harvest_tree=False` 那条红证真构造了"非后代监听者"并断**没杀别人的 PID**
   （`test_hush_server.py:783-814`，跑过）；executor `teardown_clean` 文案禁"树"字（`test_hush_executor.py:326-345`）。
4. **反说谎两个方向**：`TransportError→BLOCKED / TimeoutExceeded→FAIL` 只由异常类型决定，且**非首次调用**
   各有可达性用例（findings `:1067-1140`）；没被试过的一律 BLOCKED 且**零请求**
   （j5 produced=0 不产 F-6、j6b 422 不产 F-5、j7 前置不齐 0 报告请求、serve-only 不驱动服务）；
   形状认不出点名形状、断言里明写"那条没发生过的病不许出现"（`:1657-1673`）。
5. **台账不说谎**：期望集从输入派生；吸收型回填在 4 种 argv 形状下都红（`test_no_argv_shape_may_absorb_an_undeclared_row`）；
   `check_ledger_complete` 不在期望集内、少一行必点名；C-1 的"两次调用"形状按字面断
   （`test_hush_executor.py:957-1009`）；closeout 里 103/104 的关系解释与代码 :340-341 对得上（ECHOED+核码）。
6. **档位≠覆盖率**：`_breadth_summary`（`:2924-2927`）原话印出"PASS 读不成 N 件事验证过"，并由
   `test_breadth_summary_reports_coverage_not_only_plan_row_counts` 双向钉数（注入的已知混合）。
7. **口令红线（机器侧）**：脱敏表来自 `handle.ephemeral_secrets`（命中计数=2 被断）、`repr` 无秘密、
   stdout/JSON 扫口令+`tok-*`、j6b 生成口令不回显用例、e2e 密码框**只比长度**（spec.ts:77-81）——全跑绿。
   `FAKE_ADMIN_PASSWORD="Hush@2026!unit"` 与哨兵口令均为故意假值（文件里自己登记了口径）。
8. **F-16 两条是形状判据不是注释 grep**：锚在 `global-teardown.ts:80` 的**代码行**上；
   判据自带反空真（找不到比较行就红）；可红性工件 `.superpowers/t9/f16_reachability.txt` 在盘且逻辑
   我读通（mut_f16 改的是跟踪文件，我不许跑——该演示为 **ECHOED**）；两条用例本体在 387 里 **MEASURED 绿**。
9. **严格 tsc**：按 tracked 台账行 `.superpowers/claims/hush.tsv:115` 里的命令原样重跑 5 支 e2e TS
   ⇒ **rc=0 零输出**（MEASURED；这同时兑现了"e2e TS 不在任何 tsconfig 内"的那条债的命令面）。
10. **app/ 侧被引坐标抽查全部命中**：`document.py:46/226-231/701/1177-1180`、`audit.py:390-404`、
    `findings.py:149/152-159/211-228`、`permissions.py:112`、`auth.py:167-174`、`audit_events.py:127/145-155/162`、
    `report_v2.py:403-408`、`report_gate.py:95`、`ai_service.py:629-648`、`database.py:219`、
    `audit_models.py:57`（AuditFinding 恰 14 列、AuditEvent :165-182 恰 12 列）、`bootstrap.py:101`、
    `response.py:15`、`startup.py:29`（且 `data/.startup_report` 确被 gitignore：`check-ignore` rc=0）、
    `middleware_setup.py:123-125`、`middleware/__init__.py:124`、`limiter.py:5`（MEASURED 逐行）。
11. **probe_unauth**：签名根本没有 token 参数；用例抓**真发出头**且 body 给 `{}`
    （`test_probe_unauth_sends_one_real_request_and_carries_no_authorization`，跑过）。
12. **R-H6/R-H7 口径**：`remove_scratch_dir` 全文件确只有一个调用点（grep 计数，MEASURED）；
    `teardown_clean` 的结论只覆盖直接 child，端口一半由 shutdown 内部复核 + globalTeardown 各自核 —— 与代码一致。

## 本约束下不能验的（列明，不推断）

- 一切"改坏必红"的**当场重跑**：`.superpowers/t7|t8|t9/*.py` 变异工具都会临时写跟踪文件（或起服务）——
  我只有读码 + 读工件（ECHOED）。
- `scripts/run_human_journey.py` 真跑（brief 明令禁止）：今天真跑的 42/30/32、F-25/F-26 实测形状、
  j7/j8 真读数一律 ECHOED（自 `.superpowers/t9/t9_closeout_journey.txt`）。
- Playwright e2e 真跑：默认钉 :8000（禁止起靶），且它经由 `--serve-only` 跑执行器；spec 里 M9 红证、
  teardown rc 通道的运行时行为只能 ECHOED。
- **真服务**的 login 401/404 响应体是否会回显请求口令：`login()` 把 `resp.text[:200]` 放进异常
  （`hush_client.py:166`）——假服务端里没有回显、异常文案里也没有，但真端点这条顺风车我没资格起服务去量；
  这是 residual risk，不是发现。
- POSIX 支（`process_table` 的 `ps` 分支、remove 的只读目录支）：docstring 自己声明"未实测"，本机只有
  Windows，照实不收结论。
- `<REDACTED-凭据值>` 当前是否仍是**生效**的 admin 凭据（需要读 `data/.generated_admin_password` 或与库哈希比对，
  口令值不该进我这份工件，未做）；msg_wiK 的"22 个文件/首次披露"计数属台账面，归复审 2。

**建议的处置顺序**（都在闭环内）：I-1 改文案一处；I-2 一个数字；I-3 三处坐标重钉（其中 `:2224` 是对外
印文，最要命）；I-4 一个测试名引用；I-5 一行脱敏（或按仓规把该红证换行重录）。M 族顺手即可。
