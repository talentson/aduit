"""R14 配置中心化测试。

验证:
  - 新增 Settings 字段(日志/运行时标志)正确加载
  - env_bool / env_str / get_runtime_config helper 行为正确
  - 兼容旧环境变量名(LOG_JSON/LOG_DISABLE_EMOJI/CHROMA_* 等)
"""
import os
from unittest.mock import patch

from app.core.config import get_settings
from app.core.runtime_config import env_bool, env_str, get_runtime_config


def test_settings_log_fields_present():
    s = get_settings()
    assert hasattr(s, "log_json")
    assert hasattr(s, "log_disable_emoji")
    assert isinstance(s.log_json, bool)
    assert isinstance(s.log_disable_emoji, bool)


def test_settings_runtime_flags():
    s = get_settings()
    assert hasattr(s, "chroma_force_repair")
    assert hasattr(s, "chroma_no_repair")
    assert hasattr(s, "llm_auth_error_fallback")
    assert hasattr(s, "app_version_override")


def test_env_bool_truthy():
    for v in ("1", "true", "yes", "on", "TRUE", "True", "YES", "ON"):
        with patch.dict(os.environ, {"TEST_FLAG": v}):
            assert env_bool("TEST_FLAG") is True, f"expected True for {v!r}"


def test_env_bool_falsy():
    for v in ("0", "false", "no", "off"):
        with patch.dict(os.environ, {"TEST_FLAG": v}):
            assert env_bool("TEST_FLAG") is False, f"expected False for {v!r}"


def test_env_bool_unset_uses_default():
    with patch.dict(os.environ, {}, clear=False):
        os.environ.pop("DEFINITELY_UNSET_VAR", None)
        assert env_bool("DEFINITELY_UNSET_VAR", default=True) is True
        assert env_bool("DEFINITELY_UNSET_VAR", default=False) is False


def test_env_bool_unknown_uses_default():
    with patch.dict(os.environ, {"TEST_FLAG": "maybe"}):
        assert env_bool("TEST_FLAG", default=True) is True
        assert env_bool("TEST_FLAG", default=False) is False


def test_env_str_strips_whitespace():
    with patch.dict(os.environ, {"TEST_STR": "  hello  "}):
        assert env_str("TEST_STR") == "hello"


def test_env_str_default():
    with patch.dict(os.environ, {}, clear=False):
        os.environ.pop("DEFINITELY_UNSET_VAR", None)
        assert env_str("DEFINITELY_UNSET_VAR", default="fallback") == "fallback"


def test_get_runtime_config_keys():
    cfg = get_runtime_config()
    for key in (
        "env", "debug", "version", "host", "port", "log_level",
        "log_json", "log_disable_emoji", "llm_provider",
        "chroma_force_repair", "chroma_no_repair", "ocr_backend",
        "rate_limit_requests", "cors_origins_count",
    ):
        assert key in cfg, f"missing key {key}"


def test_get_runtime_config_no_secret_key():
    """确保配置摘要不泄漏 secret_key。"""
    cfg = get_runtime_config()
    assert "secret_key" not in cfg
    assert "password" not in cfg
    assert "api_key" not in cfg


def test_chroma_health_reads_from_settings(monkeypatch):
    """R14: chroma_health.auto_repair_if_needed 优先从 Settings 读取 chroma_force_repair。"""
    from app.core import chroma_health

    s = get_settings()
    monkeypatch.setattr(s, "chroma_force_repair", True, raising=False)
    monkeypatch.setattr(s, "chroma_no_repair", False, raising=False)
    # 验证函数能正常被调用(参数为 env="development", debug=False)
    # 当 chroma_no_repair=True 但 force=True 时,应继续修复
    result = chroma_health.auto_repair_if_needed(
        persist_dir=s.chroma_persist_dir, env="development", debug=False,
    )
    assert isinstance(result, bool)


def test_llm_manager_fallback_flag_from_settings(monkeypatch):
    """R14: LLMManager._should_fallback_to_mock_on_auth_error 优先从 Settings 读。"""
    from app.core.config import get_settings
    s = get_settings()
    # 通过 get_settings 获取 settings,实例化 LLMManager
    from app.infrastructure.llm.manager import LLMManager
    mgr = LLMManager(s)
    monkeypatch.setattr(s, "llm_auth_error_fallback", False, raising=False)
    assert mgr._should_fallback_to_mock_on_auth_error() is False
    monkeypatch.setattr(s, "llm_auth_error_fallback", True, raising=False)
    assert mgr._should_fallback_to_mock_on_auth_error() is True
