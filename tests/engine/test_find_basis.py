# -*- coding: utf-8 -*-
"""find_basis.py（依据线索查询）行为测试。

沿用本包两条既有教训：

1. 断言只用**合成语料**（helpers.make_kb，内容带"测试专用"），不拿知识库转录文本当标准答案——
   网络转录本身可能有误，把它固化成断言等于给错误上锁。
2. 必须先证明"空库返回 0 命中"，否则匹配串写错也会永远绿。

find_basis 是查询不是门禁：退出码只区分根目录缺失(3)与正常完成(0)，命中 0 条同样返回 0，
但是否命中必须写在 stdout 状态行里，不能靠返回码表达"通过"。
"""
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from auditengine import lib as lib  # noqa: E402
from auditengine import basis as fb  # noqa: E402
from helpers import make_kb        # noqa: E402


class FindBasisTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.kb = make_kb(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def reports(self):
        return sorted((self.root / "_系统" / "日志").glob("查询_依据_*.md"))

    def test_empty_kb_hits_nothing(self):
        """空知识库必须 0 命中——匹配串写错时本用例先红。"""
        empty = self.root.parent / "空库"
        empty.mkdir(exist_ok=True)
        rc, hits = fb.query(self.root, "测试专用", kb_root=empty)
        self.assertEqual(rc, 0)
        self.assertEqual(hits, 0, "空库里不该有任何命中")

    def test_keyword_hits(self):
        rc, hits = fb.query(self.root, "测试专用法规甲")
        self.assertEqual(rc, 0)
        self.assertGreaterEqual(hits, 1)

    def test_report_never_contains_statute_text(self):
        """技能不内置法条原文：条文行不得出现在查询报告里，但法规名与文号必须给。"""
        rc, hits = fb.query(self.root, "测试专用主题")
        self.assertGreaterEqual(hits, 1)
        text = self.reports()[-1].read_text(encoding="utf-8")
        self.assertNotIn("测试专用条文原文", text, "报告里出现条文原文，违反不内置法条原文")
        self.assertNotIn("认定摘录原文", text, "案例/依据表里的转载叙述不得回传")
        self.assertIn("测试专用办法", text, "应给出法规名定位")
        self.assertIn("测发〔2020〕1号", text, "应给出文号")

    def test_report_paths_exist(self):
        """报告里每个 .md/.csv 出处都必须真实可达，否则线索等于断链。"""
        fb.query(self.root, "测试专用")
        rep = self.reports()[-1]
        checked = 0
        for line in rep.read_text(encoding="utf-8").splitlines():
            for tok in line.replace("`", " ").split():
                if tok.endswith((".md", ".csv")):
                    checked += 1
                    self.assertTrue((self.kb / tok).exists(), f"出处不可达: {tok}")
        self.assertGreater(checked, 0, "报告里一个出处路径都没有，本用例等于没测")

    def test_stdout_is_ascii_status_line(self):
        rc, hits = fb.query(self.root, "测试专用")
        line = fb.status_line(hits, "all", 1)
        self.assertTrue(line.isascii(), f"stdout 状态行必须全 ASCII：{line}")
        self.assertIn(f"hits={hits}", line)

    def test_root_missing_and_kb_path_wrong_are_two_different_codes(self):
        """盘没挂载（3）与 --kb 路径写错（4）必须分开报。

        以前两者都抛 KbNotFound、一律回 3，使用者看到 3 就去插盘，
        其实只是自己把知识库目录名打错了。
        """
        from auditengine import lib as lib
        with self.assertRaises(lib.RootMissing):
            fb.query(self.root / "不存在", "测试专用")
        rc = fb.main(["--root", str(self.root / "不存在"), "--kw", "测试专用"])
        self.assertEqual(rc, 3)
        with self.assertRaises(fb.KbNotFound):
            fb.query(self.root, "测试专用", kb_root=self.root / "没有这个库")
        rc = fb.main(["--root", str(self.root), "--kw", "测试专用",
                      "--kb", str(self.root / "没有这个库")])
        self.assertEqual(rc, 4, "--kb 写错属输入错，该回 4")

    def test_scope_filter(self):
        """scope=wizard 时不得混进案例库的行。"""
        fb.query(self.root, "测试专用", scope="wizard")
        text = self.reports()[-1].read_text(encoding="utf-8")
        self.assertNotIn("案例库", text)
        self.assertIn("测试专用主题", text)


if __name__ == "__main__":
    unittest.main()
