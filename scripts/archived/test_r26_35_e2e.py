"""R26-R35 验收: AI 分析端到端 + 工作台 + 批量 + 工作底稿草稿。"""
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
    print("R26-R35: AI 分析端到端验收")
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
        print("[1/7] 等待服务启动...")
        if not await wait_for_server(base_url, client):
            proc.terminate()
            print(f"[FAIL] 服务启动失败:\n" + "\n".join(logs[-30:]))
            return False
        print("  ✅ 服务启动")

        # 登录
        r = await client.post(f"{base_url}/api/v1/auth/login",
                              json={"username": "admin", "password": "Audit@2026!"})
        if r.status_code != 200:
            proc.terminate()
            print(f"[FAIL] 登录失败: {r.text[:200]}")
            return False
        token = r.json()["data"]["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        print("[2/7] ✅ 登录成功")

        # 创建测试项目
        print("[3/7] 创建测试项目")
        r = await client.post(f"{base_url}/api/v1/projects/",
                              json={"name": "R26端到端测试项目", "description": "测试"},
                              headers=headers)
        if r.status_code != 200:
            proc.terminate()
            print(f"[FAIL] 项目创建失败: {r.text[:300]}")
            return False
        project_id = r.json()["data"]["id"]
        print(f"  ✅ 项目创建成功: {project_id[:8]}")

        # R26: AI 分析工作台
        print("[4/7] R26 AI 分析工作台 (分析 + 知识库 + 落证据)")
        test_doc = """
        某高速公路建设项目,实际支出严重超概算3000万元。
        部分工程变更未按规定审批,事后补签签证。
        存在大额现金支付500万元,挪用专项资金用于工资发放。
        往来款长期挂账,部分坏账未核销。
        """
        r = await client.post(
            f"{base_url}/api/v1/analysis/workbench",
            json={
                "document_text": test_doc,
                "project_id": project_id,
                "auto_create_evidence": True,
                "knowledge_top_k": 2,
            },
            headers=headers,
        )
        if r.status_code != 200:
            proc.terminate()
            print(f"[FAIL] workbench 失败: {r.status_code} {r.text[:500]}")
            return False
        data = r.json()["data"]
        analyze = data.get("analyze", {})
        issues = data.get("issues", [])
        evidences = data.get("evidences_created", [])
        print(f"  ✅ workbench OK: source={analyze.get('source')} "
              f"risk={analyze.get('risk_level')} "
              f"total_issues={analyze.get('total_issues')} "
              f"high={analyze.get('high_severity_count')}")
        if not issues:
            proc.terminate()
            print(f"[FAIL] workbench 未返回 issues")
            return False
        first = issues[0]
        refs = first.get("knowledge_refs", {})
        print(f"  📚 知识库引用: regs={len(refs.get('regulations', []))} "
              f"cases={len(refs.get('cases', []))} "
              f"methods={len(refs.get('methods', []))}")
        print(f"  📝 证据已创建: {len(evidences)} 条")
        if evidences:
            print(f"     首条: {evidences[0].get('issue', '')[:30]} status={evidences[0].get('status')}")

        # R31: 批量分析
        print("[5/7] R31 批量分析")
        r = await client.post(
            f"{base_url}/api/v1/analysis/batch",
            json={
                "documents": [
                    {"name": "doc1.txt", "text": "存在超概算1000万元的工程支出,未公开招标,化整为零规避招标。"},
                    {"name": "doc2.txt", "text": "白条入账,大额现金支付,往来款长期挂账。"},
                    {"name": "doc3.txt", "text": "未发现明显问题,所有审批程序合规。"},
                ],
                "project_id": project_id,
            },
            headers=headers,
        )
        if r.status_code != 200:
            proc.terminate()
            print(f"[FAIL] batch 失败: {r.status_code} {r.text[:500]}")
            return False
        batch = r.json()["data"]
        print(f"  ✅ batch OK: total={batch.get('total_documents')} "
              f"success={batch.get('success')} failed={batch.get('failed')} "
              f"total_issues={batch.get('total_issues')}")

        # R32: 工作底稿草稿
        print("[6/7] R32 工作底稿草稿")
        r = await client.post(
            f"{base_url}/api/v1/analysis/workpaper-draft",
            json={
                "project_name": "R26端到端测试项目",
                "project_period": "2024年度",
                "audit_objective": "测试 AI 端到端工作流",
                "issues": issues[:3] if issues else [],
                "procedures": ["抽样审计", "分析性复核", "穿行测试"],
            },
            headers=headers,
        )
        if r.status_code != 200:
            proc.terminate()
            print(f"[FAIL] workpaper-draft 失败: {r.status_code} {r.text[:500]}")
            return False
        wp = r.json()["data"]
        content = wp.get("content", "")
        if not content or "# 审计工作底稿" not in content:
            proc.terminate()
            print(f"[FAIL] workpaper 内容异常: {content[:200]}")
            return False
        print(f"  ✅ workpaper-draft OK: size={wp.get('byte_size')} "
              f"issues={wp.get('issues_count')} "
              f"llm_used={wp.get('llm_conclusion_used')}")

        # 验证证据落库
        print("[7/7] 验证证据落库")
        r = await client.get(
            f"{base_url}/api/v1/projects/{project_id}/evidences",
            headers=headers,
        )
        if r.status_code != 200:
            proc.terminate()
            print(f"[FAIL] 证据列表失败: {r.text[:200]}")
            return False
        ev_data = r.json()["data"]
        ev_items = ev_data.get("items", [])
        print(f"  ✅ 证据列表: total={ev_data.get('total')} items={len(ev_items)}")

    proc.terminate()
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()

    print("\n" + "=" * 60)
    print("R26-R35: 端到端验收全部通过 ✅")
    print("=" * 60)
    return True


if __name__ == "__main__":
    ok = asyncio.run(main())
    sys.exit(0 if ok else 1)
