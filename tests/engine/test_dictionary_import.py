# -*- coding: utf-8 -*-
"""字典导入的两处真实缺口（本轮踩到后固化为测试）。

1. read_source 的 csv 分支只取 {审计事项, 说明}，源表里已经分好层的
   专业审计／专业审计细分／业务分类 三列被整体丢弃；cmd_import 随后把
   `--专业审计` 当**空值兜底字面量**填进每一行——传列名就会把"专业审计"
   这种字串当成类别名，造出 CAT-033/CAT-034 那样的假类别。
2. load_item_dict 会把 `事项字典_*.csv` **全部合并加载**并按全局条目号判重，
   而 cmd_import 写的是"已有＋新增"的整表快照。另起一个新文件名 = 必然
   复制一遍条目号 = 字典整体拒绝加载。dry_run 在写盘前返回，抓不到这条。

两条都必须先红后绿；用例一律用合成数据。
"""
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from auditengine import lib as lib  # noqa: E402
from auditengine import bootstrap as bs  # noqa: E402
from auditengine import dictionary as dk  # noqa: E402
from helpers import _write       # noqa: E402

SRC = ('﻿专业审计,专业审计细分,业务分类,审计事项,事项说明\n'
       '预算执行审计,财政部门组织预算执行审计,预算编制和批复,预算编制不细化,未按项级细化\n'
       '预算执行审计,财政部门组织预算执行审计,预算编制和批复,预算编制不完整,\n'
       '税收审计,,税款征收,违规先征后返,\n')


class LevelColumnsCarriedTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        bs.bootstrap_root(self.root)
        self.src = self.root / "署字典.csv"
        _write(self.src, SRC)

    def test_read_source_carries_level_columns(self):
        recs = dk.read_source(str(self.src), None, "审计事项", "事项说明")
        self.assertEqual(len(recs), 3, "只该读数据行，表头不算一条")
        self.assertEqual(recs[0].get("专业审计"), "预算执行审计",
                         "csv 分支必须把层级列带出来，否则导入只能填常量")
        self.assertEqual(recs[0].get("业务分类"), "预算编制和批复")
        self.assertEqual(recs[0].get("专业审计细分"), "财政部门组织预算执行审计")

    def test_no_literal_column_names_leak_into_rows(self):
        """整批导入后，任何行都不该出现"专业审计""业务分类"这种列名字面值。"""
        args = type("A", (), dict(csv=str(self.src), xlsx=None, sheet=None,
                                  name_col="审计事项", desc_col="事项说明",
                                  **{"专业审计": "专业审计", "业务分类": "业务分类",
                                     "细分": "专业审计细分", "status": "网络转录待核",
                                     "扩展说明": None, "source_doc": "测试专用文号",
                                     "version_file": "事项字典_本局口径.csv", "dry_run": False}))()
        self.assertEqual(dk.cmd_import(self.root, args), 0)
        rows = dk.load_entries(self.root)
        for r in rows:
            for k in ("专业审计", "业务分类", "专业审计细分"):
                self.assertNotIn(r.get(k), ("专业审计", "业务分类", "专业审计细分"),
                                 f"{k} 被填成了列名字面值：{r.get('审计事项')}")
        cats = lib.read_csv(Path(self.root) / lib.DICT_DIR / "类别登记.csv")
        self.assertFalse([c for c in cats if c.get("名称") in
                          ("专业审计", "业务分类", "专业审计细分")], "假类别又生了出来")


class SecondVersionFileRefusedTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        bs.bootstrap_root(self.root)
        self.src = self.root / "署字典.csv"
        _write(self.src, SRC)
        """根目录里 bootstrap_root 已预置一份 事项字典_本局口径.csv，
        所以"第一次导入"就是写进这份既有文件；再新建第二个文件名才该被拒。"""
        first = type("A", (), dict(csv=str(self.src), xlsx=None, sheet=None,
                                   name_col="审计事项", desc_col="事项说明",
                                   **{"专业审计": "预算执行审计", "业务分类": "税款征收",
                                      "细分": "", "status": "网络转录待核",
                                      "扩展说明": None, "source_doc": "测试专用文号",
                                      "version_file": "事项字典_本局口径.csv",
                                      "dry_run": False}))()
        dk.cmd_import(self.root, first)

    def test_second_version_file_is_refused(self):
        """glob 合并加载＋整表快照 = 第二个文件必然复制条目号，必须拒绝而不是静默写坏。"""
        second = type("A", (), dict(csv=str(self.src), xlsx=None, sheet=None,
                                    name_col="审计事项", desc_col="事项说明",
                                    **{"专业审计": "税收审计", "业务分类": "税款征收",
                                       "细分": "", "status": "本局口径",
                                       "扩展说明": None, "source_doc": "测试专用文号2",
                                       "version_file": "事项字典_乙版本.csv",
                                       "dry_run": False}))()
        with self.assertRaises(dk.DictInputError):
            dk.cmd_import(self.root, second)
        self.assertFalse((self.root / lib.DICT_DIR / "事项字典_乙版本.csv").exists(),
                         "拒绝就不能留下半个文件")

    def test_import_into_existing_file_still_works(self):
        """同文件追加是既有约定，不能被新校验挡住。"""
        again = type("A", (), dict(csv=str(self.src), xlsx=None, sheet=None,
                                   name_col="审计事项", desc_col="事项说明",
                                   **{"专业审计": "税收审计", "业务分类": "税款征收",
                                      "细分": "", "status": "网络转录待核",
                                      "扩展说明": None, "source_doc": "测试专用文号3",
                                      "version_file": "事项字典_本局口径.csv",
                                      "dry_run": False}))()
        self.assertEqual(dk.cmd_import(self.root, again), 0)
        # build_rows 按 MATCH_KEYS 去重，同一批再导一次应当一条不加——
        # 这是幂等性检查，不是"应该翻倍"。
        self.assertEqual(len(dk.load_entries(self.root)), 3,
                         "同一批源表重复导入不应新增条目")

    def test_dry_run_reports_candidate_count_without_writing(self):
        dry = type("A", (), dict(csv=str(self.src), xlsx=None, sheet=None,
                                 name_col="审计事项", desc_col="事项说明",
                                 **{"专业审计": "金融审计", "业务分类": "", "细分": "",
                                    "status": "网络转录待核", "扩展说明": None,
                                    "source_doc": "测试专用文号4",
                                    "version_file": "事项字典_乙版本.csv",
                                    "dry_run": True}))()
        self.assertEqual(dk.cmd_import(self.root, dry), 0)
        self.assertFalse((self.root / lib.DICT_DIR / "事项字典_乙版本.csv").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
