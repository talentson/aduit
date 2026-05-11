# 测试增强指南

## 一、测试覆盖率提升至60%+

### 当前状态
- **估算覆盖率**: ~40%
- **目标覆盖率**: 60%+
- **配置文件**: `pyproject.toml`已设置`fail_under = 60`

### 未充分测试的关键模块

| 模块 | 当前覆盖率 | 目标覆盖率 | 优先级 |
|------|-----------|-----------|--------|
| 向量检索(ChromaDB) | 25% | 70% | P0 |
| OCR处理 | 20% | 60% | P0 |
| RAG检索 | 30% | 65% | P0 |
| 知识图谱(Neo4j) | 15% | 60% | P1 |
| Celery任务 | 40% | 70% | P1 |
| 工作流引擎 | 15% | 60% | P1 |
| 数据收集管道 | 45% | 65% | P2 |
| 备份恢复 | 30% | 60% | P2 |

### 补充测试用例示例

#### 示例1: 向量检索测试

```python
# tests/test_vector_retrieval.py
import pytest
from app.services.vector_service import VectorService

class TestVectorRetrieval:
    """向量检索测试"""

    @pytest.fixture
    def vector_service(self):
        return VectorService()

    def test_embed_text(self, vector_service):
        """测试文本嵌入"""
        text = "审计发现财务违规问题"
        embedding = vector_service.embed(text)
        assert embedding is not None
        assert len(embedding) > 0

    def test_similarity_search(self, vector_service):
        """测试相似度搜索"""
        query = "财务问题"
        results = vector_service.search(query, top_k=5)
        assert isinstance(results, list)
        assert len(results) <= 5

    def test_add_documents(self, vector_service):
        """测试添加文档"""
        docs = [
            {"text": "文档1内容", "metadata": {"source": "test1"}},
            {"text": "文档2内容", "metadata": {"source": "test2"}},
        ]
        ids = vector_service.add_documents(docs)
        assert len(ids) == 2
```

#### 示例2: OCR处理测试

```python
# tests/test_ocr_processing.py
import pytest
from app.services.ocr_service import OCRService

class TestOCRProcessing:
    """OCR处理测试"""

    @pytest.fixture
    def ocr_service(self):
        return OCRService()

    def test_extract_text_from_image(self, ocr_service):
        """测试从图片提取文本"""
        image_path = "tests/data/sample_invoice.png"
        text = ocr_service.extract_text(image_path)
        assert text is not None
        assert len(text) > 0

    def test_extract_text_from_pdf(self, ocr_service):
        """测试从PDF提取文本"""
        pdf_path = "tests/data/sample_document.pdf"
        text = ocr_service.extract_text(pdf_path)
        assert text is not None

    def test_ocr_with_preprocessing(self, ocr_service):
        """测试OCR预处理"""
        image_path = "tests/data/noisy_image.png"
        text = ocr_service.extract_text(image_path, preprocess=True)
        assert text is not None
```

### 运行覆盖率检查

```bash
# 运行测试并生成覆盖率报告
pytest --cov=app --cov-report=html --cov-report=term-missing --cov-fail-under=60

# 查看HTML报告
open htmlcov/index.html  # macOS/Linux
start htmlcov/index.html  # Windows
```

---

## 二、合并重复测试文件

### 识别重复测试

以下测试文件功能重叠，建议合并:

| 合并组 | 文件列表 | 建议保留 |
|-------|---------|---------|
| **综合测试** | `test_comprehensive.py` (42.7KB)<br>`test_full_features.py` (9.3KB)<br>`test_complete.py` (10.8KB) | `test_comprehensive.py` |
| **优化测试** | `test_optimization.py` (11.9KB)<br>`test_optimizations.py` (12.3KB)<br>`test_phase1_optimizations.py` (14.0KB) | `test_optimizations.py` |
| **API集成** | `tests/test_api_integration.py` (7.5KB)<br>`tests/integration/test_api_integration.py` (2.7KB) | `tests/integration/test_api_integration.py` |

### 合并步骤

#### 步骤1: 分析差异

```bash
# 比较两个文件的测试用例
diff -u tests/test_comprehensive.py tests/test_full_features.py > test_diff.txt
```

#### 步骤2: 创建合并版本

```python
# tests/test_comprehensive_merged.py
"""
综合测试套件 - 合并版
合并自:
- test_comprehensive.py
- test_full_features.py
- test_complete.py
"""
import pytest
from app.main import app
from app.database.models import User, AuditProject
# ... 其他导入

class TestComprehensive:
    """综合功能测试"""

    # 从test_comprehensive.py保留的测试
    def test_user_registration(self):
        """用户注册测试"""
        # ...

    def test_project_creation(self):
        """项目创建测试"""
        # ...

    # 从test_full_features.py合并的测试
    def test_document_upload(self):
        """文档上传测试"""
        # ...

    # 从test_complete.py合并的测试
    def test_audit_workflow(self):
        """完整审计流程测试"""
        # ...
```

#### 步骤3: 删除旧文件

```bash
# 确认新文件测试通过后删除旧文件
rm tests/test_full_features.py
rm tests/test_complete.py
# 重命名
mv tests/test_comprehensive_merged.py tests/test_comprehensive.py
```

#### 步骤4: 验证

```bash
# 确保所有测试仍然通过
pytest tests/test_comprehensive.py -v
```

---

## 三、修复失败测试

### 当前失败测试清单 (来自TEST_REPORT.md)

| 测试名称 | 失败原因 | 修复方案 |
|---------|---------|---------|
| test_user_registration | 422验证错误 | 修正请求payload字段 |
| test_file_upload | 404端点不存在 | 更新API路径 |
| test_knowledge_query | 返回空结果 | 添加测试数据初始化 |
| ... | ... | ... |

### 修复示例

```python
# tests/integration/test_api_integration.py

# 修复前
def test_user_registration(client):
    response = client.post("/api/v1/auth/register", json={
        "username": "testuser",
        "password": "testpass"
    })
    assert response.status_code == 200  # 失败: 实际返回422

# 修复后
def test_user_registration(client):
    response = client.post("/api/v1/auth/register", json={
        "username": "testuser",
        "email": "test@example.com",  # 添加必需字段
        "password": "testpass123",     # 满足密码强度要求
        "confirm_password": "testpass123"
    })
    assert response.status_code == 200
    assert response.json()["success"] == True
```

---

## 四、引入测试数据工厂

### 安装factory_boy

```bash
pip install factory-boy
```

### 创建工厂

```python
# tests/factories.py
import factory
from app.database.models import User, AuditProject, KnowledgeItem

class UserFactory(factory.Factory):
    class Meta:
        model = User

    username = factory.Sequence(lambda n: f"user{n}")
    email = factory.LazyAttribute(lambda o: f"{o.username}@test.com")
    hashed_password = "$2b$12$..."  # 预计算的密码hash
    is_active = True

class AuditProjectFactory(factory.Factory):
    class Meta:
        model = AuditProject

    name = factory.Sequence(lambda n: f"审计项目{n}")
    description = "测试项目描述"
    status = "draft"
    created_by = factory.SubFactory(UserFactory)

class KnowledgeItemFactory(factory.Factory):
    class Meta:
        model = KnowledgeItem

    title = factory.Sequence(lambda n: f"知识条目{n}")
    content = "测试内容"
    category = "法规"
```

### 使用工厂

```python
# tests/test_audit_projects.py
from tests.factories import UserFactory, AuditProjectFactory

def test_create_project(db_session):
    user = UserFactory()
    db_session.add(user)
    db_session.commit()

    project = AuditProjectFactory(created_by=user)
    db_session.add(project)
    db_session.commit()

    assert project.name.startswith("审计项目")
    assert project.status == "draft"
```

---

## 五、性能基准测试

### 创建性能测试

```python
# tests/performance/test_api_performance.py
import pytest
import time
from app.main import app
from httpx import AsyncClient, ASGITransport

@pytest.mark.performance
async def test_chat_endpoint_performance():
    """聊天接口性能测试"""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        start_time = time.time()

        for _ in range(10):
            response = await client.post("/api/v1/ai/chat", json={
                "messages": [{"role": "user", "content": "你好"}]
            })
            assert response.status_code == 200

        elapsed = time.time() - start_time
        avg_time = elapsed / 10

        # 断言平均响应时间<2秒
        assert avg_time < 2.0, f"平均响应时间{avg_time:.2f}s超过阈值"
```

### 运行性能测试

```bash
pytest tests/performance/ -v -m performance
```

---

## 六、CI中的测试配置

### 当前配置 (.github/workflows/main-ci.yml)

```yaml
- name: Run unit tests
  run: |
    pytest tests/ \
      -v \
      --cov=app \
      --cov-report=xml \
      --cov-fail-under=60 \  # ✅ 已添加
      --tb=short \
      -x \
      --timeout=60 \
      -n auto
  # ✅ 已移除 continue-on-error: true
```

### 建议改进

```yaml
# 添加性能测试job
performance-tests:
  name: Performance Tests
  runs-on: ubuntu-latest
  steps:
    - uses: actions/checkout@v4
    - name: Run performance tests
      run: |
        pytest tests/performance/ -v -m performance
      timeout-minutes: 15
```

---

## 七、执行计划

### Week 1: 补充关键模块测试
- [ ] 向量检索测试 (5个用例)
- [ ] OCR处理测试 (5个用例)
- [ ] RAG检索测试 (5个用例)

### Week 2: 合并重复测试
- [ ] 合并综合测试文件
- [ ] 合并优化测试文件
- [ ] 统一API集成测试位置

### Week 3: 修复失败测试
- [ ] 修复8个失败测试
- [ ] 添加缺失的测试数据初始化

### Week 4: 引入最佳实践
- [ ] 安装并配置factory_boy
- [ ] 创建核心模型工厂
- [ ] 添加性能基准测试

---

**预期成果**: 测试覆盖率从40%提升至60%+,测试维护成本降低30%。
