"""D2 实验室：复核门禁的并发不变量 —— 两个有权主体同时批同一条结论会怎样。

题目（可证伪的那句）：`app/api/findings.py` 的"不许覆盖别人的批准"是一条**先读后写**的判断
（`:229` 读 `row.reviewed / row.reviewed_by`，`:241-243` 才写）。如果两个不同的复核人同时进来，
两边都读到"没人批过"，那么——
  期望（按 docstring 的口径）：恰好一个人 200、另一个人 409，链上恰好一条 `finding_reviewed`；
  反例形状 A：两个都 200（丢更新，落库的归属由竞态顺序决定）；
  反例形状 B：两个都 200 且链上两条事件 ⇒ **留痕说"批了两次"，状态说"只有一个人批过"**，
    这是审计产品最坏的一类不一致：两份真相各自都对，放在一起就矛盾。

跑法：.venv/Scripts/python.exe -X utf8 .superpowers/d2/lab_d2.py
只碰 scratch 副本；种数据用直连 sqlite（PRAGMA 驱动，不假设列集）。

**一个先决事实**：全仓没有任何"给用户改角色"的 API 端点（实测 `app/api/admin.py` 里
`@router.*(post|put|patch).*user` 0 命中）⇒ 想拿到 (DATA, APPROVE) 只能直接用 admin 账户，
或者像我这里一样**改库**。这本身就说明"reviewer 这个角色今天不可获得"
（`app/core/permissions.py:106-112` 自己也承认 reviewer 那一行是理论上的）。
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

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO), str(REPO / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import httpx  # noqa: E402
import hush_server as hs  # noqa: E402

ROUNDS = 8
verdicts: list[str] = []


def say(line: str) -> None:
    print(line, flush=True)


def v(msg: str) -> None:
    verdicts.append(msg)
    say("  · " + msg)


def _one(path: str, q: str, params: tuple = ()) -> object:
    """单值查询，**显式 close**（`with sqlite3.connect(...)` 不关连接，见记忆）。"""
    con = sqlite3.connect(path, timeout=30)
    try:
        r = con.execute(q, params).fetchone()
        return r[0] if r else None
    finally:
        con.close()


def cols(db: Path, table: str) -> list[str]:
    con = sqlite3.connect(str(db))
    try:
        return [r[1] for r in con.execute(f'PRAGMA table_info("{table}")').fetchall()]
    finally:
        con.close()


def seed(db: Path, admin_id: str) -> tuple[str, str, str]:
    """造：一个 admin 产出的结论 + 两个 reviewer 账户（口令哈希从 admin 那行照抄，本轮只改角色）。"""
    con = sqlite3.connect(str(db), timeout=30)
    con.execute("PRAGMA busy_timeout=30000")
    try:
        ucols = cols(db, "users")
        admin = con.execute("select * from users where id = ?", (admin_id,)).fetchone()
        amap = dict(zip(ucols, admin, strict=True))
        ids, names = [], []
        for i in range(2):
            uid = str(uuid.uuid4())
            names.append(f"d2rev{i}")
            row = dict(amap)
            row["id"] = uid
            if "username" in row:
                row["username"] = names[-1]
            if "email" in row:
                row["email"] = f"{names[-1]}@example.com"
            if "role" in row:
                row["role"] = "reviewer"
            keys = [k for k in row if k in ucols]
            con.execute(
                f'insert into users ({",".join(chr(34) + k + chr(34) for k in keys)}) '
                f'values ({",".join("?" * len(keys))})',
                [row[k] for k in keys],
            )
            ids.append(uid)
        # 一条未复核的高危结论，产出者是 admin（不是下面两个复核人，避开 403 自批那条）
        fcols = cols(db, "audit_findings")
        con2 = sqlite3.connect(str(db), timeout=30)
        # 不再一列一列地撞 IntegrityError：PRAGMA 直接告诉我"哪些列既 NOT NULL 又没有默认值"。
        # （前两次我分别撞在 module、llm_provider 上 —— 逐列试错等于让 schema 教我做人。）
        strict = [r[1] for r in con2.execute('PRAGMA table_info("audit_findings")').fetchall()
                  if r[3] == 1 and r[4] is None and r[1] != "id"]
        con2.close()
        fid = str(uuid.uuid4())
        pid = con.execute("select id from projects limit 1").fetchone()
        pid = pid[0] if pid else "d2-project-no-project-row"
        vals = {"id": fid, "project_id": str(pid), "kind": "detection", "severity": "high",
                "detail_json": "{}", "source": "d2-lab", "reviewed": 0, "reviewed_by": None,
                "reviewed_at": None, "created_by": admin_id,
                "module": "d2-lab", "title": "D2 并发实验结论", "llm_provider": "d2-lab",
                "created_at": "2026-10-24 00:00:00", "updated_at": "2026-10-24 00:00:00"}

        def _neutral(col: str) -> object:
            """按列名形状给一个中性必填值：时间→时间戳、json→空对象、计数→0、其余→字符串。"""
            c = col.lower()
            if c.endswith("_at") or c.endswith("_time"):
                return "2026-10-24 00:00:00"
            if "json" in c:
                return "{}"
            if c.endswith("_count") or c.endswith("_id") or c in ("count", "version"):
                return 0 if not c.endswith("_id") else "d2-zero"
            return "d2"

        for c in strict:
            vals.setdefault(c, _neutral(c))
        say(f"[种子] audit_findings 必填列(NOT NULL 且无默认)={strict}")
        keys = [k for k in vals if k in fcols]
        con.execute(
            f'insert into audit_findings ({",".join(chr(34) + k + chr(34) for k in keys)}) '
            f'values ({",".join("?" * len(keys))})',
            [vals[k] for k in keys],
        )
        con.commit()
        if "role" not in ucols:
            say("[种子] users 表没有 role 列 ⇒ 两个账户沿用 admin 的角色（结论仍可读，但角色这一维不成立）")
        return fid, ids[0], ids[1]
    finally:
        con.close()


def login(base: str, user: str, pw: str) -> str | None:
    r = httpx.post(f"{base}/api/v1/auth/login", json={"username": user, "password": pw}, timeout=40)
    if r.status_code != 200:
        return None
    return (r.json().get("data") or {}).get("access_token")


def review_once(base: str, tok: str, fid: str) -> int:
    return httpx.post(f"{base}/api/v1/findings/{fid}/review", headers={"Authorization": f"Bearer {tok}"},
                      json={"reviewed": True, "comment": "D2 并发实验"}, timeout=60).status_code


async def main() -> int:
    scratch = hs.make_scratch_dir("d2-" + time.strftime("%Y%m%d-%H%M%S"))
    pw = hs.new_admin_password()
    started = False
    try:
        with hs.server_session(scratch_dir=scratch, admin_password=pw) as handle:
            started = True
            base, db = handle.base_url, handle.db_path
            tok0 = login(base, "admin", pw)
            if not tok0:
                v("admin 登录失败 ⇒ 本轮无法造上下文，不出结论")
                return 1
            me = httpx.get(f"{base}/api/v1/auth/me", headers={"Authorization": f"Bearer {tok0}"},
                           timeout=30).json()
            admin_id = str(((me.get("data") or {}).get("id")) or "")
            say(f"[种子前] admin id 拿到={bool(admin_id)}；users 列={cols(db, 'users')[:8]}")
            fid, r1, r2 = seed(db, admin_id)
            say(f"[种子] finding={fid[:8]}… reviewer1={r1[:8]}… reviewer2={r2[:8]}…")

            # 两个复核人各要一个 token。角色是我改库改出来的，口令沿用 admin 那一份哈希。
            t1 = login(base, "d2rev0", pw)
            t2 = login(base, "d2rev1", pw)
            if not (t1 and t2):
                v(f"两个 reviewer 账户登录没全部成功（r1={bool(t1)} r2={bool(t2)}）"
                  "⇒ 只能退化成单账户实验，先记这一条")
            results: list[tuple[int, int, str, str]] = []
            for rnd in range(ROUNDS if (t1 and t2) else 1):
                # 每一轮前把结论复位（同一行反复用会撞上上一轮的 409）
                con = sqlite3.connect(str(db), timeout=30)
                con.execute("PRAGMA busy_timeout=30000")
                con.execute("update audit_findings set reviewed=0, reviewed_by=NULL, reviewed_at=NULL "
                            "where id = ?", (fid,))
                # 不删链上的行：删它本身就制造 D1 抓的那种形状。下面按"本轮新增几条"数。
                ev_before = con.execute("select count(*) from audit_events "
                                        "where action = 'finding_reviewed'").fetchone()[0]
                con.commit()
                con.close()
                barrier = threading.Barrier(2)
                out: dict[str, int] = {}

                def worker(tag: str, tok: str, _barrier: threading.Barrier = barrier,
                           _out: dict[str, int] = out) -> None:
                    # 把 barrier/out 绑成默认参数：闭包晚绑定在这段"起线程→join 在同一轮"的
                    # 形状里今天不出错，但 B023 指的是真会出错的那一类，不赌。
                    _barrier.wait()
                    _out[tag] = review_once(base, tok, fid)

                ths = [threading.Thread(target=worker, args=(n, t)) for n, t in (("a", t1), ("b", t2))]
                t0 = time.time()
                for th in ths:
                    th.start()
                for th in ths:
                    th.join(timeout=90)
                con = sqlite3.connect(str(db), timeout=30)
                row = con.execute("select reviewed, reviewed_by from audit_findings where id = ?",
                                  (fid,)).fetchone()
                ev = con.execute("select count(*), count(distinct user_id) from audit_events "
                                 "where action = 'finding_reviewed'").fetchone()
                ev = (ev[0] - ev_before, ev[1])
                con.close()
                pair = (out.get("a", -1), out.get("b", -1), str(row[1] if row and row[1] else ""),
                        f"{ev[0]}/{ev[1]}")
                results.append(pair)
                say(f"[轮{rnd}] a={pair[0]} b={pair[1]} 落库归属={pair[2][:8]}… 链事件/去重归属={pair[3]}"
                    f"（{(time.time() - t0):.2f}s）")

            both200 = [pp for pp in results if pp[0] == 200 and pp[1] == 200]
            loud = [pp for pp in results if {pp[0], pp[1]} in ({200, 409}, {200, 500}, {200, 403})]
            double_event = [pp for pp in results if pp[3].startswith("2/")]
            v(f"{len(results)} 轮并发复核：两个都 200 的有 {len(both200)} 轮；"
              f"一 200 一 非 200 的有 {len(loud)} 轮；链上出现两条 `finding_reviewed` 的有 "
              f"{len(double_event)} 轮")
            if both200:
                v("**反例形状 A 成立**：同一行被两个不同主体各批一次、双方都收到 200，"
                  "落库的 `reviewed_by` 由竞态顺序决定 —— docstring 承诺的"
                  "「不能由他人覆盖」在这条路上没有拦住")
            if double_event:
                v("**反例形状 B 成立**：状态只有一位归属，链上却有两条批准留痕 ⇒ "
                  "留痕与状态各说各话，而这正是这道门禁存在的理由")
            if not both200 and not double_event:
                v("本轮没造出反例：所有轮次都是「一人成、一人被响亮拒绝」（或链上只有一条事件）。"
                  "这只是说这个调度窗口在这台机器上没打开，**不等于**该判断是串行的 —— "
                  "要证伪需要 PG 侧（READ COMMITTED 没有单写者库的天然串行）")
            # 幂等那一支：同一人重复提交
            if t1:
                con = sqlite3.connect(str(db), timeout=30)
                con.execute("update audit_findings set reviewed=0, reviewed_by=NULL, reviewed_at=NULL "
                            "where id = ?", (fid,))
                con.commit()
                con.close()
                s1 = review_once(base, t1, fid)
                at1 = _one(str(db), "select reviewed_at from audit_findings where id = ?", (fid,))
                s2 = review_once(base, t1, fid)
                at2 = _one(str(db), "select reviewed_at from audit_findings where id = ?", (fid,))
                v(f"同一复核人重复提交：{s1} → {s2}，reviewed_at 从 {at1} 变成 {at2} —— "
                  f"{'时间戳被后一次静默挪动' if at1 != at2 else '时间戳未变'}"
                  "（docstring 说这是刻意的幂等；要判的是它对外承诺的是不是同一个东西）")
    except Exception:  # noqa: BLE001
        say("实验室自己出错了（这不是产品的结论）：")
        traceback.print_exc()
        return 1
    finally:
        if started:
            with contextlib.suppress(Exception):
                hs.remove_scratch_dir(scratch, timeout_s=90)

    say("\n===== D2 结论 =====")
    for x in verdicts:
        say("  - " + x)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
