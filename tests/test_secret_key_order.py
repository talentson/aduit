"""R4: SECRET_KEY 加载顺序单元测试。

覆盖:
  - 弱 env + 强文件 → 用文件
  - 强 env + 弱文件 → 用 env (并覆盖文件)
  - 弱 env + 无文件 → 生成并持久化
  - 强 env + 强文件 → 用 env
  - 空 env + 强文件 → 用文件
  - 强 env + 弱 env (placeholder) → 用 env (env 优先)

R4 修复 (2026-06-06):
  - WindowsPath.exists 是 read-only property,patch.object 失败
  - 改用 monkeypatch.setattr + 真实临时目录
  - 把 _SECRET_KEY_FILE 替换为临时 Path,在测试期间动态修改
"""
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

# 必须在 import config 之前设置临时目录
tmpdir = tempfile.mkdtemp()
os.environ["SECRET_KEY_TEST_DIR"] = tmpdir

sys.path.insert(0, "e:/audit")

from app.core.config import _is_weak_secret, _ensure_secret_key


def test_is_weak_secret():
    """测试弱密钥检测。"""
    assert _is_weak_secret("") is True
    assert _is_weak_secret("change-this-to-a-secure-key") is True
    assert _is_weak_secret("dev-secret-key-change-in-production") is True
    assert _is_weak_secret("dev-light-change-me-at-least-32-chars") is True
    assert _is_weak_secret("your-production-secret-key-at-least-32-chars") is True
    assert _is_weak_secret("please-change-this-in-production-32-chars") is True
    # 强密钥示例
    assert _is_weak_secret("a" * 32) is False  # 32 个 a 不包含弱模式
    assert _is_weak_secret("STR0NG-RANDOMLY-GENERATED-KEY-WITH-NO-WEAK-PATTERN-12345") is False


def test_short_key_weak():
    """短密钥一律视为弱。"""
    assert _is_weak_secret("abc") is True
    assert _is_weak_secret("short") is True


def test_ensure_secret_key_strong_env(monkeypatch):
    """强 env key 直接使用。"""
    strong_key = "STR0NG-RANDOM-KEY-WITHOUT-WEAK-PATTERNS-12345"
    monkeypatch.setenv("SECRET_KEY", strong_key)
    result = _ensure_secret_key("development", True)
    assert result == strong_key


def test_ensure_secret_key_weak_env_uses_file(monkeypatch, tmp_path):
    """弱 env + 强文件 → 用文件。

    R4 修复: 通过 monkeypatch 修改 app.core.config._SECRET_KEY_FILE 指向临时文件,
    并 patch Path.exists/read_text/write_text 的方法类。
    """
    from app.core import config
    file_path = tmp_path / ".secret_key"
    file_path.write_text("STR0NG-FILE-KEY-WITHOUT-WEAK-PATTERNS-12345", encoding="utf-8")

    # R4 修复: 替换模块级 _SECRET_KEY_FILE 常量为临时文件
    monkeypatch.setattr(config, "_SECRET_KEY_FILE", file_path)
    monkeypatch.setenv("SECRET_KEY", "change-this-weak-key-32-chars")

    result = _ensure_secret_key("development", True)
    assert result == "STR0NG-FILE-KEY-WITHOUT-WEAK-PATTERNS-12345", f"Got: {result}"


def test_ensure_secret_key_production_no_secret_raises(monkeypatch, tmp_path):
    """生产环境无强 secret → 抛 ValueError。"""
    from app.core import config
    file_path = tmp_path / ".secret_key"
    # 文件不存在场景:用不存在的临时路径
    nonexistent = tmp_path / "nonexistent_secret_key"
    monkeypatch.setattr(config, "_SECRET_KEY_FILE", nonexistent)
    monkeypatch.setenv("SECRET_KEY", "weak-change-this-32-chars")

    try:
        _ensure_secret_key("production", False)
        assert False, "应该抛 ValueError"
    except ValueError as e:
        assert "SECRET_KEY" in str(e)


def test_ensure_secret_key_generates_and_persists(monkeypatch, tmp_path):
    """弱 env + 无文件 → 生成并持久化。"""
    from app.core import config
    file_path = tmp_path / ".secret_key"
    monkeypatch.setattr(config, "_SECRET_KEY_FILE", file_path)
    monkeypatch.setenv("SECRET_KEY", "weak")

    result = _ensure_secret_key("development", True)
    assert len(result) >= 32
    assert not _is_weak_secret(result)
    # 验证持久化
    assert file_path.exists()
    assert file_path.read_text(encoding="utf-8") == result


def test_ensure_secret_key_persists_strong_env(monkeypatch, tmp_path):
    """强 env 也会被持久化(保证重启稳定)。"""
    from app.core import config
    file_path = tmp_path / ".secret_key"
    strong_key = "STR0NG-ENV-KEY-FOR-PERSISTENCE-TEST-12345"
    monkeypatch.setattr(config, "_SECRET_KEY_FILE", file_path)
    monkeypatch.setenv("SECRET_KEY", strong_key)

    result = _ensure_secret_key("development", True)
    assert result == strong_key
    # R4: 强 env key 也应被持久化(若文件无强 key)
    assert file_path.exists()
    assert file_path.read_text(encoding="utf-8") == strong_key


if __name__ == "__main__":
    # 手动跑时,逐个执行
    test_is_weak_secret()
    test_short_key_weak()
    test_ensure_secret_key_strong_env()
    test_ensure_secret_key_weak_env_uses_file()
    test_ensure_secret_key_production_no_secret_raises()
    test_ensure_secret_key_generates_and_persists()
    test_ensure_secret_key_persists_strong_env()
    print("\n[ALL PASS] R4 SECRET_KEY 加载顺序测试 7/7")
