import hashlib
import json
from app.core.logger import logger
import os
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

# logger migrated to app.core.logger
def generate_task_id() -> str:
    """生成任务ID"""
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    random_str = hashlib.md5(str(time.time()).encode()).hexdigest()[:8]
    return f"TASK_{timestamp}_{random_str}"


def validate_config(config: Dict[str, Any], required_fields: List[str]) -> Dict[str, Any]:
    """验证配置参数"""
    missing_fields = [field for field in required_fields if field not in config]
    if missing_fields:
        return {"valid": False, "missing_fields": missing_fields}
    return {"valid": True}


def safe_json_load(file_path: str) -> Optional[Dict[str, Any]]:
    """安全加载JSON文件"""
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        logger.error(f"加载JSON文件失败: {str(e)}")
        return None


def safe_json_dump(data: Any, file_path: str) -> bool:
    """安全保存JSON文件"""
    try:
        # 确保目录存在
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        logger.error(f"保存JSON文件失败: {str(e)}")
        return False


def get_file_info(file_path: str) -> Dict[str, Any]:
    """获取文件信息"""
    if not os.path.exists(file_path):
        return {"exists": False, "error": "文件不存在"}

    try:
        stat = os.stat(file_path)
        return {
            "exists": True,
            "path": file_path,
            "size": stat.st_size,
            "mode": stat.st_mode,
            "uid": stat.st_uid,
            "gid": stat.st_gid,
            "atime": stat.st_atime,
            "mtime": stat.st_mtime,
            "ctime": stat.st_ctime,
            "is_file": os.path.isfile(file_path),
            "is_dir": os.path.isdir(file_path),
        }
    except Exception as e:
        return {"exists": False, "error": str(e)}


def list_files(directory: str, extensions: Optional[List[str]] = None) -> List[str]:
    """列出目录中的文件"""
    files = []
    try:
        for root, _, filenames in os.walk(directory):
            for filename in filenames:
                if extensions:
                    if any(filename.lower().endswith(ext) for ext in extensions):
                        files.append(os.path.join(root, filename))
                else:
                    files.append(os.path.join(root, filename))
    except Exception as e:
        logger.error(f"列出文件失败: {str(e)}")
    return files


def calculate_file_hash(file_path: str) -> Optional[str]:
    """计算文件哈希值"""
    try:
        hasher = hashlib.md5()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                hasher.update(chunk)
        return hasher.hexdigest()
    except Exception as e:
        logger.error(f"计算文件哈希失败: {str(e)}")
        return None


def format_size(size_bytes: int) -> str:
    """格式化文件大小"""
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if size_bytes < 1024.0:
            return f"{size_bytes:.2f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.2f} PB"


def format_duration(seconds: float) -> str:
    """格式化时间 duration"""
    if seconds < 60:
        return f"{seconds:.2f}秒"
    elif seconds < 3600:
        minutes = seconds / 60
        return f"{minutes:.2f}分钟"
    else:
        hours = seconds / 3600
        return f"{hours:.2f}小时"


def retry_on_exception(max_retries: int = 3, delay: float = 1.0):
    """异常重试装饰器"""

    def decorator(func):
        def wrapper(*args, **kwargs):
            retries = 0
            while retries < max_retries:
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    retries += 1
                    if retries >= max_retries:
                        raise
                    logger.warning(f"执行失败，正在重试 ({retries}/{max_retries}): {str(e)}")
                    time.sleep(delay * (2 ** (retries - 1)))

        return wrapper

    return decorator


def ensure_directory(path: str):
    """确保目录存在"""
    try:
        os.makedirs(path, exist_ok=True)
        return True
    except Exception as e:
        logger.error(f"创建目录失败: {str(e)}")
        return False


def clean_temp_files(directory: str, days: int = 7):
    """清理临时文件"""
    try:
        now = time.time()
        cutoff = now - (days * 86400)

        for root, _, files in os.walk(directory):
            for file in files:
                file_path = os.path.join(root, file)
                try:
                    if os.path.getmtime(file_path) < cutoff:
                        os.remove(file_path)
                        logger.info(f"删除临时文件: {file_path}")
                except Exception as e:
                    logger.error(f"删除文件失败 {file_path}: {str(e)}")
    except Exception as e:
        logger.error(f"清理临时文件失败: {str(e)}")


def merge_dicts(*dicts: Dict[str, Any]) -> Dict[str, Any]:
    """合并多个字典"""
    result = {}
    for d in dicts:
        result.update(d)
    return result


def get_error_message(e: Exception) -> str:
    """获取异常错误信息"""
    return str(e) if e else "未知错误"


def validate_json_schema(data: Any, schema: Dict[str, Any]) -> Dict[str, Any]:
    """验证JSON schema"""
    # 这里可以添加更复杂的schema验证逻辑
    # 示例：简单的类型检查
    if not isinstance(data, dict):
        return {"valid": False, "error": "数据必须是字典类型"}

    for key, expected_type in schema.items():
        if key in data:
            if not isinstance(data[key], expected_type):
                return {
                    "valid": False,
                    "error": f"字段 {key} 类型错误，期望 {expected_type.__name__}",
                }

    return {"valid": True}
