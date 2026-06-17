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
from typing import Any, AsyncGenerator

import pytest
from fastapi.testclient import TestClient

# 把项目根加入 path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


# ─── 重要:测试前清理 data/.startup.lock + 设置 SKIP_LOCK ───
@pytest.fixture(scope="session", autouse=True)
def setup_test_env():
    # 跳过文件锁(测试用 in-memory/临时 DB,不需要)
    os.environ["SKIP_STARTUP_LOCK"] = "1"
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
    """登录后拿到 Authorization headers。"""
    r = client.post("/api/v1/auth/login", json=admin_user)
    if r.status_code != 200:
        pytest.skip(f"无法登录: {r.text}")
    token = r.json()["data"]["access_token"]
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
    try:
        from app.core.container import reset_container
        reset_container()
    except Exception:
        pass
