# -*- coding: utf-8 -*-
import sys, tempfile, unittest
from pathlib import Path
from auditengine import lib as lib
from auditengine import bootstrap as bs


class BootstrapTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def test_system_skeleton_and_headers(self):
        bs.bootstrap_root(self.root)
        self.assertTrue((self.root / "_系统" / "法规库").is_dir())
        rows = lib.read_csv(self.root / "_系统" / "项目台账.csv", lib.PROJECT_HEADER)
        self.assertEqual(rows, [])

    def test_ensure_project_is_idempotent(self):
        bs.bootstrap_root(self.root)
        p1 = bs.ensure_project(self.root, "2026-001", "某某局", "预算执行审计")
        p2 = bs.ensure_project(self.root, "2026-001", "某某局", "预算执行审计")
        self.assertEqual(p1, p2)
        self.assertEqual(p1.name, "2026-001_某某局_预算执行")
        self.assertTrue((p1 / "03_实施" / "底稿").is_dir())
        self.assertTrue((p1 / "00_项目信息.md").exists())

    def test_does_not_overwrite_existing_draft(self):
        bs.bootstrap_root(self.root)
        p = bs.ensure_project(self.root, "2026-001", "某某局", "预算执行审计")
        plan = p / "02_准备" / "审计实施方案.md"
        plan.write_text("我手写的内容", encoding="utf-8")
        bs.ensure_project(self.root, "2026-001", "某某局", "预算执行审计")
        self.assertEqual(plan.read_text(encoding="utf-8"), "我手写的内容")

    def test_missing_root_raises(self):
        with self.assertRaises(lib.RootMissing):
            bs.bootstrap_root(self.root / "不存在")

    def test_project_ledgers_have_bom_headers(self):
        bs.bootstrap_root(self.root)
        p = bs.ensure_project(self.root, "2026-001", "某某局", "预算执行审计")
        for name, header in (("问题台账.csv", lib.ISSUE_HEADER),
                             ("事项清单.csv", lib.ITEM_HEADER)):
            f = p / name
            self.assertEqual(f.read_bytes()[:3], b"\xef\xbb\xbf", name)
            self.assertEqual(lib.read_csv(f, header), [], name)
