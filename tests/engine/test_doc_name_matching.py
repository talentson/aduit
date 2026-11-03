# -*- coding: utf-8 -*-
"""文件名认法与官方题名的兼容契约。

起因：门禁原先按前缀 glob 认文件（`审计通知书*.md`、`审计报告*.md`、`移送处理书*.md`），
而署里的官方题名恰恰带前缀限定语——"经济责任审计通知书""审计事项移送处理书"
"经济责任审计报告征求意见稿"。后果一头是漏检（经责稿子的发出日期与反馈期没人查），
一头是误拦（照官式写了移送书仍报缺移送对象）。

这里不手写名单：文书名一律从随包发布的骨架文件名取，新增一份官式骨架就自动进契约。
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditengine import gates as cp  # noqa: E402
from helpers import make_root     # noqa: E402

STEMS = sorted(p.stem for p in
               Path(r"C:\Users\admin\.qoder-cn\skills\audit-standards\templates").glob("*.docx"))


class NameMatchingTest(unittest.TestCase):
    def setUp(self):
        self.root, self.proj = make_root(self)
        self._make = None

    def _write_all(self, names):
        for stage_dir, name in names:
            d = self.proj / stage_dir
            d.mkdir(parents=True, exist_ok=True)
            (d / (name + ".md")).write_text("---\n文书类型: %s\n---\n正文\n" % name,
                                            encoding="utf-8")

    def test_notice_family_covers_every_official_notice_title(self):
        # 通知书这一族按后缀取，不手写名单：审计通知书、经济责任审计通知书、
        # 自然资源资产离任审计通知书、专项审计调查通知书。
        # "专项审计调查通知书"里不含连写的"审计通知书"，所以只按一个词组 glob 会漏掉它。
        notices = [s for s in STEMS
                   if s.endswith("审计通知书") or s.endswith("审计调查通知书")]
        self.assertEqual(len(notices), 4, str(notices))
        self.assertIn("专项审计调查通知书", notices)
        self._write_all([("02_准备", n) for n in notices])
        got = [p.stem for p in cp._notice_files(self.root, "2026-001")]
        self.assertEqual(sorted(got), sorted(notices), "有官方通知书题名没被认成通知书")

    def test_other_notice_shaped_documents_are_not_the_audit_notice(self):
        """听证会通知书、协助查询通知书、提供资料通知书都不算进点通知书。

        放宽成"名里带通知书"就会让它们顶掉 NOTICE_MISSING——进点前三日送达这条
        法定程序检查从此形同虚设。
        """
        others = [s for s in STEMS if s.endswith("通知书")
                  and not (s.endswith("审计通知书") or s.endswith("审计调查通知书"))]
        self.assertGreaterEqual(len(others), 3, str(others))
        self._write_all([("02_准备", n) for n in others] + [("02_准备", "提供资料通知书")])
        self.assertEqual(cp._notice_files(self.root, "2026-001"), [],
                         "非进点通知书的文件被当成通知书，送达时限检查被绕过")

    def test_draft_family_covers_every_official_draft_title(self):
        drafts = [s for s in STEMS if "征求意见稿" in s]
        self.assertGreaterEqual(len(drafts), 2, str(drafts))
        self._write_all([("04_报告", n) for n in drafts])
        got = [p.stem for p in cp._draft_files(self.root, "2026-001")]
        self.assertEqual(sorted(got), sorted(drafts))

    def test_formal_family_matches_report_titles_and_excludes_siblings(self):
        reports = [s for s in STEMS
                   if ("报告" in s or "离任审计意见" in s) and "征求" not in s
                   and "未在审计报告中反映" not in s]
        self.assertIn("经济责任审计报告", reports)
        self.assertIn("自然资源资产离任审计意见", reports)
        extras = ["未在审计报告中反映的问题清单", "被审计单位反馈意见", "反馈意见采纳说明"]
        self._write_all([("04_报告", n) for n in reports + extras])
        got = [p.stem for p in cp._formal_files(self.root, "2026-001")]
        self.assertEqual(sorted(got), sorted(reports), "正式报告认多了或认少了：" + str(got))

    def test_decision_and_transfer_families(self):
        decisions = [s for s in STEMS if s.endswith("审计决定书")]
        transfers = [s for s in STEMS if "移送处理书" in s]
        self.assertTrue(decisions and transfers, "骨架里没有决定书/移送书，本用例失去对象")
        self._write_all([("04_报告", n) for n in decisions + transfers])
        self.assertEqual(sorted(p.stem for p in cp._decision_files(self.root, "2026-001")),
                         sorted(decisions))
        self.assertEqual(sorted(p.stem for p in cp._transfer_files(self.root, "2026-001")),
                         sorted(transfers))

    def test_transfer_official_title_is_matched(self):
        """移送处理书的官方题名带"审计事项"前缀，必须被认成移送文书。"""
        self._write_all([("04_报告", "移送处理书")])
        self.assertEqual(len(cp._transfer_files(self.root, "2026-001")), 1)
        self._write_all([("04_报告", "审计事项移送处理书")])
        self.assertEqual(
            sorted(p.stem for p in cp._transfer_files(self.root, "2026-001")),
            ["审计事项移送处理书", "移送处理书"])


class ArchiveCatalogNameFormTest(unittest.TestCase):
    """卷内目录"文件名称"一栏要写含扩展名的实际文件名——排练量出来的口径。

    实现是按 `xxx.扩展名` 正则从目录里抠名字再 rglob 找文件；技能原先只说"写文件名称"，
    照字面写"审计取证单影印"就会被判成"归档目录里有目录之外的文件"，一条一条报回来，
    看着像门禁坏，其实是格式没写对。这里把两种写法都钉住，防止哪天放宽成猜前缀。
    """

    HEAD = ("# 卷内文件目录\n\n| 序号 | 文件名称 | 形成日期 | 份数 | 页数 | 备注 |\n"
            "|---|---|---|---|---|---|\n")
    FILES = ["质量自查.md", "审计取证单影印.pdf", "银行回单.jpg"]

    def _build(self, with_ext):
        root, proj = make_root(self)
        arch = proj / "06_归档"
        arch.mkdir(parents=True, exist_ok=True)
        for f in self.FILES:
            (arch / f).write_text("x", encoding="utf-8")
        rows = []
        for i, f in enumerate(self.FILES, 1):
            name = f if with_ext else f.rsplit(".", 1)[0]
            rows.append("| %d | %s | 2026-11-05 | 1 | 3 | 无 |" % (i, name))
        (arch / "卷内文件目录.md").write_text(self.HEAD + "\n".join(rows) + "\n",
                                             encoding="utf-8")
        return root, [f for f in cp.run_stage_gates(root, "2026-001", "归档")
                      if f.code == "ARCHIVE_MISMATCH"]

    def test_catalog_with_extensions_is_clean(self):
        _root, hits = self._build(True)
        self.assertEqual([h.ref for h in hits], [], str([h.message for h in hits]))

    def test_catalog_without_extensions_is_reported_with_actionable_fix(self):
        _root, hits = self._build(False)
        self.assertEqual(sorted(h.ref for h in hits), sorted(self.FILES),
                         "少写扩展名时每一样都该报回来：" + str([h.ref for h in hits]))
        self.assertTrue(all("扩展名" in h.fix for h in hits),
                        "报错没告诉使用者该怎么写：" + str([h.fix for h in hits]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
