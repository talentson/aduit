#!/usr/bin/env python3
"""Task 8 WI-3：把 §0 插进 docs/OPERATIONS.md，并给 §1 / §6.1b 各补一条指向它的更正。

字节级替换（读字节 → 每条锚点必须恰好命中一次 → 写回 LF 字节）：
`pathlib.write_text()` 在这台机器上会吐 CRLF，而 `.gitattributes` 要求 `* text=auto eol=lf`。
"""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(r"D:/工作/audit")
DOC = REPO / "docs" / "OPERATIONS.md"


def credential_needles() -> list[str]:
    """要防的是"文档里出现口令值"，所以判据不该把口令值本身写进这一本脚本。

    原写法在这里硬编码了三个口令字面量当 needle —— 那等于让"证明文档不泄密"的这个文件
    自己成为**第一个把其中某个值写进 tracked 路径的东西**（演示口令那一个本来就在
    `app/scripts/bootstrap.py:101` 与 `scripts/run_human_journey.py:1334` 里，那是源；
    另一个变体值此前只存在于**未跟踪**的工具缓存 `.codeartsdoer/` 之下 —— tracked 路径里从来没有它，
    我不该用一本来"防泄漏"的脚本把它带进去。所以连这段说明都不写那个值本身。）
    正解是**从源里现读**：值留在它该在的地方，判据跟着源自动更新，源改了这里照样有效。
    """
    out: list[str] = []
    for pattern, source in (
        (r'demo_password = "([^"]+)"', "app/scripts/bootstrap.py"),
        (r'AUDITOR_DEMO_PASSWORD = "([^"]+)"', "scripts/run_human_journey.py"),
    ):
        found = re.search(pattern, (REPO / source).read_text(encoding="utf-8"))
        if found:
            out.append(found.group(1))
    return out

SECTION_0 = """## 0. 这台机器上怎么把系统起起来（HUSH 实测口径）

> 这一节是 HUSH Task 8 加的。存在理由：**正文 §1 那三行"启动"在本机照抄跑不通**，
> 而 `start.bat` 与 `.env.example` 两份 shipped 文件今天各有一处"照做就失败"的缺陷
> （F-11 / F-9，本任务已修，见 0.1）。
> 下面每一条命令都在本机原样跑过，读数逐条贴在它下面；工件在 `.superpowers/t8/`
> （tracked，钩子只动过行尾空白），原始未加工的副本在 `.superpowers/tmp/t8/`（git-ignored）。
> 读数时间：2026-10-23 06:43–06:49。

### 0.1 先说清四件"照抄就会失败"的事

1. **`start.bat` 找不到虚拟环境就动全局解释器**（F-11 / R-H32，本任务已修）。
   改前实测：全文只认 `venv\\`（`grep -cF 'venv\\Scripts\\activate.bat' start.bat` = 2），
   而 `.venv` 这个词**一次都没出现过**（`grep -c "\\.venv" start.bat` = 0），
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
3. **§1 让你跑的 `scripts/quick_start.py` 有死路径**：`PROJECT_ROOT = r"E:\\audit"`，
   而本机没有 E: 盘（KNOWN_GAPS N96）。复现（只读文件，不执行它）：
   ```
   C:\\...> findstr /N "PROJECT_ROOT" scripts\\quick_start.py
   9:PROJECT_ROOT = r"E:\\audit"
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

### 0.2 本机开发起法：只有"连副本库"这一条今天真的能跑

**为什么不许直接把服务指向 `data/audit.db`**（这条是整个 §0 里最贵的一句）：
`app/main.py:57-58` 在 startup 调 `ensure_default_admin`，而 `app/scripts/bootstrap.py:54-65`
在 development 下发现哈希不匹配就直接重写 admin 的 `hashed_password` 并打
`[FIX] 管理员密码已重置 (开发模式)`。本机 `data/.generated_admin_password` 现在装的正是
一枚**与库里不匹配**的陈旧值（实测 `len=22`、不带 `Hush-dev@` 前缀 ⇒ 修复前旧代码的轮转值），
所以任何一次"按 `.env` 连原件库"的开发态启动都会改写 `data/audit.db` ⇒ 见 0.7 那笔账。

**今天真跑过的那一条**（`scripts/hush_server.py::server_session`，副本库 + 自动空闲端口）：

```bat
copy data\\audit.db .superpowers\\tmp\\dev-copy.db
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
.venv\\Scripts\\python.exe -X utf8 -m uvicorn app.main:app --host 127.0.0.1 --port 2897 --workers 1 --log-level warning
```

那些 `set` 不是编出来的：逐条抄自 `scripts/hush_server.py:319-351` 的 `build_server_env`
（它就是"这台机器上起得来"的那份白名单，注释里写明了为什么不继承 `.env`），
最后那一行命令行抄自同文件 `:354-359` 的 `build_server_argv`。

实跑读数（`.superpowers/t8/t8_boot_witness.txt`，端口是 `pick_free_port()` 现挑的 2897，**不是 8000**）：

```
argv      : D:\\工作\\audit\\.venv\\Scripts\\python.exe -X utf8 -m uvicorn app.main:app --host 127.0.0.1 --port 2897 --workers 1 --log-level warning
/api/_health_ping -> HTTP 200 body='{"status":"ok"}'
/readyz -> HTTP 200 body='{"status":"ready","dependencies":{"database":{"name":"database","status":"ok","detail":{"status":"connected"}},"cache":{"name":"cache","status":"ok","detail":{"status":"healthy","items":0,"max_size":1000,"approx_bytes":0,"sweep_running":false}},"vector_store":{"name":"vector_store","status":"ok","healthy":false},"llm":{"name":"llm","status":"ok","available":true,"provider":"mock"}}}'
login(admin, 一次性 env 口令) -> HTTP 200 token_present=True keys=['access_token', 'mfa_required', 'refresh_token', 'token_type', 'user']
auth/me -> HTTP 200 body='{"code":0,"message":"success","data":{"id":"…","username":"admin","email":"admin@audit.local","role":"admin","is_active":true,…}}'
服务端日志尾部： 2026-10-23 06:49:00,622 [INFO] audit [-]: 服务就绪 - 端口: 2897 | 环境: development | 调试: False
原件库指纹（运行后）: 一致，无漂移
md5(原件) = 2bc291a60a9436c7da458c34fe4b7a7b
端口 2897 拆场后监听 PID: []
```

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
2. **`data\\.generated_admin_password`** —— F-1（N62）修后它是**开发态权威**：生成一次后
   **持久复用**（`app/core/config.py:259-266` 那条"已在 %s 生成开发态 admin 口令并**持久复用**"）。
   所以"文件里的值"就**是**本机 admin 的登录口令 —— 旧口径"这个文件不是凭据"作废（见 §6.1b）。
   形状读数（**只报长度与形状，不报值**）：`len=22 是否带 Hush-dev@ 前缀=False`
   ⇒ 本机这份正是修复前旧代码留下的轮转值，因此与库里哈希不匹配 ⇒ 0.7 那颗雷。
   自己看值（本机登录用，别贴进任何提交/工单）：`type data\\.generated_admin_password`
3. **演示账号 `auditor`** —— 口令是源码字面量，来源 `app/scripts/bootstrap.py:101`
   （`demo_password = …  # 满足强度规则`，用到它的是 `:112`，`[DEMO]` 日志在 `:119`）。
   本手册**不贴这个值**：`docs/` 是入库的，而本子项目的口径是"凭证只经进程环境给、
   不落任何会被归档的地方"（Python 侧同一件事的实现是 `_boot_scrub_secrets`）。
   要看就读那一行：`findstr /N "demo_password" app\\scripts\\bootstrap.py`
   同一函数的 docstring（`:94`）写着"仅开发/测试环境执行"，守卫在 `:98-99`。

⚠️ `start.bat` 收尾那句"默认账户: admin / <字面量>"已经在本任务里换成来源指引 ——
它过去既贴了凭据值、又在本机是**假话**（F-1 修后生效口令来自上面 1/2 两个来源）。

### 0.4 HUSH 一条命令的跑法与退出码读法

```bat
.venv\\Scripts\\python.exe -X utf8 scripts\\run_human_journey.py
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
`--base-url` / `--json` / `--only`。其中 **`--base-url` 有副作用**：台账第 31 行自己写着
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
**15 行每 IP 限流闸 429**（`app/core/config.py:328 rate_limit_requests=60` +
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
* Git Bash 里跑 `grep` 数反斜杠字面量要用 `grep -cF`：
  实测 `grep -c 'venv\\\\Scripts' start.bat` = **0**（假读数），
  `grep -cF 'venv\\Scripts' start.bat` = **2**（真读数）。R-H47 记过一次同族假红。
* 中文控制台（cp936）下 `findstr` / 本仓脚本的输出会被本地化，匹配"成功/失败"这类词
  比匹配数字更容易读错；要判成败一律取**退出码**，别取文案。

### 0.7 未决：`data/.generated_admin_password` 的陈旧值 vs 钉住的开发库（A/B/C 由人拍板）

**这一节不由文档替人决定。** 形状：F-1 修后那个文件成为开发态权威口令，
而它当前那份值与 `data/audit.db` 里 admin 的 bcrypt 哈希**不匹配** ⇒
下一次 development 形态的真启动会让 `app/scripts/bootstrap.py:54-65` 重写那一行哈希
（一次性，之后就稳定），于是 `data/audit.db` 的 md5 从
`2bc291a60a9436c7da458c34fe4b7a7b` 变成别的值。

代价的**真实大小**（2026-10-23 复测，`grep -rc`；旧口径"四处钉值"是目测，错了）：

| 文件 | 处数 | 是哪一类 |
|---|---|---|
| `tests/conftest.py` | 1 | N71 会话哨兵的期望值（可用 `AUDIT_DB_EXPECTED_MD5` 覆盖） |
| `docs/OPERATIONS.md` | 3 | 本手册 §6.1b / §8.4c / §8.6 |
| `docs/DEPLOYMENT.md` | 1 | 文案 |
| `alembic/versions/2026_10_18_audit_trust_tables.py` | 1 | 迁移 docstring 里的文案 |
| `docs/KNOWN_GAPS.md` | 3 | 文案 —— **且这个文件正被另一个会话编辑（R-H9 冻结）** |
| `scripts/hush_server.py` | 1 | **活断言**：`DEV_DB_EXPECTED_MD5`（`:65`） |
| `tests/test_hush_server.py` | 1 处字面量 + 两处引用它的活断言（`:124`、`:655`） | **活断言**：`:655` 直接拿原件库真 md5 与常量比 |

⇒ **7 个文件 / 11 处**，其中不只有文案：**HUSH 自己的门禁会红**（`original_db_anchor_check`
那一族）+ 全量套件会红。老规矩仍然成立：**必须一次提交重钉全部 11 处**，且改之前先取带时间戳
的库副本；如果走"重锚"那一条路，还**必然**要碰 R-H9 冻结、另一个会话手上的 `docs/KNOWN_GAPS.md`
（3 处）。

三个处置（**未拍板前不要跑 `start.bat`、不要用 `--base-url` 连原件库、不要按 `.env` 连
`data/audit.db` 去登录 admin**）：

* **A｜让它重写一次**：接受 md5 变化，跑一次开发态启动，人工确认库内容无损失（逐表数一遍），
  然后一次提交重钉 11 处（含 2 处活断言与 3 处冻结文件）。代价最小、动作最大。
* **B｜换靶**：把开发态 `DATABASE_URL` 指到副本/另一份库，钉住的这份继续当锚。
  代价：本机 `.env` 是用户自己的文件（本任务不许动），且 §0.2 那条"只有副本能跑"要长期写明。
* **C｜显式给 `DEFAULT_ADMIN_PASSWORD`**：用进程环境变量把那个陈旧文件值**顶掉**，
  于是 bootstrap 不再需要重写哈希。代价：口令来源从此多一条"必须记得设 env"的运维规矩，
  而 `data/.generated_admin_password` 里那份陈旧值仍然躺在那个文件里（下次有人不设 env 就复发）。

拍板结果与日期请写在**本节顶上**，并按结果实施；§6.1b 那条"更新四处钉值"的旧说法已按本表更正。

"""

ONE = """```bash
# 启动
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

# 或使用脚本
python scripts/quick_start.py
```

> ⚠️ 上面这几行在本机**照抄跑不通**，可照抄的正确起法与逐条实测在 **§0**（HUSH Task 8）：
> `--host 0.0.0.0 --port 8000` 既把服务开放到所有网卡、又撞 HUSH 的保留端口 `:8000`（R-H42）；
> `scripts/quick_start.py` 的 `PROJECT_ROOT` 是死路径 `E:\\audit`（KNOWN_GAPS N96，本机无 E: 盘）；
> 而 `.env` 里 `WORKERS=2` + SQLite 是代码拒绝的组合（`app/main.py` 的 `resolve_worker_count`）。
"""

SIX_B = """  不想让它生效，就用 `DEFAULT_ADMIN_PASSWORD` 环境变量显式给一个。
  **（2026-10-23 复测更正：上面这句"四处钉值 / 更新四处"是目测，真值是 7 个文件 / 11 处，
  其中 `scripts/hush_server.py:65` 与 `tests/test_hush_server.py:124/:655` 是**活断言**、
  另有 3 处在 R-H9 冻结的 `docs/KNOWN_GAPS.md` 里；逐处清单与 A/B/C 三个处置见 §0.7。
  "一次提交重钉"的规矩不变，但次数按 11 处核对。）**
"""

REPLACEMENTS = [
    ("## 1. 启动与停止", SECTION_0 + "## 1. 启动与停止"),
    ("""```bash
# 启动
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

# 或使用脚本
python scripts/quick_start.py
```
""", ONE.rstrip("\n")),
    ("""  不想让它生效，就用 `DEFAULT_ADMIN_PASSWORD` 环境变量显式给一个。
""", SIX_B),
]


def main() -> int:
    raw = DOC.read_bytes()
    text = raw.decode("utf-8")
    before = {"bytes": len(raw), "CRLF": raw.count(b"\r\n"), "LF": raw.count(b"\n")}
    for index, (anchor, replacement) in enumerate(REPLACEMENTS, start=1):
        hits = text.count(anchor)
        if hits != 1:
            print(f"锚点 {index} 命中 {hits} 次（要求恰好 1）⇒ **一个字都不写**")
            print("   锚点开头:", repr(anchor[:70]))
            return 1
        text = text.replace(anchor, replacement)
    out = text.encode("utf-8")
    DOC.write_bytes(out)
    after_raw = DOC.read_bytes()
    after = {"bytes": len(after_raw), "CRLF": after_raw.count(b"\r\n"), "LF": after_raw.count(b"\n")}
    print(f"改前 {before}\n改后 {after}")
    print("凭证自检（都应 0）：",
          {f"来自 {src}": after_raw.decode("utf-8").count(n)
           for n, src in zip(credential_needles(), ("bootstrap.py:101", "run_human_journey.py:1334"))})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
