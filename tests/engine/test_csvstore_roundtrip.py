# -*- coding: utf-8 -*-
"""M4-② 的往返判据：CSV → 库 → CSV 必须逐字节相等，而且这条闸要证明它看得见变化。

为什么"逐字节"是这里的核心判据：整个退出口（M5 逐能力切库、M6 旧 CSV 退役）靠的
就是"新路产物与旧路产物看不出差别"。差别一旦看不见，退役就成了不可逆的赌注。
所以本文件不只断言相等，还专门准备三条**制造差别**的用例（改一个字段、调一次行序、
删一张文件）——判据看不见差别就等于没有判据。

夹具全部走旧路（bootstrap + ledger + lib.write_csv）造，不是随手写死的样例：
新路的输入必须就是旧路今天真实写出来的东西，否则测的是我想象的格式。
"""
import hashlib
import io
import shutil
import sqlite3
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditengine import csvstore, db, lib, ledger  # noqa: E402
from helpers import make_root  # noqa: E402

DICT = Path(lib.DICT_DIR)
REPO = Path(__file__).resolve().parents[2]


def csv_snapshot(root):
    """业务根下所有 CSV 的字节指纹。含 BOM —— BOM 本身就是要守的 3 个字节。"""
    out = {}
    for p in sorted(Path(root).rglob("*.csv")):
        key = str(p.relative_to(root)).replace("\\", "/")
        out[key] = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
    return out


def seed_full_root(root):
    """旧路写一张完整的链：2 事项 + 2 问题（第二条不挂来源事项）+ 2 证据 + 2 条字典。"""
    code = "2026-001"
    item1 = ledger.add_item(root, code, {"事项名称": "三公经费", "责任人": "张三"})
    ledger.add_item(root, code, {"事项名称": "专项转移支付", "责任人": "李四"})
    issue1 = ledger.add_issue(root, code, {
        "来源事项": item1, "问题标题": "超标准接待", "涉及金额": "2.3万",
        "问题大类": "二·采购招标", "问题类型": "2.4 招标程序不合规", "风险等级": "高风险",
        "问题类别": "违反中央八项规定精神", "依据法规": "《审计法》", "依据条款": "第四十九条",
        "依据全文状态": "有全文", "依据来源": "本地法规库",
        "底稿编号": "DG-001", "证据编号": "ZJ-001", "处理方式": "不予处理",
        "整改要求": "要整改", "整改状态": "未整改", "流转状态": "草拟",
        "责任类型": "不适用"})
    issue2 = ledger.add_issue(root, code, {"问题标题": "尚未挂事项的问题"})
    ledger.add_evidence(root, code, {"问题编号": issue1, "证据名称": "接待清单",
                                     "取证方式": "电子取证", "证据来源": "OA 系统导出",
                                     "文件路径": "03_实施/证据/ZJ-001.pdf"})
    ledger.add_evidence(root, code, {"问题编号": issue2, "证据名称": "记账凭证",
                                     "取证方式": "纸质复印", "证据来源": "财务室",
                                     "文件路径": "03_实施/证据/ZJ-002.pdf"})
    lib.write_csv(root / DICT / "事项字典_本局口径.csv", [
        {"条目号": "DS-0001", "专业审计": "企业", "专业审计细分": "", "业务分类": "财务",
         "审计事项": "财务收支", "事项说明": "s1", "核验状态": "本局口径", "来源文号": "",
         "来源文件": "本局口径表", "源文件SHA256": "a" * 64, "接收时间": "2026-10-28",
         "扩展说明": "", "备注": ""},
        {"条目号": "DS-0002", "专业审计": "投资", "专业审计细分": "", "业务分类": "基建",
         "审计事项": "竣工决（结）算", "事项说明": "s2", "核验状态": "本局口径",
         "来源文号": "", "来源文件": "本局口径表", "源文件SHA256": "b" * 64,
         "接收时间": "2026-10-28", "扩展说明": "本局扩展说明", "备注": "带,逗号"},
    ], lib.ITEM_DICT_HEADER)
    return code


class RoundTripTest(unittest.TestCase):
    def setUp(self):
        self.root, self.proj = make_root(self)
        self.code = seed_full_root(self.root)
        self.before = csv_snapshot(self.root)

    def conn(self):
        conn = db.connect(self.root)
        db.migrate(conn)
        self.addCleanup(conn.close)
        return conn

    def test_import_counts_match_the_written_rows(self):
        rep = csvstore.import_csv(self.root)
        self.assertEqual(
            {k: rep[k] for k in ("project", "item", "issue", "evidence",
                                 "dict_item", "dict_item_files", "dict_category",
                                 "dict_aux")},
            {"project": 1, "item": 2, "issue": 2, "evidence": 2, "dict_item": 2,
             "dict_item_files": 1, "dict_category": 0, "dict_aux": 0},
            rep)
        # 资料类别编码.csv 由 bootstrap 从随包的 类别编码.md 播种，实测 12 行
        self.assertEqual(rep["dict_data_category"], 12, rep)

    def test_round_trip_is_byte_identical(self):
        csvstore.import_csv(self.root)
        rep = csvstore.export_csv(self.root)
        after = csv_snapshot(self.root)
        self.assertEqual(rep["files"], len(after),
                         f"导出报了 {rep['files']} 个文件，根下实际有 {len(after)} 个")
        diff = {k for k in set(self.before) | set(after)
                if self.before.get(k) != after.get(k)}
        self.assertEqual(self.before, after,
                         "CSV → 库 → CSV 不是逐字节相等，差异文件：" + ", ".join(sorted(diff)))

    def test_export_keeps_the_bom_and_crlf(self):
        csvstore.import_csv(self.root)
        csvstore.export_csv(self.root)
        raw = (self.proj / "问题台账.csv").read_bytes()
        self.assertEqual(raw[:3], b"\xef\xbb\xbf", ascii(raw[:16]))
        self.assertIn(b"\r\n", raw, "导出丢了 CRLF，Excel 会把整表挤成一行")

    # ------------------------------------------------- 这条闸看得见差别吗（三条反证）

    def _break_then_export(self, mutate):
        csvstore.import_csv(self.root)
        conn = self.conn()
        mutate(conn)
        conn.commit()
        csvstore.export_csv(self.root)
        return csv_snapshot(self.root)

    def test_the_byte_gate_sees_a_single_field_change(self):
        """改库里一个值再导出，指纹必须变。不变 ⇒ 上面那条"逐字节相等"是恒绿的。"""
        def mutate(conn):
            conn.execute('UPDATE issue SET "涉及金额"=? WHERE "问题编号"=\'WT-001\'',
                         ("9.9万",))
        self.assertNotEqual(self.before, self._break_then_export(mutate),
                            "改了字段导出后指纹没变 ⇒ 比对判不到内容")

    def test_the_byte_gate_sees_a_row_order_change(self):
        """库里把 row_no 调乱再导出，指纹必须变。

        这条同时证明 row_no 不是装饰：没有它（或导出没按它排），两行互换是查不出来的，
        而"列数对得上、顺序错了"正是最难发现的一类静默。
        """
        def mutate(conn):
            conn.execute("UPDATE item SET row_no = 9 - row_no")    # 两行互换
        self.assertNotEqual(self.before, self._break_then_export(mutate),
                            "两行对调后导出没变化 ⇒ 导出顺序不是由 row_no 决定的")

    def test_the_byte_gate_sees_a_missing_file(self):
        """导出必须把盘上文件**收敛到库的内容**：库里没行了，文件就只剩表头，而不是留着旧数据。

        这条不是补出来的漂亮断言 —— 它是这条用例第一次跑出来的真缺陷：那时 export 只按
        `SELECT DISTINCT src_file FROM dict_item` 写文件，把字典清空之后导出**什么都没写**，
        盘上那份字典原封不动留着。旧路 `save_entries(path, [], header)` 对空列表写的是
        "只剩表头"，所以新路的形状必须也是那个，否则双跑看到的差异是"库已经不认的旧盘"。
        删文件不在导出职权内：那是用户的文件。

        (a) 是对照半：只删磁盘文件、库里还在 → 导出重建 → 与原始快照一致（闸不该误报）。
        """
        csvstore.import_csv(self.root)
        # (a) 只删磁盘文件、库里还在 → 导出重建 → 与原始快照一致（闸不该误报）
        (self.root / DICT / "事项字典_本局口径.csv").unlink()
        csvstore.export_csv(self.root)
        self.assertEqual(self.before, csv_snapshot(self.root),
                         "库里仍有数据、导出却没重建出文件 ⇒ 导出漏了这份")
        # (b) 库里少掉这份版本文件的所有行 → 导出后文件必须收敛成"只剩表头"
        conn = self.conn()
        conn.execute("DELETE FROM dict_item")
        conn.commit()
        csvstore.export_csv(self.root)
        after = csv_snapshot(self.root)
        self.assertNotEqual(self.before, after,
                            "库里清空了字典，导出后快照仍相等 ⇒ 盘上还留着库已经不认的旧数据")
        key = f"{lib.DICT_DIR}/事项字典_本局口径.csv"
        self.assertIn(key, after, "导出把文件删了——收敛成空表可以，删用户的文件不行")
        left = lib.read_csv(self.root / DICT / "事项字典_本局口径.csv", lib.ITEM_DICT_HEADER)
        self.assertEqual(left, [], "库里 0 行而盘上还有行：导出没有按库内容收敛")

    # -------------------------------------------------------- 行序：结构保证而非巧合

    def test_unsorted_input_round_trips_exactly(self):
        """CSV 行序**故意不按编号升序**，往返仍须逐字节相等。

        真实三案实测都是升序（spec §5），但那是对当前数据的观察，不是工具的承诺；
        这一条把承诺钉在 row_no 上，而不是钉在"碰巧升序"上。

        变异实测（都跑在子进程里重新 import，不是同进程改文件——那样改不动已加载的模块）：
        把导出的 `ORDER BY row_no` 换成 `ORDER BY 1` ⇒ 本条红；换成 `ORDER BY rowid` ⇒ 本条**绿**。
        后半个读数要如实记下：整体重载之后 rowid 序与 row_no 序恰好相同，所以本判据
        区分不了这两者，它证明的是"顺序来自一个显式列"，不是"rowid 一定不行"。
        row_no 相对 rowid 的实际价值在 M5 之后才出现（`INSERT OR REPLACE` 会移动 rowid，
        不会移动我们自己维护的 row_no）。
        """
        rows = [{"事项编号": "SX-002", "事项名称": "乙", "对应实施方案条目": "",
                 "审计目标": "", "拟用审计方法": "", "责任人": "", "完成状态": "未开展",
                 "字典条目": ""},
                {"事项编号": "SX-001", "事项名称": "甲", "对应实施方案条目": "",
                 "审计目标": "", "拟用审计方法": "", "责任人": "", "完成状态": "未开展",
                 "字典条目": ""}]
        path = self.proj / "事项清单.csv"
        lib.write_csv(path, rows, lib.ITEM_HEADER)
        self.assertGreater(rows[0]["事项编号"], rows[1]["事项编号"], "夹具没造出逆序")
        before = csv_snapshot(self.root)
        csvstore.import_csv(self.root, replace=True)
        csvstore.export_csv(self.root)
        self.assertEqual(before, csv_snapshot(self.root),
                         "逆序输入没能原样复现 ⇒ 导出顺序不是结构保证")
        got = lib.read_csv(path, lib.ITEM_HEADER)
        self.assertEqual([r["事项编号"] for r in got], ["SX-002", "SX-001"])

    # ------------------------------------------------------------ 空串 / NULL 的分界

    def test_empty_link_column_is_stored_null_and_still_round_trips(self):
        """`来源事项` 为空必须存 NULL，不能存空串。

        旧路允许先登记问题后补事项（夹具里第二条就是这样），这不是假想情形。存成空串
        的话，SQLite 会拿 (项目, '') 去 item 表找父行 —— 找不到 ⇒ 真实台账一行都导不进去；
        反过来"挂到一个不存在的编号上"必须被拒（下一条）。
        """
        csvstore.import_csv(self.root)
        conn = self.conn()
        self.assertEqual(conn.execute(
            'SELECT COUNT(*) FROM issue WHERE "来源事项" IS NULL').fetchone()[0], 1,
            "空链接列没存成 NULL")
        self.assertEqual(conn.execute(
            'SELECT COUNT(*) FROM issue WHERE "来源事项"=?', ("",)).fetchone()[0], 0,
            "空串冒充了『没挂上』")
        csvstore.export_csv(self.root)
        self.assertEqual(self.before, csv_snapshot(self.root),
                         "NULL → 空串 这一步没还原，往返不是逐字节")

    def test_dangling_link_is_rejected_at_import(self):
        """挂到不存在的问题编号：外键必须当场拒，而不是让库带着一处断链收下。

        判据看的是报错原文里的 `FOREIGN KEY`：NOT NULL / UNIQUE 违约也是同一个异常类，
        只 assertRaises 的话"导入器自己写错了列"也能让这条绿过去。
        """
        path = self.proj / "证据台账.csv"
        rows = lib.read_csv(path, lib.EVIDENCE_HEADER)
        rows[0]["问题编号"] = "WT-999"
        lib.write_csv(path, rows, lib.EVIDENCE_HEADER)
        with self.assertRaises(sqlite3.IntegrityError) as ctx:
            csvstore.import_csv(self.root, replace=True)
        self.assertIn("FOREIGN KEY", str(ctx.exception), str(ctx.exception))

    def test_import_leaves_nothing_behind_when_it_rejects(self):
        """拒绝之后库里不许多出任何一行：不能留下"项目进去了、事项进了一半"的半棵树。

        机制要说准（变异实测）：在 `_wipe`/`_import_projects` 之后插一句 `conn.commit()`
        ⇒ 本条红（1 failed），证明它判的确实是"有没有半棵树"；而把 `except` 里的
        `conn.rollback()` 换成 pass ⇒ 本条**绿**。所以真正兜住半棵树的是 sqlite3 的
        隐式事务 + 从不提交 + `conn.close()`，那句 rollback 是**冗余但有意**的一层：
        显式、读代码的人一眼看得懂，而且哪天有人在中间加了 commit 它仍是对的。
        这条绿不记在 rollback 头上。
        """
        path = self.proj / "证据台账.csv"
        rows = lib.read_csv(path, lib.EVIDENCE_HEADER)
        rows[0]["问题编号"] = "WT-999"
        lib.write_csv(path, rows, lib.EVIDENCE_HEADER)
        with self.assertRaises(sqlite3.IntegrityError):
            csvstore.import_csv(self.root, replace=True)
        conn = self.conn()
        for table in ("project", "item", "issue", "evidence", "dict_item"):
            self.assertEqual(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0],
                             0, f"失败之后 {table} 里留下了行")

    # ------------------------------------------------------------------ 拒绝与幂等

    def test_import_refuses_to_overwrite_a_used_db(self):
        csvstore.import_csv(self.root)
        with self.assertRaises(csvstore.StoreError) as ctx:
            csvstore.import_csv(self.root)
        self.assertIn("--replace", str(ctx.exception))

    def test_replace_is_idempotent(self):
        first = csvstore.import_csv(self.root)
        second = csvstore.import_csv(self.root, replace=True)
        self.assertEqual(first, second, "整体重载不是幂等的：第二次报的数不一样")

    def test_replace_refuses_when_other_writers_own_rows(self):
        """底稿索引由盘上扫描维护，不由导入维护；带着它的 --replace 必须被拒。

        拒的理由是可观察的后果：整体重载要删 project 行，那会留下指向空号的 workpaper，
        而 SQLite 那时只报一句 "FOREIGN KEY constraint failed"，看不出是谁在挡。
        """
        csvstore.import_csv(self.root)
        conn = self.conn()
        conn.execute('INSERT INTO workpaper (project_code, "底稿编号", path, sha256) '
                     'VALUES (?,?,?,?)',
                     (self.code, "DG-001", "03_实施/底稿/DG-001.md", "c" * 64))
        conn.commit()
        with self.assertRaises(csvstore.StoreError) as ctx:
            csvstore.import_csv(self.root, replace=True)
        self.assertIn("workpaper", str(ctx.exception), str(ctx.exception))

    def test_missing_project_ledger_file_is_refused_not_read_as_zero_rows(self):
        path = self.proj / "事项清单.csv"
        path.unlink()
        with self.assertRaises(csvstore.StoreError) as ctx:
            csvstore.import_csv(self.root, replace=True)
        self.assertIn("事项清单.csv", str(ctx.exception), str(ctx.exception))

    def test_missing_project_roster_is_refused_not_read_as_zero_rows(self):
        path = self.root / "_系统" / "项目台账.csv"
        path.unlink()
        with self.assertRaises(csvstore.StoreError) as ctx:
            csvstore.import_csv(self.root, replace=True)
        self.assertIn("项目台账.csv", str(ctx.exception), str(ctx.exception))

    def test_export_refuses_without_a_db(self):
        with self.assertRaises(csvstore.StoreError) as ctx:
            csvstore.export_csv(self.root)
        self.assertIn("import-csv", str(ctx.exception))

    def test_export_does_not_create_a_missing_project_dir(self):
        """目录不在就拒绝：替它造一个新目录，等于承认库可以决定盘上长什么样。"""
        csvstore.import_csv(self.root)
        shutil.rmtree(self.proj)
        with self.assertRaises(ValueError):
            csvstore.export_csv(self.root)

    # ---------------------------------------------------------- 单点：路径解析不另立

    def test_paths_come_from_the_ledger_module(self):
        """import/export 必须调 ledger 现在挂着的那个路径函数，不许自己拼项目目录。

        见证方式是换掉 `ledger.__dict__` 里的函数看有没有被调到 —— 不是比对结果路径：
        结果一样不代表走的是同一条代码。（这也是 `_ledger_path` 按名字取而不是把函数
        对象抄进常量表的原因：抄对象的话，这条判据换不动，成了恒假断言。）
        """
        seen = []
        real = ledger._item_path

        def spy(root, code):
            seen.append(code)
            return real(root, code)

        ledger._item_path = spy
        try:
            csvstore.import_csv(self.root)
            csvstore.export_csv(self.root)
        finally:
            ledger._item_path = real
        self.assertEqual(set(seen), {self.code},
                         "出现了别的案号 ⇒ 路径不是每次都由 ledger 提供，两路会在项目目录上分家")
        # 计数只判"不少于今天这几个调用点"，不写死等于几：import、export，以及 M5-③ 之后
        # 记账那两处（record_sync 走同一份枚举）都经过这里。写死 2 会把"多了一个诚实的
        # 调用点"变成红，而这条判据真正要守的是**每一次**都由 ledger 给路径 ——
        # 那由上一句（没有别的案号）与本句（至少三个调用点都发生过）合起来才成立。
        self.assertGreaterEqual(len(seen), 3,
                                f"import/export/记账 至少各调一次路径函数，实得 {seen}")

    # ---------------------------------------------------------------- 发号器种子

    def test_sequence_seed_equals_old_path_arithmetic(self):
        """库里的 next 必须等于旧路下一步会发的号 —— 用旧路自己的函数算，不另数一遍。"""
        csvstore.import_csv(self.root)
        conn = self.conn()
        for table, prefix, col in (("item", "SX", "事项编号"),
                                   ("issue", "WT", "问题编号"),
                                   ("evidence", "ZJ", "证据编号")):
            have = [r[0] for r in conn.execute(
                f'SELECT "{col}" FROM {table} WHERE project_code=?', (self.code,))]
            want = int(lib.next_id(have, prefix).split("-")[1])
            got = conn.execute(
                "SELECT next FROM id_seq WHERE project_code=? AND kind=?",
                (self.code, prefix)).fetchone()[0]
            self.assertEqual(got, want, f"{prefix}: 库里 {got}，旧路下一步会发 {want}")
        year = self.code.split("-")[0]
        got = conn.execute("SELECT next FROM project_seq WHERE year=?", (year,)).fetchone()[0]
        self.assertEqual(got, int(lib.next_project_code([self.code], year).split("-")[1]))

    def test_dict_item_split_survives_two_version_files(self):
        """两份 `事项字典_*.csv` 各自复现，而不是被压成一份。

        旧路的合并加载会给每行挂 `_文件`（lib.load_item_dict），src_file 是它的库内对应物。
        """
        base = self.root / DICT / "事项字典_本局口径.csv"
        rows = lib.read_csv(base, lib.ITEM_DICT_HEADER)
        lib.write_csv(self.root / DICT / "事项字典_旧口径.csv",
                      [dict(rows[0], 条目号="DS-9001"), dict(rows[1], 条目号="DS-9002")],
                      lib.ITEM_DICT_HEADER)
        before = csv_snapshot(self.root)
        csvstore.import_csv(self.root, replace=True)
        csvstore.export_csv(self.root)
        self.assertEqual(before, csv_snapshot(self.root), "两份版本文件没能各自复现")
        conn = self.conn()
        got = dict(conn.execute(
            "SELECT src_file, COUNT(*) FROM dict_item GROUP BY src_file").fetchall())
        self.assertEqual(got, {"事项字典_本局口径.csv": 2, "事项字典_旧口径.csv": 2}, got)

    def test_src_file_must_be_a_bare_name(self):
        """库里一条被改成 `../escape.csv` 的行，不能把 CSV 写到业务根外面。"""
        csvstore.import_csv(self.root)
        conn = self.conn()
        conn.execute("UPDATE dict_item SET src_file='../escape.csv'")
        conn.commit()
        conn.close()
        with self.assertRaises(csvstore.StoreError):
            csvstore.export_csv(self.root)
        self.assertFalse((self.root.parent / "escape.csv").exists(),
                         "越界文件真的被写出去了")

    # ---------------------------------------------------------------- CLI 与退出码

    def test_cli_success_output_is_ascii_only(self):
        """成功路径的 stdout 必须只含 ASCII：本机控制台是 GBK 代码页，一句中文 print
        抛的是 UnicodeEncodeError，使用者看到 traceback 而不是结果。"""
        buf1, buf2 = io.StringIO(), io.StringIO()
        with redirect_stdout(buf1):
            self.assertEqual(csvstore.main_import(["--root", str(self.root)]), 0)
        with redirect_stdout(buf2):
            self.assertEqual(csvstore.main_export(["--root", str(self.root)]), 0)
        for text, label in ((buf1.getvalue(), "import-csv"), (buf2.getvalue(), "export")):
            try:
                text.encode("ascii")
            except UnicodeEncodeError as exc:
                self.fail(f"{label} 成功路径往 stdout 打了非 ASCII：{exc}\n{text!r}")
            self.assertIn("ok", text, f"{label} 没打成功行：{text!r}")
        self.assertNotIn("details", buf1.getvalue() + buf2.getvalue(),
                         "文件明细（含中文文件名）不该进 stdout")

    def test_cli_rejected_returns_4_and_missing_root_3(self):
        err = io.StringIO()
        with redirect_stdout(err):
            self.assertEqual(csvstore.main_import(["--root", str(self.root)]), 0)
        err2 = io.StringIO()
        with redirect_stderr(err2):
            self.assertEqual(csvstore.main_import(["--root", str(self.root)]), 4,
                             "库里已有数据又没给 --replace，必须按『被拒绝』回 4")
        self.assertIn("rejected", err2.getvalue())
        err3 = io.StringIO()
        with redirect_stderr(err3):
            self.assertEqual(
                csvstore.main_import(["--root", str(self.root / "nope")]), 3,
                "业务根不存在必须回 3")
        self.assertIn("missing", err3.getvalue())

    def test_migrate_cli_reports_head_and_is_idempotent(self):
        out1, out2 = io.StringIO(), io.StringIO()
        with redirect_stdout(out1):
            self.assertEqual(csvstore.main_migrate(["--root", str(self.root)]), 0)
        # head 从迁移包算出来，不写死数字：写死的那一份每次加迁移都要有人记得改，
        # 而"记得改"不是判据 —— 加 0002 的当口它就是这么红的（红得对，但不该靠人记）。
        head = max(n for n, _ in db.read_scripts(db.MIGRATIONS_DIR))
        self.assertIn(f"head={head}", out1.getvalue(), out1.getvalue())
        with redirect_stdout(out2):
            self.assertEqual(csvstore.main_migrate(["--root", str(self.root)]), 0)
        self.assertIn("applied=-", out2.getvalue(),
                      "第二次 migrate 不该再应用任何脚本：" + out2.getvalue())
        # 第二次也要判 head：这一次"本轮应用了什么"是空的，若打印的是"最后应用的那支"
        # 而不是"库现在的版本"，上一句判不出 —— 差别恰恰在空应用那一趟才暴露。
        self.assertIn(f"head={head}", out2.getvalue(), out2.getvalue())


class NoStrayWriteTest(unittest.TestCase):
    """导入/导出只准动业务根：仓库工作树里不许多出任何东西。"""

    def test_nothing_appears_outside_the_business_root(self):
        root, _proj = make_root(self)
        seed_full_root(root)
        before = csv_snapshot(root)
        top_before = {p.name for p in REPO.iterdir()}
        csvstore.import_csv(root)
        csvstore.export_csv(root)
        self.assertEqual(before, csv_snapshot(root), "跑之前之后 CSV 就不该变")
        self.assertTrue((root / "_系统" / "台账.db").is_file(), "库没落在业务根里")
        self.assertEqual(top_before, {p.name for p in REPO.iterdir()},
                         "工作树根目录冒出了新文件——说明有相对路径写到了仓库里")


if __name__ == "__main__":
    unittest.main(verbosity=2)
