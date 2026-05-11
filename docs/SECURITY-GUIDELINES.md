# 安全开发指南

本文档定义了审计工作平台的安全开发生命周期（SDLC），确保工具自身的安全性。

## 目录

- [安全原则](#安全原则)
- [安全编码规范](#安全编码规范)
- [输入验证](#输入验证)
- [输出编码](#输出编码)
- [认证与授权](#认证与授权)
- [数据保护](#数据保护)
- [安全测试](#安全测试)
- [漏洞处理](#漏洞处理)

## 安全原则

### 纵深防御

采用多层安全防护，任何单一安全措施都不应作为唯一防线。

### 最小权限

服务账户、进程和用户应仅被授予完成其任务所需的最小权限。

### 安全默认值

默认配置应是最安全的选项，无需额外配置即可安全运行。

### 零信任

永不信任，始终验证。所有输入都应被视为不可信。

## 安全编码规范

### 通用规范

1. **禁止硬编码敏感信息**
   ```python
   # 错误示例
   API_KEY = "sk-xxxxxx"
   DATABASE_URL = "postgresql://admin:password@localhost/db"

   # 正确做法
   API_KEY = os.getenv("API_KEY")
   DATABASE_URL = os.getenv("DATABASE_URL")
   ```

2. **使用参数化查询**
   ```python
   # 错误示例 - SQL注入风险
   query = f"SELECT * FROM users WHERE id = {user_id}"

   # 正确做法
   query = "SELECT * FROM users WHERE id = :user_id"
   result = session.execute(query, {"user_id": user_id})
   ```

3. **正确处理异常**
   ```python
   # 错误示例 - 信息泄露
   except Exception as e:
       raise e  # 生产环境中暴露堆栈跟踪

   # 正确做法
   except SpecificException as e:
       logger.error(f"操作失败: {operation_id}")
       raise UserFriendlyError("操作失败，请联系管理员")
   ```

### Python 安全规范

1. **pickle 安全**
   ```python
   # 永远不要信任 pickle 数据
   import pickle
   # 禁止：pickle.loads(untrusted_data)
   # 使用：json.loads() 或 struct.loads()
   ```

2. **eval 安全**
   ```python
   # 禁止使用 eval() 处理用户输入
   # 如需动态执行，使用 ast.literal_eval() 或自定义安全解析器
   ```

3. **命令执行**
   ```python
   # 禁止使用 os.system() / subprocess shell=True 处理用户输入
   # 使用 subprocess.run() 并显式设置 shell=False
   ```

## 输入验证

### 文件上传安全

```python
from pathlib import Path
import magic

ALLOWED_EXTENSIONS = {'.pdf', '.docx', '.xlsx', '.txt'}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB

def validate_upload(file_path: Path, filename: str) -> bool:
    # 1. 验证扩展名
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        return False

    # 2. 验证文件大小
    if file_path.stat().st_size > MAX_FILE_SIZE:
        return False

    # 3. 验证 MIME 类型
    mime = magic.from_file(str(file_path), mime=True)
    if mime not in ALLOWED_MIME_TYPES:
        return False

    # 4. 验证文件名（防止路径遍历）
    if '..' in filename or filename.startswith('/'):
        return False

    # 5. 扫描恶意内容（可选）
    if scan_for_malware(file_path):
        return False

    return True
```

### 路径遍历防护

```python
from pathlib import Path

def safe_path_join(base_dir: Path, user_path: str) -> Path:
    """安全地合并路径，防止路径遍历攻击"""
    # 规范化用户输入
    user_path = user_path.replace('..', '').lstrip('/')

    # 与基准目录拼接
    requested_path = (base_dir / user_path).resolve()

    # 确保请求路径在基准目录内
    if not requested_path.is_relative_to(base_dir):
        raise ValueError("访问被拒绝：路径越界")

    return requested_path
```

### SQL 注入防护

```python
from sqlalchemy import text

# 使用参数化查询
def get_user(user_id: int):
    query = text("SELECT * FROM users WHERE id = :user_id")
    result = db.execute(query, {"user_id": user_id})
    return result.fetchone()

# 对于复杂查询使用 ORM
def get_audit_reports(filters: dict):
    query = db.query(AuditReport)
    if filters.get('category'):
        query = query.filter(AuditReport.category == filters['category'])
    return query.all()
```

### 输入长度限制

```python
MAX_INPUT_LENGTHS = {
    'username': 50,
    'password': 128,
    'search_query': 200,
    'file_content': 1024 * 1024,  # 1MB
}

def validate_length(field_name: str, value: str) -> str:
    max_len = MAX_INPUT_LENGTHS.get(field_name, 0)
    if len(value) > max_len:
        raise ValueError(f"{field_name} 长度不能超过 {max_len}")
    return value
```

## 输出编码

### HTML 转义

```python
from html import escape

def escape_html(text: str) -> str:
    """防止 XSS 攻击"""
    return escape(text, quote=True)

# 在模板中使用 {{ variable | escape }} 或 {{ variable | safe }} 谨慎使用
```

### JSON 响应

```python
from fastapi import Response
import json

def safe_json_response(data: dict) -> Response:
    """安全地返回 JSON 响应"""
    # 确保没有暴露敏感字段
    safe_data = remove_sensitive_fields(data)
    return Response(
        content=json.dumps(safe_data),
        media_type="application/json"
    )
```

### 日志脱敏

```python
import logging

SENSITIVE_FIELDS = ['password', 'token', 'secret', 'api_key', 'credit_card']

def mask_sensitive_data(data: dict) -> dict:
    """在日志中掩码敏感信息"""
    masked = data.copy()
    for field in SENSITIVE_FIELDS:
        if field in masked:
            value = str(masked[field])
            if len(value) > 4:
                masked[field] = value[:2] + '*' * (len(value) - 4) + value[-2:]
            else:
                masked[field] = '****'
    return masked
```

## 认证与授权

### JWT 安全

```python
from datetime import datetime, timedelta
from jose import jwt, JWTError

SECRET_KEY = os.getenv("JWT_SECRET_KEY")  # 必须从环境变量读取
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def verify_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError:
        raise AuthenticationError("无效的认证令牌")
```

### 密码存储

```python
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash_password(password: str) -> str:
    """安全地哈希密码"""
    return pwd_context.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """验证密码"""
    return pwd_context.verify(plain_password, hashed_password)
```

### RBAC 权限控制

```python
from functools import wraps
from flask import abort

def require_permission(permission: str):
    """权限检查装饰器"""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.has_permission(permission):
                abort(403)  # Forbidden
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# 使用示例
@app.route('/admin/audit-rules')
@require_permission('manage_audit_rules')
def manage_audit_rules():
    pass
```

## 数据保护

### 敏感数据加密

```python
from cryptography.fernet import Fernet
from app.core.secret_manager import get_encryption_key

def encrypt_sensitive_data(data: str) -> str:
    """加密敏感数据"""
    key = get_encryption_key()
    f = Fernet(key)
    return f.encrypt(data.encode()).decode()

def decrypt_sensitive_data(encrypted_data: str) -> str:
    """解密敏感数据"""
    key = get_encryption_key()
    f = Fernet(key)
    return f.decrypt(encrypted_data.encode()).decode()
```

### 文件上传安全存储

```python
import hashlib
from pathlib import Path

def secure_file_storage(upload_dir: Path, file_data: bytes, filename: str) -> Path:
    """安全存储上传文件"""
    # 1. 生成安全文件名（使用哈希）
    file_hash = hashlib.sha256(file_data).hexdigest()[:16]
    secure_name = f"{file_hash}_{Path(filename).name}"

    # 2. 确保目录存在并设置正确权限
    upload_dir.mkdir(parents=True, exist_ok=True)
    file_path = upload_dir / secure_name

    # 3. 写入文件
    file_path.write_bytes(file_data)

    # 4. 设置文件权限（Unix系统）
    file_path.chmod(0o600)

    return file_path
```

### 数据备份安全

```python
BACKUP_ENCRYPTION_KEY = os.getenv("BACKUP_ENCRYPTION_KEY")

def create_secure_backup(data: bytes) -> bytes:
    """创建加密备份"""
    if BACKUP_ENCRYPTION_KEY:
        f = Fernet(BACKUP_ENCRYPTION_KEY.encode())
        return f.encrypt(data)
    return data

def restore_backup(encrypted_data: bytes) -> bytes:
    """恢复加密备份"""
    if BACKUP_ENCRYPTION_KEY:
        f = Fernet(BACKUP_ENCRYPTION_KEY.encode())
        return f.decrypt(encrypted_data)
    return encrypted_data
```

## 安全测试

### 自动化安全扫描

```yaml
# .github/workflows/security-scan.yml
name: Security Scan

on: [push, pull_request]

jobs:
  security_scan:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Run Bandit (Python SAST)
        run: |
          pip install bandit
          bandit -r app/ -f json -o bandit_report.json

      - name: Run Safety (Dependency Check)
        run: |
          pip install safety
          safety check --json --output safety_report.json

      - name: Run Trivy (Container/Dependency Scan)
        uses: aquasecurity/trivy-action@master
        with:
          scan-type: 'fs'
          scan-ref: '.'
          format: 'json'
          output: 'trivy_report.json'
```

### 渗透测试清单

- [ ] SQL 注入测试
- [ ] XSS 跨站脚本测试
- [ ] CSRF 跨站请求伪造测试
- [ ] 文件上传漏洞测试
- [ ] 路径遍历测试
- [ ] 认证绕过测试
- [ ] 权限提升测试
- [ ] API 安全测试
- [ ] 敏感数据暴露测试

## 漏洞处理

### 漏洞响应流程

1. **发现与报告**
   - 通过内部测试或外部报告发现漏洞
   - 在 GitHub Security Advisories 中创建报告

2. **评估与分类**
   ```
   严重程度等级:
   - Critical (严重): 立即需要修复
   - High (高): 24-72小时内修复
   - Medium (中): 1-2周内修复
   - Low (低): 在下一个发布周期修复
   ```

3. **修复与验证**
   - 开发安全补丁
   - 编写测试用例验证修复
   - 代码审查

4. **发布与披露**
   - 发布安全补丁版本
   - 更新依赖版本
   - 披露漏洞详情（适当延迟）

### 依赖安全

```bash
# 定期检查依赖漏洞
pip install safety
safety check

# 更新有漏洞的依赖
pip audit fix

# 使用 requirements.txt 锁定安全版本
pip freeze > requirements.txt
```

## 报告安全漏洞

如果您发现安全漏洞，请通过以下方式报告：

- **GitHub Security Advisories**: https://github.com/audit-system/audit_system/security/advisories
- **邮箱**: security@auditsystem.com

请不要在公开的 Issue 或讨论中报告安全问题。

## 相关文档

- [安全审计模块](../app/core/security_audit.py)
- [密钥管理](../app/core/secret_manager.py)
- [上传安全](../app/core/upload_security.py)
- [安全中间件](../app/core/security_middleware.py)