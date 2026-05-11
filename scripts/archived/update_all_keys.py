#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
更新所有默认密钥脚本

功能：
1. 检查.env文件中的默认密钥
2. 生成新的强随机密钥
3. 更新.env文件
4. 验证密钥强度

使用方法：
    python scripts/update_all_keys.py [--env-file .env]
"""

import os
import sys
import secrets
import base64
import re
from pathlib import Path
from cryptography.fernet import Fernet


def generate_jwt_key():
    """生成JWT密钥（32字节URL安全的base64编码）"""
    return secrets.token_urlsafe(32)


def generate_aes_key():
    """生成AES加密密钥（32字节base64编码）"""
    return base64.b64encode(os.urandom(32)).decode()


def generate_fernet_key():
    """生成Fernet密钥（44字节URL安全的base64编码）"""
    return Fernet.generate_key().decode()


def generate_redis_password(length=24):
    """生成Redis密码（强随机字符串）"""
    chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!@#$%^&*"
    return ''.join(secrets.choice(chars) for _ in range(length))


def generate_database_password(length=16):
    """生成数据库密码（强随机字符串）"""
    chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!@#$%^&*"
    return ''.join(secrets.choice(chars) for _ in range(length))


def validate_key_strength(key: str, min_length: int = 32) -> bool:
    """验证密钥强度"""
    if len(key) < min_length:
        return False
    # 检查是否包含默认值
    if key.startswith("your-") or key.startswith("changeme") or key == "":
        return False
    return True


def update_env_file(env_file: str):
    """
    更新.env文件中的所有默认密钥

    Args:
        env_file: .env文件路径
    """
    if not os.path.exists(env_file):
        print(f"错误：文件 {env_file} 不存在")
        return False

    print(f"正在处理: {env_file}")

    # 读取.env文件
    with open(env_file, 'r', encoding='utf-8') as f:
        content = f.read()

    original_content = content

    # 更新JWT密钥
    if "SECRET_KEY=your-super-secret-key-change-in-production" in content:
        jwt_key = generate_jwt_key()
        content = re.sub(
            r'SECRET_KEY=your-super-secret-key-change-in-production',
            f'SECRET_KEY={jwt_key}',
            content
        )
        print(f"  ✓ JWT密钥已更新")
    elif "SECRET_KEY=" in content and not validate_key_strength(content.split("SECRET_KEY=")[1].split("\n")[0]):
        jwt_key = generate_jwt_key()
        content = re.sub(
            r'SECRET_KEY=.*',
            f'SECRET_KEY={jwt_key}',
            content
        )
        print(f"  ✓ JWT密钥已更新")

    # 更新AES密钥
    if "AES_ENCRYPTION_KEY=" in content:
        current_aes = content.split("AES_ENCRYPTION_KEY=")[1].split("\n")[0]
        if not current_aes or not validate_key_strength(current_aes):
            aes_key = generate_aes_key()
            content = re.sub(
                r'AES_ENCRYPTION_KEY=.*',
                f'AES_ENCRYPTION_KEY={aes_key}',
                content
            )
            print(f"  ✓ AES密钥已更新")

    # 更新Fernet密钥
    if "FERNET_KEY=" in content:
        current_fernet = content.split("FERNET_KEY=")[1].split("\n")[0]
        if not current_fernet or not validate_key_strength(current_fernet):
            fernet_key = generate_fernet_key()
            content = re.sub(
                r'FERNET_KEY=.*',
                f'FERNET_KEY={fernet_key}',
                content
            )
            print(f"  ✓ Fernet密钥已更新")

    # 更新Redis密码
    if "REDIS_PASSWORD=" in content:
        current_redis = content.split("REDIS_PASSWORD=")[1].split("\n")[0]
        if not current_redis:
            redis_password = generate_redis_password()
            content = re.sub(
                r'REDIS_PASSWORD=.*',
                f'REDIS_PASSWORD={redis_password}',
                content
            )
            print(f"  ✓ Redis密码已更新")

    # 更新CORS配置（生产环境）
    if "CORS_ORIGINS=http://localhost:3000,http://localhost:8080" in content and "DEBUG_MODE=false" in content:
        print(f"  ⚠ 警告：生产环境CORS配置仍为localhost，请手动修改为生产域名")

    # 写回文件
    if content != original_content:
        # 备份原文件
        backup_file = env_file + ".backup"
        with open(backup_file, 'w', encoding='utf-8') as f:
            f.write(original_content)
        print(f"  ✓ 已创建备份: {backup_file}")

        # 写入更新后的内容
        with open(env_file, 'w', encoding='utf-8') as f:
            f.write(content)
        print(f"  ✓ {env_file} 已更新")
        return True
    else:
        print(f"  - 文件无需更新")
        return False


def check_key_security():
    """检查密钥安全性"""
    print("\n" + "="*60)
    print("密钥安全性检查")
    print("="*60)

    env_file = ".env"
    if not os.path.exists(env_file):
        env_file = ".env.example"

    if not os.path.exists(env_file):
        print("错误：找不到.env或.env.example文件")
        return

    with open(env_file, 'r', encoding='utf-8') as f:
        content = f.read()

    issues = []

    # 检查JWT密钥
    if "SECRET_KEY=your-super-secret-key-change-in-production" in content:
        issues.append("❌ JWT使用默认密钥（高风险）")
    elif "SECRET_KEY=" not in content:
        issues.append("❌ 缺少JWT密钥配置")

    # 检查AES密钥
    if "AES_ENCRYPTION_KEY=" in content:
        aes_key = content.split("AES_ENCRYPTION_KEY=")[1].split("\n")[0]
        if not aes_key:
            issues.append("❌ AES密钥为空")

    # 检查Fernet密钥
    if "FERNET_KEY=" in content:
        fernet_key = content.split("FERNET_KEY=")[1].split("\n")[0]
        if not fernet_key:
            issues.append("❌ Fernet密钥为空")

    # 检查Redis密码
    if "REDIS_PASSWORD=" in content:
        redis_pwd = content.split("REDIS_PASSWORD=")[1].split("\n")[0]
        if not redis_pwd:
            issues.append("❌ Redis密码为空")

    # 检查CORS配置
    if "CORS_ORIGINS=" in content:
        cors = content.split("CORS_ORIGINS=")[1].split("\n")[0]
        if "*" in cors:
            issues.append("⚠ CORS配置包含通配符（中风险）")

    if not issues:
        print("✓ 所有密钥配置安全")
    else:
        print("\n发现的安全问题：")
        for issue in issues:
            print(f"  {issue}")

    print("="*60 + "\n")


def main():
    """主函数"""
    import argparse

    parser = argparse.ArgumentParser(description="更新所有默认密钥")
    parser.add_argument(
        "--env-file",
        default=".env",
        help=".env文件路径（默认：.env）"
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="仅检查密钥安全性，不更新"
    )

    args = parser.parse_args()

    print("="*60)
    print("审计系统密钥更新工具")
    print("="*60 + "\n")

    if args.check:
        check_key_security()
        return

    # 检查文件是否存在
    if not os.path.exists(args.env_file):
        print(f"错误：文件 {args.env_file} 不存在")
        print("\n提示：")
        print("  1. 如果是开发环境，请确保.env文件存在")
        print("  2. 可以复制.env.example为.env")
        print(f"     cp .env.example {args.env_file}")
        sys.exit(1)

    # 更新密钥
    print("\n正在更新密钥配置...\n")
    updated = update_env_file(args.env_file)

    if updated:
        print("\n" + "="*60)
        print("密钥更新完成！")
        print("="*60)
        print("\n重要提示：")
        print("  1. 已创建.backup备份文件")
        print("  2. 请妥善保管新生成的密钥")
        print("  3. 建议将.env文件添加到.gitignore")
        print("  4. 生产环境请手动检查CORS配置")
        print("  5. 重启服务以使新密钥生效")
        print("="*60)
    else:
        print("\n无需更新")
        print("提示：使用 --check 参数查看密钥安全性")


if __name__ == "__main__":
    main()
