#!/usr/bin/env python
"""HUSH 的 HTTP 客户端：只做"人怎么点"这一层，不 import app/ 内部。

信封口径抄自 `app/api/response.py:15-45`：成功是 `{code: 0, message, data, meta?}`。
`unwrap()` 因此既是便利也是判据 —— 它把"200 但不是业务成功"（例如 `success=false` 那种
已知病）直接暴露成异常，而不是让剧本读到半截 dict。
形状也是**显式**的：`unwrap()` 只认 dict、`unwrap_list()` 只认 list，认不出来就当场点名实际形状。
"两种形状都试一下"的兜底会被下游读成空列表，于是剧本把形状问题印成产品缺陷（评审 I-3）。

三种失败**必须**分得开（Task 2 的 BLOCKED/FAIL 口径在 HTTP 层的投影；评审 I-4）：
  * `TransportError` = 连不上（拒绝连接/DNS）—— "这台机器上没人在答话"是**前置缺失**，不是产品结论；
  * `TimeoutExceeded` = 连上了但太慢 —— spec §7 明写"**超时 = FAIL** 且点名端点与已耗时"，
    把卡 30s 记成 BLOCKED 就是把产品的病写成环境的问题（Task 4 的 j4/j5 全走慢端点这一族）；
  * `EnvelopeError` / `AssertionError` = 服务答了话，但答的不是人期望的东西 —— 产品缺陷。
后两者都是 FAIL、第一个是 BLOCKED，而**判词只由异常类型决定**：前两者同属 `HttpFailure`，
剧本里每个内层读回点遇到 `HttpFailure` 一律原样上抛，语义只在 `_http_outcome()` 一处翻译
（"同一个 `ConnectError` 在步内第一次调用上是 BLOCKED、第二次上是 FAIL"就是没这条规矩的结果）。
把连不上也当成 FAIL，就会把环境问题记成产品缺陷（Task 1 评审 M-2 的同族病）。

`transport` 参数（偏离申报 D-T3-1）：brief 的构造函数没有它，本任务加一个默认为 None 的
关键字参数 —— 常驻回归因此能用 `httpx.MockTransport` 造出"登录 401 / 信封缺 code"这些
**真跑碰不到**的形状，而不是把客户端整个换成桩（换成桩就没有"改坏必红"可言）。
生产调用点 `run_human_journey._client_for()` 从不传它。
"""
from __future__ import annotations

import time
from typing import Any

import httpx


class EnvelopeError(AssertionError):
    """响应不是可判读的成功信封。"""


class HttpFailure(AssertionError):
    """**没拿到响应**那一族的基类（评审 I-4）。

    它存在的全部理由：判词必须由**异常类型**决定，不许由"它是本步第几次 HTTP 调用"决定。
    剧本内部的每一个读回点都把它当"必须原样上抛"的信号（见 `run_human_journey._read_back_reason`），
    于是连接层失败的语义只在 `_http_outcome()` 一处翻译成语义行。
    """


class TransportError(HttpFailure):
    """连不上（拒绝连接 / DNS / 连不到那个地址）：**前置缺失**，不是产品结论 → BLOCKED。"""


class TimeoutExceeded(HttpFailure):
    """连上了（或至少试图连）但**太慢**：spec §7 明写"超时 = FAIL 且点名端点与已耗时"。

    卡 30s 是产品的病（Task 4 的 j4/j5 走的正是 mock 分析这类慢端点），把它收成 BLOCKED
    等于把产品缺陷写成"这台机器不行"（评审探针 P3 的原文形状）。
    """


#: 传输族：内层读回点**不许**自己判 FAIL/BLOCKED，一律原样上抛给步级出口（I-4 的机制）。
HTTP_FAILURES: tuple[type[BaseException], ...] = (TransportError, TimeoutExceeded)


def shape_of(value: Any) -> str:
    """一个值的**形状名**（如 `list（长度 1）`）：只报类型与基数，绝不带内容。

    内容可能正是服务端回显的请求体（Min-3 记的那条顺风车），而形状名才是剧本要读的东西。
    """
    if value is None:
        return "null"
    if isinstance(value, list):
        return f"list（长度 {len(value)}）"
    if isinstance(value, dict):
        return f"dict（键 {sorted(str(k) for k in value)[:8]}）"
    if isinstance(value, str):
        return f"str（长度 {len(value)}）"
    return type(value).__name__


def _envelope_data(resp: httpx.Response) -> Any:
    """信封校验（`code == 0`）之后把 `data` **原样**交出来，形状由调用方显式判定。"""
    try:
        payload = resp.json()
    except ValueError as exc:
        raise EnvelopeError(f"HTTP {resp.status_code} 的响应不是 JSON：{resp.text[:160]!r}") from exc
    if not isinstance(payload, dict) or payload.get("code") != 0:
        raise EnvelopeError(f"HTTP {resp.status_code} 不是成功信封：{str(payload)[:200]}")
    return payload.get("data")


class JourneyClient:
    def __init__(self, base_url: str, *, timeout_s: float = 30.0, transport: httpx.BaseTransport | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        #: 显式上限（spec §7"每个 HTTP 调用带显式 timeout"）。留着是为了超时的判词能报出它，
        #: 读的人才能把"已耗时 30.0s / 上限 30s"与"已耗时 0.4s / 上限 30s"分清楚。
        self.timeout_s = timeout_s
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
        started = time.monotonic()
        try:
            return self._client.request(method, f"{self.base_url}{path}", headers=headers, **kw)
        except httpx.TimeoutException as exc:
            # 顺序要紧：`ConnectTimeout` 同时是 `TimeoutException` 与 `ConnectError` 的子类，
            # 先认超时这一族，"太慢"才是 FAIL（spec §7），否则它会被下面那支收成 BLOCKED。
            # 只带方法/路径/耗时/异常类型：httpx 的异常文本里不会出现请求体，口令没有顺风车。
            elapsed = time.monotonic() - started
            raise TimeoutExceeded(
                f"{method} {path} 超时：已耗时 {elapsed:.1f}s（本剧本的显式上限 {self.timeout_s:.0f}s）"
                f"：{type(exc).__name__}"
            ) from exc
        except httpx.RequestError as exc:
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

    def probe_unauth(self, method: str, path: str) -> tuple[int, str]:
        """巡检查2 唯一的发出口（R-H21）：**不带任何凭据**打一次写请求，返回 `(状态码, 响应文本)`。

        "无鉴权"这句话以前只写在 docstring 里 —— 这个方法当时还不存在，剧本要么用 `post(path)`
        （默认也没 token，但没人证明过这一点），要么干脆自称测过。现在判据抓**真发出去的请求头**
        断 `Authorization` 不在里面（`test_probe_unauth_sends_one_real_request_and_carries_no_authorization`），
        与 j9 的 `no-token` 那一支同一条线：**带着 token 去测"没鉴权会怎样"是自欺**。

        两条形状上的规矩：
          * `token` 参数**根本没有** —— 这个出口设计上就无法携带凭据，不靠调用方记得不传；
          * 带一个 `{}` 的 JSON body（非 GET/HEAD）：否则 422 是"没给 body"造成的，
            与"没鉴权"混在一起就成了本项目抓过四次的重叠栅栏空真。
        返回 `(status, text)` 而不是 `httpx.Response`（R-H21 钉死的签名），传输族照 `_request`
        抛 `TransportError`/`TimeoutExceeded`，由剧本侧的 `_http_outcome` 翻译。
        """
        kw: dict[str, Any] = {}
        if method.upper() not in {"GET", "HEAD", "DELETE"}:
            kw["json"] = {}
        resp = self._request(method.upper(), path, token=None, **kw)
        resp.read()
        return resp.status_code, resp.text[:2000]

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
        """成功信封里的 `data`，**要求它是 dict**；不是 dict 就当场 `EnvelopeError` 点名实际形状。

        这里曾经把非 dict 的 `data` 兜成 `{"value": data}`（评审 I-3 / 探针 P1）。那个兜底的代价不是
        "少读一个字段"，而是**剧本会编造产品缺陷**：下游一律 `x.get("items")` → 空列表 →
        台账印出"写后读不一致"，还会把一条**没发生过的**发现连同 file:line 一起写进去。
        HUSH 的创始承诺是不许说谎，而"把形状问题说成产品病"是反方向的谎，同样是指令性失败。
        需要裸列表的端点请显式走 `unwrap_list()` —— 那是**出口**，不是让所有 dict 端点一起
        承担假发现风险的兜底。
        """
        data = _envelope_data(resp)
        if not isinstance(data, dict):
            raise EnvelopeError(
                f"data 是 {shape_of(data)}，剧本要的是 dict（端点回裸列表请改走 unwrap_list）：{resp.request.url}"
            )
        return data

    @staticmethod
    def unwrap_list(resp: httpx.Response) -> list:
        """显式的**裸列表**出口：给"这个端点的 `data` 就是一个 list"那一族用。

        本任务（Task 3）**没有任何调用点** —— 今天所有被走的端点回的 `data` 都是 dict（评审
        MEASURED 读源码：`app/api/findings.py:149/279`、`app/api/audit_events.py:127/162`）。
        它是 Task 4/6 的形状出口：有了出口，Task 4 就不必回头去求 `unwrap` 兜底（I-3 的根因）。
        """
        data = _envelope_data(resp)
        if not isinstance(data, list):
            raise EnvelopeError(
                f"data 是 {shape_of(data)}，剧本要的是 list（端点回对象请改走 unwrap）：{resp.request.url}"
            )
        return data

    def chain_verify(self, token: str | None = None) -> dict:
        """`POST /api/v1/audit-events/verify` 并 `unwrap`：返回 `{ok, broken_at, total, empty, reason}`。

        五个键的形状以端点为准（`app/api/audit_events.py:145-155`：`empty` 是"整张表没有留痕"
        这一**独立**状态，不是 `ok=True` 的同义词）。这里刻意不解释语义 —— 解释是剧本的事
        （`run_human_journey.chain_selftest`），客户端只负责"发出去、把信封解出来、解不成点名"。
        授权是 `(SYSTEM, EXECUTE)` = {admin, superadmin}，所以 403 会以 `EnvelopeError` 冒出去
        （HTTP 200 而 `code != 0` / 非 200 都不是成功信封）。
        """
        return self.unwrap(self.post("/api/v1/audit-events/verify", token=token, json_body={}))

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
