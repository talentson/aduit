"""System configuration - single source of truth.

设计原则:
  - 进程级单例 (get_settings)
  - 持久化密钥 (重启后稳定)
  - model_post_init 钩子替代 __init__ 覆盖
  - 统一默认凭据 (所有脚本必须使用 Settings.default_admin_password)
"""
from __future__ import annotations

import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from typing_extensions import Annotated


_SECRET_KEY_FILE = Path("./data/.secret_key")

_PLACEHOLDERS: set[str] = {
    "",
    "change-this-to-a-secure-random-key-in-production",
    "dev-secret-key-change-in-production",
    "dev-light-change-me-at-least-32-chars",
    "your-production-secret-key-at-least-32-chars",
    "CHANGE_ME_32_CHAR_RANDOM_STRING",
}

# Round 2 (R2): 弱密钥模式 — 任何包含这些子串的密钥都视为弱,必须重新生成
# 防止"看上去够长但实为占位符"的情况
_WEAK_PATTERNS: tuple[str, ...] = (
    "change",
    "change-me",
    "change-in",
    "change-this",
    "please",
    "dev-",
    "dev_",
    "secret-key",
    "your-production",
    "your_secret",
    "your-secret",
    "placeholder",
    "example",
    "todo",
    "fix-me",
    "fixme",
    "test-key",
    "testkey",
    "temp-key",
    "tempkey",
    "demo-key",
    "demokey",
    "insecure",
    "weak-key",
    "weakkey",
    "default-key",
    "defaultkey",
)


def _is_weak_secret(value: str) -> bool:
    """R2 + R4: 检测弱密钥(长度达标但内容为占位符)。"""
    if not value:
        return True
    # R4: 长度检查
    if len(value) < 32:
        return True
    if value in _PLACEHOLDERS:
        return True
    lower = value.lower()
    return any(pat in lower for pat in _WEAK_PATTERNS)


def _read_version() -> str:
    for candidate in [
        Path(__file__).resolve().parent.parent.parent / "pyproject.toml",
        Path.cwd() / "pyproject.toml",
    ]:
        if candidate.exists():
            try:
                import tomllib
                with open(candidate, "rb") as f:
                    data = tomllib.load(f)
                return data.get("project", {}).get("version", "7.0.0")
            except Exception:
                pass
    return "7.0.0"


def _ensure_secret_key(env_name: str, debug: bool) -> str:
    """R2 + R4: 强健的密钥解析。

    优先级 (R4 强化):
      1. 环境变量 SECRET_KEY (有效且非弱) → 直接使用
      2. 已持久化的文件密钥 (有效且非弱) → 重启稳定
      3. 生成新密钥并持久化

    R2 增强:
      - 弱密钥检测:_is_weak_secret() 覆盖"长度达标但内容为占位符"的情况
      - 强制重生成:任何弱密钥都重新生成,不直接使用

    R4 增强:
      - env_key 强校验:弱则忽略,直接走文件
      - 严格区分 env vs file 优先级
      - 任何中间步骤失败都有 fallback
    """
    # 步骤 1: 检查环境变量,弱则忽略
    k = os.environ.get("SECRET_KEY", "").strip()
    if k and not _is_weak_secret(k) and len(k) >= 32:
        # R4: 同时把强 env key 持久化到文件,保证重启稳定
        try:
            if not _SECRET_KEY_FILE.exists() or _is_weak_secret(_SECRET_KEY_FILE.read_text(encoding="utf-8").strip()):
                _SECRET_KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
                _SECRET_KEY_FILE.write_text(k, encoding="utf-8")
        except Exception:
            pass
        return k

    # 步骤 2: 弱/无 env key → 尝试文件
    try:
        if _SECRET_KEY_FILE.exists():
            stored = _SECRET_KEY_FILE.read_text(encoding="utf-8").strip()
            if stored and not _is_weak_secret(stored) and len(stored) >= 32:
                return stored
    except Exception:
        pass

    # 步骤 3: 文件也不可用 → 生产环境必须显式设置
    if env_name == "production" and not debug:
        raise ValueError(
            "生产环境必须显式设置强 SECRET_KEY (>=32 字符,不包含 change/dev/please/secret-key 等弱模式)"
        )

    # 步骤 4: 生成新密钥并持久化
    try:
        _SECRET_KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
        new_key = secrets.token_urlsafe(32)
        _SECRET_KEY_FILE.write_text(new_key, encoding="utf-8")
        # R5: 改用 logger,避免 Windows GBK print 崩溃
        try:
            from app.core.logging import get_logger
            _cfg_logger = get_logger("audit.config")
            _cfg_logger.info(
                "R4: 已自动生成强 SECRET_KEY 并持久化到 %s", _SECRET_KEY_FILE
            )
        except Exception:
            pass
        return new_key
    except Exception:
        # 文件系统不可用时,直接返回内存中的密钥
        return secrets.token_urlsafe(32)


class Settings(BaseSettings):
    # ─── 服务配置 ───
    env: str = "development"
    debug: bool = False
    host: str = "0.0.0.0"
    port: int = 8000  # 统一默认端口 (所有启动脚本必须使用)
    version: str = _read_version()

    # ─── 数据库 ───
    database_url: str = "sqlite+aiosqlite:///./data/audit.db"
    db_pool_size: int = 5
    db_max_overflow: int = 2
    db_pool_timeout: int = 10
    db_pool_recycle: int = 1800
    db_echo: bool = False

    # ─── 安全 ───
    secret_key: str = ""  # 由 model_post_init 填充
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # R1: CORS 强类型 — list[str],环境变量支持 JSON 数组 / CSV / 直接 list
    # 用 NoDecode 告诉 pydantic-settings 不要自动 JSON 解码,留给我们的 validator 处理
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://localhost:8080",
        "http://localhost:4080",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
    ]
    cors_allow_origin_regex: str | None = Field(
        default=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
        description="开发模式匹配 localhost 任意端口;生产环境应设为 None 收紧",
    )
    cors_allow_methods: Annotated[list[str], NoDecode] = [
        "GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS",
    ]
    cors_allow_headers: Annotated[list[str], NoDecode] = [
        "Authorization",
        "Content-Type",
        "X-Request-ID",
        "X-Requested-With",
    ]
    cors_allow_credentials: bool = True
    cors_max_age_seconds: int = 600
    rate_limit_requests: int = 60

    # ─── R5: 数据库指标 ───
    db_slow_query_ms: float = Field(default=200.0, ge=0.0, description="慢查询阈值(毫秒),超过则记录警告")

    # ─── LLM ───
    llm_provider: str = "openai"
    llm_fallback_provider: str | None = Field(
        default=None,
        description="R6: 主 LLM 失败时自动降级,可选 openai/ollama/mock,None 表示不启用",
    )
    # R3: auto 模式 — 若 llm_provider == 'auto' 或 OpenAI 兼容 provider 但无 api_key,
    #     则自动选用 mock,避免 401 启动看起来 OK 但实际不可用
    llm_auto_fallback_to_mock: bool = Field(
        default=True,
        description="R3: 当 OpenAI 兼容 provider 缺少 api_key 时自动切到 mock,启动即可用",
    )
    chat_model: str = "gpt-4o-mini"
    ollama_base_url: str = "http://localhost:11434"
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    llm_request_timeout: int = 60
    llm_max_retries: int = 2
    llm_circuit_timeout: int = 60
    llm_max_tokens: int = 4096

    # ─── 知识库/向量 ───
    chroma_persist_dir: str = "./data/chroma"

    # ─── 缓存/队列 ───
    redis_url: str = "redis://localhost:6379/0"

    # ─── 存储 ───
    upload_dir: str = "./output"
    max_upload_size_mb: int = 50

    # R96: 请求体大小限制(与上传分别配置)
    max_request_body_size_mb: int = Field(
        default=50, ge=1, le=500,
        description="普通请求体最大尺寸(MB),超过返回 413",
    )

    # R93: 暴力破解防护参数
    login_max_failures: int = Field(default=5, ge=1, le=100, description="登录失败次数阈值")
    login_window_seconds: int = Field(default=60, ge=10, le=3600, description="失败计数窗口(秒)")
    login_lockout_seconds: int = Field(default=300, ge=10, le=86400, description="锁定时长(秒)")

    # ─── OCR 配置 ───
    # 优先级: paddle > easy > tesseract
    # 也可设置环境变量 OCR_BACKEND=paddle|easy|tesseract 强制指定
    ocr_backend: str = "paddle"          # 默认首选后端
    ocr_fallback_enabled: bool = True    # 后端失败时是否自动降级
    ocr_lang: str = "ch"                 # PaddleOCR 语言
    ocr_use_gpu: bool = False            # 是否启用 GPU
    ocr_use_angle_cls: bool = True       # PaddleOCR 方向检测
    ocr_timeout_seconds: int = 60        # 单次识别超时
    ocr_max_image_mb: int = 20           # 单张图片最大尺寸(MB)

    # ─── 日志 ───
    log_level: str = "INFO"
    # R14: 日志配置中心化
    log_json: bool = Field(default=False, description="R14: 启用 JSON 结构化日志")
    log_disable_emoji: bool = Field(default=False, description="R14: 禁用 emoji 字符(Windows GBK 控制台兼容)")

    # ─── 统一默认凭据 (所有脚本必须使用) ───
    default_admin_username: str = "admin"
    default_admin_password: str = "Audit@2026!"  # 满足强度规则
    default_admin_email: str = "admin@audit.local"

    # ─── R14: 各种运行期标志统一收口 ───
    chroma_force_repair: bool = Field(default=False, description="R14: 启动时强制修复 Chroma schema")
    chroma_no_repair: bool = Field(default=False, description="R14: 禁用 Chroma 自动修复")
    llm_auth_error_fallback: bool = Field(
        default=True, description="R14: LLM 401/auth 错误时降级到 mock",
    )
    app_version_override: str | None = Field(default=None, description="R14: 覆盖 APP_VERSION 环境变量")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        # R18: 检测 .env 文件是否存在
        env_file = Path(".env")
        if not env_file.exists():
            try:
                from app.core.logging import get_logger
                _cfg_logger = get_logger("audit.config")
                _cfg_logger.warning(
                    ".env 文件不存在! 请从 .env.example 复制并配置。"
                    " 系统将使用默认值运行 (可能缺少 API Key 等关键配置)。"
                )
            except Exception:
                pass

    @field_validator("cors_origins", "cors_allow_methods", "cors_allow_headers", mode="before")
    @classmethod
    def _parse_list(cls, v: Any) -> list[str]:
        """R1: 兼容 JSON 数组 / CSV 字符串 / 已经是 list / None 四种环境变量写法。"""
        if v is None or v == "":
            return []
        if isinstance(v, list):
            return [str(x).strip() for x in v if str(x).strip()]
        if isinstance(v, str):
            s = v.strip()
            # JSON 数组风格
            if s.startswith("[") and s.endswith("]"):
                import json
                try:
                    parsed = json.loads(s)
                    if isinstance(parsed, list):
                        return [str(x).strip() for x in parsed if str(x).strip()]
                except Exception:
                    pass
            # CSV 风格(向后兼容)
            return [p.strip() for p in s.split(",") if p.strip()]
        return list(v)

    @field_validator("database_url")
    @classmethod
    def _validate_db_url(cls, v: str) -> str:
        if not v:
            raise ValueError("database_url 不能为空")
        valid_prefixes = ("sqlite+aiosqlite:///", "postgresql+asyncpg://")
        if not v.startswith(valid_prefixes):
            raise ValueError(
                f"database_url 必须以 {' 或 '.join(valid_prefixes)} 开头"
            )
        return v

    @field_validator("port")
    @classmethod
    def _validate_port(cls, v: int) -> int:
        if not (1 <= v <= 65535):
            raise ValueError(f"port 必须在 1-65535 之间, 当前值: {v}")
        return v

    def model_post_init(self, __context: Any) -> None:
        # 1. 密钥处理 (最优先)
        # R2: 使用弱密钥检测,不再仅依赖长度+_PLACEHOLDERS
        if not self.secret_key or _is_weak_secret(self.secret_key) or len(self.secret_key) < 32:
            self.secret_key = _ensure_secret_key(self.env, self.debug)
        if len(self.secret_key) < 32:
            raise ValueError("SECRET_KEY 长度必须 >= 32 字符")

        # R2: 弱密钥仍然通过长度校验时,强制重生成(开发模式)
        if _is_weak_secret(self.secret_key):
            if self.is_production:
                raise ValueError("生产环境禁止使用弱密钥模式")
            self.secret_key = _ensure_secret_key(self.env, self.debug)

        # 2. 目录自动创建
        if "sqlite" in self.database_url:
            db_path = self.database_url.replace("sqlite+aiosqlite:///", "")
            if db_path:
                try:
                    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
                except Exception:
                    pass

        for dir_path in (self.chroma_persist_dir, self.upload_dir, "./data", "./output"):
            try:
                Path(dir_path).mkdir(parents=True, exist_ok=True)
            except Exception:
                pass

    @property
    def is_production(self) -> bool:
        return self.env == "production" and not self.debug

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def effective_port(self) -> int:
        """Round 6: 优先使用 PORT 环境变量,允许 Docker/K8s 覆盖。"""
        import os
        env_port = os.environ.get("PORT", "").strip()
        if env_port and env_port.isdigit():
            return int(env_port)
        return self.port

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def max_request_body_size(self) -> int:
        """R96: 字节数。"""
        return self.max_request_body_size_mb * 1024 * 1024

    @property
    def max_upload_size(self) -> int:
        """R96: 文件上传字节数。"""
        return self.max_upload_size_mb * 1024 * 1024


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """进程级单例 - 配置唯一入口。

    所有模块必须通过 get_settings() 访问配置,严禁再创建 Settings() 实例。
    """
    return Settings()


def reset_settings_cache() -> None:
    """重置配置缓存 (仅供测试使用)。"""
    get_settings.cache_clear()


__all__ = [
    "Settings",
    "get_settings",
    "reset_settings_cache",
]
