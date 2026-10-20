"""Application entry point - 统一启动入口。

Round R0 重构 (2026-06-06):
  - 拆除模块级 _app_or_error() 静默 fallback(原行为: 创建失败时返回无 auth 路由的 minimal app)
  - 拆除文件锁 (data/.startup.lock) — 残留导致降级启动反而无业务路由
  - 拆除 _build_minimal_app() — 任何错误必须显式抛出,让 uvicorn 立即失败
  - 拆除 _record_startup_error / _read_startup_error / _clear_startup_error
  - 保留 /api/_health_ping (轻量探针,不依赖任何外部服务)

R8 增强 (2026-06-06):
  - lifespan 中给每个启动步骤加耗时埋点
  - 写入 data/.startup_report 的 steps 字段
  - 单步 > 2s 警告,总启动 > 10s 警告

启动顺序(关键):
  1. get_settings() - 配置单例
  2. setup_logging() - 日志格式生效
  3. init_container(settings) - 容器初始化
  4. run_startup_checks(settings, container) - 启动检查
  5. create_app() - 绑定中间件、路由、异常处理
  6. uvicorn 启动 lifespan - 数据库/向量库/LLM 预热
"""
from __future__ import annotations

import asyncio
import socket
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.exceptions import HTTPException as FastAPIHTTPException
from fastapi.responses import JSONResponse, PlainTextResponse
from slowapi.errors import RateLimitExceeded

from app.api.v1.router import router as v1_router
from app.core.config import Settings, get_settings
from app.core.container import init_container
from app.core.exceptions import AppError
from app.core.logging import get_logger, setup_logging
from app.core.middleware_setup import register_middlewares
from app.core.startup import run_startup_checks

logger = get_logger("audit")


async def _init_database(settings, db):
    try:
        await db.init()
        logger.info("数据库初始化完成 (%s)", "sqlite" if settings.is_sqlite else "postgresql")
    except Exception as e:
        logger.critical("数据库初始化失败，服务无法启动: %s", e, exc_info=True)
        raise


async def _init_default_admin(settings, db):
    try:
        from app.scripts.bootstrap import ensure_default_admin, ensure_demo_data
        await ensure_default_admin(settings, db)
        try:
            await ensure_demo_data(settings, db)
        except Exception as e:
            logger.warning("演示数据初始化失败 (非致命): %s", e)
    except Exception as e:
        logger.error("管理员初始化失败 — 认证功能可能不可用: %s", e, exc_info=True)


async def _init_vector_store(container, settings):
    if container.has("vector_store"):
        try:
            vs = container.vector_store()
            if vs is not None:
                await vs.initialize(env=settings.env, debug=settings.debug)
                if vs.is_available():
                    logger.info("Vector store initialized at startup")
                else:
                    logger.warning("Vector store unavailable at startup (degraded mode)")
        except Exception as e:
            logger.warning("Vector store startup init failed (non-fatal): %s", e)


def _init_llm_manager(container, settings):
    if container.has("llm_manager"):
        try:
            mgr = container.llm_manager()
            if mgr is not None:
                mgr.ensure_provider()
                logger.info("LLM provider initialized at startup: %s", settings.llm_provider)
        except Exception as e:
            logger.warning("LLM provider startup init failed (non-fatal): %s", e)


def _load_knowledge_graph():
    try:
        from app.core.knowledge_graph import get_global_graph
        g = get_global_graph()
        if g.load("./data/knowledge_graph.json"):
            logger.info("知识图谱已加载: %s", g.stats())
        else:
            logger.info("知识图谱无已保存数据，待构建")
    except Exception as e:
        logger.warning("知识图谱加载失败 (非致命): %s", e)


async def _init_knowledge_base(container):
    try:
        from app.core.knowledge_init import get_global_initializer
        ks = container.knowledge_service() if container.is_initialized("knowledge_service") else None
        initializer = get_global_initializer(ks)
        stats = await initializer.initialize()
        if stats.get("errors"):
            logger.warning("知识库初始化部分失败: %s", stats.get("errors"))
        else:
            logger.info(
                "知识库初始化完成: seed=%d vectors=%d graph_entities=%d semantic=%s",
                stats.get("seed_loaded", 0),
                stats.get("vectors_built", 0),
                stats.get("graph_entities", 0),
                stats.get("semantic_embedding", False),
            )
    except Exception as e:
        logger.warning("知识库自动初始化失败 (非致命,将使用空库): %s", e, exc_info=True)


def _init_case_library():
    try:
        from app.api.cases import init_case_library
        total = init_case_library()
        logger.info("审计案例库已就绪: %d 条案例", total)
    except Exception as e:
        logger.warning("审计案例库初始化失败 (非致命): %s", e, exc_info=True)


async def _shutdown_llm_manager(container):
    if container.is_initialized("llm_manager"):
        try:
            mgr = container.llm_manager()
            if mgr is not None and not getattr(mgr, "_closed", True):
                await mgr.aclose()
                logger.info("LLM manager closed")
        except Exception as e:
            logger.warning("关闭 LLM 管理器时出错: %s", e)


async def _shutdown_vector_store(container):
    if container.is_initialized("vector_store"):
        try:
            vs = container.vector_store()
            if vs is not None and getattr(vs, "_initialized", False):
                await vs.aclose()
                logger.info("Vector store closed")
        except Exception as e:
            logger.warning("关闭向量存储时出错: %s", e)


async def _shutdown_cache(container):
    if container.is_initialized("cache"):
        try:
            cache = container.cache()
            if cache is not None and hasattr(cache, "aclose"):
                await cache.aclose()
                logger.info("Cache closed")
        except Exception as e:
            logger.warning("关闭缓存时出错: %s", e)


async def _shutdown_database(db):
    try:
        await db.close()
        logger.info("数据库连接已关闭")
    except Exception as e:
        logger.warning("关闭数据库时出错: %s", e)


async def _shutdown_audit_buffer():
    """FIX-F: 关停前把内存缓冲里的审计事件冲进 `audit_events` 链，并把条数说出来。

    为什么必须有这一步（评审 finding 6，docs/KNOWN_GAPS.md N50）：
    `log_action()` 只把事件放进**进程缓冲**，真正的落库要等**下一条** `log()` 触发
    `flush()`（`app/core/audit_log.py:191-199`），仓库里没有定时器。而原先的关停序列只
    关 LLM / 向量库 / 缓存 / 数据库 —— 于是最多 500 条"await 已经成功返回"的留痕随进程
    一起消失，**连一行日志都没有**。对合规系统来说，"静默丢证据"比"丢证据"更糟。

    两个约定：
      - 必须排在 `_shutdown_database()` **之前**：flush 用的就是这条数据库连接
        （回归用例 `test_lifespan_flushes_the_audit_buffer_before_closing_the_database`）；
      - 失败绝不静默，但也不许把异常外抛：这里抛出去，后面的缓存/向量库/数据库就关不掉了，
        等于把"丢几条留痕"升级成"关停流程失败"。所以如实按 error 宣布丢失多少条。
    """
    try:
        from app.core.audit_log import get_audit_logger

        audit = get_audit_logger()
        pending = int(audit.stats()["buffer_size"])
        if pending == 0:
            logger.info("关停检查: 审计缓冲为空，无需 flush")
            return
        written = await audit.flush()
        logger.info("关停前审计缓冲已落链: %d/%d 条", written, pending)
        if written < pending:
            # flush() 内部已经把 DB 异常 logger.error(exc_info=True) 并把没写进去的条目
            # 退回缓冲；关停没有"下一次重试"，所以这里如实宣布有多少条随进程丢失。
            logger.error(
                "关停时仍有 %d 条审计事件未能写入链，将随进程丢失"
                "（累计写入失败次数见 /api/v1/dashboard/v2 的 audit stats；"
                "残余局限见 docs/KNOWN_GAPS.md N50）",
                pending - written,
            )
    except Exception as e:
        logger.error("关停时 flush 审计缓冲失败，缓冲内的事件可能随进程丢失: %s", e, exc_info=True)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """应用生命周期 - 启动/关闭统一入口。

    修复要点:
      - 数据库初始化失败时直接 raise，快速失败而非降级启动
      - 移除启动报告写入逻辑（诊断信息已通过日志输出）
      - 简化关闭逻辑
    """
    container = app.state.container
    settings = container.settings()
    db = container.database()

    await _init_database(settings, db)
    await _init_default_admin(settings, db)
    await _init_vector_store(container, settings)
    await asyncio.to_thread(_init_llm_manager, container, settings)
    await asyncio.to_thread(_load_knowledge_graph)
    await _init_knowledge_base(container)
    await asyncio.to_thread(_init_case_library)

    try:
        from app.workflow.engine import get_workflow_engine
        engine = get_workflow_engine()
        await engine._load_from_db()
    except Exception as e:
        logger.warning("工作流引擎恢复失败 (非致命): %s", e)

    logger.info(
        "服务就绪 - 端口: %s | 环境: %s | 调试: %s",
        settings.effective_port, settings.env, settings.debug,
    )

    yield

    logger.info("正在关闭服务...")
    try:
        await asyncio.sleep(1.0)
    except asyncio.CancelledError:
        pass

    # FIX-F: 审计缓冲必须**最先**冲掉 —— 它还依赖数据库连接，而下面几步会把连接关掉。
    await _shutdown_audit_buffer()
    await _shutdown_llm_manager(container)
    await _shutdown_vector_store(container)
    await _shutdown_cache(container)
    await _shutdown_database(db)


def resolve_worker_count(settings: Settings) -> int:
    """进程数策略（Phase 2 Task 2 B2）：SQLite 只能 1 个进程，且 >1 是**启动拒绝**。

    为什么不"允许但警告"，也不改成自动降级到 1：
      1. SQLite 是单写者文件库，多进程只会互相抢同一把文件写锁（`busy_timeout=30000`
         —— 实测在 `app/infrastructure/database.py:71` 的 PRAGMA 清单里，到点就是
         `database is locked`），这是 `docker-entrypoint.sh:47-49` 与
         `Dockerfile:18-21` 早就承认过的事实——原来 `--workers` 硬编码 2 而默认库是
         SQLite，正是那条冲突。
      2. 更要紧的是**证据链**：`app/services/chain_audit.py` 的审计哈希链要求
         "取号 → 读 `seq-1` → INSERT" 整段被一把**跨进程可见**的锁罩住。
         **PG 侧那把锁今天已经落地并实测过**（Phase 2 Task 6B：`acquire_chain_write_lock()`
         用事务级 `pg_advisory_xact_lock`，键见 `CHAIN_ADVISORY_LOCK_KEY`；
         用例 `tests/test_chain_concurrency.py`，真机判据 `scripts/prove_pg_readiness.py`
         的 F/G 组），所以"advisory lock 未落地"这句话**从 2026-10-20 起就不成立了**。
         它落地的是 **PG** 那一半：同一个函数在 SQLite 上是刻意的 **no-op**
         （SQLite 没有这个原语，docstring 自己写着串行化只剩"单写者库 + 引擎级 busy_timeout"），
         而 `_write_lock()` 那把进程内锁**按事件循环分桶**、跨连接与跨进程都不管事 ——
         所以 SQLite + 多进程仍是两个进程各持一把互不可见的锁，同 seq 双写/链断裂
         就回来了（Phase 1 清掉的那类缺陷，N46 记的坏形状）。
      3. 静默降级到 1 更糟：运维在编排里写了 `WORKERS=4`，进程却只跑 1 个，
         容量假设与故障域都错了还没人知道——必须让它起不来、看得见。

    PostgreSQL 时按 `settings.workers` 走 —— 但那道放行**今天没有吞吐数字**：
    链写锁持到调用方 COMMIT，多 worker 下它就是一个没人量过的全局排队点
    （**N76**：需要一条"N 个并发写 × M 个 worker"的测量；在那之前不许对外说
    "链支持多 worker 并发写"，今天被证明的只是单进程 8 路并发的正确性）。

    两个执行点：`run()` 无条件调用本函数；`create_app()` 经
    `enforce_worker_policy_at_startup()` 只在生产形态调用（边界为什么这么画，
    见那个函数的 docstring）。

    Raises:
        RuntimeError: SQLite + `workers > 1`。异常文本本身就是给运维看的处置说明。
    """
    requested = settings.workers
    if not settings.is_sqlite:
        return requested
    if requested > 1:
        raise RuntimeError(
            f"SQLite 部署下拒绝启动多进程：WORKERS={requested} > 1，而 DATABASE_URL 指向 SQLite"
            f"（{settings.database_url.split('://', 1)[0]}://…）。"
            "原因不是性能而是证据：审计哈希链要求取号与追加被跨进程可见的锁罩住，"
            "而 PG 侧那把 pg_advisory_xact_lock（app/services/chain_audit.py 的 "
            "acquire_chain_write_lock，Task 6B 已落地并实测）在 SQLite 上是刻意 no-op，"
            "chain_audit 的 _write_lock() 又是按事件循环分桶的进程内锁 —— 多进程会各自"
            "持锁并发追加同一条链（docs/KNOWN_GAPS.md N46 的 (ii) 已在 PG 闭合，"
            "SQLite 这一半没有对应原语）；SQLite 本身也只有单写者，"
            "多个进程只会抢同一把文件写锁。"
            "处置：单机 SQLite 请设 WORKERS=1；确需多进程先把 DATABASE_URL 切到 "
            "postgresql+asyncpg://，并按 docs/KNOWN_GAPS.md N76 补一次多 worker 吞吐测量。"
        )
    return 1


def enforce_worker_policy_at_startup(settings: Settings) -> None:
    """`create_app()` 侧的进程数守卫，**只在生产形态下拦**。

    为什么不无条件拦（这一条是本机实测逼出来的，不是妥协）：
    `python -m uvicorn app.main:app`（`Dockerfile:116-118`、`docker-entrypoint.sh:47-49`）
    是把 `--workers ${WORKERS}` 交给 uvicorn 决定的，应用进程**看不到**那个数字，
    只能读同一个 `WORKERS` 环境变量。而这个变量同时被开发机和测试装配读进
    `Settings`（本机 `./.env` 就是 `WORKERS=2` + SQLite 的非法组合）。若在
    `create_app()` 里无条件抛，`import app.main` 就会在收集阶段炸掉整个测试面
    （实测：`tests/test_api.py`、`tests/test_core.py` 两条都成 collection error），
    而 pytest-xdist 的 worker 进程本身也是 multiprocessing 子进程 —— 任何"从子进程
    形态反推"的技巧都会在那儿再次误伤。

    所以边界画在**部署形态**上：
      - `run()`（console_scripts）：无条件执行策略，SQLite + WORKERS>1 直接拒绝；
      - `create_app()`：`settings.is_production`（ENV=production 且非 debug）时执行同一策略
        —— 这覆盖 compose/Dockerfile 那条 CLI 启动路径（它们的 ENV 就是 production）；
      - 开发/测试形态：不拦启动，但 `resolve_worker_count()` 仍然会把非法值报出来，
        所以显式跑 `python -m app.main` 依旧起不来（用例钉住了这两半）。
    """
    if settings.is_production:
        resolve_worker_count(settings)


def create_app() -> FastAPI:
    """应用工厂 - 单一入口,所有配置/容器在此绑定。

    R0 重构: 不再吞异常。任何错误必须抛出,让 uvicorn 立即失败。
    """
    # 1. 配置
    settings = get_settings()
    # 1a. 进程数策略必须在任何副作用之前：容器初始化会建目录、连库，
    #     而"SQLite + WORKERS>1"根本不该被允许跑到那一步
    #     （生产形态下拒绝，边界与理由见 enforce_worker_policy_at_startup）。
    enforce_worker_policy_at_startup(settings)
    # 2. 日志
    setup_logging(level=settings.log_level)
    # 3. 容器 (基于 settings 单例)
    container = init_container(settings)
    # 4. 启动检查
    run_startup_checks(settings, container)

    logger.info(
        "Audit System v%s starting on %s:%s (env=%s, db=%s)",
        settings.version, settings.host, settings.effective_port,
        settings.env, "sqlite" if settings.is_sqlite else "postgresql",
    )

    # Swagger/ReDoc/OpenAPI 会结构化地暴露全部端点、参数模型与校验规则，
    # 相当于给攻击者一张地图；生产环境关闭，开发/测试保留。
    expose_api_docs = not settings.is_production

    app = FastAPI(
        title="审计系统",
        version=settings.version,
        docs_url="/api/docs" if expose_api_docs else None,
        redoc_url="/api/redoc" if expose_api_docs else None,
        openapi_url="/api/openapi.json" if expose_api_docs else None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.container = container

    # 5. 中间件
    register_middlewares(app, settings)

    # 6. 路由
    app.include_router(v1_router, prefix="/api/v1")

    # 7. 轻量探针(无认证,作为最外层探活点)
    @app.get("/api/_health_ping", include_in_schema=False)
    async def _health_ping():
        """最简化健康探针 - 不依赖任何外部服务。"""
        return JSONResponse({"status": "ok"})

    # R37: k8s 风格探针 — 路径不依赖 /api/v1 前缀
    @app.get("/healthz", include_in_schema=False)
    async def _healthz():
        """Liveness 探针 - 进程是否还活着。永远返回 200。"""
        return JSONResponse({"status": "ok", "version": settings.version})

    # R71-R80: readiness probe timeout — each dependency check capped at <1s
    # so a hung DB/LLM/vector call cannot stall k8s rollout.
    _READY_CHECK_TIMEOUT_S = 0.9

    async def _check_dependency_with_timeout(name: str, coro) -> dict:
        """Run a single dependency health check with a hard timeout.

        Returns a dict: {"name": name, "status": "ok"|"down", ...detail}.
        Never raises — timeouts/failures are captured as "down".
        """
        try:
            result = await asyncio.wait_for(coro, timeout=_READY_CHECK_TIMEOUT_S)
            return {"name": name, "status": "ok", **(result or {})}
        except TimeoutError:
            return {"name": name, "status": "down", "reason": "timeout"}
        except Exception as e:  # noqa: BLE001
            return {"name": name, "status": "down", "reason": str(e)}

    async def _collect_dependency_statuses() -> dict:
        """Collect status of all critical dependencies in parallel.

        Checks: database, cache, vector_store, llm.
        Each check is independently timeout-protected.
        """
        async def _check_db() -> dict:
            db = container.database()
            health = await db.health()
            return {"detail": health}

        async def _check_cache() -> dict:
            cache = container.cache()
            health = await cache.health()
            return {"detail": health}

        async def _check_vector() -> dict:
            try:
                from app.infrastructure.vector.store import chromadb_pool
                return {"healthy": chromadb_pool.is_healthy()}
            except Exception as e:  # noqa: BLE001
                return {"healthy": False, "reason": str(e)}

        async def _check_llm() -> dict:
            if not container.has("llm_manager"):
                return {"available": False, "reason": "llm_manager not registered"}
            mgr = container.llm_manager()
            primary = getattr(mgr, "primary", None)
            provider = getattr(primary, "provider_name", None) if primary else None
            return {"available": mgr is not None, "provider": provider}

        db_status, cache_status, vector_status, llm_status = await asyncio.gather(
            _check_dependency_with_timeout("database", _check_db()),
            _check_dependency_with_timeout("cache", _check_cache()),
            _check_dependency_with_timeout("vector_store", _check_vector()),
            _check_dependency_with_timeout("llm", _check_llm()),
        )
        return {
            "database": db_status,
            "cache": cache_status,
            "vector_store": vector_status,
            "llm": llm_status,
        }

    @app.get("/readyz", include_in_schema=False)
    async def _readyz():
        """Readiness 探针 - 服务是否已就绪接收流量。

        R71-R80: checks all critical dependencies (DB, cache, vector, LLM)
        in parallel with a <1s per-check timeout. DB/cache are required for
        readiness; vector/LLM degraded states do not block traffic.
        """
        try:
            deps = await _collect_dependency_statuses()
        except Exception as e:  # noqa: BLE001
            return JSONResponse(
                status_code=503,
                content={"status": "not_ready", "reason": str(e)},
            )

        db_ok = deps["database"]["status"] == "ok"
        cache_ok = deps["cache"]["status"] == "ok"
        if not (db_ok and cache_ok):
            return JSONResponse(
                status_code=503,
                content={
                    "status": "not_ready",
                    "reason": "critical dependency down",
                    "dependencies": deps,
                },
            )
        return JSONResponse({"status": "ready", "dependencies": deps})

    @app.get("/healthz/dependencies", include_in_schema=False)
    async def _healthz_dependencies():
        """R71-R80: per-dependency status breakdown.

        Returns the status of each dependency (database, cache, vector_store,
        llm) with a top-level 'status' of 'ok'/'degraded'/'down'. Always 200
        so it can be used for diagnostics without triggering alerts.
        """
        deps = await _collect_dependency_statuses()
        statuses = [d["status"] for d in deps.values()]
        if all(s == "ok" for s in statuses):
            overall = "ok"
        elif any(s == "down" for s in statuses):
            overall = "degraded"
        else:
            overall = "degraded"
        return JSONResponse({"status": overall, "dependencies": deps})


    # 9. Prometheus /metrics 端点
    from app.api.deps import require_metrics_access

    @app.get(
        "/metrics",
        include_in_schema=False,
        dependencies=[Depends(require_metrics_access)],
    )
    async def _prometheus_metrics():
        """Prometheus 指标端点 - 暴露所有收集的指标。

        受 require_metrics_access 保护：这里输出的路由名与延迟分布等同于内部拓扑。
        """
        from app.observability.prometheus_metrics import generate_metrics, get_content_type
        return PlainTextResponse(
            content=generate_metrics(),
            media_type=get_content_type(),
        )

    # 8. 异常处理 — 单一权威 handler,无死代码
    from fastapi.exceptions import RequestValidationError

    from app.api.error_handler import (
        app_error_handler,
        http_exception_handler,
        rate_limit_exception_handler,
        unhandled_exception_handler,
        validation_exception_handler,
    )

    app.add_exception_handler(FastAPIHTTPException, http_exception_handler)
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(RateLimitExceeded, rate_limit_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)  # 兜底,最后注册

    return app


# ─── R2-R4: 内联端口检测 (避免依赖 scripts/port_check) ───



def _is_port_in_use(host: str, port: int) -> tuple[bool, str]:
    """检查端口是否被占用,返回 (in_use, info)。"""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(0.5)
    try:
        result = sock.connect_ex((host, port))
        if result == 0:
            return True, f"端口 {port} 已被占用"
        return False, f"端口 {port} 可用"
    except Exception as e:
        return True, f"端口检测异常: {e}"
    finally:
        try:
            sock.close()
        except Exception:
            pass


def _find_available_port(host: str, start: int, max_tries: int = 10) -> int | None:
    """从 start 开始探测,找到第一个可用端口。"""
    for port in range(start, start + max_tries):
        in_use, _ = _is_port_in_use(host, port)
        if not in_use:
            return port
    return None


def run() -> None:
    """console_scripts 入口,供 pyproject.toml 调用。

    R3 重构 (2026-06-12):
      - 移除模块级 app 实例化,在 run() 内部创建
      - 端口检测内联,消除 scripts/port_check 依赖
      - 使用 uvicorn.run(app, ...) 传入 app 对象,避免二次 import

    R1 修复 (2026-06-23):
      - 恢复模块级 app 单例,使 `uvicorn app.main:app` 可用
      - 懒加载: 仅在 import 时创建一次,后续 run() 复用
    """
    import uvicorn
    settings = get_settings()

    # R2: 端口冲突检测 + 自动避让 (基于 effective_port)
    host = settings.host
    port = settings.effective_port
    in_use, info = _is_port_in_use(host, port)
    if in_use:
        print(f"[WARN] {info}; 尝试下一个端口...")
        new_port = _find_available_port(host, port + 1, max_tries=10)
        if new_port is None:
            print(f"[ERROR] {host}:{port}-{port+10} 全被占用,无法启动")
            raise SystemExit(2)
        port = new_port
        print(f"[INFO] 自动切换到端口 {port}")

    # R12: Reuse module-level app singleton (already created at import time).
    # Avoids double initialization (container, settings, startup checks).
    # Phase 1 Task 5（R7）：这里原来还有一段 "app is None 时重试 create_app()" 的兜底，
    # 现在删掉是刻意的 —— 模块级创建失败已经改成"打印原因后重新抛出"，导入本身就失败，
    # `app` 能存在就一定不是 None，留着那个分支只会读成"还有另一条静默续命的路"。
    #
    # Phase 2 Task 2 B2：这里原来是硬编码 `workers=1`（注释只写"避免 SQLite 锁"）。
    # 现在按 `resolve_worker_count()` 决定：SQLite 必须 1 且 WORKERS>1 直接拒绝启动，
    # PostgreSQL 才尊重 settings.workers。拒绝的理由是证据链而不是性能，
    # 见该函数的 docstring（SQLite 侧没有跨进程可见的链锁；PG 侧那把
    # pg_advisory_xact_lock 已由 Task 6B 落地并实测，剩下的账是 N76 的多 worker 吞吐）。
    workers = resolve_worker_count(settings)
    uvicorn.run(
        app,
        host=host,
        port=port,
        reload=False,  # R0: 禁用 reload 避免双重进程 SQLite 锁
        workers=workers,
    )


# ─── R1: 模块级 app 单例 ───
# 使 `uvicorn app.main:app` 能直接启动。
# Phase 1 Task 5（R7 / 完成定义 #5）：配置错误必须让**导入本身失败**。
# 旧写法是 `except Exception: app = None` 加一行 stderr 打印，注释写着"让 uvicorn 报清晰
# 错误"——实测并不成立：`python -m uvicorn app.main:app`（`docker-entrypoint.sh:47`、
# `Dockerfile:116` 用的就是这条命令）照样把端口监听起来，此后每个请求都是
# 500 `TypeError: 'NoneType' object is not callable`。那不是"拒绝启动"，是一个看起来
# 活着、实则全盘失败的进程，而生产要能分辨这两件事。
# 现在：先把可读原因打到 stderr（保留运维要看到的那句话），再把异常抛出去，
# 加载阶段即退出非零 —— 缺 DEEPSEEK_API_KEY 这类配置错误从此起不来。
try:
    app = create_app()
except Exception as _app_init_exc:  # pragma: no cover - 启动失败路径
    import sys
    print(f"[FATAL] 应用初始化失败: {_app_init_exc}", file=sys.stderr)
    raise


if __name__ == "__main__":
    run()
