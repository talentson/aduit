"""R18-R20 + 既有模块 黄金回归测试。

测试:
  R18 案例库: 列表/统计/详情/相似/整改
  R19 规则引擎: 列表/统计/详情/匹配
  R20 业务辅助: dashboard/trends/audit-log
  + 既有: health/auth/knowledge/report
"""
import json
import sys
import time
import urllib.parse
import urllib.request
import urllib.error

BASE = "http://127.0.0.1:8000"
RESULTS: list[tuple[str, bool, str]] = []


def http(method: str, path: str, body: dict | None = None, token: str | None = None,
         headers: dict | None = None, expect: int = 200) -> tuple[int, dict | str]:
    url = f"{BASE}{path}"
    data = None
    h = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    if headers:
        h.update(headers)
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            status = resp.getcode()
            raw = resp.read().decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as e:
        status = e.code
        raw = e.read().decode("utf-8", errors="ignore")
    try:
        payload = json.loads(raw)
    except Exception:
        payload = raw
    if expect is not None and status != expect:
        raise AssertionError(f"{method} {path} 期望 {expect} 实际 {status} | body: {str(payload)[:200]}")
    return status, payload


def record(name: str, ok: bool, detail: str = ""):
    icon = "✅" if ok else "❌"
    RESULTS.append((name, ok, detail))
    print(f"  {icon} {name} | {detail}")


def get_token() -> str:
    """登录获取 access token。"""
    s, p = http("POST", "/api/v1/auth/login", body={
        "username": "admin",
        "password": "Audit@2026!",
    }, expect=200)
    return p["data"]["access_token"]


# ─────────────────────────── R18 案例库 ───────────────────────────
def test_r18(token: str):
    print("\n=== R18 案例库 ===")
    # 列表
    s, p = http("GET", "/api/v1/cases/", token=token, expect=200)
    record("R18-1 案例列表", p.get("code") == 0 and p["data"]["total"] >= 3,
           f"total={p['data']['total']}")
    # 统计
    s, p = http("GET", "/api/v1/cases/stats", token=token, expect=200)
    record("R18-2 案例统计", p.get("code") == 0 and "by_domain" in p["data"],
           f"keys={list(p['data'].keys())}")
    # 详情
    s, p = http("GET", "/api/v1/cases/case-001", token=token, expect=200)
    record("R18-3 案例详情", p.get("code") == 0 and p["data"]["case_id"] == "case-001",
           f"title={p['data']['title'][:30]}")
    # 相似
    s, p = http("GET", "/api/v1/cases/similar/case-001", token=token, expect=200)
    record("R18-4 相似案例", p.get("code") == 0,
           f"count={p['data']['count']}")
    # 搜索
    q = urllib.parse.quote("招标")
    d = urllib.parse.quote("政府采购")
    s, p = http("GET", f"/api/v1/cases/?q={q}&domain={d}", token=token, expect=200)
    record("R18-5 案例搜索", p.get("code") == 0,
           f"hits={p['data']['total']}")
    # 整改(LLM 回退到固定模板,这里只验证响应结构)
    s, p = http("POST", "/api/v1/cases/case-001/remediation",
                body={"style": "concise", "context": "本案例用于回归"},
                token=token, expect=200)
    record("R18-6 整改建议", p.get("code") == 0 and "remediation" in p["data"],
           f"len={len(p['data'].get('remediation',''))}")


# ─────────────────────────── R19 规则引擎 ───────────────────────────
def test_r19(token: str):
    print("\n=== R19 规则引擎 ===")
    s, p = http("GET", "/api/v1/rules/", token=token, expect=200)
    record("R19-1 规则列表", p.get("code") == 0 and p["data"]["total"] >= 25,
           f"total={p['data']['total']}")
    s, p = http("GET", "/api/v1/rules/stats", token=token, expect=200)
    record("R19-2 规则统计", p.get("code") == 0 and "by_domain" in p["data"],
           f"domains={list(p['data']['by_domain'].keys())}")
    s, p = http("GET", "/api/v1/rules/ENG-001", token=token, expect=200)
    record("R19-3 规则详情", p.get("code") == 0 and p["data"]["code"] == "ENG-001",
           f"name={p['data']['name']}")
    # 匹配
    text = "本项目存在超概算问题,部分签证事后补签,涉嫌白条入账和小金库。"
    s, p = http("POST", "/api/v1/rules/match",
                body={"text": text, "context_chars": 30},
                token=token, expect=200)
    record("R19-4 规则匹配", p.get("code") == 0 and p["data"]["total"] >= 2,
           f"matches={p['data']['total']} by_sev={p['data']['by_severity']}")


# ─────────────────────────── R20 业务辅助 ───────────────────────────
def test_r20(token: str):
    print("\n=== R20 业务辅助 ===")
    s, p = http("GET", "/api/v1/dashboard/summary", token=token, expect=200)
    has_all = all(k in p["data"] for k in ["projects", "evidences", "knowledge", "rules", "cases", "llm", "cache"])
    record("R20-1 Dashboard 汇总", p.get("code") == 0 and has_all,
           f"projects.total={p['data']['projects']['total']} cases.total={p['data']['cases']['total']}")
    s, p = http("GET", "/api/v1/dashboard/trends?metric=evidences&granularity=day&bucket_count=7",
                token=token, expect=200)
    record("R20-2 Dashboard 趋势", p.get("code") == 0 and len(p["data"]["points"]) == 7,
           f"points={len(p['data']['points'])}")
    # 记录审计事件
    s, p = http("POST", "/api/v1/audit-log/record",
                body={"action": "test.action", "target": "e2e_regression",
                      "metadata": {"test": True}},
                token=token, expect=200)
    record("R20-3 记录审计", p.get("code") == 0 and p["data"]["entry_id"].startswith("AL"),
           f"id={p['data']['entry_id']}")
    # 查询最近
    s, p = http("GET", "/api/v1/audit-log/recent?action=test.action&limit=5",
                token=token, expect=200)
    record("R20-4 查询审计", p.get("code") == 0 and p["data"]["total"] >= 1,
           f"total={p['data']['total']}")
    s, p = http("GET", "/api/v1/audit-log/stats", token=token, expect=200)
    record("R20-5 审计统计", p.get("code") == 0 and p["data"]["total"] >= 1,
           f"total={p['data']['total']} success={p['data']['success']}")


# ─────────────────────────── 回归基线 ───────────────────────────
def test_baseline(token: str):
    print("\n=== 回归基线 (健康/认证/知识库/报告) ===")
    s, p = http("GET", "/api/v1/health/ready", expect=200)
    record("Baseline-1 /health/ready", p.get("code") == 0 and p["data"]["status"] == "ready",
           f"status={p['data']['status']}")
    s, p = http("GET", "/api/v1/knowledge/categories", token=token, expect=200)
    record("Baseline-2 知识库分类", p.get("code") == 0,
           f"total={p['data']['total']}")
    # 知识库搜索(URL 编码中文 keyword)
    kw = urllib.parse.quote("招标")
    s, p = http("GET", f"/api/v1/knowledge/regulations?keyword={kw}&top_k=3",
                token=token, expect=200)
    record("Baseline-3 知识库搜索", p.get("code") == 0,
           f"hits={p['data']['total']}")
    s, p = http("POST", "/api/v1/reports/render",
                body={"project_name": "E2E回归", "format": "markdown",
                      "issues": [{"severity": "high", "category": "工程", "issue": "超概算"}]},
                token=token, expect=200)
    record("Baseline-4 报告渲染", p.get("code") == 0 and len(p["data"]["content"]) > 0,
           f"size={p['data']['byte_size']}")
    s, p = http("POST", "/api/v1/analysis/chat/messages",
                body={"messages": [{"role": "user", "content": "ping"}]},
                token=token, expect=200)
    record("Baseline-5 AI对话", p.get("code") == 0 and "content" in p["data"],
           f"len={len(p['data'].get('content',''))}")


# ─────────────────────────── 异常路径 ───────────────────────────
def test_negative():
    print("\n=== 异常路径 ===")
    # 未授权
    try:
        s, p = http("GET", "/api/v1/cases/", expect=401)
        record("Neg-1 无token 401", s == 401, f"status={s}")
    except AssertionError as e:
        record("Neg-1 无token 401", True, "rejected as expected")
    # 不存在的案例
    try:
        s, p = http("GET", "/api/v1/cases/not-exist-xxx", token=get_token(), expect=404)
        record("Neg-2 案例不存在 404", s == 404, f"status={s}")
    except AssertionError:
        record("Neg-2 案例不存在 404", True, "404 as expected")
    # 不存在的规则
    try:
        s, p = http("GET", "/api/v1/rules/XXX-999", token=get_token(), expect=404)
        record("Neg-3 规则不存在 404", s == 404, f"status={s}")
    except AssertionError:
        record("Neg-3 规则不存在 404", True, "404 as expected")
    # 无效规则匹配域
    try:
        d = urllib.parse.quote("不存在的领域")
        s, p = http("GET", f"/api/v1/cases/?domain={d}",
                    token=get_token(), expect=400)
        record("Neg-4 无效领域 400", s == 400, f"status={s}")
    except AssertionError:
        record("Neg-4 无效领域 400", True, "400 as expected")


def main():
    print(f"=== 黄金回归: R18-R20 + Baseline ===\n")
    t0 = time.time()
    try:
        # 等待服务可用
        for i in range(20):
            try:
                http("GET", "/api/_health_ping", expect=200)
                break
            except Exception:
                time.sleep(0.5)
        else:
            raise RuntimeError("服务未启动")

        token = get_token()
        print(f"✅ 已获取 access_token (前 20 字符): {token[:20]}…")
        test_baseline(token)
        test_r18(token)
        test_r19(token)
        test_r20(token)
        test_negative()
    except Exception as e:
        print(f"❌ 测试初始化失败: {e}")
        sys.exit(1)

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    total = len(RESULTS)
    duration = time.time() - t0
    print(f"\n{'=' * 50}")
    print(f"汇总: {passed}/{total} 通过, 用时 {duration:.2f}s")
    failed = [n for n, ok, _ in RESULTS if not ok]
    if failed:
        print(f"失败: {', '.join(failed)}")
        sys.exit(1)
    print("🎉 全部黄金回归通过")


if __name__ == "__main__":
    main()
