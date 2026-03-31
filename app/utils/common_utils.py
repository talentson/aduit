import time
import hashlib
from typing import Any

def generate_id(prefix: str = "") -> str:
    """生成唯一ID"""
    timestamp = int(time.time() * 1000)
    random_part = hashlib.md5(str(timestamp).encode()).hexdigest()[:8]
    if prefix:
        return f"{prefix}-{timestamp}-{random_part}"
    return f"{timestamp}-{random_part}"

def calculate_percentage(part: float, total: float) -> float:
    """计算百分比"""
    if total == 0:
        return 0.0
    return round((part / total) * 100, 2)

def format_number(number: Any, decimals: int = 2) -> str:
    """格式化数字"""
    return f"{number:.{decimals}f}"