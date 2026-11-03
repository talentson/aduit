# -*- coding: utf-8 -*-
"""端到端验收（规格 §8 六项）。先在临时目录开发，脚本齐备后移入 tests/。"""
import sys
import tempfile
import unittest
from pathlib import Path

SK = Path(r"C:\Users\admin\.qoder-cn\skills\audit-standards")
from auditengine import lib as lib  # noqa: E402
from auditengine import bootstrap as bs  # noqa: E402
from auditengine import ledger as ld  # noqa: E402
from auditengine import gates as cp  # noqa: E402


def _write(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


class Fixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        bs.bootstrap_root(self.root)
        self.proj = bs.ensure_project(self.root, "2026-001", "某某局", "预算执行审计")
        self.item = ld.add_item(self.root, "2026-001", {
            "事项名称": "三公经费", "对应实施方案条目": "第二节一",
            "审计目标": "核实接待费合规性", "拟用审计方法": "账表核查与凭证抽查"})
        (self.root / "_系统" / "法规库" / "审计法.txt").write_text(
            "第四十九条 审计机关应当…", encoding="utf-8")
        self.issue = ld.add_issue(self.root, "2026-001", {
            "来源事项": self.item, "问题标题": "超标准接待",
            "问题大类": "二·采购招标", "问题类型": "2.4 招标程序不合规", "风险等级": "高风险", "问题类别": "违反中央八项规定精神", "依据法规": "《中华人民共和国审计法》",
            "依据条款": "第四十九条", "依据全文状态": "有全文", "依据来源": "本地法规库",
            "底稿编号": "DG-001", "证据编号": "ZJ-001",
            "处理方式": "不予处理", "整改要求": "清退并完善制度",
            "整改状态": "未整改", "流转状态": "草拟", "责任类型": "不适用"})
        _write(self.proj / "03_实施" / "底稿" / "DG-001_超标准接待.md",
               "# DG-001\n\n## 复核意见\n- 复核人：张三\n- 日期：2026-10-05\n")
        (self.proj / "03_实施" / "证据" / "ZJ-001_接待清单.pdf").write_bytes(b"%PDF-1.4")
        self.addCleanup(self._tmp.cleanup)

    def prepare(self):
        _write(self.proj / "02_准备" / "审计实施方案.md", "# 实施方案\n覆盖 SX-001")
        _write(self.proj / "02_准备" / "审前调查了解记录.md", "# 审前调查\n内容")
        _write(self.proj / "02_准备" / "审计通知书.md", "---\n送达日期: 2026-09-20\n---\n正文")
        _write(self.proj / "02_准备" / "提供资料通知书.md", "---\n送达日期: 2026-09-20\n---\n正文")
        _write(self.proj / "02_准备" / "被审计单位承诺书.md", "---\n签收日期: 2026-09-21\n---\n承诺")
# 新门禁要求填进点日，否则三日送达检查无从判定
        card = self.proj / "00_项目信息.md"
        card.write_text(card.read_text(encoding="utf-8")
                        .replace("- 进点日：", "- 进点日：2026-09-25"), encoding="utf-8")



class AcceptanceTest(Fixture):
    def test_01_full_lifecycle_walk(self):
        """按阶段推进：每阶段先证缺件时阻断（2），补齐后放行（非 2）。
        夹具里底稿与证据已建好，所以不能一上来就断言实施阶段被阻断——那样是
        用错前提逼实现就范。改为主动制造缺件再补回。"""
        self.assertEqual(cp.exit_code(cp.run_all(self.root, "2026-001")), 2,
                         "空骨架必须被阻断，否则门禁形同虚设")
        # 准备：缺实施方案/通知书/承诺书 → 阻断；补齐 → 放行
        self.assertEqual(cp.exit_code(cp.run_stage_gates(self.root, "2026-001", "准备")), 2)
        self.prepare()
        self.assertNotEqual(cp.exit_code(cp.run_stage_gates(self.root, "2026-001", "准备")), 2)
        # 实施：先删掉被引用的底稿制造缺件 → 阻断；补回 → 放行
        draft = self.proj / "03_实施" / "底稿" / "DG-001_超标准接待.md"
        draft.unlink()
        self.assertEqual(cp.exit_code(cp.run_stage_gates(self.root, "2026-001", "实施")), 2)
        _write(draft, "# DG-001\n\n## 复核意见\n- 复核人：张三\n- 日期：2026-10-05\n")
        self.assertNotEqual(cp.exit_code(cp.run_stage_gates(self.root, "2026-001", "实施")), 2)
        # 报告：无征求意见稿与复核留痕 → 阻断
        self.assertEqual(cp.exit_code(cp.run_stage_gates(self.root, "2026-001", "报告")), 2)
        _write(self.proj / "04_报告" / "审计报告征求意见稿.md",
               "---\n发出日期: 2026-10-08\n视为无异议: 是\n---\n正文\n\n"
               "## 复核意见\n- 复核人：张三\n- 日期：2026-10-09\n\n"
               "## 审理意见\n- 复核人：李四\n- 日期：2026-10-10\n")
        self.assertEqual(
            [f.code for f in cp.run_stage_gates(self.root, "2026-001", "报告")], [],
            "征求意见稿齐件后报告阶段仍报缺项")
        # 整改：已定稿问题缺到期日 → 阻断；补到期日 → 放行
        ld.update_issue(self.root, "2026-001", self.issue, {"流转状态": "定稿"})
        self.assertEqual(cp.exit_code(cp.run_stage_gates(self.root, "2026-001", "整改")), 2)
        ld.update_issue(self.root, "2026-001", self.issue, {"整改到期日": "2026-12-31"})
        self.assertNotEqual(cp.exit_code(cp.run_stage_gates(self.root, "2026-001", "整改")), 2)
        # 处理：台账改成"审计决定"却没有决定书 → 阻断；决定书缺救济途径 → 仍阻断；
        # 补齐救济途径 → 放行。规格 §8.1 要六个阶段门禁各触发一次，
        # 处理与归档此前从没被走过，等于两条分支的规则从未被执行过就宣称验收通过。
        ld.update_issue(self.root, "2026-001", self.issue, {"处理方式": "审计决定"})
        codes = [f.code for f in cp.run_stage_gates(self.root, "2026-001", "处理")]
        self.assertIn("DECISION_DOC_MISSING", codes, str(codes))
        self.assertEqual(cp.exit_code(cp.run_stage_gates(self.root, "2026-001", "处理")), 2)
        decision = self.proj / "04_报告" / "审计决定书.md"
        _write(decision, "---\n文书类型: 审计决定书\n成文日期: 2026-10-20\n---\n"
                         "依据《中华人民共和国审计法》第四十九条，决定如下：收缴超标准接待资金。\n")
        codes = [f.code for f in cp.run_stage_gates(self.root, "2026-001", "处理")]
        self.assertIn("DECISION_RELIEF_MISSING", codes,
                      "决定书已存在但不告知救济途径必须单独拦下：" + str(codes))
        self.assertNotIn("DECISION_DOC_MISSING", codes, str(codes))
        _write(decision, "---\n文书类型: 审计决定书\n成文日期: 2026-10-20\n---\n"
                         "依据《中华人民共和国审计法》第四十九条，决定如下：收缴超标准接待资金。\n\n"
                         "如不服本决定，可在接到本决定书之日起 60 日内依法申请行政复议，"
                         "或自收到之日起 6 个月内向人民法院提起行政诉讼。\n")
        self.assertEqual(
            [f.code for f in cp.run_stage_gates(self.root, "2026-001", "处理")], [],
            "决定书齐件后处理阶段仍报缺项")
        # 归档：无卷内目录 + 问题未闭环 → 阻断；卷内目录列出并不存在的件 → 仍阻断
        # （目录"存在"不等于目录"对得上"，这一步防的是把建档当放行）；补齐并销号 → 放行。
        codes = [f.code for f in cp.run_stage_gates(self.root, "2026-001", "归档")]
        self.assertIn("ARCHIVE_MISMATCH", codes, str(codes))
        self.assertIn("ARCHIVE_OPEN_ISSUE", codes, str(codes))
        self.assertIn("CLOSEOUT_MISSING", codes, str(codes))
        archive = self.proj / "06_归档"
        catalog = archive / "卷内文件目录.md"
        _write(catalog, "# 卷内文件目录\n\n"
                        "| 序号 | 文件名称 |\n|---|---|\n"
                        "| 1 | DG-001_超标准接待.md |\n| 2 | ZJ-002_付款凭证.pdf |\n")
        codes = [f.code for f in cp.run_stage_gates(self.root, "2026-001", "归档")]
        self.assertIn("ARCHIVE_MISMATCH", codes,
                      "卷内目录凭空列了一件不存在的归档件，必须仍被拦下：" + str(codes))
        ld.update_issue(self.root, "2026-001", self.issue, {
            "整改状态": "已销号", "佐证材料路径": "03_实施/证据/ZJ-001_接待清单.pdf"})
        _write(archive / "结项小结.md", "# 结项小结\n\n项目已完成，问题已销号。\n")
        _write(archive / "审计报告定稿.md", "---\n文书类型: 归档文件\n---\n正文\n")
        _write(catalog, "# 卷内文件目录\n\n"
                        "| 序号 | 文件名称 |\n|---|---|\n"
                        "| 1 | DG-001_超标准接待.md |\n| 2 | ZJ-001_接待清单.pdf |\n"
                        "| 3 | 审计报告定稿.md |\n")
        # 销号之后归档还差一份整改结果报告（RECTIFY_REPORT_MISSING，2026-10-28 口径：
        # 有闭环才要求）。走查必须把它带上，否则"归档放行"是绕过新门禁得到的。
        codes = [f.code for f in cp.run_stage_gates(self.root, "2026-001", "归档")]
        self.assertIn("RECTIFY_REPORT_MISSING", codes, str(codes))
        _write(self.proj / "05_整改" / "整改结果报告.md",
               "---\n文书类型: 整改结果报告\n成文日期: 2026-10-31\n---\n"
               "WT-001 已清退并完善制度，佐证见 ZJ-001；截止 2026-10-31 已销号 1 项。\n")
        findings = cp.run_stage_gates(self.root, "2026-001", "归档")
        self.assertEqual([f"{f.code}:{f.message}" for f in findings], [],
                         "归档阶段未放行")
        # 索引：build_index 按计划契约返回文本，落盘由 CLI --index 负责
        text = cp.build_index(self.root, "2026-001")
        self.assertIsInstance(text, str)
        for section in ("各阶段缺失项", "台账统计", "程序性时限"):
            self.assertIn(section, text, f"索引缺少「{section}」一节")

    def test_02_chain_break_injection(self):
        base = [f.code for f in cp.run_chain_gates(self.root, "2026-001")]
        self.assertNotIn("DG_MISSING", base, "前置条件：干净链不应报缺底稿")
        (self.proj / "03_实施" / "底稿" / "DG-001_超标准接待.md").unlink()
        self.assertIn("DG_MISSING", [f.code for f in cp.run_chain_gates(self.root, "2026-001")])
        _write(self.proj / "03_实施" / "底稿" / "DG-001_超标准接待.md", "# 补回")
        ld.update_issue(self.root, "2026-001", self.issue, {"依据法规": "《不存在的条例》"})
        codes = [f.code for f in cp.run_chain_gates(self.root, "2026-001")]
        self.assertIn("REG_MISSING", codes, "法规库无对应全文必须报 REG_MISSING")

    def test_03_docx_roundtrip_with_manual_edit(self):
        from auditengine import extract as rr
        from auditengine import render as rd
        md = self.proj / "04_报告" / "审计报告.md"
        _write(md, "---\n文书类型: 审计报告\n成文日期: 2026-10-20\n落款单位: 某某审计局\n---\n"
                    "# 审计报告\n\n## 一、审计发现问题\n\nWT-001 超标准接待 2.3 万元。\n")
        docx = rd.render(md, root=self.root)
        import docx as dd
        d = dd.Document(str(docx))
        for p in d.paragraphs:
            if "超标准接待" in p.text:
                p.text = "WT-001 超标准公务接待 2.3 万元（人工修订）"
        d.save(str(docx))
        self.assertTrue(any("人工修订" in ln for ln in rr.extract(docx)), "手改内容必须能抽回")
        self.assertTrue(rr.diff_with_md(docx, md), "手改必须被 diff 识别")
        with self.assertRaises(rd.StaleTarget):
            rd.render(md, root=self.root)

    def test_04_offline_gate(self):
        ld.update_issue(self.root, "2026-001", self.issue, {"依据来源": "联网核对"})
        self.assertIn("UNAUTHORIZED_ONLINE_SOURCE",
                      [f.code for f in cp.run_offline_gate(self.root, "2026-001")])

    def test_05_csv_encoding_bom(self):
        for p in (self.root / "_系统" / "项目台账.csv",
                  self.proj / "问题台账.csv", self.proj / "事项清单.csv"):
            self.assertTrue(p.exists(), f"缺 {p.name}")
            self.assertEqual(p.read_bytes()[:3], b"\xef\xbb\xbf", f"{p.name} 无 BOM")

    def test_06_skill_routing_contracts(self):
        from auditengine import doc_contract as sd
        problems = [x for x in sd.check_all() if "触发词重叠" in x]
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
