# -*- coding: utf-8 -*-
"""局版式标准导入后的回归测试。

来源：江西省审计厅《主要审计文本参考格式》经贵局
`03_参考资料与模板\审计文书官方模板规范.md` 转录，2026-10-27 导入。
这些检查的存在理由：只把参数写进版式文件而不落到渲染，就是"假导入"。
"""
import sys
import tempfile
import unittest
from pathlib import Path

import docx as dd
from auditengine import lib as lib
from auditengine import bootstrap as bs
from auditengine import render as rd

SAMPLE = ("---\n文书类型: 质量自查\n落款单位: 某某审计局\n成文日期: 2026-10-27\n---\n"
          "# 项目质量自查报告\n\n## 一、自查范围\n\n"
          "这是正文第一段，按局标准须首行缩进两个字符。\n\n"
          "> 说明：此行按说明文字处理。\n")


class FormatParamsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        bs.bootstrap_root(self.root)
        self.proj = bs.ensure_project(self.root, "2026-300", "某某局", "预算执行审计")
        self.md = self.proj / "06_归档" / "质量自查.md"
        self.md.parent.mkdir(parents=True, exist_ok=True)
        self.md.write_text(SAMPLE, encoding="utf-8")
        self.addCleanup(self._tmp.cleanup)

    def params(self):
        return rd.load_format_params(self.root)

    def test_bureau_keys_are_parsed(self):
        p = self.params()
        self.assertEqual(p["para_heading_font"], "黑体", "段落标题字体未读入")
        self.assertEqual(p["heading_font"], "方正小标宋简体", "文书标题字体未读入")
        self.assertEqual(p["heading_size"], 22.0, "二号应为 22 磅")
        self.assertEqual(p["first_indent"], 2.0)
        self.assertIn("工作秘密", p["secret_text"])
        self.assertEqual(p["secret_color"], "C00000")

    def test_note_font_matches_official_file(self):
        """说明文字官方原件是楷体五号（10.5 磅）且不带灰字色；
        本局规范写的"仿宋四号灰字"实测与原件不符，已按原件更正。"""
        p = self.params()
        self.assertIn("楷体", p["note_font"] or "")
        self.assertEqual(p["note_size"], 10.5)

    def test_margins_match_official_sect_properties(self):
        """页边距取审计署原件的节属性（1984/1928/1587/1587 缇）。"""
        m = self.params()["margins"]
        self.assertAlmostEqual(m["左"].cm, 2.8, places=2)
        self.assertAlmostEqual(m["右"].cm, 2.8, places=2)
        self.assertAlmostEqual(m["上"].cm, 3.5, places=2)
        self.assertAlmostEqual(m["下"].cm, 3.4, places=2)

    def test_fallback_render_applies_indent_font_and_footer(self):
        out = rd.render(self.md, root=self.root)
        doc = dd.Document(str(out))
        body = [p for p in doc.paragraphs if p.text.startswith("这是正文第一段")]
        self.assertTrue(body, "正文段未渲染出来，缩进无从谈起")
        ind = body[0].paragraph_format.first_line_indent
        self.assertIsNotNone(ind, "首行缩进未落地")
        self.assertAlmostEqual(ind.pt, 32.0, places=0, msg="三号16磅×2字符=32磅")
        heads = [p for p in doc.paragraphs if p.text.startswith("一、")]
        self.assertEqual(heads[0].runs[0].font.name, "黑体", "段落标题须黑体而非小标宋")
        foot = " ".join(p.text for p in doc.sections[0].footer.paragraphs)
        self.assertIn("工作秘密", foot, "页脚保密标识未落地")

    def test_secret_footer_added_even_with_org_template(self):
        tpl = self.root / "_系统" / "模板" / "质量自查.docx"
        tpl.parent.mkdir(parents=True, exist_ok=True)
        dd.Document().save(str(tpl))          # 干净模板，无页脚内容
        base, source = rd.pick_template(self.root, "质量自查")
        self.assertEqual(source, "机关模板")
        out = rd.render(self.md, root=self.root)
        doc = dd.Document(str(out))
        foot = " ".join(p.text for p in doc.sections[0].footer.paragraphs)
        self.assertIn("工作秘密", foot,
                      "模板模式下页脚被跳过：密级标注不是风格，模板没写也要补")

    def test_org_template_not_used_for_other_doc_type(self):
        tpl = self.root / "_系统" / "模板" / "质量自查.docx"
        tpl.parent.mkdir(parents=True, exist_ok=True)
        dd.Document().save(str(tpl))
        self.assertEqual(rd.pick_template(self.root, "审计实施方案")[1], "内置兜底",
                         "精确匹配失守，会把别的文书版式套过来")


if __name__ == "__main__":
    unittest.main(verbosity=2)
