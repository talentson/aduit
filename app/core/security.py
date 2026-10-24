"""Security utilities - password hashing, JWT tokens, and TOTP MFA."""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import struct
import time
import uuid
from datetime import UTC, datetime, timedelta

import bcrypt
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from jose import JWTError, jwt

# R51-R60: Explicit bcrypt cost factor.
# OWASP recommends >= 12 as of 2025. Higher values increase CPU cost per hash,
# slowing brute-force attacks. 12 is a balanced default (~250ms per verify).
BCRYPT_COST_FACTOR: int = 12

# 域分离的标签。它们不是秘密（写在这里、进仓库），秘密只有一个 `SECRET_KEY`；
# 标签的作用是让"一把钥匙开三把锁"变成"一把母钥匙、三把互不相干的子钥匙"：
# 任何一条路上泄漏了**子钥匙**（比如某个日志把签名密钥打出来），另外两把仍然安全。
# D1 复审实测过耦合的后果：改之前 `resolve_secret()` 与 `settings.secret_key` 同值，
# 所以泄漏 JWT 密钥 = 能重签整条审计链 = 能解出所有人存在库里的 TOTP 种子。
PURPOSE_JWT_HS256 = b"audit-platform-jwt-hs256-v1"
PURPOSE_MFA_ENCRYPT = b"audit-platform-mfa-secret-enc-v1"
PURPOSE_AUDIT_CHAIN = b"audit-platform-audit-chain-v1"


def derive_purpose_key(master: str, purpose: bytes) -> str:
    """HKDF-SHA256 从母密钥派生**某一用途**的密钥（64 个 hex 字符，纯文本好比较/好打印）。

    salt 用零而不是省略：HKDF 的 extract 阶段在 salt=None 时按全零处理，写死成 b""
    是为了"今天的派生"和"以后有人换 salt"这两件事在字节上可区分，而不是靠记忆。
    """
    if not master.strip():
        raise ValueError("派生子密钥需要非空母密钥")
    material = HKDF(
        algorithm=hashes.SHA256(), length=32, salt=b"", info=purpose
    ).derive(master.encode("utf-8"))
    return material.hex()


def _get_fernet(secret_key: str) -> Fernet:
    """从应用 secret_key 派生 Fernet 密钥（走域分离，不再与 JWT / 审计链共用母值）。

    ⚠️ 这一改会让**旧密文解不开**：`decrypt_mfa_secret()` 那条已有的降级路径就是为此准备的
    （响亮告警 + 让用户重设 MFA，不静默返回垃圾）。本机实测 `users` 2 行、
    `mfa_secret` 非空 **0 行** ⇒ 今天不丢任何人的 MFA。已经在跑的实例若库里存过密文，
    需要一次重加密（未做，属另一笔账）。
    """
    derived = derive_purpose_key(secret_key, PURPOSE_MFA_ENCRYPT)
    return Fernet(base64.urlsafe_b64encode(bytes.fromhex(derived)))


def encrypt_mfa_secret(plain_secret: str, app_secret_key: str) -> str:
    """加密MFA密钥用于数据库存储。"""
    f = _get_fernet(app_secret_key)
    return f.encrypt(plain_secret.encode("utf-8")).decode("ascii")


def decrypt_mfa_secret(encrypted_secret: str, app_secret_key: str) -> str:
    """解密数据库中存储的MFA密钥。空值或旧格式明文直接返回。"""
    if not encrypted_secret:
        return ""
    try:
        f = _get_fernet(app_secret_key)
        return f.decrypt(encrypted_secret.encode("ascii")).decode("utf-8")
    except Exception:
        import logging
        logging.getLogger("audit.security").warning(
            "MFA 密钥解密失败,请用户重新设置 MFA"
        )
        return ""


def hash_password(password: str) -> str:
    # R51-R60: Use explicit cost factor for consistent security posture.
    return bcrypt.hashpw(
        password.encode("utf-8"), bcrypt.gensalt(rounds=BCRYPT_COST_FACTOR)
    ).decode("utf-8")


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
    return jwt.encode(to_encode, derive_purpose_key(secret_key, PURPOSE_JWT_HS256),
                      algorithm=algorithm)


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
    return jwt.encode(to_encode, derive_purpose_key(secret_key, PURPOSE_JWT_HS256),
                      algorithm=algorithm)


def decode_token(token: str, secret_key: str, expected_type: str = "access", algorithm: str = "HS256") -> dict:
    try:
        payload = jwt.decode(token, derive_purpose_key(secret_key, PURPOSE_JWT_HS256),
                             algorithms=[algorithm])
        if payload.get("type") != expected_type:
            raise JWTError("Invalid token type")
        return payload
    except JWTError:
        raise


# ─── TOTP (RFC 6238) 双因素认证 ───

TOTP_PERIOD = 30
TOTP_DIGITS = 6
TOTP_WINDOW = 1


def generate_totp_secret() -> str:
    """生成20字节base32编码的TOTP密钥。"""
    raw = uuid.uuid4().bytes + uuid.uuid4().bytes[:4]
    return base64.b32encode(raw).decode("ascii").rstrip("=")


def _hotp(secret: str, counter: int) -> str:
    """HMAC-based One-Time Password (RFC 4226)。"""
    try:
        key = base64.b32decode(secret.upper() + "=" * ((8 - len(secret) % 8) % 8))
    except Exception:
        return "000000"
    msg = struct.pack(">Q", counter)
    h = hmac.new(key, msg, hashlib.sha1).digest()
    offset = h[-1] & 0x0F
    binary = struct.unpack(">I", h[offset:offset + 4])[0] & 0x7FFFFFFF
    otp = binary % (10 ** TOTP_DIGITS)
    return str(otp).zfill(TOTP_DIGITS)


def verify_totp(secret: str, code: str, window: int = TOTP_WINDOW) -> bool:
    """验证TOTP码，允许±window个时间步的漂移。"""
    if not secret or not code or not code.isdigit() or len(code) != TOTP_DIGITS:
        return False
    now = int(time.time()) // TOTP_PERIOD
    for delta in range(-window, window + 1):
        if _hotp(secret, now + delta) == code:
            return True
    return False


def get_totp_provisioning_uri(secret: str, username: str, issuer: str = "AuditSystem") -> str:
    """生成otpauth:// URI，供二维码生成器扫描。"""
    import urllib.parse
    params = urllib.parse.urlencode({
        "secret": secret,
        "issuer": issuer,
        "algorithm": "SHA1",
        "digits": TOTP_DIGITS,
        "period": TOTP_PERIOD,
    })
    return f"otpauth://totp/{urllib.parse.quote(issuer)}:{urllib.parse.quote(username)}?{params}"


def create_mfa_temp_token(user_id: str, secret_key: str, expires_minutes: int = 5) -> str:
    """创建MFA二阶段验证临时token（密码验证通过但MFA未验证时发放）。"""
    now = datetime.now(UTC)
    to_encode = {
        "sub": str(user_id),
        "iat": now,
        "jti": str(uuid.uuid4()),
        "exp": now + timedelta(minutes=expires_minutes),
        "type": "mfa_pending",
    }
    return jwt.encode(to_encode, derive_purpose_key(secret_key, PURPOSE_JWT_HS256),
                      algorithm="HS256")
