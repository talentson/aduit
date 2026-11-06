# -*- coding: utf-8 -*-
"""M5-② 判据：字典的**写**路径切到库，**读**路径故意不动 —— 两边都要有牙。

这一刀最需要说清的是那个不对称，因为它不是偷懒：

* 写切库：`dict add` / `dict import` / `dict aux` 落到库里，再由 `export` 渲染回版本文件。
* 读不动：`lib.load_item_dict` 的契约是"把坏条目号、跨文件重号**收集成 problems** 交给门禁"，
  它不抛。库那侧做不到同一件事 —— 主键冲突在 INSERT 那一刻就抛。把会记账的读法换成
  会抛的读法，等于把门禁的眼睛换掉：字典坏掉时本来应该说"字典坏了，先去修"，
  换成抛异常之后，用户看到的是 traceback 而不是结论。

所以本文件既判"写确实进了库"，也判"读仍然是那条会记账的路"，两条都要有反证。
残差登记在 KNOWN_GAPS N106（盘上字典被改坏到库无法表示的程度时，写会被拒；
而读仍按盘上内容给结论 —— 两边口径不同这件事必须可见）。

CLI 形状记在这里免得再踩：`--root` 是**顶层**选项，必须写在子命令之前
（`dictionary.py --root R add …`）；把它放在 `add` 后面 argparse 直接 rc=2。
"""
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditengine import bootstrap as bs, db, dictionary as dk, gates, lib, store  # noqa: E402

CODE = "2026-001"


def add_args(item, aud="投资", cat="基建", note="s"):
    """一条 `dict add` 的完整参数：业务分类必须同时声明，否则被既有值域校验回 rc=4。"""
    return ("--专业审计", aud, "--业务分类", cat, "--事项", item, "--说明", note,
            "--新增分类", "--分类说明", f"{cat}类新加")


def fresh_root():
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    (root / "_系统").mkdir(parents=True)
    bs.bootstrap_root(root)
    bs.ensure_project(root, CODE, "某某局", "预算执行审计")
    lib.write_csv(root / lib.DICT_DIR / "事项字典_本局口径.csv", [
        {"条目号": "DS-0001", "专业审计": "企业", "专业审计细分": "", "业务分类": "财务",
         "审计事项": "财务收支", "事项说明": "s1", "核验状态": "本局口径", "来源文号": "",
         "来源文件": "本局口径表", "源文件SHA256": "a" * 64, "接收时间": "2026-10-28",
         "扩展说明": "", "备注": ""}], lib.ITEM_DICT_HEADER)
    return root, tmp


def dcli(root, cmd, *args):
    """走 CLI（会开切库上下文的那条路）。`--root` 必须在子命令之前。"""
    buf_out, buf_err = io.StringIO(), io.StringIO()
    with redirect_stdout(buf_out), redirect_stderr(buf_err):
        rc = dk.main(["--root", str(root), cmd, *args])
    return rc, buf_out.getvalue(), buf_err.getvalue()


def direct_add(root, *args):
    """对照侧：绕过 CLI 直接调 handler ⇒ 上下文没开，就是切库前那条写路。"""
    parsed = dk.build_parser().parse_args(
        ["--root", str(root), "add", *args])
    return dk.cmd_add(root, parsed)


def csv_bytes(root):
    return {str(p.relative_to(root)).replace("\\", "/"): p.read_bytes()
            for p in sorted(Path(root).rglob("*.csv"))}


def query_db(root, sql, *args):
    conn = db.connect(root)
    try:
        db.migrate(conn)
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


class DictWriteCutoverTest(unittest.TestCase):
    ADD = add_args("竣工决（结）算", note="s2")

    def setUp(self):
        self.root, self.tmp = fresh_root()
        self.addCleanup(self.tmp.cleanup)
        self.dict_path = self.root / lib.DICT_DIR / "事项字典_本局口径.csv"

    def test_add_lands_in_db_and_renders_the_version_file(self):
        rc, out, err = dcli(self.root, "add", *self.ADD)
        self.assertEqual(rc, 0, err)
        got = [g[0] for g in query_db(self.root, 'SELECT "审计事项" FROM dict_item')]
        self.assertEqual(got, ["财务收支", "竣工决（结）算"], got)
        names = [r["审计事项"] for r in lib.read_csv(self.dict_path, lib.ITEM_DICT_HEADER)]
        self.assertEqual(names, ["财务收支", "竣工决（结）算"],
                         "库里写了但版本文件没渲染出来 ⇒ 门禁读的仍是旧内容")
        self.assertIn("DS-0002", self.dict_path.read_text(encoding="utf-8-sig"))

    def test_switched_and_unswitched_writes_produce_identical_bytes(self):
        """同一笔 `dict add`，走库与不走库，两条路产出的 CSV 必须逐字节相同。"""
        rc_a, _o, err_a = dcli(self.root, "add", *self.ADD)
        self.assertEqual(rc_a, 0, err_a)
        root_b, tmp_b = fresh_root()
        self.addCleanup(tmp_b.cleanup)
        self.assertEqual(direct_add(root_b, *self.ADD), 0)
        a, b = csv_bytes(self.root), csv_bytes(root_b)
        self.assertEqual(sorted(a), sorted(b), f"文件集合不同：{set(a) ^ set(b)}")
        diff = [k for k in a if a[k] != b[k]]
        self.assertEqual(diff, [], f"同一次写在两路产出不同字节：{diff}")

    def test_read_subcommands_do_not_create_a_database(self):
        """`lookup/plan/coverage/synonyms` 是读：它们不许建库。

        半径与 M5-① 同理 —— 一条读命令顺手建库、装载、重渲染，等于把读变成写；
        而读命令天天被门禁与技能调用，这条线的粗细直接决定切库的影响面。
        """
        for cmd, extra in (("lookup", ("--kw", "财务收支")),
                           ("coverage", ("--project", CODE)),
                           ("synonyms", ()),
                           ("plan", ("--project", CODE))):
            rc, out, err = dcli(self.root, cmd, *extra)
            self.assertIn(rc, (0, 4), f"{cmd} 退出码意外：{rc} {err} {out}")
            self.assertFalse(db.db_path(self.root).exists(),
                             f"{cmd} 是读命令，却把库建出来了")

    def test_aux_write_lands_in_db(self):
        src = self.root / "aux_src.csv"
        src.write_text("审计事项,说明\n资金链穿透,穿透法\n合同核对,核对法\n", encoding="utf-8")
        rc, out, err = dcli(self.root, "aux", "--词表", "拟用审计方法",
                            "--name-col", "审计事项", "--desc-col", "说明",
                            "--csv", str(src))
        self.assertEqual(rc, 0, f"{err} {out}")
        vals = [v[0] for v in query_db(
            self.root, 'SELECT "取值" FROM dict_aux ORDER BY row_no')]
        self.assertEqual(vals, ["资金链穿透", "合同核对"], vals)
        aux_csv = (self.root / lib.DICT_DIR / "辅助词表.csv").read_text(
            encoding="utf-8-sig")
        self.assertIn("资金链穿透", aux_csv, "aux 写库之后没渲染回 CSV")

    def test_category_declaration_lands_in_db(self):
        rc, _o, err = dcli(self.root, "add", *self.ADD)
        self.assertEqual(rc, 0, err)
        cats = query_db(self.root,
                        'SELECT "名称", row_no FROM dict_category ORDER BY row_no')
        self.assertIn("基建", [c[0] for c in cats], cats)
        self.assertEqual([c[1] for c in cats], list(range(len(cats))),
                         f"类别登记渲染出来的行号不连续：{cats}")

    def test_two_version_files_diverge_and_both_sides_are_measured(self):
        """两份版本文件时两路**不等价**，而这一条把两边的结果都测出来，不靠猜。

        旧路 `cmd_add` 是"读全量合并 → 整份写进目标版本文件"：两份文件时它会把另一份里的
        `DS-8001` 也塞进目标，于是盘上两份文件出现同一批条目号 —— 而这正是
        `lib.load_item_dict` 报 `重复` 的形状，也就是说旧路在这里默默产出一个坏字典
        （`dict import` 那侧早就防着这件事：`不能新建第二个字典文件`）。
        新路把同一件事变成拒绝（库里 `条目号` 是主键）。谁更对不在本条判据范围内，
        本条只钉三件可观察的事：新路确实拒、拒完不动另一份文件、旧路确实产出重复。
        差异登记 N106。
        """
        other = self.root / lib.DICT_DIR / "事项字典_旧口径.csv"
        base_row = lib.read_csv(self.dict_path, lib.ITEM_DICT_HEADER)[0]
        lib.write_csv(other, [dict(base_row, 条目号="DS-8001", 审计事项="旧口径事项")],
                      lib.ITEM_DICT_HEADER)
        before = other.read_bytes()
        rc, _o, err = dcli(self.root, "add", *self.ADD,
                           "--version-file", "事项字典_旧口径.csv")
        self.assertEqual(rc, 4, f"新路本该拒掉这次写：rc={rc}")
        # `dictionary.py` 的 stderr 是刻意全 ASCII 的（GBK 控制台上打中文会抛
        # UnicodeEncodeError），所以这里要先还原再判 —— 直接 in 一条转义过的串
        # 会得到"消息里没有列名"的假失败，我第一版就是这么红的。
        decoded = err.encode("ascii", "backslashreplace").decode("unicode_escape")
        self.assertIn("条目号", decoded, err)
        self.assertIn("UNIQUE", err, err)
        self.assertEqual(other.read_bytes(), before,
                         "被拒的写却动了另一份版本文件 ⇒ 拒绝不彻底")

        # 旧路那一侧：同一个起点，同样的参数，它"成功"了 —— 而成功的产物是坏字典
        root_b, tmp_b = fresh_root()
        self.addCleanup(tmp_b.cleanup)
        other_b = root_b / lib.DICT_DIR / "事项字典_旧口径.csv"
        lib.write_csv(other_b, [dict(base_row, 条目号="DS-8001", 审计事项="旧口径事项")],
                      lib.ITEM_DICT_HEADER)
        parsed = dk.build_parser().parse_args(
            ["--root", str(root_b), "add", *self.ADD,
             "--version-file", "事项字典_旧口径.csv"])
        self.assertEqual(dk.cmd_add(root_b, parsed), 0,
                         "前提变了：旧路现在也拒了，那 N106 这半条该删")
        _entries, problems = lib.load_item_dict(root_b)
        self.assertTrue(any("重复" in p for p in problems),
                        f"旧路产出的两份文件竟不重复 ⇒ 本条的差异叙述是假的：{problems}")

    def test_numbering_is_unchanged_by_the_cutover(self):
        """条目号仍按旧路的"取最大值 +1"，切库不许把它换成另一种数法。"""
        for i in range(3):
            rc, _o, err = dcli(self.root, "add", *add_args(f"新事项{i}"))
            self.assertEqual(rc, 0, err)
        names = lib.read_csv(self.dict_path, lib.ITEM_DICT_HEADER)
        self.assertEqual([r["条目号"] for r in names],
                         ["DS-0001", "DS-0002", "DS-0003", "DS-0004"],
                         [r["条目号"] for r in names])


class DictReadContractTest(unittest.TestCase):
    """读侧那条"会记账不抛"的契约必须被证明还在 —— 否则 M5-② 就成了偷偷换眼睛。"""

    def setUp(self):
        self.root, self.tmp = fresh_root()
        self.addCleanup(self.tmp.cleanup)

    def _duplicate_across_files(self):
        dup = self.root / lib.DICT_DIR / "事项字典_旧口径.csv"
        rows = lib.read_csv(self.root / lib.DICT_DIR / "事项字典_本局口径.csv",
                            lib.ITEM_DICT_HEADER)
        lib.write_csv(dup, [dict(rows[0])], lib.ITEM_DICT_HEADER)   # 同一条 DS-0001
        return dup

    def test_broken_dictionary_still_reports_problems_instead_of_crashing(self):
        """跨文件重号：旧路把它收进 problems（门禁据此报"字典坏了"），不是 traceback。

        这一条就是"读侧为什么不切"的证据：库里 `条目号` 是主键，这种字典**根本导不进去**。
        读若也切到库，用户在这里看到的会是异常，而不是"先去修字典"的结论。
        """
        self._duplicate_across_files()
        _entries, problems = lib.load_item_dict(self.root)
        self.assertTrue(problems, "重号没被收集成 problems ⇒ 门禁早就没这只眼了")
        self.assertIn("重复", "；".join(problems))

    def test_write_is_refused_and_leaves_no_partial_state(self):
        """N106 的残差要可见：字典坏到库无法表示时，写被拒，且不许留下半新半旧。"""
        self._duplicate_across_files()
        before = csv_bytes(self.root)
        rc, _o, err = dcli(self.root, "add", *add_args("不该被写进去"))
        self.assertEqual(rc, 4, f"字典坏掉却写成功了：{rc} {err}")
        self.assertEqual(csv_bytes(self.root), before,
                         "被拒之后盘上还多了库文件 ⇒ 拒绝不彻底")
        self.assertFalse(db.db_path(self.root).exists(),
                         "写被拒却还是建了库 —— 拒绝必须是整段的")


class DictGateEquivalenceTest(unittest.TestCase):
    def setUp(self):
        self.root, self.tmp = fresh_root()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(store.switch_off)

    def test_gate_findings_identical_after_dict_write_both_ways(self):
        """同一笔字典写，两路产出的门禁结论 (code,level) 与 rc 必须相同。"""
        rc, _o, err = dcli(self.root, "add", *add_args("竣工决（结）算", note="s2"))
        self.assertEqual(rc, 0, err)
        switched = sorted(f"{f.code}/{f.level}" for f in gates.run_all(self.root, CODE))
        root2, tmp2 = fresh_root()
        self.addCleanup(tmp2.cleanup)
        self.assertEqual(direct_add(root2, *add_args("竣工决（结）算", note="s2")), 0)
        control = sorted(f"{f.code}/{f.level}" for f in gates.run_all(root2, CODE))
        self.assertTrue(switched, "门禁一条都不报 ⇒ 两路相等是空相等")
        self.assertEqual(switched, control,
                         f"字典切库改变了门禁结论：只新有 {set(switched) - set(control)}，"
                         f"只旧有 {set(control) - set(switched)}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
