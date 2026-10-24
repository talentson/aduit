# D4 报告：可部署与可恢复（别人 / 别的机器 / 另一台目录）

题目那句可证伪的话：**一个新主体（不是写文档的人、不是这台机的常驻会话）照仓库里的文档
装一遍、启一次、备一份、恢复一次、再杀一次进程 —— 他拿到的结果，是不是文档承诺的结果？**

派发方式：一个陌生 agent 在 `C:/Users/admin/_scratch_d4_clone`（仓库外的独立克隆）执行，
我自己把它的关键实验**重跑了一遍**（WAL 备份那条），并对它的每一句结论回查原始输出。
原始输出已搬进 `.superpowers/evidence/`（文件名以 `d4_` 开头，15 份；凭据形状字段做过**有记录的抹除**，
见各文件抬头）。

一句话结论：**装得起来，但"照文档装"这一步在中文 Windows 上走不完；备份这一步今天会静默
少备数据；文档打印的登录凭据大部分是假的。** 三处都已改，改完各留一条能红的判据。

---

## 1. 装：克隆可以，安装卡在一处已知无轮子的依赖上（不是新账）

| 步骤 | 文档出处 | 实跑 | 读数 |
|---|---|---|---|
| `git clone` 到仓库外目录 | README | **成** | `d4_fresh_clone_log.txt` |
| `pip install -r requirements.txt`（cp312 / 中文 Windows） | README:52、`start.bat:63,78` | **不成** | `chroma-hnswlib` 无 wheel，报 `Microsoft Visual C++ 14.0 or greater is required`，`DOC_PIP_RC=1`：`d4_install_pip_routes.txt` |
| 服务起来（缺 chromadb 的 venv） | — | **成** | 克隆的 `.venv` 里 `chromadb ABSENT / fastapi installed`，`app` 照样启动、健康检查 200 |

这不是新发现的洞：`docs/KNOWN_GAPS.md` **N64** 早就记了同一条，`start.bat:53` 的注释里也写着
"那次 `pip install -r requirements.txt` 大概率中途报错"。**D4 新增的是两件别人没量过的事**：

1. 这台机器上**两个 venv 都没有 chromadb**（仓库的 `.venv` 与克隆的 `.venv`，实测都是
   `ModuleNotFoundError`），而全量套件 **1788 passed / rc=0** 是在这个"缺依赖"的环境里跑出来的
   —— 因为 `app/infrastructure/vector/store.py:415` 用的是**函数内延迟 import**，
   缺它只让向量检索降级（`store.py:96` 那句"503 而不是 500"）。
2. ⇒ 所以 N64 的出路**不是**"给每台 Windows 装 MSVC Build Tools"，而是"把 chromadb 从
   `requirements-core.txt:67` / `requirements.txt:78` 挪进可选依赖"。今天 core 里还带着它，
   所以"装 core 就能跑"这句**还不成立**。动 requirements/pyproject 需要与并发会话对齐口径，
   本轮**只登记**，不改打包面（`docs/KNOWN_GAPS.md` 本身也在冻结名单里）。

## 2. 登录：文档打印的凭据，7 条里 5 条是假的

陌生 agent 用一次性克隆库、不给任何口令环境变量、逐条照文档登录（值不打印，只报来源与形状；
原始表 `d4_credential_matrix_red.txt`）：

| 文档来源 | 用户名 | 结果 |
|---|---|---|
| `docs/ONBOARDING.md` 默认账号表 | admin / auditor / viewer | **三条全 401** |
| `docs/USER_MANUAL.md` §1 与 §2.1 | admin | **两条都 401** |
| `app/scripts/bootstrap.py` 演示口令常量 | auditor | 200 |
| `data/.generated_admin_password`（README/DEPLOYMENT 指的路径） | admin | 200 |

同一份文档体系里，`admin` 有 **3 个互不相同的打印值**；`ONBOARDING` 里写的 `viewer` 账号
**全新安装之后库里根本没有**（直接数那张表：`users` 只有 admin 与 auditor）。
README:124 那句"不存在某个写死在全仓的默认密码"当时也不成立 —— `monitoring/docker-compose.yml`
里 Grafana 的口令是写死的，`bootstrap.py:101` 里演示 auditor 的口令也是写死的。

**处置（本轮改的）**：

- `docs/ONBOARDING.md`：账号表改成**指路**（`DEFAULT_ADMIN_PASSWORD` /
  `data/.generated_admin_password`），不再贴值；`auditor` 一栏按代码里的真条件写
  （只在 `env` 为 development/test **或 `debug=True`** 时创建，条件在 `bootstrap.py:98`），
  并明写"它的口令今天是源码字面量，不是生产可用的凭据"；`viewer` 一栏改成"本产品不创建"。
- `docs/USER_MANUAL.md`：§1、§2.1、注册示例三处口令改为占位与指路。
- `monitoring/docker-compose.yml`：`GF_SECURITY_ADMIN_PASSWORD=${GRAFANA_ADMIN_PASSWORD:?…}`，
  `monitoring/README.md` 同步。
- `README.md:124` 那句收窄成只讲 **admin**，并点出演示 auditor 的例外与出处 —— 不留一句 overstated 的全称否定。
- 判据：`tests/test_docs_have_no_literal_credentials.py`（两条用例）。改前红名单位
  `.superpowers/evidence/d4_doc_credentials_red.txt`（8 处，值已抹，只留 `文件:行号` 与长度），
  改后 `2 passed`。第二条用例还钉住"扫描面自己没瞎"：它必须仍然**看得见** ONBOARDING 那张表的
  密码列 —— 否则文档一改格式，规则就静默失效、用例却全绿。
- 对照实验（同一脚本、`DEFAULT_ADMIN_PASSWORD` 给一次性值 + 文档改写后的形态）：
  **6 条凭据全部 200、判据不报矛盾**（`d4_credential_matrix_green_control.txt`）——
  红不是脚本自己造的形状。

改完之后**同一个工具再跑一次**（`.superpowers/evidence/d4_credential_matrix_after_doc_fix.txt`）：
文档已经**不再贡献任何可试的口令值**，剩下两条来源 —— 代码里的演示 `auditor`、
`data/.generated_admin_password` 里的 admin —— **都 200**；账户普查仍然只有 `admin` 与 `auditor`
（那条假的 `viewer` 随表格一起消失了）。

⚠️ 这一趟还顺手修了**这个工具自己的三个 bug**，因为它们会伪装成产品结论：
① 登录失败的 422 错误信封里 `data` 是**列表**，它当映射取 → `AttributeError` 整趟崩；
② 文档从"贴值"改成"指路"之后，它把整段中文说明当口令去试，报出一个**假 FAIL**
   （现在与守卫同一条口径：含汉字/尖括号的一律不是值）；
③ 收尾删一次性库时撞上 `PermissionError`（刚 kill 的服务还握着 `-wal`），
   于是**表跑对了、退出码却是 1** —— 清 scratch 的失败不该冒充判据，已改成重试 + 如实留话。

**没做的**（超本轮预算，登记）：把 `bootstrap.py` 的演示 auditor 口令也改成随机生成并落文件。
它今天被 7 处测试当准绳（`tests/test_human_journey_findings.py:99`、
`tests/test_hush_executor.py:765,770,786,837,845` 等），改动会波及并发会话刚收尾的 HUSH 工具面，
必须连着 `scripts/run_human_journey.py:1354` 那个重复常量一起收（那处注释写着"刻意不复述"，
而它自己就是复述）。

## 3. 备份：系统一边跑一边备份，**会静默少备数据**（本轮最重的一条）

`scripts/backup_db.py`（R226）原来只做 `shutil.copy2(src, dest)`。本库跑在 WAL 模式下
（`app/infrastructure/database.py:67`），未回写的写在 `audit.db-wal` 里。陌生 agent 报了这个形状，
**我在副本库上独立重跑一遍**（`d4_backup_wal_live_source.txt`，我自己的时间戳 00:05:10）：

```
经 WAL 连接读到的权威行数 = {"projects": 1, "evidences": 4, "audit_events": 1, "audit_seq_counter": 1}
跑 scripts/backup_db.py：rc=0 ✅ 备份完成: ... (8000.0 KB)
恢复件行数               = {"projects": 0, "evidences": 0, "audit_events": 0, "audit_seq_counter": 0}
恢复件 quick_check       = ['ok']
[少备的恢复件 / 同密钥]   ok=true, total=0, empty=true
```

三件事叠在一起才叫严重：**备份成功照样打印**、**备份件自己 `quick_check=ok`**、
**防篡改链校验也说 `ok`**（它只数得到 0 行，于是报 `empty=true`）。
一个"有备份"的系统，恢复出来是一个空世界，而且没有任何一道会响。

**处置**：改用 SQLite 在线备份 API 取**一致快照**（不停服、`mode=ro` 打开源库，绝不由备份工具
去 checkpoint 生产库），并让它自己验：逐表数行数，断言"备份件每张表的行数落在
[快照前源库, 快照后源库] 之间"（严格相等会误报 —— 源库同时在写），不合就**丢弃成品并失败退出**。
输出多打一行对照，运维看得见它验了什么：

```
✅ 备份完成: ... (8004.0 KB) | 覆盖 16 张表 | 源行数(快照前)=3533 备份件行数=3533 源行数(快照后)=3533
   逐表对照(源→备份件): audit_events 1→1, evidences 4→4, knowledge_items 3524→3524, users 2→2, ...
```

判据：`tests/test_backup_db_snapshot.py`（3 条）。改前红
（`d4_backup_red_before_fix.txt` —— 把 HEAD 那份旧实现临时放回原位跑出来的，字节还原后 md5 一致）：

```
AssertionError: 备份件里只有 -1/40 行（-1 = 连表结构都不在备份件里）—— 系统运行时备份会静默丢掉还在 WAL 里的写
2 failed, 1 passed
```

行为退化证明（把在线备份那一行换成 `pass`）：两条守快照/自校验的用例红、
一条与本分支无关的用例仍绿，写字节还原后 md5 一致（`d4_backup_mutation.txt`，跑了两遍，读数一致）。
CLI 端到端在一份 8 MB 真库上两种形态（未压缩 / gzip）都 `rc=0` 且行数对照为 3533=3533。

### 3b. 这条修复由**别人写的仪器**判了一次红与绿（不是我自证）

陌生 agent 留下了它自己的门禁脚本（已入库：`.superpowers/d4/d4_backup_gate.py`）。它不读我的文档、
不读我的注释，只对"正在提供服务的实例"做三件事：备份 → 恢复到空目录 → 逐表数行数、
让应用跑在恢复件上、再让仓库里真正的校验器 `scripts/verify_audit_chain.py` 下判决
（只认 exit 0；exit 3「表是空的」按判据算失败）。同一个脚本、同一个克隆，只换备份实现：

| 备份实现 | 判据 (1) 逐表行数 | (2) 应用能跑在恢复件上 | (3) 校验器 | 判决 |
|---|---|---|---|---|
| HEAD 那份（`shutil.copy2`） | 不过，丢了 `{"projects":1,"evidences":8,"audit_events":1,"audit_seq_counter":1}` | 过 | `exit=3 total=0` | **RED（退出码 1）** |
| 本轮改的（在线备份 API + 自校验） | 过，丢了 `{}` | 过（健康检查 200、admin 登录 200、恢复件上还能继续写） | `exit=0 total=1` | **GREEN（退出码 0）** |

原始输出：`.superpowers/evidence/d4_backup_gate_red_before_fix.txt`、
`.superpowers/evidence/d4_backup_gate_green_after_fix.txt`。
两件值得记的细节：①绿的那趟里 `sha256(备份件) ≠ sha256(源主文件)` —— 这是**对的**，
快照把 WAL 里的写并进来了，所以字节本来就该和"只有主文件"不同；仪器把它作为信息打印，不当失败。
②同一份恢复件**换一把密钥**再验，立刻 `ok=false reason=suspected_key_change`（见 §4）。

文档同步：`docs/USER_MANUAL.md` 那条"定期备份 `data/audit.db`"改成了**用脚本、别手拷**，
并把 WAL 这个坑与"密钥必须一起备"写进同一条（口径见 `docs/OPERATIONS.md` §11）。

## 4. 恢复：三种形状的判决表，以及一个"备份策略与链口径互相打脸"的事实

同一条备份，按运维是否**顺带把 `data/.secret_key` 一起备走**，链校验器给两种完全不同的判决
（`d4_restore_three_shapes.txt`）：

| 情形 | 备份时机 | 密钥是否随行 | `verify_chain` |
|---|---|---|---|
| A | 服务在跑、已 checkpoint 过 | 是 | `ok=true` |
| A' | 同一份恢复件 | **否**（换一把派生密钥） | **`ok=false` `reason=suspected_key_change`** |
| B | 停服后备 | 是 | `ok=true`，且恢复件上可继续写入并再验通过 |
| C | gzip 形态 | 是 | `ok=true` |

⇒ 链的 HMAC 用的是从 `SECRET_KEY` 派生的子密钥（D1-A 之后），所以**没有密钥的恢复，
等于审计链自证作废** —— 报的 `suspected_key_change` 既可能是"密钥不对"也可能是"确实被人动过",
两者分不开。而 `docs/OPERATIONS.md` §11.3b 那份可验证备份**明写不含任何密钥**
（"不把凭据复制到第三个地方"，这条口径本身是对的）。两件事今天还没接上：
**密钥必须有独立的托管与恢复路径，并让恢复的人知道自己处在哪种情形**。本轮把这条写进手册，
具体的密钥托管方案（KMS / 口令加密的 keyfile / 双人分管）需要部署方决定，登记未决。

另有两件如实登记、本轮没动：
- `docs/DEPLOYMENT.md` §「备份与恢复」今天**只有 docker-compose + PostgreSQL 那两条**，
  而 SQLite 是本仓默认部署形态（`README` 与 `.env.example` 都用它）⇒ **默认形态没有任何成文的恢复路径**。
- `C:/Users/admin/backups/audit-2026-10-17` 与 `-10-21` 两档实际内容（我只读列目录）：
  只有 git bundle + `status.txt` + `SHA256SUMS.txt`，**没有审计数据库本身**。
  今天这台机的事实是"代码有可验证备份、数据没有"。

## 5. 崩溃：一次 kill -9 打在最坏的时刻，留下的东西比担心的干净

12 个并发报告生成写，发出后 **0.25 秒** kill -9 服务端（进程由实验自己启动、PID 自证）：
（原始输出整份入库：`.superpowers/evidence/d4_crash_kill9_midwrite.txt`。）

```
各请求读数 = {"0": 200, "1": null, "2": 200, "3": null, ...}   拿到 200 的请求数 = 6
崩溃后侧车 = audit.db=8212480  audit.db-wal=346112  audit.db-shm=32768
PRAGMA quick_check = ['ok']   integrity_check = ok
库里 reports 行数 = 7  按 status 分组 = [('draft', 7)]   content 为空的半行 = 0   孤儿 evidences = 0
链上 2 行 action 分布 = {"login": 2}   audit_seq_counter.value=2  链尾 seq=2
>> 客户端被告知成功的报告，恢复出来的库里查不到的 = 0 条
[重启] 健康检查成、verify ok=true total=3；四轮崩溃重启后同密钥仍 ok
```

读数分开说：
- **没有撕裂**：`quick_check`/`integrity_check` 都 ok，没有空内容的半行，没有孤儿证据，
  重启后还能继续写；WAL 侧车由 SQLite 自己重放。
- **没有假成功**：6 条 200 全部对得上库里的行（0 条"告诉你成功其实没有"）。
- **有一笔没人认领的写**：库里 7 行 vs 客户端拿到 200 的 6 条 ⇒ 有 1 条事务已提交但调用方
  没收到答复（HTTP 语义上正常，但产品与文档都没说"超时的 POST 可能已经生效"，也没给幂等键）。
- **正式文书这件事不进链**：7 份报告、链上 0 条留痕，只有 2 条 `login`。
  "谁在什么时候产出了一份对外文书"这件事今天不在这条防篡改链里 —— 对审计产品这比"备份少行"
  更贴题，但它是**设计口径问题**（要定"哪些动作算审计事件"），归 D5 与 N51 那条专题，
  本轮只把读数钉在这里。

## 6. 中文 Windows 的一键启动：从前连解析都不保证

`start.bat` 是 UTF-8 无 BOM 且没有 `chcp`。cmd.exe 按控制台 OEM 码本（本机 cp936）逐行读批处理，
中文注释被解成垃圾字节，垃圾里蹦出 `)` 就提前闭合 `if (...)` 块，块里剩下的文字**被当命令执行**
（原始级联输出 `d4_startbat_cascade.txt`：`'一?*, 由人决定) if' is not recognized as an internal
or external command`、`'neq' is not recognized` …）。同一个坑在
`start_redis.bat`、`scripts/dev_start.bat`、`scripts/start_all_services.bat`、`scripts/stop_service.bat`
上各有一份 —— 最后那个是**停服**脚本，运维最需要它可靠的时候它最不可靠。

**处置**：5 个 `.bat` 统一在 `@echo off` 之后、任何中文出现之前加 `chcp 65001 >nul`。
判据：`tests/test_windows_launcher_encoding.py` 第一条 —— 含非 ASCII 的 `.bat`，
在那个字节之前必须已出现 `chcp`；改前红 5 条、改后绿。
⚠️ 修的过程里我自己踩了一次值得记的坑：第一次把**中文 REM 说明**插在了 `chcp` 之前，
于是那条说明自己就是第一个非 ASCII 字节，守卫继续报红 —— **守卫是对的，是修复错了**。

同一条判据还管第二件事：文档围栏代码块里让读者敲的启动器必须存在。
`docs/ONBOARDING.md` 让 Linux/macOS 用户跑 `./start.sh`，而仓库里只有 `start-all.sh`
⇒ 改成真名并写上它实际支持的开关（`--no-browser / --skip-deps / --port`）。
限定"只认围栏块、且行内 `#` 之后与整行 REM 不算命令"是实测调出来的：
不限定的话 `docs/OPERATIONS.md` 表格里那句"这个 checker 在仓库外"和 roadmap 里
"删除 `verify_fixes.ps1` 散落"都会被读成坏指令（判据在哭狼，不是文档在说谎）。

## 7. 只登记不修（超出本轮 5 项预算 / 需要外部条件）

1. `chromadb` 从 core 挪进 optional（打包面，需与并发会话对齐；N64 的修法被这句收窄了）。
2. `bootstrap.py:101` 演示 auditor 口令改随机生成 + 连带 `scripts/run_human_journey.py:1354`
   那个重复常量与 7 处测试准绳。
3. SQLite 形态的**成文恢复流程**（DEPLOYMENT §备份与恢复今天只有 PG/docker 两条）。
4. 密钥托管与恢复路径（第 4 节那条打脸）—— 需要部署方决定。
5. 真实备份档里没有审计数据库（第 4 节末读数）。
6. 报告产出写 0 条链事件（第 5 节）；超时的 POST 可能已生效而文档未告知、无幂等键。
7. `.bat` 目前是 LF 结尾（`.gitattributes` 的 `* text=auto eol=lf` 所致）。cmd 对 LF 批处理
   多数能读，但带 `goto`/label 的脚本是已知风险区；改成 `*.bat text eol=crlf` 会影响
   检出规范化，需要单独一轮。
8. `npm install`（前端）在本机今天装不完：`npm error Cannot read properties of undefined
   (reading 'spec')`，原始输出 `d4_frontend_npm_failure.txt`。start.bat 第 4 步会因此
   `exit /b 1` ⇒ "一键启动"今天到不了第 6 步（后端启动）。本轮没有动前端依赖面。
9. `data/.generated_admin_password` 里的值是"生效形状"的开发态口令，下一次 development
   启动可能把 admin 哈希重写成它 ⇒ 钉住的库 md5 变化、哨兵报红。本轮**没有读它的值**。

## 8. 我没测到与缺什么

- **另一台机器 / 另一个操作系统**：本机只有这台 Windows。`docs/DEPLOYMENT.md` 的
  docker-compose 路线需要 Docker（本机没装，按约定我不擅自装软件），Linux 原生路线需要一台
  Linux。⇒ "别人/别的机器"这半题今天只覆盖了"**别人**"（陌生 agent + 仓库外的独立克隆），
  "**别的机器**"仍是 UNVERIFIED，缺的是容器或第二台主机。
- **PG 侧**：本轮所有备份/恢复/崩溃读数都在 SQLite 上；PG 的 `pg_dump` 路线按约定没拉起集群，
  连"备份件恢复后链能不能验"这件事在 PG 上都还没有读数。
- **前端**：只跑到 `npm install` 失败那一步，没有任何"浏览器里点得通"的新证据（HUSH Task 7
  那份 Playwright 覆盖是另一件事，且它的 CI 步骤仍在等并发会话解冻）。
- **崩溃注入的覆盖面**：只崩在报告生成写这一处。链追加写、复核批准（CAS + 链同一事务）
  这两个更关键的时刻还没有被 kill -9 过。
- **恢复演练的规模**：用的是一份 8 MB / 3533 行的真库形状，没有在生产量级（几十万行）上
  测过在线备份的耗时与 `busy_timeout` 交互。

## 9. 本轮改了什么、还欠什么（处置台账，2026-10-25）

**已改并落了判据（每条都有"改前红 / 改后绿 / 行为退化"三态读数）**

| # | 改了什么 | 常驻判据 | 三态读数 |
|---|---|---|---|
| 1 | `scripts/backup_db.py`：`shutil.copy2` → SQLite 在线备份 API + 逐表行数自校验，不合格**丢弃成品并非零退出** | `tests/test_backup_db_snapshot.py`（3 条）＋ 台账行 `d4-backup-online-snapshot`=1、`d4-backup-snapshot-tests-pass`=1 | 改前红 `d4_backup_red_before_fix.txt`（备份件里连表结构都没有）；退化红 `d4_backup_mutation.txt`（两红一绿，还原 md5 一致）；**别人的仪器判的**红→绿：`d4_backup_gate_red_before_fix.txt`（exit 1）→ `d4_backup_gate_green_after_fix.txt`（exit 0） |
| 2 | 文档不再贴凭据值：`ONBOARDING` 账号表、`USER_MANUAL` 三处、`monitoring/README.md`、`monitoring/docker-compose.yml`（→ `${GRAFANA_ADMIN_PASSWORD:?…}`）；README 那句全称否定收窄成只讲 admin 并写出演示账号的真条件 | `tests/test_docs_have_no_literal_credentials.py`（2 条：值扫描 + 扫描面自己没瞎） | 改前红名单 8 处 `d4_doc_credentials_red.txt`；改后 `2 passed`；同一工具的复现版重跑 → 文档已不贡献可试值，剩下两条都 200（`d4_credential_matrix_after_doc_fix.txt`） |
| 3 | 5 个 `.bat` 在第一个非 ASCII 字节之前加 `chcp 65001 >nul`；`ONBOARDING` 的 `./start.sh` 改成真名 `start-all.sh` | `tests/test_windows_launcher_encoding.py`（2 条：代码页 + 围栏里的命令必须存在） | 改前红 5 个 `.bat` + 1 条不存在的路径；改后绿；修的过程中守卫抓出**我自己的插错顺序**（见 §6 的 ⚠️） |
| 4 | `.gitignore` 加 `backups/` | 无判据（它是卫生规则不是产品性质） | 根目录那个目录里是 22 MB / 184 MB 的库副本；**只加忽略，没有删任何文件** |

**登记未修（需要外部条件、需要与并发会话对齐、或超出本轮 5 项预算）**：§7 那 9 条。
其中三条我希望下一轮优先处理，因为它们直接决定"这套系统说的话是不是真的"：

- **报告产出不进链**（§5 第三条）：正式文书是被审计单位对外承担责任的物件，
  "谁在什么时候产出了哪一份"今天不在防篡改链里 —— 这是**领域性质要求的**，不是我加的口径。
- **密钥的托管与恢复路径**（§4 下半）：没有密钥的恢复件，链校验只剩一个无法解释的
  `suspected_key_change`，等于在最需要自证的时刻失去自证能力。
- **真实备份档里没有审计数据库**（§4 末）：代码有可验证备份、数据没有。对审计产品来说
  这句话单独就足以否决"可交付"。

**我这轮没测到、也不该被读成已测的**：别的机器与别的操作系统（本机无 docker、无第二主机）、
PG 侧的备份/恢复/崩溃、前端可用性、崩溃注入只落在报告生成这一处、
以及生产量级数据上的备份耗时。全量套件本轮的落盘读数见 §9 之后补的提交（跑完即补；
若与并发会话撞车导致读数不可信，我会像 0:42 那次一样**中止并如实写明**，不拿它当口径）。

### 9b. 本轮全量套件的读数口径警告（写在这份报告里，免得下一位拿错数）

D4 之后重跑 `tests/ -m "not slow"`，收集到的是 **1812 collected / 8 deselected / 1804 selected**，
而我这轮只加了 7 条用例（3 备份 + 2 文档凭据 + 2 启动器）。多出来的 4 条不属于我 ——
**工作树里此刻还有并发会话未提交的 `tests/test_audit_chain.py` 等五个文件的改动**。
所以这趟的通过数是一个**混树读数**，只能读成"这台机器此刻这棵树跑成什么样"，
不能读成"D4 改完之后 HEAD 是绿的"。要拿后一个数，得先把我的提交单独导出干净树再跑
（历史上有过一次：`git archive` 导出 `82bb5ce` 实测 1768 selected，与当时工作树的 1757 不是一回事，
那条更正记在 `.superpowers/claims` 的收尾说明里）。

⚠️ 补一条我自己的读数事故（写在这里因为它和 D4 的主题一模一样——**陈旧输出被当成实时读数**）：
0:59 之后那两次我报"进度 11%/4 分钟"，读的是 `.superpowers/evidence/d4_suite_round1.txt`
的 tail，而那个文件是 00:49 就被我中止的那一趟留下的 23 行残片；`ps` 一查，根本没有 pytest 在跑。
⇒ **判断"有没有在跑"要看进程，不能看文件尾**；文件不会自己停止增长，它只是停止增长而已。
后来重跑的那一趟完整跑完了，读数记在 `.superpowers/d5/D5_report.md` §5
（1810 passed，混树）。

这趟跑到 5%（12 分钟）被我中止。**中止的两个理由都要写明**：
① 它是混树读数（见上）；② 这台机此刻比 40 分钟前慢一个数量级（同一命令 0:19 起跑时
4 分钟到 11%，0:46 起跑时 12 分钟才到 5%），我当时在跑并发实验（凭据矩阵、门禁重跑、
备份红绿对照），抢的就是 CPU 与 D: 这块外置 PSSD。⇒ **不是产品变慢了，是我自己造成的争抢**，
读数因此两个方向都不可信。全量绿灯留到干净树上单跑那一趟再取。

⚠️ 我自己的流程违规也要记在这里（写这份报告的人是我，违规的也是我）：这一节的第一版提交
我用的是 `git commit -m "…含反引号的中文…"`，而本仓有条用代价换来的硬规则是**提交信息一律走
`git commit -F <文件>`** —— 反引号被 bash 当成命令替换，于是那条消息里的
`d4_backup_gate.py`、`verify_audit_chain.py`、`tests/test_audit_chain.py`、`data/audit.db`
被当作命令**执行**了一遍（输出全是 `command not found` / `Exec format error`，没有写入，
提交也没发生：HEAD 仍是 5169330，主库 md5 与侧车都核过没变）。规则我写过、也遵守过几十次，
这一次是我在深夜自己破的 —— 记下来是因为它提醒：**规则的价值正在它不许"这次情况特殊"**。
