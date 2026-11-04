# -*- coding: utf-8 -*-
"""CSV 层的字节语义契约（重构 M4/M5 双跑"逐字节相等"的地基）。

为什么单独钉这一份：M4 要把真相从 CSV 挪进 SQLite，M5 要求"同一案子旧路/新路各跑一遍、
导出结果逐字节 diff 为空"。那个判据成立的前提是**导出复用现在这一个 writer**——
引号策略、BOM、行尾、空值形状只要有任何一处被"顺手改良"，双跑就会在一片
看起来都像数据错误的字节差里失败，而人会去怀疑迁移，不会怀疑 writer。

下面每条都写成主动判别（同时断言"不是另一种做法"），而不是只描述现状：
例如引号策略，除了验证 `lib.write_csv` 用 MINIMAL，还现场生成一份 QUOTE_ALL 的
字节串断言二者不等 —— 否则"输出恰好长这样"和"输出按 MINIMAL 规则生成"这两件事
在断言里分不开。
"""
import csv
import io
import tempfile
import unittest
from pathlib import Path

from auditengine import lib as L

HDR = ["甲", "乙", "丙"]


class CsvLayerFidelityTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.path = self.root / "t.csv"

    def _write(self, rows):
        L.write_csv(self.path, rows, HDR)
        return self.path.read_bytes()

    def test_bom_and_crlf_and_trailing_newline(self):
        raw = self._write([{"甲": "x", "乙": "", "丙": "1"}])
        text = raw.decode("utf-8-sig")
        self.assertEqual(raw[:3], b"\xef\xbb\xbf",
                         "台账必须有 BOM：本机 WPS/Excel 打开无 BOM 的 UTF-8 中文会乱码")
        self.assertEqual(text.count("\r\n"), 2, "表头 + 一行数据，应各有一个 CRLF")
        self.assertEqual(text.count("\n") - text.count("\r\n"), 0,
                         "行尾之外不该出现裸 LF（字段内换行另有专测）")
        self.assertTrue(text.endswith("\r\n"), "文件末尾必须有换行，否则末行会被拼接")

    def test_quote_minimal_not_quote_all(self):
        rows = [{"甲": "plain", "乙": "has,comma", "丙": 'q"uote'}]
        text = self._write(rows).decode("utf-8-sig")
        self.assertIn("plain", text)
        self.assertNotIn('"plain"', text, "普通字段被加了引号 ⇒ 引号策略不是 MINIMAL")
        self.assertIn('"has,comma"', text)
        self.assertIn('"q""uote"', text, "内嵌引号未按 RFC4180 双写")
        # 主动判别：同内容按 QUOTE_ALL 生成必须与上面不同
        buf = io.StringIO(newline="")
        w = csv.writer(buf, quoting=csv.QUOTE_ALL)
        w.writerow(HDR)
        w.writerow(["plain", "has,comma", 'q"uote'])
        self.assertNotEqual(buf.getvalue(), text,
                            "与 QUOTE_ALL 输出一字节不差 ⇒ 这条断言其实什么都没判")

    def test_spaces_are_preserved_not_stripped(self):
        rows = [{"甲": "  spaced  ", "乙": "", "丙": "1"}]
        L.write_csv(self.path, rows, HDR)
        back = L.read_csv(self.path, HDR)
        self.assertEqual(back[0]["甲"], "  spaced  ",
                         "首尾空格被剥 ⇒ 双跑会出现看不出来源的字节差")
        raw = self.path.read_bytes().decode("utf-8-sig")
        self.assertIn("  spaced  ", raw, "含空格的字段被加了引号（现状是不加，读回才不经剥除）")

    def test_none_and_missing_both_read_back_as_empty_string(self):
        """CSV 层没有 NULL/空串之分：库里若用 NULL 存，导出必须显式折成 ""。

        这条是给 M4 的 schema 用的，不是给 CSV 用的——它记下"不对称只能由库引入"。
        """
        L.write_csv(self.path, [{"甲": None, "乙": "b", "丙": "1"},
                                {"乙": "b2", "丙": "2"}], HDR)   # 第二行整个缺 甲 键
        back = L.read_csv(self.path, HDR)
        self.assertEqual(back[0]["甲"], "")
        self.assertEqual(back[1]["甲"], "", "缺键应补空串而不是 None/KeyError")
        self.assertNotIn("None", self.path.read_bytes().decode("utf-8-sig"),
                         "None 被字面写成 'None' ⇒ 会被当成真实取值")

    def test_embedded_newline_stays_lf_inside_quotes(self):
        rows = [{"甲": "line1\nline2", "乙": "", "丙": "1"}]
        text = self._write(rows).decode("utf-8-sig")
        self.assertIn('"line1\nline2"', text,
                      "字段内换行被改写成 CRLF 或被拆成两行 ⇒ 读回不再等于写入")
        back = L.read_csv(self.path, HDR)
        self.assertEqual(back[0]["甲"], "line1\nline2")

    def test_long_field_survives(self):
        # 340 是真案实测单字段最长（2027-001 事项清单）；303 出现在字典表。
        long = "长" * 400
        L.write_csv(self.path, [{"甲": long, "乙": "", "丙": "1"}], HDR)
        self.assertEqual(L.read_csv(self.path, HDR)[0]["甲"], long)

    def test_empty_file_raises_not_returns_empty(self):
        """空文件是损坏，不是"没有数据"——静默返回 [] 会让门禁以为台账为空是正常的。"""
        self.path.write_bytes(b"")
        with self.assertRaises(L.HeaderError):
            L.read_csv(self.path, HDR)

    def test_missing_file_returns_empty_list(self):
        """与上一条区分开：文件不存在 = 这个项目还没登记；文件存在但空 = 坏了。"""
        self.assertEqual(L.read_csv(self.root / "nope.csv", HDR), [])

    def test_header_order_is_enforced(self):
        L.write_csv(self.path, [{"甲": "1", "乙": "2", "丙": "3"}], HDR)
        with self.assertRaises(L.HeaderError):
            L.read_csv(self.path, ["乙", "甲", "丙"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
