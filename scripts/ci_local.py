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

退出码（与 `scripts/prove_pg_readiness.py` / `scripts/prove_migration_paths.py` 同口径，
**三态必须可区分，BLOCKED 绝不能被读成绿灯**）：

    0 = 没有阻断性 FAIL、也没有 BLOCKED
    1 = 至少一条**阻断性** FAIL
    3 = 没有 FAIL，但有 BLOCKED —— 缺什么已逐条写明，这不是绿灯
    2 = 用法错误（`--job` 的名字不在 STEPS 里）

非阻断步骤（`blocking=False`）镜像的是 YAML 的 `continue-on-error: true`（`main-ci.yml:78`）：
失败照样打印 `FAIL(非阻断)` 并进小计，但**不改变退出码** —— GitHub Actions 对
continue-on-error 步骤就是这么判的，把它算成红灯等于凭空加一道门禁。

本机今天（2026-10-20）的真实结论：
  * `code-quality` 通过（`ruff format --check` 那条是非阻断 FAIL：基线未建立）。
  * `security-scan` **退出码 1** —— `pip-audit` 实测 `Found 149 known vulnerabilities in 8
    packages`（KNOWN_GAPS N79），`bandit -ll` 实测 2 处 HIGH B324（N81），两条都是真红；
    `safety` 本机没装 → BLOCKED（不许拿 pip-audit 顶成第二条判据）。
  * `unit-tests` / `integration-tests` 整组 BLOCKED —— 它们的 PostgreSQL 是
    `main-ci.yml:131-144`/`:246-258` 的 service 容器（`localhost:5432`），本机没有；
    **不许降回 SQLite 再报成 PASS**（裁定 R4 / KNOWN_GAPS N80：`.env.test` 全仓无人读，
    `app/core/config.py:403/:412` 只认 `.env`，所以那两个 job 今天跑的一直是默认 SQLite）。
  * `frontend-checks` 的 `npx vitest run` 是 FAIL（基线 16 failed / 55 passed / 1 skipped，
    归 Task 4）。这一条是**本计划新增**的 YAML 步骤，YAML 今天并没有它。
  * `docker-build` / `deploy-staging` / `deploy-production` / `generate-changelog` 全部
    BLOCKED 且**从不执行任何命令**（`argv is None`）—— 本地绝不去跑 docker/aws/kubectl/公网。

已知代价（KNOWN_GAPS N82）：apt-get / pip install / npm ci 这类**环境准备**步骤在 YAML 里保留
（它们不是检查），但在本脚本里只能是 `argv=None` 的 BLOCKED 镜像 —— 于是 runner 上调用本脚本的
job 也会拿到退出码 3（"缺东西，没验成"），永远拿不到 0。今天这条流水线没有 runner 能跑，所以
先把这笔账如实记下，不在这里靠"CI 上特殊处理"把它抹平（那正是本任务要消灭的两套事实）。

环境变量注入（裁定 R4 的本机等价物）：`_job_env()` 给 `unit-tests`/`integration-tests` 起的
每个子进程注入与 YAML job 级 `env:` 同一组变量，其中 `DATABASE_URL` 必须是
`postgresql+asyncpg://…` —— 裸 `postgresql://` 会被 Settings 的驱动校验直接拒（实测
`ValidationError: database_url 必须以 sqlite+aiosqlite:/// 或 postgresql+asyncpg:// 开头`）。
控制者要把这两个 job 指到本机 5433 的临时实例上复测，只需设
`CI_LOCAL_PG_URL=postgresql+asyncpg://…@127.0.0.1:5433/…`，探针与注入的 URL 一起跟着走。

子进程一律用 `sys.executable`（谁启动本脚本就用谁的解释器），不碰 PATH 上那个没装本项目
工具的 3.13 系统解释器；调用 `git` 的步骤注入 `GIT_CONFIG_COUNT/safe.directory`（本仓路径非
ASCII、属主 SID 不可解析）。这不是形式：同一台机器同一个 git，实测去掉这三个变量后
`git diff --staged --name-only` 是 rc=129（仓库根本没被认下来），注入后 rc=0 —— 不注入就是
一条假红。本脚本从不写全局 git 配置，也从不启动 PostgreSQL。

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
import time
from collections.abc import Callable
from dataclasses import dataclass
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

EXIT_ALL_PASS = 0
EXIT_FAIL = 1
EXIT_USAGE = 2
EXIT_BLOCKED = 3

# 表数下限的出处：.github/workflows/main-ci.yml:319（`test "$n" -ge 13`）。
MIN_DOMAIN_TABLES = 13

# CI 里这两个 job 的 PostgreSQL 是 service 容器（main-ci.yml:131-144 / :246-258），端口 5432。
DEFAULT_CI_PG_URL = "postgresql+asyncpg://test_user:test_password@localhost:5432/test_db"
# 控制者复测用的开关：指到本机 5433 的临时实例（docs/OPERATIONS.md 8.2），探针与注入同步跟随。
PG_URL_OVERRIDE_ENV = "CI_LOCAL_PG_URL"
LOCAL_PG_HINT_PORT = 5433

STEP_TIMEOUT_S = 1800

# repo-hygiene 的正则原样抄自 main-ci.yml:605，一个字都不改。
HYGIENE_PATTERN = (
    r"^(data/uvicorn|data/r.*_output|test_out.*\.txt|data/\.secret_key|data/\.startup_report"
    r"|test_api\.py|test_analyze\.py|tests_e2e_audit\.py|diagnose_login\.py)"
)

_ADMIN_PASSWORD_ENV = "DEFAULT_ADMIN_PASSWORD"
_ADMIN_PASSWORD_PLACEHOLDER = "ci-local-placeholder-not-a-credential"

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


# ─────────────────────────────── 子进程 env（裁定 R4）───────────────────────────────
def _job_env(job: str) -> dict[str, str]:
    """给本 job 起的每个子进程注入等价 env。

    `main-ci.yml:182-194` 与 `:284-294` 写的是 `.env.test`，而 `app/core/config.py:403/:412`
    只认 `.env`，全仓也没有第二处读 `.env.test` —— 那两个 job 今天跑的其实是 Settings 的默认
    SQLite，却声称在测 PostgreSQL（死配置，KNOWN_GAPS N80）。Step 4 起 YAML 改用 job 级 `env:`
    显式注入，本函数就是它的本机等价物：变量集合逐条来自那两块 heredoc。
    """
    env = os.environ.copy()
    # 本仓路径非 ASCII 且属主 SID 不可解析：不注入这三行，任何 `git` 子进程都是
    # "detected dubious ownership" 而 repo-hygiene 变成假红。**从不写全局 git 配置**。
    env["GIT_CONFIG_COUNT"] = "1"
    env["GIT_CONFIG_KEY_0"] = "safe.directory"
    env["GIT_CONFIG_VALUE_0"] = "*"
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
                _ADMIN_PASSWORD_ENV: "Audit@2026!",
                "LLM_PROVIDER": "mock",
                "LLM_FALLBACK_PROVIDER": "mock",
            }
        )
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


def _verify_hygiene(proc: subprocess.CompletedProcess[str]) -> Verdict:
    """main-ci.yml:602-608 的等价判据。git 调用失败**绝不记成 PASS**。"""
    if proc.returncode != 0:
        tail = (proc.stdout + proc.stderr)[-600:]
        return (
            FAIL,
            f"git diff --staged 调用失败 (exit {proc.returncode})：判据没跑成就是 FAIL，"
            f"不许当成“没有文件被暂存”而放绿。输出末段：{tail}",
        )
    files = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    regex = re.compile(HYGIENE_PATTERN)
    hits = sorted(f for f in files if regex.match(f))
    if hits:
        return (FAIL, "运行时/脚本产物被暂存（main-ci.yml:606 的黑名单）：" + ", ".join(hits))
    return (PASS, f"Hygiene OK（暂存 {len(files)} 个文件，无一命中 main-ci.yml:605 的黑名单）")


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

    async def _create_clean_db() -> None:
        conn = await asyncpg.connect(admin_dsn)
        try:
            try:
                await conn.execute("CREATE DATABASE schema_gate OWNER test_user;")
                print("已建干净库 schema_gate（对应 main-ci.yml:313）")
            except asyncpg.exceptions.DuplicateDatabaseError:
                # CI 的一次性容器里不会已存在；真存在就不再重跑建库，后面的表数判据照样成立。
                print("schema_gate 已存在，跳过 CREATE DATABASE（main-ci.yml:312 在 set -e 下会红，这里从宽）")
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
            _ADMIN_PASSWORD_ENV: "Gate!Passw0rd123",
        }
    )
    for args in (("upgrade", "head"), ("check",)):
        cmd = [PY, "-X", "utf8", "-m", "alembic", *args]
        print("命令: " + " ".join(cmd) + f"（DATABASE_URL={_mask_url(gate_url)}）")
        proc = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=STEP_TIMEOUT_S)
        print((proc.stdout + proc.stderr)[-1500:])
        if proc.returncode != 0:
            print(f"alembic {' '.join(args)} 失败 (exit {proc.returncode})", file=sys.stderr)
            return 1

    try:
        n = asyncio.run(_count_domain_tables())
    except Exception as exc:
        print(f"表数清点失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(f"tables created by migrations: {n}")
    if n < MIN_DOMAIN_TABLES:
        print(f"::error::迁移未能建出完整表结构（期望 >={MIN_DOMAIN_TABLES}，实际 {n}）", file=sys.stderr)
        return 1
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
        ),
        Step(
            # 来自 main-ci.yml:59；范围 app/ tests/ alembic/ 是 YAML 注释(:55-57)定的，
            # scripts/ 有 595 处历史 W293/UP038，本次不纳入门禁。
            "Run ruff (linting) (:59)",
            _module_argv("ruff", "check", "app/", "tests/", "alembic/", "--output-format=github"),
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
            # 来自 main-ci.yml:80。YAML :78 是 `continue-on-error: true` → 镜像里 blocking=False：
            # 失败照报，但不改变退出码（凭空把它算成红灯 = 加一道 YAML 里没有的门禁）。
            # 这条暂缓的历史抄自原 YAML :70-77（步骤折叠后那段说明只能活在这里）：
            # 这里原先是 `black --check app/ || true` + `isort --check-only app/ || true` ——
            # 既用了项目并不采用的 black，又被 `|| true` 吞掉，"格式化检查"从未对任何一行生效；
            # 现统一到 ruff，但全量重排会一次暴露 6 万行历史差异，先建 baseline 再逐步收紧。
            "Check code formatting (ruff) (:80)",
            _module_argv("ruff", "format", "--check", "app/", "tests/", "scripts/"),
            False,
            "ruff 未安装",
        ),
        Step(
            # 来自 main-ci.yml:88（`python scripts/check_type_debt.py --md | tee type-annotation-debt.md`）。
            # 背景抄自原 YAML :82-86：pyproject 曾对 app.* 设 disallow_untyped_defs=true，而实测
            # 大片 def 缺返回注解 —— 那让 `mypy app/` 必然失败，即"长期红灯 = 没有门禁"。
            # 现在 mypy 已降回可过，债务由这条脚本变成可度量指标（落的 md 就是 artifact 本体）。
            "Report type-annotation debt (:88)",
            (PY, "-X", "utf8", "scripts/check_type_debt.py", "--md"),
            True,
            "缺少 scripts/check_type_debt.py",
        ),
    ],
    # ==================== frontend-checks（main-ci.yml:99-124）====================
    "frontend-checks": [
        Step(
            "Install dependencies: npm ci (:118)",
            None,
            True,
            NO_NEW_DEPS + "（含 frontend/package.json；CI 侧由 actions/setup-node@v4 + npm ci 完成）",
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
        ),
        Step(
            "Install Python dependencies (:176-180)",
            None,
            True,
            NO_NEW_DEPS + "（本 job 要的是 pip install -e \".[dev]\" + pytest-json-report）",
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
            #   * 未带 --cov-report=xml/html：那两份是 codecov 步骤(:220-227)的产物，
            #     而该步骤本就 fail_ci_if_error: false，缺文件不会红。
            "Run unit tests: pytest --cov (:208-218)",
            _module_argv(
                "pytest", "tests/", "-v", "--cov=app", "--cov-report=term-missing", "--cov-branch",
                "--tb=short", "--timeout=120", "-n", "0",
            ),
            True,
            "pytest 未装（本机已装 pytest 8.4.2 + pytest-cov 4.1.0）",
        ),
        Step(
            "Upload coverage to Codecov (:220-227)",
            None,
            True,
            "codecov 上传需要 CI 服务与出网（且 YAML :227 本就 continue-on-error）；本机不镜像外发上传",
        ),
    ],
    # ==================== integration-tests（main-ci.yml:241-356）====================
    "integration-tests": [
        Step(
            "Install system dependencies: apt-get (:272-277)",
            None,
            True,
            "apt-get 是 CI runner 的系统包装，本机 Windows 没有对应物；CI 侧由 main-ci.yml:272-277 完成",
        ),
        Step(
            "Install dependencies (:279-282)",
            None,
            True,
            NO_NEW_DEPS + "（本 job 要的是 pip install -e \".[dev]\"）",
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
            # 判据：全新 SQLite / data/audit.db 副本 / PG 三条迁移路径 + 表数 >= 13（同一 :319 口径）。
            "Prove migration paths (本计划新增，消费 Task 1 脚本)",
            (PY, "-X", "utf8", "scripts/prove_migration_paths.py"),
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
_FORMAT_STEP = "Check code formatting (ruff) (:80)"
_DEBT_STEP = "Report type-annotation debt (:88)"
_UNIT_PYTEST = "Run unit tests: pytest --cov (:208-218)"
_GATE_STEP = "Alembic schema gate (fresh PostgreSQL) (:303-319)"
_INT_PYTEST = "Run in-process integration tests (:331-333)"
_LIVE_PYTEST = "Run live-server e2e tests (:346-348)"
_PROVE_STEP = "Prove migration paths (本计划新增，消费 Task 1 脚本)"
_HYGIENE_STEP = "Block runtime artifacts (:602-608)"
_FRONTEND_STEPS = ("Run ESLint (:121)", "Run TypeScript type check (:124)",
                   "Run frontend unit tests: npx vitest run (本计划新增，非 YAML 原有)")

_NOTES[("code-quality", _FORMAT_STEP)] = (
    "blocking=False：main-ci.yml:78 是 continue-on-error: true。YAML :80 的原话 —— "
    "“ruff format 基线未建立(暂不阻断;实测 app/ 有 254/262 个文件需重排)”。"
    "那组数字已过期：Phase 3 Task 2 本机实测 `ruff format --check app/ tests/ scripts/` "
    "= 403 files would be reformatted, 10 files already formatted（exit 1）。"
    "它什么时候收紧成阻断门禁不在 Phase 3 的计划里，先按 YAML 现状如实挂着。"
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


# ─────────────────────────────── 执行 ───────────────────────────────
def _argv_text(step: Step) -> str:
    if step.argv is None:
        return "<本机不可镜像：无命令>"
    return " ".join(str(part) for part in step.argv)


def _execute(job: str, step: Step) -> tuple[Verdict, float]:
    key = (job, step.name)
    if step.argv is None:
        return ((BLOCKED, step.requires or "<requires 未填：本机不可镜像的东西必须写明缺什么>"), 0.0)
    for precondition in _PRECONDITIONS.get(key, ()):
        reason = precondition()
        if reason:
            # 前置不满足才是 BLOCKED 的成因；step.requires 讲的是"argv 建不出来缺什么"，
            # argv 已经建出来时不要把两句拼在一起（否则 unit-tests 会显得像"pytest 没装"）。
            return ((BLOCKED, f"前置不满足：{reason}"), 0.0)

    started = time.monotonic()
    try:
        proc = subprocess.run(
            [str(part) for part in step.argv],
            cwd=str(_CWD.get(key, REPO_ROOT)),
            env=_job_env(job),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=STEP_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        return ((FAIL, f"超过 {STEP_TIMEOUT_S}s 仍未结束 —— 判据没跑完就是 FAIL，不静默跳过"), time.monotonic() - started)
    except OSError as exc:
        return ((FAIL, f"命令无法启动：{type(exc).__name__}: {exc}"), time.monotonic() - started)
    elapsed = time.monotonic() - started

    artifact = _ARTIFACTS.get(key)
    if artifact:
        (REPO_ROOT / artifact).write_text(proc.stdout, encoding="utf-8")

    verifier = _VERIFIERS.get(key)
    if verifier:
        verdict, detail = verifier(proc)
    elif proc.returncode == 0:
        verdict, detail = PASS, f"exit 0；输出末段：{(proc.stdout + proc.stderr)[-300:].strip()!r}"
    else:
        verdict, detail = FAIL, f"exit {proc.returncode}；输出末段：{(proc.stdout + proc.stderr)[-800:]}"
    return ((verdict, detail), elapsed)


def _run_job_detailed(name: str, *, verbose: bool = True) -> list[tuple[Step, str, str, float]]:
    """跑一个 job 的全部 step，返回 (Step, 判定, detail, 秒数)。`verbose=False` 时不打印。"""
    steps = STEPS[name]
    if verbose:
        print(f"\n=== ci_local --job {name}（{len(steps)} 条 step）===")
        print(f"解释器: {PY}")
        print(f"工作区: {REPO_ROOT}")
        injected = _job_env(name)
        if injected.get("DATABASE_URL"):
            print(f"注入 env（R4，与 YAML job 级 env: 同源）: DATABASE_URL={_mask_url(injected['DATABASE_URL'])}")
        print("safe.directory: 已给每个子进程注入 GIT_CONFIG_COUNT=1（本仓路径非 ASCII；不注入时实测 "
              "git 认不下这个仓库 → rc=129 / dubious ownership，见 docs/OPERATIONS.md 9.4）")

    rows: list[tuple[Step, str, str, float]] = []
    width = max(len(step.name) for step in steps)
    for step in steps:
        (verdict, detail), seconds = _execute(name, step)
        rows.append((step, verdict, detail, seconds))
        if not verbose:
            continue
        label = f"{verdict}(非阻断)" if verdict == FAIL and not step.blocking else verdict
        print(f"\n[{label:11s}] {step.name:<{width}}  {seconds:6.1f}s")
        for line in _argv_text(step).splitlines() or [""]:
            print(f"           命令: {line}")
        for line in detail.splitlines():
            print(f"           {line}")
        note = _NOTES.get((name, step.name))
        if note:
            print(f"           口径: {note}")
    return rows


def run_job(name: str) -> list[tuple[Step, str]]:
    """Interfaces 里那条：返回本 job 每条 step 的 `PASS/FAIL/BLOCKED`（顺带把过程打印出来）。"""
    return [(step, verdict) for step, verdict, _detail, _seconds in _run_job_detailed(name)]


def _exit_code(results: list[tuple[Step, str]]) -> int:
    """退出码只由**阻断性** FAIL 决定；非阻断 FAIL 镜像 continue-on-error，不进退出码。"""
    if any(step.blocking and verdict == FAIL for step, verdict in results):
        return EXIT_FAIL
    if any(verdict == BLOCKED for _, verdict in results):
        return EXIT_BLOCKED
    return EXIT_ALL_PASS


def _conclusion(name: str, results: list[tuple[Step, str]]) -> str:
    n_pass = sum(1 for _, v in results if v == PASS)
    n_fail = sum(1 for _, v in results if v == FAIL)
    n_blocked = sum(1 for _, v in results if v == BLOCKED)
    soft = sum(1 for s, v in results if v == FAIL and not s.blocking)
    hard = n_fail - soft
    print(
        f"\n小计: PASS={n_pass} FAIL={n_fail} BLOCKED={n_blocked}"
        + (f"（其中非阻断 FAIL={soft}，按 continue-on-error 口径不计退出码）" if soft else "")
        + f" ｜ job={name}"
    )
    if hard:
        return f"结论: 有 {hard} 条阻断性 FAIL —— 这就是 CI 今天会红的地方（逐条见上）。退出码 {EXIT_FAIL}。"
    if n_blocked:
        return (
            f"结论: 没有 FAIL，但有 {n_blocked} 条 BLOCKED —— 缺的东西已逐条写明，这不是绿灯。"
            f"退出码 {EXIT_BLOCKED}。"
        )
    if soft:
        return (
            f"结论: 阻断项全部 PASS，另有 {soft} 条非阻断 FAIL（YAML continue-on-error 的暂缓，见口径行）。"
            f"退出码 {EXIT_ALL_PASS}。"
        )
    return f"结论: 全部 PASS（本机镜像范围内没有 FAIL、没有 BLOCKED）。退出码 {EXIT_ALL_PASS}。"


def _json_payload() -> dict[str, object]:
    return {
        "jobs": sorted(STEPS),
        "steps": {
            job: [
                {
                    "name": step.name,
                    "argv": list(step.argv) if step.argv is not None else None,
                    "blocking": step.blocking,
                    "requires": step.requires,
                }
                for step in steps
            ]
            for job, steps in sorted(STEPS.items())
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="本地复刻 main-ci.yml 的 10 个 job（Phase 3 Task 2）",
    )
    parser.add_argument("--job", choices=sorted(STEPS), metavar="NAME", help="只跑指定 job（YAML 里的 job 名）")
    parser.add_argument("--list", action="store_true", help="列出 job 与 step（不执行任何命令）")
    parser.add_argument("--json", action="store_true", help="配合 --list 输出 JSON；配合 --job 输出结果 JSON")
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if args.list:
        if args.json:
            print(json.dumps(_json_payload(), ensure_ascii=False, indent=2))
            return EXIT_ALL_PASS
        for job in sorted(STEPS):
            print(f"{job}  ({len(STEPS[job])} steps)")
            for step in STEPS[job]:
                mark = "本机不可镜像" if step.argv is None else "可执行"
                blocking = "" if step.blocking else " [非阻断]"
                print(f"  - [{mark}{blocking}] {step.name}")
                if step.argv is None:
                    print(f"      缺什么: {step.requires}")
        print(
            f"\n共 {len(STEPS)} 个 job / {sum(len(v) for v in STEPS.values())} 条 step；"
            "键集合必须等于 main-ci.yml 的 jobs 键集合（tests/test_ci_local_contract.py 钉住）。"
        )
        return EXIT_ALL_PASS

    if args.job:
        if args.json:
            # 只出 JSON，便于机器读；判定与人类输出走同一条 `_run_job_detailed`，不会两套口径。
            rows = _run_job_detailed(args.job, verbose=False)
            payload = {
                "job": args.job,
                "exit_code": _exit_code([(step, verdict) for step, verdict, _, _ in rows]),
                "steps": [
                    {
                        "name": step.name,
                        "verdict": verdict,
                        "blocking": step.blocking,
                        "seconds": round(seconds, 2),
                        "detail": detail,
                    }
                    for step, verdict, detail, seconds in rows
                ],
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return payload["exit_code"]
        results = run_job(args.job)
        print(_conclusion(args.job, results))
        return _exit_code(results)

    parser.error("必须给 --job <name> 或 --list")  # 不可达：argparse 会先 SystemExit(2)
    return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
