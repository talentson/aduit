# 审计系统代码规范 v3.1.0

## 1. 概述

本文档定义了审计系统项目的代码编写规范，旨在提高代码质量、可读性和可维护性。

## 2. Python版本

- **严格要求**: Python 3.12.x
- 不支持其他Python版本

## 3. 代码风格

### 3.1 格式化工具

使用以下工具进行代码格式化：

- **Black**: 代码格式化（行长度100）
- **isort**: import排序
- **Flake8**: 代码检查
- **mypy**: 类型检查

### 3.2 行长度

- 最大行长度: **100字符**
- 文档字符串可适当放宽

### 3.3 缩进

- 使用**4个空格**缩进
- 禁止使用Tab

### 3.4 导入顺序

```python
# 标准库
import os
import sys
from typing import Dict, List, Optional

# 第三方库
import pandas as pd
from fastapi import FastAPI, HTTPException

# 本地模块
from app.core.config import config
from app.services.llm_service import LLMManager
```

## 4. 命名规范

### 4.1 变量和函数

```python
# 使用snake_case
def calculate_audit_score():
    pass

user_name = "张三"
total_amount = 10000.00
```

### 4.2 类名

```python
# 使用PascalCase
class AuditAnalyzer:
    pass

class LLMService:
    pass
```

### 4.3 常量

```python
# 使用UPPER_CASE
MAX_FILE_SIZE = 1024 * 1024 * 1024
DEFAULT_TIMEOUT = 30
SUPPORTED_FORMATS = [".xlsx", ".docx", ".pdf"]
```

### 4.4 私有成员

```python
class DataProcessor:
    def __init__(self):
        self._cache = {}  # 私有属性
        self.__internal_state = None  # 名称修饰
    
    def _process_internal(self):  # 私有方法
        pass
```

## 5. 类型注解

### 5.1 函数类型注解

```python
from typing import Dict, List, Optional, Any

def analyze_document(
    file_path: str,
    options: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """分析文档内容"""
    pass

def get_audit_issues(
    project_id: str,
    severity: Optional[str] = None
) -> List[Dict[str, Any]]:
    """获取审计问题列表"""
    pass
```

### 5.2 类属性类型注解

```python
from dataclasses import dataclass
from typing import List, Optional

@dataclass
class AuditIssue:
    issue_id: str
    category: str
    description: str
    severity: str
    evidence: List[str]
    amount: Optional[float] = None
```

## 6. 文档字符串

### 6.1 函数文档

```python
def calculate_risk_score(
    issues: List[Dict[str, Any]],
    weights: Optional[Dict[str, float]] = None
) -> float:
    """
    计算审计风险评分。
    
    根据审计问题的严重程度和数量计算综合风险评分。
    
    Args:
        issues: 审计问题列表，每个问题包含category、severity等字段
        weights: 可选的权重配置，默认使用系统预设权重
    
    Returns:
        float: 风险评分，范围0-100
    
    Raises:
        ValueError: 当issues为空或格式不正确时
    
    Example:
        >>> issues = [{"category": "财务违规", "severity": "重大"}]
        >>> score = calculate_risk_score(issues)
        >>> print(score)
        85.5
    """
    pass
```

### 6.2 类文档

```python
class AuditAnalyzer:
    """
    审计分析器 - 核心审计问题识别引擎。
    
    该类负责分析审计文档，识别潜在的审计问题，
    并生成审计发现报告。
    
    Attributes:
        rules: 审计规则列表
        llm_manager: 大模型管理器
        max_workers: 最大并发工作线程数
    
    Example:
        >>> analyzer = AuditAnalyzer(max_workers=4)
        >>> result = analyzer.analyze(documents, "项目名称", "审计对象", "2024年")
    """
    
    def __init__(self, max_workers: int = 4):
        """初始化审计分析器。"""
        pass
```

## 7. 错误处理

### 7.1 异常捕获

```python
# 正确做法 - 捕获具体异常
try:
    result = process_file(file_path)
except FileNotFoundError as e:
    logger.error(f"文件不存在: {file_path}")
    raise HTTPException(status_code=404, detail="文件不存在")
except PermissionError as e:
    logger.error(f"无权限访问文件: {file_path}")
    raise HTTPException(status_code=403, detail="无权限访问")
except Exception as e:
    logger.exception(f"处理文件时发生未知错误: {e}")
    raise HTTPException(status_code=500, detail="服务器内部错误")

# 错误做法 - 捕获所有异常但不处理
try:
    result = process_file(file_path)
except:
    pass  # 不要这样做！
```

### 7.2 自定义异常

```python
class AuditSystemError(Exception):
    """审计系统基础异常"""
    pass

class DocumentParseError(AuditSystemError):
    """文档解析异常"""
    pass

class LLMServiceError(AuditSystemError):
    """大模型服务异常"""
    pass
```

## 8. 日志规范

### 8.1 日志级别

- **DEBUG**: 详细调试信息
- **INFO**: 一般信息
- **WARNING**: 警告信息
- **ERROR**: 错误信息
- **CRITICAL**: 严重错误

### 8.2 日志格式

```python
from app.core.logger import logger

# 使用logger而不是print
logger.info(f"开始处理文件: {file_path}")
logger.warning(f"文件大小超过建议值: {file_size}MB")
logger.error(f"处理文件失败: {error}")
logger.exception(f"发生异常: {e}")  # 自动包含堆栈信息
```

## 9. 异步编程

### 9.1 异步函数定义

```python
async def process_upload(file: UploadFile) -> Dict[str, Any]:
    """异步处理文件上传。"""
    content = await file.read()
    result = await process_content(content)
    return result
```

### 9.2 并发控制

```python
import asyncio
from typing import List

async def process_files_concurrently(
    file_paths: List[str],
    max_concurrent: int = 10
) -> List[Dict]:
    """并发处理多个文件。"""
    semaphore = asyncio.Semaphore(max_concurrent)
    
    async def process_with_limit(path: str):
        async with semaphore:
            return await process_file(path)
    
    tasks = [process_with_limit(path) for path in file_paths]
    return await asyncio.gather(*tasks)
```

## 10. 配置管理

### 10.1 使用配置类

```python
from app.core.config import config

# 正确做法
file_path = config.UPLOAD_DIR / "example.xlsx"
max_size = config.MAX_FILE_SIZE

# 错误做法 - 硬编码
file_path = Path("uploads/example.xlsx")
max_size = 1024 * 1024 * 1024
```

### 10.2 环境变量

```python
import os
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("DEEPSEEK_API_KEY")
if not API_KEY:
    raise ValueError("DEEPSEEK_API_KEY 环境变量未设置")
```

## 11. 测试规范

### 11.1 测试文件命名

- 测试文件: `test_*.py`
- 测试类: `Test*`
- 测试函数: `test_*`

### 11.2 测试示例

```python
import pytest
from app.services.audit_analyzer import AuditAnalyzer

class TestAuditAnalyzer:
    """审计分析器测试类"""
    
    @pytest.fixture
    def analyzer(self):
        """创建分析器实例"""
        return AuditAnalyzer()
    
    def test_analyze_empty_documents(self, analyzer):
        """测试空文档分析"""
        result = analyzer.analyze([], "项目", "对象", "2024年")
        assert result["issues"] == []
    
    def test_analyze_with_valid_documents(self, analyzer, sample_document):
        """测试有效文档分析"""
        result = analyzer.analyze([sample_document], "项目", "对象", "2024年")
        assert len(result["issues"]) > 0
        assert "category" in result["issues"][0]
```

## 12. 安全规范

### 12.1 敏感信息处理

```python
# 正确做法 - 使用环境变量
api_key = os.getenv("API_KEY")

# 错误做法 - 硬编码敏感信息
api_key = "sk-xxxxx"  # 不要这样做！
```

### 12.2 输入验证

```python
from pydantic import BaseModel, validator

class DocumentUpload(BaseModel):
    filename: str
    content_type: str
    
    @validator('filename')
    def validate_filename(cls, v):
        if '..' in v or '/' in v or '\\' in v:
            raise ValueError('无效的文件名')
        return v
```

## 13. 性能优化

### 13.1 避免重复计算

```python
from functools import lru_cache

@lru_cache(maxsize=128)
def get_audit_rule(rule_id: str) -> Optional[Dict]:
    """获取审计规则（带缓存）"""
    pass
```

### 13.2 使用生成器

```python
def process_large_file(file_path: str):
    """处理大文件时使用生成器"""
    with open(file_path, 'r') as f:
        for line in f:
            yield process_line(line)
```

## 14. 代码审查清单

- [ ] 代码符合格式规范
- [ ] 添加了必要的类型注解
- [ ] 添加了文档字符串
- [ ] 错误处理完善
- [ ] 添加了日志记录
- [ ] 没有硬编码敏感信息
- [ ] 添加了单元测试
- [ ] 性能考虑充分

---

**最后更新**: 2026-03-02
**版本**: 3.1.0
