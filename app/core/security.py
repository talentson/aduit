"""Security utilities - password hashing and JWT tokens."""
from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime, timedelta

import bcrypt
from jose import JWTError, jwt


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"), hashed_password.encode("utf-8")
        )
    except Exception:
        return False


def validate_password_strength(password: str) -> tuple[bool, str]:
    """验证密码强度。

    规则:
      - 至少 8 字符
      - 至少 1 个大写字母
      - 至少 1 个小写字母
      - 至少 1 个数字
      - 至少 1 个特殊字符

    Returns:
        (is_valid, error_message)
    """
    if len(password) < 8:
        return False, "密码至少 8 个字符"
    if len(password) > 128:
        return False, "密码不能超过 128 字符"
    if not re.search(r"[a-z]", password):
        return False, "密码必须包含至少 1 个小写字母"
    if not re.search(r"[A-Z]", password):
        return False, "密码必须包含至少 1 个大写字母"
    if not re.search(r"\d", password):
        return False, "密码必须包含至少 1 个数字"
    if not re.search(r"[!@#$%^&*()_+\-=\[\]{};':\"\\|,.<>/?]", password):
        return False, "密码必须包含至少 1 个特殊字符"
    return True, ""


def create_access_token(
    data: dict,
    secret_key: str,
    expires_delta: int = 30,
    algorithm: str = "HS256",
) -> str:
    now = datetime.now(UTC)
    to_encode = data.copy()
    # 确保 sub 是字符串（JWT 标准）
    if "sub" in to_encode:
        to_encode["sub"] = str(to_encode["sub"])
    to_encode.update({
        "iat": now,
        "jti": str(uuid.uuid4()),
        "exp": now + timedelta(minutes=expires_delta),
        "type": "access",
    })
    return jwt.encode(to_encode, secret_key, algorithm=algorithm)


def create_refresh_token(
    data: dict,
    secret_key: str,
    expires_delta: int = 7,
    algorithm: str = "HS256",
) -> str:
    now = datetime.now(UTC)
    to_encode = data.copy()
    if "sub" in to_encode:
        to_encode["sub"] = str(to_encode["sub"])
    to_encode.update({
        "iat": now,
        "jti": str(uuid.uuid4()),
        "exp": now + timedelta(days=expires_delta),
        "type": "refresh",
    })
    return jwt.encode(to_encode, secret_key, algorithm=algorithm)


def decode_token(token: str, secret_key: str, expected_type: str = "access", algorithm: str = "HS256") -> dict:
    try:
        payload = jwt.decode(token, secret_key, algorithms=[algorithm])
        if payload.get("type") != expected_type:
            raise JWTError("Invalid token type")
        return payload
    except JWTError:
        raise