# -*- coding: utf-8 -*-
import sys, tempfile, unittest
from pathlib import Path
from auditengine import lib as lib
from auditengine import bootstrap as bs
from auditengine import ledger as ld


class LedgerTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        bs.bootstrap_root(self.root)
        self.proj = bs.ensure_project(self.root, "2026-001", "某某局", "预算执行审计")
        self.item = ld.add_item(self.root, "2026-001",
                                {"事项名称": "三公经费", "完成状态": "未开展"})
        self.addCleanup(self._tmp.cleanup)

    def _issue(self, **over):
        base = {"来源事项": self.item, "问题标题": "超标准接待", "问题类别": "违反中央八项规定精神",
                "依据法规": "《党政机关厉行节约反对浪费条例》", "依据条款": "第四条",
                "依据全文状态": "缺失", "依据来源": "待补",
                "处理方式": "报告披露", "整改要求": "清退并完善制度", "整改状态": "未整改",
                "流转状态": "草拟", "责任类型": "不适用"}
        base.update(over)
        return ld.add_issue(self.root, "2026-001", base)

    def test_rejects_out_of_range_enum(self):
        with self.assertRaises(ValueError):
            self._issue(整改状态="基本改了")

    def test_rejects_unknown_source_item(self):
        with self.assertRaises(ValueError) as ctx:
            self._issue(来源事项="SX-999")
        self.assertIn("SX-999", str(ctx.exception))

    def test_allows_other_source_item_as_warning_case(self):
        self.assertEqual(self._issue(来源事项="其他")[:3], "WT-")

    def test_responsibility_rejected_outside_economic_audit(self):
        with self.assertRaises(ValueError):
            self._issue(责任类型="直接责任")

    def test_responsibility_allowed_in_economic_audit(self):
        bs.ensure_project(self.root, "2026-002", "某某主任", "经济责任审计")
        self.assertEqual(ld.add_issue(self.root, "2026-002",
                       {**self._issue_base(), "责任类型": "直接责任"}), "WT-001")

    def _issue_base(self):
        return {"来源事项": "其他", "问题标题": "t", "问题类别": "其他",
                "依据法规": "《x》", "依据条款": "第1条", "依据全文状态": "缺失",
                "依据来源": "待补", "处理方式": "报告披露", "整改要求": "r",
                "整改状态": "未整改", "流转状态": "草拟", "责任类型": "不适用"}

    def test_closed_needs_evidence_path(self):
        iid = self._issue()
        with self.assertRaises(ValueError):
            ld.update_issue(self.root, "2026-001", iid, {"整改状态": "已销号"})

    def test_closed_with_missing_evidence_file_still_rejected(self):
        iid = self._issue()
        with self.assertRaises(ValueError):
            ld.update_issue(self.root, "2026-001", iid,
                            {"整改状态": "已销号", "佐证材料路径": "根本没有这个文件.pdf"})

    def test_closed_with_existing_evidence_passes(self):
        iid = self._issue(处理方式="不予处理")
        ev = self.proj / "05_整改" / "佐证1.pdf"
        ev.parent.mkdir(parents=True, exist_ok=True)
        ev.write_bytes(b"%PDF")
        rel = ev.relative_to(self.root).as_posix()
        ld.update_issue(self.root, "2026-001", iid,
                        {"整改状态": "已销号", "佐证材料路径": rel})

    def test_report_id_nullable_only_for_non_disclosure(self):
        for mode in ("不予处理", "管理建议"):
            iid = self._issue(处理方式=mode)
            ld.update_issue(self.root, "2026-001", iid, {"报告编号": ""})

    def test_report_id_required_when_disclosed(self):
        iid = self._issue(处理方式="报告披露")
        with self.assertRaises(ValueError) as ctx:
            ld.update_issue(self.root, "2026-001", iid, {"报告编号": ""})
        self.assertIn("报告编号", str(ctx.exception))
        ld.update_issue(self.root, "2026-001", iid, {"报告编号": "BG-001"})

    def test_update_unknown_id_lists_existing(self):
        iid = self._issue()
        with self.assertRaises(ValueError) as ctx:
            ld.update_issue(self.root, "2026-001", "WT-999", {"整改状态": "整改中"})
        self.assertIn(iid, str(ctx.exception))

    def test_query_filters_and_ledger_bom(self):
        iid = self._issue()
        rows = ld.query_issue(self.root, "2026-001", 问题编号=iid)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["问题标题"], "超标准接待")
        self.assertEqual((self.proj / "问题台账.csv").read_bytes()[:3], b"\xef\xbb\xbf")

    def test_item_lifecycle(self):
        second = ld.add_item(self.root, "2026-001", {"事项名称": "政府采购"})
        self.assertEqual(second, "SX-002")
        ld.update_item(self.root, "2026-001", second, {"完成状态": "进行中"})
        rows = ld.query_item(self.root, "2026-001", 完成状态="进行中")
        self.assertEqual([r["事项编号"] for r in rows], [second])
        with self.assertRaises(ValueError):
            ld.update_item(self.root, "2026-001", second, {"完成状态": "差不多完了"})
