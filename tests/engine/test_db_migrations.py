# -*- coding: utf-8 -*-
"""`auditengine.db` 小迁移器的行为契约（M4 第一单元）。

每条断言都对应一个"不这样做会怎样"的具体故障，而不是给函数配覆盖率：
回滚、重号、断号、静默空目录、库比包新、外键根本没开。
按本仓的先例（`STAGE_NO_GATE`、N85 那类"结构上不可能变红"的闸），
没有反例证据的判据等于没有判据。
"""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from auditengine import db


class Runner(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "root"
        self.mig = Path(self._tmp.name) / "migrations"
        self.mig.mkdir(parents=True)
        self.addCleanup(self._tmp.cleanup)

    def _script(self, name, sql):
        (self.mig / name).write_text(sql, encoding="utf-8")

    def conn(self):
        return db.connect(self.root)

    # ---------- 正常路径 ----------

    def test_applies_in_order_and_records_versions(self):
        self._script("0001_a.sql", "CREATE TABLE a(x INTEGER);")
        self._script("0002_b.sql", "CREATE TABLE b(y TEXT);")
        conn = self.conn()
        self.addCleanup(conn.close)
        self.assertEqual(db.migrate(conn, self.mig), [1, 2])
        self.assertEqual(db.applied_versions(conn), [1, 2])
        self.assertEqual(db.current_version(conn), 2)
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertIn("a", tables)
        self.assertIn("b", tables)

    def test_second_run_is_a_no_op_not_a_reapply(self):
        self._script("0001_a.sql", "CREATE TABLE a(x INTEGER);")
        conn = self.conn()
        self.addCleanup(conn.close)
        db.migrate(conn, self.mig)
        self.assertEqual(db.migrate(conn, self.mig), [],
                         "重复执行不该再应用任何脚本（再执行会撞 table already exists）")

    def test_new_script_after_applied_ones_is_picked_up(self):
        self._script("0001_a.sql", "CREATE TABLE a(x);")
        conn = self.conn()
        self.addCleanup(conn.close)
        db.migrate(conn, self.mig)
        self._script("0002_b.sql", "CREATE TABLE b(y);")
        self.assertEqual(db.migrate(conn, self.mig), [2])

    # ---------- 回滚：半套 schema 比没有 schema 更坏 ----------

    def test_failed_script_rolls_back_completely(self):
        """一个脚本内多语句：前半成功、后半语法错 ⇒ 表一张都不许留下。

        没有这道回滚，表存在但缺列，读写它的代码各以自己的方式崩，
        而 `PRAGMA table_info` 看起来"表都在"——最难查的一类故障。
        """
        self._script("0001_partial.sql",
                     "CREATE TABLE half(a);\nCREATE INDEX half_idx ON half(a);\n"
                     "THIS IS NOT SQL;\n")
        conn = self.conn()
        self.addCleanup(conn.close)
        with self.assertRaises(db.MigrationError):
            db.migrate(conn, self.mig)
        left = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertNotIn("half", left, f"失败脚本留下了半张表：{left}")
        self.assertEqual(db.current_version(conn), 0,
                         "失败的迁移被记成已应用 ⇒ 下次不会再跑，永久缺表")

    def test_error_message_names_the_script(self):
        self._script("0001_bad.sql", "NOT SQL;")
        conn = self.conn()
        self.addCleanup(conn.close)
        with self.assertRaises(db.MigrationError) as ctx:
            db.migrate(conn, self.mig)
        self.assertIn("0001_bad.sql", str(ctx.exception),
                      "报错不点名脚本，排查就只能重跑一遍猜")

    # ---------- 迁移包自身的合法性：不许静默跳过 ----------

    def test_duplicate_number_rejected(self):
        self._script("0001_a.sql", "CREATE TABLE a(x);")
        self._script("0001_b.sql", "CREATE TABLE b(x);")
        conn = self.conn()
        self.addCleanup(conn.close)
        with self.assertRaises(db.MigrationError) as ctx:
            db.migrate(conn, self.mig)
        self.assertIn("重复", str(ctx.exception))

    def test_gap_rejected(self):
        self._script("0001_a.sql", "CREATE TABLE a(x);")
        self._script("0003_c.sql", "CREATE TABLE c(x);")
        conn = self.conn()
        self.addCleanup(conn.close)
        with self.assertRaises(db.MigrationError) as ctx:
            db.migrate(conn, self.mig)
        self.assertIn("断号", str(ctx.exception))

    def test_bad_filename_rejected_not_ignored(self):
        self._script("readme.sql", "CREATE TABLE a(x);")
        conn = self.conn()
        self.addCleanup(conn.close)
        with self.assertRaises(db.MigrationError) as ctx:
            db.migrate(conn, self.mig)
        self.assertIn("不合规定", str(ctx.exception),
                      "认不出的文件名被忽略 ⇒ 那个迁移永远不会跑而没人知道")

    def test_empty_dir_rejected(self):
        conn = self.conn()
        self.addCleanup(conn.close)
        with self.assertRaises(db.MigrationError):
            db.migrate(conn, self.mig)

    def test_missing_dir_rejected(self):
        conn = self.conn()
        self.addCleanup(conn.close)
        with self.assertRaises(db.MigrationError):
            db.migrate(conn, self.root / "nope")

    def test_db_ahead_of_scripts_rejected(self):
        """库里有版本 2 的记录、目录里只剩 1 个脚本 ⇒ 包被删过，不许当没事。"""
        self._script("0001_a.sql", "CREATE TABLE a(x);")
        self._script("0002_b.sql", "CREATE TABLE b(x);")
        conn = self.conn()
        self.addCleanup(conn.close)
        db.migrate(conn, self.mig)
        (self.mig / "0002_b.sql").unlink()
        fresh = self.conn()
        self.addCleanup(fresh.close)
        with self.assertRaises(db.MigrationError) as ctx:
            db.migrate(fresh, self.mig)
        self.assertIn("没有对应脚本", str(ctx.exception))

    # ---------- 连接语义：pragma 要真的做事，不能只是写着 ----------

    def test_foreign_keys_are_actually_enforced(self):
        """SQLite 默认**不开**外键且连接级不继承 ⇒ 建表写了 REFERENCES 不等于检查。

        正反两跑：同一条违反外键的插入，开了约束必须失败、不开必须成功。
        只测"开了会失败"不够——那可能只是数据本身写错了。
        """
        self._script("0001_fk.sql",
                     "CREATE TABLE p(id TEXT PRIMARY KEY);\n"
                     "CREATE TABLE c(id TEXT, p_id TEXT REFERENCES p(id) ON DELETE RESTRICT);")
        conn = self.conn()
        self.addCleanup(conn.close)
        db.migrate(conn, self.mig)
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO c VALUES('c1','nope')")
        # sqlite3 的隐式事务在报错后仍持有写锁；不 rollback 就会把下一个连接锁死
        # （第一次跑这里就是 `database is locked`，看着像产品 bug，其实是测试没收尾）
        conn.rollback()
        loose = sqlite3.connect(str(db.db_path(self.root)))
        self.addCleanup(loose.close)
        try:
            loose.execute("INSERT INTO c VALUES('c2','nope')")
        except sqlite3.IntegrityError:
            self.fail("裸连接居然也检查了外键 ⇒ 上一条断言判的不是本模块的行为")
        loose.rollback()

    def test_script_with_own_transaction_rejected(self):
        """脚本自带 BEGIN/COMMIT ⇒ 「整段原子性」就不成立了，必须拒收而不是照跑。"""
        self._script("0001_txn.sql", "BEGIN; CREATE TABLE t(x); COMMIT;")
        conn = self.conn()
        self.addCleanup(conn.close)
        with self.assertRaises(db.MigrationError) as ctx:
            db.migrate(conn, self.mig)
        self.assertIn("事务语句", str(ctx.exception))

    def test_unterminated_trailing_statement_rejected(self):
        """末尾有未闭合语句（未终结字符串等）⇒ 静默丢掉最后一条 = 库比脚本少一张表，
        而版本号照样写成已应用，这类缺陷永远不会自己冒出来。"""
        self._script("0001_tail.sql", "CREATE TABLE a(x);\nCREATE TABLE b(y TEXT DEFAULT 'oops")
        conn = self.conn()
        self.addCleanup(conn.close)
        with self.assertRaises(db.MigrationError) as ctx:
            db.migrate(conn, self.mig)
        self.assertIn("未闭合", str(ctx.exception))

    def test_wal_and_busy_timeout_are_set(self):
        conn = self.conn()
        self.addCleanup(conn.close)
        self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")
        self.assertGreater(int(conn.execute("PRAGMA busy_timeout").fetchone()[0]), 0)

    def test_table_columns_reports_actual_shape(self):
        self._script("0001_cols.sql", "CREATE TABLE t(a TEXT, b INTEGER);")
        conn = self.conn()
        self.addCleanup(conn.close)
        db.migrate(conn, self.mig)
        self.assertEqual(db.table_columns(conn, "t"), ["a", "b"])
        self.assertEqual(db.table_columns(conn, "no_such_table"), [],
                         "表不存在时返回空列表：漂移闸要能区分'少列'与'少表'")


if __name__ == "__main__":
    unittest.main(verbosity=2)
