# 工具类整合计划

## 1. 整合目标

- **分类管理**：将工具类按功能分类，提高代码的组织性
- **消除冗余**：整合功能重叠的工具函数，减少重复代码
- **统一接口**：为同类工具提供统一的接口，提高代码的可维护性
- **优化性能**：优化工具函数的实现，提高执行效率
- **完善文档**：为工具类添加详细的文档，便于使用和维护

## 2. 现有工具类分析

### 2.1 现有工具类

| 工具类 | 功能描述 |
|--------|----------|
| common.py | 通用工具函数，包括文件操作、日期时间处理、文本处理、数据处理等 |
| glue.py | 模块连接工具，用于连接不同模块的功能 |
| performance.py | 性能相关工具，用于性能监控和优化 |
| rerank.py | 重新排序工具，用于对搜索结果进行重新排序 |
| search.py | 搜索相关工具，用于实现搜索功能 |
| security.py | 安全相关工具，用于实现安全功能 |
| vector.py | 向量相关工具，用于处理向量数据 |
| vector_db.py | 向量数据库相关工具，用于与向量数据库交互 |

### 2.2 问题分析

- **功能分散**：工具函数分散在多个文件中，缺乏统一的分类管理
- **命名不一致**：工具函数的命名风格不统一，影响代码的可读性
- **文档不完善**：部分工具函数缺乏详细的文档说明
- **性能优化不足**：部分工具函数的实现可以进一步优化
- **依赖管理复杂**：工具类之间的依赖关系复杂，难以管理

## 3. 整合方案

### 3.1 工具类分类

| 分类 | 工具模块 | 功能描述 |
|------|----------|----------|
| 文件操作 | file_utils.py | 文件读写、路径处理、文件哈希计算等 |
| 数据处理 | data_utils.py | 数据转换、字典操作、数据验证等 |
| 文本处理 | text_utils.py | 文本分割、文本提取、文本格式化等 |
| 时间处理 | time_utils.py | 日期时间格式化、时间计算等 |
| 安全工具 | security_utils.py | 加密、解密、安全验证等 |
| 搜索工具 | search_utils.py | 搜索实现、结果排序等 |
| 向量工具 | vector_utils.py | 向量处理、向量数据库交互等 |
| 性能工具 | performance_utils.py | 性能监控、性能优化等 |
| 通用工具 | common_utils.py | 其他通用工具函数 |

### 3.2 工具类实现

#### 3.2.1 文件操作工具

```python
# app/utils/file_utils.py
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
```

#### 3.2.2 数据处理工具

```python
# app/utils/data_utils.py
import json
from typing import Any, Dict, List, Union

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
```

#### 3.2.3 文本处理工具

```python
# app/utils/text_utils.py
import re
from typing import List, Dict, Any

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
        r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})")",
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

def validate_email(email: str) -> bool:
    """验证邮箱格式"""
    pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
    return re.match(pattern, email) is not None

def validate_phone(phone: str) -> bool:
    """验证手机号格式"""
    pattern = r"^1[3-9]\d{9}$"
    return re.match(pattern, phone) is not None
```

#### 3.2.4 时间处理工具

```python
# app/utils/time_utils.py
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
```

#### 3.2.5 安全工具

```python
# app/utils/security_utils.py
import hashlib
import secrets
import string

def generate_password(length: int = 12) -> str:
    """生成随机密码"""
    alphabet = string.ascii_letters + string.digits + string.punctuation
    return ''.join(secrets.choice(alphabet) for _ in range(length))

def hash_password(password: str) -> str:
    """哈希密码"""
    return hashlib.sha256(password.encode()).hexdigest()

def verify_password(password: str, hashed_password: str) -> bool:
    """验证密码"""
    return hash_password(password) == hashed_password

def generate_token(length: int = 32) -> str:
    """生成随机令牌"""
    return secrets.token_hex(length)
```

#### 3.2.6 搜索工具

```python
# app/utils/search_utils.py
from typing import List, Dict, Any

def rerank_results(results: List[Dict[str, Any]], query: str) -> List[Dict[str, Any]]:
    """重新排序搜索结果"""
    # 简单的基于关键词匹配的排序
    def score(result):
        score = 0
        if query.lower() in result.get("title", "").lower():
            score += 5
        if query.lower() in result.get("content", "").lower():
            score += 3
        return score
    
    return sorted(results, key=score, reverse=True)

def search_in_text(text: str, query: str) -> List[Dict[str, Any]]:
    """在文本中搜索关键词"""
    import re
    matches = []
    pattern = re.compile(re.escape(query), re.IGNORECASE)
    for match in pattern.finditer(text):
        matches.append({
            "text": match.group(0),
            "start": match.start(),
            "end": match.end(),
            "context": text[max(0, match.start() - 50) : match.end() + 50]
        })
    return matches
```

#### 3.2.7 向量工具

```python
# app/utils/vector_utils.py
import numpy as np
from typing import List, Dict, Any

def calculate_cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
    """计算余弦相似度"""
    vec1 = np.array(vec1)
    vec2 = np.array(vec2)
    return np.dot(vec1, vec2) / (np.linalg.norm(vec1) * np.linalg.norm(vec2))

def normalize_vector(vec: List[float]) -> List[float]:
    """归一化向量"""
    vec = np.array(vec)
    norm = np.linalg.norm(vec)
    if norm == 0:
        return vec.tolist()
    return (vec / norm).tolist()

def average_vectors(vectors: List[List[float]]) -> List[float]:
    """计算向量的平均值"""
    return np.mean(vectors, axis=0).tolist()
```

#### 3.2.8 性能工具

```python
# app/utils/performance_utils.py
import time
import functools
from typing import Callable, Any

def measure_time(func: Callable) -> Callable:
    """测量函数执行时间的装饰器"""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        start_time = time.time()
        result = func(*args, **kwargs)
        end_time = time.time()
        print(f"{func.__name__} 执行时间: {end_time - start_time:.4f}秒")
        return result
    return wrapper

def memory_usage() -> Dict[str, Any]:
    """获取内存使用情况"""
    import psutil
    process = psutil.Process()
    memory_info = process.memory_info()
    return {
        "rss": memory_info.rss / 1024 / 1024,  # MB
        "vms": memory_info.vms / 1024 / 1024,  # MB
        "percent": process.memory_percent()
    }
```

#### 3.2.9 通用工具

```python
# app/utils/common_utils.py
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
```

### 3.3 工具类管理

```python
# app/utils/__init__.py
from app.utils.file_utils import *
from app.utils.data_utils import *
from app.utils.text_utils import *
from app.utils.time_utils import *
from app.utils.security_utils import *
from app.utils.search_utils import *
from app.utils.vector_utils import *
from app.utils.performance_utils import *
from app.utils.common_utils import *

__all__ = [
    # file_utils
    "get_file_hash",
    "ensure_directory",
    "get_file_extension",
    "get_file_name",
    "sanitize_filename",
    # data_utils
    "load_json",
    "save_json",
    "deep_merge",
    "remove_empty_values",
    "safe_get",
    "flatten_dict",
    "unflatten_dict",
    # text_utils
    "truncate_text",
    "extract_amounts",
    "extract_dates",
    "split_text_into_chunks",
    "validate_email",
    "validate_phone",
    # time_utils
    "format_datetime",
    "parse_datetime",
    "calculate_elapsed_time",
    # security_utils
    "generate_password",
    "hash_password",
    "verify_password",
    "generate_token",
    # search_utils
    "rerank_results",
    "search_in_text",
    # vector_utils
    "calculate_cosine_similarity",
    "normalize_vector",
    "average_vectors",
    # performance_utils
    "measure_time",
    "memory_usage",
    # common_utils
    "generate_id",
    "calculate_percentage",
    "format_number"
]
```

## 4. 实施步骤

### 4.1 阶段一：工具类分类 (2天)
- 分析现有工具类的功能
- 确定工具类的分类方案
- 创建分类后的工具模块

### 4.2 阶段二：工具函数迁移 (3天)
- 将现有工具函数迁移到对应的分类模块
- 重命名工具函数，统一命名风格
- 优化工具函数的实现

### 4.3 阶段三：文档完善 (1天)
- 为工具函数添加详细的文档说明
- 编写工具类的使用示例
- 更新工具类的导入方式

### 4.4 阶段四：测试验证 (2天)
- 测试工具函数的功能
- 验证工具函数的性能
- 确保工具类的向后兼容性

## 5. 预期成果

- **分类清晰的工具类**：工具类按功能分类，提高代码的组织性
- **统一的命名风格**：工具函数的命名风格统一，提高代码的可读性
- **优化的工具函数**：工具函数的实现得到优化，提高执行效率
- **完善的文档**：工具类添加了详细的文档说明，便于使用和维护
- **向后兼容**：确保工具类的向后兼容性，避免影响现有代码

## 6. 风险评估

### 6.1 技术风险
- **命名变更**：工具函数的命名变更可能影响现有代码
- **功能迁移**：工具函数的迁移可能导致功能丢失
- **性能优化**：性能优化可能影响现有功能

### 6.2 应对策略
- **增量迁移**：逐步迁移工具函数，避免一次性大规模变更
- **充分测试**：每次变更后进行测试，确保功能正常
- **向后兼容**：保留旧的工具函数，确保现有代码不受影响

## 7. 结论

通过本次工具类整合，审计系统的工具类将更加规范和高效，为后续的功能开发和维护奠定基础。整合后的工具类将更加清晰、可维护、可扩展，能够更好地支持系统的持续迭代和扩展。