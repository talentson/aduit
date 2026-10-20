"""ci_local 必须覆盖 main-ci.yml 真在跑的每个 job，且不自己发明步骤，也不许在本地执行部署。

判据形状：
1. 从 workflow YAML 解析出的 jobs 键集合，必须与 ci_local `--list --json` 报的**相等**。
   YAML 里有、脚本里没有 = 漏；脚本里有、YAML 里没有 = 假覆盖。
2. 部署/镜像类 job（docker-build、deploy-staging、deploy-production）在本地只能是 BLOCKED，
   它们的 argv 必须是 None —— 任何一条真去跑 aws/kubectl/docker/公网 curl 的 step 都是事故。
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
NEVER_RUN_LOCALLY = {"docker-build", "deploy-staging", "deploy-production"}


def _workflow_jobs() -> set[str]:
    text = (REPO / ".github" / "workflows" / "main-ci.yml").read_text(encoding="utf-8")
    jobs_block = text.split("\njobs:\n", 1)[1]
    return set(re.findall(r"^  ([a-z0-9_-]+):\n", jobs_block, flags=re.M))


def _ci_local(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(REPO / ".venv" / "Scripts" / "python.exe"), "-X", "utf8", "scripts/ci_local.py", *args],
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
