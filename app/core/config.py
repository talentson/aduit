"""System configuration - single source of truth.

设计原则:
  - 进程级单例 (get_settings)
  - 持久化密钥 (重启后稳定)
  - model_post_init 钩子替代 __init__ 覆盖
  - 统一默认凭据 (所有脚本必须使用 Settings.default_admin_password)
"""
from __future__ import annotations

import base64
import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# 两个指针路径都**从仓库根解析**，不跟着 cwd 漂（评审 I-2 的判据缺口 / 修复轮 1 WI-3 第 3 点）。
# 为什么两半一起改：它们是同一条口径 —— 只改口令那一半，留下的就是"口令钉住了、密钥还跟着
# cwd 走"这种更难查的组合（密钥跟着 cwd 漂 = 换目录启动一次，全员 JWT 失效一次）。
# 原来的相对路径是实测缺陷：评审探针在 `os.chdir(tempfile)` 之后启动，它就在 temp 下**另建一份**
# 指针，于是同一台机器上有两份"生效 admin 口令"，而真人只会去 `data/` 那一份里找。
# 先例在本文件里就有：`_read_version()` 早就是用 `Path(__file__)` 上溯仓库根定位 pyproject。
_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_SECRET_KEY_FILE = _REPO_ROOT / "data" / ".secret_key"
# F-1 (N62): 开发态"生成一次即复用"的口令指针文件。修复之后**它就是本机开发态的生效 admin 口令**
# —— 旧口径"它不是凭据"在轮转时代成立（那文件里的值每次都换，所以不是任何人的登录口令），
# 现在再说那句话就是假话，故改口（评审 I-2）。真正的访问控制来自 NTFS/POSIX 的 ACL，
# 不来自下面那句 chmod（Windows 的 chmod 只映射只读位，不改 DACL）。见 docs/OPERATIONS.md §6.1b。
GENERATED_PASSWORD_FILE = _REPO_ROOT / "data" / ".generated_admin_password"
#: 本函数生成值的形状前缀。用来**识别外来值/修复前的旧轮转值**，不是用来拒绝它们（见下面的注释）。
_GENERATED_PASSWORD_PREFIX = "Hush-dev@"

_PLACEHOLDERS: set[str] = {
    "",
    "change-this-to-a-secure-random-key-in-production",
    "dev-secret-key-change-in-production",
    "dev-light-change-me-at-least-32-chars",
    "your-production-secret-key-at-least-32-chars",
    "CHANGE_ME_32_CHAR_RANDOM_STRING",
    # P1 修复: .env.production 模板里的占位符此前能通过全部校验 ——
    # 它长 37 字符且不含任何已登记的弱模式，于是被当成正式密钥接受。
    # 实际危害: 运维从模板复制 .env.production 后若忘记替换，
    # 生产 JWT 签名密钥就是全仓库公开的常量，任何人可伪造任意用户的
    # access token(含 role=admin)，完全绕过认证与鉴权。
    "GENERATED_SECURE_JWT_KEY_WILL_BE_HERE",
    "GENERATED_SECURE_REDIS_PASSWORD_WILL_BE_HERE",
    "GENERATED_SECURE_FERNET_KEY_WILL_BE_HERE",
    "GENERATED_SECURE_AES_KEY_WILL_BE_HERE",
    "GENERATED_SECURE_MFA_KEY_WILL_BE_HERE",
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
    # P1 修复: "待生成/待替换" 类占位符。.env.production 模板用的是
    # GENERATED_SECURE_*_WILL_BE_HERE 形式，长度达标但语义是"还没生成"，
    # 必须按弱密钥处理 —— 否则占位符会被当作正式密钥投入生产。
    "will_be_here",
    "will-be-here",
    "willbehere",
    "generated_secure",
    "generated-secure",
    "changethis",
    "change_this",
    "changeme",
    "change-me-",
    "replace_me",
    "replaceme",
    "not_set_yet",
    "unset_placeholder",
    "placeholder",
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


def _stable_generated_password() -> str:
    """非生产缺省口令：**生成一次后复用**（F-1 / N62）。

    旧行为是每次构造 Settings 都重随机并覆写文件，于是真人（和 HUSH）都不知道口令是什么。
    修好之后这个文件**就是**生效的 admin 口令本身（不是"指向别处的凭据"，见模块顶部改口），
    所以"文件里的值与库里哈希不一致"是一条有后果的状态：`app/scripts/bootstrap.py:54-63`
    在 development 下发现哈希不匹配就会把 admin 的哈希**重写成这个值** —— 于是
    `data/audit.db` 的 md5 会变，钉着它的那些处与 HUSH 的 `original_db_anchor_check` 都会报红，
    要**人**重锚（"那些处"有多少、哪些**不许**跟着改：`docs/OPERATIONS.md` §0.7 的四类表 ——
    这里从前写的"四处 + 一个文件清单"是目测，已被复审推翻两次，不再复述）。
    这条后果链下面由响亮告警点名，不由代码替人决定。
    """
    pw = _GENERATED_PASSWORD_PREFIX + base64.urlsafe_b64encode(os.urandom(9)).decode("ascii").rstrip("=")
    try:
        GENERATED_PASSWORD_FILE.parent.mkdir(parents=True, exist_ok=True)
        if GENERATED_PASSWORD_FILE.exists():
            existing = GENERATED_PASSWORD_FILE.read_text(encoding="utf-8").strip()
            if existing:
                if not existing.startswith(_GENERATED_PASSWORD_PREFIX):
                    # 形状不对：可能是**修复前旧代码留下的轮转值**（本机实测就是这种，22 字节、
                    # 非 `Hush-dev@` 前缀），也可能是有人手写的一行字。
                    # brief 给的两个选项里这里选"响亮告警 + 仍然照用"，不选"识别旧格式并重写一次"，
                    # 理由（评审 WI-3 第 1 点要求把为什么写进代码注释）：
                    #   1. 重写 = 由一次 import 替人换掉 admin 口令。这个文件是开发态唯一
                    #      "人能直接读、直接改"的口令入口，而"人为改文件后生效口令跟着变"
                    #      是本轮要钉住的行为之一（WI-3 第 3 点）；自动重写会把那条路堵掉。
                    #   2. 哈希不匹配 bootstrap 本来就会处理（它按 settings 的值重写 admin 哈希），
                    #      代价是钉住的 md5 变化 —— 那件事该由人判断并重锚，不该由代码静默做完。
                    # 所以这里警告要点名"值不是本次生成的形状 + 下一次 dev 启动会改库"，
                    # 但**绝不打印值本身**（口令只准待在进程环境里）。
                    _config_logger().warning(
                        "%s 里的值不是本次生成的形状（缺 %s 前缀，长度 %d）—— 它是**本机开发态的生效 admin 口令**"
                        "（修复前旧代码的轮转值或有人手写的值）。它很可能与 data/audit.db 里 admin 的 bcrypt "
                        "哈希不匹配；下一次 development 启动时 app/scripts/bootstrap.py 会把 admin 的哈希"
                        "**重写成这个值**，于是钉住的库 md5 变化（conftest 的 N71 哨兵、OPERATIONS §8.6、"
                        "DEPLOYMENT 与 HUSH 的 original_db_anchor_check 都会报红），需要人确认内容无损失后重锚。"
                        "不想让它生效就用 DEFAULT_ADMIN_PASSWORD 环境变量显式给一个。",
                        GENERATED_PASSWORD_FILE, _GENERATED_PASSWORD_PREFIX, len(existing),
                    )
                return existing
        GENERATED_PASSWORD_FILE.write_text(pw, encoding="utf-8", newline="\n")
        # 实话（评审 I-2 实测否证了旧注释）：Windows 的 chmod 只映射只读位，0o600 在这里**不放开也不收紧**
        # DACL；`icacls data/.generated_admin_password` 量到的是 `NT AUTHORITY\\Authenticated Users:(I)(M)` +
        # `BUILTIN\\Users:(I)(RX)` —— 本机**任何登录用户**都读得到、也改得动这个文件。
        # POSIX 上 0o600 仍然有效，所以调用留着；要真收紧走 ACL，命令见 docs/OPERATIONS.md §6.1b。
        GENERATED_PASSWORD_FILE.chmod(0o600)
    except (OSError, ValueError) as exc:
        # 只报路径与错误，绝不把口令本身写进日志（旧代码也只是报路径，这里不放宽）。
        # 抓 ValueError 是偏离申报 D-T3-4：brief 只写 OSError，而指针文件被人写坏成非 UTF-8 时
        # UnicodeDecodeError 是 ValueError —— 让一个 gitignored 的本机状态文件炸掉整个应用启动
        # 不是任何人的本意，这里宁可退回"本次内存内稳定"并响亮警告。
        # ⚠️ 这一支**不会修好那个坏文件**（不覆写），于是每重启一次换一个口令 —— 旧病在
        # "文件本身坏了"这个形状下还在。这是有意的取舍（同一理由：不许由 import 替人改文件），
        # 由 `test_f1_a_corrupt_pointer_file_warns_instead_of_killing_startup` 钉住并写明。
        _config_logger().warning(
            "无法读取/持久化开发口令 %s（%s: %s）—— 本次只在内存里稳定；下一次启动还会换一个。"
            "这个 gitignored 文件现在就是生效 admin 口令的来源，请人工修好它或改用 "
            "DEFAULT_ADMIN_PASSWORD 环境变量。",
            GENERATED_PASSWORD_FILE, type(exc).__name__, exc,
        )
        return pw
    _config_logger().warning(
        "DEFAULT_ADMIN_PASSWORD 未设置，已在 %s 生成开发态 admin 口令并**持久复用**"
        "（同一台机器后续构造不会再变；那个文件里的值现在就是生效 admin 口令，"
        "读它 = 拿凭据，本机 ACL 下任何登录用户都读得到，见 docs/OPERATIONS.md §6.1b；"
        "生产环境请改用环境变量）",
        GENERATED_PASSWORD_FILE,
    )
    return pw


def _config_logger():
    """懒取 app 日志器（config 被 logging 模块反向依赖时不能用模块级 get_logger）。"""
    try:
        from app.core.logging import get_logger
        return get_logger("audit.config")
    except Exception:  # pragma: no cover - 日志器不可用时退回标准 logger，绝不因为日志而炸掉配置
        import logging
        return logging.getLogger("audit.config")


class Settings(BaseSettings):
    # ─── 服务配置 ───
    env: str = "development"
    debug: bool = False
    host: str = "0.0.0.0"  # nosec B104 - 服务需要绑定所有接口供外部访问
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
        default=None,
        description="宽松来源匹配。开发/测试模式未显式设置时自动放行 localhost 任意端口；"
        "生产模式禁止设置（非空即拒绝启动）。默认值必须是 None，否则下面 1c 的生产校验"
        "会被字段自身的默认值触发，导致 ENV=production 无条件启动失败。",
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
    #     则按本开关决定是否降到 mock
    llm_auto_fallback_to_mock: bool | None = Field(
        default=None,
        description="None=按环境决定（开发/测试 True，生产 False）。显式设置可覆盖。"
        "生产环境静默降级到 mock 会让审计结论变成 canned 文本而无人察觉（N16）。",
    )
    chat_model: str = "gpt-4o-mini"
    ollama_base_url: str = "http://localhost:11434"
    ollama_embed_model: str = Field(
        default="nomic-embed-text",
        description="Ollama嵌入模型名称,独立于聊天模型",
    )
    ollama_context_length: int = Field(
        default=0,
        description="Ollama上下文窗口(num_ctx),0=使用模型默认值(推荐);CPU人设8192,GPU人设16384+",
    )
    ollama_think_enabled: bool = Field(
        default=False,
        description="qwen3等模型是否启用思维链(thinking),关闭可加速输出",
    )
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    llm_request_timeout: int = 60
    llm_max_retries: int = 2
    llm_circuit_timeout: int = 60
    llm_max_tokens: int = 4096
    # R41-R50: LLM reliability improvements
    # R46: streaming gets a longer timeout than non-streaming (default 2x)
    llm_stream_timeout: int = Field(
        default=120,
        description="R46: streaming LLM timeout in seconds (longer than non-streaming)",
    )
    # R42: retry with exponential backoff for transient errors
    llm_retry_max_attempts: int = Field(
        default=3,
        description="R42: max retry attempts for transient errors (timeout, 429, 503)",
    )
    llm_retry_base_delay: float = Field(
        default=1.0,
        description="R42: base delay for exponential backoff in seconds (1s, 2s, 4s)",
    )
    llm_retry_max_delay: float = Field(
        default=8.0,
        description="R42: max delay cap for exponential backoff in seconds",
    )
    # R44: circuit breaker failure threshold
    llm_circuit_failure_threshold: int = Field(
        default=5,
        description="R44: consecutive failures before opening circuit breaker",
    )
    # R31: LLM response cache - avoid redundant API calls for identical prompts.
    #   Cache key already includes messages hash + model + temperature + max_tokens,
    #   so enabling this is safe and saves cost/latency for repeated audit prompts.
    llm_cache_enabled: bool = Field(default=True, description="R31: cache LLM responses in-process")
    llm_cache_ttl: int = Field(default=300, ge=0, description="R31: LLM cache TTL in seconds")
    llm_cache_max_size: int = Field(default=256, ge=1, description="R31: max LLM cache entries")

    # ─── 嵌入（向量索引的写入/查询侧都用它，见 app/knowledge/embedder.create_embedder）───
    # 取值合法性由 `create_embedder()` 在使用点把关（不在导入期校验，见该函数注释）。
    embedding_provider: str = Field(
        default="auto",
        description="嵌入来源：ollama | hash | auto。auto=尝试语义嵌入，"
        "失败则**报错**（不再静默退回哈希），除非显式设为 hash。",
    )

    # ─── 知识库/向量 ───
    chroma_persist_dir: str = "./data/chroma"

    # ─── 缓存/队列 ───
    redis_url: str = "redis://localhost:6379/0"

    # ─── 存储 ───
    upload_dir: str = "./output"
    # 备份落点。以前只长在 `BackupManager()` 的构造默认值上（`backup_dir=` ./data/backups），
    # 于是『跑一遍测试』就会往仓库里写备份件，而且没有任何注入点能改它 —— 与 N71 的
    # `database_url` 同族（默认值是仓库内相对路径）。治法也同一条：默认行为不变，
    # 但环境变量能把落点挪走（测试会话就是这么钉的，见 tests/conftest.py）。
    backup_dir: str = "./data/backups"
    # 工作台案卷默认关闭；根目录只允许由服务端配置的逻辑名称映射，不接受浏览器路径。
    # 环境变量 WORKBENCH_CASE_ROOTS 支持 JSON 对象或 `key=路径;key2=路径2`。
    workbench_case_enabled: bool = False
    # 联合 str 让 EnvSettingsSource 不提前按 JSON 解码；before validator 统一转为 dict。
    workbench_case_roots: dict[str, str] | str = Field(default_factory=dict)
    # 可选的服务端已批准初始草稿（运行时 JSON）。留空关闭；浏览器不能提交路径。
    workbench_case_draft_file: str = ""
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

    # Phase 2 Task 1 修复轮: 解析类阻塞工作专用的有界线程池(app/core/offload.py)
    parse_max_workers: int = Field(
        default=4, ge=1, le=16,
        description="解析类阻塞工作专用的线程池上限；"
        "排队时间计入调用方超时（back-pressure 是有意的）",
    )

    # Phase 2 Task 2 B1: 银行流水导入（Excel/CSV/PDF/扫描件）的调用方预算。
    # 为什么不沿用 run_blocking 的 90s 默认值：扫描件对账单要把整份文件交给 OCR
    # （逐页，每页另受 ocr_timeout_seconds 约束），90s 对几十页的扫描件并不宽裕。
    # 到点是显式 503（app/core/errors.py:55 unavailable），不是把超时关掉。
    bank_flow_import_timeout_seconds: int = Field(
        default=120, ge=5, le=1800,
        description="一次银行流水导入（含扫描件 OCR 路线）的调用方超时上限；"
        "解析排队时间同样计入该预算",
    )

    # Phase 2 Task 2 B2: 进程数策略（app/main.py 的 workers 依据数据库类型决定）
    # SQLite + WORKERS>1 = 启动拒绝：链式留痕要求取号与追加被跨进程可见的锁罩住，
    # 而 PG 侧那把 pg_advisory_xact_lock（KNOWN_GAPS N46 的 (ii)，Task 6B 已落地并实测）
    # 在 SQLite 上是刻意 no-op。今天仍没数字的是多 worker 下的吞吐（KNOWN_GAPS N76）。
    workers: int = Field(
        default=1, ge=1,
        description="uvicorn 进程数；仅 PostgreSQL 可以 >1，SQLite 下 >1 直接拒绝启动",
    )

    # ─── 日志 ───
    log_level: str = "INFO"
    # Phase 1 Task 4: 审计留痕的权威记录是数据库里的哈希链
    # （app/services/chain_audit.py + audit_events 表），因为只有落库才谈得上
    # "不可悄悄改"。今天的 ./logs/audit.log.jsonl 明文追加退化为**可选镜像**：
    # 默认关，避免同一事件两份真相（谁改了哪一份说不清）；确实要文件副本做
    # grep/jq 取证时显式打开 AUDIT_LOG_JSONL_MIRROR=true。
    audit_log_jsonl_mirror: bool = Field(
        default=False,
        description="把审计事件同时追加到 ./logs/audit.log.jsonl（纯镜像，默认关）。"
        "数据库里的 audit_events 哈希链才是权威记录。",
    )
    metrics_token: str = Field(
        default="",
        description="指标端点(/metrics、/api/v1/system/metrics)的 Bearer 令牌。"
        "留空时仅允许 loopback 客户端抓取；生产环境留空且来源非本机将被拒绝。",
    )
    # R14: 日志配置中心化
    log_json: bool = Field(default=False, description="R14: 启用 JSON 结构化日志")
    log_disable_emoji: bool = Field(default=False, description="R14: 禁用 emoji 字符(Windows GBK 控制台兼容)")

    # ─── 统一默认凭据 (所有脚本必须使用) ───
    default_admin_username: str = "admin"
    default_admin_password: str = ""  # 必须通过环境变量 DEFAULT_ADMIN_PASSWORD 设置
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

    @field_validator("workbench_case_roots", mode="before")
    @classmethod
    def _parse_workbench_case_roots(cls, v: Any) -> dict[str, str]:
        """解析逻辑 root_key → 服务端绝对/相对路径；无效配置直接拒绝启动。"""
        import json

        if v is None or v == "":
            return {}
        if isinstance(v, dict):
            raw_items = v.items()
        elif isinstance(v, str):
            text = v.strip()
            if text.startswith("{"):
                try:
                    parsed = json.loads(text)
                except json.JSONDecodeError as exc:
                    raise ValueError("WORKBENCH_CASE_ROOTS 必须是合法 JSON 对象") from exc
                if not isinstance(parsed, dict):
                    raise ValueError("WORKBENCH_CASE_ROOTS JSON 顶层必须是对象")
                raw_items = parsed.items()
            else:
                parsed_items: list[tuple[str, str]] = []
                for item in text.split(";"):
                    item = item.strip()
                    if not item:
                        continue
                    if "=" not in item:
                        raise ValueError("WORKBENCH_CASE_ROOTS 使用 key=路径，多项以分号分隔")
                    key, path = item.split("=", 1)
                    parsed_items.append((key, path))
                raw_items = parsed_items
        else:
            raise ValueError("WORKBENCH_CASE_ROOTS 必须是 JSON 对象或 key=路径 文本")

        roots: dict[str, str] = {}
        for raw_key, raw_path in raw_items:
            key = str(raw_key).strip()
            path = str(raw_path).strip()
            if not key or not path:
                raise ValueError("WORKBENCH_CASE_ROOTS 的 key 和路径均不得为空")
            if key in {".", ".."} or "/" in key or "\\" in key or key != Path(key).name:
                raise ValueError(f"非法工作台 root_key：{key!r}")
            if key in roots:
                raise ValueError(f"工作台 root_key 重复：{key}")
            roots[key] = path
        return roots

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

        # 1b. 管理员密码必须通过环境变量设置
        if not self.default_admin_password:
            if self.is_production:
                raise ValueError("生产环境必须通过 DEFAULT_ADMIN_PASSWORD 环境变量设置管理员密码")
            # F-1 (N62): 原来是 `secrets.token_urlsafe(16)` + 每次覆写指针文件 ——
            # 于是"每构造一次 Settings 就换一个口令"，真人（和 HUSH）永远不知道自己该用什么登进去，
            # 而那个 gitignored 文件在每次 import app.core.config 之后都被刷掉。
            # 生产分支不许改：仍然拒绝静默降级。
            self.default_admin_password = _stable_generated_password()

        # 1c. LLM mock 降级策略：未显式配置时按环境决定
        # 生产默认禁止静默降到 mock —— 之前它无条件 True，于是"没配 key 也能起服务，
        # 但所有 AI 结论其实是 canned 文本"（docs/KNOWN_GAPS.md N16）。
        if self.llm_auto_fallback_to_mock is None:
            self.llm_auto_fallback_to_mock = not self.is_production

        # 1c-bis. Phase 1 完成定义 #5（R7）：生产环境选了真模型却没配 API key，
        # 必须在**构造 Settings 时**拒绝启动，而不是等到第一次 LLM 调用。
        # 此前 `LLM_PROVIDER=openai` + 无 key 在生产上一路能起来：
        # `manager.py:449` 与 `provider.py:91` 只 `logger.warning`，于是响应 200、
        # 结论却是 canned 文本 —— 正是 N16 的病灶，也是这份计划"诚实输出"的下限。
        #
        # 豁免集 `("mock", "ollama")` 与 `_create_provider_with_name()`
        # （app/infrastructure/llm/manager.py:438-500）的实际取值口径一致：
        #   - mock：显式选中的假数据模式，provider 不联网、本来就不要 key；
        #   - ollama：只用 `settings.ollama_base_url`（默认 http://localhost:11434，
        #     本机端点），`OllamaProvider` 根本没有 api_key 参数
        #     （app/infrastructure/llm/provider.py:395），要求 key 反而会挡掉一个
        #     完全可用的生产配置。
        # 其余任何名字（openai / auto / 自定义 provider 名）都会落到
        # OpenAICompatibleProvider，只认 `deepseek_api_key`，所以这里要求它非空。
        #
        # 两个要如实说明的边界：
        #   - 判据是 `is_production`，它含 `not debug` —— 与既有的弱密钥/管理员密码/
        #     CORS 三项生产校验同规（`ENV=production DEBUG=true` 时这些守卫都不生效）。
        #   - `LLM_PROVIDER=auto` 也会被要求 key：过去它靠
        #     `llm_auto_fallback_to_mock=true` 在没 key 时静默降到 mock
        #     （N37 就是这条：开发 .env 里带了那个 true）。现在这条路在
        #     `ENV=production` 下起不来了，属于完成定义 #5 要求的行为变化。
        # 首尾空白是复制粘贴的常态，不分环境都归一：带着空格的 key 从来不是调用方本意，
        # 而且只会变成一次难查的运行期鉴权失败。
        raw_key = self.deepseek_api_key or ""
        stripped_key = raw_key.strip()
        if stripped_key != raw_key:
            self.deepseek_api_key = stripped_key

        if self.is_production and self.llm_provider not in ("mock", "ollama"):
            # 判据与 `app/infrastructure/llm/manager.py:449` 的 `len(...) > 10` 对齐：
            # 原先只判 `if not key`，于是 `DEEPSEEK_API_KEY="   "` 能起服务，之后每次
            # LLM 调用都带着一个空白/垃圾 key 失败，或按降级策略退回 mock ——
            # 那正是完成定义 #5 要从后门关掉的事（N16/N37）。
            if not stripped_key or len(stripped_key) <= 10:
                raise ValueError(
                    f"生产环境 LLM_PROVIDER={self.llm_provider!r} 必须提供有效 API key，"
                    f"当前 DEEPSEEK_API_KEY 去空白后长度为 {len(stripped_key)}，"
                    "少于 11 个字符的值不可能是真 key："
                    "该 provider 走 OpenAI 兼容接口，没有可用 key 时每次 LLM 调用都会失败，"
                    "而系统过去只会记一行 warning 然后照常出结论（canned 文本冒充 AI 结论）。"
                    "请设置环境变量 DEEPSEEK_API_KEY（或 .env 里的同名项），"
                    "或把 LLM_PROVIDER 改为 mock / ollama。"
                )

        # N37：开发 `.env` 里的 true 原样带到生产时，默认值逻辑不会覆盖它；
        # 运行期一次 401 就可能把审计结论换成 canned 文本。显式 true 必须拒绝启动。
        # 放在 key 校验之后：生产 + 无 key + true 时先报更可操作的“缺 key”。
        if self.is_production and self.llm_auto_fallback_to_mock:
            raise ValueError(
                "生产环境禁止 LLM_AUTO_FALLBACK_TO_MOCK=true：运行期降级会把审计结论"
                "换成 mock 文本；请显式设为 false，或不要把开发 .env 带到生产"
            )

        # 1d. 生产环境强制收紧 CORS
        # P1 修复: cors_allow_origin_regex 的默认值是
        #   https?://(localhost|127\.0\.0\.1)(:\d+)?
        # 字段注释写着"生产环境应设为 None 收紧"，但此前没有任何代码执行这条约束 ——
        # 生产环境照常放行任意 localhost 端口。加上 compose 里 CORS_ORIGINS
        # 曾经默认 `*` 且 cors_allow_credentials=True，等价于
        # "任意来源 + 允许携带凭据"，对存放政府/财务审计数据的系统不可接受。
        #
        # 现改为: 生产环境若检测到通配来源或宽松正则则直接拒绝启动，
        # 强制运维显式声明可信来源。
        if not self.is_production and self.cors_allow_origin_regex is None:
            # 开发/测试沿用原先字段默认值提供的 localhost 宽松匹配
            self.cors_allow_origin_regex = r"https?://(localhost|127\.0\.0\.1)(:\d+)?"

        if self.is_production:
            origins = [o.strip() for o in (self.cors_origins or [])]
            if any(o == "*" for o in origins):
                raise ValueError(
                    "生产环境 CORS_ORIGINS 不得为 '*'。请显式列出可信前端来源，"
                    "例如 CORS_ORIGINS=https://audit.example.com"
                )
            if not origins:
                raise ValueError(
                    "生产环境必须显式设置 CORS_ORIGINS（逗号分隔的可信前端来源）"
                )
            if self.cors_allow_origin_regex:
                raise ValueError(
                    "生产环境必须将 CORS_ALLOW_ORIGIN_REGEX 设为空以禁用宽松匹配"
                )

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
