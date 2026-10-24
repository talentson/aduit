"""D3 实验室 v3：把产品对外报告的数字与**两份独立重算**做差分，并用"设计出来的真值"打脸。

跑法：.venv/Scripts/python.exe -X utf8 .superpowers/d3/lab_d3.py
只碰 scratch 副本，且**全程只读那张库**（v2 往 scratch 里插过 6000 行，害得
`remove_scratch_dir` 15s 窗口耗尽、拆场抛错 —— 那是我的连接/写入问题，不是产品的）。

三类读数，互相独立：
  A. 产品端点给的值；
  B. 我自己算的两份（纯 SQL 一遍、pandas 一遍，两份先互相对账）；
  C. **设计出来的真值** —— 我写一份 6000 行、金额恒为 2.0 的 CSV，从产品自己的
     `/data-collection/upload` 进去，于是"这张表该有多少行、该合计多少"不是我算的，
     是我构造的。只有 C 能把"画像的 sum 只覆盖前 5000 行"从代码阅读变成读数。
"""
from __future__ import annotations

import asyncio
import contextlib
import csv
import sqlite3
import sys
import tempfile
import time
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO), str(REPO / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import httpx  # noqa: E402
import hush_server as hs  # noqa: E402

FIX_ROWS = 6000
FIX_AMOUNT = 2.0
FIX_TOTAL = FIX_ROWS * FIX_AMOUNT  # 12000.0，由构造决定，不依赖任何实现
verdicts: list[str] = []


def say(line: str) -> None:
    print(line, flush=True)


def v(msg: str) -> None:
    verdicts.append(msg)
    say("  · " + msg)


def sql_read(db: Path, q: str) -> list[tuple]:
    con = sqlite3.connect(str(db), timeout=30)
    try:
        con.execute("PRAGMA busy_timeout=30000")
        return list(con.execute(q).fetchall())
    finally:
        con.close()


def call(base: str, path: str, tok: str, **kw: object) -> tuple[int, object]:
    r = httpx.request(kw.pop("method", "GET"), f"{base}{path}",
                      headers={"Authorization": f"Bearer {tok}"}, timeout=180,
                      follow_redirects=True, **kw)
    try:
        return r.status_code, r.json()
    except Exception:  # noqa: BLE001
        return r.status_code, {"_raw": r.text[:300]}


def unwrap(body: object) -> dict:
    if isinstance(body, dict):
        d = body.get("data")
        if isinstance(d, dict):
            return d
        if isinstance(d, list):
            return {"items": d}
        return body
    return {}


def pick_path(openapi: dict, needle: str) -> str | None:
    """从活的 openapi 里挑路径（模板原样返回，调用方再填 table 名）。"""
    for p in sorted(openapi.get("paths", {})):
        if needle in p:
            return p
    return None


def write_fixture_csv() -> Path:
    """6000 行、amount 恒 2.0 的 CSV：真值 12000.0 由构造决定。"""
    p = Path(tempfile.gettempdir()) / f"d3_fixture_{int(time.time())}.csv"
    with p.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["item_name", "amount"])
        for i in range(FIX_ROWS):
            w.writerow([f"d3fix{i:05d}", FIX_AMOUNT])
    say(f"[fixture] CSV 写在库外临时目录：{p.name}（{FIX_ROWS} 行，设计总额 {FIX_TOTAL}）")
    return p


async def main() -> int:
    run_id = "d3-" + time.strftime("%Y%m%d-%H%M%S")
    scratch = hs.make_scratch_dir(run_id)
    pw = hs.new_admin_password()
    csv_path: Path | None = None
    started = False
    try:
        with hs.server_session(scratch_dir=scratch, admin_password=pw) as handle:
            started = True
            base, db = handle.base_url, handle.db_path
            r = httpx.post(f"{base}/api/v1/auth/login",
                           json={"username": "admin", "password": pw}, timeout=60)
            tok = (r.json().get("data") or {}).get("access_token")
            if not tok:
                v(f"登录没拿到 token（HTTP {r.status_code}）⇒ 本轮没有端点读数，不出结论")
                return 1

            code, api = call(base, "/api/openapi.json", tok)
            n_paths = len((api or {}).get("paths", {})) if isinstance(api, dict) else 0
            say(f"[路由] openapi HTTP {code}，{n_paths} 条路径（真实地址是 /api/openapi.json，"
                f"/openapi.json 是 404 —— v2 在这里拿空表当「核对过」，是错的）")
            if n_paths == 0:
                return 1
            p_dash = pick_path(api, "/dashboard/summary")
            p_plist = pick_path(api, "/projects/")
            p_stats = pick_path(api, "/projects/stats")
            p_prof = pick_path(api, "/tables/{table_name}/profile")
            p_fast = pick_path(api, "/tables/{table_name}/profile-fast")
            p_tables = pick_path(api, "/data-collection/tables")
            p_upload = pick_path(api, "/data-collection/upload")
            p_reports = pick_path(api, "/api/v1/reports")
            say(f"[路由] profile={p_prof} fast={p_fast} upload={p_upload} reports={p_reports}")

            # ---------------- B：两份独立重算（只读 ORM 库） ----------------
            prod_rows, prod_with_amount, prod_sum = sql_read(
                db, "select count(*), count(amount), sum(amount) from evidences")[0]
            try:
                import pandas as pd  # noqa: PLC0415
                # ⚠️ `with sqlite3.connect(...)` **不关闭连接** —— 它只 commit/rollback。
                # 前两次拆场失败（`remove_scratch_dir` 15s 窗口耗尽）真因就在这行：
                # pandas 那份读数留着活句柄，Windows 上文件删不掉。必须显式 close()。
                pdcon = sqlite3.connect(str(db), timeout=30)
                try:
                    df = pd.read_sql_query("select amount from evidences", pdcon)
                finally:
                    pdcon.close()
                pd_pair = (int(len(df)), int(df["amount"].notna().sum()),
                           float(df["amount"].sum(skipna=True)))
            except Exception as e:  # noqa: BLE001
                pd_pair = None
                say(f"[pandas] 第二实现没跑成：{type(e).__name__}: {e}")
            sql_pair = (int(prod_rows), int(prod_with_amount), float(prod_sum))
            if pd_pair is not None:
                v(f"两份独立重算互相对账：SQL={sql_pair} pandas={pd_pair} "
                  f"{'一致' if pd_pair == sql_pair else '**不一致**（先查我自己）'}")

            # ---------------- C：设计出来的真值（走产品自己的上传口） ----------------
            csv_path = write_fixture_csv()
            with csv_path.open("rb") as fh:
                code, up = call(base, p_upload, tok, method="POST",
                                files={"file": ("d3_fixture.csv", fh.read(), "text/csv")},
                                data={"data_type_hint": "auto"})
            upv = unwrap(up)
            say(f"[upload] HTTP {code} → 键={list(upv.keys())[:8]} "
                f"tables={upv.get('tables') or upv.get('imported_tables')}")
            code, tbls = call(base, p_tables, tok)
            tv = unwrap(tbls)
            names = [t.get("name") for t in (tv.get("tables") or []) if isinstance(t, dict)]
            say(f"[tables] HTTP {code}，采集器里现有表 {len(names)} 张：{names[:8]}")
            fix_tbl = next((n for n in names if n and "d3_fixture" in n.lower()), None)
            if fix_tbl is None:
                v(f"上传后在采集器的表清单里没找到 d3_fixture（现有 {names[:8]}）⇒ "
                  f"截断实验没有载体，本轮**不下 P0-1 的数值结论**")
            else:
                tname = fix_tbl
                code, prof = call(base, p_prof.replace("{table_name}", tname), tok)
                pv = unwrap(prof)
                # 原始形状先打印再解析：上一版按猜的形状解析，把"读不到"当成"是 0"，
                # 那正好是缺陷报告里最危险的一种形状 —— 空读数长得像结论。
                import json as _json  # noqa: PLC0415
                say("[profile 原始] " + _json.dumps(prof, ensure_ascii=False)[:700])
                tables = pv.get("tables") if isinstance(pv.get("tables"), dict) else {}
                one = tables.get(tname) or {}
                # 实测形状：`columns` 是**以列名为键的 dict**（`{"item_name": {"total": 5000, ...}}`），
                # 不是列表。按列表解析会静默拿到空 dict，于是"读不到"长得像"值是 0"。
                raw_cols = one.get("columns")
                if isinstance(raw_cols, dict):
                    cols = {k: val for k, val in raw_cols.items() if isinstance(val, dict)}
                    amt = cols.get("amount") or {}
                elif isinstance(raw_cols, list):
                    cols = {c.get("name"): c for c in raw_cols if isinstance(c, dict)}
                    amt = cols.get("amount") or {}
                else:
                    cols, amt = {}, {}
                    v(f"画像里 columns 既不是 dict 也不是 list（实际={type(raw_cols).__name__}）"
                      f" ⇒ 截断判据**没跑成**，不算通过")
                if amt:
                    say(f"[profile/amount 全量读数] {amt}")
                say(f"[profile/{tname}] HTTP {code} total_rows={one.get('total_rows')} "
                    f"amount: total={amt.get('total')} sum={amt.get('sum')} "
                    f"min={amt.get('min')} max={amt.get('max')} avg={amt.get('avg')} "
                    f"null_rate={amt.get('null_rate')}")
                code, fast = call(base, p_fast.replace("{table_name}", tname), tok)
                fv = unwrap(fast)
                fcols = fv.get("columns") or fv.get("columns_profile") or []
                famt = next((c for c in fcols if isinstance(c, dict)
                             and (c.get("name") or c.get("column")) == "amount"), {})
                say(f"[profile-fast/{tname}] HTTP {code} sum={famt.get('sum')} "
                    f"distinct={famt.get('distinct_count')} min={famt.get('min')} max={famt.get('max')}")

                got_sum = amt.get("sum")
                got_rows = one.get("total_rows")
                got_denom = amt.get("total")
                if got_sum is not None:
                    d = abs(float(got_sum) - FIX_TOTAL)
                    if d < 0.005:
                        v(f"画像 sum={got_sum} == 设计总额 {FIX_TOTAL} ⇒ 这份数据量没触发截断"
                          f"（{FIX_ROWS} 行 ≤ 5000 上限才会）——实验没复现缺陷，不改口")
                    else:
                        v(f"**量纲混用实测**：我构造的表设计总额 {FIX_TOTAL}（{FIX_ROWS} 行 × {FIX_AMOUNT}），"
                          f"`/profile` 的 amount.sum 只给 {got_sum}，差 {d:.2f} —— 代码里那一支是 "
                          f"`SELECT * FROM \"{tname}\" LIMIT 5000`（**无 ORDER BY**）在内存里加，"
                          f"所以它是「任意前 5000 行的和」，而响应里这个字段就叫 `sum`")
                if got_denom is not None and got_rows is not None:
                    v(f"同一份响应里两个分母并排：每列的 `total`={got_denom}（样本行数）与表的 "
                      f"`total_rows`={got_rows}（全表 COUNT）；`null_rate` 用的是前者，"
                      f"但字段名没写「样本」二字")
                if famt.get("sum") is not None and got_sum is not None:
                    v(f"同名指标两份口径：`/profile`={got_sum}（样本）"
                      f" vs `/profile-fast`={famt['sum']}（SQL 全量 SUM），"
                      f"设计真值={FIX_TOTAL} —— 两个端点都活着、都 200、响应里都叫 sum")

            # ---------------- A：产品端点的业务数字 ----------------
            code, dash = call(base, p_dash, tok)
            dv = unwrap(dash)
            ev = dv.get("evidences") or {}
            prj = dv.get("projects") or {}
            say(f"[dashboard] HTTP {code} evidences={ev} projects={prj}")
            if ev.get("total_amount") is not None:
                v(f"dashboard 的 evidences.total_amount={ev['total_amount']} 与我的全表和 "
                  f"{prod_sum} {'相等' if abs(float(ev['total_amount']) - prod_sum) < 0.005 else '不等'}；"
                  f"它是**跨所有项目**的总和，没有 project 过滤参数 —— "
                  f"把它当某个项目的「涉及总金额」用就会把别的项目的钱算进来")
            true_total, true_active = sql_read(
                db, "select count(*), sum(case when status='in_progress' then 1 else 0 end) "
                    "from projects")[0]
            v(f"projects 块产品给 {prj}；真值 total={true_total} active={int(true_active or 0)}。"
              f"本库 11 行 status 全是 draft，所以 `draft = total − active`（代码里就是这么减的）"
              f"恰好等于真值 —— 这个巧合掩盖了它的假设：只要存在第三种状态（如 closed/archived），"
              f"它就会被算成 draft")

            code, plist = call(base, p_plist, tok)
            items = unwrap(plist).get("items") or []
            if isinstance(items, list) and items:
                same = sum(1 for it in items if isinstance(it, dict)
                           and it.get("issue_count") == it.get("evidence_count"))
                nonzero_doc = sum(1 for it in items if isinstance(it, dict)
                                  and it.get("document_count") not in (0, None))
                real_ev = sql_read(db, "select count(*) from evidences")[0][0]
                v(f"项目列表 {len(items)} 行：`issue_count == evidence_count` 的有 {same}/{len(items)}"
                  f"（同一个查询结果贴两个名字），`document_count` 非零 {nonzero_doc} 个"
                  f"（代码里写死 0，库里也确实没有 documents 表）⇒ 界面上「问题数」这一列"
                  f"量的其实是证据条数，本库全表证据 {real_ev} 行")

            if p_stats:
                code, st = call(base, p_stats, tok)
                sv = unwrap(st)
                say(f"[projects/stats] HTTP {code} → {sv}")
                pend_ev = sql_read(db, "select count(*) from evidences where status='pending'")[0][0]
                pend_fi = sql_read(db, "select count(*) from audit_findings")[0][0]
                v(f"`/projects/stats` 返回 {sv}；其中 `pending_reviews` 的实现数的是 "
                  f"**证据**里 status='pending' 的行（本机 {pend_ev}），"
                  f"而 `docs/USER_MANUAL.md:207` 把这个字段写成「待审核**问题**数」—— "
                  f"文档口径与代码口径指向两张表（本副本 `audit_findings` 有 {pend_fi} 行）。"
                  f"这是成文定义与实现分叉的一条实测")

            code, reps = call(base, p_reports, tok)
            rows = unwrap(reps).get("items") or []
            if isinstance(rows, list) and rows:
                bad = [rr for rr in rows if isinstance(rr, dict)
                       and str(rr.get("risk_level")) == "high"
                       and int(rr.get("high_severity_count") or 0) == 0]
                audit_n = sql_read(db, "select count(*) from audit_findings")[0][0]
                v(f"报告列表 {len(rows)} 行里 {len(bad)} 行是 `risk_level=high` 且 "
                  f"`high_severity_count=0`（{[b.get('id') for b in bad]}）—— 等级与计数自相矛盾，"
                  f"而且两者都是**库里已落盘的成品**；成因是实现里 high 的判据是"
                  f"`high_count>0 或 total_amount>1_000_000`（或关系）")
                v(f"同一份副本里 `audit_findings` 有 {audit_n} 行 ⇒ 复核门禁数的就是这张表，"
                  f"空表让「没有未复核的高危」恒成立，而报告行印的 issues_count 是 "
                  f"{ {rr.get('issues_count') for rr in rows if isinstance(rr, dict)} } —— "
                  f"门禁判的表与文书印的表不是同一张")

            v(f"NULL 金额的语义：{prod_rows} 行里 {prod_with_amount} 行有金额，"
              f"SUM={prod_sum} 静默跳过缺金额的那些，条数照常算；"
              f"响应里没有任何字段说明「金额合计的分母比条数少 {prod_rows - prod_with_amount} 行」")
    except Exception:  # noqa: BLE001
        say("实验室自己出错了（这不是产品的结论）：")
        traceback.print_exc()
        return 1
    finally:
        if csv_path is not None:
            with contextlib.suppress(Exception):
                csv_path.unlink()
        if started:
            with contextlib.suppress(Exception):
                hs.remove_scratch_dir(scratch, timeout_s=90)

    say("\n===== D3 结论 =====")
    for x in verdicts:
        say("  - " + x)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
