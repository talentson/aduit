"""D2 复审 Q1/Q3 的第二趟：把第一趟被**限流**打断的档位跑完。

第一趟（`.superpowers/evidence/d2rev_race_lab.txt`）在 S1/S2 拿到干净读数之后，
`RateLimiterMiddleware` 以「同一个 IP 60 次/60 秒」把后面所有请求打成了 429
（日志原文：`限流触发: ip=127.0.0.1 path=/api/v1/findings/…/review method=POST count=60/60 window=60s`）。
限流按 IP 计、不按结论计，所以这里加一个**令牌桶**把自己压到 40 次/50 秒以内。

档位：
  S3 四人错开起跑（0/60/180/360ms）
  S4 同一主体两个请求并发（幂等支：按设计两个都 200、链上两条）
  S5 老形状 `reviewed=1 / reviewed_by IS NULL`，两个不同主体同时来「补齐归因」
  S6 老形状三人同时
  S7 各条拒绝路径的链事件增量（422 / 403 / 409 先读检查 / 404 / 放行）
跑法：.venv/Scripts/python.exe -X utf8 .superpowers/d2/review_lab_race2.py
"""
from __future__ import annotations

import contextlib
import sqlite3
import sys
import threading
import time
import traceback
from collections import deque
from pathlib import Path

REPO = Path(r"D:/工作/audit")
HERE = Path(__file__).resolve().parent
for _p in (str(REPO), str(REPO / "scripts"), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import httpx  # noqa: E402
import hush_server as hs  # noqa: E402

from review_lab_race import (  # noqa: E402  复用同一套造数据/发请求的把手
    OK_STATES,
    con,
    make_approvers,
    post_review,
    q1,
    reset_row,
    run_round,
    seed_finding,
)

_PACE_LOCK = threading.Lock()
_STAMPS: deque[float] = deque()
CAP, WINDOW = 40, 50.0


def paced(fn):
    """把请求压进限流窗口：40 次 / 50 秒。"""
    while True:
        with _PACE_LOCK:
            now = time.time()
            while _STAMPS and now - _STAMPS[0] > WINDOW:
                _STAMPS.popleft()
            if len(_STAMPS) < CAP:
                _STAMPS.append(now)
                break
        time.sleep(0.4)
    return fn()


def main() -> int:
    scratch = hs.make_scratch_dir("d2rev2-" + time.strftime("%Y%m%d-%H%M%S"))
    pw = hs.new_admin_password()
    started = False
    surprises: list[str] = []
    branch = {"precheck": 0, "cas": 0}
    try:
        with hs.server_session(scratch_dir=scratch, admin_password=pw) as h:
            started = True
            base, db = h.base_url, h.db_path
            print(f"[服务] {base} 副本={db}", flush=True)
            tok0 = httpx.post(f"{base}/api/v1/auth/login", json={"username": "admin", "password": pw},
                              timeout=60).json()["data"]["access_token"]
            admin_id = str(httpx.get(f"{base}/api/v1/auth/me", headers={"Authorization": f"Bearer {tok0}"},
                                     timeout=30).json()["data"]["id"])
            pid = str(q1(db, "select id from projects limit 1") or "d2rev2-project")
            auditor_id = str(q1(db, "select id from users where role='auditor' limit 1") or "no-auditor")

            # 4 个 reviewer + 2 个 admin；本轮限流很凶，只取 4 个 token 够用
            ids = make_approvers(db, admin_id, n_reviewer=3, n_admin=1)
            toks, tags = [], []
            for i, uid in enumerate(ids):
                r = httpx.post(f"{base}/api/v1/auth/login", json={"username": f"d2rev{i}", "password": pw},
                               timeout=60)
                if r.status_code == 200:
                    toks.append(r.json()["data"]["access_token"])
                    tags.append(f"r{i}{'(admin)' if i == 3 else ''}")
            print(f"[复核人] {len(toks)} 个 token：{tags}（最后一个是 role=admin，走的是矩阵里另一条来源）",
                  flush=True)

            fid = seed_finding(db, str(pid), auditor_id)
            fid_self = seed_finding(db, str(pid), admin_id)

            def round_paced(n_toks: int, stagger: list[int] | None, label: str, target: str | None = None):
                t = target or fid
                res = run_round(base, db, t, toks[:n_toks], tags[:n_toks], stagger, pacer=paced)
                print(f"  {label}: codes={res['codes']} reason={res['reasons']} 链增={res['events_delta']} "
                      f"409文案归属={[x[:8] for x in res['owned_by_409']]} 最终归属={res['final'][:8]}…"
                      f"（{res['secs']}s）", flush=True)
                accepted = res["codes"].count(200)
                if accepted not in (0, 1, 2):
                    surprises.append(f"{label} 200 的个数={accepted}")
                if accepted > 0 and res["events_delta"] != accepted:
                    surprises.append(f"{label} 接受 {accepted} 次但链增={res['events_delta']}（一接受一留痕破了）")
                if accepted == 2 and n_toks > 1 and len(set(toks[:n_toks])) > 1:
                    surprises.append(f"{label} **两个不同主体都拿到 200**")
                for c in res["codes"]:
                    if c not in OK_STATES:
                        surprises.append(f"{label} 非预期状态码 {c}")
                    if c == 409:
                        pass
                for code, rs, rb in zip(res["codes"], res["reasons"], res["owned_by_409"], strict=True):
                    if code == 409 and rs == "lost_update_prevented":
                        branch["cas"] += 1
                    elif code == 409 and rs == "" and rb:
                        branch["precheck"] += 1
                return res

            print("\n===== S3 四人错开起跑 0/60/180/360ms（6 轮）=====", flush=True)
            for rnd in range(6):
                round_paced(4, [0, 60, 180, 360], f"S3#{rnd}")

            print("\n===== S4 同一主体两个请求并发（6 轮；按设计两个都 200、链上两条）=====", flush=True)
            for rnd in range(6):
                res = run_round(base, db, fid, [toks[0], toks[0]], ["a", "b"], None, pacer=paced)
                print(f"  S4#{rnd}: codes={res['codes']} 链增={res['events_delta']} "
                      f"最终归属={res['final'][:8]}… 归属去重数={res['distinct_event_users']}", flush=True)
                if res["codes"].count(200) == 2 and res["events_delta"] != 2:
                    surprises.append(f"S4#{rnd} 同一人两次被接受但链增={res['events_delta']}")
                if res["codes"].count(200) == 1:
                    surprises.append(f"S4#{rnd} 同一人并发被吞了一次（只 1 个 200）")

            print("\n===== S5 老形状（reviewed=1 且归因为空）两个不同主体同时补齐（10 轮）=====", flush=True)
            for rnd in range(10):
                reset_row(db, fid, legacy=True)
                before = q1(db, "select count(*) from audit_events where action='finding_reviewed'")
                barrier = threading.Barrier(2)
                out: dict[str, tuple[int, str, str]] = {}

                def w(tag: str, tok: str) -> None:
                    barrier.wait()
                    out[tag] = paced(lambda: post_review(base, tok, fid, 0))

                ths = [threading.Thread(target=w, args=(t, k)) for t, k in zip(("x", "y"), toks[:2], strict=True)]
                for th in ths:
                    th.start()
                for th in ths:
                    th.join(timeout=180)
                after = q1(db, "select count(*) from audit_events where action='finding_reviewed'")
                final = str(q1(db, "select reviewed_by from audit_findings where id=?", (fid,)) or "")
                codes = [out.get(t, (-1, "", ""))[0] for t in ("x", "y")]
                reasons = [out.get(t, (-1, "", ""))[1] for t in ("x", "y")]
                d = int(after or 0) - int(before or 0)
                print(f"  S5#{rnd}: codes={codes} reason={reasons} 链增={d} 最终归属={final[:8]}…", flush=True)
                if codes.count(200) == 2:
                    surprises.append(f"S5#{rnd} 老形状两个不同主体**都拿到 200**、各算各的赢 —— 补齐归因这条路不互斥")
                if codes.count(200) == 1 and d != 1:
                    surprises.append(f"S5#{rnd} 老形状只接受 1 次但链增={d}")
                if codes.count(200) == 0:
                    surprises.append(f"S5#{rnd} 老形状两个都被拒（{codes}）—— 这些行出不了文书")
                for c in codes:
                    if c not in OK_STATES:
                        surprises.append(f"S5#{rnd} 非预期状态码 {c}")

            print("\n===== S6 老形状三人同时（4 轮）=====", flush=True)
            for rnd in range(4):
                reset_row(db, fid, legacy=True)
                barrier = threading.Barrier(3)
                out6: dict[str, tuple[int, str, str]] = {}

                def w6(tag: str, tok: str) -> None:
                    barrier.wait()
                    out6[tag] = paced(lambda: post_review(base, tok, fid, 0))

                ths = [threading.Thread(target=w6, args=(t, k)) for t, k in zip(("x", "y", "z"), toks[:3], strict=True)]
                for th in ths:
                    th.start()
                for th in ths:
                    th.join(timeout=180)
                codes = [out6.get(t, (-1, "", ""))[0] for t in ("x", "y", "z")]
                final = str(q1(db, "select reviewed_by from audit_findings where id=?", (fid,)) or "")
                print(f"  S6#{rnd}: codes={codes} 最终归属={final[:8]}…", flush=True)
                if codes.count(200) != 1:
                    surprises.append(f"S6#{rnd} 老形状三人里 200 的个数={codes.count(200)}（期望恰好 1）")

            print("\n===== S7 各条拒绝路径：链事件增量（Q3）=====", flush=True)

            def probe(title: str, target: str, tok: str, body: dict, expect: int,
                      pre: str | None = None) -> None:
                reset_row(db, target, legacy=False)
                if pre:
                    rp = httpx.post(f"{base}/api/v1/findings/{target}/review",
                                    headers={"Authorization": f"Bearer {pre}"}, json={"reviewed": True},
                                    timeout=60)
                    if rp.status_code != 200:
                        print(f"  {title}: 前置批准 {rp.status_code} ⇒ 这一档作废", flush=True)
                        return
                    time.sleep(1.2)
                b = q1(db, "select count(*) from audit_events where action='finding_reviewed'")
                r = httpx.post(f"{base}/api/v1/findings/{target}/review",
                               headers={"Authorization": f"Bearer {tok}"}, json=body, timeout=60)
                a = q1(db, "select count(*) from audit_events where action='finding_reviewed'")
                own = str(q1(db, "select reviewed_by from audit_findings where id=?", (target,)) or "")
                d = int(a or 0) - int(b or 0)
                good = r.status_code == expect and ((d == 1) if expect == 200 else (d == 0))
                print(f"  {'OK' if good else '**注意**'} {title}: status={r.status_code}(期望 {expect}) "
                      f"链增={d} 归属={own[:8]}…", flush=True)
                if expect != 200 and d != 0:
                    surprises.append(f"S7 {title}: 被拒的一趟往链上加了 {d} 条")
                if expect == 200 and d != 1:
                    surprises.append(f"S7 {title}: 被接受的一趟链增={d}（期望 1）")
                if r.status_code != expect:
                    surprises.append(f"S7 {title}: 状态码 {r.status_code} != 期望 {expect}")
                if expect == 409:
                    body_txt = r.text
                    if "lost_update_prevented" in body_txt:
                        branch["cas"] += 1
                    else:
                        branch["precheck"] += 1

            probe("422 reviewed=false 被拒", fid, toks[0], {"reviewed": False}, 422)
            time.sleep(1.2)
            probe("403 产出者批准自己产出的行", fid_self, tok0, {"reviewed": True}, 403)
            time.sleep(1.2)
            probe("409 串行第二人（先读检查 lines 262）", fid, toks[1], {"reviewed": True}, 409,
                  pre=toks[0])
            time.sleep(1.2)
            probe("404 不存在的结论", "00000000-dead-beef-0000-0000-000000000000", toks[2],
                  {"reviewed": True}, 404)

            print(f"\n[S8 分支计数] 先读检查 409={branch['precheck']} 次，"
                  f"rowcount==0 的 409={branch['cas']} 次（含 S5/S3/S6 里所有 409）", flush=True)
            if branch["cas"] == 0:
                surprises.append("整个第二趟里 rowcount==0 那条 409 分支一次都没被走到")

            print("\n[服务日志尾部]", flush=True)
            log = scratch / "server.log"
            if log.exists():
                print("\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-14:]), flush=True)
    except Exception:
        print("第二趟自己出错（不是产品结论）：", flush=True)
        traceback.print_exc()
        return 1
    finally:
        if started:
            with contextlib.suppress(Exception):
                hs.remove_scratch_dir(scratch, timeout_s=120)

    print("\n===== 异常/反例汇总 =====", flush=True)
    for s in surprises:
        print("  !! " + s, flush=True)
    if not surprises:
        print("  （没有）", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
