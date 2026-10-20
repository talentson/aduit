"""Round 18 — pytest 共享 fixtures。

集中管理:
  - 临时数据库
  - 默认 settings
  - FastAPI TestClient
  - Auth headers
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

# 把项目根加入 path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 模块级固定测试凭据(必须在任何 Settings 实例化之前)
# 与 tests/test_e2e_core.py 中硬编码的登录密码保持一致
os.environ.setdefault("DEFAULT_ADMIN_PASSWORD", "Audit@2026!")


# ─── 重要:测试前清理 data/.startup.lock + 设置 SKIP_LOCK ───
@pytest.fixture(scope="session", autouse=True)
def setup_test_env():
    # 跳过文件锁(测试用 in-memory/临时 DB,不需要)
    os.environ["SKIP_STARTUP_LOCK"] = "1"
    # 测试环境强制使用 Mock LLM,避免连接 Ollama/OpenAI 重试导致超时
    os.environ.setdefault("LLM_PROVIDER", "mock")
    os.environ.setdefault("LLM_FALLBACK_PROVIDER", "mock")
    # 清理残留锁
    lock = Path("./data/.startup.lock")
    if lock.exists():
        try:
            lock.unlink()
        except Exception:
            pass
    yield
    # 清理
    os.environ.pop("SKIP_STARTUP_LOCK", None)


# ─── Settings / DB fixtures ───
@pytest.fixture(scope="session")
def project_root() -> Path:
    return Path(__file__).resolve().parent.parent


@pytest.fixture
def temp_db_dir() -> Path:
    """临时数据库目录,自动清理。"""
    d = Path(tempfile.mkdtemp(prefix="audit_test_"))
    yield d
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def isolated_settings(temp_db_dir: Path, monkeypatch):
    """隔离的 Settings 实例,使用临时 DB。"""
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{temp_db_dir}/test.db")
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(temp_db_dir / "chroma"))
    monkeypatch.setenv("UPLOAD_DIR", str(temp_db_dir / "uploads"))
    monkeypatch.setenv("LOG_LEVEL", "WARNING")
    monkeypatch.setenv("ENV", "test")

    # 清空 lru_cache
    from app.core.config import get_settings
    get_settings.cache_clear()

    from app.core.container import reset_container
    reset_container()

    settings = get_settings()
    yield settings

    # R81-R90: Dispose of the database engine before resetting the container.
    # This closes aiosqlite background threads cleanly, preventing
    # "Event loop is closed" warnings. Must happen before reset_container()
    # because reset_container() sets _container = None, making the database
    # instance unreachable.
    try:
        from app.core.container import get_container
        container = get_container()
        if container is not None and container.is_initialized("database"):
            db = container.database()
            engine = getattr(db, "_engine", None)
            if engine is not None:
                # sync_engine.dispose() is synchronous and closes all
                # pooled connections without needing a running event loop.
                engine.sync_engine.dispose()
                db._initialized = False
                db._engine = None
    except Exception:
        pass
    # 清理
    get_settings.cache_clear()
    reset_container()


# ─── FastAPI TestClient ───
@pytest.fixture
def client(isolated_settings) -> TestClient:
    """FastAPI TestClient,带隔离的 settings。"""
    # 显式导入并重置 main 模块
    from app.main import create_app
    app = create_app()
    with TestClient(app) as c:
        yield c


# ─── Auth fixtures ───
@pytest.fixture
def admin_user() -> dict[str, Any]:
    """默认管理员凭据。"""
    from app.core.config import get_settings
    s = get_settings()
    return {
        "username": s.default_admin_username,
        "password": s.default_admin_password,
    }


@pytest.fixture
def auth_headers(client: TestClient, admin_user: dict[str, Any]) -> dict[str, str]:
    """登录后拿到 Authorization headers。

    P2 修复: 原实现在登录失败时调用 pytest.skip()，导致**认证链路整体故障时
    依赖本 fixture 的全部测试被静默跳过 → CI 反而变绿**。对安全测试而言这是
    最危险的假绿来源。改为 pytest.fail()：认证坏了必须让流水线红。
    """
    r = client.post("/api/v1/auth/login", json=admin_user)
    if r.status_code != 200:
        pytest.fail(
            f"管理员登录失败 (HTTP {r.status_code})，认证链路异常: {r.text[:500]}"
        )
    token = r.json().get("data", {}).get("access_token")
    if not token:
        pytest.fail(f"登录响应中缺少 access_token: {r.text[:500]}")
    return {"Authorization": f"Bearer {token}"}


# ─── Service fixtures ───
@pytest.fixture
def container(isolated_settings):
    """获取全局容器。"""
    from app.core.container import get_container
    return get_container()


# ─── Auto-cleanup ───
@pytest.fixture(autouse=True)
def reset_global_state():
    """每个测试后清理全局状态。"""
    yield
    # 防止 lru_cache 跨测试污染
    try:
        from app.core.config import get_settings
        get_settings.cache_clear()
    except Exception:
        pass
    # R81-R90: Dispose of the database engine's connection pool before
    # resetting the container. This closes aiosqlite background threads
    # cleanly, preventing "Event loop is closed" warnings that occur when
    # the thread tries to call back into an already-closed loop.
    try:
        from app.core.container import get_container, reset_container
        container = get_container()
        if container is not None and container.is_initialized("database"):
            db = container.database()
            engine = getattr(db, "_engine", None)
            if engine is not None:
                # sync_engine.dispose() is synchronous and closes all
                # pooled connections without needing a running event loop.
                engine.sync_engine.dispose()
                db._initialized = False
                db._engine = None
        reset_container()
    except Exception:
        try:
            from app.core.container import reset_container
            reset_container()
        except Exception:
            pass
    # R51-R60: Reset slowapi rate limiter storage so rate limits don't
    # accumulate across tests (login endpoint is now rate-limited).
    try:
        from app.core.limiter import _SLOWAPI_AVAILABLE, limiter
        if _SLOWAPI_AVAILABLE and hasattr(limiter, "_limiter"):
            storage = getattr(limiter._limiter, "storage", None)
            if storage is not None and hasattr(storage, "reset"):
                storage.reset()
    except Exception:
        pass
    # Reset brute force guard so lockouts don't carry over
    try:
        from app.core.brute_force import reset_guard
        reset_guard()
    except Exception:
        pass
    # N66（Phase 2 Task 5B）：`app/core/knowledge_init._global_initializer` 是模块级单例，
    # 而"已经播种过了"这个判据（`KnowledgeInitializer._initialized`）挂在**实例**上。
    # 上面已经把 engine/container 换成新临时库了，却没人把这个实例丢掉，于是同一进程里
    # **第二条**走 `client` fixture 的用例拿到一个空的临时库、lifespan 直接跳过播种，
    # 断言照样全绿（实测：`/api/v1/knowledge/stats` 的 total 第一条 >0、第二条 ==0）。
    # 这里刻意不包 try/except —— 播种复位失败必须让套件红，静默跳过就是本条缺陷的成因。
    from app.core.knowledge_init import reset_global_initializer

    reset_global_initializer()
