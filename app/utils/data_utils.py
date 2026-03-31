import json
import os
from typing import Any, Dict, List, Union, Optional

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
        from app.utils.file_utils import ensure_directory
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