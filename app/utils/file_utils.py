import os
import hashlib
from typing import Optional

def get_file_hash(file_path: str) -> str:
    """计算文件哈希值"""
    hasher = hashlib.md5()
    try:
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                hasher.update(chunk)
        return hasher.hexdigest()
    except Exception:
        return ""

def ensure_directory(directory: str):
    """确保目录存在"""
    os.makedirs(directory, exist_ok=True)

def get_file_extension(file_path: str) -> str:
    """获取文件扩展名"""
    return os.path.splitext(file_path)[1].lower()

def get_file_name(file_path: str) -> str:
    """获取文件名（不含扩展名）"""
    return os.path.splitext(os.path.basename(file_path))[0]

def sanitize_filename(filename: str) -> str:
    """清理文件名，移除非法字符"""
    import re
    # 移除非法字符
    sanitized = re.sub(r'[<>:"/\\|?*]', "_", filename)
    # 移除首尾空白
    return sanitized.strip()