# -*- coding: utf-8 -*-
"""审计事项数据字典脚本行为测试（规格 2026-10-28 §10 第 1-6 项）。

字典内容一律用合成条目（命名带"测试专用"）：署字典正式文本尚未到手，
拿网络转录的条目名做断言会把转录错误固化成"标准答案"。
"""
import re
import sys
import tempfile
import unittest
from pathlib import Path

from auditengine import lib as lib
from auditengine import bootstrap as bs
from auditengine import dictionary as dk
from auditengine import ledger as ld

SRC_ROWS = [{"审计事项": "测试专用事项甲", "说明": "未按项级细化"},
            {"审计事项": "测试专用事项乙", "说明": "收入挂往来"}]


def write_source(root, rows=SRC_ROWS, header=("审计事项", "说明")):
    src = root / "源表.csv"
    lib.write_csv(src, rows, list(header))
    return src


def import_args(root, src, 业务分类="测试专用分类"):
    return ["--root", str(root), "import", "--csv", str(src),
            "--name-col", "审计事项", "--desc-col", "说明",
            "--专业审计", "测试专用审计", "--业务分类", 业务分类]


class DictionaryImportTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        bs.bootstrap_root(self.root)
        self.addCleanup(self._tmp.cleanup)

    def dict_dir(self):
        return self.root / lib.DICT_DIR

    def test_skeleton_is_seeded(self):
        for name in ("事项字典_本局口径.csv", "类别登记.csv", "辅助词表.csv", "索引.md"):
            self.assertTrue((self.dict_dir() / name).is_file(), f"{name} 未随 bootstrap 建立")
        rows = lib.read_csv(self.dict_dir() / "事项字典_本局口径.csv", lib.ITEM_DICT_HEADER)
        self.assertEqual(rows, [], "新骨架应为空表，不能塞假条目")

    def test_import_adds_then_is_idempotent(self):
        src = write_source(self.root)
        self.assertEqual(dk.main(import_args(self.root, src)), 0)
        first, _ = lib.load_item_dict(self.root)
        self.assertEqual(len(first), 2, "两条候选都没进字典（read_source 键名对接失效过）")
        codes = sorted(r["条目号"] for r in first)
        self.assertEqual(dk.main(import_args(self.root, src)), 0)
        again, _ = lib.load_item_dict(self.root)
        self.assertEqual(sorted(r["条目号"] for r in again), codes, "重复导入改变了条目号")
        self.assertEqual(len(again), 2)

    def test_import_records_provenance(self):
        src = write_source(self.root)
        dk.main(import_args(self.root, src))
        rows, problems = lib.load_item_dict(self.root)
        self.assertEqual(problems, [])
        for row in rows:
            self.assertEqual(row["源文件SHA256"], lib.sha256_of(src), "指纹必须能追回源文件")
            self.assertEqual(row["来源文件"], "源表.csv")
            self.assertEqual(row["核验状态"], "本局口径")
            self.assertTrue(row["接收时间"].strip())
            self.assertTrue(row["事项说明"].strip(), "说明列没接上，条目成了光名字")

    def test_import_auto_declares_categories(self):
        src = write_source(self.root)
        dk.main(import_args(self.root, src))
        self.assertEqual(lib.declared_categories(self.root),
                         {"测试专用审计", "测试专用分类"})

    def test_import_missing_column_fails_without_writing(self):
        src = write_source(self.root)
        args = import_args(self.root, src) + ["--dry-run"]
        self.assertEqual(dk.main(args), 0)
        rows, _ = lib.load_item_dict(self.root)
        self.assertEqual(rows, [], "dry-run 不该落盘")
        bad = ["--root", str(self.root), "import", "--csv", str(src),
               "--name-col", "不存在的列", "--专业审计", "A", "--业务分类", "B"]
        self.assertEqual(dk.main(bad), 4)
        rows, _ = lib.load_item_dict(self.root)
        self.assertEqual(rows, [])

    def test_import_extension_requires_reason(self):
        src = write_source(self.root)
        args = import_args(self.root, src) + ["--status", "本局扩展"]
        self.assertEqual(dk.main(args), 4, "扩展条目不写说明就导入，等于绕过审计署的要求")
        args += ["--扩展说明", "字典无对应事项，按本科目自拟"]
        self.assertEqual(dk.main(args), 0)
        rows, _ = lib.load_item_dict(self.root)
        self.assertTrue(all(r["扩展说明"] for r in rows))


class DictionaryAddLookupTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        bs.bootstrap_root(self.root)
        self.addCleanup(self._tmp.cleanup)

    def add(self, **kv):
        args = ["--root", str(self.root), "add", "--专业审计", kv.get("专业审计", "测试专用审计"),
                "--业务分类", kv.get("业务分类", "测试专用分类"),
                "--事项", kv.get("事项", "测试专用事项丙")]
        if kv.get("状态"):
            args += ["--状态", kv["状态"]]
        if kv.get("扩展说明"):
            args += ["--扩展说明", kv["扩展说明"]]
        if kv.get("新增分类") or kv.get("业务分类", "测试专用分类") == "测试专用分类":
            args += ["--新增分类", "--分类说明",
                     kv.get("分类说明", "测试专用分类的说明")]
        return dk.main(args)

    def test_extension_without_reason_is_refused(self):
        self.assertEqual(self.add(状态="本局扩展"), 4)
        self.assertEqual(lib.load_item_dict(self.root)[0], [])

    def test_new_category_must_be_declared(self):
        args = ["--root", str(self.root), "add", "--专业审计", "测试专用审计",
                "--业务分类", "测试专用新分类", "--事项", "测试专用事项丁"]
        self.assertEqual(dk.main(args), 4, "默认拒绝新增业务分类，避免每人自造一层")
        self.assertEqual(dk.main(args + ["--新增分类", "--分类说明", "测试用新增层"]), 0)
        self.assertIn("测试专用新分类", lib.declared_categories(self.root))

    def test_add_same_path_is_noop(self):
        self.assertEqual(self.add(), 0)
        rows_a, _ = lib.load_item_dict(self.root)
        self.assertEqual(self.add(), 0)
        rows_b, _ = lib.load_item_dict(self.root)
        self.assertEqual(len(rows_a), len(rows_b) == 1)

    def test_lookup_finds_by_name_and_writes_report(self):
        self.add()
        self.assertEqual(dk.main(["--root", str(self.root), "lookup", "--kw", "测试专用事项"]), 0)
        reports = list((self.root / lib.DICT_DIR).glob("查询_*.md"))
        self.assertTrue(reports, "查询结果没落文件，一线无法复制条目号")
        text = reports[0].read_text(encoding="utf-8")
        self.assertIn("DS-0001", text)
        self.assertIn("测试专用分类", text)

    def test_aux_layer_does_not_pollute_items(self):
        src = self.root / "阶段.csv"
        lib.write_csv(src, [{"取值": "P1-决策"}, {"取值": "P5-运营移交"}], ["取值"])
        self.assertEqual(dk.main(["--root", str(self.root), "aux", "--csv", str(src),
                                  "--name-col", "取值", "--词表", "PPP五阶段"]), 0)
        rows, _ = lib.load_item_dict(self.root)
        self.assertEqual(rows, [], "辅助词表的内容混进了事项字典，两套坐标就毁了")
        aux = lib.read_csv(self.root / lib.DICT_DIR / "辅助词表.csv", lib.AUX_HEADER)
        self.assertEqual([r["取值"] for r in aux], ["P1-决策", "P5-运营移交"])
        self.assertEqual(dk.main(["--root", str(self.root), "aux", "--csv", str(src),
                                  "--name-col", "取值", "--词表", "PPP五阶段"]), 0)
        aux2 = lib.read_csv(self.root / lib.DICT_DIR / "辅助词表.csv", lib.AUX_HEADER)
        self.assertEqual(len(aux2), 2, "辅助词表重复导入应去重")


class DictionaryPlanCoverageTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        bs.bootstrap_root(self.root)
        self.proj = bs.ensure_project(self.root, "2026-091", "某某局", "预算执行审计")
        self.item = ld.add_item(self.root, "2026-091", {
            "事项名称": "预算编制", "对应实施方案条目": "第二节一",
            "审计目标": "核实细化程度", "拟用审计方法": "账表核查"})
        self.item2 = ld.add_item(self.root, "2026-091", {
            "事项名称": "收入执行", "对应实施方案条目": "第二节二",
            "审计目标": "核实完整性", "拟用审计方法": "国库对账"})
        src = write_source(self.root)
        dk.main(import_args(self.root, src))
        self.entry = lib.load_item_dict(self.root)[0][0]["条目号"]
        self.addCleanup(self._tmp.cleanup)

    def test_plan_renders_reference_table_and_lists_uncited(self):
        ld.update_item(self.root, "2026-091", self.item, {"字典条目": self.entry})
        self.assertEqual(dk.main(["--root", str(self.root), "plan", "--project", "2026-091"]), 1)
        out = self.proj / "02_准备" / "审计事项参照表.md"
        self.assertTrue(out.is_file())
        text = out.read_text(encoding="utf-8")
        self.assertIn(self.entry, text)
        self.assertIn("测试专用事项甲", text)
        self.assertIn("未挂接字典条目的事项（1 条）", text)
        self.assertIn(self.item2, text, "未挂接清单要点名到事项编号，否则使用者无从补")

    def test_plan_flags_bad_reference_and_returns_error(self):
        ld.update_item(self.root, "2026-091", self.item, {"字典条目": "DS-8888"})
        self.assertEqual(dk.main(["--root", str(self.root), "plan", "--project", "2026-091"]), 2)

    def test_plan_hints_use_an_unresolvable_placeholder_entry_id(self):
        """挂接动作示例里的条目号必须是照抄即报错的占位写法。

        门禁只查"号在不在字典里"：示例若写一个真实存在的号（如 DS-0007），
        使用者照抄后挂上的是别的事项，DICT_ENTRY_UNKNOWN 不会响——错误引用合法通过。
        """
        ld.update_item(self.root, "2026-091", self.item, {"字典条目": self.entry})
        dk.main(["--root", str(self.root), "plan", "--project", "2026-091"])
        text = (self.proj / "02_准备" / "审计事项参照表.md").read_text(encoding="utf-8")
        hints = [ln for ln in text.splitlines() if "挂接动作" in ln]
        self.assertTrue(hints, "未挂接段没写挂接动作指引")
        self.assertIn("DS-####", hints[0])
        cited = re.findall(r"DS-\d{4}", hints[0])
        self.assertEqual(cited, [],
                         "示例里出现了具体条目号，照抄就会挂到一个不存在或不相干的事项上："
                         + str(cited))
        self.assertEqual(re.findall(r"SX-\d{3}", hints[0]), [],
                         "示例里的事项编号也必须是占位，照抄会改错行")

    def _rename_dict_entry(self, entry_id, new_name):
        """把字典里某条的"审计事项"改掉，模拟批量导入后同号换内容。"""
        path = lib.item_dict_files(self.root)[0]
        rows = lib.read_csv(path)
        for r in rows:
            if r["条目号"] == entry_id:
                r["审计事项"] = new_name
        lib.write_csv(path, rows, lib.ITEM_DICT_HEADER)

    def test_plan_flags_drift_when_a_cited_id_now_points_elsewhere(self):
        """引用只存号，号还在水说明不了指向没变——重生成时必须把换了指向的号点名。"""
        ld.update_item(self.root, "2026-091", self.item, {"字典条目": self.entry})
        self.assertEqual(dk.main(["--root", str(self.root), "plan", "--project", "2026-091"]), 1)
        out = self.proj / "02_准备" / "审计事项参照表.md"
        self.assertNotIn("引用漂移", out.read_text(encoding="utf-8"))
        self._rename_dict_entry(self.entry, "换成了别的事项")
        rc = dk.main(["--root", str(self.root), "plan", "--project", "2026-091"])
        text = out.read_text(encoding="utf-8")
        self.assertIn("引用漂移", text)
        self.assertIn(self.entry, text)
        self.assertIn("换成了别的事项", text)
        self.assertNotEqual(rc, 0, "有漂移时 rc 不该是 0")

    def test_plan_without_drift_does_not_invent_one(self):
        ld.update_item(self.root, "2026-091", self.item, {"字典条目": self.entry})
        dk.main(["--root", str(self.root), "plan", "--project", "2026-091"])
        out = self.proj / "02_准备" / "审计事项参照表.md"
        rc = dk.main(["--root", str(self.root), "plan", "--project", "2026-091"])
        self.assertNotIn("引用漂移", out.read_text(encoding="utf-8"))
        self.assertEqual(rc, 1, "未挂接那条还在，drift 不该把它压掉")

    def test_coverage_reports_dict_absence_as_expected_state(self):
        empty = Path(tempfile.mkdtemp())
        bs.bootstrap_root(empty)
        bs.ensure_project(empty, "2026-091", "某某局", "预算执行审计")
        self.assertEqual(dk.main(["--root", str(empty), "coverage", "--project", "2026-091"]), 0)
        reports = list((empty / "_系统" / "日志").glob("dict_coverage_*.md"))
        self.assertTrue(reports)
        self.assertIn("预期状态", reports[0].read_text(encoding="utf-8"))

    def test_coverage_counts_citations(self):
        ld.update_item(self.root, "2026-091", self.item, {"字典条目": self.entry})
        self.assertEqual(dk.main(["--root", str(self.root), "coverage", "--project", "2026-091"]), 0)
        reports = sorted((self.root / "_系统" / "日志").glob("dict_coverage_*.md"))
        text = reports[-1].read_text(encoding="utf-8")
        self.assertIn("事项清单 2 条，其中有效挂接 1 条", text)


class SynonymClusterTest(unittest.TestCase):
    """同义条目只出候选清单，不自动合并——自动合并等于替使用者决定哪条是依据。

    真机形状：同一个"形成政府隐性债务"在三套编号下并存（DS-0023 无说明、
    DS-0055 题名带"◆7.2 "前缀、DS-0097 带 7.2 逐条说明），1113 条网络转录批次进来后更多。
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        bs.bootstrap_root(self.root)
        self.addCleanup(self._tmp.cleanup)

    def add(self, name, status="本局口径", cat="测试专用分类"):
        return dk.main(["--root", str(self.root), "add", "--专业审计", "测试专用审计",
                        "--业务分类", cat, "--事项", name, "--状态", status,
                        "--新增分类", "--分类说明", "测试用新增层"])

    def report_files(self):
        return sorted((self.root / lib.DICT_DIR).glob("同义候选_*.md"))

    def test_two_names_differing_only_by_numeric_prefix_cluster_together(self):
        self.add("形成政府隐性债务")
        self.add("◆7.2 形成政府隐性债务")
        self.assertEqual(dk.main(["--root", str(self.root), "synonyms"]), 0)
        reports = self.report_files()
        self.assertEqual(len(reports), 1, "命中同义必须落一份候选清单")
        text = reports[0].read_text(encoding="utf-8")
        self.assertIn("形成政府隐性债务", text)
        self.assertEqual(len(re.findall(r"DS-\d{4}", text)), 2, text)

    def test_distinct_names_produce_no_report(self):
        self.add("形成政府隐性债务")
        self.add("突破财政承受能力红线")
        self.assertEqual(dk.main(["--root", str(self.root), "synonyms"]), 0)
        self.assertEqual(self.report_files(), [],
                         "没有同义组却落报告，等于制造一份空壳文件让人以为查过")

    def test_same_path_duplicates_are_marked_and_sorted_first(self):
        """同名不同分类是字典分层的正常并列；同分类下同名才是重复，要标出来排前面。"""
        self.add("形成政府隐性债务")
        self.add("形成政府隐性债务", cat="另一个测试分类")   # 真重复要下面这条凑齐
        self.add("突破财政承受能力红线")
        self.add("突破财政承受能力红线", cat="另一个测试分类")  # 同名跨分类，不算重复
        path = lib.item_dict_files(self.root)[0]
        rows = lib.read_csv(path)
        dup = dict(rows[0])
        dup["条目号"] = "DS-9001"          # 与 rows[0] 同专业审计＋同业务分类＋同名
        rows.append(dup)
        lib.write_csv(path, rows, lib.ITEM_DICT_HEADER)
        rc = dk.main(["--root", str(self.root), "synonyms"])
        self.assertEqual(rc, 0)
        text = self.report_files()[0].read_text(encoding="utf-8")
        heads = [ln for ln in text.splitlines() if ln.startswith("## ")]
        self.assertEqual(len(heads), 2, "\n".join(heads))
        marked = [h for h in heads if "【同分类重复】" in h]
        self.assertEqual(len(marked), 1, str(heads))
        self.assertIn("形成政府隐性债务", marked[0])
        self.assertIn("【同分类重复】", heads[0], "重复组要排在清单最前")
        self.assertIn("同分类重复 1 组", text)
        clash_lines = [ln for ln in text.splitlines() if "同分类重名" in ln and ln.startswith("- `")]
        self.assertEqual(len(clash_lines), 2, "\n".join(clash_lines))
        self.assertNotIn("DS-0002", "".join(clash_lines),
                         "跨分类的同名不该标重名——那是字典分层的正常并列")

    def test_cluster_members_show_status_and_note_difference(self):
        """清单要把"该留哪条"的判断材料一次给齐：状态、有无说明、被引用次数。"""
        self.add("形成政府隐性债务", status="本局口径")
        self.add("◆7.2 形成政府隐性债务", status="网络转录待核")
        dk.main(["--root", str(self.root), "synonyms"])
        text = self.report_files()[0].read_text(encoding="utf-8")
        self.assertIn("网络转录待核", text)
        self.assertIn("本局口径", text)
        self.assertIn("说明", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
