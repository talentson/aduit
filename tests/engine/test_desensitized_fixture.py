# -*- coding: utf-8 -*-
"""M6-C2：真案脱敏副本升成常驻判据（N104 的收口动作）。

副本在 `tests/engine/fixtures/case_desensitized/`，由
`scripts/make_desensitized_fixture.py` 从真实业务根确定性生成。判据四件事：

1. 副本里不许残留真地名/真项目关键词；
2. 表头与 `lib.*_HEADER` 严丝合缝，编号仍是项目内作用域；
3. 真案的三条硬形状（跨项目重号、空链接列、金额写文本）必须至少有三种；
4. `engine dual-run` 在副本上 rc=0、五层全 0 项——真案那一臂从此每次提交都跑。

第 5 条是生成器的幂等自检：`--check` 只读清单，不依赖真业务根，干净检出也能跑；
如果本机挂着真业务根，再加跑一次 `--rebuild-check`（逐字节重建比对）。
"""
from __future__ import annotations

import csv
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "case_desensitized"
REAL_TOKENS = ("景德镇", "雨污分流", "PPP")

sys.path.insert(0, str(REPO))
from auditengine import dualrun, lib  # noqa: E402


def _read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def _cases() -> list[Path]:
    return sorted(p for p in FIXTURE.iterdir()
                  if p.is_dir() and p.name[:4].isdigit() and "_" in p.name)


class DesensitizedFixtureTest(unittest.TestCase):
    def test_fixture_contains_no_real_place_or_unit_names(self):
        self.assertTrue(FIXTURE.is_dir(), f"夹具目录不存在：{FIXTURE}")
        hits = []
        for path in sorted(FIXTURE.rglob("*.csv")):
            text = path.read_text(encoding="utf-8-sig")
            for token in REAL_TOKENS:
                if token in text:
                    hits.append(f"{path.relative_to(FIXTURE)}: {token}")
        self.assertEqual(hits, [], "脱敏副本里还留着真案身份信息：" + "；".join(hits))

    def test_fixture_shape_matches_the_contract(self):
        cases = _cases()
        self.assertEqual(len(cases), 3, f"应有 3 个案目录：{cases}")
        expected = {
            "项目台账.csv": lib.PROJECT_HEADER,
            "事项清单.csv": lib.ITEM_HEADER,
            "问题台账.csv": lib.ISSUE_HEADER,
            "证据台账.csv": lib.EVIDENCE_HEADER,
        }
        for name, header in expected.items():
            path = FIXTURE / "_系统" / name if name == "项目台账.csv" else cases[0] / name
            with path.open(encoding="utf-8-sig", newline="") as fh:
                self.assertEqual(next(csv.reader(fh)), header, f"{name} 表头不符")
        for case in cases:
            for name in ("事项清单.csv", "问题台账.csv", "证据台账.csv"):
                with (case / name).open(encoding="utf-8-sig", newline="") as fh:
                    self.assertEqual(next(csv.reader(fh)), expected[name], f"{case.name}/{name} 表头不符")
        dict_dir = FIXTURE / lib.DICT_DIR
        for name, header in (("事项字典_本局口径.csv", lib.ITEM_DICT_HEADER),
                             ("类别登记.csv", lib.CATEGORY_HEADER),
                             ("辅助词表.csv", lib.AUX_HEADER)):
            with (dict_dir / name).open(encoding="utf-8-sig", newline="") as fh:
                self.assertEqual(next(csv.reader(fh)), header, f"{name} 表头不符")
        # 编号没有被改名：跨项目 SX-001 至少出现两次，说明作用域仍是项目内。
        sx = [r["事项编号"] for c in cases for r in _read(c / "事项清单.csv")]
        self.assertGreaterEqual(sx.count("SX-001"), 2, f"事项编号被改坏了：{sx[:10]}")

    def test_fixture_keeps_the_three_hard_shapes(self):
        cases = _cases()
        seen = {"cross_project_ids": False, "empty_links": False, "amount_as_text": False,
                "multi_version_dict": False}
        for name, col in (("事项清单.csv", "事项编号"),
                          ("问题台账.csv", "问题编号"),
                          ("证据台账.csv", "证据编号")):
            buckets: dict[str, set[str]] = {}
            for case in cases:
                for row in _read(case / name):
                    code = row.get(col, "")
                    if code:
                        buckets.setdefault(code, set()).add(case.name)
            if any(len(owners) > 1 for owners in buckets.values()):
                seen["cross_project_ids"] = True
        for case in cases:
            seen["empty_links"] |= any(not r.get("来源事项") for r in _read(case / "问题台账.csv"))
            seen["empty_links"] |= any(not r.get("问题编号") for r in _read(case / "证据台账.csv"))
            for row in _read(case / "问题台账.csv"):
                amount = row.get("涉及金额", "")
                if amount and not amount.replace(".", "", 1).isdigit():
                    seen["amount_as_text"] = True
        seen["multi_version_dict"] = len(list((FIXTURE / lib.DICT_DIR).glob(lib.ITEM_DICT_GLOB))) > 1
        self.assertGreaterEqual(sum(seen.values()), 3, f"真案形状不足三种：{seen}")

    def test_dual_run_over_the_fixture_is_clean(self):
        with tempfile.TemporaryDirectory(prefix="dualrun_fixture_") as tmp:
            rc, payload = dualrun.run(FIXTURE, work=Path(tmp))
        self.assertEqual(rc, 0, f"dual-run 不为 0：{payload}")
        counts = payload["counts"]
        for key in dualrun.LAYER_KEYS:
            self.assertEqual(counts[key], 0, f"{key} 不为 0：{counts}")
        self.assertEqual(payload["source_write"], 0)
        self.assertEqual(len(payload["cases"]), 3)
        # 正控制：如果副本里没有跨项目重号，上面的 rc=0 可能只是空数据白跑。
        sx = [r["事项编号"] for c in _cases() for r in _read(c / "事项清单.csv")]
        self.assertGreaterEqual(sx.count("SX-001"), 2, "正控制失败：副本没有跨项目重号")

    def test_fixture_is_idempotent_against_the_generator(self):
        script = REPO / "scripts" / "make_desensitized_fixture.py"
        p = subprocess.run([sys.executable, "-B", "-X", "utf8", str(script), "--check"],
                           cwd=str(REPO), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=300)
        self.assertEqual(p.returncode, 0, p.stdout[-400:] + p.stderr[-400:])
        self.assertIn("fixture check ok", p.stdout)
        if not Path(lib.DEFAULT_ROOT).is_dir():
            self.skipTest(f"本机没有业务根 {lib.DEFAULT_ROOT}；只跑了清单校验")
        p = subprocess.run([sys.executable, "-B", "-X", "utf8", str(script),
                            "--check", "--rebuild-check"],
                           cwd=str(REPO), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=600)
        self.assertEqual(p.returncode, 0, p.stdout[-400:] + p.stderr[-400:])
        self.assertIn("fixture rebuild identical", p.stdout)


if __name__ == "__main__":
    unittest.main()
