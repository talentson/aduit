import hashlib
import json
import os
import re
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Union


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
    # 移除非法字符
    sanitized = re.sub(r'[<>:"/\\|?*]', "_", filename)
    # 移除首尾空白
    return sanitized.strip()


def format_datetime(dt: datetime = None, format_str: str = "%Y-%m-%d %H:%M:%S") -> str:
    """格式化日期时间"""
    if dt is None:
        dt = datetime.now()
    return dt.strftime(format_str)


def parse_datetime(date_str: str, format_str: str = "%Y-%m-%d") -> Optional[datetime]:
    """解析日期时间字符串"""
    try:
        return datetime.strptime(date_str, format_str)
    except Exception:
        return None


def calculate_elapsed_time(start_time: float) -> str:
    """计算经过的时间"""
    elapsed = time.time() - start_time
    if elapsed < 60:
        return f"{elapsed:.2f}秒"
    elif elapsed < 3600:
        minutes = elapsed / 60
        return f"{minutes:.2f}分钟"
    else:
        hours = elapsed / 3600
        return f"{hours:.2f}小时"


def truncate_text(text: str, max_length: int = 100, suffix: str = "...") -> str:
    """截断文本"""
    if len(text) <= max_length:
        return text
    return text[: max_length - len(suffix)] + suffix


def extract_amounts(text: str) -> List[Dict[str, Any]]:
    """提取文本中的金额"""
    patterns = [
        r"(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*(万元|元|亿)",
        r"(¥|￥)\s*(\d+(?:,\d{3})*(?:\.\d{1,2}))",
        r"人民币\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*(万元|元|亿)?",
    ]

    amounts = []
    for pattern in patterns:
        for match in re.finditer(pattern, text):
            amount_str = match.group(1).replace(",", "")
            try:
                amount = float(amount_str)
                unit = match.group(2) if len(match.groups()) > 1 else "元"
                if "万" in unit:
                    amount *= 10000
                elif "亿" in unit:
                    amount *= 100000000

                amounts.append(
                    {
                        "original": match.group(0),
                        "amount": amount,
                        "unit": unit,
                        "position": match.start(),
                        "context": text[max(0, match.start() - 50) : match.end() + 50],
                    }
                )
            except ValueError:
                continue

    return amounts


def extract_dates(text: str) -> List[Dict[str, Any]]:
    """提取文本中的日期"""
    patterns = [
        r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?",
        r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})",
        r"(\d{1,2})\s*月\s*(\d{1,2})\s*日",
    ]

    dates = []
    for pattern in patterns:
        for match in re.finditer(pattern, text):
            dates.append(
                {
                    "original": match.group(0),
                    "position": match.start(),
                    "context": text[max(0, match.start() - 30) : match.end() + 30],
                }
            )

    return dates


def load_json(file_path: str) -> Optional[Any]:
    """加载JSON文件"""
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def save_json(data: Any, file_path: str) -> bool:
    """保存JSON文件"""
    try:
        ensure_directory(os.path.dirname(file_path))
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def deep_merge(dict1: Dict, dict2: Dict) -> Dict:
    """深度合并字典"""
    result = dict1.copy()
    for key, value in dict2.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def remove_empty_values(data: Union[Dict, List]) -> Union[Dict, List]:
    """移除字典或列表中的空值"""
    if isinstance(data, dict):
        return {
            k: remove_empty_values(v)
            for k, v in data.items()
            if v is not None and v != "" and v != [] and v != {}
        }
    elif isinstance(data, list):
        return [
            remove_empty_values(item)
            for item in data
            if item is not None and item != "" and item != [] and item != {}
        ]
    else:
        return data


def generate_id(prefix: str = "") -> str:
    """生成唯一ID"""
    timestamp = int(time.time() * 1000)
    random_part = hashlib.md5(str(timestamp).encode()).hexdigest()[:8]
    if prefix:
        return f"{prefix}-{timestamp}-{random_part}"
    return f"{timestamp}-{random_part}"


def validate_email(email: str) -> bool:
    """验证邮箱格式"""
    pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
    return re.match(pattern, email) is not None


def validate_phone(phone: str) -> bool:
    """验证手机号格式"""
    pattern = r"^1[3-9]\d{9}$"
    return re.match(pattern, phone) is not None


def calculate_percentage(part: float, total: float) -> float:
    """计算百分比"""
    if total == 0:
        return 0.0
    return round((part / total) * 100, 2)


def format_number(number: Union[int, float], decimals: int = 2) -> str:
    """格式化数字"""
    return f"{number:.{decimals}f}"


def split_text_into_chunks(text: str, chunk_size: int = 1000, overlap: int = 100) -> List[str]:
    """将文本分割成块"""
    chunks = []
    start = 0
    text_length = len(text)

    while start < text_length:
        end = start + chunk_size
        if end >= text_length:
            chunks.append(text[start:])
            break
        # 找到最近的句子结束符
        end = text.rfind(".", start, end)
        if end == -1:
            end = start + chunk_size
        chunks.append(text[start : end + 1])
        start = end + 1 - overlap

    return chunks


def safe_get(data: Dict, keys: List[str], default: Any = None) -> Any:
    """安全获取嵌套字典的值"""
    current = data
    for key in keys:
        if isinstance(current, dict) and key in current:
            current = current[key]
        else:
            return default
    return current


def flatten_dict(data: Dict, parent_key: str = "", sep: str = ".") -> Dict:
    """扁平化字典"""
    items = []
    for k, v in data.items():
        new_key = f"{parent_key}{sep}{k}" if parent_key else k
        if isinstance(v, dict):
            items.extend(flatten_dict(v, new_key, sep=sep).items())
        else:
            items.append((new_key, v))
    return dict(items)


def unflatten_dict(data: Dict, sep: str = ".") -> Dict:
    """将扁平化的字典恢复为嵌套结构"""
    result = {}
    for key, value in data.items():
        parts = key.split(sep)
        current = result
        for part in parts[:-1]:
            if part not in current:
                current[part] = {}
            current = current[part]
        current[parts[-1]] = value
    return result
