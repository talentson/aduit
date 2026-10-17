"""Health check API routes - 薄路由层,业务逻辑在 app.core.health。

设计要点:
  - / 端点:无需任何依赖,启动探针
  - /ready 端点:综合检查所有外部依赖
  - /detailed 端点:带内存/CPU 信息的详细健康报告
  - /config 端点 (R21): 显示脱敏后的配置(仅管理员可见)
  - 所有业务逻辑委托给 HealthChecker

Round 20 增强:
  - 业务逻辑全部下移到 app.core.health
  - 路由层仅做: 参数注入 + 序列化 + 状态码决策

修复要点:
  - 核心依赖(app.core.health, app.core.secrets)导入失败时提供 fallback
  - 确保健康检查端点永远可以响应
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse

from app.api.deps import require_admin
from app.api.response import api_success
from app.core.exceptions import AppError
from app.core.logging import get_logger

logger = get_logger("audit.health_api")
router = APIRouter()

# ─── 安全导入核心依赖(模块不可用时提供 fallback) ───
try:
    from app.core.health import get_health_checker
except ImportError:
    logger.warning("app.core.health 导入失败,健康检查将使用降级模式")

    def get_health_checker(**kwargs):  # type: ignore[misc]
        """Fallback:返回一个最小可用的 mock checker。"""
        return _FallbackHealthChecker()


try:
    from app.core.secrets import SENSITIVE_FIELDS, masked_settings_dict
except ImportError:
    logger.warning("app.core.secrets 导入失败,/config 端点将使用降级模式")

    def masked_settings_dict(fields=None):  # type: ignore[misc]
        return {"error": "secrets module unavailable"}

    SENSITIVE_FIELDS: tuple[str, ...] = ()


class _FallbackHealthChecker:
    """当 app.core.health 不可用时的降级检查器 — 确保端点永远可响应。"""

    def basic(self) -> dict:
        return {
            "status": "degraded",
            "service": "audit-system",
            "message": "health checker unavailable (fallback mode)",
        }

    async def collect_readiness(self):
        return _FallbackHealthReport()

    async def collect_full(self):
        return _FallbackHealthReport()


class _FallbackHealthReport:
    """降级健康报告 — 表示服务可用但健康检查模块不可用。"""

    @property
    def is_ready(self) -> bool:
        return False

    def checks_summary(self) -> dict[str, str]:
        return {"health_checker": "unavailable"}

    def to_dict(self) -> dict:
        return {
            "status": "degraded",
            "message": "health checker module unavailable",
            "checks": {"health_checker": "unavailable"},
        }


@router.get("/", summary="Basic health check")
async def root_health(request: Request):
    """基础健康检查 - 启动探针。无需数据库。

    修复:即使 get_health_checker() 抛异常也返回降级响应。
    """
    try:
        checker = get_health_checker()
        return api_success(data=checker.basic())
    except AppError:
        raise
    except Exception as e:
        logger.warning("基础健康检查异常,返回降级响应: %s", e)
        return api_success(data={
            "status": "degraded",
            "service": "audit-system",
            "message": f"health check error: {e}",
        })


@router.get("/live", summary="Liveness probe")
async def liveness(request: Request, response: Response):
    """存活探针 — 永远返回 ok(只要进程在运行)。"""
    # R39: probes must never be cached by intermediaries, else a stale "ok"
    # could mask a dead process. no-store keeps probe results fresh.
    response.headers["Cache-Control"] = "no-store"
    return api_success(data={"status": "ok"})


@router.get("/ready", summary="Readiness probe")
async def readiness(request: Request):
    """Readiness 端点 - 综合检查所有依赖。

    核心依赖失败时返回 503;其他依赖降级不影响 200。

    修复:即使 checker 异常也返回 503 而非 500。
    """
    try:
        checker = get_health_checker()
        report = await checker.collect_readiness()
    except AppError:
        raise
    except Exception as e:
        logger.warning("就绪检查异常: %s", e)
        return JSONResponse(
            status_code=503,
            content={
                "code": 503,
                "message": "服务未就绪",
                "data": {
                    "status": "not_ready",
                    "checks": {"health_checker": f"error: {e}"},
                },
            },
        )

    if not report.is_ready:
        return JSONResponse(
            status_code=503,
            content={
                "code": 503,
                "message": "服务未就绪",
                "data": {
                    "status": "not_ready",
                    "checks": report.checks_summary(),
                },
            },
        )
    return api_success(data={"status": "ready", "checks": report.checks_summary()})


@router.get("/detailed", summary="Detailed health check")
async def detailed_health(request: Request):
    """详细健康检查 - 包含内存、CPU、运行时间、各服务状态。

    修复:即使 checker 异常也返回降级响应。
    """
    try:
        checker = get_health_checker()
        report = await checker.collect_full()
        data = report.to_dict()
        # 兼容旧字段名(checks vs services)
        data["checks"] = report.checks_summary()
        return api_success(data=data)
    except AppError:
        raise
    except Exception as e:
        logger.warning("详细健康检查异常,返回降级响应: %s", e)
        return api_success(data={
            "status": "degraded",
            "message": f"health check error: {e}",
            "checks": {"health_checker": "error"},
        })


@router.get("/ping", summary="Ping")
async def ping(request: Request, response: Response):
    """Ping 端点 — 永远返回 pong(最轻量探针)。"""
    # R39: probes must never be cached by intermediaries.
    response.headers["Cache-Control"] = "no-store"
    return api_success(data={"ping": "pong"})


@router.get("/config", summary="Show masked configuration (admin only)")
async def show_config(_admin: dict = Depends(require_admin)):
    """R21: 显示脱敏后的敏感配置 — 仅 admin 可访问。

    用于:
      - 运维诊断当前生效配置
      - 确认密钥已被加载(脱敏)

    修复:即使 secrets 模块异常也返回降级响应。
    """
    try:
        masked = masked_settings_dict()
        return api_success(data={
            "masked_fields": list(masked.keys()),
            "values": masked,
            "all_sensitive": list(SENSITIVE_FIELDS),
        })
    except AppError:
        raise
    except Exception as e:
        logger.warning("配置展示异常: %s", e)
        return api_success(data={
            "error": f"config unavailable: {e}",
            "masked_fields": [],
            "values": {},
            "all_sensitive": [],
        })


# 兼容:旧代码可能导入的符号
def _legacy_startup_time() -> float:
    try:
        from app.core.health import get_uptime_seconds
        return get_uptime_seconds()
    except AppError:
        raise
    except Exception:
        return 0.0
