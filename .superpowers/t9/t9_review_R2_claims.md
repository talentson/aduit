# T9 独立复审 —— Reviewer 2（ Claims：文档 / 提交消息断言 /  claim 台账）

审查范围：`f149b53..HEAD`。
`git -c safe.directory='D:/工作/audit' rev-list --count f149b53..HEAD` → **82**（MEASURED），
`git -c safe.directory='D:/工作/audit' rev-parse --short HEAD` → **79d9731**（MEASURED）。
两个数与控制器给的一致。本报告只做静态读与只读命令：未跑 pytest / 旅程 / `start.bat` / Playwright / 端口探测，
`claims-check.sh` 只以不带 `--update` 的方式跑过。

## 结论（一句话）

**Needs fixes** —— 台账 114 行全绿、四类账的**改前**分解与**改后**工作树侧全部加得回去，
但 5 条已发布的读数/断言在它们自己引用的那棵树或那份工件上已经不成立（I-1…I-5），
外加台账正文里留着一句与本行相反的注释（I-6）。

---

## Important

### I-1｜"10 个取证工件已原样复制进 **tracked** 的 `.superpowers/evidence/`"不成立 —— 只有 6 个进得了 index，4 条台账行仍然读 git-ignored 的文件

`docs/OPERATIONS.md:315-318`（§0.7）写的是：

> 现在的处置是完整的：那 12 行引用的 10 个工件已**原样复制**进 tracked 的 `.superpowers/evidence/` … 12 行全部重指向

提交 `d01f95f` 的标题与 I-5 条目把同一句话作为"台账可移植性做成了仪器"交付。实测：

```
$ git -c safe.directory='D:/工作/audit' ls-files .superpowers/evidence | wc -l
6
$ ls .superpowers/evidence/ | wc -l
11
```
（MEASURED：目录里 11 个文件，进 index 的只有 6 个。）

```
$ git -c safe.directory='D:/工作/audit' show --stat --format='%h %s' d01f95f | grep evidence/
 .superpowers/evidence/cli_t5_close3.txt         |  50 ++++
 .superpowers/evidence/cli_t5_fix4.txt           |  50 ++++
 .superpowers/evidence/t6_controller_verify3.txt | 303 +++++++++++++++++++++++
 .superpowers/evidence/t6fix_f6_cli.txt          | 303 +++++++++++++++++++++++
 .superpowers/evidence/t6fix_gate.txt            |  19 ++
 .superpowers/evidence/t7fix3_gate_journey.txt   | 304 ++++++++++++++++++++++++
```
（MEASURED：`d01f95f` 只 add 了 6 个 `.txt`，没有任何 `.log`。）

```
$ git -c safe.directory='D:/工作/audit' check-ignore -v .superpowers/evidence/t7_T2_playwright.log .superpowers/evidence/t7_mutation_ledger_fix1.log
.gitignore:59:*.log       .superpowers/evidence/t7_T2_playwright.log
.gitignore:59:*.log       .superpowers/evidence/t7_mutation_ledger_fix1.log
$ grep -nE "\.superpowers/evidence/[^ ]*\.log" .superpowers/claims/hush.tsv
98:t7f-t2-log-exists  ls .superpowers/evidence/t7_T2_playwright.log 2>/dev/null | wc -l
99:t7f-m6-ledger-run  grep -m1 "汇总：" .superpowers/evidence/t7_mutation_ledger_fix1.log
101:t7f-m7c-red-line  grep -m1 "audit-journey.spec.ts:107" .superpowers/evidence/t7_mut_M7c_playwright.log
102:t7f-m7d-red-line  grep -m1 "audit-journey.spec.ts:109" .superpowers/evidence/t7_mut_M7d_playwright.log
```
（MEASURED：`.gitignore:59` 的 `*.log` 屏蔽了 4 个工件，而**重指向之后这 4 条台账行仍然指它们**。）

后果按行分两种，而且都不是"漂"：`t7f-m6-ledger-run` / `t7f-m7c-red-line` / `t7f-m7d-red-line` 在新克隆上是
`ERROR/ORPHAN`（没有文件可读）；`t7f-t2-log-exists` 更糟 —— 它的命令是 `ls … 2>/dev/null | wc -l`，
文件不在时**正常退出并输出 0**，钉的是 1，于是报成一次普通的 DRIFT，把"证据不存在"降格成"值变了"。
回防行按目录名黑名单判，结构上看不见这条：

```
$ grep -v '^#' .superpowers/claims/hush.tsv | grep -cE "\.superpowers/(tmp|sdd)/"
0
```
（MEASURED：`t9-ledger-no-ignored-paths` = 0 —— 它测的确实是"没有行读 tmp/ 或 sdd/"，这句注释是真的；
不真的是上一句"10 个工件已进 tracked"。）
`docs/OPERATIONS.md` 全文对 `*.log` 这条 ignore 规则只字未提（`grep -n '\*\.log' docs/OPERATIONS.md` 无输出，MEASURED）。

修法：要么把 4 行改指可重跑的 tracked 工件/脚本，要么把这 4 个文件改名成 `.txt` 并重新 `--update`，
并把 `t9-ledger-no-ignored-paths` 从"目录名黑名单"换成真判 ignore（`git check-ignore` 的 cp936 顾虑可以用
`-c safe.directory` 走 env 注入而不是命令行，见 `local-windows-exec` 的 `GIT_CONFIG_*` 写法）。

### I-2｜§0.7 的"执行后的现量"表在 HEAD 已经不闭合，而且这一对数没有树标签

`docs/OPERATIONS.md:390-391` 与 `:408` 都写着 tracked 当前钉值 **20 文件 / 30 行**、`:393` 写 `.superpowers/` 占 **13 个 / 18 行**
（原始出处 `.superpowers/t8/t8_decA_spread.txt` "最终（本提交落定后，2026-10-23 13:2x）"）。现量：

```
$ git -c safe.directory='D:/工作/audit' grep -c -F "e3bc3f69e50025fdcd4ce927bd4cdc18" HEAD -- . | awk -F: '{f++; s+=$3} END {print f" files / "s" lines"}'
21 files / 31 lines
$ git -c safe.directory='D:/工作/audit' grep -c -F "e3bc…(全值)" HEAD -- .superpowers | …
14 files / 19 lines
$ … 38 files / 46 lines        # 作废值，与文中一致
```
（MEASURED：新值 21/31 与 14/19；旧值 38/46 与文中一致。）

逐次定位增长发生在哪一条提交：

```
d01f95f  tracked-NEW: 20 files / 30 lines   .superpowers-NEW: 13 files / 18 lines
ea5c04b  tracked-NEW: 21 files / 31 lines   .superpowers-NEW: 14 files / 19 lines
79d9731  tracked-NEW: 21 files / 31 lines   .superpowers-NEW: 14 files / 19 lines
$ git -c safe.directory='D:/工作/audit' grep -l -F "<新值>" HEAD -- .superpowers | tail -1
HEAD:.superpowers/t9/t9_f16_gate.txt
```
（MEASURED：多出来的 1 文件 1 行 = `ea5c04b` 的四文件门禁日志自己印了一遍全值 —— 正是 §0.7 与
`t8_decA_spread.txt` 同日第三次写下的那个机制。）

性质：这不是"数写错"，而是**这一对数从来没写它在哪个 commit 上量的**，而同节另一对（42/57）明确写了
"在 `5433b09` 上可以一字不差重测"。§0.7 的免责声明（`:325-327`）只覆盖改前那两行代码块，覆盖不到执行后这张表，
所以 HEAD 的读者拿到的是一句现在时的事实，且已经过期两轮。

### I-3｜A 类那两处"活断言"的行号，是被写下这条更正的那一次提交自己挪走的

`docs/OPERATIONS.md:340`（§0.7 A 类行）称活码在
`scripts/hush_server.py:65` 与 **`tests/test_hush_server.py:124`（字面量比对）**，
另有 **`test_hush_server.py:655`** "拿 `data/audit.db` 真 md5 与常量比"；
同一对行号也写在 `tests/test_human_journey_findings.py:4596` 与提交 `ef8448c` 的消息里。现量：

```
$ grep -n "DEV_DB_EXPECTED_MD5\|<新值>" tests/test_hush_server.py
137:    assert hush.DEV_DB_EXPECTED_MD5 == "e3bc3f69e50025fdcd4ce927bd4cdc18"
138:    assert len(hush.DEV_DB_EXPECTED_MD5) == 32
668:    assert main[5] == hush.DEV_DB_EXPECTED_MD5, f"原件 md5 与钉住的好值不符：{main[5]}"
$ sed -n '124p;655p' tests/test_hush_server.py
124| "DEFAULT_ADMIN_PASSWORD": "poison-not-a-real-password",
655|     gone = hush.fingerprint_drift(hush.db_family_fingerprint(fake), hush.db_family_fingerprint(fake))
$ git -c safe.directory='D:/工作/audit' show ef8448c:tests/test_hush_server.py | awk 'NR==124||NR==655{printf "%d| %s\n", NR, $0}'
124|     assert hush.DEV_DB_EXPECTED_MD5 == "e3bc3f69e50025fdcd4ce927bd4cdc18"
655|     assert main[5] == hush.DEV_DB_EXPECTED_MD5, f"原件 md5 与钉住的好值不符：{main[5]}"
$ git -c safe.directory='D:/工作/audit' diff --stat ef8448c..HEAD -- tests/test_hush_server.py
 tests/test_hush_server.py | 17 +++++++++++++++--   (15 insertions, 2 deletions)
```
（MEASURED：行号在 `ef8448c` 上是对的；`d01f95f`（F-15 守卫重写，同文件 +15 行）把它们推到 137/668，
而 `d01f95f` 与 HEAD 的文档仍写 124/655。`:655` 现在落在一条**自比对的假库指纹**断言上，
描述与句子恰好相反 —— 读的人会以为那条是原件库锚点。）
这是复审 `t8_review_decA.md` I-1（"引用行号的那次提交自己让行号失效"）在同一条链上的第二次兑现，
而且发生在写下"行号只在引用它的那次提交里成立"这句规矩的那一轮。A 类的**计数**（2 行字面量 + 1 条注释 = 3）不受影响，
受影响的是一句被当作"改锚会红在哪里"的操作指引。

### I-4｜§0.1 第 5 条那三个"现量"与它点名的 tracked 工件不一致

`docs/OPERATIONS.md:89-91`：

> 判别式 `.superpowers/t8/wiK_pip_guard.py`（探针跑的是判据本体，不是抄一份）现量：**10** 种执行形状全部抓到、6 种非执行形状零误伤、`start.bat` 本体 0 命中；比第一轮那版（行首锚）多抓 **6** 种、比第二轮那版（整行豁免）多抓 **5** 种，`wiK_rc=0`

它引用的读数工件（`.superpowers/t8/t8_wiK_probe.txt`，tracked，`415f9d6` 落库）现量：

```
$ sed -n '/必须抓到/,/^$/p' .superpowers/t8/t8_wiK_probe.txt | grep -c "\[OK \]"
11
$ grep "多抓到" .superpowers/t8/t8_wiK_probe.txt
=== 比第一轮那版多抓到 7 种；比第二轮那版多抓到 6 种
$ sed -n '/不许误伤/,/^$/p' .superpowers/t8/t8_wiK_probe.txt | grep -c "\[OK \]"
6
$ grep "wiK_rc" .superpowers/t8/t8_wiK_probe.txt
wiK_rc=0
$ bash C:/Users/admin/.qoder-cn/skills/evidence-grade-report/scripts/claims-check.sh .superpowers/claims/hush.tsv | grep t8o-shape-cases
t8o-shape-cases      PASS            11 10 3
```
（MEASURED：执行形状 11 不是 10；多抓 7/6 不是 6/5；非执行 6、本体 0、rc=0 三条一致。
判据模块自己的形状表也是 11，与工件互相印证，与文档不成。）
时间线也支持"文档先写、工件后来重跑长了 1 个形状"：那句话进于 `f83942f`（08:38），
`cc1beba`（09:20，WI-O 加阴性表）之后形状数变 11，工件 `415f9d6`（12:23）落的是 11/7/6，
而最后一次动 `docs/OPERATIONS.md` 的 `d01f95f`（13:31）没有重量这三个数。

### I-5｜shipped 文档仍在教一枚"默认 admin 口令"，且它既不是本机现实也不是产品里的固定凭据

`docs/DEPLOYMENT.md`（我的材料之一）"本地部署"第 5 步：

```
$ sed -n '36,38p' docs/DEPLOYMENT.md
# 5. 默认登录
# 用户名: admin
# 密码: <retired-default-admin-literal> (启动日志会显示)
```
（MEASURED；值不在本报告里复述 —— 按 §0.3 的口径，值只该活在它自己的来源行里。）
与它矛盾的是同一仓库里的三处事实：

```
$ grep -rn "<retired-default-admin-literal>" app/ | wc -l
0
$ sed -n '124,125p' README.md
⚠️ 因此不存在"默认密码 …"这种全局固定凭据。若你的 `.env` 里配了
`DEFAULT_ADMIN_PASSWORD=…`，那是你自己配置的值；项目本身不再内置它
$ grep -n "<retired-default-admin-literal>" docs/PRODUCTION_CHECKLIST.md
24:- [ ] 默认 admin 密码已修改(… → 新强密码)
$ git -c safe.directory='D:/工作/audit' grep -l -F "<retired-default-admin-literal>" HEAD | wc -l
23
```
（MEASURED：产品代码 0 命中；README 明确否认这种固定凭据存在；`docs/` 里另有 `PRODUCTION_CHECKLIST.md:24`
同一枚值；tracked 命中面 23 个文件 —— 顺带：`.superpowers/t8/msg_wiK.txt:34` 写的是 **22 个**，
差的那 1 就是它自己被提交进去，属于本节 I-2 那一族"数没带树"。）

这条落在 HUSH Task 8 的靶心上：`docs/OPERATIONS.md:200-201` 说 `start.bat` 收尾那句"默认账户: admin / <字面量>"
"过去既贴了凭据值、又在本机是**假话**"并把它删了；同一句话在 `docs/DEPLOYMENT.md` 的第 5 步活着，
而 §0.1 第 2 条自己论证过：照 `cp .env.example .env` 走，生产分支没有 `DEFAULT_ADMIN_PASSWORD` 直接拒绝启动
（`app/core/config.py:576-578` MEASURED，见下"holds"），本机 `.env` 也没有这个键：

```
$ .venv/Scripts/python.exe -X utf8 -c "…读 .env 只判存在性…"
DEFAULT_ADMIN_PASSWORD present in .env: False
equals the documented literal: False
equals generated file value: False
$ .venv/Scripts/python.exe -X utf8 -c "…data/.generated_admin_password 形状…"
bytes= 22 stripped_len= 22 has_Hush-dev_prefix= False
```
（MEASURED：本机生效口令是那枚 22 字节的指针文件值，与文档贴的字面量不等。）
所以 DEPLOYMENT.md:38 是一个**已发布的、现在时的、错误的本机/产品事实**，同时违反本文自己写的"docs 不贴值"。

### I-6｜台账自己留着一句与本行相反的话：`hush.tsv:113` 说"本行读的是 gitignored 的 tmp/ 工件"

```
$ sed -n '103,113p' .superpowers/claims/hush.tsv | head -4
# 2026-10-23 重指向：这条原来读 `.superpowers/tmp/t7fix1_gate_journey.txt` —— `tmp/` 被 gitignore，…
t7f-journey-tier	grep -m1 "^小计" .superpowers/t8/t8_decA_journey.txt | grep -oE "PASS=[0-9]+ FAIL=[0-9]+ BLOCKED=[0-9]+"
$ sed -n '113p' .superpowers/claims/hush.tsv
#   另：本行读的是 gitignored 的 tmp/ 工件（N-6 的另一半：13 条新钉里 5 条如此，清 tmp 就 ORPHAN）。
$ git -c safe.directory='D:/工作/audit' ls-files .superpowers/t8/t8_decA_journey.txt
.superpowers/t8/t8_decA_journey.txt
```
（MEASURED：该行读的是 tracked 工件；注释与它上面 10 行的"已重指向"直接矛盾。）
同类残留在同一段注释块里还有：`hush.tsv:117-130` 以"2026-10-23 **现量**"为标题写着"判定行总数 → 92"、
"读 gitignored tmp/ → 13"、"后果：…会让**这 13 行**报 ORPHAN"，而现量是：

```
$ awk -F'\t' '!/^#/ && NF>=2' .superpowers/claims/hush.tsv | wc -l
114
$ grep -v '^#' .superpowers/claims/hush.tsv | grep -cE "\.superpowers/(tmp|sdd)/"
0
```
（MEASURED：114 行、0 行读 ignore 树。）这些句子是历史，但它们用现在时写着"后果"，
而这一块恰好是 §0.7 用来解释"为什么台账曾经不可移植"的地方 —— 下一个读者会以为现在仍有 13 行悬在 tmp/ 上。

---

## Minor

- **M-1** `docs/OPERATIONS.md:400` 把三处旧值引文之一归给"§0.3 的实跑读数引文"；boot witness 那块在 **§0.2**
  （`grep -nF "<旧值>" docs/OPERATIONS.md` → `162 / 935 / 958`，而 §0.3 的标题在 `:178`；MEASURED）。
  审查指令里的"§0.3's boot witness block"是被这同一句带偏的。总数 3 是对的。
- **M-2** `docs/OPERATIONS.md:8` 声明"本文共 3 处 sdd 引用（**行 818 / 949 / 1011**）"。现量
  `grep -n "\.superpowers/sdd" docs/OPERATIONS.md` → 引用行是 **1345 / 1476 / 1539**（MEASURED；
  分别落在 §10.5 / §10.6 / §11.3，**章节标签是对的**，`grep -n "^### 10\.5\|…"` → 1319 / 1347 / 1530）。
  行数 3 ✓ 闭合，行号差 ~527 行。
- **M-3** `docs/OPERATIONS.md:268-272` 称 `-cF 'venv\Scripts'` = 4 在 `:54/:55/:60/:75`。现量
  `grep -nF 'venv\Scripts' start.bat` → **55/56/61/76**，数 4 ✓（MEASURED）。全部差 1 行。
- **M-4** `docs/OPERATIONS.md:34-36` 的 `findstr /N "PROJECT_ROOT" scripts\quick_start.py` 复现块写 `9:…`；
  现量 `grep -m1 -n "PROJECT_ROOT" scripts/quick_start.py` → **10**（MEASURED）。内容是那条死路径 ✓。
- **M-5** `docs/OPERATIONS.md:251` 称 `app/core/config.py:328 rate_limit_requests=60`；
  现量 `grep -n "rate_limit_requests" app/core/config.py` → **329**，`:328` 是 `cors_max_age_seconds: int = 600`（MEASURED）。
  同一句里 `middleware_setup.py:125 window_seconds=60` ✓ 对（`grep -n` → 125）。这条正是 memory 里"曾经引错一次"的那族。
- **M-6** 三处"唯一用处/那行打印"类行号漂移：提交 `6de5193` 说 `TIMEBOX` 第三个键的用处是"`:3232` 那行打印"，
  现量 `grep -rn "total_reference_only" scripts/` → 消费点在 **`scripts/run_human_journey.py:3235`**（`:3232` 是 `for hint in c.hints:`；MEASURED），
  源码注释 `:98` 自己也是 `:3232`；`docs/OPERATIONS.md:77` 说 `start.bat:64` 是 `set "PY=…"`，现量 `grep -n 'set "PY=' start.bat` → **65**；
  `docs/OPERATIONS.md:222` 说 `exit_code()` 在 `:366-373`，现量 `def exit_code` 在 **369**（MEASURED）。
- **M-7** `docs/OPERATIONS.md:154-164` 的 boot witness 块自称"原始读数"，但 9 行里 3 行与工件不同（逐行 `grep -Fxq`，MEASURED）：
  `auth/me` 那一行的真实载荷（含 UUID）被写成 `id":"…"` + `,…}}`；"服务端日志尾部"把工件的 8 行日志压成 1 行；
  末行丢了工件自带的后缀 `（None = 读不到，不等于没人监听）`。省略都用 `…` 标了，**没有**改写任何读数，
  但"原始读数"这个词与块内实际做的剪辑不符 —— 建议改成"原样摘录（长行按 … 截断，见工件全文）"。
  承重的 `md5(原件) = <旧值>` 那行与 `t8_boot_witness.txt:20` **逐字一致** ✓（见下面的 holds 段）。
- **M-8** 台账头注 `hush.tsv:7` 说"只有…**四处**保留行号读法"，现量
  `grep -nE "\s+sed -n" .superpowers/claims/hush.tsv` → **6 行**：除命名的 gitignore/pyproject/importable/main-ci 之外
  还有 `t4-perm-grant`（`sed -n "112p" app/core/permissions.py`）与 `t7-proxy-target`（`sed -n '116p' frontend/vite.config.ts`）
  （MEASURED）。后者钉的值是 `'/api': {` —— 正是"行号漂了就把别的东西重新钉进去"的形状（memory 里 `test-l93` 那次同型）。
- **M-9** `.expected` 里有 3 个**没有对应行**的死钉：`exec-l441`、`test-l83`、`test-l93`
  （MEASURED：`grep -c "^test-l93\t" hush.tsv` = 0，`.expected` 里 = 1）。`claims-check.sh` 只报"行没值"，
  从不报"值没行"，所以这三条会永久留在账本里，其中 `test-l93` 钉的是历史那次 EMPTY 事故的现场。
- **M-10** 台账有 2 组**完全相同命令**的重复行：`t5-close-count`/`t5f-close-count`（`grep -c "con.close()" …`）与
  `t5-with-connect-exec`/`t5f-with-connect-exec`（MEASURED：`awk -F'\t' '!/^#/ && NF>=2 {print $2}' | sort | uniq -d`）。
  同一读数钉两遍，等于把同一个断言伪装成两条独立证据。
- **M-11** `docs/OPERATIONS.md:316-317` 的凭据扫描读数"**79 行**"在任何自然范围下都不可复现：
  `grep -h "Bearer" .superpowers/evidence/*.txt | wc -l` = **129**（3 个文件各 43），
  `grep -hciE "password|bearer|secret|token" .superpowers/evidence/*` 求和 = **239**（MEASURED）。
  对比：`79d9731` 给 `t9_closeout_journey.txt` 写的那条同族数**可复现**
  （`grep -icE "password|bearer|secret" .superpowers/t9/t9_closeout_journey.txt` → **45**，MEASURED）。
  结论性的那半句（口令/密钥字面量 0 行）成立，见下面 FM7。
- **M-12** `docs/OPERATIONS.md:588-590` 的 `icacls` 读数只列了 4 条 ACE 中的 2 条。现量：
  ```
  $ icacls data\.generated_admin_password
  data\.generated_admin_password BUILTIN\Administrators:(I)(F)
                                 NT AUTHORITY\SYSTEM:(I)(F)
                                 NT AUTHORITY\Authenticated Users:(I)(M)
                                 BUILTIN\Users:(I)(RX)
  ```
  （MEASURED：文中引的两条一字不差在；结论"任何本机登录用户读得到也改得动"成立。
  漏掉的两条恰好是"能改的人"里最要紧的 Administrators，建议把整块输出留在文档里。）
- **M-13** `docs/OPERATIONS.md:191` 与 `:312` 引 `t8_review_decA.md`（本轮更正的出处），该文件**未进 index**：
  `git status --porcelain .superpowers/t8` → `?? .superpowers/t8/t8_review_decA.md`（MEASURED）。
  文首那段 ignore 声明只覆盖 `.superpowers/sdd/`，而 §0.7 反过来把 `t8/` 说成"tracked 工件目录"（`:33`）。
  同样状态还有 `.superpowers/t7/` 下 16 个未入库文件（`?? msg_*.txt`、`report_part2.md`、`gitignore_block.txt`，MEASURED），
  台账没有引用它们 ⇒ 不是 I-1 那种仪器问题，只是引用面要说清可见性。

---

## 查过并且成立（逐条带证据；沉默不等于验证）

**FM1 数不带范围/树** —— 除 I-2 外，本轮抽查的带范围数都闭合：
- `docs/OPERATIONS.md:19-21` 的"18 个变量 = 15 具名 + 3 个 GIT_CONFIG 成组"与"§0.2 那段只列 10 个"：
  `sed -n '319,351p' scripts/hush_server.py | grep -cE '^\s+"[A-Z_0-9]+":'` → **15**，键名含
  `PYTHONIOENCODING ENV DEBUG WORKERS HOST PORT DATABASE_URL LLM_PROVIDER LLM_AUTO_FALLBACK_TO_MOCK
  EMBEDDING_PROVIDER DEFAULT_ADMIN_PASSWORD SECRET_KEY UPLOAD_DIR LOG_DIR CHROMA_PERSIST_DIR`；
  文档那段 `set` 行 10 条，差的正是它点名的 5 个（MEASURED）。`:348` = `**GIT_CONFIG_ENV,` ✓。
- `:26` 的 SECRET_KEY 落盘支路：`config.py:159` 是写盘（"env 给了但太弱"支），`:179` 是"步骤 4"注释、
  `:183` 是该支的 `write_text`（MEASURED，逐行读过）——上一轮自己更正过的那条现在对得上。
- `docs/OPERATIONS.md:316` 的"复制…逐本扫凭据"里"口令/密钥字面量 0 行"：**成立**（见 FM7）。
- 提交 `f08d4b6` 的"107 条判定全绿"：`git show f08d4b6:.superpowers/claims/hush.tsv | awk -F'\t' '!/^#/ && NF>=2' | wc -l` → **107**（MEASURED）。
- 提交 `2d876a9` 的"`grep -c "13 处" docs/OPERATIONS.md` = 2（`:273`/`:449`）"：在它自己的树上
  `git show 2d876a9:docs/OPERATIONS.md | grep -c "13 处"` → **2** ✓（MEASURED；HEAD 上是 1，`:611` 的历史标注，
  没有任何一行再把 13 当现行数）。

**FM2 本机现状句** —— 本轮最贵的那颗雷已经拆除并且没有复发：
- `grep -n "不匹配" docs/OPERATIONS.md docs/DEPLOYMENT.md` → 8 处（MEASURED），逐条读句子的时间锚：
  `:122`（"决策 A…之前"）、`:124`（"A 做完之后那个不匹配没了：口令与哈希现在匹配"）、
  `:188`（"现在**不再不匹配**"）、`:190`（把上一版的错话点名）、`:280`（"拍板时的形状…当时"）、
  `:600-601`（标题写明"2026-10-23 已兑现一次"）、`:962`（过去时）。**没有**一处再用现在时说"与库里哈希不匹配"。
- `data/audit.db` 现值与各处钉值一致：`md5sum data/audit.db` → `e3bc3f69e50025fdcd4ce927bd4cdc18`
  = `docs/OPERATIONS.md:952`（§8.6）= `scripts/hush_server.py:65` = `tests/conftest.py:31` 注释（MEASURED）。
  台账 `dev-db-md5 PASS`。`stat data/audit.db` → mtime **Oct 23 10:29**，即改锚那一分钟之后没被写过（MEASURED）。
- 口令指针文件形状：`bytes= 22 stripped_len= 22 has_Hush-dev_prefix= False`（MEASURED）= §0.3:186 与 §0.7:121 的说法。
- `start.bat` 的行尾状态（§0.1 第 6 条）：CR 计数 **0**、`wc -l` **166**、`.gitattributes:13` = `*.bat text crlf`（MEASURED）—— 三个数都对得上现量。
- `git ls-files data/` 里没有任何凭据文件；`data/.generated_admin_password`/`data/.secret_key` 分别被
  `.gitignore:242`/`:241` 屏蔽（MEASURED）。

**FM3 被引的跑动输出** ——
- §0.4 的旅程引文（`docs/OPERATIONS.md:212-218`）逐行 `grep -Fxq` 对 `.superpowers/t8/t8_journey_run.txt`：
  **7/7 EXACT**（MEASURED，含 `小计: PASS=42 FAIL=30 BLOCKED=32（用时 11.7s…）` 与
  `期望 103 项（从输入派生）；实发 103 项`）。
- §0.2 boot-witness 块：承重行 `md5(原件) = 2bc291a60a9436c7da458c34fe4b7a7b` 与 `t8_boot_witness.txt:20` **逐字一致**（MEASURED）。
- **没有被"跟当前钉值统一"而重钉**：`grep -nF "<旧值>" docs/OPERATIONS.md` = `:162`（§0.2 引文）、`:935`（§8.4c 真跑记录）、
  `:958`（§8.6 作废清单）—— 旧值仍在这三处原样躺着；台账 `t8-md5-retired-occurrences` 钉 9 且 **PASS**（MEASURED）。
  逐文件：`KNOWN_GAPS.md` 3 + `phase3 plan` 3 + `OPERATIONS.md` 3 = 9，在 HEAD 与在工作树**都是** 9
  （`git grep -c -F <旧值> HEAD -- …` 与 `grep -cF` 两边读数一致，MEASURED ⇒ 并发会话没动它们）。
- §0.7:289 与 §6.1b:603-605 引的改锚取证读数能在工件里逐条对上：
  `.superpowers/t8/t8_decA_evidence.txt`（表数 18→18、逐表一致、哈希指纹 `ae1ea14479b23813`→`6677a410b01b12ce`、admin False→True、auditor True）。
- 新落库的 `.superpowers/t9/t9_closeout_journey.txt` 头注那条"与 `t8_decA_journey.txt` 只比档位+行名 ⇒ diff 为空、104 行同名同档"：
  用独立实现验过（MEASURED）：`两文件各 104 条 tier+name 行，序列完全相同`（Python 逐行 `(PASS|FAIL|BLOCKED)\s+(\S+)` 抽取后比较，
  `identical tier+name sequence: True`）。头注的 `journey_rc=1` 也在文件末行 ✓。
- 例外只有 M-7 那三条剪辑，没有任何一条被改写数值。

**FM4 台账行的质地** ——
- 整本重测（**只读，不带 `--update`**）：
  `bash C:/Users/admin/.qoder-cn/skills/evidence-grade-report/scripts/claims-check.sh .superpowers/claims/hush.tsv` →
  `PASS=114 DRIFT=0 NEW=0 ERROR=0 EMPTY=0 ORPHAN=0 MALFORMED=0 STALE=0`，rc=**0**（MEASURED）。
  与 `79d9731` 提交消息"台账 114 PASS / 0 DRIFT / 0 ERROR / rc=0"逐字一致 ✓（`ea5c04b` 的 111→114 也对得上：新增 3 行 `t9-f16-*`）。
- 行数与钉值集合对齐：114 行 vs 117 个钉值 ⇒ 3 条死钉（M-9），没有"行没钉值"（`rows-without-pin: []`，MEASURED）。
- `t9-ledger-no-ignored-paths` 现量 **0** ✓ 且它测的就是它注释说的那两棵树；局限（目录名黑名单、不是 `git ls-files`）
  已写在同一行注释里 ✓（`docs/OPERATIONS.md:319-322` 同口径）。**但**它对 I-1 那种"同一目录树里的 ignore 规则"结构上无效。
- `t8-startbat-no-pip-exec-line` 已经**调判据本体**而不是抄一份 grep（`… from test_human_journey_findings import startbat_exec_pip_lines …`），
  现量 `PASS 0`；我把同一条谓词跑在 `scripts/start_all_services.bat` 上 → **hits= 2**（MEASURED），
  与 §0.1 第 7 条"跑在这本脚本上会立刻报 2 命中"和 F-13 的两行（`:159` `pip install --upgrade pip >nul 2>&1`、
  `:172` `pip install -r … >nul 2>&1`，`:156` 那句 `call activate` 之后无 `if errorlevel`）逐条对得上 ✓。
- 钉 0 的"希望永远绿"行都真能红：`t8-envexample-no-active-admin-pw`=0 而文件里是注释态
  （`grep -nE "^# ?DEFAULT_ADMIN_PASSWORD" .env.example` → `53:# DEFAULT_ADMIN_PASSWORD=`，MEASURED），
  `t8-startbat-no-system-python-fallback`=0 与 `t8-startbat-dots-venv-literal`=1 ✓。
- 引文级行号读法确实只保留了该保留的那些（`gitignore-l227` 钉 `data/*.db` 且 `sed -n '227p' .gitignore` = `data/*.db`，
  `docs/OPERATIONS.md`/`415f9d6` 消息里的 `.gitignore:111` = `tmp/`，MEASURED）—— 计数例外见 M-8。

**FM5 `file:line` 引文** —— 全量抽了 `docs/OPERATIONS.md` + `docs/DEPLOYMENT.md` 的 37 条"路径:行号"引文并逐条打印目标行
（MEASURED）。**仍然对得上**的包括：`app/main.py:57-58`（:58 就是 `await ensure_default_admin(settings, db)`）、
`app/scripts/bootstrap.py:54-65` / `:94` / `:98-99` / `:101`（:101 确是那枚演示口令的字面量源行，文档没贴值）✓、
`app/core/config.py:576-578`（:579 `raise ValueError("生产环境必须通过 DEFAULT_ADMIN_PASSWORD…")`，范围含得住）、
`:217-219`（`if not existing.startswith(_GENERATED_PASSWORD_PREFIX):` ✓ 形状判据）、`:259-266`（"…持久复用"那条日志在 :261-266 ✓）、
`app/infrastructure/cache.py:40`（`class Cache:` ✓）、`app/core/middleware_setup.py:125`（`window_seconds=60,` ✓）、
`hush_server.py:67-69`（正是"探针只证明进程活着 / 库没连读 `/readyz` 的 `dependencies.database`"两条注释 ✓）、
`:339-341`（mock / 不回落 / hash ✓）、`:354-359`（`build_server_argv` ✓）、
`tests/test_human_journey_findings.py:4590-4603`（正是"为什么不真跑 `start.bat`"两段理由那块注释 ✓ 且范围吻合）、
`tests/test_hush_server.py:82`（`def dev_db_family_untouched_across_the_round():`，F-15 归属判断的锚 ✓）、
`docs/OPERATIONS.md:218` 被 `6de5193` 引用的那句文案 ✓（逐字在）、`bootstrap.py:141`（`await db.init()`，DEPLOYMENT.md:107 ✓）。
**失效的**：I-3 的两条、M-2…M-6 列出的那些。另：`scripts/` 与 `tests/` 的注释里还留着 `test_hush_server.py:655`
（I-3）与 `:3232`（M-6），修文档时要把这两处一起改。

**FM6 四类加和** —— 改前那张表**完整闭合**，我按文件重量了一遍（`git grep -c -F <旧值> 5433b09 …`，MEASURED）：
- 工作树范围（排除 `.superpowers` 等）：**10 文件 / 23 行** ✓；逐文件 = 迁移 docstring 1、DEPLOYMENT 1、KNOWN_GAPS 3、
  OPERATIONS 5、phase3 计划 3、HUSH 计划 5、HUSH 规格 2、`hush_server.py` 1、`conftest.py` 1、`test_hush_server.py` 1。
  ⇒ **C = 5+1+3+1+3+5+2 = 20 ✓**，**A = 2 字面量 + 1 注释 = 3 ✓**，A+C = **23 ✓**。
- tracked 全量：**42 文件 / 57 行** ✓（文中"在 `5433b09` 上可以一字不差重测"这句成立）。
- `.superpowers` 侧：**32 文件 / 34 行** ✓ = B 3（2 文件）+ D 31（30 文件）✓ 与表里 B/D 两行的 3、30/31 对上；
  其中 `[N71 哨兵]` 原样输出 **20 行** ✓（`grep -h -F <旧值> … | grep -c N71` = 20，在 `5433b09` 与 `ef8448c` 都是 20），余 11 行 ✓。
- 3+20+3+31 = **57** ✓；"要同步 = A2+注释1+C20+B3 = 26 行、D 31 行不动" ✓。
- 执行后：工作树侧 **12 新 / 9 旧** 与 `23 − 3 + 1 = 21 = 12 + 9` ✓ 全部对上（台账 `t8-md5-pin-files` 7 /
  `-occurrences` 12 / `retired-occurrences` 9 三条 PASS，MEASURED）。
- 执行后 tracked 侧**不闭合** ⇒ I-2（21/31 与 14/19，文档写 20/30 与 13/18）。
- `ef8448c` 那段 D 类算术（`.superpowers` 36 行 = 台账命令 1 + D 35 = 20 哨兵 + 15 抄写）也重量过：
  `git grep -c -F <旧值> ef8448c -- .superpowers` → **34 文件 / 36 行**，`grep -c N71` → **20** ✓（MEASURED）。

**FM7 提交文本里的凭据** ——
- 新生效的 tracked 工件（`d01f95f` 的 6 个 `.txt` + `ea5c04b/79d9731` 的 `.superpowers/t9/*`）：
  `grep -rlE "eyJ[A-Za-z0-9_-]{10,}" .superpowers/evidence/*.txt` → **无**（MEASURED）；
  `Bearer` 命中的 129 行**全部**是字面量 `Bearer <token>`（`grep -rhoE "Bearer [^'\"]{0,30}" | sort | uniq -c` → 129 × `Bearer <token>`，MEASURED）⇒ 端点/字段名，不是值 ✓；
  `Hush-dev@` 前缀 0、长 token 0、`password=<值>` 形状 0 ✓（MEASURED）。
- 真正落盘的口令值没有进仓库：把 `data/.generated_admin_password` 的字节拿去在 927 个 tracked 文件里搜 ⇒ **0 命中**
  （MEASURED，Python 逐文件比对，只输出计数）；`data/` 下那两枚文件各自被 `.gitignore` 屏蔽 ✓。
- 唯一被贴进 committed 文本的凭据值是那枚退役的默认 admin 字面量，见 **I-5**（`docs/DEPLOYMENT.md:38`、
  `docs/PRODUCTION_CHECKLIST.md:24`；产品 `app/` 里 0 命中、README 否认其存在）。
- `chmod/icacls` 那条说法（§6.1b:588-591）实测成立 ✓（见 M-12），且文档没有把它写成"已隔离"。

---

## 无法验证（不推断）

1. **库内 admin 的 bcrypt 哈希与指针文件是否真匹配** —— 需要读 `data/audit.db` 内容；本轮被禁止用 sqlite 打开
   （并发 pytest 会话在场）。我只做到 `md5sum` ✓ 与旁路文件缺失（`ls data/` 无 `-wal`/`-shm`，MEASURED）。
   文档那条 False→True 的证据只在 `.superpowers/t8/t8_decA_evidence.txt`（工件内容读过、与文中一致，ECHOED）。
2. **§0.5 的监听端口读数**（`:5173`/`:6379`/`:11434`/`:5432`/`:8000` 各 0、8136-8138 各 1）—— 本轮禁止任何端口探测，
   未重量。§0.5 依赖它们的表格我只核到"BLOCKED 判词里不点名这四类依赖"（可静态量，MEASURED = 0 行）。
3. **`claims-check.sh --update` 的行为与 checker 在仓库外这件事** —— 只跑了只读一遍。
   checker 路径 `C:/Users/admin/.qoder-cn/skills/evidence-grade-report/scripts/claims-check.sh` 在 repo 外 ✓（§0.7:341 的说法成立），
   因此"新克隆跑不了台账"这一条无法用实验证实，只能确认 `docs/` 与 `.superpowers/` 里没有任何 checker 副本
   （`find . -name claims-check.sh -not -path './.git/*'` 在仓库内为空，MEASURED）。
4. **"纯启动、零登录会不会写 `data/audit.db`"** —— 文档自己声明未实测（§0.2:128-129），我也没跑任何服务；
   这条**边界声明**与 memory 一致，属于诚实标注而不是缺陷。
5. **F-15 那两个纳秒数（ctime 10:29:56 / mtime 10:44:52）** —— 旁路文件已被回收，`stat` 不到了；
   只能确认主文件 mtime 仍是 10:29（MEASURED）与残渣已消失后同一条命令 rc=0 的读数在 `t8_round5_gate.txt` 里（ECHOED）。
6. **四文件 385/387 passed、ruff rc、Playwright/tsc 门禁** —— Reviewer 1 的范围，本轮未跑 pytest。
7. **`start.bat` 是否"本机从未运行过"** —— 无法证实否定命题；静态侧我核到 §0.1 第 5 条与
   `tests/test_human_journey_findings.py:4590-4603` 的两段理由对得上 ✓。
8. **`.superpowers/sdd/**` 里的 `task-8-review-fix*.md` / `task-9-brief.md` / `progress.md`** —— git-ignored，
   文档也已就地声明（`docs/OPERATIONS.md:306-307`，MEASURED：`git check-ignore` 命中）。我只在本机读到了它们存在，
   无法把它们的内容当作新克隆可核的证据。

---

## 建议动作（按代价排）

1. I-1：把 4 条读 `evidence/*.log` 的行改指可重跑工件（或把工件改名 `.txt` 后 `--update`）；
   顺手把 `t9-ledger-no-ignored-paths` 换成真查 ignore，并给 `t7f-t2-log-exists` 换一种"文件不在必红"的写法。
2. I-2 / I-3 / I-4：三个数各自重测并**连树一起写**（`git grep -c -F <新值> HEAD -- .` = 21/31；
   `tests/test_hush_server.py:137` / `:668`；`t8_wiK_probe.txt` = 11 / 7 / 6），同批改 `tests/test_human_journey_findings.py:4596` 的旧行号。
3. I-5：`docs/DEPLOYMENT.md:38` 换成"口令来源见 `docs/OPERATIONS.md` §0.3"，`docs/PRODUCTION_CHECKLIST.md:24` 同；
   这条不需要新判据，F-9/F-11 那一族的文本形状判据已经能钉住"shipped 文档不贴默认口令"。
4. I-6 / M-8 / M-9 / M-10：删掉 `hush.tsv:113` 那句、把头注"四处"改 6 并给复现命令、清 3 条死钉、合并 2 组重复命令。
5. M 级引文一次性改成"章节 + 唯一文字串"（本轮已经立了这个规矩，`docs/OPERATIONS.md` 的 §0 里还留着 ~10 处裸行号）。
