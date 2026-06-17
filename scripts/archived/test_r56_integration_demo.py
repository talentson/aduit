"""R56: 全链路集成演示 - 端到端完整审计工作流。

演示完整闭环:
  1. 启动服务 / 健康检查
  2. 管理员登录
  3. 创建项目
  4. 上传/分析文档 (AI 工作台)
  5. 知识库检索 (法规/案例/方法)
  6. 创建证据 (来自分析结果)
  7. 创建工作底稿
  8. 提交审核 → 通过
  9. 关联证据
 10. 生成报告 (Markdown / HTML / JSON)
 11. 下载报告
 12. 业务级断言 + 报告

用法:
  # 端到端(自动启停服务)
  python scripts/test_r56_integration_demo.py
  # 复用现有服务
  python scripts/test_r56_integration_demo.py --no-server
  # 自定义基础URL
  python scripts/test_r56_integration_demo.py --base http://127.0.0.1:8123

退出码: 0=全通过, 1=有失败。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TIMEOUT = 60.0
RESULTS: list[tuple[str, bool, str, float]] = []


def step(name: str, ok: bool, detail: str = "", ms: float = 0.0) -> None:
    """记录一步结果。"""
    sym = "[OK]" if ok else "[FAIL]"
    print(f"  {sym} {name} ({ms:.0f}ms): {detail}")
    RESULTS.append((name, ok, detail, ms))


async def wait_for_server(base: str, client: httpx.AsyncClient, max_wait: int = 90) -> bool:
    """等待服务就绪。"""
    for i in range(max_wait):
        try:
            r = await client.get(f"{base}/api/_health_ping", timeout=2.0)
            if r.status_code == 200:
                return True
        except Exception:
            pass
        await asyncio.sleep(1)
        if i % 10 == 0 and i > 0:
            print(f"     ...已等待 {i}s")
    return False


def start_server() -> subprocess.Popen | None:
    """启动后端服务。"""
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["LOG_DISABLE_EMOJI"] = "true"
    proc = subprocess.Popen(
        ["python", "-m", "app.main"],
        cwd=str(ROOT),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", env=env,
    )
    return proc


def start_server_uvicorn() -> subprocess.Popen | None:
    """用 uvicorn 启动(更稳定)。"""
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["LOG_DISABLE_EMOJI"] = "true"
    proc = subprocess.Popen(
        ["python", "-m", "uvicorn", "app.main:app",
         "--host", "127.0.0.1", "--port", "8123", "--log-level", "info"],
        cwd=str(ROOT),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", env=env,
    )
    return proc


def drain_logs(proc: subprocess.Popen, buf: list[str]) -> None:
    """后台线程收集日志。"""
    try:
        for line in proc.stdout:
            buf.append(line.rstrip())
    except Exception:
        pass


# ──────────────────────────────────────────────────────────
# 演示文档(模拟真实审计场景:政府投资工程预算执行审计)
# ──────────────────────────────────────────────────────────

DEMO_DOC = """
2024年度某市公路改建工程审计报告(草稿)

一、项目基本情况
本项目为某市国道G205改建工程,批复概算总投资 18,500 万元,资金来源为中央车购税补助和地方财政配套。
计划工期 24 个月,自 2023 年 6 月开工,2025 年 5 月底完工。截至 2024 年 12 月底,累计完成投资 12,300 万元,
占概算的 66.5%,但部分分部分项工程存在超合同进度付款及变更管理不规范的问题。

二、审计发现的主要问题
1. 施工单位 X 建设有限公司存在违规转包行为,将路基工程分包给无相应资质的个人施工队,
   涉及金额 380 万元,违反《建设工程质量管理条例》第二十五条。

2. 工程监理单位 Y 监理公司未对进场材料履行见证取样制度,部分钢筋、水泥检测报告缺失,
   涉及材料款 245 万元,违反《公路工程施工监理办法》第二十二条。

3. 业主单位在工程价款结算中,部分变更项目未按规定程序审批,先施工后补办变更手续,
   涉及金额 1,260 万元,违反《政府投资条例》第二十一条。

4. 项目征地拆迁补偿款支付不规范,部分补偿款支付给村集体后未及时发放到农户,
   涉及金额 86 万元,影响 47 户被征地农民的合法权益。

三、审计建议
1. 对违规转包行为,责成建设单位解除分包合同,重新招标选择有资质单位;
2. 完善监理制度,严格材料进场检验程序;
3. 规范工程变更管理,严格执行审批程序;
4. 督促地方财政部门及时兑付征地拆迁补偿款。

四、整改进度
截至 2026 年 5 月,问题 1 已整改完成,问题 2、3 部分整改,问题 4 尚在整改中。
"""


# ──────────────────────────────────────────────────────────
# 主流程
# ──────────────────────────────────────────────────────────

async def main(args: argparse.Namespace) -> int:
    from app.core.config import get_settings

    print("=" * 70)
    print("R56 全链路集成演示 - 端到端完整审计工作流")
    print("=" * 70)

    settings = get_settings()
    port = settings.effective_port
    base_url = args.base or f"http://127.0.0.1:{port}"

    proc: subprocess.Popen | None = None
    log_buf: list[str] = []

    if not args.no_server:
        print(f"\n[0] 启动服务 (端口 {port}) ...")
        proc = start_server_uvicorn()
        t = threading.Thread(target=drain_logs, args=(proc, log_buf), daemon=True)
        t.start()

    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        # ── 1. 等待服务 ──
        t0 = time.perf_counter()
        print("\n[1/12] 等待服务启动...")
        if not await wait_for_server(base_url, client):
            if proc:
                proc.terminate()
            print("\n".join(log_buf[-30:]))
            print("[FAIL] 服务未启动")
            return 1
        step("服务就绪", True, f"端口 {port}", (time.perf_counter() - t0) * 1000)

        # ── 2. 登录 ──
        t0 = time.perf_counter()
        r = await client.post(
            f"{base_url}/api/v1/auth/login",
            json={"username": "admin", "password": "Audit@2026!"},
        )
        if r.status_code != 200:
            if proc: proc.terminate()
            print(f"[FAIL] 登录: {r.status_code} {r.text[:200]}")
            return 1
        token = r.json()["data"]["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        step("管理员登录", True, "admin / Audit@2026!", (time.perf_counter() - t0) * 1000)

        # ── 3. 创建项目 ──
        t0 = time.perf_counter()
        r = await client.post(
            f"{base_url}/api/v1/projects/",
            json={
                "name": "R56-G205公路改建工程审计",
                "description": "全链路集成演示 - 政府投资工程预算执行审计",
            },
            headers=headers,
        )
        if r.status_code != 200:
            if proc: proc.terminate()
            print(f"[FAIL] 创建项目: {r.status_code} {r.text[:200]}")
            return 1
        project_id = r.json()["data"]["id"]
        step("创建项目", True, f"id={project_id[:8]}", (time.perf_counter() - t0) * 1000)

        # ── 4. 知识库检索(法规) ──
        t0 = time.perf_counter()
        r = await client.get(
            f"{base_url}/api/v1/knowledge/regulations",
            params={"keyword": "政府投资 工程变更 审批", "top_k": 3},
            headers=headers,
        )
        kb_hits = r.json().get("data", {}).get("results", []) if r.status_code == 200 else []
        step("知识库检索-法规", r.status_code == 200,
             f"{len(kb_hits)} 条结果", (time.perf_counter() - t0) * 1000)

        # ── 5. 知识库检索(案例) ──
        t0 = time.perf_counter()
        r = await client.get(
            f"{base_url}/api/v1/knowledge/cases",
            params={"keyword": "违规转包 公路工程", "top_k": 3},
            headers=headers,
        )
        kb_cases = r.json().get("data", {}).get("results", []) if r.status_code == 200 else []
        step("知识库检索-案例", r.status_code == 200,
             f"{len(kb_cases)} 条结果", (time.perf_counter() - t0) * 1000)

        # ── 6. AI 分析工作台 ──
        t0 = time.perf_counter()
        r = await client.post(
            f"{base_url}/api/v1/analysis/workbench",
            json={
                "document_text": DEMO_DOC,
                "project_id": project_id,
                "auto_create_evidence": True,
                "knowledge_top_k": 2,
            },
            headers=headers,
        )
        analyze_data = r.json().get("data", {}) if r.status_code == 200 else {}
        issues_count = len(analyze_data.get("issues", []))
        evidences_created = len(analyze_data.get("evidences_created", []))
        risk_level = analyze_data.get("analyze", {}).get("risk_level", "unknown")
        step("AI分析工作台", r.status_code == 200 and issues_count > 0,
             f"识别 {issues_count} 个问题,自动落 {evidences_created} 条证据,risk={risk_level}",
             (time.perf_counter() - t0) * 1000)

        if not analyze_data.get("issues"):
            if proc: proc.terminate()
            print("[FAIL] AI 工作台未识别问题,终止")
            return 1

        # ── 7. 列出证据 ──
        t0 = time.perf_counter()
        r = await client.get(
            f"{base_url}/api/v1/projects/{project_id}/evidences",
            headers=headers,
        )
        evidences = r.json().get("data", {}).get("items", []) if r.status_code == 200 else []
        step("查询证据列表", r.status_code == 200 and len(evidences) > 0,
             f"共 {len(evidences)} 条证据", (time.perf_counter() - t0) * 1000)

        # ── 8. 创建工作底稿 ──
        t0 = time.perf_counter()
        findings_payload = [
            {
                "issue": iss.get("issue", "未命名问题"),
                "severity": iss.get("severity", "medium"),
                "amount": iss.get("amount"),
                "regulation_basis": iss.get("regulation_basis", ""),
                "knowledge_refs": iss.get("knowledge_refs", {}),
            }
            for iss in analyze_data.get("issues", [])
        ]
        r = await client.post(
            f"{base_url}/api/v1/workpapers/",
            json={
                "project_id": project_id,
                "title": "G205 改建工程预算执行审计工作底稿",
                "objective": "检查 2024 年度 G205 改建工程预算执行情况,识别违规转包/工程变更/监理不到位/补偿款支付等问题",
                "procedures": ["审前准备", "资料收集", "穿行测试", "抽样审计", "分析性复核"],
                "findings": findings_payload,
                "conclusion": f"本次审计共识别 {issues_count} 个问题,涉及总金额较高,需重点整改。",
            },
            headers=headers,
        )
        if r.status_code != 200:
            if proc: proc.terminate()
            print(f"[FAIL] 创建工作底稿: {r.status_code} {r.text[:300]}")
            return 1
        wp_id = r.json()["data"]["id"]
        step("创建工作底稿", True, f"id={wp_id[:8]}",
             (time.perf_counter() - t0) * 1000)

        # ── 9. 提交审核 ──
        t0 = time.perf_counter()
        r = await client.post(
            f"{base_url}/api/v1/workpapers/{wp_id}/submit",
            headers=headers,
        )
        step("提交审核", r.status_code == 200,
             r.json().get("data", {}).get("status", ""),
             (time.perf_counter() - t0) * 1000)

        # ── 10. 审核通过 ──
        t0 = time.perf_counter()
        r = await client.post(
            f"{base_url}/api/v1/workpapers/{wp_id}/approve",
            json={"note": "审核通过,资料完整,问题识别准确"},
            headers=headers,
        )
        step("审核通过", r.status_code == 200,
             r.json().get("data", {}).get("status", ""),
             (time.perf_counter() - t0) * 1000)

        # ── 11. 关联证据 ──
        if evidences:
            t0 = time.perf_counter()
            r = await client.post(
                f"{base_url}/api/v1/workpapers/{wp_id}/evidences",
                json={"evidence_id": evidences[0]["id"]},
                headers=headers,
            )
            step("关联证据", r.status_code == 200,
                 f"link_id={r.json().get('data', {}).get('link_id', '')[:8]}",
                 (time.perf_counter() - t0) * 1000)

        # ── 12. 生成报告(markdown) ──
        t0 = time.perf_counter()
        r = await client.post(
            f"{base_url}/api/v1/report-v2/from-project/{project_id}?format=markdown",
            headers=headers,
        )
        if r.status_code != 200:
            if proc: proc.terminate()
            print(f"[FAIL] 生成报告: {r.status_code} {r.text[:300]}")
            return 1
        report = r.json()["data"]
        report_id = report["id"]
        step("生成报告(MD)", True,
             f"id={report_id[:8]}, {report.get('byte_size', 0)} 字节,"
             f" 风险={report.get('risk_level')}",
             (time.perf_counter() - t0) * 1000)

        # ── 13. 下载报告 ──
        t0 = time.perf_counter()
        r = await client.get(
            f"{base_url}/api/v1/report-v2/{report_id}/download",
            headers=headers,
        )
        md_bytes = len(r.content) if r.status_code == 200 else 0
        step("下载报告", r.status_code == 200 and md_bytes > 100,
             f"{md_bytes} 字节, {r.headers.get('Content-Type', '')}",
             (time.perf_counter() - t0) * 1000)

        # ── 14. 业务级断言 ──
        t0 = time.perf_counter()
        ok = (
            issues_count > 0
            and evidences_created > 0
            and len(evidences) >= evidences_created
            and report.get("issues_count", 0) > 0
            and report.get("risk_level") in ("low", "medium", "high")
            and md_bytes > 100
        )
        step("业务级断言", ok,
             f"问题={issues_count}, 证据={evidences_created}, "
             f"报告风险={report.get('risk_level')}, 大小={md_bytes}B",
             (time.perf_counter() - t0) * 1000)

    # ── 收尾 ──
    if proc:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()

    # ── 总结 ──
    print("\n" + "=" * 70)
    print("R56 集成演示总结")
    print("=" * 70)
    passed = sum(1 for _, ok, _, _ in RESULTS if ok)
    total = len(RESULTS)
    total_ms = sum(ms for _, _, _, ms in RESULTS)
    print(f"  通过率: {passed}/{total} ({100*passed//max(total,1)}%)")
    print(f"  总耗时: {total_ms:.0f}ms")
    if passed != total:
        print("  失败项:")
        for name, ok, detail, ms in RESULTS:
            if not ok:
                print(f"    - {name}: {detail}")
    print("=" * 70)
    return 0 if passed == total else 1


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="R56 全链路集成演示")
    p.add_argument("--base", default=None, help="服务 base URL(默认从配置读取端口)")
    p.add_argument("--no-server", action="store_true", help="不复用现有服务")
    args = p.parse_args()
    sys.exit(asyncio.run(main(args)))
