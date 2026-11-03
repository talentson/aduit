# -*- coding: utf-8 -*-
"""md 表格 → docx 真表格的回归。

存在理由：`_add_table_block` 旧写法是"一格一段"，8 列 13 行的参照表出来是 104 行的
竖列，使用者拿到手还得重做。我先用"按文书类型白名单"修，结果打断 5 条既有契约测试
（约定本来就是"表格渲成表格"），说明那是错方向：可读性该用列宽与字号解决。
"""
import sys
import tempfile
import unittest
from pathlib import Path

import docx as dd
from auditengine import lib as lib
from auditengine import bootstrap as bs
from auditengine import extract as rr
from auditengine import render as rd

WIDE = "".join(map(chr, [0x8ba1, 0x5212, 0x4e8b, 0x9879, 0x53c2, 0x7167, 0x8868]))     # 审计事项参照表

MD_NARROW = """---
文书类型: 质量自查
---
# 自查表

| 项目 | 结论 |
| --- | --- |
| 取证 | 完备 |
| 定稿 | 未定稿 |
"""

MD_WIDE = """---
文书类型: %s
---
# 参照表

| 事项编号 | 事项名称 | 专业审计 | 业务分类 | 审计事项 | 事项说明摘要 | 状态 | 引用条目 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SX-001 | 建设程序 | 政府投资 | 五·建设实施 | 未批先建 | 未取得施工许可即开工 | 本局口径 | DS-0115 |
"""


def render(root, text, name):
    proj = bs.ensure_project(root, "2026-060", "某某局", "预算执行审计")
    md = proj / "02_准备" / (name + ".md")
    md.write_text(text, encoding="utf-8")
    return md, rd.render(md, root=root)


class TableRenderTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        bs.bootstrap_root(self.root)
        self.addCleanup(self._tmp.cleanup)

    def test_every_md_table_becomes_a_real_docx_table(self):
        doc = dd.Document(str(render(self.root, MD_NARROW, "窄表")[1]))
        self.assertEqual(len(doc.tables), 1)
        table = doc.tables[0]
        self.assertEqual((len(table.rows), len(table.columns)), (3, 2))
        self.assertEqual(table.cell(1, 1).text, "完备")
        self.assertTrue(table.cell(0, 0).paragraphs[0].runs[0].bold, "表头应加粗")
        self.assertTrue(table.cell(0, 0).paragraphs[0].runs[0].font.name,
                        "表头单元格没落地字体，等于交给 Word 默认")

    def test_wide_table_shrinks_font_and_splits_width(self):
        doc = dd.Document(str(render(self.root, MD_WIDE % WIDE, "宽表")[1]))
        table = doc.tables[0]
        params = rd.load_format_params(self.root)
        run = table.cell(1, 5).paragraphs[0].runs[0]
        self.assertEqual(run.font.size.pt, params["note_size"],
                         "八列以上改用版式文件的说明文字字号，不新设字号")
        total = sum(c.width.cm for c in table.columns)
        usable = rd._usable_width_cm(doc)
        self.assertLessEqual(round(total, 1), round(usable + 0.2, 1),
                             "列宽合计不得超出可用版心，否则 Word 会重排挤字")

    def test_no_whitespace_only_cell_after_render(self):
        doc = dd.Document(str(render(self.root, MD_WIDE % WIDE, "残渣检查")[1]))
        cells = [c.text for r in doc.tables[0].rows for c in r.cells]
        self.assertFalse([c for c in cells if c and not c.strip()],
                         "出现纯空白单元格：多半是字符串拼接把引号当内容写进去了")

    def test_read_docx_still_agrees_with_md_after_table_render(self):
        md, out = render(self.root, MD_NARROW, "回读")
        doc_lines = rr.extract(out)
        self.assertTrue(any("取证" in l and "完备" in l for l in doc_lines), doc_lines)
        diff = rr.diff_with_md(out, md)
        changed = [d for d in diff if d[0] == "changed"]
        self.assertEqual(changed, [], "表格改成真表格后回读应与 md 一致，否则手改回收流程断了")


if __name__ == "__main__":
    unittest.main(verbosity=2)
