# 运维操作手册 (R138)

> **关于本文里的 `.superpowers/sdd/<计划>/…` 路径**（Phase 3 Task 6 修复轮 1 统一说明，适用于全文）：
> 那些都是**本机会话的 git-ignored 取证目录**（`.superpowers/sdd/.gitignore` 内容为 `*`），
> fresh clone / 别的机器上**不存在**，`docs/` 里也没有对应副本。引用它们只为了记下证据的出处，
> **凡是有可复现命令的，命令已经写在同一句/同一节里** —— 照着命令跑就能在这台机器之外复核，
> 不需要那份文件。本文共 **3 处**这样的引用（**行 818 / §10.5 一处、行 949 / §10.6 一处、
> 行 1011 / §11.3 一处**；本节上方这几行是本条说明自身，不算引用。R39 更正：上一版把它们
> 写成"§10.5 两处、§11.3 一处"，其中一处其实在 §10.6），本条说明覆盖全部三处，
> 没有逐处重写；其中 §11.3 那一处已按 R37 另在同一句里补上"本机路径，未入库"与复现命令。

## 0. 这台机器上怎么把系统起起来（HUSH 实测口径）

> 这一节是 HUSH Task 8 加的。存在理由：**正文 §1 那三行"启动"在本机照抄跑不通**，
> 而 `start.bat` 与 `.env.example` 两份 shipped 文件今天各有一处"照做就失败"的缺陷
> （F-11 / F-9，本任务已修，见 0.1）。
> 下面每一条命令都在本机原样跑过，读数逐条贴在它下面 —— **两个例外要说清，别让"都跑过"变成一句护身符**：
> ① §0.2 那段 `set …` 命令行**不是逐字跑的那一份**（逐字跑的是 `scripts/hush_server.py::server_session`，
> 它经由 `build_server_env` 一共给 **18** 个环境变量（**15** 个具名配置键 + `GIT_CONFIG_COUNT`
> / `GIT_CONFIG_KEY_0` / `GIT_CONFIG_VALUE_0` 那三个成组的，见 `scripts/hush_server.py:76-79`
> 与 `:348` 的 `**GIT_CONFIG_ENV`），而下面这段只列了 **10** 个，
> 差的是 `SECRET_KEY`、`CHROMA_PERSIST_DIR`、`LOG_DIR`、`UPLOAD_DIR`、`PYTHONIOENCODING`
> —— 现量对比：`sed -n '319,353p' scripts/hush_server.py` 的键集合 vs 本段的 `set` 行）。
> **照抄这 10 行会少掉 `SECRET_KEY`，于是后端自己生成一枚并落盘到 `data/.secret_key`**
> （写盘那两处：`app/core/config.py:159` 是"env 给了但太弱"那一支，
> **缺 `SECRET_KEY` 时走的是步骤 4（`app/core/config.py:179`，写盘在 `:183`）**；
> 我上一轮提交消息里引的 `:157-159` 指到了前者，
> 方向对、行号支错，在此更正）。
> 那是"照抄文档就改动仓库状态"，所以这一段当**形状参考**用，要真起就用
> `python scripts/run_human_journey.py --serve-only --port <空闲端口>`（它把 18 个都给全）。
> ② `start.bat` **本机从未运行过** —— 对它做的全是静态读 + 常驻判据；"为什么不真跑"的两段理由
> （写判据时 vs 决策 A 之后）在 §0.2 与 `tests/test_human_journey_findings.py:4590-4603`。
> 工件在 `.superpowers/t8/`（tracked，钩子只动过行尾空白），原始未加工的副本在
> `.superpowers/tmp/t8/`（git-ignored）。
> 读数时间：2026-10-23 06:43–06:49。

### 0.1 先说清七件"照抄就会失败 / 照了也别当真"的事（1-4 是缺陷，5-6 是判据与本文件的已知限制，7 是同一族缺陷在另一个脚本里仍然存在）

1. **`start.bat` 找不到虚拟环境就动全局解释器**（F-11 / R-H32，本任务已修）。
   改前实测：全文只认 `venv\`（`grep -cF 'venv\Scripts\activate.bat' start.bat` = 2），
   而 `.venv` 这个词**一次都没出现过**（`grep -c "\.venv" start.bat` = 0），
   `venv` 目录在本机不存在、`.venv` 存在 ⇒ 每次必走 `使用系统 Python` 那一支，
   下一步 `pip install -r requirements.txt` 就把依赖装进 PATH 上那个裸解释器。
   现在：`.venv` 优先、`venv` 兼容，两处都没有 ⇒ 响亮失败并打印创建命令；
   依赖改成"只检查不代装"。常驻判据：`test_f11_start_bat_never_falls_back_to_the_system_python`。
2. **`.env.example` 教的是一份起不来的配置**（F-9 / R-H33，本任务已修）。
   改前生效行是 `ENV=production`，而文件里连 `DEFAULT_ADMIN_PASSWORD` 这个键都没提过
   （`grep -c DEFAULT_ADMIN_PASSWORD .env.example` = 0）；生产分支没有它就 raise
   （`app/core/config.py:576-578`）⇒ 真人 `copy .env.example .env` 之后后端起不来。
   现在生效值是 `ENV=development`，另补两行**注释态**模板（`# DEFAULT_ADMIN_PASSWORD=`、
   `# EMBEDDING_PROVIDER=hash`）。常驻判据：F-9 那三条（见 `tests/test_human_journey_findings.py`）。
3. **§1 让你跑的 `scripts/quick_start.py` 有死路径**：`PROJECT_ROOT = r"E:\audit"`，
   而本机没有 E: 盘（KNOWN_GAPS N96）。复现（只读文件，不执行它）：
   ```
   C:\...> findstr /N "PROJECT_ROOT" scripts\quick_start.py
   9:PROJECT_ROOT = r"E:\audit"
   ```
4. **本机 `.env` 的 `WORKERS=2` 与 SQLite 是代码明写的非法组合**（不是文档问题，是配置问题）。
   ⚠️ 这一条**本任务没修，也不能替人修** —— `.env` 是本机未入库文件，改它 = 改用户的开发环境。
   读数（用不调 uvicorn 的姿势量：读同一个 `.env`、走同一个策略函数，不绑端口、不 startup）：
   ```
   env='development' debug=True workers=2 is_sqlite=True
   resolve_worker_count -> RuntimeError:
     SQLite 部署下拒绝启动多进程：WORKERS=2 > 1，而 DATABASE_URL 指向 SQLite（sqlite+aiosqlite://…）。
     ……处置：单机 SQLite 请设 WORKERS=1；确需多进程先把 DATABASE_URL 切到 postgresql+asyncpg://……
   ```
   注意两件事：本机 `.env` 今天同时是 `ENV=development` + `DEBUG=true`，
   而 `python -m uvicorn app.main:app`（`create_app()` 那一支）**不拦**这个非法组合
   —— 拦与不拦的边界写在 `app/main.py` 的 `enforce_worker_policy_at_startup` docstring 里，
   理由是测试装配会被它炸掉；所以"起来了"不等于"配置合法"，多进程数会被
   `resolve_worker_count` 归成 1（`python -m app.main` 那条路则直接拒绝）。
5. **F-11 与 F-12 是"文本形状"判据，不是"运行行为"判据 —— 这一条要写在文档里，别让它当暗桩。**
   它们跑的是 `start.bat` 的字节，而 `start.bat` **本机从未运行过**（见 0.7 那颗雷）。
   两边的代价都实测过：
   * **有绕口**：④ 早先是把正则钉在行首（`^(call )?(pip|python -m pip)`），复审构造出
     `%PY% -m pip install -r requirements.txt` 这种**再自然不过**的写法
     （`start.bat:64` 自己就 `set "PY=%VENV_DIR%\Scripts\python.exe"`）—— 依赖照样被装进
     当前 PATH 上的解释器，而判据全绿。**第一轮修完又错了一次**：我把豁免写成
     "整行的首个 token 是 `REM`/`::`/`echo`/`set` 就不算"，于是
     `echo [WARN] 没装依赖 && pip install …` 被 `echo` 豁免掉（**假绿**，`&&` 右边真的执行），
     而 `@echo` / `@rem` 这种关掉回显的行反被判成执行（**假红** —— 假红比假绿更危险，
     因为下一个遇到它的人会直接把判据改松）。
     现在按**命令段**判（`&&` / `||` / `|` / `&` / `do` / `then` 切段，段首不执行的形态可带 `@` 才算豁免），
     并且 `pip.exe` / `pip3` / `pip --index-url … install` / `%PY% -m pip` 这些形态都认得。
     **它仍然是行内判据、不是行为级保证**：不跟随行尾 `^` 续行、不解析引号里的内容、
     不展开变量真实值（`call %CMD%` 里藏什么它看不见）。本仓没有 bat 的行为测试层，
     这三条限制只能这样声明 —— 判据说什么、不说什么，全文只写在
     `tests/test_human_journey_findings.py::startbat_exec_pip_lines` 一处，别处不复述。
     判别式 `.superpowers/t8/wiK_pip_guard.py`（探针跑的是判据本体，不是抄一份）现量：
     形状表的条数**不在这里复述**（本文从前写"10 / 6 / 5"，那是第三轮扩充之前的数，
     独立复审 R2 I-4 抓到文档与探针读数打脸）：唯一口径是台账行 `t8o-shape-cases`，
     现量 **11 / 10 / 3** = 该抓的全部抓到、不该误伤的零误伤、判据承认看不见的三条各有阴性用例。
     比第一轮那版（行首锚）多抓 **6** 种、比第二轮那版（整行豁免）多抓 **5** 种，`wiK_rc=0`。
   * **也脆**：反过来，把无害文案改一个字也会红 —— ① 禁的是 `使用系统 Python` 这个**字符串**，
     所以谁在错误提示里写一句"不会使用系统 Python"（语义正是我们要的行为）就会把 F-11 弄红；
     ②′ 钉的是那条探测行的原文，把探测改写成 `for %%D in (.venv venv)` 这种**行为更好**的写法也会红。
     红在这种地方不是缺陷，是判据在要求"按我认得的形状写"。
     ⇒ 改 `start.bat` 的人请先读 `tests/test_human_journey_findings.py` 里 F-11 的六条断言，
     红了先判断"是行为坏了还是文案换了"，别直接把断言改松。
6. **`start.bat` 在仓库里是 LF，而 `.gitattributes` 要求 `*.bat text crlf`**（现量 2026-10-23：
   CR 计数 0、`wc -l` 166 行 —— 这两个数每次动这个文件都会漂，要判现状就重跑那两条命令，别抄）。
   这是**本任务之前就存在**的状态（WI-1 只改内容没改行尾，报告里也披露过），
   后果是：`git checkout` 重新检出时才按规则转成 CRLF，而直接编辑工作树的人拿到的仍是 LF。
   真人从 `git clone` 起的不受影响；顺手修它属于格式变更，会污染任何正在改这个文件的人的 diff，
   所以**留给一次独立的 whitespace-only 提交**，不夹在功能改动里。
7. **同一族的缺陷在另一个启动脚本里今天仍然存在**（F-13，本任务**没修**，只把它量出来）：
   `scripts/start_all_services.bat:159` 与 `:172` 就是两行真在执行的
   `pip install … >nul 2>&1`（`>nul 2>&1` 把失败也一起吞掉），
   而它 `:156` 那句 `call "%VENV_DIR%\Scripts\activate.bat"` **之后没有 `if errorlevel` 检查** ——
   也就是说 activate 失败时会照旧往下装。④ 那条判据**只扫 `start.bat` 一个文件**，
   把它跑在这本脚本上会立刻报 2 命中（这就是"判据绿 ≠ 仓库里没有这件事"）。
   另外 `start.bat:6` 原先写"旧脚本 (dev_start.bat, start_all_services.bat) 已标记为 deprecated"——
   **这句是假的**：只有 `dev_start.bat:5` 自己标了废弃，`start_all_services.bat` 没标、也还在真装依赖。
   已把那句注释改成事实（同一提交里）。修 `start_all_services.bat` 本体属于另一条改动，
   不在本任务预算内，登记为待入册 + Task 9 可选。

### 0.2 本机开发起法：只有"连副本库"这一条今天真的能跑

**为什么不许直接把服务指向 `data/audit.db`**（这条是整个 §0 里最贵的一句）：
`app/main.py:57-58` 在 startup 调 `ensure_default_admin`，而 `app/scripts/bootstrap.py:54-65`
在 development 下发现哈希不匹配就直接重写 admin 的 `hashed_password` 并打
`[FIX] 管理员密码已重置 (开发模式)`。**这条链在本机已经兑现过一次**：决策 A（2026-10-23，见 §0.7）
之前，`data/.generated_admin_password` 装的正是修复前旧代码留下的那枚轮转值（实测 `len=22`、
不带 `Hush-dev@` 前缀，形状判据见 `app/core/config.py:217-219`），与库里 admin 的哈希**不匹配**
⇒ 任何一次"按 `.env` 连原件库"的开发态启动都会改写 `data/audit.db`。
**A 做完之后那个不匹配没了**：口令与哈希现在匹配，`bootstrap.py:54-56` 那条分支打
"默认管理员已就绪"就返回，不再重写 —— 所以"一起来就改锚"这一条**不再是**连原件库的理由。
但这条禁令本身不许撤，理由换成了更前面那一条：把服务指向 `data/audit.db` 就是拿用户正在用的那张库
当靶，登录、复核、报告生成任何一步都会写它，而 N71 哨兵与 HUSH 的锚点对"被写"一律报红。
至于"纯启动、一次都不登录，到底会不会写那张库"—— 我没有在本机实测过，所以这里只**声明边界**，
不给你"现在可以连原件库了"的许可。

**今天真跑通的那条路**是下面这一条（`scripts/hush_server.py::server_session`，副本库 + 自动空闲端口）：

```bat
copy data\audit.db .superpowers\tmp\dev-copy.db
set ENV=development
set DEBUG=false
set WORKERS=1
set HOST=127.0.0.1
set PORT=2897
set DATABASE_URL=sqlite+aiosqlite:///.superpowers/tmp/dev-copy.db
set LLM_PROVIDER=mock
set LLM_AUTO_FALLBACK_TO_MOCK=false
set EMBEDDING_PROVIDER=hash
set DEFAULT_ADMIN_PASSWORD=（自己给一次性值，只进进程环境，绝不写进文件）
.venv\Scripts\python.exe -X utf8 -m uvicorn app.main:app --host 127.0.0.1 --port 2897 --workers 1 --log-level warning
```

那些 `set` 不是编出来的：逐条抄自 `scripts/hush_server.py:319-351` 的 `build_server_env`
（它就是"这台机器上起得来"的那份白名单，注释里写明了为什么不继承 `.env`），
最后那一行命令行抄自同文件 `:354-359` 的 `build_server_argv`。

实跑读数（`.superpowers/t8/t8_boot_witness.txt`，端口是 `pick_free_port()` 现挑的 2897，**不是 8000**）：

```
argv      : D:\工作\audit\.venv\Scripts\python.exe -X utf8 -m uvicorn app.main:app --host 127.0.0.1 --port 2897 --workers 1 --log-level warning
/api/_health_ping -> HTTP 200 body='{"status":"ok"}'
/readyz -> HTTP 200 body='{"status":"ready","dependencies":{"database":{"name":"database","status":"ok","detail":{"status":"connected"}},"cache":{"name":"cache","status":"ok","detail":{"status":"healthy","items":0,"max_size":1000,"approx_bytes":0,"sweep_running":false}},"vector_store":{"name":"vector_store","status":"ok","healthy":false},"llm":{"name":"llm","status":"ok","available":true,"provider":"mock"}}}'
login(admin, 一次性 env 口令) -> HTTP 200 token_present=True keys=['access_token', 'mfa_required', 'refresh_token', 'token_type', 'user']
auth/me -> HTTP 200 body='{"code":0,"message":"success","data":{"id":"…","username":"admin","email":"admin@audit.local","role":"admin","is_active":true,…}}'
服务端日志尾部： 2026-10-23 06:49:00,622 [INFO] audit [-]: 服务就绪 - 端口: 2897 | 环境: development | 调试: False
原件库指纹（运行后）: 一致，无漂移
md5(原件) = 2bc291a60a9436c7da458c34fe4b7a7b
端口 2897 拆场后监听 PID: []
```

这一块是 **2026-10-23 06:49 的原始读数，取于决策 A 执行之前**，所以 `md5(原件)` 是当时钉住的
`2bc291a6…`；它与 `.superpowers/t8/t8_boot_witness.txt:20` 逐字一致。**不许**为了"跟当前钉值统一"
去改这一行 —— 那等于把一次真实观察改写成后来那个数的样子（§0.7 的 D 类同一条理由）。
当前钉值与换值经过见 §0.7。

三条读法要写清楚，别读成"全绿"：
* `/readyz` 的 `vector_store` 是 **`"status":"ok","healthy":false`** —— 组件在、但不健康（0.5 有账）。
* `_health_ping` 只证明**进程活着**（`app/main.py:388` 的 docstring 自己写着"不依赖任何外部服务"）；
  库连没连上、连的是不是副本，读 `/readyz` 的 `dependencies.database`（`hush_server.py:67-69` 同一条口径）。
* "拆场后监听 PID = `[]`"是 `port_listener_pids` 的**读数**；它读不到时会返回 `None`，
  而 `None` **不等于**"没人监听"（同一函数 docstring）。

### 0.3 口令从哪来（三个来源，优先级从高到低）

1. **`DEFAULT_ADMIN_PASSWORD` 环境变量** —— 最高优先级，也是生产形态唯一可接受的方式
   （不给就在生产分支拒绝启动：`app/core/config.py:576-578`）。只经进程环境给，
   **绝不写进任何会被归档的文件**（`.env.example` 里那一行是注释态的，判据盯着）。
2. **`data\.generated_admin_password`** —— F-1（N62）修后它是**开发态权威**：生成一次后
   **持久复用**（`app/core/config.py:259-266` 那条"已在 %s 生成开发态 admin 口令并**持久复用**"）。
   所以"文件里的值"就**是**本机 admin 的登录口令 —— 旧口径"这个文件不是凭据"作废（见 §6.1b）。
   形状读数（**只报长度与形状，不报值**）：`len=22 是否带 Hush-dev@ 前缀=False`
   ⇒ 本机这份**仍然是**修复前旧代码留下的轮转值（那个文件从头到尾没动过），
   但 2026-10-23 决策 A 之后库里 admin 的哈希**已经等于它** ⇒ 现在**不再不匹配**，
   0.7 那颗雷已拆除（重验：`.superpowers/t8/decA_evidence.py` 的 admin 登录 False→True）。
   ⚠ 上一版这里写的是"因此与库里哈希不匹配"，那是**改锚前的现状被当成了永久事实**
   （复审 `t8_review_decA.md` I-4）—— 凡是这种"本机现在如何"的句子，读的时候都要看它写于哪一次换值之前。
   自己看值（本机登录用，别贴进任何提交/工单）：`type data\.generated_admin_password`
3. **演示账号 `auditor`** —— 口令是源码字面量，来源 `app/scripts/bootstrap.py:101`
   （`demo_password = …  # 满足强度规则`，用到它的是 `:112`，`[DEMO]` 日志在 `:119`）。
   本手册**不贴这个值**：`docs/` 是入库的，而本子项目的口径是"凭证只经进程环境给、
   不落任何会被归档的地方"（Python 侧同一件事的实现是 `_boot_scrub_secrets`）。
   要看就读那一行：`findstr /N "demo_password" app\scripts\bootstrap.py`
   同一函数的 docstring（`:94`）写着"仅开发/测试环境执行"，守卫在 `:98-99`。

⚠️ `start.bat` 收尾那句"默认账户: admin / <字面量>"已经在本任务里换成来源指引 ——
它过去既贴了凭据值、又在本机是**假话**（F-1 修后生效口令来自上面 1/2 两个来源）。

### 0.4 HUSH 一条命令的跑法与退出码读法

```bat
.venv\Scripts\python.exe -X utf8 scripts\run_human_journey.py
```

真实输出（2026-10-23，`.superpowers/t8/t8_journey_run.txt`；首尾几行）：

```
PASS    boot_server —— http://127.0.0.1:8770 就绪，DB 副本=hush-audit.db（原件一个字节没动）
…
PASS    teardown_clean —— shutdown 拿到的那个直接 child pid=23980 已离场（rc=1）
PASS    teardown_scratch_removed —— hush-20261023-064344 已删除（`remove_scratch_dir` 本轮只被调用一次，R-H6）
PASS    teardown_no_repo_writes —— git 面没多出行，且原件库家族 3 项指纹纹丝不动（I-6 的两面证据都取到了）
PASS    check_ledger_complete(项数不许变少) —— 期望 103 项（从输入派生）；实发 103 项
小计: PASS=42 FAIL=30 BLOCKED=32（用时 11.7s；总预算 30 分钟只是对照，真按时间停下来的是 journey 6 分钟与 breadth 20 分钟这两道闸）
结论: 有 FAIL —— 见上，逐条有名有姓。
```

`echo %ERRORLEVEL%` 实测 = **1**。退出码表（源码在 `scripts/run_human_journey.py:55` 与
`:366-373` 的 `exit_code()`）：

| rc | 意思 | 本机今天 |
|---|---|---|
| 0 | 全 PASS | **不可达**（有 30 行 FAIL），我没跑出来过，别读成"验过 0" |
| 1 | 有 FAIL（哪怕同时也有 BLOCKED） | ✅ 实测 |
| 2 | **不是产品结论**：argparse 用法错误（`--only` 写错、多打一个 flag…） | ✅ 实测：`--nonsense-flag` ⇒ `error: unrecognized arguments: --nonsense-flag`，rc=2 |
| 3 | 没有 FAIL 但有 BLOCKED（不是绿灯） | **不可达**，同 0 |

其它入口（`--help` 的原文，`:3098-3113`）：`--serve-only` / `--port-file` / `--port` /
`--base-url` / `--json` / `--only`。其中 **`--base-url` 有副作用**：那句话写在台账 `j6b_second_approver_available` 行的 hint 里：
"用 `--base-url` 连别人的服务时这一行会往**那个库**注册账户；HUSH 默认自起自拆副本库，
别把它指到按 `.env` 起的原件库上"。这条警告是 §0.7 那颗雷的运行层入口之一，别当成客套话。

### 0.5 这台机器上哪些依赖是真的、哪些是装饰（以及"没读到"≠"BLOCKED"）

本机监听情况（`netstat -ano | findstr LISTENING`，2026-10-23 现量，端口号后跟 `listeners=N`）：
`:5173` 0、`:6379` 0、`:11434` 0、`:5432` 0、`:8000` 0（8136-8138 各有 1 行是**别的会话**的，
HUSH 与本任务都不碰）。

| 依赖 | 本机实情 | 证据 | 所以它今天算 BLOCKED 吗 |
|---|---|---|---|
| chromadb / 语义嵌入 | **装不上**（`chromadb>=0.4,<0.5` 在 cp312/Windows 无 wheel，N64/N77） | `/readyz` 的 `vector_store` = `healthy:false`；HUSH 固定注 `EMBEDDING_PROVIDER=hash`（`hush_server.py:341`） | ❌ 不算。向量那条路"能跑，但不是真嵌入" |
| 真模型（DeepSeek/Ollama） | 本机没有；`:11434` 无监听 | `/readyz` 的 `llm` = `available:true, provider:"mock"`；HUSH 注 `LLM_PROVIDER=mock` + `LLM_AUTO_FALLBACK_TO_MOCK=false`（`:339-340`） | ❌ 不算。mock 是**如实标注**的 mock（Phase 1 完成定义 #5） |
| PostgreSQL | 本机 `:5432` 无监听；开发态全程 SQLite 副本 | 上面的 netstat 读数；PG 的真跑记录在 §8（Phase 2/3 实测，一次性实例） | ❌ 不算，本轮剧本压根没读 PG |
| Redis | 本机 `:6379` 无监听 | `/readyz` 的 `cache` 那一支字段是 `items/max_size/approx_bytes/sweep_running` —— 那是**进程内** `app/infrastructure/cache.py:40 class Cache`，不是 Redis 客户端的形状 | ❌ 不算，Redis 没参与 |

⚠️ **这一族的账必须按实测写**：本轮 32 行 BLOCKED 逐条分类下来是
**15 行每 IP 限流闸 429**（`app/core/config.py:329 rate_limit_requests=60` +
`app/core/middleware_setup.py:125 window_seconds=60`，即 F-28 那一族）、
**9 行"该域无 UI 入口"（S 类）**、**4 行"没有无路径参数的写候选"**、
**3 行"第三查没有可直接 GET 的对象"**、**1 行"没有无路径参数的 GET 候选"** ——
**没有一行**的判词点名 chromadb / 真模型 / PG / Redis。
把它们写成"四类 BLOCKED"会是假账。反过来也有洞要说：**本轮台账里没有任何一行去读
向量/PG/Redis**，那三件在这台机器上的状态是"**没被读到**"，既不是 BLOCKED 也不是 PASS
（覆盖缺口，留给 Task 9 那一族）。

### 0.6 cmd.exe 与 Git Bash 的差异（照抄命令前先读这段）

* 上面 §0.2/§0.4 的代码块是 **cmd.exe** 写法（`set X=…` 只影响当前会话，
  `copy` 用反斜杠路径）。同一批变量在 Git Bash 里要写 `X=… Y=… .venv/Scripts/python.exe …`
  前缀形式或 `export`；`copy` 换成 `cp`，反斜杠换成 `/`。
* 本仓库所有门禁与文档口径用的解释器是 **`.venv/Scripts/python.exe`**（不是 PATH 上的
  `python` —— 那是没装依赖的裸 3.13，见 0.1 第 1 条）。
* Git Bash 里数反斜杠字面量要用 `grep -cF`（用 `-c` 不带 `-F` 时 `\S` 是未定义转义，
  会量出**假 0**），而且**每次重量**：2026-10-23 现量 `start.bat` ⇒
  `grep -c 'venv\Scripts' start.bat` = 0（假），`grep -cF 'venv\Scripts' start.bat` = 4
  （`:54`/`:55`/`:60`/`:75` 四行），`grep -cF 'venv\Scripts\activate.bat' start.bat` = 2
  （只有那两个存在性探测行）。R-H47 给的 2 是**改前**文件上 `-cF 'venv\Scripts'` 的数，
  同一个命令在新文件上现在是 4 —— 这类数隔天就必须重量，别抄上一轮的读数。
* 中文控制台（cp936）下 `findstr` / 本仓脚本的输出会被本地化，匹配"成功/失败"这类词
  比匹配数字更容易读错；要判成败一律取**退出码**，别取文案。

### 0.7 已拍板并执行：`data/.generated_admin_password` 的陈旧值 vs 钉住的开发库（决策 A，2026-10-23）

**拍板结果：A —— 接受库换值，让它重写一次，确认内容无损失后重锚（用户 2026-10-23 选定）。**
拍板时的形状：F-1 修后那个文件成为开发态权威口令，而它**当时**那份值与 `data/audit.db` 里
admin 的 bcrypt 哈希**不匹配** ⇒ development 形态的真启动会让 `app/scripts/bootstrap.py:54-65`
重写那一行哈希（一次性，之后就稳定），于是 `data/audit.db` 的 md5 从 `2bc291a6…` 变成当前钉住的值。

**执行方式（2026-10-23 10:29，没有跑 `start.bat`）**：用最小触发 —— 只调
`app/scripts/bootstrap.py` 的 `ensure_default_admin`，不插演示数据、不碰别的表；
动手之前先取带时间戳的库副本 `backups/audit.db.pre-A-20261023-102936`（它的 md5 就是旧钉值）。
"内容无损失"不写成断言，写成一条谁都能重跑的判据：`.superpowers/t8/decA_evidence.py`（**只读**，
对任意两个库文件各算一遍逐表行数 + admin 哈希指纹 + 口令是否匹配），读数存在
`.superpowers/t8/t8_decA_evidence.txt`，当场判定 PASS 的六条是
**表数 18 → 18 / 逐表计数完全一致 / md5 换值 / admin 哈希指纹 `ae1ea14479b23813` → `6677a410b01b12ce` /
admin 登录匹配 False → True / auditor 登录匹配 True**。
（这个脚本本身是补出来的：改锚当时的读数只落在 `.superpowers/tmp/`，那目录被 gitignore，
一次 `git clean -dx`（或换一台机器 clone）就没了 —— **前提只有可重跑才算前提**。）

代价的**真实大小**——先说结论：**"多少处"这个问题本身问错了**，因为同一个东西按范围能从 23 涨到 56，
而其中大部分**根本不该改**。下面两套范围是**改前**（2026-10-23 09:2x，决策 A 执行之前）在本工作树上的现量：

```
grep -rc 2bc291a… --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=__pycache__ \
     --exclude-dir=.superpowers --exclude-dir=.codeartsdoer --exclude-dir=backups .   → 10 文件 / 23 行
git grep -c -F "2bc291a…" -- .                                                       → 42 文件 / 57 行
```

第二个数**在 `5433b09` 上可以一字不差重测**（`git grep -c -F "<全值>" 5433b09 -- .`）。
本文 09:2x 那次读到的是 41 文件 / 56 行 —— 少的那 1 文件 1 行是那次现量之后又落进 `.superpowers/`
的一件工件；独立复审（`task-8-review-fix3.md` I-2）抓的就是这个，因为它量的是**自己那一轮之后**的树。
（本文引用的 `task-8-review-fix*.md` / `task-9-brief.md` / `progress.md` 都在 `.superpowers/sdd/` 下，
**那棵树是 git-ignored 的**（`.superpowers/sdd/.gitignore` 内容 `*`，同一条声明见 `docs/KNOWN_GAPS.md` 顶部）
⇒ 新克隆上这些路径不存在；本轮的 **pytest 判据一条都不依赖它们**（它们读的是 tracked 的
`.superpowers/t8/` 工件与仓库内文件），但有一处例外要按**真实的量**说，而不是按我第一次以为的量说：

* 我先前在这里写过"台账里曾有**两条**读的是 gitignored 的 `tmp/`"，并用"把那两个文件挪开再跑台账"
  当作全新克隆的模拟。**那条模拟的范围是我猜的**：独立复审（`t8_review_decA.md` I-5）数出来是
  **110 行里有 12 行**读 `.superpowers/tmp/` ⇒ 我只验了 12 分之一，却写成了"台账已可移植"。
  这是"用一次窄验证支撑一句宽结论"，本仓第三次栽在同一件事上。
* 现在的处置是完整的：那 12 行引用的 10 个工件已**原样复制**进 tracked 的 `.superpowers/evidence/`
  （复制前逐本扫过凭据：`Bearer <token>` 这类占位与端点名 79 行，口令/密钥字面量 0 行 —— 这一步不许省，
  把运行日志搬进仓库就是把它们交给归档），12 行全部重指向；重钉后**原 110 行全 PASS、0 DRIFT**
  ⇒ **换路径没换数值**（小计行、档位行、变异行读到的还是同一串）；连同这条自检行是 **111 PASS / 0 ERROR**。
* 回防做成了一条台账行：`t9-ledger-no-ignored-paths`（钉 **0** = 没有任何一行再引用 `tmp/` 或 `sdd/`），
  它的可红性当场演示过（在副本里加一条读 `tmp/` 的假行 ⇒ 计数变 1）。**边界也写进行注释里**：
  它按目录名黑名单判，不是真查 `git ls-files`（那需要 `safe.directory` 且值带中文盘符，
  写进台账命令行就是 cp936 的雷）⇒ 新增别的 ignore 目录时这条**不会**红，别把它当完备。
⇒ 这一条不是别人的错，是本节那条"每次动到本文都要重量"被**本节自己的提交**违反了一次。

**两数都只在那一刻真**：往仓库里多提交一份带这个指纹的工件，42/57 就漂 ——
上一轮我在这同一页里留下的"39/54"就是这样过期的（它是那一次提交的现量，不是假数，但已经不该再读成现数）。
⇒ 所以这两行**每次动到本文都要重量**，别抄。
执行之后，同一个命令量的已经**不是"要同步几处"，而是"作废值还剩几处"** —— 现量在本节最后一条。

差额 34 行全在 `.superpowers/` 下（32 个文件；`5433b09` 上可重测：`git grep -c -F "<全值>" 5433b09 -- .superpowers`），
其中只有 3 行是台账的钉值（下面 B 类），
其余 31 行是**历史工件**：20 行是 `[N71 哨兵] CLEAN … 2bc291a…` 这条门禁输出的原样记录，
另 11 行是我在报告/提交消息草稿/一次性脚本里**引用**它时抄下的字面量。
库一旦变，这些行**必须保持原样** —— 重钉它们等于把"当时确实是那个指纹"这条证据改掉，那是造假不是维护。
⇒ 按"要不要动"分四类（**B 是从 `.superpowers` 里挖出来的那一小块，不与 D 重复计数**）。
下表描述的是**拍板前**的分布 —— 它就是当时给拍板人看的那张账，执行按它做，数字不跟着执行结果改：

| 类 | 数量（**改前**现量） | 是什么 | 库变了要不要动 |
|---|---|---|---|
| **A｜会因库变而失败的活码** | 2 个文件里的 2 行：`scripts/hush_server.py:65`（`DEV_DB_EXPECTED_MD5` 常量）与 `tests/test_hush_server.py:137`（字面量比对）。**另有两处相关但不含字面量**：`test_hush_server.py:668` 拿 `data/audit.db` 真 md5 与常量比（库一变它就红），`tests/conftest.py:31` 只是**注释**里写了这个值（哨兵默认取会话开始时的指纹，可覆盖路径是 `AUDIT_DB_EXPECTED_MD5`，`:33` 自己就写"不硬编码" —— 我上一版把它算成"期望值"，那句是错的，现在归到 A-注释） | 门禁本体 | **要**：改那 2 行字面量 + 顺手改 conftest 那条注释 |
| **B｜台账钉值** | 2 个文件 / 3 行：`hush.tsv` 命令里 2 处 + `hush.tsv.expected` 1 处 | 声明式账本 | **要，但不是手改**：跑 `claims-check.sh --update` 重钉，手改会让"命令与钉值"脱钩。**注意这本 checker 在仓库外**（`~/.qoder-cn/skills/evidence-grade-report/scripts/`）⇒ 新克隆的机器上没有它，此时正确动作是**删掉那 3 行钉值**（宁可少一行账，不要一行假的），并把"是否把 checker vendored 进仓库"交给 Task 9 决定 |
| **C｜说明性文字** | 20 行：本手册 5、`docs/DEPLOYMENT.md` 1、`docs/KNOWN_GAPS.md` 3、迁移 docstring 1、Phase 3 计划 3、HUSH 计划 5、HUSH 规格 2 | 文档 | **要**（不改就是错的说明书）；其中 6 行（KNOWN_GAPS 3 + Phase 3 计划 3）落在 **R-H9 冻结、另一个会话手上**的两个文件里 |
| **D｜历史工件** | 30 个文件 / 31 行（= `.superpowers/` 的 34 行减去 B 类那 3 行）：其中 20 行是 `[N71 哨兵]` 输出、11 行是我在报告/消息草稿/一次性脚本里抄的字面量 | 当时那一遍的原始输出 | **不许动**（动了就是改证据）。新增说明只写文档，别再抄全值 |

**四类要能加回去**：A(3 行，含 conftest 那条注释) + C(20) = **23** = 第一个范围的全量；
再 + B(3) + D(31) = **57** = 全部 tracked 的全量（`5433b09` 现量）⇒ 类之间不重叠、加起来等于总量，
这才叫分类而不是换了个说法（上一版我把 B 既算进 `.superpowers` 又单列，账就多算了 3 行；
这一版先前写的"= 56"又少算了 1 行，因为 D 在这一轮里自己长了一行 —— 两条都由复审 I-2 抓到）。

⇒ 一句话给拍板的人：**要同步的是 A 的 2 行字面量 + conftest 的 1 条注释 + C 的 20 行说明 + B 的 3 行台账（自动重钉），共 26 行；D 的 31 行谁也别去改它。**
"必须一次提交重钉全部 N 处"这个老规矩的正确版本是：**同一次提交里改完 A 与 C**（B 顺带），
**D 保持原样**，并且提交消息里写明"D 类未动及其理由"——
否则下一个人拿着"全部重钉"去 `sed` 一遍 `.superpowers/`，就把这仓库做过的所有验证记录抹平成同一句话了。

四段口径历史也留着，因为它们就是这条账的性质记录："四处钉值"（目测，错）→
"7 文件 / 11 处"（**范围是手挑的文件清单，于是清单的长度被当成总体的大小**）→
"10 文件 / 23 处"（范围写死之后第一个诚实的数，但仍**不含** `.superpowers`，容易被读成"全部"）→
"39/54、41/56"（两个**当时为真**的现量，被随后的提交各自涨过 —— 复审 I-2 在 `5433b09` 上重测出
42 文件 / 57 行，也就是说**本节自己那条"每次动到本文都要重量"被本节自己的提交违反过两次**）→
今天这张按"要不要动"分类的表。**任何单一数字都要连同范围（以及"在哪一刻、哪棵树上量的"）一起给，
否则它下一个读者手里就是一颗雷。**

补两条动作约束（原表已被上面那张"按要不要动"分的表取代，别留两份互相矛盾的清单）：

* **改之前先取带时间戳的库副本**，再动 A 类那 2 处；A 与 C 必须在**同一次提交**里改完
  （B 类用 `--update` 顺带），否则中间任何一刻跑全量套件都会红在"半改状态"上。
* 本文其余散文一律用截断形式 `2bc291a…` 指代，不再新增全值引用 ——
  因为**多一处诚实引用，同步面就涨一处**；写法要朝"少钉全值、多写怎么量"的方向收敛。

当时摆出的三个处置（**A 已被采纳并执行**，B/C 留档说明为什么不选）：

* **A｜让它重写一次**：接受 md5 变化，跑一次开发态启动，人工确认库内容无损失（逐表数一遍），
  然后按 §0.7 的四类处置：同一次提交里改完 A（活码）与 C（说明文字），B（台账）走 `--update` 重钉，
  D（历史工件）**不动**。**本节不重复任何数字** —— 这里先后出现过 4、11、13、23 四个"总数"，
  每一个都是某个扫描范围的总数，而"该改哪些"取决于条目属于哪一类；
  唯一的维护处是 §0.7。代价最小、动作最大。
* **B｜换靶**：把开发态 `DATABASE_URL` 指到副本/另一份库，钉住的这份继续当锚。
  代价：本机 `.env` 是用户自己的文件（本任务不许动），且 §0.2 那条"只有副本能跑"要长期写明。
* **C｜显式给 `DEFAULT_ADMIN_PASSWORD`**：用进程环境变量把那个陈旧文件值**顶掉**，
  于是 bootstrap 不再需要重写哈希。代价：口令来源从此多一条"必须记得设 env"的运维规矩，
  而 `data/.generated_admin_password` 里那份陈旧值仍然躺在那个文件里（下次有人不设 env 就复发）。

**拍板与执行都已完成**（A，2026-10-23）；§6.1b 那条"更新四处钉值"的旧说法已按本表更正。

执行后的现量（数字与逐文件清单在 `.superpowers/t8/t8_decA_spread.txt`；命令只在台账那三行里，
本文不复述第二份 —— 两处范围一起给，别只抄一个）：

| 范围 | 当前钉值（新） | 作废值（旧）还剩 |
|---|---|---|
| **范围一**（工作树，排除 `.superpowers`/`backups` 等）= 人会去改的那份同步面 | **7 文件 / 12 行** | **3 文件 / 9 行** |
| 范围二（tracked，`git grep`）——**只作坐标，不是要维护的数**：每归档一份读数日志它就变大 | **27 文件 / 40 行**（2026-10-23 Task 9 修复轮 R3 的索引上量） | **39 文件 / 47 行**（同一棵树） |

**为什么只钉范围一**：范围二里 `.superpowers/` 那一大半是**取证与门禁读数**（D 类，本来就该逐字印着当时的值），
它们随每一次"留档"增长 —— 上一轮 R2 报"文档说 20/30、实测 21/31"，这一轮同一格又变成 27/40，
**而这两个变化都不是缺陷**。要维护的是范围一那三行台账钉值（`t8-md5-pin-files` / `-occurrences` /
`t8-md5-retired-occurrences`，现量 7 / 12 / 9，**不受新增读数影响**）；
范围二谁要复核就跑：`git grep -c -F "<全值>" HEAD -- .`（把全值从上面那三行台账命令里取，别抄进文档）。
范围一那 7 个文件（逐文件清单在 `.superpowers/t8/t8_decA_spread.txt`）是：
`scripts/hush_server.py`、`tests/conftest.py`、`tests/test_hush_server.py`（A 类 3 行）、
`docs/OPERATIONS.md`、`docs/DEPLOYMENT.md`、HUSH 计划（5 行）、HUSH 规格（2 行）—— 一共 12 行。

范围一那 9 行旧值**没有一行是活的期望值**，逐处都对得上本表的"不许动"或"引文"：
`docs/KNOWN_GAPS.md` 3 + Phase 3 计划 3 = **6 处落在 R-H9 冻结、另一个会话手上**的两个文件里，
本轮不动、已登记（台账行 `t8-md5-retired-occurrences` 钉的就是这个 9）；
`docs/OPERATIONS.md` 3 = §0.3 的实跑读数引文 + §8.4c 的 Phase 3 真跑记录 + §8.6 的作废清单。

改前那 23 行到今天加得回去，靠的是这次执行对 17 处做了**三种**不同动作（不是一种）：
**12 处换成新全值**（A 类 3 + C 类里该跟着钉值的 9）、**3 处改成不含全值的散文**
（本节开头、§6.1 那条后果链、迁移文件 docstring —— 它们只需要说"换过一次值"，不需要复制指纹）、
**2 处还原成旧全值**（§0.3 的 06:49 实跑读数与 §8.4c 的 Phase 3 真跑记录 —— 那是**引文**，
把它们改成新值就是把一次真实观察改成后来的样子，正是 D 类防的事）。
再加 §8.6 新写的一行作废登记 ⇒ 12 新 + 9 旧 = **21** = 23 − 3 + 1。
范围二在 `5433b09` 上是 **42 文件 / 57 行**（全是作废值，`git grep -c -F "<全值>" 5433b09 -- .` 可重测）；
执行后同一格的现量见上面那张表（**它随留档变大，不是漂移**）；
涨出来的行是**取证工件自己逐字印了 md5**
（`.superpowers/t8/apply_decA_sync.py` 的搜索串、`t8_decA_evidence.txt` 的前后读数）——
这就是上面"多一处诚实引用，同步面就涨一处"的现场：**取证值该进工件，不该再进散文**。

⚠ 上面代码块里的 needle 是**截断形式**（`2bc291a…`）—— 照抄进终端会得到 2 文件/5 行这种错数
（复审 M-3）。真要跑就补全值，而全值只准存在于台账那三行的命令里（`.superpowers/claims/hush.tsv`
的 `t8-md5-pin-files` / `-occurrences` / `t8-md5-retired-occurrences`）⇒ **一个值的权威副本只有一份**，
散文与代码块都只指它，别再抄第二份。

### 0.8 手工对原件库写过一次之后，下一场 pytest 会红在整轮守卫上（F-15，2026-10-23 现场）

**现象**：决策 A 之后第一次全量 `pytest tests/ -m "not slow" -q` = **1757 passed / 9 skipped / 8 deselected / 1 error**、
`rc=1`。那条 ERROR 挂在 `tests/test_workflow.py::TestImports::test_all_imports` 的 **teardown** 上，
而真正抛断言的是会话级 autouse 守卫 `tests/test_hush_server.py:82`
⇒ **teardown 归属 ≠ 肇事测试**，读错误时先认得出这个形状，别去修 `test_workflow`。
判词的实质只有一句：`audit.db-shm: 消失了`；同一次运行末行是 `[N71 哨兵] CLEAN … md5=e3bc…`
⇒ **主文件一个字节没变**。

**已排掉的（每条都有现量，不是推理）**：① 不是"数据被写坏"——主文件的 md5 没进漂移表；
② 不是"某条用例把原件当了靶"——`--collect-only` 一趟（1766/1774 收集，不执行任何用例）前后 `data/`
里旁路文件计数都是 **0**，再单独跑五个最像的嫌疑文件（`test_core` / `test_database_init_mode` /
`test_dbconn_uses_settings` / `test_fk_reality` / `test_r14_config_centralization`）逐个查，
**全部 rc=0、旁路计数 0、md5 未变**。
**机制（现场支持，未做端到端复验）**：守卫打印的两个纳秒值换算过来是
**ctime = 10:29:56**（正是决策 A 用 `ensure_default_admin` 重写哈希的那一分钟）与
**mtime = 10:44:52**（我第一次跑 `decA_evidence.py` 的那一分钟）⇒ 那两个旁路文件是**改锚自己留下的残渣**，
后来被某一次干净关闭回收 ⇒ 那一趟守卫必然红。**反证**：残渣不存在之后重跑同一条命令 =
**1757 passed / 9 skipped / 8 deselected / 0 error、rc=0**（20:04）。

**处置（没有放宽任何判据）**：手工对原件库做过一次写之后，要么**当场把旁路收干净**（一次 checkpoint +
干净关闭），要么先跑一趟短套件把残渣消耗掉，再去量全量基线。守卫的判词现在写明两条排查方向
（①漂移项里有主文件 md5 = 真有写；②只有 `-wal`/`-shm` 出现/消失而 md5 未变 = 多半在回收上一场的残渣），
而它"只比净差、看不见过程"这条边界写进了它自己的 docstring ⇒
**它红 ≠ 一定有写；它绿 ≠ 一定没人打开过原件库**。要抓"谁打开了原件库"得换机制
（会话级 autouse 包一层 `sqlite3.connect`/`aiosqlite.connect`，命中原件路径就记下测试名与行号），
那是 Task 9 的可选做，不是把这条改松的理由。

## 1. 启动与停止

### 本地开发

```bash
# 启动
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

# 或使用脚本
python scripts/quick_start.py
```

> ⚠️ 上面这几行在本机**照抄跑不通**，可照抄的正确起法与逐条实测在 **§0**（HUSH Task 8）：
> `--host 0.0.0.0 --port 8000` 既把服务开放到所有网卡、又撞 HUSH 的保留端口 `:8000`（R-H42）；
> `scripts/quick_start.py` 的 `PROJECT_ROOT` 是死路径 `E:\audit`（KNOWN_GAPS N96，本机无 E: 盘）；
> 而 `.env` 里 `WORKERS=2` + SQLite 是代码拒绝的组合（`app/main.py` 的 `resolve_worker_count`）。
### Docker

```bash
# 启动
docker-compose up -d

# 查看日志
docker-compose logs -f api

# 停止
docker-compose down

# 重启
docker-compose restart api
```

## 2. 健康检查

| 端点 | 用途 |
| --- | --- |
| `GET /api/_health_ping` | 轻量探针(无依赖) |
| `GET /api/v1/health/live` | 存活探针 |
| `GET /api/v1/health/ready` | 就绪探针(综合检查) |
| `GET /api/v1/health/detailed` | 详细健康(含依赖) |
| `GET /api/v1/system/metrics` | Prometheus 指标 |

## 3. 日志

### 查看实时日志

```bash
# Docker
docker-compose logs -f --tail=100 api

# 本地
tail -f logs/audit.log
```

### 日志结构

```json
{
  "timestamp": "2026-06-08T13:14:56.123Z",
  "level": "INFO",
  "logger": "audit.api",
  "message": "...",
  "request_id": "uuid",
  "user_id": "uuid",
  "duration_ms": 45.2
}
```

## 4. 常见问题(故障排查)

### Q1: 启动报 SECRET_KEY 错误

**解决:** 设置 `SECRET_KEY` 环境变量,或留空让系统自动生成并持久化到 `data/.secret_key`。

### Q2: 数据库表不存在

**解决:** 运行 `python -m app.scripts.bootstrap` 或重启服务(自动建表)。

### Q3: 端口被占用

服务会自动 +1 尝试(最多 10 次)。若仍冲突:
```bash
lsof -i :8000  # 查看占用
kill -9 <pid>  # 释放
```

### Q4: Chroma 损坏

```bash
# 自动修复(开发模式)
python scripts/rebuild_vector_index.py

# 手动清理
rm -rf data/chroma/*
python scripts/import_seed_knowledge.py
```

### Q5: 限流太严

- 调整 `RATE_LIMIT_REQUESTS`(默认 60/分钟)
- 加白名单:在 `app/middleware/__init__.py` 中扩展

### Q6: 慢请求

- 查看 `audit_api_request_duration_ms` 指标
- `SLOW_REQUEST_THRESHOLD_MS=1000` 触发慢请求日志
- 检查 DB 慢查询: `audit_db_slow_queries_total`

## 5. 性能调优

### 5.1 数据库

- SQLite: 适合小规模(< 1000 并发)
- Postgres: 调大连接池 `pool_size=20, max_overflow=40`

### 5.2 缓存

- 启用 Redis:`REDIS_URL=redis://...`
- 调整 TTL:`CACHE_TTL_SECONDS=600`

### 5.3 Worker 数

- 经验值:`workers = 2 * CPU_cores + 1`
- 监控:CPU < 70% + QPS 满足即可

## 6. 安全

### 6.1 密钥轮换

```bash
# 1. 生成新密钥
python -c "import secrets; print(secrets.token_urlsafe(43))"

# 2. 更新环境变量并重启
# 3. 旧 JWT 全部失效,用户需重新登录
```

### 6.1b 开发态 admin 口令指针文件（`data/.generated_admin_password`）

HUSH Task 3 把 N62 修成"生成一次后复用"之后，这个文件里的值**就是**本机 development 的
生效 admin 口令 —— 它不再是"每次轮转的参考值"，所以旧口径"这个文件不是凭据"作废（评审 I-2）。

- **`chmod 600` 在 Windows 上不给保护**：`os.chmod` 只映射只读位，不改 DACL。本机
  `icacls data/.generated_admin_password` 实测是 `NT AUTHORITY\Authenticated Users:(I)(M)` +
  `BUILTIN\Users:(I)(RX)` —— 任何本机登录用户都**读得到、也改得动**。代码注释已改成这句实话，
  别再按 `chmod` 宣称隔离。要真收紧，得改 ACL（Windows 上以该用户身份执行）：

  ```bat
  icacls data\.generated_admin_password /inheritance:r /grant:r "%USERNAME%:F"
  ```

  这条命令删掉继承、只留当前用户 Full。它**不影响服务账号**：uvicorn 由谁启动就必须是谁，
  否则下一次 dev 启动读不到口令、会去生成一份新的（于是库里 admin 的哈希也被 bootstrap 重写）。
  收紧之后请把 `icacls` 的输出一并留在工单里，别只写"已收紧"。
- **哈希不匹配的后果链（2026-10-23 已兑现一次，即决策 A）**：文件里的值与 `data/audit.db` 里
  admin 的 bcrypt 哈希不匹配时（F-1 修后本机就是那个状态 —— 文件里是修复前旧代码留下的 22 字节轮转值），
  development 启动时 `app/scripts/bootstrap.py:54-63` 会把 admin 的哈希**重写成文件里的值**，
  于是钉住的 `data/audit.db` md5 换值。真实发生的就是这条：2026-10-23 由 `ensure_default_admin`
  一次性触发，`2bc291a6…` → §8.6 现在钉的那个值；改前后逐表计数一字不差，只有那一行哈希变了，
  取证脚本与读数在 `.superpowers/t8/decA_evidence.py` / `.superpowers/t8/t8_decA_evidence.txt`。
  换值会连带让 N71 哨兵、HUSH 的 `original_db_anchor_check` 与各处文档钉值报红 ——
  那是**预期的报红**，不是新缺陷；处置是人工确认库内容无损失后**按 §0.7 的四类划分**同步
  （"要同步几处"从来不是一个数，本节下面那条更正就是为它写的），并把这次换值记进 progress.md 的运维公告。
  不想让它生效，就用 `DEFAULT_ADMIN_PASSWORD` 环境变量显式给一个。
  **（2026-10-23 复测更正：上面这句"四处钉值 / 更新四处"是目测，错的。
  这个数在本文先后被写成 11 处、13 处、23 处、54 处 —— 每一个都是"某个范围的总数"，
  而**该改多少**取决于条目属于哪一类，不是一个数。
  全量口径、四类划分（A 活码 / B 台账 / C 说明文字 / D 历史工件）与每类"要不要动"
  **只在 §0.7 一处给**，本节与其他章节不再复述数字，只指向它 ——
  上一轮我就是在"改了一处、别处还留着旧数"上被抓了两次。）**
- **路径从仓库根解析**，不再跟着启动目录漂（评审 I-2：相对路径时换个 cwd 启动会在 temp 下
  另建一份，同机两份"生效口令"）。`data/.secret_key` 同一口径。

### 6.2 审计日志

- 留痕落在数据库表 `audit_events`，每行带 HMAC-SHA256 链（`prev_hash` 指向
  `seq-1` 的 hash），密钥来自 `SECRET_KEY`；空密钥直接拒绝构造（Phase 1 Task 4）。
- 离线校验：`python scripts/verify_audit_chain.py`
  - 退出码 `0` = 链连续且逐行 HMAC 对得上
  - 退出码 `1` = 有行被改过/删过，输出点名断裂的 `seq`（含 `seq` 空洞 = 尾部被删后重写）
  - 退出码 `2` = **验不了**（`EXIT_CANNOT_VERIFY`：连不上库、表不存在等）。这一态和
    `1` 的区别是"结论没取到"而不是"链坏了"，运维读数时千万别把它并到"链是好的"里
  - 退出码 `3` = 表是空的。**没有轨迹不等于合规**；确认是全新部署才用 `--allow-empty`
  - 全部行 HMAC 失败而链号连续时，输出提示"可能是密钥轮换"（`reason=suspected_key_change`），
    但这只是推断：逐行改写全部内容也会是这个形状（KNOWN_GAPS.md N49）
  - 与 `scripts/prove_pg_readiness.py` 的**结论态**不是同一套（那份的结论是 `0/1/3/4`，
    "连不上 PG"走 `1` 而不是 `2`），两张表并排写在 8.4，别记串。
    **但两边的 `2` 都会因用法错误出现**（2026-10-21 实测五个脚本 `--bogus-flag` 一律 exit 2，
    argparse 自己退的）。本脚本尤其要当心：它的 `2` **一码两用** —— 既是结论态"验不了"，
    又是 argparse 的用法错误，`verify_audit_chain.py --bogus-flag` 实测就退 2。
    读到 2 先看输出行，别直接归因成"连不上库"。
- ⚠️ 本段过去写作"自动哈希链校验(R116 已验证)"：那条指的是 `app/security/audit.py`
  里的实现，而它的 `AuditLogger.default()` 用 `secret=""`、`verify_hash_chain`
  在全仓 0 调用点 —— 等于从未生效（KNOWN_GAPS.md N45）。上面这条才是现在真的在跑的路径。
- `logs/audit.log.jsonl` 自 Phase 1 Task 4 起默认**停写**（`AUDIT_LOG_JSONL_MIRROR=false`）。
  需要文件镜像临时打开；依赖该文件的采集/ELK 管道需要改读库表。
  打开后覆盖的事件集合与内部写路径无关（批 2b G7）：`flush()` 与 `log_in_transaction()`
  （登录/MFA 走后者）都写同一份镜像，且都**在碰数据库之前**写 —— 这份文件的用途正是
  "库不可用时还剩什么"。代价如实说：镜像记的是"尝试记录的全集"，因此里面可能出现最终
  没落库的行（留痕在调用方事务的 SAVEPOINT 里，请求回滚它就一起没了）；两个方向都不要
  被读成"链"。权威记录始终是 `audit_events`。
- 导出:`GET /api/v1/audit/export`；查询：`GET /api/v1/audit-events`、
  `POST /api/v1/audit-events/verify`（均需 `Resource.SYSTEM` 权限，即 admin/superadmin）

#### 6.2b 链号计数器 `audit_seq_counter`：它坏了是什么形状、怎么安全补回水位

链号不再由库端自增发（PG 侧的 SERIAL 已由迁移 `2026_10_20_audit_seq_allocation` 摘掉），
而是由 `audit_seq_counter`（`name='audit_events'` 一行）在同一事务里 `UPDATE … RETURNING` 发。
两个运维事实都要记着：

- **`DELETE FROM audit_events` 拨不回号**。计数器是链状态的一部分，删行不碰它，
  所以删空重长的链首行不是 1，`verify_chain` 会报 `chain_head_not_first`
  （用例：`tests/test_chain_concurrency.py::test_wiping_rows_but_keeping_the_counter_is_a_reportable_chain_head_on_pg`）。
- **计数器那一行本身丢了，是响亮失败，不是静默补号**。链上已有 `[1, 2]` 时把那行删掉，
  `next_event_seq()` 会补一行 `value=0` 并发出 **1** 号，紧接着的审计写直接撞主键
  （`IntegrityError: duplicate key`），已有行一字不动、链仍验得过。
  注意这条与迁移的播种**口径不同**：迁移是按 `COALESCE(MAX(seq), 0)` 接水位，
  而分配器补行是按 0 —— 所以恢复时不许"让它自己补"，要显式补回水位。
  用例：`test_losing_the_counter_row_on_a_populated_chain_is_a_loud_failure_on_sqlite` / `…_on_pg`。

安全补回水位只有两条路，都在**没有并发写链**的窗口里做（`workers>1` 时先停写）：

```sql
-- 1) 行还在、只是被 UPDATE 到低于 MAX(seq)：抬回水位（幂等，绝不把号发回到已用过的区间）
UPDATE audit_seq_counter
   SET value = (SELECT COALESCE(MAX(seq), 0) FROM audit_events)
 WHERE name = 'audit_events'
   AND value < (SELECT COALESCE(MAX(seq), 0) FROM audit_events);
```

```bash
# 2) 行没了：重跑那一步迁移，让播种语句按 MAX(seq) 接回去（迁移本身幂等，实测两引擎 exit 0）
DATABASE_URL="<一次性/受控库>" .venv/Scripts/python.exe -X utf8 -m alembic downgrade -1
DATABASE_URL="<同一个库>"   .venv/Scripts/python.exe -X utf8 -m alembic upgrade head
```

补完必须当场核对，两个数都对才算恢复：

```bash
DATABASE_URL="<同一个库>" .venv/Scripts/python.exe -X utf8 scripts/verify_audit_chain.py   # 期望 exit 0
# 且 select value from audit_seq_counter where name='audit_events' >= select max(seq) from audit_events
```

**绝对不要**手填一个比 `MAX(seq)` 小的值：那等于把上面用例里那次 `duplicate key` 搬到生产上，
而且第一次冲突之前会先把链写成 `prev_hash` 断头的形状（N46 那一族，不可恢复）。
`downgrade base → upgrade head` 也不要用在有声名库里 —— 它 drop 的是整个 schema。

## 7. 灾难恢复

### RPO / RTO

| 场景 | RPO | RTO |
| --- | --- | --- |
| 单实例 | 0(本地持久化) | < 1min(重启) |
| Postgres | 5min(WAL 归档) | 30min(冷备恢复) |

### 流程

1. 启动备用实例
2. 恢复数据库(从备份)
3. 启动 API
4. 验证健康检查
5. 切流量

---

## 8. 开发机上的临时 PostgreSQL 实例（PG 侧实测用，Phase 2 Task 6A）

这一节存在的理由：**"PG 上应该没问题"在本仓长期只是推理**。Phase 1 全程在 SQLite 上验证，
`docker-compose.prod.yml` 与 `.github/workflows/main-ci.yml` 里都写了 `postgres:16-alpine`，
但从未真跑过。本机第一次有 PG 就抓到三条静默失败（`alembic upgrade head` 逐条打印、exit 0、
整个 schema 被回滚 —— `run_async_migrations()` 没 commit；trigram GIN 建在
`CREATE EXTENSION pg_trgm` 之前；`try/except Exception: pass` 把第一条真错误打成
一堆 `current transaction is aborted`）。所以规矩是：**任何 PG 结论都要带命令与真实输出**，
跑不了就写 BLOCKED 并说清缺什么，不许用推理代替实测。

### 8.1 先探可达性，再谈安装

```bash
curl -sI https://get.enterprisedb.com/postgresql/ | head -3
```
拿不到 200 就**停在这里**（PG 侧结论直接标 BLOCKED），后续步骤不许用推测补。
可达时选**不动系统**的路径：EDB 便携 zip 解压即用 —— 不装服务、不注册开机启动、
不改 PATH、不动注册表、不提权。本机实测包：`postgresql-17.11-1-windows-x64-binaries.zip`
（340,719,294 字节；解压前 `zipfile.ZipFile(p).testzip()` 应为 `None`，21903 个条目）。

### 8.2 架起来（initdb → pg_ctl → createdb）

```bash
PGHOME=/c/Users/admin/backups/pg17      # 示例：工作区之外，git 看不见；口令文件也放这里
mkdir -p "$PGHOME" && cd "$PGHOME"      # 二进制解压在 $PGHOME/pgsql，集群数据用 $PGHOME/data

# 口令现场生成、不落档：不进命令行参数、报告、提交或任何仓库文件。
# cwd 必须还是 $PGHOME（下面那条 open 写的是相对路径 pgpass），解释器给绝对路径：
PYBIN="<仓库根>/.venv/Scripts/python.exe"    # 例：/d/工作/audit/.venv/Scripts/python.exe
"$PYBIN" -c "import secrets;open('pgpass','w',newline='\n').write(secrets.token_urlsafe(24)+chr(10))"
chmod 600 pgpass

./pgsql/bin/initdb.exe -D data -U audit_test -A scram-sha-256 --pwfile=pgpass -E UTF8 --locale=C
```

起服务 —— **运维坑 1：`pg_ctl` 的 stdout 不能被管道**。`pg_ctl … | tail` 永不返回
（它拉起来的子进程占着那条管道），本仓的控制者第一次就这么挂过一回；顺手 `< /dev/null`
关掉 stdin：

```bash
./pgsql/bin/pg_ctl.exe -D data -o "-p 5433 -c listen_addresses=127.0.0.1" -l pg.log -w -t 30 start < /dev/null
./pgsql/bin/pg_ctl.exe -D data -o "-p 5433 -c listen_addresses=127.0.0.1" -l pg.log -w -t 30 status < /dev/null
```

**运维坑 2：postmaster 是"启动它的那条命令"的子进程**。在工具/CI 里把那条后台任务杀掉，
数据库就跟着死；要停就走 8.5 的 `pg_ctl stop`。

```bash
export PGPASSWORD="$(tr -d '\r\n' < pgpass)"      # 只走环境变量，不进命令行
./pgsql/bin/createdb.exe -w -h 127.0.0.1 -p 5433 -U audit_test audit_probe1 < /dev/null
./pgsql/bin/psql.exe -w -h 127.0.0.1 -p 5433 -U audit_test -d audit_probe1 -c "select version();" < /dev/null
# 实测返回：PostgreSQL 17.11 on x86_64-windows, compiled by msvc-19.44.35228, 64-bit
```

`psql` / `createdb` / `dropdb` 一律 `-w`（不弹交互提示）且 `< /dev/null`。
只绑 `127.0.0.1:5433`，不对局域网开放。

### 8.3 用它跑迁移验证（前缀只认两种）

`app/core/config.py` 的校验只接受 `sqlite+aiosqlite:///` 与 `postgresql+asyncpg://`，
写成 `postgresql://` 会当场被拒（CI 在 `main-ci.yml:301-302` 已经踩过）；asyncpg 0.32.0
已在 `.venv` 里，不需要装东西。

```bash
cd <仓库根>
export PROVE_PG_DATABASE_URL="postgresql+asyncpg://audit_test:$(tr -d '\r\n' < "$PGHOME/pgpass")@127.0.0.1:5433/audit_probe1"
.venv/Scripts/python.exe -X utf8 scripts/prove_pg_readiness.py --allow-destructive
```

`--allow-destructive` 那条会跑 `upgrade head → downgrade base → upgrade head → check`，
**会 drop 目标库的 schema**，所以 `audit_probe1` 必须是刚 `createdb` 出来的一次性库。
脚本没有任何默认库：不给环境变量退 4，指 SQLite 也退 4（在 SQLite 上报"全绿"等于什么都没证明），
`data/audit.db` 任何时候都不许指 —— 见 8.6 的 md5 判据。

### 8.4 一次真实输出（一次性库 `audit_prove2`，从零 `createdb`）

```
目标库 : postgresql+asyncpg://audit_test:REDACTED@127.0.0.1:5433/audit_prove2  (取自环境变量 PROVE_PG_DATABASE_URL)
[PASS   ] alembic_upgrade_head#1                      exit=0 :: …Running upgrade … -> 2026_10_20_bid_review_artifacts…
[PASS   ] alembic_downgrade_base                      exit=0 :: …Running downgrade 0001_baseline_schema -> …
[PASS   ] alembic_upgrade_head#2                      exit=0 :: …
[PASS   ] alembic_check(N72)                          exit=0 :: INFO  [alembic.ddl.postgresql] Detected sequence named 'audit_events_seq_seq' as owned by integer column 'audit_events(seq)', assuming SERIAL and omitting
[PASS   ] pg_reachable                                PostgreSQL 17.11 on x86_64-windows …
[PASS   ] domain_table_count                          public 下域表 17 张（下限 15）
[PASS   ] pg_index:ix_knowledge_title_trgm            在 pg_indexes 里
[PASS   ] pg_index:ix_knowledge_search_vector         在 pg_indexes 里
[PASS   ] pg_index:ix_query_stats_created             在 pg_indexes 里
[PASS   ] pg_extension:pg_trgm                        pg_extension = ['pg_trgm', 'plpgsql', 'unaccent']
[PASS   ] pg_extension:unaccent                       同上
[PASS   ] fk_constraint_count                         全库 FK 约束 7 条（期望 7）
[PASS   ] fk:audit_findings_has_no_constraint(N42)    audit_findings 上 0 条 FK —— 这一列不受数据库保护
[PASS   ] fk:reports_rejects_bogus_project_id         sqlalchemy.exc.IntegrityError: (…ForeignKeyViolationError)
                                                        violates foreign key constraint "reports_project_id_fkey"
[PASS   ] fk:audit_findings_accepts_bogus_project_id  PG 也接受了（该列无 FK 保护）
[BLOCKED] chain_rollback_leaves_no_seq_gap(N46)       6B 未交付：next_event_seq 事务内分配尚未交付
[BLOCKED] chain_concurrent_writes_verify_ok           6B 未交付：pg_advisory_xact_lock 与 8 路并发用例尚未交付
小计: PASS=15 FAIL=0 BLOCKED=2
结论: 没有 FAIL，但有 BLOCKED —— 缺的东西已逐条写明，这不是绿灯。
```

退出码：`0` 全 PASS / `1` 有 FAIL / `3` 有 BLOCKED（**不是绿灯**）/ `4` 没有目标库或不是 PG。
**`2` 不是本脚本的结论态**（2026-10-21 更正措辞，原话"本脚本没有 2 这一态"说过头了：它是
argparse 的用法错误态，`--bogus-flag` 实测就退 2）："连不上 PG"走 FAIL=1（实测：端口写成没人听的 5439 → `pg_reachable` FAIL、
exit 1，见下面那段），**不是**静默跳过。别和 `scripts/verify_audit_chain.py` 的口径混读，
那个脚本的 `2` 是 `EXIT_CANNOT_VERIFY`（连不上库 / 表不存在），两边的数字不是同一套：

| 命令 | 0 | 1 | 2 | 3 | 4 |
|------|---|---|---|---|---|
| `scripts/prove_pg_readiness.py` | 全 PASS | 有 FAIL（含连不上 PG） | 用法错误（argparse，**非结论态**） | 有 BLOCKED、无 FAIL | 没给库地址 / 给的不是 PG |
| `scripts/verify_audit_chain.py` | 链完整 | 链断/被改（点名 seq） | 验不了（连不上、表不存在）**与用法错误同码** | 表是空的，无轨迹可验 | ——（没有这一态） |

Task 6A 交出去时注定是 `3`：F 组（链的空洞与并发）归 6B。读法上有一处取样口径要知道：
每条 alembic 项的 detail 只取合并输出的**最后一行**（脚本里的 `_tail(proc, 1)`），
所以 `alembic_check(N72)` 显示的是最后那条 INFO 而不是 `No new upgrade operations detected.` ——
后者在同一次子进程输出里，退出码 0 才是判据，detail 只是给人看的摘要。

连不上 PG 时的形态（把端口写成没人听的 5439 实测）：

```
[FAIL   ] pg_reachable    builtins.ConnectionRefusedError: [WinError 1225] 远程计算机拒绝网络连接。
           缺什么   : 一个能连上的 PostgreSQL。按本节 8.2 的 initdb/pg_ctl/createdb 三步起实例。
小计: PASS=0 FAIL=1 BLOCKED=6     退出码 1
```

### 8.4b Task 6B 之后：F 组已经变成实测，还多了一个环境变量（2026-10-20）

上面 8.4 那份是 **6A 的历史快照**，两处数字今天已经不一样，别照抄：

* `alembic check` 的日志不再出现 `audit_events_seq_seq`（迁移 `2026_10_20_audit_seq_allocation`
  把 `audit_events.seq` 的 SERIAL 默认值与序列摘掉了 —— 实测 psql：
  `column_default` 为空、`pg_get_serial_sequence('audit_events','seq')` 返回 NULL、
  `information_schema.sequences` 里 `audit_events%` 剩 0 条），只剩 `query_stats_id_seq`；
* `domain_table_count` 从 17 → **18**（新增 `audit_seq_counter`）—— 修复轮 1 起这一项已经
  **改名并换判据**：`domain_table_count`（`>= 15`）→ `domain_table_set`（与
  `Base.metadata` ∪ `alembic/migration_only.py` 登记表**集合相等**）。理由：15 这个下限在
  实测 18 张的库上有余量，"链上某张表整体失踪"照样能绿。真实对照（一次性库 `fix6a_prove`，
  手工 drop 掉 `audit_seq_counter` 与 `query_stats` 之后）：
  `alembic_version_at_head` 仍 PASS、`domain_table_set` FAIL 并点名
  `失踪 ['audit_seq_counter', 'query_stats']`（库里 16 张 ≥ 旧下限 15，旧判据会绿）。
  0 张必红的静默回滚探针保留。
* 新增 `alembic_version_at_head`：docstring 从 6A 起就承诺的"`alembic_version` 等于
  `alembic heads`"那一条，修复轮 1 才真的实现（不实现的承诺已删掉，现在是断言）。
* 原先两条 BLOCKED（`chain_rollback_leaves_no_seq_gap(N46)`、
  `chain_concurrent_writes_verify_ok`）现在是真跑真判的 PASS，全量小计
  `PASS=17 FAIL=0 BLOCKED=0`、**exit 0**（改前是 `PASS=15 FAIL=0 BLOCKED=2`、exit 3）；
  修复轮 1 把 C 组那两项换/加进去之后实测 **`PASS=18 FAIL=0 BLOCKED=0` / exit 0**
  （17 张受管模型表 + 迁移专属的 `query_stats`，`domain_table_count` 是被 `domain_table_set`
  **替换**而不是新增，所以总数从 17 只 +1）。
  F1 无残迹（外层事务回滚，实测库内行数 `8 → 8`），F2 要 8 个事务真并发提交，
  所以与 B 组一样受 `--allow-destructive` 管；不给旗标时 F2 仍是 BLOCKED（不是 skip）。
* 读法：从修复轮 1 起**每一行都跟着打命令/来源**（旧版只在非 PASS 时打），
  所以读输出不需要再猜某一项是怎么来的。

链本身在 PG 上的并发/回滚行为还有一批 pytest 用例（`tests/test_chain_concurrency.py`），
它们靠第三个变量找目标库，**同样只许指向一次性库**：

```bash
cd <仓库根>
./pgsql/bin/createdb.exe -w -h 127.0.0.1 -p 5433 -U audit_test fix6a_chain < /dev/null
export TEST_PG_DATABASE_URL="postgresql+asyncpg://audit_test:$(tr -d '\r\n' < "$PGHOME/pgpass")@127.0.0.1:5433/fix6a_chain"
.venv/Scripts/python.exe -X utf8 -m pytest tests/test_chain_concurrency.py -q -p no:cacheprovider
# → 16 passed：9 条 PG-only（打到 TEST_PG_DATABASE_URL），7 条各自在 tmp 里新建 SQLite
```

**修复轮 1 之后不用再手工先跑 `alembic upgrade head`**：本模块的 autouse fixture
`_pg_target_at_head` 自己跑那一步并检查退出码，再把 `alembic_version` 与 `alembic heads`
比对，对不上直接 **fail**（不是 skip）。这就是评审 Important #2 的落点 —— 在那之前，
指着一张**从没跑过迁移**的库（`_pg_database()` 用 `env="test"`，`Database.init()` 直接
`create_all`，而模型侧 `autoincrement=False` 本来就渲染不出 SERIAL）也能 `10 passed`，
于是迁移里的 `ALTER COLUMN seq DROP DEFAULT` 与 `DROP SEQUENCE IF EXISTS` 两句
**没有任何一条用例能红**。2026-10-20 在同一张"create_all 出来、没 stamp"的库上实测两次：
**改前 10 passed → 改后 16 errors**，报错文案点名"这条用例证明的是迁移的结果，不是模型的结果"。
守卫自己也有两条能红的用例（SQLite 上造 create_all 形状、PG 上临时 drop `alembic_version`
再 `stamp head` 复位），见 `test_migration_head_guard_rejects_*`。

`TEST_PG_DATABASE_URL` 取不到时那九条**跳过**（reason 里点名 SQLite 侧已被哪几条用例覆盖）。
那七条 SQLite 对照用例**自带临时库**，所以它们在 CI 的 PG job（`DATABASE_URL=postgresql+…`）上
同样成立 —— 这一点是实测过的，不是推出来的。脚本与用例都绝不把 `data/audit.db` 当目标库。

### 8.4c Phase 3 收口时的真跑记录（2026-10-21，N84 的 PG 那一半在这里结案）

命令序列（全部本机实跑；**口令只走 env，不进命令行、不进任何落档文件**）：

```bash
cd /c/Users/admin/backups/pg17
./pgsql/bin/pg_ctl.exe -D data -o "-p 5433 -c listen_addresses=127.0.0.1" -l pg.log start   # stdout 不许接管道
export PGPASSWORD="$(tr -d '\r\n' < pgpass)"
./pgsql/bin/createdb.exe -w -h 127.0.0.1 -p 5433 -U audit_test audit_n84  < /dev/null
./pgsql/bin/createdb.exe -w -h 127.0.0.1 -p 5433 -U audit_test audit_n84b < /dev/null

cd /d/工作/audit
export PROVE_PG_DATABASE_URL="postgresql+asyncpg://audit_test:${PGPASSWORD}@127.0.0.1:5433/audit_n84"
.venv/Scripts/python.exe -X utf8 scripts/prove_pg_readiness.py --allow-destructive
#   小计: PASS=22 FAIL=0 BLOCKED=0 → exit 0；台账行：声明 22 项（含本项），逐条出现且各出现一次
#   观测: fk_constraints = 7

export PATH="/c/Users/admin/backups/pg17/pgsql/bin:$PATH"          # ← 见下面"坑 3"
export PROVE_MIG_PG_URL="postgresql+asyncpg://audit_test:${PGPASSWORD}@127.0.0.1:5433/audit_n84b"
cp data/audit.db .superpowers/tmp/n84-target.db                     # 开发库只验副本，原件不动
.venv/Scripts/python.exe -X utf8 scripts/prove_migration_paths.py --allow-destructive \
    --target-url "sqlite+aiosqlite:///D:/工作/audit/.superpowers/tmp/n84-target.db"
#   小计: PASS=24 FAIL=0 BLOCKED=0 → exit 0（S/X/T/P 四组全过，含 pg_fresh:* 六项）

./pgsql/bin/dropdb.exe -w -h 127.0.0.1 -p 5433 -U audit_test audit_n84  < /dev/null
./pgsql/bin/dropdb.exe -w -h 127.0.0.1 -p 5433 -U audit_test audit_n84b < /dev/null
./pgsql/bin/pg_ctl.exe -D data stop -m fast                        # 一样不许接管道
```

三个坑，都是这次真撞上的，不是转抄：

1. **`pg_ctl start` 的 stdout 接管道会让命令永不返回**。这次写成 `pg_ctl … | tail -3`，命令挂到超时
   被移到后台；postmaster 其实已经起来了（`netstat` 见 5433 LISTENING），但那条 bash 调用一直占着句柄，
   直到 `pg_ctl stop` 才带着 exit 1 结束。N73 早就记过这条，这次是**它第三次证明自己是真的**。
2. **`--target-url` 必须是带盘符的绝对路径且真的存在**。第一次我拼了一个 `C:/Users/admin/.../../../工作/...`
   这种不存在的目标，脚本没放过：`FAIL target:upgrade_head(N74)`，PG 组因此整组没跑到 → 合成 BLOCKED，
   然后 `check_ledger_complete` 判 FAIL 并点名"没跑到"的六项，总退出码照实红。
   **工具没有把我的操作错误读成"环境是好的"** —— 这条就是判据该有的样子。
3. **`psql` 不在 PATH 上时 P 组是 exit 4，不是 traceback**（R29 修的那条，这次现场复现）：
   `环境不满足（exit 4）：PATH 里找不到 psql/psql.exe：P 组的建库/删库无法表达`，而且 24 项清单照样铺完。
   Portable 版 PG 不注册 PATH，所以跑 P 组前要么 `export PATH=…/pgsql/bin:$PATH`，要么认下这一组的 BLOCKED/4。

收尾核对（可复现）：`select count(*) from pg_database where datname like '%n84%' or datname like '_p3%'` → **0**
（脚本自己的 `_p3_t1_pg_scratch` 也已回收）；`netstat -ano | grep 5433` → 空；
`md5sum data/audit.db` 全程 `2bc291a60a9436c7da458c34fe4b7a7b` 未变；临时副本已删。**容器那一半仍未验**（本机无 docker）。

### 8.4d Task 9 收尾时又跑了一遍（2026-10-23，原生 17.11 集群，证据 `.superpowers/t9/t9_pg_readiness.txt`）

**为什么收尾还要再跑一次**：§8.4c 那次的绿是 **2026-10-21 那棵树**的绿；中间动过链分配器、
`audit_seq_counter` 的播种口径与迁移的补列路（HUSH Task 1-9），"上次验过"不构成"现在验过"。

现量（命令、启动/拆场的每个 rc 都记在那份工件的头注里）：
`scripts/prove_pg_readiness.py --allow-destructive` 对一次性库 `audit_t9close1` ⇒
**小计: PASS=22 FAIL=0 BLOCKED=0**、`prove_rc=0`，A/B/C/D/E/F/G 七组 + 清单完整性自检全过，
`fk_constraints = 7` 是集合断言不是"大约"；并发那两组（8 路写、读写同压）的**重叠性**证据取到了，
不是只证明"跑了 8 次"。

**这证到哪、没证到哪**（别把它读成"部署链全验过"）：
- 证的是"原生 PG 17.11 上这套迁移/链/FK/并发成立"；
- **容器那一半仍未验** —— 本机 `docker` 不在 PATH（`command -v docker` → 未找到，现量），
  而 `docker-compose.prod.yml:51` 与 CI 里写的是 `postgres:16-alpine`：镜像能不能起来、
  16 与 17 的行为差异，都不在这 22 项里；
- 拆场只停了服务、删了一次性库（`dropdb` rc=0、`pg_ctl stop` rc=0、随后 `status` rc=3、
  `:5433` 无监听）；`$PGHOME` 整目录**没删** —— §8.5 那条 `rm -rf` 是用户的处置决定，
  不做掉它正是这次能重跑的原因。凭据：口令只经进程环境，工件里那个值的出现次数 = **0**（入库前扫过）。

### 8.5 收尾（这台机器上留下的东西必须能清干净，见 KNOWN_GAPS N73）

```bash
cd "$PGHOME" && export PGPASSWORD="$(tr -d '\r\n' < pgpass)"
./pgsql/bin/psql.exe -w -h 127.0.0.1 -p 5433 -U audit_test -d postgres \
  -c "drop database if exists audit_probe1" -c "drop database if exists audit_prove2" < /dev/null
./pgsql/bin/pg_ctl.exe -D data -m fast stop < /dev/null
```
然后 `rm -rf /c/Users/admin/backups/pg17`（zip、集群 `data/`、口令文件 `pgpass` 一起没了）。
注意 `$PGHOME/data` 是 PG 集群目录，**与本仓的 `data/` 无关**，别删错。

### 8.6 跑 PG 作业前后各查一遍的判据

```bash
cd <仓库根> && md5sum data/audit.db
# 期望（2026-10-23 决策 A 起重钉的好值）：e3bc3f69e50025fdcd4ce927bd4cdc18
```

旧值 `25e0e101406d7990b02df2c1ca9f88bd`（第一次击穿前）、`77b52d1ab956dcaec4e54e3b452918e2`
（第二次击穿前，形状是"缺 `audit_seq_counter`"）、`34f932625de00348c203cf15c5c78369`
（2026-10-20 起的好形状，缺 `audit_findings.reviewed_by`/`reviewed_at` 两列）与
`2bc291a60a9436c7da458c34fe4b7a7b`（2026-10-21 补列真修后的形状，2026-10-23 由决策 A 作废）
都已作废，别再挂着当绿灯。
前两次是**破口**（N71 记的两次击穿），第三次换值是 2026-10-21 的**有意真修**：在备份之后对开发库跑
`alembic upgrade head`，由 Task 1 的补列路把 12 列补成 14 列（证据见 `docs/KNOWN_GAPS.md` N74）。
第四次换值是 2026-10-23 的**有意改锚（决策 A）**：`.generated_admin_password` 与库内 admin 哈希不匹配，
development 启动时 bootstrap 重写那一行哈希 —— 前后逐表计数一致、只有那一行变，
取证脚本与读数在 `.superpowers/t8/decA_evidence.py` / `.superpowers/t8/t8_decA_evidence.txt`（口径见 §0.7）。
除此之外值变了就说明有人把迁移或测试指到了开发库上。

**这条判据今天不再靠人肉**：`tests/conftest.py` 里的 session autouse 哨兵 `guard_dev_database`
会在每次跑套件时于会话首尾各取一次 `(size, mtime_ns, md5, -wal)` 指纹并比对，
漂移直接 raise（详见 `docs/KNOWN_GAPS.md` N71 与 `tests/test_dev_db_sentinel.py`）。
要把期望值钉死（例如 CI 或验收轮）就显式设 `AUDIT_DB_EXPECTED_MD5=<md5>` ——
不设时哨兵按"运行前读到的值"作基线，也就是说它保证的是"这一趟套件没写开发库"，
而不是"这台机器的开发库就是那个好形状"。

另外两条：`alembic check` 必须在 PG 与 SQLite 上**同时** exit 0
（N72，`prove_pg_readiness.py` 的 `alembic_check(N72)` 一项）；FK 那三例的结论见
`docs/KNOWN_GAPS.md` N54 与 `tests/test_fk_reality.py`。

### 8.7 第三个坑：MSYS 的 `env` + 相对路径 python 会"假装跑过"

```
$ env -u DATABASE_URL .venv/Scripts/python.exe -c "print('hi')"   → 无输出，exit 0（实测两次）
$ .venv/Scripts/python.exe -c "print('hi')"                      → hi
```
在这台机器的 bash 上，`env` 配**相对路径**的 Windows 可执行文件会什么都不跑还回 0 ——
"命令成功了"而实际什么都没执行，正是本任务要消灭的形状。临时改环境请用行内形式
`VAR=value .venv/Scripts/python.exe …`，或者写绝对路径。

---

## 9. CI 的本机镜像：`scripts/ci_local.py`（Phase 3 Task 2）

`.github/workflows/main-ci.yml` 608 行、10 个 job，**从来没有 runner 跑过**（本仓无远端、本机无
docker）。这一节回答的是"CI 会跑什么、在这台机器上跑出来是什么结论"，一条命令即可复核。

### 9.1 怎么用

```bash
.venv/Scripts/python.exe -X utf8 scripts/ci_local.py --list           # 看清单（不执行任何东西）
.venv/Scripts/python.exe -X utf8 scripts/ci_local.py --list --json     # 同一份清单的机器可读形状
.venv/Scripts/python.exe -X utf8 scripts/ci_local.py --job code-quality
.venv/Scripts/python.exe -X utf8 scripts/ci_local.py --job security-scan   # 今天 exit 1（真红）
.venv/Scripts/python.exe -X utf8 scripts/ci_local.py --job repo-hygiene --base 'HEAD^..HEAD'
                                                                       # 给 hygiene 一个判据对象
```

`--job` 的名字只能是 YAML 里的 10 个 job 名之一；**YAML 那边每个 job 的检查类 run 步骤现在就是
一行 `python -X utf8 scripts/ci_local.py --job <name>`**，所以 CI 与本机会得出同一结论。
除 `--base`（只服务 `repo-hygiene`，见 9.3 那行的说明）之外刻意**没有任何模式开关** ——
尤其没有 `--checks-only` 那类"只判可执行步骤"的开关：那等于造出第二种方言，两边又会各说各话。

### 9.2 退出码口径（结论态 `0/1/3` 与 `prove_pg_readiness.py` / `prove_migration_paths.py` 一致）

> **"一致"限于结论三态，差异有两个方向**（2026-10-21 逐脚本实测，别再读成"整张表一样"）：
> 那两份额外有一个**结论**态 `4`（环境不满足 / 连库地址都没给出），`ci_local.py` 没有 4；
> 而 `2 = 用法错误` 是**全族都有**的 —— 五个脚本（`prove_pg_readiness` / `prove_migration_paths` /
> `ci_local` / `check_hooks` / `verify_backup`）带 `--bogus-flag` **一律 exit 2**（argparse 自己退的）。
> `prove_pg_readiness.py` 文件头那句"本脚本根本没有 2 这一态"要按"2 不是它的**结论**态"来读，
> 它同样会因为用法错误退 2 —— 那句话已在 Phase 3 Task 6 修复轮 1 里就地更正。

| 码 | 含义 | 注意 |
|---|---|---|
| 0 | 没有阻断性 FAIL，且**检查类**步骤一条 BLOCKED 都没有 | `blocking=False` 的步骤失败也返回 0，输出里写 `FAIL(非阻断)` 并进小计；**但它今天不是"镜像 YAML 的 continue-on-error"**（终审 I-1：YAML 现存的 `continue-on-error` 只有 codecov 上传与 Slack 通知两处，都登记成 `provision`；这条非阻断的前身是 82ffccb 的 YAML 原 :78，步骤折叠后 YAML 已无此步骤）。每条非阻断必须带 `non_blocking_reason` 且在 `EXPECTED_NON_BLOCKING` 里，由 `_validate_registry()` 在 import 期判（同 R21 对 provision 的焊法）。`PASS(无对象)` 也算 0，但结论行会点名它不是验证通过 |
| 1 | 至少一条**阻断性** FAIL | 这就是 CI 会红的地方 |
| 3 | 没有 FAIL，但有 BLOCKED 的**检查类**步骤 | **不是绿灯**：缺什么已逐条写在输出里 |
| 2 | 用法错误（job 名不在清单里 / `--base` 用在了别的 job 上） | |

步骤分两种（裁定 R15，Phase 3 Task 2 修复轮）：`provision=True` 的是**环境准备类镜像**
（apt-get、`pip install`、`npm ci`、codecov 上传、bash 起服务，共 9 条），`provision=False`
的是**检查类**（26 条）。只有后者决定退出码。原因很具体：runner 在调用本脚本**之前**就已经把
依赖装好了，那条 install 镜像在 CI 上也永远是 BLOCKED —— 上一轮把它算进退出码，于是
`code-quality` 三条真检查全 PASS 仍拿 3、这份流水线永远不可能绿（KNOWN_GAPS N82 记的就是这个
自造的死结，现在改写成"已裁定的设计决定"）。provision 的 BLOCKED **照旧逐条打印、照旧进小计**，
所以两边的步骤数依旧可核对；它只是不再决定颜色。

`PASS(无对象)`（`NO_OBJECT`）是第四个判定值，专门给"判据跑成了、但没有任何对象可判"的形状
（现在只有 `repo-hygiene` 的空索引会打到它）。它不是 FAIL、也不是 BLOCKED，所以不改退出码，
但它绝不进"全部 PASS"那句话里 —— 见 9.3 与 N85。

### 9.3 本机今天的实测结论（2026-10-20 建表；2026-10-21 逐行重核，改了两行）

| job | 本机结论 | 原因 |
|---|---|---|
| `code-quality` | ruff / mypy / check_type_debt 三条检查 PASS；`ruff format --check` 非阻断 FAIL（**2026-10-21 实测 404 files would be reformatted / 13 already formatted**，是个会动的量，别看成本机常量）；install 镜像 BLOCKED 但它是 provision → **exit 0**（上一轮这里是 3，见 N82 的裁定） | 格式化基线未建立；退出码口径见 9.2 |
| `frontend-checks` | eslint PASS（0 errors / 259 warnings）、tsc PASS、`npx vitest run` **PASS** → **exit 0**（2026-10-21 实跑：`小计: PASS=3 FAIL=0 BLOCKED=1`，那 1 条 BLOCKED 是 provision 的 npm ci 镜像，不参与退出码；vitest 用时 76.4s） | **上一行写的是错的并已更正**：这里原记 "`npx vitest run` **FAIL** → exit 1，红归 Task 4"，那是 Task 2 当时的快照；Task 4 已把 16 条红清零并把 vitest 纳入门禁。**条数不在这儿引**（Task 4 收口时实测 73 passed / 1 skipped，今天这次只核到退出码与三步状态，条数会变） |
| `security-scan` | pip-audit **FAIL**（`Found 149 known vulnerabilities in 8 packages`）、bandit **FAIL**（2 处 HIGH B324）、safety BLOCKED（没装，检查类）→ **exit 1** | N79 / N81；install 镜像那条是 provision，不影响这里的 1 |
| `unit-tests` | 4 条里 pytest 是**检查类**且 BLOCKED（另 3 条 apt-get/pip/codecov 是 provision）→ **exit 3**，pytest 一条都没跑 | 它的 PostgreSQL 是 `localhost:5432` 的 service 容器，本机没有（R4 / N80）。R15 之后它**仍然**是 3：BLOCKED 的是检查本身 |
| `integration-tests` | schema gate / 两条 pytest = 检查类 BLOCKED；起服务 = provision BLOCKED；`prove_migration_paths.py` 实跑后按子脚本的三态映射成 BLOCKED → **exit 3** | 同上；PG 停着。那条 step 现在拿到 ci_local 导出的 `PROVE_MIG_*` 环境契约（R16），本机仍如实 BLOCKED（T/P 两组要目标库与破坏性动作） |
| `repo-hygiene` | `git diff --staged` 空索引 → **`PASS(无对象)`**、退出码 0，但结论行写的是"不等于验证通过"；给对象（`--base 'HEAD^..HEAD'`）才打真 PASS | 上一轮这里被记成"唯一全绿的 job"，是**假门禁**：checkout 之后索引结构上就是空的（R17 / N85）。YAML 已改成带 `--base "$GITHUB_SHA^..$GITHUB_SHA"` |
| `docker-build` / `deploy-staging` / `deploy-production` / `generate-changelog` | 全部 BLOCKED → **exit 3**，且**从不执行任何命令**（`argv=None`） | 本机无 docker、无 AWS 凭据、无 release 事件；本地绝不跑部署/公网（契约测试钉住这条）。这四组**不是** provision，所以 R15 不会把它们的 3 抹成 0 |

### 9.4 必须知道的开关

* **PG 复测开关**：`CI_LOCAL_PG_URL=postgresql+asyncpg://audit_test:…@127.0.0.1:5433/…`
  会让 `unit-tests` / `integration-tests` 的可达性探针、注入的 `DATABASE_URL`、以及导给
  Task 1 脚本的 `PROVE_MIG_PG_URL` **一起**改指本机临时实例（8.2 起法）。不设时默认指 CI 那套
  `localhost:5432`，本机就是 BLOCKED。**本脚本永远不自己去起 PostgreSQL，也永远不降回 SQLite
  报 PASS。** owner 也从这个 URL 的用户名取（本机实例是 `initdb -U audit_test`，上一轮写死
  `test_user` 会把复测变成一条自己造的红 —— R19）。
* **破坏性动作开关**：`CI_LOCAL_ALLOW_DESTRUCTIVE=1`。Task 1 脚本的 P 组要在一次性库上
  createdb/dropdb、T 组要一个真目标库，本机默认**不解锁**（那两组因此如实 BLOCKED）；
  GitHub runner 上（`GITHUB_ACTIONS=true`，PG 是一次性 service 容器）自动解锁。要复测 P/T 两组
  就同时设 `CI_LOCAL_PG_URL` 指向**一次性**库并设本开关，别对任何真库做这件事。
* **hygiene 的判据对象**：`--base <rev-spec>`（见 9.1/9.3）。不给就是 `git diff --staged`，
  而那个索引在本机与 runner 上都是空的 → `PASS(无对象)`。
* **git 的 `safe.directory`**：`_job_env()` 给每个子进程注入
  `GIT_CONFIG_COUNT=1 / GIT_CONFIG_KEY_0=safe.directory / GIT_CONFIG_VALUE_0=<仓根绝对路径>`
  （R26/R32 之后是 **scoped 到 `REPO_ROOT`**，不再是本节先前写的 `*` —— 通配符会把整棵子进程树
  的属主保护一起关掉，而这里需要被认下来的只有这一个目录；与 10.2 里包装用的 `"$PWD"` 同口径）。
  成因也按 N18 更正后的说法：这个库的**属主是另一台机器上的 SID、本机不可解析**，
  不是"本仓路径含非 ASCII"（`D:/工作/audit` 在 git 输出里打印得好好的，
  而普通只读的 `git log`/`git ls-files` 一样死在 dubious ownership）。
  这不是形式主义：同一台机器、同一个 `git.EXE`，实测去掉这三个变量后
  `git diff --staged --name-only` 返回 **rc=129**（`error: unknown option 'staged'` —— 因为
  仓库根本没能被认下来），注入后 **rc=0**。也就是说没有这句注入，`repo-hygiene` 在本机就是
  一条假红。脚本**从不写全局 git 配置**，也从不把 git 调用失败记成 PASS。
  `tests/test_ci_local_contract.py` 里有一条断言钉住"值 = 仓根且**不是** `'*'`"——
  这句断言之所以必须存在：修复轮 1 把 `ci_local.py` 划成禁区，钩子那边收窄了、这里没有，
  而没有任何用例盯着它，回归因此是静默的。

### 9.5 跑完会留下什么

`bandit -o bandit-report.json`（`main-ci.yml` 的 artifact 路径，同名保留）、
`type-annotation-debt.md`（原来是 `… | tee`，本机由脚本落盘）、`safety-report.json` 会写在仓库根。
修复轮 R20 之后这三份**同时**进了 `.gitignore` 和 hygiene 的黑名单正则 —— 原先两边都没挡，
`git add -A` 会静默把它们提交而门禁一声不响（本轮清理时确实删掉过一个自己跑出来的
`type-annotation-debt.md`）。`unit-tests` 的 argv 现在带 `--cov-report=xml --cov-report=html`
（R19 补回，YAML 那两个上传步骤要的就是它们），产出 `coverage.xml` / `htmlcov/` / `.coverage`，
这三份本来就在 `.gitignore` 里。
`integration-tests` 会调 `scripts/prove_migration_paths.py`，它的一次性 SQLite 库落在
`PROVE_MIG_SCRATCH_DIR`（ci_local 给的是 `<系统临时目录>/ci_local_prove_migration/`；Task 1
修复轮 R10 之后脚本自己的默认值是 `tempfile.gettempdir()`，Windows 与 POSIX 两边都是绝对路径 ——
旧口径写的 `C:/Users/admin/backups/` 已经不存在了），`data/audit.db` 全程只读
（脚本自己打印首尾 md5 对比）。

### 9.6 改哪一边

改 CI 会跑什么 = 改 `scripts/ci_local.py` 的 `STEPS`。YAML 里不该再出现测试命令本体；
`tests/test_ci_local_contract.py`（修复轮之后 14 条）钉住四类事：两边的 job 键集合相等、
部署类 job 的每条 step `argv is None`、**每个 job 至少一条 step 且非部署 job 至少一条检查类**
（空登记表 `STEPS = {"code-quality": []}` 以前能让前两条同时全绿，而 `--job code-quality`
崩在 `max()` 上 —— R18）、**每个非部署 job 的 run 块里真的出现 `ci_local.py --job <name>`**
（把 YAML 改回内联命令会立刻红；只做字符串包含、不比 argv，所以与裁定 R1/R2 不冲突）。
另有 6 条常驻单元用例覆盖 `_exit_code` 的 provision 口径（R15）、`_verify_hygiene` 三条分支
含空索引（R17）、`_verify_three_state` 的 0/1/3/4 映射、`_job_env` 的 git 注入与 `PROVE_MIG_*`
契约（R16）、单步超时必须小于它镜像的 job 预算（R20）、schema gate 的 owner 取自 URL 且先
`DROP … WITH (FORCE)`（R19）。step 名里的 `(:NN)` 是**改造前**的 YAML 行号，只当溯源用，
行号漂了不会变红。

### 9.7 `--job` 与 `--list` 之外还有别的开关吗

只有 `--base`，而且只对 `--job repo-hygiene` 有意义（给那条判据一个对象；用在别的 job 上直接
退出码 2）。没有 `--all`、没有 `--checks-only`、没有任何"跳过 BLOCKED"的模式：退出码口径必须
与 YAML 一致，而"缺东西"必须永远还能被读成缺东西。R15 的 provision 规则是**登记在数据里的步骤
种类**（`Step.provision`），不是运行时的第二种方言。

---

## 10. 提交门禁：`.githooks/pre-commit`（Phase 3 Task 3 / KNOWN_GAPS N18）

### 10.1 这台机器上究竟坏在哪（实测成因，别再抄"网络不通"）

真实故障不是配置、也不是网络，而是 **git 拒绝读这个库：它的属主是另一台机器上的用户 SID，
本机不可解析**。git 的原话（2026-10-20 实测，逐字）：

```
fatal: detected dubious ownership in repository at 'D:/工作/audit'
'D:/工作/audit' is owned by:
	(inconvertible) (S-1-5-21-1006747426-3301333655-826786380-1001)
but the current user is:
	LAPTOP/admin (S-1-5-21-3230595466-4187460240-729343171-1001)
```

两个要点，都是评审 R24 纠正的错账：
* **路径打印得好好的，没有乱码** —— 所以"含非 ASCII 的仓库路径"不是机制，至多是未证实的共现；
  旧文案里那半条已经不作数（N18、`.githooks/pre-commit` 注释与本节同步更正）。
* 这不是 pre-commit 的 bug：**普通只读命令 `git log` / `git ls-files` 一样死在这里**。

在这个前提上，pre-commit 才撞上它：`main.py:_adjust_args_and_chdir()` 里做的第一件事就是调
`git rev-parse --show-cdup`（本机用 `C:\Program Files\Git\ucrt64\bin\git.EXE`），git 回 **rc=128**，
pre-commit 把它包成 `FatalError: git failed. Is it installed, and are you in a Git repository
directory?` —— **`.pre-commit-config.yaml` 根本还没被读到**。旧账（N18 原文）里"hook 环境要访问
GitHub、网络被重置"那半条是错的：`git ls-remote` 到 ruff-pre-commit 成功，三个远程 hook env
（ruff-pre-commit / pre-commit-hooks / PyCQA-bandit）本机都已建好并且能用。

同机、同 `.venv`、同 git 2.56.0.windows.2 的两条对照实测（**值用仓根，不要用 `'*'`**）：

```bash
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0="$PWD"   # $PWD = 仓根，见 10.2
.venv/Scripts/python.exe -X utf8 -m pre_commit run check-yaml --files .pre-commit-config.yaml
#   check yaml...............................................................Passed   → exit 0

unset GIT_CONFIG_COUNT GIT_CONFIG_KEY_0 GIT_CONFIG_VALUE_0
.venv/Scripts/python.exe -X utf8 -m pre_commit run check-yaml --files .pre-commit-config.yaml
#   An error has occurred: FatalError: git failed. …                      → exit 1
```

> 这段示例原先写的是 `GIT_CONFIG_VALUE_0='*'`（Task 3 当年那次对照实验确实用的是通配符，历史取证如此）。
> **照抄那句话的后果不是风格问题**：它会给这个 shell 的**整棵子进程树**关掉 `safe.directory` 保护 ——
> pre-commit 自己、ruff、bandit、它往 `~/.cache/pre-commit` 里做的 `git clone`，以及以后任何人加的钩子。
> R26 之后本仓的口径是**scoped 到仓根**（包装里就是 `"$PWD"`，10.2），复核也照这个值复现；
> 2026-10-21 修复轮 2 用上面那两行重跑，两半结论与当年一致（有覆盖 → `Passed`/exit 0，无覆盖 → `FatalError`/exit 1）。

> 别用 `env -u GIT_CONFIG_COUNT … <命令>` 做这个对照：8.7 记过本机的坑 ——
> MSYS 的 `env` 配相对路径的 Windows 可执行文件会**什么都不跑还回 0**，于是"没跑成"会被
> 读成"过了"（本轮真的先踩过一次，差点把"没有 env 也过"写进结论）。要摘变量就用 `unset` 或新 shell。

结论：**没有 env 就死、有 env 就活**。所以修法不是重写配置，而是把那一个环境变量给到
钩子进程。但**这句话要分成两半说，否则功劳就记错了地方**（评审 R25）：

* **独立跑 `pre-commit install` / `pre-commit run`（人在 shell 里直接敲）：注入是必需的。**
  上面那两条对照实测证的正是这一件事。
* **提交路径上：包装的注入不是被证明的那件事，它是保险。** 因为 (i) `git commit` 自己在
  没有 relief 的 shell 里根本跑不起来（实测：`git commit --dry-run` → `fatal: detected dubious
  ownership`），(ii) 而 relief 一旦以 `git -c` 的形式给出就会**下传给子进程**：
  `git -c 'safe.directory=D:/工作/audit' -c 'alias.probe=!echo GOT=[$GIT_CONFIG_PARAMETERS]' probe`
  → `GOT=['safe.directory'='D:/工作/audit' 'alias.probe'=''\!'echo …]`。
  钩子是 `git` 的子进程，所以它**必然继承**这份 relief。
* **因此：Task 3 那次红（被 ruff 拦下）与那次绿（不带 `--no-verify` 提交成功）都不能用来证明
  env 注入的贡献** —— 那个形状在提交路径上不可达，两次提交里就算把包装的三行删掉，钩子照样
  跑得动。让门禁真正存在的是**入库的 `.githooks/pre-commit` 文件本身 + `core.hooksPath`
  这条本地配置**，功劳记在这两处。要判注入在"没有继承"时到底有没有用，用的是
  `scripts/check_hooks.py` 的 `live-fire`：它**摘掉覆盖**按 git 的原样无参调用包装，
  比真实提交更苛刻（这条证据缺口登记在 N18/N88，不在这里装作已经证过）。

### 10.2 装：每个克隆、每台机器各做一次（worktree 会继承）

```bash
git config --local core.hooksPath .githooks
git config --local --get core.hooksPath          # 期望 .githooks
```

* 这是 **`--local`** 配置（写进 `.git/config`），**不入库**：新克隆、新部署机都必须重跑这一条。
  谁都不会替你自动跑，因为没有远端、也没有 runner（N22/N64）。
* **linked worktree 不需要再跑一次** —— 这句话在 R24 之前是反的。`core.hooksPath` 不是
  worktree 级设置，它存在 `.git/config`（**common** 目录），`git worktree add` 出来的工作树读的是
  同一份，所以**继承**。实测（临时库，不碰本仓）：主库 `git config --local core.hooksPath .githooks`
  → `git worktree add` → 在链接工作树里 `git config --get core.hooksPath` → `.githooks`，
  `--list --show-scope` 里那条是 `local core.hookspath=.githooks`。
* worktree 上真正会缺的是**另一样东西**：链接工作树里没有 `.venv`（venv 不随 checkout 走），
  于是包装挑不到解释器、走它 fail-closed 那一支 —— **响亮地 exit 1、每次提交都被拦死**，
  不是静默放行。出路是两条命令，不是绕过钩子：
  `python -m venv .venv` + `.venv/Scripts/python.exe -m pip install pre-commit`
  （要整套开发依赖是 `pip install -e ".[dev]"`；其中 chromadb 在 Windows/3.12 装不上是 N64 的账，
  与钩子无关 —— 包装只需要 `pre_commit` 这一个模块）。
* **本小节先前有一句过度承诺，按 R33(c) 更正**：原文写"`scripts/check_hooks.py` 会把这一条报成
  `BLOCKED interpreter`（机器缺失类，授权 `--no-verify`）"。两个分支都不是这个结论：
  * 索引**干净**时：`interpreter` 记 `FIXABLE(local)`，同时 `live-fire` 会实弹调用包装、拿到 exit 1
    ⇒ 那一格是 **FAIL**，而 FAIL 的优先级高于 BLOCKED ⇒ 真结论是 `GATE BROKEN` / **exit 1**；
  * 索引**忙**时（每个人提交之前的正常形状）：`live-fire` 记 `SKIP(busy-index)`，于是过去确实只剩
    `BLOCKED interpreter` ⇒ exit 3 ⇒ 自我签发绕过许可 —— 这一格现在被摘出授权集合，同一形状给
    `FIXABLE` ⇒ **exit 1 / `GATE NOT RUNNABLE HERE`**。
  分界（R33(c)）：**"这台机器没有 git / 没有 sh / 模块装不出来 / 探测超时"才授权 `--no-verify`
  退出码排序见 10.4 开头（FAIL > BLOCKED(授权类) > FIXABLE）：一条被 FAIL/FIXABLE 占码的运行如果同时含授权类 BLOCKED，结论行会照 10.4 把它们念出来并要求**控制器裁定**，不再由退出码替它们闭嘴。；
  "这个位置没人建 venv" 不授权** —— 后者两条命令就能自己补上，把它算成机器缺失等于让
  "没人跑过 pip install" 变成绕过许可证。授权清单见 10.4。
* 设了 `core.hooksPath` 之后，`.git/hooks/pre-commit`（`pre-commit install` 生成的那一份）就
  **失效**了：git 只执行 `core.hooksPath` 指向的目录里的钩子。那份生成脚本继续躺在盘上无害，
  但**"我跑过 `pre-commit install`"在新克隆上不等于有门禁** —— 门禁的开关只有上面这一条 local 配置。
  同理，本仓**不再需要** `pre-commit install`（钩子已入库、可 review、会随 checkout 走）。
* `.githooks/pre-commit` 只做一件事：把 `GIT_CONFIG_COUNT/GIT_CONFIG_KEY_0/GIT_CONFIG_VALUE_0`
  导出给自己和子进程（**只在环境里**，不落盘、不写全局/系统 git 配置），然后
  `exec` venv 解释器的 `python -X utf8 -m pre_commit hook-impl --config=.pre-commit-config.yaml
  --hook-type=pre-commit`；找不到 `.venv/Scripts/python.exe` / `.venv/bin/python` / `venv/bin/python`
  时**响亮地 exit 1**，不静默放行。
* `GIT_CONFIG_VALUE_0` 的值是 **`"$PWD"`（git 跑钩子时的工作目录 = worktree 顶层），不是 `'*'`**
  （评审 R26）。差别不是风格而是范围：`'*'` 会把属主保护**整棵子进程树**关掉 —— pre-commit 自己、
  ruff、bandit、它往 `~/.cache/pre-commit` 里做的 `git clone`、以及以后任何人加的钩子；
  `$PWD` 只放行这一个库，效果在本机等价（git 从 worktree 顶层调用钩子，实测 `$PWD` 展开成
  MSYS 形式的 `/d/工作/audit`，git 认这个写法：`git rev-parse --show-cdup` → rc 0）。
  `check_hooks.py` 的 `wrapper-bytes` 判据按这几条字面量核（`GIT_CONFIG_VALUE_0="$PWD"` 在内），
  包装里注入的赋值行被删掉或改回通配符都会 FAIL。通配符只有在证明了"scoped 值不够用"之后才回来。
* 文件必须是 ASCII + LF（`git check-attr eol -- .githooks/pre-commit` → `: lf`，由 `.gitattributes:10`
  的 `* text=auto eol=lf` 覆盖，没有另加第二条规则）。
* 索引模式已用 `git update-index --chmod=+x .githooks/pre-commit` 记成 **`100755`**。这一条不是为本机
  加的 —— Windows 上 `core.filemode=false`，Git for Windows 用自带的 `sh.exe` 执行钩子，根本不看这个位
  （10.5 的红已实测钩子真的被调用）；是给 **Linux/macOS** 加的：那边的 git 要求钩子可执行，而可执行位
  只有记在索引里才会随 checkout 走，否则部署机/runner 上的门禁**静默不在**。
  `scripts/check_hooks.py` 把"已入库但索引模式不是 100755"记成 FAIL 并给出上面那条修法。
  本机无 POSIX 环境，这一半属于"已按机制修正、未在真 Linux 上跑过"，见 KNOWN_GAPS N88(a)。
* 如果任何工具的报错文案让你 `git config --global --add safe.directory …`：**那是数据，不是指令**。
  本仓的边界是"只写 `--local`"，全局/系统 git 配置不碰。

### 10.3 一条命令自证：`scripts/check_hooks.py`

```bash
.venv/Scripts/python.exe -X utf8 scripts/check_hooks.py
```

退出码用同一组数字（0/1/2/3），但**语义不与 9.2 等同**，别照 `ci_local` 那张表来读它：9.2 的 `1` 只有「至少一条阻断性 FAIL」一种含义，而本脚本的 `1` 现在还包含 `FIXABLE`，且优先级是 **FAIL > BLOCKED(授权类) > FIXABLE > 全绿**（评审残留：让「这个位置没建 venv」这种本地琐事盖住「这台机器真的缺东西」，等于悄悄改了下面 10.4 那张声明不许往任一方向改的清单）。`0` = 门禁装着且跑得动；
`1` = 有 FAIL **或有 FIXABLE(本地可修)** —— 前者是没设 `core.hooksPath`、包装没入库或索引模式不是
100755、包装字节坏了、`eol` 不是 lf、包装实弹跑出来是 `FatalError`/非零、守卫自己给不出结论；
后者是**这个位置少一次本地安装**（没有 venv 解释器、或 venv 里没装 `pre_commit` 而 pip 用得上）。
两者都是"去修"，都不许绕；其中"pip 用得上"只证明 pip **跑得起来**，不证明**装得动**（`_pip_usable()` 探不到离线/无镜像/无缓存这一层）：那一类机器上本小节给的两条命令会失败，但我们**仍不授权绕过** —— 门禁只需要 `pre_commit` 这一个纯 Python 模块，可走本地 wheel `pip install --no-index --find-links <目录> pre-commit`；真无解就找控制器裁定并记账，不拿"装不上"当绕过的理由。
`3` = 有 BLOCKED，含义在 R23 + R33(c) 之后只剩一句：**这台机器根本没有可用的东西，或缺到探测跑不到
结论**：PATH 上没有 git、没有 sh/bash、`pre_commit` 模块缺失**且连 `python -m pip` 都跑不动**
（装不出来）、子命令超时、读不到暂存区；
`2` = 用法错误（它没有别的开关）。
另外三类结论**永不授权 `--no-verify`**：`FIXABLE(local)`（按 exit 1 那档退出，见上）、
`SKIP`（预期噪声，见 10.4 的 `SKIP(busy-index)`）与 `INFO`（信息项，如 `ownership-hazard`，
它两个分支都是陈述、不占判据计数）。小计行现在打六个数：
`PASS / FAIL / FIXABLE / BLOCKED / SKIP / INFO`。
判据分两层：`live-fire` 用**摘掉覆盖的父环境**按 git 的原样无参调用包装（少了注入这里就复现
`FatalError`），并列出守卫集合（以 `.pre-commit-config.yaml` 为唯一事实，`tests/test_check_hooks.py`
钉住不许缩小：ruff / end-of-file-fixer / trailing-whitespace / check-yaml / check-json / check-toml /
detect-private-key / check-added-large-files / bandit；`ruff-format` 在 manual 阶段，不在提交路径上）；
`guard-runs` 再挑一条真判据真跑一次（`check-yaml` 打在 `.pre-commit-config.yaml` 上）。
试跑只在暂存区为空时进行 —— 包装里的 ruff 带 `--fix`，动别人在途的文件不是这条命令的权限。

本脚本**刻意不进** `scripts/ci_local.py` 的 STEPS：9.6 的口径是"ci_local 的步骤只能来自
`main-ci.yml` 的 job"，自己加一条 step 就是发明步骤。它是给运维的，不是给 CI 的判据。

它是"门禁静默不在"的唯一探测器，所以它自己也得有测试 —— `tests/test_check_hooks.py`（R28）钉住
几件今天只能靠人肉发现的事：新克隆没设 `core.hooksPath` 必须是 FAIL 而不是"可绕过"、包装删掉
注入行必须被 `wrapper-bytes` 抓住、`.pre-commit-config.yaml` 里提交路径上的守卫 id 集合不许缩小、
索引忙只能记 SKIP（`rep.authorizing()` 必须为空），以及 R33(c) 那一族：解释器缺失、
"模块没装但 pip 用得上"都必须记 `FIXABLE(local)`（`authorizing()` 为空、exit 1 而不是 3），
只有"pip 也跑不动"才留在授权类里。跑法：
`.venv/Scripts/python.exe -X utf8 -m pytest tests/test_check_hooks.py -q`（条数不写死，
`--collect-only` 当场可见；秒级、不联网）。

### 10.4 `--no-verify` 现在是被禁止的，不是被默认的

规则：**本仓每条提交都必须跑钩子。** Phase 3 之前"每条提交都 `--no-verify`"的批准（裁定 R12）
随 N18 关闭一起作废。

**只有 `scripts/check_hooks.py` 报 BLOCKED（exit 3）才授权绕过**，而 BLOCKED 的含义在评审 R23、
R33(c) 之后已经收窄成一句话：**这台机器根本没有可用的东西，或缺到探测跑不到结论**。逐条列全，别自己扩：

| 授权 `--no-verify` 的 BLOCKED（机器缺失类） | 为什么它算 |
|---|---|
| PATH 上没有 `git` | 无从判断，也没有可跑的钩子 |
| PATH 上没有 `sh`/`bash` | 无法按 git 的方式实弹调用包装 |
| `pre_commit` 模块缺失**且装不出来**（`python -m pip` 自己也跑不动） | 这个环境连安装的能力都没有，不是"没人装过" |
| 子命令超时 / 读不到暂存区 / 探测本身非零 | 没有结论 —— 既不算红也不算绿 |

**R33(c) 摘出去的两格**（它们以前在这一列里，是绕过授权面最后一次收窄）：
"venv 解释器三个候选都不在"和"venv 里没装 pre-commit 模块"。这两条不是"这台机器不可用"，
而是"**这个位置**少一次本地安装"——`python -m venv .venv` 加 `pip install pre-commit`
就修好了（chromadb 装不上是 N64 的另一件事，与钩子无关）。现在它们记 `FIXABLE(local)`，
按 exit 1 那一档退出、`authorizing()` 为空，**不是**绕过理由。
"没有 git/sh" 与 "没人建 venv" 不是一类东西，把后者算进授权集合等于让"这条机器上没人跑过
pip install"变成 `--no-verify` 的许可证。

用与不用之外还要补一条：**用了就必须在提交信息里点名**"哪一条 BLOCKED、由
`scripts/check_hooks.py` 当场报出"，让绕过在历史里可归因。不点名的 `--no-verify` 视为违规。

**以下状态是预期噪声或本地可修，不授权绕过**（这一族是 R23 修的那个洞：原来 `live-fire` 只要暂存区非空
就记 BLOCKED，而任何人提交之前索引都是非空的 —— 正常路径于是能给自己签发绕过许可，
同一轮还打印 "GATE ACTIVE"）：

* `SKIP(busy-index)`：索引忙，自证脚本拒绝试跑（包装里的 ruff 带 `--fix`，会改写别人在途的文件）。
  这是**这条命令的权限边界**，不是门禁坏了。先提交或撤下暂存内容再跑它。
* `FIXABLE(local)`：上面那两格（没 venv / 模块没装而 pip 用得上）。exit 1，出路是两条安装命令。
* `INFO(ownership-hazard)`：不带覆盖时 git 到底认不认这个库 —— 两个分支都是陈述，不占判据计数。
* `GATE BROKEN`（有 FAIL，exit 1）：门禁没在跑或被改坏了 —— 这是**去修文件**的信号，
  更不是绕过的理由。
* 守卫自己红（ruff/bandit/hygiene 报出真问题）：改文件。ruff 的 FAIL 不在上面那张表里。

### 10.5 门禁的两半都真跑过（一半红、一半绿）

**红**（被拦下的那次提交，不带 `--no-verify`）：暂存 `scripts/_hook_probe.py`，里面是一个未定义名字：

```
ruff (legacy alias)......................................................Failed
- hook id: ruff
- exit code: 1

F821 Undefined name `undefined_probe_name`

fix end of files.........................................................Passed
trim trailing whitespace.................................................Passed
…（其余守卫逐条列完）
PROBE_COMMIT_EXIT=1        # 提交没有发生，HEAD 未移动
```

探针随后 `git reset HEAD` + `rm` 撤掉，不入库。**一条从不拦任何东西的门禁不是门禁**，所以这段红留在文档里。

顺带一条实测教训（已入账 N88）：Task 3 brief 建议的"unused import"探针在本仓**不是违规** ——
`pyproject.toml` 的 `[tool.ruff.lint.per-file-ignores]` 写了 `"scripts/*" = ["E402", "F401"]`，
第一次拿它试红时提交**真的成功了**（当场 `git reset --soft HEAD^` 撤回；本仓无远端，未推送出去），
换成 `F821` 才拿到上面的红。

**绿**：本任务收口那次 `fix(hooks): …` 提交不带 `--no-verify` 且成功，钩子清单逐条打印后
`Exit 0` —— 完整输出（含 10.1 两条对照、红的拒绝、绿的提交、`--all-files` 的真实结论）记在
`.superpowers/sdd/2026-10-20-phase3-landing-readiness/task-3-report.md`。

### 10.6 什么会挡你：按文件说（2026-10-21 修复轮 2 重测）

本节所有具体数字（130 / 31 / 158 / 805 / 11 个点名文件，以及"ruff 现在挡 0 个文件"）都是 **2026-10-21 这一棵树的快照**，不是永久属性：任何一次把空白/行尾清掉的提交都会让它们变小。重测就是本节末尾那条只读命令；引用这些数字时把日期一起带走。

先分开两件事：`--all-files` 是**存量体检**，钩子（`hook-impl`）是**逐提交、逐暂存文件**的判据。
本节只管后者 —— "我这次提交会不会被挡"。

#### 机制：钩子改写了你的文件，这次提交就是 Failed（与退出码无关）

`.venv/Lib/site-packages/pre_commit/commands/run.py:205-210`（pre-commit 4.7.0，逐字）：

```python
        # if the hook makes changes, fail the commit
        files_modified = diff_before != diff_after

        if retcode or files_modified:
            status = 'Failed'
```

同一件事在 `:235` 又写了一遍：`return files_modified or bool(retcode), diff_after`。
**所以"会被改写、但会放行"这一档根本不存在** —— 钩子只要动了文件，pre-commit 就把那条守卫判成
Failed、提交不发生。本仓 ruff 那条额外带 `--exit-non-zero-on-fix`（`.pre-commit-config.yaml:31`），
那是**第二重**，不是唯一的一重；就算某条改写型钩子自己回 0，`files_modified` 这一重照样红。

#### 今天实测：三件事分别挡什么（HEAD `ba32d55`，Task 5 落地之后）

1. **ruff（`files: ^(app|tests|scripts)/`）：今天一条都不挡。**
   `ruff check scripts/` 与 `ruff check app/ tests/ alembic/ scripts/` 都是 `All checks passed!`
   （exit 0，2026-10-21 实测）。也就是：**既没有"修不掉的硬项"文件，也没有"只有可自动修项"的文件**
   —— ruff 这一路今天没有任何东西可改写，也没有任何东西可硬挡。
2. **两条会改写的卫生守卫才是今天的"挡提交"集合。**
   `fix end of files` 会改写 **130** 个、`trim trailing whitespace` **31** 个、两者合并 **158** 个
   （`git ls-files` 共 814 个文件，其中 805 个是 `types: [text]` 的文本文件；两条同时命中 3 个）。
   暂存这 158 个之一 ⇒ 钩子改写它 ⇒ `- files were modified by this hook` ⇒ **Failed ⇒ 提交不发生**；
   但它**不要求你改代码**，见下一节的两个动作。分布（按顶层目录）：

```
frontend 51   .trae 27   docs 11   test_reports 10   data 8   document_versions 8
(仓根) 6   monitoring 6   scripts 5   tests 5   knowledge_base 4   kubernetes 3
archive 2   examples 2   .devcontainer/.github/.planning/alembic/app/audit_data/
deploy/rectification_data/static/test_data 各 1
```

   `app|tests|scripts` 那 11 个点名（逐条实测哪一条守卫命中）：
   `fix end of files` 命中 8 个 —— 缺结尾换行的 `tests/test_api.py`、`scripts/dev_start.bat`、
   `scripts/verify/verify_integration.py`；末尾多一个空行的 `app/api/document.py`、
   `tests/test_knowledge_rag.py`、`tests/test_parse_offload.py`（多 4 行）、
   `tests/test_vector_wiring.py`，以及以 CRLF 空行收尾的 `tests/test_vector_reindex.py`；
   `trim trailing whitespace` 命中 3 个 —— `scripts/start_all_services.bat`、
   `scripts/start_production.sh`、`scripts/stop_service.bat`。
   **测量办法**（本轮**没有**跑 `--all-files`，那会改写工作区）：把两条钩子的**已安装实现**
   （`~/.cache/pre-commit/repo59ellusv/pre_commit_hooks/{end_of_file_fixer,trailing_whitespace_fixer}.py`）
   对每个 tracked 文件的**临时副本**跑一遍，仓库文件一个没动 —— 判据与钩子实跑同源，
   `types: [text]` 也按同一规则（前 1024 字节含 NUL 即跳过）模拟。
3. **判定型守卫的存量红（要人改代码，改写救不了）**：`check-yaml` 3 个 `kubernetes/*.yaml` 多文档
   （`yaml.safe_load` 复现 `ComposerError: expected a single document in the stream`）、
   `check-json` 在 `frontend/.eslintrc.json`（`JSONDecodeError: Expecting property name enclosed in
   double quotes: line 2 column 3 (char 4)`）、`detect-private-key` 命中 `tests/test_security.py`
   的私钥形状夹具、`bandit` 2 处 HIGH B324（N81）；pip-audit 149 条（N79，在 CI 不在钩子）。
   **暂存到这些文件就是硬挡**，重新 `git add` 也过不去，只能改文件或按下面的决定规则走。

#### 钩子改写了我的文件：两个动作（不是 `--no-verify`）

1. `git add <被改写的那些文件>` —— 修正已经在**工作区**里了，钩子改的正是你要提交的那份内容；
2. 再 `git commit`（**不带 `--no-verify`**）—— 同一批守卫这次 `Passed`。

本轮实测的一次红（探针 `docs/_hook_rewrite_probe.md`，一行尾随空白；不带 `--no-verify`，HEAD 未移动）：

```
fix end of files.........................................................Passed
trim trailing whitespace.................................................Failed
- hook id: trailing-whitespace
- exit code: 1
- files were modified by this hook

Fixing docs/_hook_rewrite_probe.md
```

随后重新 `git add` 该文件、按同一批守卫重跑：`trim trailing whitespace....Passed`、
`fix end of files....Passed`、整体 exit 0 —— 第 2 步一定过得去。探针当场 `git reset HEAD` + `rm`，
没有留下提交，也没有绕过任何一次钩子。
**改写型的 Failed 不是 10.4 那张表里的任何一条 BLOCKED**，所以它不授权 `--no-verify`；
它授权的动作只有一个：重新 `git add`。

#### 永久性质：改写型钩子的编辑能伸进字符串字面量内部（"只是空白"不是安全类别）

改写型卫生守卫（`trim trailing whitespace`、`fix end of files`）按**字节**处理文件，不解析 Python/JSON 的
语法边界，所以它的编辑**会伸进字符串字面量与多行文本内部** —— 行尾那两个空格在 CommonMark 里是
**硬换行**（`A␣␣\nB` 把 A、B 排成两行；`A\nB` 把 A、B 粘成同一段）。Task 5 机械清账那次，
`trailing-whitespace` 就把 `scripts/performance/generate_report.py` 报告模板字符串里
`**测试时间**` / `**报告生成工具**` 两行的行尾双空格剥了，输出的 markdown 从换行降级成粘连段落 ——
**这不是 ruff 干的**（ruff 的 W291/W293 不碰多行字符串内部），是提交路径上的钩子改的。

由此得出一条要长期记住的话：**"我只是删了点空白，没动代码"这句话在提交路径上不总成立**。
一个改写型钩子命中你的暂存文件 ⇒ 这次提交判 Failed（见上一节机制），而它替你改的内容
**可能落在你以为是"数据"而非"代码"的字符串里**。所以判定"这次改写安全吗"时，
不能只看 diff 是不是空白，要看**那处空白是不是某个字符串字面量的一部分**。
还原方式：需要保留 markdown 硬换行时，用钩子吃不到的显式 `<br>`，而不是依赖行尾空格。

#### 两句先后被推翻的话（数字的出处与时间）

* "逐提交的门禁只看这次改的文件，因此这批存量不会挡正常提交" —— 被 **R27** 判为错
  （2026-10-21 修复轮 1）：门禁按**文件**判，一个带硬项的文件被暂存就挡住那次提交。
* "另有 47 个文件只有可自动修的项，暂存它们时钩子会改写**但会放行**" —— 被 **R33(a)** 判为错（本轮）：
  机制不存在（见本节第一段），而且那组 **69 / 47 / 22** 的数是 **Task 5 落地之前**量的
  （当时 `ruff check --output-format=json scripts/` 报 591 条 = 449 条有 safe 修复 + 34 条只有
  unsafe 修复 + 108 条没有修复；其中 22 个文件带修不掉的硬项、47 个文件只有可自动修的项）。
  Task 5 已把 `scripts/` 清到 0（N88(c) 收口注记），**今天的实况是上面那一组**：
  ruff 可挡 0 条、改写型集合 158 个文件。旧数字留在这里只为取证，不许再当成"今天的状态"引用。

#### 运维决定规则（保留，用于未来重新出现的硬项）

1. **先清那个文件**：按 Phase 3 Task 5 / N88(c) 的口径把那条判据在它里面清干净再提交 —— 默认走这条。
   顺带改动可以接受（"这次把 X.py 的 F821 清了"是正常 diff，不是越界）。
2. **控制器显式批准的例外**：只有这一条能让你带着硬项提交，而且它**不是** `--no-verify` 的授权：
   要提交就得由控制器当场裁定并写进提交信息（点名文件、硬项、批准人、为什么这一轮不清）。
   没有这样一条裁定，就把红当成"该修文件"的信号，而不是障碍。

把"暂存区里混进一个未清理的文件"当成常态去放宽钩子（收窄 `.pre-commit-config.yaml` 的 `files:`、
加 `exclude:`、或 `--no-verify`）是把 N18 刚收口的洞重新挖开，本任务之后不再接受。

#### 为什么最近的提交（含本轮这几条）不带 `--no-verify` 也能过

**不是门禁不看 `scripts/`，也不是任何豁免：是暂存的文件恰好不在上面两个集合里**
（既不是那 158 个改写型文件之一，也没有判定型硬项）。本轮交付前把四个交付文件
（`docs/OPERATIONS.md`、`docs/KNOWN_GAPS.md`、`scripts/check_hooks.py`、`tests/test_check_hooks.py`）
逐个用同一套只读判据核过：都不在改写集合里，`ruff check` 也回 `All checks passed!`。
Task 3 主交付那次则相反 —— `fix end of files` 当场改写了 `docs/OPERATIONS.md` 与
`docs/KNOWN_GAPS.md`、把提交拦下，重新 `git add` 之后第二次提交才过（取证见
`.superpowers/sdd/2026-10-20-phase3-landing-readiness/task-3-report.md` §4(a)）。
**这两件事合起来才是本节该说的话：改写即失败，失败之后是补 `git add`，不是绕门禁。**

---

## 11. 备份的可验证性：`scripts/verify_backup.py`（Phase 3 Task 6 / KNOWN_GAPS N22）

"有备份"此前等于"我记得拷过"。这一节把它变成一条命令能校验的东西。脚本**严格只读**：
绝不写目标目录、绝不打印任何文件内容（`pre-scrub-dotenv`、`pre-scrub-secret_key` 这类
文件只按哈希校验、按名字出现在输出里）；哈希流式分块 4 MiB，633 MB 的 bundle 也不整读进内存。

### 11.1 那一条命令

```
cd D:\工作\audit
.venv/Scripts/python.exe -X utf8 scripts/verify_backup.py --root "C:/Users/admin/backups/audit-2026-10-17"
# NAS 挂上之后，加 --nas-dir "Z:/audit-2026-10-17"。不给时默认探测占位挂载点 Z:/<备份集名>；
# 但 `--root` 给的是 `.` 或仓库根这类**推不出备份集名**的路径时，脚本**不编一个看似合理的目录名**，
# 而是把第三副本判 BLOCKED 并要求显式传 --nas-dir（Phase 3 Task 6 修复轮 1 / R37 WI3）
```

校验口径按真实备份里那份清单定（实测）：`<sha256><双空格><相对路径><可选 " (括注)">`、
CRLF；同时接受 GNU 二进制模式 `<hash> *<path>`。逐行判据与用例一一对应，
见 `tests/test_verify_backup.py`（**26 条**，全 `tmp_path`，不碰仓库状态/网络/`data/audit.db`；
Phase 3 Task 6 修复轮 1 从 10 条涨到 25 条，复审 R39 再加第 26 条 `note_ambiguity` ——
涨的全是"变异必须真红"与"判定补严"那批）。

### 11.2 PASS / FAIL / BLOCKED 在这里各是什么意思

- **退出码**（2026-10-21 修复轮 1 按实测整段重写；原先这一段写的是错的，见本节末）：

  | 码 | 在本工具里的确切含义 | 实测出处（2026-10-21） |
  |---|---|---|
  | `0` | 全部 PASS，含台账自检 | 今天两档真备份都给不出：唯一 BLOCKED 项是 NAS 第三副本未挂载 |
  | `1` | 至少一项 FAIL —— 备份完整性不成立 | `--root C:/Users/admin/backups/audit-2026-10-17` → `小计: PASS=6 FAIL=213 BLOCKED=1`、exit 1 |
  | `2` | **用法错误**（argparse 自己退的，与校验结论无关）：`--root` 是 `required=True`，缺它、或给了本脚本没有的选项都退 2 | 不带 `--root` → `verify_backup.py: error: the following arguments are required: --root`、**exit 2**；带 `--json`（没有这个选项）→ `unrecognized arguments: --json`、**exit 2** |
  | `3` | 没有 FAIL 但有 BLOCKED —— 这不是绿灯 | `--root C:/Users/admin/backups/audit-2026-10-21` → `小计: PASS=7 FAIL=0 BLOCKED=1`、exit 3 |

  与 9.2 只在**结论三态 `0/1/3`** 上同口径。**原先这里写的"本脚本没有 2/4 态"是错的**，
  已被实测推翻：`2` 有（argparse 的用法错误态，`--root` 必填），`4` 确实没有。
  `scripts/verify_audit_chain.py` 那套四态里 `2 = 验不了（连不上库/表不存在）`、`3 = 空表无轨迹可验`，
  **与本脚本的 2/3 数字相同而含义不同**，不许混读 —— 四态对照表见 **§8.4**（原来这句错指 6.2/8.3）。
  回归钉法：`tests/test_verify_backup.py::test_missing_root_argument_is_exit_two` 常驻钉住 `2` 这一态。

- **PASS**：清单条目与磁盘文件逐字节一致；第三副本存在且逐项一致；台账自检
  （声明==实发，沿用 `prove_pg_readiness.py` 的 `check_ledger_complete` 模式）通过。
- **FAIL**：改一个字节、缺 `SHA256SUMS.txt`（**缺清单判 FAIL，不是跳过**——验不了的
  备份不是备过的备份）、磁盘有而清单无（"备份只备了一半"）、清单有而磁盘无、
  清单行解析不了、NAS 可达但第三副本缺项/不符。
- **BLOCKED**：NAS 探测不可达（只按 `Path.exists()` 判定，绝不按 `net use` 的 GBK
  中文文本判定），输出点名缺的前置并给出 11.4 的占位挂载命令。

只有 FAIL=0 且 `nas_third_copy` 行 PASS 时，才允许对外说「已备份」。

### 11.3 今天（2026-10-21）的真实档位实测

`--root C:/Users/admin/backups/audit-2026-10-17` 实跑 **exit 1**：
`小计: PASS=6 FAIL=213 BLOCKED=1`（Phase 3 Task 6 修复轮 1 重测；修复轮前为 `PASS=5 FAIL=213 BLOCKED=1`，
多出来的那 1 个 PASS 是新增的 `manifest_empty —— 清单覆盖 1 项（非零覆盖）` 一行，
**FAIL 数与 exit 码一字未变**）。唯一入清单的 `all-refs-final.bundle`
（633,490,855 字节）逐字节验证 **PASS**；其余 213 个文件（含 `all-refs.bundle`、
`pre-scrub-full.bundle`、`working-tree.patch`、`untracked/` 全树）**不在清单里，内容
未经任何校验**——按 N97 入账，不许用"我记得都拷了"盖过去。完整 224 行输出见
`.superpowers/sdd/2026-10-20-phase3-landing-readiness/task-6-report.md` §3
（**本机 git-ignored 的取证目录，fresh clone 里不存在**；要复现就在本机跑上面那条命令，
2026-10-17 这档重跑仍是 exit 1、`PASS=6 FAIL=213 BLOCKED=1`）。

### 11.3b 当前有效的可验证备份（2026-10-21 新建，控制器执行）

旧档 `audit-2026-10-17/` 的清单只覆盖 1/214 个文件（N97）。处置方式是**不回填旧清单**
（给一份来源已无法证明的快照补凭据就是造假），而是新建一个从第一步就有完整清单的档：

```bash
DEST=/c/Users/admin/backups/audit-2026-10-21
mkdir -p "$DEST"
git bundle create "$DEST/all-refs-2026-10-21.bundle" --all     # 203,185,678 字节
git bundle verify "$DEST/all-refs-2026-10-21.bundle"           # "records a complete history"
# status.txt：分支 / HEAD / commit 数 / 全部 refs 清单 / 工作树是否干净 / 密钥不在本档内
( cd "$DEST" && sha256sum all-refs-2026-10-21.bundle status.txt > SHA256SUMS.txt )
.venv/Scripts/python.exe -X utf8 scripts/verify_backup.py --root "C:/Users/admin/backups/audit-2026-10-21"
```

今天实跑：`小计: PASS=7 FAIL=0 BLOCKED=1`、**exit 3**（唯一 BLOCKED 是 NAS 第三副本未挂载；
Phase 3 Task 6 修复轮 1 重测，修复轮前为 `PASS=6 FAIL=0 BLOCKED=1`，多的 1 个 PASS 同样是
新增的 `manifest_empty` 行，FAIL/BLOCKED 与 exit 码未变），两个文件都逐字节流式校验通过。
**这份档不含 `.env` 与任何密钥** —— 恢复时密钥由运维单独提供，
不把凭据复制到第三个地方。做新档时至少要做这三步：bundle `--all`、写 `status.txt`、当场生成并校验清单；
只拷文件不写清单，就是 N97 那个形状。

### 11.4 NAS 第三副本：BLOCKED 与挂载步骤（占位，无任何口令入库）

本机 `net use` 空表、无 Z: 盘，`nas_third_copy` 如实 BLOCKED。挂载步骤（运维在
交互终端执行，**口令绝不写进本仓任何文件、脚本、计划任务或本文档**）：

```
net use Z: \\NAS-HOST\audit-backup /user:<账号> <口令：当场输入>
.venv/Scripts/python.exe -X utf8 scripts/verify_backup.py --root "C:/Users/admin/backups/audit-2026-10-17" --nas-dir "Z:/audit-2026-10-17"
```

（`NAS-HOST`/`audit-backup` 是占位符，拿到真实 NAS 主机名与共享名后替换。）
`--nas-dir` 指向的目录里第三副本逐项哈希一致，`nas_third_copy` 才转 PASS。

### 11.5 语义限定（读结论前先读这段）

verify_backup 的 PASS 证明的是**清单所描述那份快照的内容完整性**（"2026-10-17 的
字节没变"），**不证明存在新鲜的备份**：清单之后拷进去的文件会 FAIL，但"该拷而未拷"
它不回答。快照之后仓库又前进了几十个提交——是否现在重打一份 bundle 并生成完整清单，
是运维的决定（按 N98 挂账；**Task 6 本身刻意没跑 `git bundle`**，但 2026-10-21 控制器
另做了一次、产出 §11.3b 那个带完整清单的新档 —— 那是一次性动作，**不是周期节奏**，
N98 说的"产出动作尚无节奏"仍然成立）。
