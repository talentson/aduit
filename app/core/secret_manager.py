"""
安全密钥管理模块
自动生成和管理安全密钥,移除占位符配置
"""

import os
import secrets
import base64
from pathlib import Path
from typing import List, Optional
from app.core.logger import logger
from cryptography.fernet import Fernet


class SecretManager:
    """安全密钥管理器"""
    
    # 危险的占位符值列表
    DANGEROUS_VALUES = [
        'your-super-secret-key-change-in-production',
        'GENERATED_SECURE',
        'WILL_BE_HERE',
        'your-secret-key',
        'change-me',
        'placeholder',
        'example',
    ]
    
    def __init__(self, env_file: str = ".env"):
        self.env_file = Path(env_file)
        self.env_file_path = self.env_file
        self._warnings: List[str] = []
    
    def validate_and_fix(self) -> List[str]:
        """
        验证并修复不安全的密钥配置
        
        Returns:
            警告消息列表
        """
        logger.info("开始验证安全密钥配置...")
        self._warnings = []
        
        # 检查并修复SECRET_KEY
        self._check_and_fix_secret_key()
        
        # 检查并修复FERNET_KEY
        self._check_and_fix_fernet_key()
        
        # 检查并修复AES_ENCRYPTION_KEY
        self._check_and_fix_aes_key()
        
        # 检查硬编码的API密钥
        self._check_hardcoded_api_keys()
        
        if self._warnings:
            logger.warning(f"发现{len(self._warnings)}个安全问题:")
            for warning in self._warnings:
                logger.warning(f"  - {warning}")
        else:
            logger.info("所有安全密钥配置正常")
        
        return self._warnings
    
    def _check_and_fix_secret_key(self):
        """检查并修复JWT密钥"""
        secret_key = os.getenv("SECRET_KEY", "")
        
        if not secret_key or secret_key in self.DANGEROUS_VALUES:
            logger.warning("检测到不安全的JWT密钥,正在生成新密钥...")
            new_key = secrets.token_urlsafe(64)  # 生成512位随机密钥
            self._update_env_file("SECRET_KEY", new_key)
            self._warnings.append("JWT密钥已自动生成并保存到.env文件")
            os.environ["SECRET_KEY"] = new_key
        else:
            # 验证密钥强度
            if len(secret_key) < 32:
                logger.warning(f"JWT密钥长度不足({len(secret_key)}字符),建议至少32字符")
                self._warnings.append("JWT密钥长度不足,建议更换更强的密钥")
    
    def _check_and_fix_fernet_key(self):
        """检查并修复Fernet密钥"""
        fernet_key = os.getenv("FERNET_KEY", "")
        
        if not fernet_key or fernet_key in self.DANGEROUS_VALUES:
            logger.warning("检测到不安全的Fernet密钥,正在生成新密钥...")
            new_key = Fernet.generate_key().decode()
            self._update_env_file("FERNET_KEY", new_key)
            self._warnings.append("Fernet密钥已自动生成并保存到.env文件")
            os.environ["FERNET_KEY"] = new_key
        else:
            # 验证Fernet密钥格式
            try:
                Fernet(fernet_key.encode())
            except Exception as e:
                logger.error(f"Fernet密钥格式无效: {e}")
                new_key = Fernet.generate_key().decode()
                self._update_env_file("FERNET_KEY", new_key)
                self._warnings.append("Fernet密钥格式无效,已重新生成")
                os.environ["FERNET_KEY"] = new_key
    
    def _check_and_fix_aes_key(self):
        """检查并修复AES加密密钥"""
        aes_key = os.getenv("AES_ENCRYPTION_KEY", "")
        
        if not aes_key or aes_key in self.DANGEROUS_VALUES:
            logger.warning("检测到不安全的AES密钥,正在生成新密钥...")
            # 生成32字节(256位)的密钥
            new_key = base64.b64encode(os.urandom(32)).decode()
            self._update_env_file("AES_ENCRYPTION_KEY", new_key)
            self._warnings.append("AES加密密钥已自动生成并保存到.env文件")
            os.environ["AES_ENCRYPTION_KEY"] = new_key
    
    def _check_hardcoded_api_keys(self):
        """检查代码中硬编码的API密钥"""
        # 这里可以添加代码扫描逻辑
        # 目前只记录警告
        logger.info("建议检查以下文件中的硬编码密钥:")
        logger.info("  - app/services/llm_service.py (DeepSeek API Key)")
        logger.info("  - app/utils/security.py (硬编码Salt)")
    
    def _update_env_file(self, key: str, value: str):
        """更新.env文件中的配置"""
        if not self.env_file.exists():
            logger.warning(f".env文件不存在,跳过更新")
            return
        
        # 读取现有内容
        lines = []
        with open(self.env_file, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        
        # 查找并更新配置项
        updated = False
        for i, line in enumerate(lines):
            if line.strip().startswith(f"{key}="):
                lines[i] = f"{key}={value}\n"
                updated = True
                break
        
        # 如果配置项不存在,添加到文件末尾
        if not updated:
            lines.append(f"{key}={value}\n")
        
        # 写回文件
        with open(self.env_file, 'w', encoding='utf-8') as f:
            f.writelines(lines)
        
        logger.info(f"已更新.env文件: {key}")
    
    def generate_secure_password(self, length: int = 16) -> str:
        """生成安全的随机密码"""
        alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!@#$%^&*"
        password = ''.join(secrets.choice(alphabet) for _ in range(length))
        return password
    
    def get_or_create_jwt_secret(self) -> str:
        """获取或创建JWT密钥"""
        secret_key = os.getenv("SECRET_KEY", "")
        if not secret_key or secret_key in self.DANGEROUS_VALUES:
            secret_key = secrets.token_urlsafe(64)
            os.environ["SECRET_KEY"] = secret_key
        return secret_key
    
    def get_or_create_encryption_key(self) -> str:
        """获取或创建加密密钥"""
        aes_key = os.getenv("AES_ENCRYPTION_KEY", "")
        if not aes_key or aes_key in self.DANGEROUS_VALUES:
            aes_key = base64.b64encode(os.urandom(32)).decode()
            os.environ["AES_ENCRYPTION_KEY"] = aes_key
        return aes_key
    
    def get_api_key(self, key_name: str) -> Optional[str]:
        """从环境变量获取API密钥"""
        api_key = os.getenv(key_name, "")
        if not api_key or api_key in self.DANGEROUS_VALUES:
            logger.warning(f"API密钥{key_name}未配置或不安全")
            return None
        return api_key


# 全局密钥管理器实例
secret_manager = SecretManager()


def get_secret_manager() -> SecretManager:
    """获取密钥管理器实例"""
    return secret_manager


def initialize_secrets() -> List[str]:
    """
    初始化安全密钥
    
    Returns:
        警告消息列表
    """
    return secret_manager.validate_and_fix()
