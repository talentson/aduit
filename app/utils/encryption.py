"""
数据加密工具
提供敏感数据的加密和解密功能
"""

import base64
import hashlib
import os
from typing import Union

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2


class DataEncryption:
    """数据加密工具类"""

    def __init__(self, key: Union[str, bytes, None] = None):
        if key is None:
            key = os.getenv("ENCRYPTION_KEY")
        if key is None:
            key = self._generate_key()
        if isinstance(key, str):
            key = key.encode()
        self.fernet = Fernet(key)

    def _generate_key(self) -> bytes:
        """从环境变量生成密钥"""
        password = os.getenv("ENCRYPTION_PASSWORD", "audit_system_default").encode()
        salt = b"audit_system_salt_v1"
        kdf = PBKDF2(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
        )
        key = base64.urlsafe_b64encode(kdf.derive(password))
        return key

    def encrypt(self, data: Union[str, bytes]) -> str:
        """加密数据"""
        if isinstance(data, str):
            data = data.encode()
        encrypted = self.fernet.encrypt(data)
        return base64.urlsafe_b64encode(encrypted).decode()

    def decrypt(self, encrypted_data: str) -> str:
        """解密数据"""
        try:
            decoded = base64.urlsafe_b64decode(encrypted_data.encode())
            decrypted = self.fernet.decrypt(decoded)
            return decrypted.decode()
        except Exception:
            return ""

    @staticmethod
    def hash_password(password: str, salt: bytes = None) -> tuple[str, bytes]:
        """哈希密码"""
        if salt is None:
            salt = os.urandom(32)
        pwd_hash = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 100000)
        return base64.b64encode(pwd_hash).decode(), salt

    @staticmethod
    def verify_password(password: str, pwd_hash: str, salt: bytes) -> bool:
        """验证密码"""
        computed_hash, _ = DataEncryption.hash_password(password, salt)
        return computed_hash == pwd_hash


encryption = DataEncryption()
