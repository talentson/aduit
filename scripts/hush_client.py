#!/usr/bin/env python
"""HUSH 的 HTTP 客户端：只做"人怎么点"这一层，不 import app/ 内部。

信封口径抄自 `app/api/response.py:15-45`：成功是 `{code: 0, message, data, meta?}`。
`unwrap()` 因此既是便利也是判据 —— 它把"200 但不是业务成功"（例如 `success=false` 那种
已知病）直接暴露成异常，而不是让剧本读到半截 dict。

两种失败**必须**分得开（Task 2 的 BLOCKED/FAIL 口径在 HTTP 层的投影）：
  * `TransportError` = 连不上/超时 —— "这台机器上没人在答话"是**前置缺失**，不是产品结论；
  * `EnvelopeError` / `AssertionError` = 服务答了话，但答的不是人期望的东西 —— 产品缺陷。
把前者也当成 FAIL，就会把环境问题记成产品缺陷（Task 1 评审 M-2 的同族病）。

`transport` 参数（偏离申报 D-T3-1）：brief 的构造函数没有它，本任务加一个默认为 None 的
关键字参数 —— 常驻回归因此能用 `httpx.MockTransport` 造出"登录 401 / 信封缺 code"这些
**真跑碰不到**的形状，而不是把客户端整个换成桩（换成桩就没有"改坏必红"可言）。
生产调用点 `run_human_journey._client_for()` 从不传它。
"""
from __future__ import annotations

from typing import Any

import httpx


class EnvelopeError(AssertionError):
    """响应不是可判读的成功信封。"""


class TransportError(AssertionError):
    """连接层失败（拒绝连接/超时/DNS）：前置缺失，不是产品结论。"""


class JourneyClient:
    def __init__(self, base_url: str, *, timeout_s: float = 30.0, transport: httpx.BaseTransport | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self._client = httpx.Client(timeout=timeout_s, transport=transport)

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> JourneyClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _request(self, method: str, path: str, *, token: str | None = None, **kw: Any) -> httpx.Response:
        headers = dict(kw.pop("headers", None) or {})
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            return self._client.request(method, f"{self.base_url}{path}", headers=headers, **kw)
        except httpx.RequestError as exc:
            # 只带方法/路径/异常类型：httpx 的异常文本里不会出现请求体，口令因此没有顺风车。
            raise TransportError(f"{method} {path} 连接失败：{type(exc).__name__}: {exc}") from exc

    def get(self, path: str, *, token: str | None = None, **params: Any) -> httpx.Response:
        return self._request("GET", path, token=token, params=params or None)

    def post(self, path: str, *, token: str | None = None, json_body: Any = None,
             files: Any = None, data: Any = None) -> httpx.Response:
        return self._request("POST", path, token=token, json=json_body, files=files, data=data)

    def put(self, path: str, *, token: str | None = None, json_body: Any = None) -> httpx.Response:
        return self._request("PUT", path, token=token, json=json_body)

    def delete(self, path: str, *, token: str | None = None) -> httpx.Response:
        return self._request("DELETE", path, token=token)

    def login(self, username: str, password: str) -> str:
        """返回 access token。失败一律抛 AssertionError 的子类，且**异常文本绝不含口令**。"""
        resp = self.post("/api/v1/auth/login", json_body={"username": username, "password": password})
        if resp.status_code != 200:
            # 这里刻意不把 username 之外的入参写进消息：口令曾经顺着 "login admin/<pw> 失败"
            # 这种写法漏进台账与 JSON 报告，是本项目明令禁止的形态。
            raise AssertionError(f"login HTTP {resp.status_code}: {resp.text[:200]}")
        data = self.unwrap(resp)
        if data.get("mfa_required"):
            raise AssertionError("F-?: 该账号开了 MFA，剧本没有 mfa/verify 这一步（如实登记，别绕）")
        token = data.get("access_token")
        assert isinstance(token, str) and token, f"登录成功却没给 access_token：{sorted(data)[:8]}"
        return token

    @staticmethod
    def unwrap(resp: httpx.Response) -> dict:
        try:
            payload = resp.json()
        except ValueError as exc:
            raise EnvelopeError(f"HTTP {resp.status_code} 的响应不是 JSON：{resp.text[:160]!r}") from exc
        if not isinstance(payload, dict) or payload.get("code") != 0:
            raise EnvelopeError(f"HTTP {resp.status_code} 不是成功信封：{str(payload)[:200]}")
        data = payload.get("data")
        return data if isinstance(data, dict) else {"value": data}

    def openapi_paths(self) -> list[tuple[str, str]]:
        """[(method, path)]，来自运行中的服务自己声明的 /api/openapi.json（开发态才有）。
        巡检的用表因此**不是人抄的清单**，抄的清单一定会漂。"""
        resp = self.get("/api/openapi.json")
        if resp.status_code == 404:
            raise AssertionError("openapi 拿不到（生产口径会关掉 docs；HUSH 必须跑在 development）")
        spec = resp.json()
        out: list[tuple[str, str]] = []
        for path, ops in (spec.get("paths") or {}).items():
            for method in ops:
                if method.upper() in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                    out.append((method.upper(), path))
        return sorted(out, key=lambda x: (x[1], x[0]))
