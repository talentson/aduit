#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""D4 门禁：本仓给出的备份程序，能不能备出一个**正在提供服务**的库。

判据（一句话）
    对一个**正在提供服务的实例**执行本仓给出的数据库备份程序，把产物恢复到一个空目录之后，
    必须同时满足：(1) 关键表逐表行数与源库（含 WAL 的权威读数）相等；
    (2) 应用能在恢复件上启动、健康检查通过、admin 能登录；
    (3) 本仓真正的校验器 `scripts/verify_audit_chain.py`（内部即 `chain_audit.verify_chain`）
        在恢复件上给出 **exit 0 = 链完整且有留痕**（exit 3「表是空的」按判据算失败：
        刚做完备份的审计库不可能是空的）。

退出码
    0 = GREEN（三条全过）
    1 = RED（任一条不过 —— 今天就是这个状态）
    2 = 跑不起来 / 前置缺失（**不算绿**）

用法
    python -X utf8 _scratch_d4_gate.py --repo C:\\path\\to\\checkout [--work C:\\path\\to\\work]
    python -X utf8 _scratch_d4_gate.py --repo ... --control     # 对照组：证明本判据可以变绿

为什么这条判据改不动口
    * 默认 `--method script` 就是去调用**仓库里那个备份脚本本身**（`scripts/backup_db.py`）。
      谁把它修对（在线备份 / `VACUUM INTO` / 备份前 checkpoint），这条判据自己就会变绿；
      把文档里的措辞改一改不会让它变绿，因为它读的是恢复出来的行数与校验器的退出码。
    * `--control` 不是"绕开判据"，而是同一台机器上换一种**在线备份的正确做法**（sqlite3 官方
      backup API），在应用照常服务的前提下取快照 -> 恢复 -> 同一组三条判据。它今天就是绿的，
      用来证明上面那三条确实可以同时对正在服务的实例成立，本脚本也不是恒红。
    * 本脚本从不打印口令与密钥：admin 口令与 SECRET_KEY 都是本次现场生成的临时值，
      只经进程环境传给子进程。
    * 只在 `--work` 指定的一次性目录里写；`--repo` 指向被 md5 钉住的开发库所在目录时直接拒跑。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

PINNED_DEV_DB_MD5 = "e3bc3f69e50025fdcd4ce927bd4cdc18"
TABLES = ("users", "projects", "evidences", "audit_events", "audit_seq_counter")
SERVER_KEYS = ("DATABASE_URL", "DEFAULT_ADMIN_PASSWORD", "SECRET_KEY", "ENV", "PORT",
               "WORKERS", "LLM_PROVIDER", "EMBEDDING_PROVIDER", "SKIP_STARTUP_LOCK",
               "DEBUG", "HOST")


def out(*a):
    print(*a, flush=True)


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for c in iter(lambda: f.read(4 << 20), b""):
            h.update(c)
    return h.hexdigest()


def counts(db: Path):
    """经普通连接读 = 主库 + WAL 的**权威**行数（这正是备份只拷主库文件时会漏的那部分）。"""
    if not db.exists():
        return None
    con = sqlite3.connect(str(db))
    try:
        r = {}
        for t in TABLES:
            try:
                r[t] = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            except sqlite3.Error as exc:
                r[t] = f"ERR({type(exc).__name__})"
        return r
    finally:
        con.close()


def sidecars(db: Path) -> str:
    parts = []
    for suf in ("", "-wal", "-shm"):
        q = Path(str(db) + suf)
        parts.append(f"{q.name}={'ABSENT' if not q.exists() else q.stat().st_size}")
    return "  ".join(parts)


def free_port(lo=18000, hi=18999):
    for p in range(lo, hi):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    raise RuntimeError("18000-18999 没有空闲端口")


def pick_python(repo: Path) -> str:
    for cand in (repo / ".venv" / "Scripts" / "python.exe", repo / "venv" / "Scripts" / "python.exe"):
        if cand.exists():
            return str(cand)
    return sys.executable


def base_env(db: Path, port: int, secret: str, admin_pw: str):
    env = {k: v for k, v in os.environ.items() if k not in SERVER_KEYS}
    env.update({"ENV": "development", "DEBUG": "false", "WORKERS": "1", "HOST": "127.0.0.1",
                "PORT": str(port), "DATABASE_URL": f"sqlite+aiosqlite:///{db.as_posix()}",
                "LLM_PROVIDER": "mock", "EMBEDDING_PROVIDER": "hash",
                "PYTHONIOENCODING": "utf-8", "SECRET_KEY": secret,
                "DEFAULT_ADMIN_PASSWORD": admin_pw})
    return env


def spawn(repo: Path, py: str, db: Path, port: int, secret: str, admin_pw: str, log: Path):
    fh = log.open("wb")
    proc = subprocess.Popen([py, "-X", "utf8", "-m", "uvicorn", "app.main:app",
                             "--host", "127.0.0.1", "--port", str(port), "--workers", "1"],
                            cwd=str(repo), stdout=fh, stderr=subprocess.STDOUT,
                            env=base_env(db, port, secret, admin_pw))
    return proc, fh


def wait_ready(port: int, proc, timeout=300):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if proc.poll() is not None:
            return False, f"进程已退出 rc={proc.returncode}"
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/_health_ping", timeout=3) as r:
                if r.status == 200:
                    return True, f"{time.time() - t0:.1f}s"
        except Exception:  # noqa: BLE001
            pass
        time.sleep(1.5)
    return False, f"超时 {timeout}s"


def call(port, path, payload, token=None, timeout=120):
    body = json.dumps(payload).encode()
    h = {"Content-Type": "application/json"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=body, headers=h, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw)
        except Exception:  # noqa: BLE001
            return e.code, {"raw": raw[:160]}
    except Exception as exc:  # noqa: BLE001
        return None, {"error": f"{type(exc).__name__}: {exc}"}


def make_admin_token(port, admin_pw):
    c, j = call(port, "/api/v1/auth/login", {"username": "admin", "password": admin_pw})
    tok = (j.get("data") or {}).get("access_token") if isinstance(j, dict) else None
    out(f"   admin 登录 -> HTTP {c} {'成' if tok else '不成'}")
    return tok


def seed_workload(port, token):
    """造出**只有正在运行的应用才会造出来**的数据：项目、证据、以及链上的留痕。"""
    c, j = call(port, "/api/v1/projects/",
                {"name": "D4 门禁备份验证项目 2026 年度专项资金审计",
                 "description": "本行由门禁脚本写入，用于量备份少备了多少"}, token)
    pid = (j.get("data") or {}).get("id") if isinstance(j, dict) else None
    pid = pid or ""
    ok = 0
    for i in range(8):
        cc, _ = call(port, f"/api/v1/projects/{pid}/evidences", {
            "issue": f"D4 门禁证据第 {i} 条：化整为零规避公开招标，拆成 {i + 1} 个标段",
            "regulation_basis": "《中华人民共和国招标投标法》第三条",
            "amount": 250000 + i}, token)
        if cc in (200, 201):
            ok += 1
    out(f"   POST /api/v1/projects/ -> HTTP {c}；POST evidences -> 成功 {ok}/8")
    return pid


def do_backup(method: str, repo: Path, py: str, live_db: Path, dest: Path, port, token, pid):
    """产出（备份件路径, 原始命令, 读数）。"""
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    if method == "script":
        argv = [py, "-X", "utf8", "scripts/backup_db.py", "--src", str(live_db),
                "--dest", str(dest), "--no-compress"]
        r = subprocess.run(argv, cwd=str(repo), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=600)
        produced = sorted(dest.glob("audit_*.db*"))
        out(f"   命令: {' '.join(argv[2:])}")
        out(f"   rc={r.returncode} stdout={(r.stdout or '').strip()!r} "
            f"stderr={(r.stderr or '').strip()[:160]!r}")
        out(f"   产出 = {[p.name for p in produced]}")
        if not produced:
            return None, argv, "备份脚本没有产出任何文件"
        return produced[-1], argv, None
    if method in ("backupapi", "vacuum"):
        snap = dest / (live_db.stem + "_online.db")
        if method == "backupapi":
            src = sqlite3.connect(str(live_db))
            dst = sqlite3.connect(str(snap))
            try:
                src.backup(dst)
            finally:
                dst.close(); src.close()
            cmd = f"sqlite3.Connection.backup()  # 源={live_db} 目标={snap}"
        else:
            con = sqlite3.connect(str(live_db))
            try:
                con.execute("VACUUM INTO ?", (str(snap),))
                con.commit()
            finally:
                con.close()
            cmd = f"sqlite3: VACUUM INTO '{snap}'"
        out(f"   命令: {cmd}")
        return snap, cmd.split(), None
    if method == "copy":
        snap = dest / (live_db.stem + "_copy.db")
        shutil.copy2(live_db, snap)
        out(f"   命令: shutil.copy2({live_db} -> {snap})  # 只拷主库文件，等于 USER_MANUAL §11.1 那句话的字面做法")
        return snap, ["copy"], None
    return None, [method], f"未知 --method {method}"


def restore_into(snap: Path, label: str):
    rdir = snap.parent.parent / f"restored_{label}"
    if rdir.exists():
        shutil.rmtree(rdir)
    rdir.mkdir(parents=True)
    rdb = rdir / "audit.db"
    shutil.copy2(snap, rdb)
    return rdb, rdir


def verify_cli(repo: Path, py: str, db: Path, secret: str, admin_pw: str, label: str):
    env = base_env(db, free_port(18900, 18999), secret, admin_pw)
    r = subprocess.run([py, "-X", "utf8", "scripts/verify_audit_chain.py", "--json"],
                       cwd=str(repo), env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=300)
    payload = None
    for line in (r.stdout or "").splitlines():
        s = line.strip()
        if s.startswith("{"):
            try:
                payload = json.loads(s)
            except Exception:  # noqa: BLE001
                pass
    out(f"   [{label}] verify_audit_chain.py exit={r.returncode} "
        f"{json.dumps(payload, ensure_ascii=False) if payload else (r.stdout or r.stderr or '')[-260:]}")
    return r.returncode, payload


def main() -> int:
    ap = argparse.ArgumentParser(description="D4 备份保真度门禁")
    ap.add_argument("--repo", required=True, help="可运行本应用的一个检出（建议一次性副本）")
    ap.add_argument("--work", default=None, help="一次性工作目录，默认 <repo>/_d4_gate_work")
    ap.add_argument("--method", default="script", choices=("script", "backupapi", "vacuum", "copy"),
                    help="备份做法。默认 script = 调仓库自己的 scripts/backup_db.py")
    ap.add_argument("--control", action="store_true",
                    help="对照组：改用 SQLite 官方在线备份（backup API），证明本判据可以变绿")
    ap.add_argument("--keep", action="store_true", help="保留一次性目录")
    args = ap.parse_args()

    method = "backupapi" if args.control else args.method

    repo = Path(args.repo).resolve()
    if not (repo / "app" / "main.py").exists():
        out(f"[用法错误] {repo} 不是可运行本应用的检出（缺 app/main.py）")
        return 2
    live_default = repo / "data" / "audit.db"
    if live_default.exists() and hashlib.md5(live_default.read_bytes()).hexdigest() == PINNED_DEV_DB_MD5:
        out("[用法错误] 拒绝运行：--repo 指向被 md5 钉住的那个开发库所在目录。请对一次性副本运行。")
        return 2
    py = pick_python(repo)
    backup_script = repo / "scripts" / "backup_db.py"
    if method == "script" and not backup_script.exists():
        out(f"[用法错误] {backup_script} 不存在 —— 默认判据就是量这个脚本，缺它就没法量。")
        return 2

    work = Path(args.work).resolve() if args.work else (repo / "_d4_gate_work")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    run_dir = work / f"run_{method}_{stamp}"
    if run_dir.exists():
        shutil.rmtree(run_dir)
    (run_dir / "db").mkdir(parents=True)
    live_db = run_dir / "db" / "audit.db"
    secret = secrets.token_urlsafe(32)
    admin_pw = "D4gate-" + secrets.token_urlsafe(12) + "#aA1"
    port = free_port(18000, 18999)

    out("=" * 72)
    out("D4 门禁：对**正在提供服务**的实例做本仓给出的备份，恢复之后还剩多少")
    out("=" * 72)
    out(f"   备份做法 method = {method}"
        + ("   ← 对照组（SQLite 官方在线备份 API）" if args.control else "   ← 仓库自带的备份脚本"))
    out(f"   repo   = {repo}")
    out(f"   python = {py}")
    out(f"   源库   = {live_db}")
    out(f"   工作目录 = {run_dir}")
    out("   （admin 口令与 SECRET_KEY 均为本次现场生成的临时值，只经进程环境传递，不打印）")

    proc, fh = spawn(repo, py, live_db, port, secret, admin_pw, run_dir / "server.log")
    out(f"   门禁自己启动的服务 PID = {proc.pid}  端口 = {port}")
    ok, note = wait_ready(port, proc)
    out(f"   健康检查 /api/_health_ping -> {'成' if ok else '不成'}（{note}）")
    if not ok:
        proc.kill(); fh.close()
        out("   服务日志尾部：")
        for line in (run_dir / "server.log").read_text(encoding="utf-8", errors="replace").splitlines()[-12:]:
            out(f"     {line}")
        return 2

    tok = make_admin_token(port, admin_pw)
    if not tok:
        proc.kill(); fh.close(); return 2
    pid = seed_workload(port, tok)
    time.sleep(1.0)
    live = counts(live_db)
    out(f"   备份前源库（含 WAL 的权威读数）行数 = {json.dumps(live, ensure_ascii=False)}")
    out(f"   源库侧车 = {sidecars(live_db)}")

    out()
    out(">> 第 1 步：对**仍在服务**的实例执行备份（全程不关应用、不调 checkpoint）")
    snap, argv, err = do_backup(method, repo, py, live_db, run_dir / "backup", port, tok, pid)
    if snap is None:
        proc.kill(); fh.close()
        out(f"   [失败] {err}")
        return 1
    out(f"   备份件 = {snap.name} 大小={snap.stat().st_size}  "
        f"源主库大小={live_db.stat().st_size}  源 WAL 大小="
        f"{(Path(str(live_db) + '-wal')).stat().st_size if Path(str(live_db) + '-wal').exists() else 0}")

    out()
    out(">> 第 2 步：恢复到一个**空目录**（仓库没有针对 SQLite 的恢复程序，这里只能做文件级还原）")
    rdb, rdir = restore_into(snap, method)
    out(f"   恢复目录 = {rdir}")
    after_live = counts(live_db)
    got = counts(rdb)
    out(f"   (1) 源（此刻）= {json.dumps(after_live, ensure_ascii=False)}")
    out(f"       恢复件   = {json.dumps(got, ensure_ascii=False)}")
    if after_live != live:
        out("       [注意] 源库在这期间又变了，行数差不能全算备份的账 —— 判据仍按恢复件 vs live 取严格")
    diff = {}
    for k in TABLES:
        a, b = live.get(k), got.get(k)
        if isinstance(a, int) and isinstance(b, int) and a != b:
            diff[k] = a - b
    counts_ok = (diff == {} and got == live)
    out(f"       逐表丢失 = {json.dumps(diff, ensure_ascii=False)}  -> 行数相等={counts_ok}")
    out(f"       sha256 备份件={sha256(snap)[:16]} 源主库={sha256(live_db)[:16]} "
        f"相同={sha256(snap) == sha256(live_db)}")

    out()
    out(">> 第 3 步：仓库里真正的校验器对**没被任何应用碰过**的那份恢复件的判决")
    rdb, rdir = restore_into(snap, "verify")
    out(f"   恢复目录（判据 3 专用，保持原样）= {rdir}")
    exit_code, payload = verify_cli(repo, py, rdb, secret, admin_pw, "恢复件 / 密钥随装就位")
    chain_ok = exit_code == 0
    total = (payload or {}).get("total")
    out(f"   (3) 校验器 exit={exit_code} 判决 ok={(payload or {}).get('ok')} "
        f"total={total} empty={(payload or {}).get('empty')} reason={(payload or {}).get('reason')}")
    out("       （口径：0=链完整且有留痕；1=断链；2=验不了；3=空表，没有轨迹可验 —— 判据只认 0）")
    out("       附带信息：同一份恢复件换一把密钥会判成什么（链的可验性同时依赖密钥，"
        "而仓库给出的备份程序只备那个 .db 文件）")
    verify_cli(repo, py, rdb, secrets.token_urlsafe(32), admin_pw, "恢复件 / 换一把密钥")

    out()
    out(">> 第 4 步：应用能不能跑在恢复件上（另取一份恢复件，避免上一步之后又被写脏）")
    bdb, bdir = restore_into(snap, "boot")
    out(f"   恢复目录（判据 2 专用）= {bdir}")
    rport = free_port(18000, 18999)
    rproc, rfh = spawn(repo, py, bdb, rport, secret, admin_pw, run_dir / "restored_server.log")
    out(f"   恢复件实例 PID = {rproc.pid} 端口 = {rport}")
    rok, rnote = wait_ready(rport, rproc)
    out(f"   (2) 健康检查 -> {'成' if rok else '不成'}（{rnote}）")
    boot_ok = rok
    if rok:
        rtok = make_admin_token(rport, admin_pw)
        if rtok:
            c3, v3 = call(rport, "/api/v1/audit-events/verify", {}, rtok)
            out(f"       在恢复件上登录成功；HTTP POST /api/v1/audit-events/verify -> {c3} "
                f"{json.dumps(v3, ensure_ascii=False)[:300]}")
            c4, v4 = call(rport, "/api/v1/projects/",
                          {"name": "D4 门禁：恢复件续写项目", "description": "恢复之后还能不能继续写"}, rtok)
            out(f"       在恢复件上继续写项目 -> HTTP {c4}")
    if not rok:
        tail = (run_dir / "restored_server.log").read_text(encoding="utf-8", errors="replace").splitlines()
        for line in tail[-10:]:
            out(f"     {line}")
    rproc.kill(); rfh.close()

    proc.kill(); proc.wait(timeout=60); fh.close()
    out(f"   已终止自己启动的源实例 PID {proc.pid}；恢复件实例 PID {rproc.pid} 已终止")

    red = not (counts_ok and boot_ok and chain_ok)
    out()
    out("=" * 72)
    out("判据汇总")
    out(f"   (1) 行数逐表相等        : {'过' if counts_ok else '不过'}  丢了 {json.dumps(diff, ensure_ascii=False)}")
    out(f"   (2) 应用能在恢复件上启动: {'过' if boot_ok else '不过'}")
    out(f"   (3) 链校验器 exit 0     : {'过' if chain_ok else '不过'}  (exit={exit_code}, total={total})")
    out(f"   判据 = {'RED' if red else 'GREEN'}   退出码 = {1 if red else 0}")
    if not args.keep:
        shutil.rmtree(run_dir, ignore_errors=True)
    else:
        out(f"   一次性目录保留在 {run_dir}")
    return 1 if red else 0


if __name__ == "__main__":
    sys.exit(main())
