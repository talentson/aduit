"""
数据加密/解密模块
提供敏感数据的加密存储和安全传输
"""

import base64
import hashlib
import os
import secrets
from typing import Any, Dict, Optional, Union, Tuple

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import padding as sym_padding
from cryptography.hazmat.primitives.asymmetric import padding as asym_padding
from cryptography.hazmat.primitives.asymmetric import rsa

from app.core.logger import logger


class CryptoError(Exception):
    """加密相关异常"""
    pass


class AesEncryption:
    """
    AES加密解密类
    使用AES-256-GCM模式进行加密
    """

    def __init__(self, key: Optional[bytes] = None):
        """
        初始化AES加密器
        
        Args:
            key: 加密密钥(32字节),如果为None则生成随机密钥
        """
        self.key = key or secrets.token_bytes(32)
        self.algorithm = algorithms.AES(self.key)

    def encrypt(self, plaintext: Union[str, bytes]) -> Dict[str, str]:
        """
        加密数据
        
        Args:
            plaintext: 明文数据
        
        Returns:
            加密结果字典 {ciphertext: base64密文, nonce: base64随机数, tag: base64认证标签}
        """
        if isinstance(plaintext, str):
            plaintext = plaintext.encode('utf-8')

        # 生成随机nonce
        nonce = secrets.token_bytes(12)

        # 创建加密器
        cipher = Cipher(self.algorithm, modes.GCM(nonce), backend=default_backend())
        encryptor = cipher.encryptor()

        # 加密
        ciphertext = encryptor.update(plaintext) + encryptor.finalize()
        tag = encryptor.tag

        return {
            'ciphertext': base64.b64encode(ciphertext).decode('utf-8'),
            'nonce': base64.b64encode(nonce).decode('utf-8'),
            'tag': base64.b64encode(tag).decode('utf-8')
        }

    def decrypt(self, encrypted_data: Dict[str, str]) -> bytes:
        """
        解密数据
        
        Args:
            encrypted_data: 加密数据字典
        
        Returns:
            解密后的明文字节
        """
        try:
            ciphertext = base64.b64decode(encrypted_data['ciphertext'])
            nonce = base64.b64decode(encrypted_data['nonce'])
            tag = base64.b64decode(encrypted_data['tag'])

            # 创建解密器
            cipher = Cipher(self.algorithm, modes.GCM(nonce, tag), backend=default_backend())
            decryptor = cipher.decryptor()

            # 解密
            plaintext = decryptor.update(ciphertext) + decryptor.finalize()

            return plaintext

        except (KeyError, ValueError, InvalidToken) as e:
            logger.error(f"Decryption failed: {e}")
            raise CryptoError("Failed to decrypt data")


class RsaEncryption:
    """
    RSA非对称加密类
    用于密钥交换和小数据加密
    """

    def __init__(self, private_key: Optional[bytes] = None):
        """
        初始化RSA加密器
        
        Args:
            private_key: PEM格式的私钥,如果为None则生成新密钥对
        """
        if private_key:
            self.private_key = serialization.load_pem_private_key(
                private_key,
                password=None,
                backend=default_backend()
            )
            self.public_key = self.private_key.public_key()
        else:
            # 生成新的密钥对(2048位)
            self.private_key = rsa.generate_private_key(
                public_exponent=65537,
                key_size=2048,
                backend=default_backend()
            )
            self.public_key = self.private_key.public_key()

    def get_private_key_pem(self) -> bytes:
        """获取PEM格式的私钥"""
        return self.private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption()
        )

    def get_public_key_pem(self) -> bytes:
        """获取PEM格式的公钥"""
        return self.public_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo
        )

    def encrypt(self, plaintext: Union[str, bytes]) -> str:
        """
        使用公钥加密
        
        Args:
            plaintext: 明文数据
        
        Returns:
            base64编码的密文
        """
        if isinstance(plaintext, str):
            plaintext = plaintext.encode('utf-8')

        ciphertext = self.public_key.encrypt(
            plaintext,
            asym_padding.OAEP(
                mgf=asym_padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None
            )
        )

        return base64.b64encode(ciphertext).decode('utf-8')

    def decrypt(self, ciphertext: str) -> bytes:
        """
        使用私钥解密
        
        Args:
            ciphertext: base64编码的密文
        
        Returns:
            解密后的明文字节
        """
        try:
            ciphertext_bytes = base64.b64decode(ciphertext)

            plaintext = self.private_key.decrypt(
                ciphertext_bytes,
                asym_padding.OAEP(
                    mgf=asym_padding.MGF1(algorithm=hashes.SHA256()),
                    algorithm=hashes.SHA256(),
                    label=None
                )
            )

            return plaintext

        except (ValueError, InvalidToken) as e:
            logger.error(f"RSA decryption failed: {e}")
            raise CryptoError("Failed to decrypt RSA data")

    def sign(self, data: Union[str, bytes]) -> str:
        """
        使用私钥签名
        
        Args:
            data: 要签名的数据
        
        Returns:
            base64编码的签名
        """
        if isinstance(data, str):
            data = data.encode('utf-8')

        signature = self.private_key.sign(
            data,
            asym_padding.PSS(
                mgf=asym_padding.MGF1(hashes.SHA256()),
                salt_length=asym_padding.PSS.MAX_LENGTH
            ),
            hashes.SHA256()
        )

        return base64.b64encode(signature).decode('utf-8')

    def verify(self, data: Union[str, bytes], signature: str) -> bool:
        """
        使用公钥验证签名
        
        Args:
            data: 原始数据
            signature: base64编码的签名
        
        Returns:
            签名是否有效
        """
        try:
            if isinstance(data, str):
                data = data.encode('utf-8')

            signature_bytes = base64.b64decode(signature)

            self.public_key.verify(
                signature_bytes,
                data,
                asym_padding.PSS(
                    mgf=asym_padding.MGF1(hashes.SHA256()),
                    salt_length=asym_padding.PSS.MAX_LENGTH
                ),
                hashes.SHA256()
            )

            return True

        except Exception as e:
            logger.error(f"Signature verification failed: {e}")
            return False


class FernetEncryption:
    """
    Fernet加密类(基于AES-128-CBC + HMAC)
    适合加密敏感配置和密钥
    """

    def __init__(self, key: Optional[bytes] = None):
        """
        初始化Fernet加密器
        
        Args:
            key: 32字节URL安全的base64编码密钥
        """
        if key:
            self.key = key
        else:
            self.key = Fernet.generate_key()

        self.cipher = Fernet(self.key)

    def encrypt(self, plaintext: Union[str, bytes]) -> str:
        """
        加密数据
        
        Args:
            plaintext: 明文数据
        
        Returns:
            base64编码的密文
        """
        if isinstance(plaintext, str):
            plaintext = plaintext.encode('utf-8')

        ciphertext = self.cipher.encrypt(plaintext)
        return ciphertext.decode('utf-8')

    def decrypt(self, ciphertext: str) -> bytes:
        """
        解密数据
        
        Args:
            ciphertext: base64编码的密文
        
        Returns:
            解密后的明文字节
        """
        try:
            return self.cipher.decrypt(ciphertext.encode('utf-8'))

        except InvalidToken as e:
            logger.error(f"Fernet decryption failed: {e}")
            raise CryptoError("Failed to decrypt Fernet data")


class PasswordHasher:
    """
    密码哈希类
    使用bcrypt进行密码哈希
    """

    def __init__(self, rounds: int = 12):
        """
        初始化密码哈希器
        
        Args:
            rounds: bcrypt工作因子(4-31)
        """
        self.rounds = rounds

    def hash(self, password: str) -> str:
        """
        哈希密码
        
        Args:
            password: 明文密码
        
        Returns:
            bcrypt哈希
        """
        import bcrypt
        salt = bcrypt.gensalt(rounds=self.rounds)
        hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
        return hashed.decode('utf-8')

    def verify(self, password: str, hashed_password: str) -> bool:
        """
        验证密码
        
        Args:
            password: 明文密码
            hashed_password: bcrypt哈希
        
        Returns:
            密码是否匹配
        """
        import bcrypt
        return bcrypt.checkpw(
            password.encode('utf-8'),
            hashed_password.encode('utf-8')
        )


class TokenGenerator:
    """
    安全令牌生成器
    """

    @staticmethod
    def generate_token(length: int = 32) -> str:
        """
        生成随机令牌
        
        Args:
            length: 令牌长度(字节)
        
        Returns:
            URL安全的base64编码令牌
        """
        return secrets.token_urlsafe(length)

    @staticmethod
    def generate_api_key() -> str:
        """生成API密钥"""
        return f"sk-{secrets.token_urlsafe(32)}"

    @staticmethod
    def generate_reset_token() -> str:
        """生成密码重置令牌"""
        return secrets.token_urlsafe(48)


class KeyDerivation:
    """
    密钥派生类
    从密码派生加密密钥
    """

    @staticmethod
    def derive_key(
        password: str,
        salt: Optional[bytes] = None,
        iterations: int = 100000
    ) -> tuple[bytes, bytes]:
        """
        使用PBKDF2从密码派生密钥
        
        Args:
            password: 密码
            salt: 盐值,如果为None则生成随机盐
            iterations: 迭代次数
        
        Returns:
            (派生密钥, 盐值)
        """
        if salt is None:
            salt = secrets.token_bytes(16)

        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=iterations,
            backend=default_backend()
        )

        key = kdf.derive(password.encode('utf-8'))

        return key, salt


class Hasher:
    """
    哈希工具类
    """

    @staticmethod
    def sha256(data: Union[str, bytes]) -> str:
        """
        SHA256哈希
        
        Args:
            data: 要哈希的数据
        
        Returns:
            十六进制哈希值
        """
        if isinstance(data, str):
            data = data.encode('utf-8')

        return hashlib.sha256(data).hexdigest()

    @staticmethod
    def sha512(data: Union[str, bytes]) -> str:
        """
        SHA512哈希
        
        Args:
            data: 要哈希的数据
        
        Returns:
            十六进制哈希值
        """
        if isinstance(data, str):
            data = data.encode('utf-8')

        return hashlib.sha512(data).hexdigest()

    @staticmethod
    def md5(data: Union[str, bytes]) -> str:
        """
        MD5哈希(仅用于非安全场景)
        
        Args:
            data: 要哈希的数据
        
        Returns:
            十六进制哈希值
        """
        if isinstance(data, str):
            data = data.encode('utf-8')

        return hashlib.md5(data).hexdigest()


class CryptoManager:
    """
    加密管理器
    统一管理所有加密功能
    """

    def __init__(self):
        self._aes: Optional[AesEncryption] = None
        self._rsa: Optional[RsaEncryption] = None
        self._fernet: Optional[FernetEncryption] = None
        self._password_hasher = PasswordHasher()

    @property
    def aes(self) -> AesEncryption:
        """获取AES加密器"""
        if self._aes is None:
            key = os.getenv("AES_ENCRYPTION_KEY")
            if key:
                self._aes = AesEncryption(base64.b64decode(key))
            else:
                logger.warning("AES encryption key not set, using random key")
                self._aes = AesEncryption()
        return self._aes

    @property
    def rsa(self) -> RsaEncryption:
        """获取RSA加密器"""
        if self._rsa is None:
            self._rsa = RsaEncryption()
        return self._rsa

    @property
    def fernet(self) -> FernetEncryption:
        """获取Fernet加密器"""
        if self._fernet is None:
            key = os.getenv("FERNET_KEY")
            if key:
                self._fernet = FernetEncryption(key.encode('utf-8'))
            else:
                logger.warning("Fernet key not set, generating new key")
                self._fernet = FernetEncryption()
        return self._fernet

    @property
    def password_hasher(self) -> PasswordHasher:
        """获取密码哈希器"""
        return self._password_hasher

    def encrypt_sensitive_data(self, data: str) -> str:
        """
        加密敏感数据(使用Fernet)
        
        Args:
            data: 敏感数据
        
        Returns:
            加密后的数据
        """
        return self.fernet.encrypt(data)

    def decrypt_sensitive_data(self, encrypted_data: str) -> str:
        """
        解密敏感数据(使用Fernet)
        
        Args:
            encrypted_data: 加密的数据
        
        Returns:
            解密后的数据
        """
        decrypted = self.fernet.decrypt(encrypted_data)
        return decrypted.decode('utf-8')

    def encrypt_field(self, value: Any, field_type: str = "text") -> str:
        """
        加密数据库字段
        
        Args:
            value: 字段值
            field_type: 字段类型(text, api_key, password等)
        
        Returns:
            加密后的值
        """
        if value is None:
            return None

        value_str = str(value)

        if field_type == "api_key":
            return self.fernet.encrypt(value_str)
        elif field_type == "password":
            return self.password_hasher.hash(value_str)
        else:
            return self.fernet.encrypt(value_str)

    def decrypt_field(self, encrypted_value: str, field_type: str = "text") -> Any:
        """
        解密数据库字段
        
        Args:
            encrypted_value: 加密的字段值
            field_type: 字段类型
        
        Returns:
            解密后的值
        """
        if encrypted_value is None:
            return None

        if field_type == "password":
            # 密码不能解密,只能验证
            return None

        decrypted = self.fernet.decrypt(encrypted_value)
        return decrypted.decode('utf-8')

    def generate_secure_token(self, length: int = 32) -> str:
        """生成安全令牌"""
        return TokenGenerator.generate_token(length)

    def hash_password(self, password: str) -> str:
        """哈希密码"""
        return self.password_hasher.hash(password)

    def verify_password(self, password: str, hashed_password: str) -> bool:
        """验证密码"""
        return self.password_hasher.verify(password, hashed_password)


# 全局加密管理器
crypto_manager = CryptoManager()


def encrypt_decorator(field_name: str, field_type: str = "text"):
    """
    字段加密装饰器
    
    Args:
        field_name: 要加密的字段名
        field_type: 字段类型
    
    Usage:
        @encrypt_decorator("api_key", "api_key")
        class User(Base):
            api_key = Column(String)
    """
    def decorator(cls):
        original_init = cls.__init__

        def new_init(self, *args, **kwargs):
            original_init(self, *args, **kwargs)

            # 加密指定字段
            if field_name in kwargs:
                encrypted_value = crypto_manager.encrypt_field(
                    kwargs[field_name],
                    field_type
                )
                setattr(self, f"_{field_name}", encrypted_value)

        cls.__init__ = new_init
        return cls

    return decorator
