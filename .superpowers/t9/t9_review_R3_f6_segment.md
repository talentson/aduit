# T9 R3 —— HUSH Task 6 修复轮 F4 / F5 / F6 段独立复审

判定：**Needs fixes**（4 条 Important / 6 条 Minor）

复审对象：`f8a98ea`（F4）、`4b6ff31`（F5）、`95b5dc4`（F6）。判据面按 HEAD `ccd366b` 的代码与台账评。
这三条自己的论题是「台账不许印自己没量过的话」，所以下面每一条都落在同一问上：**这一行印出去的这句话，本轮有没有被算出来**。

作者身份声明：本报告是独立复审，不参与实现；除本文件外没有写任何仓库文件。7 条变异全部走
「读字节→改→跑→写回→比 md5」，末行证明还原；`data/audit.db` 全程未动。

---

## 0. 复算基线（全部我自己测的，不抄 agent 读数）

```
$ .venv/Scripts/python.exe -X utf8 -m pytest tests/test_hush_executor.py tests/test_human_journey_findings.py -q -p no:cacheprovider
rc=0
343 passed in 61.70s (0:01:01)
[N71 哨兵] CLEAN：D:\工作\audit\data\audit.db 会话首尾指纹一致（md5=e3bc3f69e50025fdcd4ce927bd4cdc18）
```
MEASURED

```
$ .venv/Scripts/python.exe -X utf8 -m pytest tests/test_hush_executor.py tests/test_human_journey_findings.py tests/test_hush_server.py tests/test_scripts_importable.py -q -p no:cacheprovider
rc=0
387 passed in 86.12s (0:01:26)
```
MEASURED —— 派发词里的「四文件 387 / rc=0」成立；这四支是该仓库里 import HUSH 三件套的全部测试文件
（`grep -rln "run_human_journey\|hush_client\|hush_server" tests/` 的读数）。**注意**：
`tests/test_hush_boot.py` / `tests/test_hush_ledger.py` 不存在，按派发词里那两个字面直接跑会得
`no tests ran`（我第一次就踩了，`rc` 还被 `tail` 吞成 0）。

```
$ git -c safe.directory='D:/工作/audit' log --oneline f8a98ea~1..95b5dc4 -- .superpowers/claims/ | wc -l
0
```
MEASURED —— **这三条提交一条台账行都没加、没改**（问题 5 的答案是「本段没有台账改动」）。
本段唯一相关的两行现测仍是 PASS：

```
$ grep -m1 "^t7-min-plan-rows" .superpowers/claims/hush.tsv
t7-min-plan-rows	grep -m1 "BREADTH_MIN_PLAN_ROWS = " scripts/run_human_journey.py
$ grep -m1 "BREADTH_MIN_PLAN_ROWS = " scripts/run_human_journey.py
BREADTH_MIN_PLAN_ROWS = 42
```
MEASURED —— 该行仍指向可执行常量、且 F4 确实没动地板值（与 F4 消息「地板值按 R-H38 继续写死」一致）。

---

## 1. Important

### I-1 `:ui_source` 的 404 判词断言了一句这条台账**量到了反面**的话（F6 item 2 新引入）

F6 把「429 = …，404 = …」两句一起写的问题改成按状态码选一句，新写的 404 那一支是
`scripts/run_human_journey.py:2648`：

```
"404 = 活的 openapi 里没有这一条路径" if status == 404 else
```

这一句是关于**活的 openapi** 的断言，而 `breadth_ui_source` 从头到尾没碰过 openapi；更糟的是
生产里唯一那个调用点（`:2582` 的 `hits[0][1]`）按构造**只可能**交进一条**在** openapi GET 集里的路径
（`:2345` `hits = sorted((p for p in ui_paths if "${" not in p and p in get_paths)`）。现测：

```
$ md5sum data/audit.db && .venv/Scripts/python.exe -X utf8 "C:\Users\admin\AppData\Local\Temp\r3_reach.py" && md5sum data/audit.db
e3bc3f69e50025fdcd4ce927bd4cdc18 *data/audit.db
ui_source rows that actually click: 2
  breadth:/api/v1/cases:ui_source
    clicks GET /api/v1/cases/  ->  in live openapi GET set = True
  breadth:/api/v1/projects:ui_source
    clicks GET /api/v1/projects/  ->  in live openapi GET set = True
violations (clicked path NOT in openapi): 0
e3bc3f69e50025fdcd4ce927bd4cdc18 *data/audit.db
```
MEASURED —— 违规数 0。于是真跑里只要有一行 `:ui_source` 拿到 404，台账就印一句被同一次跑的
plan 直接否证的话；而那一种 404 恰恰是值得追的形状（前缀/尾斜杠/router 挂法不一致），这句话把它
归成了「openapi 里根本没有」= 不用负责。

判据抓不住这件事。`tests/test_human_journey_findings.py:4572` 用假服务端交进
`"/api/v1/projects/nope"` —— 一个生产调用点永远交不进来的输入；而对 *内容* 的约束只有
`assert "404" in four_oh_four.detail` 和 `assert "429" not in four_oh_four.detail`，前者由该行第一句
`GET {path} → HTTP {status}` 里那两个数字直接满足。把整句换成任何别的谎：

```
$ # M1：把 "404 = 活的 openapi 里没有这一条路径" 改成 "404 = 这一查读到了 3 行真实数据"
[M1 404-gloss-claim] mutated md5=f81f52c5cdf086ca890f3b3d24c2d18c
[M1 404-gloss-claim] rc=0 :: ======================= 343 passed in 61.76s (0:01:01) ========================
[M1 404-gloss-claim] restored md5=5b4e08b0c6edee8020b6c47cbb8b3036 一致=True
```
MEASURED —— 343 全绿。该行的 404 解释**内容不受任何约束**。
可达性：两份 tracked 整跑里 `HTTP 404` 出现 0 次（`grep -c "HTTP 404" .superpowers/t9/t9_final_journey.txt` → 0），
所以这是「假服务端覆盖、真跑未走到」的潜伏文案，不是今天的错账 —— 但它一发生就是错账。
改法：404 那一支只说自己量到的（`HTTP 404 而这一条路径在本轮 plan 的 openapi GET 集里`），
要断言 openapi 里有没有，就把 `path in get_paths` 传进来。

### I-2 POST-only 那一族 31 条点名里，被依赖的那半句从没被量过（F4/F5/F6 漏抓）

`scripts/run_human_journey.py:2358-2359` 每轮把这些句子印进台账：

```
f"前端调 {path}，活的 openapi 里有这一条路径、声明的方法只有 {verbs}、没有 GET"
f" —— 前端就是按 {verbs} 调它的，方法点对了就点得动，**这一条不是 openapi 缺东西**"
```

第一句是量到的（`methods_by_path` 来自活的 openapi）。第二句的两半都不是：
「前端就是按 `POST` 调它」断的是**前端**用了哪个方法，而前端那张表压根不记方法 ——
派生正则只有一个捕获组、只留路径：

```
$ .venv/Scripts/python.exe -X utf8 -c "... jh._FRONTEND_CALL_RE.groups ... findall ..."
capture groups in _FRONTEND_CALL_RE = 1
"api.get('/api/v1/x/')" -> findall ['/api/v1/x/']
"api.post('/api/v1/documents/parse')" -> findall ['/api/v1/documents/parse']
frontend_api_routes returns <class 'tuple'> of 150 entries; sample: ('/api/v1/admin/api-keys', ...)
```
MEASURED —— `get` 与 `post` 在派生里塌成同一个东西。再把纯函数按生产形状喂一次：

```
$ .venv/Scripts/python.exe -X utf8 -c "... jh._breadth_ui_requests('/api/v1/x', ['/api/v1/x'], set(), {'/api/v1/x'}, {'/api/v1/x': ('POST',)}) ..."
('GAP', '前端调 /api/v1/x，活的 openapi 里有这一条路径、声明的方法只有 POST、没有 GET —— 前端就是按 POST 调它的，方法点对了就点得动，**这一条不是 openapi 缺东西**')
input carried a verb anywhere? False
```
MEASURED —— 输入侧一个方法都没有，输出侧断言了方法。所以「前端其实在用 GET 调一条只有 POST 的路径」
这一族真缺陷，会被这句洗成「不是 openapi 缺东西」。而「方法点对了就点得动」是对一次**刻意不点**的
点击的结果预测（正因为点不动这行才是 BLOCKED）。
规模（tracked 整跑现测）：

```
$ grep -o "前端就是按" .superpowers/t9/t9_final_journey.txt | wc -l ; grep -c "前端就是按" .superpowers/t9/t9_final_journey.txt
31
10
$ grep -o "声明的方法只有" .superpowers/t9/t9_final_journey.txt | wc -l
31
```
MEASURED —— 31 处 / 10 行。F6 消息把这一族算作「另 31 条只印事实」，其中 31 条都在印一句没量过的归因。
判据只钉字面不钉真值：`grep -rn "前端就是按\|点得动" tests/*.py` 无命中（MEASURED），
`test_ui_gap_causes_are_separated_only_an_absent_path_is_a_lead` 断的是 `"POST" in post_only[0] and "没有 GET" in post_only[0]`。
改法：要么让 `_FRONTEND_CALL_RE` 把动词也捕获（那句就变成量到的），要么把话收到只说 openapi 侧：
「前端调过这一条路径（本轮派生未记录调用方法），活的 openapi 里它只声明了 POST」。

### I-3 每 IP 限流归因里，F6 亲手重写的那句话仍然断言两件没量的事

`scripts/run_human_journey.py:2243-2244`（F6 item 4 正是改这一句）：

```
"RateLimiterMiddleware），不是这一域的端点坏了：HUSH 自己这一趟的请求总数超过那个阈值，"
" 而它们全落在同一个 60 秒窗口里 —— 把 429 读成『这个域读不出来』就是 R-H20 点名的那种误归因；"
```

两件事都没被算：
- 请求总数： shipped 代码里没有任何计数器 ——
  `grep -nE "counter|request_count|len\(self\.requests\)|total_requests" scripts/hush_client.py scripts/run_human_journey.py` → rc=1（MEASURED，无命中）。
- 「同一个 60 秒窗口」：`hush_client.py` 只在 `:110/:117` 量单次耗时，执行器只量各相 `elapsed`
  （`grep -n "time.monotonic()" scripts/run_human_journey.py` 的读数），没有任何一处记录请求落点时刻；
  而产品侧那把闸的实现是**按 IP 存时间戳、剪掉 `now - window_seconds` 之外的**
  （`app/middleware/__init__.py:184` `def _gc_expired(self, now: float) -> None:`，`:191` `cutoff = now - self.window_seconds`，MEASURED），滑动日志里根本没有「同一个窗口」这个对象。
  今天的跑确实 <60s（tracked 整跑：`用时 4.9s` / 总 `用时 12.2s`），所以它 presently 不假；
  但它是**每行都印**的常量，而 breadth 预算是 20 分钟（`TIMEBOX`），跑慢了这句话就逐行变假。

判据结构上抓不到：唯一的守卫把自己绑在常量本身上 —— `tests/test_human_journey_findings.py:3978`
`assert jh.BREADTH_LIMITER_ATTRIBUTION in row.detail`。改内容 = 改常量 = 断言照样绿。实测：

```
$ # M6：把 " 而它们全落在同一个 60 秒窗口里 ..." 换成 " 而它们有一半落在窗口之外 ..."
[M6 limiter-window-clause-rewritten] mutated md5=562e591318ba25f11947bfe32f1792c4
[M6 limiter-window-clause-rewritten] rc=0 :: ======================= 343 passed in 61.55s (0:01:01) ========================
[M6 limiter-window-clause-rewritten] restored md5=5b4e08b0c6edee8020b6c47cbb8b3036 一致=True
```
MEASURED —— 全绿。改法：把该句拆成量到的（`本轮 breadth 相用时 {elapsed:.1f}s < 60s，阈值 {limit}`），
或干脆只说「429 由 `RateLimiterMiddleware` 给出（每 IP 滑动窗口，出处 `app/middleware/__init__.py:124`）」。

### I-4 F5 的崩溃行**印**了一句它做不到的话，并且把 `breadth_summary` 一起吞了

`scripts/run_human_journey.py:3341` 印进台账的 hint 原文（F5 消息与 `_run_breadth_phase` 的 docstring 同句）：

```
"这一行**故意**不在声明面里：让台账红两次（未登记 + 少产出），"
```

实测崩溃路径（`breadth_names` 被 except 折成 `()`、`breadth_running=False`、`skip=not breadth_running`）：

```
$ .venv/Scripts/python.exe -X utf8 "C:\Users\admin\AppData\Local\Temp\r3_crashpath.py"
crash-path expectation names        : ['boot_server', 'j1_login_two_roles', 'j2_project_write_then_read', 'teardown_clean', 'teardown_scratch_removed', 'teardown_no_repo_writes']
  any name startswith 'breadth'     : False
  breadth_summary in expectation  : False
normal/refusal-path expectation     : ['boot_server', 'j1_login_two_roles', 'j2_project_write_then_read', 'breadth:a:read', 'breadth_summary', 'teardown_clean', ...]
  breadth_summary in expectation  : True
self-check detail                   : 期望 6 项（从输入派生）；实发 7 项；未登记 ['breadth_plan_crashed(派生用表时执行器自己炸了)']
missing (少产出)                    : []
extra   (未登记)                    : ['breadth_plan_crashed(派生用表时执行器自己炸了)']
```
MEASURED —— `missing` 恒空：期望集就是从那次炸掉的名字集算的，所以「少产出」在这条路上**结构上不可能**，
只红一次。这句话是从 `breadth_crashed` 那一路抄来的，那一路确实两次都红（plan 名字已在期望集里）。
比措辞更要紧的是第二行读数：`breadth_summary` 既不声明也不产出，于是
`build_breadth_plan` docstring（`:2956`）那句「那一行**恒产出**（成功时是小计、读不到 openapi 时是 BLOCKED）」
在这第三条分支上是假的，而 R-H18.2 的地板判定（`routes_count=0` → FAIL）恰好在这里消失 ——
「执行器自己炸了」这一族反而比「openapi 读不到」安静。台账那行的名字本身就叫
`check_ledger_complete(项数不许变少)`（tracked 整跑第 300 行），而这里项数从 103 掉到 6 不被报出。
判据还把这个行为钉住了：`tests/test_hush_executor.py:1622`（`test_main_survives_a_crash_while_deriving_the_breadth_plan`）
第 `:1654` 行 `assert jh.BREADTH_SUMMARY not in ledger_line, ledger_line`（F5 自写）。
改法：except 分支里 `breadth_names = (BREADTH_SUMMARY,)`（与 refusal 支同形），让 floor FAIL 行照样产出，
并把那句 hint 改成实测形状（「未登记 1 项；巡检 0 行」）。

---

## 2. Minor

**M-1 印进台账的写死计数「16 行」**（`:2753`，每个 read-429 行的 hint）：
`"只看到『带合法 token 却拿 HTTP 429』这一半，把 16 行同因读成 16 个端点的病"` —— 没有任何代码算过
read 相的 429 行数（`_breadth_summary` 只算合计 `throttled`）。今天它**恰好**对（tracked 整跑
`grep -E ":read " | grep -c "HTTP 429"` → 16；unauth_write → 15；ui_source → 9），因此看起来像量过的。
```
$ # M7：把 16 改成 999
[M7 hardcoded-16-row-count-changed] rc=0 :: 343 passed in 61.57s (0:01:01)
[M7 hardcoded-16-row-count-changed] restored md5=5b4e08b0c6edee8020b6c47cbb8b3036 一致=True
```
MEASURED —— 全绿。属 F6 item 4 同一族（每行都印的、会自我过期的句子），F6 清了「本轮」三处，这一处留了。

**M-2 第三种状态码的解释一句判据都没有**（`:2649` `f"HTTP {status} = 既不是 200 也不是 5xx 的另一个形状"`）：
```
$ # M2：把它换成 "HTTP {status} = 被限流闸挡在门外"
[M2 fallback-gloss-claim] rc=0 :: 343 passed in 61.55s (0:01:01)
[M2 fallback-gloss-claim] restored md5=5b4e08b0c6edee8020b6c47cbb8b3036 一致=True
```
MEASURED —— 全绿，而且这句正好把 422/405 的行贴进限流族 = F6 item 2 想根除的那个口径错。
`grep -rn "既不是 200 也不是 5xx" tests/*.py` 无命中。

**M-3 F6 item 5 修的那句「body 给空对象」现在有两张表，且能静默漂回去**：
`_breadth_command`（`:2265`）里的 `{"GET", "HEAD", "DELETE"}` 是 `hush_client.probe_unauth`
（`scripts/hush_client.py:154-155`，原文两行：`if method.upper() not in {"GET", "HEAD", "DELETE"}:` /
`            kw["json"] = {}`；`:153` 是 `kw: dict[str, Any] = {}`，所以 F6 消息引的 `:153-155` 这个区间对得上）
的第二份副本 —— 与 F5 item 3 刚删掉的测试侧镜像同族。F6 申报「这一条没有判据」是诚实的，规模如下：
```
$ # M3：把 _breadth_command 的集合改成 {"GET", "HEAD"}（DELETE 行于是宣称空 body，而客户端不发）
[M3 command-body-claim-revert] rc=0 :: 343 passed in 62.39s (0:01:02)
[M3 command-body-claim-revert] restored md5=5b4e08b0c6edee8020b6c47cbb8b3036 一致=True
```
MEASURED —— 把 F6 的修正整条撤回，零条测试红。

**M-4 F5 消息与 diff 不符（入参类型）**：消息写「这条同时把 `planned_names(breadth_ran=…)` 的入参类型
从 set 收成 tuple」；`git show 4b6ff31` 的实际改动是
`breadth_ran: set[str] | tuple[str, ...] | list[str] | None = None` —— 由 2 元**放宽**到 3 元，
且 `_breadth_display_order` 里 `sorted()` 的 set 分支照旧（MEASURED，diff 原文）。真正「收成 tuple」的是
**调用方** `main()`，不是签名。

**M-5 F6 消息的文件数与可见性**：末句「只 add 我自己的三个文件」，实测
```
$ git -c safe.directory='D:/工作/audit' show --numstat --format='' 95b5dc4
27	15	scripts/run_human_journey.py
57	2	tests/test_human_journey_findings.py
```
MEASURED —— 2 个文件。消息里「报告侧同时补三处」（§5.5 新写、§5.1 更正、§10.2/§10.3 改口）落在
gitignored 的 `.superpowers/sdd/**` 里，**提交里一件都找不到**；同段的工件（`t6fix_gate.txt` 等）
在 `.superpowers/tmp/`（也 gitignored，盘上确有，属 ECHOED 而非 repo 证据）。F5 那条「三个文件」则对得上（3）。

**M-6 地板的「形状面」钉的是拼写不是行为**（`tests/test_human_journey_findings.py:4480`
`assert ">= len(live_plan)" not in floor_source`）：把上界改写成 `len(live_plan) <= 2 * jh.BREADTH_MIN_PLAN_ROWS`
就绕过它，而 R-H38 要消灭的那件 chore（产品长一个域→套件红）随之回来。语义面用的是合成 plan，
不覆盖这条常数自证。低危但同族。

---

## 3. 查过且成立

1. **F6 item 1（3xx 的 body）**：`:2854` `body_said = "body 为空" if not text.strip() else f"body 是 {text[:120]!r}"`
   —— `text` 是 `probe_unauth` 真读回来的（`scripts/hush_client.py:158` `return resp.status_code, resp.text[:2000]`），
   两面判据各钉一次（`test_breadth_redirect_row_only_says_what_it_read`，含 `MOVED-BODY-MARKER`）。**HOLDS**。
   （旁注：台账正文不过 `_scrub` —— `_scrub` 唯一消费者是 `_log_tail`（`:150`，MEASURED）；此处 body 来自无凭据请求，暂不构成泄露面。）
2. **地板仍然有牙，两个方向都咬**：
   `M4 floor=1` → `2 failed, 341 passed`（`test_breadth_floor_is_a_lower_bound_only…` + `test_main_breadth_below_the_floor_is_a_fail_row`）；
   `M5 floor=84`（改成今天实测的数）→ `5 failed, 338 passed`。MEASURED —— 「调成今日数」并不会悄悄绿。
   F4 摘掉的那一半确按消息摘的：`tests/test_human_journey_findings.py:4232` 现在只剩
   `assert jh.BREADTH_MIN_PLAN_ROWS <= len(live_plan), (jh.BREADTH_MIN_PLAN_ROWS, len(live_plan))`。
3. **F4 的标签修正真落到输出**：HEAD 整跑里 `读查（§6.1）` 6 次、旧形状 `read的响应` 0 次
   （`grep -c` 返回 0 且 rc=1，按规矩读 rc）。与 F4 消息「本轮真跑有 6 行」同数。
4. **F4 的 307 分档**：档位表确实补了一整支（`tests/test_human_journey_findings.py:3823`，
   `(307, jh.CHECK_BLOCKED, ("重定向", "没有可判的形状"), ("不是 JSON", "§6.2 要的正是这一档"))` + ids 里的 `307 重定向`）；
   反向那支（401 回 HTML 仍 FAIL）由 `:3843 test_breadth_unauth_refused_but_unreadably_is_fail` 钉着；
   「共用表还有三个更早的调用方」经核为 3（`grep -rn "_rejection_verdict(" scripts/` 共 8 处，其中 `:1303/:1499/:1946` 早于 Task 6）。
5. **F5 item 2（顺序）成立且有牙**：`run_breadth` 按 plan 顺序 `rows.append`（`:2146-2162`），
   `_breadth_display_order` 只对 set 退字典序，`main()` 传保序元组（`:3351`）；判据两面
   （接线面比对用例自己重算的 `breadth_plan()` 序列 + 纯函数面不许重排），且
   `test_main_asks_planned_names_for_the_expectation` 第三参数从 `set(...)` 换成 `tuple(...)` 是变严。
   台账里并没有印「顺序 = 点击顺序」这句话（只在 docstring/消息里），所以不构成 I 族。
6. **F5 item 3（测试侧镜像删干净）**：`_live_routes` 现在把 `create_app().openapi()` 经 MockTransport
   交回被测 `JourneyClient.openapi_paths()`；全仓方法白名单只剩一处
   （`grep -rn '"GET", "POST", "PUT", "PATCH", "DELETE"' tests/*.py scripts/*.py` → 只有 `scripts/hush_client.py:228`）。
   「不起服务、不碰 data/audit.db」由 N71 哨兵在同一批 pytest 会话里证明（CLEAN，md5 同上）。
   它「不配新判据」的申报与代码相符。
7. **F6 item 4 的清史**：`grep -n "本轮不修\|本轮把它\|本轮没加戏" scripts/run_human_journey.py` 只剩
   `:2222` 一条注释（不印）；整跑输出里 `本轮不修\|本轮没加戏` 0 次（rc=1）。**HOLDS**（但见 M-1 同族残留）。
8. **F6 消息的数自己复算得出**：tracked `.superpowers/evidence/t6fix_f6_cli.txt` →
   `breadth:` 84 行、`缺陷线索` 13 次 / 9 行、`期望 103 项（从输入派生）；实发 103 项`、
   `小计: PASS=42 FAIL=30 BLOCKED=32` —— 四个数与消息逐字一致（MEASURED）。
9. **消息里的三处代码引用都对得上现值**：`app/core/config.py:329 rate_limit_requests: int = 60`、
   `app/core/middleware_setup.py:125 window_seconds=60`、`app/middleware/__init__.py:124 class RateLimiterMiddleware`；
   「每 IP」亦属实（`self._requests` 按 ip 键、`_gc_expired` 按 `now - window_seconds` 剪）。
   注意 `:328`→`:329` 的更正是**本段之后**的提交做的（HEAD 整跑头注自己写明），不是 F6。
10. **判据条数与门禁算术**：F4 新增 4 个 `def test_` + 1 支参数化（333+4+1=338 与消息同）；
    F6 新增 2 个（340+2=342 与消息同）；F5 新增 2 个（与 338→340 同）。MEASURED via
    `git show <sha> | grep -c "^+def test_"`。
11. **F5 item 1 的「不吞台账」本体是成立的**：`test_main_survives_a_crash_while_deriving_the_breadth_plan`
    注入点在 `build_breadth_plan` 边界，把 `except Exception` 摘掉就让 `ValueError` 冒出 `main([])` → 该条红；
    「没有用表就一个巡检请求都不点」也真（`skip=not breadth_running`）。缺陷只在它**顺带**印/说的那句（I-4）。

---

## 4. 无法核实

1. **`:ui_source` 拿到 404 的形状、以及无鉴权写被 3xx 重定向的形状**，在任何 tracked 整跑里都没发生过
   （`HTTP 404` 与 `重定向` 均 0 次）。要判它们在真产品上到底印什么，需要一个能让
   openapi 里存在的路径回 404 的服务（或一条会重定向的未授权写）—— 我没有造，也不许跑
   `scripts/run_human_journey.py`。I-1 的结论只到「印出去的话与 plan 的量算互相矛盾」这一层。
2. **F4/F5 红先工件与变异台账的读数**（`t6fix_f4_red2.txt`、`t6fix_f{1..5}_mutations.txt`）：
   文件确在 `.superpowers/tmp/`（gitignored，本机可见），但其内数字属 **ECHOED**，我没有复跑其中任何一条；
   本报告的 7 条（M1–M7）是我自己跑的，与它们的 G1–G5 / H1–H2 / D/E2/E4 编号不对应。
3. **F5 item 4 的 R-H40 复算**（`_boot_scrub_secrets` 变异 → `2 failed, 3 passed`）：要证它得再动
   `scripts/run_human_journey.py` 的 boot 段并跑 Task 5 那族用例，超出本段代码面，未做。
4. **`.superpowers/sdd/**`（task-6-report.md / task-6-review-fix1.md）**：按派发词作为上下文读、
   不作为仓库证据引用；`task-6-review-fix1.md` 里对 Minor 10/11/12/13/14/16 的 ADDRESSED 判定是
   上一位复审者自述，我没有据以减免任何一条。
5. **本轮 429 是否真的「阈值以上才拒」**：需要把请求总数与阈值一起量出来（I-3 说无计数器），
   真跑 `用时` 只有 4.9s，我没有制造更慢的跑来检验那句话何时变假。

---

## 5. 变异台账（本报告自跑，7 条）

同一台机器、同一个驱动（`C:\Users\admin\AppData\Local\Temp\r3_mutations.py` / `r3_mutations2.py`）：
读 `scripts/run_human_journey.py` 原字节 → 单点替换（锚点出现次数必须恰为 1）→ 跑
`pytest tests/test_human_journey_findings.py tests/test_hush_executor.py -q -p no:cacheprovider`
→ 写回原字节 → 比 md5。基线与还原读数：

```
[baseline] run_human_journey.py md5=5b4e08b0c6edee8020b6c47cbb8b3036
[clean] rc=0 :: 343 passed in 61.57s
[M1 404-gloss-claim]                rc=0 :: 343 passed   | restored 5b4e08b0… 一致=True
[M2 fallback-gloss-claim]           rc=0 :: 343 passed   | restored 5b4e08b0… 一致=True
[M3 command-body-claim-revert]      rc=0 :: 343 passed   | restored 5b4e08b0… 一致=True
[M4 floor-lowered-to-1]             rc=1 :: 2 failed, 341 passed | restored 5b4e08b0… 一致=True
[M5 floor-tuned-to-todays-measure]  rc=1 :: 5 failed, 338 passed | restored 5b4e08b0… 一致=True
[M6 limiter-window-clause-rewritten] rc=0 :: 343 passed  | restored 5b4e08b0… 一致=True
[M7 hardcoded-16-row-count-changed]  rc=0 :: 343 passed  | restored 5b4e08b0… 一致=True
[final] md5=5b4e08b0c6edee8020b6c47cbb8b3036 一致=True
```
MEASURED

收尾自检（证明没有留下任何 tracked 改动、没碰并发会话那五件）：

```
$ git -c safe.directory='D:/工作/audit' status --porcelain -- scripts/run_human_journey.py scripts/hush_client.py tests/test_human_journey_findings.py tests/test_hush_executor.py
（无输出）
$ md5sum scripts/run_human_journey.py tests/test_human_journey_findings.py
5b4e08b0c6edee8020b6c47cbb8b3036 *scripts/run_human_journey.py
e2884ddc751360e72d06035af4b0cdb2 *tests/test_human_journey_findings.py
$ git -c safe.directory='D:/工作/audit' diff --name-only -- scripts/ tests/
scripts/ci_local.py
tests/test_audit_chain.py
$ md5sum data/audit.db
e3bc3f69e50025fdcd4ce927bd4cdc18 *data/audit.db
```
MEASURED —— 工作树里 `scripts/`+`tests/` 的脏文件仍只有并发会话那两支（不是我造成的）。
