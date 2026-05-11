#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
安全配置验证器

功能：
- 验证系统安全配置
- 自动生成安全密钥
- 检测安全隐患
- 生成安全报告

使用方法：
    python app/core/security_validator.py
"""

import os
import sys
import secrets
import re
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Tuple
from dataclasses import dataclass
from enum import Enum

# 加载环境变量
from dotenv import load_dotenv
load_dotenv()

# 项目根目录
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
os.chdir(PROJECT_ROOT)


class SecurityLevel(Enum):
    """安全等级"""
    CRITICAL = "CRITICAL"  # 严重
    HIGH = "HIGH"  # 高危
    MEDIUM = "MEDIUM"  # 中危
    LOW = "LOW"  # 低危
    INFO = "INFO"  # 信息


@dataclass
class SecurityIssue:
    """安全问题"""
    level: SecurityLevel
    category: str
    message: str
    suggestion: str
    auto_fixable: bool = False


class SecurityValidator:
    """安全配置验证器"""

    def __init__(self):
        self.issues: List[SecurityIssue] = []
        self.warnings: List[str] = []

    def validate(self) -> bool:
        """执行验证"""
        logger.info("=" * 70)
        logger.info("安全配置验证器")
        logger.info("=" * 70)
        logger.info(f"验证时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

        # 执行所有检查
        self._check_default_keys()
        self._check_debug_mode()
        self._check_cors_config()
        self._check_password_policy()
        self._check_token_settings()
        self._check_file_upload()
        self._check_database_config()
        self._check_ssl_config()

        # 显示结果
        self._show_results()

        # 提供修复建议
        if self.issues:
            self._provide_fix_suggestions()

        return len([i for i in self.issues if i.level in [SecurityLevel.CRITICAL, SecurityLevel.HIGH]]) == 0

    def _check_default_keys(self):
        """检查默认密钥"""
        logger.info("[1/8] 检查默认密钥...")

        default_keys = [
            ("SECRET_KEY", "your-super-secret-key-change-in-production"),
            ("FERNET_KEY", ""),
            ("AES_ENCRYPTION_KEY", ""),
        ]

        for key_name, default_value in default_keys:
            value = os.getenv(key_name, "")

            if default_value and value == default_value:
                self.issues.append(SecurityIssue(
                    level=SecurityLevel.CRITICAL,
                    category="密钥安全",
                    message=f"使用了默认的{key_name}",
                    suggestion=f"请修改{key_name}为强随机值",
                    auto_fixable=True
                ))
            elif not value and key_name != "FERNET_KEY":  # FERNET_KEY可为空
                self.issues.append(SecurityIssue(
                    level=SecurityLevel.HIGH,
                    category="密钥安全",
                    message=f"{key_name}未设置",
                    suggestion=f"请设置{key_name}环境变量",
                    auto_fixable=True
                ))

        logger.info("  OK 检查完成")

    def _check_debug_mode(self):
        """检查DEBUG模式"""
        logger.info("[2/8] 检查DEBUG模式...")

        debug_mode = os.getenv("DEBUG_MODE", "false").lower() == "true"
        environment = os.getenv("ENVIRONMENT", "development")

        if debug_mode and environment == "production":
            self.issues.append(SecurityIssue(
                level=SecurityLevel.CRITICAL,
                category="运行环境",
                message="生产环境开启了DEBUG模式",
                suggestion="请设置DEBUG_MODE=false",
                auto_fixable=True
            ))

        logger.info("  OK 检查完成")

    def _check_cors_config(self):
        """检查CORS配置"""
        logger.info("[3/8] 检查CORS配置...")

        cors_origins = os.getenv("CORS_ORIGINS", "")

        if "*" in cors_origins and not os.getenv("DEBUG_MODE", "false").lower() == "true":
            self.issues.append(SecurityIssue(
                level=SecurityLevel.HIGH,
                category="CORS安全",
                message="CORS配置了通配符(*)",
                suggestion="请明确配置允许的域名",
                auto_fixable=False
            ))

        logger.info("  OK 检查完成")

    def _check_password_policy(self):
        """检查密码策略"""
        logger.info("[4/8] 检查密码策略...")

        password_rounds = int(os.getenv("PASSWORD_HASH_ROUNDS", "12"))

        if password_rounds < 10:
            self.issues.append(SecurityIssue(
                level=SecurityLevel.MEDIUM,
                category="密码安全",
                message=f"密码哈希轮次过低 ({password_rounds})",
                suggestion="建议设置PASSWORD_HASH_ROUNDS≥12",
                auto_fixable=True
            ))

        logger.info("  OK 检查完成")

    def _check_token_settings(self):
        """检查Token设置"""
        logger.info("[5/8] 检查Token设置...")

        token_expire = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))

        if token_expire > 120:  # 2小时
            self.issues.append(SecurityIssue(
                level=SecurityLevel.MEDIUM,
                category="Token安全",
                message=f"Token过期时间过长 ({token_expire}分钟)",
                suggestion="建议设置ACCESS_TOKEN_EXPIRE_MINUTES≤60",
                auto_fixable=False
            ))

        logger.info("  OK 检查完成")

    def _check_file_upload(self):
        """检查文件上传配置"""
        logger.info("[6/8] 检查文件上传配置...")

        max_file_size = int(os.getenv("MAX_FILE_SIZE", "10485760"))  # 10MB

        if max_file_size > 52428800:  # 50MB
            self.issues.append(SecurityIssue(
                level=SecurityLevel.MEDIUM,
                category="文件安全",
                message=f"文件大小限制过大 ({max_file_size / 1024 / 1024:.0f}MB)",
                suggestion="建议设置MAX_FILE_SIZE≤10MB",
                auto_fixable=False
            ))

        upload_dir = os.getenv("UPLOAD_DIR", "./app/uploads")
        if not os.path.isabs(upload_dir):
            self.warnings.append(f"UPLOAD_DIR使用了相对路径: {upload_dir}")

        logger.info("  OK 检查完成")

    def _check_database_config(self):
        """检查数据库配置"""
        logger.info("[7/8] 检查数据库配置...")

        db_url = os.getenv("DATABASE_URL", "")

        if db_url:
            # 检查是否在URL中包含密码
            if ":" in db_url and "@" in db_url:
                self.warnings.append("数据库密码在连接字符串中明文显示")

            # 检查是否使用SQLite
            if db_url.startswith("sqlite:///"):
                if os.getenv("ENVIRONMENT") == "production":
                    self.issues.append(SecurityIssue(
                        level=SecurityLevel.MEDIUM,
                        category="数据库安全",
                        message="生产环境建议使用PostgreSQL",
                        suggestion="生产环境建议使用PostgreSQL替代SQLite",
                        auto_fixable=False
                    ))

        logger.info("  OK 检查完成")

    def _check_ssl_config(self):
        """检查SSL配置"""
        logger.info("[8/8] 检查SSL配置...")

        enable_https = os.getenv("ENABLE_HTTPS", "false").lower() == "true"
        environment = os.getenv("ENVIRONMENT", "development")

        if environment == "production" and not enable_https:
            self.issues.append(SecurityIssue(
                level=SecurityLevel.HIGH,
                category="传输安全",
                message="生产环境未启用HTTPS",
                suggestion="请配置SSL证书并设置ENABLE_HTTPS=true",
                auto_fixable=False
            ))

        logger.info("  OK 检查完成")

    def _show_results(self):
        """显示检查结果"""
        logger.info("\n" + "=" * 70)
        logger.info("验证结果")
        logger.info("=" * 70)

        # 按严重程度统计
        critical = [i for i in self.issues if i.level == SecurityLevel.CRITICAL]
        high = [i for i in self.issues if i.level == SecurityLevel.HIGH]
        medium = [i for i in self.issues if i.level == SecurityLevel.MEDIUM]
        low = [i for i in self.issues if i.level == SecurityLevel.LOW]

        if not self.issues and not self.warnings:
            logger.info("\nOK 未发现安全问题，配置安全合规\n")
            return

        logger.info(f"\n发现 {len(self.issues)} 个安全问题, {len(self.warnings)} 个警告\n")

        if critical:
            logger.info(f"CRITICAL 严重问题 ({len(critical)}):")
            for i, issue in enumerate(critical, 1):
                logger.info(f"  {i}. [{issue.category}] {issue.message}")
                logger.info(f"     -> {issue.suggestion}")
                if issue.auto_fixable:
                    logger.info(f"     OK 可自动修复")

        if high:
            logger.info(f"\nHIGH 高危问题 ({len(high)}):")
            for i, issue in enumerate(high, 1):
                logger.info(f"  {i}. [{issue.category}] {issue.message}")
                logger.info(f"     -> {issue.suggestion}")

        if medium:
            logger.info(f"\nMEDIUM 中危问题 ({len(medium)}):")
            for i, issue in enumerate(medium, 1):
                logger.info(f"  {i}. [{issue.category}] {issue.message}")
                logger.info(f"     -> {issue.suggestion}")

        if low:
            logger.info(f"\nLOW 低危问题 ({len(low)}):")
            for i, issue in enumerate(low, 1):
                logger.info(f"  {i}. [{issue.category}] {issue.message}")
                logger.info(f"     -> {issue.suggestion}")

        if self.warnings:
            logger.info(f"\nWARNING 警告 ({len(self.warnings)}):")
            for i, warning in enumerate(self.warnings, 1):
                logger.info(f"  {i}. {warning}")

        print()

    def _provide_fix_suggestions(self):
        """提供修复建议"""
        auto_fixable = [i for i in self.issues if i.auto_fixable]

        if auto_fixable:
            logger.info("=" * 70)
            logger.info("自动修复")
            logger.info("=" * 70)
            logger.info(f"\n发现 {len(auto_fixable)} 个可自动修复的问题\n")

            response = input("是否执行自动修复? (y/n): ").strip().lower()

            if response == 'y':
                self._auto_fix(auto_fixable)
            else:
                logger.info("\n已跳过自动修复。您可以手动修复或稍后重新运行。")

    def _auto_fix(self, issues: List[SecurityIssue]):
        """自动修复问题"""
        logger.info("\n开始自动修复...\n")

        env_file = PROJECT_ROOT / ".env"
        env_content = env_file.read_text() if env_file.exists() else ""

        fixed_count = 0

        for issue in issues:
            if issue.category == "密钥安全":
                if "SECRET_KEY" in issue.message:
                    secret_key = secrets.token_urlsafe(32)
                    env_content = re.sub(
                        r"SECRET_KEY=.*",
                        f"SECRET_KEY={secret_key}",
                        env_content
                    )
                    logger.info(f"OK 已生成新的SECRET_KEY: {secret_key[:20]}...")
                    fixed_count += 1

                if "FERNET_KEY" in issue.message:
                    try:
                        from cryptography.fernet import Fernet
                        fernet_key = Fernet.generate_key().decode()
                        if "FERNET_KEY=" in env_content:
                            env_content = re.sub(
                                r"FERNET_KEY=.*",
                                f"FERNET_KEY={fernet_key}",
                                env_content
                            )
                        else:
                            env_content += f"\nFERNET_KEY={fernet_key}"
                        logger.info(f"OK 已生成新的FERNET_KEY: {fernet_key[:20]}...")
                        fixed_count += 1
                    except ImportError:
                        fernet_key = secrets.token_urlsafe(44)
                        if "FERNET_KEY=" in env_content:
                            env_content = re.sub(
                                r"FERNET_KEY=.*",
                                f"FERNET_KEY={fernet_key}",
                                env_content
                            )
                        else:
                            env_content += f"\nFERNET_KEY={fernet_key}"
                        logger.info(f"OK 已生成新的FERNET_KEY: {fernet_key[:20]}...")
                        fixed_count += 1

                if "AES_ENCRYPTION_KEY" in issue.message:
                    import base64
                    aes_key = base64.b64encode(os.urandom(32)).decode()
                    if "AES_ENCRYPTION_KEY=" in env_content:
                        env_content = re.sub(
                            r"AES_ENCRYPTION_KEY=.*",
                            f"AES_ENCRYPTION_KEY={aes_key}",
                            env_content
                        )
                    else:
                        env_content += f"\nAES_ENCRYPTION_KEY={aes_key}"
                    logger.info(f"OK 已生成新的AES_ENCRYPTION_KEY: {aes_key[:20]}...")
                    fixed_count += 1

            elif issue.category == "运行环境":
                if "DEBUG_MODE" in issue.message:
                    env_content = re.sub(
                        r"DEBUG_MODE=.*",
                        "DEBUG_MODE=false",
                        env_content
                    )
                    logger.info("OK 已关闭DEBUG模式")
                    fixed_count += 1

            elif issue.category == "密码安全":
                if "PASSWORD_HASH_ROUNDS" in issue.message:
                    env_content = re.sub(
                        r"PASSWORD_HASH_ROUNDS=.*",
                        "PASSWORD_HASH_ROUNDS=12",
                        env_content
                    )
                    logger.info("OK 已设置密码哈希轮次为12")
                    fixed_count += 1

        # 保存修改
        env_file.write_text(env_content)

        logger.info(f"\nOK 自动修复完成，共修复 {fixed_count} 个问题")
        logger.info("\n请重新加载环境变量或重启服务以使更改生效")


def generate_secure_keys():
    """生成安全密钥"""
    logger.info("=" * 70)
    logger.info("生成安全密钥")
    logger.info("=" * 70)

    logger.info("\n1. SECRET_KEY (JWT签名密钥)")
    secret_key = secrets.token_urlsafe(32)
    logger.info(f"   {secret_key}")

    logger.info("\n2. FERNET_KEY (Fernet加密密钥)")
    try:
        from cryptography.fernet import Fernet
        fernet_key = Fernet.generate_key().decode()
        logger.info(f"   {fernet_key}")
    except ImportError:
        logger.info("   (需要安装 cryptography 库)")
        fernet_key = secrets.token_urlsafe(44)
        logger.info(f"   {fernet_key} (备选)")

    logger.info("\n3. AES_ENCRYPTION_KEY (AES加密密钥)")
    import base64
    aes_key = base64.b64encode(os.urandom(32)).decode()
    logger.info(f"   {aes_key}")

    logger.info("\n" + "=" * 70)
    logger.info("请将以上密钥添加到 .env 文件中")
    logger.info("=" * 70)


def main():
    """主函数"""
    import argparse

    parser = argparse.ArgumentParser(description="安全配置验证器")
    parser.add_argument("--generate-keys", action="store_true", help="仅生成安全密钥")
    parser.add_argument("--fix", action="store_true", help="自动修复所有可修复的问题")

    args = parser.parse_args()

    if args.generate_keys:
        generate_secure_keys()
        return

    validator = SecurityValidator()

    if args.fix:
        auto_fixable = [i for i in validator.issues if i.auto_fixable]
        if auto_fixable:
            validator._auto_fix(auto_fixable)
        else:
            logger.info("没有可自动修复的问题")

    validator.validate()


if __name__ == "__main__":
    main()
