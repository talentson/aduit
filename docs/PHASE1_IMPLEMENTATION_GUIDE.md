# 第一阶段优化功能实施指南

## 概述

本指南详细说明了如何实施第一阶段的核心优化功能:
- ✅ 异步数据库操作
- ✅ Redis缓存层
- ✅ RBAC权限系统
- ✅ 数据加密
- ✅ 安全审计日志

## 目录

1. [环境配置](#环境配置)
2. [依赖安装](#依赖安装)
3. [功能启用](#功能启用)
4. [使用示例](#使用示例)
5. [测试验证](#测试验证)
6. [性能监控](#性能监控)
7. [故障排查](#故障排查)

---

## 环境配置

### 1. 更新环境变量

编辑 `.env` 文件,添加以下配置:

```bash
# Redis配置
REDIS_USE=true
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_PASSWORD=
REDIS_DB=0
CACHE_DEFAULT_TTL=3600

# 加密配置
# 生成AES密钥: python -c "import base64, os; print(base64.b64encode(os.urandom(32)).decode())"
AES_ENCRYPTION_KEY=your_base64_encoded_aes_key_here
# 生成Fernet密钥: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
FERNET_KEY=your_fernet_key_here
PASSWORD_HASH_ROUNDS=12
```

### 2. 生成加密密钥

```bash
# 生成AES加密密钥
python -c "import base64, os; print(base64.b64encode(os.urandom(32)).decode())"

# 生成Fernet密钥
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

将生成的密钥添加到 `.env` 文件中。

---

## 依赖安装

### 1. 更新依赖

```bash
pip install -r requirements.txt
```

新增的关键依赖:
- `cryptography>=41.0.0`: 加密库
- `redis>=5.0.0`: Redis客户端
- `hiredis>=2.2.0`: Redis高性能解析器

### 2. 验证安装

```bash
python -c "import cryptography; print(f'cryptography: {cryptography.__version__}')"
python -c "import redis; print(f'redis: {redis.__version__}')"
```

---

## 功能启用

### 1. 启用异步数据库

已在 `app/database/config.py` 中配置,无需额外配置。

### 2. 启用Redis缓存

在 `app/core/cache.py` 中初始化缓存管理器:

```python
from app.core.cache import MultiLevelCache

# 全局缓存管理器(自动根据环境变量配置)
cache_manager = CacheManager()
```

### 3. 启用RBAC权限

在FastAPI应用中添加权限中间件:

```python
from app.core.rbac import rbac_manager

# 自动从JWT token提取用户角色
```

### 4. 启用数据加密

加密功能自动启用,使用 `crypto_manager`:

```python
from app.core.crypto import crypto_manager
```

### 5. 启用安全审计

在FastAPI应用中添加审计中间件:

```python
from app.core.security_audit import audit_middleware

app.middleware("http")(audit_middleware)
```

---

## 使用示例

### 1. 异步数据库操作

```python
from sqlalchemy.ext.asyncio import AsyncSession
from app.database.async_repository import BaseRepository

# 创建仓储
class ProjectRepository(BaseRepository[AuditProject, dict, dict]):
    pass

# 使用仓储
async def create_project(db: AsyncSession):
    repo = ProjectRepository(AuditProject)

    project = await repo.create(
        db,
        obj_in={
            "name": "测试项目",
            "description": "项目描述",
            "created_by": 1,
        }
    )

    return project
```

### 2. Redis缓存

```python
from app.core.cache import cache_manager, cached

# 基本使用
await cache_manager.set("key", "value", ttl=3600)
value = await cache_manager.get("key")

# 使用缓存装饰器
@cached(ttl=600, key_prefix="audit_rules")
async def get_audit_rules(category: str = None):
    # 从数据库获取规则
    return rules

# 批量操作
await cache_manager.set_many({"key1": "value1", "key2": "value2"})
results = await cache_manager.get_many(["key1", "key2"])
```

### 3. RBAC权限控制

```python
from fastapi import APIRouter
from app.core.rbac import Permission, require_permission

router = APIRouter()

# 使用权限装饰器
@router.delete("/api/projects/{project_id}")
@require_permission(Permission.PROJECT_DELETE)
async def delete_project(project_id: int):
    # 删除逻辑
    pass

# 检查权限
from app.core.rbac import rbac_manager
has_permission = await rbac_manager.check_user_permission(
    user_id=1,
    permission=Permission.AUDIT_WRITE,
    db=db
)
```

### 4. 数据加密

```python
from app.core.crypto import crypto_manager

# 加密敏感数据
api_key = "sk-sensitive-key"
encrypted_key = crypto_manager.encrypt_sensitive_data(api_key)

# 解密数据
decrypted_key = crypto_manager.decrypt_sensitive_data(encrypted_key)

# 密码哈希
password = "user_password"
hashed_password = crypto_manager.hash_password(password)

# 验证密码
is_valid = crypto_manager.verify_password(password, hashed_password)

# 生成安全令牌
token = crypto_manager.generate_secure_token(48)
```

### 5. 安全审计日志

```python
from app.core.security_audit import AuditAction, security_audit_logger

# 记录操作
security_audit_logger.log(
    action=AuditAction.PROJECT_CREATE,
    user_id=1,
    resource="project",
    resource_id="123",
    details={"project_name": "测试项目"},
    success=True
)

# 获取用户活动
user_activity = await security_audit_logger.get_user_activity(
    db,
    user_id=1,
    limit=100
)

# 获取审计统计
stats = await security_audit_logger.get_audit_statistics(db)
```

---

## 测试验证

### 1. 运行单元测试

```bash
pytest tests/test_phase1_optimizations.py -v
```

### 2. 运行集成示例

```bash
python examples/phase1_integration.py
```

### 3. 手动测试

#### 测试Redis连接

```python
import asyncio
from app.core.cache import cache_manager

async def test_redis():
    await cache_manager.set("test_key", "test_value")
    value = await cache_manager.get("test_key")
    print(f"Redis test: {value == 'test_value'}")

asyncio.run(test_redis())
```

#### 测试加密功能

```python
from app.core.crypto import crypto_manager

# 测试加密
data = "test_data"
encrypted = crypto_manager.encrypt_sensitive_data(data)
decrypted = crypto_manager.decrypt_sensitive_data(encrypted)
print(f"Encryption test: {decrypted == data}")

# 测试密码哈希
password = "test_password"
hashed = crypto_manager.hash_password(password)
verified = crypto_manager.verify_password(password, hashed)
print(f"Password hash test: {verified}")
```

---

## 性能监控

### 1. 缓存命中率监控

```python
from app.core.cache import cache_manager

async def monitor_cache():
    stats = await cache_manager.cache.get_stats()
    print(f"Cache hit rate: {stats['hit_rate']:.2%}")
    print(f"Cache size: {stats['size']}/{stats['max_size']}")

asyncio.run(monitor_cache())
```

### 2. 数据库性能

监控关键指标:
- 查询响应时间
- 连接池使用率
- 慢查询日志

### 3. 审计日志统计

```python
from app.core.security_audit import security_audit_logger

async def get_audit_stats():
    stats = await security_audit_logger.get_audit_statistics(db)
    print(f"Total operations: {stats['total_operations']}")
    print(f"Success rate: {stats['success_rate']:.2%}")

asyncio.run(get_audit_stats())
```

---

## 故障排查

### 1. Redis连接失败

**问题**: Redis连接超时或拒绝连接

**解决方案**:
```bash
# 检查Redis是否运行
redis-cli ping

# 检查Redis配置
echo $REDIS_HOST
echo $REDIS_PORT

# 如果Redis未运行,启动Redis
# Windows:
redis-server.exe
# Linux:
sudo systemctl start redis
```

### 2. 加密密钥错误

**问题**: 解密失败,InvalidToken异常

**解决方案**:
```bash
# 重新生成密钥
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

# 更新.env文件中的FERNET_KEY
# 注意: 重新生成密钥后,之前加密的数据无法解密
```

### 3. 权限检查失败

**问题**: 用户权限检查返回False

**解决方案**:
```python
# 检查用户角色
from app.core.rbac import rbac_manager

async def check_user_role():
    role = await rbac_manager.get_user_role(user_id=1, db=db)
    print(f"User role: {role}")

asyncio.run(check_user_role())

# 检查角色权限
from app.core.rbac import Permission, Role
has_perm = rbac_manager.has_permission(Role.ADMIN, Permission.AUDIT_DELETE)
print(f"Has permission: {has_perm}")
```

### 4. 审计日志未保存

**问题**: 审计日志未写入数据库

**解决方案**:
```python
# 检查数据库连接
async def test_db():
    from app.database.config import AsyncSessionLocal
    async with AsyncSessionLocal() as session:
        print("Database connection OK")

asyncio.run(test_db())

# 检查SystemLog模型
from app.database.models import SystemLog
print("SystemLog model:", SystemLog)
```

---

## 性能优化建议

### 1. 缓存策略

- **热点数据**: 设置较长的TTL(1-2小时)
- **频繁更新数据**: 设置较短的TTL(5-10分钟)
- **实时性要求数据**: 不使用缓存或设置极短TTL(1-5秒)

### 2. 数据库查询

- 使用预加载(`selectinload`)减少N+1查询
- 合理使用索引
- 避免在循环中查询数据库

### 3. 加密操作

- 批量加密/解密时使用异步
- 避免重复加密相同数据
- 对频繁加密的数据使用缓存

---

## 安全建议

### 1. 密钥管理

- ⚠️ 永远不要将密钥提交到版本控制系统
- ⚠️ 生产环境使用强密钥(至少32字节)
- ⚠️ 定期轮换加密密钥
- ⚠️ 使用密钥管理服务(如AWS KMS、Azure Key Vault)

### 2. 权限配置

- 遵循最小权限原则
- 定期审计用户权限
- 及时撤销离职用户的访问权限

### 3. 审计日志

- 定期备份审计日志
- 设置日志保留策略
- 监控异常操作

---

## 后续步骤

完成第一阶段优化后,建议进行以下工作:

1. **性能基准测试**
   - 测量优化前后的性能指标
   - 建立性能基线

2. **负载测试**
   - 模拟高并发场景
   - 验证系统稳定性

3. **安全审计**
   - 进行安全漏洞扫描
   - 修复发现的问题

4. **文档更新**
   - 更新API文档
   - 更新部署文档

5. **团队培训**
   - 培训开发人员使用新功能
   - 建立最佳实践指南

---

## 技术支持

如有问题,请参考:

- 项目文档: `docs/`
- 示例代码: `examples/phase1_integration.py`
- 测试代码: `tests/test_phase1_optimizations.py`

---

**实施日期**: 2026-03-09
**版本**: v4.1.0
**状态**: ✅ 已完成
