# -*- coding: utf-8 -*-
"""技能文档自己印出来的文件名，必须被对应门禁认出来（或明确不该被认出来）。

真实盘上栽过两次同一类坑：项目照官式命名下了《经济责任审计通知书》、写了
《审计事项移送处理书》，门禁按前缀 glob 认不出——一边报 NOTICE_MISSING 拦人，
一边把已写的移送文书当不存在。修完那两处，缺的正是这条一般化检查：
五个阶段技能的产出物表格写着"文件放这儿、叫这名"，而门禁那侧是一组 glob。
现在两头对：名字从 SKILL.md 里抓（不手抄清单），认不认由脚本判，不由文档自称。
"""
import re
import sys
import tempfile
import unittest
from pathlib import Path

SKILLS = Path(r"C:\Users\admin\.qoder-cn\skills")
from auditengine import bootstrap as bs  # noqa: E402
from auditengine import gates as cp  # noqa: E402
from auditengine import ledger as ld  # noqa: E402
from helpers import _write  # noqa: E402

CODE = "2026-001"
PATH_RE = re.compile(r"`((?:0[2-6])_[^`]*?\.md)`")


def _proj_dir(root, code):
    from auditengine import lib as lib
    return lib.project_dir(root, code)


# 值含义：该 stem 写出来后必须被哪些识别面认出来；"none"＝没有任何门禁认它
# （只作归档或人工查看），"not_notice"／"not_decision"＝必须不被误认。
EXPECT = {
    "审计实施方案": ("plan",),
    "审前调查了解记录": ("survey",),
    "审计通知书": ("notice",),
    "提供资料通知书": ("not_notice", "prep_exists"),
    "被审计单位承诺书": ("commitment",),
    "审计报告征求意见稿": ("draft",),
    "被审计单位反馈意见": ("feedback", "not_formal"),
    "反馈意见采纳说明": ("adoption", "not_formal"),
    "审计报告": ("formal",),
    "审计决定书": ("decision",),
    "审计处罚决定书": ("penalty", "not_decision"),
    "移送处理书": ("transfer",),
    "卷内文件目录": ("catalog",),
    "结项小结": ("closeout",),
    "整改结果报告": ("rectify",),
    "审计事项参照表": ("none",),
    "资料交接台账": ("none",),
    "证据目录": ("none",),
    "整改要求": ("none",),
    "质量自查": ("none",),
    "审计专报": ("none",),
    "审计要情": ("none",),
    "DG-###_事项名称": ("draft_file",),
}


def _face(kind, root, code):
    proj = _proj_dir(root, code)
    if kind == "plan":
        return [p.name for p in proj.glob("02_准备/审计实施方案*.md")]
    if kind == "survey":
        return [p.name for p in proj.glob("02_准备/审前调查*.md")]
    if kind in ("notice", "not_notice"):
        return [p.name for p in cp._notice_files(root, code)]
    if kind == "commitment":
        return [p.name for p in proj.glob("02_准备/*承诺书*.md")]
    if kind == "draft":
        return [p.name for p in cp._draft_files(root, code)]
    if kind == "formal":
        return [p.name for p in cp._formal_files(root, code)]
    if kind in ("decision", "not_decision"):
        return [p.name for p in cp._decision_files(root, code)]
    if kind == "penalty":
        return [p.name for p in cp._penalty_files(root, code)]
    if kind == "transfer":
        return [p.name for p in cp._transfer_files(root, code)]
    if kind == "feedback":
        return [p.name for p in proj.glob("04_报告/*反馈意见*.md")]
    if kind == "adoption":
        return [p.name for p in proj.glob("04_报告/*采纳说明*.md")]
    if kind == "not_formal":
        return [p.name for p in cp._formal_files(root, code)]
    if kind == "catalog":
        p = proj / "06_归档" / "卷内文件目录.md"
        return [p.name] if p.is_file() else []
    if kind == "closeout":
        return [p.name for p in proj.glob("06_归档/结项小结*.md")]
    if kind == "rectify":
        return [p.name for p in cp._rectify_report_files(root, code)]
    if kind == "prep_exists":
        p = proj / "02_准备" / "提供资料通知书.md"
        return [p.name] if p.is_file() else []
    if kind == "draft_file":
        return [p.name for p in proj.glob("03_实施/底稿/DG-001_*.md")]
    return []


class DocNamedFilesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc_names = {}
        for skill in sorted(SKILLS.glob("audit-*")):
            md = skill / "SKILL.md"
            if md.is_file():
                for rel in PATH_RE.findall(md.read_text(encoding="utf-8", errors="replace")):
                    stem = Path(rel.replace("\\", "/")).stem
                    cls.doc_names.setdefault(stem, rel)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        bs.bootstrap_root(self.root)
        self.proj = bs.ensure_project(self.root, CODE, "某某局", "预算执行审计")

    def test_names_are_scraped_not_copied(self):
        """本契约的名单来自文档抓取，抓太少就说明正则与表格写法脱节。"""
        self.assertGreaterEqual(len(self.doc_names), 20,
                                "只抓到 %d 个产出物文件名：%s" % (
                                    len(self.doc_names), "|".join(sorted(self.doc_names))))

    def test_every_named_artifact_is_recognised_or_excluded(self):
        unlisted = sorted(set(self.doc_names) - set(EXPECT))
        self.assertEqual(unlisted, [],
                         "技能新增了产出物却没交代它该被哪个门禁认出：" + "|".join(unlisted))
        for stem in sorted(self.doc_names):
            rel = self.doc_names[stem].replace("\\", "/")
            if stem == "DG-###_事项名称":
                rel = "03_实施/底稿/DG-001_测试事项.md"      # 占位号按文档口径代入
            name = Path(rel).name
            _write(self.proj / rel, "---\n正文\n---\n内容\n")
            for kind in EXPECT[stem]:
                got = _face(kind, self.root, CODE)
                if kind.startswith("not_"):
                    self.assertNotIn(name, got, "%s 被 %s 误认了" % (name, kind))
                elif kind == "none":
                    continue
                else:
                    self.assertIn(name, got,
                                  "技能让你写 `%s`，但识别面 %s 没认出来：%s"
                                  % (self.doc_names[stem], kind, got))

    def test_writing_only_the_unchecked_documents_invents_no_missing_code(self):
        """写"没有门禁认"的那几份文书，不该新增任何缺项判定。

        认名字的另一半危险是把非必查文书当必查项——一旦如此，使用者照文档写完
        还是被阻断，就会开始无视门禁。空骨架本来就报 PLAN／NOTICE／COMMITMENT 等，
        所以判据是"码集合不许变大"，不是"码集合为空"。
        """
        base = {f.code for f in cp.run_all(self.root, CODE)}
        unchecked = [s for s, kinds in EXPECT.items()
                     if kinds == ("none",) and s in self.doc_names]
        self.assertGreaterEqual(len(unchecked), 5,
                                "EXPECT 里标 none 的产出物太少，本用例失去对象：%s"
                                % "|".join(unchecked))
        for stem in unchecked:
            _write(self.proj / self.doc_names[stem].replace("\\", "/"),
                   "---\n正文\n---\n内容\n")
        after = {f.code for f in cp.run_all(self.root, CODE)}
        new = sorted(after - base)
        self.assertEqual(new, [],
                         "写了非必查文书反而多出缺项判定：" + "|".join(new))
        # 反过来：refs 里指到的这些文件确实存在，脚本也没把它们当成别的文书
        refs = {f.ref for f in cp.run_all(self.root, CODE)}
        for stem in unchecked:
            self.assertNotIn(stem, " ".join(refs),
                             "非必查文书 %s 被某条文氏指向，说明它被当成了必查项" % stem)


if __name__ == "__main__":
    unittest.main(verbosity=2)
