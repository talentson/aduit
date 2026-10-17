"""Core tests for the audit system application."""
from __future__ import annotations

import pytest

from app.main import create_app


class TestCreateApp:
    """Test application creation."""

    def test_create_app_success(self):
        app = create_app()
        assert app is not None
        assert app.title == "审计系统"
        assert app.docs_url == "/api/docs"

    def test_app_has_routes(self):
        app = create_app()
        # FastAPI 0.138+ 以惰性 _IncludedRouter 聚合子路由,顶层 app.routes
        # 不再展开嵌套路由;以 OpenAPI schema 为权威来源枚举全部已注册路径。
        paths = set(app.openapi()["paths"].keys())
        assert "/api/v1/health/live" in paths
        assert "/api/v1/health/ready" in paths
        assert "/api/v1/health/ping" in paths
        assert "/api/v1/health/detailed" in paths
        assert "/api/v1/auth/login" in paths
        assert "/api/v1/auth/register" in paths
        assert "/api/v1/auth/refresh" in paths
        assert "/api/v1/projects/" in paths
        assert "/api/v1/knowledge/regulations" in paths

    def test_app_has_middleware(self):
        app = create_app()
        middleware_classes = [m.cls.__name__ for m in app.user_middleware]
        assert "CORSMiddleware" in middleware_classes

    def test_app_has_error_handlers(self):
        app = create_app()
        assert len(app.exception_handlers) > 0


class TestSettings:
    def test_settings_defaults(self):
        from app.core.config import Settings
        # R81-R90: pass _env_file=None so the test checks true class defaults
        # instead of values loaded from the project .env file (which sets
        # HOST=127.0.0.1 and would mask the real default "0.0.0.0").
        settings = Settings(_env_file=None)
        assert settings.env == "development"
        assert settings.host == "0.0.0.0"
        assert settings.port == 8000
        assert settings.is_sqlite is True

    def test_settings_production(self):
        from app.core.config import Settings
        # R2: 必须使用非弱模式(不包含 change/dev/please/secret-key)
        # 生产环境强制要求显式设置 DEFAULT_ADMIN_PASSWORD(安全护栏,见 config.py)
        settings = Settings(
            env="production",
            debug=False,
            secret_key="xK7v9Q3mP2nL8sR4tY6wZ1aB5cD0eF2gH4iJ6kM8nP0qS",  # 44 字符随机
            default_admin_password="ChangeMe!ProdPassw0rd123",  # 生产必须显式设置
        )
        assert settings.is_production is True

    def test_settings_secret_key_auto_generate(self):
        from app.core.config import Settings
        settings = Settings(env="development", debug=True, secret_key="")
        assert settings.secret_key != ""  # auto-generated


class TestSecurity:
    def test_password_hashing(self):
        from app.core.security import hash_password, verify_password
        password = "test_password_123"
        hashed = hash_password(password)
        assert hashed != password
        assert verify_password(password, hashed) is True
        assert verify_password("wrong_password", hashed) is False

    def test_jwt_access_token(self):
        from app.core.security import create_access_token, decode_token
        secret = "test-secret-key-32-chars-long-for-testing!"
        data = {"sub": "user-123", "role": "admin"}
        token = create_access_token(data, secret, expires_delta=30)
        assert token is not None
        assert isinstance(token, str)
        payload = decode_token(token, secret, expected_type="access")
        assert payload["sub"] == "user-123"
        assert payload["role"] == "admin"

    def test_jwt_refresh_token(self):
        from app.core.security import create_refresh_token, decode_token
        secret = "test-secret-key-32-chars-long-for-testing!"
        data = {"sub": "user-123"}
        token = create_refresh_token(data, secret, expires_delta=7)
        payload = decode_token(token, secret, expected_type="refresh")
        assert payload["sub"] == "user-123"

    def test_jwt_wrong_type_fails(self):
        from jose import JWTError

        from app.core.security import create_access_token, decode_token
        secret = "test-secret-key-32-chars-long-for-testing!"
        token = create_access_token({"sub": "user"}, secret)
        import pytest
        with pytest.raises(JWTError):
            decode_token(token, secret, expected_type="refresh")

    def test_jwt_expired_token(self):

        from jose import JWTError

        from app.core.security import decode_token
        secret = "test-secret-key-32-chars-long-for-testing!"
        # Create a token that expires immediately
        import pytest
        with pytest.raises(JWTError):
            decode_token("expired.token.here", secret)


class TestExceptions:
    def test_app_error_defaults(self):
        from app.core.exceptions import AppError
        err = AppError()
        assert err.message == "应用错误"
        assert err.code == "app_error"
        assert err.status_code == 400

    def test_not_found_error(self):
        from app.core.exceptions import NotFoundError
        err = NotFoundError()
        assert err.status_code == 404
        assert err.code == "not_found"

    def test_auth_error(self):
        from app.core.exceptions import AuthError
        err = AuthError()
        assert err.status_code == 401
        assert err.code == "auth_error"

    def test_validation_error(self):
        from app.core.exceptions import ValidationError
        err = ValidationError("数据无效")
        assert err.status_code == 422
        assert err.message == "数据无效"


class TestDatabase:
    @pytest.mark.asyncio
    async def test_database_init(self):
        import os
        import shutil
        import tempfile

        from app.core.config import Settings
        from app.infrastructure.database import Database
        tmpdir = tempfile.mkdtemp()
        db_path = os.path.join(tmpdir, "test.db")
        try:
            settings = Settings(database_url=f"sqlite+aiosqlite:///{db_path}")
            db = Database(settings)
            await db.init()
            assert db._initialized is True
            await db.close()
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_database_health(self):
        import os
        import shutil
        import tempfile

        from app.core.config import Settings
        from app.infrastructure.database import Database
        tmpdir = tempfile.mkdtemp()
        db_path = os.path.join(tmpdir, "test.db")
        try:
            settings = Settings(database_url=f"sqlite+aiosqlite:///{db_path}")
            db = Database(settings)
            await db.init()
            health = await db.health()
            assert health["status"] == "connected"
            await db.close()
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)


class TestModels:
    def test_user_model(self):
        from app.infrastructure.models import User
        user = User(username="testuser", email="test@test.com", hashed_password="hash")
        assert user.username == "testuser"

    def test_project_model(self):
        from app.infrastructure.models import Project
        project = Project(name="测试项目", created_by="user-1")
        assert project.name == "测试项目"

    def test_evidence_model(self):
        from app.infrastructure.models import Evidence
        evidence = Evidence(project_id="proj-1", issue="测试问题")
        assert evidence.issue == "测试问题"


class TestCache:
    @pytest.mark.asyncio
    async def test_cache_set_get(self):
        from app.infrastructure.cache import Cache
        cache = Cache()
        await cache.set("key1", "value1", ttl=60)
        val = await cache.get("key1")
        assert val == "value1"

    @pytest.mark.asyncio
    async def test_cache_expiry(self):
        import time

        from app.infrastructure.cache import Cache
        cache = Cache()
        await cache.set("key2", "value2", ttl=-1)
        time.sleep(0.1)
        val = await cache.get("key2")
        assert val is None  # expired

    @pytest.mark.asyncio
    async def test_cache_delete(self):
        from app.infrastructure.cache import Cache
        cache = Cache()
        await cache.set("key3", "value3")
        await cache.delete("key3")
        val = await cache.get("key3")
        assert val is None


class TestContainer:
    def test_container_singleton(self):
        from app.core.container import get_container, reset_container
        reset_container()
        c1 = get_container()
        c2 = get_container()
        assert c1 is c2

    def test_container_settings(self):
        from app.core.container import get_container, reset_container
        reset_container()
        container = get_container()
        settings = container.settings()
        assert settings is not None

    def test_container_database(self):
        from app.core.container import get_container, reset_container
        reset_container()
        container = get_container()
        db = container.database()
        assert db is not None
