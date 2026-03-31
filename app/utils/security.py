"""
Security Utilities

This module provides security-related utilities, including input validation,
authentication, authorization, and sensitive information handling.
"""

import hashlib
import os
import re
import secrets
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple, Union

# Load environment variables from .env file
from dotenv import load_dotenv
load_dotenv()

from fastapi import HTTPException, status
from jose import JWTError, jwt
import bcrypt
from pydantic import BaseModel, validator


# JWT Configuration
def _get_secret_key() -> str:
    """Get JWT secret key, production environment must be configured from environment variable"""
    secret = os.getenv("SECRET_KEY")

    is_testing = "pytest" in os.environ.get("_", "").lower() or "pytest" in sys.modules

    is_production = (
        os.getenv("DEBUG_MODE", "false").lower() != "true" and not is_testing
    )

    DANGEROUS_SECRETS = [
        "your-secret-key-change-in-production",
        "secret",
        "password",
        "123456",
        "jwt-secret",
        "",
    ]

    if not secret:
        if is_production:
            raise ValueError(
                "Production environment must configure SECRET_KEY environment variable! Please set a strong key."
            )
        import warnings

        warnings.warn(
            "SECRET_KEY not set! Random key only allowed in development environment.",
            UserWarning,
            stacklevel=2,
        )
        return secrets.token_urlsafe(32)

    if secret in DANGEROUS_SECRETS:
        if is_production:
            raise ValueError(
                "SECRET_KEY uses insecure default value! Please configure a strong key."
            )
        import warnings

        warnings.warn(
            "SECRET_KEY uses insecure default value! Please configure a strong key in production.",
            UserWarning,
            stacklevel=2,
        )

    if len(secret) < 32:
        if is_production:
            raise ValueError(
                "SECRET_KEY length less than 32 characters! Please use a stronger key."
            )
        import warnings

        warnings.warn(
            "SECRET_KEY length less than 32 characters! Recommend using a stronger key.",
            UserWarning,
            stacklevel=2,
        )

    return secret


SECRET_KEY = _get_secret_key()
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
REFRESH_TOKEN_EXPIRE_DAYS = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7"))


class ValidationError(Exception):
    """Validation error exception"""

    pass


class SecurityConfig(BaseModel):
    """Security configuration"""

    secret_key: str = SECRET_KEY
    algorithm: str = ALGORITHM
    access_token_expire_minutes: int = ACCESS_TOKEN_EXPIRE_MINUTES
    refresh_token_expire_days: int = REFRESH_TOKEN_EXPIRE_DAYS
    password_min_length: int = 8
    password_require_uppercase: bool = True
    password_require_lowercase: bool = True
    password_require_digit: bool = True
    password_require_special: bool = True


class InputValidator:
    """Input validator"""

    @staticmethod
    def validate_email(email: str) -> bool:
        """
        Validate email format

        Args:
            email: Email to validate

        Returns:
            Whether email is valid
        """
        email_pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
        return re.match(email_pattern, email) is not None

    @staticmethod
    def validate_password(
        password: str, config: Optional[SecurityConfig] = None
    ) -> Tuple[bool, List[str]]:
        """
        Validate password strength

        Args:
            password: Password to validate
            config: Security configuration

        Returns:
            (is_valid, error_messages)
        """
        if not config:
            config = SecurityConfig()

        errors = []

        # Check length
        if len(password) < config.password_min_length:
            errors.append(f"密码长度必须至少为 {config.password_min_length} 个字符")

        # Check uppercase
        if config.password_require_uppercase and not re.search(r"[A-Z]", password):
            errors.append("密码必须包含至少一个大写字母")

        # Check lowercase
        if config.password_require_lowercase and not re.search(r"[a-z]", password):
            errors.append("密码必须包含至少一个小写字母")

        # Check digit
        if config.password_require_digit and not re.search(r"\d", password):
            errors.append("密码必须包含至少一个数字")

        # Check special character
        if config.password_require_special and not re.search(
            r'[!@#$%^&*(),.?":{}|<>]', password
        ):
            errors.append("密码必须包含至少一个特殊字符")

        return len(errors) == 0, errors

    @staticmethod
    def validate_username(username: str) -> Tuple[bool, List[str]]:
        """
        Validate username

        Args:
            username: Username to validate

        Returns:
            (is_valid, error_messages)
        """
        errors = []

        # Check length
        if len(username) < 3:
            errors.append("用户名长度必须至少为 3 个字符")
        if len(username) > 20:
            errors.append("用户名长度不能超过 20 个字符")

        # Check characters
        if not re.match(r"^[a-zA-Z0-9_]+$", username):
            errors.append("用户名只能包含字母、数字和下划线")

        return len(errors) == 0, errors

    @staticmethod
    def validate_file_extension(filename: str, allowed_extensions: List[str]) -> bool:
        """
        Validate file extension

        Args:
            filename: Filename to validate
            allowed_extensions: List of allowed extensions

        Returns:
            Whether file extension is valid
        """
        ext = os.path.splitext(filename)[1].lower()
        return ext in allowed_extensions

    @staticmethod
    def validate_file_size(file_size: int, max_size: int) -> bool:
        """
        Validate file size

        Args:
            file_size: File size in bytes
            max_size: Maximum allowed size in bytes

        Returns:
            Whether file size is valid
        """
        return file_size <= max_size

    @staticmethod
    def sanitize_input(input_str: str) -> str:
        """
        Sanitize input string

        Args:
            input_str: Input string to sanitize

        Returns:
            Sanitized string
        """
        # Remove control characters
        sanitized = re.sub(r"[\x00-\x1f\x7f]", "", input_str)
        # Remove excessive whitespace
        sanitized = re.sub(r"\s+", " ", sanitized).strip()
        return sanitized


class PasswordManager:
    """Password manager"""

    @staticmethod
    def hash_password(password: str) -> str:
        """
        Hash password

        Args:
            password: Plain password

        Returns:
            Hashed password
        """
        # Bcrypt only processes the first 72 bytes of a password
        password = password[:72]
        salt = bcrypt.gensalt()
        hashed = bcrypt.hashpw(password.encode("utf-8"), salt)
        return hashed.decode("utf-8")

    @staticmethod
    def verify_password(plain_password: str, hashed_password: str) -> bool:
        """
        Verify password

        Args:
            plain_password: Plain password
            hashed_password: Hashed password

        Returns:
            Whether password is correct
        """
        # Bcrypt only processes the first 72 bytes of a password
        plain_password = plain_password[:72]
        return bcrypt.checkpw(
            plain_password.encode("utf-8"), hashed_password.encode("utf-8")
        )


class JWTManager:
    """JWT manager"""

    def __init__(self, config: Optional[SecurityConfig] = None):
        self.config = config or SecurityConfig()

    def create_access_token(
        self, data: dict, expires_delta: Optional[timedelta] = None
    ) -> str:
        """
        Create JWT access token

        Args:
            data: Data to encode
            expires_delta: Expiration delta

        Returns:
            Encoded JWT token
        """
        to_encode = data.copy()
        if expires_delta:
            expire = datetime.now(timezone.utc) + expires_delta
        else:
            expire = datetime.now(timezone.utc) + timedelta(
                minutes=self.config.access_token_expire_minutes
            )

        to_encode.update({"exp": expire, "type": "access"})
        encoded_jwt = jwt.encode(
            to_encode, self.config.secret_key, algorithm=self.config.algorithm
        )
        return encoded_jwt

    def create_refresh_token(self, data: dict) -> str:
        """
        Create JWT refresh token

        Args:
            data: Data to encode

        Returns:
            Encoded JWT token
        """
        to_encode = data.copy()
        expire = datetime.now(timezone.utc) + timedelta(
            days=self.config.refresh_token_expire_days
        )
        to_encode.update({"exp": expire, "type": "refresh"})
        encoded_jwt = jwt.encode(
            to_encode, self.config.secret_key, algorithm=self.config.algorithm
        )
        return encoded_jwt

    def decode_token(self, token: str) -> Optional[Dict[str, Any]]:
        """
        Decode and validate JWT token

        Args:
            token: JWT token

        Returns:
            Decoded token data or None if invalid
        """
        try:
            payload = jwt.decode(
                token, self.config.secret_key, algorithms=[self.config.algorithm]
            )
            return payload
        except JWTError:
            return None


class SensitiveDataHandler:
    """Sensitive data handler"""

    @staticmethod
    def mask_email(email: str) -> str:
        """
        Mask email address

        Args:
            email: Email address to mask

        Returns:
            Masked email
        """
        parts = email.split("@")
        if len(parts) != 2:
            return email

        username, domain = parts
        if len(username) <= 2:
            masked_username = username[0] + "*" * (len(username) - 1)
        else:
            masked_username = (
                username[:2] + "***" + "*" * (len(username) - 5)
                if len(username) > 5
                else username[:2] + "***"
            )

        return f"{masked_username}@{domain}"

    @staticmethod
    def mask_phone(phone: str) -> str:
        """
        Mask phone number

        Args:
            phone: Phone number to mask

        Returns:
            Masked phone number
        """
        if len(phone) <= 7:
            return phone

        return phone[:3] + "*" * (len(phone) - 7) + phone[-4:]

    @staticmethod
    def mask_card(card: str) -> str:
        """
        Mask credit card number

        Args:
            card: Credit card number to mask

        Returns:
            Masked card number
        """
        if len(card) <= 8:
            return card

        return card[:4] + "*" * (len(card) - 8) + card[-4:]

    @staticmethod
    def encrypt_data(data: str, key: str) -> str:
        """
        Encrypt sensitive data using Fernet (symmetric encryption)

        Args:
            data: Data to encrypt
            key: Encryption key (must be base64-encoded 32-byte key)

        Returns:
            Encrypted data (base64-encoded)
        """
        from cryptography.fernet import Fernet, InvalidToken

        # Generate a valid Fernet key from the provided key
        # Use PBKDF2 to derive a proper key from the user's key
        key_bytes = key.encode() if isinstance(key, str) else key
        # Ensure key is exactly 32 bytes for Fernet
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
        import base64

        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=os.getenv(
                "ENCRYPTION_SALT", "audit_system_default_salt"
            ).encode(),  # 从环境变量读取
            iterations=480000,
        )
        derived_key = base64.urlsafe_b64encode(kdf.derive(key_bytes))

        f = Fernet(derived_key)
        encrypted = f.encrypt(data.encode("utf-8"))
        return encrypted.decode("utf-8")

    @staticmethod
    def decrypt_data(encrypted_data: str, key: str) -> str:
        """
        Decrypt sensitive data using Fernet

        Args:
            encrypted_data: Encrypted data
            key: Encryption key

        Returns:
            Decrypted data
        """
        from cryptography.fernet import Fernet, InvalidToken

        # Derive the same key as encrypt_data
        key_bytes = key.encode() if isinstance(key, str) else key
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
        import base64

        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=os.getenv("ENCRYPTION_SALT", "audit_system_default_salt").encode(),
            iterations=480000,
        )
        derived_key = base64.urlsafe_b64encode(kdf.derive(key_bytes))

        f = Fernet(derived_key)
        decrypted = f.decrypt(encrypted_data.encode("utf-8"))
        return decrypted.decode("utf-8")


class TOTPManager:
    """TOTP (Time-based One-Time Password) manager for MFA"""

    @staticmethod
    def generate_secret() -> str:
        """
        Generate a secret key for TOTP

        Returns:
            Base32 encoded secret key
        """
        import pyotp

        return pyotp.random_base32()

    @staticmethod
    def generate_qr_code_url(
        secret: str, username: str, issuer: str = "Audit System"
    ) -> str:
        """
        Generate QR code URL for TOTP setup

        Args:
            secret: TOTP secret key
            username: User's username or email
            issuer: Issuer name

        Returns:
            QR code URL
        """
        import pyotp

        return pyotp.totp.TOTP(secret).provisioning_uri(username, issuer_name=issuer)

    @staticmethod
    def verify_totp(secret: str, token: str) -> bool:
        """
        Verify TOTP token

        Args:
            secret: TOTP secret key
            token: TOTP token to verify

        Returns:
            Whether token is valid
        """
        import pyotp

        totp = pyotp.TOTP(secret)
        return totp.verify(token)

    @staticmethod
    def generate_recovery_codes(count: int = 10) -> list:
        """
        Generate recovery codes for MFA

        Args:
            count: Number of recovery codes to generate

        Returns:
            List of recovery codes
        """
        codes = []
        for _ in range(count):
            code = secrets.token_hex(4).upper()
            # Format as XXXX-XXXX
            formatted_code = f"{code[:4]}-{code[4:]}"
            codes.append(formatted_code)
        return codes

    @staticmethod
    def verify_recovery_code(stored_codes: list, code: str) -> bool:
        """
        Verify recovery code

        Args:
            stored_codes: List of stored recovery codes
            code: Recovery code to verify

        Returns:
            Whether recovery code is valid
        """
        return code in stored_codes


class CSRFProtection:
    """CSRF protection"""

    @staticmethod
    def generate_csrf_token() -> str:
        """
        Generate CSRF token

        Returns:
            CSRF token
        """
        return secrets.token_hex(32)

    @staticmethod
    def verify_csrf_token(token: str, stored_token: str) -> bool:
        """
        Verify CSRF token

        Args:
            token: Token from request
            stored_token: Token from session

        Returns:
            Whether token is valid
        """
        return secrets.compare_digest(token, stored_token)


class RateLimiter:
    """Rate limiter"""

    def __init__(self, max_requests: int = 100, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.requests = {}  # key: client identifier, value: list of timestamps

    def is_allowed(self, client_id: str) -> bool:
        """
        Check if request is allowed

        Args:
            client_id: Client identifier

        Returns:
            Whether request is allowed
        """
        current_time = datetime.now(timezone.utc).timestamp()

        # Remove old requests
        if client_id in self.requests:
            self.requests[client_id] = [
                t
                for t in self.requests[client_id]
                if current_time - t < self.window_seconds
            ]
        else:
            self.requests[client_id] = []

        # Check if within limit
        if len(self.requests[client_id]) >= self.max_requests:
            return False

        # Add current request
        self.requests[client_id].append(current_time)
        return True

    def get_remaining(self, client_id: str) -> int:
        """
        Get remaining requests

        Args:
            client_id: Client identifier

        Returns:
            Remaining requests
        """
        current_time = datetime.now(timezone.utc).timestamp()

        # Remove old requests
        if client_id in self.requests:
            self.requests[client_id] = [
                t
                for t in self.requests[client_id]
                if current_time - t < self.window_seconds
            ]
        else:
            self.requests[client_id] = []

        return max(0, self.max_requests - len(self.requests[client_id]))


# Global instances
security_config = SecurityConfig()
input_validator = InputValidator()
password_manager = PasswordManager()
jwt_manager = JWTManager(security_config)
sensitive_data_handler = SensitiveDataHandler()
totp_manager = TOTPManager()
csrf_protection = CSRFProtection()
rate_limiter = RateLimiter()


def validate_input_data(
    data: Dict[str, Any], required_fields: List[str]
) -> Tuple[bool, List[str]]:
    """
    Validate input data

    Args:
        data: Input data
        required_fields: List of required fields

    Returns:
        (is_valid, missing_fields)
    """
    missing = []
    for field in required_fields:
        if field not in data or not data[field]:
            missing.append(field)
    return len(missing) == 0, missing


def create_security_headers() -> Dict[str, str]:
    """
    Create security headers

    Returns:
        Security headers
    """
    return {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "X-XSS-Protection": "1; mode=block",
        "Content-Security-Policy": "default-src 'self'",
        "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    }


def verify_permissions(user_roles: List[str], required_roles: List[str]) -> bool:
    """
    Verify user permissions

    Args:
        user_roles: User roles
        required_roles: Required roles

    Returns:
        Whether user has required permissions
    """
    return any(role in required_roles for role in user_roles)
