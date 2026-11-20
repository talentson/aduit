"""审计系统 E2E 黄金用例 - pytest 正式版 (R3)。

设计:
  - 模块级 fixture 启动一次,获取 token
  - 5 个核心步骤:health/live, login, /me, /health/ready, /analysis/analyze
  - 任何失败立即 raise,pytest 报告
  - 可单独跑: pytest tests/test_e2e_audit.py -v
  - 也可被 CI 集成

依赖:
  - 服务运行在 http://127.0.0.1:8000（可用 `E2E_BASE_URL` 覆盖，含 `/api/v1` 前缀）
  - 登录口令由环境变量 `E2E_ADMIN_PASSWORD` 给；没给就 skip —— 仓库里不留凭据字面量
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Generator

import pytest

ADMIN_PASSWORD_ENV = "E2E_ADMIN_PASSWORD"
BASE = os.environ.get("E2E_BASE_URL", "http://127.0.0.1:8000/api/v1").rstrip("/")


def _admin_password() -> str:
    """口令只从环境进来；没给就 skip，不在仓库里留字面量。

    这批用例打的是**另一个进程**（真实起在 :8000 的服务），所以不能像
    `tests/test_e2e_core.py` 那样读 `Settings.default_admin_password` ——
    本进程的 settings 与那个进程启动时用的不是同一份，读它等于猜。
    而"猜错了"的表现是登录 401，看起来像产品坏了，实际是环境没配。
    """
    password = os.environ.get(ADMIN_PASSWORD_ENV, "")
    if not password:
        pytest.skip(
            f"未设置 {ADMIN_PASSWORD_ENV}：E2E 要登录真实服务，口令必须由环境给"
            "（仓库里不留凭据字面量）。本机开发态的值见 `DEFAULT_ADMIN_PASSWORD` "
            "或 `data/.generated_admin_password`。"
        )
    return password

# 依赖真实运行中的服务(127.0.0.1:8000) —— 同时归入 integration 与 slow 组。
# 文件内已有 _require_service autouse fixture 在服务未启动时 skip，
# 因此 `pytest -m "not slow"` 可安全排除本文件。
pytestmark = [pytest.mark.integration, pytest.mark.slow]


def _request(
    method: str,
    path: str,
    body: dict | None = None,
    token: str | None = None,
    timeout: int = 30,
) -> tuple[int, dict]:
    url = BASE + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers: dict[str, str] = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            payload = json.loads(e.read())
        except Exception:
            payload = {}
        return e.code, payload


def _service_available() -> bool:
    try:
        code, _ = _request("GET", "/health/live", timeout=2)
        return code == 200
    except Exception:
        return False


# R4 修复: 单独的 e2e 测试也需要 service 可用性检查,否则 ConnectionRefused 报错
@pytest.fixture(autouse=True)
def _require_service():
    """每个 e2e 测试都要求 127.0.0.1:8000 服务可用,否则 skip。"""
    if not _service_available():
        pytest.skip("服务未在 127.0.0.1:8000 启动,跳过 e2e (启动方式: powershell start.ps1)")


@pytest.fixture(scope="module")
def token() -> Generator[str, None, None]:
    if not _service_available():
        pytest.skip(
            "服务未在 127.0.0.1:8000 启动,跳过 e2e。"
            "启动方式: powershell start.ps1"
        )
    code, body = _request(
        "POST",
        "/auth/login",
        {"username": "admin", "password": _admin_password()},
        timeout=15,
    )
    assert code == 200, f"登录失败 status={code} body={body}"
    data = body.get("data", {})
    assert data.get("access_token"), f"未返回 access_token body={body}"
    yield data["access_token"]


def test_01_health_live() -> None:
    code, body = _request("GET", "/health/live", timeout=5)
    assert code == 200, f"health/live 失败 status={code} body={body}"
    assert body.get("data", {}).get("status") == "ok", body


def test_02_login(token: str) -> None:
    """R3 黄金用例: token 长度 > 100 即视为有效(JWT HS256)。"""
    assert token and len(token) > 100, f"token 长度异常 len={len(token)}"


def test_03_me(token: str) -> None:
    code, body = _request("GET", "/auth/me", token=token, timeout=5)
    assert code == 200, f"/auth/me 失败 status={code} body={body}"
    assert body.get("data", {}).get("username") == "admin", body


def test_04_health_ready() -> None:
    code, body = _request("GET", "/health/ready", timeout=10)
    assert code in (200, 503), f"health/ready 异常 status={code} body={body}"


def test_05_analyze(token: str) -> None:
    t0 = time.time()
    code, body = _request(
        "POST",
        "/analysis/analyze",
        {
            "document_text": (
                "该项目存在化整为零规避招标,白条入账,"
                "涉及金额 200万元,存在虚假发票问题。"
            ),
        },
        token=token,
        timeout=30,
    )
    assert code == 200, f"analyze 失败 status={code} body={body}"
    issues = body.get("data", {}).get("issues", [])
    assert len(issues) >= 3, f"issues 不足 3 个,实际={len(issues)} body={body}"
    elapsed = int((time.time() - t0) * 1000)
    print(f"\n  命中 {len(issues)} 个问题,耗时 {elapsed}ms")
    # 顺带验证 R2 schema:每个 issue 至少含 severity/issue/category
    for iss in issues:
        assert "severity" in iss, f"issue 缺 severity: {iss}"
        assert "issue" in iss, f"issue 缺 issue 字段: {iss}"
        assert "category" in iss, f"issue 缺 category: {iss}"


def test_06_knowledge_crud(token: str) -> None:
    """R2 schema 验证: 知识库 CRUD 走显式 Pydantic。"""
    # 1. 创建
    code, body = _request(
        "POST",
        "/knowledge/items",
        {
            "title": "R3-e2e-测试条目",
            "content": "R3 pytest 黄金用例创建的知识条目,含审计关键词:化整为零",
            "category": "审计问题",
        },
        token=token,
        timeout=10,
    )
    assert code == 200, f"create 失败 status={code} body={body}"
    data = body.get("data", {})
    item_id = data.get("id")
    assert item_id, f"未返回 id body={body}"
    # R2 schema 校验
    for f in ("id", "title", "content", "category", "version", "created_at"):
        assert f in data, f"R2 schema 缺字段: {f}, data={data}"

    # 2. 列表
    code, body = _request(
        "GET",
        "/knowledge/items?page=1&page_size=5",
        token=token,
        timeout=10,
    )
    assert code == 200, f"list 失败 status={code}"
    list_data = body.get("data", {})
    assert "items" in list_data and "total" in list_data, body

    # 3. 删除
    code, body = _request(
        "DELETE",
        f"/knowledge/items/{item_id}",
        token=token,
        timeout=10,
    )
    assert code == 200, f"delete 失败 status={code}"
    del_data = body.get("data", {})
    assert del_data.get("deleted") is True and del_data.get("id") == item_id, body
