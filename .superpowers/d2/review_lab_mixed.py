"""D2 复审 Q1 的最后一档：**同一主体重复 + 不同主体**混在一起同时进场。

一轮里同时发三个请求：A、A（同一 token 两次）、B（另一个 token）。
要成立的判据（比"恰好一个 200"更准，因为同一人重复提交按设计可接受）：

  * 最终归属是谁，谁就可以拿到 200；**不是**最终归属的那些请求必须全被拒；
  * 链上 `finding_reviewed` 的增量 == 200 的个数；
  * 绝不允许「A 拿到 200 且 B 也拿到 200」这种一行两位批准的形状。

跑法：.venv/Scripts/python.exe -X utf8 .superpowers/d2/review_lab_mixed.py
"""
from __future__ import annotations

import contextlib
import sqlite3
import sys
import threading
import time
import traceback
from pathlib import Path

REPO = Path(r"D:/工作/audit")
for _p in (str(REPO), str(REPO / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import httpx  # noqa: E402
import hush_server as hs  # noqa: E402

from review_lab_race import make_approvers, post_review, q1, reset_row, seed_finding  # noqa: E402


def con(db: Path) -> sqlite3.Connection:
    c = sqlite3.connect(str(db), timeout=60)
    c.execute("PRAGMA busy_timeout=60000")
    return c


def main() -> int:
    scratch = hs.make_scratch_dir("d2revM-" + time.strftime("%Y%m%d-%H%M%S"))
    pw = hs.new_admin_password()
    started = False
    bad: list[str] = []
    tally: dict[str, int] = {"A赢（两个 200 + 一个 409）": 0, "B赢（一个 200 + 两个 409）": 0,
                             "其它": 0}
    try:
        with hs.server_session(scratch_dir=scratch, admin_password=pw) as h:
            started = True
            base, db = h.base_url, h.db_path
            print(f"[服务] {base} 副本={db}", flush=True)
            tok0 = httpx.post(f"{base}/api/v1/auth/login", json={"username": "admin", "password": pw},
                              timeout=60).json()["data"]["access_token"]
            admin_id = str(httpx.get(f"{base}/api/v1/auth/me",
                                     headers={"Authorization": f"Bearer {tok0}"}, timeout=30)
                           .json()["data"]["id"])
            pid = str(q1(db, "select id from projects limit 1") or "d2revM")
            auditor = str(q1(db, "select id from users where role='auditor' limit 1") or "no-aud")
            ids = make_approvers(db, admin_id, n_reviewer=2, n_admin=0)
            toks = []
            for i, uid in enumerate(ids):
                r = httpx.post(f"{base}/api/v1/auth/login", json={"username": f"d2rev{i}", "password": pw},
                               timeout=60)
                toks.append(r.json()["data"]["access_token"])
                time.sleep(0.4)
            tokA, tokB = toks[0], toks[1]
            uidA = str(q1(db, "select id from users where username='d2rev0'"))
            uidB = str(q1(db, "select id from users where username='d2rev1'"))
            fid = seed_finding(db, pid, auditor)

            ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 12
            for rnd in range(ROUNDS):
                reset_row(db, fid, legacy=False)
                time.sleep(1.0)
                c = con(db)
                try:
                    before = c.execute("select count(*) from audit_events"
                                       " where action='finding_reviewed'").fetchone()[0]
                finally:
                    c.close()
                barrier = threading.Barrier(3)
                out: dict[str, tuple[int, str, str]] = {}

                def w(tag: str, tk: str) -> None:
                    barrier.wait()
                    out[tag] = post_review(base, tk, fid, 0)

                ths = [threading.Thread(target=w, args=(t, k))
                       for t, k in (("A1", tokA), ("A2", tokA), ("B", tokB))]
                for t in ths:
                    t.start()
                for t in ths:
                    t.join(timeout=120)
                codes = {t: out.get(t, (-1, "", ""))[0] for t in ("A1", "A2", "B")}
                reasons = {t: out.get(t, (-1, "", ""))[1] for t in ("A1", "A2", "B")}
                c = con(db)
                try:
                    after = c.execute("select count(*) from audit_events"
                                      " where action='finding_reviewed'").fetchone()[0]
                    own = str(c.execute("select reviewed_by from audit_findings where id=?",
                                        (fid,)).fetchone()[0] or "")
                    users = [str(r[0]) for r in c.execute(
                        "select distinct user_id from audit_events where action='finding_reviewed'"
                        " order by user_id")]
                finally:
                    c.close()
                delta = after - before
                n200 = list(codes.values()).count(200)
                shape = "A赢" if own == uidA else ("B赢" if own == uidB else "无人")
                expected = (codes == {"A1": 200, "A2": 200, "B": 409}) if own == uidA else \
                           (codes == {"A1": 409, "A2": 409, "B": 200}) if own == uidB else False
                if expected and shape == "A赢":
                    tally["A赢（两个 200 + 一个 409）"] += 1
                elif expected and shape == "B赢":
                    tally["B赢（一个 200 + 两个 409）"] += 1
                else:
                    tally["其它"] += 1
                print(f"  #{rnd} 最终归属={own[:8]}… codes={codes} 链增={delta} 200数={n200} "
                      f"事件主体数={len([u for u in users if u])} reasonB={reasons['B'] or '(无)'}", flush=True)
                if n200 != delta:
                    bad.append(f"#{rnd} 200 的个数={n200} 但链增={delta}")
                if own and not expected:
                    bad.append(f"#{rnd} 归属={own[:8]} 而状态码形状={codes} —— 不是"
                               "「归属者全 200、其他人全被拒」")
                if codes["B"] == 200 and (codes["A1"] == 200 or codes["A2"] == 200):
                    bad.append(f"#{rnd} A 与 B **同时**拿到 200 —— 一行两位批准回来了")
                if -1 in codes.values():
                    bad.append(f"#{rnd} 有请求没返回（{codes}）")
                time.sleep(1.5)

            print(f"\n[形态统计] {tally}", flush=True)
            log = scratch / "server.log"
            if log.exists():
                Path(r"C:/Users/admin/_d2rev/mixed_serverlog.txt").write_text(
                    log.read_text(encoding="utf-8", errors="replace"), encoding="utf-8")
                print("[日志整份已抄到 C:/Users/admin/_d2rev/mixed_serverlog.txt]", flush=True)
            if log.exists():
                tail = log.read_text(encoding="utf-8", errors="replace").splitlines()
                print("\n[日志里的 5xx / locked]", flush=True)
                hits = [l for l in tail if "status=500" in l or "locked" in l or "Traceback" in l]
                print("\n".join(hits[-6:]) if hits else "  （无）", flush=True)
    except Exception:
        print("实验室自己出错：", flush=True)
        traceback.print_exc()
        return 1
    finally:
        if started:
            with contextlib.suppress(Exception):
                hs.remove_scratch_dir(scratch, timeout_s=120)

    print("\n===== 判定 =====", flush=True)
    for b in bad:
        print("  !! " + b, flush=True)
    if not bad:
        print("  混档 12 轮：归属者拿 200、其他人一律被拒，链增量与接受数一致，"
              "没有出现「A 与 B 同时 200」。", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
