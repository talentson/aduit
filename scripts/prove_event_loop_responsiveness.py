"""事件循环响应性的**实测**证据（Phase 2 Task 2 Step 5 / 阶段验收 #3）。

这条脚本不是单元测试，也不进 pytest 面：它存在的唯一理由是把验收条目 3
（"并发 20 份解析期间 /healthz 的 P99 必须 < 200ms"）量成一个可以被别人复跑的
数字，而不是写在报告里的一句"应当没问题"。

────────────────────────────────────────────────────────────────────────
测的是什么
────────────────────────────────────────────────────────────────────────
in-process ASGI 模式（默认，不需要起服务器）：
  1. `create_app()` 造出真实应用装配（临时 SQLite + Mock LLM，全部落在仓库之外）；
  2. 把 `DocumentService._extract_pdf_text_sync` 换成 `time.sleep(0.2)` 的桩 ——
     这个桩**不会**占住事件循环：它在 `app/core/offload.py` 的专用解析线程池里跑，
     也就是说它是真的阻塞工作，只是把"pdfplumber 抽 PDF 文本层"换成了"睡 0.2 秒"；
  3. 同一个事件循环上并发打 N=20 个 `POST /api/v1/documents/parse`；
  4. 同时用一根采样协程反复 GET 探针，记录每次的往返耗时与相邻两次完成之间的空洞；
  5. 报 P50/P95/P99（毫秒）、样本数、最差空洞、最差单次；P99 ≥ 200ms 就非零退出。

────────────────────────────────────────────────────────────────────────
探针选哪条：默认 `/healthz`
────────────────────────────────────────────────────────────────────────
注意路径是**应用根**的 `/healthz`、`/readyz`，不是 `/api/v1/healthz`
（`app/main.py:379` 与 `:446` 用 `include_in_schema=False` 挂在根上，k8s 风格）。

  - `/healthz`（本脚本默认，`--probe healthz`）：纯循环存活性探针。它不碰数据库、
    不碰 LLM、不碰向量库，只回 `{"status": "ok", "version": ...}`。因此它量到的延迟
    **只可能来自事件循环本身有没有被占死**——正是本验收要问的问题。
  - `/readyz`（`--probe readyz`）：readiness 探针，除回包外还要逐依赖跑健康检查
    （`app/main.py:385-410`，每项上限 `_READY_CHECK_TIMEOUT_S = 0.9s`，另有
    `/healthz/dependencies`）。它的延迟里混着 DB/LLM/向量库的真实抖动，用它量 P99
    会把"依赖慢"和"循环被占死"混成一个数，读不出结论。
  所以验收口径按 `/healthz`；`/readyz` 只是留一个可对照的开关，不是等价替代品。

────────────────────────────────────────────────────────────────────────
真实服务器模式（`--url http://127.0.0.1:8000`）
────────────────────────────────────────────────────────────────────────
给了 `--url` 就**不打任何桩**：进程外无法 monkeypatch。此时它只按 HTTP 客户端的身份
重复同样的并发解析 + 采样。口径要说白：真实服务器上 `POST /documents/parse` 走的是
真解析器，单份耗时取决于上传的文件、机器负载与 OCR 后端有没有装，**这个数会随环境
漂**。要让这个模式可复用，服务端需要先有一个"被 feature flag 或测试专用路由保护起来
的慢解析桩"（本仓当前没有，见 task-2 报告的 BLOCKED 项）；在那之前 `--url` 模式的
数值只能当参考，不能作为验收依据。凭据：`--username/--password`（默认走
`--token` 直接给 Bearer）。

────────────────────────────────────────────────────────────────────────
退出码
────────────────────────────────────────────────────────────────────────
  0  每一次探针样本都是 200、样本充足、N 份解析全部 200、且 P99 < 200ms
  1  P99 ≥ 200ms —— 这就是验收条目 3 **没过**（不要去调阈值或样本数）
  2  测量没能成立（异常/装配失败/**任何一次探针样本非 200 或抛异常**）
  3  空测：桩没被调到 N 次，或样本数不足 —— 数字没有意义，按失败处理

F-3 的口径（为什么探针非 200 是 exit 2 而不是"一行 warning"）：本文件是阶段验收 #3
唯一依赖的证据本体。修前非 200 的样本照样进百分位、只留一行 WARN，于是"`/healthz`
每次都 500"（或路由改名后一律 404）也能报出一个很低的 P99 并 exit 0 —— 一个可以为
"探针从来没成功过"发 PASS 的测量仪，量不出任何东西。现在非 200 的样本不进百分位，
且任何一次都让整轮测量以 2 作废，同时把状态码与响应体前缀原样打出来。
样本数 `n` 与结论一起印出；`n < 200` 时额外警告一句"最近秩 P99 在这个 n 下就是最大值"
（这就是 `/readyz` 那次单点 447ms 被读成百分位结论的原因）。阈值与样本量都不给开关。

用法：
    .venv/Scripts/python.exe -X utf8 scripts/prove_event_loop_responsiveness.py --requests 20
    .venv/Scripts/python.exe -X utf8 scripts/prove_event_loop_responsiveness.py --json
    .venv/Scripts/python.exe -X utf8 scripts/prove_event_loop_responsiveness.py --url http://127.0.0.1:8000 --token ...
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

# 验收口径写死在这里，不给命令行开后门：调低阈值就等于把验收改掉。
P99_THRESHOLD_MS = 200.0
DEFAULT_REQUESTS = 20
DEFAULT_SLOW_SECONDS = 0.2
DEFAULT_SAMPLE_INTERVAL = 0.005
MIN_SAMPLES = 20

# 仓库外的落盘位置：本脚本一律不许写 data/ 或 logs/。
# F-3：这里原先硬编码了某台开发机的绝对备份路径 —— 一个"可复跑的证据"不能把
# 某一台机器的目录结构写进源码，换个人/换台机器就跑不起来（还容易误写别人的盘）。
DEFAULT_WORKDIR = Path(tempfile.gettempdir()) / "audit_phase2_loop_probe"

_FAKE_SECRET = "loop-probe-secret-key-0123456789-0123456789-abcd"
_ADMIN_USER = "loop_probe_admin"
_ADMIN_PASSWORD = "LoopProbe-Adm1n-Pass!23456"

# 样本量的诚实边界：最近秩（nearest-rank）分位在 n 很小的时候**就是**最大值。
# 阈值不给（`--threshold` 等于把验收改掉），但样本数必须跟着结论一起印出来。
SAMPLE_WARN_BELOW = 200


def _percentile(values: list[float], q: float) -> float | None:
    """最近秩（nearest-rank）分位数：小样本下不用插值，读数更保守也更可复现。

    空集返回 `None`（不是 NaN）：`json.dumps` 会写出非法的 `NaN`，
    而"一个 200 样本都没收到"本来就该是 `null` + 非零退出，不是一个数。
    """
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, int(-(-q * len(ordered) // 1)))  # ceil(q*n)，不用 math.ceil
    return ordered[min(rank, len(ordered)) - 1]


def _describe(samples_ms: list[float], stamps: list[float]) -> dict[str, Any]:
    gaps_ms = [(b - a) * 1000.0 for a, b in zip(stamps, stamps[1:], strict=False)]
    p50 = _percentile(samples_ms, 0.50)
    p95 = _percentile(samples_ms, 0.95)
    p99 = _percentile(samples_ms, 0.99)
    out: dict[str, Any] = {
        "samples": len(samples_ms),
        "p50_ms": round(p50, 3) if p50 is not None else None,
        "p95_ms": round(p95, 3) if p95 is not None else None,
        "p99_ms": round(p99, 3) if p99 is not None else None,
        "max_ms": round(max(samples_ms), 3) if samples_ms else None,
        "mean_ms": round(statistics.fmean(samples_ms), 3) if samples_ms else None,
        "worst_gap_ms": round(max(gaps_ms), 3) if gaps_ms else None,
        "gap_count_over_200ms": sum(1 for g in gaps_ms if g > P99_THRESHOLD_MS),
    }
    out["pass_p99_under_threshold"] = (
        out["p99_ms"] is not None and out["p99_ms"] < P99_THRESHOLD_MS
    )
    return out


def _prepare_env(workdir: Path) -> dict[str, str]:
    """把装配指向临时目录。必须先于 import app.main 执行。

    真实环境变量优先于仓库根的 `.env`（pydantic-settings 的优先级），所以这里能覆盖
    本机 `.env` 里的 `WORKERS=2` 等开发值；这一点与
    `tests/conftest.py:isolated_settings` 同源。
    """
    if workdir.exists():
        shutil.rmtree(workdir, ignore_errors=True)
    (workdir / "uploads").mkdir(parents=True, exist_ok=True)
    env = {
        "DATABASE_URL": f"sqlite+aiosqlite:///{(workdir / 'probe.db').as_posix()}",
        "UPLOAD_DIR": str(workdir / "uploads"),
        "CHROMA_PERSIST_DIR": str(workdir / "chroma"),
        "ENV": "development",
        "DEBUG": "false",
        "LOG_LEVEL": "WARNING",
        "LLM_PROVIDER": "mock",
        "LLM_FALLBACK_PROVIDER": "mock",
        "SECRET_KEY": _FAKE_SECRET,
        "DEFAULT_ADMIN_USERNAME": _ADMIN_USER,
        "DEFAULT_ADMIN_PASSWORD": _ADMIN_PASSWORD,
        "SKIP_STARTUP_LOCK": "1",
    }
    os.environ.update(env)
    return env


def _install_slow_pdf_parser(slow_seconds: float) -> tuple[Any, list[str]]:
    """把 PDF 文本层提取换成"睡 slow_seconds 秒"的真阻塞桩（仅 in-process 模式）。

    返回值是桩计数器：调用次数 != N 就是空测，退出码 3。
    """
    from app.services.document_service import DocumentService

    calls: list[str] = []

    def _slow_extract_pdf_text_sync(_self: Any, file_path: str) -> str:
        calls.append(str(file_path))
        time.sleep(slow_seconds)      # 模拟 pdfplumber 的同步阻塞；释放 GIL
        return "事件循环响应性证据桩：专项资金不得截留挪用。"

    DocumentService._extract_pdf_text_sync = _slow_extract_pdf_text_sync  # type: ignore[method-assign]
    return _slow_extract_pdf_text_sync, calls


async def _measure(
    requests: int,
    slow_seconds: float,
    interval: float,
    probe: str,
    url: str | None,
    token: str | None,
    username: str,
    password: str,
    calls: list[str] | None,
) -> tuple[dict[str, Any], int]:
    """跑一次测量，返回 (结果字典, 退出码)。"""
    from httpx import ASGITransport, AsyncClient

    app_obj = None
    if url is None:
        from app.main import create_app

        app_obj = create_app()
        base_url = "http://probe.internal"
    else:
        base_url = url

    samples_ms: list[float] = []
    stamps: list[float] = []
    probe_failures: list[dict[str, Any]] = []
    parse_status: list[int] = []
    login_ok = False

    async def sampler(ac: AsyncClient) -> None:
        """采样。**只有 200 才是一个样本**（Fix round 1 F-3）。

        修前这里把非 200 与异常也计入 `samples_ms`，只把次数打成一行 warning：
        于是"每一次 `GET /healthz` 都回 500"（或路由改名后一律 404）的整轮测量，
        会拿着一堆连接级往返时间报出一个很低的 P99 并 **exit 0** —— 而这份文件正是
        阶段验收 #3 的证据本体。非 200 的样本现在既不进百分位，也不允许被忽略：
        任何一次失败都让整轮测量以 exit 2 作废，并原样报出状态码与响应体前缀。
        """
        while not stop.is_set():
            t0 = time.perf_counter()
            status: int | None = None
            body: str | None = None
            try:
                r = await ac.get(probe)
                t1 = time.perf_counter()
                status = r.status_code
                if status != 200:
                    body = r.text[:200]
            except Exception as exc:  # noqa: BLE001 - 采样侧要如实记账，不许静默
                t1 = time.perf_counter()
                body = f"{type(exc).__name__}: {exc}"[:200]
            if status is None or status != 200:
                probe_failures.append({"status": status, "body": body})
            else:
                samples_ms.append((t1 - t0) * 1000.0)
                stamps.append(t1)
            await asyncio.sleep(interval)

    stop = asyncio.Event()

    try:
        if app_obj is not None:
            async with app_obj.router.lifespan_context(app_obj):
                transport = ASGITransport(app=app_obj)
                async with AsyncClient(
                    transport=transport, base_url=base_url, timeout=120.0
                ) as ac:
                    login_ok, token = await _resolve_token(ac, url, token, username, password)
                    hb = asyncio.create_task(sampler(ac))
                    try:
                        parse_status[:] = await _fire_parses(ac, token, requests)
                    finally:
                        stop.set()
                        await hb
        else:
            async with AsyncClient(base_url=base_url, timeout=120.0) as ac:
                login_ok, token = await _resolve_token(ac, url, token, username, password)
                hb = asyncio.create_task(sampler(ac))
                try:
                    parse_status[:] = await _fire_parses(ac, token, requests)
                finally:
                    stop.set()
                    await hb
    except Exception as exc:  # noqa: BLE001 - 测量脚本要把故障如实报成退出码 2
        print(f"[ERROR] 测量中止: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc

    result: dict[str, Any] = {
        "mode": "in-process-asgi" if url is None else "real-server",
        "probe": probe,
        "requests": requests,
        "slow_seconds": slow_seconds if url is None else None,
        "stubbed_parser": url is None,
        "login_ok": login_ok,
        "parse_statuses_ok": sum(1 for s in parse_status if s == 200),
        "parse_statuses_nonok": [s for s in parse_status if s != 200],
        "threshold_ms": P99_THRESHOLD_MS,
        "min_samples_required": MIN_SAMPLES,
        "probe_failures": len(probe_failures),
    }
    result.update(_describe(samples_ms, stamps))

    if probe_failures:
        # 验收本体不许在探针没成功过时给出结论：任何一次非 200 / 异常都让整轮测量作废。
        first = probe_failures[0]
        print(
            f"[ERROR] 探针 {probe} 有 {len(probe_failures)} 次非 200/异常样本，"
            f"第一次 status={first['status']} body={first['body']!r} —— "
            "这些样本已从百分位里剔除，整轮测量按 exit 2 作废（不是 P99 的结论）。",
            file=sys.stderr,
        )
        result["verdict"] = "PROBE_FAILED"
        result["probe_first_failure"] = first
        return result, 2

    vacuous = (
        len(samples_ms) < MIN_SAMPLES
        or (url is None and (calls is None or len(calls) != requests))
        or (url is None and not login_ok)
    )
    if vacuous:
        result["verdict"] = "VACUOUS"
        if url is None and calls is not None:
            result["stub_calls"] = len(calls)
        return result, 3
    if result["parse_statuses_nonok"]:
        # 有解析请求失败：循环没被占死的结论就不成立（可能整批 4xx/5xx 根本没进解析池）
        result["verdict"] = "VACUOUS"
        return result, 3
    result["verdict"] = "PASS" if result["pass_p99_under_threshold"] else "FAIL"
    return result, (0 if result["pass_p99_under_threshold"] else 1)


async def _resolve_token(
    ac: Any, url: str | None, token: str | None, username: str, password: str
) -> tuple[bool, str | None]:
    """拿到可用的 Bearer。

    in-process 模式默认走一次真实登录（`get_current_user` 自 P1-2 起**以数据库为准**，
    手工签发的 token 必须带真实用户 id，登录是最老实的做法）；给了 `--token` 就直接用。
    """
    if token:
        return True, token
    if url is not None:
        # 真服务器模式：先试登录，失败就退回"只采样不压解析"，并在结果里写明
        pass
    r = await ac.post("/api/v1/auth/login", json={"username": username, "password": password})
    if r.status_code != 200:
        print(
            f"[ERROR] 登录失败 HTTP {r.status_code}: {r.text[:200]}",
            file=sys.stderr,
        )
        return False, None
    tok = r.json().get("data", {}).get("access_token")
    if not tok:
        print("[ERROR] 登录响应里没有 access_token", file=sys.stderr)
        return False, None
    return True, str(tok)


async def _fire_parses(ac: Any, token: str | None, requests: int) -> list[int]:
    """并发 N 份解析。token 缺失时不压（避免把 401 洪水当成"解析期间的循环"）。"""
    if token is None:
        return []
    headers = {"Authorization": f"Bearer {token}"}

    async def one(i: int) -> int:
        r = await ac.post(
            "/api/v1/documents/parse",
            headers=headers,
            files={"file": (f"probe{i}.pdf", b"%PDF-1.4\n", "application/pdf")},
        )
        return r.status_code

    return list(await asyncio.gather(*(one(i) for i in range(requests))))


def _print_human(result: dict[str, Any]) -> None:
    print(f"模式: {result['mode']}  探针: {result['probe']}  并发解析: {result['requests']}")
    if result["mode"] == "in-process-asgi":
        print(
            f"慢解析桩: DocumentService._extract_pdf_text_sync = sleep({result['slow_seconds']}s)"
            f"（在专用解析线程池里跑），实际调用 {result.get('stub_calls', result['requests'])} 次"
        )
    else:
        print(
            "真实服务器模式：未打桩。数值随上传文件/机器负载/OCR 后端漂，"
            "在没有慢解析 feature flag 或测试专用路由之前不能当验收依据。"
        )
    print(
        f"样本数: {result['samples']}  均值: {result['mean_ms']} ms  "
        f"P50: {result['p50_ms']} ms  P95: {result['p95_ms']} ms  P99: {result['p99_ms']} ms"
    )
    print(
        f"最差单次: {result['max_ms']} ms  最差空洞: {result['worst_gap_ms']} ms  "
        f">200ms 空洞数: {result['gap_count_over_200ms']}"
    )
    print(
        f"解析 200: {result['parse_statuses_ok']}/{result['requests']}"
        f"（非 200: {result['parse_statuses_nonok'] or '无'}）"
    )
    if result.get("probe_failures"):
        first = result.get("probe_first_failure") or {}
        print(
            f"探针非 200/异常: {result['probe_failures']} 次 —— "
            f"第一次 status={first.get('status')} body={first.get('body')!r}",
            file=sys.stderr,
        )
    # 结论必须与样本数一起印出来（F-3）：最近秩 P99 在小 n 下就是最大值本身，
    # 不写明 n 就会把"一次抖动"读成"百分位结论"（/readyz 那个 447ms 单点正是这么被误读的）。
    n = int(result["samples"])
    print(
        f"判定: {result['verdict']} —— P99 {result['p99_ms']} ms "
        f"{'<' if result['pass_p99_under_threshold'] else '>='} {P99_THRESHOLD_MS} ms"
        f"（探针样本 n={n}）"
    )
    if n < SAMPLE_WARN_BELOW:
        print(
            f"[WARN] 探针样本只有 {n} 个（< {SAMPLE_WARN_BELOW}）：最近秩 P99 在这个 n 下"
            "就等于最大值，读不出尾部行为；这是样本量的事实，不是可以去调的阈值。",
            file=sys.stderr,
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--requests", type=int, default=DEFAULT_REQUESTS, help="并发解析份数")
    parser.add_argument("--url", default=None, help="真实服务器模式（不打桩）")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出，便于后续 CI 消费")
    parser.add_argument(
        "--probe", choices=("healthz", "readyz"), default="healthz",
        help="采样探针；默认 /healthz（纯循环存活性），见模块 docstring 的口径差异",
    )
    parser.add_argument("--slow-seconds", type=float, default=DEFAULT_SLOW_SECONDS,
                        help="in-process 桩的单次阻塞时长（默认 0.2）")
    parser.add_argument("--interval", type=float, default=DEFAULT_SAMPLE_INTERVAL,
                        help="采样间隔秒数（默认 0.005）")
    parser.add_argument("--token", default=None, help="直接给 Bearer，跳过登录")
    parser.add_argument("--username", default=_ADMIN_USER)
    parser.add_argument("--password", default=_ADMIN_PASSWORD)
    parser.add_argument("--workdir", default=str(DEFAULT_WORKDIR),
                        help="临时装配目录（必须在仓库外，不许写 data/ 或 logs/）")
    args = parser.parse_args(argv)

    if args.requests < 1:
        print("[ERROR] --requests 必须 >= 1", file=sys.stderr)
        return 2
    if args.url is not None and args.slow_seconds != DEFAULT_SLOW_SECONDS:
        print("[WARN] --url 模式不打桩，--slow-seconds 被忽略", file=sys.stderr)

    probe_path = f"/{args.probe}"
    calls: list[str] | None = None

    if args.url is None:
        _prepare_env(Path(args.workdir))
        # 必须在 import app.main 之后再打桩：import 链会读 DocumentService 类，
        # 桩替换的是类属性，与实例无关，因此对端点内 `DocumentService()` 同样生效。
        # 返回的计数器用来证伪"空测"：桩没被调到 N 次，P99 数字毫无意义。
        _stub_fn, calls = _install_slow_pdf_parser(args.slow_seconds)
        del _stub_fn  # 只需要留桩的调用计数器

    try:
        result, code = asyncio.run(
            _measure(
                requests=args.requests,
                slow_seconds=args.slow_seconds,
                interval=args.interval,
                probe=probe_path,
                url=args.url,
                token=args.token,
                username=args.username,
                password=args.password,
                calls=calls,
            )
        )
    finally:
        if args.url is None:
            shutil.rmtree(Path(args.workdir), ignore_errors=True)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        _print_human(result)
    return code


if __name__ == "__main__":
    sys.exit(main())
