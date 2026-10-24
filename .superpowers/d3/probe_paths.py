"""一次性探针：从**跑起来的产品**问 openapi 里到底有哪些路径，而不是我自己猜前缀。

D3 实验室第一版把六个路径都当已知写死，openapi 核对又拿到空 → 等于"我没核上"却继续跑。
这条探针把这件事变成读数。跑完就可以删（它不产生结论，只产生坐标）。
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO), str(REPO / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import contextlib  # noqa: E402

import httpx  # noqa: E402
import hush_server as hs  # noqa: E402


def main() -> int:
    scratch = hs.make_scratch_dir("d3probe-" + time.strftime("%Y%m%d-%H%M%S"))
    pw = hs.new_admin_password()
    started = False
    try:
        with hs.server_session(scratch_dir=scratch, admin_password=pw) as handle:
            started = True
            base = handle.base_url
            r = httpx.post(f"{base}/api/v1/auth/login",
                           json={"username": "admin", "password": pw}, timeout=30)
            tok = ((r.json().get("data") or {}).get("access_token"))
            for cand in ("/openapi.json", "/api/v1/openapi.json", "/api/openapi.json", "/docs"):
                g = httpx.get(f"{base}{cand}", timeout=30)
                ok = g.status_code == 200
                shape = ""
                if ok and cand.endswith("json"):
                    try:
                        j = g.json()
                        shape = f"paths={len(j.get('paths', {}))}"
                    except Exception as e:  # noqa: BLE001
                        shape = f"非 JSON：{type(e).__name__}"
                print(f"{cand:26} HTTP {g.status_code} {shape}")
                if ok and cand.endswith("openapi.json") and shape.startswith("paths=") \
                        and int(shape[6:]) > 0:
                    import json as _json  # noqa: PLC0415
                    paths = sorted(_json.loads(g.text).get("paths", {}))
                    print(f"    可用 openapi 地址 = {cand}（{len(paths)} 条路径）")
                    for key in ("profile", "data-collection", "dashboard/summary",
                                "projects", "reports"):
                        hit = [p for p in paths if key in p]
                        print(f"    含 {key!r} 的路径 {len(hit)} 条：{hit[:6]}")
                    return 0
            print("四个候选 openapi 地址都没给出可用路径表 ⇒ D3 实验室不许靠猜路径出结论")
            return 1
    finally:
        if started:
            with contextlib.suppress(Exception):
                hs.remove_scratch_dir(scratch, timeout_s=60)


if __name__ == "__main__":
    sys.exit(main())
