"""D2 复审 Q3 + Q1 的收尾档：拒绝路径的链事件增量，与老形状三人同时。

前两趟（d2rev_race_lab.txt / d2rev_race_lab2.txt）都被**按 IP 的全局限流**
（`RateLimiterMiddleware`，60 次/60 秒，键是 client_ip，不是路径也不是结论 ID）
打到 429，S6/S7 没跑成。这一趟只有约 20 个请求，每档之间睡 2 秒，桶不会满。

档：
  R1 422 —— `reviewed=false`（端点承诺「一律拒绝」；顺带把状态码量出来，
           docstring 说 422，路由注释里没写数字，复审简报里写的是 400）
  R2 403 —— 产出者批准自己产出的行
  R3 409 —— 串行第二人（走 lines 262 的先读检查）
  R4 409 —— 并发迟到者（走 rowcount==0 那支，看 `data.reason`）
  R5 404 —— 不存在的结论
  R6 放行 —— 复核人批他人产出的行（应 200 且链上正好 +1）
  R7 老形状三人同时（补齐归因这条路互不互斥）
每一档都数 `audit_events` 里 action='finding_reviewed' 的增量。
跑法：.venv/Scripts/python.exe -X utf8 .superpowers/d2/review_lab_reject.py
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

from review_lab_race import (  # noqa: E402
    make_approvers,
    post_review,
    q1,
    reset_row,
    seed_finding,
)

SLEEP = 2.0
findings_seen: list[str] = []


def main() -> int:
    scratch = hs.make_scratch_dir("d2revR-" + time.strftime("%Y%m%d-%H%M%S"))
    pw = hs.new_admin_password()
    started = False
    bad: list[str] = []
    try:
        with hs.server_session(scratch_dir=scratch, admin_password=pw) as h:
            started = True
            base, db = h.base_url, h.db_path
            print(f"[服务] {base} 副本={db}", flush=True)
            tok0 = httpx.post(f"{base}/api/v1/auth/login", json={"username": "admin", "password": pw},
                              timeout=60).json()["data"]["access_token"]
            admin_id = str(httpx.get(f"{base}/api/v1/auth/me", headers={"Authorization": f"Bearer {tok0}"},
                                     timeout=30).json()["data"]["id"])
            pid = str(q1(db, "select id from projects limit 1") or "d2revR")
            auditor = str(q1(db, "select id from users where role='auditor' limit 1") or "no-aud")
            ids = make_approvers(db, admin_id, n_reviewer=3, n_admin=0)
            toks = []
            for i, uid in enumerate(ids):
                r = httpx.post(f"{base}/api/v1/auth/login", json={"username": f"d2rev{i}", "password": pw},
                               timeout=60)
                if r.status_code == 200:
                    toks.append(r.json()["data"]["access_token"])
                time.sleep(0.4)
            print(f"[复核人] {len(toks)} 个 reviewer token；产出者用 auditor={auditor[:8]}…", flush=True)

            fid = seed_finding(db, pid, auditor)
            fid_self = seed_finding(db, pid, admin_id)   # 产出者就是 admin 本人

            def ev() -> int:
                return int(q1(db, "select count(*) from audit_events where action='finding_reviewed'") or 0)

            def probe(label: str, target: str, tok: str, body: dict, expect_status: int,
                      expect_branch: str | None, pre_tok: str | None = None) -> None:
                reset_row(db, target, legacy=False)
                time.sleep(0.6)
                if pre_tok:
                    rp = httpx.post(f"{base}/api/v1/findings/{target}/review",
                                    headers={"Authorization": f"Bearer {pre_tok}"},
                                    json={"reviewed": True}, timeout=60)
                    print(f"    （前置批准 {rp.status_code}）", flush=True)
                    time.sleep(1.0)
                before = ev()
                r = httpx.post(f"{base}/api/v1/findings/{target}/review",
                               headers={"Authorization": f"Bearer {tok}"}, json=body, timeout=90)
                delta = ev() - before
                own = str(q1(db, "select reviewed_by from audit_findings where id=?", (target,)) or "")
                try:
                    j = r.json()
                except Exception:  # noqa: BLE001
                    j = {}
                data = j.get("data") if isinstance(j, dict) else None
                reason = str(data.get("reason")) if isinstance(data, dict) and data.get("reason") else ""
                want_delta = 1 if expect_status == 200 else 0
                ok = r.status_code == expect_status and delta == want_delta
                if expect_branch is not None:
                    ok = ok and ((reason == expect_branch) if expect_branch else (reason == ""))
                print(f"  {'OK ' if ok else '**红**'} {label}: status={r.status_code}(期望 {expect_status}) "
                      f"链增={delta}(期望 {want_delta}) 分支={reason or '(无 reason)'} 归属={own[:8]}…", flush=True)
                if not ok:
                    bad.append(f"{label}: status={r.status_code} 链增={delta} reason={reason!r}")
                    print(f"        响应体={r.text[:400]}", flush=True)
                time.sleep(SLEEP)

            print("\n===== R1 422：reviewed=false =====", flush=True)
            probe("R1 reviewed=false 被拒", fid, toks[0], {"reviewed": False}, 422, None)

            print("\n===== R2 403：产出者批准自己产出的行 =====", flush=True)
            probe("R2 admin 批自己产出的行", fid_self, tok0, {"reviewed": True}, 403, None)

            print("\n===== R3 409：串行第二人（先读检查 lines 262）=====", flush=True)
            probe("R3 第二个人串行进场", fid, toks[1], {"reviewed": True}, 409, "", pre_tok=toks[0])

            print("\n===== R5 404：不存在的结论 =====", flush=True)
            probe("R5 不存在的 finding_id", "00000000-dead-beef-0000-0000-000000000000",
                  toks[2], {"reviewed": True}, 404, None)

            print("\n===== R6 放行：复核人批他人产出的行 =====", flush=True)
            probe("R6 正常批准", fid, toks[2], {"reviewed": True}, 200, None)

            print("\n===== R4 409：并发迟到者走 rowcount==0 那一支 =====", flush=True)
            # 让第二个人**必然**在赢家提交之后才发 UPDATE：赢家先起，主线程等 1.2 秒再发迟到者
            reset_row(db, fid, legacy=False)
            time.sleep(1.0)
            before = ev()
            res: dict[str, tuple[int, str, str]] = {}
            th = threading.Thread(target=lambda: res.update(
                winner=post_review(base, toks[0], fid, 0)))
            th.start()
            time.sleep(1.2)          # 让赢家先进去（此时它已经读了行、正在写/提交）
            late = post_review(base, toks[1], fid, 0)
            th.join(timeout=90)
            w = res.get("winner", (-1, "", ""))
            delta = ev() - before
            own = str(q1(db, "select reviewed_by from audit_findings where id=?", (fid,)) or "")
            print(f"  赢家={w[0]} 迟到者={late[0]} 迟到者分支={late[1] or '(无)'} "
                  f"迟到者文案归属={late[2][:8]}… 链增={delta} 最终归属={own[:8]}…", flush=True)
            if late[1] != "lost_update_prevented":
                print("  （这一枪没打在竞态窗口里：迟到者读到的是赢家**已提交**的行，"
                      "所以走的是 lines 262 的先读检查。S1/S5 里已经量到 "
                      "lost_update_prevented 分支各 11/6 次，见前两趟原始输出。）", flush=True)
            if delta != 1:
                bad.append(f"R4 链增={delta}（期望 1）")
            if own and own != w[2] and w[0] == 200:
                bad.append(f"R4 最终归属被迟到者改写：{own} != {w[2]}")

            print("\n===== R7 老形状三人同时（补齐归因）=====", flush=True)
            for rnd in range(3):
                reset_row(db, fid, legacy=True)
                time.sleep(1.0)
                before = ev()
                barrier = threading.Barrier(3)
                out: dict[str, tuple[int, str, str]] = {}

                def w7(tag: str, tk: str) -> None:
                    barrier.wait()
                    out[tag] = post_review(base, tk, fid, 0)

                ths = [threading.Thread(target=w7, args=(t, k))
                       for t, k in zip(("x", "y", "z"), toks[:3], strict=True)]
                for t in ths:
                    t.start()
                for t in ths:
                    t.join(timeout=120)
                codes = [out.get(t, (-1, "", ""))[0] for t in ("x", "y", "z")]
                reasons = [out.get(t, (-1, "", ""))[1] for t in ("x", "y", "z")]
                final = str(q1(db, "select reviewed_by from audit_findings where id=?", (fid,)) or "")
                delta = ev() - before
                print(f"  R7#{rnd}: codes={codes} reason={reasons} 链增={delta} 最终归属={final[:8]}…", flush=True)
                if codes.count(200) != 1:
                    bad.append(f"R7#{rnd} 三人里 200 的个数={codes.count(200)}（期望恰好 1）")
                if delta != codes.count(200):
                    bad.append(f"R7#{rnd} 链增={delta} 与接受数 {codes.count(200)} 不一致")
                time.sleep(SLEEP)

            print("\n[服务日志尾部]", flush=True)
            log = scratch / "server.log"
            if log.exists():
                print("\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-8:]), flush=True)
    except Exception:
        print("实验室自己出错（不是产品结论）：", flush=True)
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
        print("  全部档位符合：被拒的不写链，被接受的写一条，老形状三人里恰好一人能补上。", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
