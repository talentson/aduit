# -*- coding: utf-8 -*-
"""Task 6/7：md -> docx 渲染 与 docx 回读 diff 的往返验收（规格 §8 第 3 项）。

覆盖矩阵：
  模板优先级两条（机关模板优先 / 缺失兜底并标注）、精确文件名匹配（不许前缀）、
  标题与表格渲染、〔依据原文待补：…〕占位符原样进 docx、版式参数取自
  _系统\\内置兜底版式.md（改文件即改产物，证明代码里没有第二套参数）、
  手改 docx 的 extract/diff/render 拒绝、三种 diff 状态、CLI 退出码 0/3/4/5 与
  stdout 纯 ASCII。

夹具从 tests/helpers.py 复用（_write / make_root / _sample_md），不改它；
需要更丰富的文书（列表＋引用＋表格＋段落穿插）时在本文件里补 _rich_md。

ManualEditRoundtripTest 按计划 Task 7 Step 1 的方式继承 RenderTest 以复用夹具，
因此会连带重跑 RenderTest 的用例。每个用例都自建临时根目录、互不依赖，重跑
既是幂等的，也顺带证明 Task 7 没有回归 Task 6 的行为。
"""
import contextlib
import io
import os
import re
import shutil
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import docx as dd
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm

import helpers
from auditengine import extract as rr
from auditengine import render as rd
from helpers import _sample_md, _write, make_root

LOG_DIR = "_系统/日志"
LAYOUT_FILE = "_系统/内置兜底版式.md"


def _rich_md(proj, name="审计报告征求意见稿.md", doc_type="审计报告征求意见稿"):
    """列表 + 引用 + 表格 + 段落穿插的文书，用来压渲染与抽取的顺序。"""
    md = proj / "04_报告" / name
    _write(md, (f"---\n文书类型: {doc_type}\n成文日期: 2026-10-20\n"
                "落款单位: 某某审计局\n---\n"
                "# 审计报告征求意见稿\n\n"
                "## 一、审计发现问题\n\n"
                "WT-001 超标准接待 2.3 万元。\n\n"
                "- 取证说明：调阅接待清单\n"
                "- 定性依据：《审计法》第四十九条\n\n"
                "> 〔依据原文待补：法规库缺《党政机关厉行节约反对浪费条例》〕\n\n"
                "| 问题编号 | 金额 |\n|---|---|\n| WT-001 | 23000 |\n\n"
                "表后还有一段正文，用来验证表格没有把段落顺序打乱。\n"))
    return md


def run_cli(func, argv):
    """跑 CLI，返回 (退出码, stdout, stderr)；两个流都必须是纯 ASCII。"""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = func(argv)
    return code, out.getvalue(), err.getvalue()


def backdate(path, seconds=100):
    """把文件 mtime 往前挪，确定性地造出"docx 比 md 新"。

    计划 Task 6 Step 1 写的是 `md.touch(time=…)`——pathlib.Path.touch 没有 time
    参数（那是 os.utime 的签名），照抄会 TypeError。这里用 os.utime 实现同一意图。
    """
    stamp = time.time() - seconds
    os.utime(str(path), (stamp, stamp))


class _Fixture(unittest.TestCase):
    """临时根目录 + 把脚本内 print 收进缓冲。

    render() 命中兜底时按契约要往 stdout 打 `template fallback`；测试里不吞掉它
    （self.stdout 随时可断言），只是不让它把 unittest 的输出刷满屏。
    unittest 的结果写在 stderr 上，且 runner 早就握住了 stream 对象本身，
    所以这里的 redirect 不会影响用例结果的可见性。
    """

    def setUp(self):
        super().setUp()
        self.root, self.proj = make_root(self)
        self.blank_docx = self.root / "blank.docx"
        dd.Document().save(str(self.blank_docx))
        self.template_dir = self.root / "_系统" / "模板"
        # 本类用例的前提是"模板库里还没有官方骨架"：兜底路径要有兜底可测，
        # 精确匹配测试也要自己放模板。bootstrap 现在会播种官方模板，先移开、
        # 用完原样放回——不然测的是模板路径，断言的却是兜底行为。
        for seeded in sorted(self.template_dir.glob("*.docx")):
            away = seeded.with_suffix(".seeded")
            seeded.replace(away)
            self.addCleanup(away.replace, seeded)
        self.stdout, self.stderr = io.StringIO(), io.StringIO()
        stack = contextlib.ExitStack()
        stack.enter_context(contextlib.redirect_stdout(self.stdout))
        stack.enter_context(contextlib.redirect_stderr(self.stderr))
        self.addCleanup(stack.close)

    def assertAscii(self, text, where="stdout"):
        try:
            text.encode("ascii")
        except UnicodeEncodeError as exc:
            self.fail(f"{where} 含非 ASCII 字符（GBK 控制台会乱码）：{exc}；原文={text!r}")


# ================================================================== Task 6
class RenderTest(_Fixture):
    """setUp（临时根 + blank.docx + 模板目录）在 _Fixture 里，供 Task 7 继承复用。"""

    def _sample_md(self, **kw):
        return _sample_md(self.proj, **kw)

    def _put_template(self, doc_type, body_texts=()):
        """在 _系统\\模板\\ 放一份 <文书类型>.docx（机关模板）。"""
        path = self.template_dir / f"{doc_type}.docx"
        doc = dd.Document()
        for t in body_texts:
            doc.add_paragraph(t)
        path.parent.mkdir(parents=True, exist_ok=True)
        doc.save(str(path))
        return path

    # --- 计划 Task 6 Step 1 逐字用例 -------------------------------------
    def test_refuses_when_docx_newer_than_md(self):
        md = self.proj / "04_报告" / "审计报告.md"
        _write(md, "# 审计报告\n旧内容")
        out = md.with_suffix(".docx")
        out.write_bytes(b"placeholder-newer")
        out.touch()  # 比 md 新
        backdate(md)
        with self.assertRaises(rd.StaleTarget):
            rd.render(md, root=self.root)

    def test_falls_back_and_labels_when_no_org_template(self):
        docx = rd.render(self._sample_md(), root=self.root)
        d = dd.Document(str(docx))
        self.assertTrue(any("版式：内置兜底" in p.text for p in d.paragraphs))
        self.assertEqual(rd.pick_template(self.root, "审计报告")[1], "内置兜底")

    def test_org_template_is_used_when_present(self):
        shutil.copy(self.blank_docx, self.template_dir / "审计报告.docx")
        self.assertEqual(rd.pick_template(self.root, "审计报告")[1], "机关模板")

    def test_heading_and_table_render(self):
        docx = rd.render(self._sample_md(with_table=True), root=self.root)
        d = dd.Document(str(docx))
        self.assertTrue(any(p.style.name.startswith("Heading") for p in d.paragraphs))
        self.assertEqual(len(d.tables), 1)

    def test_basis_placeholder_survives_render(self):
        md = self._sample_md(extra="〔依据原文待补：法规库缺《××条例》〕")
        d = dd.Document(str(rd.render(md, root=self.root)))
        self.assertTrue(any("依据原文待补" in p.text for p in d.paragraphs))

    # --- 模板优先级的两条硬规则 ------------------------------------------
    def test_prefix_match_is_refused_draft_still_uses_fallback(self):
        """放了 审计报告.docx 后，渲染"审计报告征求意见稿"仍必须走兜底。

        这条是计划"模板文件名匹配规则"点名的用例：前缀/模糊匹配会把不相干的
        机关版式套到另一种文书上，用错模板比没有模板更难发现。
        """
        self._put_template("审计报告")
        self.assertEqual(rd.pick_template(self.root, "审计报告征求意见稿"),
                         (None, "内置兜底"))
        md = _rich_md(self.proj)
        docx = rd.render(md, root=self.root)
        d = dd.Document(str(docx))
        self.assertTrue(any("版式：内置兜底" in p.text for p in d.paragraphs),
                        "未命中整名模板时必须标注兜底")

    def test_unrelated_template_never_leaks_across_doc_types(self):
        self._put_template("审计决定书")
        for doc_type in ("审计专报", "审计要情", "整改结果报告"):
            self.assertEqual(rd.pick_template(self.root, doc_type), (None, "内置兜底"),
                             doc_type)

    def test_pick_template_rejects_empty_and_pathlike_doc_type(self):
        """文书类型不能借路径分隔符逃出 _系统\\模板\\。"""
        self._put_template("审计报告")
        for bad in ("", "审计报告/副本", "..\\模板\\审计报告", "../审计报告"):
            self.assertEqual(rd.pick_template(self.root, bad), (None, "内置兜底"), bad)

    def test_org_template_placeholder_body_is_discarded(self):
        """机关模板只取样式表；模板自带的占位正文不得混进产物。"""
        self._put_template("审计报告", body_texts=("机关模板自带占位正文",))
        docx = rd.render(self._sample_md(), root=self.root)
        lines = rr.extract(docx)
        self.assertFalse(any("占位正文" in ln for ln in lines), lines)
        self.assertTrue(any("超标准接待" in ln for ln in lines))
        self.assertFalse(any("内置兜底" in ln for ln in lines))

    def test_org_template_styles_are_not_overridden_by_fallback_params(self):
        tpl = self.template_dir / "审计报告.docx"
        doc = dd.Document()
        doc.styles["Normal"].font.name = "方正小标宋简体"
        doc.sections[0].left_margin = Cm(5)
        doc.add_paragraph("占位")
        tpl.parent.mkdir(parents=True, exist_ok=True)
        doc.save(str(tpl))
        out = rd.render(self._sample_md(), root=self.root)
        d = dd.Document(str(out))
        self.assertEqual(d.styles["Normal"].font.name, "方正小标宋简体")
        self.assertAlmostEqual(d.sections[0].left_margin.cm, 5.0, places=1,
                               msg="兜底页边距不得覆盖机关模板的页面设置")
        for p in d.paragraphs:
            for run in p.runs:
                self.assertIsNone(run.font.name,
                                  f"机关模板在场时不该给 run 塞兜底字体：{p.text!r}")

    def test_stdout_reports_template_fallback_in_ascii(self):
        code, out, err = run_cli(rd.main, [str(self._sample_md()), "--root", str(self.root)])
        self.assertEqual(code, 0, out + err)
        self.assertIn("template fallback", out)
        self.assertAscii(out, "stdout")
        self.assertAscii(err, "stderr")

    def test_no_fallback_notice_when_org_template_used(self):
        self._put_template("审计报告")
        code, out, err = run_cli(rd.main, [str(self._sample_md()), "--root", str(self.root)])
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("template fallback", out)

    # --- 版式参数只有一个来源 --------------------------------------------
    def test_fallback_format_matches_the_layout_file_as_shipped(self):
        docx = rd.render(self._sample_md(), root=self.root)
        d = dd.Document(str(docx))
        body = next(p for p in d.paragraphs if p.text.startswith("WT-001"))
        run = body.runs[0]
        self.assertEqual(run.font.name, "仿宋_GB2312")
        self.assertEqual(run._element.rPr.rFonts.get(qn("w:eastAsia")), "仿宋_GB2312",
                         "中文字体不设 w:eastAsia 在 Word 里不生效")
        self.assertEqual(run.font.size.pt, 16.0)          # 三号
        self.assertEqual(body.paragraph_format.line_spacing.pt, 28.0)
        # 期望值取自版式文件本身，不写死数字：写死就变成给某一次出厂参数拍照，
        # 局标准一变就得改测试，反而掩盖"产物没跟文件走"的真问题。
        lay = rd.load_format_params(self.root)
        for key, actual in (("上", d.sections[0].top_margin), ("下", d.sections[0].bottom_margin),
                            ("左", d.sections[0].left_margin), ("右", d.sections[0].right_margin)):
            self.assertAlmostEqual(actual.cm, lay["margins"][key].cm, places=2,
                                   msg="页边距 %s 未跟随版式文件" % key)
        title = next(p for p in d.paragraphs if p.text == "审计报告")
        self.assertEqual(title.runs[0]._element.rPr.rFonts.get(qn("w:eastAsia")),
                         lay["heading_font"])
        head = next(p for p in d.paragraphs if p.text.startswith("一、"))
        self.assertEqual(head.runs[0]._element.rPr.rFonts.get(qn("w:eastAsia")),
                         lay["para_heading_font"],
                         "段落标题须用黑体，与文书标题的小标宋区分（局标准）")
        ind = body.paragraph_format.first_line_indent
        self.assertIsNotNone(ind, "正文首行缩进未落地（局标准 2 字符）")

    def test_editing_the_layout_file_changes_the_output(self):
        """产物跟着 _系统\\内置兜底版式.md 走：代码里没有第二套字体参数。"""
        layout = self.root / "_系统" / "内置兜底版式.md"
        text = layout.read_text(encoding="utf-8")
        text = re.sub(r"- 正文：.*", "- 正文：楷体_GB2312，四号", text)
        text = re.sub(r"- 标题：.*", "- 标题：隶书，一号", text)
        text = re.sub(r"- 页边距：.*", "- 页边距：上 5.0cm、下 2.8cm、左 2.8cm、右 2.6cm", text)
        layout.write_text(text, encoding="utf-8")
        docx = rd.render(self._sample_md(), root=self.root)
        d = dd.Document(str(docx))
        body = next(p for p in d.paragraphs if p.text.startswith("WT-001"))
        run = body.runs[0]
        self.assertEqual(run.font.name, "楷体_GB2312")
        self.assertEqual(run._element.rPr.rFonts.get(qn("w:eastAsia")), "楷体_GB2312")
        self.assertEqual(run.font.size.pt, 14.0)          # 四号
        self.assertAlmostEqual(d.sections[0].top_margin.cm, 5.0, places=1)
        title = next(p for p in d.paragraphs if p.text == "审计报告")
        self.assertEqual(title.runs[0]._element.rPr.rFonts.get(qn("w:eastAsia")), "隶书")
        self.assertEqual(title.runs[0].font.size.pt, 26.0, "一号=26磅，字号换算须跟文件走")

    def test_missing_layout_file_is_announced_not_silently_defaulted(self):
        layout = self.root / "_系统" / "内置兜底版式.md"
        layout.unlink()
        code, out, err = run_cli(rd.main, [str(self._sample_md()), "--root", str(self.root)])
        self.assertEqual(code, 0, out + err)
        self.assertIn("fallback format missing", out)
        self.assertAscii(out, "stdout")

    # --- 内容契约 ------------------------------------------------------
    def test_front_matter_is_not_rendered_as_body(self):
        docx = rd.render(self._sample_md(with_table=True), root=self.root)
        texts = [p.text for p in dd.Document(str(docx)).paragraphs]
        self.assertFalse([t for t in texts if "文书类型" in t or "成文日期" in t], texts)

    def test_signature_comes_from_md_metadata(self):
        docx = rd.render(self._sample_md(), root=self.root)
        d = dd.Document(str(docx))
        units = [p for p in d.paragraphs if p.text.strip() == "某某审计局"]
        dates = [p for p in d.paragraphs if p.text.strip() == "2026年10月20日"]
        self.assertEqual(len(units), 1)
        self.assertEqual(len(dates), 1)
        self.assertEqual(units[0].alignment, WD_ALIGN_PARAGRAPH.RIGHT)

    def test_banner_sits_after_the_title_paragraph(self):
        """计划 Task 6 说"正文首段"，Task 7 要求 extract[0] == 文书标题；
        只有"标题第 0 段、兜底标注第 1 段"能同时成立，这里把该读法定下来。"""
        docx = rd.render(self._sample_md(), root=self.root)
        lines = rr.extract(docx)
        self.assertEqual(lines[0], "审计报告")
        self.assertTrue(lines[1].startswith("版式：内置兜底"), lines[:3])

    def test_bullet_and_quote_become_styled_paragraphs(self):
        docx = rd.render(_rich_md(self.proj), root=self.root)
        d = dd.Document(str(docx))
        by_text = {p.text: p.style.name for p in d.paragraphs}
        self.assertEqual(by_text["取证说明：调阅接待清单"], "List Bullet")
        self.assertEqual(
            next(v for k, v in by_text.items() if k.startswith("〔依据原文待补")),
            "Quote")

    def test_md_without_doc_type_still_renders_with_fallback(self):
        md = self.proj / "04_报告" / "审计专报.md"
        _write(md, "# 审计专报\n\n正文。\n")
        docx = md.with_suffix(".docx")
        self.assertFalse(docx.exists())
        out = rd.render(md, root=self.root)
        self.assertTrue(out.is_file())
        self.assertTrue(any("版式：内置兜底" in p.text
                            for p in dd.Document(str(out)).paragraphs))

    def test_render_refuses_target_outside_business_root(self):
        outside = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, outside, True)
        md = self._sample_md()
        with self.assertRaises(rd.RenderInputError):
            rd.render(md, out=outside / "审计报告.docx", root=self.root)
        self.assertEqual(list(outside.iterdir()), [], "根目录外不许留下任何产物")

    def test_render_records_fallback_hint_in_log_file(self):
        docx = rd.render(_rich_md(self.proj), root=self.root)
        self.assertTrue(docx.is_file())
        log = (self.root / LOG_DIR / "变更日志.md").read_text(encoding="utf-8")
        self.assertIn("内置兜底", log)
        self.assertIn("模板", log)

    def test_stale_target_message_points_at_read_docx(self):
        """计划 Task 7 要求 StaleTarget 的异常信息里指明先跑 read_docx.py。"""
        md = self.proj / "04_报告" / "审计报告.md"
        _write(md, "# 审计报告\n旧内容")
        out = md.with_suffix(".docx")
        out.write_bytes(b"x")
        out.touch()
        backdate(md, 50)
        with self.assertRaises(rd.StaleTarget) as ctx:
            rd.render(md, root=self.root)
        self.assertIn("read_docx", str(ctx.exception))

    def test_unterminated_front_matter_does_not_swallow_the_body(self):
        """漏写闭合的 --- 时宁可把首行当分隔线，也不能渲染出一份空白文书。"""
        md = self.proj / "04_报告" / "审计专报.md"
        _write(md, "---\n文书类型: 审计专报\n# 审计专报\n\n这一段不能因为漏写闭合的 --- 就消失。\n")
        docx = rd.render(md, root=self.root)
        lines = [ln for ln in rr.extract(docx) if ln.strip()]
        self.assertTrue(any("这一段不能" in ln for ln in lines), lines)

    def test_page_number_footer_comes_from_the_layout_file(self):
        """页码写法由版式文件决定：官方是"— X—"单域，产物就得只有 PAGE 域且居中。"""
        docx = rd.render(self._sample_md(), root=self.root)
        d = dd.Document(str(docx))
        lay = rd.load_format_params(self.root)
        spec = lay["page_number"]
        # 页脚两行：第一行密级标识，第二行页码域
        foot = d.sections[0].footer.paragraphs
        para = foot[-1]
        self.assertGreaterEqual(len(foot), 2, "密级行与页码行应分行，不得挤在同一行")
        instrs = [f.get(qn("w:instr")) for f in para._p.findall(qn("w:fldSimple"))]
        expect = ["PAGE", "NUMPAGES"] if ("第" in spec or "共" in spec) else ["PAGE"]
        self.assertEqual(instrs, expect, "页码域与版式文件的格式约定不符")
        self.assertNotIn("共", spec,
                         "审计署原件页脚是—页码—单域居中；改成第X页/共X页须先改版式文件"
                         "并说明依据，不得由渲染层自行决定")
        whole = " ".join(x.text for x in foot)
        self.assertIn("工作秘密", whole, "密级标识须随页脚一并落地（与页码分两行）")
        self.assertEqual(para.alignment, WD_ALIGN_PARAGRAPH.CENTER)

    def test_org_template_page_setup_is_left_alone(self):
        """机关模板在场时不动页面/页脚：版式判断一律以模板为准。"""
        self._put_template("审计报告")
        docx = rd.render(self._sample_md(), root=self.root)
        d = dd.Document(str(docx))
        partnames = [str(p.partname) for p in d.part.package.parts]
        footers = [n for n in partnames if "footer" in n.lower()]
        # 规则更新：模板优先指的是字体与页面设置；密级页脚是强制标注，
        # 模板自身没有页脚时必须补，不能因为"模板优先"就不盖保密标识。
        self.assertTrue(footers, "机关模板无页脚时应补密级页脚")
        self.assertIn("工作秘密", " ".join(x.text for x in d.sections[0].footer.paragraphs))
        lay = rd.load_format_params(self.root)
        # 不能拿"空白模板默认 1 英寸=2.54cm"与版式文件的上边距 2.54cm 比大小：
        # 两者恰好相等，这条断言将无法区分"用模板"还是"用版式文件"，是假测试。
        # 这里显式把模板上边距改成 4cm 再渲染，才能真的证明页面设置归模板。
        probe = self.root / "_系统" / "模板" / "审计报告.docx"
        td = dd.Document(str(probe))
        td.sections[0].top_margin = Cm(4.0)
        td.save(str(probe))
        d2 = dd.Document(str(rd.render(self._sample_md(), root=self.root)))
        self.assertAlmostEqual(d2.sections[0].top_margin.cm, 4.0, places=1,
                               msg="模板在场时页面设置须由模板决定，不得被版式文件覆盖")
        self.assertNotAlmostEqual(lay["margins"]["上"].cm, 4.0, places=1,
                                  msg="前提：版式文件与模板边距必须不同，否则本条测不出东西")


# ================================================================== Task 7
class ManualEditRoundtripTest(RenderTest):
    """继承 RenderTest 复用 setUp 与 _sample_md（计划 Task 7 Step 1 指定的方式）。"""

    def test_manual_edit_survives_roundtrip(self):
        md = self._sample_md()
        docx = rd.render(md, root=self.root)
        d = dd.Document(str(docx))
        for p in d.paragraphs:
            if "超标准接待" in p.text:
                p.text = p.text.replace("超标准接待", "超标准公务接待 2.3 万元（已手改）")
        d.save(str(docx))
        lines = rr.extract(docx)
        self.assertTrue(any("已手改" in ln for ln in lines))
        diff = rr.diff_with_md(docx, md)
        self.assertTrue(any(s in ("changed", "only_in_docx") for s, _, _ in diff))

    def test_reextract_is_lossless_for_plain_paragraphs(self):
        md = self._sample_md()
        docx = rd.render(md, root=self.root)
        self.assertEqual(rr.extract(docx)[0], "审计报告")

    def test_render_refuses_after_manual_edit_and_keeps_the_edit(self):
        """规格 §8 第 3 项最后一步：docx 更新后 render 必须拒绝，且手改内容还在。"""
        md = self._sample_md()
        docx = rd.render(md, root=self.root)
        d = dd.Document(str(docx))
        next(p for p in d.paragraphs if "超标准接待" in p.text).text = \
            "WT-001 超标准公务接待 2.3 万元（人工修订）"
        d.save(str(docx))
        backdate(md)               # 确定性地让 md 比 docx 旧
        with self.assertRaises(rd.StaleTarget):
            rd.render(md, root=self.root)
        self.assertTrue(any("人工修订" in ln for ln in rr.extract(docx)),
                        "拒绝渲染不能只是不写，还必须一个字节都不碰原产物")

    def test_untouched_render_diffs_clean(self):
        """没有手改时 diff 必须为空——否则提示全是噪声，使用者会忽略真改动。"""
        md = self._sample_md(with_table=True)
        docx = rd.render(md, root=self.root)
        self.assertEqual(rr.diff_with_md(docx, md), [])

    def test_rich_document_diffs_clean(self):
        md = _rich_md(self.proj)
        docx = rd.render(md, root=self.root)
        self.assertEqual(rr.diff_with_md(docx, md), [],
                         f"标题/列表/引用/表格/落款全都要能对上：{rr.diff_with_md(docx, md)}")

    def test_edited_signature_line_is_still_reported(self):
        """兜底标注与落款是渲染器注入的，比对时逐字相等才豁免；改了就照报。"""
        md = self._sample_md()
        docx = rd.render(md, root=self.root)
        d = dd.Document(str(docx))
        next(p for p in d.paragraphs if p.text.strip() == "某某审计局").text = "某某审计机关"
        d.save(str(docx))
        diff = rr.diff_with_md(docx, md)
        self.assertTrue(any(s == "only_in_docx" and "某某审计机关" in t
                            for s, _, t in diff), diff)

    def test_helpers_deferred_imports_now_bind(self):
        """helpers.py 用 try/except 延迟导入 rd/rr/dd；本任务落地后必须真的绑上。"""
        self.assertIs(helpers.rd, rd)
        self.assertIs(helpers.rr, rr)
        self.assertIsNotNone(helpers.dd)


class ExtractOrderTest(_Fixture):
    def test_extract_interleaves_paragraphs_and_tables_in_body_order(self):
        """先遍历段落再遍历表格会错位——这里直接把穿插顺序钉死。"""
        doc = dd.Document()
        doc.add_paragraph("第一段")
        t1 = doc.add_table(rows=1, cols=2)
        t1.cell(0, 0).text = "x"
        t1.cell(0, 1).text = "y"
        doc.add_paragraph("第二段")
        t2 = doc.add_table(rows=2, cols=1)
        t2.cell(0, 0).text = "z"
        t2.cell(1, 0).text = "w"
        doc.add_paragraph("第三段")
        path = self.root / "interleave.docx"
        doc.save(str(path))
        self.assertEqual(rr.extract(path),
                         ["第一段", "| x | y |", "第二段", "| z |", "| w |", "第三段"])

    def test_extract_of_rendered_report_keeps_table_between_paragraphs(self):
        md = _rich_md(self.proj)
        docx = rd.render(md, root=self.root)
        lines = [ln for ln in rr.extract(docx) if ln.strip()]
        pos = {}
        for needle in ("表后还有一段正文", "| WT-001 | 23000 |", "WT-001 超标准接待"):
            pos[needle] = next(i for i, ln in enumerate(lines) if needle in ln)
        self.assertLess(pos["WT-001 超标准接待"], pos["| WT-001 | 23000 |"])
        self.assertLess(pos["| WT-001 | 23000 |"], pos["表后还有一段正文"])

    def test_extract_labels_number_paragraphs_across_tables(self):
        doc = dd.Document()
        doc.add_paragraph("甲")
        t = doc.add_table(rows=1, cols=1)
        t.cell(0, 0).text = "表内容"
        doc.add_paragraph("乙")
        path = self.root / "labels.docx"
        doc.save(str(path))
        labels = [lab for lab, _ in rr.extract_labeled(path)]
        self.assertEqual(labels, ["第1段", "表1第1行", "第2段"])

    def test_extract_rejects_non_docx_and_missing_file(self):
        bad = self.root / "not-docx.docx"
        bad.write_bytes(b"placeholder-newer")
        with self.assertRaises(rr.ReadInputError):
            rr.extract(bad)
        with self.assertRaises(rr.ReadInputError):
            rr.extract(self.root / "ghost.docx")


class DiffStateTest(_Fixture):
    def setUp(self):
        super().setUp()
        self.md = self.proj / "04_报告" / "审计报告.md"
        _write(self.md, "---\n文书类型: 审计报告\n---\n"
                        "# 审计报告\n\n第一段。\n\n第二段。\n\n第三段。\n\n第四段。\n")
        self.docx = rd.render(self.md, root=self.root)

    def _edited(self, mutate):
        doc = dd.Document(str(self.docx))
        mutate(doc)
        doc.save(str(self.docx))
        return self.docx

    def _blank_md_stamp(self):
        backdate(self.md)

    def _count(self, diff):
        return rr.diff_counts(diff)

    def test_in_place_edit_is_changed_with_md_line_locator(self):
        def mutate(doc):
            next(p for p in doc.paragraphs if p.text == "第二段。").text = "第二段（改了）。"
        self._edited(mutate)
        self._blank_md_stamp()
        diff = rr.diff_with_md(self.docx, self.md)
        self.assertEqual(self._count(diff), {"changed": 1, "only_in_docx": 0,
                                            "only_in_md": 0}, diff)
        status, locator, text = diff[0]
        self.assertEqual(status, "changed")
        self.assertIn("第4段", locator)
        self.assertIn("md第8行", locator)
        self.assertEqual(text, "第二段（改了）。")

    def test_deleted_paragraph_is_only_in_md(self):
        def mutate(doc):
            next(p for p in doc.paragraphs if p.text == "第四段。").text = ""
        self._edited(mutate)
        self._blank_md_stamp()
        diff = rr.diff_with_md(self.docx, self.md)
        self.assertEqual([s for s, _, _ in diff], ["only_in_md"], diff)
        self.assertIn("md第12行", diff[0][1], diff[0])
        self.assertEqual(diff[0][2], "第四段。")

    def test_paragraph_added_in_word_is_only_in_docx(self):
        def mutate(doc):
            doc.add_paragraph("Word 里补的一段。")
        self._edited(mutate)
        self._blank_md_stamp()
        diff = rr.diff_with_md(self.docx, self.md)
        self.assertEqual([s for s, _, _ in diff], ["only_in_docx"], diff)
        self.assertEqual(diff[0][2], "Word 里补的一段。")

    def test_three_states_coexist_and_statuses_are_closed_set(self):
        def mutate(doc):
            next(p for p in doc.paragraphs if p.text == "第一段。").text = "第一段（改）。"
            next(p for p in doc.paragraphs if p.text == "第二段。").text = ""
            doc.add_paragraph("Word 新增段。")
        self._edited(mutate)
        self._blank_md_stamp()
        diff = rr.diff_with_md(self.docx, self.md)
        self.assertEqual(self._count(diff), {"changed": 1, "only_in_docx": 1,
                                            "only_in_md": 1}, diff)
        self.assertTrue({s for s, _, _ in diff} <= set(rr.DIFF_STATUSES), diff)

    def test_trailing_space_edit_is_not_reported(self):
        """折叠行内空白并去首尾空白：Word 常常只动了空格，报出来是噪声不是差异。

        注意边界——段中插空格仍算差异（"第二 段。" != "第二段。"），这是有意的：
        中文公文里句中出现空格通常是被误删了字。
        """
        def mutate(doc):
            next(p for p in doc.paragraphs if p.text == "第二段。").text = "  第二段。  "
        self._edited(mutate)
        self._blank_md_stamp()
        self.assertEqual(rr.diff_with_md(self.docx, self.md), [])

    def test_mid_word_space_edit_is_reported(self):
        def mutate(doc):
            next(p for p in doc.paragraphs if p.text == "第二段。").text = "第二 段。"
        self._edited(mutate)
        self._blank_md_stamp()
        self.assertEqual([s for s, _, _ in rr.diff_with_md(self.docx, self.md)],
                         ["changed"])

    def test_md_heading_prefix_is_stripped_before_compare(self):
        self.assertEqual(rr.normalize("## 一、审计发现问题"), "一、审计发现问题")
        self.assertEqual(rr.normalize("| WT-001 |  23000 |"), "| WT-001 | 23000 |")
        self.assertEqual(rr.normalize("- 取证说明"), "取证说明")


class CliContractTest(_Fixture):
    def setUp(self):
        super().setUp()
        self.md = _sample_md(self.proj, with_table=True)
        self.docx = rd.render(self.md, root=self.root)

    def _fresh_md(self, name="审计专报.md"):
        """没有同名 docx 的 md：render CLI 的 happy path 不能被自己的留痕挡住。"""
        doc_type = Path(name).stem
        md = self.proj / "04_报告" / name
        _write(md, f"---\n文书类型: {doc_type}\n---\n# {doc_type}\n\n正文。\n")
        self.assertFalse(md.with_suffix(".docx").exists())
        return md

    def _log_files(self, prefix):
        return sorted(p.name for p in (self.root / LOG_DIR).glob(f"{prefix}*.md"))

    def test_render_cli_writes_next_to_md(self):
        md = self._fresh_md()
        code, out, err = run_cli(rd.main, [str(md), "--root", str(self.root)])
        self.assertEqual(code, 0, out + err)
        self.assertIn("render ok", out)
        self.assertIn("template fallback", out)
        self.assertTrue(md.with_suffix(".docx").is_file())
        self.assertAscii(out, "stdout")
        self.assertAscii(err, "stderr")

    def test_render_cli_stale_target_exit_5(self):
        backdate(self.md)
        code, out, err = run_cli(rd.main, [str(self.md), "--root", str(self.root)])
        self.assertEqual(code, 5)
        self.assertIn("stale target", out)
        self.assertAscii(out, "stdout")
        self.assertAscii(err, "stderr")

    def test_render_cli_missing_md_exit_4(self):
        code, out, err = run_cli(rd.main,
                                 [str(self.proj / "04_报告" / "没有这个文件.md"),
                                  "--root", str(self.root)])
        self.assertEqual(code, 4)
        self.assertAscii(out + err, "stdout+stderr")

    def test_render_cli_missing_root_exit_3_and_creates_nothing(self):
        ghost = Path(tempfile.mkdtemp()) / "ghost-root"
        self.addCleanup(shutil.rmtree, ghost.parent, True)
        self.assertFalse(ghost.exists())
        code, out, err = run_cli(rd.main, [str(self.md), "--root", str(ghost)])
        self.assertEqual(code, 3)
        self.assertFalse(ghost.exists(), "根目录不存在时禁止在任何其他位置建树")
        self.assertAscii(out + err, "stdout+stderr")

    def test_render_cli_explicit_template_is_used(self):
        tpl = self.root / "机关模板.docx"
        dd.Document().save(str(tpl))
        md = self._fresh_md("审计要情.md")
        code, out, err = run_cli(rd.main,
                                 [str(md), "--root", str(self.root),
                                  "--template", str(tpl)])
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("template fallback", out)
        self.assertTrue(md.with_suffix(".docx").is_file())

    def test_render_cli_missing_template_exit_4(self):
        code, out, err = run_cli(rd.main,
                                 [str(self.md), "--root", str(self.root),
                                  "--template", str(self.root / "无模板.docx")])
        self.assertEqual(code, 4)
        self.assertAscii(out + err, "stdout+stderr")

    def test_read_cli_extract_writes_ascii_named_report(self):
        code, out, err = run_cli(rr.main, ["--docx", str(self.docx), "--root", str(self.root)])
        self.assertEqual(code, 0, out + err)
        self.assertRegex(out, r"extracted \d+ lines")
        self.assertAscii(out, "stdout")
        reports = self._log_files("docx_extract_")
        self.assertEqual(len(reports), 1, reports)
        m = re.search(r"^report (\S+)$", out, re.M)
        self.assertIsNotNone(m, out)
        self.assertEqual(m.group(1), reports[0])
        text = (self.root / LOG_DIR / reports[0]).read_text(encoding="utf-8")
        self.assertIn("超标准接待", text)

    def test_extract_report_escapes_pipes_in_table_cells(self):
        """明细报告是 markdown 表格；正文里的 `| a | b |` 不转义会把列数撑坏。"""
        rich = _rich_md(self.proj)
        docx = rd.render(rich, root=self.root)
        code, out, err = run_cli(rr.main, ["--docx", str(docx), "--root", str(self.root)])
        self.assertEqual(code, 0, out + err)
        name = re.search(r"^report (\S+)$", out, re.M).group(1)
        text = (self.root / LOG_DIR / name).read_text(encoding="utf-8")
        self.assertIn(r"\| WT-001 \| 23000 \|", text)
        table_lines = [ln for ln in text.splitlines() if ln.startswith("| 表")]
        self.assertTrue(table_lines, text)
        for ln in table_lines:
            # 去掉转义后的竖线，每行应当只剩表格自身的 3 根竖线（两列一行）
            self.assertEqual(re.sub(r"\\\|", "", ln).count("|"), 3, ln)

    def test_read_cli_accepts_positional_docx(self):
        """references/document-format.md 第五节写的是位置参数形式，得跑得通。"""
        code, out, err = run_cli(rr.main, [str(self.docx), "--root", str(self.root)])
        self.assertEqual(code, 0, out + err)
        self.assertRegex(out, r"extracted \d+ lines")

    def test_read_cli_diff_counts_line(self):
        doc = dd.Document(str(self.docx))
        next(p for p in doc.paragraphs if p.text == "一、审计发现问题").text = \
            "一、审计发现的主要问题"
        doc.save(str(self.docx))
        backdate(self.md)
        code, out, err = run_cli(rr.main, ["--docx", str(self.docx), "--md", str(self.md),
                                           "--root", str(self.root)])
        self.assertEqual(code, 0, out + err)
        self.assertRegex(out, r"(?m)^diff changed=\d+ only_docx=\d+ only_md=\d+$")
        self.assertAscii(out, "stdout")
        self.assertAscii(err, "stderr")
        reports = self._log_files("docx_diff_")
        self.assertEqual(len(reports), 1, reports)
        detail = (self.root / LOG_DIR / reports[0]).read_text(encoding="utf-8")
        self.assertIn("主要问题", detail)

    def test_read_cli_disagreeing_docx_paths_exit_4(self):
        code, out, err = run_cli(rr.main, [str(self.docx), "--docx", str(self.md),
                                           "--root", str(self.root)])
        self.assertEqual(code, 4)
        self.assertAscii(out + err, "stdout+stderr")

    def test_read_cli_requires_docx_path(self):
        code, out, err = run_cli(rr.main, ["--root", str(self.root)])
        self.assertEqual(code, 4)
        self.assertAscii(out + err, "stdout+stderr")

    def test_read_cli_unreadable_docx_exit_4(self):
        bad = self.root / "坏文件.docx"
        bad.write_bytes(b"placeholder-newer")
        code, out, err = run_cli(rr.main, ["--docx", str(bad), "--root", str(self.root)])
        self.assertEqual(code, 4)
        self.assertAscii(out + err, "stdout+stderr")

    def test_read_cli_missing_docx_exit_4(self):
        code, out, err = run_cli(rr.main, ["--docx", str(self.root / "无.docx"),
                                           "--root", str(self.root)])
        self.assertEqual(code, 4)
        self.assertAscii(out + err, "stdout+stderr")

    def test_read_cli_missing_root_exit_3(self):
        ghost = Path(tempfile.mkdtemp()) / "ghost-root"
        self.addCleanup(shutil.rmtree, ghost.parent, True)
        code, out, err = run_cli(rr.main, ["--docx", str(self.docx), "--root", str(ghost)])
        self.assertEqual(code, 3)
        self.assertFalse(ghost.exists())
        self.assertAscii(out + err, "stdout+stderr")

    def test_two_diff_runs_in_one_second_keep_both_reports(self):
        for _ in range(2):
            code, out, err = run_cli(rr.main, ["--docx", str(self.docx),
                                               "--md", str(self.md),
                                               "--root", str(self.root)])
            self.assertEqual(code, 0, out + err)
        self.assertEqual(len(self._log_files("docx_diff_")), 2,
                         "同一秒内两次 diff 不能互相覆盖，否则留痕丢失")


if __name__ == "__main__":
    unittest.main(verbosity=2)
