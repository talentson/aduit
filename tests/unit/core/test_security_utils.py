"""
测试安全工具模块 - 验证bcrypt密码哈希修复
"""
import pytest


class TestSecurityUtils:
    """测试 security_utils.py 的密码哈希功能"""

    def test_hash_password_returns_bcrypt_format(self):
        """验证hash_password返回bcrypt格式（60字符，$2b$前缀）"""
        from app.utils.security_utils import hash_password
        hashed = hash_password("test_password")
        assert hashed.startswith("$2b$")
        assert len(hashed) == 60

    def test_verify_password_correct(self):
        """验证正确密码可以通过验证"""
        from app.utils.security_utils import hash_password, verify_password
        hashed = hash_password("test_password")
        assert verify_password("test_password", hashed) is True

    def test_verify_password_incorrect(self):
        """验证错误密码不能通过验证"""
        from app.utils.security_utils import hash_password, verify_password
        hashed = hash_password("test_password")
        assert verify_password("wrong_password", hashed) is False

    def test_hash_password_different_salts(self):
        """验证同一密码两次哈希结果不同（不同盐值）"""
        from app.utils.security_utils import hash_password
        hash1 = hash_password("test_password")
        hash2 = hash_password("test_password")
        assert hash1 != hash2

    def test_generate_token(self):
        """验证token生成功能"""
        from app.utils.security_utils import generate_token
        token = generate_token(32)
        assert isinstance(token, str)
        assert len(token) == 64  # hex编码，32字节=64字符
