"""ci_local 必须覆盖 main-ci.yml 真在跑的每个 job，且不自己发明步骤，也不许在本地执行部署。

判据形状（Phase 3 Task 2 修复轮 1 之后共 4 类，前两类是 brief 给的原判据）：
1. 从 workflow YAML 解析出的 jobs 键集合，必须与 ci_local `--list --json` 报的**相等**。
   YAML 里有、脚本里没有 = 漏；脚本里有、YAML 里没有 = 假覆盖。
2. 部署/镜像类 job（docker-build、deploy-staging、deploy-production）在本地只能是 BLOCKED，
   它们的 argv 必须是 None —— 任何一条真去跑 aws/kubectl/docker/公网 curl 的 step 都是事故。
3. 登记表必须**有内容**（R18）：`STEPS = {"code-quality": []}` 这种形状能让上面两条同时全绿，
   而 `--job code-quality` 会在 `max()` 上崩 —— 所以"每个 job 至少一条 step"现在是判据。
4. YAML 侧必须**还在调用** ci_local（R18）：`--job <name>` 这个字符串要出现在每个非部署 job 的
   run 块里。少了这条，谁把 YAML 改回内联命令（两份事实那个病）测试一声不响。

后面几组是常驻单元测试（原先只在评审里用临时探针验过、没入库）：`_exit_code` 的 provision
口径（R15）、`_verify_hygiene` 的三条分支含"空索引=无对象"（R17）、`_verify_three_state`
的 0/1/3/4 映射（R3 那条"不许把子脚本的 BLOCKED 读成红"）、`_job_env` 的 git 注入与
Task 1 脚本的 `PROVE_MIG_*` 环境契约（R16）、以及 R21 的登记表演证
（`provision ⇒ argv is None` —— R15 不把"没验"洗成 exit 0 的唯一焊点）。

解释器一律 `sys.executable`：原先这里写死 `.venv/Scripts/python.exe`，那是 brief 的代码块逐字
造成的（plan-mandated），在 `ubuntu-latest` 上不存在 → FileNotFoundError → 把 `unit-tests`
这个 job 自己打红。谁跑测试就用谁的解释器，与 ci_local 对子进程的口径一致。
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[1]
NEVER_RUN_LOCALLY = {"docker-build", "deploy-staging", "deploy-production"}


def _workflow_text() -> str:
    return (REPO / ".github" / "workflows" / "main-ci.yml").read_text(encoding="utf-8")


def _workflow_jobs() -> set[str]:
    jobs_block = _workflow_text().split("\njobs:\n", 1)[1]
    return set(re.findall(r"^  ([a-z0-9_-]+):\n", jobs_block, flags=re.M))


def _ci_local(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-X", "utf8", "scripts/ci_local.py", *args],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", timeout=180,
    )


def test_ci_local_covers_exactly_the_workflow_jobs() -> None:
    out = _ci_local("--list", "--json")
    assert out.returncode == 0, (out.stdout + out.stderr)[-800:]
    payload = json.loads(out.stdout)
    assert set(payload["jobs"]) == _workflow_jobs(), (
        f"YAML jobs 与 ci_local STEPS 不一致：只在 YAML={_workflow_jobs() - set(payload['jobs'])}，"
        f"只在脚本={set(payload['jobs']) - _workflow_jobs()}"
    )


def test_deploy_jobs_are_never_executed_locally() -> None:
    out = _ci_local("--list", "--json")
    assert out.returncode == 0, (out.stdout + out.stderr)[-800:]
    steps = json.loads(out.stdout)["steps"]
    for job in sorted(NEVER_RUN_LOCALLY):
        assert job in steps, f"{job} 在 YAML 里存在但 ci_local 没有登记 —— 不许用缺席掩盖"
        for step in steps[job]:
            assert step["argv"] is None, f"{job}/{step['name']} 有可执行 argv：本地绝不该跑部署"


def test_every_job_has_at_least_one_step_and_one_real_check() -> None:
    """R18：空 job 以前能过判据 1（键集合照样相等）与判据 2（循环空转），运行时才崩。"""
    out = _ci_local("--list", "--json")
    assert out.returncode == 0, (out.stdout + out.stderr)[-800:]
    steps = json.loads(out.stdout)["steps"]
    for job, job_steps in sorted(steps.items()):
        assert job_steps, f"{job} 登记了 0 条 step：接线等于没接（--job {job} 会崩在 max() 上）"
        if job in NEVER_RUN_LOCALLY or job == "generate-changelog":
            continue  # 这四组只能全 BLOCKED，"有一条真检查"对它们不成立（裁定 R5）
        assert any(s["kind"] == "check" for s in job_steps), f"{job} 只有环境准备类镜像，没有检查"


def test_yaml_still_calls_ci_local_for_every_non_deploy_job() -> None:
    """R18：两边同源这件事必须**在 YAML 侧**也可验。

    只做字符串包含（不比 argv）：裁定 R1/R2 定了"YAML 调用脚本、脚本不解析 YAML、
    不逐项比较 argv"，这条判据若比较命令内容就会把那个裁定推翻。
    """
    text = _workflow_text()
    jobs_block = text.split("\njobs:\n", 1)[1]
    for job in sorted(_workflow_jobs() - NEVER_RUN_LOCALLY - {"generate-changelog"}):
        assert f"ci_local.py --job {job}" in jobs_block, (
            f"{job} 的 run 块里没有 `ci_local.py --job {job}` —— YAML 被改回内联命令就是"
            "两套事实回来了，本任务存在的理由消失"
        )
    # deploy 四组今天仍是占位步骤，不许假装接上过（缺席要在判据 2 里红，而不是这里静默跳过）。
    for job in sorted(NEVER_RUN_LOCALLY):
        assert f"{job}:" in jobs_block, f"YAML 里找不到 job {job}"


def test_json_payload_declares_machine_dependent_resolution() -> None:
    """R20：argv 在 import 期按本机解析 → 步骤数是机器相关量，必须自己说出来。"""
    out = _ci_local("--list", "--json")
    assert out.returncode == 0, (out.stdout + out.stderr)[-800:]
    payload = json.loads(out.stdout)
    machine = payload["machine_dependent"]
    assert machine["resolved_at"] and machine["interpreter"] == sys.executable
    assert machine["never_mirrorable_jobs"] == sorted(NEVER_RUN_LOCALLY | {"generate-changelog"})
    assert "note" in machine and payload["totals"]["steps"] == sum(
        len(v) for v in payload["steps"].values()
    )
    # provision 是登记在数据里的种类，不是运行时开关（R15 不许有 --checks-only）。
    kinds = {s["kind"] for v in payload["steps"].values() for s in v}
    assert kinds == {"check", "provision"}
    help_out = _ci_local("--help")
    assert help_out.returncode == 0, (help_out.stdout + help_out.stderr)[-400:]
    assert "--checks-only" not in help_out.stdout, "加了开关就是两种方言（R15 明确不许）"
    # 唯一允许的新模式是 --base（R17 给 hygiene 判据对象），它不改变判定口径
    assert "--base" in help_out.stdout


# ─────────────────────────── 常驻单元用例（原为临时探针）───────────────────────────
@pytest.fixture(scope="module")
def ci_local():  # type: ignore[no-untyped-def]
    """按文件路径导入 `scripts/ci_local.py`。

    不用 `sys.path.insert` 那套：scripts/ 下有 60+ 个顶层模块名，加进 sys.path 会影响**整个
    pytest 会话**里后面的每一次 import（同名就可能被这里的文件抢走），而本用例只要拿到一个模块。
    """
    import importlib.util

    path = REPO / "scripts" / "ci_local.py"
    spec = importlib.util.spec_from_file_location("_ci_local_under_test", path)
    assert spec is not None and spec.loader is not None, f"读不到 {path}"
    module = importlib.util.module_from_spec(spec)
    # 必须先登记进 sys.modules：ci_local 用了 `from __future__ import annotations`，
    # `@dataclass` 会在解析注解时查 `sys.modules[cls.__module__]`，没登记就 AttributeError
    # （spec.loader.exec_module 自己不做这一步）。
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _step(module, name: str, *, argv: tuple[str, ...] | None, blocking: bool = True,
          provision: bool = False):  # type: ignore[no-untyped-def]
    return module.Step(name=name, argv=argv, blocking=blocking, requires="", provision=provision)


def _proc(rc: int, out: str = "", err: str = "") -> SimpleNamespace:
    """被测函数只读 returncode/stdout/stderr 三个字段（与被镜像的 CompletedProcess 一致）。"""
    return SimpleNamespace(returncode=rc, stdout=out, stderr=err)


def test_exit_code_distinguishes_provision_from_check_blockers(ci_local) -> None:  # type: ignore[no-untyped-def]
    """R15：provision 的 BLOCKED 不参与退出码；检查类的 BLOCKED 必须还是 3。"""
    run = (sys.executable, "-c", "pass")
    # code-quality 的形状：3 条检查 PASS + 1 条非阻断 FAIL + 1 条 install 镜像 BLOCKED
    code_quality = [
        _step(ci_local, "install", argv=None, provision=True),
        _step(ci_local, "ruff", argv=run),
        _step(ci_local, "mypy", argv=run),
        _step(ci_local, "format", argv=run, blocking=False),
        _step(ci_local, "debt", argv=run),
    ]
    verdicts = [ci_local.BLOCKED, ci_local.PASS, ci_local.PASS, ci_local.FAIL, ci_local.PASS]
    assert ci_local._exit_code(list(zip(code_quality, verdicts, strict=True))) == 0
    # unit-tests 的形状：pytest 是**检查类**，它没跑成 ⇒ 照旧 3，绝不读成绿灯
    assert ci_local._exit_code([
        (_step(ci_local, "apt", argv=None, provision=True), ci_local.BLOCKED),
        (_step(ci_local, "pytest", argv=run), ci_local.BLOCKED),
    ]) == 3
    # 阻断性 FAIL 优先于一切；非阻断 FAIL 不改退出码
    assert ci_local._exit_code([(_step(ci_local, "pytest", argv=run), ci_local.FAIL)]) == 1
    assert ci_local._exit_code([
        (_step(ci_local, "pytest", argv=run, blocking=False), ci_local.FAIL),
        (_step(ci_local, "ok", argv=run), ci_local.PASS),
    ]) == 0
    # deploy 四组不是 provision：全 BLOCKED ⇒ 3（brief Step 5 验收的形状，不许被 R15 抹平）
    assert ci_local._exit_code([
        (_step(ci_local, "deploy", argv=None), ci_local.BLOCKED) for _ in range(3)
    ]) == 3
    # 空索引的 PASS(无对象) 既不是 FAIL 也不是 BLOCKED ⇒ 0，但结论行会单独点名（见下一条）
    assert ci_local._exit_code([(_step(ci_local, "hygiene", argv=run), ci_local.NO_OBJECT)]) == 0


def test_conclusion_does_not_call_no_object_a_verified_pass(ci_local) -> None:  # type: ignore[no-untyped-def]
    """R17：结论行不许把"没有对象可判"写成"全部 PASS"。"""
    line = ci_local._conclusion(
        "repo-hygiene", [(_step(ci_local, "hygiene", argv=("git", "diff")), ci_local.NO_OBJECT)]
    )
    assert "无对象" in line and "不等于" in line
    assert "全部 PASS" not in line
    cap = ci_local._conclusion(
        "code-quality",
        [(_step(ci_local, "install", argv=None, provision=True), ci_local.BLOCKED),
         (_step(ci_local, "ruff", argv=("ruff",), blocking=False), ci_local.PASS)],
    )
    assert "退出码 0" in cap and "环境准备类" in cap


def test_verify_hygiene_three_branches(ci_local) -> None:  # type: ignore[no-untyped-def]
    """三条分支都要能红/要能自己解释自己（评审实测：空索引以前打的是 PASS + 退出码 0）。"""
    # (a) git 挂了 —— 绝不许读成"没有文件被暂存"
    verdict, detail = ci_local._verify_hygiene(_proc(129, "", "dubious ownership"))
    assert verdict == ci_local.FAIL and "129" in detail
    # (b) 空索引 —— 判据没有对象
    verdict, detail = ci_local._verify_hygiene(_proc(0, ""))
    assert verdict == ci_local.NO_OBJECT and "无对象" in detail and "--base" in detail
    # (c) 有对象、无命中
    verdict, detail = ci_local._verify_hygiene(_proc(0, "app/main.py\ntests/test_x.py\n"))
    assert verdict == ci_local.PASS and "2 个文件" in detail
    # (d) 有对象、命中黑名单（含修复轮新加的脚本产物两条）
    for name in ("data/.secret_key", "test_api.py", "type-annotation-debt.md", "bandit-report.json"):
        verdict, detail = ci_local._verify_hygiene(_proc(0, f"{name}\napp/main.py\n"))
        assert verdict == ci_local.FAIL, f"{name} 没被黑名单挡住"
    # --base 模式下的文案要说清判的是哪个对象
    verdict, detail = ci_local._verify_hygiene(_proc(0, ""), object_desc="提交区间 HEAD^..HEAD ")
    assert verdict == ci_local.NO_OBJECT and "提交区间" in detail


def test_verify_three_state_maps_subscript_exit_codes(ci_local) -> None:  # type: ignore[no-untyped-def]
    """子脚本的四态不许被"非 0 即红"压扁（R3）；FAIL 也不能被软化。"""
    assert ci_local._verify_three_state(_proc(0))[0] == ci_local.PASS
    assert ci_local._verify_three_state(_proc(3))[0] == ci_local.BLOCKED
    assert ci_local._verify_three_state(_proc(4))[0] == ci_local.BLOCKED
    assert ci_local._verify_three_state(_proc(1))[0] == ci_local.FAIL
    # 名称解析是通用的（Task 1 之后是四组迁移路径，不是三条）：本函数只看退出码，无需跟随改动
    assert "exit 3" in ci_local._verify_three_state(_proc(3))[1]


def test_job_env_injects_git_and_prove_migration_contract(ci_local) -> None:  # type: ignore[no-untyped-def]
    """git 的 safe.directory（**scoped 到仓根，不是通配符**，R26/R32；不注入就是 rc=129 假红）
    + Task 1 的 env 契约（R16）。

    这条断言是修复轮 2 新加的焊点：`ci_local.py` 曾在钩子那边把 `'*'` 收窄成仓根之后**仍**给每个
    子进程注入通配符，而没有任何用例盯过它 —— 静默回归就这样活过了修复轮 1（那轮把这份文件划成了
    禁区）。所以这里钉两句：值必须是仓根绝对路径，且必须**不是** `'*'`。
    """
    for job in ("repo-hygiene", "unit-tests", "integration-tests", "code-quality"):
        env = ci_local._job_env(job)
        assert env["GIT_CONFIG_COUNT"] == "1"
        assert env["GIT_CONFIG_KEY_0"] == "safe.directory"
        assert env["GIT_CONFIG_VALUE_0"] == str(ci_local.REPO_ROOT), (
            f"safe.directory 必须是 scoped 到仓根的 {ci_local.REPO_ROOT}，实际是 {env['GIT_CONFIG_VALUE_0']!r}"
        )
        assert env["GIT_CONFIG_VALUE_0"] != "*", (
            "通配符会给整棵子进程树（pre-commit、ruff、bandit、它做的 git clone、以后任何钩子）"
            "关掉 safe.directory 保护 —— R26/R32 之后这不再是本仓的打法"
        )

    env = ci_local._job_env("integration-tests")
    assert env["DATABASE_URL"].startswith("postgresql+asyncpg://"), "R4：裸 postgresql:// 会被 Settings 拒"
    # prove_migration_paths.py 读的是它自己那一组变量，不是 DATABASE_URL
    assert env[ci_local.PROVE_PG_URL_ENV].startswith("postgresql+asyncpg://")
    assert env[ci_local.PROVE_PYTHON_ENV] == sys.executable
    scratch = Path(env[ci_local.PROVE_SCRATCH_DIR_ENV])
    assert scratch.is_absolute() and scratch.exists(), "脚本要求绝对且存在，否则整组 exit 4"
    # 端口跟着 URL 走：CI 的 service 在 5432，脚本自己的探测默认才是 5433 —— 导出之后不走默认
    port = int(re.search(r":(\d+)/", env[ci_local.PROVE_PG_URL_ENV]).group(1))  # type: ignore[union-attr]
    assert port == ci_local._pg_host_port()[1]
    # 本机默认不解锁破坏性动作；T 组因此不给 target-url（如实 BLOCKED，不是红）
    if not ci_local._destructive_allowed():
        assert ci_local.PROVE_TARGET_URL_ENV not in env
        assert "--allow-destructive" not in ci_local._prove_migration_args()


def test_step_timeout_is_below_the_job_budget_it_mirrors(ci_local) -> None:  # type: ignore[no-untyped-def]
    """R20：一刀切 1800s 大于它镜像的每个 job（15/20/30 分钟），那条超时在 CI 上永不触发。"""
    job_minutes = {"code-quality": 15, "frontend-checks": 15, "unit-tests": 30,
                   "integration-tests": 45, "security-scan": 20}
    for job, minutes in job_minutes.items():
        assert ci_local._step_timeout_s(job) < minutes * 60, job
    assert ci_local._step_timeout_s("repo-hygiene") == ci_local.DEFAULT_STEP_TIMEOUT_S


def test_pg_owner_comes_from_the_url_not_a_hardcoded_name(ci_local) -> None:  # type: ignore[no-untyped-def]
    """R19：本机实例是 `initdb -U audit_test`，写死 test_user 会把复测变成一条自己造的红。"""
    assert ci_local._pg_owner("postgresql+asyncpg://audit_test:pw@127.0.0.1:5433/x") == "audit_test"
    assert ci_local._pg_owner("postgresql+asyncpg://test_user:pw@localhost:5432/test_db") == "test_user"
    # 真正建库那条 SQL 里不许再出现写死的 owner（注释里作为历史提到的那条不算）
    text = (REPO / "scripts" / "ci_local.py").read_text(encoding="utf-8")
    assert "OWNER test_user;" not in text
    assert "OWNER {owner_ident}" in text
    # 全新库这条前提（N12）现在靠"先 DROP 再 CREATE"保证，不再"从宽"复用已迁移的库
    assert "DROP DATABASE IF EXISTS schema_gate WITH (FORCE)" in text
    assert "except asyncpg.exceptions.DuplicateDatabaseError" not in text


def test_unit_tests_argv_keeps_the_coverage_artifacts_yaml_uploads(ci_local) -> None:  # type: ignore[no-untyped-def]
    """Minor #6：YAML 还在上传 coverage.xml/htmlcov/，argv 里没有它们 = 无声丢掉两条 artifact。"""
    steps = ci_local.STEPS["unit-tests"]
    argv = next(s.argv for s in steps if s.name.startswith("Run unit tests"))
    assert argv is not None
    joined = " ".join(argv)
    assert "--cov-report=xml" in joined and "--cov-report=html" in joined
    text = _workflow_text()
    assert "./coverage.xml" in text and "htmlcov/" in text, "YAML 那两个上传步骤若被删，本判据要跟着改"


def test_safety_step_is_still_blocked_not_substituted(ci_local) -> None:  # type: ignore[no-untyped-def]
    """R3 的账：safety 没装就如实 BLOCKED，不许拿 pip-audit 顶成第二条判据。"""
    steps = ci_local.STEPS["security-scan"]
    safety = next(s for s in steps if "safety" in s.name)
    if safety.argv is None:  # 本机没装 —— 必须是 BLOCKED 且写明成因
        assert "safety 未安装" in safety.requires
    pip_audit = next(s for s in steps if "pip-audit" in s.name)
    assert pip_audit is not safety and pip_audit.blocking is True
    assert not pip_audit.provision, "pip-audit 是检查类，它的 FAIL 必须进退出码"


def test_provision_steps_can_never_carry_a_command(ci_local) -> None:  # type: ignore[no-untyped-def]
    """R21：登记表自证 `provision ⇒ argv is None`，违反就必须抛。

    这条不变量是 R15 唯一的焊点。R15 让 provision 的 BLOCKED 不参与退出码，于是"把一条带命令的
    真检查改标成 provision"就能做到：那步在缺环境的机器上 BLOCKED、不拉红，`_conclusion` 还打印
    "检查类步骤全部 PASS"（一句假话），而其余契约测试看的是 `kind` —— 与退出码消费同一个 flag，
    只数标签、不审标签。焊在数据上以后，这种改法当场炸。
    """
    assert all(
        step.argv is None
        for steps in ci_local.STEPS.values()
        for step in steps
        if step.provision
    ), "有 provision 步骤带着 argv —— R21 不变量破了"

    victim = next(step for step in ci_local.STEPS["code-quality"] if step.argv is not None)
    original = victim.provision
    try:
        victim.provision = True
        try:
            ci_local._validate_registry()
        except RuntimeError as exc:
            assert victim.name in str(exc), f"报错没点名被改的那条：{exc}"
        else:
            pytest.fail("把一条带命令的检查标成 provision 后自证没有报错 —— R15 的焊点失效")
    finally:
        victim.provision = original


# ── 终审 I-1：`blocking=False` 那一侧的焊点（与 provision 同罪同罚）────────────────


def _yaml_continue_on_error_step_names() -> list[str]:
    """今天 YAML 里挂着 `continue-on-error: true` 的步骤名（逐行扫，不用跨行正则猜）。"""
    names: list[str] = []
    current = ""
    for line in _workflow_text().splitlines():
        stripped = line.strip()
        if stripped.startswith("- name:"):
            current = stripped[len("- name:"):].strip()
        elif stripped == "continue-on-error: true" and current:
            names.append(current)
    return names


def test_non_blocking_steps_are_allowlisted_and_reasoned(ci_local) -> None:  # type: ignore[no-untyped-def]
    """每条非阻断都必须：在 `EXPECTED_NON_BLOCKING` 里、带非空理由；每条阻断都不许带理由。

    终审 I-1 的病形：`blocking=False` 是第二个能把 FAIL 从退出码里无痕抹掉的旋钮，而它当时
    既没有 provision 那样的 import 期不变量，也没有和 YAML `continue-on-error` 对齐的契约测试。
    """
    non_blocking = {(job, step.name) for job, steps in ci_local.STEPS.items() for step in steps if not step.blocking}
    assert non_blocking == set(ci_local.EXPECTED_NON_BLOCKING), (
        f"非阻断集合与声明的清单不一致：实得 {sorted(non_blocking)}"
    )
    for job, steps in ci_local.STEPS.items():
        for step in steps:
            if not step.blocking:
                assert step.non_blocking_reason.strip(), f"{job}/{step.name} 非阻断却不写理由"
            else:
                assert not step.non_blocking_reason.strip(), f"{job}/{step.name} 阻断却带着非阻断理由（文案分叉）"


def test_yaml_continue_on_error_set_is_named_not_mirrored_blindly(ci_local) -> None:  # type: ignore[no-untyped-def]
    """YAML 今天的两处 `continue-on-error` 必须各自有名有姓，且不许被读成"ci_local 的非阻断来自它们"。

    实测（2026-10-21）：YAML 只有 codecov 上传与 Slack 通知两处 continue-on-error。
      * Codecov 那条在 ci_local 里登记成 `provision=True, argv=None` → BLOCKED 不影响退出码（同 CI 的软失败）。
      * Slack 通知登记成 `provision=False, argv=None` 的**检查类** → 本机永远 BLOCKED，该 job 因此是 3，
        比 CI 的软失败**更严**。这条分歧是刻意的（把部署类念成 0 比念成 3 糟得多），但必须被写出来、
        被这条测试盯着，不许悄悄漂成"两边一样"。
    """
    yaml_soft = _yaml_continue_on_error_step_names()
    assert len(yaml_soft) == 2, f"YAML 的 continue-on-error 数量变了（{yaml_soft}）：本判据的前提要重新核"
    codecov = next(
        step
        for steps in ci_local.STEPS.values()
        for step in steps
        if "Codecov" in step.name
    )
    assert codecov.provision and codecov.argv is None, codecov
    notify = next(
        step
        for steps in ci_local.STEPS.values()
        for step in steps
        if "Notify deployment" in step.name
    )
    assert not notify.provision and notify.argv is None and notify.blocking, notify
    # 唯一那条非阻断检查**不是**这两处之一（它的前身是 82ffccb 的 YAML 原 :78，今天已无此步骤）
    format_step = ci_local._FORMAT_STEP.split(" (")[0]
    assert format_step not in yaml_soft, (
        f"ci_local 的非阻断检查 {format_step} 竟然出现在今天的 YAML continue-on-error 清单里：{yaml_soft}"
    )


def test_registry_rejects_an_unreasoned_non_blocking_step(ci_local) -> None:  # type: ignore[no-untyped-def]
    """可红性：把一条带命令的检查改成 blocking=False 且不写理由，自证必须点名炸。"""
    victim = next(step for step in ci_local.STEPS["code-quality"] if step.argv is not None)
    original = (victim.blocking, victim.non_blocking_reason)
    try:
        victim.blocking = False
        victim.non_blocking_reason = ""
        try:
            ci_local._validate_registry()
        except RuntimeError as exc:
            assert victim.name in str(exc), f"报错没点名被改的那条：{exc}"
        else:
            pytest.fail("非阻断不写理由竟然过得了自证 —— I-1 的焊点失效")
    finally:
        victim.blocking, victim.non_blocking_reason = original
        ci_local._validate_registry()  # 还原必须能回到干净状态，否则本文件后面的用例会带着脏登记表跑


def test_registry_rejects_an_unlisted_non_blocking_step(ci_local) -> None:  # type: ignore[no-untyped-def]
    """可红性（另一半）：写了理由但没进 `EXPECTED_NON_BLOCKING`，一样必须炸 —— 加面要过两道。"""
    victim = next(step for step in ci_local.STEPS["code-quality"] if step.argv is not None)
    original = (victim.blocking, victim.non_blocking_reason)
    try:
        victim.blocking = False
        victim.non_blocking_reason = "临时想让它不阻断"
        try:
            ci_local._validate_registry()
        except RuntimeError as exc:
            assert "非阻断步骤的集合被改动" in str(exc), f"报的不是集合分歧：{exc}"
        else:
            pytest.fail("新增非阻断却没改 EXPECTED_NON_BLOCKING 却过了自证")
    finally:
        victim.blocking, victim.non_blocking_reason = original
        ci_local._validate_registry()
