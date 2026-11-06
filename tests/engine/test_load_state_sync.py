# -*- coding: utf-8 -*-
"""M5-③：`load_state` 这本账存在的理由 —— **引擎不许吃掉别人的编辑**。

起因是 2026-11-06 实测到的两类静默丢数据，两种都不是设想出来的：

    A（同表）新路写一行 → 旧路（没切库的脚本、或人工用编辑器改 CSV）原地改另一行的值
       —— 行数没变 —— → 新路再写一行。`export_csv` 是整批渲染，库里那一格还是旧值，
       于是盘上刚改的值被写回旧内容。用户看到的最后是"我改的东西没了"，没有任何报错。
    B（跨表）改的是 事项清单.csv，动手的却是一次 `dict add`。因为 export 摸到的每一份
       文件都在比对范围里，一次与它无关的写同样能把它抹掉。

第一刀对此只做了**行数**比对（`store._is_stale`），它抓得住 add/删行，抓不住 A 与 B ——
这两种情形的行数都没变。所以 0002 加了一张装载状态表，逐文件记 sha256；`open_conn`
在把库交给任何人读写之前先对账，不一致就整体重载。

本文件因此有两类判据，缺一类都不算守住：
  * 正证：带外编辑在下一次切库写之后**还在**（盘上与库里都在）。
  * 反证：把对账这一步人为弄瞎，编辑**必须**消失 —— 否则上面那条正证判的就不是对账，
    而是某个我没想到的巧合（比如 export 恰好没重写那张表）。
"""
import hashlib
import io
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditengine import bootstrap as bs, csvstore, db, dictionary as dk, gates, ledger, lib, store

CODE = "2026-001"
OTHER = "2026-002"
BO, BE = io.StringIO(), io.StringIO()


def cli(argv, entry=ledger.main):
    with redirect_stdout(BO), redirect_stderr(BE):
        rc = entry(argv)
    return rc, BO.getvalue() + BE.getvalue()


def fresh_root(code=CODE):
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    (root / "_系统").mkdir(parents=True)
    bs.bootstrap_root(root)
    bs.ensure_project(root, code, "某某局", "预算执行审计")
    return root, tmp


def query_db(root, sql, *args):
    conn = db.connect(root)
    try:
        db.migrate(conn)
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def item_csv(root):
    return next(Path(root).rglob("事项清单.csv"))


def out_of_band_edit(root, code, item_id, field, value):
    """旧路/人工那一次写：**不开切库上下文**，直接改 CSV，且保持行数不变。"""
    path = item_csv(root)
    rows = lib.read_csv(path, lib.ITEM_HEADER)
    for r in rows:
        if r["事项编号"] == item_id:
            r[field] = value
    lib.write_csv(path, rows, lib.ITEM_HEADER)
    assert len(lib.read_csv(path, lib.ITEM_HEADER)) == len(rows), "行数变了就不是原地改值"


def book(conn):
    return csvstore.recorded_state(conn)


def add_item(root, name, entry=CODE):
    return cli(["add", "--root", str(root), "--project", entry, "--kind", "item",
                "--set", f"事项名称={name}", "--set", "对应实施方案条目=1.1"])


class OutOfBandEditSurvivesTest(unittest.TestCase):
    """A/B 两类覆盖的正证。"""

    def setUp(self):
        self.root, self.tmp = fresh_root()
        self.addCleanup(self.tmp.cleanup)

    def test_value_only_edit_survives_a_later_switched_write(self):
        """A 类：同表原地改值，下一次切库写**不许**把它渲染掉。"""
        rc, out = add_item(self.root, "甲事项")
        self.assertEqual(rc, 0, out)
        out_of_band_edit(self.root, CODE, "SX-001", "责任人", "带外改的人")
        rc, out = add_item(self.root, "乙事项")
        self.assertEqual(rc, 0, out)
        rows = lib.read_csv(item_csv(self.root), lib.ITEM_HEADER)
        self.assertEqual([r["责任人"] for r in rows], ["带外改的人", ""], rows)
        # 光看盘上还不够：库必须真的把那次编辑吸收了，否则下一轮渲染还会把它吃掉
        self.assertEqual([g[0] for g in query_db(
            self.root, 'SELECT "责任人" FROM item ORDER BY row_no')],
            ["带外改的人", ""], "盘上对了但库里还是旧的 ⇒ 下一次写又会覆盖")

    def test_value_only_edit_survives_a_dict_write_in_another_table(self):
        """B 类：动手的是字典，挨打的是 事项清单 —— 整批渲染没有"无关表"这回事。"""
        rc, out = add_item(self.root, "甲事项")
        self.assertEqual(rc, 0, out)
        out_of_band_edit(self.root, CODE, "SX-001", "责任人", "带外改的人")
        lib.write_csv(self.root / lib.DICT_DIR / "事项字典_本局口径.csv", [
            {"条目号": "DS-0001", "专业审计": "企业", "专业审计细分": "", "业务分类": "财务",
             "审计事项": "财务收支", "事项说明": "s", "核验状态": "本局口径", "来源文号": "",
             "来源文件": "本局口径表", "源文件SHA256": "a" * 64, "接收时间": "2026-10-28",
             "扩展说明": "", "备注": ""}], lib.ITEM_DICT_HEADER)
        rc, out = cli(["--root", str(self.root), "add", "--专业审计", "投资",
                       "--业务分类", "基建", "--事项", "竣工决（结）算", "--说明", "s2",
                       "--新增分类", "--分类说明", "基建类"], dk.main)
        self.assertEqual(rc, 0, out)
        rows = lib.read_csv(item_csv(self.root), lib.ITEM_HEADER)
        self.assertEqual([r["责任人"] for r in rows], ["带外改的人"],
                         "一次字典写抹掉了 事项清单 的带外编辑 ⇒ export 的整批覆盖还在")

    def test_a_blind_drift_check_loses_the_edit(self):
        """反证：把对账弄瞎，上面那条正证必须立刻失效。

        这一条不是在测功能，是在测**本文件的判据有没有牙**：如果编辑在 `drift_scopes`
        永远返回空的情况下仍然存活，那救它的就不是对账，而是别的东西 —— 我会把它
        当成"对账没用"的证据，而不是"更保险"的证据。
        """
        real = csvstore.drift_scopes
        csvstore.drift_scopes = lambda conn, root, codes=None: []
        try:
            rc, out = add_item(self.root, "甲事项")
            self.assertEqual(rc, 0, out)
            out_of_band_edit(self.root, CODE, "SX-001", "责任人", "带外改的人")
            rc, out = add_item(self.root, "乙事项")
            self.assertEqual(rc, 0, out)
        finally:
            csvstore.drift_scopes = real
        rows = lib.read_csv(item_csv(self.root), lib.ITEM_HEADER)
        self.assertEqual([r["责任人"] for r in rows], ["", ""],
                         "对账已经失明却仍没丢数据 ⇒ 正证判的不是对账，本文件的因果链是假的")

    def test_a_read_alone_converges_the_database_to_disk(self):
        """N105 的读侧残差就此结案：连写都没有，只是查一次，库也得代表盘。

        第一版在这里答的是库里的旧值，理由是"行数比对看不见原地改值"。现在对账按内容，
        所以这条断言与 M5-① 当时的结论**相反** —— 反转它的是 0002，不是把测试改绿。
        """
        rc, out = add_item(self.root, "甲事项")
        self.assertEqual(rc, 0, out)
        out_of_band_edit(self.root, CODE, "SX-001", "责任人", "带外改的人")
        # 走引擎的读那一条路（`store.load_rows`），不是直接连库查：直接连库查不经过
        # `open_conn`，判的就不是"引擎会不会对齐"，而是"SQLite 会不会读磁盘"。
        # 第一版这条就是这么假红的 —— 红了以后我才去看自己量的是哪一侧。
        with store.enabled(["item"]):
            answered = [r["责任人"] for r in store.load_rows(self.root, CODE, "item")]
        self.assertEqual(answered, ["带外改的人"],
                         "引擎答的是库里的旧值 ⇒ 对齐只发生在写侧")
        got = [g[0] for g in query_db(self.root, 'SELECT "责任人" FROM item')]
        self.assertEqual(got, ["带外改的人"],
                         "查一次之后库里仍是旧值 ⇒ 它只是这次绕过了库，下次还会答错")

    def test_the_drift_names_the_scope_that_changed(self):
        """对账不仅要响，还要响在该响的那一格 —— 只报"有事"的闸没法.debug。"""
        rc, out = add_item(self.root, "甲事项")
        self.assertEqual(rc, 0, out)
        conn = db.connect(self.root)
        db.migrate(conn)
        self.assertEqual(csvstore.drift_scopes(conn, self.root), [],
                         "刚写完就报漂移 ⇒ 账与盘对不上，后面每条判据都成了碰运气")
        conn.close()
        out_of_band_edit(self.root, CODE, "SX-001", "责任人", "带外改的人")
        conn = db.connect(self.root)
        try:
            db.migrate(conn)
            self.assertEqual(csvstore.drift_scopes(conn, self.root), [f"item:{CODE}"],
                             "行数没变的原地改值必须被点名")
        finally:
            conn.close()


class BookKeepsItsWordTest(unittest.TestCase):
    """这本账自己必须可信：方向齐全、覆盖全、且不被失败的写冒充成"已同步"。"""

    def setUp(self):
        self.root, self.tmp = fresh_root()
        self.addCleanup(self.tmp.cleanup)

    def test_every_synced_file_is_in_the_book_and_fingerprint_matches_disk(self):
        rc, out = add_item(self.root, "甲事项")
        self.assertEqual(rc, 0, out)
        conn = db.connect(self.root)
        try:
            db.migrate(conn)
            scopes = csvstore.sync_scopes(self.root)
            self.assertTrue(scopes, "枚举是空的 ⇒ 整批比对其实什么都没判")
            self.assertEqual(set(book(conn)), set(scopes),
                             "账上的范围与 export 会摸到的文件集合不一致：漏的那些无人看守")
            for scope, path in scopes.items():
                want = "" if not path.is_file() else hashlib.sha256(
                    path.read_bytes()).hexdigest()
                self.assertEqual(book(conn)[scope], want, f"{scope} 的摘要记错了")
            cols = [r[1] for r in conn.execute("PRAGMA table_info(load_state)")]
            self.assertEqual(cols, ["scope", "file", "fingerprint", "synced_at"],
                             f"建表的列与记账写的列漂开了：{cols}")
            self.assertTrue(all(r[0] and r[1] for r in conn.execute(
                "SELECT file, synced_at FROM load_state")), "记账填了空的 file/synced_at")
        finally:
            conn.close()

    def test_a_new_case_directory_counts_as_drift(self):
        """方向二：账上没这个键、盘上却多了一份文件 —— 新增案卷不能当成"与库无关"。"""
        rc, out = add_item(self.root, "甲事项")
        self.assertEqual(rc, 0, out)
        bs.ensure_project(self.root, OTHER, "某某局二", "预算执行审计")
        conn = db.connect(self.root)
        try:
            db.migrate(conn)
            got = csvstore.drift_scopes(conn, self.root)
        finally:
            conn.close()
        self.assertIn(f"item:{OTHER}", got,
                      f"新案卷的 CSV 没被当成漂移：{got} ⇒ 下一次写会按旧库渲染，把新案卷当空气")
        rc, out = add_item(self.root, "乙事项", entry=OTHER)
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(query_db(self.root, "SELECT 项目编号 FROM project")), 2,
                         "重载没把新案卷收进库 ⇒ 漂移识别了却仍然当空气")

    def test_a_deleted_ledger_file_is_a_loud_refusal_not_a_resurrection(self):
        """盘上被人删掉的台账文件，新路必须**拒**，不许按库里的旧内容把它重建出来。

        这与导入侧"文件不存在不等于零行数据"是同一条立场；这里要判的是切库之后
        这条立场还在不在 —— 因为 export 有把它悄悄复活的能力。
        """
        rc, out = add_item(self.root, "甲事项")
        self.assertEqual(rc, 0, out)
        path = item_csv(self.root)
        path.unlink()
        rc, out = add_item(self.root, "乙事项")
        self.assertEqual(rc, 4, f"文件被删却仍写成功：rc={rc} {out}")
        self.assertFalse(path.exists(), "被拒的写却把用户删掉的文件重建出来了")

    def test_a_failed_export_diverges_db_from_disk_but_never_lies_and_self_heals(self):
        """渲染半路失败：库里多一行、盘上还没有 —— 这本账**不许**假装盘上已经有了。

        把这条说清楚是因为它容易被讲反：`load_state` 记的是**盘上**现状的摘要，
        所以它只对"盘有没有被别人动过"负责；库盘之间的分歧由下一次整批渲染收敛。
        于是判据是两个可观察的事实：失败之后账与盘仍然一致（`drift_scopes` 为空 ⇒ 账没撒谎，
        下一次写不会误重载也不会漏重载），以及下一次成功的写把上一次那一行落到盘上。
        """
        rc, out = add_item(self.root, "甲事项")
        self.assertEqual(rc, 0, out)
        real = csvstore.lib.write_csv
        boom = {"armed": True}

        def flaky(path, rows, header):
            # 挡在 export 写的**第一份**文件上（项目台账）：这样后面的文件都还没被重写，
            # 而库里那一行已经提交了 —— 这才是"半套状态"的真实形状。
            if boom["armed"] and Path(path).name == csvstore.PROJECT_FILE.name:
                raise ValueError("故意让渲染失败（判据用的假故障）")
            return real(path, rows, header)

        csvstore.lib.write_csv = flaky
        try:
            rc, out = add_item(self.root, "乙事项")
        finally:
            boom["armed"] = False
            csvstore.lib.write_csv = real
        self.assertEqual(rc, 4, f"渲染失败却回 0：rc={rc} {out}")
        conn = db.connect(self.root)
        try:
            db.migrate(conn)
            self.assertEqual(csvstore.drift_scopes(conn, self.root), [],
                             "导出半路失败之后账与盘对不上 ⇒ 这本账开始撒谎，"
                             "下一次写要么误重载要么漏重载")
            self.assertEqual(len(query_db(self.root, "SELECT 事项编号 FROM item")), 2,
                             "前提：库里那一行必须已经提交了，否则本条判的不是半套状态")
        finally:
            conn.close()
        rc, out = add_item(self.root, "丙事项")
        self.assertEqual(rc, 0, out)
        names = [r["事项名称"] for r in lib.read_csv(item_csv(self.root), lib.ITEM_HEADER)]
        self.assertEqual(names, ["甲事项", "乙事项", "丙事项"],
                         f"下一次整批渲染没收敛上一次的库盘分歧：{names}")


    def test_a_partial_export_does_not_relabel_unwritten_files_as_synced(self):
        """`export_csv(only_project=X)` 只重写 X 那几份，记账也必须只重写 X 那几格。

        记成整本会是这样：别的案号盘上刚被人动过，账却说"已经同步了"，于是下一次整批渲染
        成了覆盖。这条今天就能走到 —— `engine export-csv --project` 就是局部渲染。
        判据方向：局部渲染**之后**，另一案的漂移必须仍然被点名。

        变异证明（2026-11-06 实测）：运行时把 `record_sync` 换成"忽略 codes、永远整本重写"
        那一版，本条立刻红在 `'item:2026-002' not found in []`。也就是说它判的确实是
        **记账的范围**，而不是"碰巧没人动过盘"—— 少这一步，这条就是个没牙的绿。
        """
        rc, out = add_item(self.root, "甲事项")
        self.assertEqual(rc, 0, out)
        bs.ensure_project(self.root, OTHER, "某某局二", "预算执行审计")
        rc, out = add_item(self.root, "另一案事项", entry=OTHER)
        self.assertEqual(rc, 0, out)
        out_of_band_edit(self.root, CODE, "SX-001", "责任人", "带外甲")
        other_csv = next(p for p in Path(self.root).rglob("事项清单.csv")
                         if OTHER in str(p.parent))
        rows = lib.read_csv(other_csv, lib.ITEM_HEADER)
        rows[0]["责任人"] = "带外乙"
        lib.write_csv(other_csv, rows, lib.ITEM_HEADER)
        csvstore.export_csv(self.root, only_project=CODE)
        conn = db.connect(self.root)
        try:
            db.migrate(conn)
            got = csvstore.drift_scopes(conn, self.root)
        finally:
            conn.close()
        self.assertIn(f"item:{OTHER}", got,
                      f"局部渲染把没写过的案号也记成已同步：{got} ⇒ 下一次整批渲染会吃掉它")


class RenderPendingWindowTest(unittest.TestCase):
    """M5-③b：渲染没跑完的那段窗口 —— 代价量出来、说得出口、并且会自己关上。

    这一段是 2026-11-06 做 M5 剩余刀之前的取舍题：`gates` 全部直接读 CSV（读命令不许建库，
    理由与 M5-② 的读侧同源），而 CSV 是产物。于是"库里已落、盘上未刷"这段时间里，
    门禁读的是上一版产物。实测这个差异**不是理论**：字典那条 `DICT_ENTRY_UNKNOWN` 会在
    窗口里响，响的是工具自己的半套状态。这一节因此判三件事：窗口可达、窗口可辨认
    （日志里那条说得清补救动作）、窗口会随下一次成功的写关上。
    收口在 M6（门禁改读库以后窗口整体消失），届时第 2 条要反转 —— 它现在钉的是代价。
    """

    def setUp(self):
        self.root, self.tmp = fresh_root()
        self.addCleanup(self.tmp.cleanup)
        self.dpath = self.root / lib.DICT_DIR / "事项字典_本局口径.csv"
        lib.write_csv(self.dpath, [{"条目号": "DS-0001", "专业审计": "企业",
                                    "专业审计细分": "", "业务分类": "财务",
                                    "审计事项": "财务收支", "事项说明": "s1",
                                    "核验状态": "本局口径", "来源文号": "",
                                    "来源文件": "本局口径表", "源文件SHA256": "a" * 64,
                                    "接收时间": "2026-10-28", "扩展说明": "", "备注": ""}],
                      lib.ITEM_DICT_HEADER)

    def dict_add(self, item, note):
        return cli(["--root", str(self.root), "add", "--专业审计", "投资",
                    "--业务分类", "基建", "--事项", item, "--说明", note,
                    "--新增分类", "--分类说明", "基建类"], dk.main)

    def _break_dict_render(self, argv_call):
        real = csvstore.lib.write_csv
        armed = {"on": True}

        def flaky(path, rows, header):
            if armed["on"] and Path(path).name.startswith("事项字典_"):
                raise ValueError("故意让字典那份渲染失败（判据用的假故障）")
            return real(path, rows, header)

        csvstore.lib.write_csv = flaky
        try:
            out = argv_call()
        finally:
            armed["on"] = False
            csvstore.lib.write_csv = real
        return out

    def test_a_failed_render_leaves_db_ahead_and_says_so(self):
        self.assertEqual(self.dict_add("竣工决（结）算", "s2")[0], 0)
        rc, out = self._break_dict_render(lambda: self.dict_add("第三个事项", "s3"))
        self.assertEqual(rc, 4, f"渲染失败必须报失败：rc={rc} {out}")
        db_ids = [g[0] for g in query_db(self.root, 'SELECT "条目号" FROM dict_item')]
        disk_ids = [r["条目号"] for r in lib.read_csv(self.dpath, lib.ITEM_DICT_HEADER)]
        self.assertEqual(db_ids, ["DS-0001", "DS-0002", "DS-0003"], db_ids)
        self.assertEqual(disk_ids, ["DS-0001", "DS-0002"], disk_ids)
        text = (self.root / "_系统" / "日志" / "变更日志.md").read_text(encoding="utf-8")
        hits = [ln for ln in text.splitlines() if store.RENDER_PENDING_LINE in ln]
        self.assertEqual(len(hits), 1, hits)
        self.assertIn("export", hits[0],
                      f"这条日志必须给出补救动作，而不只是报错：{hits[0]}")

    def test_inside_the_window_gates_report_from_the_previous_product(self):
        """代价本体：窗口里门禁会为一条**库里已经存在**的引用报 ERROR。"""
        self.assertEqual(self.dict_add("竣工决（结）算", "s2")[0], 0)
        self._break_dict_render(lambda: self.dict_add("第三个事项", "s3"))
        # 用不切库的那条路登记问题（直接写 CSV）：任何一次切库写都会整批重渲染，
        # 窗口当场就关上了，那样测的就不是窗口。
        ipath = next(Path(self.root).rglob("问题台账.csv"))
        lib.write_csv(ipath, [{"问题编号": "WT-001", "问题标题": "超标准接待",
                               "字典条目": "DS-0003", "涉及金额": "2.3万"}],
                      lib.ISSUE_HEADER)
        codes = sorted(f.code for f in gates.run_dict_gates(self.root, CODE))
        self.assertIn("DICT_ENTRY_UNKNOWN", codes,
                      f"库里已有 DS-0003 而盘上没有，门禁却没报 ⇒ 窗口不可观察，"
                      f"本节的叙述与 M6 的必要性都要重判：{codes}")

    def test_the_next_switched_write_of_any_table_closes_the_window(self):
        """关上窗口的是**任意一次**成功的切库写，不只是同一张表的写。

        这与 §7.4 开头那条覆盖是同一种"整批"性质，方向反过来用：正因为 export 是整批的，
        半套状态留不住 —— 但只在有人再写一次的时候留不住。所以这条既判收敛，
        也顺便钉住"没有下一次写就一直旧着"这个前提（上一句判的正是那一段）。
        """
        self.assertEqual(self.dict_add("竣工决（结）算", "s2")[0], 0)
        self._break_dict_render(lambda: self.dict_add("第三个事项", "s3"))
        disk_before = [r["条目号"] for r in lib.read_csv(self.dpath, lib.ITEM_DICT_HEADER)]
        self.assertEqual(disk_before, ["DS-0001", "DS-0002"], disk_before)
        rc, out = add_item(self.root, "动的是另一张表")
        self.assertEqual(rc, 0, out)
        disk_after = [r["条目号"] for r in lib.read_csv(self.dpath, lib.ITEM_DICT_HEADER)]
        self.assertEqual(disk_after, ["DS-0001", "DS-0002", "DS-0003"], disk_after)
        codes = sorted(f.code for f in gates.run_dict_gates(self.root, CODE))
        self.assertNotIn("DICT_ENTRY_UNKNOWN", codes,
                         f"整批渲染已经补齐了字典，门禁还报旧产物：{codes}")


class LogShapeTest(unittest.TestCase):
    def test_the_drift_reload_line_is_the_shape_dual_run_filters(self):
        """重载必须留下一条**与首次装载同前缀**的日志：双跑装置按前缀滤库层噪声。

        换个文案的后果不是难看，是 M3 那套臂立刻变假红 —— 一侧多出一条没人滤掉的日志行。
        所以这句话必须由常驻判据钉住，而不是靠我在 store.py 的注释里提醒自己。
        """
        root, tmp = fresh_root()
        self.addCleanup(tmp.cleanup)
        rc, out = add_item(root, "甲事项")
        self.assertEqual(rc, 0, out)
        out_of_band_edit(root, CODE, "SX-001", "责任人", "带外改的人")
        rc, out = add_item(root, "乙事项")
        self.assertEqual(rc, 0, out)
        text = (root / "_系统" / "日志" / "变更日志.md").read_text(encoding="utf-8")
        hits = [ln for ln in text.splitlines() if store.LOAD_LINE in ln and "已重新装载" in ln]
        self.assertEqual(len(hits), 1, hits)
        # 形状必须与首次装载那条**同构**（`- 时间 前缀 正文`）：M3 的双跑装置正是按这个
        # 形状滤掉库层噪声的，`test_dual_path_equivalence.LOG_LINE_RE` 是它的那一半，
        # 这一句是另一半 —— 两侧都判，才不会有"改了文案、臂变假红"这种事。
        m = re.match(r"^- (\d{4}-\d{2}-\d{2} \d{2}:\d{2}) (" + re.escape(store.LOAD_LINE) +
                     r")", hits[0])
        self.assertIsNotNone(m, f"重载日志的形状不是双跑装置认得的那种：{hits[0]!r}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
