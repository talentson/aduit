# -*- coding: utf-8 -*-
"""官方公文类模板与公文要素落位的回归测试。

两条约定沿用本包教训：断言只看结构与顺序，不拿模板里的示例文字当答案；
每条"应当不发生"的断言都要有可达路径，否则是假门禁。
"""
import sys
import tempfile
import unittest
from pathlib import Path

from auditengine import bootstrap as bs
from auditengine import doc_contract as cs
import docx as dd
from auditengine import render as rd
from auditengine import OFFICIAL_TEMPLATE_DIR

TICK = chr(96)
OFFICIAL = [
    "审计通知书", "经济责任审计通知书", "自然资源资产离任审计通知书", "专项审计调查通知书",
    "协助查询单位账户通知书", "协助查询单位个人存款通知书", "封存通知书", "审计报告",
    "经济责任审计报告", "经济责任审计结果报告", "自然资源资产离任审计意见", "专项审计调查报告",
    "审计报告征求意见稿", "经济责任审计报告征求意见稿", "审计决定书", "移送处理书",
    "审计处罚决定书", "审计听证告知书", "审计听证会通知书",
]
# 官方公文要素顺序（附件2 实测）：红头 → 文书名 → 发文字号 → 标题 → 主送 → 正文 →
# 署名+日期 → 抄送 → 印发
MD = """---
文书类型: %s
发文机关: 某某市审计局
发文字号: 某审资通〔2026〕1号
主送单位: 某某局
落款单位: 某某市审计局
成文日期: 2026-10-28
抄送: 市财政局
印发日期: 2026-10-28
---
# 某某市审计局关于某某项目审计的通知

根据《中华人民共和国审计法》的规定，我局派出审计组开展审计。

审计组由我局人员组成，组长由某某担任。
"""


def build_root():
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    bs.bootstrap_root(root)
    return root, tmp


class OfficialTemplateInventoryTest(unittest.TestCase):
    """官方骨架的**来源**必须是包内 `auditengine/resources/templates/`。

    M6-A1 之前这两条用例读的是 `cs.SKILLS_DIR / "audit-standards" / "templates"`，
    也就是这台机器的技能目录 —— 于是"N99 结案"这句话是空的：换一个没有技能目录的
    机器/CI，这两条必红，而它们验的本来已经不是包里的资源。现在两条都从包里取，
    并且各自钉住"取到的份数 == 28"：资源一旦再被搬走，这里读到 0 份 ⇒ 红，
    而不是静默换回技能目录那种"只有本机成立"的断言。
    """

    def test_all_19_official_form_templates_ship_in_the_package(self):
        shipped = sorted(p.stem for p in OFFICIAL_TEMPLATE_DIR.glob("*.docx"))
        self.assertEqual(len(shipped), 28,
                         "包内官方模板应是 28 份，实得 %d 份（来源 %s）"
                         % (len(shipped), OFFICIAL_TEMPLATE_DIR))
        missing = [n for n in OFFICIAL if n not in shipped]
        self.assertEqual(missing, [], "官方公文类骨架缺失，报告/准备阶段仍无格式可用")

    def test_official_templates_carry_official_page_setup_and_no_watermark(self):
        found = sorted(OFFICIAL_TEMPLATE_DIR.glob("*.docx"))
        self.assertEqual(len(found), 28,
                         "包内官方模板应是 28 份，实得 %d 份（来源 %s）"
                         % (len(found), OFFICIAL_TEMPLATE_DIR))
        for name in OFFICIAL:
            p = OFFICIAL_TEMPLATE_DIR / (name + ".docx")
            doc = dd.Document(str(p))
            sec = doc.sections[0]
            self.assertAlmostEqual(sec.top_margin.cm, 3.5, places=1,
                                   msg="%s 页边距非官方" % name)
            self.assertAlmostEqual(sec.left_margin.cm, 2.8, places=1, msg=name)
        self.assertEqual(cs.check_form_templates(), [],
                         "骨架契约（含水印部件检查）应通过")

    def test_seed_puts_official_templates_into_a_fresh_root(self):
        root, tmp = build_root()
        self.addCleanup(tmp.cleanup)
        seeded = {p.stem for p in (root / "_系统" / "模板").glob("*.docx")}
        self.assertTrue(set(OFFICIAL) <= seeded,
                        sorted(set(OFFICIAL) - seeded))


class OfficialChromeTest(unittest.TestCase):
    def setUp(self):
        self.root, self._tmp = build_root()
        self.addCleanup(self._tmp.cleanup)
        self.proj = bs.ensure_project(self.root, "2026-077", "某某局", "预算执行审计")

    def render(self, text, name="审计通知书"):
        md = self.proj / "02_准备" / (name + ".md")
        md.write_text(text, encoding="utf-8")
        return dd.Document(str(rd.render(md, root=self.root)))

    def test_chrome_lands_in_the_official_order(self):
        doc = self.render(MD % "审计通知书")
        texts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]

        def pos(needle):
            hits = [i for i, t in enumerate(texts) if needle in t]
            self.assertTrue(hits, "缺少公文要素：%s ｜ 实际=%s" % (needle, texts))
            return hits[0]

        self.assertLess(pos("某某市审计局"), pos("某审资通〔2026〕1号"), "红头应在发文字号之前")
        self.assertLess(pos("某审资通〔2026〕1号"), pos("关于某某项目审计的通知"),
                        "发文字号应在标题之前（官方顺序）")
        self.assertLess(pos("关于某某项目审计的通知"), pos("某某局："), "主送应在标题之后")
        self.assertLess(pos("某某局："), pos("根据《中华人民共和国审计法》"), "正文应在主送之后")
        self.assertLess(pos("审计组由我局人员组成"), pos("2026年10月28日"), "落款应在正文之后")
        self.assertLess(pos("2026年10月28日"), pos("抄送：市财政局"), "抄送应在落款之后")
        self.assertIn("2026年10月28日印发", " ".join(texts), "印发日期缺失")
        self.assertFalse([t for t in texts if t.startswith("主送单位")],
                         "主送行只印单位名加冒号，字段名不得进文书")

    def test_chrome_absent_is_fine_for_non_gongwen_docs(self):
        """没给这些字段时不得凭空造行——实施方案一类文书不受影响。"""
        md = self.proj / "02_准备" / "审计实施方案.md"
        md.write_text("---\n文书类型: 审计实施方案\n---\n# 实施方案\n\n正文。\n",
                      encoding="utf-8")
        texts = [p.text.strip() for p in
                 dd.Document(str(rd.render(md, root=self.root))).paragraphs]
        self.assertFalse([t for t in texts if "抄送" in t or "印发" in t], texts)
        # 上两条断言要求"不该出现的行不出现"，先要证明这段 md 真的渲染出了东西：
        # 否则空产物会让上面所有断言空转（假绿）。
        self.assertIn("实施方案", " ".join(texts))
        self.assertIn("正文。", " ".join(texts))

    def test_hand_edited_chrome_line_is_still_reported_by_diff(self):
        """豁免按字段开关：改了 抄送 行必须仍被 diff 抓住，否则豁免吃掉真实改动。"""
        from auditengine import extract as rr
        md = self.proj / "02_准备" / "审计通知书.md"
        md.write_text(MD % "审计通知书", encoding="utf-8")
        out = rd.render(md, root=self.root)
        doc = dd.Document(str(out))
        for para in doc.paragraphs:
            if para.text.strip().startswith("抄送："):
                para.runs[0].text = "抄送：市财政局、市发改委"
                break
        else:
            self.fail("没有抄送行，豁免测试无对象")
        doc.save(str(out))
        counts = rr.diff_counts(rr.diff_with_md(out, md))
        rows = rr.diff_with_md(out, md)
        self.assertEqual(counts.get("only_in_docx", 0) + counts.get("changed", 0), 1,
                         "手改的抄送行没有被 diff 报出来：" + str(rows))
        self.assertTrue(any("抄送" in d[2] for d in rows), str(rows))

    def test_report_stage_docs_use_official_templates(self):
        for name in ("审计报告", "审计决定书", "移送处理书", "审计报告征求意见稿"):
            out = self.render(MD % name, name)
            got = [p.text.strip() for p in out.paragraphs if p.text.strip()]
            self.assertTrue(any("某审资通〔2026〕1号" in g for g in got), name)
            self.assertTrue(any("抄送：市财政局" in g for g in got), name)
            self.assertEqual(out.sections[0].top_margin.cm, dd.Document(
                str(self.root / "_系统" / "模板" / (name + ".docx"))
            ).sections[0].top_margin.cm, "%s 未取官方模板的页面设置" % name)


class RecipientLineDedupTest(unittest.TestCase):
    """主送行只印一次：字段注入与正文自写不叠加，且叠加时豁免要跟着收回去。

    真机踩过的形状：md 正文写了"某某单位："，元数据又填了 主送单位，出文两个主送行。
    """

    def setUp(self):
        self.root, self._tmp = build_root()
        self.addCleanup(self._tmp.cleanup)
        self.proj = bs.ensure_project(self.root, "2026-078", "某某局", "预算执行审计")

    def render(self, text, name="审计通知书"):
        md = self.proj / "02_准备" / (name + ".md")
        md.write_text(text, encoding="utf-8")
        return dd.Document(str(rd.render(md, root=self.root)))

    def test_injected_when_body_does_not_write_it(self):
        texts = [p.text.strip() for p in self.render(MD % "审计通知书").paragraphs]
        self.assertEqual([t for t in texts if t == "某某局："], ["某某局："],
                         "正文没写主送时，渲染器必须补且只补一行")

    def test_not_duplicated_when_body_writes_it(self):
        body = MD % "审计通知书"
        text = body.replace("根据《中华人民共和国审计法》", "某某局：\n\n根据《中华人民共和国审计法》")
        texts = [p.text.strip() for p in self.render(text).paragraphs]
        self.assertEqual([t for t in texts if t == "某某局："], ["某某局："],
                         "主送行重复出现：出文会印两个主送单位")
        # 仍要停在官方顺序上：标题之后、正文之前
        self.assertLess(texts.index("某某市审计局关于某某项目审计的通知"),
                        texts.index("某某局："))
        self.assertLess(texts.index("某某局："),
                        [i for i, t in enumerate(texts) if "根据《中华人民共和国审计法》" in t][0])

    def test_body_written_recipient_is_not_exempted_from_diff(self):
        """正文里自己写的主送行是内容，不是注入物——删掉它 diff 必须报出来。

        对照组：md 正文没写、由元数据注入的那一行仍按注入豁免，否则每次正常出文
        都会被误判成"有差异"，手改保护就废了。
        """
        from auditengine import extract as rr

        def strip_recipient(docx_path):
            doc = dd.Document(str(docx_path))
            for para in doc.paragraphs:
                if para.text.strip() == "某某局：":
                    para._p.getparent().remove(para._p)
                    doc.save(str(docx_path))
                    return True
            return False

        # A：正文写了主送行 → 渲染器不注入 → 这行归正文，删掉必须有差异
        md_a = self.proj / "02_准备" / "审计通知书.md"
        md_a.write_text((MD % "审计通知书").replace(
            "根据《中华人民共和国审计法》", "某某局：\n\n根据《中华人民共和国审计法》"),
            encoding="utf-8")
        out_a = rd.render(md_a, root=self.root)
        self.assertEqual(sum(rr.diff_counts(rr.diff_with_md(out_a, md_a)).values()), 0,
                         "起点：未手改时 diff 必须为空，否则下面的断言不算证明")
        self.assertTrue(strip_recipient(out_a), "产物里没有主送行，删除测试无对象")
        rows = rr.diff_with_md(out_a, md_a)
        self.assertTrue(any("某某局" in d[2] for d in rows),
                        "正文自写的主送行被豁免吃掉了：" + str(rows))

        # B：正文没写、纯注入 → 删掉仍不算差异（豁免按字段开关，这里字段在 md 里不存在）
        md_b = self.proj / "02_准备" / "经济责任审计通知书.md"
        md_b.write_text(MD % "经济责任审计通知书", encoding="utf-8")
        out_b = rd.render(md_b, root=self.root)
        self.assertEqual(sum(rr.diff_counts(rr.diff_with_md(out_b, md_b)).values()), 0, "起点")
        self.assertTrue(strip_recipient(out_b), "注入的主送行没进产物")
        self.assertEqual(sum(rr.diff_counts(rr.diff_with_md(out_b, md_b)).values()), 0,
                         "注入行不该被当成差异，否则正常出文也会报手改")


    def test_duplicate_recipient_added_in_word_is_visible_as_extra_line(self):
        """豁免收回来的用处：Word 里多加一行主送，必须报成"文档里多出的行"。

        旧写法（只要元数据有 主送单位 就豁免这行）会把 docx 两侧的同名行都滤掉，
        差异退化成"md 里有、docx 里没有"，使用者看到的是错的解释。
        """
        from auditengine import extract as rr
        md = self.proj / "02_准备" / "审计通知书.md"
        md.write_text((MD % "审计通知书").replace(
            "根据《中华人民共和国审计法》", "某某局：\n\n根据《中华人民共和国审计法》"),
            encoding="utf-8")
        out = rd.render(md, root=self.root)
        doc = dd.Document(str(out))
        target = [p for p in doc.paragraphs if p.text.strip() == "某某局："]
        self.assertEqual(len(target), 1, "起点：产物里应只有一行主送")
        dup = doc.add_paragraph("某某局：")
        dup._p.addprevious(target[0]._p)  # 位置尽量贴近原文，只测"多一行"这一件事
        doc.save(str(out))
        rows = rr.diff_with_md(out, md)
        counts = rr.diff_counts(rows)
        # difflib 把"1 行变 2 行"当成 replace，docx 侧两行各自报 only_in_docx、
        # md 侧那行报 only_in_md——数量不必恰好是 1，判据是"多出来的行看得见"。
        self.assertGreaterEqual(counts.get("only_in_docx", 0), 1, str(rows))
        self.assertTrue(any(d[0] == "only_in_docx" and "某某局" in d[2] for d in rows), str(rows))


class EveryOfficialFormRendersTest(unittest.TestCase):
    """19 种公文类逐种渲染一遍：只验骨架文件本身，等于没验渲染链路。

    前一轮的 chrome 用例只跑了四种（审计报告、决定书、移送处理书、征求意见稿）。
    剩下十五种从未走过渲染路径——骨架首段结构不同、页面设置不同、或注入行没进
    diff 白名单，都要等到使用者真出文那天才炸。这里一次性覆盖。
    """

    def setUp(self):
        self.root, self._tmp = build_root()
        self.addCleanup(self._tmp.cleanup)
        self.proj = bs.ensure_project(self.root, "2026-079", "某某局", "预算执行审计")

    def _md(self, doc_type):
        return MD % doc_type

    def _render(self, doc_type):
        md = self.proj / "04_报告" / (doc_type + ".md")
        md.write_text(self._md(doc_type), encoding="utf-8")
        out = rd.render(md, root=self.root)
        return md, out, dd.Document(str(out))

    def test_all_19_render_with_chrome_and_official_page_setup(self):
        failures = []
        for name in OFFICIAL:
            try:
                md, out, doc = self._render(name)
                texts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
                joined = " ".join(texts)
                for needle in ("某某市审计局", "某审资通〔2026〕1号", "某某局：", "抄送：市财政局"):
                    if needle not in joined:
                        raise AssertionError("缺要素 %s" % needle)
                if "兜底" in joined:
                    raise AssertionError("命中兜底版式，官方骨架没用上")
                tpl = dd.Document(str(self.root / "_系统" / "模板" / (name + ".docx")))
                if abs(doc.sections[0].top_margin.cm - tpl.sections[0].top_margin.cm) > 0.05:
                    raise AssertionError("页边距未沿用官方骨架")
            except Exception as exc:                                  # noqa  逐种收集，别第一条就遮后
                failures.append("%s: %s" % (name, ascii(str(exc))[:120]))
        self.assertEqual(failures, [], "逐种渲染失败清单：" + " | ".join(failures))

    def test_diff_is_clean_for_every_type_so_injections_are_exempted(self):
        """每种都往返一次：注入的版头版记行必须被豁免，否则正常出文会被判成"手改过"。

        只看渲染产物对不对不够——手改保护走的是 diff，豁免名单漏一个字段，
        使用者每次出文都会被要求确认一处他根本没改的地方。
        """
        from auditengine import extract as rr
        dirty = []
        for name in OFFICIAL:
            md, out, _doc = self._render(name)
            counts = rr.diff_counts(rr.diff_with_md(out, md))
            if sum(counts.values()):
                dirty.append("%s=%s" % (name, counts))
        self.assertEqual(dirty, [], "这些类型的干净产物被 diff 报成有差异：" + " | ".join(dirty))

    def test_diff_detects_a_removed_recipient_for_every_type(self):
        """两个方向都要每种走一遍：注入行删掉不该报警，正文自写的删掉必须报警。

        只断言后一半会漏——豁免坏成"注入行也算差异"时，前一步的非零差异会被当成
        "改动抓住了"而通过，而使用者每次出文都被要求确认一处他根本没动的行。
        """
        from auditengine import extract as rr
        blind = []
        for name in OFFICIAL:
            md, out, doc = self._render(name)
            target = [p for p in doc.paragraphs if p.text.strip() == "某某局："]
            self.assertEqual(len(target), 1, "%s 产物里主送行应有且只有一行" % name)
            target[0]._p.getparent().remove(target[0]._p)
            doc.save(str(out))
            if sum(rr.diff_counts(rr.diff_with_md(out, md)).values()):
                blind.append("%s:注入的主送行被当成差异（豁免坏了）" % name)
                continue
            # md 正文自写这一行 → 渲染器不注入 → 它算正文，删掉必须有差异
            md.write_text(self._md(name).replace(
                "根据《中华人民共和国审计法》", "某某局：\n\n根据《中华人民共和国审计法》"),
                encoding="utf-8")
            out2 = rd.render(md, root=self.root, out=md.with_suffix(".v2.docx"))
            d2 = dd.Document(str(out2))
            rows2 = [p for p in d2.paragraphs if p.text.strip() == "某某局："]
            self.assertEqual(len(rows2), 1, "%s 正文自写主送时不该再注入一行" % name)
            rows2[0]._p.getparent().remove(rows2[0]._p)
            d2.save(str(out2))
            if sum(rr.diff_counts(rr.diff_with_md(out2, md)).values()) == 0:
                blind.append("%s:正文自写的主送行被豁免吃掉" % name)
        self.assertEqual(blind, [], "这两种情形都没被正确判定：" + " | ".join(blind))


if __name__ == "__main__":
    unittest.main(verbosity=2)
