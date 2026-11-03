# -*- coding: utf-8 -*-
"""退出码可达性：文档写了 0／1／2／3／4／5 六档，每一档都得真能走到、且干净退出。

2026-10-28 实测抓出四处错报（都是"报错了但报的是别的错"）：
`ledger.py`／`check_project.py` 把拒绝写入、把项目编号打错回成 1（＝跑通了但有 WARN），
`bootstrap.py` 把缺 --unit/--type 回成 3（＝盘没挂载），
`find_basis.py` 把 --kb 路径写错也回成 3，而且直接把中文打到 GBK 控制台。
错报退出码比崩溃更难查：自动化按码分支，人按码决定下一步做什么。
"""
import contextlib
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditengine import bootstrap as bs  # noqa: E402
from auditengine import gates as cp  # noqa: E402
from auditengine import dictionary as dk  # noqa: E402
from auditengine import basis as fb  # noqa: E402
from auditengine import ledger as ld  # noqa: E402
from auditengine import extract as rr  # noqa: E402
from auditengine import render as rd  # noqa: E402
from auditengine import lib as lib  # noqa: E402
from helpers import make_root   # noqa: E402

GONE = "Z:\\qoder-不存在的业务根-rc"


def _run(fn, argv):
    """跑一次 main，返回 (退出码, 合并输出)。异常本身也算输出的一部分。"""
    o, e = io.StringIO(), io.StringIO()
    ro, re_ = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = o, e
    try:
        with contextlib.suppress(SystemExit):
            rc = fn(argv)
    except Exception as exc:      # noqa  未捕获异常就是缺陷
        rc = "EXC:%s" % type(exc).__name__
        e.write("\nTraceback (most recent call last): %s\n" % exc)
    finally:
        sys.stdout, sys.stderr = ro, re_
    return rc, o.getvalue() + e.getvalue()


class ExitCodeTest(unittest.TestCase):
    def setUp(self):
        self.root, self.proj = make_root(self)

    def test_documented_codes_are_reachable_and_clean(self):
        cases = [
            ("bootstrap 根缺失", lambda a: bs.main(a), ["--root", GONE], 3),
            ("bootstrap 缺参数", lambda a: bs.main(a),
             ["--root", str(self.root), "--project", "2026-777"], 4),
            ("check_project 根缺失", lambda a: cp.main(a), ["--root", GONE, "--all"], 3),
            ("check_project 项目号不存在", lambda a: cp.main(a),
             ["--root", str(self.root), "--project", "NOPE-9"], 4),
            ("ledger 根缺失", lambda a: ld.main(a),
             ["--root", GONE, "add", "--kind", "item", "--project", "2026-001"], 3),
            ("ledger 值域越界", lambda a: ld.main(a),
             ["--root", str(self.root), "add", "--kind", "item", "--project", "2026-001",
              "--set", "事项名称=甲", "--set", "完成状态=瞎写的档"], 4),
            ("dictionary 根缺失", lambda a: dk.main(a), ["--root", GONE, "lookup", "--kw", "资金"], 3),
            ("dictionary 扩展无说明", lambda a: dk.main(a),
             ["--root", str(self.root), "add", "--专业审计", "预算执行审计",
              "--业务分类", "资金分配", "--事项", "测试事项", "--状态", "本局扩展"], 4),
            ("find_basis 根缺失", lambda a: fb.main(a), ["--root", GONE, "--kw", "资金"], 3),
            ("find_basis 知识库路径错", lambda a: fb.main(a),
             ["--root", str(self.root), "--kw", "资金", "--kb",
              str(self.root / "没有这个库")], 4),
            ("read_docx 根缺失", lambda a: rr.main(a), ["--root", GONE, "--docx", "x.docx"], 3),
            ("read_docx 文件不存在", lambda a: rr.main(a),
             ["--root", str(self.root), "--docx", str(self.root / "不存在.docx")], 4),
            ("render_docx 根缺失", lambda a: rd.main(a),
             ["--root", GONE, str(self.proj / "04_报告" / "审计报告.md")], 3),
            ("render_docx md 不存在", lambda a: rd.main(a),
             ["--root", str(self.root), str(self.root / "不存在.md")], 4),
        ]
        self.assertGreaterEqual(len(cases), 12, "用例太少，本契约空转")
        bad = []
        for label, fn, argv, want in cases:
            rc, blob = _run(fn, argv)
            if rc != want:
                bad.append("%s：期望退出码 %d，实得 %s｜%s" % (label, want, rc,
                                                              ascii(blob.strip()[:90])))
            if "Traceback" in blob:
                bad.append("%s：吐出 traceback（应为干净的错误行）" % label)
            try:
                blob.encode("ascii")
            except UnicodeEncodeError:
                bad.append("%s：输出非 ASCII（本机 GBK 控制台会抛 UnicodeEncodeError）" % label)
        self.assertEqual(bad, [], "\n".join(bad))

    def test_root_missing_never_leaves_a_partial_report(self):
        """根不存在时不能顺手在项目目录里造文件——错误报告也要落在别处或干脆不落。"""
        rc, blob = _run(cp.main, ["--root", GONE, "--all"])
        self.assertEqual(rc, 3, str((rc, ascii(blob[:80]))))
        self.assertFalse(Path(GONE).exists(), "探针不应创建不存在的根目录")

    def test_error_paths_never_write_into_the_default_root(self):
        """测试用的假根不能让诊断落进真实业务盘（涉密目录）。

        report_error 原先无条件把 DEFAULT_ROOT 的日志目录当后备，于是"跑一次全量
        测试"= 往 D:\\审计业务\\_系统\\日志 里写六个 error_*.txt：文件内容指的是
        临时目录和不存在的 Z: 盘，却躺在真机上，既污染涉密盘又掩盖真实故障记录。
        """
        log = Path(lib.DEFAULT_ROOT) / "_系统" / "日志"
        before = {p.name for p in log.glob("error_*.txt")} if log.is_dir() else set()
        for fn, argv in (
            (cp.main, ["--root", GONE, "--all"]),
            (ld.main, ["--root", GONE, "add", "--kind", "item", "--project", "2026-001"]),
            (bs.main, ["--root", GONE]),
            (dk.main, ["--root", GONE, "lookup", "--kw", "资金"]),
            (fb.main, ["--root", GONE, "--kw", "资金"]),
        ):
            _run(fn, argv)
        after = {p.name for p in log.glob("error_*.txt")} if log.is_dir() else set()
        new = sorted(after - before)
        self.assertEqual(new, [],
                         "跑测试给涉密业务盘写了 %d 个诊断文件：%s" % (
                             len(new), "; ".join(new[:3])))

    def test_report_error_lands_in_the_root_being_operated_on(self):
        """调用方指着的根存在时，诊断仍应落在该根下——这是原有正解，不许一起改掉。"""
        p = lib.report_error(ValueError("测试专用诊断内容"), str(self.root))
        self.assertTrue(str(p).startswith(str(self.root)), str(p))
        self.assertIn("测试专用诊断内容", Path(p).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
