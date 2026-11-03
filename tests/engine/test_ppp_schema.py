# -*- coding: utf-8 -*-
"""PPP 项目实测暴露的结构性缺陷的回归测试。

来源：用本市 PPP 项目审计在用清单（151 行、24 列 + 证据明细 918 行、20 列）实测，
原 23 列问题台账拒绝写入（缺 问题大类/问题类型/风险等级/三标注），
且一个全市项目内含几十个被审计主体而模型只支持一个，证据也无容身之处。
"""
import sys
import tempfile
import unittest
from pathlib import Path

from auditengine import lib as lib
from auditengine import bootstrap as bs
from auditengine import ledger as ld
from auditengine import gates as cp

REAL_ROW = {
    "来源事项": "SX-001", "所属区域": "乐平市", "项目名称": "某旅游综合开发PPP项目",
    "实施机构": "乐平市住建局", "责任单位": "某SPV公司",
    "问题标题": "政府付费与绩效结果脱钩",
    "问题大类": "七·隐性债务与财政风险", "问题类型": "7.2 形成政府债务风险",
    "风险等级": "高风险", "问题类别": "违反财政财务制度",
    "业务阶段": "P5-运营移交", "分析维度": "5-1运营绩效达标情况",
    "行为时点": "2025-06-30", "穿透分析": "付费未与考核结果挂钩",
    "本质发现": "变相形成政府债务", "制度建议": "付费与绩效强制挂钩",
    "依据法规": "《政府和社会资本合作项目财政管理暂行办法》",
    "依据条款": "第十五条", "依据全文状态": "缺失", "依据来源": "待补",
    "底稿编号": "DG-001", "处理方式": "报告披露", "报告编号": "BG-001",
    "整改要求": "付费与绩效挂钩整改", "整改状态": "未整改",
    "流转状态": "草拟", "责任类型": "不适用",
}


class PppSchemaTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        bs.bootstrap_root(self.root)
        self.proj = bs.ensure_project(self.root, "2026-200", "某市PPP", "专项审计调查")
        self.item = ld.add_item(self.root, "2026-200", {
            "事项名称": "隐性债务", "对应实施方案条目": "第三节",
            "审计目标": "核实变相举债", "拟用审计方法": "资金链穿透",
            "完成状态": "已完成"})
        (self.proj / "03_实施" / "底稿" / "DG-001_隐性债务.md").write_text("x", encoding="utf-8")
        self.addCleanup(self._tmp.cleanup)

    def test_real_ppp_row_can_be_stored(self):
        wid = ld.add_issue(self.root, "2026-200", dict(REAL_ROW))
        row = ld.query_issue(self.root, "2026-200", 问题编号=wid)[0]
        for field in ("问题大类", "问题类型", "风险等级", "所属区域", "实施机构",
                      "责任单位", "业务阶段", "分析维度", "行为时点",
                      "穿透分析", "本质发现", "制度建议"):
            self.assertEqual(row[field], REAL_ROW[field], f"{field} 写入后被丢弃")

    def test_category_is_required_by_gates(self):
        row = dict(REAL_ROW)
        row["问题大类"] = ""
        wid = ld.add_issue(self.root, "2026-200", row)
        codes = [f.code for f in cp.run_chain_gates(self.root, "2026-200")]
        self.assertIn("CATEGORY_MISSING", codes)

    def test_evidence_ledger_satisfies_chain(self):
        """证据明细表里有指向本问题的行，就应认作已取证（字段里不必再塞编号）。"""
        wid = ld.add_issue(self.root, "2026-200", dict(REAL_ROW))
        before = [f.code for f in cp.run_chain_gates(self.root, "2026-200")]
        self.assertIn("ZJ_MISSING", before)
        eid = ld.add_evidence(self.root, "2026-200", {
            "问题编号": wid, "底稿编号": "DG-001", "证据序号": "1",
            "证据名称": "付费拨付明细表", "证据分类": "资金证据",
            "三标注": "科目5401/明细账政府付费/凭证2025-0337", "完整性": "完整"})
        self.assertTrue(eid.startswith("ZJ-"))
        after = [f.code for f in cp.run_chain_gates(self.root, "2026-200")]
        self.assertNotIn("ZJ_MISSING", after)

    def test_incomplete_evidence_is_warned(self):
        wid = ld.add_issue(self.root, "2026-200", dict(REAL_ROW))
        ld.add_evidence(self.root, "2026-200", {
            "问题编号": wid, "底稿编号": "DG-001", "证据序号": "1",
            "证据名称": "绩效考核台账", "完整性": "缺失"})
        warn = [f.code for f in cp.run_chain_gates(self.root, "2026-200")
                if f.level == "WARN"]
        self.assertIn("EVIDENCE_INCOMPLETE", warn)

    def test_old_ledger_header_migrates_without_losing_rows(self):
        """旧 23 列台账遇到新列定义必须补列而不是报错。"""
        old_header = ["问题编号", "来源事项", "问题标题", "事实描述", "涉及金额", "涉及期间",
                      "问题类别", "依据法规", "依据条款", "依据全文状态", "依据来源",
                      "底稿编号", "证据编号", "责任类型", "报告编号", "处理方式", "整改要求",
                      "整改到期日", "整改状态", "销号日期", "佐证材料路径", "流转状态",
                      "复核留痕路径"]
        p = self.proj / "问题台账.csv"
        lib.write_csv(p, [{k: "" for k in old_header} |
                         {"问题编号": "WT-900", "问题标题": "历史行",
                          "问题类别": "其他"}], old_header)
        bs.ensure_project(self.root, "2026-200", "某市PPP", "专项审计调查")
        head = lib.read_csv(p, lib.ISSUE_HEADER)
        self.assertTrue(any(r["问题编号"] == "WT-900" for r in head), "迁移丢掉了历史行")
        self.assertIn("问题大类", head[0], "迁移未补齐新列")


if __name__ == "__main__":
    unittest.main(verbosity=2)
