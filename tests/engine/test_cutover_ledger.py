# -*- coding: utf-8 -*-
"""M5-① 的边界判据：CLI 进来的写走库，库外的调用一律还是 CSV，而且两路产物逐字节相同。

这一笔真正要钉住的不是"能不能写库"，而是**半径**：
1. 只有 `engine ledger …`（日常写路径）被切；直接调 `ledger.add_item()` 的几百条用例、
   bootstrap、门禁都不该因此去建库。开关做成上下文常量而不是模块常量，就是为了这一条。
2. 切过之后，盘上 CSV 必须与不切时**逐字节相同** —— 否则退役就不是"换个写法"而是改结果。
3. 门禁结论 `(code, level)` 多重集与 rc 必须与切之前相同。字段对而结论变，一样不合格。

第 5 条是"库是真相"的正证：把盘上 CSV 改坏，切库那条路读回来的仍是库里的内容。
旧路（未切）则会被改坏的 CSV 带跑 —— 这个对比就是"真相搬家了"的可观察证据。
"""
import io
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditengine import bootstrap as bs, db, gates, ledger, lib, store  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
CODE = "2026-001"


def fresh_root():
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    (root / "_系统").mkdir(parents=True, exist_ok=True)
    bs.bootstrap_root(root)
    bs.ensure_project(root, CODE, "某某局", "预算执行审计")
    return root, tmp


def csv_bytes(root):
    out = {}
    for p in sorted(Path(root).rglob("*.csv")):
        out[str(p.relative_to(root)).replace("\\", "/")] = p.read_bytes()
    return out


def cli(argv):
    buf_out, buf_err = io.StringIO(), io.StringIO()
    with redirect_stdout(buf_out), redirect_stderr(buf_err):
        rc = ledger.main(argv)
    return rc, buf_out.getvalue(), buf_err.getvalue()


class PackageImportTest(unittest.TestCase):
    """切库把 `ledger ↔ store ↔ csvstore` 连成了一个环，所以"谁能第一个被 import"
    必须是有判据的性质，不是"我本地跑过一下"。

    真出事的样子（实测）：`csvstore` 先被 import → 它 import `ledger` → `ledger` import
    `store` → `store` 里一句模块级 `StoreError = csvstore.StoreError` 读到的还是半成品，
    当场 `AttributeError: partially initialized module` —— 11 条设备臂全成 rc=1。
    那种红离真正的错很远，没人会从"rc=1"倒推出循环导入。
    """

    MODULES = ("store", "csvstore", "ledger", "gates", "dualrun", "chain",
               "bootstrap", "dictionary")

    def _import(self, code):
        return subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", code],
                              cwd=str(REPO), capture_output=True, text=True,
                              encoding="utf-8", timeout=120)

    def test_each_module_can_be_imported_first(self):
        bad = []
        for m in self.MODULES:
            r = self._import("import auditengine." + m)
            if r.returncode != 0:
                bad.append(f"{m}: {(r.stderr or r.stdout)[-160:]}")
        self.assertEqual(bad, [], "以下模块作为第一个 import 就炸：\n" + "\n".join(bad))

    def test_whole_package_in_reverse_dependency_order(self):
        """倒着 import 一遍整包：最容易暴露"某行模块级属性访问"的那个顺序。"""
        code = "import auditengine." + ", auditengine.".join(reversed(self.MODULES))
        r = self._import(code)
        self.assertEqual(r.returncode, 0, (r.stderr or r.stdout)[-400:])

    def test_the_cli_entry_still_starts(self):
        r = self._import("import auditengine.__main__")
        self.assertEqual(r.returncode, 0, (r.stderr or r.stdout)[-300:])
        r2 = subprocess.run([sys.executable, "-B", "-X", "utf8", "-m", "auditengine",
                             "--help"], cwd=str(REPO), capture_output=True, text=True,
                            encoding="utf-8", timeout=120)
        self.assertEqual(r2.returncode, 0, r2.stderr[-300:])
        self.assertIn("import-csv", r2.stdout)


class BoundaryTest(unittest.TestCase):
    """开关的半径。这一组不判内容，只判"谁被切了"。"""

    def setUp(self):
        self.root, self.tmp = fresh_root()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(store.switch_off)

    def test_library_call_outside_cli_is_not_switched(self):
        ledger.add_item(self.root, CODE, {"事项名称": "库外语义"})
        self.assertFalse(db.db_path(self.root).exists(),
                         "直接调 add_item 就建出库来了 ⇒ 开关是环境的，不是画圈的")
        rows = lib.read_csv(self.root / f"{CODE}_某某局_预算执行" / "事项清单.csv",
                            lib.ITEM_HEADER)
        self.assertEqual([r["事项名称"] for r in rows], ["库外语义"])

    def test_enabled_scope_closes_on_exit(self):
        self.assertFalse(store.is_switched("item"))
        with store.enabled(["item"]):
            self.assertTrue(store.is_switched("item"))
        self.assertFalse(store.is_switched("item"), "上下文退出后开关还亮着 = 会污染后续用例")

    def test_tables_not_declared_switched_never_route(self):
        """`load_state` 没进 SWITCHED：即使进了上下文也不该走库。"""
        with store.enabled(["load_state", "item"]):
            self.assertTrue(store.is_switched("item"))
            self.assertFalse(store.is_switched("load_state"),
                             "SWITCHED 是白名单，enabled 只是请求；两者都要过才算切")

    def test_cli_writes_land_in_db_and_render_csv(self):
        rc, out, err = cli(["add", "--root", str(self.root), "--project", CODE,
                            "--kind", "item", "--set", "事项名称=切库第一笔"])
        self.assertEqual(rc, 0, err)
        conn = db.connect(self.root)
        db.migrate(conn)
        got = conn.execute('SELECT "事项名称" FROM item WHERE project_code=?',
                           (CODE,)).fetchall()
        conn.close()
        self.assertEqual(got, [("切库第一笔",)], got)
        proj = self.root / f"{CODE}_某某局_预算执行"
        rows = lib.read_csv(proj / "事项清单.csv", lib.ITEM_HEADER)
        self.assertEqual([r["事项名称"] for r in rows], ["切库第一笔"],
                         "库里写了但盘上 CSV 没跟着渲染 ⇒ 两路会立刻分家")
        self.assertIn("add ok SX-001", out)

    def test_first_touch_records_the_load_line(self):
        rc, _out, err = cli(["add", "--root", str(self.root), "--project", CODE,
                             "--kind", "item", "--set", "事项名称=首次装载"])
        self.assertEqual(rc, 0, err)
        log = (self.root / "_系统" / "日志" / "变更日志.md").read_text(encoding="utf-8")
        self.assertIn(store.LOAD_LINE, log,
                      "『这块盘从此以库为真相』这个时刻必须留在日志里，不能只在报错里出现")


class ParityTest(unittest.TestCase):
    """两路产物必须逐字节相同；门禁结论必须相同。"""

    def setUp(self):
        self.rootA, self.tmpA = fresh_root()      # 未切：走 CSV
        self.rootB, self.tmpB = fresh_root()      # 已切：走 CLI
        self.addCleanup(self.tmpA.cleanup)
        self.addCleanup(self.tmpB.cleanup)
        self.addCleanup(store.switch_off)

    def _same_three_writes_via_cli(self, root):
        rc, out, err = cli(["add", "--root", str(root), "--project", CODE, "--kind", "item",
                             "--set", "事项名称=三公经费", "--set", "责任人=张三"])
        self.assertEqual(rc, 0, err)
        rc, out, err = cli(["add", "--root", str(root), "--project", CODE, "--kind", "item",
                             "--set", "事项名称=专项转移支付"])
        self.assertEqual(rc, 0, err)
        rc, out, err = cli(["add", "--root", str(root), "--project", CODE, "--kind", "issue",
                            "--set", "来源事项=SX-001", "--set", "问题标题=超标准接待",
                            "--set", "涉及金额=2.3万"])
        self.assertEqual(rc, 0, err)
        return cli(["update", "--root", str(root), "--project", CODE, "--kind", "item",
                    "--id", "SX-001", "--set", "完成状态=进行中"])

    def test_cli_path_and_library_path_produce_identical_csvs(self):
        """同一串写操作，一次走库一次走 CSV，盘上产物必须一字不差。

        控制侧用未切的库调用（与技能侧脚本同一套写法规则），所以这条不依赖技能目录
        在不在 —— 那条依赖由 test_dual_path_equivalence.py 管，M6 后随它一起退场。
        """
        i1 = ledger.add_item(self.rootA, CODE, {"事项名称": "三公经费", "责任人": "张三"})
        ledger.add_item(self.rootA, CODE, {"事项名称": "专项转移支付"})
        w1 = ledger.add_issue(self.rootA, CODE, {"来源事项": i1, "问题标题": "超标准接待",
                                                 "涉及金额": "2.3万"})
        ledger.update_item(self.rootA, CODE, i1, {"完成状态": "进行中"})
        rc, out, err = self._same_three_writes_via_cli(self.rootB)
        self.assertEqual(rc, 0, err)
        a, b = csv_bytes(self.rootA), csv_bytes(self.rootB)
        self.assertEqual(sorted(a), sorted(b),
                         f"文件集合就不同：{set(a) ^ set(b)}")
        diff = [k for k in a if a[k] != b[k]]
        self.assertEqual(diff, [], "同名 CSV 内容不同：" + ", ".join(diff))

    def test_update_does_not_move_the_row(self):
        rc, out, err = self._same_three_writes_via_cli(self.rootB)
        self.assertEqual(rc, 0, err)
        text = (self.rootB / f"{CODE}_某某局_预算执行" / "事项清单.csv").read_text(
            encoding="utf-8-sig")
        lines = text.rstrip("\n").split("\n")
        self.assertEqual(len(lines), 3, f"表头 + 2 行，实得 {len(lines)} 行")
        self.assertTrue(lines[1].startswith("SX-001"), lines[1])
        self.assertIn("进行中", lines[1], "被更新的那行跳到了表尾 ⇒ row_no 没被保住")

    def test_gate_conclusions_are_identical_both_ways(self):
        rc, out, err = self._same_three_writes_via_cli(self.rootB)
        self.assertEqual(rc, 0, err)
        i1 = ledger.add_item(self.rootA, CODE, {"事项名称": "三公经费", "责任人": "张三"})
        ledger.add_item(self.rootA, CODE, {"事项名称": "专项转移支付"})
        ledger.add_issue(self.rootA, CODE, {"来源事项": i1, "问题标题": "超标准接待",
                                            "涉及金额": "2.3万"})
        ledger.update_item(self.rootA, CODE, i1, {"完成状态": "进行中"})
        ms_a, rc_a, fs_a = gates_findings(self.rootA)
        ms_b, rc_b, fs_b = gates_findings(self.rootB)
        self.assertEqual(rc_a, rc_b, f"退出码不同：{rc_a} vs {rc_b}")
        self.assertEqual(sorted(ms_a), sorted(ms_b),
                         "门禁结论 (code, level) 集合不同：\n"
                         f"  只旧有 {sorted(set(ms_a) - set(ms_b))}\n"
                         f"  只新有 {sorted(set(ms_b) - set(ms_a))}")

    def test_value_only_edit_by_another_writer_is_picked_up(self):
        """M5-① 时这条判据的标题是 `..._is_not_picked_up`；0002 之后它被**反向**了。

        反转的依据不是"想把保证说大一点"，是量出来的：第一版只在读之前比**行数**，
        原地改值看不见 —— 更坏的是写侧，`export_csv` 会按旧库整批重渲染，把那次编辑
        抹掉（实测两种，见 `test_load_state_sync.py` 的 A/B 两条）。现在逐文件对 sha256，
        所以同一笔带外改值必须既被读到、也不被覆盖。这里留的是"过渡期两种写者并存"这个
        场景在 ledger 侧的最小形状；强度都在 test_load_state_sync.py 那边。
        """
        rc, _o, err = cli(["add", "--root", str(self.rootB), "--project", CODE,
                           "--kind", "item", "--set", "事项名称=真相未变"])
        self.assertEqual(rc, 0, err)
        path = self.rootB / f"{CODE}_某某局_预算执行" / "事项清单.csv"
        rows = lib.read_csv(path, lib.ITEM_HEADER)
        rows[0]["事项名称"] = "被手改过的假真相"
        lib.write_csv(path, rows, lib.ITEM_HEADER)          # 行数没变
        conn = db.connect(self.rootB)
        db.migrate(conn)
        stored = [r[0] for r in conn.execute(
            'SELECT "事项名称" FROM item WHERE project_code=? ORDER BY row_no', (CODE,))]
        conn.close()
        self.assertEqual(stored, ["真相未变"],
                         "带外编辑刚落地就改了库 ⇒ 本用例还没测到任何东西，两路已经同侧")
        rc2, out2, err2 = cli(["query", "--root", str(self.rootB), "--project", CODE,
                               "--kind", "item"])
        self.assertEqual(rc2, 0, err2)
        self.assertIn("rows=1", out2)
        conn = db.connect(self.rootB)
        db.migrate(conn)
        after = [r[0] for r in conn.execute(
            'SELECT "事项名称" FROM item WHERE project_code=? ORDER BY row_no', (CODE,))]
        conn.close()
        self.assertEqual(after, ["被手改过的假真相"],
                         "引擎读过一次之后库里仍是旧值 ⇒ 0002 的内容对账没起作用")
        control = [r["事项名称"] for r in ledger.query_item(self.rootB, CODE,
                                                            **{"事项编号": "SX-001"})]
        self.assertEqual(control, ["被手改过的假真相"],
                         "没切库的读侧本来就直接吃盘上那份；它也变了说明改动漏到了半径外")
        log = (self.rootB / "_系统" / "日志" / "变更日志.md").read_text(encoding="utf-8")
        self.assertIn("已重新装载", log,
                      "内容比库新却重载了都没留痕 ⇒ 这件事必须可见，不能静默发生")

    def test_legacy_header_still_migrates_after_cutover(self):
        """老案卷（CSV 表头缺 `字典条目`）切库后仍要能查 —— 这是回归测试，不是新功能。

        实测到的坏版本：旧路 `ledger query` 顺手做 `bootstrap.migrate_ledger_headers`
        然后正常返回；切库第一版直接走库，`import_csv` 撞上 HeaderError ⇒ rc=4，
        一个老案卷从"能查"变成"查不了"。这种"新路更严格所以更差"的形状，
        只有拿真实形状的老数据去撞才会露出来。
        """
        path = self.rootB / f"{CODE}_某某局_预算执行" / "事项清单.csv"
        old_header = [c for c in lib.ITEM_HEADER if c != "字典条目"]
        lib.write_csv(path, [{"事项编号": "SX-001", "事项名称": "老表头里的存量事项",
                              "对应实施方案条目": "", "审计目标": "", "拟用审计方法": "",
                              "责任人": "", "完成状态": "未开展"}], old_header)
        self.assertNotIn("字典条目",
                         path.read_text(encoding="utf-8-sig").splitlines()[0])
        rc, out, err = cli(["query", "--root", str(self.rootB), "--project", CODE,
                            "--kind", "item"])
        self.assertEqual(rc, 0, f"老表头案卷查不了了：{err}")
        self.assertIn("rows=1", out)
        header_now = path.read_text(encoding="utf-8-sig").splitlines()[0]
        self.assertEqual(header_now.split(","), list(lib.ITEM_HEADER),
                         "装载时没顺手补表头，下一次读仍会撞 HeaderError")

    def test_mixed_writer_does_not_answer_from_a_stale_db(self):
        """M5 的过渡期真实形状：技能侧旧脚本还在写 CSV，引擎在另一头读库。

        不加这层检查，引擎会拿**旧库**答一个已经被旧路追加过的案子 —— 那是静默错答，
        比报错更糟（用户看到的是"我那条没写进去"）。这里用未切的 `add_item` 模拟旧脚本：
        它只动 CSV，不动库，正是过渡期最危险的那一手。
        """
        rc, _o, err = cli(["add", "--root", str(self.rootB), "--project", CODE,
                           "--kind", "item", "--set", "事项名称=引擎写的第一条"])
        self.assertEqual(rc, 0, err)
        ledger.add_item(self.rootB, CODE, {"事项名称": "旧脚本写的第二条"})
        conn = db.connect(self.rootB)
        db.migrate(conn)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM item").fetchone()[0], 1,
                         "前提不成立：库已经跟着 CSV 走了，本用例判不到陈旧")
        conn.close()
        rc2, out2, err2 = cli(["query", "--root", str(self.rootB), "--project", CODE,
                               "--kind", "item"])
        self.assertEqual(rc2, 0, err2)
        self.assertIn("rows=2", out2, f"引擎拿旧库答了：{out2}")
        rc3, _o3, err3 = cli(["add", "--root", str(self.rootB), "--project", CODE,
                              "--kind", "item", "--set", "事项名称=引擎写的第三条"])
        self.assertEqual(rc3, 0, err3)
        self.assertIn("旧脚本写的第二条",
                      (self.rootB / f"{CODE}_某某局_预算执行" / "事项清单.csv").read_text(
                          encoding="utf-8-sig"),
                      "重载之后再写，不该把旧脚本那条丢掉")
        log = (self.rootB / "_系统" / "日志" / "变更日志.md").read_text(encoding="utf-8")
        self.assertIn("已重新装载", log, "重载这件事必须留下日志，不能静默发生")

    def test_rejected_write_leaves_nothing_in_db_or_csv(self):
        """值域被拒时两路都得什么都没写 —— 切库不该新增"半行"。"""
        before = csv_bytes(self.rootB)
        rc, _o, err = cli(["add", "--root", str(self.rootB), "--project", CODE,
                           "--kind", "item", "--set", "事项名称=x",
                           "--set", "完成状态=未开始"])
        self.assertEqual(rc, 4, err)
        conn = db.connect(self.rootB)
        db.migrate(conn)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM item").fetchone()[0], 0)
        conn.close()
        self.assertEqual(csv_bytes(self.rootB), before, "被拒之后 CSV 也被改动了")


def gates_findings(root):
    import collections
    fs = gates.run_all(root, CODE)
    return [f"{f.code}/{f.level}" for f in fs], gates.exit_code(fs), fs


if __name__ == "__main__":
    unittest.main(verbosity=2)
