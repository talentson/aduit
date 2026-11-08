# -*- coding: utf-8 -*-
"""M6-D2：`project` 进 `store.SWITCHED` 后的五条硬性质。

建行仍由 bootstrap 写 CSV；这里切的是 `engine ledger update --kind project`
（`ledger.update_project`）。
"""
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditengine import bootstrap as bs, db, gates, ledger, lib, store  # noqa: E402

CODE = "2026-001"
PFILE = "_系统/项目台账.csv"


def _root():
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    (root / "_系统").mkdir(parents=True)
    bs.bootstrap_root(root)
    bs.ensure_project(root, CODE, "某某局", "预算执行审计")
    return root, tmp


def _cli(root, *argv):
    bo, be = io.StringIO(), io.StringIO()
    with redirect_stdout(bo), redirect_stderr(be):
        rc = ledger.main(["--root", str(root), *argv])
    return rc, bo.getvalue() + be.getvalue()


def _csv_bytes(root):
    return {str(p.relative_to(root)).replace("\\", "/"): p.read_bytes()
            for p in sorted(Path(root).rglob("*.csv"))}


def _update(root, **fields):
    pairs = []
    for k, v in fields.items():
        pairs += ["--set", f"{k}={v}"]
    return _cli(root, "update", "--kind", "project", "--project", CODE, *pairs)


class ProjectCutoverTest(unittest.TestCase):
    def setUp(self):
        self.root, self.tmp = _root()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(store.switch_off)
        self.ppath = self.root / PFILE

    def test_project_write_lands_in_db_and_renders_the_ledger(self):
        rc, out = _update(self.root, 阶段="实施", 主审="张三")
        self.assertEqual(rc, 0, out)
        conn = db.connect(self.root)
        db.migrate(conn)
        got = conn.execute('SELECT "阶段", "主审" FROM project WHERE "项目编号"=?',
                           (CODE,)).fetchall()
        conn.close()
        self.assertEqual(got, [("实施", "张三")], got)
        rows = lib.read_csv(self.ppath, lib.PROJECT_HEADER)
        self.assertEqual((rows[0]["阶段"], rows[0]["主审"]), ("实施", "张三"),
                         "库里写了但盘上没渲染出来 ⇒ 门禁与技能读到的还是旧阶段")

    def test_switched_and_unswitched_project_writes_are_byte_identical(self):
        rc, out = _update(self.root, 阶段="报告", 报告日="2026-11-06")
        self.assertEqual(rc, 0, out)
        rb, tb = _root()
        self.addCleanup(tb.cleanup)
        ledger.update_project(rb, CODE, CODE, {"阶段": "报告", "报告日": "2026-11-06"})
        a, b = _csv_bytes(self.root), _csv_bytes(rb)
        self.assertEqual(sorted(a), sorted(b), f"文件集合不同：{set(a) ^ set(b)}")
        diff = [k for k in a if a[k] != b[k]]
        self.assertEqual(diff, [], f"同一次写在两路产出不同字节：{diff}")

    def test_project_update_keeps_row_no(self):
        for i in range(3):
            bs.ensure_project(self.root, f"2026-10{i+1}", f"局{i}", "预算执行审计")
        rc, out = _update(self.root, 阶段="实施")
        self.assertEqual(rc, 0, out)
        conn = db.connect(self.root)
        db.migrate(conn)
        rows = conn.execute('SELECT "项目编号", row_no FROM project ORDER BY row_no').fetchall()
        conn.close()
        self.assertEqual([r[1] for r in rows], list(range(len(rows))), rows)
        self.assertEqual(rows[0][0], CODE, f"更新把行号挪了/把行挪到表尾：{rows}")

    def test_out_of_band_project_ledger_edit_survives_a_switched_write(self):
        """M5-③ 那条性质在 project 上也要有：带外改值（行数不变）之后一次切库写不许把它渲染没。"""
        rc, out = _update(self.root, 阶段="实施")
        self.assertEqual(rc, 0, out)
        rows = lib.read_csv(self.ppath, lib.PROJECT_HEADER)
        rows[0]["审计组长"] = "带外写的组长"
        lib.write_csv(self.ppath, rows, lib.PROJECT_HEADER)
        rc, out = _update(self.root, 进点日="2026-11-10")
        self.assertEqual(rc, 0, out)
        after = lib.read_csv(self.ppath, lib.PROJECT_HEADER)
        self.assertEqual(after[0]["审计组长"], "带外写的组长",
                         "project 没接住 0002 的对账 ⇒ 切这张表就是重新打开覆盖的口子")

    def test_bootstrap_created_row_is_absorbed_not_lost(self):
        """建行仍由 bootstrap 写 CSV：这条路必须被内容对账吸收（N108 留在 bootstrap 的后果）。"""
        rc, out = _update(self.root, 阶段="实施")
        self.assertEqual(rc, 0, out)
        bs.ensure_project(self.root, "2026-002", "第二局", "经济责任审计")
        rc, out = _cli(self.root, "update", "--kind", "project", "--project", "2026-002",
                       "--set", "阶段=准备")
        self.assertEqual(rc, 0, out)
        conn = db.connect(self.root)
        db.migrate(conn)
        codes = sorted(r[0] for r in conn.execute('SELECT "项目编号" FROM project'))
        conn.close()
        self.assertEqual(codes, [CODE, "2026-002"], codes)

    def test_gate_conclusions_identical_both_ways_after_project_writes(self):
        rc, out = _update(self.root, 阶段="实施")
        self.assertEqual(rc, 0, out)
        switched = sorted(f"{f.code}/{f.level}" for f in gates.run_all(self.root, CODE))
        rb, tb = _root()
        self.addCleanup(tb.cleanup)
        ledger.update_project(rb, CODE, CODE, {"阶段": "实施"})
        control = sorted(f"{f.code}/{f.level}" for f in gates.run_all(rb, CODE))
        self.assertTrue(switched, "门禁一条都不报 ⇒ 两路相等是空相等")
        self.assertEqual(switched, control,
                         f"project 切库改变了门禁结论：只新有 {set(switched) - set(control)}，"
                         f"只旧有 {set(control) - set(switched)}")
