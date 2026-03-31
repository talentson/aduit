from datetime import datetime, timedelta
import time

def format_datetime(dt: datetime = None, format_str: str = "%Y-%m-%d %H:%M:%S") -> str:
    """格式化日期时间"""
    if dt is None:
        dt = datetime.now()
    return dt.strftime(format_str)

def parse_datetime(date_str: str, format_str: str = "%Y-%m-%d") -> datetime:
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