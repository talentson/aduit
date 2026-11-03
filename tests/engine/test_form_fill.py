# -*- coding: utf-8 -*-
"""表单类文书（审计取证单/工作底稿/任务清单等）按官方骨架填充的回归测试。

来源：审计署《主要审计文本参考格式》附件原件拆分出的 9 份官方表单模板
（技能包 `templates/`，bootstrap 播种到 `_系统\\模板\\`）。这批测试存在的理由：
渲染器原本对任何模板都先 `_clear_body`，官方表格骨架会被整个丢掉——"用了官方模板"
与"官方骨架进了文书"是两件事，只有断言骨架还在才算数。
"""
import unittest
from pathlib import Path

import helpers
from helpers import make_root

import docx as dd
from auditengine import render as rd
from auditengine import bootstrap as bs

QZD_MD = """---
文书类型: 审计取证单
编号: 景审资取证〔2026〕1号
项目名称: 某某PPP项目
被审计（调查）单位或个人: 某某社会资本方有限公司
审计（调查）事项: 项目资本金到位情况
审计（调查）事项摘要: @正文
审计人员: 张三、李四
编制日期: 2026年10月27日
---
一、某某公司认缴资本金 1000 万元，实际到位 700 万元。
二、其中 300 万元由财政垫付，构成虚假到位。
"""

DG_MD = """---
文书类型: 审计工作底稿
索引号: C-001
项目名称: 某某PPP项目
审计（调查）事项: 项目资本金到位情况
审计人员: 张三
编制日期: 2026年10月27日
审计过程: 调取社会资本方验资报告，与银行回单逐笔勾稽。
---
"""

RWMD_MD = """---
文书类型: 审计任务清单
项目名称: 某某PPP项目
审计组: 第一审计组
---
| 编号 | 审计实施方案确定的具体审计事项 | 计划时间安排 | 负责审计人员 | 执行情况 | 调整情况 | 是否完成（是/否） |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | SX-001 项目审批程序 | 8月上旬 | 张三 | 已完成 | 无 | 是 |
| 2 | SX-002 资本金到位 | 8月下旬 | 李四 | 已完成 | 无 | 是 |
"""


def cell_map(doc):
    """(行号, 列序) -> 文本，只用去重后的唯一格，合并区不重复计数。"""
    out = []
    for r, row in enumerate(doc.tables[0].rows):
        for c, cell in enumerate(rd._unique_cells(row)):
            out.append(((r, c), cell.text.strip()))
    return dict(out)


class FormFillTest(unittest.TestCase):
    def setUp(self):
        self.root, self.proj = make_root(self)
        self.tpl_dir = self.root / "_系统" / "模板"

    def write_md(self, text, name="表单.md"):
        md = self.proj / "03_实施" / name
        helpers._write(md, text)
        return md

    def render(self, text, name="表单.md"):
        out = rd.render(self.write_md(text, name), root=self.root)
        return dd.Document(str(out))

    # ---------------------------------------------------------------- 播种
    def test_official_templates_are_seeded(self):
        for name in rd.FORM_DOCS:
            self.assertTrue((self.tpl_dir / f"{name}.docx").is_file(),
                            f"{name}.docx 未播种，表单文书无从套骨架")

    def test_seed_never_overwrites_existing_template(self):
        target = self.tpl_dir / "审计取证单.docx"
        target.write_text("机关自己修订的版本", encoding="utf-8")
        bs.seed_official_templates(self.root)
        self.assertIn("机关自己修订", target.read_text(encoding="utf-8"),
                      "播种覆盖了机关模板，出文依据就不再是本局修订的那份")

    def test_task_list_carries_the_official_columns(self):
        """审计任务清单官方七栏；缺"计划时间安排/执行情况/调整情况/是否完成"就是没按官方走。"""
        doc = dd.Document(str(self.tpl_dir / "审计任务清单.docx"))
        head = [rd._norm_label(c.text) for c in rd._unique_cells(doc.tables[0].rows[0])]
        self.assertEqual(head[1:], ["审计实施方案确定的具体审计事项", "计划时间安排",
                                    "负责审计人员", "执行情况", "调整情况",
                                    "是否完成（是/否）"])
        self.assertEqual(doc.sections[0].page_width.cm > doc.sections[0].page_height.cm,
                         True, "官方任务清单是横向 A4")

    # ---------------------------------------------------------------- 取证单
    def test_evidence_form_keeps_official_skeleton(self):
        doc = self.render(QZD_MD)
        self.assertEqual(len(doc.tables), 1, "骨架表被丢弃：模板正文被清空了")
        self.assertEqual(len(doc.tables[0].rows), 7)
        labels = {rd._norm_label(c.text) for row in doc.tables[0].rows
                  for c in rd._unique_cells(row)}
        for need in ("项目名称", "被审计（调查）单位或个人", "审计（调查）事项",
                     "审计（调查）事项摘要", "审计人员", "编制日期",
                     "证据提供单位或个人意见"):
            self.assertIn(need, labels, f"官方栏目 {need} 不在了")

    def test_evidence_form_fills_values_into_the_adjacent_cells(self):
        doc = self.render(QZD_MD)
        cells = cell_map(doc)
        self.assertEqual(cells[(0, 1)], "某某PPP项目")
        self.assertEqual(cells[(1, 1)], "某某社会资本方有限公司")
        self.assertEqual(cells[(2, 1)], "项目资本金到位情况")
        self.assertEqual(cells[(4, 1)], "张三、李四")
        self.assertEqual(cells[(4, 3)], "2026年10月27日")

    def test_body_marker_pours_paragraphs_and_drops_guidance(self):
        doc = self.render(QZD_MD)
        summary = doc.tables[0].rows[3].cells[1].text
        self.assertIn("一、某某公司认缴资本金", summary)
        self.assertIn("二、其中 300 万元", summary)
        self.assertNotIn("对已有明确定性的问题", summary,
                         "官方占位说明没被清掉，对外就是一份带批注的取证单")

    def test_number_line_filled_and_page_blank_kept(self):
        doc = self.render(QZD_MD)
        head = doc.paragraphs[1].text
        self.assertTrue(head.startswith("编号：景审资取证〔2026〕1号"), head)
        self.assertIn("第     页（共    页）", head,
                      "页码空档是装订时手填的，不得被字段覆盖掉")

    def test_instruction_block_is_not_treated_as_a_field_area(self):
        doc = self.render(QZD_MD)
        whole = " ".join(p.text for p in doc.paragraphs)
        self.assertIn("说明：1．请你单位在", whole,
                      "官方说明条款被当成字段区改写，取证单的法定告知就丢了")

    def test_unmatched_field_refuses_output(self):
        md = QZD_MD.replace("编制日期: 2026年10月27日",
                            "编制日期: 2026年10月27日\n密级: 内部")
        path = self.write_md(md, "错位.md")
        with self.assertRaises(rd.RenderInputError) as ctx:
            rd.render(path, root=self.root)
        self.assertIn("密级", str(ctx.exception))
        self.assertFalse(path.with_suffix(".docx").exists(),
                         "字段无处安放时不得留下一份缺内容的文书")

    def test_body_without_marker_refuses_output(self):
        md = QZD_MD.replace("审计（调查）事项摘要: @正文", "审计（调查）事项摘要: 略")
        path = self.write_md(md, "无标记.md")
        with self.assertRaises(rd.RenderInputError):
            rd.render(path, root=self.root)
        self.assertFalse(path.with_suffix(".docx").exists())

    def test_missing_template_refuses_output(self):
        (self.tpl_dir / "审计取证单.docx").unlink()
        path = self.write_md(QZD_MD, "缺模板.md")
        with self.assertRaises(rd.RenderInputError) as ctx:
            rd.render(path, root=self.root)
        self.assertIn("模板", str(ctx.exception))
        self.assertFalse(path.with_suffix(".docx").exists())

    # ---------------------------------------------------------------- 底稿
    def test_draft_same_cell_keeps_column_name(self):
        doc = self.render(DG_MD)
        process = doc.tables[0].rows[3].cells[0].text
        self.assertTrue(process.startswith("审计过程"), process[:20])
        self.assertIn("调取社会资本方验资报告", process)
        self.assertNotIn("说明实施审计的主要步骤", process,
                         "占位说明与认定内容并存，出文就成了半成品")

    def test_draft_unfilled_column_keeps_official_guidance(self):
        doc = self.render(DG_MD)
        review = doc.tables[0].rows[5].cells[0].text
        self.assertIn("审核意见", review)
        self.assertIn("予以认可", review,
                      "没给的栏目不猜：官方指引留着，比空白一格更容易看出还没填")

    def test_draft_index_line_filled(self):
        doc = self.render(DG_MD)
        self.assertTrue(doc.paragraphs[1].text.startswith("索引号：C-001"),
                        doc.paragraphs[1].text[:20])

    # ---------------------------------------------------------------- 网格台账
    def test_grid_rows_written_into_official_rows(self):
        doc = self.render(RWMD_MD)
        table = doc.tables[0]
        self.assertEqual(len(table.rows), 10, "官方骨架 9 个空白行不该被增删")
        row1 = [c.text for c in rd._unique_cells(table.rows[1])]
        self.assertEqual(row1, ["1", "SX-001 项目审批程序", "8月上旬", "张三",
                               "已完成", "无", "是"])
        row2 = [c.text for c in rd._unique_cells(table.rows[2])]
        self.assertEqual(row2[1], "SX-002 资本金到位")
        self.assertEqual([c.text for c in rd._unique_cells(table.rows[3])][1], "",
                         "只给了两行数据，第三行必须还是空白")

    def test_grid_rows_beyond_official_blank_rows_are_cloned(self):
        """官方骨架只有 9 个空白行；第 10、11 行必须克隆骨架行补上，且是空白的新行。"""
        extra = "".join(
            f"| {n} | SX-00{n} 事项 | 9月 | 王五 | 进行中 | 无 | 否 |\n"
            for n in range(3, 12))
        doc = self.render(RWMD_MD + extra)
        rows = doc.tables[0].rows
        self.assertEqual(len(rows), 12, "9 空行用完后应克隆补行，且不多补")
        self.assertEqual([c.text for c in rd._unique_cells(rows[3])][1],
                         "SX-003 事项")
        self.assertEqual([c.text for c in rd._unique_cells(rows[11])][1],
                         "SX-0011 事项")
        self.assertEqual([c.text for c in rd._unique_cells(rows[11])][0], "11")

    def test_grid_doc_project_line_filled_before_row_lookup(self):
        doc = self.render(RWMD_MD)
        line = next((p.text for p in doc.paragraphs if "项目名称" in p.text), "")
        self.assertIn("项目名称：某某PPP项目", line)
        self.assertIn("审计组：第一审计组", line)

    def test_grid_header_must_match_official_columns(self):
        bad = RWMD_MD.replace("| 执行情况 | 调整情况 |", "| 完成情况 | 调整情况 |")
        path = self.write_md(bad, "错表头.md")
        with self.assertRaises(rd.RenderInputError) as ctx:
            rd.render(path, root=self.root)
        self.assertIn("执行情况", str(ctx.exception))
        self.assertFalse(path.with_suffix(".docx").exists())

    def test_evidence_form_rejects_grid_table(self):
        md = QZD_MD + "\n| 编号 | 事项 |\n| --- | --- |\n| 1 | 某 |\n"
        path = self.write_md(md, "错用.md")
        with self.assertRaises(rd.RenderInputError):
            rd.render(path, root=self.root)


class FeedbackDeadlineSlotTest(unittest.TestCase):
    """官方取证单"请你单位在 年 月 日前反馈意见"这一空档由 反馈期限 填写。

    官方格式本身就留了日期空位，过去只能打印后手写；`check_project.py` 的
    FEEDBACK_OVERDUE 又按 md 的 `反馈期限` 判期满，两处一致才不会出现
    "文书上写的日期"与"门禁算的日期"两套口径。没声明的一律不填——脚本不推算日期。
    """

    def setUp(self):
        self.root, self.proj = make_root(self)

    def render(self, text, name="期限.md"):
        md = self.proj / "03_实施" / name
        helpers._write(md, text)
        return dd.Document(str(rd.render(md, root=self.root)))

    def test_declared_deadline_fills_the_official_slot(self):
        doc = self.render(QZD_MD.replace("编制日期: 2026年10月27日",
                                        "编制日期: 2026年10月27日\n反馈期限: 2026-11-05"))
        line = [p.text for p in doc.paragraphs if "前反馈意见" in p.text]
        self.assertEqual(len(line), 1, [p.text[:20] for p in doc.paragraphs][:6])
        self.assertIn("2026年11月5日前反馈意见", line[0])
        self.assertIn("逾期未反馈的视为无异议", line[0])   # 后半句原样保留
        # 其余说明条目不得被顺手改写
        self.assertTrue(any("不得通过互联网" in p.text for p in doc.paragraphs))

    def test_deadline_declared_without_slot_is_refused(self):
        """骨架里没有反馈条款时不得静默丢掉这个字段——照本包的"宁可不出文"约定。"""
        md = self.proj / "03_实施" / "底稿期限.md"
        helpers._write(md, DG_MD.replace("索引号: C-001",
                                         "索引号: C-001\n反馈期限: 2026-11-05"))
        with self.assertRaises(rd.RenderInputError) as ctx:
            rd.render(md, root=self.root)
        self.assertIn("反馈期限", str(ctx.exception))

    def test_undeclared_deadline_leaves_the_slot_blank(self):
        doc = self.render(QZD_MD)
        line = [p.text for p in doc.paragraphs if "前反馈意见" in p.text]
        self.assertEqual(len(line), 1)
        self.assertNotIn("2026年", line[0], "没声明期限时脚本不许自己填一个日期")
        self.assertRegex(line[0], r"年\s*月\s*日前反馈意见")


class GridLedgersRoundTripTest(unittest.TestCase):
    """两份从未被渲染过的网格台账：外部调查台账、未在审计报告中反映的问题清单。

    表头对齐检查与克隆补行原先只靠"审计任务清单"一条用例证明；剩下两份骨架
    从播种到出文没走过任何断言，栏目数不同、表头文字不同都可能直接崩在渲染里，
    而使用者第一次用才发现。表头从骨架读，不在测试里抄一份——抄了就是第四份副本。
    """

    GRID = ("外部调查台账", "未在审计报告中反映的问题清单")

    def setUp(self):
        self.root, self.proj = make_root(self)
        self.tpl_dir = self.root / "_系统" / "模板"

    def head(self, name):
        """骨架栏目名：官方标签是竖排换行的（"调查\\n时间"），md 里写成一行，
        比对口径直接用渲染器的 _norm_label，不在测试里另定一套"什么叫一致"。
        """
        doc = dd.Document(str(self.tpl_dir / (name + ".docx")))
        return [c.text.strip() for c in rd._unique_cells(doc.tables[0].rows[0])]

    def flat(self, cols):
        return ["".join(c.split()) for c in cols]

    def md_with(self, name, cols, n_data):
        flat = self.flat(cols)
        lines = ["---", "文书类型: %s" % name, "---"]   # 网格台账只有表，不写标题行
        lines.append("| " + " | ".join(flat) + " |")
        lines.append("|" + "|".join([" --- "] * len(flat)) + "|")
        for i in range(n_data):
            vals = ["%s-%02d" % (flat[0], i + 1)] + ["填写值%d" % (j + 1)
                                                     for j in range(1, len(flat))]
            lines.append("| " + " | ".join(vals) + " |")
        return "\n".join(lines) + "\n"

    def test_each_grid_ledger_fills_and_clones_rows(self):
        for name in self.GRID:
            cols = self.head(name)
            self.assertGreaterEqual(len(cols), 3, "%s 骨架表头不足三栏，网格判定会失效" % name)
            flat = self.flat(cols)
            md = self.proj / "03_实施" / (name + ".md")
            helpers._write(md, self.md_with(name, cols, 12))
            doc = dd.Document(str(rd.render(md, root=self.root)))
            table = doc.tables[0]
            head_now = [c.text.strip() for c in rd._unique_cells(table.rows[0])]
            self.assertEqual([rd._norm_label(x) for x in head_now],
                             [rd._norm_label(x) for x in cols], "%s 表头被改写" % name)
            self.assertGreaterEqual(len(table.rows), 13,
                                    "%s 十二行数据没把骨架空行克隆够" % name)
            first = [c.text.strip() for c in rd._unique_cells(table.rows[1])]
            self.assertEqual(first[0], "%s-01" % flat[0], "%s 首行首列错位" % name)
            last = [c.text.strip() for c in rd._unique_cells(table.rows[12])]
            self.assertEqual(last[0], "%s-12" % flat[0], "%s 补出来的行没接上数据" % name)
            self.assertEqual(last[1], "填写值2", "%s 克隆行的列序与 md 不一致" % name)

    def test_swapped_header_is_refused_and_names_both_sides(self):
        for name in self.GRID:
            cols = self.head(name)
            flat = self.flat(cols)
            swapped = [flat[1], flat[0]] + flat[2:]
            lines = ["---", "文书类型: %s" % name, "---",
                     "| " + " | ".join(swapped) + " |",
                     "|" + "|".join([" --- "] * len(swapped)) + "|",
                     "| " + " | ".join(["x"] * len(swapped)) + " |"]
            md = self.proj / "03_实施" / (name + "_错表头.md")
            helpers._write(md, "\n".join(lines) + "\n")
            with self.assertRaises(rd.RenderInputError) as ctx:
                rd.render(md, root=self.root)
            msg = str(ctx.exception)
            self.assertIn("表头与官方骨架栏目不一致", msg, name)
            self.assertIn(rd._norm_label(cols[0]), msg, "%s 报错没点名骨架栏目" % name)
            self.assertIn(swapped[0], msg, "%s 报错没点名 md 写的栏目" % name)


class ParagraphFormSkeletonTest(unittest.TestCase):
    """笔录类、送达回证、承诺书：官方骨架是逐行印好的栏目，正文路径会把它们清空。

    实测过的形态：这四种骨架随包发布、`pick_template` 也命中，但因为不在 FORM_DOCS 里，
    渲染走的是普通正文路径——`_clear_body` 把 30 段（听证笔录）／20 段（谈话笔录）的
    官方栏目连同"问：""答："结构一并丢掉，产物只剩标题与 md 的两段，
    而且没有兜底标注、没有报错。送达回证被清掉，等于 通知书送达程序 的纸面凭据没了格式。
    """

    FORMS = {
        "审计听证笔录": ("案由", "听证地点"),
        "调查谈话笔录": ("谈话地点", "谈话时间"),
        "审计文书送达回证": ("送达方式", "送达文书名称和文号"),
        "被审计单位承诺书": ("单位负责人（签字）", "单位（盖章）"),
    }

    def setUp(self):
        self.root, self.proj = make_root(self)
        self.tpl_dir = self.root / "_系统" / "模板"

    def skeleton_para_count(self, name):
        return len([p for p in dd.Document(str(self.tpl_dir / (name + ".docx"))).paragraphs
                    if p.text.strip()])

    def _md(self, name, extra=""):
        a, b = self.FORMS[name]
        return ("---\n文书类型: %s\n%s: 某某\n%s: 某某某\n%s\n---\n" % (name, a, b, extra))

    def test_skeleton_lines_survive(self):
        for name in self.FORMS:
            md = self.proj / "02_准备" / (name + ".md")
            helpers._write(md, self._md(name))
            doc = dd.Document(str(rd.render(md, root=self.root)))
            paras = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
            self.assertGreaterEqual(
                len(paras), self.skeleton_para_count(name),
                "%s 的官方栏目行被清空了（骨架 %d 段，产物只剩 %d 段）"
                % (name, self.skeleton_para_count(name), len(paras)))
            joined = " ".join(paras)
            a, b = self.FORMS[name]
            for label in (a, b):
                self.assertIn(label.rstrip("（("), joined, "%s 丢了栏目 %s" % (name, label))
            self.assertIn("某某某", joined, "%s 元数据值没填进去" % name)

    def test_dialogue_body_lands_after_its_label(self):
        """谈话笔录的问答正文落在"问："之后，不覆盖官方印好的"答："与签名行。"""
        name = "调查谈话笔录"
        md = self.proj / "02_准备" / (name + "_正文.md")
        helpers._write(md, self._md(name, extra="问: @正文\n")
                       + "问：你的资本金实缴情况如何？\n\n答：实缴 700 万元。\n")
        doc = dd.Document(str(rd.render(md, root=self.root)))
        paras = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        joined = "\n".join(paras)
        self.assertIn("实缴 700 万元", joined)
        self.assertIn("答：", joined, "官方印好的答：行被顶掉了")
        self.assertGreaterEqual(len(paras), self.skeleton_para_count(name) + 1)

    def test_spaced_skeleton_labels_match_without_spaces(self):
        """官方栏目是竖排带空格的（"谈 话 人（签名）"），手抄少打一个空格是必然的。

        真机跑出来的形态：md 写 `谈 话 人（签名）: 张三` 也能被拒，报"找不到对应栏目"——
        逐字相等在这里不是严谨，是把填好的值丢掉。比对口径应与网格表头一致：去空白与冒号。
        """
        name = "调查谈话笔录"
        md = self.proj / "02_准备" / (name + "_空格.md")
        helpers._write(md, "---\n文书类型: %s\n谈话人（签名）: 张三\n"
                           "记录 人（签名）: 李四\n被谈话人（签名）: 王五\n---\n" % name)
        doc = dd.Document(str(rd.render(md, root=self.root)))
        joined = "\n".join(p.text for p in doc.paragraphs)
        self.assertIn("张三", joined, "去空格口径没生效，竖排栏目填不进去")
        self.assertIn("李四", joined)
        self.assertIn("王五", joined)

    def test_unknown_label_is_refused_not_dropped(self):
        for name in self.FORMS:
            md = self.proj / "02_准备" / (name + "_错栏.md")
            helpers._write(md, self._md(name, extra="这个栏目骨架里没有: 值\n"))
            with self.assertRaises(rd.RenderInputError) as ctx:
                rd.render(md, root=self.root)
            self.assertIn("这个栏目骨架里没有", str(ctx.exception), name)

    def test_body_without_slot_is_refused(self):
        md = self.proj / "02_准备" / "审计听证笔录_正文.md"
        helpers._write(md, self._md("审计听证笔录") + "主持人：宣布纪律。\n")
        with self.assertRaises(rd.RenderInputError) as ctx:
            rd.render(md, root=self.root)
        self.assertIn("@正文", str(ctx.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
