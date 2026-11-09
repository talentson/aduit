# -*- coding: utf-8 -*-
"""M6-A3：引擎套件必须进 CI 阻断位。

N99/N100 之前引擎测试“不入阻断位”的理由是包不自洽；M6 资源入包后这个理由没了。
判的是命令面，不是“看起来加了一行”：必须是 `-m pytest tests/engine` 且带
`-m "not slow"`，否则 CI 会把慢臂一起收进来。
"""
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SRC = (REPO / "scripts" / "ci_local.py").read_text(encoding="utf-8")


class EngineSuiteWiringTest(unittest.TestCase):
    def test_ci_runs_the_engine_suite_as_a_blocking_step(self):
        self.assertIn("tests/engine", SRC)
        self.assertIn('"not slow"', SRC)

    def test_the_engine_suite_actually_collects_under_pytest(self):
        p = subprocess.run([sys.executable, "-B", "-X", "utf8", "-m", "pytest",
                            "tests/engine", "-m", "not slow", "--collect-only", "-q",
                            "--no-header"], cwd=str(REPO), capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=900)
        self.assertEqual(p.returncode, 0, p.stdout[-400:] + p.stderr[-400:])
        self.assertRegex(p.stdout, r"\d+ tests? collected", p.stdout[-300:])


if __name__ == "__main__":
    unittest.main()
