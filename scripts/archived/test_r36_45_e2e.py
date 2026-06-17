"""R36-R45 验收: 审计工作底稿端到端。"""
import asyncio
import os
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

TIMEOUT = 30.0


async def wait_for_server(base_url: str, client: httpx.AsyncClient, max_wait: int = 60) -> bool:
    for i in range(max_wait):
        try:
            r = await client.get(f"{base_url}/api/_health_ping", timeout=2.0)
            if r.status_code == 200:
                return True
        except Exception:
            pass
        await asyncio.sleep(1)
    return False


async def main():
    from app.core.config import get_settings
    print("=" * 60)
    print("R36-R45: 审计工作底稿端到端验收")
    print("=" * 60)

    settings = get_settings()
    port = settings.effective_port
    base_url = f"http://127.0.0.1:{port}"

    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    import subprocess
    proc = subprocess.Popen(
        ["python", "-m", "app.main"],
        cwd=str(Path(__file__).resolve().parent.parent),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", env=env,
    )

    import threading
    logs = []
    def _drain():
        try:
            for line in proc.stdout:
                logs.append(line.rstrip())
        except Exception:
            pass
    t = threading.Thread(target=_drain, daemon=True)
    t.start()

    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        print("[1/8] 等待服务启动...")
        if not await wait_for_server(base_url, client):
            proc.terminate()
            print(f"[FAIL]\n" + "\n".join(logs[-30:]))
            return False
        print("  ✅ 服务启动")

        r = await client.post(f"{base_url}/api/v1/auth/login",
                              json={"username": "admin", "password": "Audit@2026!"})
        if r.status_code != 200:
            proc.terminate()
            print(f"[FAIL] 登录: {r.text[:200]}")
            return False
        token = r.json()["data"]["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        print("[2/8] ✅ 登录成功")

        # 创建项目
        r = await client.post(f"{base_url}/api/v1/projects/",
                              json={"name": "R36工作底稿测试项目", "description": "测试"},
                              headers=headers)
        if r.status_code != 200:
            proc.terminate()
            print(f"[FAIL] 项目: {r.text[:300]}")
            return False
        project_id = r.json()["data"]["id"]
        print(f"[3/8] ✅ 项目创建: {project_id[:8]}")

        # 创建工作底稿
        print("[4/8] R36 创建工作底稿")
        r = await client.post(
            f"{base_url}/api/v1/workpapers/",
            json={
                "project_id": project_id,
                "title": "预算执行情况审计工作底稿",
                "objective": "检查 2024 年度预算执行情况,识别预算偏差和管理问题",
                "procedures": ["审前准备", "资料收集", "抽样审计", "穿行测试", "分析性复核"],
                "findings": [
                    {"issue": "超概算", "severity": "high", "amount": 1000000, "regulation_basis": "《政府投资条例》"},
                    {"issue": "往来款长期挂账", "severity": "medium", "amount": 500000},
                ],
                "conclusion": "本次审计识别 2 个问题,需整改。",
            },
            headers=headers,
        )
        if r.status_code != 200:
            proc.terminate()
            print(f"[FAIL] create: {r.status_code} {r.text[:500]}")
            return False
        wp = r.json()["data"]
        wp_id = wp["id"]
        print(f"  ✅ 创建成功: id={wp_id[:8]} status={wp.get('status')} "
              f"procedures={len(wp.get('procedures', []))} findings={len(wp.get('findings', []))}")
        if not wp.get("content"):
            proc.terminate()
            print(f"[FAIL] content 为空")
            return False
        if "预算执行情况" not in wp.get("content", ""):
            proc.terminate()
            print(f"[FAIL] content 不正确: {wp['content'][:200]}")
            return False
        print(f"  📄 content size: {wp.get('byte_size')} bytes")

        # 列出工作底稿
        print("[5/8] R37 列出工作底稿")
        r = await client.get(
            f"{base_url}/api/v1/workpapers/?project_id={project_id}",
            headers=headers,
        )
        if r.status_code != 200:
            proc.terminate()
            print(f"[FAIL] list: {r.text[:200]}")
            return False
        items = r.json()["data"]["items"]
        print(f"  ✅ list OK: total={r.json()['data']['total']} items={len(items)}")

        # 提交审核
        print("[6/8] R40 提交审核 + 通过")
        r = await client.post(f"{base_url}/api/v1/workpapers/{wp_id}/submit", headers=headers)
        if r.status_code != 200:
            proc.terminate()
            print(f"[FAIL] submit: {r.text[:200]}")
            return False
        print(f"  ✅ submit OK: status={r.json()['data']['status']}")

        r = await client.post(
            f"{base_url}/api/v1/workpapers/{wp_id}/approve",
            json={"note": "审核通过,资料完整"},
            headers=headers,
        )
        if r.status_code != 200:
            proc.terminate()
            print(f"[FAIL] approve: {r.text[:200]}")
            return False
        print(f"  ✅ approve OK: status={r.json()['data']['status']} "
              f"reviewer={r.json()['data']['reviewed_by'][:8]}")

        # 关联证据
        print("[7/8] R42 关联证据")
        # 先创建证据
        r = await client.post(
            f"{base_url}/api/v1/projects/{project_id}/evidences",
            json={"issue": "R36测试证据", "amount": 100.0, "regulation_basis": "测试依据"},
            headers=headers,
        )
        if r.status_code != 200:
            proc.terminate()
            print(f"[FAIL] evidence: {r.text[:200]}")
            return False
        ev_id = r.json()["data"]["id"]
        print(f"  📝 证据创建: {ev_id[:8]}")

        r = await client.post(
            f"{base_url}/api/v1/workpapers/{wp_id}/evidences",
            json={"evidence_id": ev_id},
            headers=headers,
        )
        if r.status_code != 200:
            proc.terminate()
            print(f"[FAIL] link: {r.text[:200]}")
            return False
        print(f"  ✅ link OK: link_id={r.json()['data']['link_id'][:8]}")

        # 验证 evidence 列表
        r = await client.get(f"{base_url}/api/v1/workpapers/{wp_id}/evidences", headers=headers)
        if r.status_code != 200:
            proc.terminate()
            print(f"[FAIL] ev list: {r.text[:200]}")
            return False
        ev_data = r.json()["data"]
        print(f"  📋 关联证据: total={ev_data['total']}")

        # 归档
        print("[8/8] R45 归档")
        r = await client.post(f"{base_url}/api/v1/workpapers/{wp_id}/archive", headers=headers)
        if r.status_code != 200:
            proc.terminate()
            print(f"[FAIL] archive: {r.text[:200]}")
            return False
        print(f"  ✅ archive OK: status={r.json()['data']['status']}")

    proc.terminate()
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()

    print("\n" + "=" * 60)
    print("R36-R45: 工作底稿端到端验收全部通过 ✅")
    print("=" * 60)
    return True


if __name__ == "__main__":
    ok = asyncio.run(main())
    sys.exit(0 if ok else 1)
