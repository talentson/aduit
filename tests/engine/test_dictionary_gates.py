# -*- coding: utf-8 -*-
"""事项字典门禁测试（规格 2026-10-28 §10 第 3-5 项）。

每条码都要证明**触发路径可达**——写一条从没被任何输入触发的门禁，比没写更坏：
它给出"已经管住了"的假象。反向也要证：字典为空时一律不评，否则正式文本未到手
的每一天，所有项目都出不了文。
"""
import sys
import tempfile
import unittest
from pathlib import Path

from auditengine import lib as lib
from auditengine import bootstrap as bs
from auditengine import gates as cp
from auditengine import ledger as ld

PROJ = "2026-092"


def entry(code, name, status="本局口径", cat="测试专用分类", ext="", prof="测试专用审计"):
    row = {k: "" for k in lib.ITEM_DICT_HEADER}
    row.update({"条目号": code, "专业审计": prof, "业务分类": cat,
                "审计事项": name, "事项说明": "说明", "核验状态": status,
                "扩展说明": ext})
    return row


def declare(name, level="业务分类"):
    row = {k: "" for k in lib.CATEGORY_HEADER}
    row.update({"类别号": f"CAT-{abs(hash(name)) % 900 + 100}", "层级": level,
                "名称": name, "核验状态": "本局口径"})
    return row


class DictionaryGateTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        bs.bootstrap_root(self.root)
        self.proj = bs.ensure_project(self.root, PROJ, "某某局", "预算执行审计")
        item = ld.add_item(self.root, PROJ, {
            "事项名称": "预算编制", "对应实施方案条目": "第二节一",
            "审计目标": "核实", "拟用审计方法": "账表核查"})
        self.item = item
        self.issue = ld.add_issue(self.root, PROJ, {
            "来源事项": item, "问题标题": "测试专用问题", "问题类别": "管理不规范",
            "依据法规": "《审计法》", "依据条款": "第四十九条",
            "依据全文状态": "有全文", "依据来源": "本地法规库",
            "处理方式": "管理建议", "整改状态": "未整改", "流转状态": "草拟",
            "责任类型": "不适用"})
        (self.root / "_系统" / "法规库").mkdir(parents=True, exist_ok=True)
        (self.root / "_系统" / "法规库" / "审计法.txt").write_text("第四十九条", encoding="utf-8")
        self.addCleanup(self._tmp.cleanup)

    def write_dict(self, rows, cats, fname="事项字典_测试.csv"):
        lib.write_csv(self.root / lib.DICT_DIR / fname, rows, lib.ITEM_DICT_HEADER)
        lib.write_csv(self.root / lib.DICT_DIR / "类别登记.csv", cats, lib.CATEGORY_HEADER)

    def codes(self, stage=None):
        if stage:
            return {f.code for f in cp.run_stage_gates(self.root, PROJ, stage)}
        return {f.code for f in cp.run_invariant_gates(self.root, PROJ)}

    def cite(self, value, kind="issue", ident=None):
        if kind == "issue":
            ld.update_issue(self.root, PROJ, ident or self.issue, {"字典条目": value})
        else:
            ld.update_item(self.root, PROJ, ident or self.item, {"字典条目": value})

    # -------------------------------------------------- 空字典不阻断（反向可达性）
    def test_empty_dict_blocks_nothing_even_with_bad_reference(self):
        self.cite("DS-9999")
        self.assertNotIn("DICT_ENTRY_UNKNOWN", self.codes())
        self.assertNotIn("DICT_ID_DUPLICATE", self.codes())

    # -------------------------------------------------- 逐码证明能咬住
    def test_unknown_reference_is_error(self):
        self.write_dict([entry("DS-0001", "测试专用事项甲")],
                        [declare("测试专用分类"), declare("测试专用审计", "专业审计")])
        self.cite("DS-9999")
        self.assertIn("DICT_ENTRY_UNKNOWN", self.codes())

    def test_extension_without_reason_is_error(self):
        self.write_dict([entry("DS-0002", "测试专用扩展事项", status="本局扩展", ext="")],
                        [declare("测试专用分类")])
        self.cite("DS-0002")
        self.assertIn("DICT_EXT_UNEXPLAINED", self.codes())
        self.write_dict([entry("DS-0002", "测试专用扩展事项", status="本局扩展",
                               ext="字典无对应事项，按本科目自拟")],
                        [declare("测试专用分类")])
        self.assertNotIn("DICT_EXT_UNEXPLAINED", self.codes())

    def test_unverified_status_warns_only_after_entering_report(self):
        self.write_dict([entry("DS-0003", "测试专用待核事项", status="网络转录待核")],
                        [declare("测试专用分类")])
        self.cite("DS-0003")
        self.assertNotIn("DICT_UNVERIFIED_CITED", self.codes(),
                         "还在草拟就报 WARN，等于天天喊，最后没人看")
        ld.update_issue(self.root, PROJ, self.issue, {"流转状态": "定稿"})
        self.assertIn("DICT_UNVERIFIED_CITED", self.codes())

    def test_undeclared_category_is_error_but_empty_registry_is_not(self):
        self.write_dict([entry("DS-0004", "测试专用事项乙", cat="测试专用野分类")], [])
        self.assertNotIn("DICT_CATEGORY_UNDECLARED", self.codes(),
                         "类别登记表还是空的时候逐条报错，是把使用者挡在门外")
        self.write_dict([entry("DS-0004", "测试专用事项乙", cat="测试专用野分类")],
                        [declare("测试专用分类")])
        self.assertIn("DICT_CATEGORY_UNDECLARED", self.codes())

    def test_duplicate_id_across_version_files_is_error(self):
        self.write_dict([entry("DS-0005", "测试专用事项丙")], [declare("测试专用分类")])
        lib.write_csv(self.root / lib.DICT_DIR / "事项字典_第二版.csv",
                      [entry("DS-0005", "测试专用事项丁")], lib.ITEM_DICT_HEADER)
        codes = self.codes()
        self.assertIn("DICT_ID_DUPLICATE", codes)

    def test_malformed_id_is_error(self):
        self.write_dict([entry("DS-7", "测试专用坏号事项")], [declare("测试专用分类")])
        self.assertIn("DICT_ID_MALFORMED", self.codes())

    def test_plan_uncovered_warns_until_items_are_cited(self):
        self.write_dict([entry("DS-0006", "测试专用事项戊")], [declare("测试专用分类")])
        codes = cp.run_stage_gates(self.root, PROJ, "准备")
        self.assertIn("DICT_PLAN_UNCOVERED", {f.code for f in codes})
        self.cite("DS-0006", kind="item")
        codes = cp.run_stage_gates(self.root, PROJ, "准备")
        self.assertNotIn("DICT_PLAN_UNCOVERED", {f.code for f in codes})

    def test_dict_findings_survive_stage_advance(self):
        """字典门禁挂在不变量层：项目推进阶段后仍要咬住（历史上这类码会随阶段消失）。"""
        self.write_dict([entry("DS-0007", "测试专用事项己")], [declare("测试专用分类")])
        self.cite("DS-9999")
        for stage in ("实施", "报告", "整改", "归档"):
            self.assertIn("DICT_ENTRY_UNKNOWN", self.codes(stage), f"{stage} 阶段失检")


class DictionaryMigrationTest(unittest.TestCase):
    def test_old_ledger_gains_column_without_losing_rows(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        bs.bootstrap_root(root)
        proj = bs.ensure_project(root, PROJ, "某某局", "预算执行审计")
        path = proj / "问题台账.csv"
        old_header = [c for c in lib.ISSUE_HEADER if c != "字典条目"]
        row = {k: "" for k in old_header}
        row.update({"问题编号": "WT-001", "问题标题": "既有历史行", "流转状态": "草拟"})
        lib.write_csv(path, [row], old_header)
        bs.ensure_project(root, PROJ, "某某局", "预算执行审计")  # 幂等重跑触发表头迁移
        rows = lib.read_csv(path, lib.ISSUE_HEADER)
        self.assertEqual(len(rows), 1, "迁移把历史行弄丢了")
        self.assertEqual(rows[0]["问题标题"], "既有历史行")
        self.assertIn("字典条目", rows[0], "没有 字典条目 列，门禁无处可读")
        self.assertEqual(rows[0]["字典条目"], "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
