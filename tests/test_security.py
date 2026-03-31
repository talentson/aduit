"""
Security Utilities Tests
"""

import pytest

from app.utils.security import (
    SecurityConfig,
    create_security_headers,
    csrf_protection,
    input_validator,
    jwt_manager,
    password_manager,
    rate_limiter,
    sensitive_data_handler,
    validate_input_data,
    verify_permissions,
)


class TestSecurityUtilities:
    """测试安全工具"""

    def test_validate_email(self):
        """测试验证邮箱"""
        assert input_validator.validate_email("test@example.com") is True
        assert input_validator.validate_email("invalid-email") is False

    def test_validate_password(self):
        """测试验证密码"""
        # 测试强密码
        is_valid, errors = input_validator.validate_password("StrongP@ss123")
        assert is_valid
        assert len(errors) == 0

        # 测试弱密码
        is_valid, errors = input_validator.validate_password("weak")
        assert not is_valid
        assert len(errors) > 0

    def test_validate_username(self):
        """测试验证用户名"""
        # 测试有效用户名
        is_valid, errors = input_validator.validate_username("test_user")
        assert is_valid
        assert len(errors) == 0

        # 测试无效用户名
        is_valid, errors = input_validator.validate_username("ab")  # 太短
        assert not is_valid
        assert len(errors) > 0

        is_valid, errors = input_validator.validate_username("user@name")  # 包含特殊字符
        assert not is_valid
        assert len(errors) > 0

    def test_validate_file_extension(self):
        """测试验证文件扩展名"""
        allowed_extensions = [".txt", ".pdf", ".docx"]
        assert input_validator.validate_file_extension("test.txt", allowed_extensions) is True
        assert input_validator.validate_file_extension("test.jpg", allowed_extensions) is False

    def test_validate_file_size(self):
        """测试验证文件大小"""
        max_size = 1024  # 1KB
        assert input_validator.validate_file_size(512, max_size) is True
        assert input_validator.validate_file_size(2048, max_size) is False

    def test_sanitize_input(self):
        """测试清理输入"""
        input_str = "  包含  多余空格  和\n换行符  的输入  "
        sanitized = input_validator.sanitize_input(input_str)
        assert sanitized == "包含 多余空格 和换行符 的输入"

    def test_password_hashing(self):
        """测试密码哈希"""
        password = "test_password"
        hashed = password_manager.hash_password(password)
        assert password_manager.verify_password(password, hashed) is True
        assert password_manager.verify_password("wrong_password", hashed) is False

    def test_jwt_token(self):
        """测试 JWT 令牌"""
        data = {"user_id": 1, "username": "test_user"}
        access_token = jwt_manager.create_access_token(data)
        refresh_token = jwt_manager.create_refresh_token(data)

        # 解码访问令牌
        decoded = jwt_manager.decode_token(access_token)
        assert decoded is not None
        assert decoded["user_id"] == 1
        assert decoded["username"] == "test_user"

        # 解码刷新令牌
        decoded_refresh = jwt_manager.decode_token(refresh_token)
        assert decoded_refresh is not None
        assert decoded_refresh["user_id"] == 1
        assert decoded_refresh["username"] == "test_user"

    def test_sensitive_data_handler(self):
        """测试敏感数据处理"""
        # 测试邮箱掩码
        email = "test@example.com"
        masked_email = sensitive_data_handler.mask_email(email)
        assert masked_email == "te***@example.com"

        # 测试手机号掩码
        phone = "13812345678"
        masked_phone = sensitive_data_handler.mask_phone(phone)
        assert masked_phone == "138****5678"

        # 测试卡号掩码
        card = "1234567890123456"
        masked_card = sensitive_data_handler.mask_card(card)
        assert masked_card == "1234********3456"

    def test_csrf_protection(self):
        """测试 CSRF 保护"""
        token = csrf_protection.generate_csrf_token()
        assert len(token) == 64  # 32 bytes hex

        # 测试验证
        assert csrf_protection.verify_csrf_token(token, token) is True
        assert csrf_protection.verify_csrf_token(token, "wrong_token") is False

    def test_rate_limiter(self):
        """测试速率限制"""
        key = "test_key"

        # 测试允许请求
        for i in range(5):
            assert rate_limiter.is_allowed(key) is True

        # 测试剩余请求
        remaining = rate_limiter.get_remaining(key)
        assert remaining >= 95  # 假设默认限制为100

    def test_validate_input_data(self):
        """测试验证输入数据"""
        data = {"a": 1, "b": 2}
        required_fields = ["a", "b"]
        is_valid, missing = validate_input_data(data, required_fields)
        assert is_valid
        assert len(missing) == 0

        data = {"a": 1}
        is_valid, missing = validate_input_data(data, required_fields)
        assert not is_valid
        assert "b" in missing

    def test_create_security_headers(self):
        """测试创建安全头"""
        headers = create_security_headers()
        assert "X-Content-Type-Options" in headers
        assert "X-Frame-Options" in headers
        assert "X-XSS-Protection" in headers
        assert "Content-Security-Policy" in headers
        assert "Strict-Transport-Security" in headers

    def test_verify_permissions(self):
        """测试验证权限"""
        user_roles = ["admin", "user"]
        required_roles = ["admin"]
        assert verify_permissions(user_roles, required_roles) is True

        required_roles = ["superadmin"]
        assert verify_permissions(user_roles, required_roles) is False
