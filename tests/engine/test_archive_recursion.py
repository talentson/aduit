# -*- coding: utf-8 -*-
"""归档目录两侧对称性的常驻测试。

目录→文件 一侧本来就用 rglob，而 文件→目录 一侧原先 iterdir() 只看顶层：
放进子目录的归档件对门禁不可见，"目录外文件"漏检。现在两侧都递归。
"""
import sys
import tempfile
import unittest
from pathlib import Path

from auditengine import bootstrap as bs
from auditengine import gates as cp


class ArchiveRecursionTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        bs.bootstrap_root(self.root)
        self.proj = bs.ensure_project(self.root, "2026-089", "某某局", "预算执行审计")
        self.arch = self.proj / "06_归档"
        (self.arch / "子目录").mkdir(parents=True)
        (self.arch / "卷内文件目录.md").write_text(
            "序号,文件名称\n1,结项小结.md\n", encoding="utf-8")
        self.addCleanup(self._tmp.cleanup)

    def mismatch(self):
        return [f.message for f in cp.run_stage_gates(self.root, "2026-089", "归档")
                if f.code == "ARCHIVE_MISMATCH"]

    def test_file_in_subdir_is_reported_as_unlisted(self):
        (self.arch / "子目录" / "领导批示件.pdf").write_bytes(b"%PDF-1.4")
        self.assertTrue(any("领导批示件" in m for m in self.mismatch()),
                        "子目录里的归档件必须被当作目录外文件检出")

    def test_registered_subdir_file_passes(self):
        (self.arch / "子目录" / "领导批示件.pdf").write_bytes(b"%PDF-1.4")
        (self.arch / "卷内文件目录.md").write_text(
            "序号,文件名称\n1,子目录/领导批示件.pdf\n", encoding="utf-8")
        self.assertFalse(any("领导批示件" in m for m in self.mismatch()),
                         "已按相对路径登记的子目录件不应再报")

    def test_directory_itself_is_not_reported(self):
        msgs = self.mismatch()
        self.assertFalse(any("卷内文件目录" in m for m in msgs),
                         "目录文件本身不应被算作目录外文件")


if __name__ == "__main__":
    unittest.main(verbosity=2)
