# -*- coding: utf-8 -*-
"""审计链（M4 遗留件）的判据：改一个字节必须断，两进程并发追加 100 条必须不断。

`verify` 的价值全在"它能看见篡改"这一件事上，所以这里一半的用例是**制造篡改**；
每条都要求点名到 seq 与原因，不许只报"链有问题"。

并发那一条（spec §5 承诺过的"双进程并发追加 100 事件后 verify_chain 无断链"）判的是
`BEGIN IMMEDIATE` + `busy_timeout` 这一层：SQLite 跨进程没有别的锁，取号如果不在事务里，
两个进程能拿到同一个 seq —— 那正是本引擎要消灭的类缺陷。
"""
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditengine import chain, db, lib  # noqa: E402
from datetime import UTC

REPO = Path(chain.__file__).resolve().parents[1]
SECRET = "test-secret-请勿用于生产"


CONC_SCRIPT = r'''
import sys, time
from pathlib import Path
sys.path.insert(0, r"%REPO%")
from auditengine import chain, db
root = Path(r"%ROOT%")
conn = db.connect(root)
db.migrate(conn)
start = int(sys.argv[1])
count = int(sys.argv[2])
t0 = time.monotonic()
for i in range(start, start + count):
    chain.append(conn, "动作%d" % i, user_id="u%d" % (i % 3), username="张三",
                 resource="issue", path="/x/%d" % i, method="PUT", status_code=200,
                 payload_json='{"i":%d}' % i, secret=%SECRET%)
print("SPAN %f %f" % (t0, time.monotonic()))
'''


class ChainBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "root"
        self.root.mkdir(parents=True)
        self.addCleanup(self._tmp.cleanup)
        os.environ.pop("AUDIT_CHAIN_SECRET", None)
        self.conn = db.connect(self.root)
        db.migrate(self.conn)
        self.addCleanup(self.conn.close)

    def add(self, n=1, **kw):
        seqs = []
        for i in range(n):
            seqs.append(chain.append(self.conn, f"a{i}", secret=SECRET, **kw))
        return seqs

    def verify(self, secret=SECRET):
        return chain.verify(self.conn, secret)


class ChainHappyPathTest(ChainBase):
    def test_one_append_verifies(self):
        seq = chain.append(self.conn, "立项", secret=SECRET)
        self.assertEqual(seq, 1)
        count, problems = self.verify()
        self.assertEqual((count, problems), (1, []), problems)

    def test_chain_links_by_seq_minus_one_not_by_last_seen(self):
        self.add(5)
        rows = self.conn.execute(
            "SELECT seq, prev_hash, hash FROM audit_events ORDER BY seq").fetchall()
        self.assertEqual([r[0] for r in rows], [1, 2, 3, 4, 5])
        self.assertEqual(rows[0][1], "", "第一行的前驱必须是空串")
        for i in range(1, len(rows)):
            prev, cur = rows[i - 1], rows[i]
            self.assertEqual(cur[1], prev[2],
                             f"seq={cur[0]} 的 prev_hash 没指回 seq-1 的 hash")
        self.assertEqual(self.verify()[1], [])

    def test_ts_shape_is_pinned_at_the_entry_point(self):
        """时间戳形状在**写侧**定死，而不是在校验时偷偷规范。

        平台侧 R2 的教训是：写入侧带时区、读回侧不带，`isoformat()` 差一个偏移量，
        整条链就"全红"。引擎这边的列是 TEXT、摘要又按落库那串文本算，所以写读天然一致；
        剩下的风险是"同一时刻被存成两种形状"。三条各自钉一种来源：
        - `datetime` 带 tz → 折成 naive UTC 的固定形状（不是拒，因为这是常见输入）；
        - 字符串带偏移 → **拒**（不猜对方想表达哪个时刻，也不替它改数据）；
        - 存进去的形状永远不含 `+00:00` / 毫秒。
        """
        from datetime import datetime, timezone, timedelta
        aware = datetime(2026, 11, 4, 1, 2, 3, tzinfo=timezone(timedelta(hours=8)))
        seq = chain.append(self.conn, "立项", secret=SECRET, ts=aware)
        stored = self.conn.execute("SELECT ts FROM audit_events WHERE seq=?",
                                   (seq,)).fetchone()[0]
        self.assertEqual(stored, "2026-11-03T17:02:03",
                         f"tz-aware 没被折成 naive UTC：{stored}")
        self.assertEqual(self.verify()[1], [])
        # 秒恰好为 0 的时刻也必须带 `:SS`，否则同一时刻有两种形状
        zero = datetime(2026, 11, 4, 9, 0, tzinfo=UTC)
        seq2 = chain.append(self.conn, "进点", secret=SECRET, ts=zero)
        self.assertEqual(self.conn.execute(
            "SELECT ts FROM audit_events WHERE seq=?", (seq2,)).fetchone()[0],
            "2026-11-04T09:00:00")
        with self.assertRaises(chain.ChainError):
            chain.append(self.conn, "坏形状", secret=SECRET,
                         ts="2026-11-04T09:42:52+00:00")

    def test_rows_count_is_reported(self):
        self.add(3)
        count, problems = self.verify()
        self.assertEqual((count, problems), (3, []))


class TamperDetectionTest(ChainBase):
    def _five(self):
        self.add(5)
        return self.conn

    def test_changing_action_breaks_exactly_that_seq(self):
        conn = self._five()
        conn.execute("UPDATE audit_events SET action=? WHERE seq=?", ("改写", 3))
        conn.commit()
        count, problems = self.verify()
        self.assertEqual(count, 5)
        self.assertEqual([s for s, _ in problems], [3],
                         f"改的是第 3 行，报出来的却是 {problems}")
        self.assertEqual(problems[0][1], chain.REASON_HASH_MISMATCH)

    def test_deleting_a_middle_row_reports_gap_and_prev_mismatch(self):
        conn = self._five()
        conn.execute("DELETE FROM audit_events WHERE seq=3")
        conn.commit()
        count, problems = self.verify()
        reasons = {r for _s, r in problems}
        self.assertIn(chain.REASON_SEQ_GAP, reasons,
                      f"删了中间一行却只报 {problems} —— 断号必须报得出来")
        self.assertIn(chain.REASON_PREV_MISMATCH, reasons,
                      "删行之后后继的前驱接不上，也必须报出来")

    def test_truncating_the_head_is_not_mistaken_for_a_clean_chain(self):
        conn = self._five()
        conn.execute("DELETE FROM audit_events WHERE seq=1")
        conn.commit()
        count, problems = self.verify()
        self.assertTrue(problems, f"截头之后判成完好（count={count}）")
        self.assertEqual(count, 4)

    def test_swapping_two_columns_is_detected(self):
        """摘要体是 JSON 紧凑数组，不是 `|` 拼接。

        平台侧实测过：`username="a|b", resource="c"` 与 `username="a", resource="b|c"`
        用竖线拼出**同一个串** —— 那就是"不改摘要地把内容搬来搬去"。这里直接钉住
        两对值算出的摘要不同。
        """
        h1 = chain.row_hash([1, "t", "a", "u", "a|b", "c", "p", "M", 200, "{}", "prev"],
                            SECRET)
        h2 = chain.row_hash([1, "t", "a", "u", "a", "b|c", "p", "M", 200, "{}", "prev"],
                            SECRET)
        self.assertNotEqual(h1, h2, "搬动内容却算出同一摘要 ⇒ 还在用分隔符拼接")

    def test_null_and_empty_string_are_not_the_same_hash(self):
        """平台侧 `_s(None) == _s("")` 是缺陷：把一列改成 NULL 与改成空串该有不同摘要。"""
        base = [1, "t", "a", "u", "n", "r", "p", "M", 200, "{}", "prev"]
        with_none = list(base)
        with_none[5] = None
        with_empty = list(base)
        with_empty[5] = ""
        self.assertNotEqual(chain.row_hash(with_none, SECRET),
                            chain.row_hash(with_empty, SECRET),
                            "NULL 与空串同形 ⇒ 有人可以把列清空而摘要不变")

    def test_field_count_is_a_contract_not_a_flexibility(self):
        short = [1, "t", "a", "u", "n", "r", "p", "M", 200, "{}"]
        with self.assertRaises(chain.ChainError):
            chain.row_hash(short, SECRET)

    def test_dirty_data_gives_a_verdict_not_a_traceback(self):
        """校验器对任意脏数据都必须给结论：它崩了就等于"链无法被审计"。"""
        conn = self._five()
        conn.execute("PRAGMA foreign_keys=OFF")
        conn.execute("UPDATE audit_events SET status_code='不是数字' WHERE seq=2")
        conn.commit()
        count, problems = self.verify()
        self.assertEqual(count, 5)
        self.assertTrue(any(s == 2 for s, _ in problems),
                        f"脏 status_code 却没报第 2 行：{problems}")


class KeyChangeTest(ChainBase):
    def test_wrong_secret_reports_key_change_not_five_mismatches(self):
        self.add(5)
        count, problems = self.verify(secret="另一把密钥")
        self.assertEqual(count, 5)
        self.assertEqual([r for _s, r in problems], [chain.REASON_SUSPECTED_KEY_CHANGE],
                         f"每行摘要都不符而链接完好，这更像换密钥，不该报成 5 条内容篡改：{problems}")

    def test_empty_secret_is_refused(self):
        for bad in ("", "   "):
            with self.assertRaises(chain.ChainError):
                chain.append(self.conn, "x", secret=bad)
        os.environ["AUDIT_CHAIN_SECRET"] = ""
        with self.assertRaises(chain.ChainError):
            chain.resolve_secret()
        self.addCleanup(os.environ.pop, "AUDIT_CHAIN_SECRET")


class ConcurrencyTest(ChainBase):
    def test_two_processes_append_100_events_without_breaking_the_chain(self):
        """spec §5 承诺的那条：双进程并发追加 100 事件后 `verify_chain` 无断链。

        判的是 `BEGIN IMMEDIATE` + `busy_timeout=5000` 这一层 —— SQLite 跨进程没有别的锁。
        取号若不在事务里，两个进程能拿到同一个 seq，链会断在中间而不是结尾。
        """
        script = (CONC_SCRIPT.replace("%REPO%", str(REPO))
                  .replace("%ROOT%", str(self.root)).replace("%SECRET%", repr(SECRET)))
        holder = tempfile.NamedTemporaryFile("w", suffix=".py", delete=False,
                                             encoding="utf-8")
        holder.write(script)
        holder.close()
        self.addCleanup(lambda: os.unlink(holder.name))
        procs = [subprocess.Popen([sys.executable, "-B", "-X", "utf8", holder.name,
                                   str(start), "50"],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, encoding="utf-8")
                 for start in (1, 51)]
        outs = [(p.wait(), p.stdout.read(), p.stderr.read()) for p in procs]
        spans = []
        for rc, out, err in outs:
            self.assertEqual(rc, 0, f"追加进程退出码 {rc}\n{out}\n{err}")
            line = [l for l in out.splitlines() if l.startswith("SPAN ")]
            self.assertEqual(len(line), 1, out)
            _tag, a, b = line[0].split()
            spans.append((float(a), float(b)))
        # 先证明"并发这件事真的发生了"：两段时间窗必须重叠。
        # 不重叠的话，这条用例判的就只是"顺序追加没问题"，而那是另一件事、也早就被别条守住。
        overlap = min(spans[0][1], spans[1][1]) - max(spans[0][0], spans[1][0])
        self.assertGreater(overlap, 0,
                           f"两进程没有真的并发（窗口不重叠，重叠量 {overlap:.3f}s）："
                           f"{spans} —— 本用例此时判不到并发取号")
        count, problems = self.verify()
        self.assertEqual(count, 100, f"两进程各 50 条，库里却是 {count} 条")
        self.assertEqual(problems, [], f"并发追加把链弄断了：{problems}")
        seqs = [r[0] for r in self.conn.execute(
            "SELECT seq FROM audit_events ORDER BY seq")]
        self.assertEqual(seqs, list(range(1, 101)), "seq 出现重号或空洞")


class CliTest(ChainBase):
    def tearDown(self):
        os.environ.pop("AUDIT_CHAIN_SECRET", None)

    def test_cli_verify_returns_zero_then_one_after_tampering(self):
        os.environ["AUDIT_CHAIN_SECRET"] = SECRET
        chain.append(self.conn, "立项", secret=SECRET)
        self.conn.close()
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc_ok = chain.main(["--root", str(self.root), "verify"])
        self.assertEqual(rc_ok, 0, buf.getvalue())
        self.assertIn("breaks=0", buf.getvalue())
        other = db.connect(self.root)
        other.execute("UPDATE audit_events SET action=? WHERE seq=?", ("篡改", 1))
        other.commit()
        other.close()
        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            rc_bad = chain.main(["--root", str(self.root), "verify"])
        self.assertEqual(rc_bad, 1, "链断必须回 1，否则 CI 看不见")
        self.assertIn(chain.REASON_HASH_MISMATCH, buf2.getvalue())

    def test_missing_root_is_3_and_unusable_db_is_2(self):
        import io
        from contextlib import redirect_stderr
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(chain.main(["--root", str(self.root / "nope"), "verify"]), 3)
        err2 = io.StringIO()
        os.environ["AUDIT_CHAIN_SECRET"] = ""
        with redirect_stderr(err2):
            self.assertEqual(chain.main(["--root", str(self.root), "verify"]), 2,
                             "空密钥属于『装置不可用』，必须与链断(1)分开")


if __name__ == "__main__":
    unittest.main(verbosity=2)
