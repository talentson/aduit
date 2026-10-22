#!/usr/bin/env python3
"""OPERATIONS §0 的运行层证据：这台机器上"起得来"的那一条命令，真起一次、真读一次、真拆掉。

为什么用 `scripts/hush_server.py` 的 `server_session(...)` 而不是手敲 uvicorn：
它拼出来的 argv 就是文档里要写的那一条（`build_server_argv`），而生命周期是这套仓库
唯一被常驻判据覆盖过的那一份（副本库把关、白名单 env、就绪等待、拆场后**复核端口**）——
自己另写一段 Popen + kill 就是 R-H42/R-H48 那一族病的复发：手搓的拆场会留下占着端口的孤儿。

三条红线：
  * 服务连的是 `data/audit.db` 的一次性**副本**，原件家族指纹前后各取一次并当场比；
  * 端口由 `pick_free_port()` 现挑，**永不绑 :8000**（HUSH 保留端口）；
  * 一次性口令只进子进程环境，本脚本**任何一行都不许把它印出来**（R-H1），
    登录那一问只报状态码与"有没有拿到 token"。
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

REPO = Path(r"D:/工作/audit")
sys.path.insert(0, str(REPO / "scripts"))

import hush_server as hs  # noqa: E402
import httpx  # noqa: E402


def scrub(text: str) -> str:
    """把仓库绝对路径换成 `<repo>`：证据工件里不留本机路径（也不留任何口令）。"""
    return text.replace(str(REPO), "<repo>").replace(str(REPO).replace("\\", "/"), "<repo>")


def main() -> int:
    password = hs.new_admin_password()
    print(f"口令形状: 长度={len(password)}（值不打印，R-H1）")
    before = hs.db_family_fingerprint(hs.DEV_DB)
    print(f"原件库指纹（运行前）: {len(before)} 项")
    handle_port: int | None = None
    with hs.server_session(scratch_dir=hs.make_scratch_dir(f"t8-doc-{time.strftime('%Y%m%d-%H%M%S')}"),
                           admin_password=password) as handle:
        handle_port = handle.port
        print(f"argv      : {' '.join(hs.build_server_argv(port=handle.port))}")
        print(f"base_url  : {handle.base_url}")
        print(f"副本库    : {scrub(str(handle.db_path))}")
        ping = httpx.get(handle.base_url + hs.READY_PATH, timeout=20)
        print(f"{hs.READY_PATH} -> HTTP {ping.status_code} body={scrub(ping.text[:120])!r}")
        readyz = httpx.get(handle.base_url + hs.DEPENDENCIES_PATH, timeout=20)
        print(f"{hs.DEPENDENCIES_PATH} -> HTTP {readyz.status_code} body={scrub(readyz.text)[:520]!r}")
        login = httpx.post(handle.base_url + "/api/v1/auth/login",
                           json={"username": "admin", "password": password}, timeout=30)
        body = login.json() if login.headers.get("content-type", "").startswith("application/json") else {}
        data = body.get("data") or {}
        token = data.get("access_token") or data.get("token") or ""
        print(f"login(admin, 一次性 env 口令) -> HTTP {login.status_code} "
              f"token_present={bool(token)} keys={sorted(data)[:6]}")
        if token:
            me = httpx.get(handle.base_url + "/api/v1/auth/me",
                           headers={"Authorization": f"Bearer {token}"}, timeout=20)
            print(f"auth/me -> HTTP {me.status_code} body={scrub(me.text)[:200]!r}")
        print("服务端日志尾部：")
        print(scrub(hs._tail(handle.log_path, 8)))
    after = hs.db_family_fingerprint(hs.DEV_DB)
    drift = hs.fingerprint_drift(before, after)
    print(f"原件库指纹（运行后）: {'一致，无漂移' if not drift else f'!!! 漂移 {drift}'}")
    print(f"md5(原件) = {hs.file_md5(hs.DEV_DB)}")
    listeners = hs.port_listener_pids(handle_port)
    print(f"端口 {handle_port} 拆场后监听 PID: {listeners}（None = 读不到，不等于没人监听）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
