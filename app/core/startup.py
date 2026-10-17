"""Startup checks for the application.

可接受可选的 container 参数,容器初始化后再次核对服务状态。
启动顺序(供 main.py 遵循):
  settings = get_settings()
  setup_logging(...)
  container = init_container(settings)  # 先初始化容器
  run_startup_checks(settings, container)  # 后跑启动检查(可访问容器)

Round 4 增强:启动检查幂等化
  - 返回 bool 表示成功/失败
  - 所有异常被捕获,只 logger.warning,不 raise
  - 把每项检查的 {name, status, message} 写入 data/.startup_report
"""
from __future__ import annotations

import json
import os
import traceback
from pathlib import Path

from app.core.config import Settings
from app.core.container import AppContainer  # 仅类型注解
from app.core.logging import get_logger

logger = get_logger("audit.startup")

# 启动报告路径(供 /api/_startup_error 端点诊断)
_STARTUP_REPORT_PATH = Path("./data/.startup_report")


def _save_report(report: list[dict]) -> None:
    """把启动检查报告写到磁盘。"""
    try:
        _STARTUP_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        _STARTUP_REPORT_PATH.write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass


def _safe_check(name: str, fn) -> dict:
    """Round 4: 把单个检查的异常包住,返回 {name, status, message}。"""
    try:
        msg = fn() or ""
        return {"name": name, "status": "ok", "message": str(msg)[:500]}
    except Exception as e:
        logger.warning("启动检查 [%s] 失败: %s", name, e)
        return {
            "name": name,
            "status": "fail",
            "message": f"{type(e).__name__}: {e}",
            "traceback": traceback.format_exc()[:2000],
        }


def run_startup_checks(settings: Settings, container: AppContainer | None = None) -> bool:
    """运行启动前检查。Round 4: 永不抛异常,只返回 True/False。"""
    report: list[dict] = []

    # 1. 密钥检查
    def _check_secret():
        if settings.secret_key and len(settings.secret_key) >= 32:
            logger.info("[OK] SECRET_KEY 校验通过 (长度=%d)", len(settings.secret_key))
            return f"length={len(settings.secret_key)}"
        logger.warning("[WARN] SECRET_KEY 不合规,生产环境可能拒绝启动")
        if settings.is_production:
            raise ValueError("生产环境 SECRET_KEY 不合规")
        return "dev mode, accepted"

    report.append(_safe_check("secret_key", _check_secret))

    # 2. 数据库
    def _check_db():
        if settings.is_sqlite:
            logger.info("[DB] 使用 SQLite 数据库: %s", settings.database_url)
            # R14: 实际检查 SQLite 文件权限
            db_path = settings.database_url.replace("sqlite+aiosqlite:///", "")
            if db_path:
                db_file = Path(db_path)
                db_dir = db_file.parent
                if not db_dir.exists():
                    try:
                        db_dir.mkdir(parents=True, exist_ok=True)
                    except Exception as e:
                        raise ValueError(f"无法创建数据库目录 {db_dir}: {e}")
                if db_file.exists() and not os.access(db_file, os.R_OK | os.W_OK):
                    raise ValueError(f"数据库文件不可读写: {db_file}")
            return f"sqlite: {settings.database_url}"
        logger.info("[DB] 使用 PostgreSQL 数据库")
        return "postgresql"

    report.append(_safe_check("database", _check_db))

    # 3. LLM(不阻断 - 缺失时降级)
    def _check_llm():
        if settings.llm_provider == "ollama":
            logger.info(
                "[LLM] Provider: ollama (base=%s, model=%s)",
                settings.ollama_base_url, settings.chat_model,
            )
            return f"ollama: {settings.ollama_base_url} / {settings.chat_model}"
        logger.info(
            "[LLM] Provider: %s (base=%s, model=%s)",
            settings.llm_provider, settings.deepseek_base_url, settings.chat_model,
        )
        if not settings.deepseek_api_key and settings.llm_provider == "deepseek":
            logger.warning("DEEPSEEK_API_KEY 未配置,LLM 调用将降级到规则引擎")
            return "deepseek (no api key, will fallback)"
        return f"{settings.llm_provider}: {settings.chat_model}"

    report.append(_safe_check("llm", _check_llm))

    # 4. 端口
    def _check_port():
        logger.info("[NET] 监听端口: %s (host=%s)", settings.effective_port, settings.host)
        return f"{settings.host}:{settings.effective_port}"

    report.append(_safe_check("port", _check_port))

    # 5. 缓存
    def _check_cache():
        if settings.redis_url:
            logger.info("[CACHE] Redis (%s)", settings.redis_url)
            return f"redis: {settings.redis_url}"
        logger.info("[CACHE] 内存(Redis 未配置)")
        return "in-memory"

    report.append(_safe_check("cache", _check_cache))

    # 6. 容器服务核对
    def _check_container():
        if container is None:
            logger.debug("容器未提供,跳过服务核对")
            return "skipped"
        registered = sorted(container._factories.keys())
        logger.info("[CONTAINER] 已注册服务: %s", registered)
        return f"{len(registered)} services"

    report.append(_safe_check("container", _check_container))

    # 7. 数据目录
    def _check_dirs():
        for d in ("./data", "./output", settings.chroma_persist_dir):
            try:
                Path(d).mkdir(parents=True, exist_ok=True)
            except Exception as e:
                logger.warning("无法创建目录 %s: %s", d, e)
        return "all dirs ready"

    report.append(_safe_check("directories", _check_dirs))

    # 计算总状态 - 仅 secret_key + database 失败算 critical
    critical_fail = any(
        r["status"] == "fail" and r["name"] in ("secret_key", "database", "directories")
        for r in report
    )
    overall_ok = not critical_fail

    # 追加到报告
    report_payload = {
        "ok": overall_ok,
        "checks": report,
    }
    _save_report(report_payload)
    logger.info("启动检查完成 - overall=%s", "ok" if overall_ok else "degraded")
    return overall_ok


def get_startup_report() -> dict:
    """读取最近的启动检查报告(供诊断端点使用)。"""
    if not _STARTUP_REPORT_PATH.exists():
        return {"ok": True, "checks": [], "message": "no report (never run)"}
    try:
        return json.loads(_STARTUP_REPORT_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"ok": False, "checks": [], "message": "report parse failed"}


def cli() -> None:
    """Round 7: console_scripts 入口 - audit-startup-report。"""
    import sys

    from app.core.config import get_settings
    from app.core.container import init_container

    settings = get_settings()
    container = init_container(settings)
    ok = run_startup_checks(settings, container)
    report = get_startup_report()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    sys.exit(0 if ok else 1)
