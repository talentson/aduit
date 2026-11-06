# -*- coding: utf-8 -*-
"""台账库 schema 与 lib 表头的绑定判据（M4 的漂移闸）。

为什么必须有：导出是按 `lib.*_HEADER` 的顺序写 CSV 的，而建表是按迁移 SQL。两边一旦漂开，
故障面是 `read_csv` 抛 HeaderError 或者更糟——列数对得上但顺序错了，读回来的每一列
都装着别的列的数据，而**没有任何一处会报错**。这是最坏的一类静默。

判据本身也要被证明不是恒绿：`test_the_drift_gate_itself_detects_a_missing_column`
现场拿真 SQL 删掉一列，断言比对能发现。删列不是假想敌——生成这份 SQL 时我就真的
把 `project` 的最后一列「状态」写丢了（`col_lines(HEADER[:-1])` 配主键子句，
而主键子句不声明列），是本判据要抓的那个形状。
"""
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path

from auditengine import db, lib

MIGRATIONS_DIR = Path(db.__file__).resolve().parent / "migrations"
MIGRATION = MIGRATIONS_DIR / "0001_ledger.sql"
# 漂移闸要比的是**整个迁移包**拼起来的 SQL，不是只看第一支：0002 之后新表如果只按
# 单文件文本去认，"库里多了一张表"就永远查不出来（`built` 是全库的，期望值却只覆盖
# 0001 —— 那是一条必然红的错，或必然漏的错，取决于把它加进哪一边）。
ALL_SQL = "".join(p.read_text(encoding="utf-8")
                  for _n, p in db.read_scripts(MIGRATIONS_DIR))

# 表 → 期望列（结构列由 LED/TAIL/DICT_TAIL 单独声明，不混进表头抄写）
LED = ["project_code"]          # CSV 里没有的结构列：项目作用域
TAIL = ["row_no"]               # CSV 里没有的结构列：原始行序（导出按它复现字节）
DICT_TAIL = ["src_file", "row_no"]
STRUCTURAL = {"project_code", "row_no", "src_file"}

EXPECTED = {
    "project": list(lib.PROJECT_HEADER) + TAIL,
    "item": LED + list(lib.ITEM_HEADER) + TAIL,
    "issue": LED + list(lib.ISSUE_HEADER) + TAIL,
    "evidence": LED + list(lib.EVIDENCE_HEADER) + TAIL,
    "dict_item": list(lib.ITEM_DICT_HEADER) + DICT_TAIL,
    "dict_category": list(lib.CATEGORY_HEADER) + TAIL,
    "dict_aux": list(lib.AUX_HEADER) + TAIL,
    "dict_data_category": list(lib.DATA_CATEGORY_HEADER) + TAIL,
}
ALL_HEADERS = [lib.PROJECT_HEADER, lib.ITEM_HEADER, lib.ISSUE_HEADER,
               lib.EVIDENCE_HEADER, lib.ITEM_DICT_HEADER, lib.CATEGORY_HEADER,
               lib.AUX_HEADER, lib.DATA_CATEGORY_HEADER]
EXTRA_TABLES = {"workpaper", "report_doc", "issue_review", "id_seq", "project_seq",
                "audit_events", "load_state", db.VERSION_TABLE}
# 前六个是迁移 SQL 建的支撑表；`load_state` 是 0002 建的引擎内部账本（盘上永远没有对应
# CSV，所以它的列**不归本闸管** —— 本闸只管"列必须等于某份 lib 表头"的那些表；
# 它自己的列由 test_load_state_sync.py 按"record_sync 写的列 == 建表建的列"判）；
# 最后一个是迁移器自己的记账表，由 db.migrate() 建、不在任何 .sql 里。
# 把它们写进期望集而不是从查询里 LIKE 掉 —— "库里少了一张表"和"多了一张没人认领的表"
# 都必须让这条闸变红。


def columns_of(sql_text, table):
    """从 CREATE TABLE 文本里按出现顺序取列名 —— 不连库也能判漂移。

    先看文本而不是先连库：库是 SQL 喂出来的，SQL 漂了库跟着漂，两者一比永远"自洽"；
    只有拿**表头**当独立期望值去对 SQL，漂移才有机会露头。连库那侧的 PRAGMA 对账
    另有其用（证明 SQL 真被执行了），在 test_every_expected_table_exists_in_the_built_db。
    """
    m = re.search(r"CREATE TABLE %s \((.*?)\n\);" % table, sql_text, re.S)
    if not m:
        return []
    cols = []
    for line in m.group(1).split("\n"):
        line = line.strip().rstrip(",")
        if not line or line.startswith("--"):
            continue
        if line.upper().startswith(("PRIMARY KEY", "UNIQUE", "FOREIGN KEY", "CHECK")):
            continue
        head = line.split()[0]
        cols.append(head.strip('"'))
    return cols


def drift(sql_text):
    """返回 {表: (期望, 实得)} 的漂移到哪一列，不看顺序就是白看。"""
    problems = {}
    for table, want in EXPECTED.items():
        got = columns_of(sql_text, table)
        if got != want:
            problems[table] = (want, got)
    return problems


class LedgerSchemaTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "root"
        self.addCleanup(self._tmp.cleanup)
        self.sql = MIGRATION.read_text(encoding="utf-8")

    def conn(self):
        conn = db.connect(self.root)
        self.addCleanup(conn.close)
        db.migrate(conn)
        return conn

    def test_migrations_apply_in_order_up_to_the_package_head(self):
        """迁移包里的每一支都必须被应用过，且顺序就是编号顺序。

        期望值从迁移目录算，不写死 `[1]`：写死的数字在加 0002 的当口会变成"要么红要么漏"，
        而这条判据要守的是"库的版本 == 迁移包的头部"这一件事实。
        """
        want = [n for n, _p in db.read_scripts(MIGRATIONS_DIR)]
        conn = self.conn()
        self.assertEqual(db.applied_versions(conn), want)
        self.assertEqual(db.current_version(conn), max(want))

    def test_column_order_matches_headers(self):
        problems = drift(ALL_SQL)
        self.assertEqual(problems, {},
                         "schema 与表头漂开：\n" + "\n".join(
                             "  %s 期望 %s 实得 %s" % (t, w, g)
                             for t, (w, g) in problems.items()))

    def test_every_expected_table_exists_in_the_built_db(self):
        conn = self.conn()
        built = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        self.assertEqual(built, set(EXPECTED) | EXTRA_TABLES,
                         "建出来的表与预期不符：多 %s / 少 %s" %
                         (built - (set(EXPECTED) | EXTRA_TABLES),
                          (set(EXPECTED) | EXTRA_TABLES) - built))
        for table in EXPECTED:
            info = [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]
            self.assertEqual(info, EXPECTED[table], f"{table} 的库内列与表头不一致：{info}")

    def test_the_drift_gate_itself_detects_a_missing_column(self):
        """删掉一列、换掉两列顺序，比对都必须发现 —— 否则这条闸就是恒绿的摆设。

        不是假想敌：本文件生成时就真丢过 `project` 的「状态」列（生成器写了
        `col_lines(HEADER[:-1])` 配主键子句，而主键子句不声明列，列数对不上却照样建得起来）。
        变异前先证明"这一行在 SQL 里只有一处"，否则改到的可能不是 `project`，
        断言"发现的是 project 漂了"就成了巧合。
        """
        victim = '  "状态" TEXT,'
        self.assertEqual(self.sql.count(victim), 1,
                         "变异锚点在 SQL 里出现 0 次或多次 ⇒ 这条自检判不到它想判的那一列"
                         "（列被改名/被挪位时，本自检会先红，这是有意的）")

        dropped = self.sql.replace(victim, "", 1)
        self.assertNotEqual(dropped, self.sql, "变异没生效 ⇒ 这条自检什么都没判")
        problems = drift(dropped)
        self.assertIn("project", problems, "删掉一列却没被发现 ⇒ 漂移闸失明")
        self.assertEqual(problems["project"][1],
                         [c for c in columns_of(self.sql, "project") if c != "状态"],
                         "发现了漂移但列对不上 ⇒ 比对本身不可信")

        # 顺序变异：列数没变，只有顺序变了。"少列"能抓、"错位"抓不住，是最坏的一种半瞎。
        a, b = '  "审计组长" TEXT,', '  "主审" TEXT,'
        self.assertEqual(self.sql.count(a), 1, "顺序变异锚点出现 0 次或多次")
        self.assertIn(a + "\n" + b, self.sql,
                      "审计组长/主审 这两列已不相邻 ⇒ 换序变异失效，本自检判不到顺序")
        swapped = self.sql.replace(a + "\n" + b, b + "\n" + a, 1)
        self.assertNotEqual(swapped, self.sql, "交换主审/审计组长没生效")
        self.assertIn("project", drift(swapped),
                      "列数没变、只是顺序错了就查不出来 ⇒ 漂移闸只看集合不看顺序")
        self.assertEqual(len(columns_of(swapped, "project")),
                         len(columns_of(self.sql, "project")),
                      "这条变异应当是等长的：不等长就说明它测的是删列而不是错位")

    def seed_project(self, conn, code, row_no=1):
        """插一行项目。列名写全，不用 `INSERT INTO project VALUES (?...)` 的位置式写法 ——
        位置式会把"表加了一列"变成测试自己炸掉的噪声，而加列本来是该由漂移闸判的事。
        """
        conn.execute('INSERT INTO project ("项目编号", "项目名称", "阶段", row_no) '
                     'VALUES (?,?,?,?)', (code, f"案{code}", "实施", row_no))

    def expect_integrity(self, conn, sql, params, needle, meaning):
        """必须炸，而且必须炸在 `needle` 说的那条约束上。

        为什么不只用 assertRaises(IntegrityError)：NOT NULL / UNIQUE / FOREIGN KEY 三种违约
        在 sqlite3 里是**同一个异常类**。row_no 现在 NOT NULL，于是"少填一列"和"主键撞了"
        都能让 assertRaises 变绿 —— 那条断言就成了恒绿摆设。这里连报错原文一起判，
        红的必须是我说的原因。（2026-11-04 加 row_no 的当口实测到：不改这批用例，
        `test_business_ids…` 会靠 NOT NULL 假绿过去。）
        """
        try:
            conn.execute(sql, params)
        except sqlite3.IntegrityError as exc:
            self.assertIn(needle, str(exc),
                          f"炸是炸了，但不是因为{meaning}：{exc}")
            return
        self.fail(f"没有拒绝：{meaning}。语句 {sql} 参数 {params}")

    def test_business_ids_are_project_scoped_composite_key(self):
        """两个项目各自有 SX-001 必须能共存（实测三案都有 SX-001）。

        这条是 schema 改判的直接后果：早期写法用单列主键，第二个项目登记第一条
        事项就会撞键 —— 而 CSV 时代完全正常，所以只有迁库时才会暴露。
        """
        conn = self.conn()
        for n, code in enumerate(("2026-101", "2026-102"), start=1):
            self.seed_project(conn, code, row_no=n)
            conn.execute('INSERT INTO item (project_code, "事项编号", "事项名称", row_no) '
                         'VALUES (?,?,?,?)', (code, "SX-001", "事项", 1))
        conn.commit()
        self.assertEqual(conn.execute(
            'SELECT COUNT(*) FROM item WHERE "事项编号"=\'SX-001\'').fetchone()[0], 2,
            "同编号事项不能跨项目共存 ⇒ 主键不是复合的")
        self.expect_integrity(
            conn, 'INSERT INTO item (project_code, "事项编号", row_no) VALUES (?,?,?)',
            ("2026-101", "SX-001", 2), "UNIQUE constraint failed: item.project_code",
            "同一项目里重复事项编号撞的是复合主键")

    def test_traceability_fk_is_enforced_with_project_scope(self):
        """`issue.来源事项` 只能指向**同项目**的事项 —— 跨项目指过去也是断链。

        实测 `issue` 上挂着两条外键（一条指向 project，一条是指向 item 的复合键），
        而 SQLite 的报错只有一句 "FOREIGN KEY constraint failed"，不说是哪条。
        所以必须先把 2026-102 这个项目本身建起来：项目侧约束满足了，这条红才只能是
        复合外键给的。再补一个正控制（2026-102 有了自己的 SX-002 就能写进去），
        否则"跨项目被拒"和"这个项目根本不能写"两种成因分不开。
        """
        conn = self.conn()
        self.seed_project(conn, "2026-101", row_no=1)
        self.seed_project(conn, "2026-102", row_no=2)
        conn.execute('INSERT INTO item (project_code, "事项编号", row_no) VALUES (?,?,?)',
                     ("2026-101", "SX-001", 1))
        conn.commit()
        INS = ('INSERT INTO issue (project_code, "问题编号", "来源事项", row_no) '
               'VALUES (?,?,?,?)')
        self.expect_integrity(conn, INS, ("2026-101", "WT-001", "SX-999", 1),
                              "FOREIGN KEY", "本项目里没有的事项编号被外键拒绝")
        self.expect_integrity(conn, INS, ("2026-102", "WT-001", "SX-001", 1),
                              "FOREIGN KEY", "别的项目的事项不能算本项目的前驱")
        # 正控制：同一张 issue 表在 2026-102 里写自己名下的事项必须成功
        conn.execute('INSERT INTO item (project_code, "事项编号", row_no) VALUES (?,?,?)',
                     ("2026-102", "SX-002", 1))
        conn.execute(INS, ("2026-102", "WT-002", "SX-002", 1))
        conn.execute(INS, ("2026-101", "WT-003", "SX-001", 2))
        conn.commit()
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM issue').fetchone()[0], 2)

    def test_evidence_fk_is_scoped_the_same_way(self):
        """`evidence.问题编号` 也吃项目作用域，否则取证能挂到别人的问题上。"""
        conn = self.conn()
        self.seed_project(conn, "2026-101", row_no=1)
        self.seed_project(conn, "2026-102", row_no=2)
        conn.execute('INSERT INTO issue (project_code, "问题编号", row_no) VALUES (?,?,?)',
                     ("2026-101", "WT-001", 1))
        conn.commit()
        INS = ('INSERT INTO evidence (project_code, "证据编号", "问题编号", row_no) '
               'VALUES (?,?,?,?)')
        self.expect_integrity(conn, INS, ("2026-102", "ZJ-001", "WT-001", 1),
                              "FOREIGN KEY", "跨项目的证据不能挂到别人的问题上")
        conn.execute(INS, ("2026-101", "ZJ-001", "WT-001", 1))
        conn.commit()

    def test_row_no_is_mandatory_on_every_imported_table(self):
        """row_no 是 NOT NULL 且无默认值：导入路径漏填必须当场炸，而不是静默变成一列 0。

        这条是"逐字节相等"的结构前提，所以每张被导入的表都要单独走一遍 ——
        只测 project 等于替其余八张假设列定义写对了。dict_item 还多一条 src_file，
        导出按它拆分版本文件，漏填会把多份字典压成一份。
        """
        conn = self.conn()
        self.seed_project(conn, "2026-101", row_no=1)
        cases = [
            ('INSERT INTO item (project_code, "事项编号") VALUES (?,?)',
             ("2026-101", "SX-001"), "NOT NULL constraint failed: item.row_no"),
            ('INSERT INTO issue (project_code, "问题编号") VALUES (?,?)',
             ("2026-101", "WT-001"), "NOT NULL constraint failed: issue.row_no"),
            ('INSERT INTO evidence (project_code, "证据编号") VALUES (?,?)',
             ("2026-101", "ZJ-001"), "NOT NULL constraint failed: evidence.row_no"),
            ('INSERT INTO dict_item ("条目号") VALUES (?)',
             ("DS-0001",), "NOT NULL constraint failed: dict_item.src_file"),
            ('INSERT INTO dict_category ("类别号") VALUES (?)',
             ("C-01",), "NOT NULL constraint failed: dict_category.row_no"),
            ('INSERT INTO dict_aux ("词表", "取值") VALUES (?,?)',
             ("T", "v"), "NOT NULL constraint failed: dict_aux.row_no"),
            ('INSERT INTO dict_data_category ("编码") VALUES (?)',
             ("01",), "NOT NULL constraint failed: dict_data_category.row_no"),
        ]
        for sql, params, needle in cases:
            self.expect_integrity(conn, sql, params, needle, "漏填结构列被拒绝")

    def test_structural_columns_are_not_part_of_any_header(self):
        """结构列是 CSV 里不存在的那些：它们若混进导出，CSV 就会多一列 ⇒ HeaderError。

        三个名字都要在全部门表面前证明"不在表头里"，因为导出对每张表都是按表头取列。
        反过来也钉一次：期望列里**只允许**比表头多出这三个名字 —— 第四个结构列一旦
        出现而没人改 STRUCTURAL，这里就红，而不是悄悄多导一列。
        """
        for header in ALL_HEADERS:
            for col in STRUCTURAL:
                self.assertNotIn(col, header, f"{col} 是结构列，不该出现在表头 {header[:1]}… 里")
        for table, cols in EXPECTED.items():
            extra = [c for c in cols if c not in
                     [h for hh in ALL_HEADERS for h in hh]]
            self.assertTrue(set(extra) <= STRUCTURAL,
                            f"{table} 出现了未声明的结构列 {extra}；STRUCTURAL={sorted(STRUCTURAL)}")

    def test_structural_columns_are_not_null_without_defaults(self):
        """row_no / src_file 必须 NOT NULL 且**没有默认值**。

        给了默认值，忘了填 row_no 的插入路径不会报错，只会把顺序悄悄变成一堆 0 ——
        于是"导出逐字节相等"这条整个退出口依赖的性质，从结构保证降级成"这批数据碰巧对"。
        """
        for table in EXPECTED:
            for col in ("row_no", "src_file"):
                m = re.search(r'CREATE TABLE %s \((.*?)\n\);' % table, self.sql, re.S)
                line = [l.strip() for l in m.group(1).split("\n")
                        if l.strip().startswith('"%s"' % col)
                        or l.strip().startswith(col + " ")]
                if col == "src_file" and table != "dict_item":
                    continue
                self.assertEqual(len(line), 1, f"{table}.{col} 定义找不到或不止一条")
                self.assertIn("NOT NULL", line[0], f"{table}.{col} 必须 NOT NULL：{line[0]}")
                self.assertNotIn("DEFAULT", line[0],
                                 f"{table}.{col} 不许有默认值（静默兜底就是把顺序揉乱）：{line[0]}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
