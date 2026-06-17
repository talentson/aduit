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

import os
import socket
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import HTTPException as FastAPIHTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded

from app.api.v1.router import router as v1_router
from app.core.config import get_settings
from app.core.container import init_container
from app.core.exceptions import AppError
from app.core.logging import get_logger, setup_logging
from app.core.middleware_setup import register_middlewares
from app.core.startup import run_startup_checks


logger = get_logger("audit")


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

    # 1. 数据库初始化 — 快速失败，不降级
    try:
        await db.init()
        logger.info("数据库初始化完成 (%s)", "sqlite" if settings.is_sqlite else "postgresql")
    except Exception as e:
        logger.critical("数据库初始化失败，服务无法启动: %s", e, exc_info=True)
        raise

    # 2. 默认管理员
    try:
        from app.scripts.bootstrap import ensure_default_admin, ensure_demo_data
        await ensure_default_admin(settings, db)
        # 演示数据非关键
        try:
            await ensure_demo_data(settings, db)
        except Exception as e:
            logger.warning("演示数据初始化失败 (非致命): %s", e)
    except Exception as e:
        logger.error("管理员初始化失败 — 认证功能可能不可用: %s", e, exc_info=True)
        # 管理员初始化失败不阻断启动（可能是首次启动数据库连接问题）

    logger.info(
        "服务就绪 - 端口: %s | 环境: %s | 调试: %s",
        settings.effective_port, settings.env, settings.debug,
    )

    yield

    # 关闭
    logger.info("正在关闭服务...")
    try:
        await db.close()
        logger.info("数据库连接已关闭")
    except Exception as e:
        logger.warning("关闭数据库时出错: %s", e)


def create_app() -> FastAPI:
    """应用工厂 - 单一入口,所有配置/容器在此绑定。

    R0 重构: 不再吞异常。任何错误必须抛出,让 uvicorn 立即失败。
    """
    # 1. 配置
    settings = get_settings()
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

    app = FastAPI(
        title="审计系统",
        version=settings.version,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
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

    @app.get("/readyz", include_in_schema=False)
    async def _readyz():
        """Readiness 探针 - 服务是否已就绪接收流量。"""
        try:
            db = container.database()
            health = await db.health()
            if health.get("status") != "connected":
                return JSONResponse(
                    status_code=503,
                    content={"status": "not_ready", "reason": "database", "detail": health},
                )
            return JSONResponse({"status": "ready"})
        except Exception as e:
            return JSONResponse(
                status_code=503,
                content={"status": "not_ready", "reason": str(e)},
            )


    # 8. 异常处理 — 单一权威 handler,无死代码
    from app.api.error_handler import (
        app_error_handler,
        http_exception_handler,
        rate_limit_exception_handler,
        unhandled_exception_handler,
        validation_exception_handler,
    )
    from fastapi.exceptions import RequestValidationError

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

    # R3: 在 run() 内部创建 app,避免模块级导入时立即初始化
    app = create_app()

    uvicorn.run(
        app,
        host=host,
        port=port,
        reload=False,  # R0: 禁用 reload 避免双重进程 SQLite 锁
        workers=1,  # 单 worker 避免 SQLite 锁
    )


if __name__ == "__main__":
    run()
