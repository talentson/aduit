# 性能测试系统实现说明

## 实现内容

### 1. 性能测试脚本 (`scripts/performance/benchmark_api.py`)

**功能特性**：
- 异步并发测试，支持多个并发用户数级别（1, 5, 10, 25, 50）
- 测试场景覆盖：
  - 登录接口并发测试
  - 审计项目列表查询测试
  - 知识库搜索测试
  - 报告生成测试
  - 健康检查测试
  - 仪表盘统计测试

**测试指标**：
- 响应时间：P50/P90/P99（毫秒）
- 吞吐量：QPS（每秒请求数）
- 错误率：失败请求占比
- 并发用户数：同时发起请求的用户数

**使用方法**：
```bash
# 基本测试
python scripts/performance/benchmark_api.py --base-url http://localhost:8000

# 自定义并发数和持续时间
python scripts/performance/benchmark_api.py --users 10 20 50 --duration 30

# 保存基线
python scripts/performance/benchmark_api.py --save-baseline

# 与基线对比
python scripts/performance/benchmark_api.py --compare-baseline
```

### 2. Locust 测试配置 (`scripts/performance/locustfile.py`)

**用户行为定义**：
- **AuditUser**（权重3）：审计人员，执行项目查询、知识库搜索、报告生成
- **AdminUser**（权重1）：管理员，执行系统配置查看、用户管理
- **GuestUser**（权重2）：访客，仅访问公开接口

**使用方法**：
```bash
# Web界面模式
locust -f scripts/performance/locustfile.py --host=http://localhost:8000

# 无头模式
locust -f scripts/performance/locustfile.py --host=http://localhost:8000 --headless -u 100 -r 10 -t 60s
```

### 3. 测试配置 (`scripts/performance/config.py`)

**配置项**：
- 并发用户数列表
- 测试持续时间
- API端点定义
- 性能基线阈值
- 报告输出路径

**环境变量支持**：
- `BENCHMARK_BASE_URL`：API基础URL
- `BENCHMARK_USERS`：并发用户数（逗号分隔）
- `BENCHMARK_DURATION`：测试持续时间
- `BENCHMARK_AUTH_TOKEN`：认证token
- `BENCHMARK_OUTPUT_DIR`：输出目录
- `BENCHMARK_BASELINE_PATH`：基线文件路径

### 4. 性能基线 (`scripts/performance/baseline.json`)

**基线定义**：
```json
{
  "login": {"p99_ms": 500, "qps": 100},
  "list_projects": {"p99_ms": 300, "qps": 200},
  "search_knowledge": {"p99_ms": 400, "qps": 150},
  "generate_report": {"p99_ms": 800, "qps": 50},
  "health_check": {"p99_ms": 100, "qps": 500}
}
```

**基线对比**：
- 自动检测性能回归（P99响应时间增加>10%、QPS下降>10%、错误率超标）
- 生成详细的对比报告

### 5. 报告生成 (`scripts/performance/generate_report.py`)

**报告内容**：
- 测试时间和环境
- 测试场景描述
- 性能指标汇总（整体统计 + 各端点详细结果）
- 性能基线对比
- 历史趋势对比（最近7天）
- 性能瓶颈分析
- 优化建议（短期/中期/长期）
- 结论和评估

**使用方法**：
```bash
# 生成当天报告
python scripts/performance/generate_report.py

# 生成指定日期报告
python scripts/performance/generate_report.py --date 2026-06-23

# 自定义输出路径
python scripts/performance/generate_report.py --output reports/custom-report.md
```

**报告保存位置**：`reports/performance/YYYY-MM-DD-benchmark.md`

### 6. GitHub Actions 工作流 (`.github/workflows/performance-benchmark.yml`)

**触发条件**：
- 每周日自动运行（UTC 00:00）
- 发布新版本前运行（prereleased事件）
- 手动触发（支持自定义参数）

**工作流程**：
1. **性能测试任务**：
   - 启动测试环境（PostgreSQL + Redis）
   - 安装依赖并初始化数据库
   - 启动应用服务器
   - 运行性能测试
   - 生成性能报告
   - 检测性能回归
   - 上传报告到GitHub Artifacts

2. **Locust测试任务**（可选）：
   - 在发布或手动触发时运行
   - 模拟真实用户行为
   - 生成Locust专属报告

3. **性能告警任务**：
   - 检测到性能回归时触发
   - 发送告警通知（支持Slack）

4. **基线更新任务**：
   - 发布版本后自动更新基线
   - 提交并推送到仓库

## 预期效果

### 1. 自动化测试
- 每周自动执行性能测试，无需人工干预
- 发布前自动验证性能，防止性能退化

### 2. 性能监控
- 实时监控关键指标（P50/P90/P99、QPS、错误率）
- 历史趋势对比，发现性能变化

### 3. 性能回归检测
- 自动对比基线，检测性能下降
- 超过阈值（10%）自动告警

### 4. 性能优化指导
- 识别性能瓶颈（最慢端点、高错误率、低吞吐量）
- 提供优化建议（短期/中期/长期）

### 5. 报告可视化
- 生成Markdown格式报告，易于阅读和分享
- 包含详细的性能数据和对比分析

## 验证方式

### 1. 脚本语法验证
```bash
python -m py_compile scripts/performance/config.py
python -m py_compile scripts/performance/benchmark_api.py
python -m py_compile scripts/performance/generate_report.py
python -m py_compile scripts/performance/locustfile.py
```

### 2. 功能测试
```bash
# 启动应用
uvicorn app.main:app --host 0.0.0.0 --port 8000

# 运行性能测试
python scripts/performance/benchmark_api.py --base-url http://localhost:8000 --users 1 5 --duration 5

# 生成报告
python scripts/performance/generate_report.py
```

### 3. Locust测试
```bash
# 启动Locust Web界面
locust -f scripts/performance/locustfile.py --host=http://localhost:8000

# 访问 http://localhost:8089 开始测试
```

## 技术栈

- **性能测试**：aiohttp（异步HTTP客户端）
- **负载测试**：Locust（分布式负载测试工具）
- **报告生成**：Markdown格式
- **CI/CD**：GitHub Actions
- **数据存储**：JSON格式

## 文件清单

```
scripts/performance/
├── config.py              # 测试配置
├── baseline.json          # 性能基线
├── benchmark_api.py       # API性能测试脚本
├── locustfile.py          # Locust测试配置
└── generate_report.py     # 报告生成脚本

.github/workflows/
└── performance-benchmark.yml  # GitHub Actions工作流

reports/performance/
├── YYYY-MM-DD-benchmark-results.json  # 测试结果
└── YYYY-MM-DD-benchmark.md            # 性能报告
```

## 依赖安装

```bash
# 安装性能测试依赖
pip install aiohttp locust

# 或添加到 requirements.txt
echo "aiohttp>=3.9.0" >> requirements.txt
echo "locust>=2.15.0" >> requirements.txt
```

## 注意事项

1. **认证处理**：测试脚本会自动尝试登录获取token，如果失败则跳过需要认证的端点
2. **基线管理**：首次运行建议使用 `--save-baseline` 保存基线
3. **环境隔离**：CI/CD中使用独立的测试数据库，避免影响生产数据
4. **性能阈值**：默认回归阈值为10%，可根据实际情况调整
5. **报告保留**：GitHub Artifacts保留30天，可根据需要调整

## 后续优化建议

1. **分布式测试**：支持多台机器分布式执行测试
2. **更多指标**：添加CPU、内存、磁盘IO等系统指标监控
3. **可视化界面**：开发Web界面展示性能趋势
4. **告警集成**：集成更多告警渠道（邮件、钉钉、企业微信）
5. **智能分析**：使用AI分析性能数据，自动识别异常模式
