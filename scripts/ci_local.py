#!/usr/bin/env python
r"""一条命令在本地复刻 `.github/workflows/main-ci.yml` 的 10 个 job（Phase 3 Task 2）.

为什么要有这个脚本：那份 YAML 有 608 行、10 个 job、两个 `postgres:16-alpine` service，
而它**从未真正跑过**（本机无远端、无 docker、无 runner）。"CI 会跑什么"今天没有任何东西
钉住 —— 改一行 YAML 不需要任何人同意。本脚本把其中**本机可验证的部分变成能跑、能判、能贴
输出的东西**，并且从 Task 2 起让两边不可能各写一套事实：`main-ci.yml` 里每个 job 的检查类
run 步骤现在只是一行 `python -X utf8 scripts/ci_local.py --job <name>`。

同源方向是**单向**的（裁定 R1）：YAML 调用本脚本；本脚本不在运行时解析 YAML、不做"镜像
它"这件事，YAML 里也不留第二份内联测试命令。每条 step 的注释标的是它抄自 YAML 的**实测行
号**，那是溯源线索而不是依赖 —— 行号漂了不会让本脚本变红；`tests/test_ci_local_contract.py`
钉住的是"两边的 job 集合相等"与"部署类 job 一条都不许真执行"。

退出码（**只在结论态 `0/1/3` 上**与 `scripts/prove_pg_readiness.py` / `scripts/prove_migration_paths.py`
同口径 —— **三态必须可区分，BLOCKED 绝不能被读成绿灯**。差异也写清楚，别读成"整张表一样"：
那两份额外有一个**结论**态 `4`（环境不满足 / 连库地址都没给出），本脚本没有 4；
而 `2 = 用法错误` 这一档本脚本与那两份**都一样** —— 2026-10-21 实测五个脚本
（prove_pg_readiness / prove_migration_paths / ci_local / check_hooks / verify_backup）
带 `--bogus-flag` 全部 exit 2，因为 argparse 自己退的。`2` 不是结论态，别拿它当"验不了"。）：

    0 = 没有阻断性 FAIL，且**检查类**步骤一条 BLOCKED 都没有
    1 = 至少一条**阻断性** FAIL
    3 = 没有 FAIL，但有 BLOCKED 的**检查类**步骤 —— 缺什么已逐条写明，这不是绿灯
    2 = 用法错误（`--job` 的名字不在 STEPS 里）

步骤分两种（裁定 R15；它替代上一轮记在 KNOWN_GAPS N82 的"runner 上永远不绿"那笔账）：
  * `provision=False`（默认）= **检查类**，它的 FAIL/BLOCKED 决定退出码。
  * `provision=True` = **环境准备类的镜像**（apt-get / pip install / npm ci / codecov 上传 /
    bash 起服务）。这些动作在 CI 上是 runner 在调用本脚本**之前**就做完的，而本机受"不新增/
    升级依赖"的硬约束只能是 `argv=None` 的 BLOCKED —— 所以它们的 BLOCKED **不参与退出码**，
    否则 `code-quality` 在 runner 上三条真检查全 PASS 也永远拿不到 0（上一轮实测正是这个形状）。
    它们照样逐条打印、照样进 `小计`，两边的步骤数仍然可核对；只是不再决定颜色。
    刻意**没有**做 `--checks-only` 这类开关：那会造出两种方言（R15 已裁）。

非阻断步骤（`blocking=False`）今天只有**一条**，且它不是从 YAML 的 `continue-on-error` 镜像来的
（那条的来历是 82ffccb 的 YAML 原 :78；步骤折叠之后 YAML 今天只有 codecov 上传与 Slack 通知两处
`continue-on-error: true`，两者都登记成 `provision`，不在这条的行列里）。它是本机额外的一条前瞻，
理由写在 Step 的 `non_blocking_reason` 里，并由 `_validate_registry()` 与
`EXPECTED_NON_BLOCKING` 焊住（终审 I-1）。
失败照样打印 `FAIL(非阻断)` 并进小计，但**不改变退出码** —— GitHub Actions 对
continue-on-error 步骤就是这么判的，把它算成红灯等于凭空加一道门禁。

"看着像过、其实没有对象"的形状另有专门判定（裁定 R17）：打 `PASS(无对象)`（`NO_OBJECT`）而不是
`PASS`。`repo-hygiene` 的 `git diff --staged` 在 `actions/checkout` 之后**结构上必定是空索引**，
所以那条 job 的退出码 0 从来不等于"卫生检查通过了"；runner 侧用
`--base "$GITHUB_SHA^..$GITHUB_SHA"` 给它一个真对象，本机没有对象时结论行会明说这是空跑
（KNOWN_GAPS N85）。

可执行性是在 **import 期**按本机解析的（`_module_argv` / `_npx_argv` / `_git_argv`）：同一个提交
在不同机器上的"可执行步骤数"不同（本机没装 safety → 那条 BLOCKED；runner 装了 → 真跑）。
`--list --json` 的 `machine_dependent` 段把这件事写成机器可读的声明 —— 步骤数不是跨机器常量（R20）。

本机今天（2026-10-20）的真实结论：
  * `code-quality` **退出码 0**：`ruff` / `mypy` / `check_type_debt` 三条真检查 PASS，
    `ruff format --check` 是非阻断 FAIL（基线未建立），那条 install 镜像 BLOCKED 但是
    provision（不参与退出码）。上一轮它是 3，就是因为这条规则还没定下来（R15）。
  * `security-scan` **退出码 1** —— `pip-audit` 实测 `Found 149 known vulnerabilities in 8
    packages`（KNOWN_GAPS N79），`bandit -ll` 实测 2 处 HIGH B324（N81），两条都是真红；
    `safety` 本机没装 → BLOCKED（不许拿 pip-audit 顶成第二条判据）。
  * `unit-tests` / `integration-tests` 整组 BLOCKED（**仍是退出码 3**：BLOCKED 的是检查类步骤，
    不是 provision）—— 它们的 PostgreSQL 是
    `main-ci.yml:131-144`/`:246-258` 的 service 容器（`localhost:5432`），本机没有；
    **不许降回 SQLite 再报成 PASS**（裁定 R4 / KNOWN_GAPS N80：`.env.test` 全仓无人读，
    `app/core/config.py:403/:412` 只认 `.env`，所以那两个 job 今天跑的一直是默认 SQLite）。
  * `frontend-checks` 的 `npx vitest run` 是 FAIL（基线 16 failed / 55 passed / 1 skipped，
    归 Task 4）。这一条是**本计划新增**的 YAML 步骤，YAML 今天并没有它。
  * `repo-hygiene` 在空索引下打 `PASS(无对象)`（R17）—— 退出码 0 但结论行不是"检查通过"。
  * `docker-build` / `deploy-staging` / `deploy-production` / `generate-changelog` 全部
    BLOCKED 且**从不执行任何命令**（`argv is None`）—— 本地绝不去跑 docker/aws/kubectl/公网。

install / apt-get / npm ci / codecov 上传 / bash 起服务这些**环境准备**步骤在 YAML 里保留
（它们不是检查），在本脚本里按裁定 R15 登记成 `provision=True` 的 `argv=None` 镜像：本机跑不了
（硬约束禁止装东西），CI 上又已经在调用本脚本之前由 runner 做完了。上一轮把它们的 BLOCKED 也算进
退出码，于是 `code-quality` 这类 job 在 runner 上恒为 3、永远不绿（那是计划自身的缺陷，KNOWN_GAPS
N82 记的就是它）；本轮把"provision 的 BLOCKED 不参与判定"定成规则，N82 同时改写成"已裁定的设计
决定 + 改了什么"。做法是**给步骤加种类字段**，不是加 `--checks-only` 开关（开关=两种方言）。

环境变量注入（裁定 R4 的本机等价物）：`_job_env()` 给 `unit-tests`/`integration-tests` 起的
每个子进程注入与 YAML job 级 `env:` 同一组变量，其中 `DATABASE_URL` 必须是
`postgresql+asyncpg://…` —— 裸 `postgresql://` 会被 Settings 的驱动校验直接拒（实测
`ValidationError: database_url 必须以 sqlite+aiosqlite:/// 或 postgresql+asyncpg:// 开头`）。
控制者要把这两个 job 指到本机 5433 的临时实例上复测，只需设
`CI_LOCAL_PG_URL=postgresql+asyncpg://…@127.0.0.1:5433/…`，探针与注入的 URL 一起跟着走。

Task 1 的 `scripts/prove_migration_paths.py` 作为 `integration-tests` 的一条 step 被调起，它读的是
**自己那一组环境变量**（裁定 R16：上一轮 `_job_env()` 一个都没导出，于是那条 step 在 CI 上永远
BLOCKED —— 而脚本的 PG 探测默认端口是 5433，service 容器在 5432，两个数对不上）：
`PROVE_MIG_PG_URL`（一次性 PG 库，由本脚本的 `_pg_url()` 生成，所以跟着 `CI_LOCAL_PG_URL` 走）、
`PROVE_MIG_SCRATCH_DIR`（绝对、存在、POSIX 安全的一次性目录，由 `tempfile` 派生）、
`PROVE_MIG_PYTHON`（= `sys.executable`，脚本自己也是这个默认，导出只是为了让两侧显式同源）。
它另外两组判据需要**破坏性动作**才能跑（P 组要在一次性库上 drop/create、T 组要一个真目标库），
本机受"不起 PG / 不碰 data/audit.db"的硬约束**不解锁**，所以只有 runner 上（一次性 service
容器）才给它 `--allow-destructive` + `PROVE_MIG_TARGET_URL`；本机那条如实 BLOCKED，
不是 FAIL，也不是绿灯（`_ci_runner_only_args()`）。

子进程一律用 `sys.executable`（谁启动本脚本就用谁的解释器），不碰 PATH 上那个没装本项目
工具的 3.13 系统解释器；调用 `git` 的步骤注入 `GIT_CONFIG_COUNT/safe.directory`，**值是仓根的
绝对路径而不是通配符**（R26/R32 —— 通配符等于给整棵子进程树关掉属主保护，而这里需要被认下来的
只有这一个目录）。成因是**这个库的属主是另一台机器上的 SID、本机不可解析**（N18 更正后；
"本仓路径含非 ASCII"只是共现、不是机制 —— `D:/工作/audit` 在 git 输出里打印得好好的，
普通只读 `git log`/`git ls-files` 一样死在 dubious ownership）。这不是形式：同一台机器同一个 git，
实测去掉这三个变量后 `git diff --staged --name-only` 是 rc=129（仓库根本没被认下来），注入后
rc=0 —— 不注入就是一条假红。本脚本从不写全局 git 配置，也从不启动 PostgreSQL。

    .venv/Scripts/python.exe -X utf8 scripts/ci_local.py --list
    .venv/Scripts/python.exe -X utf8 scripts/ci_local.py --list --json
    .venv/Scripts/python.exe -X utf8 scripts/ci_local.py --job code-quality
    .venv/Scripts/python.exe -X utf8 scripts/ci_local.py --job security-scan   # 今天 exit 1

"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

REPO_ROOT = Path(__file__).resolve().parent.parent
FRONTEND = REPO_ROOT / "frontend"
SCRIPTS_DIR = REPO_ROOT / "scripts"
PROVE_MIGRATION_PATHS = SCRIPTS_DIR / "prove_migration_paths.py"
PY = sys.executable

PASS = "PASS"
FAIL = "FAIL"
BLOCKED = "BLOCKED"
# R17：判据**没有对象**时不许读成 PASS（"空索引 + 黑名单 0 命中"= 什么都没验）。
# 它既不是 FAIL（没有东西被证明是坏的）也不是 BLOCKED（步骤本身跑成了），所以给第四个值，
# 在退出码口径里与 PASS 同权（不红、不 BLOCKED），但在小计与结论行里单独点名。
NO_OBJECT = "PASS(无对象)"

EXIT_ALL_PASS = 0
EXIT_FAIL = 1
EXIT_USAGE = 2
EXIT_BLOCKED = 3

# 这四组 job 在本地**永远**只能是 argv=None（裁定 R5 + 契约测试第②条钉住）：部署、镜像、
# changelog。它们不是 provision（环境准备），所以它们的 BLOCKED 照旧进退出码 —— 本机
# `--job deploy-production` 就是 exit 3，这是 brief Step 5 验收的形状，不许被 R15 顺手抹平。
NEVER_MIRRORABLE_JOBS = frozenset(
    {"docker-build", "deploy-staging", "deploy-production", "generate-changelog"}
)

# 表数下限的出处：.github/workflows/main-ci.yml:319（`test "$n" -ge 13`）。
MIN_DOMAIN_TABLES = 13

# CI 里这两个 job 的 PostgreSQL 是 service 容器（main-ci.yml:131-144 / :246-258），端口 5432。
DEFAULT_CI_PG_URL = "postgresql+asyncpg://test_user:test_password@localhost:5432/test_db"
# 控制者复测用的开关：指到本机 5433 的临时实例（docs/OPERATIONS.md 8.2），探针与注入同步跟随。
PG_URL_OVERRIDE_ENV = "CI_LOCAL_PG_URL"
LOCAL_PG_HINT_PORT = 5433

# 单步超时必须**小于**它所在 job 的 `timeout-minutes`，否则 runner 会先把整个 job 杀掉，
# 本脚本这条"判据没跑完就是 FAIL"的口径在 CI 上永远轮不到触发（上一轮一刀切 1800s 就大于
# 它镜像的 15/20/30 分钟，等于装饰 —— R20）。数值 = YAML 的 timeout-minutes×60 − 120s 余量。
# 出处（改前坐标）：code-quality:48=15m / frontend-checks:91=15m / unit-tests:129=30m /
# integration-tests:235=45m / security-scan:327=20m；deploy 类与 repo-hygiene 没有 timeout-minutes。
_TIMEOUT_MARGIN_S = 120
DEFAULT_STEP_TIMEOUT_S = 900  # 没有 timeout-minutes 的 job：要么秒回，要么本来就 argv=None
JOB_TIMEOUT_S: dict[str, int] = {
    "code-quality": 15 * 60 - _TIMEOUT_MARGIN_S,
    "frontend-checks": 15 * 60 - _TIMEOUT_MARGIN_S,
    "unit-tests": 30 * 60 - _TIMEOUT_MARGIN_S,
    "integration-tests": 45 * 60 - _TIMEOUT_MARGIN_S,
    "security-scan": 20 * 60 - _TIMEOUT_MARGIN_S,
    "docker-build": 30 * 60 - _TIMEOUT_MARGIN_S,
    "deploy-staging": 20 * 60 - _TIMEOUT_MARGIN_S,
    "deploy-production": 30 * 60 - _TIMEOUT_MARGIN_S,
}
STEP_TIMEOUT_S = DEFAULT_STEP_TIMEOUT_S  # 兼容旧名字：schema_gate 内部子进程的缺省上限


def _step_timeout_s(job: str) -> int:
    return JOB_TIMEOUT_S.get(job, DEFAULT_STEP_TIMEOUT_S)


# repo-hygiene 的黑名单：前半组逐字抄自 main-ci.yml:605（一个字没改），后半组是 Phase 3
# Task 2 修复轮 R20 追加的**本脚本自己的产物** —— `--job code-quality` 往仓根写
# type-annotation-debt.md，bandit 写 bandit-report.json，原先两边都没挡：`git add -A` 会
# 把它们提交进去而门禁一声不响。已同时加进 .gitignore（N86 记这笔账的其余半）。
HYGIENE_PATTERN = (
    r"^(data/uvicorn|data/r.*_output|test_out.*\.txt|data/\.secret_key|data/\.startup_report"
    r"|test_api\.py|test_analyze\.py|tests_e2e_audit\.py|diagnose_login\.py"
    r"|type-annotation-debt\.md|bandit-report\.json|safety-report\.json)"
)

_ADMIN_PASSWORD_ENV = "DEFAULT_ADMIN_PASSWORD"
_ADMIN_PASSWORD_PLACEHOLDER = "Ci-local-placeholder-Not-a-credential-1!"

# Settings() 在 DEFAULT_ADMIN_PASSWORD 缺失时会生成随机口令并写 data/.generated_admin_password
# （N57(b)/N62）。本脚本自己从不登录，这个占位值不可能是凭据；运维已设真值则原样保留。
# 口径照抄 prove_migration_paths.py:73-79（必须早于任何子进程）。
os.environ.setdefault(_ADMIN_PASSWORD_ENV, _ADMIN_PASSWORD_PLACEHOLDER)

NO_NEW_DEPS = "不新增依赖的硬约束（Global Constraints）；CI 侧由 actions 安装"


# ─────────────────────────── 可执行性探测（决定 argv 与 BLOCKED）───────────────────────────
def _module_argv(module: str, *args: str) -> tuple[str, ...] | None:
    """`python -m <module> …`；本环境没这个包就返回 None（→ BLOCKED），不假装跑得动。

    用 `sys.executable -m` 而不是裸命令名：PATH 上那个 `python` 是系统 3.13，没装本项目的
    ruff/mypy/bandit/pip-audit，混用只会得到"工具不存在"这种与门禁无关的红。
    """
    try:
        if importlib.util.find_spec(module) is None:
            return None
    except (ImportError, ValueError):
        return None
    return (PY, "-X", "utf8", "-m", module, *args)


def _npx_argv(*args: str) -> tuple[str, ...] | None:
    """`npx <args…>`（Windows 上 which 解析到 npx.CMD）；没有 Node 时返回 None → BLOCKED。"""
    npx = shutil.which("npx")
    if not npx:
        return None
    return (npx, *args)


def _git_argv(*args: str) -> tuple[str, ...] | None:
    """`git <args…>`；PATH 上没有 git 就返回 None → BLOCKED（不是"判据通过"）。"""
    git = shutil.which("git")
    if not git:
        return None
    return (git, *args)


def _self_call_argv(function_name: str) -> tuple[str, ...]:
    """让一条 step 回调本模块里的函数：`python -c "import ci_local; ci_local.<fn>()"`。

    存在的理由：`main-ci.yml:303-319` 的 schema gate 是 bash + psql 的多命令块，本机既没有
    bash 也没有 psql；Global Constraints 只允许本任务新增 `ci_local.py` 这一个脚本，所以判据
    写在下面的 `schema_gate()` 里，由这条 step 以子进程方式调起 —— 它仍然是"一条可执行的
    argv"（CI 上真能跑），而不是"本机跑不了所以抹掉"。
    """
    prog = (
        f"import sys; sys.path.insert(0, {str(SCRIPTS_DIR)!r}); "
        f"import ci_local; raise SystemExit(ci_local.{function_name}())"
    )
    return (PY, "-X", "utf8", "-c", prog)


def _tcp_open(host: str, port: int, timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _pg_url() -> str:
    return os.environ.get(PG_URL_OVERRIDE_ENV, "").strip() or DEFAULT_CI_PG_URL


def _pg_host_port() -> tuple[str, int]:
    parts = urlsplit(_pg_url())
    return parts.hostname or "localhost", parts.port or 5432


def _mask_url(url: str) -> str:
    """口令从不进输出（口径同 prove_migration_paths.py 的 `_mask_url`）。"""
    return re.sub(r"://([^/@:]+):[^@]+@", r"://\1:***@", url)


def _pg_owner(url: str) -> str:
    """URL 里的用户名就是 owner：CI 是 `test_user`（service 容器的 POSTGRES_USER），
    本机那台临时实例是 `initdb -U audit_test`。上一轮 `CREATE DATABASE … OWNER test_user`
    写死，控制者按 OPERATIONS 8.2 用 CI_LOCAL_PG_URL 指到 5433 复测时撞的是
    `role "test_user" does not exist` —— 那是一条由镜像自己造出来的红（R19）。"""
    return urlsplit(url).username or "test_user"


# ── Task 1 脚本的环境契约（裁定 R16）────────────────────────────
# scripts/prove_migration_paths.py 读的是它自己那一组环境变量，不是 DATABASE_URL：
#   PROVE_MIG_PG_URL / PROVE_PG_DATABASE_URL  → P 组的一次性 PG 库（postgresql+asyncpg://…）
#   PROVE_MIG_TARGET_URL                       → T 组（运维目标库），不给就整组 BLOCKED
#   PROVE_MIG_PYTHON                           → 跑 alembic 子进程的解释器（默认 sys.executable）
#   PROVE_MIG_SCRATCH_DIR                      → 一次性 SQLite 副本目录（必须绝对且存在）
# 它的 PG 探测默认端口是 5433（本机便携实例），service 容器在 5432 —— 只要显式导出
# PROVE_MIG_PG_URL，那个 5433 的默认值就完全走不到，两边端口对不上的问题也随之消掉。
PROVE_PG_URL_ENV = "PROVE_MIG_PG_URL"
PROVE_TARGET_URL_ENV = "PROVE_MIG_TARGET_URL"
PROVE_PYTHON_ENV = "PROVE_MIG_PYTHON"
PROVE_SCRATCH_DIR_ENV = "PROVE_MIG_SCRATCH_DIR"
# 本机默认**不**解锁破坏性动作（不起 PG、不 drop 任何库）；控制者明确要跑 P 组才自己设这个开关，
# 且必须把 CI_LOCAL_PG_URL 指到一次性库。runner 上 service 容器本来就是一次性的，自动解锁。
ALLOW_DESTRUCTIVE_ENV = "CI_LOCAL_ALLOW_DESTRUCTIVE"


def _destructive_allowed() -> bool:
    """PG 组的四步会 createdb/dropdb，目标库只允许是**一次性**库（service 容器或明确的 scratch 名）。"""
    if os.environ.get(ALLOW_DESTRUCTIVE_ENV, "").strip() in {"1", "true", "True"}:
        return True
    return os.environ.get("GITHUB_ACTIONS", "").strip().lower() == "true"


def _prove_scratch_dir() -> str:
    """给 Task 1 脚本的一次性目录：`tempfile` 派生 → Windows 是 %LOCALAPPDATA%\\Temp、
    POSIX 是 /tmp，两边都是绝对路径（脚本要求绝对且存在，否则 exit 4）。绝不落在仓库里。"""
    scratch = Path(tempfile.gettempdir()) / "ci_local_prove_migration"
    try:
        scratch.mkdir(parents=True, exist_ok=True)
    except OSError as exc:  # 建不出来就退回系统临时目录本身（它必然存在）
        print(f"[warn] 建不出 {scratch}（{type(exc).__name__}），改用 {tempfile.gettempdir()}")
        return tempfile.gettempdir()
    return scratch.as_posix()


def _prove_migration_args() -> tuple[str, ...]:
    """`prove_migration_paths.py` 的 argv。

    本机只有 S/X 两组能判（T 组没有目标库、P 组没有可破坏的一次性 PG），脚本因此 exit 3，
    本 step 按 `_verify_three_state` 映射成 BLOCKED —— 如实的红/缺不靠塞参数抹平。
    runner 上有 postgres:16 service（一次性容器，POSTGRES_DB=test_db 由它自己建），才给
    `--allow-destructive` + `PROVE_MIG_TARGET_URL`，让 P/T 两组也有真结论（R16：否则
    `main-ci.yml` 顶部那句"CI 与本机同一组退出码"就是假话，而这条 step 在 CI 上永远 BLOCKED）。
    """
    argv = (PY, "-X", "utf8", str(PROVE_MIGRATION_PATHS))
    if _destructive_allowed():
        argv += ("--allow-destructive",)
    return argv


# ─────────────────────────────── 子进程 env（裁定 R4）───────────────────────────────
def _job_env(job: str) -> dict[str, str]:
    """给本 job 起的每个子进程注入等价 env。

    `main-ci.yml:182-194` 与 `:284-294` 写的是 `.env.test`，而 `app/core/config.py:403/:412`
    只认 `.env`，全仓也没有第二处读 `.env.test` —— 那两个 job 今天跑的其实是 Settings 的默认
    SQLite，却声称在测 PostgreSQL（死配置，KNOWN_GAPS N80）。Step 4 起 YAML 改用 job 级 `env:`
    显式注入，本函数就是它的本机等价物：变量集合逐条来自那两块 heredoc。
    """
    env = os.environ.copy()
    # 这个库的**属主是另一台机器上的 SID、本机不可解析**（N18 更正后的成因，R24/R32；不是"路径含
    # 非 ASCII" —— 路径在 git 的输出里打印得好好的，普通只读 `git log`/`git ls-files` 一样死在这里）。
    # 不注入这三行，任何 `git` 子进程都是 "detected dubious ownership"，repo-hygiene 变成假红。
    # 值是**仓根本身**而不是 `'*'`（R26/R32）：通配符会把整棵子进程树的 safe.directory 保护一起关掉，
    # 而这里需要被认下来的只有这一个目录。**从不写全局 git 配置**。
    env["GIT_CONFIG_COUNT"] = "1"
    env["GIT_CONFIG_KEY_0"] = "safe.directory"
    env["GIT_CONFIG_VALUE_0"] = str(REPO_ROOT)
    env.setdefault(_ADMIN_PASSWORD_ENV, _ADMIN_PASSWORD_PLACEHOLDER)
    env["PYTHONUTF8"] = "1"

    if job == "unit-tests":
        # 取自 main-ci.yml:185-193 那 9 行；只有 DATABASE_URL 按 R4 换成合法驱动前缀。
        env.update(
            {
                "DATABASE_URL": _pg_url(),
                "REDIS_HOST": "localhost",
                "REDIS_PORT": "6379",
                "SECRET_KEY": "test-secret-key-for-ci",
                "JWT_SECRET": "test-jwt-secret-key",
                "JWT_ALGORITHM": "HS256",
                "ACCESS_TOKEN_EXPIRE_MINUTES": "30",
                "OLLAMA_HOST": "http://localhost:11434",
                "LLM_CACHE_ENABLED": "false",
            }
        )
    elif job == "integration-tests":
        # 取自 main-ci.yml:287-293（那份的 DATABASE_URL 本来就是 asyncpg 前缀，照抄）。
        env.update(
            {
                "DATABASE_URL": _pg_url(),
                "SECRET_KEY": "ci-integration-test-secret-key-32chars-minimum",
                "ENV": "test",
                "DEBUG": "false",
                _ADMIN_PASSWORD_ENV: _ADMIN_PASSWORD_PLACEHOLDER,
                "LLM_PROVIDER": "mock",
                "LLM_FALLBACK_PROVIDER": "mock",
            }
        )
        # 裁定 R16：`Prove migration paths` 那条 step 调的是 Task 1 的脚本，它只认自己那一组
        # 环境变量。上一轮这里一个都没导出 → 那条 step 在 CI 上永远 BLOCKED（P 组连不上库、
        # 还拿 5433 的默认探测去对 5432 的 service 容器）。
        env[PROVE_PG_URL_ENV] = _pg_url()
        env[PROVE_PYTHON_ENV] = PY
        env[PROVE_SCRATCH_DIR_ENV] = _prove_scratch_dir()
        if _destructive_allowed():
            # 一次性 service 容器：T 组判的就是这个库（跑在其它检查之后，不影响它们）。
            env[PROVE_TARGET_URL_ENV] = _pg_url()
    return env


# ─────────────────────────────── 前置探针（BLOCKED 的成因）───────────────────────────────
def _pg_service_reason() -> str | None:
    """CI 侧那个 5432 的 service 容器在本机存不存在？探不到就整条 BLOCKED，绝不降回 SQLite。"""
    host, port = _pg_host_port()
    if _tcp_open(host, port):
        return None
    if _tcp_open("127.0.0.1", LOCAL_PG_HINT_PORT):
        extra = (
            f"本机 127.0.0.1:{LOCAL_PG_HINT_PORT} 有临时实例（docs/OPERATIONS.md 8.2）—— 要真跑这一条就设 "
            f"{PG_URL_OVERRIDE_ENV}=postgresql+asyncpg://…@127.0.0.1:{LOCAL_PG_HINT_PORT}/…（本脚本只做只读探针，"
            "不会自己去起它）"
        )
    else:
        extra = (
            f"本机那台临时 PG（C:\\Users\\admin\\backups\\pg17，127.0.0.1:{LOCAL_PG_HINT_PORT}）今天也是停着的"
            f"（按设计），起法见 docs/OPERATIONS.md 8.2；起来后用 {PG_URL_OVERRIDE_ENV} 指过去即可复测本条"
        )
    return (
        f"本 job 的 PostgreSQL 是 main-ci.yml:131-144 / :246-258 的 service 容器，探 {host}:{port} 不通"
        f"（注入的 DATABASE_URL={_mask_url(_pg_url())}）。{extra}。"
        "不许降回 SQLite 再把这条报成 PASS（R4 / KNOWN_GAPS N80）"
    )


def _live_server_reason() -> str | None:
    """main-ci.yml:335-344 用 bash 后台起 uvicorn + curl 轮询；本机镜像不自动拉起长驻服务。"""
    if _tcp_open("127.0.0.1", 8000):
        return None
    return (
        "127.0.0.1:8000 上没有服务。手工复现 main-ci.yml:335-344 那一步："
        f"`{PY} -X utf8 -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1`，"
        "轮询 /api/_health_ping 就绪后再跑本 job（本脚本不代替门禁起服务）"
    )


def _frontend_deps_reason() -> str | None:
    if not FRONTEND.exists():
        return f"找不到前端目录 {FRONTEND}"
    if not (FRONTEND / "node_modules").exists():
        return (
            "frontend/node_modules 不存在，而 `npm ci` 落在「不新增/升级依赖」的硬约束里"
            "（含 frontend/package.json）；CI 侧由 main-ci.yml:117-118 的 npm ci 完成"
        )
    if shutil.which("npx") is None:
        return "PATH 上没有 npx（CI 侧由 actions/setup-node@v4 提供 Node 20，见 main-ci.yml:110-115）"
    return None


def _git_reason() -> str | None:
    if shutil.which("git") is None:
        return "PATH 上没有 git，而本条判据就是对 `git diff --staged` 的输出做正则（main-ci.yml:604-605）"
    return None


# ─────────────────────────────── 数据结构与登记表 ───────────────────────────────
@dataclass
class Step:
    name: str
    argv: tuple[str, ...] | None
    blocking: bool
    requires: str = ""
    # R15：provision=True 是**环境准备类的镜像**（apt-get / pip install / npm ci / codecov 上传 /
    # bash 起服务）。它在 runner 上先于本脚本发生、在本机受"不新增依赖"的硬约束跑不了，所以它的
    # BLOCKED **不参与退出码**（照旧打印、照旧进小计，两边步骤数仍可核对）。检查类步骤保持默认
    # False —— 它们的 FAIL/BLOCKED 才决定颜色。这不是"只判可执行步骤"的开关：种类登记在数据里，
    # 只有一种运行方式、一套判定口径。
    provision: bool = False
    # 终审 I-1：`blocking=False` 是**第二个**能把 FAIL 从退出码里抹掉的旋钮（第一个是 provision，
    # 它已经被 R21 的 import 期不变量焊住）。所以每一个"非阻断"都必须在这里留下**可核对的理由**，
    # 并由 `_validate_registry()` 判三件事：非阻断⇒理由非空、阻断⇒理由必须为空（不许留孤儿说明）、
    # 非阻断集合==`EXPECTED_NON_BLOCKING`（有人新加一条 blocking=False 就是 import 期炸，逼出场）。
    non_blocking_reason: str = ""


Verdict = tuple[str, str]
Verifier = Callable[[subprocess.CompletedProcess[str]], Verdict]
Precondition = Callable[[], str | None]

_VERIFIERS: dict[tuple[str, str], Verifier] = {}
_PRECONDITIONS: dict[tuple[str, str], tuple[Precondition, ...]] = {}
_CWD: dict[tuple[str, str], Path] = {}
_NOTES: dict[tuple[str, str], str] = {}
# YAML 用 `… | tee type-annotation-debt.md`（main-ci.yml:88）把报告留给 upload-artifact。
# 本机镜像不用 shell 的 tee，直接把 stdout 落成同一个文件名，CI 的 artifact 路径不变。
_ARTIFACTS: dict[tuple[str, str], str] = {}


def _verify_hygiene(proc: subprocess.CompletedProcess[str], object_desc: str = "暂存区") -> Verdict:
    """main-ci.yml:602-608 的等价判据。git 调用失败**绝不记成 PASS**。

    R17：`git diff --staged` 在 `actions/checkout` 之后结构上就是空索引，"0 个文件命中黑名单"
    没有对象可判。那种结局打 `PASS(无对象)`（`NO_OBJECT`）而不是 `PASS`，结论行不会把它算成
    验证通过；要给对象就用 `--base <rev-spec>`（runner 上比对 `$GITHUB_SHA^..$GITHUB_SHA`）。
    """
    if proc.returncode != 0:
        tail = (proc.stdout + proc.stderr)[-600:]
        return (
            FAIL,
            f"git diff 调用失败 (exit {proc.returncode})：判据没跑成就是 FAIL，"
            f"不许当成“{object_desc}没有文件”而放绿。输出末段：{tail}",
        )
    files = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    if not files:
        return (
            NO_OBJECT,
            f"{object_desc}里 0 个文件 —— 无对象可判：黑名单一条都没撞上，但这一条什么都没验证"
            "（不是 PASS）。CI 侧要给对象：`--base \"$GITHUB_SHA^..$GITHUB_SHA\"`（R17 / N85）。",
        )
    regex = re.compile(HYGIENE_PATTERN)
    hits = sorted(f for f in files if regex.match(f))
    if hits:
        return (FAIL, f"运行时/脚本产物出现在{object_desc}（main-ci.yml:606 的黑名单）：" + ", ".join(hits))
    return (PASS, f"Hygiene OK（{object_desc}共 {len(files)} 个文件，无一命中 main-ci.yml:605 的黑名单）")


def _verify_three_state(proc: subprocess.CompletedProcess[str]) -> Verdict:
    """被镜像的脚本自带四态退出码（0/1/3/4）时按它的口径判，而不是"非 0 即红"。

    现在只有 `scripts/prove_migration_paths.py` 走这条：它的 3 = "没有 FAIL 但有 BLOCKED"、
    4 = "环境不满足"，两者都该镜像成本脚本的 BLOCKED 而不是 FAIL。
    """
    code = proc.returncode
    tail = (proc.stdout + proc.stderr)[-600:]
    if code == 0:
        return (PASS, f"exit 0；输出末段：{tail}")
    if code in (EXIT_BLOCKED, 4):
        return (BLOCKED, f"子脚本 exit {code}（3=BLOCKED 无 FAIL，4=环境不满足）；输出末段：{tail}")
    return (FAIL, f"子脚本 exit {code}；输出末段：{tail}")


def schema_gate() -> int:
    """`main-ci.yml:303-319` 那条 schema 门禁的可移植实现（本机没 bash/psql 也能表达判据）。

    四步与 YAML 一一对应：建干净库（:312-313）→ `alembic upgrade head`（:314）→
    `alembic check`（:315）→ 数表并断言 `>= 13`（:316-319，SQL 逐字照 :317）。
    step 级 env 也照 :304-309（`ENV=production` 那一组），所以它不依赖调用方的 job 级 env。
    """
    import asyncio

    try:
        import asyncpg
    except ImportError:
        print("缺 asyncpg：CREATE DATABASE 与表数清点都没法表达，门禁判不成就是失败", file=sys.stderr)
        return 1

    parts = urlsplit(_pg_url())
    netloc = parts.netloc
    admin_dsn = urlunsplit(("postgresql", netloc, parts.path or "/test_db", "", ""))
    gate_dsn = urlunsplit(("postgresql", netloc, "/schema_gate", "", ""))
    gate_url = urlunsplit((parts.scheme or "postgresql+asyncpg", netloc, "/schema_gate", "", ""))
    # owner 从 URL 的用户名取（R19）：CI 的 service 容器是 `test_user`，本机那台便携实例是
    # `initdb -U audit_test`。上一轮写死 `OWNER test_user`，控制者按 OPERATIONS 8.2 复测时
    # 撞的是 `role "test_user" does not exist` → 一条由镜像自己造出来的红。
    owner_ident = '"' + _pg_owner(_pg_url()).replace('"', '""') + '"'

    async def _create_clean_db() -> None:
        conn = await asyncpg.connect(admin_dsn)
        try:
            # 先 DROP 再 CREATE（R19，与 Task 1 的 R11 同一条规矩）：N12 这条门禁判的是
            # "**全新库**跑完整迁移链条"，上一轮遇到 DuplicateDatabaseError 时"从宽"继续，
            # 等于拿一个**已经迁移过**的库去验"全新库"—— 判据空过的同族病。
            # `WITH (FORCE)` 要 PostgreSQL 13+（CI 是 postgres:16-alpine，本机便携实例 17.11）。
            await conn.execute("DROP DATABASE IF EXISTS schema_gate WITH (FORCE);")
            await conn.execute(f"CREATE DATABASE schema_gate OWNER {owner_ident};")
            print(f"已建干净库 schema_gate（先 DROP IF EXISTS WITH (FORCE) 再 CREATE，OWNER={owner_ident}）")
        finally:
            await conn.close()

    async def _count_domain_tables() -> int:
        conn = await asyncpg.connect(gate_dsn)
        try:
            value = await conn.fetchval(
                "select count(*) from information_schema.tables "
                "where table_schema='public' and table_name<>'alembic_version'"
            )
        finally:
            await conn.close()
        return int(value)

    try:
        asyncio.run(_create_clean_db())
    except Exception as exc:  # 建库失败 = 门禁失败，如实红，不吞
        print(f"CREATE DATABASE schema_gate 失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    env = _job_env("integration-tests")
    # 逐条照 main-ci.yml:304-309 的 step 级 env（这段 job 级 env 是 ENV=test，门禁要的是生产形状）。
    env.update(
        {
            "DATABASE_URL": gate_url,
            "SECRET_KEY": "ci-schema-gate-secret-key-32-chars-min",
            "ENV": "production",
            "CORS_ORIGINS": "https://audit.example.gov.cn",
            _ADMIN_PASSWORD_ENV: _ADMIN_PASSWORD_PLACEHOLDER,
        }
    )

    def _drop_gate_db_best_effort() -> None:
        """R21：门禁跑完把一次性库删掉。上一轮只做了"建之前先 DROP"（那保住了 N12 的
        "全新库"判据），但跑完把 schema_gate 留在服务器上 —— runner 的容器是短的，
        本机那台便携实例会一直带着它。清理失败不改判据结论，但要响亮地说一声。"""

        async def _drop() -> None:
            conn = await asyncpg.connect(admin_dsn)
            try:
                await conn.execute("DROP DATABASE IF EXISTS schema_gate WITH (FORCE);")
            finally:
                await conn.close()

        try:
            asyncio.run(_drop())
            print("已清理一次性库 schema_gate（R21 收尾）")
        except Exception as exc:
            print(
                f"::warning::schema_gate 清理失败：{type(exc).__name__}: {exc}"
                " —— 判据结论不变，但这份一次性库留在了那台服务器上",
                file=sys.stderr,
            )

    for args in (("upgrade", "head"), ("check",)):
        cmd = [PY, "-X", "utf8", "-m", "alembic", *args]
        print("命令: " + " ".join(cmd) + f"（DATABASE_URL={_mask_url(gate_url)}）")
        proc = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=STEP_TIMEOUT_S)
        print((proc.stdout + proc.stderr)[-1500:])
        if proc.returncode != 0:
            print(f"alembic {' '.join(args)} 失败 (exit {proc.returncode})", file=sys.stderr)
            _drop_gate_db_best_effort()
            return 1

    try:
        n = asyncio.run(_count_domain_tables())
    except Exception as exc:
        print(f"表数清点失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        _drop_gate_db_best_effort()
        return 1
    print(f"tables created by migrations: {n}")
    if n < MIN_DOMAIN_TABLES:
        print(f"::error::迁移未能建出完整表结构（期望 >={MIN_DOMAIN_TABLES}，实际 {n}）", file=sys.stderr)
        _drop_gate_db_best_effort()
        return 1
    _drop_gate_db_best_effort()
    return 0


# ─────────────────────────────── STEPS：唯一事实来源 ───────────────────────────────
# 每条 step 的 name 里带的 (:NN) 是它抄自 .github/workflows/main-ci.yml 的实测行号。
# `tests/test_ci_local_contract.py` 钉住：键集合 == YAML 的 jobs 键集合；部署类 job 全 None。

STEPS: dict[str, list[Step]] = {
    # ==================== code-quality（main-ci.yml:29-96）====================
    "code-quality": [
        Step(
            "Install linting tools (:45-52)",
            None,
            True,
            NO_NEW_DEPS + "（本 job 要的是 main-ci.yml:51-52 的 pip install -e \".[dev]\" 与 safety）",
            provision=True,  # R15：runner 在调用本脚本之前已经装好了，它的 BLOCKED 不参与退出码
        ),
        Step(
            # 范围 app/ tests/ alembic/ scripts/：Task 5 把 scripts/ 纳入 lint 口径（591→0，
            # 其中 21 条 invalid-syntax 是 target-version=py311 造成的假错）。
            # 行号出处（终审 M-1 更正）：步骤名里的 (:54) 是 **82ffccb 的 YAML 原行号**
            # （`- name: Run ruff (linting)` 在原 :54，命令体在原 :54-59）；原先写的 (:98) 指错了，
            # :98 今天确实是调用行、但那是 YAML 现号，与步骤名的口径（Global Constraints 第 71 条：
            # 步骤名记的是**原** YAML 行号）混用了。两处口径分开写：
            #   步骤名 = 原行号 (:54)；下面这条注释 = 今天的调用行 main-ci.yml:97-98，
            #   步骤清单注释 main-ci.yml:91-97（旧口径那行已由 Phase 3 Task 3 修复轮 2 更正成
            #   app/ tests/ alembic/ scripts/，N94 —— 注释只是指针，事实源仍是这里）。
            "Run ruff (linting) (:54)",
            _module_argv("ruff", "check", "app/", "tests/", "alembic/", "scripts/", "--output-format=github"),
            True,
            "ruff 未安装（本机 .venv 里有 0.17.1；没有就是环境不对）",
        ),
        Step(
            # 来自 main-ci.yml:63。
            "Run mypy (type checking) (:63)",
            _module_argv(
                "mypy", "app/", "--ignore-missing-imports", "--warn-unused-configs", "--no-error-summary"
            ),
            True,
            "mypy 未安装",
        ),
        Step(
            # 出处是 82ffccb 的 YAML 原 :80（命令在原 :77-78 那段里，:78 挂着 continue-on-error）。
            # **今天 YAML 里已经没有这条步骤了**（步骤折叠进本脚本，只剩 :91-97 那段注释还提它），
            # 所以这句不再声称"镜像 YAML 的非阻断步骤"——终审 I-1 抓的就是这个：
            # 它是本机额外的一条前瞻，非阻断的理由是"全量重排会一次暴露 6 万行历史差异，
            # 要先建 baseline 再逐步收紧"，与 R17 的 `PASS(无对象)` 同一族（前瞻可以跑，但不许冒充门禁）。
            # 这条暂缓的历史抄自原 YAML :70-77（步骤折叠后那段说明只能活在这里）：
            # 这里原先是 `black --check app/ || true` + `isort --check-only app/ || true` ——
            # 既用了项目并不采用的 black，又被 `|| true` 吞掉，"格式化检查"从未对任何一行生效；
            # 现统一到 ruff，但 baseline 未建，所以 blocking=False + 理由非空（由 _validate_registry 判）。
            "Check code formatting (ruff) (:78)",
            _module_argv("ruff", "format", "--check", "app/", "tests/", "scripts/"),
            False,
            "ruff 未安装",
            non_blocking_reason=(
                "格式化 baseline 未建立（重排会一次暴露 6 万行历史差异）；YAML 今天没有这条步骤，"
                "它是本机前瞻，红也要报但不该凭空变成一道 YAML 里没有的门禁"
            ),
        ),
        Step(
            # 来自 main-ci.yml:88（`python scripts/check_type_debt.py --md | tee type-annotation-debt.md`）。
            # 背景抄自原 YAML :82-86：pyproject 曾对 app.* 设 disallow_untyped_defs=true，而实测
            # 大片 def 缺返回注解 —— 那让 `mypy app/` 必然失败，即"长期红灯 = 没有门禁"。
            # 现在 mypy 已降回可过，债务由这条脚本变成可度量指标（落的 md 就是 artifact 本体）。
            # 阈值棘轮（2026-10-21 起）：615 = 当日实测 `app/ 类型注解债务: 615/3039 (20.2%)`。
            # 语义是「不许变差」：只有 untyped > 615 才 FAIL，补注解只会让它更容易通过；
            # 每偿还一批就下调这个数字（check_type_debt.py:146 本来的设计用法）。
            # 此前这里只传 --md：缺省无阈值时脚本永不返回 1，那是一道不可能变红的检查。
            "Report type-annotation debt (:88)",
            (PY, "-X", "utf8", "scripts/check_type_debt.py", "--md", "--fail-if-above", "615"),
            True,
            "缺少 scripts/check_type_debt.py",
        ),
    ],
    # ==================== engine-suite（M6-A3，main-ci.yml）====================
    # 引擎套件 = 技能层旧脚本的替代实现，不是 slow 臂；N99/N100 之后必须阻断。
    "engine-suite": [
        Step(
            "Run engine suite (tests/engine)",
            (PY, "-B", "-X", "utf8", "-m", "pytest", "tests/engine", "-m", "not slow", "-q"),
            True,
            "pytest 未安装或 tests/engine 不存在",
        ),
    ],
    # ==================== frontend-checks（main-ci.yml:99-124）====================
    "frontend-checks": [
        Step(
            "Install dependencies: npm ci (:118)",
            None,
            True,
            NO_NEW_DEPS + "（含 frontend/package.json；CI 侧由 actions/setup-node@v4 + npm ci 完成）",
            provision=True,
        ),
        Step(
            # 来自 main-ci.yml:121。
            "Run ESLint (:121)",
            _npx_argv("eslint", "src", "--ext", "ts,tsx"),
            True,
            "没有 npx / 没有 frontend/node_modules",
        ),
        Step(
            # 来自 main-ci.yml:124。
            "Run TypeScript type check (:124)",
            _npx_argv("tsc", "--noEmit"),
            True,
            "没有 npx / 没有 frontend/node_modules",
        ),
        Step(
            # **本计划新增**（裁定 R1 点名的唯一一条新 YAML 步骤）：main-ci.yml 今天只有 eslint(:121)
            # 与 tsc(:124)，没有 vitest。Step 4 会把 `npx vitest run` 一并写进 YAML。
            # Task 4 之前它必须如实 FAIL（KNOWN_GAPS 基线：16 failed / 55 passed / 1 skipped），
            # 那就是"门禁今天真的在红"的改前证据，不许预先软化。
            "Run frontend unit tests: npx vitest run (本计划新增，非 YAML 原有)",
            _npx_argv("vitest", "run"),
            True,
            "没有 npx / 没有 frontend/node_modules",
        ),
    ],
    # ==================== unit-tests（main-ci.yml:127-238）====================
    "unit-tests": [
        Step(
            "Install system dependencies: apt-get (:165-174)",
            None,
            True,
            "apt-get 是 CI runner 的系统包装（tesseract-ocr/poppler-utils/libgl1…），本机 Windows 没有对应物；"
            "CI 侧由 main-ci.yml:165-174 完成",
            provision=True,
        ),
        Step(
            "Install Python dependencies (:176-180)",
            None,
            True,
            NO_NEW_DEPS + "（本 job 要的是 pip install -e \".[dev]\" + pytest-json-report）",
            provision=True,
        ),
        Step(
            # 来自 main-ci.yml:208-218。本机 pytest-cov/pytest-timeout/pytest-xdist 都已安装，
            # 这条**能真跑**，但它的数据库是本 job service 容器里的 PostgreSQL（:131-144）。
            # R4：本机没有 5432 的 PG → 整条如实 BLOCKED，**不许**降回 SQLite 再报 PASS。
            # 参数史（原 YAML :197-207 的注释，步骤折叠后活在这里）：
            #   * 移除 `-x`：首个失败即中止 → 永远看不到完整失败面。
            #   * `-n auto` → `-n 0`：本项目是全局单例架构（get_settings 的 lru_cache、模块级
            #     _container、limiter 的全局 storage、brute_force 全局 guard、chromadb_pool），
            #     conftest 的 reset_global_state 没隔离 data/.secret_key、
            #     data/.generated_admin_password、chromadb_pool，xdist 并行必然竞态与 flaky。
            #     待单例改成可注入后可重开 -n auto。
            #   * 未带 --cov-report=xml/html 的旧口径已在修复轮作废：YAML :211-229 仍上传
            #     coverage.xml / htmlcov/ / .coverage，argv 里没有它们就是**无声丢掉两条 artifact**
            #     （两处都 not-blocking，红不了，所以丢得看不见）。R19 选的修法是**补回 argv**，
            #     不是把 YAML 那两个上传步骤标注成失效 —— 因为上传步骤在 YAML 侧本来就不是 ci_local
            #     能镜像的东西，动它等于动环境准备类步骤。
            "Run unit tests: pytest --cov (:208-218)",
            _module_argv(
                "pytest", "tests/", "-v", "--cov=app", "--cov-report=term-missing", "--cov-branch",
                "--cov-report=xml", "--cov-report=html", "--tb=short", "--timeout=120", "-n", "0",
            ),
            True,
            "pytest 未装（本机已装 pytest 8.4.2 + pytest-cov 4.1.0）",
        ),
        Step(
            "Upload coverage to Codecov (:220-227)",
            None,
            True,
            "codecov 上传需要 CI 服务与出网（且 YAML :227 本就 continue-on-error）；本机不镜像外发上传。"
            "它要的 coverage.xml/htmlcov/ 现在由上一条 pytest argv 真的产出（R19 补回），"
            "不再是「上传步骤还在、产物早已不生成」的哑步骤",
            provision=True,
        ),
    ],
    # ==================== integration-tests（main-ci.yml:241-356）====================
    "integration-tests": [
        Step(
            "Install system dependencies: apt-get (:272-277)",
            None,
            True,
            "apt-get 是 CI runner 的系统包装，本机 Windows 没有对应物；CI 侧由 main-ci.yml:272-277 完成",
            provision=True,
        ),
        Step(
            "Install dependencies (:279-282)",
            None,
            True,
            NO_NEW_DEPS + "（本 job 要的是 pip install -e \".[dev]\"）",
            provision=True,
        ),
        Step(
            # 来自 main-ci.yml:303-319（bash + psql 的多命令块）。判据本体在上面的
            # `schema_gate()`：建干净库 → alembic upgrade head → alembic check → 表数 >= 13(:319)。
            # 为什么这条门禁存在（原 YAML :296-302 的注释）：它缺位正是 N12 长期无人发现的原因
            # —— baseline 迁移是空的 + 生产禁用 create_all，于是 `alembic upgrade head` 对全新库
            # 返回成功却建不出任何表；这里用干净库跑完整链条并断言表数，顺带首次在 PostgreSQL
            # 方言上验证 baseline 的 DDL（本机只有 SQLite，渲染结果无法在开发机确认）。
            "Alembic schema gate (fresh PostgreSQL) (:303-319)",
            _self_call_argv("schema_gate"),
            True,
            "",
        ),
        Step(
            # 来自 main-ci.yml:333。为什么按 marker 选而不是跑目录（原 YAML :321-330 的注释）：
            # 原先写 `pytest tests/integration/` 而那个目录不存在 → exit 4 "no tests collected"，
            # 本 job 又是 deploy-production 的 needs 之一，等于生产部署链条永久断开。
            "Run in-process integration tests (:331-333)",
            _module_argv(
                "pytest", "tests/", "-m", "integration and not slow", "-v", "--tb=short", "-n", "0",
                "--timeout=180",
            ),
            True,
            "pytest 未装",
        ),
        Step(
            # 来自 main-ci.yml:335-344：bash 后台起 uvicorn + curl 轮询就绪。本机镜像**不自动**
            # 拉起长驻服务（Global Constraints 也不许在这里起 PG），所以 argv=None + BLOCKED，
            # 手工起法写在下面的 requires 里；-m slow 那条 step 会自己去探 127.0.0.1:8000。
            "Start server for live e2e (:335-344)",
            None,
            True,
            "需要 bash（`&` 后台 + `seq`/`curl` 轮询，main-ci.yml:337-344）。CI 侧这一条仍由 YAML 的"
            "「Start server for live e2e」准备步骤负责（它属于环境准备，不是检查，所以没折叠进来）；"
            "本机手工复现："
            "`python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1`，"
            "等 /api/_health_ping 就绪后本 job 的 -m slow 那条前置探针即通过",
            provision=True,
        ),
        Step(
            # 来自 main-ci.yml:346-348。
            "Run live-server e2e tests (:346-348)",
            _module_argv("pytest", "tests/", "-m", "slow", "-v", "--tb=short", "-n", "0", "--timeout=180"),
            True,
            "pytest 未装",
        ),
        Step(
            # **本计划新增**（不是 YAML 原有）：Task 1 的 `scripts/prove_migration_paths.py` 在这里
            # 落地 —— Interfaces 里"Consumes Task 1"的落点。Step 4 会把它同时写进 YAML。
            # 判据是 Task 1 修复轮之后的**四组**迁移路径（S 全新 SQLite / X 本仓开发库形状的副本 /
            # T 运维目标库 / P PostgreSQL）+ 表数 >= 13（同一 :319 口径）；上一轮这里写的"三条路径"
            # 在 `27119bf` 之后已经过期。
            # 环境契约由 `_job_env("integration-tests")` 导出（R16：PROVE_MIG_PG_URL /
            # PROVE_MIG_SCRATCH_DIR / PROVE_MIG_PYTHON），本机不解锁破坏性动作 → T/P 两组如实
            # BLOCKED、子脚本 exit 3 → 本条按 `_verify_three_state` 映射成 BLOCKED（不是 FAIL，
            # 也不是绿灯）。runner 上 service 容器是一次性的，才加 `--allow-destructive` +
            # `PROVE_MIG_TARGET_URL`（`_prove_migration_args()`）。
            "Prove migration paths (本计划新增，消费 Task 1 脚本)",
            _prove_migration_args(),
            True,
            "缺少 scripts/prove_migration_paths.py",
        ),
    ],
    # ==================== security-scan（main-ci.yml:359-413）====================
    "security-scan": [
        Step(
            "Install security tools (:372-375)",
            None,
            True,
            NO_NEW_DEPS + "（本 job 要的是 bandit==1.9.4 / pip-audit==2.10.1 / safety；本机 bandit、"
            "pip-audit 已在 .venv，safety 不在）",
            provision=True,
        ),
        Step(
            # 来自 main-ci.yml:385。**控制器已实测**：本机跑得到，结论是
            # `Found 149 known vulnerabilities in 8 packages` / exit 1 —— 镜像出来就是真 FAIL，
            # 不许为了"本地能过"标成 BLOCKED 或删掉（修它要动版本 pin，属 Phase 4，KNOWN_GAPS N79）。
            # 历史（原 YAML :378-383 的注释）：这里曾是 `pip-audit || true` —— 检出已知漏洞也不会
            # 让流水线变红，只把报告当 artifact 上传（无人阅读），与 README 的"安全合规"声明矛盾；
            # P0 修复改为阻断。已知遗留：requirements.txt 用版本区间而非精确锁定，判定因此偏保守。
            "Run dependency vulnerability check: pip-audit (:385)",
            _module_argv("pip_audit"),
            True,
            "pip-audit 未安装",
        ),
        Step(
            # 来自 main-ci.yml:392。本机没装 safety → BLOCKED。**不许**悄悄换成 pip-audit
            # 冒充这第二条判据（两者结论高度重叠但门禁是两条，R3 已核实 safety 不在 .venv）。
            # 历史（原 YAML :388-390）：曾经也是 `|| true`；另有一个坑是 `|| echo; exit 1`
            # —— 分号会切分命令列表，exit 1 无条件执行，等于无论检查结果都判失败。
            "Run safety check (:392)",
            _module_argv("safety", "check", "--json", "--output=safety-report.json"),
            True,
            "safety 未安装（Global Constraints 禁止新增依赖）；CI 侧由 main-ci.yml:375 安装。"
            "本条不得用 pip-audit 顶替，否则两条判据会塌成一条",
        ),
        Step(
            # 来自 main-ci.yml:402。`-o bandit-report.json` 是 YAML :405-413 的 artifact 路径，保持同名。
            # 历史（原 YAML :396-399）：曾是 `bandit … || true`，P0 修复改为阻断；`-ll` 只看 medium+，
            # app/ 下 12 处 `# nosec B608`（经 information_schema/sqlite_master 校验过的表名插值）应被放行。
            # Phase 3 Task 2 本机实测：它**也是真红**（exit 1）—— `app/services/bid_algo/fingerprint.py`
            # :52 与 :86 两处 HIGH B324（MD5 用于安全场景，建议 usedforsecurity=False），KNOWN_GAPS N81。
            # 原注释里"这些注解会被识别并放行"只对 B608 成立，对 B324 从来没验过。
            "Run bandit security scan (:402)",
            _module_argv("bandit", "-r", "app/", "-ll", "-f", "json", "-o", "bandit-report.json"),
            True,
            "bandit 未安装",
        ),
    ],
    # ==================== repo-hygiene（main-ci.yml:594-608）====================
    "repo-hygiene": [
        Step(
            # 来自 main-ci.yml:602-608：`git diff --staged --name-only` + :605 那份正则。
            # 注意 YAML :604 写作 `… 2>/dev/null || true` —— git 挂了它照样"Hygiene OK"，
            # 本机镜像不继承这个吞错：`_verify_hygiene` 里 git 非 0 直接判 FAIL。
            # R17：`--staged` 在 checkout 之后**结构上必定是空索引**，所以那条判据常常没有对象；
            # 空索引打 `PASS(无对象)`（不是 PASS），runner 侧用 `--base "$GITHUB_SHA^..$GITHUB_SHA"`
            # 让它真判一次（KNOWN_GAPS N85）。
            "Block runtime artifacts (:602-608)",
            _git_argv("diff", "--staged", "--name-only"),
            True,
            "没有 git 可用",
        ),
    ],
    # ==================== docker-build（main-ci.yml:416-471）====================
    "docker-build": [
        Step(
            "Buildx + registry login + build & push image (:430-463)",
            None,
            True,
            "本机无 docker（docker/setup-buildx-action、docker/login-action、docker/build-push-action "
            "都是 runner 侧动作，且需要 ghcr 凭据与 linux/arm64 跨架构构建）",
        ),
        Step(
            "Upload Docker build info (:465-471)",
            None,
            True,
            "artifact 上传是 runner 侧 actions/upload-artifact，且它依赖上一步产出的 "
            "docker-build-info.txt；本机无 docker 也就没有该文件",
        ),
    ],
    # ==================== deploy-staging（main-ci.yml:474-508）====================
    "deploy-staging": [
        Step(
            "Checkout infrastructure code + configure AWS credentials (:485-496)",
            None,
            True,
            "无 AWS 凭据与 infrastructure 仓（main-ci.yml:488 引用 `audit-system/infrastructure`，"
            "该仓不存在于本机可见范围；AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY 是 secrets）",
        ),
        Step(
            "Deploy to staging (:498-502)",
            None,
            True,
            "同上；且 YAML 这一步本体只有 `echo \"Deploying to staging environment…\"` 与注释掉的 "
            "kubectl —— 真实部署命令从未写进 CI",
        ),
        Step(
            "Run smoke tests against staging (:504-508)",
            None,
            True,
            "需要向公网 `https://staging.audit-system.example.com/health` 发请求，而那域名是占位符；"
            "本脚本一律不对外发请求",
        ),
    ],
    # ==================== deploy-production（main-ci.yml:511-564）====================
    "deploy-production": [
        Step(
            "Checkout infrastructure code + configure AWS credentials (:522-533)",
            None,
            True,
            "无 AWS 凭据与 infrastructure 仓（main-ci.yml:525 引用 `audit-system/infrastructure`，"
            "该仓不存在于本机可见范围；AWS secrets 只在 runner 上有）",
        ),
        Step(
            "Deploy to production + production smoke tests (:535-543)",
            None,
            True,
            "同上；且 YAML 这两步本体只有 echo 与注释 —— 没有任何真实部署/冒烟命令可镜像"
            "（部署链条还依赖 docker-build 与 integration-tests 两个 needs）",
        ),
        Step(
            "Notify deployment via Slack (:545-564)",
            None,
            True,
            "需要 SLACK_WEBHOOK_URL secret 与公网访问（slackapi/slack-github-action，:564 本就 "
            "continue-on-error）；本脚本一律不对外发请求",
        ),
    ],
    # ==================== generate-changelog（main-ci.yml:567-592）====================
    "generate-changelog": [
        Step(
            # 来自 main-ci.yml:581-586。它就是 `git log --oneline <tag>..HEAD`，本机跑得动，
            # 但它要的 `${{ github.event.release.tag_name }}` 只有 release 事件才有 —— 本机没有
            # release 上下文，**不许自己编一个 tag 去跑**（编出来的 changelog 是假证据）。
            "Generate changelog (:581-586)",
            None,
            True,
            "需要 release tag 与事件上下文（main-ci.yml:585 的 ${{ github.event.release.tag_name }} 与 "
            ":571 的 if: github.event_name == 'release'）；本机无 release 事件，不许凭空造一个 tag",
        ),
        Step(
            "Upload changelog (:588-592)",
            None,
            True,
            "artifact 上传是 runner 侧 actions/upload-artifact，且它依赖上一步的 changelog.txt；"
            "顺带一句：YAML 里从来没有生成 changelog.txt 的动作，只写了 $GITHUB_OUTPUT",
        ),
    ],
}

# ── 登记表（键必须与上面 STEPS 里的 name 逐字一致）──
_FORMAT_STEP = "Check code formatting (ruff) (:78)"
_DEBT_STEP = "Report type-annotation debt (:88)"
_UNIT_PYTEST = "Run unit tests: pytest --cov (:208-218)"
_GATE_STEP = "Alembic schema gate (fresh PostgreSQL) (:303-319)"
_INT_PYTEST = "Run in-process integration tests (:331-333)"
_LIVE_PYTEST = "Run live-server e2e tests (:346-348)"
_PROVE_STEP = "Prove migration paths (本计划新增，消费 Task 1 脚本)"
_HYGIENE_STEP = "Block runtime artifacts (:602-608)"
_HYGIENE_KEY = ("repo-hygiene", _HYGIENE_STEP)
_FRONTEND_STEPS = ("Run ESLint (:121)", "Run TypeScript type check (:124)",
                   "Run frontend unit tests: npx vitest run (本计划新增，非 YAML 原有)")

_NOTES[("code-quality", _FORMAT_STEP)] = (
    "blocking=False：出处是 82ffccb 的 YAML **原** :78（那时挂着 continue-on-error: true），"
    "命令在原 :80。原话 —— "
    "“ruff format 基线未建立(暂不阻断;实测 app/ 有 254/262 个文件需重排)”。"
    "**今天的 YAML 已经没有这条步骤了**（终审 I-1 实测：现存 continue-on-error 只有 codecov 上传与 "
    "Slack 通知两处，都登记成 provision），所以这一条是本机额外的前瞻，理由写在 Step 的 "
    "non_blocking_reason 里并由 EXPECTED_NON_BLOCKING 焊住。"
    "那组数字也已过期：2026-10-21 本机实测 `ruff format --check app/ tests/ scripts/` "
    "= 404 files would be reformatted, 13 files already formatted（exit 1）；会动，别当常量。"
    "它什么时候收紧成阻断门禁不在 Phase 3 的计划里，先按现状如实挂着。"
)
_ARTIFACTS[("code-quality", _DEBT_STEP)] = "type-annotation-debt.md"


def _missing_file(path: Path) -> Callable[..., str | None]:
    """前置探针工厂：脚本不在就 BLOCKED（缺失是被检查的），而不是让子进程报 2 号错再判成红。"""

    def _probe() -> str | None:
        return None if path.exists() else f"找不到 {path}"

    return _probe


_PRECONDITIONS[("code-quality", _DEBT_STEP)] = (_missing_file(SCRIPTS_DIR / "check_type_debt.py"),)

for _step_name in _FRONTEND_STEPS:
    _CWD[("frontend-checks", _step_name)] = FRONTEND
    _PRECONDITIONS[("frontend-checks", _step_name)] = (_frontend_deps_reason,)

_PRECONDITIONS[("unit-tests", _UNIT_PYTEST)] = (_pg_service_reason,)
_PRECONDITIONS[("integration-tests", _GATE_STEP)] = (_pg_service_reason,)
_PRECONDITIONS[("integration-tests", _INT_PYTEST)] = (_pg_service_reason,)
_PRECONDITIONS[("integration-tests", _LIVE_PYTEST)] = (_pg_service_reason, _live_server_reason)

_VERIFIERS[("repo-hygiene", _HYGIENE_STEP)] = _verify_hygiene
_PRECONDITIONS[("repo-hygiene", _HYGIENE_STEP)] = (_git_reason,)
_VERIFIERS[("integration-tests", _PROVE_STEP)] = _verify_three_state
_PRECONDITIONS[("integration-tests", _PROVE_STEP)] = (_missing_file(PROVE_MIGRATION_PATHS),)


# 今天**唯一**被允许的非阻断检查步骤（终审 I-1 钉住的集合）。
# `ruff format --check` 的来历见它自己那条 Step 的注释：82ffccb 的 YAML 原 :78 确实写着
# `continue-on-error: true`，而步骤折叠之后 YAML 里已经没有这条步骤了 —— 所以它现在**不是**
# "镜像 YAML 的非阻断步骤"，而是本机额外的一条前瞻（全量重排会一次暴露 6 万行历史差异）。
# 把集合写死在这里，是为了让"再加一条 blocking=False"必须同时改这里并给出理由，不能静默加面。
EXPECTED_NON_BLOCKING: frozenset[tuple[str, str]] = frozenset(
    {("code-quality", "Check code formatting (ruff) (:78)")}
)


def _validate_registry() -> None:
    """登记表的自证（R21）：`provision ⇒ argv is None`。

    为什么这条不是洁癖：R15 让 provision 的 BLOCKED 不参与退出码，于是"把一条真检查标成
    provision"就成了**新的空过面** —— 该步骤在缺环境的机器上 BLOCKED、却不拉红退出码，
    而 `_conclusion` 还会打印"检查类步骤全部 PASS"，一句假话，14 条契约测试全绿。
    测试那边用的是 `kind`，而 `kind` 由同一个 `provision` 派生，所以它只数标签、不审标签。
    这条不变量把门焊在数据上：真检查（有 argv）不可能被登记成环境准备类。
    """
    bad = [
        f"{job}/{step.name}"
        for job, steps in STEPS.items()
        for step in steps
        if step.provision and step.argv is not None
    ]
    if bad:
        raise RuntimeError(
            "登记表违反 R21 不变量 provision ⇒ argv is None（环境准备类在本机不可执行，"
            f"因此不该有命令）：{bad}。把它们标成 provision 等于让未验证冒充通过。"
        )
    # 终审 I-1：非阻断那一侧同罪同罚。
    non_blocking = {
        (job, step.name) for job, steps in STEPS.items() for step in steps if not step.blocking
    }
    no_reason = [
        f"{job}/{step.name}"
        for job, steps in STEPS.items()
        for step in steps
        if not step.blocking and not step.non_blocking_reason.strip()
    ]
    orphan_reason = [
        f"{job}/{step.name}"
        for job, steps in STEPS.items()
        for step in steps
        if step.blocking and step.non_blocking_reason.strip()
    ]
    if no_reason:
        raise RuntimeError(
            f"blocking=False 却不写理由，等于无痕地把 FAIL 从退出码里摘掉：{no_reason}。"
            "要么阻断，要么在 Step 里写清它为什么不阻断（并加进 EXPECTED_NON_BLOCKING）。"
        )
    if orphan_reason:
        raise RuntimeError(
            f"阻断步骤却带着『非阻断理由』，说明登记表与文案已经分叉：{orphan_reason}"
        )
    if non_blocking != EXPECTED_NON_BLOCKING:
        raise RuntimeError(
            "非阻断步骤的集合被改动了。新增："
            f"{sorted(non_blocking - EXPECTED_NON_BLOCKING)}；消失：{sorted(EXPECTED_NON_BLOCKING - non_blocking)}。"
            "YAML 今天只有 codecov 上传与 Slack 通知两条 continue-on-error（都登记成 provision，"
            "不在这份集合里）；要新增一条非阻断检查，必须同时改 EXPECTED_NON_BLOCKING 并给理由 —— "
            "tests/test_ci_local_contract.py 会拿 YAML 的 continue-on-error 出现处来对这张表。"
        )


_validate_registry()


# ─────────────────────────────── 执行 ───────────────────────────────
def _argv_text(argv: tuple[str, ...] | None) -> str:
    if argv is None:
        return "<本机不可镜像：无命令>"
    return " ".join(str(part) for part in argv)


def _effective_argv(job: str, step: Step, base: str | None) -> tuple[str, ...] | None:
    """真正要跑的那条 argv（`--base` 只改 repo-hygiene 那条）。

    打印与执行共用它，否则会出现"命令行显示 --staged、实际跑的是区间 diff"这种
    输出与动作不一致的形状 —— 那正是本任务要消灭的东西。
    """
    if base and (job, step.name) == _HYGIENE_KEY and step.argv is not None:
        return (step.argv[0], "diff", "--name-only", base)
    return step.argv


def _execute(job: str, step: Step, base: str | None = None) -> tuple[Verdict, float]:
    key = (job, step.name)
    if step.argv is None:
        return ((BLOCKED, step.requires or "<requires 未填：本机不可镜像的东西必须写明缺什么>"), 0.0)
    for precondition in _PRECONDITIONS.get(key, ()):
        reason = precondition()
        if reason:
            # 前置不满足才是 BLOCKED 的成因；step.requires 讲的是"argv 建不出来缺什么"，
            # argv 已经建出来时不要把两句拼在一起（否则 unit-tests 会显得像"pytest 没装"）。
            return ((BLOCKED, f"前置不满足：{reason}"), 0.0)

    argv = _effective_argv(job, step, base)
    verifier = _VERIFIERS.get(key)
    if base and key == _HYGIENE_KEY:
        # R17：`--base <rev-spec>` 让 hygiene 判据有对象可判（runner 上 `$GITHUB_SHA^..$GITHUB_SHA`）。
        verifier = partial(_verify_hygiene, object_desc=f"提交区间 {base} ")

    started = time.monotonic()
    timeout_s = _step_timeout_s(job)
    try:
        proc = subprocess.run(
            [str(part) for part in argv],
            cwd=str(_CWD.get(key, REPO_ROOT)),
            env=_job_env(job),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired:
        return ((FAIL, f"超过 {timeout_s}s 仍未结束（本 job 的 timeout-minutes 见 JOB_TIMEOUT_S）—— "
                       f"判据没跑完就是 FAIL，不静默跳过"), time.monotonic() - started)
    except OSError as exc:
        return ((FAIL, f"命令无法启动：{type(exc).__name__}: {exc}"), time.monotonic() - started)
    elapsed = time.monotonic() - started

    artifact = _ARTIFACTS.get(key)
    if artifact:
        (REPO_ROOT / artifact).write_text(proc.stdout, encoding="utf-8")

    if verifier:
        verdict, detail = verifier(proc)
    elif proc.returncode == 0:
        verdict, detail = PASS, f"exit 0；输出末段：{(proc.stdout + proc.stderr)[-300:].strip()!r}"
    else:
        verdict, detail = FAIL, f"exit {proc.returncode}；输出末段：{(proc.stdout + proc.stderr)[-800:]}"
    return ((verdict, detail), elapsed)


def _run_job_detailed(
    name: str, *, verbose: bool = True, base: str | None = None
) -> list[tuple[Step, str, str, float]]:
    """跑一个 job 的全部 step，返回 (Step, 判定, detail, 秒数)。`verbose=False` 时不打印。"""
    steps = STEPS[name]
    # R18：这条守卫不是洁癖 —— `STEPS = {"code-quality": []}` 这种登记表会让下面那句
    # `max(len(step.name) for step in steps)` 直接 ValueError 崩掉，而契约测试两条判据
    # （jobs 集合相等 + 部署类 argv=None）全都会绿。空 job 现在当场 FAIL 式报错，不静默。
    if not steps:
        raise ValueError(f"STEPS[{name!r}] 是空的：这个 job 一条判据都没有，接线等于没接")
    if verbose:
        print(f"\n=== ci_local --job {name}（{len(steps)} 条 step，"
              f"其中检查类 {sum(1 for s in steps if not s.provision)} 条、"
              f"环境准备类 {sum(1 for s in steps if s.provision)} 条）===")
        print(f"解释器: {PY}")
        print(f"工作区: {REPO_ROOT}")
        print(f"单步超时: {_step_timeout_s(name)}s（YAML 的 timeout-minutes×60 − {_TIMEOUT_MARGIN_S}s，"
              "必须小于 runner 的 job 超时，否则这条超时形同装饰 —— R20）")
        injected = _job_env(name)
        if injected.get("DATABASE_URL"):
            print(f"注入 env（R4，与 YAML job 级 env: 同源）: DATABASE_URL={_mask_url(injected['DATABASE_URL'])}")
        if name == "integration-tests":
            # R16：那条 step 调的是 Task 1 的脚本，它只认 PROVE_MIG_* 这一组变量。
            print("注入 env（R16，Task 1 脚本的环境契约）: "
                  f"PROVE_MIG_PG_URL={_mask_url(injected.get('PROVE_MIG_PG_URL', ''))} "
                  f"PROVE_MIG_SCRATCH_DIR={injected.get(PROVE_SCRATCH_DIR_ENV, '')} "
                  f"PROVE_MIG_TARGET_URL={_mask_url(injected.get(PROVE_TARGET_URL_ENV, '')) or '（未给：本机不解锁破坏性动作，T 组如实 BLOCKED）'}")
        print(f"safe.directory: 已给每个子进程注入 GIT_CONFIG_COUNT=1（值是仓根 {REPO_ROOT}，不是通配符；"
              "成因是这个库的属主是另一台机器的 SID、本机不可解析 —— 不注入时实测 git 认不下这个仓库 "
              "→ rc=129 / dubious ownership，见 docs/OPERATIONS.md 9.4 与 10.2）")
        if base:
            print(f"repo-hygiene 判据对象: git diff --name-only {base}（--base，R17）")

    rows: list[tuple[Step, str, str, float]] = []
    width = max(len(step.name) for step in steps)
    for step in steps:
        (verdict, detail), seconds = _execute(name, step, base=base)
        rows.append((step, verdict, detail, seconds))
        if not verbose:
            continue
        suffix = "（provision：不参与退出码）" if step.provision and verdict == BLOCKED else ""
        label = f"{verdict}(非阻断)" if verdict == FAIL and not step.blocking else verdict
        print(f"\n[{label:11s}] {step.name:<{width}}  {seconds:6.1f}s{suffix}")
        for line in _argv_text(_effective_argv(name, step, base)).splitlines() or [""]:
            print(f"           命令: {line}")
        for line in detail.splitlines():
            print(f"           {line}")
        note = _NOTES.get((name, step.name))
        if note:
            print(f"           口径: {note}")
    return rows


def run_job(name: str, base: str | None = None) -> list[tuple[Step, str]]:
    """Interfaces 里那条：返回本 job 每条 step 的 `PASS/FAIL/BLOCKED`（顺带把过程打印出来）。

    修复轮 R17 之后还可能出现第四个值 `PASS(无对象)`：判据跑了但没有对象可判，
    它在退出码里与 PASS 同权，在结论行里单独点名。
    """
    return [(step, verdict) for step, verdict, _detail, _seconds in _run_job_detailed(name, base=base)]


def _exit_code(results: list[tuple[Step, str]]) -> int:
    """退出码由**阻断性 FAIL** 与**检查类** BLOCKED 决定。

    两条例外各有出处：
      * 非阻断 FAIL（`blocking=False`）镜像 YAML 的 `continue-on-error`，不进退出码；
      * `provision=True` 的环境准备类 BLOCKED 不进退出码（裁定 R15）—— 那些动作在 runner 上
        先于本脚本发生、在本机受"不新增依赖"的硬约束根本跑不了，把它们算成"缺东西没验成"
        会让 `code-quality` 这类 job 在 CI 上恒为 3、永远拿不到 0。
    """
    if any(step.blocking and verdict == FAIL for step, verdict in results):
        return EXIT_FAIL
    if any(not step.provision and verdict == BLOCKED for step, verdict in results):
        return EXIT_BLOCKED
    return EXIT_ALL_PASS


def _check_blocked(results: list[tuple[Step, str]]) -> int:
    return sum(1 for step, verdict in results if not step.provision and verdict == BLOCKED)


def _provision_blocked(results: list[tuple[Step, str]]) -> int:
    return sum(1 for step, verdict in results if step.provision and verdict == BLOCKED)


def _conclusion(name: str, results: list[tuple[Step, str]]) -> str:
    n_pass = sum(1 for _, v in results if v == PASS)
    n_noobj = sum(1 for _, v in results if v == NO_OBJECT)
    n_fail = sum(1 for _, v in results if v == FAIL)
    n_blocked = sum(1 for _, v in results if v == BLOCKED)
    soft = sum(1 for s, v in results if v == FAIL and not s.blocking)
    hard = n_fail - soft
    check_blocked = _check_blocked(results)
    prov_blocked = _provision_blocked(results)
    code = _exit_code(results)
    print(
        # 小计把 provision 的 BLOCKED 照样数出来（R15：退出码不认它，但步骤数必须仍可核对）
        f"\n小计: PASS={n_pass} {'PASS(无对象)=' + str(n_noobj) + ' ' if n_noobj else ''}"
        f"FAIL={n_fail} BLOCKED={n_blocked}"
        + (f"（其中环境准备类 provision BLOCKED={prov_blocked}，按 R15 不参与退出码；"
           f"检查类 BLOCKED={check_blocked}）" if prov_blocked else "")
        + (f"（其中非阻断 FAIL={soft}，按 continue-on-error 口径不计退出码）" if soft else "")
        + f" ｜ job={name}"
    )
    if hard:
        return f"结论: 有 {hard} 条阻断性 FAIL —— 这就是 CI 今天会红的地方（逐条见上）。退出码 {EXIT_FAIL}。"
    if check_blocked:
        return (
            f"结论: 没有 FAIL，但有 {check_blocked} 条**检查类** BLOCKED —— 缺的东西已逐条写明，"
            f"这不是绿灯。退出码 {EXIT_BLOCKED}。"
        )
    if n_noobj:
        return (
            f"结论: 检查类步骤没有 FAIL、也没有 BLOCKED，但其中 {n_noobj} 条是 {NO_OBJECT}"
            f"（判据没有对象可判）—— 退出码 {code} 在这一条 job 上**不等于**验证通过，"
            f"要它真判请给 --base（R17 / KNOWN_GAPS N85）。退出码 {code}。"
        )
    if soft:
        return (
            f"结论: 阻断项全部 PASS，另有 {soft} 条非阻断 FAIL（每条的理由登记在 Step 里，"
            "由 _validate_registry 与 EXPECTED_NON_BLOCKING 焊住；今天 YAML 已无对应步骤，见口径行）。"
            + (f"{prov_blocked} 条环境准备类镜像 BLOCKED，不参与退出码。" if prov_blocked else "")
            + f"退出码 {EXIT_ALL_PASS}。"
        )
    return (
        "结论: 检查类步骤全部 PASS"
        + (f"（另有 {prov_blocked} 条环境准备类镜像 BLOCKED，不参与退出码，见 R15）" if prov_blocked else "")
        + f"。退出码 {EXIT_ALL_PASS}。"
    )


def _json_payload() -> dict[str, object]:
    # R20：可执行性是 import 期按**本机**解析的（_module_argv/_npx_argv/_git_argv 用
    # find_spec / shutil.which）。同一个提交在装了 safety 的 runner 上与在本机上登记出的
    # "可执行步骤数"不同。这件事必须写进机器可读输出，否则步骤数会被当成跨机器、跨提交的常量。
    never_mirrorable_jobs = sorted(NEVER_MIRRORABLE_JOBS)
    unresolved = [
        f"{job}/{step.name}"
        for job, steps in sorted(STEPS.items())
        for step in steps
        if step.argv is None and not step.provision and job not in NEVER_MIRRORABLE_JOBS
    ]
    return {
        "jobs": sorted(STEPS),
        "steps": {
            job: [
                {
                    "name": step.name,
                    "argv": list(step.argv) if step.argv is not None else None,
                    "blocking": step.blocking,
                    "requires": step.requires,
                    # R15：provision=True 的 BLOCKED 不参与退出码（照旧打印、照旧进小计）。
                    "provision": step.provision,
                    "kind": "provision" if step.provision else "check",
                }
                for step in steps
            ]
            for job, steps in sorted(STEPS.items())
        },
        "totals": {
            "jobs": len(STEPS),
            "steps": sum(len(v) for v in STEPS.values()),
            "check_steps": sum(1 for v in STEPS.values() for s in v if not s.provision),
            "provision_steps": sum(1 for v in STEPS.values() for s in v if s.provision),
        },
        "machine_dependent": {
            "resolved_at": "import 期（find_spec / shutil.which），不是提交内容的一部分",
            "interpreter": PY,
            "never_mirrorable_jobs": never_mirrorable_jobs,
            "check_steps_without_argv_on_this_machine": unresolved,
            "note": (
                "argv=null 有三类：① 上面这些 job 的部署/镜像类（永远 null，本地绝不执行）；"
                "② provision=True 的环境准备类镜像；③ 本机没装那个工具的**检查类**步骤"
                "（list 里列出的就是第③类，它们的条数随机器变）。所以 steps 总数与可执行条数"
                "都不是跨机器的可比常量 —— 要跨机器比较请比 check 步骤的判定，不是步骤数。"
            ),
        },
    }


def _human_list() -> None:
    payload = _json_payload()
    for job in sorted(STEPS):
        steps = STEPS[job]
        n_check = sum(1 for s in steps if not s.provision)
        n_prov = len(steps) - n_check
        print(f"{job}  ({len(steps)} steps = 检查类 {n_check} + 环境准备类 {n_prov})")
        for step in steps:
            mark = "本机不可镜像" if step.argv is None else "可执行"
            kind = " [provision：BLOCKED 不参与退出码]" if step.provision else ""
            blocking = "" if step.blocking else " [非阻断]"
            print(f"  - [{mark}{blocking}{kind}] {step.name}")
            if step.argv is None:
                print(f"      缺什么: {step.requires}")
    totals = payload["totals"]
    machine = payload["machine_dependent"]
    print(
        f"\n共 {totals['jobs']} 个 job / {totals['steps']} 条 step"
        f"（检查类 {totals['check_steps']}、环境准备类 {totals['provision_steps']}）；"
        "键集合必须等于 main-ci.yml 的 jobs 键集合（tests/test_ci_local_contract.py 钉住）。"
    )
    print(
        f"machine_dependent: argv 在 import 期按本机解析（解释器 {machine['interpreter']}）；"
        f"本机没有工具的检查类步骤 {len(machine['check_steps_without_argv_on_this_machine'])} 条："
        + (", ".join(machine["check_steps_without_argv_on_this_machine"]) or "无")
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="本地复刻 main-ci.yml 的 10 个 job（Phase 3 Task 2）",
    )
    parser.add_argument("--job", choices=sorted(STEPS), metavar="NAME", help="只跑指定 job（YAML 里的 job 名）")
    parser.add_argument("--list", action="store_true", help="列出 job 与 step（不执行任何命令）")
    parser.add_argument("--json", action="store_true", help="配合 --list 输出 JSON；配合 --job 输出结果 JSON")
    # R17：给 repo-hygiene 一个判据对象。CI 侧 YAML 传 `--base "$GITHUB_SHA^..$GITHUB_SHA"`；
    # 不给就是 `git diff --staged`，而 checkout 之后索引结构上为空 → 判据打 PASS(无对象)。
    parser.add_argument(
        "--base",
        metavar="REV_SPEC",
        default="",
        help="repo-hygiene 的判据对象（git diff --name-only <rev-spec>，例如 $GITHUB_SHA^..$GITHUB_SHA）",
    )
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    base = args.base.strip() or None
    if base and args.job != "repo-hygiene":
        # 只有 hygiene 那条判据消费 rev-spec。把它悄悄接受下来 = 让别的 job 以为自己判过了。
        print("--base 只对 --job repo-hygiene 有意义（其它 job 的判据对象不是 git diff）", file=sys.stderr)
        return EXIT_USAGE

    if args.list:
        if args.json:
            print(json.dumps(_json_payload(), ensure_ascii=False, indent=2))
            return EXIT_ALL_PASS
        _human_list()
        return EXIT_ALL_PASS

    if args.job:
        if args.json:
            # 只出 JSON，便于机器读；判定与人类输出走同一条 `_run_job_detailed`，不会两套口径。
            rows = _run_job_detailed(args.job, verbose=False, base=base)
            pairs = [(step, verdict) for step, verdict, _, _ in rows]
            payload = {
                "job": args.job,
                "exit_code": _exit_code(pairs),
                # 与 _conclusion 同口径：check 类的 BLOCKED 才决定 3，provision 的只登记不判色。
                "check_blocked": _check_blocked(pairs),
                "provision_blocked": _provision_blocked(pairs),
                "steps": [
                    {
                        "name": step.name,
                        "verdict": verdict,
                        "blocking": step.blocking,
                        "provision": step.provision,
                        "seconds": round(seconds, 2),
                        "detail": detail,
                    }
                    for step, verdict, detail, seconds in rows
                ],
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return payload["exit_code"]
        results = run_job(args.job, base=base)
        print(_conclusion(args.job, results))
        return _exit_code(results)

    parser.error("必须给 --job <name> 或 --list")  # 不可达：argparse 会先 SystemExit(2)
    return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
