#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""凭据矩阵复核工具（**不是 D4 的那一条退出码判据** —— 那条在 `.superpowers/d4/d4_backup_gate.py`；本表是它的凭据侧配套）。

用途：把「文档打印出来的每条登录凭据」对「一个照文档全新安装的实例」逐条试一遍，
并直接读库列出装完之后真的存在哪些账户。口令值一律不打印，只给来源与形状。
它不定义退出码判据，只出一张表 —— 那张表就是 `.superpowers/d4/D4_report.md` §2 凭据矩阵的来源（入库副本，2026-10-25）。

    python -X utf8 _d4_cred_matrix.py --repo C:\\path\\to\\checkout [--work C:\\path\\to\\work]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

SPACING = 20  # 登录端点 5/minute + 失败 5 次锁 IP 300s
SERVER_KEYS = ("DATABASE_URL", "DEFAULT_ADMIN_PASSWORD", "SECRET_KEY", "ENV", "PORT",
               "WORKERS", "LLM_PROVIDER", "EMBEDDING_PROVIDER", "SKIP_STARTUP_LOCK",
               "DEBUG", "HOST")


def out(*a):
    print(*a, flush=True)


def onboarding_rows(p: Path):
    rows, sec = [], False
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("## "):
            sec = "默认账号" in line
            continue
        if sec and line.strip().startswith("|"):
            c = [x.strip().strip("`") for x in line.strip().strip("|").split("|")]
            if len(c) >= 3 and c[1] != "用户名" and not set(c[1]) <= {"-", ":"}:
                rows.append(("docs/ONBOARDING.md 默认账号表", c[0], c[1], c[2]))
    return rows


def is_instruction_text(value: str) -> bool:
    """这一格是**指路**（「设了 X 就用 X」「<见某文件>」），不是一个可试的口令值。

    与 `tests/test_docs_have_no_literal_credentials.py` 同一条口径：真口令里没有汉字。
    不这么做的话，文档改成说明之后本工具会拿一整段中文去登录，报出一个假 FAIL。
    """
    v = (value or "").strip().strip("`*").strip()
    if not v:
        return True
    if re.search(r"[぀-ヿ一-鿿]", v):
        return True
    return any(mark in v for mark in ("<", ">", "$", "{", "见", "填", "改"))


def census(db: Path):
    """在服务被杀**之前**读，否则 -shm 是上一个进程留下的残骸，会报 disk I/O error。"""
    con = sqlite3.connect(str(db))
    try:
        return con.execute("SELECT username, role, is_active FROM users ORDER BY created_at").fetchall()
    except sqlite3.Error as exc:
        return [("读不到", type(exc).__name__, "")]
    finally:
        con.close()


def manual_rows(p: Path):
    t = p.read_text(encoding="utf-8", errors="replace")
    rows = []
    m = re.search(r"\*\*用户名\*\*:\s*`([^`]+)`.{0,200}?\*\*密码\*\*:\s*`([^`]+)`", t, re.S)
    if m:
        rows.append(("docs/USER_MANUAL.md §1 首次访问", "默认账号", m.group(1), m.group(2)))
    m2 = re.search("```json\\s*\\{\\s*\"username\":\\s*\"([^\"]+)\"\\s*,\\s*\"password\":\\s*\"([^\"]+)\"", t)
    if m2:
        rows.append(("docs/USER_MANUAL.md §2.1 登录请求体示例", "示例", m2.group(1), m2.group(2)))
    return rows


def bootstrap_row(p: Path):
    t = p.read_text(encoding="utf-8", errors="replace")
    mp = re.search(r"""demo_password\s*=\s*["']([^"']+)["']""", t)
    mu = re.search(r"""username\s*=\s*["']([A-Za-z0-9_]+)["']\s*,\s*\n\s*email""", t)
    return [("app/scripts/bootstrap.py 演示口令常量", "代码内置演示账户",
             mu.group(1) if mu else "auditor", mp.group(1))] if mp else []


def generated_row(repo: Path):
    f = repo / "data" / ".generated_admin_password"
    if not f.exists():
        return []
    v = f.read_text(encoding="utf-8", errors="replace").strip()
    return [("data/.generated_admin_password（README/DEPLOYMENT 指的文件）",
             "开发态生成", "admin", v)] if v else []


def shape(v):
    return f"len={len(v)} prefix={v[:4]!r}"


def free_port(lo, hi):
    for p in range(lo, hi):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    raise RuntimeError("无空端口")


def call(port, path, payload, token=None, timeout=60):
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
            return e.code, {"raw": raw[:120]}
    except Exception as exc:  # noqa: BLE001
        return None, {"error": type(exc).__name__}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--work", default=None)
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    repo = Path(a.repo).resolve()
    work = Path(a.work).resolve() if a.work else repo / "_d4_cred_work"
    work.mkdir(parents=True, exist_ok=True)
    py = str(repo / ".venv" / "Scripts" / "python.exe")
    if not Path(py).exists():
        py = sys.executable
    stamp = time.strftime("%Y%m%d-%H%M%S")
    db = work / f"cred_{stamp}.db"
    log = work / f"cred_{stamp}.log"
    port = free_port(18000, 18999)

    # 全新安装：一个口令环境变量都不给，让 config 走它自己的生成分支
    env = {k: v for k, v in os.environ.items() if k not in SERVER_KEYS}
    env.update({"ENV": "development", "DEBUG": "false", "WORKERS": "1", "HOST": "127.0.0.1",
                "PORT": str(port), "DATABASE_URL": f"sqlite+aiosqlite:///{db.as_posix()}",
                "LLM_PROVIDER": "mock", "EMBEDDING_PROVIDER": "hash", "PYTHONIOENCODING": "utf-8"})
    out("== 全新安装（不给任何口令/密钥环境变量）==")
    out(f"   repo={repo}  一次性库={db}  端口={port}")
    fh = log.open("wb")
    proc = subprocess.Popen([py, "-X", "utf8", "-m", "uvicorn", "app.main:app",
                             "--host", "127.0.0.1", "--port", str(port), "--workers", "1"],
                            cwd=str(repo), stdout=fh, stderr=subprocess.STDOUT, env=env)
    out(f"   本次启动的 PID = {proc.pid}")
    t0, ready = time.time(), False
    while time.time() - t0 < 300:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/_health_ping", timeout=3) as r:
                ready = r.status == 200
                if ready:
                    break
        except Exception:  # noqa: BLE001
            pass
        time.sleep(2)
    out(f"   健康检查 -> {'成' if ready else '不成'}")
    if not ready:
        proc.kill(); fh.close(); return 2

    rows = (onboarding_rows(repo / "docs" / "ONBOARDING.md")
            + manual_rows(repo / "docs" / "USER_MANUAL.md")
            + bootstrap_row(repo / "app" / "scripts" / "bootstrap.py"))
    rows = [(s, slot, u, pw) for (s, slot, u, pw) in rows if not is_instruction_text(pw)]
    out()
    out("== 先跑一轮，让 config 把开发态口令文件生成出来 ==")
    for src, slot, u, pw in rows[:1]:
        call(port, "/api/v1/auth/login", {"username": u, "password": pw})
    time.sleep(SPACING)
    rows = rows + generated_row(repo)

    out()
    out("== 凭据矩阵（值不打印）==")
    print(f"{'来源':<42} {'用户名':<10} {'结果':<6} {'HTTP':<6} 形状")
    for i, (src, slot, u, pw) in enumerate(rows):
        if i:
            time.sleep(SPACING)
        c, j = call(port, "/api/v1/auth/login", {"username": u, "password": pw})
        if c == 429:
            out("   （429 限流，等 65 秒重试一次）")
            time.sleep(65)
            c, j = call(port, "/api/v1/auth/login", {"username": u, "password": pw})
        # 错误信封里 data 可能是**列表**（422 的字段错误就是这样）：先确认它是映射再取。
        data = j.get("data") if isinstance(j, dict) else None
        ok = bool(data.get("access_token")) if isinstance(data, dict) else False
        print(f"{src:<42} {u:<10} {'PASS' if ok else 'FAIL':<6} {str(c):<6} {shape(pw)}")

    for r in census(db):
        out(f"   装完之后库里真的存在: {r[0]:<10} role={r[1]:<8} is_active={r[2]}")
    proc.kill(); proc.wait(timeout=30); fh.close()
    out(f"\n   已终止自己启动的 PID {proc.pid}")
    if not a.keep:
        # 刚 kill 掉的服务还会握着 -wal/-shm 几十到几百毫秒（本机老坑：`with sqlite3.connect`
        # 不 close、以及 WAL 侧车由后一个干净关闭去回收）。删不掉就留在一次性目录里说一声，
        # **不许把"清scratch失败"报成整趟失败** —— 表已经跑完了，退出码属于那张表。
        for _ in range(10):
            try:
                db.unlink(missing_ok=True)
                break
            except OSError:
                time.sleep(1)
        else:
            out(f"   （一次性库没删掉，留在 {db}；不影响上面的读数）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
