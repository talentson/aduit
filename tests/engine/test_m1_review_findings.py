"""重构 M1 复核挣出来的两条用例（`docs/KNOWN_GAPS.md` N99）。

`auditengine/bootstrap.py` 的 `seed_official_templates()` 原本的形状是
`if not OFFICIAL_TEMPLATE_DIR.is_dir(): return []` —— rc 0、无报错、官方骨架一份都没播种，
随后 `render` 静默退回 `_系统\\内置兜底版式.md`，出文照样"成功"而版式已不是官方件。
这与 `audit-standards/references/workflow-gates.md` 记的 `STAGE_NO_GATE` 旧病同形
（"此前静默返回空表，退出码 0 会被读成'可以通过'，属假通过"）。

三条用例各管一件事，缺一条这个闸门就不成立：
  1. 反例 A：源目录不存在 ⇒ 必须抛错（旧代码在这里返回空表，会绿）。
  2. 反例 B：源目录存在但是空目录 ⇒ 也必须抛错（"目录在=有模板"是想当然）。
  3. 正例：真源目录 ⇒ 必须真的播满 28 份。没有这条，前两条只是在证明"这函数见谁都抛"，
     而下一个人会因为它在良性输入上误红而把它拆掉。
"""
import tempfile
import unittest
from pathlib import Path

from auditengine import bootstrap as bs

# 28 = 实测：`ls C:/Users/admin/.qoder-cn/skills/audit-standards/templates/*.docx | wc -l`
OFFICIAL_TEMPLATE_COUNT = 28


class SeedOfficialTemplatesLoudFailureTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self._orig = bs.OFFICIAL_TEMPLATE_DIR

    def tearDown(self):
        bs.OFFICIAL_TEMPLATE_DIR = self._orig

    def _point_at(self, path):
        bs.OFFICIAL_TEMPLATE_DIR = Path(path)

    def test_missing_source_dir_raises_instead_of_seeding_nothing(self):
        """反例 A：把源目录指到一个不存在的路径。"""
        missing = self.root / "no-such-template-dir"
        self.assertFalse(missing.exists(), "前提：这条用例的输入目录必须真的不存在")
        self._point_at(missing)
        with self.assertRaises(RuntimeError) as ctx:
            bs.seed_official_templates(self.root)
        # 报错必须点名到那个路径，否则"抛了"不等于"抛得有用"（排查时还要重新猜）。
        self.assertIn(str(missing), str(ctx.exception))

    def test_empty_source_dir_raises_too(self):
        """反例 B：目录存在但一份 .docx 也没有 —— 空目录不等于没有官方模板。"""
        empty = self.root / "empty-template-dir"
        empty.mkdir(parents=True)
        self._point_at(empty)
        with self.assertRaises(RuntimeError):
            bs.seed_official_templates(self.root)

    def test_real_source_seeds_all_official_templates(self):
        """正例：真技能模板目录 ⇒ 28 份全部落进 `_系统\\模板\\`。"""
        seeded = bs.seed_official_templates(self.root)
        dst = self.root / "_系统" / "模板"
        self.assertEqual(len(seeded), OFFICIAL_TEMPLATE_COUNT,
                         f"首次播种应该播满 {OFFICIAL_TEMPLATE_COUNT} 份官方骨架，"
                         f"实得 {len(seeded)}")
        self.assertEqual(len(list(dst.glob("*.docx"))), OFFICIAL_TEMPLATE_COUNT)

    def test_existing_files_are_never_overwritten(self):
        """"已存在一律不覆盖"是硬要求：机关自修订的那份才是出文依据。"""
        dst = self.root / "_系统" / "模板"
        dst.mkdir(parents=True)
        keep = dst / "审计报告.docx"
        keep.write_bytes(b"ORGAN-OWNED-REVISION")
        seeded = bs.seed_official_templates(self.root)
        self.assertEqual(keep.read_bytes(), b"ORGAN-OWNED-REVISION",
                         "自修订模板被官方件覆盖了")
        self.assertNotIn("审计报告.docx", seeded,
                         "已存在的件不该出现在「新播入」名单里")


class RuffExemptionShrinkOnlyTest(unittest.TestCase):
    """豁免清单只许缩短、不许新增（重构计划里点名的那条常驻用例）。

    基线取自 M1 复核实测的直方图：`auditengine` 47 条 / `tests/engine` 160 条，
    去重后的规则码就是下面两个集合。任何人往这里加一个新码，本用例即红 ——
    那意味着他开始用「豁免」当「绕过」的替身，而 M1 之后这些文件每天都在被改动，
    清单只会随着镜像退场（M6）而变短。
    """

    BASELINE = {
        "auditengine/*": {"B007", "C401", "C404", "C416", "C420", "E401",
                          "F841", "I001", "UP009", "UP031"},
        "tests/engine/*": {"C416", "C420", "E401", "E741", "F401", "F811",
                           "F841", "I001", "UP009", "UP031", "W605"},
    }

    def _current(self):
        import tomllib
        root = Path(__file__).resolve().parents[2]
        with open(root / "pyproject.toml", "rb") as fh:
            cfg = tomllib.load(fh)
        return cfg["tool"]["ruff"]["lint"]["per-file-ignores"]

    def test_no_new_rule_codes_are_exempted(self):
        cur = self._current()
        for pattern, allowed in self.BASELINE.items():
            now = set(cur.get(pattern, []))
            extra = now - allowed
            self.assertEqual(
                extra, set(),
                f"{pattern} 新增了不在 M1 基线里的豁免码 {sorted(extra)} —— "
                "豁免必须以「逐字镜像」为限，新债要么修代码要么登记进 KNOWN_GAPS",
            )

    def test_patterns_exist_so_the_list_is_not_silently_dropped(self):
        """反向牙：清单被整段删掉时也必须红。

        没有这条，上一条在「有人直接删掉 per-file-ignores 里的两行」时会变绿
        —— 而那时 pre-commit 的 --fix 钩子会当场改写 98 处，把逐字判据炸掉。
        """
        cur = self._current()
        for pattern in self.BASELINE:
            self.assertIn(pattern, cur, f"{pattern} 的豁免整段消失，逐字镜像判据不再成立")
            self.assertGreater(len(cur[pattern]), 0, f"{pattern} 变成了空清单却仍写着")


class ReportErrorDefaultRootGuardTest(unittest.TestCase):
    """涉密业务盘保护的**非恒绿**版本（M1 复核新增）。

    镜像文件 `test_exit_codes.py:100` 那条用的是
    `before = {…} if log.is_dir() else set()` —— 在没有 `D:\\审计业务` 的机器/CI 上
    `before` 与 `after` 都是空集，断言恒真。那是本仓已经命名过的形状
    （KNOWN_GAPS N85：结构上必定为空的输入 ⇒ 永远 "OK" 而什么都没判）。

    本类不依赖真实业务盘：把 `lib.DEFAULT_ROOT` 挂到一个**可写**的伪根上，于是
    - 负臂：给了不存在的 `--root` ⇒ 伪根里必须一个文件都不长；
    - 正臂（可达性证明）：不给 root ⇒ 伪根**必须**长出文件。
      没有正臂，负臂的"零"可能只是"这个目录谁都写不到"，等于没判。
    两条合起来才是"回退只发生在调用方没指根时"这条规则的闸门。
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.pseudo_default = base / "pseudo_default"
        self.pseudo_log = self.pseudo_default / "_系统" / "日志"
        self.pseudo_log.mkdir(parents=True)
        self.gone = base / "no-such-root"
        self.assertFalse(self.gone.exists(), "前提：这条臂要模拟一个不存在的 cli_root")
        from auditengine import lib
        self.lib = lib
        self._orig_default = lib.DEFAULT_ROOT
        lib.DEFAULT_ROOT = str(self.pseudo_default)
        self.addCleanup(setattr, lib, "DEFAULT_ROOT", self._orig_default)

    def _names(self):
        return sorted(p.name for p in self.pseudo_log.glob("error_*.txt"))

    def test_nonexistent_cli_root_never_falls_back_to_default_root(self):
        before = self._names()
        path = self.lib.report_error(ValueError("双路无关的诊断内容甲"), str(self.gone))
        after = self._names()
        self.assertEqual(after, before,
                         "给了不存在的 --root，诊断却落进了（伪）业务根：%s" % (
                             "; ".join(sorted(set(after) - set(before)))))
        # 见证：诊断确实产生了，只是落在临时兜底目录，不是被咽掉了
        self.assertTrue(Path(path).exists(), "诊断文件本身都没写出来，上一条断言是空判")
        self.assertNotIn(str(self.pseudo_default), str(path))

    def test_default_root_is_reachable_when_no_root_is_given(self):
        """正臂：不给 root ⇒ 必须写到 DEFAULT_ROOT 下，否则负臂的"零"没有意义。"""
        before = self._names()
        path = self.lib.report_error(ValueError("双路无关的诊断内容乙"), None)
        after = self._names()
        self.assertEqual(len(after), len(before) + 1,
                         "不给 root 时诊断没有落进 DEFAULT_ROOT，本类的伪根不成立")
        self.assertTrue(str(path).startswith(str(self.pseudo_default)), str(path))


if __name__ == "__main__":
    unittest.main(verbosity=2)
