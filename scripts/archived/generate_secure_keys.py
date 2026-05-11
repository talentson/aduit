#!/usr/bin/env python3
"""
审计系统 - 安全密钥生成脚本

该脚本用于生成审计系统所需的所有安全密钥，包括：
- JWT密钥
- AES加密密钥
- Fernet加密密钥
- 数据库密码
- Redis密码

使用方法:
    python scripts/generate_secure_keys.py
"""

import secrets
import base64
import os
from cryptography.fernet import Fernet


def generate_jwt_key() -> str:
    """生成JWT认证密钥"""
    return secrets.token_urlsafe(64)


def generate_aes_key() -> str:
    """生成AES加密密钥（32字节，base64编码）"""
    return base64.b64encode(os.urandom(32)).decode()


def generate_fernet_key() -> str:
    """生成Fernet加密密钥"""
    return Fernet.generate_key().decode()


def generate_strong_password(length: int = 24) -> str:
    """生成强密码"""
    alphabet = (
        "abcdefghijklmnopqrstuvwxyz"
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        "0123456789"
        "!@#$%^&*()_+-=[]{}|;:,.<>?"
    )
    password = ''.join(secrets.choice(alphabet) for _ in range(length))
    return password


def main():
    """生成并输出所有安全密钥"""
    print("=" * 70)
    print("审计系统 - 安全密钥生成器")
    print("=" * 70)
    print()

    # 生成JWT密钥
    jwt_key = generate_jwt_key()
    print("JWT认证密钥:")
    print(f"SECRET_KEY={jwt_key}")
    print()

    # 生成AES加密密钥
    aes_key = generate_aes_key()
    print("AES加密密钥:")
    print(f"AES_ENCRYPTION_KEY={aes_key}")
    print()

    # 生成Fernet密钥
    fernet_key = generate_fernet_key()
    print("Fernet加密密钥:")
    print(f"FERNET_KEY={fernet_key}")
    print()

    # 生成数据库密码
    db_password = generate_strong_password(24)
    print("PostgreSQL数据库密码:")
    print(f"POSTGRES_PASSWORD={db_password}")
    print()

    # 生成Redis密码
    redis_password = generate_strong_password(24)
    print("Redis密码:")
    print(f"REDIS_PASSWORD={redis_password}")
    print()

    # 生成Grafana管理员密码
    grafana_password = generate_strong_password(16)
    print("Grafana管理员密码:")
    print(f"GRAFANA_ADMIN_PASSWORD={grafana_password}")
    print()

    print("=" * 70)
    print("重要提示:")
    print("=" * 70)
    print("1. 请将上述密钥复制到您的 .env 文件中")
    print("2. 请妥善保管这些密钥，不要泄露")
    print("3. 建议定期更换密钥（每3-6个月）")
    print("4. 生产环境部署前，必须更换所有默认密钥")
    print("5. 不要将 .env 文件提交到版本控制系统")
    print()


if __name__ == "__main__":
    main()
