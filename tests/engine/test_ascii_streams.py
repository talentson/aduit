# -*- coding: utf-8 -*-
"""把控制台换成只准 ASCII 的流，逐条跑成功路径：任何一处打出中文都算缺陷。

本机控制台是 GBK 代码页。脚本"stdout 只打 ASCII 计数行、详情落文件"是
`workflow-gates.md` 里写明的刻意设计；但在真终端里，一旦某个成功路径把中文
（报表文件名、状态值、字典条目）打到流上，抛的就是 UnicodeEncodeError——
使用者看到 traceback，看不到结果。2026-10-28 实测十条路径全部干净，
这条把干净状态钉住：以后新增一句 print 带中文，这里立刻红。
"""
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditengine import lib as lib  # noqa: E402
from auditengine import bootstrap as bs  # noqa: E402
from auditengine import gates as cp  # noqa: E402
from auditengine import dictionary as dk  # noqa: E402
from auditengine import basis as fb  # noqa: E402
from auditengine import ledger as ld  # noqa: E402
from auditengine import extract as rr  # noqa: E402
from auditengine import render as rd  # noqa: E402
from helpers import make_kb  # noqa: E402


class AsciiStreamTest(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.root = root
        bs.bootstrap_root(root)
        bs.ensure_project(root, "2026-001", "某某局", "预算执行审计")
        cls.kb = make_kb(root)
        src = root / "src.csv"
        src.write_text("名称,说明\n预算编制不细化,甲\n三公经费管理,乙\n预算编制不细化,丙\n",
                       encoding="utf-8-sig")
        dk.main(["--root", str(root), "import", "--csv", str(src), "--name-col", "名称",
                 "--desc-col", "说明", "--专业审计", "预算执行审计", "--业务分类", "资金分配"])
        cls.item = ld.add_item(root, "2026-001", {
            "事项名称": "三公经费管理", "对应实施方案条目": "第一节",
            "审计目标": "核实合规", "拟用审计方法": "账表核查"})
        cls.md = lib.project_dir(root, "2026-001") / "04_报告" / "审计报告.md"
        cls.md.parent.mkdir(parents=True, exist_ok=True)
        cls.md.write_text("---\n文书类型: 审计报告\n成文日期: 2026-10-20\n"
                          "落款单位: 某某审计局\n---\n# 审计报告\n\n正文一段。\n",
                          encoding="utf-8")

    def _run_ascii_only(self, label, fn):
        """把 stdout/stderr 换成 ASCII 严格流跑一次；中文一冒出来就报错。"""
        real_out, real_err = sys.stdout, sys.stderr
        sink, sink_err = io.BytesIO(), io.BytesIO()
        strict = io.TextIOWrapper(sink, encoding="ascii", errors="strict", write_through=True)
        strict_err = io.TextIOWrapper(sink_err, encoding="ascii", errors="strict",
                                      write_through=True)
        sys.stdout, sys.stderr = strict, strict_err
        try:
            rc = fn()
            strict.flush()
            strict_err.flush()
        except UnicodeEncodeError as exc:
            self.fail("%s：往控制台打了非 ASCII 内容（本机 GBK 会直接崩）：%s"
                      % (label, ascii(str(exc))[:140]))
        except Exception as exc:  # noqa
            self.fail("%s：抛出 %s %s" % (label, type(exc).__name__, ascii(str(exc))[:140]))
        finally:
            sys.stdout, sys.stderr = real_out, real_err
        return rc

    def test_success_paths_print_only_ascii(self):
        r = self.root
        cases = [
            ("ledger add issue", lambda: ld.main(
                ["--root", str(r), "add", "--kind", "issue", "--project", "2026-001",
                 "--set", "问题标题=超标准接待", "--set", "来源事项=" + self.item])),
            ("dictionary lookup", lambda: dk.main(["--root", str(r), "lookup", "--kw", "预算"])),
            ("dictionary plan", lambda: dk.main(["--root", str(r), "plan", "--project", "2026-001"])),
            ("dictionary synonyms", lambda: dk.main(["--root", str(r), "synonyms"])),
            ("check_project all", lambda: cp.main(["--root", str(r), "--all"])),
            ("check_project index", lambda: cp.main(["--root", str(r), "--all", "--index"])),
            ("render_docx", lambda: rd.main([str(self.md), "--root", str(r)])),
            ("read_docx diff", lambda: rr.main(["--root", str(r), "--docx",
                                                str(self.md.with_suffix(".docx")),
                                                "--md", str(self.md)])),
            ("find_basis query", lambda: fb.main(["--root", str(r), "--kw", "测试专用",
                                                  "--kb", str(self.kb)])),
            ("bootstrap project", lambda: bs.main(["--root", str(r), "--project", "2026-002",
                                                   "--unit", "某局二", "--type", "预算执行审计"])),
        ]
        self.assertGreaterEqual(len(cases), 8, "用例太少，本契约空转")
        for label, fn in cases:
            self._run_ascii_only(label, fn)

    def test_report_files_may_be_named_in_chinese(self):
        """落盘的文件名用中文是允许的（涉密目录本来就中文），限制只针对控制台。"""
        self._run_ascii_only("check_project all",
                             lambda: cp.main(["--root", str(self.root), "--all"]))
        names = [p.name for p in (self.root / "_系统" / "日志").glob("门禁_*.md")]
        self.assertTrue(names, "没生成任何门禁报告，本用例失去对象")
        self.assertTrue(any("门禁_" in n for n in names),
                        "报告文件名不再是中文前缀，文档里的路径说明就漂了：%s" % names[:2])


if __name__ == "__main__":
    unittest.main(verbosity=2)
