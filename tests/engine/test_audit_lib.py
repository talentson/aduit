# -*- coding: utf-8 -*-
import sys, unittest
from pathlib import Path
from auditengine import lib as lib


class EnumTest(unittest.TestCase):
    def test_issue_status_is_closed_set(self):
        self.assertEqual(lib.ENUMS["整改状态"],
                         ["未整改", "整改中", "部分整改", "已销号", "持续跟踪"])
        lib.validate_enum("整改状态", "已销号")
        with self.assertRaises(ValueError) as ctx:
            lib.validate_enum("整改状态", "差不多改了")
        self.assertIn("已销号", str(ctx.exception))

    def test_responsibility_only_for_economic_audit(self):
        self.assertEqual(lib.RESPONSIBILITY_ALLOWED_TYPES, {"经济责任审计"})


class CsvTest(unittest.TestCase):
    def test_write_csv_starts_with_bom(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.csv"
            lib.write_csv(p, [{"问题编号": "WT-001"}], ["问题编号"])
            self.assertEqual(p.read_bytes()[:3], b"\xef\xbb\xbf")
            self.assertEqual(lib.read_csv(p), [{"问题编号": "WT-001"}])

    def test_read_csv_rejects_missing_column(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "i.csv"
            p.write_text("问题编号\nWT-001\n", encoding="utf-8-sig")
            with self.assertRaises(lib.HeaderError):
                lib.read_csv(p, expected_header=lib.ISSUE_HEADER)


class IdTest(unittest.TestCase):
    def test_next_id_pads_three_and_increments(self):
        self.assertEqual(lib.next_id(["SX-001", "SX-007"], "SX"), "SX-008")
        self.assertEqual(lib.next_id([], "WT"), "WT-001")

    def test_project_code_format(self):
        self.assertEqual(lib.next_project_code(["2026-001"], "2026"), "2026-002")


class RootTest(unittest.TestCase):
    def test_missing_root_raises_not_creates(self):
        import tempfile
        ghost = Path(tempfile.gettempdir()) / "不存在的项目盘"
        if ghost.exists():
            self.skipTest("ghost path unexpectedly present")
        with self.assertRaises(lib.RootMissing):
            lib.resolve_root(str(ghost))
        self.assertFalse(ghost.exists())
