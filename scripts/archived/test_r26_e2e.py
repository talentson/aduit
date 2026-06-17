"""R26 验收: 端到端集成测试 - 启动 + 登录 + 知识库 + AI 分析。

测试范围:
  - 服务启动 (lifespan)
  - 登录认证
  - 知识库游标分页
  - AI 分析(规则引擎降级)
  - 报告生成
"""
import asyncio
import os
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

TIMEOUT = 30.0


async def wait_for_server(base_url: str, client: httpx.AsyncClient, max_wait: int = 60) -> bool:
    """等待服务启动。"""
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
    print("R26: AI 分析端到端验收")
    print("=" * 60)

    settings = get_settings()
    port = settings.effective_port
    base_url = f"http://127.0.0.1:{port}"
    print(f"\n[1/8] 准备启动服务 (端口 {port})")

    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    import subprocess
    proc = subprocess.Popen(
        ["python", "-m", "app.main"],
        cwd=str(Path(__file__).resolve().parent.parent),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )

    # 收集日志线程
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
        # 等待启动
        print("[2/8] 等待服务启动...")
        started = await wait_for_server(base_url, client)
        if not started:
            proc.terminate()
            print(f"[FAIL] 服务启动失败,日志:\n" + "\n".join(logs[-30:]))
            return False
        print("  ✅ 服务已启动")

        # 登录
        print("[3/8] 登录测试")
        login_data = {"username": "admin", "password": "Audit@2026!"}
        r = await client.post(f"{base_url}/api/v1/auth/login", json=login_data)
        if r.status_code != 200:
            print(f"  [FAIL] 登录失败: {r.status_code} {r.text[:200]}")
            proc.terminate()
            return False
        token = r.json().get("data", {}).get("access_token")
        if not token:
            print(f"  [FAIL] 未获取到 token: {r.json()}")
            proc.terminate()
            return False
        print(f"  ✅ 登录成功, token 长度 {len(token)}")
        headers = {"Authorization": f"Bearer {token}"}

        # 知识库游标分页
        print("[4/8] 知识库游标分页 (R25 修复验证)")
        r = await client.get(f"{base_url}/api/v1/knowledge/list-cursor?limit=5", headers=headers)
        if r.status_code != 200:
            print(f"  [FAIL] list-cursor 失败: {r.status_code} {r.text[:300]}")
            proc.terminate()
            return False
        data = r.json().get("data", {})
        items = data.get("items", [])
        if not items:
            print(f"  [FAIL] list-cursor 返回空")
            proc.terminate()
            return False
        first = items[0]
        if not first.get("title"):
            print(f"  [FAIL] 第一项 title 为空: {first}")
            proc.terminate()
            return False
        print(f"  ✅ list-cursor OK: total={data.get('total')} items={len(items)} first_title={first.get('title', '')[:30]!r}")

        # 知识库搜索
        print("[5/8] 知识库搜索")
        r = await client.get(f"{base_url}/api/v1/knowledge/regulations?keyword=审计&top_k=5", headers=headers)
        if r.status_code != 200:
            print(f"  [FAIL] 搜索失败: {r.status_code} {r.text[:300]}")
            proc.terminate()
            return False
        results = r.json().get("data", {}).get("results", [])
        print(f"  ✅ 搜索 OK: results={len(results)}")

        # AI 对话(降级)
        print("[6/8] AI 对话测试(规则引擎降级)")
        r = await client.post(
            f"{base_url}/api/v1/analysis/chat",
            json={"message": "你好,这是一个超概算的项目"},
            headers=headers,
        )
        if r.status_code != 200:
            print(f"  [FAIL] chat 失败: {r.status_code} {r.text[:300]}")
            proc.terminate()
            return False
        content = r.json().get("data", {}).get("content", "")
        print(f"  ✅ chat OK: content_len={len(content)}")

        # AI 分析(降级到规则引擎)
        print("[7/8] AI 文档分析(规则引擎)")
        test_doc = """
        某高速公路建设项目,实际支出严重超概算。
        部分工程变更未按规定审批,事后补签签证。
        存在大额现金支付300万元,挪用专项资金。
        """
        r = await client.post(
            f"{base_url}/api/v1/analysis/analyze",
            json={"document_text": test_doc, "verify_regulations": False},
            headers=headers,
        )
        if r.status_code != 200:
            print(f"  [FAIL] analyze 失败: {r.status_code} {r.text[:300]}")
            proc.terminate()
            return False
        result = r.json().get("data", {})
        issues = result.get("issues", [])
        if not issues:
            print(f"  [WARN] analyze 返回 0 个问题")
        else:
            print(f"  ✅ analyze OK: total_issues={result.get('total_issues')}, "
                  f"high={result.get('high_severity_count')}, "
                  f"medium={result.get('medium_severity_count')}, "
                  f"source={result.get('source')}")

        # 报告生成
        print("[8/8] 报告生成 (R10 灵活渲染)")
        r = await client.post(
            f"{base_url}/api/v1/reports/render",
            json={
                "project_name": "测试项目",
                "issues": [
                    {"issue": "超概算", "severity": "high", "amount": 1000000, "category": "工程审计"},
                    {"issue": "未公开招标", "severity": "high", "amount": 500000, "category": "政府采购"},
                ],
                "format": "markdown",
            },
            headers=headers,
        )
        if r.status_code != 200:
            print(f"  [FAIL] report 失败: {r.status_code} {r.text[:300]}")
            proc.terminate()
            return False
        report = r.json().get("data", {})
        if not report.get("content"):
            print(f"  [FAIL] report content 为空")
            proc.terminate()
            return False
        print(f"  ✅ report OK: format={report.get('format')} "
              f"issues_count={report.get('issues_count')} "
              f"size={report.get('byte_size')}")

    # 关闭服务
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()

    print("\n" + "=" * 60)
    print("R26: 端到端验收全部通过 ✅")
    print("=" * 60)
    return True


if __name__ == "__main__":
    ok = asyncio.run(main())
    sys.exit(0 if ok else 1)
