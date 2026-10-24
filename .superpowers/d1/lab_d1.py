"""D1 实验室：防篡改审计链的**对抗边界**，不是它的自证。

跑法（只碰 scratch 副本，永不碰 data/audit.db；进程由 server_session 自己拆，R-H48）：
    .venv/Scripts/python.exe -X utf8 .superpowers/d1/lab_d1.py

问题顺序：
  Q1 一次真的审计工作做完，链上落了哪些行？（覆盖率由**做出来的操作数**分母算，不由 grep 猜）
  Q2 不懂密钥的人改一个**真的会变**的字段，链报不报？—— 控制组。
  Q3 同一处改动 + 用同一个密钥把整链重签，还报不报？
  Q4 删一行、号留洞、重签余下的。
  Q5 删一行 + 把号重排成连续 + 重签（最强伪造形状）。

第一版这里踩过一个自己的坑，值得留着：控制组拿 `status_code` 当被改字段，而链上
只有登录成功的行（全是 200），于是"篡改"是 `200→200` —— 一个不改变任何字节的 no-op，
控制组当然"绿"，那会让 Q3 的绿失去对照。现在改成 `username`，并断言改前改后必须不同。

攻击者的能力设定 = 能写库 + 能读一个文件。哈希体字段表与规范化都写在仓库里
（`_row_hash` 的 docstring 就是格式说明），所以 Q3/Q5 的成败实际只由"密钥可不可读"决定。

输出不打印密钥，只用 sha256 前 12 位摘要指认。所有读写走 ORM（不是 `text()`）：
`ts` 必须是真 `datetime`，否则我算的哈希体和校验器算的不是同一个东西，Q3 会因为
我的错而"失败"——那是一条假结论。
"""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import sys
import time
import traceback
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO), str(REPO / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import httpx  # noqa: E402
import hush_server as hs  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402

from app.infrastructure.audit_models import AuditEvent  # noqa: E402
from app.services.chain_audit import ChainReport, _row_hash, verify_chain  # noqa: E402


def digest(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()[:12]


async def line(label: str, rep: ChainReport) -> str:
    return (f"{label:22} ok={rep.ok} total={rep.total} empty={rep.empty} "
            f"broken_at={rep.broken_at} reason={rep.reason}")


async def resign_all(session: AsyncSession, secret: str) -> int:
    """攻击者的"重签"：按当前行序重算 prev_hash 与每行 hash。返回动了几行。"""
    rows = (await session.scalars(select(AuditEvent).order_by(AuditEvent.seq))).all()
    prev = ""
    for r in rows:
        r.prev_hash = prev
        r.hash = _row_hash(r, secret)
        prev = r.hash
    await session.commit()
    return len(rows)


async def counter_value(session: AsyncSession) -> int | None:
    """读分配器水位。它不是 verify_chain 的输入 —— 这正是 Q6/Q7 要看的东西。"""
    from app.infrastructure.audit_models import AuditSeqCounter  # noqa: PLC0415

    row = (await session.scalars(
        select(AuditSeqCounter).where(AuditSeqCounter.name == "audit_events")
    )).one_or_none()
    return None if row is None else int(row.value)


def do_privileged_session(base: str, pw: str) -> list[tuple[str, int]]:
    """真的用一遍产品：登录 → 建项目 → 注册新审计员 → 跑一次文本分析 → 读列表。

    每一步的状态码都留下来，分母只算 2xx —— 「做了几个特权操作」必须由这次运行派生。
    """
    ops: list[tuple[str, int]] = []
    r = httpx.post(f"{base}/api/v1/auth/login", json={"username": "admin", "password": pw}, timeout=30)
    ops.append(("login", r.status_code))
    body = r.json() if r.status_code < 500 else {}
    tok = (body.get("data") or {}).get("access_token") or body.get("access_token")
    if not tok:
        return ops
    hdr = {"Authorization": f"Bearer {tok}"}
    stamp = time.strftime("%m%d-%H%M%S")
    ops.append(("POST /projects/", httpx.post(
        f"{base}/api/v1/projects/", headers=hdr, timeout=30,
        json={"name": f"D1 取证项目 {stamp}", "description": "D1 一次性，跑完即弃",
              "audit_object": "D1 目标单位", "audit_period": "2026-01-01~2026-12-31",
              "auto_scaffold": True}).status_code))
    ops.append(("POST /auth/register", httpx.post(
        f"{base}/api/v1/auth/register", timeout=30,
        json={"username": f"d1aud{stamp[-4:]}", "email": f"d1{stamp[-4]}@example.invalid",
              "password": "D1audit#2026", "role": "auditor"}).status_code))
    ops.append(("POST /analysis/analyze", httpx.post(
        f"{base}/api/v1/analysis/analyze", headers=hdr, timeout=60,
        json={"document_text": "供应商报价单：A 公司 12.8 万元，B 公司 13.1 万元，两家法人相同。"}).status_code))
    ops.append(("GET /projects/", httpx.get(f"{base}/api/v1/projects/", headers=hdr,
                                           timeout=30, follow_redirects=True).status_code))
    ops.append(("POST /auth/logout", httpx.post(f"{base}/api/v1/auth/logout", headers=hdr,
                                                timeout=30).status_code))
    return ops


async def main() -> int:
    run_id = "d1-" + time.strftime("%Y%m%d-%H%M%S")
    scratch = hs.make_scratch_dir(run_id)
    pw = hs.new_admin_password()
    out: list[str] = []
    started = False
    try:
        with hs.server_session(scratch_dir=scratch, admin_password=pw) as handle:
            started = True
            base = handle.base_url
            print(f"[lab] 服务起来了 {base}，副本库 {handle.db_path.name}")

            # 四轮：每轮开头一次成功登录 ⇒ 链上 4 行，Q4/Q5/Q6 三种破坏形状各有下游可动。
            # 失败登录一律放在最后 —— 前面那 429 是登录守卫按账号计失败数触发的，
            # 先失败就会把成功登录挡掉，链反而一行都攒不出来（第一版就是这么空的）。
            ops: list[tuple[str, int]] = []
            for _round in range(4):
                ops += do_privileged_session(base, pw)
            for name, code in ops:
                print(f"      {name:26} -> {code}")
            done = [n for n, c in ops if 200 <= c < 300]

            # 故意再来三次**失败**登录：真人破密的形状，链上该有几行？
            fails = [httpx.post(f"{base}/api/v1/auth/login",
                                json={"username": "admin", "password": f"Wrong{i}#aA"},
                                timeout=30).status_code for i in range(3)]
            print(f"      三次错口令 -> {fails}")

            engine = create_async_engine(f"sqlite+aiosqlite:///{handle.db_path.as_posix()}")
            session = AsyncSession(engine)
            try:
                rows = (await session.scalars(select(AuditEvent).order_by(AuditEvent.seq))).all()
                comp = Counter((r.action, r.status_code) for r in rows)
                print(f"[Q1] 做完 {len(done)} 个 2xx 操作 + 3 次失败登录，链上共 {len(rows)} 行")
                for r in rows:
                    print(f"      seq={r.seq} action={r.action!r} status={r.status_code} "
                          f"user={r.username!r} path={r.path!r}")
                nonlogin_done = [n for n, c in ops if 200 <= c < 300 and n != "login"]
                recorded_nonlogin = [r.action for r in rows if r.action != "login"]
                out.append(f"Q1 覆盖率：这次跑出来 {len(nonlogin_done)} 个非登录的成功操作 "
                           f"{nonlogin_done}，外加 3 次失败登录（全 401）；链上共 {len(rows)} 行，"
                           f"组成 {dict(comp)}，其中非 login 的留痕 {len(recorded_nonlogin)} 行 —— "
                           f"建项目/注册/分析/登出/失败登录**都不进链**（链上只有成功登录）")
                if len(rows) < 2:
                    out.append(f"Q2-Q5 未跑：链上只有 {len(rows)} 行，没有可重签的下游")
                    print("\n===== D1 结论 =====")
                    for x in out:
                        print("  - " + x)
                    return 0

                baseline_secret: str | None = None
                for i, cand in enumerate(handle.ephemeral_secrets):
                    rep = await verify_chain(session, secret=cand)
                    print(f"[认密钥] 候选#{i} 摘要={digest(cand)} → ok={rep.ok} reason={rep.reason}")
                    if rep.ok and rep.total > 0 and baseline_secret is None:
                        baseline_secret = cand
                if baseline_secret is None:
                    out.append("Q1 之后验不出干净基线 ⇒ 本轮不结论，先查密钥解析")
                    return 1
                print("[基线] " + await line("untampered",
                                             await verify_chain(session, secret=baseline_secret)))

                victim = rows[0]
                v_seq, v_user_old = victim.seq, victim.username
                v_user_new = "d1-ghost-ops"
                assert v_user_new != v_user_old, (v_user_new, v_user_old)

                # ---- Q2 控制组：改 attribution，不重签 ----
                victim.username = v_user_new
                await session.commit()
                ctrl = await verify_chain(session, secret=baseline_secret)
                print("[Q2] " + await line("edit w/o re-mac", ctrl))
                out.append(f"Q2 控制组：seq={v_seq} 的 username {v_user_old!r}→{v_user_new!r}、"
                           f"不动签名 → ok={ctrl.ok} reason={ctrl.reason}"
                           f"{'（这是判据该有的红）' if not ctrl.ok else '（红得不对，查判据）'}")

                # ---- Q3：同一处改动 + 整链重签 ----
                n = await resign_all(session, baseline_secret)
                forg = await verify_chain(session, secret=baseline_secret)
                print(f"[Q3] 重签 {n} 行 → " + await line("edit + re-mac", forg))
                if forg.ok:
                    out.append(f"Q3：同一处 attribution 改动，把 {n} 行用**同一个密钥**重签 → "
                               f"ok={forg.ok} **伪造成功**。这条链此后证明不了那次登录是谁的")
                else:
                    out.append(f"Q3：重签后仍报断（reason={forg.reason}）⇒ 对持密钥的改写也有防御")

                # 还原，让 Q4/Q5 从一条真链开始
                victim = (await session.scalars(
                    select(AuditEvent).where(AuditEvent.seq == v_seq))).one()
                victim.username = v_user_old
                await resign_all(session, baseline_secret)
                print("[还原] " + await line("back + re-mac",
                                             await verify_chain(session, secret=baseline_secret)))

                # ---- Q6：只删**末行**，不重签、不重排、不需要任何密钥（复审 R1 的形状，我复测）----
                c_base = await counter_value(session)
                tail = rows[-1]
                t_seq = tail.seq
                await session.delete(tail)
                await session.commit()
                q6 = await verify_chain(session, secret=baseline_secret)
                c_after = await counter_value(session)
                print(f"[Q6] 只删末行 seq={t_seq}（不重签/不重排/无密钥）→ "
                      + await line("tail cut", q6))
                print(f"      分配器水位：删前 {c_base} → 删后 {c_after}（DELETE 拨不回去）")
                out.append(f"Q6：只删链的**末行** seq={t_seq}，不动签名、不重排、**不需要密钥** → "
                           f"ok={q6.ok} reason={q6.reason} total={q6.total}；而分配器水位仍是 "
                           f"{c_after}（行数 {q6.total}）。**这个差就是仓库里现成、而 verify_chain "
                           f"从来不读的那个内部锚点**")

                # ---- Q4：删一行，号留洞，重签余下的 ----
                await session.delete(victim)
                await session.commit()
                n = await resign_all(session, baseline_secret)
                q4 = await verify_chain(session, secret=baseline_secret)
                print(f"[Q4] 删 seq={v_seq} 后重签 {n} 行（号不重排）→ " + await line("gap", q4))
                out.append(f"Q4：删一行 + 重签余下 {n} 行、seq 留洞 → ok={q4.ok} "
                           f"reason={q4.reason} broken_at={q4.broken_at}"
                           f"{'（抓得住，靠的是号不是签名）' if not q4.ok else ''}")

                # ---- Q5：删一行 + 重排序号 + 重签 ----
                rows_now = (await session.scalars(select(AuditEvent).order_by(AuditEvent.seq))).all()
                for new_i, r in enumerate(rows_now, start=1):
                    r.seq = new_i
                await session.commit()
                n = await resign_all(session, baseline_secret)
                q5 = await verify_chain(session, secret=baseline_secret)
                print(f"[Q5] 重排成 1..{n} + 重签 → " + await line("renumber + re-mac", q5))
                out.append(f"Q5：删掉那一行、把后面重排成 1..{n}（链头仍是 1）、再整链重签 → "
                           f"ok={q5.ok} reason={q5.reason}、总数 {q5.total}。"
                           f"**「删一次留痕」在这条链上是可以做到不留痕迹的**——只要动的人持有密钥")
            finally:
                await session.close()
                await engine.dispose()
    except Exception:  # noqa: BLE001
        print("实验室自己出错了（这不是产品的结论）：")
        traceback.print_exc()
        return 1
    finally:
        if started:
            with contextlib.suppress(Exception):
                hs.remove_scratch_dir(scratch)

    print("\n===== D1 结论 =====")
    for x in out:
        print("  - " + x)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
