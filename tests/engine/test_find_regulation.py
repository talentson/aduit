# -*- coding: utf-8 -*-
"""find_regulation 契约测试：全称可命中、相近法规不误配、条款号需正文验证、同名歧义要报出来。
补这些用例的原因是实现原本只按文件名单向包含匹配，而 REG_MISSING 的严重性取决于
"匹配得上"与"匹配得对"两件事同时成立。"""
import sys
import tempfile
import unittest
from pathlib import Path

from auditengine import lib as lib


class FindRegulationTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        d = self.root / "_系统" / "法规库"
        d.mkdir(parents=True)
        (d / "审计法.txt").write_text("第四十九条 审计机关对被审计单位…", encoding="utf-8")
        (d / "审计法实施条例.txt").write_text("第二十条 审计机关应当…", encoding="utf-8")
        (d / "国家审计准则.txt").write_text("第八条 审计组应当编制审计实施方案…", encoding="utf-8")
        self.addCleanup(self._tmp.cleanup)

    def test_full_name_matches_short_filename(self):
        path, status = lib.find_regulation(self.root, "《中华人民共和国审计法》")
        self.assertIsNotNone(path, "台账全称对简称文件名必须命中（单向包含会永远命不中）")
        self.assertEqual(status, "contained")
        self.assertEqual(Path(path).name, "审计法.txt")

    def test_exact_name_wins_over_contained(self):
        path, status = lib.find_regulation(self.root, "《审计法》")
        self.assertEqual(status, "exact")
        self.assertEqual(Path(path).name, "审计法.txt")

    def test_implementation_regulation_not_confused_with_law(self):
        # 双向包含若不做最具体排序，《实施条例》会去匹配《法》的文本并当作有全文
        path, status = lib.find_regulation(self.root, "《中华人民共和国审计法实施条例》")
        self.assertIsNotNone(path, "应命中更具体的 审计法实施条例.txt")
        self.assertEqual(Path(path).name, "审计法实施条例.txt")

    def test_clause_absent_downgrades_to_none(self):
        # 文件在，但没有那一条 —— 只按文件名判"有全文"是不合格的检查
        path, status = lib.find_regulation(self.root, "《中华人民共和国审计法》", clause="第六十六条")
        self.assertIsNone(path)
        self.assertEqual(status, "none")

    def test_clause_present_accepts(self):
        path, status = lib.find_regulation(self.root, "《中华人民共和国审计法》", clause="第四十九条")
        self.assertEqual(Path(path).name, "审计法.txt")
        self.assertIn(status, ("exact", "contained"))

    def test_missing_regulation_returns_none(self):
        path, status = lib.find_regulation(self.root, "《党政机关厉行节约反对浪费条例》")
        self.assertIsNone(path)
        self.assertEqual(status, "none")

    def test_absent_library_dir_returns_none(self):
        root2 = Path(tempfile.mkdtemp())
        path, status = lib.find_regulation(root2, "《审计法》")
        self.assertIsNone(path)
        self.assertEqual(status, "none")

    def test_ambiguous_two_similar_names_are_not_silently_picked(self):
        # 真实场景：法规库里同时有《经济责任审计规定》与《经济责任审计办法》，
        # 台账只写"经济责任审计"。两者等长且都是查询词的扩展，
        # 任选其一等于猜适用法规，必须显式歧义而不是静默挑一个。
        d = self.root / "_系统" / "法规库"
        (d / "经济责任审计规定.txt").write_text("第十条", encoding="utf-8")
        (d / "经济责任审计办法.txt").write_text("第十条", encoding="utf-8")
        path, status = lib.find_regulation(self.root, "《经济责任审计》")
        self.assertEqual(status, "ambiguous")
        self.assertIsNone(path)

    def test_check_project_still_blocks_unmatched_basis(self):
        # 回归锁：find_regulation 改成返回元组后，调用点若写成 `if not found`
        # 会因元组恒真而让 REG_MISSING 静默失效。这里直接用门禁函数验一次。
        from auditengine import bootstrap as bs
        from auditengine import ledger as ld
        from auditengine import gates as cp
        bs.bootstrap_root(self.root)
        proj = bs.ensure_project(self.root, "2026-002", "某某局", "预算执行审计")
        item = ld.add_item(self.root, "2026-002", {"事项名称": "会议费"})
        draft = proj / "03_实施" / "底稿" / "DG-001_会议费.md"
        draft.parent.mkdir(parents=True, exist_ok=True)
        draft.write_text("# DG-001\n内容", encoding="utf-8")
        (proj / "03_实施" / "证据" / "ZJ-001_凭证.pdf").write_bytes(b"%PDF-1.4")
        ld.add_issue(self.root, "2026-002", {
            "来源事项": item, "问题标题": "会议费超支", "问题类别": "违反财政财务制度",
            "依据法规": "《中华人民共和国审计法》", "依据条款": "第六十六条",
            "依据全文状态": "有全文", "依据来源": "本地法规库",
            "底稿编号": "DG-001", "证据编号": "ZJ-001",
            "处理方式": "不予处理", "整改要求": "r", "整改状态": "未整改",
            "流转状态": "草拟", "责任类型": "不适用"})
        codes = [f.code for f in cp.run_chain_gates(self.root, "2026-002")]
        self.assertIn("REG_MISSING", codes, "条款号在全文中不存在时必须报 REG_MISSING")


class RegulationConflictTest(unittest.TestCase):
    """歧义必须点名冲突文件，否则用户只被告知"要唯一化"而无从下手。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        d = self.root / "_系统" / "法规库"
        d.mkdir(parents=True)
        (d / "审计法（2021修正）.txt").write_text("第四十九条", encoding="utf-8")
        (d / "审计法（2006修订）.txt").write_text("第四十五条", encoding="utf-8")
        self.addCleanup(self._tmp.cleanup)

    def test_conflicts_lists_both_files(self):
        got = sorted(lib.regulation_conflicts(self.root, "《中华人民共和国审计法》"))
        self.assertEqual(got, ["审计法（2006修订）.txt", "审计法（2021修正）.txt"])

    def test_no_conflicts_when_unique(self):
        self.assertEqual(lib.regulation_conflicts(self.root, "《不存在的东西》"), [])

    def test_gate_message_names_the_files(self):
        from auditengine import bootstrap as bs
        from auditengine import ledger as ld
        from auditengine import gates as cp
        bs.bootstrap_root(self.root)
        proj = bs.ensure_project(self.root, "2026-095", "某某局", "预算执行审计")
        item = ld.add_item(self.root, "2026-095", {"事项名称": "会费"})
        (proj / "03_实施" / "底稿").mkdir(parents=True, exist_ok=True)
        (proj / "03_实施" / "底稿" / "DG-001_会费.md").write_text("x", encoding="utf-8")
        (proj / "03_实施" / "证据").mkdir(parents=True, exist_ok=True)
        (proj / "03_实施" / "证据" / "ZJ-001_a.pdf").write_bytes(b"%PDF")
        ld.add_issue(self.root, "2026-095", {
            "来源事项": item, "问题标题": "会费列支不当", "问题类别": "管理不规范",
            "依据法规": "《中华人民共和国审计法》", "依据条款": "第四十九条",
            "依据全文状态": "有全文", "依据来源": "本地法规库",
            "底稿编号": "DG-001", "证据编号": "ZJ-001",
            "处理方式": "不予处理", "整改要求": "r", "整改状态": "未整改",
            "流转状态": "草拟", "责任类型": "不适用"})
        hit = [f for f in cp.run_chain_gates(self.root, "2026-095")
               if f.code == "REG_AMBIGUOUS"]
        self.assertEqual(len(hit), 1)
        self.assertIn("2021修正", hit[0].message)
        self.assertIn("2006修订", hit[0].message)


if __name__ == "__main__":
    unittest.main(verbosity=2)
