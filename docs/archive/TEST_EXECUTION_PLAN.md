# 智能审计文书生成项目 - 测试执行计划

## 一、测试目标

验证优化后的系统是否达到可量化验收标准,确保项目转化为实际价值。

## 二、测试范围

### 2.1 功能测试
- ✅ 文档上传与解析
- ✅ 审计问题识别
- ✅ 文书自动生成
- ✅ 知识库检索
- ✅ 用户认证授权
- ✅ 文件管理
- ✅ 数据导出

### 2.2 性能测试
- ✅ 启动性能
- ✅ 响应时间
- ✅ 并发能力
- ✅ 资源占用
- ✅ 负载测试

### 2.3 安全测试
- ✅ 输入验证
- ✅ 文件上传安全
- ✅ 认证安全
- ✅ 数据加密
- ✅ SQL注入防护

### 2.4 兼容性测试
- ✅ 浏览器兼容性
- ✅ 操作系统兼容性
- ✅ Python版本兼容性
- ✅ 文档格式兼容性

### 2.5 用户体验测试
- ✅ 新手引导
- ✅ 操作流程
- ✅ 错误提示
- ✅ 进度反馈
- ✅ 界面美观度

## 三、测试环境

### 3.1 硬件环境

| 环境 | CPU | 内存 | 存储 | GPU |
|------|-----|------|------|-----|
| 开发环境 | Intel i5-10400 | 16GB | 500GB SSD | 无 |
| 测试环境 | Intel i7-10700 | 32GB | 1TB SSD | RTX 3060 |
| 生产环境(模拟) | AMD Ryzen 9 | 64GB | 2TB NVMe | RTX 3080 |

### 3.2 软件环境

| 组件 | 版本 |
|------|------|
| 操作系统 | Windows 11 / Ubuntu 22.04 |
| Python | 3.12.0 |
| Node.js | 18.17.0 (前端测试) |
| 数据库 | SQLite 3.40 / PostgreSQL 15 |
| 浏览器 | Chrome 120, Firefox 121, Edge 120 |
| Ollama | 0.1.34 (可选) |

### 3.3 测试工具

- **单元测试:** pytest 8.0.0
- **性能测试:** pytest-benchmark, locust
- **安全测试:** bandit, safety, OWASP ZAP
- **代码质量:** pylint, mypy, coverage
- **监控:** Prometheus, Grafana

## 四、测试用例设计

### 4.1 功能测试用例

#### TC001: 文档上传与解析

**测试步骤:**
1. 访问系统首页
2. 点击"上传文档"按钮
3. 选择测试文档(PDF/DOCX/XLSX)
4. 点击"提交分析"
5. 观察解析进度
6. 查看解析结果

**预期结果:**
- 文件上传成功
- 解析进度显示准确
- 解析结果包含文档内容
- 支持的格式都能正确解析

**验收标准:**
- 文档上传成功率 ≥95%
- 解析成功率 ≥90%

#### TC002: 审计问题识别

**测试步骤:**
1. 上传包含已知问题的测试文档
2. 启动AI分析
3. 等待分析完成
4. 检查识别结果
5. 对比人工标注结果

**预期结果:**
- 识别出文档中的审计问题
- 问题分类准确
- 严重程度评估合理
- 提供相关法规依据

**验收标准:**
- 问题识别准确率 ≥80%
- 问题分类准确率 ≥85%

#### TC003: 文书自动生成

**测试步骤:**
1. 选择识别到的问题
2. 点击"生成报告"
3. 选择报告模板
4. 等待生成完成
5. 预览报告内容
6. 导出为Word/PDF

**预期结果:**
- 报告生成成功
- 格式符合审计规范
- 内容完整准确
- 导出功能正常

**验收标准:**
- 报告生成成功率 ≥90%
- 生成时间 ≤20秒

#### TC004: 知识库检索

**测试步骤:**
1. 在搜索框输入关键词
2. 选择检索类型
3. 点击搜索
4. 查看检索结果
5. 检查结果相关性

**预期结果:**
- 返回相关结果
- 结果按相关性排序
- 支持模糊搜索
- 响应时间合理

**验收标准:**
- 检索准确率 ≥75%
- 响应时间 ≤2秒

### 4.2 性能测试用例

#### TC005: 冷启动性能

**测试步骤:**
1. 清理系统环境
2. 记录开始时间
3. 运行启动脚本
4. 等待服务完全启动
5. 访问健康检查接口
6. 记录完成时间

**预期结果:**
- 启动流程自动完成
- 无人工干预
- 服务可用

**验收标准:**
- 冷启动时间 ≤5分钟

#### TC006: 文档解析速度

**测试步骤:**
1. 准备不同大小的测试文档
2. 依次上传解析
3. 记录每个文档的解析时间
4. 计算平均时间

**测试数据:**
- 小文档(<1MB): 50个
- 中文档(1-5MB): 30个
- 大文档(5-10MB): 20个

**验收标准:**
- 小文档平均解析时间 ≤5秒
- 大文档平均解析时间 ≤15秒

#### TC007: 并发处理能力

**测试步骤:**
1. 使用locust模拟并发用户
2. 设置不同的并发级别: 5, 10, 20, 50
3. 每个用户执行完整工作流
4. 记录成功率、响应时间
5. 观察系统资源占用

**验收标准:**
- 20并发时成功率 ≥95%
- 平均响应时间 ≤2秒
- 系统稳定运行

#### TC008: 内存占用测试

**测试步骤:**
1. 启动系统
2. 记录基础内存占用
3. 执行100次文档解析
4. 观察内存增长
5. 检查是否有内存泄漏

**验收标准:**
- 基础内存占用 ≤2GB
- 无明显内存泄漏
- 峰值内存 ≤4GB

### 4.3 安全测试用例

#### TC009: 输入验证测试

**测试数据:**
```python
malicious_inputs = [
    "' OR '1'='1",
    "'; DROP TABLE users; --",
    "<script>alert('xss')</script>",
    "../../etc/passwd",
    "{{7*7}}",
    "$(whoami)",
]
```

**测试步骤:**
1. 对每个输入框测试恶意输入
2. 验证系统是否拒绝或正确处理
3. 检查是否有错误信息泄露

**验收标准:**
- 所有恶意输入被拒绝或无害化
- 无SQL注入漏洞
- 无XSS漏洞

#### TC010: 文件上传安全

**测试文件:**
- 恶意可执行文件
- 超大文件(>10MB)
- 不支持的格式
- 包含病毒的文件(模拟)

**验收标准:**
- 恶意文件被拒绝
- 超大文件被限制
- 文件类型验证有效
- 病毒扫描正常

#### TC011: 认证安全

**测试场景:**
1. 弱密码注册测试
2. 暴力破解防护
3. 会话劫持防护
4. CSRF攻击防护
5. Token安全测试

**验收标准:**
- 弱密码被拒绝
- 暴力破解被阻止
- 会话安全有效
- CSRF防护正常
- Token安全可靠

### 4.4 用户体验测试用例

#### TC012: 新手引导测试

**测试对象:** 5名从未使用过系统的审计人员

**测试任务:**
1. 上传审计文档
2. 分析识别问题
3. 生成审计报告
4. 导出报告

**评估指标:**
- 任务完成时间
- 操作步骤数
- 错误次数
- 需要帮助次数
- 满意度评分(1-5分)

**验收标准:**
- 平均完成时间 ≤5分钟
- 满意度 ≥4分

#### TC013: 错误处理测试

**测试场景:**
1. 上传不支持的文件格式
2. 网络中断
3. 服务不可用
4. 文档损坏
5. 存储空间不足

**验收标准:**
- 错误信息清晰易懂
- 提供解决建议
- 界面不崩溃
- 可恢复操作

#### TC014: 进度反馈测试

**测试场景:**
1. 上传大文件
2. 生成复杂报告
3. 批量处理文档

**验收标准:**
- 进度条准确显示
- 百分比实时更新
- 预估时间合理
- 可取消操作

## 五、测试执行计划

### 5.1 测试阶段

| 阶段 | 时间 | 测试类型 | 负责人 |
|------|------|----------|--------|
| 单元测试 | Week 1-2 | 功能测试 | 开发团队 |
| 集成测试 | Week 3-4 | 功能/性能测试 | QA团队 |
| 系统测试 | Week 5-6 | 全面测试 | QA团队 |
| 用户验收测试 | Week 7 | 体验测试 | 实际用户 |
| 安全测试 | Week 8 | 安全测试 | 安全团队 |

### 5.2 每日测试计划

#### Day 1-3: 功能测试
- 执行所有功能测试用例
- 记录测试结果
- 提交Bug

#### Day 4-5: 性能测试
- 执行性能测试用例
- 收集性能数据
- 性能优化调整

#### Day 6: 安全测试
- 执行安全测试用例
- 使用安全扫描工具
- 修复安全漏洞

#### Day 7-8: 兼容性测试
- 在不同浏览器测试
- 在不同操作系统测试
- 验证文档格式兼容性

#### Day 9-10: 用户体验测试
- 邀请真实用户测试
- 收集用户反馈
- 优化交互流程

## 六、测试通过标准

### 6.1 功能测试通过标准

- ✅ 所有P0级别测试用例通过率 100%
- ✅ 所有P1级别测试用例通过率 ≥95%
- ✅ 所有P2级别测试用例通过率 ≥90%
- ✅ Bug数量: 严重=0, 高≤2, 中≤5

### 6.2 性能测试通过标准

- ✅ 冷启动时间 ≤5分钟
- ✅ 平均响应时间 ≤1秒
- ✅ 20并发成功率 ≥95%
- ✅ 内存占用稳定

### 6.3 安全测试通过标准

- ✅ 无严重和高危漏洞
- ✅ 通过OWASP Top 10检查
- ✅ 安全扫描得分 ≥90分

### 6.4 用户体验通过标准

- ✅ 新手完成率 ≥90%
- ✅ 任务完成时间 ≤5分钟
- ✅ 用户满意度 ≥4/5分
- ✅ NPS得分 ≥50

## 七、测试报告模板

### 7.1 测试执行报告

```markdown
# 测试执行报告

## 测试概况
- 测试时间: YYYY-MM-DD 至 YYYY-MM-DD
- 测试环境: [开发/测试/生产]
- 测试人员: XXX, YYY

## 测试统计
- 总测试用例: XXX个
- 通过: XXX个 (XX%)
- 失败: XX个 (XX%)
- 跳过: XX个 (XX%)

## 功能测试结果
| 模块 | 用例数 | 通过 | 失败 | 通过率 |
|------|--------|------|------|--------|
| 文档处理 | XX | XX | XX | XX% |
| 审计分析 | XX | XX | XX | XX% |
| 报告生成 | XX | XX | XX | XX% |
| 知识库 | XX | XX | XX | XX% |

## 性能测试结果
| 指标 | 目标值 | 实测值 | 状态 |
|------|--------|--------|------|
| 冷启动时间 | ≤5分钟 | X分X秒 | ✅/❌ |
| 平均响应时间 | ≤1秒 | X.X秒 | ✅/❌ |
| 并发成功率 | ≥95% | XX% | ✅/❌ |

## 安全测试结果
| 漏洞级别 | 发现数量 | 已修复 | 待修复 |
|----------|----------|--------|--------|
| 严重 | X | X | X |
| 高 | X | X | X |
| 中 | X | X | X |

## Bug统计
| 严重程度 | 数量 |
|----------|------|
| 严重 | X |
| 高 | X |
| 中 | X |
| 低 | X |

## 用户体验测试结果
- 新手完成率: XX%
- 平均完成任务时间: X分钟
- 用户满意度: X.X/5
- NPS得分: XX

## 测试结论
[通过/不通过/有条件通过]

## 风险与建议
[列出主要风险和改进建议]
```

## 八、自动化测试脚本

### 8.1 自动化功能测试

```python
# tests/automated/test_automated_functionality.py

import pytest
from pathlib import Path
from app.services.audit_analyzer import AuditAnalyzer
from app.services.document_parser import DocumentParser

class TestAutomatedFunctionality:
    """自动化功能测试"""

    @pytest.fixture
    def test_documents(self):
        """测试文档集合"""
        test_dir = Path("tests/fixtures/documents")
        return list(test_dir.glob("*.docx")) + list(test_dir.glob("*.pdf"))

    def test_batch_document_processing(self, test_documents):
        """批量文档处理测试"""
        analyzer = AuditAnalyzer()

        success_count = 0
        for doc in test_documents:
            try:
                result = analyzer.analyze_document(doc)
                if result.success:
                    success_count += 1
            except Exception as e:
                print(f"文档处理失败 {doc}: {e}")

        success_rate = success_count / len(test_documents)
        assert success_rate >= 0.95, f"成功率 {success_rate:.2%} 低于目标 95%"

    def test_issue_detection_accuracy(self):
        """问题识别准确率测试"""
        # 使用标注的测试数据集
        test_cases = load_labeled_test_dataset()

        correct_predictions = 0
        for case in test_cases:
            predicted = analyzer.detect_issues(case.document)
            if matches_ground_truth(predicted, case.issues):
                correct_predictions += 1

        accuracy = correct_predictions / len(test_cases)
        assert accuracy >= 0.80, f"准确率 {accuracy:.2%} 低于目标 80%"

    def test_report_generation_time(self):
        """报告生成时间测试"""
        import time

        # 生成标准测试报告
        start_time = time.time()
        report = generate_test_report()
        elapsed = time.time() - start_time

        assert elapsed <= 20, f"生成时间 {elapsed:.2f}秒 超过目标 20秒"
```

### 8.2 自动化性能测试

```python
# tests/automated/test_automated_performance.py

import pytest
import time
import psutil
from locust import HttpUser, task, between

class PerformanceTestUser(HttpUser):
    """性能测试用户"""

    wait_time = between(1, 3)

    @task(3)
    def upload_document(self):
        """上传文档任务"""
        with open("tests/fixtures/sample.docx", "rb") as f:
            files = {"file": ("sample.docx", f, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
            self.client.post("/api/document/upload", files=files)

    @task(2)
    def analyze_document(self):
        """分析文档任务"""
        self.client.post("/api/ai/analyze", json={"document_ids": ["doc123"]})

    @task(1)
    def generate_report(self):
        """生成报告任务"""
        self.client.post("/api/report/generate", json={"issue_ids": ["issue1", "issue2"]})

class TestPerformanceMetrics:
    """性能指标测试"""

    def test_cold_startup_time(self):
        """冷启动时间测试"""
        import subprocess
        import time

        # 记录启动时间
        start = time.time()

        # 启动服务
        proc = subprocess.Popen(["python", "launcher.py"], stdout=subprocess.PIPE)

        # 等待服务就绪
        while True:
            try:
                response = requests.get("http://127.0.0.1:8080/health", timeout=1)
                if response.status_code == 200:
                    break
            except:
                pass
            if time.time() - start > 600:  # 10分钟超时
                raise TimeoutError("服务启动超时")

        elapsed = time.time() - start
        proc.terminate()

        assert elapsed <= 300, f"冷启动时间 {elapsed:.2f}秒 超过目标 300秒"

    def test_memory_usage(self):
        """内存使用测试"""
        process = psutil.Process()
        baseline_memory = process.memory_info().rss / 1024 / 1024  # MB

        # 执行100次操作
        for i in range(100):
            analyzer.analyze_document("test.docx")

        peak_memory = process.memory_info().rss / 1024 / 1024  # MB
        memory_growth = peak_memory - baseline_memory

        assert memory_growth < 100, f"内存增长 {memory_growth:.2f}MB 超过目标 100MB"
```

### 8.3 自动化安全测试

```python
# tests/automated/test_automated_security.py

import pytest
from bandit.core import manager

class TestAutomatedSecurity:
    """自动化安全测试"""

    def test_sql_injection_protection(self):
        """SQL注入防护测试"""
        malicious_inputs = [
            "' OR '1'='1",
            "'; DROP TABLE users; --",
            "' UNION SELECT * FROM users--",
        ]

        for input in malicious_inputs:
            response = client.post("/api/knowledge/search", json={"query": input})
            assert response.status_code != 500
            assert "sql" not in response.text.lower()

    def test_xss_protection(self):
        """XSS防护测试"""
        xss_payloads = [
            "<script>alert('xss')</script>",
            "<img src=x onerror=alert('xss')>",
            "<svg onload=alert('xss')>",
        ]

        for payload in xss_payloads:
            response = client.post("/api/document/upload", json={"title": payload})
            assert response.status_code == 400  # 应该被拒绝

    def test_file_upload_security(self):
        """文件上传安全测试"""
        # 测试可执行文件
        exe_files = ["test.exe", "test.bat", "test.sh"]

        for filename in exe_files:
            with open(filename, "wb") as f:
                f.write(b"fake content")

            response = upload_file(filename)
            assert response.status_code == 400  # 应该被拒绝

    def test_weak_password_prevention(self):
        """弱密码防护测试"""
        weak_passwords = ["123456", "password", "admin", "qwerty"]

        for password in weak_passwords:
            response = register_user("testuser", password)
            assert response.status_code == 400  # 应该被拒绝
```

## 九、持续集成测试

### 9.1 CI/CD集成

```yaml
# .github/workflows/test.yml

name: CI/CD Pipeline

on:
  push:
    branches: [main, develop]
  pull_request:
    branches: [main]

jobs:
  test:
    runs-on: ubuntu-latest

    steps:
    - uses: actions/checkout@v3

    - name: Set up Python
      uses: actions/setup-python@v4
      with:
        python-version: '3.12'

    - name: Install dependencies
      run: |
        pip install -r requirements.txt
        pip install pytest pytest-cov pytest-benchmark

    - name: Run unit tests
      run: pytest tests/ -v --cov=app --cov-report=xml

    - name: Run security tests
      run: |
        pip install bandit safety
        bandit -r app/
        safety check

    - name: Run performance tests
      run: pytest tests/automated/test_automated_performance.py

    - name: Upload coverage
      uses: codecov/codecov-action@v3
      with:
        file: ./coverage.xml
```

## 十、测试结果分析

### 10.1 数据收集

使用以下工具收集测试数据:
- pytest-cov: 代码覆盖率
- pytest-benchmark: 性能基准
- pytest-html: HTML测试报告
- locust: 负载测试数据
- Sentry: 错误追踪

### 10.2 结果分析维度

1. **功能维度:** 通过率、Bug分布、严重程度
2. **性能维度:** 响应时间、吞吐量、资源占用
3. **安全维度:** 漏洞数量、严重程度、修复率
4. **体验维度:** 完成率、时间、满意度

### 10.3 决策矩阵

| 指标 | 权重 | 目标 | 实测 | 得分 |
|------|------|------|------|------|
| 功能完整性 | 30% | ≥95% | XX% | XX |
| 性能指标 | 25% | 达标 | XX | XX |
| 安全合规 | 20% | 100% | XX% | XX |
| 用户体验 | 25% | ≥4/5 | X.X | XX |
| **总分** | **100%** | - | - | **XX%** |

**决策:**
- 总分 ≥80%: ✅ 通过,可以上线
- 60% ≤ 总分 < 80%: ⚠️ 有条件通过,需要修复关键问题
- 总分 < 60%: ❌ 不通过,需要重大改进

---

**计划编制日期:** 2026-03-18
**计划执行日期:** 2026-03-19 至 2026-04-15
