"""D2 复审 Q1/Q2/Q3：把比较-交换放到**真并发 HTTP**下压，看它还说不说得住。

与 lab_d2.py 的区别（有意为之）：
  * 轮数更多（2 人 16 轮，超过原作者的 8）；
  * 3 人 / 4 人同时进场，另有**错开起跑**（0/60/180/360 ms）的一档；
  * 两种复核人：`role=reviewer` 与 `role=admin`（权限矩阵的两条不同来源）；
  * 专测谓词刻意放行的老形状 `reviewed=True / reviewed_by IS NULL`：两个不同主体
    同时来「补齐归因」，会不会两个都 200、各算各的赢；
  * 每次拒绝都数链上 `finding_reviewed` 的增量（Q3），并把 409 的**分支**读出来
    （`data.reason == lost_update_prevented` ⇒ 走的是 rowcount==0 那支；没有这个键
    ⇒ 走的是 lines 262 的先读检查 —— 这两支必须能被区分，否则「409 有两条路」是空话）；
  * 记录任何非 {200,409,403,422,404} 的状态码（500 就是 Q2 要抓的那个形状），
    并把服务日志尾部一起打出来。

只碰 hush 的 scratch 副本；主库 data/audit.db 只被读来复制。
跑法：.venv/Scripts/python.exe -X utf8 .superpowers/d2/review_lab_race.py
"""
from __future__ import annotations

import asyncio
import contextlib
import sqlite3
import sys
import threading
import time
import traceback
import uuid
from pathlib import Path

REPO = Path(r"D:/工作/audit")
for _p in (str(REPO), str(REPO / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import httpx  # noqa: E402
import hush_server as hs  # noqa: E402

OK_STATES = {200, 409, 403, 422, 404}
rows_report: list[str] = []


def say(line: str = "") -> None:
    print(line, flush=True)


def con(db: Path) -> sqlite3.Connection:
    c = sqlite3.connect(str(db), timeout=60)
    c.execute("PRAGMA busy_timeout=60000")
    return c


def q1(db: Path, sql: str, params: tuple = ()) -> object:
    c = con(db)
    try:
        r = c.execute(sql, params).fetchone()
        return r[0] if r else None
    finally:
        c.close()


def make_approvers(db: Path, admin_id: str, n_reviewer: int, n_admin: int) -> list[str]:
    """造复核人：role=reviewer 若干 + role=admin 若干，口令哈希照抄 admin 那一行。"""
    c = con(db)
    try:
        cols = [r[1] for r in c.execute('PRAGMA table_info("users")').fetchall()]
        admin = dict(zip(cols, c.execute("select * from users where id=?", (admin_id,)).fetchone(), strict=True))
        ids = []
        for i in range(n_reviewer + n_admin):
            role = "reviewer" if i < n_reviewer else "admin"
            uid = str(uuid.uuid4())
            name = f"d2rev{i}"
            row = dict(admin)
            row["id"] = uid
            row["username"] = name
            row["email"] = f"{name}@example.com"
            row["role"] = role
            keys = [k for k in row if k in cols]
            c.execute(
                f'insert into users ({",".join(chr(34) + k + chr(34) for k in keys)}) '
                f'values ({",".join("?" * len(keys))})',
                [row[k] for k in keys],
            )
            ids.append(uid)
        c.commit()
        return ids
    finally:
        c.close()


def seed_finding(db: Path, project_id: str, created_by: str, *, legacy: bool = False) -> str:
    c = con(db)
    try:
        strict = [r[1] for r in c.execute('PRAGMA table_info("audit_findings")').fetchall()
                  if r[3] == 1 and r[4] is None and r[1] != "id"]
        fid = str(uuid.uuid4())
        vals = {
            "id": fid, "project_id": project_id, "module": "d2rev", "kind": "detection",
            "title": "复审并发实验结论", "severity": "high", "detail_json": "{}",
            "source": "rule_engine", "llm_provider": "none",
            "reviewed": 1 if legacy else 0, "reviewed_by": None, "reviewed_at": None,
            "created_by": created_by, "created_at": "2026-10-24 00:00:00",
        }

        def neutral(col: str) -> object:
            c2 = col.lower()
            if c2.endswith("_at") or c2.endswith("_time"):
                return "2026-10-24 00:00:00"
            if "json" in c2:
                return "{}"
            return "d2rev"

        for c3 in strict:
            vals.setdefault(c3, neutral(c3))
        cols = [r[1] for r in c.execute('PRAGMA table_info("audit_findings")').fetchall()]
        keys = [k for k in vals if k in cols]
        c.execute(
            f'insert into audit_findings ({",".join(chr(34) + k + chr(34) for k in keys)}) '
            f'values ({",".join("?" * len(keys))})',
            [vals[k] for k in keys],
        )
        c.commit()
        return fid
    finally:
        c.close()


def reset_row(db: Path, fid: str, *, legacy: bool) -> None:
    c = con(db)
    try:
        c.execute("update audit_findings set reviewed=?, reviewed_by=NULL, reviewed_at=NULL where id=?",
                  (1 if legacy else 0, fid))
        c.commit()
    finally:
        c.close()


def post_review(base: str, tok: str, fid: str, delay_ms: int = 0) -> tuple[int, str, str]:
    """返回 (status, data.reason, data.reviewed_by)。"""
    if delay_ms:
        time.sleep(delay_ms / 1000)
    try:
        r = httpx.post(f"{base}/api/v1/findings/{fid}/review",
                       headers={"Authorization": f"Bearer {tok}"},
                       json={"reviewed": True, "comment": "D2 复审并发"}, timeout=120)
        data = r.json().get("data") if isinstance(r.json(), dict) else None
        reason = str((data or {}).get("reason") or "") if isinstance(data, dict) else ""
        rb = str((data or {}).get("reviewed_by") or "") if isinstance(data, dict) else ""
        return r.status_code, reason, rb
    except Exception as e:  # noqa: BLE001
        return -1, type(e).__name__, str(e)[:60]


def run_round(base: str, db: Path, fid: str, toks: list[str], tags: list[str],
              stagger: list[int] | None, pacer=None) -> dict:
    reset_row(db, fid, legacy=False)
    before = q1(db, "select count(*) from audit_events where action='finding_reviewed'")
    barrier = threading.Barrier(len(toks))
    out: dict[str, tuple[int, str, str]] = {}
    _pace = pacer or (lambda f: f())

    def worker(tag: str, tok: str, d: int) -> None:
        barrier.wait()
        out[tag] = _pace(lambda: post_review(base, tok, fid, d))

    ths = [threading.Thread(target=worker, args=(t, k, (stagger[i] if stagger else 0)))
           for i, (t, k) in enumerate(zip(tags, toks, strict=True))]
    t0 = time.time()
    for th in ths:
        th.start()
    for th in ths:
        th.join(timeout=180)
    after = q1(db, "select count(*) from audit_events where action='finding_reviewed'")
    owned = q1(db, "select reviewed_by from audit_findings where id=?", (fid,))
    distinct = q1(db, "select count(distinct user_id) from audit_events where action='finding_reviewed'")
    return {
        "codes": [out.get(t, (-1, "", ""))[0] for t in tags],
        "reasons": [out.get(t, (-1, "", ""))[1] for t in tags],
        "owned_by_409": [out.get(t, (-1, "", ""))[2] for t in tags],
        "events_delta": int(after or 0) - int(before or 0),
        "distinct_event_users": distinct,
        "final": str(owned or ""),
        "secs": round(time.time() - t0, 2),
    }


def report(title: str, res: dict) -> None:
    rows_report.append(
        f"{title}: codes={res['codes']} reason={res['reasons']} "
        f"链增={res['events_delta']} 409文案归属={[x[:8] for x in res['owned_by_409']]} "
        f"最终归属={res['final'][:8]}…（{res['secs']}s）"
    )
    say("  " + rows_report[-1])


async def main() -> int:
    scratch = hs.make_scratch_dir("d2rev-" + time.strftime("%Y%m%d-%H%M%S"))
    pw = hs.new_admin_password()
    started = False
    surprises: list[str] = []
    try:
        with hs.server_session(scratch_dir=scratch, admin_password=pw) as h:
            started = True
            base, db = h.base_url, h.db_path
            say(f"[服务] {base} 副本库={db}")
            tok0 = httpx.post(f"{base}/api/v1/auth/login", json={"username": "admin", "password": pw},
                              timeout=60).json()
            admin_id = ""
            me = httpx.get(f"{base}/api/v1/auth/me", headers={"Authorization":
                         f"Bearer {tok0['data']['access_token']}"}, timeout=30).json()
            admin_id = str(me["data"]["id"])
            pid = q1(db, "select id from projects limit 1") or "d2rev-project"
            auditor_id = str(q1(db, "select id from users where role='auditor' limit 1") or "no-auditor")
            say(f"[身份] admin={admin_id[:8]}… 结论产出者(auditor,不是任何复核人)={auditor_id[:8]}…")

            ids = make_approvers(db, admin_id, n_reviewer=4, n_admin=2)
            toks, tags = [], []
            for i, uid in enumerate(ids):
                r = httpx.post(f"{base}/api/v1/auth/login", json={"username": f"d2rev{i}", "password": pw},
                               timeout=60)
                if r.status_code != 200:
                    say(f"[登录失败] d2rev{i} → {r.status_code} {r.text[:120]}")
                    continue
                toks.append(r.json()["data"]["access_token"])
                tags.append(f"r{i}")
            say(f"[复核人] 共 {len(toks)} 个可用 token（前 4 个 role=reviewer，后 2 个 role=admin）")

            fid = seed_finding(db, str(pid), auditor_id)
            fid_self = seed_finding(db, str(pid), admin_id)   # 产出者=admin，用来量 403

            # ---------- S1：2 个不同主体同时批，16 轮（比原作者的 8 轮多）----------
            say("\n===== S1 两人同时（不同主体，16 轮）=====")
            for rnd in range(16):
                res = run_round(base, db, fid, toks[:2], tags[:2], None)
                report(f"S1#{rnd}", res)
                if set(res["codes"]) == {200, 200}:
                    surprises.append(f"S1#{rnd} 两个都 200（丢更新回来了）")
                for c in res["codes"]:
                    if c not in OK_STATES:
                        surprises.append(f"S1#{rnd} 出现非预期状态码 {c}")
                if res["events_delta"] not in (1, 2) or res["events_delta"] != sum(
                        1 for c in res["codes"] if c == 200):
                    surprises.append(f"S1#{rnd} 链增量={res['events_delta']} 与 200 个数不一致")

            # ---------- S2：3 个不同主体同时 ----------
            say("\n===== S2 三人同时（8 轮）=====")
            for rnd in range(8):
                res = run_round(base, db, fid, toks[:3], tags[:3], None)
                report(f"S2#{rnd}", res)
                if res["codes"].count(200) != 1:
                    surprises.append(f"S2#{rnd} 200 的个数={res['codes'].count(200)}（期望恰好 1）")
                if res["events_delta"] != res["codes"].count(200):
                    surprises.append(f"S2#{rnd} 链增量与接受数不一致")

            # ---------- S3：4 个主体错开起跑 ----------
            say("\n===== S3 四人错开起跑 0/60/180/360ms（8 轮）=====")
            for rnd in range(8):
                res = run_round(base, db, fid, toks[:4], tags[:4], [0, 60, 180, 360])
                report(f"S3#{rnd}", res)
                if res["codes"].count(200) != 1:
                    surprises.append(f"S3#{rnd} 200 的个数={res['codes'].count(200)}")
                for c in res["codes"]:
                    if c not in OK_STATES:
                        surprises.append(f"S3#{rnd} 非预期状态码 {c}")

            # ---------- S4：同一主体并发重复提交（幂等支）----------
            say("\n===== S4 同一人两个请求并发（8 轮；按设计都应 200）=====")
            same_even = 0
            for rnd in range(8):
                res = run_round(base, db, fid, [toks[0], toks[0]], ["a", "b"], None)
                report(f"S4#{rnd}", res)
                if res["events_delta"] == 2:
                    same_even += 1

            # ---------- S5：老形状 reviewed=1 / reviewed_by IS NULL，两个不同主体同时补齐 ----------
            say("\n===== S5 老形状（reviewed=1 且归因为空）两人同时补齐（12 轮）=====")
            legacy_two_200 = 0
            for rnd in range(12):
                reset_row(db, fid, legacy=True)
                before = q1(db, "select count(*) from audit_events where action='finding_reviewed'")
                barrier = threading.Barrier(2)
                out: dict[str, tuple[int, str, str]] = {}

                def w(tag: str, tok: str) -> None:
                    barrier.wait()
                    out[tag] = post_review(base, tok, fid, 0)

                ths = [threading.Thread(target=w, args=(t, k)) for t, k in zip(["x", "y"], toks[:2], strict=True)]
                for th in ths:
                    th.start()
                for th in ths:
                    th.join(timeout=180)
                after = q1(db, "select count(*) from audit_events where action='finding_reviewed'")
                final = str(q1(db, "select reviewed_by from audit_findings where id=?", (fid,)) or "")
                codes = [out.get(t, (-1, "", ""))[0] for t in ("x", "y")]
                reasons = [out.get(t, (-1, "", ""))[1] for t in ("x", "y")]
                say(f"  S5#{rnd}: codes={codes} reason={reasons} 链增={int(after or 0) - int(before or 0)}"
                    f" 最终归属={final[:8]}…")
                if set(codes) == {200, 200}:
                    legacy_two_200 += 1
                    surprises.append(f"S5#{rnd} 老形状两个不同主体**都拿到 200** —— 补齐归因这条路不是互斥的")
                for c in codes:
                    if c not in OK_STATES:
                        surprises.append(f"S5#{rnd} 非预期状态码 {c}")

            # ---------- S6：老形状 + 三人同时 ----------
            say("\n===== S6 老形状三人同时（6 轮）=====")
            for rnd in range(6):
                reset_row(db, fid, legacy=True)
                barrier = threading.Barrier(3)
                out6: dict[str, tuple[int, str, str]] = {}

                def w6(tag: str, tok: str) -> None:
                    barrier.wait()
                    out6[tag] = post_review(base, tok, fid, 0)

                ths = [threading.Thread(target=w6, args=(t, k)) for t, k in zip(["x", "y", "z"], toks[:3], strict=True)]
                for th in ths:
                    th.start()
                for th in ths:
                    th.join(timeout=180)
                codes = [out6.get(t, (-1, "", ""))[0] for t in ("x", "y", "z")]
                final = str(q1(db, "select reviewed_by from audit_findings where id=?", (fid,)) or "")
                say(f"  S6#{rnd}: codes={codes} 最终归属={final[:8]}…")
                if codes.count(200) != 1:
                    surprises.append(f"S6#{rnd} 老形状三人里 200 的个数={codes.count(200)}")

            # ---------- S7：各条拒绝路径的链增量（Q3）----------
            say("\n===== S7 各条拒绝路径：各自写了几条链事件？=====")

            def reject_probe(title: str, target_fid: str, tok: str, body: dict,
                             expect: int, pre: str | None = None) -> None:
                """pre=需要先把这行批掉的那个 token（量 409 用），target_fid 是要打的行。"""
                reset_row(db, target_fid, legacy=False)
                if pre:
                    rp = httpx.post(f"{base}/api/v1/findings/{target_fid}/review",
                                    headers={"Authorization": f"Bearer {pre}"},
                                    json={"reviewed": True}, timeout=60)
                    if rp.status_code != 200:
                        say(f"  {title}: 前置批准没成（{rp.status_code}）⇒ 这一档不成立")
                        return
                b = q1(db, "select count(*) from audit_events where action='finding_reviewed'")
                r = httpx.post(f"{base}/api/v1/findings/{target_fid}/review",
                               headers={"Authorization": f"Bearer {tok}"}, json=body, timeout=60)
                a = q1(db, "select count(*) from audit_events where action='finding_reviewed'")
                own = str(q1(db, "select reviewed_by from audit_findings where id=?", (target_fid,)) or "")
                d = int(a or 0) - int(b or 0)
                mark = "OK" if r.status_code == expect and ((d == 0) != (expect == 200)) else "**注意**"
                say(f"  {mark} {title}: status={r.status_code}(期望 {expect}) 链增={d} 归属={own[:8]}…")
                if expect != 200 and d != 0:
                    surprises.append(f"S7 {title}: 被拒的一趟往链上加了 {d} 条 finding_reviewed")
                if expect == 200 and d != 1:
                    surprises.append(f"S7 {title}: 被接受的一趟链增={d}（期望 1）")
                if r.status_code != expect:
                    surprises.append(f"S7 {title}: 状态码 {r.status_code} 不是期望的 {expect}")

            reject_probe("422 reviewed=false 被拒", fid, toks[0], {"reviewed": False}, 422)
            reject_probe("403 产出者批准自己产出的行", fid_self, tok0, {"reviewed": True}, 403)
            reject_probe("409 他人已批（串行，走 lines 262 的先读检查）", fid, toks[1],
                         {"reviewed": True}, 409, pre=toks[0])
            reject_probe("404 不存在的结论", "00000000-dead-beef-0000-000000000000",
                         toks[0], {"reviewed": True}, 404)
            reject_probe("放行：复核人批 auditor 产出的行（应 200、链增 1）", fid, toks[0],
                         {"reviewed": True}, 200)

            # ---------- S8：409 到底走的是哪一支？（串行一定是先读检查；并发里应有 CAS 支）----------
            say("\n===== S8 409 的两条分支各出现过几次 =====")
            branch = {"precheck": 0, "cas": 0, "other": 0}
            for rnd in range(16):
                res = run_round(base, db, fid, toks[:2], tags[:2], None)
                for rs in res["reasons"]:
                    if rs == "lost_update_prevented":
                        branch["cas"] += 1
                    elif rs == "":
                        pass
                    else:
                        branch["other"] += 1
                # 409 且 data 里有 reviewed_by 但没有 reason ⇒ lines 262 的先读检查
                for code, rs, rb in zip(res["codes"], res["reasons"], res["owned_by_409"], strict=True):
                    if code == 409 and rs == "" and rb:
                        branch["precheck"] += 1
            say(f"  16 轮两人并发里：先读检查 409={branch['precheck']} 次，"
                f"rowcount==0 的 409={branch['cas']} 次，其它={branch['other']} 次")
            if branch["cas"] == 0:
                surprises.append("S8：16 轮真并发里 **rowcount==0 那条 409 分支一次都没被走到** —— "
                                 "测试没覆盖它、这条路是否真能走通没有读数支撑")

            say("\n[服务日志尾部]")
            log = scratch / "server.log"
            if log.exists():
                say("\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-12:]))
    except Exception:
        say("复审实验室自己出错（不是产品结论）：")
        traceback.print_exc()
        return 1
    finally:
        if started:
            with contextlib.suppress(Exception):
                hs.remove_scratch_dir(scratch, timeout_s=120)

    say("\n===== 异常/反例汇总 =====")
    if surprises:
        for s in surprises:
            say("  !! " + s)
    else:
        say("  （没有：所有轮次都恰好一个 200；拒绝路径不增链事件；没出现 5xx）")
    say(f"  同一人并发重复提交、链上留两条的轮数：见 S4（设计如此）")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
