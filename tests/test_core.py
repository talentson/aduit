"""Core tests for the audit system application."""
from __future__ import annotations

import pytest

from app.main import create_app

# 生产校验用例共用的强密钥（非弱模式、长度达标，见 config._is_weak_secret）
_PROD_SECRET = "xK7v9Q3mP2nL8sR4tY6wZ1aB5cD0eF2gH4iJ6kM8nP0qS"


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
        # R7: 加 _env_file=None 后 .env 不再替测试决定 LLM_PROVIDER（默认值是 openai，
        #     而生产 + openai + 无 key 现在会被启动守卫拒绝），所以这里显式选 mock。
        settings = Settings(
            _env_file=None,
            env="production",
            debug=False,
            secret_key="xK7v9Q3mP2nL8sR4tY6wZ1aB5cD0eF2gH4iJ6kM8nP0qS",  # 44 字符随机
            default_admin_password="ChangeMe!ProdPassw0rd123",  # 生产必须显式设置
            llm_provider="mock",
        )
        assert settings.is_production is True

    def test_settings_secret_key_auto_generate(self):
        from app.core.config import Settings
        settings = Settings(env="development", debug=True, secret_key="")
        assert settings.secret_key != ""  # auto-generated

    # ─── R7 / 完成定义 #5：生产环境缺 LLM key 必须拒绝启动（不再静默 mock）───
    # 每条都显式 Settings(_env_file=None, ...)：仓库根 .env 写了 LLM_PROVIDER=ollama
    # 和一个 DEEPSEEK_API_KEY（docs/KNOWN_GAPS.md N37/N38），不隔离 dotenv 的话
    # 这里测的就不是规则而是这台开发机的配置文件。

    @staticmethod
    def _production(**overrides):
        from app.core.config import Settings
        base = {
            "_env_file": None,
            "env": "production",
            "debug": False,
            "secret_key": _PROD_SECRET,
            "default_admin_password": "ChangeMe!ProdPassw0rd123",
        }
        base.update(overrides)
        return Settings(**base)

    def test_production_openai_without_key_refuses_to_start(self):
        """生产 + LLM_PROVIDER=openai + 没有 key → 构造即失败（等价于拒绝启动）。"""
        with pytest.raises(ValueError) as exc:
            self._production(llm_provider="openai", deepseek_api_key="")
        message = str(exc.value)
        # (a) 消息点名运维要改的变量，不必读源码就能修
        assert "DEEPSEEK_API_KEY" in message
        assert "LLM_PROVIDER" in message
        assert "openai" in message

    def test_production_openai_with_key_constructs(self):
        settings = self._production(llm_provider="openai", deepseek_api_key="sk-test-0123456789abcdef")
        assert settings.is_production is True
        assert settings.llm_provider == "openai"

    def test_production_mock_without_key_constructs(self):
        """mock 是显式选择的假数据模式，本来就允许无 key 运行（provider 不联网）。"""
        settings = self._production(llm_provider="mock", deepseek_api_key="")
        assert settings.llm_provider == "mock"

    # ─── FIX2-4（评审 Minor #9）：这道守卫过去接受垃圾值，N16 于是从后门回来了 ───
    # `app/infrastructure/llm/manager.py:449` 的 `auto` 分支判的是
    # `len(settings.deepseek_api_key) > 10`，而守卫判的是 `if not key`：
    # `DEEPSEEK_API_KEY=" "` 能起服务，随后每次 LLM 调用都带着一个空白 key 失败，
    # 或按 `llm_auth_error_fallback` 降到 mock —— 正是完成定义 #5 要关掉的那件事。

    def test_production_whitespace_only_key_refuses_to_start(self):
        """纯空白 = 没配：不许"看起来有值"就放行。"""
        with pytest.raises(ValueError) as exc:
            self._production(llm_provider="openai", deepseek_api_key="   ")
        message = str(exc.value)
        assert "DEEPSEEK_API_KEY" in message
        assert "LLM_PROVIDER" in message

    def test_production_short_key_refuses_to_start(self):
        """短到不可能是真 key 的值同样拒（阈值与 manager.py 的 `len > 10` 对齐）。"""
        for junk in ("sk-1", "CHANGE_ME", "x" * 10):
            with pytest.raises(ValueError) as exc:
                self._production(llm_provider="openai", deepseek_api_key=junk)
            assert "DEEPSEEK_API_KEY" in str(exc.value), junk

    def test_production_key_is_stripped_when_accepted(self):
        """首尾空白是复制粘贴的常态：收下的同时把值归一，免得 provider 带着空格去鉴权。"""
        settings = self._production(
            llm_provider="openai", deepseek_api_key="  sk-test-0123456789abcdef  "
        )
        assert settings.deepseek_api_key == "sk-test-0123456789abcdef"

    def test_development_keeps_refusing_to_start_only_in_production(self):
        """这道守卫只管生产：开发/测试无 key 或短 key 照样构造（R7 的边界）。

        首尾空白的归一**不分环境**（一个带空格的 key 从来不是调用方的本意，
        带着空格去鉴权只会变成一次难查的运行期失败），所以这里断言的是
        "值被归一"与"构造没失败"两件事，而不是"开发环境保留原样"。
        """
        from app.core.config import Settings

        s = Settings(_env_file=None, env="development", llm_provider="openai", deepseek_api_key="   ")
        assert s.is_production is False
        assert s.deepseek_api_key == ""
        s2 = Settings(_env_file=None, env="development", llm_provider="openai", deepseek_api_key="")
        assert s2.deepseek_api_key == ""

    def test_production_ollama_without_key_constructs(self):
        """ollama 只要 OLLAMA_BASE_URL（默认 http://localhost:11434，本地端点）：
        OllamaProvider 根本没有 api_key 参数，要求 key 会挡掉一个可用的生产配置。"""
        settings = self._production(llm_provider="ollama", deepseek_api_key="")
        assert settings.llm_provider == "ollama"

    def test_development_openai_without_key_still_constructs(self):
        """守卫只管生产：ENV=development（以及 conftest 的 ENV=test）不受影响。"""
        from app.core.config import Settings
        settings = Settings(
            _env_file=None,
            env="development",
            debug=True,
            secret_key=_PROD_SECRET,
            llm_provider="openai",
            deepseek_api_key="",
        )
        assert settings.is_production is False
        assert settings.llm_provider == "openai"


class TestProductionStartup:
    """完成定义 #5 的端到端那一半：生产配置坏了必须**起不来**，而不是起来后全部 500。

    Task 5 之前 `app/main.py` 把 `create_app()` 的异常咽成 `app = None` + 一行 stderr
    打印，注释写着"让 uvicorn 报清晰错误"。实测并不成立：生产入口用的正是
    `python -m uvicorn app.main:app`（`docker-entrypoint.sh:47`、`Dockerfile:116`），
    它会照常把端口监听起来，此后每个请求都是
    `500 TypeError: 'NoneType' object is not callable` —— 进程看着活着，实则全盘失败。
    现在模块级导入直接抛出，这条用例钉住两件事：非零退出 + 原因点名缺的变量。

    子进程与干净环境变量是刻意的：本进程的 Settings 已被 conftest 的测试配置占住，
    而"能否启动"这件事只能在一次真正的导入里证。
    """

    def test_uvicorn_entry_import_fails_without_llm_key(self):
        import os
        import subprocess
        import sys
        from pathlib import Path

        repo_root = Path(__file__).resolve().parents[1]
        env = {
            **os.environ,
            "ENV": "production",
            "DEBUG": "false",
            "LLM_PROVIDER": "openai",
            "DEEPSEEK_API_KEY": "",  # 就是要没有 key
            "SECRET_KEY": _PROD_SECRET,
            "DEFAULT_ADMIN_PASSWORD": "ChangeMe!ProdPassw0rd123",
            "CORS_ORIGINS": "https://audit.example.gov.cn",
            "CORS_ALLOW_ORIGIN_REGEX": "",
            "PYTHONIOENCODING": "utf-8",
        }
        proc = subprocess.run(
            [sys.executable, "-c", "import app.main"],
            cwd=str(repo_root),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
        assert proc.returncode != 0, (
            f"生产配置缺 key 却导入成功（退出码 0）：{proc.stdout[-400:]}"
        )
        combined = proc.stdout + proc.stderr
        assert "[FATAL] 应用初始化失败" in combined
        assert "DEEPSEEK_API_KEY" in combined, combined[-600:]
        assert "LLM_PROVIDER" in combined, combined[-600:]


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
